# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""
Video readers with random access via numpy.memmap (no FFmpeg needed).

* Uncompressed AVI (Y800 / GREY / raw 8 bit, also OpenDML > 4 GB with AVIX segments)
* SER (8 / 16 bit, mono or Bayer)
* Fallback for anything else: OpenCV VideoCapture (sequential, slower)

All readers return the *raw* frame (2-D uint8/uint16 Bayer mosaic or mono). Debayering is done
by the caller, so it can run in parallel worker processes.
"""
import os
import struct

import numpy as np
from .i18n import _


class VideoError(Exception):
    pass


class _MemmapVideo:
    """Common part: frames are at known byte offsets in the file."""

    def __init__(self, path, offsets, width, height, dtype, flip=False, color=False):
        self.path = path
        self.offsets = np.asarray(offsets, dtype=np.int64)
        self.width = width
        self.height = height
        self.dtype = np.dtype(dtype)
        self.flip = flip
        self.color = color          # True: 3-channel BGR frames (rare)
        self._mm = None
        self._pid = None

    @property
    def number(self):
        return len(self.offsets)

    def _map(self):
        # (Re)open the map lazily per process (fork safe).
        if self._mm is None or self._pid != os.getpid():
            self._mm = np.memmap(self.path, dtype=np.uint8, mode='r')
            self._pid = os.getpid()
        return self._mm

    def frame(self, index):
        mm = self._map()
        ch = 3 if self.color else 1
        nbytes = self.width * self.height * self.dtype.itemsize * ch
        o = int(self.offsets[index])
        buf = mm[o:o + nbytes]
        a = np.frombuffer(buf, dtype=self.dtype)
        a = a.reshape((self.height, self.width, 3) if self.color else (self.height, self.width))
        if self.flip:
            a = a[::-1]
        return np.ascontiguousarray(a)

    def __getstate__(self):
        d = self.__dict__.copy()
        d['_mm'] = None
        d['_pid'] = None
        return d


class SerVideo(_MemmapVideo):
    # ColorID values of the SER format
    BAYER = {8: 'RGGB', 9: 'GRBG', 10: 'GBRG', 11: 'BGGR'}

    def __init__(self, path):
        with open(path, 'rb') as f:
            h = f.read(178)
        if len(h) < 178 or not h.startswith(b'LUCAM-RECORDER'):
            raise VideoError(_('Not a SER file'))
        color_id, little_endian, width, height, depth, nframes = struct.unpack('<6i', h[18:42])
        if depth > 8:
            dtype = '<u2' if little_endian else '>u2'
            # Many writers set this flag inverted; data is almost always little endian.
            dtype = '<u2'
            bpp = 2
        else:
            dtype, bpp = 'u1', 1
        color = color_id in (100, 101)
        ch = 3 if color else 1
        size = width * height * bpp * ch
        offsets = 178 + np.arange(nframes, dtype=np.int64) * size
        fsize = os.path.getsize(path)
        offsets = offsets[offsets + size <= fsize]
        super().__init__(path, offsets, width, height, dtype, color=color)
        self.bayer = self.BAYER.get(color_id)
        # what the header says: Bayer pattern, 'Mono' (ColorID 0) or None (RGB / unknown)
        self.header_bayer = self.bayer or ('Mono' if color_id == 0 else None)
        self.bit_depth = depth
        # optional trailer with one 64 bit time stamp (100 ns ticks) per frame
        end = 178 + nframes * size
        self.timestamps = None
        if fsize >= end + 8 * nframes and nframes > 1:
            with open(path, 'rb') as f:
                f.seek(end)
                ticks = np.frombuffer(f.read(8 * nframes), dtype='<u8').astype(np.float64)
            if np.all(np.diff(ticks) >= 0) and ticks[-1] > ticks[0]:
                self.timestamps = (ticks - ticks[0]) * 1e-7


class AviVideo(_MemmapVideo):
    """Uncompressed 8 bit AVI (Y800/GREY/raw DIB). Frames are located by walking the RIFF chunks
    of the 'movi' lists of all RIFF segments (AVI + AVIX for OpenDML files)."""

    def __init__(self, path):
        fsize = os.path.getsize(path)
        with open(path, 'rb') as f:
            head = f.read(12)
            if len(head) < 12 or head[:4] != b'RIFF' or head[8:12] != b'AVI ':
                raise VideoError(_('Not an AVI file'))
            width = height = None
            compression = None
            bitcount = 8
            offsets = []
            frame_bytes = None
            # RIFF segments (AVI + AVIX). Some writers (e.g. ASIAir) enter wrong AVIX sizes:
            # 8 bytes too large, or the whole file for the last segment. So the next segment is
            # searched near the declared end if it is not exactly there, and each segment is
            # walked only up to the start of the next one.
            segs = []
            pos = 0
            while pos + 12 <= fsize:
                f.seek(pos)
                h = f.read(12)
                if len(h) < 12 or h[:4] != b'RIFF':
                    if not segs:
                        break
                    pos = self._find_riff(f, pos, segs[-1][0] + 12, fsize)
                    if pos is None:
                        break
                    continue
                rsize = struct.unpack('<I', h[4:8])[0]
                end = min(pos + 8 + rsize, fsize)
                if segs and segs[-1][1] > pos:
                    segs[-1][1] = pos
                segs.append([pos, end])
                pos = end + (end & 1)
            self.segments = len(segs)
            self.header_frames = None
            indx = None
            for start, end in segs:
                self._walk(f, start + 12, end, offsets, info := {})
                if 'usec' in info and not hasattr(self, 'usec_per_frame'):
                    self.usec_per_frame = info['usec']
                if 'width' in info and width is None:
                    width, height, compression, bitcount = (info['width'], info['height'],
                                                            info['compression'], info['bitcount'])
                if self.header_frames is None and info.get('frames'):
                    self.header_frames = info['frames']
                if 'indx' in info and indx is None:
                    indx = info['indx']
            # OpenDML index (super index 'indx' -> standard indexes 'ix00'): frame positions
            # without relying on the RIFF sizes. Used when it is complete and consistent,
            # otherwise the frames found by walking the segments.
            self.index_used = False
            if indx is not None:
                try:
                    idx = self._read_odml_index(f, *indx, fsize)
                except Exception:
                    idx = None
                if idx and len(idx) >= len(offsets):
                    offsets = idx
                    self.index_used = True
            if width is None:
                raise VideoError(_('AVI without video format'))
        if compression not in (b'Y800', b'GREY', b'Y8  ', b'\0\0\0\0', b'DIB ', b'RAW ',
                               b'Y16 ', b'Y160', b'B16 '):
            raise VideoError(_('Compressed AVI (%r)') % compression)
        if bitcount not in (8, 16, 24):
            raise VideoError(_('Unsupported bit depth %d') % bitcount)
        color = bitcount == 24
        npix = abs(width) * abs(height)
        sizes = np.array([sz for _u, sz in offsets]) if offsets else np.zeros(0)
        # 16 bit raw: declared, or chunks twice the size of an 8 bit frame
        sixteen = (bitcount == 16 or compression in (b'Y16 ', b'Y160', b'B16 ') or
                   (not color and len(sizes) and np.median(sizes) == 2 * npix))
        frame_bytes = npix * (3 if color else 2 if sixteen else 1)
        offs = [o for o, sz in offsets if sz >= frame_bytes]
        # recording cut off (camera / disk stopped while writing): the last frame chunk can be
        # declared complete but end beyond the end of the file -> skip such frames
        n_all = len(offs)
        offs = [o for o in offs if o + frame_bytes <= fsize]
        self.skipped = n_all - len(offs)
        if not offs:
            raise VideoError(_('No image data found in the AVI'))
        # Uncompressed DIB (compression 0) is stored bottom-up if height > 0.
        flip = compression in (b'\0\0\0\0', b'DIB ') and height > 0
        super().__init__(path, offs, abs(width), abs(height), '<u2' if sixteen else 'u1',
                         flip=flip, color=color)
        self.bayer = None
        self.bit_depth = 16 if sixteen else 8
        self.format = '%s, %d bit%s' % (compression.decode('latin1').strip('\x00 ') or 'DIB',
                                         self.bit_depth, _(', colour') if color else '')
        if self.skipped:
            self.format += _(', %d incomplete frame(s) at the end skipped') % self.skipped
        if (self.segments > 1 and self.header_frames
                and len(offs) + self.skipped < self.header_frames):
            self.format += _(', only %d of %d frames from the header found') % (
                len(offs), self.header_frames)

    @staticmethod
    def _read_odml_index(f, pos, size, fsize):
        """Frame (offset, size) list from the OpenDML super index, or None if not usable."""
        f.seek(pos)
        d = f.read(min(size, 1 << 20))
        if len(d) < 24:
            return None
        longs, _sub, itype, n = struct.unpack('<HBBI', d[:8])
        if itype != 0 or longs != 4 or len(d) < 24 + 16 * n:     # AVI_INDEX_OF_INDEXES
            return None
        out = []
        for k in range(n):
            ioff, isize, _dur = struct.unpack('<QII', d[24 + 16 * k:40 + 16 * k])
            if ioff + 32 > fsize:
                return None
            f.seek(ioff)
            h = f.read(32)
            if len(h) < 32 or h[:2] != b'ix':
                return None
            longs, _sub, itype, m = struct.unpack('<HBBI', h[8:16])
            base = struct.unpack('<Q', h[20:28])[0]
            if itype != 1 or longs != 2:                         # AVI_INDEX_OF_CHUNKS
                return None
            e = np.frombuffer(f.read(8 * m), dtype='<u4')
            if len(e) < 2 * m:
                return None
            e = e.reshape(-1, 2).astype(np.int64)
            sz = e[:, 1] & 0x7FFFFFFF                             # bit 31 = no key frame
            for o, z in zip(base + e[:, 0], sz):
                if z > 0:
                    out.append((int(o), int(z)))
        if not out:
            return None
        # spot checks: every entry must point to a '##db'/'##dc' chunk of the same size
        for o, z in out[::max(1, len(out) // 50)] + out[-1:]:
            f.seek(o - 8)
            h = f.read(8)
            if (len(h) < 8 or h[2:4] not in (b'db', b'dc')
                    or struct.unpack('<I', h[4:8])[0] != z):
                return None
        return out

    @staticmethod
    def _find_riff(f, near, lo, fsize, span=1 << 16):
        """Position of the 'RIFF....AVIX' header closest to near (+-span, not before lo)."""
        a = max(lo, near - span)
        f.seek(a)
        buf = f.read(min(fsize, near + span) - a)
        best = None
        i = buf.find(b'RIFF')
        while i >= 0:
            if buf[i + 8:i + 12] == b'AVIX':
                p = a + i
                if best is None or abs(p - near) < abs(best - near):
                    best = p
            i = buf.find(b'RIFF', i + 1)
        return best

    def _walk(self, f, start, end, offsets, info, in_movi=False):
        pos = start
        while pos + 8 <= end:
            f.seek(pos)
            h = f.read(12)
            if len(h) < 8:
                break
            cid = h[:4]
            size = struct.unpack('<I', h[4:8])[0]
            if cid == b'LIST':
                ltype = h[8:12]
                if ltype in (b'hdrl', b'strl', b'odml', b'movi', b'rec '):
                    self._walk(f, pos + 12, min(pos + 8 + size, end), offsets, info,
                               in_movi or ltype in (b'movi', b'rec '))
            elif cid == b'avih' and 'usec' not in info:
                f.seek(pos + 8)
                d = f.read(4)
                if len(d) == 4:
                    info['usec'] = struct.unpack('<I', d)[0]
                f.seek(pos + 24)
                d = f.read(4)
                if len(d) == 4 and 'frames' not in info:
                    info['frames'] = struct.unpack('<I', d)[0]
            elif cid == b'indx' and 'indx' not in info:
                info['indx'] = (pos + 8, size)
            elif cid == b'dmlh':
                f.seek(pos + 8)
                d = f.read(4)
                if len(d) == 4 and struct.unpack('<I', d)[0]:
                    # OpenDML total over all segments (avih only counts the first one)
                    info['frames'] = struct.unpack('<I', d)[0]
            elif cid == b'strf' and 'width' not in info:
                d = f.read(min(size, 40)) if False else None
                f.seek(pos + 8)
                d = f.read(min(size, 40))
                if len(d) >= 20:
                    _u, w, hh, _v, bc = struct.unpack('<IiiHH', d[:16])
                    info.update(width=w, height=hh, bitcount=bc, compression=d[16:20])
            elif in_movi and cid[2:4] in (b'db', b'dc') and size > 0:
                offsets.append((pos + 8, size))
            if size > 0xFFFFFFF0:
                break
            pos += 8 + size + (size & 1)


class CvVideo:
    """Fallback for compressed videos: decode everything once into RAM (only for short clips)."""

    def __init__(self, path):
        import cv2
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            raise VideoError(_('Cannot open the video'))
        frames = []
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            if fr.ndim == 3 and np.array_equal(fr[..., 0], fr[..., 2]):
                fr = fr[..., 0].copy()
            frames.append(fr)
        if not frames:
            raise VideoError(_('No frames in the video'))
        self._frames = frames
        self.height, self.width = frames[0].shape[:2]
        self.color = frames[0].ndim == 3
        self.dtype = frames[0].dtype
        self.bayer = None
        self.bit_depth = 8
        self.path = path

    @property
    def number(self):
        return len(self._frames)

    def frame(self, index):
        return self._frames[index]


def start_time_from_name(path):
    """ASIAir / SharpCap style names: 2026-12-02-062748-... -> seconds since epoch (local)."""
    import re
    import datetime
    m = re.search(r'(\d{4})-(\d{2})-(\d{2})-(\d{2})(\d{2})(\d{2})', os.path.basename(path))
    if not m:
        if os.path.isdir(path):          # image folder: time of the first image (EXIF / FITS)
            from .imagefolder import folder_start_time
            return folder_start_time(path)
        return None
    y, mo, d, h, mi, se = (int(x) for x in m.groups())
    try:
        return datetime.datetime(y, mo, d, h, mi, se).timestamp()
    except ValueError:
        return None


def _num_unit(s):
    """'10.5 ms' -> (10.5, 'ms'); '1,5s' -> (1.5, 's'); None if no number."""
    import re
    m = re.search(r'([-+]?\d+(?:[.,]\d+)?)\s*([a-zA-Zµμ]*)', s)
    if not m:
        return None
    return float(m.group(1).replace(',', '.')), m.group(2).lower().replace('μ', 'µ')


def _seconds(s, unitless='auto'):
    """Time value in seconds. Accepts '10 ms', '10000us', '0.01 s', '5 min', '00:05:12.5'."""
    import re
    s = s.strip()
    m = re.fullmatch(r'(?:(\d+):)?(\d+):(\d+(?:[.,]\d+)?)', s)
    if m:
        h = int(m.group(1) or 0)
        return h * 3600 + int(m.group(2)) * 60 + float(m.group(3).replace(',', '.'))
    nu = _num_unit(s)
    if nu is None:
        return None
    x, u = nu
    f = {'s': 1., 'sec': 1., 'sek': 1., 'ms': 1e-3, 'msec': 1e-3, 'us': 1e-6, 'µs': 1e-6,
         'min': 60., 'm': 60., 'h': 3600.}.get(u)
    if f is not None:
        return x * f
    if unitless == 'exposure':          # planetary exposures: plain numbers > 1 are ms
        return x * 1e-3 if x >= 1 else x
    return x


def _datetime(s):
    """Date/time in a sidecar file -> seconds since epoch (UTC if marked, else local)."""
    import re
    import datetime
    m = re.search(r'(\d{4})[-./](\d{1,2})[-./](\d{1,2})[ T_-]*(\d{1,2})[:\-]?(\d{2})[:\-]?'
                  r'(\d{2}(?:[.,]\d+)?)?', s)
    if not m:
        return None
    y, mo, d, h, mi = (int(x) for x in m.groups()[:5])
    se = float((m.group(6) or '0').replace(',', '.'))
    try:
        dt = datetime.datetime(y, mo, d, h, mi, int(se), int((se % 1) * 1e6))
    except ValueError:
        return None
    if re.search(r'\b(utc|ut|gmt|z)\b', s.lower() + ' ', re.I) or s.strip().endswith('Z'):
        return dt.replace(tzinfo=datetime.timezone.utc).timestamp()
    return dt.timestamp()


def sidecar_path(path):
    """Settings file next to the video (ASIAir: video.avi.txt) or None."""
    for cand in (path + '.txt', os.path.splitext(path)[0] + '.txt',
                 os.path.splitext(path)[0] + '.CameraSettings.txt'):
        if os.path.isfile(cand):
            return cand
    return None


def sidecar_text(path, max_lines=60):
    """(file name, text) of the settings file next to the video, or None."""
    cand = sidecar_path(path)
    if cand is None:
        return None
    try:
        with open(cand, 'r', errors='replace') as fh:
            lines = [ln.rstrip() for ln in fh.read(20000).splitlines() if ln.strip()]
    except OSError:
        return None
    if len(lines) > max_lines:
        lines = lines[:max_lines] + ['...']
    return os.path.basename(cand), '\n'.join(lines)


def read_sidecar(path):
    """Settings file written next to the video (ASIAir: video.avi.txt; also video.txt,
    FireCapture / SharpCap style 'Key=Value' or 'Key: Value'). Returns a dict with the values
    found (start, duration, frames, fps, exposure in seconds; gain; file) or None."""
    import re
    for cand in (path + '.txt', os.path.splitext(path)[0] + '.txt',
                 os.path.splitext(path)[0] + '.CameraSettings.txt'):
        if os.path.isfile(cand):
            break
    else:
        return None
    try:
        with open(cand, 'r', errors='replace') as fh:
            lines = fh.read(200000).splitlines()
    except OSError:
        return None
    out = {'file': os.path.basename(cand), 'raw': {}}
    for ln in lines:
        m = re.match(r'\s*([^:=\[\]]{1,60}?)\s*[:=]\s*(.+?)\s*$', ln)
        if not m:
            continue
        key, val = m.group(1), m.group(2)
        out['raw'][key] = val
        k = re.sub(r'[^a-zäöü]', '', key.lower())
        if 'exposure' in k or k in ('exp', 'exptime', 'shutter', 'belichtung',
                                    'belichtungszeit') or k.startswith('shutter'):
            x = _seconds(val, 'exposure')
            if x and 'exposure' not in out:
                out['exposure'] = x
        elif k in ('debayertype', 'bayerpattern', 'bayer', 'cfa') and \
                re.fullmatch(r'\s*[RGB]{4}\s*', val.upper()):
            out['bayer'] = val.strip().upper()
        elif k in ('colourformat', 'colorformat', 'pixelformat', 'format') and 'format' not in out:
            out['format'] = val.strip()
        elif k in ('gain', 'verstärkung') and 'gain' not in out:
            nu = _num_unit(val)
            if nu:
                out['gain'] = nu[0]
        elif 'fps' in k or 'framerate' in k or 'bildrate' in k:
            nu = _num_unit(val)
            if nu and nu[0] > 0 and 'fps' not in out:
                out['fps'] = nu[0]
        elif ('frame' in k or 'bilder' in k) and not any(w in k for w in ('rate', 'size', 'type',
                                                                          'format', 'drop')):
            nu = _num_unit(val)
            if nu and nu[0] >= 1 and float(nu[0]).is_integer():
                out['frames'] = max(out.get('frames', 0), int(nu[0]))
        elif any(w in k for w in ('duration', 'elapsed', 'dauer', 'recordtime', 'recordingtime',
                                  'capturetime', 'timelength')):
            x = _seconds(val)
            if x and x > 0:
                out['duration'] = x
        elif k.startswith('start') or k in ('date', 'datetime', 'time', 'begin', 'mid', 'utc',
                                            'startut', 'startutc'):
            ts = _datetime(val)
            if ts is not None and ('start' not in out or k.startswith('start')):
                out['start'] = ts
    return out if len(out) > 2 else None


def frame_times(video):
    """Recording time of every frame in seconds (relative), plus a short description.
    SER: time stamps of the file. AVI: start time of every file from its name; the frame interval
    is the same for all files of one session and is taken from the shortest start-to-start
    distance per frame (files without a pause in between), otherwise from the AVI header.
    Pauses between files are therefore handled correctly."""
    parts = video.parts if isinstance(video, MultiVideo) else [video]
    side = [read_sidecar(v.path) for v in parts]
    names = [start_time_from_name(v.path) for v in parts]
    # settings file times may be UTC while names are local: shift names by the common offset
    offs = [s['start'] - n for s, n in zip(side, names) if s and 'start' in s and n is not None]
    off = float(np.median(offs)) if offs else 0.
    starts = [s['start'] if s and 'start' in s else (n + off if n is not None else None)
              for s, n in zip(side, names)]
    counts = [v.number for v in parts]
    how = []
    # frame interval per file from the settings file (duration / frames, else fps)
    dts = []
    for v, s in zip(parts, side):
        d = None
        if s:
            if s.get('duration') and v.number > 1:
                d = s['duration'] / v.number
            elif s.get('fps'):
                d = 1. / s['fps']
        dts.append(d if d and 0.0002 < d < 10 else None)
    if any(s for s in side):
        s0 = next(s for s in side if s)
        info = []
        if s0.get('exposure'):
            info.append(_('exposure %.2f ms') % (s0['exposure'] * 1e3))
        if s0.get('gain') is not None:
            info.append('Gain %g' % s0['gain'])
        if s0.get('duration'):
            info.append(_('duration %.1f s') % s0['duration'])
        if s0.get('fps'):
            info.append('%.1f fps' % s0['fps'])
        if s0.get('frames'):
            info.append(_('%d frames') % s0['frames'])
        if s0.get('format'):
            info.append(s0['format'])
        if s0.get('bayer'):
            info.append('Bayer %s' % s0['bayer'])
        how.append(_('settings from %s%s: %s') % (
            s0['file'], '' if len(parts) == 1 else _(' (+%d more)') % (sum(1 for s in side if s) - 1),
            ', '.join(info) or _('no known values')))
    # common frame interval
    cand = [(starts[k + 1] - starts[k]) / counts[k] for k in range(len(parts) - 1)
            if starts[k] is not None and starts[k + 1] is not None and starts[k + 1] > starts[k]]
    hdr = [getattr(v, 'usec_per_frame', 0) / 1e6 for v in parts]
    hdr = [h for h in hdr if 0.0005 < h < 5]
    good = [d for d in dts if d]
    if good:
        dt = float(np.median(good))
        how.insert(0, _('settings file (%.2f ms per frame)') % (dt * 1e3))
    elif cand:
        dt = min(cand)
        how.insert(0, _('file names (%.1f ms per frame)') % (dt * 1e3))
    elif hdr:
        dt = float(np.median(hdr))
        how.insert(0, _('frame rate in the file header (%.1f ms per frame)') % (dt * 1e3))
    else:
        dt = 0.01
        how.insert(0, _('assumed 10 ms per frame'))
    times = []
    pauses = []
    t_end = None
    for k, v in enumerate(parts):
        n = v.number
        ts = getattr(v, 'timestamps', None)
        if ts is not None and len(ts) == n and np.ptp(ts) > 0:
            st = starts[k] if starts[k] is not None else (t_end + dt if t_end is not None else 0.)
            times.append(st + np.asarray(ts, float))
            how.append(getattr(v, 'timestamps_source', None) or _('SER time stamps'))
        else:
            st = starts[k]
            if st is None:
                st = t_end + dt if t_end is not None else 0.
            times.append(st + (dts[k] or dt) * np.arange(n))
        if t_end is not None and times[-1][0] - t_end > 5.:
            pauses.append((times[-1][0] - t_end) / 60.)
        t_end = times[-1][-1]
    if pauses:
        how.append(_('pause(s) between the files: %s min') % ', '.join('%.1f' % p for p in pauses))
    t = np.concatenate(times)
    return t - t[0], '; '.join(how)


def open_video(path):
    if os.path.isdir(path):                  # folder of single images (TIFF, FITS, DNG, ...)
        from .imagefolder import FolderVideo
        return FolderVideo(path)
    ext = os.path.splitext(path)[1].lower()
    if ext == '.ser':
        return SerVideo(path)
    try:
        return AviVideo(path)
    except VideoError:
        return CvVideo(path)


class MultiVideo:
    """Several videos of one recording (e.g. ASIAir splits at 4 GB) read as one sequence."""

    def __init__(self, paths):
        self.parts = [open_video(p) for p in paths]
        v0 = self.parts[0]
        for p, v in zip(paths, self.parts):
            if (v.width, v.height) != (v0.width, v0.height):
                raise VideoError(_('%s has a different frame size (%dx%d instead of %dx%d)')
                                 % (os.path.basename(p), v.width, v.height, v0.width, v0.height))
        self.counts = [v.number for v in self.parts]
        self.starts = np.cumsum([0] + self.counts)
        self.width, self.height = v0.width, v0.height
        self.dtype = v0.dtype
        self.color = v0.color
        self.bayer = v0.bayer
        self.header_bayer = getattr(v0, 'header_bayer', None)
        self.bit_depth = v0.bit_depth
        self.path = paths[0]
        self.paths = list(paths)

    @property
    def number(self):
        return int(self.starts[-1])

    def frame(self, index):
        k = int(np.searchsorted(self.starts, index, side='right')) - 1
        return self.parts[k].frame(index - int(self.starts[k]))
