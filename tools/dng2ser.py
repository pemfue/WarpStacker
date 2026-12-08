#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
"""dng2ser - convert a series of DNG raw images (e.g. from a DSLR / mirrorless camera, or Canon
RAW burst frames converted with DNGLab / Adobe DNG Converter) into one SER video for WarpStacker.

* The raw Bayer data is kept (no debayering): black level subtracted, scaled to 16 bit.
* Every frame gets a time stamp from EXIF DateTimeOriginal + SubSecTimeOriginal + OffsetTimeOriginal
  (converted to UTC), written as the SER time stamp trailer. If the time stamps do not increase
  (sub-second time missing), they are spread evenly between the first and last time, or --fps is used.
  Canon RAW burst frames (CSI_*) all carry the start time of the burst: then 30 frames/s and the
  frame number in the file name are used, so missing frames do not shift the times.
* Optionally only the region around the object is kept (--crop auto), which makes the SER much smaller.

Requires: numpy, tifffile and either imagecodecs (pip install imagecodecs) or the program dcraw
(sudo apt install dcraw) for the compressed raw data.

Example:
    python3 tools/dng2ser.py -o sun.ser /path/to/dng_folder
    python3 tools/dng2ser.py --crop none --fps 30 -o moon.ser img_*.dng
"""
import argparse
import datetime as dt
import glob
import os
import struct
import sys

import numpy as np

try:
    import tifffile
except ImportError:
    sys.exit('dng2ser needs tifffile and imagecodecs:  pip install tifffile imagecodecs')

SER_BAYER = {'RGGB': 8, 'GRBG': 9, 'GBRG': 10, 'BGGR': 11}
CFA_COLORS = 'RGB'
EPOCH = dt.datetime(1, 1, 1, tzinfo=dt.timezone.utc)


_DCRAW_NOTE = False


def read_with_dcraw(path, area):
    """Fallback without imagecodecs: let dcraw decode the (lossless JPEG compressed) raw data.
    'dcraw -D -4' writes the untouched raw values of the active area as 16 bit PGM."""
    import shutil
    import subprocess
    global _DCRAW_NOTE
    exe = shutil.which('dcraw')
    if not exe:
        sys.exit('The raw data is compressed and needs either the Python package imagecodecs\n'
                 '(pip install imagecodecs) or the program dcraw (sudo apt install dcraw).')
    if not _DCRAW_NOTE:
        print('imagecodecs not installed: decoding with dcraw')
        _DCRAW_NOTE = True
    pgm = subprocess.run([exe, '-D', '-4', '-c', path], check=True, capture_output=True).stdout
    # PGM header: P5 <w> <h> <max>, then big endian 16 bit data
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
    dt_ = '>u2' if mx > 255 else 'u1'
    a = np.frombuffer(pgm, dtype=dt_, count=w * h, offset=pos).reshape(h, w).astype(np.uint16)
    y0, x0, y1, x1 = area
    if (h, w) != (y1 - y0, x1 - x0):
        sys.exit('%s: dcraw gave %dx%d, expected the active area %dx%d'
                 % (path, w, h, x1 - x0, y1 - y0))
    return a


