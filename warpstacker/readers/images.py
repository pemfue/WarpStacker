# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""TIFF, PNG, JPEG, BMP via OpenCV (8 and 16 bit, mono or colour)."""
import cv2
import numpy as np

NAME = 'TIFF / PNG / JPEG / BMP'
EXTENSIONS = ('.tif', '.tiff', '.png', '.jpg', '.jpeg', '.bmp')


def read(path):
    a = cv2.imread(path, cv2.IMREAD_UNCHANGED | cv2.IMREAD_ANYDEPTH | cv2.IMREAD_ANYCOLOR)
    if a is None:
        # file names with non-ASCII characters on Windows: read the bytes ourselves
        buf = np.fromfile(path, np.uint8)
        a = cv2.imdecode(buf, cv2.IMREAD_UNCHANGED | cv2.IMREAD_ANYDEPTH | cv2.IMREAD_ANYCOLOR)
    if a is None:
        raise ValueError('cannot read %s' % path)
    if a.ndim == 3 and a.shape[2] == 4:          # drop alpha
        a = a[:, :, :3]
    if a.ndim == 3 and a.shape[2] == 1:
        a = a[:, :, 0]
    return a                                     # colour: BGR (OpenCV order)


def info(path):
    # a single channel image is taken as mono; raw Bayer TIFFs: choose the pattern by hand
    return {'bayer': 'Mono'}
