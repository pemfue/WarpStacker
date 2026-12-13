# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""FITS (primary image, BITPIX 8 / 16 / 32 / -32 / -64, 2D or 3 colour planes). Bayer pattern
from BAYERPAT, time from DATE-OBS. Own small reader, no astropy needed."""
import datetime

import numpy as np

NAME = 'FITS'
EXTENSIONS = ('.fits', '.fit', '.fts')


def _header(f):
    cards = {}
    nblocks = 0
    while True:
        block = f.read(2880)
        if len(block) < 2880:
            raise ValueError('FITS header incomplete')
        nblocks += 1
        for k in range(36):
            card = block[80 * k:80 * k + 80].decode('ascii', 'replace')
            key = card[:8].strip()
            if key == 'END':
                return cards, nblocks * 2880
            if card[8:10] == '= ':
                val = card[10:].split('/')[0].strip() if not card[10:].strip().startswith("'") \
                    else card[10:].strip().split("'")[1]
                cards[key] = val


def read(path):
    with open(path, 'rb') as f:
        h, off = _header(f)
        bitpix = int(h['BITPIX'])
        naxis = int(h.get('NAXIS', 0))
        if naxis not in (2, 3):
            raise ValueError('FITS: NAXIS %d not supported' % naxis)
        w, hh = int(h['NAXIS1']), int(h['NAXIS2'])
        nc = int(h['NAXIS3']) if naxis == 3 else 1
        dt = {8: '>u1', 16: '>i2', 32: '>i4', -32: '>f4', -64: '>f8'}[bitpix]
        a = np.fromfile(f, dtype=dt, count=w * hh * nc).reshape((nc, hh, w) if nc > 1 else (hh, w))
    bzero = float(h.get('BZERO', 0) or 0)
    bscale = float(h.get('BSCALE', 1) or 1)
    if bitpix == 16 and bzero == 32768 and bscale == 1:
        a = (a.astype(np.int32) + 32768).astype(np.uint16)
    elif bitpix == 8:
        a = a.astype(np.uint8)
    else:
        a = a.astype(np.float32) * bscale + bzero
        if bitpix > 0:
            a = np.clip(a, 0, 65535).astype(np.uint16)
    if nc == 3:
        a = np.ascontiguousarray(np.stack([a[2], a[1], a[0]], 2))   # RGB planes -> BGR
    elif nc > 1:
        a = a[0]
    # FITS rows run bottom-up by convention; most capture programs write them top-down
    # (ROWORDER = 'TOP-DOWN'), which is what we assume unless ROWORDER says otherwise
    if str(h.get('ROWORDER', 'TOP-DOWN')).strip().upper() == 'BOTTOM-UP':
        a = a[::-1]
    return np.ascontiguousarray(a)


def info(path):
    with open(path, 'rb') as f:
        h, _o = _header(f)
    out = {}
    bp = str(h.get('BAYERPAT', '')).strip().upper()
    out['bayer'] = bp if bp in ('RGGB', 'GRBG', 'GBRG', 'BGGR') else (
        None if int(h.get('NAXIS', 2)) == 3 else 'Mono')
    d = str(h.get('DATE-OBS', '')).strip()
    for fmt in ('%Y-%m-%dT%H:%M:%S.%f', '%Y-%m-%dT%H:%M:%S'):
        try:
            out['time'] = datetime.datetime.strptime(d[:26], fmt).replace(
                tzinfo=datetime.timezone.utc)      # DATE-OBS is UTC
            break
        except ValueError:
            pass
    if h.get('BITPIX') and int(h['BITPIX']) == 16:
        out['bit_depth'] = 16
    return out


def time(path):
    return info(path).get('time')
