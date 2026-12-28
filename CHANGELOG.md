# Changelog

## 0.20.18
- **Option "Only common overlap (like PSS)" removed from the window** (Peter: superfluous). "Crop edges below" at
  100 % now does exactly the same (before, rounding could cut a few more pixels off the edges). A tick saved by an
  earlier version no longer has any effect. The command line keeps `--common-overlap`.
- All other stacks are as in 0.20.17.

## 0.20.17
- **Log: total time right again.** With derotation the last line ("Total: ... s") showed a huge number since
  0.20.15 (the time since the recording instead of the time since "Stack" was pressed).
- All stacks are as in 0.20.16.

## 0.20.16
- **Date and time in the file name: with derotation always the time of the reference image**, now also for a single
  video; **without derotation the name of the video is kept** (Peter's rule: then the video is easy to find, but
  for a rotated image the reference time matters). Without derotation a combination is named after the video the
  reference was taken from, and "Combine RGB" after the earliest video.
- All stacks are as in 0.20.15.

## 0.20.15
- **Several videos as one recording: date and time in the file name are now those of the reference image itself**
  (Peter's wish, for labelling moons and shadows and for later comparisons), the same time as in the log line
  "Central meridian at the reference time". Since 0.20.7 it was the start of the reference video. The name
  therefore matches no video any more; the new log line "Reference image: ... s after the start of ..." tells which
  one it was. The clock of the video names is kept. Single videos keep their name.
- All stacks are as in 0.20.14.

## 0.20.14
- **The whole window is redrawn along with the progress bar**, up to twice a second (Peter's idea): a
  picture of another desktop left in the window disappears by itself while stacking. Before, only the bar and the
  percentage were redrawn.
- **Moon search: the bar moves with every percent** and "Cancel" works at once. Before, it only moved when one of the
  12 time segments (thousands of frames with long videos) was finished, and looked frozen. The same for the search for
  moons in front of Jupiter.
- The lower priority of the worker processes (0.20.11) is removed again (Peter's wish): hardly any effect.
- All stacks are as in 0.20.12.

## 0.20.12
- **Io and Europa are tracked by the ephemeris even if they cannot be seen in front of the clouds** (Peter's
  idea). Until now nothing was corrected if none of the moons and shadows could be measured. The log then notes
  that the correction relies on the recording time. A hidden Io or Europa next to a visible shadow is now always
  corrected, too. Simulated series of three videos: over 5.6 minutes (Io moves 4 px relative to the clouds) the
  gain is small, over 13 minutes (10 px) a stretched Io becomes round. A calculated place that is up to 8 px
  wrong costs part of the gain; at 15 px along the belts the result is slightly worse than without correction.
- Shadows, Ganymede and Callisto are dark and must still be visible, otherwise the hint about the clock appears.

## 0.20.11
- **The window no longer stands still during derotation** (Peter: another desktop's picture stayed in the window,
  progress bar not updated). As soon as the direction of rotation was found, the window opened the selected video
  again and read through the whole file; with 4 GB files on a slow or busy disk this blocks it for seconds or
  longer. The first frame already shown is used now.
- Linux: the worker processes run with lower priority (nice 10), so the window and the desktop go first.
- All stacks are as in 0.20.10.

## 0.20.10
- **No more false hint about the clock when only Io or Europa stand in front of Jupiter** (Peter's three videos of
  2026-12-26, 03:52 - 03:58 UTC): these bright moons hardly stand out from the clouds, so "nothing visible at the
  calculated place" does not mean a wrong recording time. The log now says that they cannot be measured reliably,
  are not corrected separately, and how far they move relative to the clouds. If a shadow, Ganymede or Callisto
  should be visible but is not, the hint about clock and time zone stays.
- All stacks are as in 0.20.9.

## 0.20.9
- **Clearer log line for moons in front of Jupiter that hardly stand out from the clouds** (Peter: the log
  sounded as if Io and Europa had not been found, although both were round in the result). They are corrected
  along the calculated track, as before; the line now says so.
- All stacks are as in 0.20.8.

## 0.20.8
- **Combine RGB: the time in the file names is now the common time of the colours**, the middle of the series,
  for the colour image and the three single stacks (Peter's wish, e.g. for labelling the moons automatically).
  Before it was the start of the earliest video. The clock of the video names (local time or UTC) is kept.
  Names without date and time stay as they are.
- All stacks are as in 0.20.7.

## 0.20.7
- **Several videos as one recording: date and time in the file name now belong to the reference** (Peter's wish).
  The result is named after the video the reference was taken from; before it was always the first video of the
  list, although with derotation the image shows the planet at the time of the reference. The name carries the
  start time of that video; the exact reference time is in the log (line "Central meridian").
  Without derotation the reference comes from the first video, so the name is as before. "Combine RGB" is unchanged.
- All stacks are as in 0.20.6.

## 0.20.6
- **Loading many videos no longer hangs** (Peter: 54 AVIs, long wait without any sign of life). The check
  "is derotation needed?" (0.18.22) and the one for moons in front of Jupiter (0.19.4) searched every AVI
  completely as soon as it was added to the list, or an option was changed. Both notes above the "Stack"
  button are removed; they still appear in the log while stacking, where the videos are read anyway.
- All stacks are as in 0.20.5.

## 0.20.5
- **Combine RGB, Jupiter: colour fringe at the right limb** (seen by Peter in the RGB from his full videos with
  0.20.2; the left limb was already good). Two causes: the brightness course was corrected only up to 70 degrees
  longitude, not at the blurred edge itself; it is now measured ring by ring at the limb and just outside. And
  the disk had a different size in the three colours because the seeing differed (red 0.9 px smaller in
  radius than green, normal are 0.2 px); the limb of red and blue now gets the size that belongs to green.
  Colour error against normal colour stacks, just outside the limb on the right: excerpts of 2026-12-17
  R/G -4.7 -> -1.7 %, B/G +12.9 -> +3.5 %; 2026-12-06 R/G -14 -> +3 % (left limb there -2 -> +7 %).
- The small comparison stack for the brightness course now uses the sharpest frames.
- All other stacks are as in 0.20.4.

## 0.20.4
- Clearer log: the moon search outside the disk now says "Moons outside the planet's disk: none found" instead
  of "Moons: none found" (Peter: confusing next to the moons and shadows found in front of Jupiter).
  A moon that does not move is listed only once.

## 0.20.2
- **Combine RGB, Jupiter: no more reddish / bluish limb.** The light does not rotate with the clouds, and the
  evening side darkens differently in every colour; the derotation used one common course. Every colour now
  gets the brightness course of its own recording back, the clouds are rotated on the true (3 % larger)
  outline, and the limb is aligned separately from the clouds. Peter's excerpts of 2026-12-17: colour error
  near the limb (0.8 - 0.96 radii) on average 3.0 -> 1.1 %; clouds coincide as before.
- **Combine RGB: no bright ring around a moon shadow** (seen in Peter's first RGB from full videos after
  sharpening): the faint outer edge of the shadow was cut off, and the clouds filled in behind it did not fit
  well. The shadow is now moved as a blurred disk with its whole edge, at the same place in all colours.
- Combine RGB no longer stops with "Derotation of the ... recording failed" if a very short recording lies
  exactly at the common time.
- All other stacks are as in 0.20.1.

## 0.20.1
- **Moons and shadows in front of Jupiter are found more reliably:** the measured disk is a little too
  small and shifted, because the evening side of the planet fades out dark. Io's shadow on 2026-12-17 was
  therefore 5 px beside the calculated place, just outside the limit. The outline is now corrected for the
  calculated tracks (phase angle from the ephemeris). Checked with three excerpts of Peter's videos:
  5.0 -> 1.7 px. Derotation itself is unchanged.

## 0.20.0
- **New option "Combine RGB"** (Peter's wish; command line `--rgb`) for recordings through a red, green
  and blue filter: every colour is stacked on its own and derotated to one common time, the middle of
  the whole series; red and blue are then shifted onto green. Saved are the colour image (`_RGB`) and
  the three coincident single stacks (`_R`, `_G`, `_B`). The filter is read from the file name,
  otherwise the order in the list counts. Several videos per colour are possible. Colour cameras work as
  well (only the channel of the filter is used), a mono camera without Bayer entry is recognised.
- Axis, tilt and direction of rotation come from all three colours together: a single short video does
  not show the direction.
- Moons and shadows in front of (or beside) Jupiter are put at their place at the common time in every
  colour; the clouds behind them are filled in from the two other colours.
- Tested with three excerpts of 4 s from Peter's Jupiter of 2026-12-17 (06:20:58, 06:28:12, 06:38:11 UTC).
- All other stacks are as in 0.19.5.

## 0.19.5
- **Faint ring around a shadow or moon in front of Jupiter removed** (Peter's 8-video stack of
  2026-12-17, visible on the left after sharpening): the area that is separated from the clouds ended
  too abruptly. It now fades out smoothly. Simulated with 8 videos, different seeing and uneven
  brightness: ring gone, moons and shadows unchanged.

## 0.19.4
- **"Track moons" switches moons and shadows in front of Jupiter again** (Peter's wish: compare with
  and without ephemeris; as in 0.19.0). If it is off although moons or shadows cross the disk
  during the recording, an orange note above the "Stack" button and in the log names them.

## 0.19.3
- **Io is back** (Peter's 6-video Jupiter of 2026-12-17): since 0.19.1 a hardly visible moon close to
  another moon or shadow was left uncorrected and got lost in the stack. It is now put at its place
  again. The bright notch in Ganymede that was the reason for the rule does not come back with the
  larger, better centred area of 0.19.2. Only a moon that touches another moon or shadow at the
  reference time is still left as it is.

## 0.19.2
- **Two shadows in front of Jupiter at once:** the position offset is now taken from a shadow if there
  is one, no longer from a moon near the limb, whose place is measured less reliably. In a simulated
  short series (Io, Europa and both shadows, 2026-12-26 02:50-03:08 UTC) 0.19.1 left both shadows
  uncorrected; error of Io's shadow now 23 -> 11, Europa's 18 -> 10 (brightness levels of 255).
- The moon search beside the planet no longer stops when a single track cannot be calculated.

## 0.19.1
- **Moons and shadows in front of Jupiter are now corrected whenever derotation "Jupiter" is on.** In
  0.19.0 this was skipped if "Track moons" was switched off (Peter's run of 2026-12-25). "Track moons"
  now only concerns moons beside the planet.
- A faint moon that passes close to another moon or shadow is no longer separated: it could leave a
  bright notch in the neighbour. The area around a shadow is a little larger (weaker ring).
- The log also says so if no moon and no shadow was in front of the disk.

## 0.19.0
- **Moons and moon shadows in front of Jupiter stay sharp with derotation** (Peter's 6-video Jupiter
  of 2026-12-17: clouds sharp, Io's shadow stretched). They cross the disk at another speed than the
  clouds. WarpStacker now calculates their tracks from a built-in ephemeris (theory L1.2, offline),
  checks in the images that they are really there, and separates clouds and moon / shadow by least
  squares; no frame is left out. The result shows them where they were at the reference time.
  Works automatically with derotation "Jupiter" and "Track moons"; no new option.
- Simulated 6 videos over 25 min: error of Io's shadow after sharpening 23 -> 5 brightness levels
  (of 255) against a planet that stands still. Not corrected: a moon that is just at the limb at
  the reference time. Wrong recording time (clock, time zone): note in the log, no correction.
- Recordings without a transit are stacked as in 0.18.22.

## 0.18.22
- **Red warning if derotation is needed but switched off** (Peter's wish after a blurred stack of 6
  Jupiter videos). WarpStacker estimates from the recording time and the radius of the planet in
  pixels how far the details move, and warns above the "Stack" button and in the log, with the time
  from which on the result gets blurred. Limits measured with simulated Jupiter videos (radius
  116 px): one video 4 pixels (fine contrast along the belts 0.99-1.02 up to 3 min, 0.94 at 4 min,
  0.90 at 6 min), several videos in one stack 2.5 pixels (start to start 1 / 2 / 3 / 4 min:
  0.97 / 0.93 / 0.82 / 0.70). Planet from the file name; no warning for Moon, Sun, Venus etc.; orange
  note if the name says nothing. The stacks themselves are bit-identical to 0.18.21.

## 0.18.21
- **Fix: onion rings at the limb of combined planet videos with derotation, the actual cause**
  (Peter: unchanged in 0.18.20). The brightness adjustment before the warp field (0.18.19) used a
  wide blur that carried brightness across the steep limb; the warp field then moved the limb
  zone of every video a little differently. The adjustment now only acts in the inner part of the
  disk. Reproduced with three videos made from Peter's single stacks of 2026-12-17 and his
  sharpening: rings about half as strong as in 0.18.20 and weaker than in 0.18.18, fine contrast
  along the belts unchanged.

## 0.18.20
- **Fix: onion rings at the limb of combined planet videos with derotation** (Peter's Jupiter
  2026-12-17 with 0.18.19: one ring per video after sharpening). A point that lies nearer to the
  limb in another video is darker there; rotated back, every video added its own brightness step
  near the limb (up to 7 % of the disk brightness). Up to 0.18.18 the warp field hid most of it by
  dragging the clouds. Now the shading of the disk (limb darkening, phase) is measured in the
  reference and every derotated frame gets the light of the reference time. Jupiter 2026-12-06,
  2 videos 7 min apart: deviation from the limb of the single video down to one fifth, fine
  contrast along the belts unchanged (90 %).

## 0.18.19
- **Fix: combined planet videos with derotation were soft along the belts** (Peter's Jupiter
  2026-12-17, 3 videos). The light on the disk (limb darkening, phase) does not rotate with the
  clouds; after the derotation it was displaced against the reference, the warp field followed it
  (1-3 px) and undid part of the derotation. The smooth brightness of a derotated frame is now taken
  from the reference before the warp field is computed. Fine contrast along the belts against a
  single video: Jupiter 2026-12-06, 2 videos 7 min apart, 64 % -> 89 % (the second video alone:
  88 %). Stacks without derotation are bit-identical, single short videos practically unchanged.

## 0.18.18
- **The mode stands out in the log** (Peter): the line "Mode: ..." is bold, blue for "Planet" and
  green for "Moon / surface" (window and terminal). Stacking is unchanged.

## Documentation, 2026-12-24 (program unchanged, 0.18.17)
- README and manuals (en/de/es): the statement "15-20 % more contrast than box stacking" is replaced
  by a new test of the current version. It came from an early prototype and was not confirmed.
  Jupiter 2026-12-06 064815, 1500 frames, best 50 %, against PlanetarySystemStacker 0.9.9 (40 px
  boxes), even/odd split, green channel: 5-7 % more fine contrast, 6-9 % less fine noise.
- Brought up to date: longitudes in the planet grid, 2x2 binning, moon search limits, missing
  console options, two passes (no gain measured for the Moon), new screenshots and example log.

## 0.18.17
- **Fix: parts of Saturn's thin ring were taken for moons** (Peter's Saturn 2025-10-31: most of the
  "moons" in the log lay on the ring). With the ring nearly edge-on it is too faint for the
  planet mask, and its structure passed the moon search. Long narrow arms at the planet are now
  left out of the search; the log says so. Moons in front of the ring are therefore not tracked.

## 0.18.16
- **Fix: hard edge where the disks of two tracked moons overlap.** Every tracked moon is followed
  in a small disk; the box around the second disk overwrote part of the first one, which left a
  straight, sharp edge. Overlapping disks are now blended smoothly. Stacks without overlapping
  moon disks are unchanged.

## 0.18.15
- **The log shows the mode** (Peter): "Mode: Planet" or "Mode: Moon / surface" right below the
  file name.
- **The log now says why moons were not searched** (Peter: nothing in the log about the moons).
  The search only runs in mode "Planet", with "Track moons" switched on and at least 30 selected
  frames; otherwise it was skipped silently. Now there is a line for each case; in mode "Moon /
  surface" only if the recording looks like a planet (small bright object, dark sky around it).
  Moon search and tracking themselves are unchanged.

## 0.18.14
- **New option "Binning 2x2 (oversampled recordings)"** (Peter; CLI `--bin2`, off by default).
  Every 2x2 pixels are averaged into one pixel before alignment and stacking (after dark/flat and
  hot pixel removal); the result is half as large and the file name gets `_bin2`. For recordings
  that are finer than the optics resolve, e.g. ASI678MM + IR-pass filter at f/10 (diffraction
  limit ~0.21 cycles/pixel instead of 0.5): no detail is lost, stacking is 2-6x faster, and
  sharpening no longer works on pure noise. Colour (Bayer) videos: one colour pixel per Bayer
  cell ("super pixel"). Impact clips are still cut from the full resolution frames.
  Tests: synthetic oversampled mono series - same result as stacking at full size and halving
  afterwards (fine-detail correlation 0.992 vs 0.993), Moon colour crop 29 s -> 5 s, colours equal.

## 0.18.13
- **Fix: false note "parts of the planet are only contained in some of the frames"** (Peter).
  Since 0.17.7 the field of the first frame is kept in planet mode; the note checked the whole
  kept area, i.e. also the dark sky around the planet, which fewer frames cover. It appeared for
  almost every planet stack. Now only the object itself (largest bright area: planet disk or
  Moon) is checked. Tests: Jupiter1, Jupiter2, Saturn2, Mars no note any more, Moon (Mond3) still
  noted; stacked images bit-identical.

## 0.18.12
- **Fix: Saturn + Venus were combined** (Peter). 0.18.11 compared the elongation of the disk;
  Saturn with rings (2.18) and the Venus crescent (2.64) differed only by 1.21x, below the limit
  1.25. Now the outline is compared rotation- and scale-invariant (Hu moments, cv2.matchShapes
  I1): same planet 0.001-0.08 (Jupiter 2.12./6.12., Saturn 1.12. against older videos),
  Saturn/Venus 0.42-1.09, round planets against Saturn >= 0.7, against Venus >= 1.1; limit 0.2.
  Area limit unchanged (1.3x). Jupiter and Mars are both round: they are told apart by size only.

## 0.18.11
- **Planets: different objects stop stacking** (Peter: "not Jupiter with Mars"). When combining
  in planet mode, the size (area of the bright disk, rings included) and the elongation of each
  video are compared with the first video; more than 1.3x area or 1.25x elongation -> stop with a
  message. Tests: Jupiter+Saturn (13 %, 2.18 vs 1.07), Jupiter+Venus, Mars+Saturn stopped;
  Saturn+Saturn (other night), Jupiter+Jupiter (2.12 / 6.12) pass. Note: the same planet at a
  different image scale (other Barlow, other date months apart) also stops (Jupiter1 + bad seeing
  video: 68 %).
- **Errors and warnings in red, notes in orange** in the log window (and in the terminal for the
  CLI), for Moon / Sun and planets.

## 0.18.10
- **Moon / Sun regions: turned videos are found at any angle, different regions stop stacking**
  (Peter: "abbrechen"; "if an image is only rotated, it can be turned"). 0.18.9 used a weak
  measure: on Peter's two Moon videos of 2026-12-16 (204315 + 205232, same region, jumps up to
  395 px) it gave 0.024 and wrongly left one out. New measure, as in the global alignment:
  high-pass thumbnails, shift by whitened phase correlation, normalised cross correlation on the
  overlap (>= 20 %), best of 4 x 4 frame pairs, with the video turned by every angle (4° steps
  at 160 px, then 0.5° at 320 px). Tests: same region 0.97; shifted 140/260 px with worse seeing
  0.88; turned by 180° / 37° / 100°: found exactly (0.97 / 0.80 / 0.61 against 0.09-0.16
  unturned), stack with the 37° video matches the single-video stack (0.96); other region best
  0.30 at any angle. Below 0.45 stacking stops with a clear message (GUI and CLI). A turn needs
  >= 0.45 and more than unturned (+0.05, beyond 90° +0.2); turns below 1° are left to the warp.
- No leaving out after the global alignment anymore (it also hit same-region videos with little
  overlap); instead a note when a video loses more than half of its frames there.
- Planet disks unchanged (belt direction test of 0.18.8).

## 0.18.9
- **Moon / Sun regions: upside-down videos are detected by cross correlation** (Peter's idea).
  0.18.8 never turned a video that fills the frame. Now, in surface mode and for frame-filling
  objects in planet mode, single frames of each video are cross-correlated (phase correlation,
  any shift) with frames of the first video, unturned and turned by 180° (6 x 6 frame pairs, the
  best pair counts; single frames because the Moon drifts within a video and a mean is smeared).
  A video is turned when the 180° match is >= 0.05 and at least 3x the unturned one. Test
  (Moon region split into 3 videos, one turned by 180°): same orientation 0.81/0.83 against
  0.06 turned, the turned video found with 0.79 against 0.05; the stack equals the unturned run
  (high-pass correlation 0.98). Also works in surface mode now (before: planet mode only).
  Planet disks unchanged (belt direction test from 0.18.8).
- **Videos of another region are left out** (Peter: no mixed image). A video whose frames hardly
  match the first video (cross correlation < 0.05 both ways), or which loses more than 80 % of its
  frames in the global alignment, is left out completely, with a clear line in the log. Test: Moon
  region + a video of another region: 0.047/0.049 -> left out; same region 0.81-0.83.

## 0.18.8
- **Fix: wrong 180° turn when combining Moon videos** (Peter: three AVIs of the same lunar region,
  WarpStacker turned the last one upside down). The rotation test between videos (planet mode)
  looks at the belt direction and compares the unturned / turned / upside-down image. On a Moon
  region there are no belts and no hemispheres; all matches were near zero (0.00-0.07) and the
  largest noise value won. Now: (1) an object that fills the frame (no whole disk with sky
  around it) is not tested and never turned; (2) a turn is only made when the turned image
  matches clearly (>= 0.25) and better than the unturned one, upside down only with a clear gain
  (>= 0.10). Jupiter tests unchanged: same orientation found (0.968), a video turned by 180°
  still detected (0.969 against 0.673 unturned).
- Manuals: one sentence on this.

## 0.18.7
- **Frame ranking without the noise part** (Peter: thin clouds distort the quality rating). The
  sharpness (Laplacian energy / brightness², globally and per region) contained the frame noise,
  which looks like fine detail. A frame dimmed by passing cirrus is relatively noisier and was
  therefore rated *better*. Now the noise part (already computed for the percentage hint) is
  subtracted before ranking, globally and per region. Shift and distortion (geometric seeing,
  corrected by the warp) leave the rating unchanged, only real blur (defocus, astigmatism, coma)
  lowers it. Tests on Peter's Jupiter 2026-12-06 064815, even/odd split: normal recording equal
  or slightly better (+5 % fine-detail signal); with simulated cirrus (37 % of the frames at
  30-90 % light) the old ranking picked only cloud frames (100 % of the global top 25 %), the
  new one 43 % (= their share); S/N at 0.15-0.4 Nyquist 0.2-0.3x -> 0.6-0.7x of the clear stack.
  CLI `--raw-sharpness` gives the old ranking.
- New option **"Weight frames by light (clouds)"** (on by default; CLI `--no-light-weight`):
  weight in the stack proportional to the frame's light (inverse noise variance after the
  brightness normalisation). With the simulated cirrus S/N 0.6-0.7x -> 0.8-0.9x of the clear
  stack; no effect on steady recordings. The log now shows the brightness range of the frames.
- Manuals updated (en/de/es).

## 0.18.6
- Option "Remove column stripes" removed again (Peter: only confuses). Its cause, the ringing of
  the dispersion shift, is fixed in 0.18.5; the stripes no longer appear (Peter's 204916 run
  confirmed). CLI `--stripes` / `--edge-stripes` removed.

## 0.18.5
- **Fix: column / row stripes came from the dispersion correction.** The sub-pixel Fourier shift
  of red and blue padded the image only 32 px by mirroring; at the wrap-around the FFT saw a jump
  that rang with 1/distance far into the image as a 2-px column alternation in R and B (strongest
  at the edges, opposite sign left/right, still a few grey values in the middle, visible in dark
  parts after black point + sharpening; green was always clean). Now the shift runs separably on
  the mirror-symmetric extension (periodic and continuous, no jump). Peter's 204916 (33 %):
  edge alternation R/B 32/27 -> below 0.3 grey values; 201553 night side 8-10 -> 0.2.
  "Remove column stripes" is rarely needed now.

## 0.18.4
- New option **"Only common overlap (like PSS)"** directly below "Two passes" (Peter; CLI
  `--common-overlap`, off by default): keeps only the area that all frames cover, so no thinly
  covered edges (few frames, more noise, edge stripes) remain; same as "Crop edges below" at
  100 %, which is greyed out while the option is on. Planet mode still never cuts the planet.
  Test: 380 px drift, 33 %: 416 px wide with 365-614 frames per pixel -> 192 px wide, every pixel
  from all 614 frames

## 0.18.3
- Option renamed **"Remove column stripes"** (was "Remove edge stripes", CLI `--stripes`, old
  `--edge-stripes` still works). It now also works in **dark parts** (night side, shadows):
  Peter's Moon 2026-12-16 201553 showed the same 2-px column alternation over the whole unlit
  area (only the sensor offset is left there, ~4 of 65535 = 1/5 of the noise); his tight black
  point clipped every 2nd column to black, which looked like wide stripes when zoomed out. The
  alternation is now estimated per block of 64 rows (median) instead of over the whole column
  and interpolated between the blocks: unlit area 4.3 -> 0.14 (0.18.2: 0.9), edges 45 -> 1-5,
  bright parts change by < 2 % of the noise; 0.3-0.5 s per image. Log: "Column stripes removed".
  Manuals updated

## 0.18.2
- "Remove edge stripes" moved directly below "Two passes" in the settings, visible without
  scrolling (Peter); manuals in the same order

## 0.18.1
- Derotation faster, results bit-identical (Peter's suggestions): everything of the offset field
  that does not depend on the rotation angle (visible surface point of every pixel, limb taper,
  weight ramp) is computed once per geometry and kept; per frame only the rotation
  x2 = x cos d + z sin d, z2 = z cos d - x sin d remains (before: arcsin, arctan2, sin, cos on
  every pixel of every frame). Offset field 2.4x faster
- Direction test (direction of rotation x tilted pole = 4 combinations): every frame is read
  and shifted once and derotated with all combinations in the same pass (before: read 4 times),
  split into parts of about 4 frames so that all cores work and the progress bar moves
- Progress bar updates more often for short task lists
- Jupiter 1500 frames, 10 min / 6 deg rotation, 4 cores: "Derotation prepared" 7.9 -> 1.6 s,
  stacking 18.1 -> 12.1 s, total 33.2 -> 19.6 s; TIFF bit-identical (fork and threads mode)

## 0.18.0
- New option **"Remove edge stripes"** (GUI below "Crop edges below", CLI `--edge-stripes`, off by
  default): removes fine stripes that alternate from column to column at the left / right edge
  (row to row at the top / bottom edge). They come from the Bayer interpolation (red and blue are
  measured only in every 2nd column / row); in the middle of the image they average out because
  the frames lie at many positions, at the edges (few frames, e.g. strong drift) they remain.
  In Peter's Moon stack 2026-12-16 203005 they were only ~0.2 % (below the noise) but strong
  sharpening made them clearly visible. Per channel the alternating part of the column (row)
  medians is smoothed along the edge and subtracted: amplitude at the edge 48 -> 3-8, after strong
  sharpening 820 -> 35-120; the middle of the image changes by < 1/8 of the noise

## 0.17.7
- Planet mode: the result shows the field of the **first frame** of the recording (Peter: with
  drift Jupiter ended at the upper image edge, framed by the median position of all frames).
  The crop keeps this field; only edges that almost no frame covers are removed. The planet
  may lie close to the edge as in the recording (e.g. to get the moons in); before, at least
  15 % of its size was forced as margin. Tested: Jupiter2, Mars, Saturn1 and a drift simulation
  (-50 ... +30 px): planet within 1-2 px of its position in the first frame
- Fixed a sign in the planet box used to place the canvas (hidden so far because the sharpest
  frame, the alignment reference, has no shift)

## 0.17.6
- Clearer log with "Select best frames per image region": all frames are read while stacking,
  each region uses only its best x %. The log now says so ("Local selection: 80 regions, per
  region the best 25 % (about 3487 frames); together 13946 frames involved ...", "Stacking 1/2:
  13946 frames read, about 3487 of them used per region") instead of "Stacking of 13946 frames",
  which looked as if the percentage had been ignored (Peter)

## 0.17.5
- Planet grid shows the planet's own longitudes (Peter's wish): with known recording time and
  direction of rotation the meridians lie at multiples of 15° of Jupiter System I (Saturn
  System III, Mars), the 0° meridian is drawn thick and green, every 30° is labelled at the
  equator. The thick line in the middle of the disk (0.17.4) is gone; the central meridian
  longitudes (I, II, III) stay in the text. Without a known direction of rotation (Frame tab
  before stacking, direction "automatic") the grid stays relative to the centre

## 0.17.4
- **Central meridian** (Peter's wish): in the planet grid (Frame and Reference tab) the central
  meridian is drawn thick and labelled with its longitude - Jupiter System I, II and III, Saturn
  System III, Mars - computed from the built-in ephemeris and the IAU rotation models (light
  time included, about 0.1-0.3°). The log gives it for the reference time ("Central meridian at
  the reference time ... UTC"), e.g. for WinJUPOS. Time of the recording: settings file
  (.avi.txt), file name, image EXIF / FITS, or the SER header (new). With only the file date no
  longitude is given (it may be the time of copying; Jupiter turns 36° per hour)
- Fixed: the mouse wheel over a number field or drop-down list in the settings panel changed the
  setting while scrolling the panel (e.g. "Tilt towards Earth" jumped from "automatic" to
  -30.0°, and the changed value was saved). The wheel now scrolls the panel; it changes a
  setting only after the field has been clicked

## 0.17.3
- **Fix: only about half of the frames read from ASIAir OpenDML AVIs** (> 4 GB raw, several
  RIFF segments). The ASIAir enters the AVIX segment sizes wrongly (8 bytes too large, the last
  one as the whole file), so reading stopped after the 2nd segment (reported by a user: Moon
  1035 of 2066, Jupiter 6978 of 13946 frames). Now:
  - frame positions come from the OpenDML index (indx / ix00) when the file has a complete,
    consistent one (spot-checked against the frame chunks)
  - otherwise the segments are walked; the next segment is searched near the declared end, and
    each segment is read only up to the start of the next one
  - if fewer frames are found than the header (dmlh) says, the format line in the log says so

## 0.17.2
- "Select best frames per image region" is now ON by default (GUI; a saved setting still
  wins). Split-half test over 10 of Peter's videos: never worse, clearly better for Mars,
  Jupiter and Moon (fine-detail agreement +0.04 ... +0.09). CLI: on by default, `--no-local`
  switches it off (`-l` still accepted)

## 0.17.1
- Log suggests a percentage of best frames for the recording ("Best frames: about 25 %
  recommended ..."): frames whose sharpness without the noise part reaches 80 % of the best 5 %,
  at least 50 frames. Only a suggestion, the setting is not changed. (Test with Peter's bad-seeing
  Jupiter: 25 % gave about 10 % more fine-detail contrast than 75 %; the region size made no
  difference, 64 px stays.)
- Moon search in short clips: at least 6 time segments instead of 3 (with 3 the motion error was
  so large that clearly visible moons ended as "Moons: none found"); moons whose motion cannot
  be measured are now reported ("motion not measurable ..., not tracked")

## 0.17.0
- **Calibration with dark / bias and flat**: new settings "Dark / bias", "Subtract" and "Flat"
  (CLI `--dark`, `--dark-mode offset|dark`, `--flat`). Each can be one image (TIFF, FITS, DNG …),
  a video or a folder of images (averaged, at most 256 frames). "Offset only (bias)" subtracts the
  median of the dark (one number), "whole dark" subtracts it pixel by pixel. The dark is
  subtracted from the frames and from the flat, then the frames are divided by the flat,
  normalised per Bayer colour (no colour change). Done on the raw frames before debayering and
  before the hot / cold pixel search. Log: "Calibration: ..."

## 0.16.0
- **Image folders**: a folder of single images (e.g. Sun / Moon series from a DSLR or mirrorless
  camera) is stacked like one video - button "Add image folder…", drag & drop of a folder without
  videos, or the folder name on the command line. Built-in readers: TIFF / PNG / JPEG / BMP,
  FITS (BAYERPAT, DATE-OBS), camera raw DNG / CR2 / CR3 / NEF / ARW … (raw Bayer data, EXIF time;
  via rawpy, DNG also via tifffile / dcraw); Canon RAW burst files (CSI_*) at 30 frames/s
- **Reader plug-ins**: Python files in the folder `plugins` (next to the program) add further
  formats without a new WarpStacker version (interface in plugins/README.txt, example
  example_npy.py); they take precedence over built-in readers for the same extension
- Ready-made programs contain rawpy and tifffile and the folder `plugins` (build logic in
  packaging/, build.yml unchanged)

## 0.15.8
- GUI shows intermediate results while stacking: Ranking and Alignment right after the global
  alignment, the Reference as soon as it is built, and with two passes the result of pass 1
  (Peter's wish)

## 0.15.7
- Fixed (Peter's Mars 2025-02-19, 8802 frames: 8597 rejected, Mars cut off in a corner): the
  check whether the sharpest frame lies far from the typical position used only the frames
  accepted against that very frame (overlap), so it never triggered. It now uses all usable
  frames; the alignment is repeated against a sharp frame at the typical position
- Planet mode: frames in which the planet is cut off by the frame edge are rejected (the cut
  edge looks very sharp); not when this is the case in most frames

## 0.15.6
- Fixed: AVI whose recording was cut off (last frame chunk ends beyond the end of the file)
  stopped with "cannot reshape array". Incomplete frames at the end are skipped and reported
  in the log

## 0.15.5
- Fixed: planet at the frame edge with moons in the field (Peter's Jupiter2): the result was cut
  to a strip as high as the planet (384 instead of 952 rows). The box that must never be cut is
  now the planet only (largest bright area, only where frames cover it), and the crop rectangle
  is found without it and then enlarged to contain it
- Region size for the local selection: always 64 px (split-half tests with Mars, Venus, Saturn,
  Jupiter and Moon videos: best or equal everywhere; Venus with little structure too)

## 0.15.4
- Global alignment: if the sharpest frame (reference of the alignment) is a wind gust frame or
  lies far from the typical position, the alignment is repeated against the sharpest frame near
  the typical position (logged). Before, all frames were referred to the off-centre frame

## 0.15.3
- Alignment tab: wind gust frames are orange (red = rejected for too little overlap or poor
  correlation, i.e. smeared); the plot is centred on the typical position of the used frames
  instead of the sharpest frame

## 0.15.2
- Fixed: the canvas was centred with the wrong sign on the median frame position. Harmless while
  the sharpest frame (alignment reference) lay near the typical position, but when it lay far
  off (wind gust, drift) the result was cropped to a narrow strip (Peter's Moon video: 392 of
  1080 rows)
- Wind gusts: frames that jump away from the running position of their neighbours (about 51
  frames, per video) by more than 5 % of the frame size are rejected during the global
  alignment and reported in the log; a slow drift is allowed

## 0.15.1
- **Minimum overlap** and **Crop edges below** are back in the settings (Peter: needed, e.g. for
  Moon recordings with large drift, and easy to understand)
- Region size for the local selection in Moon / surface mode now 64 px (was 128 px): split-half
  tests on four Moon videos (1920x1080) slightly better in all of them, same speed

## 0.15.0
- Simpler settings: the GUI no longer offers settings whose automatic or finest value was always
  the right choice (a wrong value easily spoilt the result):
  - **Warp accuracy** removed: the warp field is always computed at half resolution (the former
    "High", finest setting)
  - **Region size** for the local selection is chosen automatically: planet mode about a third of
    the planet size (incl. rings), rounded to 32 px, 64-256 px; Moon / surface 128 px. Shown in
    the log. Split-half tests on Jupiter, Saturn and Moon videos: equal or slightly better than
    the former fixed 128 px
  - **Minimum overlap** (60 %), **Crop edges below** (70 %, never into the planet) and
    **Processes** (all cores, limited by free memory) are fixed / automatic
- Console: all options stay (`--fast`, `--no-warp`, `-p`, `--tile N` for comparisons);
  `--tile` now defaults to automatic

## 0.14.3
- Planet mode: the canvas keeps the field of the recording and is only moved as far as needed
  to contain the whole planet. Before, it was centred on the planet, so with the planet near the
  frame edge the opposite part of the field was cut off - moons far from the planet disappeared
  from the result and were not found by the moon search
- Log: "Moons: N found, none moves noticeably (no tracking needed)" instead of "none to track"

## 0.14.2
- All impact files (report image, JSON, time curves, video clips) are written to the sub folder
  **Impacts** of the output folder (created when needed) instead of next to the stack

## 0.14.1
- Impact clips are now **debayered** (colour AVI, 24 bit) instead of the raw Bayer mosaic;
  mono videos stay grey (Y800); 16 bit data is scaled to 8 bit for the whole clip. The clip is
  cut on even pixels, so the colours follow the Bayer pattern of the video

## 0.14.0
- Impact check: for every event (up to 10) a **time curve** `<name>_impact_<k>.png`
  (significance and brightness change at that place, +-2 s around the maximum) and a short
  **video clip** of the original raw frames around the place (+-2 s, following the alignment;
  8 bit as AVI like ASIAir, otherwise SER), e.g. `<name>_impact_1_f1253.avi`
- JSON: time curves per event, time of the flash (UTC, from the settings file or the file name)
  and, with derotation set to a planet, the **place on the planet** (planetocentric latitude and
  distance from the central meridian) so that candidates from several videos can be compared

## 0.13.1
- User interface: the settings are in a scroll area, so the "Stack" button and the progress bar
  always stay visible on smaller screens or with a task bar / panel at the bottom; more compact
  rows, the video list takes less height, and the window opens no larger than the free screen area

## 0.13.0
- Impact flash check also in **Moon mode**: searches the dark part of the image (night side
  lit by earthshine, and the sky) at a distance from the lit part and the terminator. Lunar
  flashes last only 20-200 ms, so one frame above the threshold is enough; sorted out are
  single pixels (cosmic rays, hot pixels), events longer than 0.5 s (stars), the same place on
  the sensor in several frames and several flashes at different places within 1.5 s (satellites)
- The report image shows the searched area outlined; the JSON file names the mode and the
  number of sorted out candidates
- GUI: the check box is now "Search for impact flashes" (planet and Moon)

## 0.12.1
- Build: the version number is now also read when written with double quotes (the automatic
  build of 0.12.0 stopped at this point, so 0.12.0 has no ready-made programs)

## 0.12.0
- New optional **impact flash check** (planet mode; GUI: "Search for impact flashes",
  console: `--impacts`, threshold `--impact-sigma`, default 7 sigma). Uses the global alignment
  of the stacking run, crops the planet from every frame, refines the position against a median
  reference, filters for point-like spots of the expected flash size (2.2 % of the planet
  diameter), averages over 0.15 s and compares each pixel with its own noise. An event needs
  the threshold in at least 3 frames at the same place. Long recordings (> 60 s) use a sliding
  median over 10 s
- Result in the log (frames, time, significance, position in the frame and in planet radii),
  as `<name>_impact.png` (detection image and significance curve) and `<name>_impact.json`;
  the GUI also shows a notice when a flash was found

## 0.11.4
- Direction "automatic": the arrow appears in the "Frame" tab as soon as the direction has been
  found during stacking (not only after the end, when the window switches to "Result")

## 0.11.3
- Direction of rotation shown as an orange arrow along the equator of the planet grid: in the
  "Frame" tab when the direction is given by hand or was found in the last stacking, in the
  "Reference" tab after stacking with the direction found

## 0.11.2
- Build: all build logic moved to `packaging/ci_build.py`; the workflow file
  `.github/workflows/build.yml` no longer needs to change with new versions

## 0.11.1
Fixes from the first Windows test report (thanks to Dirk):
- Bayer pattern "automatic" (new default): taken from the SER file header or the ASIAir settings
  file, otherwise RGGB; shown in the log. Before, a GRBG video was debayered as RGGB: red and
  blue both came from green pixels (purple cast, equal dispersion values, more noise)
- Note in the log if the chosen pattern differs from the file
- Number of stacking workers limited by the free memory; on "out of memory" stacking is repeated
  with half the workers (large Moon videos with many cores)
- Ready-made programs as a folder ("onedir"): start in a fraction of a second instead of 2-3 s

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
