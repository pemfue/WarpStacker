# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""Start time of a recording (used by the GUI overlay and the engine log)."""
import os
import time

from .i18n import _


def ser_header_time(path):
    """UTC start time from the SER header (DateTime_UTC, 100 ns ticks since 0001-01-01) or None."""
    import struct
    try:
        with open(path, 'rb') as f:
            h = f.read(178)
    except OSError:
        return None
    if len(h) < 178 or not h.startswith(b'LUCAM-RECORDER'):
        return None
    ticks = struct.unpack('<q', h[170:178])[0]
    t = ticks * 1e-7 - 62135596800.
    return t if 946684800. < t < 4102444800. else None      # 2000 ... 2100: plausible


def recording_start(path):
    """(unix time, source text, reliable) of the start of a recording: sidecar, file name /
    image EXIF, SER header; else the file date (reliable = False: may be the time of copying)."""
    from .video import read_sidecar, start_time_from_name
    try:
        sc = read_sidecar(path) if path else None
    except Exception:
        sc = None
    if sc and 'start' in sc:
        return sc['start'], _('time from %s') % sc['file'], True
    t = start_time_from_name(path) if path else None
    if t is not None:
        return t, _('time from file name'), True
    t = ser_header_time(path) if path and path.lower().endswith('.ser') else None
    if t is not None:
        return t, _('time from SER header'), True
    try:
        return os.path.getmtime(path), _('file date'), False
    except OSError:
        return time.time(), _('now'), False
