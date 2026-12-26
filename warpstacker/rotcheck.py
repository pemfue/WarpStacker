# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""
Does a recording need derotation? Used for the red warning in the log. Also: note
if moons or shadows cross Jupiter's disk, but are not tracked.

While the planet rotates by the angle w * t, the centre of its disk moves by radius * w * t pixels.
Up to a few pixels the warp field follows this movement, beyond that the detail along the belts
gets lost (measured with simulated Jupiter recordings, see CHANGELOG 0.18.22). Several videos in
one stack lose it earlier than one video, because their reference comes from one of them.
"""
import math
import os
import re

from .derotation import PLANETS, estimate, omega_deg_per_s, sub_earth_latitude
from .i18n import _

LIMIT_PX = 4.              # one video
LIMIT_PX_COMBINED = 2.5    # several videos in one stack
# names in file names (English, German, Spanish)
_NAMES = {'Jupiter': r'j[uú]p(?:iter)?', 'Saturn': r'saturno?', 'Mars': r'mars|marte'}
_OTHER = (r'venus|mercur|merkur|uran|neptun|pluto|moon|mond|luna|lunar|sun|sonne|sol|solar|'
          r'ganymed|callisto|europa|titan')


def planet_from_name(path):
    """'Jupiter' / 'Saturn' / 'Mars' from the file name, '' for another object, None if the name
    says nothing."""
    name = os.path.basename(os.path.normpath(path or '')).lower()
    for planet, pat in _NAMES.items():
        if re.search(r'(?<![^\W\d_])(?:%s)(?![^\W\d_])' % pat, name):
            return planet
    return '' if re.search(r'(?<![^\W\d_])(?:%s)' % _OTHER, name) else None


def radius(half, planet, unix_time=None):
    """Equatorial radius in pixels of the full image; half = mono image at half resolution."""
    tilt = 0. if unix_time is None else abs(sub_earth_latitude(planet, unix_time))
    return 2. * estimate(half, planet, None, tilt).re


def missing(path, span, re_px, mode, derotate, combined=False):
    """Warning text if this recording needs derotation but would be stacked without, else None.
    span: recording time in seconds, re_px: radius(...) in pixels of the result."""
    if mode == 'planet' and derotate in PLANETS:
        return None
    limit = LIMIT_PX_COMBINED if combined else LIMIT_PX
    planet = planet_from_name(path)
    if planet == '' or (planet is None and mode != 'planet'):
        return None                      # Moon, Sun, Venus, ... or a surface of unknown name
    speed = math.radians(omega_deg_per_s(planet or 'Jupiter')) * re_px      # pixels per second
    if not speed > 0. or speed * span <= limit:
        return None
    tmax = limit / speed / 60.
    if planet is None:
        return _('Note: derotation is off. If this is Jupiter, it rotates by about %.0f pixels in %.1f min (radius %.0f px); more than %.1f min need derotation.') \
            % (speed * span, span / 60., re_px, tmax)
    txt = _('WARNING: derotation is off! %s rotates by about %.0f pixels in %.1f min (radius %.0f px). Without derotation the result gets blurred from about %.1f min on.') \
        % (planet, speed * span, span / 60., re_px, tmax)
    if mode != 'planet':
        return txt + ' ' + _('Please set "Mode" to "Planet" and "Derotation" to "%s".') % planet
    return txt + ' ' + _('Please set "Derotation" to "%s".') % planet


def transits(path, t0, span, re_px, mode, derotate, track_moons):
    """Note if moons or shadows move in front of Jupiter's disk, derotation is on, but "Track moons"
    is off; else None. t0: start of the recording (UTC, None if unknown), span: its time in s."""
    if track_moons or mode != 'planet' or derotate != 'Jupiter' or t0 is None or not re_px \
            or planet_from_name(path) not in (None, 'Jupiter'):
        return None
    from .galilean import positions
    from .transit import MIN_MOTION, RHO_MAX
    n = max(2, int(span / 60.) + 2)
    dt = span / (n - 1)
    pos = [positions(t0 + k * dt) for k in range(n)]
    w = math.radians(omega_deg_per_s('Jupiter'))
    flat = 1. / (1. - PLANETS['Jupiter'][1])
    names = []
    for key in sorted({k for p in pos for k in p}):
        move = 0.                               # relative to the clouds, in radii
        for a, b in zip(pos[:-1], pos[1:]):
            if key in a and key in b:
                x, y = (a[key][0] + b[key][0]) / 2., (a[key][1] + b[key][1]) / 2. * flat
                q = x * x + y * y
                if q < RHO_MAX ** 2:
                    move += b[key][0] - a[key][0] - w * dt * math.sqrt(1. - q)
        if abs(move) * re_px >= MIN_MOTION:
            names.append(_(key[0]) if key[1] == 'moon' else _('shadow of %s') % _(key[0]))
    if not names:
        return None
    return _('Note: in front of Jupiter\'s disk: %s. They get blurred, because "Track moons" is off.') \
        % ', '.join(names)
