# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""Built-in readers for image series in a folder. Every module has the same interface as a
plug-in in the folder plugins/ (see plugins/README.txt): NAME, EXTENSIONS, read(path) and
optionally info(path)."""
from . import images, fits, raw

BUILTIN = [images, fits, raw]
