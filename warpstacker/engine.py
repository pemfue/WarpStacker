# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""
WarpStacker engine: lucky imaging stacker with a dense warp field (no alignment point boxes).

Pipeline
 1. Analyse (parallel): every frame -> sharpness, brightness, small thumbnail, sharpness tile map.
 2. Global alignment (parallel): thumbnails are registered against the best frame with a
    windowed, partially whitened phase correlation. This finds big jumps (wind) anywhere in the
    field; frames with too little overlap or bad correlation are rejected.
 3. Frame selection: best X % globally, or (option) per image region.
 4. Reference: mean of the best frames, finely aligned (half resolution, mono).
 5. Stacking (parallel): each frame is debayered, de-warped with a dense DIS optical flow field
    against the reference (subpixel, per pixel) and accumulated with per-pixel weights.
    Pixels covered by fewer frames are normalised; the result is cropped to the well covered area.
"""
import math
import mmap
import multiprocessing as mp
import shutil
import threading
import os
import time

import cv2
import numpy as np

from .video import open_video, MultiVideo, frame_times
from .i18n import _

# OpenCV names its Bayer codes after the 2nd row / 2nd column of the pattern. For a sensor whose
# top-left 2x2 block is R G / G B (RGGB) the correct BGR conversion is therefore "BayerBG2BGR".
# (v0.1-0.6 used "BayerRG2BGR": red and blue were swapped, Jupiter's belts came out blue.)
CV_BAYER = {'RGGB': 'BG', 'GRBG': 'GB', 'GBRG': 'GR', 'BGGR': 'RG'}
BAYER_CODES = {k: getattr(cv2, 'COLOR_Bayer%s2BGR' % v) for k, v in CV_BAYER.items()}
DEBAYER_SUFFIX = {'Bilinear': '', 'VNG': '_VNG', 'Edge aware': '_EA'}

THUMB_SIZE = 320          # max side of the thumbnails used for the global alignment
ROT_MIN_MATCH = 0.25      # rotation between videos: minimum correlation of the turned image
ROT_MIN_GAIN = 0.10       # ... and, for upside down, minimum gain over the unturned image
PLANET_AREA_RATIO = 1.3   # combine planets: disk area may differ at most this factor (same object)
PLANET_SHAPE_DIST = 0.2   # ... and the outline (cv2.matchShapes I1: rings, Venus phase) at most this
FOREIGN_MAX_MATCH = 0.45  # combine: best cross correlation below this = other region -> stop
FLIP_FRAMES = 4           # surface: frames per video for the rotation test
FLIP_MIN_MATCH = 0.45     # surface: cross correlation (NCC, high-pass thumbnails) for a decision 0/180 deg
FLIP_MIN_GAIN = 0.2       # ... and, for more than 90 degrees, this margin over the unturned video
ROT_MIN_ANGLE = 1.0       # surface: smaller turns are left to the warp


# derotation: brightness structures larger than this (sigma, fraction of the equatorial radius)
# are taken from the reference before the flow is computed (shading does not rotate)
DEROT_SHADE = 0.14
# ... from nothing to fully between these cosines of the emission angle (r = 0.89 to 0.66)
DEROT_SHADE_MU = (0.45, 0.75)


class _Track:
    """Moon position (full res canvas px) as polynomial of the frame index."""

    def __init__(self, px, py):
        self.px, self.py = np.asarray(px), np.asarray(py)

    def __call__(self, i):
        return np.array([np.polyval(self.px, i), np.polyval(self.py, i)])


def _glow_model(img, cx, cy, r_in, arc=16.):
    """Smooth glow of the planet (and rings) around (cx, cy): median along circles over an arc
    of `arc` px. A moon is much smaller than the arc and drops out, the glow (smooth along the
    limb) stays. Used to find faint moons close to the planet."""
    h, w = img.shape
    rmax = int(math.hypot(max(cx, w - cx), max(cy, h - cy))) + 2
    na = 1440
    flags = cv2.WARP_POLAR_LINEAR + cv2.INTER_LINEAR
    pol = cv2.warpPolar(img.astype(np.float32), (rmax, na), (cx, cy), rmax, flags)
    bgp = pol.copy()
    r = np.arange(rmax)
    win = np.clip((np.round(arc / np.maximum(2 * np.pi * r / na, 1e-3)).astype(int)) | 1, 3, 151)
    for wv in np.unique(win[r >= r_in]):
        cols = np.nonzero((win == wv) & (r >= r_in))[0]
        sub = pol[:, cols]
        k = wv // 2
        pad = np.concatenate([sub[-k:], sub, sub[:k]], 0)
        sw = np.lib.stride_tricks.sliding_window_view(pad, wv, axis=0)
        bgp[:, cols] = np.median(sw, axis=-1)
    return cv2.warpPolar(bgp, (w, h), (cx, cy), rmax, flags + cv2.WARP_INVERSE_MAP)


LOG_RED = ('ERROR:', 'FEHLER:', 'WARNING:', 'WARNUNG:', 'AVISO:')
LOG_ORANGE = ('Note:', 'Hinweis:', 'Nota:')
LOG_ANSI = {'#d00000': 31, '#c06000': 33, '#2f7fd8': 34, '#1a9070': 36}     # GUI -> terminal colour


def mode_line(mode):
    """Log line with the mode ('planet' or surface)."""
    return _('Mode: %s') % (_('Planet') if mode == 'planet' else _('Moon / surface'))


def log_colour(line):
    """Colour for a log line (GUI and terminal): errors / warnings red, notes orange, the mode
    blue (planet) or green (Moon / surface), else None."""
    t = line.lstrip()
    if t.startswith(LOG_RED):
        return '#d00000'
    if t.startswith(LOG_ORANGE):
        return '#c06000'
    if t == mode_line('planet'):
        return '#2f7fd8'
    if t == mode_line('surface'):
        return '#1a9070'
    return None


class VideoMismatch(Exception):
    """Combined videos do not show the same region (stacking is stopped)."""


class Cancelled(Exception):
    pass


class Params:
    def __init__(self, **kw):
        self.mode = 'surface'            # 'planet' or 'surface'
        self.bayer = 'auto'              # 'auto' (from the file), 'RGGB', 'GRBG', 'GBRG', 'BGGR', 'Mono'
        self.debayer = 'Bilinear'
        self.select_percent = 50.
        self.local_selection = True      # select best frames per image region
        self.tile = 0                    # region size (full res px) for local selection,
                                         # 0 = automatic (64 px)
        self.normalize = True            # brightness normalisation
        self.noise_free_rank = True      # rank by sharpness minus its noise part (0.18.7)
        self.light_weight = True         # weight frames by their light (thin clouds) (0.18.7)
        self.ref_frames = 0              # 0 = automatic
        self.min_overlap = 0.6           # minimum overlap with the reference (fraction)
        self.min_coverage = 0.7          # crop: keep pixels covered by this fraction of frames
        self.flow_smooth = 3.0           # sigma (full res px) for smoothing the warp field
        self.flow_patch = 16             # DIS patch size (full res px)
        self.flow_scale = 2              # flow computed at 1/flow_scale resolution (2 or 4)
        self.flow_preset = 'medium'      # DIS preset: 'fast' or 'medium'
        self.processes = 0               # 0 = number of cores
        self.object_margin = 24          # planet mode: margin around the object box
        self.fix_defects = True          # detect and remove hot / cold sensor pixels
        self.ref_first_video = True      # several videos: reference only from the first one
        self.two_pass = False            # 2nd pass: reference = warp corrected stack of pass 1
        self.dispersion = True           # correct atmospheric dispersion (R/B against G)
        self.common_overlap = False      # crop to the area covered by ALL frames (like PSS)
        self.bin2 = False                # 2x2 binning of every frame (oversampled recordings)
        self.track_moons = True          # planet mode: follow moons moving through the field
        self.derotate = 'off'            # 'off', 'Jupiter', 'Saturn', 'Mars' (planet mode)
        self.derot_axis = None           # polar axis angle in degrees (None = automatic)
        self.derot_sign = 0              # clouds move in the image: 0 automatic, +1 right, -1 left
        self.derot_tilt = None           # tilt of the axis towards us in degrees, > 0 = upper
                                         # pole visible (None = automatic: ephemeris + test)
        self.impact_check = False        # search all frames for impact flashes (planet, Moon)
        self.impact_sigma = 7.0          # detection threshold in sigma
        self.calib_dark = ''             # dark / bias: image, video or folder ('' = none)
        self.calib_flat = ''             # flat: image, video or folder ('' = none)
        self.calib_dark_mode = 'offset'  # 'offset': subtract the median only, 'dark': per pixel
        self.rgb = False                 # one video per filter: R, G, B -> colour image (rgb.py)
        self.ref_time = None             # derotation: fixed reference time in seconds after the
                                         # first frame (may lie outside the recording), None = auto
        self.prepare_only = False        # stop after the reference (rgb.py: common geometry)
        for k, v in kw.items():
            if not hasattr(self, k):
                raise KeyError(k)
            setattr(self, k, v)


# ---------------------------------------------------------------------------------------------
# Helpers (used in worker processes)
# ---------------------------------------------------------------------------------------------
_G = {}      # globals of the worker processes (inherited via fork)


def _half_mono(raw, bayer):
    """Mono image at half resolution (2x2 binning of the Bayer mosaic), float32."""
    r = raw.astype(np.float32)
    if r.ndim == 3:
        r = r.mean(2)
    h, w = r.shape
    h -= h & 1
    w -= w & 1
    r = r[:h, :w]
    return (r[0::2, 0::2] + r[0::2, 1::2] + r[1::2, 0::2] + r[1::2, 1::2]) * 0.25


def _canon(m, i):
    """Half res mono of frame i in the orientation of the first video (camera turned between
    the videos, e.g. after a meridian flip): canon(p) = frame(C + R (p - C))."""
    rot = _G.get('rot')
    if rot is None or rot[i] == 0.:
        return m
    h, w = m.shape
    c, s = math.cos(float(rot[i])), math.sin(float(rot[i]))
    cx, cy = (w - 1) / 2., (h - 1) / 2.
    M = np.float32([[c, -s, cx - c * cx + s * cy], [s, c, cy - s * cx - c * cy]])
    return cv2.warpAffine(m, M, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_REPLICATE)


def resolve_bayer(video, bayer, path):
    """Bayer pattern to use. bayer 'auto': from the SER header, else from the ASIAir settings
    file (video.avi.txt), else RGGB. Returns (pattern, source text or None, note or None)."""
    from .video import read_sidecar
    hb = getattr(video, 'header_bayer', None)
    try:
        sc = read_sidecar(path)
    except Exception:
        sc = None
    sb = sc.get('bayer') if sc else None
    if getattr(video, 'color', False):          # frames are already in colour
        return (bayer if bayer != 'auto' else 'RGGB'), None, None
    if bayer != 'auto':
        known = hb or sb
        if known and known != bayer:
            src = _('the file header') if hb else sc['file']
            return bayer, None, _('Note: according to %s the Bayer pattern is %s, set is %s') \
                % (src, known, bayer)
        return bayer, None, None
    if hb:
        return hb, _('from the file header'), None
    if sb:
        return sb, _('from %s') % sc['file'], None
    return 'RGGB', _('not stored in the file, default'), None


def _debayer(raw, p):
    if raw.ndim == 3 or p.bayer == 'Mono':
        return raw.astype(np.float32)
    suffix = DEBAYER_SUFFIX.get(p.debayer, '')
    if suffix == '_VNG' and raw.dtype != np.uint8:
        suffix = '_EA'                     # VNG only supports 8 bit in OpenCV
    code = getattr(cv2, 'COLOR_Bayer%s2BGR%s' % (CV_BAYER[p.bayer], suffix))
    return cv2.cvtColor(raw, code).astype(np.float32)


def _tukey(shape, frac=0.15):
    def w1(n):
        w = np.ones(n, np.float32)
        m = max(int(n * frac), 1)
        r = 0.5 * (1 - np.cos(np.pi * np.arange(m) / m))
        w[:m] = r
        w[-m:] = r[::-1]
        return w
    return np.outer(w1(shape[0]), w1(shape[1])).astype(np.float32)


def _shift_estimate(ref_f, img, win, whiten=0.6):
    """Displacement d (dy, dx) with img(x + d) ~ ref(x). ref_f = conj FFT of the windowed ref."""
    b = (img - img.mean()) * win
    F = np.fft.rfft2(b) * ref_f
    F /= np.abs(F) ** whiten + 1e-9
    c = np.fft.irfft2(F, s=img.shape)
    i = int(np.argmax(c))
    py, px = divmod(i, c.shape[1])
    h, w = c.shape

    def sub(cm, c0, cp):
        d = cm - 2 * c0 + cp
        return 0. if d >= 0 else 0.5 * (cm - cp) / d
    dy = py + sub(c[(py - 1) % h, px], c[py, px], c[(py + 1) % h, px])
    dx = px + sub(c[py, (px - 1) % w], c[py, px], c[py, (px + 1) % w])
    if dy > h / 2:
        dy -= h
    if dx > w / 2:
        dx -= w
    return dy, dx


def _ref_fft(ref, win):
    a = (ref - ref.mean()) * win
    return np.conj(np.fft.rfft2(a))


def _overlap_ncc(ref, img, dy, dx):
    """Normalised cross correlation of ref(x) and img(x + d) on the overlap; overlap fraction."""
    h, w = ref.shape
    iy, ix = int(round(dy)), int(round(dx))
    y0, y1 = max(0, -iy), min(h, h - iy)
    x0, x1 = max(0, -ix), min(w, w - ix)
    if y1 - y0 < 8 or x1 - x0 < 8:
        return 0., 0.
    a = ref[y0:y1, x0:x1]
    b = img[y0 + iy:y1 + iy, x0 + ix:x1 + ix]
    a = a - a.mean()
    b = b - b.mean()
    den = math.sqrt(float((a * a).sum()) * float((b * b).sum())) + 1e-9
    return float((a * b).sum()) / den, (y1 - y0) * (x1 - x0) / float(h * w)


def _noise_ratio():
    """Laplacian energy of white noise after the 1 px Gaussian of _sharpness_map relative to
    the Laplacian energy of the unsmoothed noise (to remove the noise part of the sharpness)."""
    n = np.random.default_rng(1).normal(0, 1, (256, 256)).astype(np.float32)
    a = cv2.Laplacian(cv2.GaussianBlur(n, (0, 0), 1.0), cv2.CV_32F)[4:-4, 4:-4]
    b = cv2.Laplacian(n, cv2.CV_32F)[4:-4, 4:-4]
    return float((a * a).mean() / (b * b).mean())


NOISE_RATIO = _noise_ratio()


def recommend_percent(q, qn, n_min=50):
    """Suggested percentage of best frames: the frames whose sharpness without the noise part
    reaches 80 % of the best 5 %, but at least n_min frames. None if not determinable."""
    qs = np.maximum(np.asarray(q, float) - np.asarray(qn, float), 0)
    qs = np.sort(qs[np.asarray(q) > 0])[::-1]
    n = len(qs)
    if n < 20:
        return None
    top = float(qs[:max(1, n // 20)].mean())
    if top <= 0:
        return None
    k = int((qs >= 0.8 * top).sum())
    k = max(k, min(n_min, n))
    pc = 100. * k / n
    return int(np.clip(5 * round(pc / 5.), 10, 100))


def _sharpness_map(m):
    """Brightness normalised Laplacian energy of a mono image (half res)."""
    s = cv2.GaussianBlur(m, (0, 0), 1.0)
    lap = cv2.Laplacian(s, cv2.CV_32F)
    return lap * lap, s


def _raw(i):
    """Raw frame i with defect (hot / cold) pixels replaced (and 2x2 binned if switched on)."""
    raw = _G['video'].frame(i)
    c = _G.get('calib')
    if c is not None:
        raw = c.apply(raw)
    d = _G.get('defects')
    if d is not None:
        ys, xs, ny, nx = d
        raw = raw.copy()
        raw[ys, xs] = np.median(raw[ny, nx], axis=1).astype(raw.dtype)
    b = _G.get('bin2')
    if b:
        raw = bin2(raw, b)
    return raw


def bin2(raw, bayer):
    """2x2 binning (mean, so the value range stays). Mono / colour frames: every 2x2 block
    becomes one pixel. Bayer mosaic: every 2x2 cell becomes one colour pixel (B, G, R; the two
    greens averaged), i.e. 'super pixel' debayering. Returns float32."""
    h, w = raw.shape[:2]
    r = raw[:h - (h & 1), :w - (w & 1)].astype(np.float32)
    if r.ndim == 3 or bayer == 'Mono':
        return (r[0::2, 0::2] + r[0::2, 1::2] + r[1::2, 0::2] + r[1::2, 1::2]) * 0.25
    pos = {c: [] for c in 'RGB'}
    for k, c in enumerate(bayer):
        pos[c].append(divmod(k, 2))
    out = np.empty((r.shape[0] // 2, r.shape[1] // 2, 3), np.float32)
    for ch, c in enumerate('BGR'):
        pl = [r[oy::2, ox::2] for oy, ox in pos[c]]
        out[..., ch] = pl[0] if len(pl) == 1 else (pl[0] + pl[1]) * 0.5
    return out


def find_defects(video, frames, bayer, log=lambda s: None, calib=None):
    """Hot / cold pixels: pixels that deviate from their same-colour neighbours consistently in
    the same direction in many frames spread over the video (the scene moves, defects do not).
    Returns (ys, xs, neighbour_ys, neighbour_xs) or None."""
    S = None
    P = None
    st = 1 if bayer == 'Mono' else 2
    for i in frames:
        r = video.frame(int(i))
        if calib is not None:
            r = calib.apply(r)
        if r.ndim == 3:
            return None
        r = r.astype(np.float32)
        res = np.empty_like(r)
        for oy in range(st):
            for ox in range(st):
                pl = np.ascontiguousarray(r[oy::st, ox::st])
                res[oy::st, ox::st] = pl - cv2.medianBlur(pl, 3)
        if S is None:
            S = res
            P = (res > 0).astype(np.float32)
        else:
            S += res
            P += res > 0
    n = len(frames)
    S /= n
    P /= n
    mad = float(np.median(np.abs(S - np.median(S)))) * 1.4826
    full = float(np.iinfo(video.dtype).max) if np.issubdtype(video.dtype, np.integer) else 255.
    thr = 8 * mad + 0.012 * full
    d = (np.abs(S) > thr) & ((P > 0.85) | (P < 0.15))
    ys, xs = np.nonzero(d)
    if len(ys) == 0:
        return None
    if len(ys) > 0.002 * S.size:
        # implausibly many: rather keep the strongest only
        k = int(0.002 * S.size)
        o = np.argsort(-np.abs(S[ys, xs]))[:k]
        ys, xs = ys[o], xs[o]
    h, w = S.shape
    off = [(-st, -st), (-st, 0), (-st, st), (0, -st), (0, st), (st, -st), (st, 0), (st, st)]
    ny = np.stack([ys + a for a, b in off], 1)
    nx = np.stack([xs + b for a, b in off], 1)
    # stay inside the image on the same colour
    ny = np.where(ny < 0, ny + 2 * st, ny)
    ny = np.where(ny >= h, ny - 2 * st, ny)
    nx = np.where(nx < 0, nx + 2 * st, nx)
    nx = np.where(nx >= w, nx - 2 * st, nx)
    hot = int((S[ys, xs] > 0).sum())
    log(_('Sensor defects: %d pixels corrected (%d hot, %d cold)') % (len(ys), hot, len(ys) - hot))
    return ys, xs, ny, nx


def _init_worker():
    cv2.setNumThreads(1)


# ---- stage 1: analysis ----------------------------------------------------------------------
def _analyse(i):
    v, p, tsz = _G['video'], _G['p'], _G['thumb_size']
    m = _canon(_half_mono(_raw(i), p.bayer), i)
    e, s = _sharpness_map(m)
    h, w = m.shape
    mean = float(m.mean())
    touch = False
    qn = 0.                              # noise part of q
    if p.mode == 'planet':
        thr = 0.25 * float(s.max())
        mask = s > thr
        # planet cut off by the frame edge (wind, drift): its hard cut edge looks sharp
        touch = bool(mask[:2].any() or mask[-2:].any() or mask[:, :2].any() or mask[:, -2:].any())
        if mask.sum() < 50:
            q = 0.
        else:
            # erode a little so the limb itself does not dominate
            mask = cv2.erode(mask.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
            b = float(s[mask].mean()) if mask.any() else 1.
            q = float(e[mask].mean()) / (b * b + 1e-6) if mask.any() else 0.
            if mask.any():
                l0 = cv2.Laplacian(m, cv2.CV_32F)
                qn = NOISE_RATIO * float((l0[mask] ** 2).mean()) / (b * b + 1e-6)
    else:
        by, bx = h // 20, w // 20
        b = float(s[by:h - by, bx:bx + w - 2 * bx].mean())
        q = float(e[by:h - by, bx:w - bx].mean()) / (b * b + 1e-6)
        l0 = cv2.Laplacian(m[by:h - by, bx:w - bx], cv2.CV_32F)
        qn = NOISE_RATIO * float((l0 * l0).mean()) / (b * b + 1e-6)
    # tile map (tile in full res px -> half res T/2)
    t2 = max(p.tile // 2, 4)
    # grid covers the whole frame (last row / column padded by reflection)
    gh, gw = -(-h // t2), -(-w // t2)
    if gh and gw:
        ep = cv2.copyMakeBorder(e, 0, gh * t2 - h, 0, gw * t2 - w, cv2.BORDER_REFLECT)
        sp = cv2.copyMakeBorder(s, 0, gh * t2 - h, 0, gw * t2 - w, cv2.BORDER_REFLECT)
        eb = cv2.resize(ep, (gw, gh), interpolation=cv2.INTER_AREA)
        sb = cv2.resize(sp, (gw, gh), interpolation=cv2.INTER_AREA)
        if p.noise_free_rank:
            # remove the noise part (0.18.7): noise counts as sharpness, so darker (noisier)
            # frames, e.g. behind thin clouds, were preferred. A tiny fraction of the raw value
            # is kept so that noise-only tiles (sky) still have a defined order (no ties).
            l0 = cv2.Laplacian(m, cv2.CV_32F)
            lp = cv2.copyMakeBorder(l0 * l0, 0, gh * t2 - h, 0, gw * t2 - w, cv2.BORDER_REFLECT)
            nb = NOISE_RATIO * cv2.resize(lp, (gw, gh), interpolation=cv2.INTER_AREA)
            eb = np.maximum(eb - nb, 1e-3 * eb)
        qmap = (eb / (sb * sb + 1e-2 * float(s.max()) ** 2 + 1e-6)).astype(np.float32)
    else:
        qmap = np.zeros((1, 1), np.float32)
    thumb = cv2.resize(m, tsz, interpolation=cv2.INTER_AREA)
    return i, q, mean, thumb.astype(np.float16), qmap, touch, qn


# ---- stage 2: global alignment of the thumbnails --------------------------------------------
def _planet_only(t):
    """Planet mode: keep only the planet (largest bright blob, softly masked) so that bright
    moons, which move relative to the planet, do not pull the alignment."""
    med = float(np.median(t))
    b = t - med
    m = (b > 0.1 * float(b.max())).astype(np.uint8)
    n, lab, st, _u = cv2.connectedComponentsWithStats(m)
    if n <= 1:
        return t
    m = (lab == 1 + int(np.argmax(st[1:, 4]))).astype(np.uint8)
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))).astype(np.float32)
    return med + b * cv2.GaussianBlur(m, (0, 0), 1.5)


def _align_thumb(i):
    ref, ref_f, win = _G['tref'], _G['tref_f'], _G['twin']
    t = cv2.GaussianBlur(_G['thumbs'][i].astype(np.float32), (0, 0), 1.0)
    dy, dx = _shift_estimate(ref_f, _planet_only(t) if _G['p'].mode == 'planet' else t, win)
    ncc, ov = _overlap_ncc(ref, t, dy, dx)
    # brightness gain on the overlap
    h, w = ref.shape
    iy, ix = int(round(dy)), int(round(dx))
    y0, y1 = max(0, -iy), min(h, h - iy)
    x0, x1 = max(0, -ix), min(w, w - ix)
    if y1 > y0 and x1 > x0:
        gain = float(ref[y0:y1, x0:x1].mean()) / (float(t[y0 + iy:y1 + iy, x0 + ix:x1 + ix].mean())
                                                  + 1e-6)
    else:
        gain = 1.
    return i, dy, dx, ncc, ov, gain


# ---- stage 4: fine alignment of reference frames (half res) ---------------------------------
def _shift_image(img, dy, dx, shape):
    """out(x) = img(x + d), invalid pixels 0, plus validity mask."""
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    flags = cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
    out = cv2.warpAffine(img, M, (shape[1], shape[0]), flags=flags,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    valid = cv2.warpAffine(np.ones(img.shape[:2], np.float32), M, (shape[1], shape[0]),
                           flags=flags, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    return out, valid


def _derot_half(img, valid, i, weighted=True):
    """Rotate the planet in a half res canvas image back to the reference time.
    weighted='split': unweighted image and valid plus the visibility weight map separately."""
    dr = _G.get('derot')
    if dr is None:
        return (img, valid, 1.) if weighted == 'split' else (img, valid)
    geom, deltas = dr
    delta = float(deltas[i])
    if delta == 0.:
        return (img, valid, 1.) if weighted == 'split' else (img, valid)
    return _derot_geom(img, valid, geom, delta, weighted and _G.get('derot_vis', True), weighted)


def _grid(h, w):
    """Pixel coordinate grids (cached per size)."""
    g = _G.get('_grid')
    if g is None or g[0].shape != (h, w):
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        g = _G['_grid'] = (yy, xx)
    return g


def _derot_geom(img, valid, geom, delta, vis, weighted):
    """_derot_half for a given geometry (full res canvas coordinates) and rotation delta.
    vis=False: pure geometry, no visibility weights (direction test)."""
    h, w = img.shape
    if vis:
        ox, oy, wt = geom.scaled(2.).offsets((h, w), delta, weights=True)
    else:                       # direction test: pure geometry, no visibility weights
        ox, oy = geom.scaled(2.).offsets((h, w), delta)
        wt = 1.
    yy, xx = _grid(h, w)
    mx, my = xx + ox, yy + oy
    # parts not visible (or only at a grazing angle) in this frame get no weight. The image is
    # weighted too: callers average with sum(img) / sum(valid) (an unweighted image here made
    # the reference too bright near the limb by 1/weight -> bright ring, flow pushed the limb out)
    out = cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    val = cv2.remap(valid, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    if weighted == 'split':
        return out, val, wt
    return out * wt, val * wt


def _spot_field(sp, i, ox, oy, scale, box, images):
    """Brightness change by the moons / shadows in front of the disk in the derotated frame i,
    for the box (y0, y1, x0, x1) at the resolution full / scale. ox, oy: derotation offsets."""
    from .transit import sample
    y0, y1, x0, x1 = box
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    if ox is not None:
        xx = xx + ox[y0:y1, x0:x1]
        yy = yy + oy[y0:y1, x0:x1]
    out = np.zeros(xx.shape, np.float32)
    f = 2. / scale                                  # images: half resolution
    for s, S in zip(sp['spots'], images):
        if s.on[i]:
            out += sample(S, (xx - s.P[i][0] / scale) / f, (yy - s.P[i][1] / scale) / f)
    return out


def _remove_spots(out, valid, i):
    """Take the moons / shadows out of a derotated half res frame (image times weight)."""
    sp = _G.get('spots')
    if sp is None:
        return out
    geom, deltas = _G['derot']
    h, w = out.shape
    ox = oy = None
    if float(deltas[i]) != 0.:
        ox, oy = geom.scaled(2.).offsets((h, w), float(deltas[i]))
    out = out.copy()
    for (y0, y1, x0, x1), _js in sp['boxes']:
        b = (y0 // 2, min((y1 + 1) // 2, h), x0 // 2, min((x1 + 1) // 2, w))
        sl = (slice(b[0], b[1]), slice(b[2], b[3]))
        out[sl] -= _spot_field(sp, i, ox, oy, 2., b, sp['half']) * valid[sl]
    return out


def _ref_frame(i):
    """Half-res mono of frame i in canvas coordinates, finely aligned to the coarse ref."""
    v, p = _G['video'], _G['p']
    d = _G['shifts'][i]            # full res (dy, dx) incl. canvas offset
    m = _canon(_half_mono(_raw(i), p.bayer), i) * _G['gains'][i]
    shape = _G['half_shape']
    out, valid = _shift_image(m, d[0] / 2, d[1] / 2, shape)
    cref = _G.get('coarse_ref')
    if cref is not None:
        # refine on the central part (valid area)
        win = _G['hwin']
        a = cv2.GaussianBlur(out, (0, 0), 1.5)
        fy, fx = _shift_estimate(_G['coarse_ref_f'], a * (valid > 0.99) + cref * (valid <= 0.99),
                                 win)
        if abs(fy) < 8 and abs(fx) < 8:
            out, valid = _shift_image(m, d[0] / 2 + fy, d[1] / 2 + fx, shape)
            out, valid = _derot_half(out, valid, i)
            return i, _remove_spots(out, valid, i), valid, (2 * fy, 2 * fx)
    out, valid = _derot_half(out, valid, i)
    return i, _remove_spots(out, valid, i), valid, (0., 0.)


def _moon_frame(i):
    """Frame i aligned to the canvas (half res): raw half res frame m, aligned frame a, point
    filtered difference D (None in the sample pass), search area mk, noise sd, shift d."""
    from . import impact
    g = _G['impact_moon']
    d = _G['shifts'][i]
    h, w = g['shape']
    m = _canon(_half_mono(_raw(i), _G['p'].bayer), i)
    M = np.float32([[1, 0, d[1] / 2], [0, 1, d[0] / 2]])
    fl = cv2.WARP_INVERSE_MAP
    a = cv2.warpAffine(m, M, (w, h), flags=cv2.INTER_LINEAR | fl, borderMode=cv2.BORDER_REPLICATE)
    D = impact.dog(a, g['fwhm'])
    if g.get('refD') is None:
        return m, a, D, None, None, d
    D -= g['refD']
    valid = cv2.warpAffine(np.ones(m.shape, np.uint8), M, (w, h), flags=cv2.INTER_NEAREST | fl,
                           borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    e = int(round(3 * g['fwhm'])) * 2 + 1
    valid = cv2.erode(valid, np.ones((e, e), np.uint8)) > 0
    mk = g['mask'] & valid
    sd = 1.
    if mk.any():
        v = D[mk]
        sd = max(1.4826 * float(np.median(np.abs(v[::max(1, v.size // 200000)]))), 1e-6)
    return m, a, D, mk, sd, d


def _impact_moon(i):
    """Moon mode: sample pass returns the filtered frame, the search pass the largest z and the
    candidates in the dark area."""
    from . import impact
    g = _G['impact_moon']
    m, a, D, mk, sd, d = _moon_frame(i)
    if mk is None:
        return i, D, a
    if not mk.any():
        return i, 0., (0., 0.), []
    z = D / (sd * g['nm'])
    z[~mk] = 0
    zm = float(z.max())
    yx = np.unravel_index(int(np.argmax(z)), z.shape)
    cands = []
    if zm >= g['thr_low']:
        lm = (z >= g['thr_low']) & (z == cv2.dilate(z, np.ones((5, 5), np.uint8)))
        ys, xs = np.nonzero(lm)
        o = np.argsort(-z[ys, xs])[:10]
        for y, x in zip(ys[o], xs[o]):
            fx, fy = x + d[1] / 2, y + d[0] / 2          # position in the half res frame
            cands.append(dict(x=float(x), y=float(y), z=float(z[y, x]), fx=float(2 * fx + 0.5),
                              fy=float(2 * fy + 0.5),
                              sharp=impact.peak_sharpness(m, fx, fy)))
    return i, zm, (float(yx[1]), float(yx[0])), cands


def _impact_moon_probe(i):
    """Moon mode: significance and brightness change at the event places in frame i."""
    g = _G['impact_moon']
    m, a, D, mk, sd, d = _moon_frame(i)
    out = []
    for x, y in g['probe']:
        x, y = int(round(x)), int(round(y))
        zz = D[max(y - 1, 0):y + 2, max(x - 1, 0):x + 2] / (sd * g['nm'][y, x])
        rf = g['refA'][max(y - 2, 0):y + 3, max(x - 2, 0):x + 3]
        aa = a[max(y - 2, 0):y + 3, max(x - 2, 0):x + 3]
        out.append((float(zz.max()), float((aa - rf).mean() / max(float(rf.mean()), 1.) * 100.)))
    return i, out


# ---- impact flashes: planet cut-outs of all frames -------------------------------------------
def _impact_crop(i):
    """Cut out the planet of frame i (half res, aligned with the global shift; with a reference
    also fine aligned by phase correlation) into the shared stack file."""
    x0, y0, S = _G['impact_box']
    d = _G['shifts'][i]
    m = _canon(_half_mono(_raw(i), _G['p'].bayer), i)
    # canvas(q) = frame(q + d / 2)  ->  crop(u) = frame(u + box + d / 2)
    tx, ty = x0 + d[1] / 2, y0 + d[0] / 2
    fl = cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
    crop = cv2.warpAffine(m, np.float32([[1, 0, tx], [0, 1, ty]]), (S, S), flags=fl,
                          borderMode=cv2.BORDER_REPLICATE)
    ref = _G.get('impact_ref')
    if ref is not None:
        (fx, fy), _r = cv2.phaseCorrelate(ref, crop, _G['impact_win'])
        if abs(fx) < 0.1 * S and abs(fy) < 0.1 * S:
            crop = cv2.warpAffine(m, np.float32([[1, 0, tx + fx], [0, 1, ty + fy]]), (S, S),
                                  flags=fl, borderMode=cv2.BORDER_REPLICATE)
    key = (_G['impact_path'], os.getpid())
    st = _G.get('impact_mm')
    if st is None or st[0] != key:
        st = (key, np.load(_G['impact_path'], mmap_mode='r+'))
        _G['impact_mm'] = st
    st[1][_G['impact_row'][i]] = crop
    return i


# ---- moons: mean images of time segments ----------------------------------------------------
MOON_MIN_FRAMES = 30                # fewer selected frames: no moon search


def _looks_like_planet(ref):
    """Small bright object that does not touch the image border, dark sky around it."""
    b = cv2.GaussianBlur(ref.astype(np.float32), (0, 0), 2.)
    lo, hi = np.percentile(b, (1., 99.9))
    lit = b > lo + 0.25 * (hi - lo)
    border = np.concatenate([lit[0], lit[-1], lit[:, 0], lit[:, -1]])
    return bool(hi > lo and lit.mean() < 0.3 and border.mean() < 0.01)


def _ring_arms(rb, planet, r):
    """Thin faint ring (Saturn nearly edge-on): narrow bright arms attached to the planet, below
    the threshold of the planet mask. Structure on the ring was taken for moons (0.18.17).
    rb = smoothed image without sky, planet = planet mask, r = planet radius (px of rb).
    Returns the mask of the arms (uint8) or None."""
    n, lab, _st, _c = cv2.connectedComponentsWithStats((rb > 0.03 * float(rb.max())).astype(np.uint8))
    hit = lab[planet > 0]
    if n < 2 or not hit.size or hit.max() == 0:
        return None
    body = (lab == np.bincount(hit[hit > 0]).argmax()).astype(np.uint8)
    # opening: the planet with its glow stays, everything narrower than about the radius goes
    k = max(int(round(0.5 * r)), 3) * 2 + 1
    core = cv2.morphologyEx(body, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    rest = body & (core == 0)
    n, lab, st, _c = cv2.connectedComponentsWithStats(rest)
    arms = np.zeros_like(rest)
    for j in range(1, n):
        # long and narrow; a moon touching the glow of the limb is short
        (_p, wh, _a) = cv2.minAreaRect(np.argwhere(lab == j).astype(np.float32))
        if max(wh) > 0.5 * r and max(wh) > 2. * min(wh):
            arms[lab == j] = 1
    return arms if arms.any() else None


def _tick():
    """One more frame done, for the progress bar of _pool_map(frames=...)."""
    c = _G.get('tick')
    if c is not None:
        with c.get_lock():
            c.value += 1


def _transit_mean(a):
    """Mean image of the frames of one time bin: k, derotated image, weight, not derotated."""
    k, indices = a
    shape = _G['half_shape']
    acc, wa, acc0, wa0 = (np.zeros(shape, np.float32) for _u in range(4))
    for i in indices:
        d = _G['shifts'][i]
        m = _canon(_half_mono(_raw(i), _G['p'].bayer), i) * _G['gains'][i]
        out, valid = _shift_image(m, d[0] / 2, d[1] / 2, shape)
        acc0 += out
        wa0 += valid
        out, valid = _derot_half(out, valid, i)
        acc += out
        wa += valid
        _tick()
    return k, acc / np.maximum(wa, 1e-3), wa, acc0 / np.maximum(wa0, 1e-3)


def _segment_mean(indices):
    p = _G['p']
    shape = _G['half_shape']
    acc = np.zeros(shape, np.float32)
    wa = np.zeros(shape, np.float32)
    for i in indices:
        d = _G['shifts'][i]
        m = _canon(_half_mono(_raw(i), p.bayer), i) * _G['gains'][i]
        out, valid = _shift_image(m, d[0] / 2, d[1] / 2, shape)
        out, valid = _derot_half(out, valid, i)
        acc += out
        wa += valid
        _tick()
    tt = _G.get('times')
    tm = float(np.mean(tt[np.asarray(indices)])) if tt is not None else float(np.mean(indices))
    return acc / np.maximum(wa, 1e-3), tm, wa / max(len(indices), 1)


def _segment_combos(indices):
    """Direction test of the derotation: the frames are read and shifted ONCE and derotated
    with every combination (direction x tilt) in _G['derot_combos']; returns the sums per
    combination (0.18.1: before, every combination read all frames again)."""
    p = _G['p']
    shape = _G['half_shape']
    combos = _G['derot_combos']
    acc = [np.zeros(shape, np.float32) for _c in combos]
    wa = [np.zeros(shape, np.float32) for _c in combos]
    for i in indices:
        d = _G['shifts'][i]
        m = _canon(_half_mono(_raw(i), p.bayer), i) * _G['gains'][i]
        out, valid = _shift_image(m, d[0] / 2, d[1] / 2, shape)
        for k, (geom, deltas) in enumerate(combos):
            delta = float(deltas[i])
            if delta == 0.:
                o, v_ = out, valid
            else:
                o, v_ = _derot_geom(out, valid, geom, delta, False, True)
            acc[k] += o
            wa[k] += v_
    return acc, wa


def _segment_combos_part(part):
    j, seg, indices = part
    return j, seg, _segment_combos(indices)


def _gust_frames(dy, dx, starts, H, W):
    """Frames displaced far from the running median position (window about 51 frames, per
    video). Threshold: 5 % of the smaller frame side, at least 8 robust sigma of the scatter."""
    N = len(dy)
    res = np.zeros(N)
    bounds = list(starts) if starts is not None and len(starts) > 1 else [0, N]
    for a, b in zip(bounds[:-1], bounds[1:]):
        a, b = int(a), int(b)
        n = b - a
        if n < 5:
            continue
        win = min(max(51, n // 20) | 1, n | 1)
        k = win // 2
        for arr, out in ((dy[a:b], 0), (dx[a:b], 1)):
            pad = np.concatenate([np.full(k, arr[0]), arr, np.full(k, arr[-1])])
            rm = np.median(np.lib.stride_tricks.sliding_window_view(pad, win), axis=1)
            res[a:b] += (arr - rm) ** 2
    res = np.sqrt(res)
    mad = float(np.median(res)) * 1.4826
    thr = max(0.05 * min(H, W), 8 * mad)
    return res > thr, thr


# ---- stage 5: stacking ----------------------------------------------------------------------
def _to8(img, lo, hi):
    """8 bit image for the flow. Square root tone curve (equalises shot noise, keeps texture in
    dark and bright parts) with plenty of headroom: no clipping of bright spots, otherwise the
    flow is undefined there (flat 255 plateau) and the warp produces grain on bright peaks."""
    x = np.maximum(img - lo, 0.) * (1. / (hi - lo))
    return np.clip(np.sqrt(x) * 255., 0, 255).astype(np.uint8)


def _shade_gain(ref_shade, shade, mapx, mapy):
    """Shading at the reference time / shading at the place where the frame is sampled."""
    s = cv2.remap(shade, np.asarray(mapx, np.float32), np.asarray(mapy, np.float32),
                  cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return np.clip(ref_shade / s, 0.5, 2.).astype(np.float32)


def _stack_worker(slot, indices, counter, cancel):
    try:
        cv2.setNumThreads(1)
        v, p = _G['video'], _G['p']
        acc = _G['acc'][slot]
        wacc = _G['wacc'][slot]
        cnt = _G['cnt'][slot] if _G.get('cnt') is not None else None
        H, W = _G['canvas_shape']
        hh, hw = _G['half_shape']
        ref8 = _G['ref8']                          # at flow resolution
        lo, hi = _G['ref_range']
        by0, by1, bx0, bx1 = _G['flow_box']        # box (flow resolution) for the flow
        fs = _G['flow_scale']                      # full res px per flow px
        sub = fs // 2                              # half res -> flow res
        fh, fw = ref8.shape
        dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST if p.flow_preset == 'fast'
                                        else cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        dis.setPatchSize(max(p.flow_patch // fs, 4))
        dis.setPatchStride(max(p.flow_patch // (4 * fs), 1))
        dis.setVariationalRefinementAlpha(20.)
        ref8b = np.ascontiguousarray(ref8[by0:by1, bx0:bx1])
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        fx = np.zeros((fh, fw), np.float32)
        fy = np.zeros((fh, fw), np.float32)
        mapx = np.empty((H, W), np.float32)
        mapy = np.empty((H, W), np.float32)
        fxf = np.empty((H, W), np.float32)
        fyf = np.empty((H, W), np.float32)
        colf = None
        warped = None
        # shading of the disk at full and at flow resolution (derotation)
        shade = shade_h = None
        inner = 0.
        if _G.get('derot') is not None and _G.get('shade') is not None:
            from .derotation import shade_image
            geom = _G['derot'][0]
            vis = geom.visible()
            shade = shade_image(_G['shade'], vis, (H, W))
            inner = vis.scaled(fs).inner_weight((fh, fw), *DEROT_SHADE_MU)
            shade_h = shade_image(_G['shade'], vis.scaled(fs), (fh, fw))
        wgrid = _G.get('wgrid')
        sm = p.flow_smooth / fs
        # moons / shadows in front of the disk (0.19.0): the reference is free of them; every
        # frame is compared with the reference plus the spots at their places in this frame, and
        # the parts of the image they touch are also summed up per time bin (transit.py)
        sp = _G.get('spots')
        ref8_all = ref8
        spa = _G['spot_acc'][slot] if sp is not None else None
        for i in indices:
            if cancel.is_set():
                return
            dy, dx = _G['shifts'][i]
            gain = float(_G['gains'][i])
            raw = _raw(i)
            m = _canon(_half_mono(raw, p.bayer), i)
            m *= gain
            # frame in canvas coordinates (flow resolution)
            mh, valid_h = _shift_image(m, dy / 2, dx / 2, (hh, hw))
            mh, valid_h, wt_h = _derot_half(mh, valid_h, i, weighted='split')
            if sub > 1:
                mh = cv2.resize(mh, (fw, fh), interpolation=cv2.INTER_AREA)
                valid_h = cv2.resize(valid_h, (fw, fh), interpolation=cv2.INTER_AREA)
                if not np.isscalar(wt_h):
                    wt_h = cv2.resize(wt_h, (fw, fh), interpolation=cv2.INTER_AREA)
            delta = float(_G['derot'][1][i]) if _G.get('derot') is not None else 0.
            if delta != 0. and shade_h is not None:
                # light as at the reference time (see below), here at flow resolution
                ox, oy = _G['derot'][0].scaled(fs).offsets((fh, fw), delta)
                gy, gx = _grid(fh, fw)
                mh = mh * _shade_gain(shade_h, shade_h, gx + ox, gy + oy)
            if sp is not None:
                if delta == 0. or shade_h is None:
                    ox = oy = None
                ref8 = ref8_all.copy()
                for (y0, y1, x0, x1), _js in sp['boxes']:
                    b = (y0 // fs, min(y1 // fs + 1, fh), x0 // fs, min(x1 // fs + 1, fw))
                    sl = (slice(b[0], b[1]), slice(b[2], b[3]))
                    part = _spot_field(sp, i, ox, oy, float(fs), b, sp['half'])
                    ref8[sl] = _to8(_G['reff'][sl] + part, lo, hi)
                ref8b = np.ascontiguousarray(ref8[by0:by1, bx0:bx1])
            m8 = _to8(cv2.GaussianBlur(mh, (0, 0), 0.6), lo, hi)
            m8 = np.where(valid_h > 0.99, m8, ref8)       # outside the frame: no flow
            if not np.isscalar(wt_h):
                # derotation: parts hidden / grazing in this frame are blended smoothly into the
                # reference (no flow there). A hard switch made false edges at the limb -> ring.
                b = cv2.GaussianBlur(np.clip(3. * wt_h, 0., 1.).astype(np.float32), (0, 0), 1.5)
                m8 = (b * m8 + (1. - b) * ref8).astype(np.float32)
                # rest of the shading that _shade_gain leaves: the flow would follow it and undo
                # part of the derotation (smear along the belts when several videos are combined)
                # -> smooth brightness from the reference. Only in the inner part of the disk
                # (0.18.21): at the limb the wide blur carries brightness across the steep edge,
                # the flow moved the limb zone of every video differently = onion rings
                sl = max(DEROT_SHADE * _G['derot'][0].re / fs, 2.)
                m8 += inner * cv2.GaussianBlur(ref8.astype(np.float32) - m8, (0, 0), sl)
                m8 = np.clip(m8 + 0.5, 0, 255).astype(np.uint8)
            if p.flow_preset != 'none':        # 'none': global shift only (for comparisons)
                fl = dis.calc(ref8b, np.ascontiguousarray(m8[by0:by1, bx0:bx1]), None)
                fx[by0:by1, bx0:bx1] = cv2.GaussianBlur(fl[..., 0], (0, 0), sm)
                fy[by0:by1, bx0:bx1] = cv2.GaussianBlur(fl[..., 1], (0, 0), sm)
            # ref(x) ~ frame_canvas(x + f)  ->  full res: x + d + fs * f
            cv2.resize(fx, (W, H), dst=fxf, interpolation=cv2.INTER_LINEAR)
            cv2.resize(fy, (W, H), dst=fyf, interpolation=cv2.INTER_LINEAR)
            cv2.scaleAdd(fxf, float(fs), xx, dst=mapx)
            cv2.scaleAdd(fyf, float(fs), yy, dst=mapy)
            dr = _G.get('derot')
            if dr is not None and float(dr[1][i]) != 0.:
                # derotation offset evaluated at the flow target: x -> y = x + f -> y + D(y)
                ox, oy, wt = dr[0].offsets((H, W), float(dr[1][i]), weights=True)
                ddx = cv2.remap(ox, mapx, mapy, cv2.INTER_LINEAR)
                ddy = cv2.remap(oy, mapx, mapy, cv2.INTER_LINEAR)
                vis = cv2.remap(wt, mapx, mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                sh_ref = cv2.remap(shade, mapx, mapy, cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_REPLICATE) if shade is not None else None
                mapx += ddx
                mapy += ddy
                # the light on the disk (limb darkening, phase) does not rotate with the clouds:
                # a point nearer to the limb in this frame is darker there. Without this gain every
                # video of a combined run added its own brightness step near the limb = one onion
                # ring per video after sharpening (0.18.20)
                sgain = _shade_gain(sh_ref, shade, mapx, mapy) if shade is not None else None
            else:
                vis = None
                sgain = None
            mapx += dx
            mapy += dy
            # moon at canvas position (mx0, my0) at reference time; in frame i it is displaced by
            # tr(t_i) - tr(t_ref): sample there instead of following the flow
            disks = [(mx0, my0, R) + tuple(tr(_G['times'][i]) - tr(t_ref))
                     for (mx0, my0, R, tr, t_ref) in _G.get('moons') or ()]
            for k, (mx0, my0, R, ddx, ddy) in enumerate(disks):
                y0, y1 = max(int(my0 - R - 4), 0), min(int(my0 + R + 5), H)
                x0, x1 = max(int(mx0 - R - 4), 0), min(int(mx0 + R + 5), W)
                if y1 <= y0 or x1 <= x0:
                    continue
                gy, gx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
                r = np.hypot(gx - mx0, gy - my0)
                w = np.clip((R + 4 - r) / 4., 0, 1)
                # disks reaching into this box: weighted mean of the motions. Every box gives the
                # same values for shared pixels; before 0.18.16 the box of the next moon
                # overwrote the disk of the previous one (hard straight edge)
                near = [d for j, d in enumerate(disks) if j != k
                        and abs(d[0] - mx0) < d[2] + R + 10 and abs(d[1] - my0) < d[2] + R + 10]
                if near:
                    sw, sx, sy = w.copy(), w * ddx, w * ddy
                    for (mx1, my1, R1, dx1, dy1) in near:
                        w1 = np.clip((R1 + 4 - np.hypot(gx - mx1, gy - my1)) / 4., 0, 1)
                        sw += w1
                        sx += w1 * dx1
                        sy += w1 * dy1
                        w = np.maximum(w, w1)
                    sw = np.maximum(sw, 1e-6)
                    ddx, ddy = sx / sw, sy / sw
                mapx[y0:y1, x0:x1] = gx + dx + (1 - w) * fs * fxf[y0:y1, x0:x1] + w * ddx
                mapy[y0:y1, x0:x1] = gy + dy + (1 - w) * fs * fyf[y0:y1, x0:x1] + w * ddy
            rot = _G.get('rot')
            if rot is not None and rot[i] != 0.:
                # camera turned against the first video: canvas -> frame includes the rotation
                c_, s_ = math.cos(float(rot[i])), math.sin(float(rot[i]))
                cxf, cyf = (raw.shape[1] - 1) / 2., (raw.shape[0] - 1) / 2.
                tx = mapx - cxf
                ty = mapy - cyf
                mapx = (cxf + c_ * tx - s_ * ty).astype(np.float32)
                mapy = (cyf + s_ * tx + c_ * ty).astype(np.float32)
            if raw.ndim == 3 or p.bayer == 'Mono':
                col = raw
            else:
                suffix = DEBAYER_SUFFIX.get(p.debayer, '')
                if suffix == '_VNG' and raw.dtype != np.uint8:
                    suffix = '_EA'
                col = cv2.cvtColor(raw, getattr(cv2, 'COLOR_Bayer%s2BGR%s' % (CV_BAYER[p.bayer], suffix)))
            if colf is None:
                colf = np.empty(col.shape, np.float32)
                warped = np.empty((H, W) + col.shape[2:], np.float32)
            np.copyto(colf, col, casting='unsafe')
            cv2.remap(colf, mapx, mapy, cv2.INTER_CUBIC, dst=warped,
                      borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            # valid where the cubic kernel is completely inside the frame
            fh_, fw_ = raw.shape[:2]
            valid = cv2.inRange(mapx, 1., fw_ - 2.001)
            cv2.bitwise_and(valid, cv2.inRange(mapy, 1., fh_ - 2.001), dst=valid)
            if gain != 1.:
                warped *= gain
            if sgain is not None:
                warped *= sgain[..., None] if warped.ndim == 3 else sgain
            lw = float(_G['lightw'][i]) if _G.get('lightw') is not None else 1.
            wl = None
            if wgrid is None and vis is None:
                if sp is not None:
                    wl = (valid > 0) * np.float32(lw)
                if lw != 1.:
                    warped *= lw
                cv2.accumulate(warped, acc, mask=valid)
                cv2.add(wacc, lw, dst=wacc, mask=valid)
            elif wgrid is None:
                # derotation: visibility weight (hidden / grazing parts of the planet excluded)
                wl = np.ascontiguousarray(vis * (valid > 0) * lw)
                if cnt is not None:
                    cnt += valid > 0
                if warped.ndim == 3:
                    cv2.accumulateProduct(warped, cv2.merge([wl, wl, wl]), acc)
                else:
                    cv2.accumulateProduct(warped, wl, acc)
                wacc += wl
            else:
                gh_, gw_ = wgrid[i].shape
                tile = p.tile
                # tile centres at (k + 0.5) * tile, same geometry as the analysis grid
                wl = cv2.resize(wgrid[i], (gw_ * tile, gh_ * tile),
                                interpolation=cv2.INTER_LINEAR)[:H, :W]
                if wl.shape != (H, W):
                    wl = cv2.copyMakeBorder(wl, 0, H - wl.shape[0], 0, W - wl.shape[1],
                                            cv2.BORDER_REPLICATE)
                wl = np.ascontiguousarray(wl)
                wl[valid == 0] = 0
                if vis is not None:
                    wl *= vis
                if lw != 1.:
                    wl *= lw
                cnt += valid > 0
                if warped.ndim == 3:
                    cv2.accumulateProduct(warped, cv2.merge([wl, wl, wl]), acc)
                else:
                    cv2.accumulateProduct(warped, wl, acc)
                wacc += wl
            if sp is not None:
                if vis is None and wgrid is None:       # already multiplied by its weight
                    prod = lambda a, w_: a
                elif warped.ndim == 3:
                    prod = lambda a, w_: a * w_[..., None]
                else:
                    prod = lambda a, w_: a * w_
                k = int(sp['bin'][i])
                for ((y0, y1, x0, x1), _js), (sa, sw_) in zip(sp['boxes'], spa):
                    wb = wl[y0:y1, x0:x1]
                    sa[k] += prod(warped[y0:y1, x0:x1], wb)
                    sw_[k] += wb
            with counter.get_lock():
                counter.value += 1
    except MemoryError:
        with counter.get_lock():
            counter.value = -2 * 10 ** 9          # out of memory: retried with fewer workers
    except Exception:
        import traceback
        traceback.print_exc()
        with counter.get_lock():
            counter.value = -10 ** 9


# ---- parallel back end ------------------------------------------------------------------------
# Linux / macOS: worker processes created by fork (they inherit _G and the shared buffers).
# Windows has no fork: threads are used instead (OpenCV and NumPy release the GIL in the heavy
# parts). WARPSTACKER_THREADS=1 forces threads everywhere (for testing).
USE_FORK = ('fork' in mp.get_all_start_methods()) and not os.environ.get('WARPSTACKER_THREADS')


class _TCounter:
    """Thread version of multiprocessing.Value('l') (value + get_lock())."""

    def __init__(self, v=0):
        self.value = v
        self._lock = threading.Lock()

    def get_lock(self):
        return self._lock


def available_memory():
    """Memory (bytes) that can still be used without swapping, or None if unknown.
    Windows: the smaller of free RAM and free commit (RAM + page file)."""
    try:
        if os.name == 'nt':
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                            ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                            ('ullTotalPageFile', ctypes.c_ulonglong),
                            ('ullAvailPageFile', ctypes.c_ulonglong),
                            ('ullTotalVirtual', ctypes.c_ulonglong),
                            ('ullAvailVirtual', ctypes.c_ulonglong),
                            ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
            m = MS()
            m.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return min(m.ullAvailPhys, m.ullAvailPageFile)
        with open('/proc/meminfo') as f:
            for line in f:
                if line.startswith('MemAvailable:'):
                    return int(line.split()[1]) * 1024
        if hasattr(os, 'sysconf'):
            return os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
    except Exception:
        pass
    return None


STACK_BYTES_PER_PIXEL = 150      # measured ~100 B per pixel and worker (colour), with reserve


def _event(fork=None):
    return mp.get_context('fork').Event() if (USE_FORK if fork is None else fork) \
        else threading.Event()


def _shared(shape, dtype=np.float32):
    n = int(np.prod(shape)) * np.dtype(dtype).itemsize
    buf = mmap.mmap(-1, max(n, 1))
    return np.frombuffer(buf, dtype=dtype, count=int(np.prod(shape))).reshape(shape)


# ---------------------------------------------------------------------------------------------
# Main driver
# ---------------------------------------------------------------------------------------------
class Stacker:
    """Usage: s = Stacker(path, params, progress=callback); result = s.run()
    progress(stage_text, fraction 0..1). Call s.cancel() from another thread to stop."""

    def __init__(self, path, params=None, progress=None, log=None, notify=None):
        # image folders given with a trailing slash: 'a/b/' -> 'a/b'
        path = [os.path.normpath(x) for x in path] if isinstance(path, (list, tuple)) \
            else os.path.normpath(path)
        self.path = path
        # notify(key, value): intermediate results for the GUI, e.g. ('derotation', dict)
        self.notify = notify or (lambda k, v: None)
        self.p = params or Params()
        self.progress = progress or (lambda t, f: None)
        self.log = log or (lambda s: None)
        if isinstance(path, (list, tuple)):
            self.video = MultiVideo(path) if len(path) > 1 else open_video(path[0])
            self.path = path[0]
        else:
            self.video = open_video(path)
        # some image readers (rawpy / LibRaw with OpenMP) must not be used in forked processes
        vids = getattr(self.video, 'parts', [self.video])
        self._fork = USE_FORK and not any(getattr(x, 'no_fork', False) for x in vids)
        self._cancel = _event(self._fork)
        self.info = {}

    def cancel(self):
        self._cancel.set()

    def _check(self):
        if self._cancel.is_set():
            raise Cancelled()

    def _nproc(self):
        return self.p.processes or os.cpu_count() or 1

    def _pool_map(self, func, items, stage, chunks=8, frames=0):
        """frames: for few, long items (thousands of frames each): total number of frames; func
        calls _tick() after every frame, so that the progress bar moves and "Cancel" works
        within an item, too."""
        out = []
        n = len(items)
        if frames:
            return self._pool_map_long(func, items, stage, frames)
        if not self._fork:
            from concurrent.futures import ThreadPoolExecutor, as_completed
            _init_worker()
            ex = ThreadPoolExecutor(self._nproc())
            try:
                futs = [ex.submit(func, it) for it in items]
                step = max(1, min(16, n // 20))
                for k, f in enumerate(as_completed(futs)):
                    out.append(f.result())
                    if k % step == 0:
                        self.progress(stage, (k + 1) / n)
                        if self._cancel.is_set():
                            raise Cancelled()
            finally:
                ex.shutdown(wait=True, cancel_futures=True)
            self.progress(stage, 1.)
            return out
        ctx = mp.get_context('fork')
        step = max(1, min(16, n // 20))
        with ctx.Pool(self._nproc(), initializer=_init_worker) as pool:
            for k, r in enumerate(pool.imap_unordered(func, items, chunksize=chunks)):
                out.append(r)
                if k % step == 0:
                    self.progress(stage, (k + 1) / n)
                    if self._cancel.is_set():
                        pool.terminate()
                        raise Cancelled()
        self.progress(stage, 1.)
        return out

    def _pool_map_long(self, func, items, stage, frames):
        out = []

        def step():
            self.progress(stage, min(_G['tick'].value / frames, 1.))
            if self._cancel.is_set():
                raise Cancelled()

        if self._fork:
            ctx = mp.get_context('fork')
            _G['tick'] = ctx.Value('l', 0)
            step()
            with ctx.Pool(self._nproc(), initializer=_init_worker) as pool:   # (ends them)
                it = pool.imap_unordered(func, items, chunksize=1)
                while len(out) < len(items):
                    try:
                        out.append(it.next(timeout=0.2))
                    except mp.TimeoutError:
                        pass
                    step()
        else:
            from concurrent.futures import ThreadPoolExecutor, wait
            _init_worker()
            _G['tick'] = _TCounter(0)
            step()
            ex = ThreadPoolExecutor(self._nproc())
            try:
                todo = {ex.submit(func, it) for it in items}
                while todo:
                    done, todo = wait(todo, timeout=0.2)
                    out += [f.result() for f in done]
                    step()
            finally:
                ex.shutdown(wait=True, cancel_futures=True)
        _G['tick'] = None
        self.progress(stage, 1.)
        return out

    def run(self):
        t0 = time.time()
        p, v = self.p, self.video
        cv2.setNumThreads(1)
        N, H, W = v.number, v.height, v.width
        p.bayer, bsrc, bnote = resolve_bayer(v, p.bayer, self.path)
        if p.bayer != 'Mono' and (H & 1 or W & 1):
            H -= H & 1
            W -= W & 1
        if p.bin2:
            H, W = H // 2, W // 2
        hh, hw = H // 2, W // 2
        s = THUMB_SIZE / max(hw, hh)
        s = min(s, 1.)
        tw, th = max(int(round(hw * s)), 16), max(int(round(hh * s)), 16)
        tsc_x, tsc_y = W / tw, H / th            # thumb px -> full res px
        fmt = getattr(v, 'format', None) or getattr(getattr(v, 'parts', [None])[0], 'format', '')
        self.log(_('%s: %d frames, %dx%d%s') % (os.path.basename(self.path), N, W, H,
                                            (' (' + fmt + ')') if fmt else ''))
        self.log(mode_line(p.mode))
        from .video import read_sidecar, sidecar_text
        for vp in (v.parts if isinstance(v, MultiVideo) else [v]):
            st_ = sidecar_text(getattr(vp, 'path', self.path))
            if st_:
                self.log('--- %s ---\n%s' % st_)
        from .imagefolder import PLUGIN_ERRORS
        for pth, msg in (PLUGIN_ERRORS if hasattr(v, 'files') else []):
            self.log(_('Plug-in %s could not be loaded: %s') % (os.path.basename(pth), msg))
        if bnote:
            self.log(bnote)
        if bsrc:
            self.log(_('Colour: %s (%s)') % (_('mono') if p.bayer == 'Mono' else 'Bayer ' + p.bayer,
                                             bsrc))
        _G.clear()
        _G.update(video=v, p=p, thumb_size=(tw, th))
        if p.bin2:
            self.log(_('Binning 2x2: %dx%d') % (W, H) + (
                '' if p.bayer == 'Mono' else ' (' + _('colour from each Bayer cell') + ')'))

        # dark / bias and flat
        if p.calib_dark or p.calib_flat:
            from .calibration import Calibration
            f0 = v.frame(0)
            c = Calibration(p.calib_dark, p.calib_flat, p.calib_dark_mode, f0.shape, f0.dtype,
                            p.bayer, self.log)
            _G['calib'] = c if c.active else None
            self.info['calibration'] = dict(dark=p.calib_dark, flat=p.calib_flat,
                                            mode=p.calib_dark_mode)

        # 0. hot / cold pixels
        if p.fix_defects:
            t = time.time()
            self.progress(_('Sensor defects'), 0.)
            fr = np.unique(np.linspace(0, N - 1, min(N, 60)).astype(int))
            _G['defects'] = find_defects(v, fr, p.bayer, self.log, _G.get('calib'))
            if _G['defects'] is None:
                self.log(_('Sensor defects: none found'))
            self.info['defects'] = 0 if _G['defects'] is None else len(_G['defects'][0])
            self.progress(_('Sensor defects'), 1.)
        if p.bin2:
            _G['bin2'] = p.bayer
        self._check()

        # region size for the local selection
        if not p.tile:
            p.tile = self._auto_tile(N)
        self._check()

        # camera turned between the videos (meridian flip, camera taken off and put back)?
        _G['rot'] = None
        if isinstance(v, MultiVideo) and len(v.parts) > 1:
            try:
                self._part_rotation(v)
            except VideoMismatch:
                raise
            except Exception as ex:
                self.log(_('Rotation between the videos: cannot be determined (%s)') % ex)
                _G['rot'] = None
        self._check()

        # 1. analysis
        t = time.time()
        res = self._pool_map(_analyse, list(range(N)), _('Analysis'))
        res.sort(key=lambda r: r[0])
        q = np.array([r[1] for r in res])
        bright = np.array([r[2] for r in res])
        thumbs = [r[3] for r in res]
        qmaps = np.array([r[4] for r in res])
        touch = np.array([r[5] for r in res])
        qnoise = np.array([r[6] for r in res])
        del res
        if p.noise_free_rank:
            # rank by the sharpness without its noise part (0.18.7): the noise of a frame counts
            # as fine detail in the Laplacian energy; a frame dimmed by thin clouds is noisier
            # relative to its brightness and was therefore rated better. Shift and distortion
            # (geometric seeing) leave the value unchanged, real blur lowers it.
            q = np.where(q > 0, np.maximum(q - qnoise, 1e-3 * q), 0.)
            qnoise = np.zeros_like(q)
        self.log(_('Analysis: %.1f s') % (time.time() - t))
        # planet mode: frames in which the planet is cut off by the frame edge are rejected
        # (the cut edge counts as very sharp, such a frame could even become the reference of
        # the alignment). Not when the planet touches the edge in most frames (planet larger
        # than the field or always at the edge) - then they are all needed.
        if p.mode == 'planet' and touch.any() and touch.mean() < 0.5:
            q[touch] = 0.
            self.log(_('Planet cut off by the frame edge: %d frames rejected') % int(touch.sum()))
        self._check()

        # 2. global alignment against the best frame
        t = time.time()
        # frames allowed for the reference (several videos: only the first one, rotation)
        ref_lo, ref_hi = 0, N
        ref_note = ''
        if isinstance(v, MultiVideo):
            self.log(_('%d videos combined: %s frames') % (len(v.parts),
                                                       ' + '.join(str(c) for c in v.counts)))
            derot = p.mode == 'planet' and p.derotate in ('Jupiter', 'Saturn', 'Mars')
            if p.ref_first_video and not derot:
                ref_hi = v.counts[0]
                ref_note = _(' (first video only)')
            elif p.ref_first_video:
                # derotation: reference (and reference time) from the video with the best frames.
                # The limb where the clouds disappear (appear) is seen at the reference time only
                # in the frames before (after) it; with the reference in a poor video that strip
                # comes from poor frames: soft there, sharp beside it = double ring after
                # sharpening. One video only: the first reference is not smeared by rotation.
                st = v.starts
                score = []
                for k in range(len(v.parts)):
                    qk = np.sort(q[st[k]:st[k + 1]])[::-1]
                    score.append(float(np.mean(qk[:max(1, len(qk) // 5)])) if len(qk) else -1.)
                # long recordings: the reference time must not lie near one end. The rotation
                # to the far end would push one limb strip far behind the limb (only seen,
                # foreshortened, in the videos near the reference) -> smeared limb side.
                # Allowed: the rotation from the reference to either end stays within 3/4 of
                # the total rotation, or within 6 deg (short recordings: best video as before)
                try:
                    from .derotation import omega_deg_per_s
                    ft, _u = frame_times(v)
                    mids = np.array([float(np.mean(ft[st[k]:st[k + 1]])) for k in range(len(v.parts))])
                    ta, tb = float(ft[0]), float(ft[-1])
                    lim = max(0.75 * (tb - ta), 6. / omega_deg_per_s(p.derotate))
                    far = np.maximum(mids - ta, tb - mids)
                    ok = far <= lim + 1e-6
                    if ok.any() and not ok.all():
                        self.log(_('Derotation: long recording (%.0f min) - reference only from the middle videos (%s)') % ((tb - ta) / 60., ', '.join(
                                     str(k + 1) for k in np.nonzero(ok)[0])))
                        score = [sc if o else -1. for sc, o in zip(score, ok)]
                except Exception:
                    pass
                kb = int(np.argmax(score))
                ref_lo, ref_hi = int(st[kb]), int(st[kb + 1])
                ref_note = _(' (video %d, best image quality)') % (kb + 1)
                self.log(_('Derotation: reference from video %d of %d (best image quality: %s)')
                         % (kb + 1, len(v.parts), ' / '.join('%.3g' % x if x >= 0 else '-' for x in score)))
        order = np.argsort(-q)
        order = order[(order >= ref_lo) & (order < ref_hi)]
        best = int(order[0])
        for attempt in range(2):
            tref = cv2.GaussianBlur(thumbs[best].astype(np.float32), (0, 0), 1.0)
            twin = _tukey(tref.shape)
            _G.update(thumbs=thumbs, tref=tref, twin=twin,
                      tref_f=_ref_fft(_planet_only(tref) if p.mode == 'planet' else tref, twin))
            al = self._pool_map(_align_thumb, list(range(N)), _('Global alignment'), chunks=32)
            al.sort(key=lambda r: r[0])
            dy = np.array([r[1] for r in al]) * tsc_y
            dx = np.array([r[2] for r in al]) * tsc_x
            ncc = np.array([r[3] for r in al])
            ov = np.array([r[4] for r in al])
            gmeas = np.clip(np.array([r[5] for r in al]), 0.3, 3.)
            gains = gmeas if p.normalize else np.ones(N)
            med = np.median(ncc)
            mad = np.median(np.abs(ncc - med)) + 1e-3
            ok = (ov >= p.min_overlap) & (ncc >= min(med - 6 * mad, 0.9 * med)) & (q > 0)
            # wind gusts: frames that jump far away from the running position for a short time and
            # come back (a slow drift of the object is allowed). They would shrink the common field.
            gust, gthr = _gust_frames(dy, dx, getattr(v, 'starts', None), H, W)
            gust &= ok
            ok &= ~gust
            # the sharpest frame is the reference of the alignment. If it was taken during a
            # wind gust (or far from the typical position), everything would be referred to an
            # off-centre frame: take the sharpest frame near the typical position and align again.
            # (typical position from all usable frames, not only the 'ok' ones: those already
            # depend on the overlap with the possibly off-centre reference)
            base = (ncc >= min(med - 6 * mad, 0.9 * med)) & (q > 0) & ~gust
            if attempt or not base.any():
                break
            my, mx = float(np.median(dy[base])), float(np.median(dx[base]))
            dist = np.hypot(dy - my, dx - mx)
            if dist[best] <= gthr and not gust[best]:
                break
            near = [int(i) for i in order if base[i] and dist[i] <= gthr]
            if not near:
                break
            self.log(_('Sharpest frame %d lies %.0f px away from the typical position (wind gust?) '
                       '- alignment again against frame %d') % (best, float(dist[best]), near[0]))
            best = near[0]
        if gust.any():
            self.log(_('Wind gusts: %d frames rejected (more than %.0f px away from the position '
                       'of the neighbouring frames)') % (int(gust.sum()), gthr))
        self.log(_('Global alignment: %.1f s, jumps up to %.0f px, %d of %d frames rejected')
                 % (time.time() - t, float(np.hypot(dy, dx).max()), int((~ok).sum()), N))
        if isinstance(v, MultiVideo) and len(v.parts) > 1:
            for k in range(len(v.parts)):
                n0, n1 = int(v.starts[k]), int(v.starts[k + 1])
                lost = int((~ok[n0:n1]).sum())
                if n1 > n0 and lost > 0.5 * (n1 - n0):
                    self.log(_('Note: video %d (%s): %d of %d frames rejected (too little overlap '
                               'with the reference or wind gusts)')
                             % (k + 1, os.path.basename(v.paths[k]), lost, n1 - n0))
        del _G['thumbs']
        self._check()

        # 3. selection
        cand = np.nonzero(ok)[0]
        nsel = max(1, int(round(len(cand) * p.select_percent / 100.)))
        cand_sorted = cand[np.argsort(-q[cand])]
        if not p.local_selection:
            selected = np.sort(cand_sorted[:nsel])
        else:
            selected = cand          # weights decide per region
        # canvas: frame size, centred on the median position of the selected frames.
        # canvas(x) = ref(x + o) and frame_i(x + d_i) ~ ref(x): frame i covers the canvas from
        # -d_i - o, so centring needs o = -median(d). (Before 0.15.2 the sign was wrong: harmless
        # while the best frame sat near the median position, but when it lay far off - wind gust,
        # drift - the result was cropped to a narrow strip.)
        cy = -float(np.median(dy[cand_sorted[:nsel]]))
        cx = -float(np.median(dx[cand_sorted[:nsel]]))
        if p.mode == 'planet' and np.isfinite(dy[0]) and np.isfinite(dx[0]):
            # planet mode: the result shows the field of the very first frame of the recording
            # (Peter: the planet must stay where it is in the first frame, not move with the
            # median position of all frames - with drift it ended at the image edge)
            cy, cx = -float(dy[0]), -float(dx[0])
        if p.mode == 'planet':
            # the canvas keeps the field of the recording (moons far from the planet stay in the
            # image) and is only moved as far as needed so that the planet lies completely
            # inside it (it can drift a lot between videos)
            try:
                mb = _canon(_half_mono(_raw(best), p.bayer), best).astype(np.float32)
                mb = cv2.GaussianBlur(mb, (0, 0), 2.)
                mb -= float(np.median(mb))
                ys_, xs_ = np.nonzero(mb > 0.3 * float(mb.max()))
                if len(ys_):
                    Hf, Wf = 2 * mb.shape[0], 2 * mb.shape[1]
                    # planet box in canvas coordinates (canvas pos = frame pos + d_best - o)
                    # (canvas pos = frame pos - d - o, see shifts below; d_best is ~0 as the
                    # best frame is the alignment reference, so the former + sign was hidden)
                    y0p, y1p = 2. * ys_.min() - float(dy[best]), 2. * ys_.max() - float(dy[best])
                    x0p, x1p = 2. * xs_.min() - float(dx[best]), 2. * xs_.max() - float(dx[best])
                    # only make sure the planet is inside; it may lie close to the edge, as in
                    # the recording (Peter frames Jupiter at the edge to get the moons in)
                    m = 8.

                    def fit(o, a, b, n):
                        if b - a + 2 * m >= n:            # planet larger than the canvas
                            return (a + b) / 2. - n / 2.
                        if a - o < m:
                            return a - m
                        if b - o > n - m:
                            return b - (n - m)
                        return o
                    cy, cx = fit(cy, y0p, y1p, Hf), fit(cx, x0p, x1p, Wf)
            except Exception:
                pass
        oy, ox = int(round(cy)), int(round(cx))
        # field of the first frame in canvas coordinates (kept by the crop in planet mode)
        self._first_field = None
        if p.mode == 'planet' and np.isfinite(dy[0]) and np.isfinite(dx[0]):
            fy0, fx0 = -oy - float(dy[0]), -ox - float(dx[0])
            self._first_field = (fy0, fy0 + H, fx0, fx0 + W)
        # d_i maps canvas -> frame: frame_i(x + d_i) ~ ref(x); with canvas = ref shifted by o:
        # canvas(x) = ref(x + o)  ->  frame_i(x + o + d_i)
        shifts = np.stack([dy + oy, dx + ox], 1)
        self.info.update(gust=gust, n_frames=N, n_valid=len(cand), n_stack=nsel, best=best,
                         quality=q, ok=ok, dy=dy, dx=dx, ncc=ncc)
        # intermediate results for the GUI (shown before the stacking has finished)
        self.notify('alignment', dict(quality=q.copy(), ok=ok.copy(), dx=dx.copy(), dy=dy.copy(),
                                      gust=gust.copy(), n_stack=nsel, n_valid=len(cand)))

        # local selection weights per region (tile grid in canvas coordinates)
        wgrid = None
        if p.local_selection:
            t = time.time()
            t2 = max(p.tile // 2, 4)
            gh, gw = qmaps.shape[1:]
            Q = np.full((N, gh, gw), np.nan, np.float32)
            for i in cand:
                M = np.float32([[1, 0, shifts[i, 1] / p.tile], [0, 1, shifts[i, 0] / p.tile]])
                flags = cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
                qs = cv2.warpAffine(qmaps[i], M, (gw, gh), flags=flags,
                                    borderMode=cv2.BORDER_CONSTANT, borderValue=-1)
                qs[qs < 0] = np.nan
                Q[i] = qs
            with np.errstate(all='ignore'):
                thr = np.nanpercentile(Q[cand], 100 - p.select_percent, axis=0)
                Wt = (Q >= thr[None]).astype(np.float32)
            Wt[~ok] = 0
            used = np.nonzero(Wt.reshape(N, -1).max(1) > 0)[0]
            selected = used
            wgrid = {int(i): cv2.GaussianBlur(Wt[i], (0, 0), 0.7) for i in used}
            self._per_region = int(round(len(cand) * p.select_percent / 100.))
            self.log(_('Local selection: %d regions, per region the best %.0f %% (about %d frames); '
                       'together %d frames involved, each only in its regions (%.1f s)')
                     % (gh * gw, p.select_percent, self._per_region, len(used), time.time() - t))
        rec = recommend_percent(q[cand], qnoise[cand])
        if rec is not None:
            self.log(_('Best frames: about %d %% recommended for this recording (frames with at least '
                       '80 %% of the top sharpness, noise removed); set: %.0f %%')
                     % (rec, p.select_percent))
            self.info['recommended_percent'] = rec
        # brightness variation (thin clouds, haze) and optional weighting by the light (0.18.7):
        # a frame with half the light has (shot noise) twice the relative noise variance after
        # the normalisation -> inverse variance weight proportional to its light.
        light = 1. / gmeas
        okl = light[ok] if ok.any() else light
        light = light / float(np.median(okl))
        lo_, hi_ = np.percentile(okl / np.median(okl), [5, 95])
        self.log(_('Brightness of the frames: %.0f %% to %.0f %% of the median (5 / 95 %% percentiles)')
                 % (100 * lo_, 100 * hi_))
        lightw = np.clip(light, 0.05, 2.).astype(np.float32) if p.light_weight else np.ones(N, np.float32)
        if p.light_weight:
            self.log(_('Weighting by light: weights %.2f to %.2f') % (float(lightw[ok].min()), float(lightw[ok].max())))
        self.info['light'] = light.copy()
        self.info['selected'] = selected
        self.info['quality'] = q.copy()
        self.info['ok'] = ok.copy()
        self._check()

        # 4. reference: mean of the best frames (half res mono), fine aligned
        t = time.time()
        ref_cand = cand_sorted[(cand_sorted >= ref_lo) & (cand_sorted < ref_hi)]
        nref = p.ref_frames or int(np.clip(len(ref_cand) * 0.05, 5, 30))
        ref_idx = list(ref_cand[:nref])
        if len(getattr(v, 'parts', ())) > 1:        # video with most reference frames: file name
            part = np.searchsorted(v.starts, np.asarray(ref_idx), side='right') - 1
            self.info['ref_video'] = v.paths[int(np.bincount(part).argmax())]
        _G.update(shifts=shifts, gains=gains, lightw=lightw, half_shape=(hh, hw))
        _G.pop('coarse_ref', None)
        rr = self._pool_map(_ref_frame, ref_idx, _('Reference'), chunks=1)
        acc = sum(r[1] for r in rr)
        wa = sum(r[2] for r in rr)
        coarse = acc / np.maximum(wa, 1e-3)
        hwin = _tukey((hh, hw), 0.2)
        cb = cv2.GaussianBlur(coarse, (0, 0), 1.5)
        _G.update(coarse_ref=cb, coarse_ref_f=_ref_fft(cb, hwin), hwin=hwin)
        rr = self._pool_map(_ref_frame, ref_idx, _('Reference'), chunks=1)
        acc = sum(r[1] for r in rr)
        wa = sum(r[2] for r in rr)
        ref = acc / np.maximum(wa, 1e-3)
        ref[wa < 0.5] = ref[wa >= 0.5].mean() if (wa >= 0.5).any() else 0
        self.reference = ref
        self.notify('reference', ref.copy())
        self.log(_('Reference from %d frames%s: %.1f s')
                 % (nref, ref_note, time.time() - t))
        self._check()
        if p.prepare_only:
            self.info['ref_idx'] = np.asarray(ref_idx)
            _G.clear()
            return ref

        # recording time of every frame (derotation, moons)
        times, how = frame_times(v)
        _G['times'] = times
        self.times_info = how
        if p.mode == 'planet' and p.derotate in ('Jupiter', 'Saturn', 'Mars') and p.ref_time is None:
            # derotation: the image stands for the time of the reference (file name)
            from .rectime import recording_start
            rv = self.info.get('ref_video') or self.path
            t_rec, _src, known = recording_start(rv)
            if known:
                t_first = float(times[int(v.starts[v.paths.index(rv)]) if self.info.get('ref_video') else 0])
                self.info['ref_time'] = t_rec + float(np.median(times[np.asarray(ref_idx)])) - t_first
                self.log(_('Reference image: %.0f s after the start of %s')
                         % (self.info['ref_time'] - t_rec, os.path.basename(rv)))
        # impact flashes (planet mode, optional): all usable frames
        self.info['impact'] = None
        if p.impact_check:
            try:
                check = self._impact_check if p.mode == 'planet' else self._impact_check_moon
                self.info['impact'] = check(ref, np.nonzero(ok)[0], times)
            except Cancelled:
                raise
            except Exception as ex:          # never let this break the stack
                self.log(_('Impact check failed: %s') % ex)
        self._check()
        # derotation (planet mode)
        _G['derot'] = _G['spots'] = None
        if p.mode == 'planet' and p.derotate in ('Jupiter', 'Saturn', 'Mars'):
            r2 = self._setup_derotation(ref, selected, ref_idx, hh, hw)
            if r2 is not None:
                ref = r2
                # moons and shadows in front of the disk (Jupiter)
                if p.derotate == 'Jupiter' and not p.track_moons:
                    self._note_transits(times[np.asarray(selected)])
                elif p.derotate == 'Jupiter' and p.ref_time is None:
                    # (fixed reference time: rgb.py puts the spots in place, with all colours)
                    try:
                        r3 = self._setup_transits(selected, ref_idx, hh, hw)
                        if r3 is not None:
                            ref = r3
                    except Cancelled:
                        raise
                    except Exception as ex:      # never let this break the stack
                        _G['spots'] = None
                        self.log(_('Transits: failed (%s), not corrected') % ex)
            self.reference = self._with_spots(ref)
            self.notify('reference', self.reference.copy())
        else:
            self._warn_rotation(ref, times[np.asarray(selected)])
        if self.info.get('impact'):
            try:
                self._impact_extras(self.info['impact'], times)
            except Exception as ex:
                self.log(_('Impact check failed: %s') % ex)
        self._check()

        # moons (planet mode)
        _G['moons'] = None
        if p.mode == 'planet' and p.track_moons and len(selected) >= MOON_MIN_FRAMES:
            try:
                _G['moons'] = self._find_moons(ref, selected, ref_idx, hh, hw)
            except Exception as ex:          # never let this break the stack
                self.log(_('Moons outside the planet\'s disk: search failed (%s), no tracking') % ex)
        # never skip the search silently (Peter: "nothing in the log about the moons")
        elif p.mode != 'planet':
            if _looks_like_planet(ref):
                self.log(_('Note: mode "Moon / surface" is set, but the recording looks like a planet. '
                           'Moon search, moon tracking and derotation only work in mode "Planet".'))
        elif not p.track_moons:
            self.log(_('Moons: search switched off in the settings'))
        else:
            self.log(_('Moons outside the planet\'s disk: not searched, only %d frames selected (at least %d needed)')
                     % (len(selected), MOON_MIN_FRAMES))
        self._check()

        # 5. stacking (optionally twice: 2nd pass against the warp corrected stack of pass 1)
        passes = 2 if p.two_pass else 1
        for k in range(passes):
            if k == 1:
                full = acc / np.maximum(wacc, 1e-6)[..., None] if acc.ndim == 3 else \
                    acc / np.maximum(wacc, 1e-6)
                self.notify('pass1', full.astype(np.float32))
                mono = full.mean(2) if full.ndim == 3 else full
                ref = cv2.resize(mono[:hh * 2, :hw * 2], (hw, hh), interpolation=cv2.INTER_AREA)
                cov = cv2.resize((wacc > 0).astype(np.float32)[:hh * 2, :hw * 2], (hw, hh),
                                 interpolation=cv2.INTER_AREA)
                ref[cov < 0.99] = ref[cov >= 0.99].mean() if (cov >= 0.99).any() else 0
                self.reference = ref.copy()
                self.notify('reference', ref.copy())
                for (y0, y1, x0, x1), c in clean or ():       # without the spots, see _stack_worker
                    m_ = full.mean(2) if full.ndim == 3 else full.copy()
                    m_[y0:y1, x0:x1] = c.mean(2) if c.ndim == 3 else c
                    m_ = cv2.resize(m_[:hh * 2, :hw * 2], (hw, hh), interpolation=cv2.INTER_AREA)
                    sl = (slice(y0 // 2, (y1 + 1) // 2), slice(x0 // 2, (x1 + 1) // 2))
                    ref[sl] = m_[sl]
                self.log(_('Pass 2: new reference from the warp corrected stack'))
            stage = _('Stacking') if passes == 1 else _('Stacking %d/2') % (k + 1)
            acc, wacc = self._stack(ref, selected, wgrid, H, W, hh, hw, stage)
            clean = self._solve_spots(acc, wacc) if _G.get('spots') is not None else None
        img = acc / np.maximum(wacc, 1e-6)[..., None] if acc.ndim == 3 else \
            acc / np.maximum(wacc, 1e-6)
        keep = None
        pmask = None
        if p.mode == 'planet':
            # never cut into the planet: its box (+ margin) is kept even where fewer frames
            # cover it (planet near the frame edge in some videos)
            mb = cv2.GaussianBlur(img.mean(2) if img.ndim == 3 else img, (0, 0), 2.)
            mb = mb - float(np.median(mb))
            # (only where frames really cover the canvas: a planet cut off by the frame edge
            # must not extend the box into the empty margin, which then could not be cropped)
            mask = ((mb > 0.05 * float(mb.max()))
                    & (self.count >= 0.25 * float(np.percentile(self.count, 90)))).astype(np.uint8)
            # planet only = largest bright area (moons must not widen the box: with moons far
            # left and right the crop could then only cut top and bottom - narrow strip, 0.15.5)
            nl, lab, st, _c = cv2.connectedComponentsWithStats(mask, connectivity=8)
            if nl > 2:
                mask = (lab == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
            ys, xs = np.nonzero(mask)
            # object itself for the coverage note: bright area wherever any frame covers it
            # (also parts of the Moon / planet that only few frames contain), largest only
            om = ((mb > 0.05 * float(mb.max())) & (self.count > 0)).astype(np.uint8)
            nl, lab, st, _c = cv2.connectedComponentsWithStats(om, connectivity=8)
            if nl > 1:
                pmask = lab == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
            if len(ys):
                m = 12
                keep = (max(int(ys.min()) - m, 0), min(int(ys.max()) + m + 1, img.shape[0]),
                        max(int(xs.min()) - m, 0), min(int(xs.max()) + m + 1, img.shape[1]))
        ff = getattr(self, '_first_field', None)
        if ff is not None:
            # keep the field of the first frame, except edges that (almost) no frame covers
            c0 = self._crop(self.count, 0.1)
            Hc, Wc = self.count.shape
            k2 = (max(int(math.ceil(ff[0])), c0[0], 0), min(int(ff[1]), c0[1], Hc),
                  max(int(math.ceil(ff[2])), c0[2], 0), min(int(ff[3]), c0[3], Wc))
            if k2[1] > k2[0] and k2[3] > k2[2]:
                keep = k2 if keep is None else (min(keep[0], k2[0]), max(keep[1], k2[1]),
                                                min(keep[2], k2[2]), max(keep[3], k2[3]))
        # 100 % = common overlap; 0.999 because the summed coverage is not exact (rounding)
        cov = 0.999 if getattr(p, 'common_overlap', False) else min(p.min_coverage, 0.999)
        crop = self._crop(self.count, cov, keep)
        if cov >= 0.999:
            self.log(_('Only the common overlap of all frames is kept'))
        y0, y1, x0, x1 = crop
        # note only if the object itself (bright area: planet disk / Moon) is thinly covered -
        # not the dark sky of the kept first-frame field around a planet (0.18.13)
        if pmask is not None and pmask.any() and float(np.percentile(self.count[pmask], 1)) < \
                cov * float(np.percentile(self.count, 90)):
            self.log(_('Note: parts of the planet are only contained in some of the frames (planet near the frame edge in some videos) - more noise there.'))
        img = img[y0:y1, x0:x1]
        if p.dispersion and img.ndim == 3:
            from . import dispersion
            box = None
            if p.mode == 'planet':
                mb = cv2.GaussianBlur(img.mean(2), (0, 0), 2.)
                ys, xs = np.nonzero(mb > 0.05 * float(mb.max()))
                if len(ys):
                    m = 16
                    box = (max(int(ys.min()) - m, 0), min(int(ys.max()) + m, img.shape[0]),
                           max(int(xs.min()) - m, 0), min(int(xs.max()) + m, img.shape[1]))
            img, sr, sb = dispersion.correct(img, box)
            self.info.update(dispersion_red=sr, dispersion_blue=sb)
            self.log(_('Dispersion corrected: red %+.2f/%+.2f px, blue %+.2f/%+.2f px (y/x)')
                     % (-sr[0], -sr[1], -sb[0], -sb[1]))
        self.coverage = wacc
        self.info.update(crop=crop, time=time.time() - t0, n_used=len(selected))
        self.log(_('Total: %.1f s') % (time.time() - t0))
        _G.clear()
        return img

    def _auto_tile(self, N):
        """Region size (full res px) for the local selection: 64 px for every object. Split-half
        tests (Jupiter 215 / 328 px, Saturn 230 px, Venus 174 px, Mars 90 px, five Moon videos)
        gave the best or equal results with 64 px; larger regions were mostly slightly worse,
        32 px hardly better but slower."""
        tile = 64
        if self.p.local_selection:
            self.log(_('Region size for the local selection: %d px (automatic)') % tile)
        return tile

    def _part_rotation(self, v):
        """Orientation of every video relative to the first one: direction of the belts
        (structure tensor) in a mean of frames centred on the planet, plus a 180 degree test
        (the hemispheres differ). Sets _G['rot'] (radians per frame, canvas -> frame)."""
        from . import derotation
        p = self.p

        def part_mean(k):
            n0, n1 = int(v.starts[k]), int(v.starts[k + 1])
            idx = np.unique(np.linspace(n0, n1 - 1, min(n1 - n0, 24)).astype(int))
            acc = None
            for i in idx:
                m = _half_mono(_raw(int(i)), p.bayer)
                b = cv2.GaussianBlur(m, (0, 0), 2.)
                b = b - float(np.median(b))
                ys, xs = np.nonzero(b > 0.3 * float(b.max()))
                h, w = m.shape
                M = np.float32([[1, 0, (w - 1) / 2. - xs.mean()], [0, 1, (h - 1) / 2. - ys.mean()]])
                c = cv2.warpAffine(m, M, (w, h), flags=cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_REPLICATE)
                acc = c if acc is None else acc + c
            return acc / len(idx)

        def part_frames(k):
            # single frames, not a mean: the Moon drifts within a video and a mean is smeared
            n0, n1 = int(v.starts[k]), int(v.starts[k + 1])
            idx = np.unique(np.linspace(n0, n1 - 1, min(n1 - n0, FLIP_FRAMES) + 2).astype(int)[1:-1])
            return [_half_mono(_raw(int(i)), p.bayer) for i in idx]

        def rotate(m, th):
            h, w = m.shape
            c, s = math.cos(th), math.sin(th)
            cx, cy = (w - 1) / 2., (h - 1) / 2.
            M = np.float32([[c, -s, cx - c * cx + s * cy], [s, c, cy - s * cx - c * cy]])
            return cv2.warpAffine(m, M, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                  borderMode=cv2.BORDER_REPLICATE)

        def hp(m):
            return m - cv2.GaussianBlur(m, (0, 0), 6.)

        planet = p.derotate if p.derotate in derotation.PLANETS else 'Jupiter'
        m0 = part_mean(0)
        b0 = cv2.GaussianBlur(m0, (0, 0), 2.)
        b0 = b0 - float(np.median(b0))
        bright = b0 > 0.3 * float(b0.max())
        # the test needs a whole disk with a dark sky around it; a Moon or Sun region that fills
        # the frame has no belts and no hemispheres -> a 180 degree "match" would be noise
        bl = b0 + float(np.median(m0))
        lo, hi = np.percentile(bl, (1., 99.5))
        lit = bl > lo + 0.25 * (hi - lo)                # everything clearly above the sky level
        border = np.concatenate([lit[0], lit[-1], lit[:, 0], lit[:, -1]])
        if p.mode != 'planet' or lit.mean() > 0.5 or border.mean() > 0.25:
            self._part_flip(v, part_frames)
            return
        def shape(m):
            # area and outline of the planet (largest bright area; rings included)
            b = cv2.GaussianBlur(m, (0, 0), 2.)
            b = b - float(np.median(b))
            mk = (b > 0.3 * float(b.max())).astype(np.uint8)
            n, lab, st, _c = cv2.connectedComponentsWithStats(mk)
            mk = (lab == 1 + int(np.argmax(st[1:, 4]))).astype(np.uint8)
            cs = cv2.findContours(mk, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[-2]
            return float(mk.sum()), max(cs, key=cv2.contourArea)

        s0 = shape(m0)
        a0 = derotation.band_axis(m0, derotation.estimate(m0, planet, None).axis_deg)
        disk = cv2.erode(bright.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        h0 = hp(m0)
        angles = [0.]
        for k in range(1, len(v.parts)):
            mk = part_mean(k)
            sk = shape(mk)
            ra = sk[0] / s0[0]
            # outline: rotation and scale invariant (Hu moments); same planet <= 0.08,
            # Saturn against Venus >= 0.4, round against Saturn >= 0.7
            ds = float(cv2.matchShapes(s0[1], sk[1], cv2.CONTOURS_MATCH_I1, 0.))
            if not (1. / PLANET_AREA_RATIO <= ra <= PLANET_AREA_RATIO) or ds > PLANET_SHAPE_DIST:
                raise VideoMismatch(
                    _('Video %d (%s) does not show the same planet as the first video (%s): size %.0f%%, '
                      'shape difference %.2f (same planet: size 77-130%%, shape up to %.2f). Stacking '
                      'stopped - please combine only videos of the same object.')
                    % (k + 1, os.path.basename(v.paths[k]), os.path.basename(v.paths[0]),
                       100. * ra, ds, PLANET_SHAPE_DIST))
            ak = derotation.band_axis(mk, derotation.estimate(mk, planet, None).axis_deg)
            d = (ak - a0 + 90.) % 180. - 90.
            cand = {}
            for th in (0., d, d + 180.):
                r = rotate(mk, math.radians(th))
                cand[th] = float(np.corrcoef(hp(r)[disk], h0[disk])[0, 1])
            th = max(cand, key=cand.get)
            c0, cb = cand[0.], cand[th]
            c180 = cand[d + 180.] if th != d + 180. else cand[d]
            th = (th + 180.) % 360. - 180.
            if abs(th) < 0.3:
                th = 0.
            # turn only if the turned image matches clearly; upside down only if it also matches
            # clearly better than the unturned image. Otherwise the videos are taken as they are.
            if th != 0. and (cb < ROT_MIN_MATCH or cb <= c0
                             or (abs(th) > 90. and cb - c0 < ROT_MIN_GAIN)):
                self.log(_('Video %d: no reliable rotation found (match %.3f, unturned %.3f) -> not rotated')
                         % (k + 1, cb, c0))
                th = 0.
            else:
                if th == 0.:
                    self.log(_('Video %d: same orientation as the first video (match %.3f)') % (k + 1, c0))
                else:
                    self.log(_('Video %d: axis %.1f° (first video %.1f°) -> image rotated by %+.1f°%s (match %.3f, unturned %.3f, other side %.3f)')
                             % (k + 1, ak, a0, th, _(' (upside down)') if abs(th) > 90 else '',
                                cb, c0, c180))
            angles.append(th)
        if any(angles):
            rot = np.zeros(v.number, np.float32)
            for k, th in enumerate(angles):
                rot[int(v.starts[k]):int(v.starts[k + 1])] = math.radians(th)
            _G['rot'] = rot
            self.info['part_rotation'] = angles

    def _part_flip(self, v, part_frames):
        """Moon / Sun region or surface mode (no whole disk): was the camera turned between the
        videos (meridian flip, camera taken off)? As in the global alignment: high-pass
        thumbnails, shift by whitened phase correlation, then normalised cross correlation on
        the overlap; for single frames of each video against frames of the first one, with the
        video turned by every angle (coarse 4 degree steps at 160 px, then 0.5 degree at 320 px);
        the best pair counts. No match at any angle -> other region -> stop."""
        def thumb(m, size, th=0.):
            m = m.astype(np.float32)
            if th:
                h, w = m.shape
                M = cv2.getRotationMatrix2D(((w - 1) / 2., (h - 1) / 2.), float(th), 1.)
                m = cv2.warpAffine(m, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)
            s = size / float(max(m.shape))
            t = cv2.resize(m, (max(int(m.shape[1] * s), 16), max(int(m.shape[0] * s), 16)),
                           interpolation=cv2.INTER_AREA)
            t = cv2.GaussianBlur(t, (0, 0), 1.0)
            return t - cv2.GaussianBlur(t, (0, 0), 8. * size / 320.)

        f0 = part_frames(0)
        refs = {}
        for size in (160, THUMB_SIZE):
            refs[size] = []
            for m in f0:
                t = thumb(m, size)
                win = _tukey(t.shape)
                refs[size].append((t, win, np.conj(np.fft.rfft2((t - t.mean()) * win))))

        def ncc(imgs, size, th):
            best = -1.
            for m in imgs:
                t = thumb(m, size, th)
                for ref, win, ref_f in refs[size]:
                    dy, dx = _shift_estimate(ref_f, t, win)
                    c, ov = _overlap_ncc(ref, t, dy, dx)
                    if ov >= 0.2:
                        best = max(best, c)
            return best

        angles = [0.]
        for k in range(1, len(v.parts)):
            fk = part_frames(k)
            coarse = max(np.arange(-180., 180., 4.), key=lambda a: ncc(fk, 160, a))
            fine = np.arange(coarse - 4., coarse + 4.01, 0.5)
            sc = [ncc(fk, THUMB_SIZE, a) for a in fine]
            th = float(fine[int(np.argmax(sc))])
            th = (th + 180.) % 360. - 180.
            rb = max(sc)
            r0 = ncc(fk, THUMB_SIZE, 0.)
            if rb < FOREIGN_MAX_MATCH:
                raise VideoMismatch(
                    _('Video %d (%s) does not show the same region as the first video (%s): '
                      'best cross correlation %.3f at any rotation (same region: about 0.6-1.0, limit 0.45). '
                      'Stacking stopped - please combine only videos of the same region.')
                    % (k + 1, os.path.basename(v.paths[k]), os.path.basename(v.paths[0]), rb))
            gain = FLIP_MIN_GAIN if abs(th) > 90. else 0.05
            if abs(th) >= ROT_MIN_ANGLE and rb >= FLIP_MIN_MATCH and rb - r0 >= gain:
                self.log(_('Video %d: turned by %+.1f° against the first video%s (cross correlation %.3f, unturned %.3f) -> turned back')
                         % (k + 1, th, _(' (upside down)') if abs(th) > 90 else '', rb, r0))
            else:
                if r0 >= FLIP_MIN_MATCH:
                    self.log(_('Video %d: same orientation as the first video (cross correlation %.3f)')
                             % (k + 1, r0))
                else:
                    self.log(_('Video %d: orientation not clear (cross correlation %.3f, best %.3f at %+.1f°) -> not turned')
                             % (k + 1, r0, rb, th))
                th = 0.
            angles.append(th)
        if any(angles):
            rot = np.zeros(v.number, np.float32)
            for k, th in enumerate(angles):
                rot[int(v.starts[k]):int(v.starts[k + 1])] = math.radians(th)
            _G['rot'] = rot
            self.info['part_rotation'] = angles

    def _warn_rotation(self, ref, t):
        """Without derotation: red log line if the planet rotates too far during the recording."""
        from . import rotcheck
        planet = rotcheck.planet_from_name(self.path)
        if planet == '' or (planet is None and self.p.mode != 'planet'):
            return
        try:
            from .rectime import recording_start
            re_px = rotcheck.radius(ref, planet or 'Jupiter', recording_start(self.path)[0])
            txt = rotcheck.missing(self.path, float(np.ptp(t)), re_px, self.p.mode, self.p.derotate,
                                   len(getattr(self.video, 'parts', [0])) > 1)
        except Exception:                               # only a hint: never stop stacking
            return
        if txt:
            self.log(txt)

    def _note_transits(self, t):
        """"Track moons" is off: orange log line if moons / shadows cross Jupiter's disk."""
        from . import rotcheck
        try:
            from .rectime import recording_start
            t0, _src, known = recording_start(self.path)
            txt = rotcheck.transits(self.path, t0 + float(t.min() - _G['times'].min()) if known else None,
                                    float(np.ptp(t)), _G['derot'][0].re, self.p.mode, self.p.derotate, False)
        except Exception:                               # only a hint: never stop stacking
            return
        if txt:
            self.log(txt)

    def _setup_derotation(self, ref, selected, ref_idx, hh, hw):
        from . import derotation
        from .video import start_time_from_name
        p = self.p
        t = time.time()
        times, how = _G['times'], self.times_info
        t_own = float(np.median(times[np.asarray(ref_idx)]))
        t_ref = t_own if p.ref_time is None else float(p.ref_time)
        self.log(_('Derotation: reference time %.1f min after start (recording %.1f min)')
                 % ((t_ref - times.min()) / 60., (times.max() - times.min()) / 60.))
        span = float(times.max() - times.min())
        w = math.radians(derotation.omega_deg_per_s(p.derotate))
        # tilt of the axis towards the Earth (sub-Earth latitude) from the recording date
        if p.derot_tilt is None:
            from .video import read_sidecar
            sc = read_sidecar(self.path)
            t_abs, src = (sc['start'], _('date from %s') % sc['file']) if sc and 'start' in sc \
                else (start_time_from_name(self.path), _('date from file name'))
            if t_abs is None:
                try:
                    t_abs, src = os.path.getmtime(self.path), _('file date')
                except OSError:
                    t_abs, src = time.time(), _('today')
            B = derotation.sub_earth_latitude(p.derotate, t_abs)
            tilts = (abs(B), -abs(B)) if abs(B) >= 0.5 else (0.,)
            self.log(_('Derotation: tilt of the axis towards Earth %.1f° (ephemeris, %s %s)')
                     % (abs(B), src, time.strftime('%Y-%m-%d', time.localtime(t_abs))))
        else:
            tilts = (float(p.derot_tilt),)
            self.log(_('Derotation: tilt of the axis towards Earth %+.1f° (given)') % p.derot_tilt)
        self._cm, t_abs_start = None, None
        # central meridian at the reference time (for the grid and for WinJUPOS etc.)
        try:
            from .rectime import recording_start
            t0, src, ok = recording_start(self.path)
            if ok:
                t_abs_start = t0
                t_cm = t0 + (t_ref - float(times.min()))
                cm = derotation.central_meridian_text(p.derotate, t_cm)
                self._cm = (cm, t_cm, derotation.central_meridian(p.derotate, t_cm)[0])
                self.log(_('Central meridian at the reference time %s UTC (%s): %s') % (
                    time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(t_cm)), src, cm))
            else:
                self.log(_('Central meridian: no recording time found (only the file date)'))
        except Exception as ex:                         # never stop stacking for this
            self.log(_('Central meridian not computed: %s') % ex)
        geom_h = derotation.estimate(ref, p.derotate, p.derot_axis, tilts[0])
        geom = geom_h.scaled(0.5)                       # full res canvas coordinates
        self.log(_('Derotation %s: recording time %.1f min (time from %s), rotation %.1f°, axis %.1f°%s, radius %.0f px')
                 % (p.derotate, span / 60., how, math.degrees(w * span), geom.axis_deg,
                    '' if p.derot_axis is None else _(' (given)'), geom.re))
        if p.ref_time is None and math.degrees(w * span) < 0.2:
            self.log(_('Derotation: rotation too small, not needed'))
            return None
        # direction of rotation (depends on the optics: mirror images, camera angle) and which
        # pole is tilted towards us: test the combinations on the earliest and latest frames
        sel_t = np.asarray(selected)[np.argsort(times[np.asarray(selected)])]
        k = max(len(sel_t) // 6, 5)
        early, late = list(sel_t[:k]), list(sel_t[-k:])
        # sign convention for the user: direction in which the clouds move in the image
        # (+1 = to the right, -1 = to the left; with a horizontal axis: down / up)
        ev = geom.e
        horiz = abs(ev[0]) >= abs(ev[1])
        img_s = (1. if ev[0] > 0 else -1.) if horiz else (1. if ev[1] > 0 else -1.)

        def dir_word(sg):
            s_ = sg * img_s
            return (_('to the right') if s_ > 0 else _('to the left')) if horiz else \
                (_('downwards') if s_ > 0 else _('upwards'))
        signs = (1., -1.) if not p.derot_sign else ((1. if p.derot_sign > 0 else -1.) * img_s,)
        if len(tilts) * len(signs) == 1:
            sign, tilt = signs[0], tilts[0]
            scores = None
        else:
            scores = {}
            g2 = geom.scaled(2.)
            yy, xx = np.mgrid[0:hh, 0:hw]
            u = ((xx - g2.cx) * g2.e[0] + (yy - g2.cy) * g2.e[1]) / g2.re
            v = ((xx - g2.cx) * g2.a[0] + (yy - g2.cy) * g2.a[1]) / g2.ra
            inner = u * u + v * v < 0.7
            # every frame is read once and derotated with all combinations (0.18.1); small
            # parts (about 4 frames) so that all cores work and the progress bar moves
            combos, keys = [], []
            for tl in tilts:
                gt = derotation.estimate(ref, p.derotate, p.derot_axis, tl).scaled(0.5)
                for sg in signs:
                    combos.append((gt, sg * w * (times - t_ref)))
                    keys.append((sg, tl))
            _G['derot_combos'] = combos
            nb = max(1, min(len(early) // 4, 4 * self._nproc()))
            parts = [('e', list(c)) for c in np.array_split(early, nb) if len(c)] + \
                    [('l', list(c)) for c in np.array_split(late, nb) if len(c)]
            parts = [(j,) + pt for j, pt in enumerate(parts)]
            res = sorted(self._pool_map(_segment_combos_part, parts, _('Derotation'), chunks=1),
                         key=lambda r: r[0])           # fixed order of the sums
            res = [r[1:] for r in res]
            _G.pop('derot_combos', None)
            for k, key in enumerate(keys):
                sums = {}
                for seg, (acc, wa) in res:
                    a0, w0 = sums.get(seg, (0., 0.))
                    sums[seg] = (a0 + acc[k], w0 + wa[k])
                a = sums['e'][0] / np.maximum(sums['e'][1], 1e-3)
                b = sums['l'][0] / np.maximum(sums['l'][1], 1e-3)
                ha = a - cv2.GaussianBlur(a, (0, 0), 4.)
                hb = b - cv2.GaussianBlur(b, (0, 0), 4.)
                scores[key] = float(np.corrcoef(ha[inner], hb[inner])[0, 1])
            sign, tilt = max(scores, key=scores.get)
            self.log(_('Derotation: match early/late: ') + ', '.join(
                _('clouds %s%s %.4f') % (dir_word(sg),
                                        '' if len(tilts) == 1 else
                                        _(' / upper pole %s') % (_('towards us') if tl > 0 else _('away')), sc)
                for (sg, tl), sc in sorted(scores.items(), key=lambda kv: -kv[1])))
        if p.derot_sign:
            self.log(_('Derotation: clouds move %s in the image (given)') % dir_word(sign))
        else:
            self.log(_('Derotation: clouds move %s in the image (automatic)') % dir_word(sign))
            alt = [sc for (sg, tl), sc in scores.items() if sg != sign] if scores else []
            if alt and scores[(sign, tilt)] - max(alt) < 0.003:
                rot = math.degrees(w * span)
                self.log(_('Derotation: direction of rotation uncertain (difference %.4f). With %.1f° rotation a wrong direction makes at most about %.1f px; otherwise set it under "Direction".')
                         % (scores[(sign, tilt)] - max(alt), rot,
                            2 * math.radians(rot / 2) * geom.re))
        if tilt:
            self.log(_('Derotation: %s pole in the image is tilted %.1f° towards us')
                     % (_('upper') if tilt > 0 else _('lower'), abs(tilt)))
        geom = derotation.estimate(ref, p.derotate, p.derot_axis, tilt).scaled(0.5)
        deltas = sign * w * (times - t_ref)
        if p.ref_time is not None:
            # all frames lie on one side of the reference time: visibility weights relative to
            # the frame that is closest to it (otherwise almost no weight is left at the limb)
            geom.base = float(deltas[int(np.argmin(np.abs(deltas)))])
            if p.derotate == 'Jupiter' and t_abs_start is not None:
                from .galilean import sun_angle
                geom = derotation.true_disk(geom, sign, sun_angle(t_abs_start))
        _G['derot'] = (geom, deltas)
        self.info['derot_geom'] = geom          # full res canvas coordinates
        self.info['derotation'] = dict(axis=geom.axis_deg, re=geom.re, sign=sign,
                                       direction=dir_word(sign), user=sign * img_s,
                                       minutes=span / 60., tilt=tilt, t_own=t_own)
        if self._cm:
            self.info['derotation'].update(cm=self._cm[0], cm_time=self._cm[1], cm0=self._cm[2])
        self.notify('derotation', dict(self.info['derotation']))
        # reference again, now derotated
        ref0 = ref
        _G.pop('coarse_ref', None)
        rr = self._pool_map(_ref_frame, list(ref_idx), _('Reference'), chunks=1)
        acc = sum(r[1] for r in rr)
        wa = sum(r[2] for r in rr)
        ref = acc / np.maximum(wa, 1e-3)
        ref[wa < 0.5] = ref[wa >= 0.5].mean() if (wa >= 0.5).any() else 0
        if p.ref_time is None:
            _G['shade'] = derotation.shade_table(ref, geom.scaled(2.))
        else:
            # the light on the disk comes from the image before the rotation; the rotated
            # reference gets the light that belongs to the reference time
            g2 = geom.scaled(2.)
            _G['shade'] = derotation.shade_table(ref0, g2.visible())
            d_own = sign * w * (t_own - t_ref)
            if d_own:
                sh = derotation.shade_image(_G['shade'], g2.visible(), ref.shape)
                ox, oy = g2.offsets(ref.shape, d_own)
                yy, xx = _grid(*ref.shape)
                ref = ref * _shade_gain(sh, sh, xx + ox, yy + oy)
        self.log(_('Derotation prepared: %.1f s') % (time.time() - t))
        return ref

    def _setup_transits(self, selected, ref_idx, hh, hw):
        """Moons and moon shadows in front of Jupiter's disk (0.19.0, see transit.py): tracks from
        the ephemeris, checked in the images; returns the reference without them, or None."""
        from . import transit, derotation
        from .galilean import sun_angle
        from .rectime import recording_start
        t = time.time()
        times, sel = _G['times'], np.sort(np.asarray(selected))
        geom, deltas = _G['derot']
        t0, _src, known = recording_start(self.path)
        if not known:
            self.log(_('Transits: no recording time found, moons and shadows in front of the disk are not corrected'))
            return None
        sign = self.info['derotation']['sign']
        disk = transit.Disk(geom, sign, sun_angle(t0))
        ta, tb = float(times[sel].min()), float(times[sel].max())
        t_ref = float(np.median(times[np.asarray(ref_idx)]))
        # north end of the axis: from the tilt; both ends are tested in the image
        B = derotation.sub_earth_latitude('Jupiter', t0)
        if abs(B) >= 0.5 and geom.b:
            prior, sure = (1 if geom.b * B > 0 else -1), True
        else:                       # axis (almost) upright to us: assume an image that is not mirrored
            ev, nv = transit.orientation(geom, sign, 1)
            prior, sure = (1 if ev[0] * nv[1] - ev[1] * nv[0] < 0 else -1), False
        tt = np.unique(np.concatenate([np.linspace(ta, tb, max(2, int((tb - ta) / 30.) + 2)), [t_ref]]))
        found = transit.find(tt, t0 - float(times.min()), geom, sign, prior)
        if not found:
            self.log(_('Transits: no moon and no shadow in front of the disk during this recording'))
            return None
        names = lambda f: ', '.join(_(n) if k == 'moon' else _('shadow of %s') % _(n)
                                    for n, k, *_r in f)
        self.log(_('Transits: in front of the disk according to the ephemeris: %s') % names(found))

        def make(north, off=None):
            ev, nv = transit.orientation(geom, sign, north)
            out = []
            for k, (n, kind, r, xyz) in enumerate(found):
                s = transit.Spot(n, kind, r * disk.re)
                o = (0., 0.) if off is None else off[k]
                s.P, s.on, s.edge = s.track(tt, xyz, times, disk, ev, nv, o)
                pr, onr, edr = s.track(tt, xyz, np.array([t_ref]), disk, ev, nv, o)
                s.P_ref, s.on_ref, s.edge_ref = pr[0], bool(onr[0]), bool(edr[0])
                out.append(s)
            return out

        # motion relative to the clouds (px over the recording)
        def motion(s):
            k = sel[s.on[sel]]
            if len(k) < 2:
                return 0.
            k = k[np.argsort(times[k])]
            q = [transit.cloud_place(s.P[j], float(deltas[j]), geom, _G['canvas']) for j in (k[0], k[-1])]
            return float(np.hypot(*(q[1] - q[0])))
        _G['canvas'] = (2 * hh, 2 * hw)
        spots = make(prior)
        mot = [motion(s) for s in spots]
        if max(mot) < transit.MIN_MOTION:
            self.log(_('Transits: they move at most %.1f px relative to the clouds, no correction needed')
                     % max(mot))
            return None
        # time bins: little motion within one bin
        span = max(tb - ta, 1e-3)
        nb = int(np.clip(math.ceil(max(mot) / transit.BIN_MOTION), 3, transit.MAX_BINS))
        bins = np.clip(((times - ta) / span * nb).astype(int), 0, nb - 1)
        used = np.unique(bins[sel])
        lut = np.zeros(nb, int)
        lut[used] = np.arange(len(used))
        bins, nb = lut[bins], len(used)
        if nb < 2:
            return None
        # mean images of the bins (best frames of each bin)
        q = self.info['quality']
        segs = []
        for k in range(nb):
            a = sel[bins[sel] == k]
            segs.append(sorted(int(x) for x in a[np.argsort(-q[a])][:max(10, 600 // nb)]))
        raw = self._pool_map(_transit_mean, list(enumerate(segs)), _('Moons in front of the disk'),
                             frames=sum(len(a) for a in segs))
        raw.sort(key=lambda r: r[0])
        # are they where the ephemeris puts them?
        gh = geom.scaled(2.)
        search = max(0.05 * gh.re, 2.)
        best, scores = None, []
        for north in (prior, -prior):
            res, score = [], 0.
            for s in make(north):
                ks = [k for k in range(nb) if s.on[segs[k]].all()]
                z, ox, oy = transit.contrast([raw[k][3] for k in ks],
                                             [s.P[segs[k]].mean(0) / 2. for k in ks],
                                             s.r / 2., gh, search) if ks else (0., 0., 0.)
                inside = max(abs(ox), abs(oy)) < 0.8 * search
                dark = s.kind == 'shadow' or s.name in ('Ganymede', 'Callisto')
                ok = inside and abs(z) >= 6. and (z < 0 or not dark)
                res.append((ok, z, 2 * ox, 2 * oy))
                score += abs(z) if ok else 0.
            scores.append(score)
            if best is None or score > 1.2 * best[0]:
                best = (score, north, res)
        score, north, res = best
        # Io and Europa are as bright as the clouds: not seeing them says nothing about the clock,
        # they follow the calculated track without being measured
        bright = [k == 'moon' and n in ('Io', 'Europa') for n, k, *_r in found]
        blind = score <= 0. and all(bright)
        if blind:
            north = prior
        if score <= 0. and not blind:
            self.log(_('Note: none of them is visible at the calculated place, no correction. '
                       'Please check the recording time (clock, time zone).'))
            return None
        sure = sure or max(scores) > 1.2 * min(scores)
        # one common offset (geometry of the disk, clock) from the clearest spot: a faint moon next
        # to another one would otherwise be mistaken for it
        # (a shadow if there is one: the contrast of a moon near the limb is less certain)
        top = max(((f[1] == 'shadow', abs(r[1]), r) for f, r in zip(found, res) if r[0]),
                  key=lambda c: c[:2], default=(0, 0, (True, 0., 0., 0.)))[2]
        res = [(r[0] and math.hypot(r[2] - top[2], r[3] - top[3]) <= max(2.5, 0.03 * geom.re),) + r[1:]
               for r in res]
        off = [top[2:]] * len(res)
        # a faint moon that touches another spot at the reference time is left as it is: one covers
        # the other there, the brightness changes do not add up
        every = make(north, off)
        close = [not r[0] and any(a.on_ref and b.on_ref and
                                  math.hypot(*(a.P_ref - b.P_ref)) < a.r + b.r
                                  for b in every if b is not a) for a, r in zip(every, res)]
        for (n, kind, r, _x), m, (o_, z, ox, oy), cl, br in zip(found, mot, res, close, bright):
            nm = names([(n, kind)])
            if m < transit.MIN_MOTION:
                self.log(_('  %s: moves only %.1f px relative to the clouds, no correction needed') % (nm, m))
            elif o_:
                self.log(_('  %s: found %.1f px beside the calculated place, moves %.1f px relative to the clouds')
                         % (nm, math.hypot(ox, oy), m))
            elif not (sure or br) or cl:
                self.log(_('  %s: not clearly visible, not corrected') % nm)
            else:
                self.log(_('  %s: hardly stands out from the clouds, corrected along the calculated track, moves %.1f px relative to the clouds')
                         % (nm, m))
        if blind:
            self.log(_('Note: these moons cannot be measured in front of the clouds; the correction relies on the '
                       'recording time (clock right within a few minutes).'))
        # a spot that keeps pace with the clouds stays in the cloud image
        spots = [s for s, r, m, cl, br in zip(every, res, mot, close, bright)
                 if (r[0] or ((sure or br) and not cl)) and m >= transit.MIN_MOTION]
        # near or beyond the limb at the reference time: cannot be put back there
        for s in spots:
            if s.edge_ref:
                self.log(_('  %s: at the limb at the reference time, not corrected') % names([(s.name, s.kind)]))
        spots = [s for s in spots if not s.edge_ref and s.on[sel].any()]
        if not spots:
            return None
        # radius of the area that belongs to a spot: its disk plus the blur of the image
        radii = [s.r + max(0.13 * geom.re, 9.) for s in spots]
        seg_t = [float(np.mean(times[s])) for s in segs]
        rep = [int(s[int(np.argmin(np.abs(times[s] - m_)))]) for s, m_ in zip(segs, seg_t)]

        def places(s):
            return np.array([transit.cloud_place(s.P[i], float(deltas[i]), geom, _G['canvas'])
                             for i in rep if s.on[i] or s.edge[i]] + ([s.P_ref] if s.on_ref else []))
        bx = transit.boxes(spots, None, places, radii, _G['canvas'])
        sp = dict(spots=spots, radii=radii, boxes=bx, bin=bins, nbins=nb, rep=rep, t_ref=t_ref)
        # first separation at half resolution: spots for the reference and the flow
        half = [None] * len(spots)
        I = np.stack([r[1] for r in raw])
        W = np.stack([r[2] for r in raw])
        for (y0, y1, x0, x1), js in bx:
            b = (y0 // 2, min((y1 + 1) // 2, hh), x0 // 2, min((x1 + 1) // 2, hw))
            _c, S = self._separate(sp, js, I[:, b[0]:b[1], b[2]:b[3]], W[:, b[0]:b[1], b[2]:b[3]], b, 2.)
            for j, s_ in zip(js, S):
                half[j] = s_
        sp['half'] = half
        _G['spots'] = sp
        # reference again, now without the spots
        _G.pop('coarse_ref', None)
        rr = self._pool_map(_ref_frame, list(ref_idx), _('Reference'), chunks=1)
        acc = sum(r[1] for r in rr)
        wa = sum(r[2] for r in rr)
        ref = acc / np.maximum(wa, 1e-3)
        ref[wa < 0.5] = ref[wa >= 0.5].mean() if (wa >= 0.5).any() else 0
        self.info['transits'] = [(s.name, s.kind, float(s.P_ref[0]), float(s.P_ref[1]), s.on_ref)
                                 for s in spots]
        self.log(_('Transits: clouds and spots are stacked separately, each along its own track (%.1f s)')
                 % (time.time() - t))
        return ref

    def _separate(self, sp, js, I, W, box, scale):
        """transit.separate for the spots js in one box at the resolution full / scale."""
        from . import transit
        geom, deltas = _G['derot']
        g = geom.scaled(scale)
        shape = tuple(int(n / scale) for n in _G['canvas'])
        y0, y1, x0, x1 = box
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        places = [[] for _j in js]
        W = np.array(W, np.float32)
        for k in range(len(I)):
            i = sp['rep'][k]
            ax, ay = xx, yy
            if float(deltas[i]) != 0.:
                ox, oy = g.offsets(shape, float(deltas[i]))
                ax, ay = xx + ox[y0:y1, x0:x1], yy + oy[y0:y1, x0:x1]
            for n, j in enumerate(js):
                s = sp['spots'][j]
                dx, dy = ax - s.P[i][0] / scale, ay - s.P[i][1] / scale
                places[n].append((dx, dy) if s.on[i] else None)
                if s.edge[i]:                    # crossing the limb: these pixels do not count
                    f = np.clip(2.5 * (np.hypot(dx, dy) * scale / sp['radii'][j] - 0.8), 0., 1.)
                    W[k] *= 1e-3 + 0.999 * f * f * (3. - 2. * f)
        radii = [sp['radii'][j] / scale for j in js]
        if I.ndim == 3:
            return transit.separate(I, W, places, radii)
        r = [transit.separate(I[..., c], W, places, radii) for c in range(I.shape[3])]
        return np.stack([a[0] for a in r], -1), \
            [np.stack([a[1][n] for a in r], -1) for n in range(len(js))]

    def _with_spots(self, ref):
        """Reference for the display: the spots at their places at the reference time."""
        sp = _G.get('spots')
        if sp is None:
            return ref
        from .transit import sample
        yy, xx = np.mgrid[0:ref.shape[0], 0:ref.shape[1]].astype(np.float32)
        out = ref.copy()
        for s, S in zip(sp['spots'], sp['half']):
            if s.on_ref:
                out += sample(S, xx - s.P_ref[0] / 2., yy - s.P_ref[1] / 2.)
        return out

    def _solve_spots(self, acc, wacc):
        """Separate clouds and spots in the bin sums of the stacking and put clouds + spot at the
        reference time into the sums (in place). Returns [(box, clouds without spots)]."""
        from . import transit
        sp = _G['spots']
        out = []
        for n, (box, js) in enumerate(sp['boxes']):
            y0, y1, x0, x1 = box
            sa = sum(a[n][0] for a in _G['spot_acc'])
            sw = sum(a[n][1] for a in _G['spot_acc'])
            I = sa / np.maximum(sw, 1e-6)[(...,) + (None,) * (sa.ndim - 3)]
            C, S = self._separate(sp, js, I, sw, box, 1.)
            img = C.copy()
            yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
            for j, s_ in zip(js, S):
                s = sp['spots'][j]
                if s.on_ref:
                    img += transit.sample(s_, xx - s.P_ref[0], yy - s.P_ref[1])
            w = wacc[y0:y1, x0:x1]
            acc[y0:y1, x0:x1] = img * (w[..., None] if img.ndim == 3 else w)
            out.append((box, C))
        _G['spot_acc'] = None
        return out

    def _find_moons(self, ref, selected, ref_idx, hh, hw):
        """Moons = point-like sources outside the planet. Their track (position over time) is
        measured in mean images of time segments (noise down by sqrt(frames per segment)) and
        fitted with a straight line (quadratic for long recordings)."""
        t = time.time()
        sel = np.sort(np.asarray(selected))
        # segments: at least 6 (with 3 the straight line fit has one degree of freedom only, the
        # motion error comes out huge and a bright moon of a short clip was reported as 'none')
        K = int(np.clip(len(sel) // 15, 3, 12))
        segs = [list(a) for a in np.array_split(sel, K)]
        res = self._pool_map(_segment_mean, segs, _('Searching moons outside the planet\'s disk'),
                             frames=len(sel))
        res.sort(key=lambda r: r[1])
        shifts = _G['shifts']
        seg_shift = np.array([shifts[sg].mean(0) for sg in segs])      # (dy, dx) per segment
        # planet mask (half res)
        rb = cv2.GaussianBlur(ref, (0, 0), 2.)
        rb = rb - float(np.median(rb))
        planet = (rb > 0.2 * float(rb.max())).astype(np.uint8)     # ~ limb, without the glow
        # keep only the largest blob (the planet incl. rings), moons are separate
        n, lab, st, _u = cv2.connectedComponentsWithStats(planet)
        if n > 1:
            planet = (lab == 1 + int(np.argmax(st[1:, 4]))).astype(np.uint8)
        pys, pxs = np.nonzero(planet)
        p_cx, p_cy = float(pxs.mean()) * 2, float(pys.mean()) * 2              # full res
        p_r = float(np.sqrt(planet.sum() / np.pi)) * 2                          # full res
        arms = _ring_arms(rb, planet, p_r / 2)
        if arms is not None:
            planet = np.maximum(planet, arms)
            self.log(_('Moons outside the planet\'s disk: the thin ring is left out of the search (moons in front of it are not tracked)'))
        planet_full = cv2.resize(planet, (planet.shape[1] * 2, planet.shape[0] * 2),
                                 interpolation=cv2.INTER_NEAREST)
        dist_planet = cv2.distanceTransform((planet_full == 0).astype(np.uint8), cv2.DIST_L2, 5)
        planet = cv2.dilate(planet, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        out = planet == 0
        hh_, ww_ = planet.shape
        border = np.zeros_like(out)
        border[12:hh_ - 12, 12:ww_ - 12] = True
        # only where every segment is fully covered (at the coverage edge the mean of few,
        # differently shifted frames is noisy and gives false 'moons')
        cov = np.min(np.stack([r[2] for r in res]), axis=0)
        border &= cv2.erode((cov > 0.97).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        def highpass(img):
            # blob detector: the weaker principal curvature of the smoothed image (Hessian).
            # A moon is curved downwards in every direction, the limb or the ring glow only
            # across; a faint moon on the steep glow next to the limb is found as well.
            s = cv2.GaussianBlur(img.astype(np.float32), (0, 0), 1.5)
            ixx = cv2.Sobel(s, cv2.CV_32F, 2, 0, ksize=3)
            iyy = cv2.Sobel(s, cv2.CV_32F, 0, 2, ksize=3)
            ixy = cv2.Sobel(s, cv2.CV_32F, 1, 1, ksize=3)
            lmax = 0.5 * (ixx + iyy + np.sqrt((ixx - iyy) ** 2 + 4 * ixy * ixy))
            return -lmax

        def noise_map(hp):
            # local noise (robust), so that faint moons near bright rings are judged fairly
            v_ = hp[out & border]
            g = 1.4826 * float(np.median(np.abs(v_ - np.median(v_)))) + 1e-6
            a = np.minimum(np.abs(hp), 3 * g) * (out & border)
            w = cv2.GaussianBlur((out & border).astype(np.float32), (0, 0), 12) + 1e-6
            return np.maximum(1.25 * cv2.GaussianBlur(a, (0, 0), 12) / w, 0.5 * g)

        times = _G['times']
        span = float(times[sel].max() - times[sel].min()) + 1e-6
        # 1. candidates on the mean of all segments (noise lower by sqrt(K) than per segment)
        total = sum(r[0] for r in res) / len(res)
        glow = _glow_model(total, p_cx / 2, p_cy / 2, 0.8 * p_r / 2)
        hs = highpass(total - glow)
        ns = noise_map(hs)
        m = ((hs > 5 * ns) & out & border).astype(np.uint8)
        n, lab, st, cen = cv2.connectedComponentsWithStats(m)
        cands = []
        for j in range(1, n):
            if st[j, 4] < 2:
                continue
            ys, xs = np.nonzero(lab == j)
            k = int(np.argmax(hs[ys, xs]))
            cands.append((float(xs[k]), float(ys[k]), float(hs[ys[k], xs[k]] / ns[ys[k], xs[k]]),
                          int(st[j, 4])))
        if not cands:
            self.log(_('Moons outside the planet\'s disk: none found'))
            return None
        # 2. follow every candidate through the segments (search window = plausible motion)
        seg_hp = [highpass(r[0] - glow) for r in res]
        seg_ns = [noise_map(h) for h in seg_hp]
        rs = int(math.ceil(3 + 1.5 * (p_r / 2) * span / 3600.))      # half res px
        moons = []
        n_static, static = 0, []
        t_ref = float(np.median(times[np.asarray(ref_idx)]))
        for cx0, cy0, snr0, area0 in sorted(cands, key=lambda c: -c[2]):
            pts = []
            for k, (img, tm, _c) in enumerate(res):
                h_, n_ = seg_hp[k], seg_ns[k]
                y0, y1 = max(int(cy0) - rs, 0), min(int(cy0) + rs + 1, hh_)
                x0, x1 = max(int(cx0) - rs, 0), min(int(cx0) + rs + 1, ww_)
                win = h_[y0:y1, x0:x1] * out[y0:y1, x0:x1]
                yy_, xx_ = np.unravel_index(int(np.argmax(win)), win.shape)
                py_, px_ = y0 + yy_, x0 + xx_
                pk = float(h_[py_, px_] / n_[py_, px_])
                if not pk >= 2.5:           # too weak (or not a number)
                    continue
                # sub-pixel position: Gaussian weighted centroid, re-centred iteratively
                # (a fixed box centroid is pulled to the pixel grid and shortens the track)
                a0, a1 = max(py_ - 4, 0), min(py_ + 5, hh_)
                b0, b1 = max(px_ - 4, 0), min(px_ + 5, ww_)
                gy, gx = np.mgrid[a0:a1, b0:b1].astype(np.float64)
                sub = h_[a0:a1, b0:b1].astype(np.float64)
                ex, ey = float(px_), float(py_)
                for _u in range(8):
                    wv = np.maximum(sub, 0) * np.exp(-((gx - ex) ** 2 + (gy - ey) ** 2) / (2 * 1.5 ** 2))
                    sw = wv.sum() + 1e-12
                    nx, ny = float((gx * wv).sum() / sw), float((gy * wv).sum() / sw)
                    nx = min(max(nx, px_ - 2.), px_ + 2.)
                    ny = min(max(ny, py_ - 2.), py_ + 2.)
                    done_ = abs(nx - ex) + abs(ny - ey) < 1e-3
                    ex, ey = nx, ny
                    if done_:
                        break
                pts.append((k, tm, ex, ey, pk, area0))
            pts = np.array(pts) if pts else np.zeros((0, 6))
            if len(pts) < max(3, int(0.6 * K + 0.5)):
                continue
            tt, xx, yy = pts[:, 1], pts[:, 2] * 2, pts[:, 3] * 2      # full res
            # fixed in sensor coordinates (hot pixel, dust)? then it is no moon
            ks = pts[:, 0].astype(int)
            sx, sy = xx + seg_shift[ks, 1], yy + seg_shift[ks, 0]
            if (np.ptp(sx) ** 2 + np.ptp(sy) ** 2) < 1.0 and (np.ptp(xx) ** 2 + np.ptp(yy) ** 2) > 2.:
                continue
            # straight line; curvature only for long recordings (> 20 min) with enough points
            deg = 2 if (len(pts) >= 6 and span > 1200.) else 1
            px = np.polyfit(tt, xx, deg)
            py = np.polyfit(tt, yy, deg)
            resid = np.hypot(np.polyval(px, tt) - xx, np.polyval(py, tt) - yy)
            keep = resid < max(1.5, 3 * np.median(resid))
            if keep.sum() >= 3 and keep.sum() < len(pts):
                px = np.polyfit(tt[keep], xx[keep], min(deg, int(keep.sum()) - 2))
                py = np.polyfit(tt[keep], yy[keep], min(deg, int(keep.sum()) - 2))
            # uncertainty of the movement over the run (from the scatter of the positions)
            tk, xk, yk = tt[keep], xx[keep], yy[keep]
            nfree = max(int(keep.sum()) - 2, 1)
            sres = math.sqrt(float(((np.polyval(px, tk) - xk) ** 2 + (np.polyval(py, tk) - yk) ** 2)
                                   .sum()) / (2 * nfree))
            s_move = sres * span / math.sqrt(float(((tk - tk.mean()) ** 2).sum()) + 1e-9)
            # skip duplicates
            x_ref, y_ref = float(np.polyval(px, t_ref)), float(np.polyval(py, t_ref))
            if not (np.isfinite(x_ref) and np.isfinite(y_ref)):
                continue                    # no usable track
            if any(np.hypot(x_ref - m[0], y_ref - m[1]) < 6 for m in moons + static):
                continue
            # radius of the corrected disk: from the blob size, but a moon is small compared
            # to the planet (Galilean moons < 4 % of Jupiter's radius, plus seeing)
            R = float(max(6., 2. * np.sqrt(np.median(pts[:, 5]) / np.pi) * 2 + 4))
            R = min(R, max(8., 0.12 * p_r + 6.))
            t0_, t1_ = float(times[sel].min()), float(times[sel].max())
            move = np.hypot(np.polyval(px, t1_) - np.polyval(px, t0_),
                            np.polyval(py, t1_) - np.polyval(py, t0_))
            snr = float(np.median(pts[:, 4])) / np.sqrt(len(sel) / K)
            if move < max(0.3, 3. * s_move):
                iy = int(np.clip(round(y_ref), 0, dist_planet.shape[0] - 1))
                ix = int(np.clip(round(x_ref), 0, dist_planet.shape[1] - 1))
                if s_move >= 0.5 and (float(np.median(pts[:, 4])) < 8. or dist_planet[iy, ix] < 16.):
                    continue                # weak or right at the limb: probably no moon
                n_static += 1
                static.append((x_ref, y_ref))
                if s_move < 0.5:
                    self.log(_('Moon outside the planet\'s disk at x=%.0f y=%.0f: no measurable motion (%.1f ± %.1f px), no tracking needed') % (x_ref, y_ref, move, s_move))
                else:
                    self.log(_('Moon outside the planet\'s disk at x=%.0f y=%.0f: motion not measurable in this short / '
                               'unsteady recording (%.1f ± %.1f px), not tracked')
                             % (x_ref, y_ref, move, s_move))
                continue                    # does not move (measurably): nothing to correct
            # plausible speed: moons move at most ~1 planet radius per hour relative to the planet
            if move > 1.5 * p_r * (t1_ - t0_) / 3600. + 1. + 3. * s_move:
                self.log(_('Moons outside the planet\'s disk: track at x=%.0f y=%.0f rejected (moves %.0f px, too fast)')
                         % (x_ref, y_ref, move))
                continue
            # the corrected disk must not reach the planet (it would copy planet pixels)
            iy = int(np.clip(round(y_ref), 0, dist_planet.shape[0] - 1))
            ix = int(np.clip(round(x_ref), 0, dist_planet.shape[1] - 1))
            gap = float(dist_planet[iy, ix]) - 2.
            if gap < 6.:
                self.log(_('Moons outside the planet\'s disk: object at x=%.0f y=%.0f too close to the planet, not tracked')
                         % (x_ref, y_ref))
                continue
            R = min(R, gap - 4. - move)
            if R < 4.:
                continue
            moons.append((x_ref, y_ref, R, _Track(px, py), t_ref, move, snr))
        for m in moons:
            self.log(_('Moon outside the planet\'s disk at x=%.0f y=%.0f: moves %.1f px, S/N per frame about %.1f')
                     % (m[0], m[1], m[5], m[6]))
        if not moons:
            self.log(_('Moons outside the planet\'s disk: %d found, none moves noticeably (no tracking needed)') % n_static
                     if n_static else _('Moons outside the planet\'s disk: none found'))
            return None
        self.log(_('Moons outside the planet\'s disk: %d found and tracked (%.1f s)') % (len(moons), time.time() - t))
        self.info['moons'] = [(m[0], m[1], m[5], m[6]) for m in moons]
        return [m[:5] for m in moons]

    def _stack(self, ref, selected, wgrid, H, W, hh, hw, stage):
        p, v = self.p, self.video
        t = time.time()
        lo = float(np.percentile(ref, 0.05))
        hi = lo + (float(ref.max()) - lo) * 1.6        # headroom for sharper / brighter frames
        if p.mode == 'planet':
            lo = 0.
        fs = max(2, int(p.flow_scale))
        sub = fs // 2
        fh, fw = hh // sub, hw // sub
        reff = cv2.resize(ref, (fw, fh), interpolation=cv2.INTER_AREA) if sub > 1 else ref
        reffb = cv2.GaussianBlur(reff, (0, 0), 0.6)
        ref8 = _to8(reffb, lo, hi)
        # flow box (planet: object + margin; surface: everything)
        if p.mode == 'planet':
            rb = cv2.GaussianBlur(reff, (0, 0), 2.)
            ys, xs = np.nonzero(rb > 0.05 * float(rb.max()))
            mg = p.object_margin // fs
            box = (max(int(ys.min()) - mg, 0), min(int(ys.max()) + 1 + mg, fh),
                   max(int(xs.min()) - mg, 0), min(int(xs.max()) + 1 + mg, fw))
        else:
            box = (0, fh, 0, fw)
        nproc = self._nproc()
        ch = 1 if (v.color is False and p.bayer == 'Mono') else 3
        cshape = (H, W, 3) if ch == 3 else (H, W)
        # limit the number of workers by the free memory (large Moon / Sun frames)
        if not p.processes:
            avail = available_memory()
            if avail:
                per = STACK_BYTES_PER_PIXEL * H * W * (1. if ch == 3 else 0.5)
                lim = max(1, int(0.6 * avail / per))
                if lim < nproc:
                    self.log(_('Stacking with %d instead of %d workers (free memory %.1f GB)')
                             % (lim, nproc, avail / 1e9))
                    nproc = lim
        sel = list(selected)
        while True:
            accs = [_shared(cshape) for _u in range(nproc)]
            waccs = [_shared((H, W)) for _u in range(nproc)]
            cnts = [_shared((H, W)) for _u in range(nproc)] \
                if (wgrid is not None or _G.get('derot') is not None) else None
            _G.update(acc=accs, wacc=waccs, cnt=cnts, canvas_shape=(H, W), ref8=ref8,
                      ref_range=(lo, hi), flow_box=box, wgrid=wgrid, flow_scale=fs, reff=reffb)
            sp = _G.get('spots')
            if sp is not None:
                nb = sp['nbins']
                _G['spot_acc'] = [[(_shared((nb, b[1] - b[0], b[3] - b[2]) + cshape[2:]),
                                    _shared((nb, b[1] - b[0], b[3] - b[2])))
                                   for b, _js in sp['boxes']] for _u in range(nproc)]
            parts = [sel[k::nproc] for k in range(nproc)]
            if self._fork:
                ctx = mp.get_context('fork')
                counter = ctx.Value('l', 0)
                procs = [ctx.Process(target=_stack_worker, args=(k, parts[k], counter, self._cancel))
                         for k in range(nproc)]
            else:
                counter = _TCounter(0)
                procs = [threading.Thread(target=_stack_worker,
                                          args=(k, parts[k], counter, self._cancel), daemon=True)
                         for k in range(nproc)]
            for pr in procs:
                pr.start()
            failed = 0
            try:
                while any(pr.is_alive() for pr in procs):
                    time.sleep(0.2)
                    c = counter.value
                    if c < 0:
                        failed = c
                        self._cancel.set()
                        break
                    self.progress(stage, c / max(len(sel), 1))
            finally:
                for pr in procs:
                    pr.join()
            oom = failed < -1.5e9                 # (other workers may still have counted on)
            if oom and nproc > 1:      # out of memory: again with fewer workers
                self._cancel.clear()
                accs = waccs = cnts = None
                _G.update(acc=None, wacc=None, cnt=None)
                nproc = max(1, nproc // 2)
                self.log(_('Out of memory: stacking again with %d workers') % nproc)
                t = time.time()
                continue
            if oom:
                raise MemoryError(_('Not enough memory for stacking'))
            if failed:
                raise RuntimeError(_('Error in a stacking process (see console)'))
            break
        self._check()
        acc = sum(accs[1:], accs[0].copy())
        wacc = sum(waccs[1:], waccs[0].copy())
        # coverage (number of frames per pixel) for cropping; with weights per region the
        # weight sum varies between regions and must not be used for that
        self.count = sum(cnts[1:], cnts[0].copy()) if cnts is not None else wacc
        self.progress(stage, 1.)
        if wgrid is not None and getattr(self, '_per_region', None):
            self.log(_('%s: %d frames read, about %d of them used per region: %.1f s')
                     % (stage, len(sel), self._per_region, time.time() - t))
        else:
            self.log(_('%s of %d frames: %.1f s') % (stage, len(sel), time.time() - t))
        return acc, wacc

    def _impact_extras(self, res, times):
        """Data for the report: shifts of all frames (video clips), start time, and the place
        of every event on the planet (with derotation: latitude and distance from the central
        meridian), so that events from several videos can be compared."""
        import datetime
        from . import derotation
        from .video import read_sidecar, start_time_from_name
        res['shifts'] = np.asarray(_G['shifts'], np.float32).copy()
        res['ok'] = np.asarray(self.info.get('ok'), bool).copy()
        res['bayer'] = self.p.bayer
        res['scale'] = 2 if self.p.bin2 else 1      # clips are cut from the unbinned frames
        sc = read_sidecar(self.path)
        t0, src = (sc['start'], sc['file']) if sc and 'start' in sc \
            else (start_time_from_name(self.path), 'file name')
        for ev in res.get('events_full', []):
            if t0 is not None:
                t = t0 + float(times[ev['video_frame']])
                ev['time_utc'] = datetime.datetime.fromtimestamp(
                    t, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'
                ev['time_source'] = src
        if res.get('mode') == 'moon' or self.p.derotate not in ('Jupiter', 'Saturn', 'Mars'):
            return
        geom = self.info.get('derot_geom')
        d = self.info.get('derotation') or {}
        if geom is not None:
            g = geom.visible().scaled(2.)         # half resolution canvas
        else:                                     # derotation not needed (short recording)
            g = derotation.estimate(self.reference, self.p.derotate, self.p.derot_axis, 0.)
        sign = d.get('sign')
        if not sign and self.p.derot_sign:       # direction given by hand (right / left)
            sign = (1. if self.p.derot_sign > 0 else -1.) * derotation.image_sign(g)
        cb, sb = math.cos(g.b), math.sin(g.b)
        if sign:
            m = sign * g.e                        # direction of motion of the clouds (front)
            pole = np.array([m[1], -m[0]])        # turned 90 deg counter-clockwise on screen
            res['geo_reference'] = 'rotation'
        else:                                     # direction unknown: image directions
            sign = 1. if derotation.image_sign(g) > 0 else -1.
            pole = np.array([0., -1.])            # upper pole of the image
            res['geo_reference'] = 'image'
        up = 1. if float(np.dot(pole, g.a)) > 0 else -1.
        for ev in res.get('events_full', []):
            px, py = ev['pos_canvas_half']
            du, dv = px - g.cx, py - g.cy
            u = du * g.e[0] + dv * g.e[1]
            v = du * g.a[0] + dv * g.a[1]
            x = u / g.re
            if abs(x) >= 1:
                continue
            s_ = math.sqrt(1 - x * x)
            R = math.hypot(g.rp * cb, g.re * sb)
            dl = math.atan2(g.re * sb, g.rp * cb)
            q = max(-1., min(1., v / (s_ * R)))
            best = None
            for ph in (math.acos(q) - dl, -math.acos(q) - dl):
                y, z = s_ * math.cos(ph), s_ * math.sin(ph)
                zz = g.rp * y * sb + g.re * z * cb
                if best is None or zz > best[2]:
                    best = (y, z, zz)
            y, z, _zz = best
            lat = math.degrees(math.atan2(g.rp * y, g.re * math.hypot(x, z))) * up
            lon = math.degrees(math.atan2(x, z)) * sign
            ev['latitude_deg'] = round(lat, 1)
            ev['cm_offset_deg'] = round(lon, 1)
        if res['geo_reference'] == 'rotation':
            res['geo_note'] = (
                'latitude_deg: planetocentric, positive towards the pole around which the planet '
                'turns counter-clockwise in the image (= north without a mirror / with an even '
                'number of mirrors, south with a star diagonal). cm_offset_deg: distance from '
                'the central meridian at the time of the flash, positive in the direction the '
                'clouds move; system longitude (west) = CM(time_utc) - cm_offset_deg.')
        else:
            res['geo_note'] = (
                'direction of rotation unknown (recording too short; set "Direction" to get '
                'north / longitudes): latitude_deg positive towards the UPPER pole of the image, '
                'cm_offset_deg positive towards the right (with a horizontal axis: downwards).')

    def _impact_check_moon(self, ref, idx, times):
        """Moon mode: flashes on the night side (earthshine) and in the dark sky."""
        from . import impact
        t = time.time()
        stage = _('Impact check')
        self.progress(stage, 0.)
        fwhm = impact.MOON_FWHM
        mask = impact.dark_mask(ref, fwhm)
        if mask is None:
            self.log(_('Impact check: no dark (night) side in the image, nothing to search'))
            return None
        n = len(idx)
        thr = float(self.p.impact_sigma)
        g = dict(shape=ref.shape, fwhm=fwhm, mask=mask, refD=None, thr_low=0.6 * thr)
        _G['impact_moon'] = g
        try:
            sample = [int(idx[j]) for j in impact.subsample(n, 31)]
            rr = sorted(self._pool_map(_impact_moon, sample, stage + ' 1/2', chunks=1),
                        key=lambda r: r[0])
            Ds = np.stack([r[1] for r in rr])
            refA = np.median(np.stack([r[2] for r in rr]), axis=0).astype(np.float32)
            del rr
            refD = np.median(Ds, axis=0).astype(np.float32)
            R = Ds - refD
            del Ds
            sd = np.array([1.4826 * np.median(np.abs(r[mask])) for r in R])
            R /= np.maximum(sd, 1e-6)[:, None, None]
            nm = 1.4826 * np.median(np.abs(R), axis=0)
            del R
            nm = cv2.GaussianBlur(nm.astype(np.float32), (0, 0), 4 * fwhm)
            nm = np.maximum(nm, 0.9).astype(np.float32)
            g.update(refD=refD, nm=nm, refA=refA)
            _G['impact_moon'] = g
            rr = self._pool_map(_impact_moon, [int(i) for i in idx], stage + ' 2/2', chunks=8)
            row = {int(i): k for k, i in enumerate(idx)}
            z_max = np.zeros(n)
            z_pos = np.zeros((n, 2))
            cands = []
            for i, zm, pos, cc in rr:
                k = row[i]
                z_max[k], z_pos[k] = zm, pos
                for c in cc:
                    c['i'] = k
                    cands.append(c)
            tt = np.asarray(times, dtype=np.float64)[idx]
            events, rej = impact.group_moon(cands, tt, fwhm, thr)
            # time course at the event places, +-2 s around each event
            evs = events[:impact.MAX_CURVES]
            if evs:
                rows = set()
                for ev in evs:
                    sel = np.nonzero(np.abs(tt - ev['peak_time_s']) <= impact.CURVE_S)[0]
                    rows.update(int(r) for r in sel)
                rows = sorted(rows)
                g['probe'] = [tuple(ev['pos_crop_px']) for ev in evs]
                _G['impact_moon'] = g
                pr = dict(self._pool_map(_impact_moon_probe, [int(idx[r]) for r in rows],
                                         stage, chunks=4))
                for j, ev in enumerate(evs):
                    sel = [r for r in rows if abs(tt[r] - ev['peak_time_s']) <= impact.CURVE_S]
                    ev['curve_rows'] = sel
                    ev['curve_z'] = [round(pr[int(idx[r])][j][0], 2) for r in sel]
                    ev['curve_bright_pct'] = [round(pr[int(idx[r])][j][1], 2) for r in sel]
        finally:
            _G.pop('impact_moon', None)
        zmap = np.zeros(ref.shape, np.float32)
        for c in cands:
            y, x = int(c['y']), int(c['x'])
            zmap[y, x] = max(zmap[y, x], c['z'])
        res = dict(mode='moon', z_max=z_max, z_pos=z_pos, events=events, zmap=zmap, ref=ref,
                   mask=mask, k=1, fwhm=fwhm, window_s=None, threshold=thr, radius=None,
                   times=tt, rejected=rej)
        full = []
        for ev in events:
            pk = [c for c in cands if c['i'] == ev['peak_frame'] and c['x'] == ev['pos_crop_px'][0]
                  and c['y'] == ev['pos_crop_px'][1]][0]
            full.append(dict(ev, video_frame=int(idx[ev['peak_frame']]),
                             first_video_frame=int(idx[ev['first_frame']]),
                             last_video_frame=int(idx[ev['last_frame']]),
                             pos_frame_px=[round(pk['fx'], 1), round(pk['fy'], 1)]))
        res['events_full'] = full
        self.log(_('Impact check (Moon): %d frames, dark area %.0f %% of the image, flash size '
                   '%.1f px, threshold %.1f sigma: %.1f s')
                 % (n, 100. * mask.mean(), 2 * fwhm, thr, time.time() - t))
        nrej = sum(rej.values())
        if nrej:
            self.log(_('Impact check: %d candidate(s) sorted out (single pixel %d, longer than '
                       '%.1f s %d, moving object %d, fixed place on the sensor %d)')
                     % (nrej, rej['sharp'], impact.MOON_MAX_S, rej['long'], rej['moving'],
                        rej['fixed']))
        if not full:
            j = int(np.argmax(z_max)) if n else 0
            self.log(_('Impact check: no flash found (largest %.1f sigma in frame %d)')
                     % (float(z_max[j]) if n else 0., int(idx[j]) if n else 0))
        for ev in full:
            self.log(_('IMPACT FLASH? frames %d-%d, maximum in frame %d at %.2f s, %.1f sigma, '
                       'at x=%.0f y=%.0f in the frame')
                     % (ev['first_video_frame'], ev['last_video_frame'], ev['video_frame'],
                        ev['peak_time_s'], ev['z_peak'], ev['pos_frame_px'][0],
                        ev['pos_frame_px'][1]))
        self.progress(stage + ' 2/2', 1.)
        return res

    def _impact_check(self, ref, idx, times):
        from . import impact
        t = time.time()
        stage = _('Impact check')
        self.progress(stage, 0.)
        # planet: largest bright area (moons ignored), centroid and radius from the area
        rb = cv2.GaussianBlur(ref.astype(np.float32), (0, 0), 1.0)
        bg = float(np.median(rb))
        thr = bg + 0.25 * (float(np.percentile(rb, 99.9)) - bg)
        nl, lab, stats, _c = cv2.connectedComponentsWithStats((rb > thr).astype(np.uint8), 8)
        if nl < 2 or stats[1:, cv2.CC_STAT_AREA].max() < 50:
            self.log(_('Impact check: no planet found'))
            return None
        lab_k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        ys, xs = np.nonzero(lab == lab_k)
        wgt = (rb[ys, xs] - bg).astype(np.float64)
        r = math.sqrt(len(ys) / math.pi)
        cx, cy = float((xs * wgt).sum() / wgt.sum()), float((ys * wgt).sum() / wgt.sum())
        S = int(2 * math.ceil(1.2 * r)) + 1
        n = len(idx)
        stack, tmp = impact.new_stack(n, S)
        try:
            row = np.full(self.video.number, -1, np.int64)
            row[idx] = np.arange(n)
            path = os.path.join(tmp, 'stack.npy')
            stack.flush()
            _G.update(impact_box=(cx - (S - 1) / 2., cy - (S - 1) / 2., S), impact_path=path,
                      impact_row=row, impact_ref=None)
            _G.pop('impact_mm', None)
            self._pool_map(_impact_crop, list(idx), stage + ' 1/3', chunks=16)
            # fine alignment against a preliminary median
            stack = np.load(path, mmap_mode='r+')
            ref0 = np.median(stack[impact.subsample(n, 101)], axis=0).astype(np.float32)
            _G.update(impact_ref=ref0, impact_win=cv2.createHanningWindow((S, S), cv2.CV_32F))
            _G.pop('impact_mm', None)
            self._pool_map(_impact_crop, list(idx), stage + ' 2/3', chunks=16)
            _G.pop('impact_mm', None)
            stack = np.load(path, mmap_mode='r')
            tt = np.asarray(times, dtype=np.float64)[idx]
            dur = float(tt[-1] - tt[0]) if n > 1 else 0.
            window = 10. if dur > 60. else None
            res = impact.detect_on_aligned(
                stack, tt, r, threshold=self.p.impact_sigma, window_s=window, log=self.log,
                progress=lambda f: self.progress(stage + ' 3/3', f), check=self._check)
            del stack
        finally:
            _G.pop('impact_mm', None)
            _G.pop('impact_ref', None)
            shutil.rmtree(tmp, ignore_errors=True)
        self.progress(stage + ' 3/3', 1.)
        # positions in the full resolution frame of the peak and in radii
        c = (S - 1) / 2.
        full = []
        for ev in res['events']:
            i = int(idx[ev['peak_frame']])
            d = _G['shifts'][i]
            px = cx - c + ev['pos_crop_px'][0] + d[1] / 2
            py = cy - c + ev['pos_crop_px'][1] + d[0] / 2
            full.append(dict(ev, video_frame=i, first_video_frame=int(idx[ev['first_frame']]),
                             last_video_frame=int(idx[ev['last_frame']]),
                             pos_frame_px=[round(float(2 * px + 0.5), 1), round(float(2 * py + 0.5), 1)],
                             pos_canvas_half=[float(cx - c + ev['pos_crop_px'][0]),
                                              float(cy - c + ev['pos_crop_px'][1])]))
        res['events_full'] = full
        self.log(_('Impact check: %d frames, flash size %.1f px, averaged over %d frames%s, '
                   'threshold %.1f sigma: %.1f s')
                 % (n, 2 * res['fwhm'], res['k'],
                    (_(', sliding median over %.0f s') % window) if window else '',
                    self.p.impact_sigma, time.time() - t))
        if not full:
            j = int(np.argmax(res['z_max'])) if n else 0
            self.log(_('Impact check: no flash found (largest %.1f sigma in frame %d)')
                     % (float(res['z_max'][j]) if n else 0., int(idx[j]) if n else 0))
        for ev in full:
            self.log(_('IMPACT FLASH? frames %d-%d, maximum in frame %d at %.2f s, %.1f sigma, '
                       'at x=%.0f y=%.0f in the frame (%+.2f / %+.2f planet radii from the centre)')
                     % (ev['first_video_frame'], ev['last_video_frame'], ev['video_frame'],
                        ev['peak_time_s'], ev['z_peak'], ev['pos_frame_px'][0],
                        ev['pos_frame_px'][1], ev['pos_rel_radius'][0], ev['pos_rel_radius'][1]))
        return res

    @staticmethod
    def _crop(wacc, frac, keep=None):
        """Largest (greedy) rectangle in which the coverage is >= frac * typical coverage.
        keep = (y0, y1, x0, x1): box that must stay inside (the planet). The rectangle is found
        without it and then enlarged to contain it (0.15.5; before, sides reaching into the box
        were blocked, so poorly covered cells beside the box could only be removed from the
        other sides - with the planet at a frame edge the result became a narrow strip)."""
        H, W = wacc.shape
        f = 8
        small = cv2.resize(wacc, (max(W // f, 1), max(H // f, 1)), interpolation=cv2.INTER_AREA)
        ref = np.percentile(small, 90)
        bad = small < frac * ref
        y0, y1, x0, x1 = 0, small.shape[0], 0, small.shape[1]
        while y1 - y0 > 2 and x1 - x0 > 2:
            b = bad[y0:y1, x0:x1]
            if not b.any():
                break
            cand = [b[0].mean(), b[-1].mean(), b[:, 0].mean(), b[:, -1].mean()]
            k = int(np.argmax(cand))
            if k == 0:
                y0 += 1
            elif k == 1:
                y1 -= 1
            elif k == 2:
                x0 += 1
            else:
                x1 -= 1
        r = [y0 * f if y0 else 0, min(y1 * f, H) if y1 < small.shape[0] else H,
             x0 * f if x0 else 0, min(x1 * f, W) if x1 < small.shape[1] else W]
        if keep is not None:
            r = [min(r[0], int(keep[0])), max(r[1], int(keep[1])),
                 min(r[2], int(keep[2])), max(r[3], int(keep[3]))]
        return tuple(r)


def save_tiff16(path, img, bit_depth=8):
    scale = 65535. / (2 ** bit_depth - 1)
    out = np.clip(img * scale + 0.5, 0, 65535).astype(np.uint16)
    # uncompressed: every program reads it (LZW needs extra codecs e.g. in tifffile)
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    if not cv2.imwrite(path, out, [cv2.IMWRITE_TIFF_COMPRESSION, 1]):
        raise IOError(_('TIFF could not be written: %s') % path)
    return path
