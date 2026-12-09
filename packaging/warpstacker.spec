# -*- mode: python -*-
# PyInstaller spec for WarpStacker.   Build:  pyinstaller packaging/warpstacker.spec
#   Linux / macOS: dist/WarpStacker            (one file; GUI, console with --cli)
#   Windows:       dist/WarpStacker.exe        (GUI, no console window)
#                  dist/warpstacker-cli.exe    (console)
import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, '..'))
WIN = sys.platform.startswith('win')

datas = [(os.path.join(ROOT, 'doc', f), 'doc') for f in os.listdir(os.path.join(ROOT, 'doc'))
         if f.endswith('.pdf')]
datas += [(os.path.join(ROOT, 'licenses'), 'licenses'), (os.path.join(ROOT, 'LICENSE'), '.')]

excludes = ['tkinter', 'matplotlib', 'scipy', 'pandas', 'PIL', 'IPython', 'PyQt6', 'PySide2',
            'PySide6', 'pytest']


def analysis(script):
    return Analysis([os.path.join(SPECPATH, script)], pathex=[ROOT], datas=datas,
                    hiddenimports=['warpstacker.gui', 'warpstacker.cli'], excludes=excludes,
                    noarchive=False)


def onefile(a, name, console):
    pyz = PYZ(a.pure)
    return EXE(pyz, a.scripts, a.binaries, a.datas, [], name=name, console=console,
               strip=False, upx=False, runtime_tmpdir=None)


a_gui = analysis('entry_gui.py')
onefile(a_gui, 'WarpStacker', console=not WIN)
if WIN:
    a_cli = analysis('entry_cli.py')
    onefile(a_cli, 'warpstacker-cli', console=True)