class DngFrame:
    """Metadata and raw CFA data of one DNG file."""

    def __init__(self, path):
        self.path = path
        with tifffile.TiffFile(path) as tf:
            ifd0 = tf.pages[0]
            cfa = None
            for p in [ifd0] + list(ifd0.pages or []):
                if p.photometric == 32803:        # CFA
                    cfa = p
                    break
            if cfa is None:
                raise ValueError('%s: no raw Bayer (CFA) image found' % path)
            tags = cfa.tags
            exif = ifd0.tags['ExifTag'].value if 'ExifTag' in ifd0.tags else {}
            self.make = str(ifd0.tags['Make'].value) if 'Make' in ifd0.tags else ''
            self.model = str(ifd0.tags['Model'].value) if 'Model' in ifd0.tags else ''
            self.exif = exif
            rep = tags['CFARepeatPatternDim'].value if 'CFARepeatPatternDim' in tags else (2, 2)
            pat = tags['CFAPattern'].value
            if tuple(rep) != (2, 2):
                raise ValueError('%s: unsupported CFA pattern size %s' % (path, rep))
            self.pattern = ''.join(CFA_COLORS[c] for c in bytes(pat))
            h, w = cfa.shape[:2]
            area = tags['ActiveArea'].value if 'ActiveArea' in tags else (0, 0, h, w)
            self.area = tuple(int(v) for v in area)
            bl = tags['BlackLevel'].value if 'BlackLevel' in tags else 0
            self.black = np.array(bl if np.ndim(bl) else [bl], dtype=np.float32)
            self.white = float(tags['WhiteLevel'].value) if 'WhiteLevel' in tags else 65535.
            self.origin = (0, 0)
            try:
                self.raw = cfa.asarray()
            except (ValueError, ImportError) as e:
                if 'imagecodecs' not in str(e):
                    raise
                self.raw = read_with_dcraw(path, self.area)
                self.origin = self.area[:2]
        self.time = self._time()

    def _time(self):
        e = self.exif
        s = e.get('DateTimeOriginal') or e.get('DateTimeDigitized') or e.get('DateTime')
        if not s:
            return None
        t = dt.datetime.strptime(s.strip(), '%Y:%m:%d %H:%M:%S')
        sub = str(e.get('SubsecTimeOriginal') or e.get('SubsecTime') or '').strip()
        if sub.isdigit():
            t += dt.timedelta(seconds=int(sub) / 10 ** len(sub))
        off = str(e.get('OffsetTimeOriginal') or e.get('OffsetTime') or '').strip()
        tz = dt.timezone.utc
        if len(off) == 6 and off[0] in '+-':
            m = int(off[1:3]) * 60 + int(off[4:6])
            tz = dt.timezone(dt.timedelta(minutes=m if off[0] == '+' else -m))
        return t.replace(tzinfo=tz)

    def cfa(self):
        """Active area, black subtracted, as float (Bayer pattern adjusted to the crop origin)."""
        y0, x0, y1, x1 = self.area
        oy, ox = self.origin
        a = self.raw[y0 - oy:y1 - oy, x0 - ox:x1 - ox].astype(np.float32)
        b = self.black
        if b.size == 4:
            for i in range(2):
                for j in range(2):
                    a[i::2, j::2] -= b[((y0 + i) % 2) * 2 + (x0 + j) % 2]
        else:
            a -= b.mean()
        return a, self.white - float(b.mean())

    def pattern_at(self, y, x):
        """Bayer pattern seen from absolute raw position (y, x)."""
        p = self.pattern
        return ''.join(p[((y + i) % 2) * 2 + (x + j) % 2] for i in range(2) for j in range(2))


def frame_number(path):
    """Trailing number of a file name (CSI_9993_0118.dng -> 118), or None."""
    import re
    m = re.search(r'(\d+)$', os.path.splitext(os.path.basename(path))[0])
    return int(m.group(1)) if m else None


def find_box(frames, margin, thresh=0.25):
    """Bounding box (in active area coordinates, even) around the bright object of a few frames."""
    boxes = []
    for f in frames:
        a, _rng = f.cfa()
        s = a[0::2, 0::2] + a[1::2, 1::2] + a[0::2, 1::2] + a[1::2, 0::2]      # 2x2 binned
        bg = np.median(s)
        m = s > bg + thresh * (np.percentile(s, 99.9) - bg)
        ys, xs = np.nonzero(m)
        if len(ys) < 20:
            continue
        boxes.append((ys.min() * 2, xs.min() * 2, ys.max() * 2 + 2, xs.max() * 2 + 2))
    if not boxes:
        return None
    b = np.array(boxes)
    y0, x0 = b[:, 0].min(), b[:, 1].min()
    y1, x1 = b[:, 2].max(), b[:, 3].max()
    return y0, x0, y1, x1


