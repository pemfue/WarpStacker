# WarpStacker 0.20.18

**Lucky-imaging stacker for planets and the Moon with a dense warp field — no alignment boxes.**

<p align="center">
  <img src="doc/jupiter.png" alt="Jupiter stacked with WarpStacker" width="420">
  <br><em>Jupiter, stacked with WarpStacker and sharpened afterwards</em>
</p>

WarpStacker turns thousands of short, seeing-distorted video frames (AVI, SER) into one
low-noise, sharp 16 bit TIFF that is ready for sharpening (wavelets, deconvolution).

User interface in **English, German and Spanish** (menu *Settings > Language*).

Manuals: [English](doc/WarpStacker_Manual_en.pdf) ·
[Deutsch](doc/WarpStacker_Dokumentation_de.pdf) ·
[Español](doc/WarpStacker_Manual_es.pdf)

## Why a warp field?
Seeing distorts every frame differently: in one place the planet is shifted half a pixel to the
left, a few arc seconds further on one pixel upwards. Classic stackers measure this shift at a
few hundred alignment points and assemble the image from tiles, so the correction is limited by
the box size and often done in whole pixels.

WarpStacker instead computes a **dense optical-flow field** (DIS) for every frame against a
reference: every pixel gets its own sub-pixel shift. Global shift, derotation, camera rotation,
moon tracking and the warp field are combined into **one** mapping, so each frame is
interpolated exactly once. Mathematically this is the cleanest way, because every further
interpolation would weaken fine details. Jupiter's moons and their shadows in front of the disk are
corrected in the same run according to the ephemeris; no additional steps are needed, not even with
several videos in a row. There are no box borders, no blending seams and no integer shifts.
In a test with a Jupiter video (1500 frames, best 50 %, WarpStacker 0.18.17 against
PlanetarySystemStacker 0.9.9 with 40 px boxes) this gave 5–7 % more contrast in the finest details
and 6–9 % less fine noise. The gain is therefore small and depends on the seeing and the recording.

<p align="center">
  <img src="doc/screenshot_gui.png" alt="WarpStacker main window with a stacked Jupiter" width="800">
  <br><em>Main window: video list and settings on the left, result and log on the right</em>
</p>

### Derotation
Jupiter turns once in less than ten hours, so its details move several pixels within a few
minutes. WarpStacker rotates every frame on a spheroid back to the time of the reference
(polar axis from the belts, tilt towards Earth from a built-in ephemeris, direction found
automatically). This allows recordings of many minutes, and whole series of videos, to be
combined into one image. The light on the disk (limb darkening, phase) does not rotate, so every
frame gets the brightness of the reference time and the warp field follows the clouds only.
If derotation is needed but switched off, a red warning appears in the log while
stacking (estimated from the recording time and the radius of the planet in pixels). The detected planet outline, axis and grid are shown before stacking;
an orange arrow along the equator shows the direction of rotation (where the clouds move):

<p align="center">
  <img src="doc/screenshot_derotation.png" alt="Planet geometry overlay for derotation" width="800">
</p>

## Features
- Uncompressed AVI (8/16 bit, also > 4 GB / OpenDML) and SER, read directly from the file
  (memory mapped, no loading into RAM); colour (Bayer) and mono cameras
- **Image folders**: series of single images (TIFF, PNG, JPEG, FITS, camera raw DNG / CR2 / CR3 /
  NEF / ARW …) stacked like a video; further formats via small **reader plug-ins** in the folder
  `plugins` (see `plugins/README.txt`)
- **Calibration** with dark / bias and flat (image, video or folder): offset only (median of the
  bias) or whole dark pixel by pixel; flat normalised per Bayer colour (dust, vignetting)
- Automatic hot/cold pixel removal (no dark frame needed)
- Ranking by noise-free, brightness independent sharpness (thin clouds and geometric seeing do not distort it); best X % globally or **per image region**
- Global alignment by phase correlation over the whole field (large jumps caused by wind)
- Warp field (DIS optical flow) at half resolution, smoothed
- **Derotation** for Jupiter, Saturn and Mars: spheroid geometry, polar axis from the belts,
  tilt towards Earth from a built-in ephemeris, automatic direction of rotation; **red warning** if
  a recording is too long for the size of the planet and derotation is switched off
