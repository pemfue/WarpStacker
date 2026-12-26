# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""
Positions of the four Galilean moons and of their shadows on Jupiter as seen from Earth.

Orbits: theory L1.2 (Duriez, Lainey, Vienne, IMCCE); the shortened series and the conversion of
the orbital elements are taken from "Astronomy Engine", Copyright (c) 2019-2023 Don Cross, MIT
License (text in licenses/MIT_astronomy_engine.txt). Earth and Jupiter: Kepler elements of
derotation.py. Everything is calculated offline.

Coordinates: units of the equatorial radius of Jupiter, origin in the centre of the disk;
X = direction in which the clouds move on the front side, Y = direction of the north pole in the
sky, Z = towards the Earth. They do not depend on camera angle or mirror images.
"""
import math

import numpy as np

from .derotation import _helio, _POLE, PLANETS

AU_KM = 149597870.7
RE_KM = 71492.
RADIUS_KM = {'Io': 1821.6, 'Europa': 1560.8, 'Ganymede': 2631.2, 'Callisto': 2410.3}
SUN_KM = 695700.

# Jupiter equator system of the theory -> equator J2000
_ROT = np.array([[9.99432765338654e-01, -3.36771074697641e-02, 0.],
                 [3.03959428906285e-02, 9.02057912352809e-01, 4.30543388542295e-01],
                 [-1.44994559663353e-02, -4.30299169409101e-01, 9.02569881273754e-01]])
_MODEL = {
    'Io': dict(
        mu=2.82489428433814e-07, al0=1.446213296021224, al1=3.5515522861824,
        a=((0.0028210960212903, 0.0, 0.0),),
        l=((-0.0001925258348666, 4.9369589722645, 0.01358483658305),
            (-9.70803596076e-05, 4.3188796477322, 0.01303413843243),
            (-8.988174165e-05, 1.9080016428617, 0.00305064867158),
            (-5.53101050262e-05, 1.4936156681569, 0.01293892891155),),
        z=((0.0041510849668155, 4.089939635545, -0.01290686414666),
            (0.0006260521444113, 1.446188898627, 3.5515522949802),
            (3.52747346169e-05, 2.1256287034578, 0.00012727416567),),
        zeta=((0.0003142172466014, 2.7964219722923, -0.002315096098),
               (9.04169207946e-05, 1.0477061879627, -0.00056920638196),)),
    'Europa': dict(
        mu=2.82483274392893e-07, al0=-0.3735263437471362, al1=1.76932271112347,
        a=((0.0044871037804314, 0.0, 0.0),
            (4.324367498e-07, 1.819645606291, 1.7822295777568),),
        l=((0.0008576433172936, 4.3188693178264, 0.01303413830805),
            (0.0004549582875086, 1.4936531751079, 0.01293892881962),
            (0.0003248939825174, 1.8196494533458, 1.7822295777568),
            (-0.0003074250079334, 4.9377037005911, 0.01358483286724),
            (0.0001982386144784, 1.907986905476, 0.00305101212869),
            (0.0001834063551804, 2.1402853388529, 0.00145009789338),
            (-0.0001434383188452, 5.622214036663, 0.89111478887838),
            (-7.71939140944e-05, 4.300272437235, 2.6733443704266),),
        z=((-0.0093589104136341, 4.0899396509039, -0.01290686414666),
            (0.0002988994545555, 5.9097265185595, 1.7693227079462),
            (0.000213903639035, 2.1256289300016, 0.00012727418407),
            (0.0001980963564781, 2.743516829265, 0.00067797343009),
            (0.0001210388158965, 5.5839943711203, 3.20566149e-05),
            (8.37042048393e-05, 1.6094538368039, -0.90402165808846),
            (8.23525166369e-05, 1.4461887708689, 3.5515522949802),),
        zeta=((0.0040404917832303, 1.0477063169425, -0.0005692064054),
               (0.0002200421034564, 3.3368857864364, -0.00012491307307),
               (0.0001662544744719, 2.4134862374711, 0.0),
               (5.90282470983e-05, 5.9719930968366, -3.056160225e-05),)),
    'Ganymede': dict(
        mu=2.82498184184723e-07, al0=0.2874089391143348, al1=0.878207923589328,
        a=((0.0071566594572575, 0.0, 0.0),
            (1.393029911e-06, 1.1586745884981, 2.6733443704266),),
        l=((0.0002310797886226, 2.1402987195942, 0.00145009784384),
            (-0.0001828635964118, 4.3188672736968, 0.01303413828263),
            (0.0001512378778204, 4.9373102372298, 0.01358483481252),
            (-0.0001163720969778, 4.300265986149, 2.6733443704266),
            (-9.55478069846e-05, 1.4936612842567, 0.01293892879857),
            (8.15246854464e-05, 5.6222137132535, 0.89111478887838),
            (-8.01219679602e-05, 1.2995922951532, 1.0034433456729),
            (-6.07017260182e-05, 0.64978769669238, 0.50172167043264),),
        z=((0.0014289811307319, 2.1256295942739, 0.00012727413029),
            (0.000771093122676, 5.5836330003496, 3.20643411e-05),
            (0.0005925911780766, 4.0899396636448, -0.01290686414666),
            (0.0002045597496146, 5.2713683670372, -0.12523544076106),
            (0.0001785118648258, 0.28743156721063, 0.8782079244252),
            (0.0001131999784893, 1.4462127277818, 3.5515522949802),
            (-6.5877816921e-05, 2.2702423990985, -1.7951364394537),
            (4.97058888328e-05, 5.9096792204858, 1.7693227129285),),
        zeta=((0.0015932721570848, 3.3368862796665, -0.00012491307058),
               (0.0008533093128905, 2.4133881688166, 0.0),
               (0.0003513347911037, 5.9720789850127, -3.056101771e-05),
               (-0.0001441929255483, 1.0477061764435, -0.00056920632124),)),
    'Callisto': dict(
        mu=2.82492144889909e-07, al0=-0.3620341291375704, al1=0.376486233433828,
        a=((0.0125879701715314, 0.0, 0.0),
            (3.595204947e-06, 0.64965776007116, 0.50172168165034),
            (2.7580210652e-06, 1.808423578151, 3.1750660413359),),
        l=((0.0005586040123824, 2.1404207189815, 0.00145009793231),
            (-0.0003805813868176, 2.7358844897853, 2.972965062e-05),
            (0.0002205152863262, 0.649796525964, 0.5017216724358),
            (0.0001877895151158, 1.8084787604005, 3.1750660413359),
            (7.66916975242e-05, 6.2720114319755, 1.3928364636651),
            (7.47056855106e-05, 1.2995916202344, 1.0034433456729),),
        z=((0.0073755808467977, 5.5836071576084, 3.206509914e-05),
            (0.0002065924169942, 5.9209831565786, 0.37648624194703),
            (0.0001589869764021, 0.28744006242623, 0.8782079244252),
            (-0.0001561131605348, 2.1257397865089, 0.00012727441285),
            (0.0001486043380971, 1.4462134301023, 3.5515522949802),
            (6.35073108731e-05, 5.9096803285954, 1.7693227129285),
            (5.99351698525e-05, 4.1125517584798, -2.7985797954589),
            (5.40660842731e-05, 5.5390350845569, 0.00286834082283),
            (-4.89596900866e-05, 4.6218149483338, -0.62695712529519),),
        zeta=((0.0038422977898495, 2.4133922085557, 0.0),
               (0.0022453891791894, 5.9721736773277, -3.056125525e-05),
               (-0.0002604479450559, 3.3368746306409, -0.00012491309972),
               (3.3211214323e-05, 5.5604137742337, 0.00290037688507),)),
}


def _series(s, t, f):
    return sum(a * f(p + t * w) for a, p, w in s)


def moon_vector(name, jd_tt):
    """Position (AU, equator J2000) relative to the centre of Jupiter."""
    m = _MODEL[name]
    t = jd_tt - 2433282.5                       # days since 1950 Jan 1.0
    A = _series(m['a'], t, math.cos)
    L = (m['al0'] + t * m['al1'] + _series(m['l'], t, math.sin)) % (2 * math.pi)
    K, H = _series(m['z'], t, math.cos), _series(m['z'], t, math.sin)
    Q, P = _series(m['zeta'], t, math.cos), _series(m['zeta'], t, math.sin)
    E = L + K * math.sin(L) - H * math.cos(L)
    for _u in range(20):                        # Kepler equation
        d = (L - E + K * math.sin(E) - H * math.cos(E)) / (1. - K * math.cos(E) - H * math.sin(E))
        E += d
        if abs(d) < 1e-12:
            break
    c, s = math.cos(E), math.sin(E)
    dle = H * c - K * s
    psi = 1. / (1. + math.sqrt(1. - K * K - H * H))
    x = A * (c - K - psi * H * dle)
    y = A * (s - H + psi * K * dle)
    f2 = 2. * math.sqrt(1. - Q * Q - P * P)
    v = np.array([x * (1. - 2. * P * P) + y * 2. * P * Q, x * 2. * P * Q + y * (1. - 2. * Q * Q),
                  (Q * y - x * P) * f2])
    return _ROT.T @ v


def _equ(v):
    e = math.radians(23.43928)
    return np.array([v[0], v[1] * math.cos(e) - v[2] * math.sin(e),
                     v[1] * math.sin(e) + v[2] * math.cos(e)])


def sun_angle(unix_time):
    """Phase angle in the plane of Jupiter's equator (radians, up to 0.2). Positive: the sunlight
    goes towards +X, the evening side (dark edge) lies at +X."""
    T = (unix_time / 86400. + 2440587.5 + 69.2 / 86400. - 2451545.0) / 36525.
    jup = _equ(_helio('Jupiter', T - 0.03 / 36525.))        # light time: about 40 min
    g = jup - _equ(_helio('Earth', T))
    z = -g / np.linalg.norm(g)
    ra0, dra, de0, dde = _POLE['Jupiter']
    ra, de = math.radians(ra0 + dra * T), math.radians(de0 + dde * T)
    pole = np.array([math.cos(de) * math.cos(ra), math.cos(de) * math.sin(ra), math.sin(de)])
    ex = np.cross(pole, z)
    return math.atan2(float(jup @ ex) / np.linalg.norm(ex), -float(jup @ z))


def positions(unix_time, beside=False):
    """{(moon, 'moon' | 'shadow'): (X, Y, Z, r)} at unix_time (UTC). Moons: only those in front
    of the planet's centre plane (Z > 0), also beside the disk; shadows: only where they fall on
    the side of Jupiter that is visible from Earth. r = radius (shadow: middle of the penumbra).
    beside=True: also moons behind that plane, as long as they stand beside the disk."""
    jd = unix_time / 86400. + 2440587.5 + 69.2 / 86400.
    T = (jd - 2451545.0) / 36525.
    earth = _equ(_helio('Earth', T))
    tau = 0.
    for _u in range(2):                         # light time
        jup = _equ(_helio('Jupiter', T - tau / 36525.))
        g = jup - earth
        tau = float(np.linalg.norm(g)) * 499.00478 / 86400.
    z = -g / np.linalg.norm(g)
    ra0, dra, de0, dde = _POLE['Jupiter']
    ra, de = math.radians(ra0 + dra * T), math.radians(de0 + dde * T)
    pole = np.array([math.cos(de) * math.cos(ra), math.cos(de) * math.sin(ra), math.sin(de)])
    ex = np.cross(pole, z)
    ex /= np.linalg.norm(ex)
    ey = np.cross(z, ex)
    k = AU_KM / RE_KM
    q = 1. - PLANETS['Jupiter'][1]
    out = {}
    for name, rk in RADIUS_KM.items():
        m = moon_vector(name, jd - tau) * k
        X, Y, Z = float(m @ ex), float(m @ ey), float(m @ z)
        if Z > 0 or (beside and math.hypot(X, Y / q) > 1.):
            out[(name, 'moon')] = (X, Y, Z, rk / RE_KM)
        # shadow: from the Sun through the moon onto the flattened planet (stretched to a sphere)
        d = m + jup * k
        dist = float(np.linalg.norm(d))
        d /= dist
        st = lambda u: u + (u @ pole) * (1. / q - 1.) * pole
        a, b = st(m), st(d)
        A, B, C = float(b @ b), float(a @ b), float(a @ a) - 1.
        disc = B * B - A * C
        if disc <= 0 or B >= 0:                 # misses the planet / behind it
            continue
        s = m + (-B - math.sqrt(disc)) / A * d
        # visible from Earth: surface normal towards us
        nrm = s + (s @ pole) * (1. / (q * q) - 1.) * pole
        if float(nrm @ z) <= 0:
            continue
        out[(name, 'shadow')] = (float(s @ ex), float(s @ ey), float(s @ z), rk / RE_KM)
    return out
