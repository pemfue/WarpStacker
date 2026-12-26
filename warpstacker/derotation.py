# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""
Derotation of a planet (orthographic projection, axis tilted towards the observer by the
sub-Earth latitude, taken from a small built-in ephemeris).

Geometry (centre, polar / equatorial radius, direction of the polar axis) is estimated from the
reference image: polar axis = dominant gradient direction across the belts (structure tensor),
polar radius = extent of the disk along the axis, equatorial radius = polar radius / (1 - f).
A feature at longitude L at the reference time is at L + delta in a frame taken delta / omega
later; the offset field tells where to sample the frame.
"""
import copy
import math

import cv2
import numpy as np

# rotation period (hours) and flattening
PLANETS = {
    'Jupiter': (9 + 55 / 60 + 40.6 / 3600, 0.0649),   # System II
    'Saturn': (10 + 33 / 60 + 38 / 3600, 0.0980),
    'Mars': (24 + 37 / 60 + 22.7 / 3600, 0.0059),
}


def omega_deg_per_s(planet):
    return 360. / (PLANETS[planet][0] * 3600.)


# approximate Keplerian elements (Standish, J2000 ecliptic, valid 1800-2050):
# a [AU], e, I, L, long. perihelion, long. node [deg] and their rates per century
_ELEM = {
    'Earth': ((1.00000261, 0.01671123, -0.00001531, 100.46457166, 102.93768193, 0.0),
              (0.00000562, -0.00004392, -0.01294668, 35999.37244981, 0.32327364, 0.0)),
    'Mars': ((1.52371034, 0.09339410, 1.84969142, -4.55343205, -23.94362959, 49.55953891),
             (0.00001847, 0.00007882, -0.00813131, 19140.30268499, 0.44441088, -0.29257343)),
    'Jupiter': ((5.20288700, 0.04838624, 1.30439695, 34.39644051, 14.72847983, 100.47390909),
                (-0.00011607, -0.00013253, -0.00183714, 3034.74612775, 0.21252668, 0.20469106)),
    'Saturn': ((9.53667594, 0.05386179, 2.48599187, 49.95424423, 92.59887831, 113.66242448),
               (-0.00125060, -0.00050991, 0.00193609, 1222.49362201, -0.41897216, -0.28867794)),
}
# north pole (IAU, J2000 equatorial): RA, Dec [deg] and rates per century
_POLE = {
    'Jupiter': (268.056595, -0.006499, 64.495303, 0.002413),
    'Saturn': (40.589, -0.036, 83.537, -0.004),
    'Mars': (317.68143, -0.1061, 52.88650, -0.0609),
}


def _helio(name, T):
    e0, r = _ELEM[name]
    a, e, I, L, wp, Om = [x + dx * T for x, dx in zip(e0, r)]
    M = math.radians((L - wp + 180.) % 360. - 180.)
    w = math.radians(wp - Om)
    I, Om = math.radians(I), math.radians(Om)
    E = M
    for _u in range(30):
        E = E - (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
    xp, yp = a * (math.cos(E) - e), a * math.sqrt(1 - e * e) * math.sin(E)
    cw, sw, cO, sO, cI, sI = math.cos(w), math.sin(w), math.cos(Om), math.sin(Om), \
        math.cos(I), math.sin(I)
    x = (cw * cO - sw * sO * cI) * xp + (-sw * cO - cw * sO * cI) * yp
    y = (cw * sO + sw * cO * cI) * xp + (-sw * sO + cw * cO * cI) * yp
    z = (sw * sI) * xp + (cw * sI) * yp
    return np.array([x, y, z])


def sub_earth_latitude(planet, unix_time):
    """Planetocentric latitude of the Earth seen from the planet (deg); > 0: north pole tilted
    towards us. Accuracy about 0.1 deg (no light time, no nutation)."""
    T = (unix_time / 86400. + 2440587.5 - 2451545.0) / 36525.
    g = _helio(planet, T) - _helio('Earth', T)            # ecliptic J2000, Earth -> planet
    eps = math.radians(23.43928)
    g = np.array([g[0], g[1] * math.cos(eps) - g[2] * math.sin(eps),
                  g[1] * math.sin(eps) + g[2] * math.cos(eps)])
    u = g / np.linalg.norm(g)
    ra0, dra, de0, dde = _POLE[planet]
    ra, de = math.radians(ra0 + dra * T), math.radians(de0 + dde * T)
    pole = np.array([math.cos(de) * math.cos(ra), math.cos(de) * math.sin(ra), math.sin(de)])
    return math.degrees(math.asin(float(-np.dot(pole, u))))


# prime meridians (IAU WGCCRE 2015): W0 [deg], rate [deg/day], d = days from J2000 (TDB)
_MERIDIAN = {
    'Jupiter': (('I', 67.1, 877.900), ('II', 43.3, 870.270), ('III', 284.95, 870.5360000)),
    'Saturn': (('III', 38.90, 810.7939024),),
    'Mars': (('', 176.630, 350.89198226),),
}


def central_meridian(planet, unix_time):
    """Longitude (west, planetographic; for Jupiter System I, II and III) of the central
    meridian seen from Earth at unix_time (UTC): list of (system, degrees). Light time included,
    accuracy about 0.1-0.2 deg."""
    jd = unix_time / 86400. + 2440587.5 + 69.2 / 86400.          # TT ~ UTC + 69 s
    T = (jd - 2451545.0) / 36525.
    g = _helio(planet, T) - _helio('Earth', T)
    tau = float(np.linalg.norm(g)) * 499.00478 / 86400.        # light time [days]
    T2 = T - tau / 36525.
    g = _helio(planet, T2) - _helio('Earth', T)                # planet when the light left it
    eps = math.radians(23.43928)
    g = np.array([g[0], g[1] * math.cos(eps) - g[2] * math.sin(eps),
                  g[1] * math.sin(eps) + g[2] * math.cos(eps)])
    s = -g / np.linalg.norm(g)                                  # planet -> Earth
    ra0, dra, de0, dde = _POLE[planet]
    ra, de = math.radians(ra0 + dra * T2), math.radians(de0 + dde * T2)
    pole = np.array([math.cos(de) * math.cos(ra), math.cos(de) * math.sin(ra), math.sin(de)])
    q = np.cross([0., 0., 1.], pole)                            # node of the planet equator
    q /= np.linalg.norm(q)
    lam = math.degrees(math.atan2(float(np.dot(np.cross(pole, q), s)), float(np.dot(q, s))))
    d = jd - tau - 2451545.0
    return [(name, (w0 + rate * d - lam) % 360.) for name, w0, rate in _MERIDIAN[planet]]


def central_meridian_text(planet, unix_time):
    """'CM I 268.1°, II 72.7°, III 80.2°' style text (system names only for Jupiter / Saturn)."""
    parts = ['%s%.1f°' % (n + ' ' if n else '', v) for n, v in central_meridian(planet, unix_time)]
    return ', '.join(parts)


def image_sign(geom):
    """+1 if the body direction +e (equator, front side) points to the right in the image
    (with a horizontal axis: downwards), else -1. User direction = body sign * image_sign."""
    ev = geom.e
    if abs(ev[0]) >= abs(ev[1]):
        return 1. if ev[0] > 0 else -1.
    return 1. if ev[1] > 0 else -1.


# offset field parts that do not depend on the rotation angle, per geometry + image size
_PRE_CACHE = {}


class Geometry:
    """Planet in the image. axis_deg: direction of the polar axis (0 = horizontal);
    tilt_deg: tilt of the axis towards the observer, > 0 = the pole at the TOP of the image
    is tilted towards us (we see more of that hemisphere). re / rp: true radii."""

    def __init__(self, cx, cy, re, rp, axis_deg, tilt_deg=0.):
        self.cx, self.cy, self.re, self.rp = cx, cy, re, rp
        self.base = None            # rotation whose visibility weight counts as 1 (see offsets)
        self.edge = None            # measured outline (cx, cy, re, ra) if it is not the true one
        self.axis_deg = axis_deg
        self.tilt_deg = tilt_deg
        a = math.radians(axis_deg)
        self.a = np.array([math.cos(a), math.sin(a)])       # (x, y) unit vector along the axis
        self.e = np.array([-math.sin(a), math.cos(a)])      # along the equator
        # internal tilt: > 0 = end +a tilted towards the observer
        up = self.a[1] < -1e-9 or (abs(self.a[1]) <= 1e-9 and self.a[0] > 0)
        self.b = math.radians(tilt_deg) * (1. if up else -1.)
        cb, sb = math.cos(self.b), math.sin(self.b)
        # apparent polar radius (limb = ellipse with semi axes re, ra)
        self.ra = math.sqrt((rp * cb) ** 2 + (re * sb) ** 2)

    def scaled(self, s):
        """Same geometry for an image with coordinates divided by s."""
        g = Geometry(self.cx / s, self.cy / s, self.re / s, self.rp / s, self.axis_deg,
                     self.tilt_deg)
        g.base = self.base
        if self.edge is not None:
            g.edge = tuple(v / s for v in self.edge)
        return g

    def visible(self):
        """Geometry of the measured outline (for the shading, which ends at the visible limb)."""
        if self.edge is None:
            return self
        cx, cy, re, ra = self.edge
        return Geometry(cx, cy, re, self.rp * re / self.re, self.axis_deg, self.tilt_deg)

    def project(self, x, y, z):
        """Body coordinates (unit sphere, y = towards +a pole, z = towards observer at
        tilt 0) -> image (px, py, visible z')."""
        cb, sb = math.cos(self.b), math.sin(self.b)
        u = self.re * x
        v = self.rp * y * cb - self.re * z * sb
        zz = self.rp * y * sb + self.re * z * cb
        return (self.cx + u * self.e[0] + v * self.a[0],
                self.cy + u * self.e[1] + v * self.a[1], zz)

    # visibility weight: 0 where the surface point is behind the limb (or almost) in the frame,
    # rising to 1 between these cosines of the emission angle (soft, no hard edge)
    MU0, MU1 = 0.05, 0.30
    TAPER = 0.45                # derotation fades out for cos(emission) < TAPER (limb)
    FORESHORT = 0.6             # weight 0 below mu/mu_ref = 0.4, full above 0.7
    RES_SIGMA = 0.012           # tolerated uncorrected rotation in the limb zone (fraction of re)

    def _pre(self, shape):
        """Everything of the offset field that does not depend on the rotation angle: the
        visible surface point (x, y, z) of every pixel, limb taper, weight ramp. Computed once
        per geometry and image size and kept (0.18.1: before, it was recomputed for every frame;
        the rotation itself is x2 = x cos d + z sin d, z2 = z cos d - x sin d)."""
        h, w = shape
        key = (self.cx, self.cy, self.re, self.rp, self.axis_deg, self.tilt_deg, h, w, self.edge)
        pre = _PRE_CACHE.get(key)
        if pre is not None:
            return pre
        ramp = max(0.03 * self.re, 1.)          # weight ramp outside the limb (px)
        r = max(self.re, self.rp) + ramp + 2
        x0, x1 = max(int(self.cx - r), 0), min(int(self.cx + r) + 1, w)
        y0, y1 = max(int(self.cy - r), 0), min(int(self.cy + r) + 1, h)
        if x1 <= x0 or y1 <= y0:
            pre = {'box': None}
        else:
            yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
            dx, dy = xx - self.cx, yy - self.cy
            u = (dx * self.e[0] + dy * self.e[1])
            v = (dx * self.a[0] + dy * self.a[1])
            cb, sb = math.cos(self.b), math.sin(self.b)
            x = u / self.re
            s2 = x * x + (v / self.ra) ** 2
            inside = s2 < 1.
            # outside: projected onto the limb (only used for the weight ramp)
            sn = np.sqrt(np.maximum(s2, 1.))
            x = x / sn
            v = v / sn
            c = np.sqrt(np.clip(1. - x * x, 1e-9, 1.))
            # visible intersection: (y, z) = c (sin psi, cos psi), v = c * A * sin(psi - beta)
            A = self.ra
            beta = math.atan2(self.re * sb, self.rp * cb)
            psi = beta + np.arcsin(np.clip(v / (c * A), -1., 1.))
            y = c * np.sin(psi)
            z = c * np.cos(psi)
            # fade the derotation out towards the limb (mu_ref -> 0): the limb itself does not
            # move and is blurred by the seeing in every frame. Fully derotated, the outermost
            # strip gets unblurred samples from further inside -> artificially hard limb ->
            # rings when sharpened
            mur = (self.rp * y * sb + self.re * z * cb) / self.re
            tp = 1.
            if self.TAPER > 0:
                m = mur
                if self.edge is not None:           # the visible limb must not move
                    ex, ey, er, ea = self.edge
                    p, q = xx - ex, yy - ey
                    m = np.sqrt(np.maximum(1. - ((p * self.e[0] + q * self.e[1]) / er) ** 2
                                           - ((p * self.a[0] + q * self.a[1]) / ea) ** 2, 0.))
                tp = np.clip(m / self.TAPER, 0., 1.)
                tp = tp * tp * (3. - 2. * tp)
            pre = dict(box=(y0, y1, x0, x1), u=u, v=v, x=x, y=y, z=z, inside=inside, tp=tp,
                       rxz=np.sqrt(x * x + z * z), zmin=-self.rp * y * sb / (self.re * cb),
                       vy=self.rp * y * cb, ysb=self.rp * y * sb, cb=cb, sb=sb,
                       mur0=np.maximum(mur, 1e-3),
                       t=np.clip((sn - 1.) * self.re / ramp, 0., 1.))
        if len(_PRE_CACHE) >= 8:
            _PRE_CACHE.clear()
        _PRE_CACHE[key] = pre
        return pre

    def inner_weight(self, shape, mu0, mu1):
        """Weight map: 1 in the inner part of the disk, 0 from the zone near the limb outwards
        (smooth between the cosines mu1 and mu0 of the emission angle)."""
        w = np.zeros(shape, np.float32)
        P = self._pre(shape)
        if P['box'] is not None:
            y0, y1, x0, x1 = P['box']
            t = np.clip((P['mur0'] - mu0) / (mu1 - mu0), 0., 1.)
            w[y0:y1, x0:x1] = np.where(P['inside'], t * t * (3. - 2. * t), 0.)
        return w

    def offsets(self, shape, delta, weights=False):
        """Offset field and weights, see _offsets. With `base` (reference time outside the
        recording) the weights are relative to those of the rotation `base`."""
        if not weights or self.base is None:
            return self._offsets(shape, delta, weights)
        P = self._pre(shape)
        wb = P.get('wbase')
        if wb is None or wb[0] != self.base:
            wb = P['wbase'] = (self.base, self._offsets(shape, self.base, True)[2])
        ox, oy, wt = self._offsets(shape, delta, True)
        return ox, oy, np.minimum((wt + 1e-3) / (wb[1] + 1e-3), 1.)

    def _offsets(self, shape, delta, weights=False):
        """Offset field (ox, oy) for a rotation by delta (radians): ref(x) ~ frame(x + o(x)).
        weights=True: also a weight map (1 outside the planet), 0 where the point seen at the
        reference time is hidden or seen at a grazing angle in the frame."""
        h, w = shape
        ox = np.zeros((h, w), np.float32)
        oy = np.zeros((h, w), np.float32)
        wt = np.ones((h, w), np.float32) if weights else None
        if delta == 0:
            return (ox, oy, wt) if weights else (ox, oy)
        P = self._pre(shape)
        if P['box'] is None:
            return (ox, oy, wt) if weights else (ox, oy)
        y0, y1, x0, x1 = P['box']
        x, z, rxz, inside, tp = P['x'], P['z'], P['rxz'], P['inside'], P['tp']
        cb, sb = P['cb'], P['sb']
        cd, sd = math.cos(delta), math.sin(delta)
        # rotation about the polar axis by delta (same as rxz * sin / cos(atan2(x, z) + delta))
        x2 = x * cd + z * sd
        z2u = z * cd - x * sd
        # stay on the visible side (z' >= 0): z2 >= -rp y sb / (re cb)
        zmin = P['zmin']
        hidden = z2u < zmin
        z2 = np.where(hidden, np.clip(zmin, -rxz, rxz), z2u)
        x2 = np.where(hidden, np.sign(x2) * np.sqrt(np.clip(rxz * rxz - z2 * z2, 0, None)), x2)
        u2 = self.re * x2
        v2 = P['vy'] - self.re * z2 * sb
        dU = u2 - P['u']
        dV = v2 - P['v']
        du = np.where(inside, dU * tp, 0.).astype(np.float32)
        dv = np.where(inside, dV * tp, 0.).astype(np.float32)
        ox[y0:y1, x0:x1] = du * self.e[0] + dv * self.a[0]
        oy[y0:y1, x0:x1] = du * self.e[1] + dv * self.a[1]
        if not weights:
            return ox, oy
        # cosine of the emission angle in the frame (z' of the rotated point, unclamped)
        mu = (P['ysb'] + self.re * z2u * cb) / self.re
        wv = np.clip((mu - self.MU0) / (self.MU1 - self.MU0), 0., 1.)
        if self.FORESHORT > 0:
            # resolution: a frame that sees the point more obliquely than the reference time
            # (long recordings, > 10 deg) only adds a stretched, blurred copy -> less weight
            fr = np.clip((mu / P['mur0'] - (1. - self.FORESHORT)) / (0.5 * self.FORESHORT), 0., 1.)
            wv = wv * fr
        # outside the limb the weight rises from its limb value to 1 within `ramp` px: a jump
        # (inside few frames, outside all) left a seam = thin double ring at the limb
        t = P['t']
        # not derotated near the limb: there a frame is valid as long as the rotation it is not
        # corrected for (the faded-out part of the offset) stays small. Long recordings (many
        # videos, > 10 deg) left a ghost limb / smear there when every frame counted fully
        res = (1. - tp) * np.sqrt(dU ** 2 + dV ** 2)
        wres = np.exp(-0.5 * (res / (self.RES_SIGMA * self.re)) ** 2)
        # the residual also applies to the partly derotated part: with tp between 0 and 1 the
        # sample comes from a position between the right one and the non-derotated one, a
        # different one for every video -> limb gradient copied at several radii = onion rings
        wv = (tp * wv + (1. - tp)) * wres
        wt[y0:y1, x0:x1] = np.where(inside, wv, wv + t * (1. - wv)).astype(np.float32)
        return ox, oy, wt


def band_axis(m, a_init, span=4., step=0.1):
    """Refine the polar axis direction (deg): turn the image so that the axis would be vertical
    and take the angle at which the belt profile (row means over the central disk) is
    sharpest. Insensitive to features that moved along the belts (rotation of the planet)."""
    b = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 2.)
    b = b - float(np.median(b))
    ys, xs = np.nonzero(b > 0.3 * float(b.max()))
    cx, cy = float(xs.mean()), float(ys.mean())
    R = (xs.max() - xs.min()) / 2.
    hpm = m.astype(np.float32) - cv2.GaussianBlur(m.astype(np.float32), (0, 0), 8.)
    h, w = m.shape
    x0, x1 = int(cx - 0.5 * R), int(cx + 0.5 * R)
    y0, y1 = max(int(cy - 0.8 * R), 0), min(int(cy + 0.8 * R), h)
    angs = np.arange(a_init - span, a_init + span + 1e-9, step)
    sc = []
    for ang in angs:
        M = cv2.getRotationMatrix2D((cx, cy), -(90. - ang), 1.0)
        r = cv2.warpAffine(hpm, M, (w, h), flags=cv2.INTER_LINEAR)
        sc.append(float(np.var(r[y0:y1, x0:x1].mean(1))))
    sc = np.array(sc)
    k = int(np.argmax(sc))
    if 0 < k < len(sc) - 1:
        den = sc[k - 1] - 2 * sc[k] + sc[k + 1]
        if den < 0:
            return float(angs[k] + step * (sc[k - 1] - sc[k + 1]) / (2 * den))
    return float(angs[k])


