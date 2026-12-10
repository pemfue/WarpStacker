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
        del D, T
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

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
    return dict(z_max=z_max, z_pos=z_pos, events=out, zmap=zmap, ref=ref_all, k=k, fwhm=fwhm,
                window_s=window_s if refs is not None else None, threshold=threshold,
                radius=radius, times=np.asarray(times, dtype=np.float64))


# ---------------------------------------------------------------------------------------------
# Moon: flashes on the night side (earthshine). Frames are processed one by one (whole field),
# the reference is the median of a sample of aligned frames, the noise is measured per frame in
# the dark area and corrected by a map of the local variability.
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


def save_report(out_tif, res, log=print):
    """Next to the stacked TIFF: <name>_impact.png (detection image + curve) and
    <name>_impact.json (events, settings, largest z per frame)."""
    base = os.path.splitext(out_tif)[0] + '_impact'
    report_image(res, base + '.png')
    data = dict(mode=res.get('mode', 'planet'), threshold_sigma=res['threshold'],
                flash_fwhm_px=res['fwhm'] * 2,
                planet_radius_px=res['radius'] * 2 if res.get('radius') else None,
                frames_averaged=res['k'], rejected=res.get('rejected'),
                window_s=res['window_s'], events=res['events_full'],
                z_max_per_frame=[round(float(v), 2) for v in res['z_max']],
                time_s_per_frame=[round(float(v), 4) for v in res['times']])
    with open(base + '.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1, default=float)
    log(_('Impact check saved: %s.png / .json') % base)
