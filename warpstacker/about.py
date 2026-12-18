# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""Text of the "?" tab (about)."""
import os
import sys

from . import i18n
from .i18n import _

AUTHOR = 'Peter Müller'
PLACE = 'Corralejo, Las Palmas, España'
CONTACT = 'pem.fue@gmail.com'
YEAR = '2026'

# frozen program (PyInstaller): manuals and licences are unpacked to sys._MEIPASS
ROOT = getattr(sys, '_MEIPASS', None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LICENSE_DIR = os.path.join(ROOT, 'licenses')
DOCS = {'en': os.path.join(ROOT, 'doc', 'WarpStacker_Manual_en.pdf'),
        'de': os.path.join(ROOT, 'doc', 'WarpStacker_Dokumentation_de.pdf'),
        'es': os.path.join(ROOT, 'doc', 'WarpStacker_Manual_es.pdf')}

FEATURES = [
    'Stacking of planetary and lunar videos (AVI, SER) without alignment boxes',
    'Warp field: dense optical flow (DIS) per pixel, sub-pixel correction of every frame',
    'Ranking with noise-free, brightness independent sharpness, selection global or per image region',
    'Global alignment by phase correlation, even with large jumps caused by wind',
    'Derotation for Jupiter, Saturn and Mars (spheroid geometry, ephemeris, automatic direction)',
    'Combine several videos into one recording, even with a rotated camera',
    'Moon tracking, hot/cold pixel removal, atmospheric dispersion correction',
    'Two passes (reference from the warp stack), 16 bit TIFF output',
    'Parallel on all processor cores, videos > 4 GB read directly from the file',
]


def doc_pdf():
    """Manual in the current language (the other one if it is missing)."""
    own = DOCS.get(i18n.LANG, DOCS['en'])
    if os.path.exists(own):
        return own
    return next((p for p in DOCS.values() if os.path.exists(p)), own)


def html(version):
    feats = ''.join('<li>%s</li>' % _(f) for f in FEATURES)
    pdf = doc_pdf()
    if os.path.exists(pdf):
        doc = '<a href="doc">%s</a>' % _('Open the manual (PDF)')
    else:
        doc = _('Manual: %s (not found)') % os.path.relpath(pdf, ROOT)
    return ('<h2>WarpStacker %s</h2><p>%s</p><ul>%s</ul>'
            '<p>%s<br><a href="license">%s</a></p>'
            '<p>© %s %s, %s<br>%s <a href="mailto:%s">%s</a></p>'
            '<p><small>%s</small></p>'
            % (version, _('Stacker for planets and the Moon with a warp field.'), feats, doc,
               _('Licences (folder licenses)'), YEAR, AUTHOR, PLACE, _('Contact:'), CONTACT,
               CONTACT,
               _('Free software under the GNU General Public License v3 or later. Without any '
                 'warranty.<br>Uses PyQt (GPL v3), Qt (LGPL v3), OpenCV (Apache 2.0) and '
                 'NumPy (BSD).')))
