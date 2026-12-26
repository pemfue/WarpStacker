# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""
Moons and moon shadows in front of Jupiter's disk while the planet is derotated.

A moon or its shadow crosses the disk at another speed than the clouds. In the derotated frames
it therefore moves and is stretched in the stack. Its track is known from the ephemeris
(galilean.py), so clouds and spot can be separated: every (derotated) frame k is

    frame_k(x) = C(x) + S(y_k(x) - P_k)

C = clouds at the reference time, S = brightness change by the spot around its centre,
y_k(x) = place in the frame that is shown at x (derotation), P_k = place of the spot in the frame.
C and S follow by least squares from the mean images of a few time bins; no frame has to be left
out. The result is C(x) + S(x - P_ref): sharp clouds and a sharp spot where it was at the
reference time. The motion comes from the ephemeris; a constant offset (geometry, clock) does no
harm, because S is free to lie beside its centre.
"""
import math

import cv2
import numpy as np

MIN_MOTION = 1.5            # px (full res): less motion relative to the clouds needs no treatment
BIN_MOTION = 0.7            # px (full res): motion relative to the clouds within one time bin
MAX_BINS = 40
RHO_MAX = 0.93              # spot counts as "in front of the disk" up to this distance (disk = 1)


def orientation(geom, sign, north):
    """Unit vectors in the image: X (cloud motion on the front side) and Y (north pole).
    north = +1: the end +a of the axis is north, -1: the other end."""
    return geom.e * sign, geom.a * north


class Disk:
    """True outline of the planet for the calculated places. The measured one (steepest edge) is too
    small, because the brightness falls towards the limb, and it is shifted away from the evening
    side, which fades out dark (phase up to 11 deg). Together up to 5 px at 117 px radius: a shadow
    near the evening limb was not recognised (0.20.1). Factors from calculated disks with the light
    of the clouds (Minnaert 0.9 - 1) and the usual blur; checked with Peter's videos of 2026-12-17."""

    def __init__(self, geom, sign, sun):
        self.e, self.a = geom.e, geom.a
        self.re, self.ra = geom.re * 1.03, geom.ra * 1.03
        d = geom.re * 0.14 * sun * sign
        self.cx, self.cy = geom.cx + d * geom.e[0], geom.cy + d * geom.e[1]


def rho(X, Y, geom):
    return math.hypot(X, Y * geom.re / geom.ra)


class Spot:
    """One moon or shadow: place P (full res px, x / y) and visibility for every frame."""

    def __init__(self, name, kind, r):
        self.name, self.kind, self.r = name, kind, r
        self.P = self.on = self.edge = None
        self.P_ref, self.on_ref = None, False

    def track(self, tt, xyz, times, geom, ev, nv, off=(0., 0.)):
        """tt: times of the calculated places xyz (rows X, Y, Z or None)."""
        ok = np.array([v is not None for v in xyz])
        good = np.nonzero(ok)[0]
        X = np.interp(times, tt[good], [xyz[j][0] for j in good])
        Y = np.interp(times, tt[good], [xyz[j][1] for j in good])
        there = (times >= tt[good[0]] - 1e-6) & (times <= tt[good[-1]] + 1e-6)
        px = geom.cx + geom.re * (X * ev[0] + Y * nv[0]) + off[0]
        py = geom.cy + geom.re * (X * ev[1] + Y * nv[1]) + off[1]
        q = np.hypot(X, Y * geom.re / geom.ra)
        return np.stack([px, py], -1), there & (q < RHO_MAX), \
            there & (q >= RHO_MAX) & (q < 1. + 3. * self.r / geom.re + 0.1)


def cloud_place(P, delta, geom, shape):
    """Place in the derotated image where the point P of the frame ends up."""
    if delta == 0.:
        return np.array(P, np.float64)
    ox, oy = geom.offsets(shape, delta)
    q = np.array(P, np.float64)
    for _u in range(12):
        j = np.float32([[q[0]]]), np.float32([[q[1]]])
        d = np.array([float(cv2.remap(o, j[0], j[1], cv2.INTER_LINEAR,
                                      borderMode=cv2.BORDER_REPLICATE)[0, 0]) for o in (ox, oy)])
        q = np.asarray(P) - d
    return q


def sample(S, ax, ay):
    """Spot image S (centre in the middle) at the places (ax, ay) relative to the spot."""
    c = (S.shape[0] - 1) / 2.
    return cv2.remap(S, np.asarray(ax + c, np.float32), np.asarray(ay + c, np.float32),
                     cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=0)


