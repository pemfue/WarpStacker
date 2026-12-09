# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""Test of a built program: writes a small synthetic planet SER (Bayer RGGB, 8 bit, with seeing
shifts) and stacks it with the program given on the command line.
    python packaging/smoke_test.py dist/WarpStacker --cli
    python packaging/smoke_test.py dist/warpstacker-cli.exe"""
import glob
import os
import struct
import subprocess
import sys
import tempfile

import numpy as np


def make_ser(path, n=60, w=320, h=240):
    rng = np.random.default_rng(1)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    hdr = b'LUCAM-RECORDER' + struct.pack('<7i', 0, 8, 1, w, h, 8, n)
    hdr += b'smoke'.ljust(40, b'\0') * 3 + struct.pack('<qq', 0, 0)
    with open(path, 'wb') as f:
        f.write(hdr)
        for k in range(n):
            dy, dx = rng.normal(0, 2, 2)
            r = np.hypot(yy - h / 2 - dy, xx - w / 2 - dx)
            disk = np.clip(60 - r, 0, 1) * (150 + 40 * np.sin((yy - dy) / 5.))
            img = disk + rng.normal(8, 3, disk.shape)
            f.write(np.clip(img, 0, 255).astype(np.uint8).tobytes())
        ticks = 638000000000000000 + np.arange(n, dtype='<u8') * 100000      # 100 frames/s
        f.write(ticks.astype('<u8').tobytes())


def main():
    cmd = sys.argv[1:]
    d = tempfile.mkdtemp()
    ser = os.path.join(d, '2026-01-01-200000-Test.ser')
    make_ser(ser)
    out = os.path.join(d, 'out')
    r = subprocess.run(cmd + ['-m', 'planet', '-s', '50', '-o', out, ser],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(r.stdout[-3000:])
    print(r.stderr[-3000:])
    tifs = glob.glob(os.path.join(out, '*.tif'))
    if r.returncode != 0 or not tifs:
        sys.exit('smoke test FAILED')
    if 'Bayer RGGB' not in r.stdout:
        sys.exit('smoke test FAILED: Bayer pattern not taken from the SER header')
    print('smoke test OK:', os.path.basename(tifs[0]), os.path.getsize(tifs[0]), 'bytes')


if __name__ == '__main__':
    main()
