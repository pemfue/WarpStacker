# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""Camera raw files (DNG, Canon CR2 / CR3, Nikon NEF, Sony ARW, ...): the raw Bayer data is kept
(no debayering), black level subtracted and scaled to 16 bit. Time from EXIF DateTimeOriginal
(+ SubSecTimeOriginal, OffsetTimeOriginal).

Decoding, in this order: the Python package rawpy (all formats, pip install rawpy), for DNG also
tifffile (+ imagecodecs for compressed DNG) or the program dcraw."""
import datetime
import os
import shutil
import subprocess

import numpy as np

NAME = 'Camera raw (DNG, CR2, CR3, NEF, ARW, ...)'
# rawpy (LibRaw) uses OpenMP, which can deadlock in forked processes: WarpStacker then works
# with threads instead (LibRaw releases the GIL while decoding)
NO_FORK = True
EXTENSIONS = ('.dng', '.cr2', '.cr3', '.nef', '.arw', '.orf', '.rw2', '.raf', '.pef')

try:
    import rawpy
except Exception:              # not installed (or its library missing in a ready-made program)
    rawpy = None
try:
    import tifffile
except Exception:
    tifffile = None


def _scale(a, black, white):
    """black (scalar or 2x2 per position) subtracted, white -> 65535, uint16."""
    a = a.astype(np.float32)
    b = np.asarray(black, np.float32)
    if b.size == 4:
        b = b.reshape(2, 2)
        for i in range(2):
            for j in range(2):
                a[i::2, j::2] -= b[i, j]
        bm = float(b.mean())
    else:
        a -= float(b.mean()) if b.size else 0.
        bm = float(b.mean()) if b.size else 0.
    a *= 65535. / max(float(white) - bm, 1.)
    return np.clip(a + 0.5, 0, 65535).astype(np.uint16)


def _rawpy(path):
    with rawpy.imread(path) as r:
        a = r.raw_image_visible.copy()
        pat = r.raw_pattern[:2, :2]
        desc = r.color_desc.decode('ascii', 'replace')
        bl = np.array(r.black_level_per_channel, np.float32)
        black = np.array([[bl[pat[0, 0]], bl[pat[0, 1]]], [bl[pat[1, 0]], bl[pat[1, 1]]]])
        pattern = ''.join(desc[pat[i, j]] for i in range(2) for j in range(2)).replace('g', 'G')
        return _scale(a, black, r.white_level), pattern


def _cfa_page(tf):
    ifd0 = tf.pages[0]
    for p in [ifd0] + list(ifd0.pages or []):
        if p.photometric == 32803:          # CFA
            return p
    return None


def _dcraw(path):
    exe = shutil.which('dcraw')
    if not exe:
        raise ValueError('compressed raw data: needs the Python package rawpy or imagecodecs, '
                         'or the program dcraw')
    pgm = subprocess.run([exe, '-D', '-4', '-c', path], check=True, capture_output=True).stdout
    fields, pos = [], 0
    while len(fields) < 4:
        while pgm[pos:pos + 1].isspace():
            pos += 1
        if pgm[pos:pos + 1] == b'#':
            pos = pgm.index(b'\n', pos)
            continue
        end = pos
        while not pgm[end:end + 1].isspace():
            end += 1
        fields.append(pgm[pos:end])
        pos = end
    pos += 1
    w, h, mx = int(fields[1]), int(fields[2]), int(fields[3])
    return np.frombuffer(pgm, dtype='>u2' if mx > 255 else 'u1', count=w * h,
                         offset=pos).reshape(h, w).astype(np.uint16)


def _tiff_dng(path):
    with tifffile.TiffFile(path) as tf:
        cfa = _cfa_page(tf)
        if cfa is None:
            raise ValueError('no raw Bayer (CFA) image in %s' % path)
        t = cfa.tags
        pat = bytes(t['CFAPattern'].value)
        h, w = cfa.shape[:2]
        area = tuple(int(v) for v in (t['ActiveArea'].value if 'ActiveArea' in t else (0, 0, h, w)))
        bl = t['BlackLevel'].value if 'BlackLevel' in t else 0
        white = float(t['WhiteLevel'].value) if 'WhiteLevel' in t else 65535.
        try:
            raw = cfa.asarray()
            y0, x0, y1, x1 = area
            raw = raw[y0:y1, x0:x1]
        except (ValueError, ImportError) as e:
            if 'imagecodecs' not in str(e):
                raise
            raw = _dcraw(path)                   # active area only
    y0, x0 = area[:2]
    full = ''.join('RGB'[c] for c in pat)
    pattern = ''.join(full[((y0 + i) % 2) * 2 + (x0 + j) % 2] for i in range(2) for j in range(2))
    b = np.array(bl if np.ndim(bl) else [bl], np.float32)
    if b.size == 4:     # per CFA position of the full raw image -> relative to the active area
        b = np.array([[b[((y0 + i) % 2) * 2 + (x0 + j) % 2] for j in range(2)] for i in range(2)])
    return _scale(raw, b, white), pattern


def _decode(path):
    if rawpy is not None:
        try:
            return _rawpy(path)
        except Exception:
            if not path.lower().endswith('.dng') or tifffile is None:
                raise
    if path.lower().endswith('.dng') and tifffile is not None:
        return _tiff_dng(path)
    raise ValueError('%s: needs the Python package rawpy (pip install rawpy)'
                     % os.path.basename(path))


def read(path):
    return _decode(path)[0]


def _exif_time(path):
    if tifffile is None or path.lower().endswith('.cr3'):
        return None
    try:
        with tifffile.TiffFile(path) as tf:
            ifd0 = tf.pages[0]
            e = ifd0.tags['ExifTag'].value if 'ExifTag' in ifd0.tags else {}
    except Exception:
        return None
    s = e.get('DateTimeOriginal') or e.get('DateTimeDigitized') or e.get('DateTime')
    if not s:
        return None
    t = datetime.datetime.strptime(str(s).strip(), '%Y:%m:%d %H:%M:%S')
    sub = str(e.get('SubsecTimeOriginal') or e.get('SubsecTime') or '').strip()
    if sub.isdigit():
        t += datetime.timedelta(seconds=int(sub) / 10 ** len(sub))
    off = str(e.get('OffsetTimeOriginal') or e.get('OffsetTime') or '').strip()
    if len(off) == 6 and off[0] in '+-':
        m = int(off[1:3]) * 60 + int(off[4:6])
        t = t.replace(tzinfo=datetime.timezone(datetime.timedelta(minutes=m if off[0] == '+' else -m)))
    return t                       # without offset: local time of the camera


def info(path):
    """Metadata of the first file (decodes it once for the Bayer pattern)."""
    return {'bit_depth': 16, 'bayer': _decode(path)[1]}


def time(path):
    """Recording time of one file (cheap: EXIF only)."""
    return _exif_time(path)