class _Interp:
    """Cubic interpolation of a spot image at given places, with its exact transpose."""

    def __init__(self, ax, ay, n):
        self.n, self.shape = n, ax.shape
        c = (n - 1) / 2.
        x, y = ax.ravel() + c, ay.ravel() + c
        self.sel = np.nonzero((x > 1) & (x < n - 2.001) & (y > 1) & (y < n - 2.001))[0]
        x, y = x[self.sel], y[self.sel]
        x0, y0 = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)

        def wt(f):                                      # Catmull-Rom
            return [((-0.5 * f + 1.) * f - 0.5) * f, (1.5 * f - 2.5) * f * f + 1.,
                    ((-1.5 * f + 2.) * f + 0.5) * f, (0.5 * f - 0.5) * f * f]
        wx, wy = wt(x - x0), wt(y - y0)
        self.idx = [(y0 + j - 1) * n + x0 + i - 1 for j in range(4) for i in range(4)]
        self.w = [wy[j] * wx[i] for j in range(4) for i in range(4)]

    def fwd(self, S):
        out = np.zeros(self.shape[0] * self.shape[1])
        s = S.ravel()
        out[self.sel] = sum(w * s[i] for w, i in zip(self.w, self.idx))
        return out.reshape(self.shape)

    def adj(self, E):
        e = E.ravel()[self.sel]
        out = np.zeros(self.n * self.n)
        for w, i in zip(self.w, self.idx):
            out += np.bincount(i, weights=w * e, minlength=self.n * self.n)
        return out.reshape(self.n, self.n)


def separate(I, W, places, radii, iters=40, ridge=1e-3):
    """Least squares separation of clouds and spots.
    I, W: mean images and weights of the bins (K, h, w); places[j][k] = (ax, ay) of spot j in bin
    k (None: not there); radii[j]: radius of the spot image. Returns C and the list of S."""
    K = len(I)
    I = np.asarray(I, np.float64)
    W = np.asarray(W, np.float64)
    ws = np.maximum(W.sum(0), 1e-9)
    J = len(places)
    n = [2 * int(math.ceil(r)) + 5 for r in radii]
    T = [[None if places[j][k] is None else _Interp(places[j][k][0], places[j][k][1], n[j])
          for k in range(K)] for j in range(J)]
    win, reg, taper = [], [], []
    lam = ridge * float(np.percentile(ws, 90))
    for j in range(J):
        c = (n[j] - 1) / 2.
        yy, xx = np.mgrid[0:n[j], 0:n[j]]
        r = np.hypot(xx - c, yy - c) / radii[j]
        fall = lambda a, b: 0.5 + 0.5 * np.cos(np.pi * np.clip((r - a) / (b - a), 0., 1.))
        win.append(fall(0.8, 1.))
        # smooth end of the result: the fit undoes a falloff in win as far as it can and then stops
        # abruptly, which left a faint circle after sharpening (0.19.5)
        taper.append(fall(0.35, 0.95))
        reg.append(lam * (1. + 100. * np.clip((r - 0.5) / 0.5, 0., 1.) ** 2))

    def fwd(S):
        out = np.zeros_like(I)
        for j in range(J):
            for k in range(K):
                if T[j][k] is not None:
                    out[k] += T[j][k].fwd(win[j] * S[j])
        return out

    def back(E):                                # clouds eliminated, then transpose
        E = E - (W * E).sum(0) / ws
        E = W * E
        return [win[j] * sum((T[j][k].adj(E[k]) for k in range(K) if T[j][k] is not None),
                             np.zeros((n[j], n[j]))) for j in range(J)]

    dot = lambda a, b: sum(float((x * y).sum()) for x, y in zip(a, b))
    S = [np.zeros((m, m)) for m in n]
    r = back(I)
    p = [x.copy() for x in r]
    rr = r0 = dot(r, r)
    for _u in range(iters):
        if rr <= 1e-10 * r0 or rr == 0.:
            break
        q = [a + g * b for a, g, b in zip(back(fwd(p)), reg, p)]
        al = rr / max(dot(p, q), 1e-300)
        S = [a + al * b for a, b in zip(S, p)]
        r = [a - al * b for a, b in zip(r, q)]
        rn = dot(r, r)
        p = [a + rn / rr * b for a, b in zip(r, p)]
        rr = rn
    S = [t * s for t, s in zip(taper, S)]      # what is taken away here stays in the clouds
    C = (W * (I - fwd(S))).sum(0) / ws
    return C.astype(np.float32), [(w * s).astype(np.float32) for w, s in zip(win, S)]


