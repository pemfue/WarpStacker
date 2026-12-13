# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""Build, test and pack the ready-made programs. Called by .github/workflows/build.yml on every
platform; can also be run locally:   python packaging/ci_build.py
All build logic lives here (and in warpstacker.spec), so that the workflow file never has to change.
Result: release/WarpStacker-<version>-<platform>.zip (Windows) or .tar.gz (Linux, macOS)."""
import os
import platform
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run(*cmd, check=True):
    print('>>', ' '.join(cmd), flush=True)
    subprocess.run(cmd, check=check, cwd=ROOT)


def main():
    if sys.platform.startswith('win'):
        plat, tag = 'windows', 'windows'
    elif sys.platform == 'darwin':
        plat, tag = 'macos', 'macos-' + platform.machine()
    else:
        plat, tag = 'linux', 'linux-' + platform.machine()
    wanted = [l.strip() for l in open(os.path.join(HERE, 'platforms.txt'))
              if l.strip() and not l.startswith('#')]
    if plat not in wanted:
        print('%s is not listed in packaging/platforms.txt - nothing to do' % plat)
        return
    version = re.search(r"__version__\s*=\s*['\"]([^'\"]+)['\"]",
                        open(os.path.join(ROOT, 'warpstacker', '__init__.py')).read()).group(1)
    print('WarpStacker %s for %s' % (version, tag), flush=True)

    py = sys.executable
    run(py, '-m', 'pip', 'install', '--upgrade', 'pip', check=False)
    run(py, '-m', 'pip', 'install', '-r', os.path.join(HERE, 'requirements-build.txt'))
    run(py, '-m', 'PyInstaller', '--noconfirm', '--clean', os.path.join(HERE, 'warpstacker.spec'))

    dist = os.path.join(ROOT, 'dist', 'WarpStacker')
    if plat == 'windows':
        run(py, os.path.join(HERE, 'smoke_test.py'), os.path.join(dist, 'warpstacker-cli.exe'))
    else:
        run(py, os.path.join(HERE, 'smoke_test.py'), os.path.join(dist, 'WarpStacker'), '--cli')

    for f in ('LICENSE', 'README.md', 'CHANGELOG.md'):
        shutil.copy2(os.path.join(ROOT, f), dist)
    shutil.copytree(os.path.join(ROOT, 'licenses'), os.path.join(dist, 'licenses'),
                    dirs_exist_ok=True)
    # reader plug-ins for image folders: folder next to the program (users add their own)
    shutil.copytree(os.path.join(ROOT, 'plugins'), os.path.join(dist, 'plugins'),
                    dirs_exist_ok=True)

    out = os.path.join(ROOT, 'release')
    os.makedirs(out, exist_ok=True)
    base = os.path.join(out, 'WarpStacker-%s-%s' % (version, tag))
    fmt = 'zip' if plat == 'windows' else 'gztar'
    arc = shutil.make_archive(base, fmt, root_dir=os.path.join(ROOT, 'dist'), base_dir='WarpStacker')
    print('-> %s (%.0f MB)' % (arc, os.path.getsize(arc) / 1e6))


if __name__ == '__main__':
    main()
