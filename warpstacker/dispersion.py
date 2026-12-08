# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""
Correction of atmospheric dispersion (lateral shift of the red and blue channel against green).

Measurement: windowed phase correlation of the high-pass filtered, contrast normalised channels
(brightness and colour differences between the channels do not matter), sub-pixel accurate to
~0.02 px by a matrix-multiply DFT upsampling of the correlation peak.
Correction: Fourier shift of the red and blue channel (exact interpolation for the oversampled
stack, no blur from resizing up and down as in PSS), reflected border padding.
"""
import numpy as np
import cv2


def _prep(ch, mask_win):
    c = ch.astype(np.float64)
    hp = cv2.GaussianBlur(c, (0, 0), 0.8) - cv2.GaussianBlur(c, (0, 0), 6.)
    hp *= mask_win
    s = hp.std()
    return hp / s if s > 0 else hp


def _upsampled_dft(data, up, region, offsets):
    """DFT of `data` (frequency domain) on a small region around offsets, upsampled by `up`."""
    ny, nx = data.shape
    ry, rx = region
    oy, ox = offsets
    kx = np.exp((-2j * np.pi / (nx * up)) *
                (np.fft.ifftshift(np.arange(nx))[:, None] - nx // 2) *
                (np.arange(rx)[None, :] - ox))
    ky = np.exp((-2j * np.pi / (ny * up)) *
                (np.arange(ry)[:, None] - oy) *
                (np.fft.ifftshift(np.arange(ny))[None, :] - ny // 2))
    return ky @ data @ kx


def measure_shift(ref, img, up=50):
    """Shift (dy, dx) such that img(x) ~ ref(x - shift), i.e. img is ref moved by shift."""
    F = np.fft.fft2(ref) * np.conj(np.fft.fft2(img))
    F /= np.abs(F) ** 0.5 + 1e-12            # partial whitening
    c = np.fft.ifft2(F).real
    py, px = np.unravel_index(int(np.argmax(c)), c.shape)
    h, w = c.shape
    sy = py - h if py > h // 2 else py
    sx = px - w if px > w // 2 else px
    # refine
    reg = int(np.ceil(up * 1.5))
    dft = np.ceil(reg / 2.)
    off = (dft - sy * up, dft - sx * up)
    cc = _upsampled_dft(np.conj(F), up, (reg, reg), off).conj().real
    my, mx = np.unravel_index(int(np.argmax(cc)), cc.shape)
    sy = sy + (my - dft) / up
    sx = sx + (mx - dft) / up
    return -sy, -sx


def fourier_shift(ch, dy, dx, pad=32):
    """out(x) = ch(x - d) with exact (band-limited) interpolation."""
    p = cv2.copyMakeBorder(ch.astype(np.float64), pad, pad, pad, pad, cv2.BORDER_REFLECT)
    h, w = p.shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    F = np.fft.rfft2(p) * np.exp(-2j * np.pi * (fy * dy + fx * dx))
    out = np.fft.irfft2(F, s=(h, w))[pad:-pad, pad:-pad]
    return out.astype(np.float32)


def correct(img, box=None, max_shift=8.):
    """img: float BGR stack. box: (y0, y1, x0, x1) object box for the measurement (None = all).
    Returns corrected image, shift_red (dy, dx), shift_blue (dy, dx) as found in the input
    (i.e. the correction applied is the negative)."""
    if img.ndim != 3:
        return img, (0., 0.), (0., 0.)
    H, W = img.shape[:2]
    y0, y1, x0, x1 = box if box is not None else (0, H, 0, W)
    sub = img[y0:y1, x0:x1]
    h, w = sub.shape[:2]
    win = np.outer(np.hanning(h), np.hanning(w))
    g = _prep(sub[..., 1], win)
    out = img.copy()
    res = []
    for c in (2, 0):           # red, blue (BGR order)
        s = measure_shift(g, _prep(sub[..., c], win))
        if abs(s[0]) > max_shift or abs(s[1]) > max_shift:
            s = (0., 0.)
        out[..., c] = fourier_shift(img[..., c], -s[0], -s[1])
        res.append(s)
    return out, res[0], res[1]
