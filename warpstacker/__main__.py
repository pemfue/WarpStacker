# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
import sys
if len(sys.argv) > 1 and sys.argv[1] == '--cli':
    from .cli import main
    main(sys.argv[2:])
else:
    from .gui import main
    main()
