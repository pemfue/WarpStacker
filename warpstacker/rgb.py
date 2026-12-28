# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""
Colour image from separate recordings through a red, a green and a blue filter (0.20.0).

Every colour is stacked on its own. With derotation all of them are rotated to one common time, the
middle of the whole series, so that the clouds coincide; axis, direction and tilt are determined
once from all colours together. Then the colours are shifted onto green (this also removes the
atmospheric dispersion between them) and combined.

Moons and shadows in front of Jupiter do not move with the clouds: at the common time they would
appear three times, once per colour. Their places come from the ephemeris (galilean.py). In every
colour the spot is cut out, the clouds behind it are filled in from the two other colours (there the
spot was somewhere else), and the spot is put back at its place at the common time. Moons beside the
planet are moved in the same way.
"""
import copy
import math
import os
import re

import cv2
import numpy as np

from . import dispersion
from .engine import Cancelled, Params, Stacker, VideoMismatch, resolve_bayer, save_tiff16
from .i18n import _
from .video import MultiVideo, frame_times, open_video

COLOURS = 'RGB'
BGR = {'R': 2, 'G': 1, 'B': 0}              # position in the OpenCV colour image
MAX_OFFSET_MIN = 30.                        # a colour may lie this far from the common time
MIN_MOVE = 0.006                            # in planet radii: a spot that moves less stays as it is
CORE_MU = (0.3, 0.6)                        # between these cosines the clouds' shift fades into the limb's
# In the light of the sun from the side (phase) the limb of red lies a little farther from the evening
# side than that of green, the limb of blue a little nearer: in radii per radian of phase angle.
# Measured in Peter's colour videos of 2026-12-06 and 2026-12-17 (0.25 / -0.15 px at 117 px radius).
LIMB_PHASE = {'R': 0.013, 'B': -0.008}
# Radius of the limb compared with green, measured in the same videos (between -0.13 and -0.24 px and
# between -0.07 and +0.09 px): in one recording the colours have the same size. Different seeing or
# focus in the three recordings gave up to 0.9 px: a coloured ring.
LIMB_SIZE = {'R': -0.0016, 'B': 0.}
SHADOW_REST = 0.045                         # the fitted disk leaves a small rest up to this distance (radii)
SHADOW_W, SHADOW_BETA = (0.02, 0.03, 0.04, 0.055, 0.07), (1.5, 2., 3., 5.)      # blur of a shadow (radii)
LIGHT_LON = 70.                             # course of the light: measured up to this longitude
LIMB_PASSES = 2                             # repetitions of the ring measurement, more change nothing
LIMB_RING = (0.80, 0.92)                    # beyond this distance (radii) the light is measured in rings
RING_Q = (0.75, 1.25, 0.01)                 # these rings
PREP_FRAMES = 300                           # frames per colour for the common geometry
_TOKENS = {'R': ('r', 'red', 'rot', 'rojo'), 'G': ('g', 'green', 'gruen', 'grün', 'grun', 'verde'),
           'B': ('b', 'blue', 'blau', 'azul')}


class RgbError(VideoMismatch):
    """The videos cannot be combined to a colour image."""


def colour_name(c):
    return {'R': _('red'), 'G': _('green'), 'B': _('blue')}[c]


def filter_from_name(path):
    """'R', 'G' or 'B' from the file name (a separate word: _R_, red, rot, rojo, ...), else None."""
    import unicodedata
    name = os.path.splitext(os.path.basename(os.path.normpath(path)))[0]
    name = unicodedata.normalize('NFC', name).lower()
    words = re.findall(r'[^\W\d_]+', name)
    found = {c for c, tok in _TOKENS.items() if any(w in tok for w in words)}
    return found.pop() if len(found) == 1 else None


def assign(paths):
    """{'R': [files], 'G': [...], 'B': [...]} and True if the filters were read from the names
    (False: order of the list)."""
    paths = [os.path.normpath(p) for p in paths]
    if len(paths) < 3:
        raise RgbError(_('Combine RGB needs at least three videos: red, green and blue'))
    got = [filter_from_name(p) for p in paths]
    if len(paths) == 3 and sum(g is not None for g in got) == 2 and len(set(got)) == 3:
        rest = (set(COLOURS) - set(got)).pop()              # two are known: the third is the rest
        got = [g or rest for g in got]
    if all(got) and set(got) == set(COLOURS):
        return {c: sorted(p for p, g in zip(paths, got) if g == c) for c in COLOURS}, True
    if len(paths) == 3 and (not any(got) or len(set(got) - {None}) < 3):
        return {c: [p] for c, p in zip(COLOURS, paths)}, False
    raise RgbError(_('The filter is not clear for every video. With more than three videos every file name '
                     'must contain the filter as a separate word, e.g. _R_, _G_, _B_ or red, green, blue.'))


def strip_filter(base):
    """File name without the word for the filter ('..._red' -> '...')."""
    words = '|'.join(sorted((t for v in _TOKENS.values() for t in v), key=len, reverse=True))
    out = re.sub(r'(?i)[ _\-.](?:%s)(?![^\W_])' % words, '', base)
    return out or base


def channel_path(out, c):
    """Name of the file for one colour, from the name of the colour image ('_RGB' -> '_R')."""
    d, n = os.path.split(out)
    k = n.rfind('_RGB')
    return os.path.join(d, n[:k] + '_' + c + n[k + 4:])


def _is_mono(video):
    """True if the four Bayer cells are equally bright on the object (mono camera)."""
    n = video.number
    m = np.mean([video.frame(int(i)).astype(np.float64) for i in np.linspace(0, n - 1, min(n, 12))], 0)
    m = m[:m.shape[0] & ~1, :m.shape[1] & ~1]
    cells = [m[a::2, b::2] for a in (0, 1) for b in (0, 1)]
    s = cv2.GaussianBlur(sum(cells) / 4., (0, 0), 2.)
    sky = float(np.percentile(s, 2))
    on = s > sky + 0.3 * (float(s.max()) - sky)
    v = [float(c[on].mean()) - sky for c in cells]
    return max(v) - min(v) < 0.012 * max(float(np.mean(v)), 1e-6)


class _Sample:
    """A part of the frames of a video, looks like a video of its own."""

    def __init__(self, video, index):
        self._v, self._i = video, np.asarray(index)
        self.number = len(index)

    def frame(self, k):
        return self._v.frame(int(self._i[k]))

    def __getattr__(self, name):
        if name in ('_v', 'parts', 'starts', 'timestamps') or name.startswith('__'):
            raise AttributeError(name)
        return getattr(self._v, name)


class RgbStacker:
    """Same use as engine.Stacker: s = RgbStacker(paths, params, ...); bgr = s.run().
    s.channels: the three single stacks (same size, coincident); s.save(out) writes them."""

    def __init__(self, paths, params=None, progress=None, log=None, notify=None):
        self.p = params or Params()
        self.progress = progress or (lambda t, f: None)
        self.log = log or (lambda s: None)
        self.notify = notify or (lambda k, v: None)
        self.files, self.by_name = assign(paths)
        self.info, self.reference, self.channels = {}, None, {}
        self.impacts = []
        self.video = None
        self._cur = None
        self._stop = False

    def cancel(self):
        self._stop = True
        if self._cur is not None:
            self._cur.cancel()

    def _stacker(self, c, p):
        if self._stop:
            raise Cancelled()
        f = self.files[c]
        name = colour_name(c)
        s = Stacker(f if len(f) > 1 else f[0], p, log=self.log, notify=self.notify,
                    progress=lambda t, x: self.progress('%s: %s' % (name, t), x))
        self._cur = s
        if self._stop:
            s.cancel()
        return s

    # ---- run
    def run(self):
        p = self.p
        derot = p.mode == 'planet' and p.derotate in ('Jupiter', 'Saturn', 'Mars')
        self.log(_('Combine RGB: %s') % (_('filters from the file names') if self.by_name else
                                         _('filters from the order in the list')))
        for c in COLOURS:
            self.log('  %s: %s' % (colour_name(c), ' + '.join(os.path.basename(f) for f in self.files[c])))
        self._times()
        bayer = {c: self._bayer(c) for c in COLOURS}
        common = self._geometry(bayer) if derot else {}
        if not derot:
            self._warn()
        raw, runs = {}, {}
        for c in COLOURS:
            self.log('\n=== %s ===' % colour_name(c).upper())
            q = copy.copy(p)
            q.rgb, q.dispersion, q.bayer = False, False, bayer[c]
            for k, v in common.items():
                setattr(q, k, v)
            if derot:
                q.ref_time = self.t0 - self.start[c]
            s = self._stacker(c, q)
            img = s.run()
            if img.ndim == 3:                       # colour camera: only the colour of the filter
                img = img[..., BGR[c]]
            if derot and 'derot_geom' not in s.info:
                raise RgbError(_('Derotation of the %s recording failed') % colour_name(c))
            y0, _y1, x0, _x1 = s.info['crop']
            raw[c], runs[c] = img.astype(np.float32), s
            if derot and p.derotate == 'Jupiter':
                raw[c] = self._light(c, bayer[c], raw[c], s.info)
            s.origin = (y0, x0)
            if s.info.get('impact'):
                self.impacts.append((c, s.info['impact'], s.video))
        self.log('\n=== RGB ===')
        g = runs['G']
        self.info, self.reference, self.video = dict(g.info), g.reference, g.video
        self.info['impact'] = None
        self.info['ref_time'] = self.t0 if self.known and derot else None      # for the file name
        self._combine(raw, runs, derot)
        return cv2.merge([self.channels['B'], self.channels['G'], self.channels['R']])

    def save(self, out, bit_depth):
        """Single stacks and impact reports next to the colour image; returns the file names."""
        names = []
        for c in COLOURS:
            names.append(save_tiff16(channel_path(out, c), self.channels[c], bit_depth))
        for c, res, video in self.impacts:
            from .impact import save_report
            try:
                save_report(channel_path(out, c), res, log=self.log, video=video)
            except Exception as ex:
                self.log(_('Impact report could not be saved: %s') % ex)
        return names

    # ---- preparation
    def _times(self):
        """Start and frame times of every colour, common time t0 = middle of the whole series."""
        from .rectime import recording_start
        self.start, self.rel, self.known = {}, {}, True
        for c in COLOURS:
            f = self.files[c]
            v = MultiVideo(f) if len(f) > 1 else open_video(f[0])
            t0, _src, ok = recording_start(f[0])
            self.known &= ok
            self.start[c], self.rel[c] = t0, frame_times(v)[0]
        a = min(self.start[c] for c in COLOURS)
        b = max(self.start[c] + float(self.rel[c][-1]) for c in COLOURS)
        self.span, self.t0, self.begin = b - a, (a + b) / 2., a

    def _bayer(self, c):
        """Bayer pattern of one colour; a mono camera is recognised in the image."""
        f = self.files[c][0]
        v = open_video(f)
        pattern, src, _note = resolve_bayer(v, self.p.bayer, f)
        if getattr(v, 'color', False):
            mono = False
        elif self.p.bayer != 'auto':
            return self.p.bayer
        elif getattr(v, 'header_bayer', None) or (src and src != _('not stored in the file, default')):
            mono = pattern == 'Mono'
            if mono:
                return pattern
        else:
            mono = _is_mono(v)
        if mono:
            self.log(_('%s: mono camera (no Bayer pattern visible)') % colour_name(c))
            return 'Mono'
        self.log(_('%s: colour camera, only its %s channel is used') % (os.path.basename(f), colour_name(c)))
        return self.p.bayer if getattr(v, 'color', False) else pattern

    def _warn(self):
        """Derotation is off: red line if the planet rotates too far between the colours."""
        from . import rotcheck
        f = self.files['G'][0]
        try:
            v = open_video(f)
            from .engine import _half_mono
            planet = rotcheck.planet_from_name(f)
            if planet == '' or (planet is None and self.p.mode != 'planet'):
                return
            re_px = rotcheck.radius(_half_mono(v.frame(0), 'mono'), planet or 'Jupiter', self.t0)
            txt = rotcheck.missing(f, self.span, re_px / 2. if self.p.bin2 else re_px, self.p.mode,
                                   self.p.derotate, True)
        except Exception:                               # only a hint
            return
        if txt:
            self.log(txt)

    def _sample(self, c, bayer, prepare, quality=None):
        """Stacker for a small stack of one colour without derotation, and its frame numbers.
        quality: of all frames, then only from the best ones (as sharp as the full stack)."""
        q = copy.copy(self.p)
        q.rgb, q.prepare_only, q.derotate, q.local_selection = False, prepare, 'off', False
        q.track_moons = q.impact_check = q.dispersion = False
        q.bayer, q.tile, q.ref_frames, q.select_percent = bayer, 64, 30, 50.
        s = self._stacker(c, q)
        s.log = lambda t: None
        s.notify = lambda k, v: None
        # one video of this colour, the middle one: no rotation within the image
        v = s.video
        n0, n1 = 0, v.number
        if isinstance(v, MultiVideo):
            k = len(v.parts) // 2
            n0, n1 = int(v.starts[k]), int(v.starts[k + 1])
        idx = np.unique(np.linspace(n0, n1 - 1, min(PREP_FRAMES, n1 - n0)).astype(int))
        if quality is not None and len(quality) == v.number:
            n = max(int((n1 - n0) * self.p.select_percent / 100.), min(PREP_FRAMES, n1 - n0))
            best = np.sort(n0 + np.argsort(-np.asarray(quality[n0:n1]), kind='stable')[:n])
            idx = best[np.unique(np.linspace(0, n - 1, min(PREP_FRAMES, n)).astype(int))]
        s.video = _Sample(v, idx)
        return s, idx

    def _light(self, c, bayer, img, info):
        """Give the derotated image the light of its own recording back (0.20.2). The light does not
        rotate with the clouds, and it falls off differently in every colour towards the evening
        side. The gain during stacking knows only one course for all colours and leaves a rest,
        opposite for red and blue: a reddish and a bluish limb. The rest is measured against a
        small stack without derotation: on the disk as a function of the longitude alone, at the
        limb and just outside ring by ring (0.20.5, _limb_light)."""
        from . import derotation
        geom = info['derot_geom']
        own = self._sample(c, bayer, False, info['quality'])[0].run()
        if own.ndim == 3:
            own = own[..., BGR[c]]
        lon = np.arange(-88., 88.1, 1.)
        fit = lambda m: derotation.estimate(m, self.p.derotate, geom.axis_deg, geom.tilt_deg)

        def course(m):
            m = m - np.float32(np.percentile(m, 1.))
            t = derotation.shade_table(m, fit(m))
            return np.log(np.maximum(t, 0.02))
        rest = np.median((course(own.astype(np.float32)) - course(img))[8:-8], axis=0)      # +-48 deg
        rest = np.interp(lon, lon[abs(lon) <= LIGHT_LON], rest[abs(lon) <= LIGHT_LON])
        rest = cv2.GaussianBlur(rest.astype(np.float32)[None], (0, 0), 4., borderType=cv2.BORDER_REPLICATE)[0]
        rest = np.clip(rest, -0.2, 0.2)
        # on the image; outside the limb the value of the limb, fading out in the sky
        g = fit(img)
        yy, xx = np.mgrid[0:img.shape[0], 0:img.shape[1]].astype(np.float32)
        u = ((xx - g.cx) * g.e[0] + (yy - g.cy) * g.e[1]) / g.re
        v = ((xx - g.cx) * g.a[0] + (yy - g.cy) * g.a[1]) / g.ra
        q = np.hypot(u, v)
        n = np.maximum(q, 1.)
        x = np.clip(u / n / np.sqrt(np.maximum(1. - (v / n) ** 2, 1e-6)), -1., 1.)
        fade = np.clip((1.4 - q) / 0.4, 0., 1.)
        gain = np.interp(np.degrees(np.arcsin(x)), lon, rest) * fade * fade * (3. - 2. * fade)
        out = (img * np.exp((1. - _ramp(q, *LIMB_RING)) * gain)).astype(np.float32)
        # the limb itself: ring by ring. The fitted outline follows the light a little, so repeat
        for _u in range(LIMB_PASSES):
            g = fit(out)
            u = ((xx - g.cx) * g.e[0] + (yy - g.cy) * g.e[1]) / g.re
            v = ((xx - g.cx) * g.a[0] + (yy - g.cy) * g.a[1]) / g.ra
            q = np.hypot(u, v)
            ring = self._limb_light(own.astype(np.float32), out, fit)
            k = (np.degrees(np.arctan2(v, u)) % 360.).astype(np.float32)
            n = np.clip((q - RING_Q[0]) / RING_Q[2], 0, len(ring) - 1).astype(np.float32)
            ring = cv2.remap(np.concatenate([ring, ring[:, :1]], 1), k, n, cv2.INTER_LINEAR)
            out = (out * np.exp(_ramp(q, *LIMB_RING) * ring)).astype(np.float32)
        return out

    def _limb_light(self, own, img, fit):
        """Smooth course of the light along the limb and just outside (0.20.5): logarithm of the
        brightness without / with derotation over the distance from the centre (rows, RING_Q) and
        the angle (1 degree). The limb stands still, but every colour is rotated by another angle;
        its blurred edge came out steeper on one side for red and on the other side for blue.
        Belts and clouds are not touched."""
        out = []
        th = np.radians(np.arange(360.))
        q = np.arange(*RING_Q)[:, None]
        for m in (own, img):
            m = m - np.float32(np.median(np.concatenate([m[:6].ravel(), m[-6:].ravel()])))
            g = fit(m)
            px = g.cx + q * (g.re * np.cos(th) * g.e[0] + g.ra * np.sin(th) * g.a[0])
            py = g.cy + q * (g.re * np.cos(th) * g.e[1] + g.ra * np.sin(th) * g.a[1])
            a = cv2.remap(m, px.astype(np.float32), py.astype(np.float32), cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REPLICATE)
            a = a / float(np.median(a[0]))
            out.append(np.log(np.maximum(a, 0.) + 0.02))
        r = np.concatenate([out[0] - out[1]] * 3, 1)                # closed circle
        r = np.median(np.stack([np.roll(r, k, 1) for k in range(-12, 13, 3)]), axis=0).astype(np.float32)
        r = cv2.GaussianBlur(r, (0, 0), sigmaX=6., sigmaY=1., borderType=cv2.BORDER_REPLICATE)[:, 360:720]
        return np.clip(r, -0.4, 0.4)

    def _geometry(self, bayer):
        """Axis, direction and tilt from all colours together (each of them alone is too short to
        show the direction of rotation). Returns the parameters for the single runs."""
        from . import derotation
        p = self.p
        if not self.known:
            raise RgbError(_('Combine RGB with derotation needs the recording time of every video '
                             '(settings file, file name or SER header).'))
        off = {c: self.start[c] + float(self.rel[c].mean()) - self.t0 for c in COLOURS}
        far = max(abs(x) for x in off.values()) / 60.
        if far > MAX_OFFSET_MIN:
            raise RgbError(_('The recordings lie too far apart: %.0f min from the common time, at most %.0f min. '
                             'Please choose one red, green and blue series.') % (far, MAX_OFFSET_MIN))
        import time
        self.log(_('Common time: %s UTC (middle of %.1f min); red %+.1f, green %+.1f, blue %+.1f min')
                 % ((time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(self.t0)), self.span / 60.)
                    + tuple(off[c] / 60. for c in COLOURS)))
        refs, when = {}, {}
        for c in COLOURS:
            s, idx = self._sample(c, bayer[c], True)
            refs[c] = s.run()
            when[c] = self.start[c] + float(np.median(self.rel[c][idx[s.info['ref_idx']]]))
        B = derotation.sub_earth_latitude(p.derotate, self.t0)
        tilts = [float(p.derot_tilt)] if p.derot_tilt is not None else \
            ([abs(B), -abs(B)] if abs(B) >= 0.5 else [0.])
        axis = p.derot_axis
        if axis is None:                            # mean direction of the three (modulo 180 deg)
            a = np.radians([derotation.estimate(refs[c], p.derotate, None, tilts[0]).axis_deg
                            for c in COLOURS])
            axis = 0.5 * math.degrees(math.atan2(np.sin(2 * a).sum(), np.cos(2 * a).sum()))
            self.log(_('Polar axis: red %.1f°, green %.1f°, blue %.1f°, used %.1f°')
                     % (tuple(np.degrees(a)) + (axis,)))
        w = math.radians(derotation.omega_deg_per_s(p.derotate))
        scores = {}
        for tl in tilts:
            g = {c: derotation.estimate(refs[c], p.derotate, axis, tl) for c in COLOURS}
            img_s = derotation.image_sign(g['G'])
            for user in ((1, -1) if not p.derot_sign else (p.derot_sign,)):
                hp = {}
                for c in COLOURS:
                    h, wd = refs[c].shape
                    ox, oy = g[c].offsets((h, wd), user * img_s * w * (when[c] - self.t0))
                    n = int(g['G'].re * 0.75)               # grid in units of the radius
                    yy, xx = np.mgrid[-n:n + 1, -n:n + 1].astype(np.float32) * np.float32(0.75 / n)
                    m = refs[c] - cv2.GaussianBlur(refs[c], (0, 0), 0.07 * g[c].re)
                    bx, by = xx * g[c].re + g[c].cx, yy * g[c].re + g[c].cy
                    bx, by = bx.astype(np.float32), by.astype(np.float32)
                    bl = dict(interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                    mx = (bx + cv2.remap(ox, bx, by, **bl)).astype(np.float32)
                    my = (by + cv2.remap(oy, bx, by, **bl)).astype(np.float32)
                    d = cv2.remap(m, mx, my, **bl)
                    hp[c] = d[xx * xx + yy * yy < 0.75 ** 2]
                pairs = (('R', 'G'), ('G', 'B'), ('R', 'B'))
                scores[(user, tl)] = float(np.mean([np.corrcoef(hp[a], hp[b])[0, 1] for a, b in pairs]))
        user, tl = max(scores, key=scores.get)
        if len(scores) > 1:
            self.log(_('Match of the colours after derotation: ') + ', '.join(
                '%s%s %.4f' % (_('clouds to the right') if u > 0 else _('clouds to the left'),
                               '' if len(tilts) == 1 else ' / %+.1f°' % t_, s)
                for (u, t_), s in sorted(scores.items(), key=lambda kv: -kv[1])))
        return dict(derot_axis=axis, derot_sign=user, derot_tilt=tl)

    # ---- colours onto each other
    def _combine(self, raw, runs, derot):
        from . import derotation
        geoms, size = {}, {}
        for c in COLOURS:
            if derot:
                g = copy.copy(runs[c].info['derot_geom'])
                y0, x0 = runs[c].origin
                g.cx, g.cy, g.base = g.cx - x0, g.cy - y0, None
                # place of the disk in this colour itself (with a colour camera the geometry of the
                # stacking comes from the mean of all colours, shifted by the dispersion)
                e = derotation.estimate(raw[c], self.p.derotate, g.axis_deg, g.tilt_deg)
                size[c] = e.re
                m = g.edge or (g.cx, g.cy)
                if g.edge:
                    m = (m[0] - x0, m[1] - y0) + m[2:]
                if math.hypot(e.cx - m[0], e.cy - m[1]) < 0.03 * g.re:
                    g.cx, g.cy = g.cx + e.cx - m[0], g.cy + e.cy - m[1]
                    m = (e.cx, e.cy) + m[2:]
                if g.edge:
                    g.edge = m
                geoms[c] = g
        H, W = raw['G'].shape
        # first estimate: channel c at x + d belongs to green at x
        d = {'G': (0., 0.)}
        for c in 'RB':
            if derot:
                d[c] = (geoms[c].cy - geoms['G'].cy, geoms[c].cx - geoms['G'].cx)
            else:
                d[c] = self._coarse(raw['G'], raw[c])
        box = self._box(raw['G'], geoms.get('G'))
        jup = derot and self.p.derotate == 'Jupiter'
        limb = dict(d)
        if jup:
            from .galilean import sun_angle
            g = geoms['G']
            f = g.visible().re * sun_angle(self.t0) * runs['G'].info['derotation']['sign']
            for c in 'RB':
                limb[c] = (d[c][0] + LIMB_PHASE[c] * f * g.e[1], d[c][1] + LIMB_PHASE[c] * f * g.e[0])
        core = self._core(geoms['G'], (H, W)) if jup else None
        scale = {c: float(np.clip(size[c] / size['G'] - 1. - LIMB_SIZE[c], -0.012, 0.012)) if jup else 0.
                 for c in 'RB'}

        def place():
            out = {c: _place(raw[c], d[c], (H, W)) for c in COLOURS}
            if core is not None:
                for c in 'RB':
                    if d[c] != limb[c] or scale[c]:
                        out[c] = core * out[c] + (1. - core) * _resize(
                            _place(raw[c], limb[c], (H, W)), geoms['G'].visible(), scale[c])
            return out
        ch, spots = place(), None
        # Jupiter: moons and shadows move against the clouds and would pull the shift measured in the
        # image. While they are in it only the place of the disk (limb) counts.
        exact = True
        if jup and not self.p.track_moons:
            exact = not self._note_spots(geoms['G'])
        elif jup:
            spots = _Spots(self, ch, geoms['G'], runs)
            exact = spots.find()
            if not spots.spots and not spots.groups:
                spots = None
        for _u in range(2 if exact else 0):
            m = spots.clean() if spots is not None else ch
            for c in 'RB':
                e = self._fine(m['G'], m[c], box, 1.5 if derot else 2. if box is not None else 8.)
                if e is None:
                    self.log(_('Note: the %s image could not be aligned exactly with the green one')
                             % colour_name(c))
                else:
                    d[c] = (d[c][0] + e[0], d[c][1] + e[1])
            ch = place()
            if spots is not None:
                spots.ch = ch
        if spots is not None:
            spots.clean()
            ch = spots.compose()
        elif derot and self.p.derotate != 'Jupiter' and any(runs[c].info.get('moons') for c in COLOURS):
            self.log(_('Note: moons outside the planet\'s disk moved between the colours, they appear once per colour.'))
        for c in 'RB':
            self.log(_('%s shifted onto green by %+.2f/%+.2f px (y/x)') % ((colour_name(c),) + d[c]))
        # common field of the three colours, never cutting the planet
        y0, y1, x0, x1 = 0, H, 0, W
        for c in 'RB':
            h, w = raw[c].shape
            y0, y1 = max(y0, math.ceil(-d[c][0])), min(y1, math.floor(h - d[c][0]))
            x0, x1 = max(x0, math.ceil(-d[c][1])), min(x1, math.floor(w - d[c][1]))
        if box is not None:
            y0, y1, x0, x1 = min(y0, box[0]), max(y1, box[1]), min(x0, box[2]), max(x1, box[3])
        if y1 - y0 < 16 or x1 - x0 < 16:
            raise RgbError(_('The three recordings have no common field'))
        self.channels = {c: np.ascontiguousarray(np.maximum(ch[c][y0:y1, x0:x1], 0.)) for c in COLOURS}
        self.info['rgb_shift'] = d

    @staticmethod
    def _core(geom, shape):
        """Weight 1 on the clouds, 0 at the limb and outside. The limb does not rotate: it keeps the
        place measured on the limb itself, the exact shift from the clouds would give a colour
        fringe there (0.20.2)."""
        return geom.visible().inner_weight(shape, *CORE_MU)

    def _box(self, img, geom):
        """Box around the planet for the exact alignment (surface: everything)."""
        H, W = img.shape
        if self.p.mode != 'planet':
            return None
        m = 16
        if geom is not None:
            r = geom.re * (2.4 if self.p.derotate == 'Saturn' else 1.)
            return (max(int(geom.cy - r) - m, 0), min(int(geom.cy + r) + m, H),
                    max(int(geom.cx - r) - m, 0), min(int(geom.cx + r) + m, W))
        cy, cx, lab = _object(img)
        ys, xs = np.nonzero(lab)
        return (max(int(ys.min()) - m, 0), min(int(ys.max()) + m, H),
                max(int(xs.min()) - m, 0), min(int(xs.max()) + m, W))

    def _coarse(self, a, b):
        if self.p.mode == 'planet':
            ya, xa, _l = _object(a)
            yb, xb, _l = _object(b)
            return yb - ya, xb - xa
        # surface: the fields may differ by a large part of the image
        n = [cv2.getOptimalDFTSize(max(a.shape[k], b.shape[k])) for k in (0, 1)]
        best = []
        for m in (a, b):
            s = cv2.GaussianBlur(m, (0, 0), 1.5) - cv2.GaussianBlur(m, (0, 0), 8.)
            s = s * np.outer(np.hanning(m.shape[0]), np.hanning(m.shape[1])).astype(np.float32)
            f = np.zeros(n, np.float32)
            f[:m.shape[0], :m.shape[1]] = s
            best.append(f)
        (dx, dy), _r = cv2.phaseCorrelate(best[0], best[1])
        return dy, dx

    def _fine(self, ref, img, box, limit):
        """Remaining shift e: img(x + e) ~ ref(x); None if it is not plausible."""
        if box is None:
            H, W = ref.shape
            box = (H // 8, H - H // 8, W // 8, W - W // 8)
        y0, y1, x0, x1 = box
        win = np.outer(np.hanning(y1 - y0), np.hanning(x1 - x0))
        e = dispersion.measure_shift(dispersion._prep(ref[y0:y1, x0:x1], win),
                                     dispersion._prep(img[y0:y1, x0:x1], win))
        return e if max(abs(e[0]), abs(e[1])) <= limit else None

    def _note_spots(self, geom):
        from . import rotcheck
        txt = rotcheck.transits(self.files['G'][0], self.begin, self.span, geom.re, self.p.mode,
                                self.p.derotate, False)
        if txt:
            self.log(txt)
        return bool(txt)


def _ramp(x, a, b):
    """0 below a, 1 above b, smooth in between."""
    t = np.clip((x - a) / (b - a), 0., 1.)
    return t * t * (3. - 2. * t)


def _object(img):
    """Centre (y, x) and mask of the largest bright area."""
    b = cv2.GaussianBlur(img, (0, 0), 2.)
    b = b - float(np.median(b))
    n, lab, st, cen = cv2.connectedComponentsWithStats((b > 0.2 * float(b.max())).astype(np.uint8))
    k = 1 + int(np.argmax(st[1:, 4]))
    return float(cen[k][1]), float(cen[k][0]), lab == k


def _place(img, d, shape):
    """out(x) = img(x + d) on the given canvas, edges continued."""
    iy, ix = int(round(d[0])), int(round(d[1]))
    M = np.float32([[1, 0, ix], [0, 1, iy]])
    out = cv2.warpAffine(img, M, (shape[1], shape[0]), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP,
                         borderMode=cv2.BORDER_REPLICATE)
    return dispersion.fourier_shift(out, iy - d[0], ix - d[1])


def _resize(img, geom, k):
    """The disk made smaller by the fraction k (about its centre); the sky farther out stays."""
    if abs(k) < 1e-5:
        return img
    yy, xx = np.mgrid[0:img.shape[0], 0:img.shape[1]].astype(np.float32)
    dx, dy = xx - np.float32(geom.cx), yy - np.float32(geom.cy)
    f = np.float32(k) * (1. - _ramp(np.hypot(dx, dy) / geom.re, 1.1, 1.4)).astype(np.float32)
    return cv2.remap(img, xx + f * dx, yy + f * dy, cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)


def _membrane(img, hole):
    """Smooth surface over the hole, spanned by the values at its edge."""
    out = img.copy()
    ys, xs = np.nonzero(hole)
    if not len(ys):
        return out
    H, W = img.shape
    y0, y1 = max(ys.min() - 2, 0), min(ys.max() + 3, H)
    x0, x1 = max(xs.min() - 2, 0), min(xs.max() + 3, W)
    p, m = out[y0:y1, x0:x1].copy(), hole[y0:y1, x0:x1]
    if m.all():
        return out
    p[m] = float(p[~m].mean())
    k = np.float32([[0, .25, 0], [.25, 0, .25], [0, .25, 0]])
    for _u in range(4 * max(p.shape) ** 2 // 10 + 200):
        q = cv2.filter2D(p, -1, k, borderType=cv2.BORDER_REPLICATE)
        p[m] = q[m]
    out[y0:y1, x0:x1] = p
    return out


class _Spots:
    """Moons and shadows of Jupiter in the three derotated colours (canvas of green)."""

    def __init__(self, owner, ch, geom, runs):
        self.o, self.ch, self.geom, self.log = owner, ch, geom, owner.log
        self.sign = runs['G'].info['derotation']['sign']
        self.t, self.t_own = {}, {}
        for c in COLOURS:
            i = runs[c].info
            sel = np.asarray(i['selected'])
            q = np.asarray(i['quality'])[sel]
            self.t[c] = owner.start[c] + float(np.average(owner.rel[c][sel], weights=np.maximum(q, 0) + 1e-12))
            self.t_own[c] = i['derotation'].get('t_own', self.t[c] - owner.start[c]) + owner.start[c]
        self.moons = {c: runs[c].info.get('moons') or [] for c in COLOURS}
        self.origin = {c: runs[c].origin for c in COLOURS}
        self.gc = {c: runs[c].info['derot_geom'] for c in COLOURS}
        self.spots, self.groups, self.fits = [], [], []
        self.margin = max(0.08 * geom.re, 6.)
        self.psf = max(0.02 * geom.re, 1.2)

    def _delta(self, t):
        from .derotation import omega_deg_per_s
        return self.sign * math.radians(omega_deg_per_s('Jupiter')) * (t - self.o.t0)

    def _at(self, t, north):
        """{key: (place x, y in the frame at time t, state, r px)}; state 'on', 'edge', 'off'."""
        from .galilean import positions
        from .transit import RHO_MAX, orientation, rho
        ev, nv = orientation(self.geom, self.sign, north)
        out = {}
        for key, (X, Y, _z, r) in positions(t, beside=True).items():
            q = rho(X, Y, self.geom)
            edge = q < 1. + 3. * r + 0.1 if key[1] == 'moon' else True
            out[key] = (np.array([self.geom.cx, self.geom.cy]) + self.geom.re * (X * ev + Y * nv),
                        'on' if q < RHO_MAX else 'edge' if edge else 'off', r * self.geom.re)
        return out

    def find(self):
        """Which spots have to be moved (self.spots)? Checks in the images that they are really there.
        Returns False if some that are in front of the disk stay where they are."""
        from . import derotation, transit
        geom, H, W = self.geom, *self.ch['G'].shape
        B = derotation.sub_earth_latitude('Jupiter', self.o.t0)
        if abs(B) >= 0.5 and geom.b:
            norths = (1 if geom.b * B > 0 else -1,)
        else:
            # (nearly) upright axis: first the image that is not mirrored
            ev, nv = transit.orientation(geom, self.sign, 1)
            n = 1 if ev[0] * nv[1] - ev[1] * nv[0] < 0 else -1
            norths = (n, -n)
        best = None
        for north in norths:
            meas = []
            for c in COLOURS:
                delta = self._delta(self.t[c])
                for key, (P, state, r) in self._at(self.t[c], north).items():
                    if state == 'on':
                        q = transit.cloud_place(P, delta, geom, (H, W))
                        z, ox, oy = transit.contrast([self.ch[c]], [q], r, geom, max(0.05 * geom.re, 3.))
                        dark = key[1] == 'shadow' or key[0] in ('Ganymede', 'Callisto')
                        ok = abs(z) >= 6. and (z < 0 or not dark)
                    elif state == 'off' and 8 < P[0] < W - 8 and 8 < P[1] < H - 8:
                        z, ox, oy = self._peak(self.ch[c], P)
                        ok = z >= 6.
                    else:
                        continue
                    if ok:
                        meas.append((key[1] == 'shadow', abs(z), ox, oy, c, key))
            # one offset for all (geometry, clock): median of the clearest spot of every colour
            top = [max((m for m in meas if m[4] == c), key=lambda m: m[:2]) for c in COLOURS
                   if any(m[4] == c for m in meas)]
            # the end of the axis that is north: with the right one all spots are at their places,
            # not only those near the equator
            off = np.median([m[2:4] for m in top], axis=0) if top else np.zeros(2)
            fit = [m for m in meas if math.hypot(m[2] - off[0], m[3] - off[1]) < 0.055 * geom.re]
            score = sum(min(m[1], 15.) for m in fit)
            if best is None or score > 1.1 * best[0]:
                best = (score, north, top, meas)
        _s, north, top, meas = best
        places = {c: self._at(self.t[c], north) for c in COLOURS}
        ref = self._at(self.o.t0, north)
        keys, left = [], False
        for key in sorted(ref):
            pos = [places[c].get(key) for c in COLOURS] + [ref[key]]
            nm = _(key[0]) if key[1] == 'moon' else _('shadow of %s') % _(key[0])
            seen = lambda P: 0 <= P[0] < W and 0 <= P[1] < H
            if not any(q is not None and seen(q[0]) for q in pos):
                continue
            if any(q is None or q[1] == 'edge' for q in pos):
                left = True
                self.log(_('  %s: at the limb in one of the colours or at the common time, not corrected') % nm)
                continue
            if not all(seen(q[0]) for q in pos):
                self.log(_('  %s: not inside the field in every colour, not corrected') % nm)
                continue
            keys.append((key, nm))
        if not keys:
            return not left
        if len(top) < 2:
            self.log(_('Note: moons and shadows are not visible at the calculated place, they are not corrected. '
                       'Please check the recording time (clock, time zone).'))
            return False
        self.off = np.median([m[2:4] for m in top], axis=0)
        places_of = self._offsets_of(meas, places)
        dev = max(math.hypot(m[2] - self.off[0], m[3] - self.off[1]) for m in top)
        if dev > max(3., 0.035 * geom.re):
            self.log(_('Note: the measured places of moons and shadows do not fit together in the three colours '
                       '(%.1f px), they are not corrected') % dev)
            return False
        for key, nm in keys:
            s = dict(key=key, moon=key[1] == 'moon', r=ref[key][2], P0=ref[key][0] + places_of(key), P={}, q={}, d={})
            s['R'] = s['r'] + self.margin
            for c in COLOURS:
                P, state, _r = places[c][key]
                t = self.t[c]
                if state == 'off':
                    # a moon tracked by the stacking stands at its place at the time of the reference
                    P2 = self._at(self.t_own[c], north)[key][0]
                    gx, gy = geom.cx - self.gc[c].cx, geom.cy - self.gc[c].cy
                    if any(math.hypot(m[0] + gx - P2[0], m[1] + gy - P2[1]) < 10. for m in self.moons[c]):
                        t, P = self.t_own[c], P2
                P = P + places_of(key)
                s['P'][c], s['d'][c] = P, self._delta(t) if state == 'on' else 0.
                s['q'][c] = transit.cloud_place(P, s['d'][c], geom, (H, W))
            s['nm'], s['mv'] = nm, [math.hypot(*(s['q'][c] - s['P0'])) for c in COLOURS]
            self.spots.append(s)
        # a spot that keeps pace with the clouds stays in the cloud image, unless a moving one
        # touches it
        moving = [s for s in self.spots if max(s['mv']) >= max(MIN_MOVE * geom.re, 0.4)]
        close = lambda a, b, d: any(math.hypot(*(a['q'][c] - b['q'][c])) < d for c in COLOURS)
        # touching ones cannot be cut out singly: groups for _fit_group
        rest = list(self.spots)
        while rest:
            grp = [rest.pop(0)]
            for a in grp:
                for b in [b for b in rest if close(a, b, a['r'] + b['r'] + 0.06 * geom.re)]:
                    grp.append(b)
                    rest.remove(b)
            if len(grp) > 1 and any(s in moving for s in grp):
                self.groups.append(([s for s in grp if s in moving], [s for s in grp if s not in moving]))
        grouped = [s for a, b in self.groups for s in a + b]
        for s in list(self.spots):
            stay = s not in moving and (s in grouped or not any(close(s, m, s['R'] + m['R']) for m in moving))
            if s in grouped or stay:
                self.spots.remove(s)
            if stay:
                self.log(_('  %s: moves with the clouds, no correction needed') % s['nm'])
            else:
                self.log(_('  %s: moved by %.1f / %.1f / %.1f px (red / green / blue) to its place at the common time')
                         % ((s['nm'],) + tuple(s['mv'])))
        for g in self.groups:
            self._fit_group(*g)
        if not self.spots and not self.groups:
            return not left
        self.log(_('Moons and shadows: found %.1f px beside the calculated place') % math.hypot(*self.off))
        return not left

    def _disc(self, s, c, off, sigma, sl, at_ref=False):
        """Blurred disk of a spot (height 1) in colour c or at the common time."""
        yy, xx = np.mgrid[sl].astype(np.float32)
        P = s['P0'] if at_ref else s['P'][c]
        if s['d'][c] and not at_ref:
            ox, oy = self.geom.offsets(self.ch['G'].shape, s['d'][c])
            xx, yy = xx + ox[sl], yy + oy[sl]
        d = np.hypot(xx - P[0] - off[0], yy - P[1] - off[1])
        # disk of radius r convolved with a Gaussian, height 1 for a large disk
        k = np.linspace(0., s['r'], 9)[1:] - s['r'] / 16.
        out = np.zeros_like(d)
        for q in k:
            z = d * q / sigma ** 2
            i0e = np.where(z < 30., np.i0(np.minimum(z, 30.)) * np.exp(-np.minimum(z, 30.)),
                           1. / np.sqrt(2 * math.pi * np.maximum(z, 1e-3)))
            out += q / sigma ** 2 * np.exp(-0.5 * ((d - q) / sigma) ** 2) * i0e * s['r'] / 8.
        return out

    def _fit_group(self, moving, still):
        """Moons / shadows that touch each other: the three colours, brought to the same brightness,
        show the same clouds; only the moving spots differ. Every moving spot is described as a
        blurred disk, its brightness per colour follows by least squares (the clouds drop out as the
        mean of the colours), its exact place by trying."""
        H, W = self.ch['G'].shape
        q = np.array([s['q'][c] for s in moving + still for c in COLOURS] + [s['P0'] for s in moving])
        m = max(s['R'] for s in moving) + 4
        sl = (slice(max(int(q[:, 1].min() - m), 0), min(int(q[:, 1].max() + m), H)),
              slice(max(int(q[:, 0].min() - m), 0), min(int(q[:, 0].max() + m), W)))
        yy, xx = np.mgrid[sl]
        far = np.min([np.hypot(xx - a, yy - b) for a, b in q], axis=0) > 0.75 * m
        base = np.mean([self.ch[c][sl] for c in COLOURS], axis=0)
        N, gain = [], []
        for c in COLOURS:                                       # same brightness as the mean
            M = np.stack([base[far], np.ones(int(far.sum()))], 1)
            (f, g), *_r = np.linalg.lstsq(M, self.ch[c][sl][far], rcond=None)
            N.append((self.ch[c][sl] - g) / f)
            gain.append(f)
        N = np.stack(N)
        # fine structure only: broad colour differences of the clouds must not be mistaken for a spot
        hp = lambda m: m - cv2.GaussianBlur(m, (0, 0), 0.05 * self.geom.re)
        N = np.stack([hp(n.astype(np.float32)) for n in N])
        y = (N - N.mean(0)).ravel()

        def solve(off, sigma):
            cols = []
            for s, fix in [(s, False) for s in moving] + [(s, True) for s in still]:
                for k, c in enumerate(COLOURS):
                    t = np.zeros_like(N)
                    t[k] = hp(self._disc(s, c, (0., 0.) if fix else off, sigma, sl).astype(np.float32))
                    cols.append((t - t.mean(0)).ravel())
            A = np.stack(cols, 1)
            G = A.T @ A
            a = np.linalg.solve(G + 1e-4 * np.trace(G) / len(G) * np.eye(len(G)), A.T @ y)
            return float(((y - A @ a) ** 2).sum()), a
        u, sigma = 0.01 * self.geom.re, self.psf
        best = min(((solve((a * u, b * u), sigma)[0], a * u, b * u) for a in range(-3, 4)
                    for b in range(-3, 4)), key=lambda t: t[0])
        for h in (0.5 * u, 0.25 * u):
            best = min(((solve((best[1] + a * h, best[2] + b * h), sigma)[0], best[1] + a * h, best[2] + b * h)
                        for a in (-1, 0, 1) for b in (-1, 0, 1)), key=lambda t: t[0])
        _e, dx, dy = best
        a = solve((dx, dy), sigma)[1]
        for n, s in enumerate(moving):
            self.fits.append((s, {c: float(a[3 * n + k]) * gain[k] for k, c in enumerate(COLOURS)},
                              (dx, dy), sigma))

    def _offsets_of(self, meas, places):
        """Function: spot -> distance (x, y) from its calculated place. Measured for every spot that
        is clearly visible in at least two colours; a faint one takes the value of the others of its
        kind (moon / shadow), otherwise the common one."""
        got = {}
        for m in meas:
            c, key = m[4], m[5]
            here = places[c][key][0] + np.array(m[2:4])
            # a faint spot next to a clear one: the search has found the clear one
            other = [n for n in meas if n[4] == c and n[5] != key and math.hypot(
                *(places[c][n[5]][0] + np.array(n[2:4]) - here)) < 0.7 * (places[c][key][2] + places[c][n[5]][2])]
            if all(math.hypot(m[2], m[3]) <= math.hypot(n[2], n[3]) for n in other):
                got.setdefault(key, []).append(m[2:4])
        own = {}
        for key, v in got.items():
            o = np.median(v, axis=0)
            if len(v) >= 2 and max(math.hypot(*(np.array(a) - o)) for a in v) < max(3., 0.03 * self.geom.re):
                own[key] = o

        def offset(key):
            if key in own:
                return own[key]
            same = [o for k, o in own.items() if k[1] == key[1]]
            return np.mean(same, axis=0) if same else self.off
        return offset

    @staticmethod
    def _peak(img, P):
        """Bright point near P beside the planet: (S/N, offset x, y)."""
        n = 14
        a = cv2.getRectSubPix(img, (2 * n + 1, 2 * n + 1), (float(P[0]), float(P[1])))
        d = cv2.GaussianBlur(a, (0, 0), 1.5) - cv2.GaussianBlur(a, (0, 0), 5.)
        yy, xx = np.mgrid[-n:n + 1, -n:n + 1]
        out = d[np.hypot(xx, yy) > 10]
        sd = 1.4826 * float(np.median(np.abs(out - np.median(out)))) + 1e-9
        s = np.where(np.hypot(xx, yy) <= 8, d, -1e9)
        iy, ix = np.unravel_index(int(np.argmax(s)), s.shape)
        w = np.maximum(d, 0) * (np.hypot(xx - (ix - n), yy - (iy - n)) < 4)
        return float(s[iy, ix]) / sd, float((w * xx).sum() / w.sum()), float((w * yy).sum() / w.sum())

    # ---- shadows: disk with the blur of the image including its wide, faint edge
    def _dist(self, s, c, off, sl):
        """Distance of every pixel from the spot (in the frame at its time), and the offsets from it."""
        yy, xx = np.mgrid[sl].astype(np.float32)
        if c is None:                                       # at the common time
            P = s['P0']
        else:
            P = s['P'][c]
            if s['d'][c]:
                ox, oy = self.geom.offsets(self.ch['G'].shape, s['d'][c])
                xx, yy = xx + ox[sl], yy + oy[sl]
        ux, uy = xx - P[0] - off[0], yy - P[1] - off[1]
        return np.hypot(ux, uy), ux, uy

    @staticmethod
    def _profile(r, w, beta, n):
        """Radial course (step 0.25 px, n values) of a disk of radius r blurred with a Moffat function."""
        h = 0.5
        m = int(n * 0.25 / h) + int(6 * w / h)
        ax = np.arange(-m, m + 1) * h
        d2 = ax[:, None] ** 2 + ax[None] ** 2
        disk = np.clip((r - np.sqrt(d2)) / h + 0.5, 0., 1.)
        psf = (1. + d2 / w ** 2) ** -beta
        f = np.fft.irfft2(np.fft.rfft2(np.fft.ifftshift(disk)) * np.fft.rfft2(np.fft.ifftshift(psf / psf.sum())),
                          disk.shape)
        return np.interp(np.arange(n) * 0.25, np.arange(m + 1) * h, f[0, :m + 1])

    def _fit_shadow(self, s):
        """Blurred disk for a shadow in every colour (0.20.2). The cut-out with a fixed radius lost the
        faint outer edge of the shadow: a bright ring after sharpening. The clouds under it come
        from the other colours, fitted to the surroundings."""
        H, W = self.ch['G'].shape
        Rb = s['r'] + 0.17 * self.geom.re
        lim = 0.02 * self.geom.re
        s['H'] = {c: (0., np.zeros(2), None) for c in COLOURS}
        n = int(4 * (2.5 * Rb + 20))
        shapes = [self._profile(s['r'], self.geom.re * w, b, n) for w in SHADOW_W for b in SHADOW_BETA]
        q = np.array([s['q'][c] for c in COLOURS])
        x0, y0 = np.maximum(np.floor(q.min(0) - Rb - 2), 0).astype(int)
        x1, y1 = np.ceil(q.max(0) + Rb + 3).astype(int)
        sl = (slice(y0, min(y1, H)), slice(x0, min(x1, W)))
        yy, xx = np.mgrid[sl].astype(np.float32)
        core = {c: np.hypot(xx - s['q'][c][0], yy - s['q'][c][1]) < s['r'] + self.margin for c in COLOURS}
        other = {c: np.zeros(core[c].shape, bool) for c in COLOURS}
        for s2 in self.spots:
            if s2 is not s:
                for c in COLOURS:
                    other[c] |= np.hypot(xx - s2['q'][c][0], yy - s2['q'][c][1]) < s2['R']
        lift = {c: _membrane(self.ch[c][sl], core[c]) for c in COLOURS}         # first guess
        for u in range(4):
            done = {}
            for c in COLOURS:
                a = self.ch[c][sl]
                use = (np.hypot(xx - s['q'][c][0], yy - s['q'][c][1]) < Rb) & ~other[c]
                off = s['H'][c][1]
                d, ux, uy = self._dist(s, c, off, sl)
                bg = [np.ones_like(a), (xx - xx.mean()) / Rb, (yy - yy.mean()) / Rb] + \
                    [lift[o] for o in COLOURS if o != c]
                best = None
                for f in shapes:
                    h = np.interp(d, np.arange(n) * 0.25, f)
                    g = np.interp(d, np.arange(n) * 0.25, np.gradient(f, 0.25)) / np.maximum(d, 1e-3)
                    M = np.stack([m[use] for m in bg + [-lift[c] * h, lift[c] * g * ux, lift[c] * g * uy]], 1)
                    k = np.sqrt((M ** 2).mean(0)) + 1e-9
                    p = np.linalg.lstsq(M / k, a[use], rcond=None)[0] / k
                    e = float(((M @ p - a[use]) ** 2).sum())
                    if best is None or e < best[0]:
                        best = (e, p, f)
                _e, p, f = best
                depth = float(np.clip(p[-3], 0., 1.))
                step = np.array(p[-2:]) / max(depth, 0.02)
                off = np.clip(off + np.clip(step, -0.5, 0.5), -lim, lim)
                done[c] = (depth, off, f)
            s['H'] = done
            for c in COLOURS:
                clear = self.ch[c][sl] / self._shadow(s, c, sl)
                lift[c] = clear.astype(np.float32)

    def _shadow(self, s, c, sl, at_ref=False):
        """Fraction of the light that the shadow leaves."""
        depth, off, f = s['H'][c]
        if at_ref:                                          # the same place in all colours
            off = np.mean([s['H'][k][1] for k in COLOURS], axis=0)
        d = self._dist(s, None if at_ref else c, off, sl)[0]
        return np.maximum(1. - depth * np.interp(d, np.arange(len(f)) * 0.25, f), 0.1).astype(np.float32)

    def clean(self):
        """The three colours without the spots: what a spot covers is filled in from the other
        colours, fitted to the brightness around it."""
        H, W = self.ch['G'].shape
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        every = (slice(0, H), slice(0, W))
        if self.fits:
            self.ch = {c: (self.ch[c] - sum(a[c] * self._disc(s, c, o, sg, every)
                                            for s, a, o, sg in self.fits)).astype(np.float32) for c in COLOURS}
        self.dark = [s for s in self.spots if not s['moon'] and all(s['d'][c] for c in COLOURS)]
        for s in self.dark:
            self._fit_shadow(s)
            s['R'] = s['r'] + max(SHADOW_REST * self.geom.re, 2.5)      # only the rest that the disk leaves
        for s in self.dark:
            self.ch = {c: self.ch[c] / self._shadow(s, c, every) for c in COLOURS}
        hole, blank = {}, {}
        for c in COLOURS:
            hole[c], blank[c] = np.zeros((H, W), bool), np.zeros((H, W), bool)
            for s in self.spots:
                h = np.hypot(xx - s['q'][c][0], yy - s['q'][c][1]) < s['R']
                hole[c] |= h
                if s not in self.dark:
                    blank[c] |= h
        # under a shadow the fitted disk leaves the clouds almost right: better than a smooth surface
        smooth = {c: _membrane(self.ch[c], blank[c]) for c in COLOURS}
        self.C = {}
        for c in COLOURS:
            out = self.ch[c].copy()
            n, lab = cv2.connectedComponents(hole[c].astype(np.uint8))
            for k in range(1, n):
                h = lab == k
                ys, xs = np.nonzero(h)
                m = int(1.2 * self.spots[0]['R']) + 4
                sl = (slice(max(ys.min() - m, 0), ys.max() + m + 1), slice(max(xs.min() - m, 0), xs.max() + m + 1))
                a, hc = self.ch[c][sl], hole[c][sl]
                num, den = 0., 1e-9
                for o in COLOURS:
                    if o == c:
                        continue
                    b = smooth[o][sl]
                    ring = ~hc & ~hole[o][sl]
                    if ring.sum() < 30:
                        continue
                    M = np.stack([b[ring], np.ones(int(ring.sum()))], 1)
                    (f, g), *_r = np.linalg.lstsq(M, a[ring], rcond=None)
                    w = 0.02 + 0.98 * cv2.GaussianBlur((~hole[o][sl]).astype(np.float32), (0, 0), 1.5)
                    num, den = num + w * (f * b + g), den + w
                pred = (num / den).astype(np.float32) if not np.isscalar(num) else np.zeros_like(a)
                fill = pred + _membrane(a - pred, hc)
                part = out[sl]
                part[h[sl]] = fill[h[sl]]
            self.C[c] = out
        return self.C

    def compose(self):
        """Clouds plus every spot at its place at the common time."""
        out = {}
        H, W = self.ch['G'].shape
        for c in COLOURS:
            res = self.C[c].copy()
            for s in sorted(self.spots, key=lambda s: s['moon']):       # shadows first, moons above
                R = s['R']
                x0, x1 = max(int(s['P0'][0] - R), 0), min(int(s['P0'][0] + R) + 2, W)
                y0, y1 = max(int(s['P0'][1] - R), 0), min(int(s['P0'][1] + R) + 2, H)
                yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
                ux, uy = xx - s['P0'][0], yy - s['P0'][1]
                r = np.hypot(ux, uy)
                # place in the stack of this colour that shows the same point of the spot
                fx, fy = (s['P'][c][0] + ux).astype(np.float32), (s['P'][c][1] + uy).astype(np.float32)
                qx, qy = fx, fy
                if s['d'][c]:
                    ox, oy = self.geom.offsets((H, W), s['d'][c])
                    for _u in range(12):
                        qx, qy = [f - cv2.remap(o, qx, qy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                                  for f, o in ((fx, ox), (fy, oy))]
                get = lambda m: cv2.remap(m, qx, qy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
                a, b = get(self.ch[c]), get(self.C[c])
                t = np.clip((R - r) / (0.4 * R), 0., 1.)
                t = t * t * (3. - 2. * t)
                # another spot close by in this colour: every pixel belongs to the nearer one
                share = lambda s2: (np.hypot(qx - s2['q'][c][0], qy - s2['q'][c][1]) / (s2['r'] + 2.) + 1e-3) ** -4.
                t = t * share(s) / sum(share(s2) for s2 in self.spots)
                z = res[y0:y1, x0:x1]
                if s['moon'] and s['d'][c]:             # the moon covers the clouds
                    al = 1. / (1. + np.exp((r - s['r']) / (0.55 * self.psf)))
                    z += t * (a - (1. - al) * b - al * z)
                elif s['moon']:                         # beside the planet: light is added
                    z += t * (a - b)
                else:                                   # a shadow takes away a fraction of the light
                    lo = 0.05 * max(float(np.median(b)), 1e-3)
                    z *= 1. + t * (a / np.maximum(b, lo) - 1.)
            for s in self.dark:
                res *= self._shadow(s, c, (slice(0, H), slice(0, W)), True)
            for s, a, o, sg in self.fits:                   # touching spots, see _fit_group
                res += (a[c] * self._disc(s, c, o, sg, (slice(0, H), slice(0, W)), True)).astype(np.float32)
            out[c] = res
        return out
