# Changelog

## 0.11.0
- Windows supported: without `fork` the work is shared by threads (bit-identical result)
- Ready-made programs without Python (PyInstaller): `WarpStacker.exe` / `warpstacker-cli.exe`
  for Windows and a single file for Linux; GitHub workflow builds and tests them
- Default language on Windows from the language of the user interface

## 0.10.3
- dng2ser: works without imagecodecs - the compressed raw data is then decoded with `dcraw`
  (`sudo apt install dcraw`), bit-identical result

## 0.10.2
- dng2ser: Canon RAW burst frames (CSI_*) all carry the start time of the burst; times now come
  from 30 frames/s and the frame number in the file name

## 0.10.1
- New tool `tools/dng2ser.py`: DNG image series (DSLR / mirrorless, e.g. Canon RAW burst) to a
  16 bit Bayer SER with EXIF time stamps, optional crop around the object
- README with pictures

## 0.10.0
- User interface, log and command line in English, German and Spanish (Settings > Language,
  `--lang`, `WARPSTACKER_LANG`); manuals in three languages
- Prepared for GitHub: English README, LICENSE, .gitignore, changelog
- Command line: `--derot off` and `--sign right|left` (German `Aus` / `rechts` / `links` still work)

## 0.9.22
- Manual (PDF), licence folder, "?" tab (about), GPL-3.0-or-later headers

## 0.9.20 – 0.9.21
- Long derotation series: reference time from a middle video; in the limb zone only frames
  whose uncorrected rotation stays small (no ghost limb / smear on one side); frames that see
  a point more obliquely than the reference get less weight
- Output name with the number of combined videos (`_8kombi`)

## 0.9.18 – 0.9.19
- Planet mode: canvas centred on the planet, cropping never cuts into the planet; output folder
  is created; renamed from WarpStack to WarpStacker

## 0.9.14 – 0.9.17
- Frame size column in the file dialog and file list (reads only 64 KB per file);
  "(Stack k/n)" in the status line

## 0.9.9 – 0.9.13
- Derotation at the limb: visibility weights act softly, limb fit at the steepest edge,
  weight ramp outside the limb, reference from the best video, derotation faded out towards
  the limb (no rings when sharpening)

## 0.9.0 – 0.9.8
- Tilt of the axis towards Earth (ephemeris), ASIAir settings files (`.avi.txt`), moon tracking
  rewritten, uncompressed TIFF, visibility weights, direction given as cloud direction,
  camera rotation between videos

## 0.5 – 0.8
- Several videos as one recording, two passes, atmospheric dispersion correction, Bayer colour
  fix, moon tracking, derotation (axis from the belts, times from file names), selection per
  region, ranking plot

## 0.1 – 0.4
- Dense DIS warp field at half resolution, global alignment by phase correlation over the whole
  field, parallel processes, hot/cold pixel map
