# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""Entry point of the packaged program (PyInstaller): GUI, or console with --cli as first argument."""
import multiprocessing
import sys

if __name__ == '__main__':
    multiprocessing.freeze_support()
    if len(sys.argv) > 1 and sys.argv[1] == '--cli':
        for s in (sys.stdout, sys.stderr):
            try:
                s.reconfigure(errors='replace')
            except Exception:
                pass
        from warpstacker.cli import main
        main(sys.argv[2:])
    else:
        from warpstacker.gui import main
        main()