def estimate(ref, planet, axis_deg=None, tilt_deg=0.):
    """ref: mono image (any scale). Returns Geometry in the coordinates of ref."""
    f = PLANETS[planet][1]
    b = cv2.GaussianBlur(ref.astype(np.float32), (0, 0), 1.5)
    b = b - float(np.median(b))
    mask = (b > 0.12 * float(b.max())).astype(np.uint8)
    n, lab, st, cen = cv2.connectedComponentsWithStats(mask)
    k = 1 + int(np.argmax(st[1:, 4]))
    mask = lab == k
    ys, xs = np.nonzero(mask)
    cx, cy = float(xs.mean()), float(ys.mean())
    if axis_deg is None:
        inner = cv2.erode(mask.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        gx = cv2.Sobel(b, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(b, cv2.CV_32F, 0, 1, ksize=3)
        # remove the limb: only the inner part, weighted
        jxx = float((gx * gx)[inner].sum())
        jyy = float((gy * gy)[inner].sum())
        jxy = float((gx * gy)[inner].sum())
        theta = 0.5 * math.degrees(math.atan2(2 * jxy, jxx - jyy))   # dominant gradient dir
        axis_deg = theta
    g = Geometry(cx, cy, 1., 1., axis_deg)
    proj_a = (xs - cx) * g.a[0] + (ys - cy) * g.a[1]
    rp = float(np.percentile(proj_a, 99.5) - np.percentile(proj_a, 0.5)) / 2.
    # Saturn's rings lie along the equator, so the polar extent is the robust measure.
    # Apparent polar radius with tilt B: ra^2 = re^2 ((1-f)^2 cos^2 B + sin^2 B)
    B = math.radians(tilt_deg)
    re = rp / math.sqrt(((1. - f) * math.cos(B)) ** 2 + math.sin(B) ** 2)
    try:
        cx, cy, re = _limb_fit(b, cx, cy, re, Geometry(cx, cy, re, re * (1. - f), axis_deg,
                                                        tilt_deg))
    except Exception:
        pass
    return Geometry(cx, cy, re, re * (1. - f), axis_deg, tilt_deg)


def true_disk(geom, sign, sun):
    """Jupiter's true outline from the measured one (see transit.Disk). The measured one stays in
    `edge`: the light and the visible limb, which do not rotate, belong to it."""
    from .transit import Disk
    t, g = Disk(geom, sign, sun), copy.copy(geom)
    g.edge = (geom.cx, geom.cy, geom.re, geom.ra)
    g.cx, g.cy, g.re, g.rp, g.ra = t.cx, t.cy, t.re, geom.rp * t.re / geom.re, t.ra
    return g


def shade_table(ref, geom):
    """Shading of the disk (limb darkening, phase, blurred limb) as a function of longitude and
    latitude, clouds and belts removed: brightness along every latitude relative to its middle,
    smoothed strongly across the latitudes. ref: mono image, geom: Geometry in its coordinates.
    The light stands still while the clouds rotate through it (0.18.20)."""
    lon = np.radians(np.arange(-88., 88.1, 1.))
    lat = np.radians(np.arange(-72., 72.1, 3.))
    lo, la = np.meshgrid(lon, lat)
    px, py, _z = geom.project(np.cos(la) * np.sin(lo), np.sin(la), np.cos(la) * np.cos(lo))
    q = cv2.remap(ref.astype(np.float32), px.astype(np.float32), py.astype(np.float32),
                  cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    mid = np.median(q[:, np.abs(lon) < math.radians(45.)], axis=1, keepdims=True)
    q = q / np.maximum(mid, 1e-3 * float(q.max()) + 1e-6)
    # median across 9 latitudes (27 deg): spots, moons and shadows do not count
    k = np.pad(q, ((4, 4), (0, 0)), mode='edge')
    q = np.median(np.stack([k[j:j + len(lat)] for j in range(9)]), axis=0)
    q = q.astype(np.float32)
    fine = cv2.GaussianBlur(q, (0, 0), sigmaX=1.5, sigmaY=4., borderType=cv2.BORDER_REPLICATE)
    wide = cv2.GaussianBlur(q, (0, 0), sigmaX=9., sigmaY=4., borderType=cv2.BORDER_REPLICATE)
    # inner part: only the broad course (rests of clouds would be printed into the image);
    # towards the limb, where the light falls off steeply, the fine course
    w = np.clip((np.abs(np.degrees(lon)) - 40.) / 25., 0., 1.)
    w = (w * w * (3. - 2. * w)).astype(np.float32)
    return w * fine + (1. - w) * wide


def shade_image(table, geom, shape):
    """shade_table drawn on the disk for an image of the given shape (1 outside)."""
    out = np.ones(shape, np.float32)
    P = geom._pre(shape)
    if P['box'] is None:
        return out
    y0, y1, x0, x1 = P['box']
    lon = np.degrees(np.arctan2(P['x'], P['z']))
    lat = np.degrees(np.arcsin(np.clip(P['y'], -1., 1.)))
    nl, nb = table.shape[1], table.shape[0]
    s = cv2.remap(table, np.clip(lon + 88., 0, nl - 1).astype(np.float32),
                  np.clip((lat + 72.) / 3., 0, nb - 1).astype(np.float32), cv2.INTER_LINEAR)
    out[y0:y1, x0:x1] = np.maximum(s, 0.02)
    return out


def _limb_fit(b, cx, cy, re, g, margin=0.5):
    """Limb = steepest descent along rays (the threshold mask lies a few px outside the limb
    and its centroid is pulled towards the bright side by the phase). Least squares fit of
    centre and radius with axis and flattening fixed, outliers (moons, shadows) dropped.
    The ellipse is made slightly (margin px) smaller: a strip that is not derotated is harmless,
    sky inside the ellipse gets limb light from the rotated frames (halo / double ring)."""
    h, w = b.shape
    ra = g.ra                                   # apparent polar radius
    ang = np.radians(np.arange(0., 360., 2.))
    rs = np.arange(0.75, 1.25, 0.01)
    pts = []
    for t in ang:
        # unit ellipse direction in (e, a) coordinates -> image
        de, da = math.cos(t), math.sin(t)
        r0 = 1. / math.sqrt((de / re) ** 2 + (da / ra) ** 2)       # ellipse radius along ray
        dx = de * g.e[0] + da * g.a[0]
        dy = de * g.e[1] + da * g.a[1]
        rr = rs * r0
        px = (cx + rr * dx).astype(np.float32)
        py = (cy + rr * dy).astype(np.float32)
        if px.min() < 1 or py.min() < 1 or px.max() > w - 2 or py.max() > h - 2:
            continue
        prof = cv2.remap(b, px.reshape(1, -1), py.reshape(1, -1), cv2.INTER_LINEAR).ravel()
        d = -np.gradient(prof)
        k = int(np.argmax(d))
        if k < 1 or k > len(d) - 2:
            continue
        den = d[k - 1] - 2 * d[k] + d[k + 1]
        off = 0.5 * (d[k - 1] - d[k + 1]) / den if den < 0 else 0.
        r = (rs[k] + off * 0.01) * r0
        pts.append((cx + r * dx, cy + r * dy))
    pts = np.array(pts, np.float64)
    if len(pts) < 60:
        raise ValueError('limb')
    keep = np.ones(len(pts), bool)
    q = ra / re
    for _u in range(4):
        # model: ((u)^2 + (v/q)^2) = re^2 with u, v relative to (cx, cy); linearised in cx, cy, re
        u = (pts[:, 0] - cx) * g.e[0] + (pts[:, 1] - cy) * g.e[1]
        v = ((pts[:, 0] - cx) * g.a[0] + (pts[:, 1] - cy) * g.a[1]) / q
        rho = np.hypot(u, v)
        res = rho - re
        # d rho / d cx etc.
        dux, duy = -g.e[0], -g.e[1]
        dvx, dvy = -g.a[0] / q, -g.a[1] / q
        J = np.stack([(u * dux + v * dvx) / rho, (u * duy + v * dvy) / rho, -np.ones_like(rho)], 1)
        sel = keep
        step = np.linalg.lstsq(J[sel], -res[sel], rcond=None)[0]
        cx, cy, re = cx + step[0], cy + step[1], re + step[2]
        u = (pts[:, 0] - cx) * g.e[0] + (pts[:, 1] - cy) * g.e[1]
        v = ((pts[:, 0] - cx) * g.a[0] + (pts[:, 1] - cy) * g.a[1]) / q
        res = np.hypot(u, v) - re
        sig = 1.4826 * np.median(np.abs(res[keep])) + 0.1
        keep = np.abs(res) < 2.5 * sig
    return float(cx), float(cy), float(re - margin)
