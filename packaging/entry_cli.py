# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""Entry point of the packaged console program (Windows: warpstacker-cli.exe)."""
import multiprocessing
import sys

if __name__ == '__main__':
    multiprocessing.freeze_support()
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(errors='replace')
        except Exception:
            pass
    args = sys.argv[1:]
    if args[:1] == ['--cli']:
        args = args[1:]
    from warpstacker.cli import main
    main(args)
