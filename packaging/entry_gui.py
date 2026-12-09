# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""Entry point of the packaged programs (PyInstaller). Console mode with --cli as first argument,
or always when the program is called warpstacker-cli(.exe); otherwise the GUI."""
import multiprocessing
import os
import sys

if __name__ == '__main__':
    multiprocessing.freeze_support()
    args = sys.argv[1:]
    names = [os.path.basename(x).lower() for x in (sys.executable, sys.argv[0])]
    if args[:1] == ['--cli'] or any(n.startswith('warpstacker-cli') for n in names):
        if args[:1] == ['--cli']:
            args = args[1:]
        for s in (sys.stdout, sys.stderr):
            try:
                s.reconfigure(errors='replace')
            except Exception:
                pass
        from warpstacker.cli import main
        main(args)
    else:
        from warpstacker.gui import main
        main()