- **Combine several videos** (4 GB parts or a whole series) into one image, also with a rotated
  camera (meridian flip); for long series the reference time is taken from a middle video
- Moons moving during long recordings are tracked; **Galilean moons and their shadows in front of
  Jupiter** follow their own ephemeris track (option "Track moons" and derotation "Jupiter")
- **Combine RGB**: recordings through a red, green and blue filter are derotated to one common time and
  combined to a colour image; moons and shadows in front of Jupiter are put at their place at this time
  in all three colours, and the limb is matched in light, place and size to avoid colour fringes. The three single stacks are saved as well
- Atmospheric dispersion correction (red/blue against green, sub-pixel, no resampling blur)
- Frames dimmed by thin clouds count less in the stack (weighting by light)
- Optional **2x2 binning** for oversampled recordings
- Optional second pass with the warp corrected stack as reference
- Optional **impact flash check**: searches all frames of the aligned video for short
  point-like flashes on Jupiter / Saturn (planet mode) or on the night side of the Moon
  (Moon mode, earthshine) and writes a report image, a JSON file and for every candidate a time
  curve and a short video clip into the folder `Impacts` next to the stack
- Parallel on all CPU cores; graphical user interface and command line

## Download (ready-made programs, no Python needed)
See [Releases](../../releases):

- **Windows 10/11 (64 bit):** `WarpStacker-<version>-windows.zip` - unpack, start
  `WarpStacker.exe` (console version: `warpstacker-cli.exe`). The programs are not signed: if
  Windows shows "Windows protected your PC", click *More info* > *Run anyway*.
- **Linux x86-64** (Debian 12, Ubuntu 22.04 or newer): `WarpStacker-<version>-linux-x86_64.tar.gz` -
  unpack, start `./WarpStacker` (console: `./WarpStacker --cli ...`).

Keep the unpacked folder together (the programs need its subfolder `_internal`). On Windows
threads are used instead of processes (same result, about 30 % slower than on Linux).

## Installation from source
Linux (tested), Windows or macOS with Python 3.8 or newer:

    pip install -r requirements.txt        # numpy, opencv-python, PyQt5 (or PyQt6)

## Building the programs
GitHub builds them: tab *Actions* > *Build programs* > *Run workflow* (files under *Artifacts*),
or create a Release with a tag `v<version>` - the programs are then attached to the Release.
The workflow file `.github/workflows/build.yml` stays the same for every version; all build
settings are in `packaging/`: `ci_build.py` (build, test, pack), `warpstacker.spec` (PyInstaller),
`platforms.txt` (Windows, Linux; macOS off), `python-version`, `requirements-build.txt`.
Locally: `python packaging/ci_build.py` (result in `release/`).

## Usage
Graphical user interface:

    python3 warpstacker_gui.py [video.avi ...]

Command line:

    python3 -m warpstacker --cli -m planet -s 50 --derot Jupiter video.avi
    python3 -m warpstacker --cli -m planet -c -l -s 50 -2 --derot Jupiter -o results/ *.avi
    python3 -m warpstacker --cli -m planet --rgb --derot Jupiter jup_R.ser jup_G.ser jup_B.ser
    python3 -m warpstacker --cli -m surface -s 30 moon.ser
    python3 -m warpstacker --cli --help