def find(sample_times, t_abs0, geom, sign, north):
    """Moons and shadows that are in front of the disk at some of the sample times (relative
    seconds, t_abs0 = UTC of time 0): list of (name, kind, r, xyz per sample time)."""
    from .galilean import positions
    pos = [positions(t_abs0 + float(t)) for t in sample_times]
    out = []
    for key in sorted({k for p in pos for k in p}):
        xyz = [p.get(key) for p in pos]
        if any(v is not None and rho(v[0], v[1], geom) < RHO_MAX for v in xyz):
            r = next(v[3] for v in xyz if v is not None)
            out.append((key[0], key[1], r, [None if v is None else v[:3] for v in xyz]))
    return out


def contrast(frames, places, r, geom, search):
    """How clearly does a small spot stand out at the calculated places? frames: mean images in
    frame coordinates (not derotated), places: its position (x, y) in each of them. The images
    are averaged on the moving place; returns (strength in units of the scatter of the disk,
    offset x, y). Negative = darker than the surroundings."""
    s = max(r, 1.5)
    n = int(math.ceil(search + 4 * s)) + 2
    size = 2 * n + 1
    acc = np.zeros((size, size), np.float32)
    band = []
    for img, (x, y) in zip(frames, places):
        d = cv2.GaussianBlur(img, (0, 0), 0.6 * s) - cv2.GaussianBlur(img, (0, 0), 2. * s)
        acc += cv2.getRectSubPix(d, (size, size), (float(x), float(y)))
        # scatter of the same quantity along the belts, on both sides of the spot
        for f in np.arange(-0.6, 0.601, 0.02):
            qx, qy = x + f * geom.re * geom.e[0], y + f * geom.re * geom.e[1]
            u = ((qx - geom.cx) * geom.e[0] + (qy - geom.cy) * geom.e[1]) / geom.re
            v = ((qx - geom.cx) * geom.a[0] + (qy - geom.cy) * geom.a[1]) / geom.ra
            if abs(f) * geom.re > search + 4 * s and math.hypot(u, v) < 0.85:
                band.append(float(cv2.getRectSubPix(d, (1, 1), (float(qx), float(qy)))[0, 0]))
    acc /= max(len(frames), 1)
    if len(band) < 10:
        return 0., 0., 0.
    med = float(np.median(band))
    sd = 1.4826 * float(np.median(np.abs(np.array(band) - med))) + 1e-3 * float(np.max(np.abs(acc))) + 1e-9
    yy, xx = np.mgrid[-n:n + 1, -n:n + 1]
    a = np.where(np.hypot(xx, yy) <= search, acc - med, 0.)
    iy, ix = np.unravel_index(int(np.argmax(np.abs(a))), a.shape)
    z = float(a[iy, ix]) / sd

    def sub(m, c, p):
        den = m - 2 * c + p
        return float(np.clip(0.5 * (m - p) / den, -0.5, 0.5)) if den != 0 else 0.
    return z, ix - n + sub(acc[iy, ix - 1], acc[iy, ix], acc[iy, ix + 1]), \
        iy - n + sub(acc[iy - 1, ix], acc[iy, ix], acc[iy + 1, ix])


def boxes(spots, idx, q_of, radii, shape):
    """Image parts (derotated canvas) touched by the spots; overlapping ones are joined.
    q_of(spot) -> places (n, 2) in the derotated canvas. Returns [(y0, y1, x0, x1), [spots]]."""
    H, W = shape
    out = []
    for j, s in enumerate(spots):
        q = q_of(s)
        m = radii[j] + 4
        out.append([[max(int(q[:, 1].min() - m), 0), min(int(q[:, 1].max() + m) + 2, H),
                     max(int(q[:, 0].min() - m), 0), min(int(q[:, 0].max() + m) + 2, W)], [j]])
    joined = True
    while joined:
        joined = False
        for a in range(len(out)):
            for b in range(a + 1, len(out)):
                A, B = out[a][0], out[b][0]
                if A[0] < B[1] and B[0] < A[1] and A[2] < B[3] and B[2] < A[3]:
                    out[a] = [[min(A[0], B[0]), max(A[1], B[1]), min(A[2], B[2]), max(A[3], B[3])],
                              out[a][1] + out[b][1]]
                    del out[b]
                    joined = True
                    break
            if joined:
                break
    return [(tuple(b), js) for b, js in out if b[1] > b[0] and b[3] > b[2]]
