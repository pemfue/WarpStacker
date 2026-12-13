# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""A folder of single images (TIFF, FITS, DNG, CR2, ... e.g. from a DSLR / mirrorless camera)
read like one video.

The images are read by readers: built-in ones (warpstacker/readers/) and plug-ins, Python files
in the folder 'plugins' of the program (next to WarpStacker.exe for the ready-made programs) or
in the folder named by the environment variable WARPSTACKER_PLUGINS. A plug-in for the same file
extension as a built-in reader takes precedence. Interface: see plugins/README.txt."""
import datetime
import importlib.util
import os
import re
import sys

import numpy as np

from .i18n import _

_PLUGINS = None          # list of (module, source text)
PLUGIN_ERRORS = []       # (file, message) of plug-ins that could not be loaded
_START = {}              # folder -> start time (s since 1970) for video.start_time_from_name


def plugin_dirs():
    from .about import ROOT
    dirs = []
    if getattr(sys, 'frozen', False):                     # ready-made program
        dirs.append(os.path.join(os.path.dirname(sys.executable), 'plugins'))
    dirs.append(os.path.join(ROOT, 'plugins'))
    env = os.environ.get('WARPSTACKER_PLUGINS')
    if env:
        dirs += env.split(os.pathsep)
    out = []
    for d in dirs:
        d = os.path.abspath(d)
        if d not in out and os.path.isdir(d):
            out.append(d)
    return out


def readers():
    """All readers: plug-ins first (they win for the same extension), then the built-in ones."""
    global _PLUGINS
    if _PLUGINS is None:
        from .readers import BUILTIN
        plugs = []
        for d in plugin_dirs():
            for fn in sorted(os.listdir(d)):
                if not fn.endswith('.py') or fn.startswith('_'):
                    continue
                path = os.path.join(d, fn)
                try:
                    spec = importlib.util.spec_from_file_location('warpstacker_plugin_' + fn[:-3], path)
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    if not hasattr(mod, 'read') or not getattr(mod, 'EXTENSIONS', None):
                        raise ValueError(_('no read() or EXTENSIONS'))
                    plugs.append((mod, _('plug-in %s') % fn))
                except Exception as ex:
                    PLUGIN_ERRORS.append((path, str(ex)))
        _PLUGINS = plugs + [(m, _('built-in')) for m in BUILTIN]
    return _PLUGINS


def image_extensions():
    return sorted({e.lower() for m, _s in readers() for e in m.EXTENSIONS})


def _natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s)]


def scan(folder):
    """(reader module, source, sorted file list) for the most frequent supported image type in
    the folder, or None."""
    exts = {}
    for fn in os.listdir(folder):
        p = os.path.join(folder, fn)
        if os.path.isfile(p):
            exts.setdefault(os.path.splitext(fn)[1].lower(), []).append(p)
    best = None
    for ext, files in sorted(exts.items(), key=lambda kv: -len(kv[1])):
        for mod, src in readers():
            if ext in [e.lower() for e in mod.EXTENSIONS]:
                best = (mod, src, sorted(files, key=lambda f: _natural(os.path.basename(f))))
                break
        if best:
            break
    return best


def _epoch(t):
    if t is None:
        return None
    if isinstance(t, datetime.datetime):
        return t.timestamp()            # without tzinfo: local time
    return float(t)


class FolderVideo:
    """Images of one folder as a video (same interface as video.SerVideo / AviVideo)."""

    def __init__(self, folder):
        from .video import VideoError
        r = scan(folder)
        if r is None:
            raise VideoError(_('No readable images in the folder %s') % folder)
        self.reader, src, self.files = r
        self.path = folder
        first = self._convert(self.reader.read(self.files[0]), init=True)
        self.height, self.width = first.shape[:2]
        self.color = first.ndim == 3
        self.dtype = first.dtype
        meta = {}
        if hasattr(self.reader, 'info'):
            try:
                meta = self.reader.info(self.files[0]) or {}
            except Exception:
                meta = {}
        hb = meta.get('bayer')
        self.bayer = hb if hb in ('RGGB', 'GRBG', 'GBRG', 'BGGR') else None
        self.header_bayer = None if self.color else hb
        self.bit_depth = int(meta.get('bit_depth') or (8 if self.dtype == np.uint8 else 16))
        ext = os.path.splitext(self.files[0])[1].lower().lstrip('.').upper()
        self.format = _('folder: %d %s images, %s, %s') % (
            len(self.files), ext, getattr(self.reader, 'NAME', '?'), src)
        # recording times
        self.timestamps = None
        self.timestamps_source = None
        self.start_time = _epoch(meta.get('time'))
        tf = getattr(self.reader, 'time', None)
        if tf is not None:
            try:
                ts = [_epoch(tf(f)) for f in self.files]
                if all(t is not None for t in ts):
                    ts = np.array(ts, float)
                    self.start_time = float(ts[0])
                    if np.all(np.diff(ts) > 0):
                        self.timestamps = ts - ts[0]
                        self.timestamps_source = _('recording times of the images')
                    elif all(os.path.basename(f).upper().startswith('CSI_') for f in self.files):
                        # Canon RAW burst (converted to DNG): all files carry the start time of
                        # the burst; 30 frames/s and the frame number of the file name
                        nums = [re.findall(r'(\d+)', os.path.splitext(os.path.basename(f))[0])
                                for f in self.files]
                        if all(nums):
                            n = np.array([int(x[-1]) for x in nums], float)
                            self.timestamps = (n - n[0]) / 30.
                            self.timestamps_source = _('Canon burst: 30 frames/s')
            except Exception:
                pass
        if self.start_time is not None:
            _START[os.path.abspath(folder)] = self.start_time
        self.bad_frames = 0
        # reader not usable in forked worker processes (e.g. rawpy: OpenMP) -> threads
        self.no_fork = bool(getattr(self.reader, 'NO_FORK', False))

    @property
    def number(self):
        return len(self.files)

    def _convert(self, a, init=False):
        a = np.asarray(a)
        if init:
            self._fscale = None
            if a.dtype.kind == 'f':
                mx = float(np.nanmax(a)) if a.size else 1.
                self._fscale = 65535. if mx <= 1.5 else 1.
        if a.dtype == np.uint8 or a.dtype == np.uint16:
            return np.ascontiguousarray(a)
        if a.dtype.kind == 'f':
            s = self._fscale or 1.
            return np.clip(np.nan_to_num(a) * s + 0.5, 0, 65535).astype(np.uint16)
        return np.clip(a, 0, 65535).astype(np.uint16)

    def frame(self, index):
        from .video import VideoError
        a = self._convert(self.reader.read(self.files[index]))
        if a.shape[:2] != (self.height, self.width) or (a.ndim == 3) != self.color:
            raise VideoError(_('%s has a different image size (%s instead of %dx%d)')
                             % (os.path.basename(self.files[index]),
                                'x'.join(str(x) for x in a.shape[1::-1]), self.width, self.height))
        if a.dtype != self.dtype:
            a = (a.astype(np.uint16) * 257) if self.dtype == np.uint16 else (a >> 8).astype(np.uint8)
        return a


def folder_start_time(folder):
    return _START.get(os.path.abspath(folder))