| option | meaning |
|---|---|
| `-m planet\|surface` | mode (default: surface = Moon) |
| `-s 50` | best frames in percent |
| `--no-local`, `--tile N` | whole frames only (default: selection per image region), region size (default: automatic) |
| `-c` | all videos as one recording (`--ref-all`: reference from all videos) |
| `--rgb` | combine RGB: one video (or more) each for red, green, blue; filter from the file name (`_R_`, `red`, ...), otherwise in this order |
| `-2` | two passes |
| `--bin2` | 2x2 binning (oversampled recordings), result half as large |
| `--common-overlap` | keep only the area covered by all frames (like PSS) |
| `--no-light-weight` | do not weight frames by their light |
| `--raw-sharpness` | rank including the noise part (as before 0.18.7) |
| `--derot off\|Jupiter\|Saturn\|Mars` | derotation (planet mode) |
| `--axis`, `--sign auto\|right\|left`, `--tilt` | derotation geometry by hand |
| `--bayer auto\|RGGB\|…\|Mono`, `--debayer` | colour (auto: Bayer pattern from the SER header / ASIAir file) |
| `--impacts`, `--impact-sigma 7` | search for impact flashes (planet and Moon mode), threshold in sigma |
| `--no-defects`, `--no-moons`, `--no-adc`, `--no-warp`, `--fast` | switch steps off |
| `--dark PATH`, `--dark-mode offset\|dark`, `--flat PATH` | calibration with dark / bias and flat (image, video or folder) |
| `-o DIR`, `-p N`, `--lang en\|de\|es` | output folder, processes, language |

Output: `<video>_warp_50.tif`; tags: `L` per region, `_2p` two passes, `_bin2` 2x2 binning, `_Nkombi` N videos
combined, `_RGB` / `_R`, `_G`, `_B` colour image / single stacks, `_derot` (`R`/`L` direction given by hand), `_shift_` without warp.
With several videos combined, `<video>` is the one the reference was taken from (with derotation the best
suitable video, otherwise the first). With derotation, date and time in the name are those of the reference image
(with `--rgb` the common time of the three colours, middle of the series); without derotation the name of the video is kept.

## Camera raw series (DNG)
Image series from DSLR or mirrorless cameras (e.g. Canon RAW burst, converted to DNG with
DNGLab or Adobe DNG Converter) can be turned into one SER video with time stamps:

    pip install tifffile imagecodecs     # or (Debian/Ubuntu): sudo apt install python3-tifffile dcraw
    python3 tools/dng2ser.py -o sun.ser /path/to/dng_folder

The raw Bayer data is kept (black level subtracted, 16 bit). The time of every frame comes from
EXIF DateTimeOriginal + SubSecTimeOriginal (UTC). By default only the object plus a margin is
kept (`--crop none` for the whole frame); `--fps` sets the frame rate if the files have no usable
time stamps.

## Language
English, Deutsch, Español. GUI: *Settings > Language* (applies after a restart).
Command line: `--lang de`. Everywhere: environment variable `WARPSTACKER_LANG=en|de|es`.
Default: the language of the system. Translations live in `warpstacker/i18n.py`
(English source texts, tables `DE` and `ES`); further languages are welcome.

## Project layout
    warpstacker_gui.py     start the GUI
    warpstacker/           package: engine.py (stacking), video.py (AVI/SER), derotation.py,
                           dispersion.py, impact.py, gui.py, cli.py, i18n.py,
                           about.py, imagefolder.py + readers/ (image folders), calibration.py
    plugins/               reader plug-ins for further image formats (README.txt, example)
    packaging/             PyInstaller spec, entry scripts, smoke test
    tools/dng2ser.py       convert a DNG image series into a SER video
    doc/                   manuals (PDF) in English, German and Spanish, README images
    licenses/              licence texts (GPL v3 and the libraries used)

## Licence
Copyright © 2026 Peter Müller, Corralejo, Las Palmas, España — pem.fue@gmail.com

WarpStacker is free software: you can redistribute it and/or modify it under the terms of the
GNU General Public License as published by the Free Software Foundation, either version 3 of
the License, or (at your option) any later version. It is distributed WITHOUT ANY WARRANTY.
See [LICENSE](LICENSE) and [licenses/README.txt](licenses/README.txt) (libraries used:
PyQt GPL v3, Qt LGPL v3, OpenCV Apache 2.0, opencv-python MIT, NumPy BSD).

Version history: [CHANGELOG.md](CHANGELOG.md)
