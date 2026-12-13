# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""Calibration of the raw frames with a dark (or bias) and a flat, before debayering:

    frame' = (frame - dark) / flat_n      flat_n = (flat - dark) / mean(flat - dark)

The mean of the flat is taken per Bayer colour (per channel for colour images), so the flat does
not change the colour balance. Dark mode 'offset' subtracts only one number, the median of the
dark / bias (the camera offset); 'dark' subtracts the dark pixel by pixel (also removes the
thermal signal and hot pixels of long exposures).

A dark or flat can be one image (TIFF, FITS, PNG, DNG, ... any format of the image readers),
a video (AVI, SER) or a folder of images; videos and folders are averaged (at most 256 frames)."""
import os

import numpy as np

from .i18n import _

MAX_FRAMES = 256


class CalibrationError(Exception):
    pass


def _read_single(path):
    from .imagefolder import readers, FolderVideo
    ext = os.path.splitext(path)[1].lower()
    for mod, _src in readers():
        if ext in [e.lower() for e in mod.EXTENSIONS]:
            fv = FolderVideo.__new__(FolderVideo)          # only for its dtype conversion
            a = fv._convert(mod.read(path), init=True)
            return a.astype(np.float32), 1
    return None


def load_master(path):
    """(mean image as float32, number of frames averaged)."""
    if not path:
        return None, 0
    if not os.path.exists(path):
        raise CalibrationError(_('Calibration file not found: %s') % path)
    if os.path.isfile(path):
        r = _read_single(path)
        if r is not None:
            return r
    from .video import open_video
    try:
        v = open_video(path)
    except Exception as ex:
        raise CalibrationError(_('Calibration file %s cannot be read: %s')
                               % (os.path.basename(path), ex))
    n = v.number
    idx = np.unique(np.linspace(0, n - 1, min(n, MAX_FRAMES)).astype(int))
    acc = None
    for i in idx:
        a = v.frame(int(i)).astype(np.float32)
        acc = a if acc is None else acc + a
    return acc / len(idx), len(idx)


def _cells(shape, mono):
    """Slices of the colour cells: 2x2 Bayer cells, or the whole image for mono."""
    if mono:
        return [(slice(None), slice(None))]
    return [(slice(oy, None, 2), slice(ox, None, 2)) for oy in (0, 1) for ox in (0, 1)]


class Calibration:
    """Built once per stacking; apply() works on single raw frames (also in worker processes)."""

    def __init__(self, dark_path, flat_path, dark_mode, shape, dtype, bayer, log=lambda s: None):
        self.dark = None            # scalar or image (float32), or None
        self.gain = None            # 1 / normalised flat (float32), or None
        self.dtype = dtype
        self.vmax = float(np.iinfo(dtype).max) if np.issubdtype(dtype, np.integer) else 65535.
        mono = bayer == 'Mono'
        d, nd = load_master(dark_path)
        if d is not None:
            self._check(d, shape, dark_path)
            if dark_mode == 'dark':
                self.dark = d
                log(_('Calibration: dark %s subtracted pixel by pixel (%d frames, mean %.1f)')
                    % (os.path.basename(dark_path), nd, float(d.mean())))
            else:
                self.dark = float(np.median(d))
                log(_('Calibration: offset %.1f subtracted (median of %s, %d frames)')
                    % (self.dark, os.path.basename(dark_path), nd))
        f, nf = load_master(flat_path)
        if f is not None:
            self._check(f, shape, flat_path)
            if self.dark is not None:
                f = f - self.dark
            g = np.empty_like(f)
            chans = [f[..., c] for c in range(f.shape[2])] if f.ndim == 3 else [f]
            gch = [g[..., c] for c in range(g.shape[2])] if g.ndim == 3 else [g]
            lo = 1.
            for fc, gc in zip(chans, gch):
                for sl in _cells(fc.shape, mono or f.ndim == 3):
                    m = float(np.mean(fc[sl]))
                    if m <= 0:
                        raise CalibrationError(_('The flat %s is too dark (after subtracting '
                                                 'the dark)') % os.path.basename(flat_path))
                    n = fc[sl] / m
                    lo = min(lo, float(np.percentile(n, 0.1)))
                    gc[sl] = 1. / np.maximum(n, 0.05)
            self.gain = g.astype(np.float32)
            log(_('Calibration: flat %s (%d frames), darkest place %.0f %% of the mean')
                % (os.path.basename(flat_path), nf, 100 * lo))

    @staticmethod
    def _check(a, shape, path):
        if a.shape != tuple(shape):
            raise CalibrationError(
                _('%s has a different size (%s instead of %s)')
                % (os.path.basename(path), 'x'.join(str(x) for x in a.shape[1::-1]),
                   'x'.join(str(x) for x in tuple(shape)[1::-1])))

    @property
    def active(self):
        return self.dark is not None or self.gain is not None

    def apply(self, raw):
        a = raw.astype(np.float32)
        if self.dark is not None:
            a -= self.dark
        if self.gain is not None:
            a *= self.gain
        np.clip(a, 0, self.vmax, out=a)
        if np.issubdtype(self.dtype, np.integer):
            a += 0.5
        return a.astype(self.dtype)
