# -*- mode: python -*-
# PyInstaller spec for WarpStacker.   Build:  pyinstaller packaging/warpstacker.spec
# Result: folder dist/WarpStacker/ ("onedir": starts fast, nothing is unpacked at each start)
#   Windows: WarpStacker.exe (GUI, no console window) and warpstacker-cli.exe (console)
#   Linux / macOS: WarpStacker (GUI; console with --cli)
#   both use the libraries in dist/WarpStacker/_internal/
import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, '..'))
WIN = sys.platform.startswith('win')

datas = [(os.path.join(ROOT, 'doc', f), 'doc') for f in os.listdir(os.path.join(ROOT, 'doc'))
         if f.endswith('.pdf')]
datas += [(os.path.join(ROOT, 'licenses'), 'licenses'), (os.path.join(ROOT, 'LICENSE'), '.')]

excludes = ['tkinter', 'matplotlib', 'scipy', 'pandas', 'PIL', 'IPython', 'PyQt6', 'PySide2',
            'PySide6', 'pytest']

a = Analysis([os.path.join(SPECPATH, 'entry_gui.py')], pathex=[ROOT], datas=datas,
             hiddenimports=['warpstacker.gui', 'warpstacker.cli', 'warpstacker.imagefolder',
                            'warpstacker.readers.images', 'warpstacker.readers.fits',
                            'warpstacker.readers.raw', 'rawpy', 'tifffile'], excludes=excludes)
pyz = PYZ(a.pure)

exes = [EXE(pyz, a.scripts, [], exclude_binaries=True, name='WarpStacker', console=not WIN,
            strip=False, upx=False)]
if WIN:
    exes.append(EXE(pyz, a.scripts, [], exclude_binaries=True, name='warpstacker-cli',
                    console=True, strip=False, upx=False))

COLLECT(*exes, a.binaries, a.datas, strip=False, upx=False, name='WarpStacker')