def main(argv=None):
    ap = argparse.ArgumentParser(description='Convert a DNG series into one SER video (raw Bayer, '
                                             '16 bit, with time stamps) for WarpStacker.')
    ap.add_argument('inputs', nargs='+', help='DNG files or folders')
    ap.add_argument('-o', '--output', help='SER file (default: <date>-<time>-<camera>_dng.ser)')
    ap.add_argument('--crop', default='auto', choices=['auto', 'none'],
                    help='auto: keep only the object plus margin (default); none: whole frame')
    ap.add_argument('--margin', type=float, default=0.25,
                    help='margin around the object as fraction of its size (default 0.25)')
    ap.add_argument('--fps', type=float, default=0.,
                    help='frame rate to use if the files have no usable time stamps '
                         '(Canon RAW burst files CSI_*: 30 by default)')
    a = ap.parse_args(argv)

    files = []
    for p in a.inputs:
        if os.path.isdir(p):
            files += glob.glob(os.path.join(p, '*.dng')) + glob.glob(os.path.join(p, '*.DNG'))
        else:
            files.append(p)
    files = sorted(set(files))
    if not files:
        sys.exit('no DNG files found')
    n = len(files)
    print('%d DNG files' % n)

    first = DngFrame(files[0])
    y0a, x0a, y1a, x1a = first.area
    H, W = y1a - y0a, x1a - x0a
    print('%s %s, %dx%d, Bayer %s, black %s, white %d' % (
        first.make, first.model, W, H, first.pattern_at(y0a, x0a),
        '/'.join('%g' % v for v in first.black), first.white))

    # crop box (relative to the active area), even so the Bayer pattern stays the same
    box = (0, 0, H, W)
    if a.crop == 'auto':
        probe = [first] + [DngFrame(files[i]) for i in sorted({n // 2, n - 1}) if i > 0]
        b = find_box(probe, a.margin)
        if b is None:
            print('crop: no object found, keeping the whole frame')
        else:
            by0, bx0, by1, bx1 = b
            size = max(by1 - by0, bx1 - bx0)
            m = int(a.margin * size) + 16
            by0, bx0 = max(0, by0 - m), max(0, bx0 - m)
            by1, bx1 = min(H, by1 + m), min(W, bx1 + m)
            box = (by0 // 2 * 2, bx0 // 2 * 2, by1 // 2 * 2, bx1 // 2 * 2)
    cy0, cx0, cy1, cx1 = box
    h, w = cy1 - cy0, cx1 - cx0
    pattern = first.pattern_at(y0a + cy0, x0a + cx0)
    if pattern not in SER_BAYER:
        sys.exit('unsupported Bayer pattern %s' % pattern)
    print('frames: %dx%d (crop x %d..%d, y %d..%d)' % (w, h, cx0, cx1, cy0, cy1))

    def ticks(t):
        return int(round((t - EPOCH).total_seconds() * 1e7))

    t0 = first.time or dt.datetime.now(dt.timezone.utc)
    t0u = t0.astimezone(dt.timezone.utc)
    out = a.output
    if not out:
        cam = (first.model or 'DNG').replace(' ', '_')
        out = '%s-%s_dng.ser' % (t0u.strftime('%Y-%m-%d-%H%M%S'), cam)
    t_local = t0.replace(tzinfo=dt.timezone.utc)      # local wall clock as "UTC" ticks
    hdr = b'LUCAM-RECORDER'
    hdr += struct.pack('<7i', 0, SER_BAYER[pattern], 1, w, h, 16, n)
    hdr += (first.make or 'DNG').encode('latin-1', 'replace')[:40].ljust(40, b'\0')
    hdr += (first.model or '').encode('latin-1', 'replace')[:40].ljust(40, b'\0')
    hdr += b'dng2ser / WarpStacker'.ljust(40, b'\0')
    hdr += struct.pack('<qq', ticks(t_local), ticks(t0u))
    assert len(hdr) == 178

    times = []
    with open(out, 'wb') as fo:
        fo.write(hdr)
        for i, f in enumerate(files):
            fr = first if i == 0 else DngFrame(f)
            if fr.area != first.area or fr.pattern != first.pattern:
                sys.exit('%s: different sensor format than the first file' % f)
            arr, rng = fr.cfa()
            arr = arr[cy0:cy1, cx0:cx1]
            fo.write(np.clip(arr * (65535. / rng), 0, 65535).astype('<u2').tobytes())
            times.append(fr.time)
            if i:
                del fr
            if (i + 1) % 20 == 0 or i == n - 1:
                print('  %d/%d' % (i + 1, n))

        # time stamps
        ok = all(t is not None for t in times)
        burst = all(os.path.basename(f).upper().startswith('CSI_') for f in files)
        sec = None
        if ok:
            sec = np.array([(t - times[0]).total_seconds() for t in times])
        if ok and n > 1 and np.all(np.diff(sec) > 0):
            how = 'EXIF time stamps'
        elif ok and n > 1 and sec[-1] > 0 and np.all(np.diff(sec) >= 0):
            sec = np.linspace(0, sec[-1], n)
            how = 'EXIF times not increasing frame by frame: spread evenly over %.2f s' % sec[-1]
        elif a.fps > 0 or burst:
            fps = a.fps if a.fps > 0 else 30.
            nums = [frame_number(f) for f in files]
            if all(v is not None for v in nums) and len(set(nums)) == n:
                sec = (np.array(nums, dtype=np.float64) - nums[0]) / fps
                idx = 'frame numbers from the file names'
            else:
                sec = np.arange(n) / fps
                idx = 'file order'
            how = '%g frames/s%s, %s' % (fps, '' if a.fps > 0 else
                                         ' (Canon RAW burst, all frames carry the start time)', idx)
        else:
            sec = None
            how = 'no usable time stamps (use --fps)'
        print('time: start %s UTC, %s' % (t0u.strftime('%Y-%m-%d %H:%M:%S.%f')[:-4], how))
        if sec is not None and n > 1:
            print('      duration %.2f s, %d frames (%.2f frames/s on average)' % (sec[-1], n, (n - 1) / sec[-1]))
            base = ticks(t0u)
            fo.write(np.array([base + int(round(s * 1e7)) for s in sec], dtype='<u8').tobytes())
    print('-> %s (%.0f MB)' % (out, os.path.getsize(out) / 1e6))


if __name__ == '__main__':
    main()
