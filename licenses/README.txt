WarpStacker - licences
======================

WarpStacker
  Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
  Contact: pem.fue@gmail.com

  This program is free software: you can redistribute it and/or modify it
  under the terms of the GNU General Public License as published by the Free
  Software Foundation, either version 3 of the License, or (at your option)
  any later version.

  This program is distributed in the hope that it will be useful, but
  WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY
  or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for
  more details.

  Full licence text: COPYING_GPL-3.0.txt (also ../LICENSE)
  GNU GPL version 3, 29 June 2007 - the current version
  https://www.gnu.org/licenses/gpl-3.0.html

  SPDX-License-Identifier: GPL-3.0-or-later


Libraries used
--------------
The source version does NOT contain these libraries (they are installed with
pip). The ready-made programs (WarpStacker.exe, warpstacker-cli.exe and the
Linux file WarpStacker, built with PyInstaller) DO contain them, unchanged.
These packages belong to their respective authors; all of them are compatible
with the GPL v3. Their licence texts are included here.

  PyQt5 / PyQt6     Riverbank Computing Ltd.     GPL v3 (COPYING_GPL-3.0.txt)
                    https://www.riverbankcomputing.com/software/pyqt/
                    The GPL edition of PyQt is the reason why WarpStacker
                    has to be licensed under the GPL v3.
  Qt 5 / Qt 6       The Qt Company Ltd.          LGPL v3 (Qt_LGPL-3.0.txt)
                    part of the PyQt packages, https://www.qt.io/licensing/
  OpenCV            OpenCV team                  Apache License 2.0 (OpenCV_Apache-2.0.txt)
                    https://opencv.org/license/
  opencv-python     Olli-Pekka Heinisuo          MIT (opencv-python_MIT.txt)
                    Python packages of OpenCV, https://github.com/opencv/opencv-python
  NumPy             NumPy Developers             BSD 3-Clause (NumPy_BSD-3-Clause.txt)
                    https://numpy.org/

  Astronomy Engine  Don Cross                    MIT (MIT_astronomy_engine.txt)
                    only the series of the Galilean moons (theory L1.2, IMCCE) and
                    their evaluation, contained in warpstacker/galilean.py
                    https://github.com/cosinekitty/astronomy

  PyInstaller       PyInstaller Development Team GPL v2 with bootloader exception
                    (only the start program inside the ready-made programs;
                    the exception allows any licence for the packaged program)
                    https://pyinstaller.org/en/stable/license.html

Source code of the libraries: https://pypi.org (the respective projects).
The complete source code of WarpStacker, including the build files for the
ready-made programs (folder packaging/), is at
https://github.com/pemfue-lapalma/WarpStacker

Whoever passes WarpStacker on (also modified) has to include the source code
(or a written offer / link to it) and this folder and keep the GPL v3.
