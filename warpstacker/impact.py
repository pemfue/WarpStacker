# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""Search for impact flashes (optional; planet mode and Moon mode).

All frames (not only the selected ones) are cut out around the planet, aligned with the global
shifts of the stacking (plus a fine correction) and brightness matched. A flash is a short,
point-like brightening:
  1. reference = MEDIAN of the aligned frames (whole recording, or sliding over 10 s for long
     recordings). A median is not changed by a flash that lasts less than half the window.
  2. difference frame - reference, point source filter (difference of two Gaussians with the
     size of a flash), averaged over 0.15 s (a flash lasts several frames).
  3. normal variation of every pixel (robust, MAD over time) -> significance z in sigma.
  4. event = z above the threshold at the same place in several frames.
Based on the stand-alone detector JupiterImpact v0.2 (detect_on_aligned).

Moon mode (dark_mask, group_moon): only the dark area (night side with earthshine, sky) at a
distance from everything lit is searched; lunar flashes last only 1-3 frames, so one frame is
enough, but single pixels (cosmic rays, hot pixels), events longer than 0.5 s (stars) and
several flashes at different places within 1.5 s (satellites) are sorted out.
"""
import json
import math
import os
import shutil
import tempfile

import cv2
import numpy as np

from .i18n import _


def subsample(n, m):
    return np.unique(np.linspace(0, n - 1, min(n, m)).astype(int))


def new_stack(n, size):
    """Temporary memory mapped array (n, size, size) float32 and its folder."""
    tmp = tempfile.mkdtemp(prefix='warpstacker_impact_')
    st = np.lib.format.open_memmap(os.path.join(tmp, 'stack.npy'), mode='w+', dtype=np.float32,
                                   shape=(n, size, size))
    return st, tmp


def detect_on_aligned(stack, times, radius, fwhm=None, flash_s=0.15, window_s=None,
                      threshold=7.0, min_frames=3, clip=6.0, log=print, progress=None,
                      check=None):
    """stack: (N, S, S) float32, planet centred. Returns dict with z_max, z_pos, events, zmap,
    ref, k, fwhm."""
    progress = progress or (lambda f: None)
    check = check or (lambda: None)
    n, S, _u = stack.shape
    dt = float(np.median(np.diff(times))) if n > 1 else 1.0
    fps = 1.0 / max(dt, 1e-6)
    if fwhm is None:
        fwhm = max(2.5, 0.022 * 2 * radius)
    sig = fwhm / 2.3548
    c = (S - 1) / 2.0
    yy, xx = np.mgrid[0:S, 0:S]
    rr = np.hypot(xx - c, yy - c)
    mask = rr < 0.96 * radius
    disk_inner = rr < 0.8 * radius

    meds = np.array([np.median(stack[i][disk_inner]) for i in range(n)])
    target = float(np.median(meds))
    gains = target / np.maximum(meds, 1e-6)

    if window_s is None or window_s * fps >= n:
        idx = subsample(n, 151)
        ref_all = np.median(stack[idx] * gains[idx, None, None], axis=0)
        refs, centers, step = None, None, 1
    else:
        half = max(1, int(round(window_s * fps / 2)))
        step = max(1, half // 4)
        centers = np.arange(0, n, step)
        refs = {}
        for cc in centers:
            a, b = max(0, cc - half), min(n, cc + half + 1)
            idx = a + subsample(b - a, 51)
            refs[cc] = np.median(stack[idx] * gains[idx, None, None], axis=0)
        ref_all = np.median(stack[subsample(n, 151)], axis=0)

    def ref_for(i):
        if refs is None:
            return ref_all
        cc = (i // step) * step
        return refs[min(cc, centers[-1])]

    k = max(1, int(round(flash_s * fps)))
    if k > max(1, n // 10):
        k = max(1, n // 10)
    tmp = tempfile.mkdtemp(prefix='warpstacker_impact_d_')
    try:
        D = np.lib.format.open_memmap(os.path.join(tmp, 'd.npy'), mode='w+', dtype=np.float32,
                                      shape=(n, S, S))
        for i in range(n):
            d = stack[i] * gains[i] - ref_for(i)
            D[i] = (cv2.GaussianBlur(d, (0, 0), sig) - cv2.GaussianBlur(d, (0, 0), 3 * sig)) * mask
            if i % 200 == 0:
                progress(0.4 * i / n)
                check()
        idx = subsample(n, 201)
        Ds = D[idx]
        dmed = np.median(Ds, axis=0)
        dmad = 1.4826 * np.median(np.abs(Ds - dmed), axis=0)
        del Ds
        dmad = np.maximum(dmad, max(np.percentile(dmad[mask], 10), 1e-3))
        lo_c, hi_c = dmed - clip * dmad, dmed + clip * dmad
        T = np.lib.format.open_memmap(os.path.join(tmp, 't.npy'), mode='w+', dtype=np.float32,
                                      shape=(n, S, S))
        run = np.zeros((S, S), np.float64)
        for i in range(n):
            run += np.clip(D[i], lo_c, hi_c)
            if i >= k:
                run -= np.clip(D[i - k], lo_c, hi_c)
            T[i] = run / min(i + 1, k)
            if i % 200 == 0:
                progress(0.4 + 0.3 * i / n)
        Ts = T[idx]
        med = np.median(Ts, axis=0)
        tmad = 1.4826 * np.median(np.abs(Ts - med), axis=0)
        del Ts
        ratio = float(np.median(tmad[mask]) / max(np.median(dmad[mask]), 1e-9))
        ratio = max(ratio, 1.0 / math.sqrt(k))
        noise = np.maximum(dmad * ratio, tmad)
        floor = np.percentile(noise[mask], 10) if mask.any() else 1.0
        noise = np.maximum(noise, max(floor, 1e-3))

        z_max = np.zeros(n)
        z_pos = np.zeros((n, 2))
        zmap = np.zeros((S, S), np.float32)
        for i in range(n):
            z = (T[i] - med) / noise
            if i < k - 1:
                z *= math.sqrt((i + 1) / k)
            z[~mask] = 0
            j = int(np.argmax(z))
            z_max[i] = z.flat[j]
            z_pos[i] = (j % S, j // S)
            np.maximum(zmap, z, out=zmap)
            if i % 200 == 0:
                progress(0.7 + 0.3 * i / n)
        events = []
        cur = None
        for i in range(n):
            if z_max[i] >= threshold:
                p = z_pos[i]
                if cur and i - cur['last'] <= 2 and np.hypot(*(p - cur['pos'])) <= 3 * fwhm:
                    cur['last'] = i
                    cur['frames'].append(i)
                    if z_max[i] > cur['z']:
                        cur.update(z=z_max[i], peak=i, pos=p.copy())
                else:
                    if cur:
                        events.append(cur)
                    cur = dict(first=i, last=i, frames=[i], z=z_max[i], peak=i, pos=p.copy())
        if cur:
            events.append(cur)
        out = []
        for e in events:
            if len(e['frames']) < min_frames:
                continue
            px, py = e['pos']
            out.append(dict(first_frame=int(max(0, e['first'] - k + 1)), last_frame=int(e['last']),
                            peak_frame=int(e['peak']), peak_time_s=float(times[e['peak']]),
                            z_peak=float(e['z']),
                            pos_rel_radius=[float((px - c) / radius), float((py - c) / radius)],
                            pos_crop_px=[float(px), float(py)], n_frames_over=len(e['frames'])))
        # one flash that dipped below the threshold for a moment: merge
        merged = []
        for e in out:
            m = merged[-1] if merged else None
            if m and e['first_frame'] <= m['last_frame'] + k and \
                    math.hypot(e['pos_crop_px'][0] - m['pos_crop_px'][0],
                               e['pos_crop_px'][1] - m['pos_crop_px'][1]) <= 3 * fwhm:
                m['last_frame'] = e['last_frame']
                m['n_frames_over'] += e['n_frames_over']
                if e['z_peak'] > m['z_peak']:
                    for key in ('peak_frame', 'peak_time_s', 'z_peak', 'pos_rel_radius', 'pos_crop_px'):
                        m[key] = e[key]
            else:
                merged.append(e)
        out = merged
        out.sort(key=lambda e: -e['z_peak'])
        # time course at the place of every event: significance and brightness change
        for e in out[:MAX_CURVES]:
            px, py = int(round(e['pos_crop_px'][0])), int(round(e['pos_crop_px'][1]))
            y0, y1, x0, x1 = max(py - 1, 0), py + 2, max(px - 1, 0), px + 2
            b0, b1, a0, a1 = max(py - 2, 0), py + 3, max(px - 2, 0), px + 3
            cz, cb = [], []
            for i in range(n):
                zz = (T[i][y0:y1, x0:x1] - med[y0:y1, x0:x1]) / noise[y0:y1, x0:x1]
                cz.append(round(float(zz.max()), 2))
                rf = ref_for(i)[b0:b1, a0:a1]
                st = stack[i][b0:b1, a0:a1] * gains[i]
                cb.append(round(float((st - rf).mean() / max(float(rf.mean()), 1e-6) * 100.), 2))
            e['curve_z'], e['curve_bright_pct'] = cz, cb
        del D, T
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    return dict(z_max=z_max, z_pos=z_pos, events=out, zmap=zmap, ref=ref_all, k=k, fwhm=fwhm,
                window_s=window_s if refs is not None else None, threshold=threshold,
                radius=radius, times=np.asarray(times, dtype=np.float64))


# ---------------------------------------------------------------------------------------------
# Moon: flashes on the night side (earthshine). Frames are processed one by one (whole field),
# the reference is the median of a sample of aligned frames, the noise is measured per frame in
# the dark area and corrected by a map of the local variability.
IMPACT_DIR = 'Impacts'   # sub folder of the output folder for all impact files
MAX_CURVES = 10          # time curves / clips for at most this many events
CURVE_S = 2.0            # Moon curves and video clips: +- this many seconds around the peak
MOON_FWHM = 2.5          # flash size at half resolution (px), about 1" seeing at 0.18"/px
MOON_MAX_S = 0.5         # lunar flashes last 20-200 ms: longer events are stars / artefacts
MOON_SHARP = 0.15        # neighbours / peak below this: single pixel (cosmic ray, hot pixel)


def dog(img, fwhm):
    """Point filter: difference of two Gaussians matched to the flash size."""
    sig = fwhm / 2.3548
    return cv2.GaussianBlur(img, (0, 0), sig) - cv2.GaussianBlur(img, (0, 0), 3 * sig)


def dark_mask(ref, fwhm=MOON_FWHM):
    """Search area: dark part of the image (night side with earthshine, sky), at a distance from
    everything lit (terminator, bright limb). None if there is (almost) no dark area."""
    rb = cv2.GaussianBlur(ref.astype(np.float32), (0, 0), 3.0)
    lo, hi = np.percentile(rb, [1, 99])
    if hi - lo <= 0:
        return None
    lit = (rb > lo + 0.08 * (hi - lo)).astype(np.uint8)
    m = int(max(10, round(6 * fwhm)))
    lit = cv2.dilate(lit, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * m + 1, 2 * m + 1)))
    dark = (lit == 0).astype(np.uint8)
    b = int(round(2 * fwhm)) + 2
    dark[:b] = 0
    dark[-b:] = 0
    dark[:, :b] = 0
    dark[:, -b:] = 0
    nl, lab, st, _c = cv2.connectedComponentsWithStats(dark, 8)
    keep = np.zeros(nl, bool)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] >= 400 * fwhm * fwhm
    mask = keep[lab]
    if mask.sum() < 0.01 * mask.size:
        return None
    return mask


def peak_sharpness(m, x, y):
    """Mean of the 8 neighbours relative to the peak (background subtracted) in the unshifted
    half resolution frame: ~0.4-0.6 for a seeing blurred flash, ~0 for a single pixel."""
    h, w = m.shape
    x, y = int(round(x)), int(round(y))
    if not (4 <= x < w - 4 and 4 <= y < h - 4):
        return 1.0
    win = m[y - 4:y + 5, x - 4:x + 5].astype(np.float64)
    bg = float(np.median(np.concatenate([win[0], win[-1], win[1:-1, 0], win[1:-1, -1]])))
    c = win[3:6, 3:6] - bg
    j = int(np.argmax(c))
    py, px = y - 1 + j // 3, x - 1 + j % 3
    nb = m[py - 1:py + 2, px - 1:px + 2].astype(np.float64) - bg
    peak = nb[1, 1]
    if peak <= 0:
        return 1.0
    return float((nb.sum() - peak) / 8. / peak)


def group_moon(cands, times, fwhm, threshold, max_s=MOON_MAX_S):
    """cands: list of dict(i=row, x, y, z, sharp, fx, fy) sorted by row. Chains candidates at the
    same place in neighbouring frames to events and sorts out artefacts. Returns (events,
    rejected counts)."""
    open_ev, done = [], []
    for c in sorted(cands, key=lambda c: c['i']):
        best = None
        for e in open_ev:
            if c['i'] - e['last'] <= 2 and math.hypot(c['x'] - e['x'], c['y'] - e['y']) <= 2 * fwhm:
                best = e
                break
        if best is None:
            best = dict(first=c['i'], last=c['i'], x=c['x'], y=c['y'], n=0, peak=c)
            open_ev.append(best)
        best['last'] = c['i']
        best['n'] += 1
        best['x'], best['y'] = c['x'], c['y']
        if c['z'] > best['peak']['z']:
            best['peak'] = c
        still = []
        for e in open_ev:
            (still if c['i'] - e['last'] <= 2 else done).append(e)
        open_ev = still
    done += open_ev
    rej = dict(sharp=0, long=0, moving=0, fixed=0)
    # the same place on the SENSOR in several separated frames: hot pixel / sensor artefact
    from collections import Counter
    fixed = Counter((int(round(c['fx'] / 2)), int(round(c['fy'] / 2))) for c in cands
                    if c['z'] >= threshold)
    ev = []
    for e in done:
        p = e['peak']
        if p['z'] < threshold:
            continue
        if float(times[e['last']] - times[e['first']]) > max_s:
            rej['long'] += 1
            continue
        if p['sharp'] < MOON_SHARP:
            rej['sharp'] += 1
            continue
        if fixed[(int(round(p['fx'] / 2)), int(round(p['fy'] / 2)))] >= 3:
            rej['fixed'] += 1
            continue
        ev.append(e)
    # several short events at different places within a short time: moving object (satellite)
    keep = []
    for e in ev:
        t = float(times[e['peak']['i']])
        near = [o for o in ev if o is not e and abs(float(times[o['peak']['i']]) - t) < 1.5
                and math.hypot(o['x'] - e['x'], o['y'] - e['y']) > 4 * fwhm]
        if len(near) >= 2:
            rej['moving'] += 1
        else:
            keep.append(e)
    keep.sort(key=lambda e: -e['peak']['z'])
    out = []
    for e in keep:
        p = e['peak']
        out.append(dict(first_frame=int(e['first']), last_frame=int(e['last']),
                        peak_frame=int(p['i']), peak_time_s=float(times[p['i']]),
                        z_peak=round(float(p['z']), 2), n_frames_over=int(e['n']),
                        pos_crop_px=[float(p['x']), float(p['y'])],
                        sharpness=round(float(p['sharp']), 2)))
    return out, rej


# ---------------------------------------------------------------------------------------------
def _ascii(text):
    """OpenCV Hershey fonts know only ASCII: transliterate umlauts / accents."""
    import unicodedata
    for a, b in (('ä', 'ae'), ('ö', 'oe'), ('ü', 'ue'), ('Ä', 'Ae'), ('Ö', 'Oe'), ('Ü', 'Ue'),
                 ('ß', 'ss')):
        text = text.replace(a, b)
    return unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')


def report_image(res, path):
    """Detection image (median reference with z map, events circled) and the curve of the
    largest z per frame, drawn with OpenCV (no matplotlib needed)."""
    ref, zmap, thr = res['ref'], res['zmap'], res['threshold']
    S = ref.shape[0]
    lo, hi = np.percentile(ref, [1, 99.8])
    base = np.clip((ref - lo) / max(hi - lo, 1e-6) * 255, 0, 255).astype(np.uint8)
    base = cv2.cvtColor(base, cv2.COLOR_GRAY2BGR)
    zc = np.clip(zmap / max(2 * thr, 1e-6), 0, 1)
    heat = cv2.applyColorMap((zc * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    hot = (zmap > 0.7 * thr).astype(np.float32)
    if S > 420:                                  # Moon: whole field, shown reduced
        hot = cv2.dilate(hot, np.ones((5, 5), np.uint8))
    a = cv2.GaussianBlur(hot, (0, 0), 1.0)[..., None] * 0.8
    over = (base * (1 - a) + heat * a).astype(np.uint8)
    mask = res.get('mask')
    if mask is not None:                         # search area outlined
        cs, _h = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL,
                                  cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(over, cs, -1, (200, 160, 0), max(1, S // 300), cv2.LINE_AA)
    if S > 420:
        sc = 420. / S
        over = cv2.resize(over, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
    else:
        sc = max(1, 420 // S)
        over = cv2.resize(over, None, fx=sc, fy=sc, interpolation=cv2.INTER_NEAREST)
    for e in res['events'][:5]:
        x, y = [int(round((v + 0.5) * sc)) for v in e['pos_crop_px']]
        cv2.circle(over, (x, y), max(8, int(3 * res['fwhm'] * sc)), (0, 255, 0), 2, cv2.LINE_AA)
    H = max(over.shape[0], 420)
    W = 760
    plot = np.full((H, W, 3), 255, np.uint8)
    z, t = res['z_max'], res['times']
    ml, mr, mt, mb = 60, 20, 30, 45
    zmax = max(float(np.max(z)) if len(z) else 1., thr * 1.3)
    zmin = min(0., float(np.min(z)) if len(z) else 0.)
    t0, t1 = float(t[0]), float(t[-1]) if len(t) > 1 else float(t[0]) + 1

    def X(tt):
        return int(ml + (tt - t0) / max(t1 - t0, 1e-9) * (W - ml - mr))

    def Y(zz):
        return int(H - mb - (zz - zmin) / max(zmax - zmin, 1e-9) * (H - mt - mb))
    cv2.rectangle(plot, (ml, mt), (W - mr, H - mb), (180, 180, 180), 1)
    for gz in np.arange(math.ceil(zmin), zmax, max(1, round((zmax - zmin) / 6))):
        cv2.line(plot, (ml, Y(gz)), (W - mr, Y(gz)), (230, 230, 230), 1)
        cv2.putText(plot, '%g' % gz, (8, Y(gz) + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (90, 90, 90), 1,
                    cv2.LINE_AA)
    pts = np.array([[X(tt), Y(zz)] for tt, zz in zip(t, z)], np.int32)
    if len(pts) > 1:
        cv2.polylines(plot, [pts], False, (168, 95, 31), 1, cv2.LINE_AA)
    cv2.line(plot, (ml, Y(thr)), (W - mr, Y(thr)), (43, 57, 192), 1, cv2.LINE_AA)
    cv2.putText(plot, _ascii(_('threshold %.1f sigma') % thr), (ml + 6, Y(thr) - 6),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (43, 57, 192), 1, cv2.LINE_AA)
    for e in res['events'][:5]:
        cv2.circle(plot, (X(e['peak_time_s']), Y(e['z_peak'])), 6, (0, 160, 0), 2, cv2.LINE_AA)
    cv2.putText(plot, _ascii(_('largest significance per frame (sigma) over the time (s)')), (ml, 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (40, 40, 40), 1, cv2.LINE_AA)
    cv2.putText(plot, '%.0f s' % t0, (ml - 10, H - mb + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.4,
                (90, 90, 90), 1, cv2.LINE_AA)
    cv2.putText(plot, '%.0f s' % t1, (W - mr - 40, H - mb + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.4,
                (90, 90, 90), 1, cv2.LINE_AA)
    if over.shape[0] < H:
        over = cv2.copyMakeBorder(over, 0, H - over.shape[0], 0, 0, cv2.BORDER_CONSTANT)
    cv2.imwrite(path, np.hstack([over, plot]))


def _panel(img, x0, y0, w, h, t, v, color, title, hline=None, vline=None):
    """Small line plot drawn with OpenCV into img (BGR) at (x0, y0, w, h)."""
    ml, mb, mt = 48, 22, 22
    X0, Y0, W, H = x0 + ml, y0 + mt, w - ml - 10, h - mt - mb
    v = np.asarray(v, float)
    t = np.asarray(t, float)
    lo, hi = float(np.min(v)), float(np.max(v))
    if hline is not None:
        lo, hi = min(lo, hline), max(hi, hline * 1.15)
    if hi - lo < 1e-6:
        hi = lo + 1.
    pad = 0.06 * (hi - lo)
    lo, hi = lo - pad, hi + pad
    t0, t1 = float(t[0]), float(t[-1]) if len(t) > 1 else float(t[0]) + 1.

    def X(tt):
        return int(X0 + (tt - t0) / max(t1 - t0, 1e-9) * W)

    def Y(vv):
        return int(Y0 + H - (vv - lo) / (hi - lo) * H)
    cv2.rectangle(img, (X0, Y0), (X0 + W, Y0 + H), (180, 180, 180), 1)
    step = 10 ** math.floor(math.log10(max((hi - lo) / 4, 1e-9)))
    for m in (1, 2, 5, 10):
        if (hi - lo) / (step * m) <= 6:
            step *= m
            break
    g = math.ceil(lo / step) * step
    while g <= hi:
        cv2.line(img, (X0, Y(g)), (X0 + W, Y(g)), (232, 232, 232), 1)
        cv2.putText(img, '%g' % round(g, 6), (x0 + 4, Y(g) + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.38,
                    (90, 90, 90), 1, cv2.LINE_AA)
        g += step
    if vline is not None:
        cv2.line(img, (X(vline), Y0), (X(vline), Y0 + H), (200, 200, 200), 1)
    if hline is not None:
        cv2.line(img, (X0, Y(hline)), (X0 + W, Y(hline)), (43, 57, 192), 1, cv2.LINE_AA)
    pts = np.array([[X(a), Y(b)] for a, b in zip(t, v)], np.int32)
    if len(pts) > 1:
        cv2.polylines(img, [pts], False, color, 1, cv2.LINE_AA)
    cv2.putText(img, _ascii(title), (X0, y0 + 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (40, 40, 40), 1,
                cv2.LINE_AA)
    cv2.putText(img, '%+.1f s' % t0, (X0 - 10, Y0 + H + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.38,
                (90, 90, 90), 1, cv2.LINE_AA)
    cv2.putText(img, '%+.1f s' % t1, (X0 + W - 40, Y0 + H + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.38,
                (90, 90, 90), 1, cv2.LINE_AA)


def curve_image(res, ev, path):
    """Time course at the place of one event, +-CURVE_S around the peak: significance (top) and
    brightness change against the reference in % (bottom)."""
    times = np.asarray(res['times'], float)
    rows = ev.get('curve_rows')
    if rows is None:
        rows = list(range(len(times)))
    t = times[rows] - ev['peak_time_s']
    z = np.asarray(ev['curve_z'], float)
    b = np.asarray(ev['curve_bright_pct'], float)
    sel = np.abs(t) <= CURVE_S
    t, z, b = t[sel], z[sel], b[sel]
    if len(t) < 2:
        return False
    W, H = 760, 460
    img = np.full((H, W, 3), 255, np.uint8)
    _panel(img, 0, 0, W, H // 2, t, z, (168, 95, 31),
           (_('frame %d, %.1f sigma') % (ev.get('video_frame', ev['peak_frame']), ev['z_peak']))
           + ' - ' + _('significance at this place (sigma), time from the maximum (s)'),
           hline=res['threshold'], vline=0.)
    k = max(1, int(res.get('k') or 1))
    bs = np.convolve(b, np.ones(k) / k, mode='same') if k > 1 and len(b) > k else b
    _panel(img, 0, H // 2, W, H // 2, t, b, (200, 200, 200),
           _('brightness against the reference (%)'), vline=0.)
    _panel_overlay = bs
    # smoothed brightness on top (same scale)
    lo, hi = float(np.min(b)), float(np.max(b))
    if hi - lo > 1e-6:
        pad = 0.06 * (hi - lo)
        lo, hi = lo - pad, hi + pad
        X0, Y0, Wp, Hp = 48, H // 2 + 22, W - 48 - 10, H // 2 - 44
        pts = np.array([[int(X0 + (a - t[0]) / max(t[-1] - t[0], 1e-9) * Wp),
                         int(Y0 + Hp - (c - lo) / (hi - lo) * Hp)] for a, c in zip(t, _panel_overlay)],
                       np.int32)
        cv2.polylines(img, [pts], False, (31, 120, 230), 2, cv2.LINE_AA)
    cv2.imwrite(path, img)
    return True


def _avi(path, frames, usec):
    """Minimal uncompressed AVI: 8 bit grey (Y800, as ASIAir) or 24 bit colour (BGR, top-down)."""
    import struct
    h, w = frames[0].shape[:2]
    col = frames[0].ndim == 3
    n = len(frames)
    stride = (w * 3 + 3) & ~3 if col else w
    fsz = stride * h
    pad = fsz & 1

    def chunk(cid, data):
        return cid + struct.pack('<I', len(data)) + data + (b'\0' if len(data) & 1 else b'')

    def raw(fr):
        if not col:
            return np.ascontiguousarray(fr, np.uint8).tobytes()
        buf = np.zeros((h, stride), np.uint8)
        buf[:, :w * 3] = fr.reshape(h, w * 3)    # top-down (negative height, as ffmpeg writes)
        return buf.tobytes()
    handler = b'\0\0\0\0' if col else b'Y800'
    avih = struct.pack('<14I', int(usec), int(fsz * 1e6 / max(usec, 1)), 0, 0x10, n, 0, 1, fsz,
                       w, h, 0, 0, 0, 0)
    strh = b'vids' + handler + struct.pack('<IHHIIIIIIiI4h', 0, 0, 0, 0, int(usec), 1000000, 0, n,
                                           fsz, -1, 0, 0, 0, w, h)
    strf = struct.pack('<IiiHHIIiiII', 40, w, -h, 1, 24, 0, fsz, 0, 0, 0, 0) if col else \
        struct.pack('<IiiHH4sIiiII', 40, w, h, 1, 8, b'Y800', fsz, 0, 0, 0, 0)
    strl = b'LIST' + struct.pack('<I', 4 + len(chunk(b'strh', strh)) + len(chunk(b'strf', strf))) \
        + b'strl' + chunk(b'strh', strh) + chunk(b'strf', strf)
    hdrl_body = b'hdrl' + chunk(b'avih', avih) + strl
    hdrl = b'LIST' + struct.pack('<I', len(hdrl_body)) + hdrl_body
    movi_size = 4 + n * (8 + fsz + pad)
    cid = b'00dc' if col else b'00db'
    idx = b''.join(struct.pack('<4sIII', cid, 0x10, 4 + k * (8 + fsz + pad), fsz)
                   for k in range(n))
    riff_size = 4 + len(hdrl) + 8 + movi_size + 8 + len(idx)
    with open(path, 'wb') as f:
        f.write(b'RIFF' + struct.pack('<I', riff_size) + b'AVI ' + hdrl)
        f.write(b'LIST' + struct.pack('<I', movi_size) + b'movi')
        for fr in frames:
            f.write(cid + struct.pack('<I', fsz) + raw(fr))
            if pad:
                f.write(b'\0')
        f.write(b'idx1' + struct.pack('<I', len(idx)) + idx)


def _ser(path, frames, bayer, times=None):
    """SER file (8 / 16 bit, mono or Bayer; colour frames as BGR)."""
    import struct
    f0 = frames[0]
    h, w = f0.shape[:2]
    depth = 8 if f0.dtype == np.uint8 else 16
    cid = {'RGGB': 8, 'GRBG': 9, 'GBRG': 10, 'BGGR': 11}.get(bayer, 0)
    if f0.ndim == 3:
        cid = 101
    hdr = bytearray(178)
    hdr[:14] = b'LUCAM-RECORDER'
    struct.pack_into('<7i', hdr, 14, 0, cid, 0, w, h, depth, len(frames))
    with open(path, 'wb') as f:
        f.write(hdr)
        for fr in frames:
            f.write(np.ascontiguousarray(fr).astype(np.uint8 if depth == 8 else '<u2').tobytes())
        if times is not None:
            f.write((np.asarray(times, float) * 1e7 + 621355968000000000).astype('<u8').tobytes())


def write_clip(video, res, ev, base, bayer):
    """Short video around one event (+-CURVE_S), cut from the ORIGINAL raw frames around the
    event, following the alignment so that the place stays in the middle. Colour videos are
    debayered (AVI, 24 bit BGR), mono videos stay grey (AVI, Y800); 16 bit data is scaled to
    8 bit. Returns the file name or None."""
    shifts = res.get('shifts')
    if shifts is None or video is None:
        return None
    times_all = res.get('times_video')
    N = video.number
    pk = int(ev['video_frame'])
    fps_dt = float(np.median(np.diff(res['times']))) if len(res['times']) > 1 else 0.02
    nwin = int(round(CURVE_S / max(fps_dt, 1e-4)))
    lo, hi = max(0, pk - nwin), min(N - 1, pk + nwin)
    if res.get('radius'):
        size = int(np.clip(2.6 * 2 * res['radius'], 128, 512))
    else:
        size = 256
    size -= size % 4                    # rows without padding in 24 bit AVI
    ok = res.get('ok')
    sc = res.get('scale', 1)            # 2: stacked with 2x2 binning, clips stay full res
    cxp, cyp = ev['pos_frame_px']
    cxp, cyp = cxp * sc, cyp * sc
    size *= sc
    shifts = np.asarray(shifts, np.float64) * sc
    dpk = shifts[pk]
    frames, last = [], dpk
    for i in range(lo, hi + 1):
        d = shifts[i] if ok is None or ok[i] else last
        last = d
        cx = cxp + (d[1] - dpk[1])
        cy = cyp + (d[0] - dpk[0])
        x0 = int(round(cx - size / 2))
        y0 = int(round(cy - size / 2))
        x0 -= x0 % 2
        y0 -= y0 % 2
        raw = video.frame(i)
        H, W = raw.shape[:2]
        out = np.zeros((size, size) + raw.shape[2:], raw.dtype)
        sx0, sy0 = max(x0, 0), max(y0, 0)
        sx1, sy1 = min(x0 + size, W), min(y0 + size, H)
        if sx1 > sx0 and sy1 > sy0:
            out[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = raw[sy0:sy1, sx0:sx1]
        frames.append(out)
    if not frames:
        return None
    # debayer (the crop starts on even pixels, so the Bayer phase is that of the video) and
    # bring 16 bit data to 8 bit with one common scale for the whole clip
    cv_b = {'RGGB': 'BG', 'GRBG': 'GB', 'GBRG': 'GR', 'BGGR': 'RG'}.get(bayer)
    if cv_b and frames[0].ndim == 2:
        code = getattr(cv2, 'COLOR_Bayer%s2BGR_EA' % cv_b)
        frames = [cv2.cvtColor(np.ascontiguousarray(f), code) for f in frames]
    if frames[0].dtype != np.uint8:
        smp = np.stack(frames[::max(1, len(frames) // 20)])
        lo, hi = (float(v) for v in np.percentile(smp, [0.1, 99.95]))
        sc = 255. / max(hi - lo, 1.)
        frames = [np.clip((f.astype(np.float32) - lo) * sc, 0, 255).astype(np.uint8)
                  for f in frames]
    name = base + '_f%d.avi' % pk
    _avi(name, frames, fps_dt * 1e6)
    return name


def save_report(out_tif, res, log=print, video=None):
    """In the folder "Impacts" next to the stacked TIFF: <name>_impact.png (detection image + curve),
    <name>_impact.json (events, settings, largest z per frame) and for every event (at most
    MAX_CURVES) a time curve <name>_impact_<k>.png and a short video clip of the raw frames."""
    folder = os.path.join(os.path.dirname(os.path.abspath(out_tif)), IMPACT_DIR)
    os.makedirs(folder, exist_ok=True)
    base = os.path.join(folder, os.path.splitext(os.path.basename(out_tif))[0] + '_impact')
    report_image(res, base + '.png')
    evs = res.get('events_full') or []
    files = []
    for k, ev in enumerate(evs[:MAX_CURVES], 1):
        src = res['events'][k - 1] if k - 1 < len(res['events']) else {}
        for key in ('curve_z', 'curve_bright_pct', 'curve_rows'):
            if key in src and key not in ev:
                ev[key] = src[key]
        if 'curve_z' in ev and curve_image(res, ev, base + '_%d.png' % k):
            ev['curve_png'] = os.path.basename(base + '_%d.png' % k)
            files.append(ev['curve_png'])
        try:
            clip = write_clip(video, res, ev, base + '_%d' % k, res.get('bayer'))
        except Exception as ex:                     # a clip must never break the report
            clip = None
            log(_('Impact clip could not be written: %s') % ex)
        if clip:
            ev['clip'] = os.path.basename(clip)
            files.append(ev['clip'])
    times = np.asarray(res['times'], float)
    clean = []
    for ev in evs:
        e = dict(ev)
        rows = e.pop('curve_rows', None)
        if 'curve_z' in e:
            tr = times[rows] if rows is not None else times
            e['curve_time_s'] = [round(float(v), 4) for v in tr]
        clean.append(e)
    data = dict(mode=res.get('mode', 'planet'), threshold_sigma=res['threshold'],
                flash_fwhm_px=res['fwhm'] * 2,
                planet_radius_px=res['radius'] * 2 if res.get('radius') else None,
                frames_averaged=res['k'], rejected=res.get('rejected'),
                window_s=res['window_s'], geo_note=res.get('geo_note'), events=clean,
                z_max_per_frame=[round(float(v), 2) for v in res['z_max']],
                time_s_per_frame=[round(float(v), 4) for v in res['times']])
    with open(base + '.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1, default=float)
    log(_('Impact check saved: %s.png / .json') % base)
    if files:
        log(_('Impact check: time curves and video clips: %s') % ', '.join(files))
