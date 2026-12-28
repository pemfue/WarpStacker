# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
import argparse
import datetime
import math
import os
import re
import sys

from .calibration import CalibrationError
from .engine import Params, Stacker, VideoMismatch, LOG_ANSI, log_colour, save_tiff16
from .i18n import _


def _name_at(base, path, t):
    """File name with its date and time moved to the unix time t. The clock of the name (local
    time or UTC) is kept: only the distance from the start of the recording is added."""
    from .rectime import recording_start
    m = re.search(r'\d{4}-\d{2}-\d{2}-\d{6}', base)
    t0, _src, known = recording_start(path)
    if not m or not known:
        return base
    try:
        d = datetime.datetime.strptime(m.group(), '%Y-%m-%d-%H%M%S')
    except ValueError:
        return base
    d += datetime.timedelta(seconds=math.floor(t) - math.floor(t0))      # same second as in the log
    return base[:m.start()] + d.strftime('%Y-%m-%d-%H%M%S') + base[m.end():]


def output_name(path, p, outdir=None, ref_video=None, ref_time=None):
    """Name of the result. ref_video: with several videos as one recording, the video the
    reference was taken from (Stacker.info['ref_video']); its name is used. Otherwise the first.
    ref_time: only with derotation, unix time the image stands for; date and time in the name
    are set to it (time of the reference image; "Combine RGB": common time of the colours)."""
    rgb = getattr(p, 'rgb', False) and isinstance(path, (list, tuple))
    if rgb:
        path = [min(path, key=lambda f: os.path.basename(os.path.normpath(f)))]     # the earliest one
    combined = isinstance(path, (list, tuple)) and len(path) > 1
    nvid = len(path) if combined else 1
    if isinstance(path, (list, tuple)):
        path = path[0]
    path = os.path.normpath(path)          # image folder 'a/b/' -> 'a/b'
    named = os.path.normpath(ref_video) if combined and ref_video else path
    base = os.path.splitext(os.path.basename(named))[0]
    if rgb:                             # colour image; the single colours get _R, _G, _B instead
        from .rgb import strip_filter
        base = strip_filter(base)
    if ref_time is not None:
        base = _name_at(base, named, ref_time)
    if rgb:
        base += '_RGB'
    if combined:
        base += '_%dkombi' % nvid       # number of combined videos
    tag = '_warp_%g' % p.select_percent
    if p.local_selection:
        tag += 'L'
    if p.two_pass:
        tag += '_2p'
    if getattr(p, 'bin2', False):
        tag += '_bin2'
    if p.derotate in ('Jupiter', 'Saturn', 'Mars'):
        tag += '_derot' + {1: 'R', -1: 'L'}.get(getattr(p, 'derot_sign', 0), '')
    if p.flow_preset == 'none':
        tag = tag.replace('_warp', '_shift')
    name = (base + tag + '.tif').replace(' ', '_')      # no blanks in output file names
    return os.path.join(outdir or os.path.dirname(os.path.abspath(path)), name)


def main(argv=None):
    from . import __version__
    from . import i18n
    args = sys.argv[1:] if argv is None else argv
    for k, a_ in enumerate(args):          # language before building the help texts
        if a_.startswith('--lang='):
            i18n.set_language(a_.split('=', 1)[1])
        elif a_ == '--lang' and k + 1 < len(args):
            i18n.set_language(args[k + 1])
    print('WarpStacker %s' % __version__)
    a = argparse.ArgumentParser(description=_('WarpStacker %s (console)') % __version__)
    a.add_argument('video', nargs='+', help=_('videos (AVI, SER) or folders of single images (TIFF, PNG, FITS, DNG, CR2, ...)'))
    a.add_argument('-m', '--mode', choices=['planet', 'surface'], default='surface')
    a.add_argument('-s', '--select', type=float, default=50.)
    a.add_argument('-l', '--local', action='store_true', help=_('select per image region (default)'))
    a.add_argument('--no-local', action='store_true', help=_('select whole frames only (no selection per image region)'))
    a.add_argument('--tile', type=int, default=0,
                   help=_('region size in px for --local (default: automatic)'))
    a.add_argument('--bayer', default='auto', choices=['auto', 'RGGB', 'GRBG', 'GBRG', 'BGGR', 'Mono'],
                   help=_('Bayer pattern (auto: from the SER header or the ASIAir settings file, '
                          'otherwise RGGB)'))
    a.add_argument('--debayer', default='Bilinear')
    a.add_argument('-p', '--processes', type=int, default=0)
    a.add_argument('--no-defects', action='store_true', help=_('do not remove hot/cold pixels'))
    a.add_argument('--no-warp', action='store_true', help=_('global shift only (comparison)'))
    a.add_argument('-c', '--combine', action='store_true',
                   help=_('all videos as one recording (e.g. 4 GB parts), sorted by name'))
    a.add_argument('--rgb', action='store_true',
                   help=_('combine RGB: one video each through a red, green and blue filter (filter from the file name, otherwise in this order)'))
    a.add_argument('--ref-all', action='store_true',
                   help=_('with --combine: reference from all videos (default: first video only, with derotation the video with the best image quality)'))
    a.add_argument('-2', '--two-pass', action='store_true',
                   help=_('2nd pass with the reference from the warp corrected stack'))
    a.add_argument('--derot', default='off', choices=['off', 'Aus', 'Jupiter', 'Saturn', 'Mars'],
                   help=_('derotation (planet mode)'))
    a.add_argument('--axis', type=float, default=None, help=_('polar axis in degrees (otherwise automatic)'))
    a.add_argument('--sign', default='auto', choices=['auto', 'right', 'left', 'rechts', 'links'],
                   help=_('derotation: clouds move to the right / left in the image (otherwise automatic)'))
    a.add_argument('--tilt', type=float, default=None,
                   help=_('tilt of the axis towards Earth in degrees, > 0 = upper pole towards us (otherwise automatic from the ephemeris)'))
    a.add_argument('--no-moons', action='store_true', help=_('do not track moons'))
    a.add_argument('--impacts', action='store_true',
                   help=_('search all frames for impact flashes (planet: Jupiter / Saturn, Moon: night side)'))
    a.add_argument('--impact-sigma', type=float, default=7.0,
                   help=_('threshold for impact flashes in sigma (default 7)'))
    a.add_argument('--no-adc', action='store_true', help=_('no dispersion correction'))
    a.add_argument('--bin2', action='store_true',
                   help=_('2x2 binning of every frame (oversampled recordings, result half size)'))
    a.add_argument('--common-overlap', action='store_true',
                   help=_('keep only the area covered by all frames (like PSS)'))
    a.add_argument('--no-light-weight', action='store_true',
                   help=_('do not weight frames by their light (default: darker frames, e.g. behind thin clouds, count less)'))
    a.add_argument('--raw-sharpness', action='store_true',
                   help=_('rank by the sharpness including its noise part (before 0.18.7)'))
    a.add_argument('--fast', action='store_true', help=_('flow at quarter resolution'))
    a.add_argument('--dark', default='',
                   help=_('dark or bias: image, video or folder of images (averaged)'))
    a.add_argument('--dark-mode', default='offset', choices=['offset', 'dark'],
                   help=_('offset: subtract only the median of the dark (bias); dark: pixel by pixel'))
    a.add_argument('--flat', default='', help=_('flat: image, video or folder of images (averaged)'))
    a.add_argument('-o', '--outdir')
    a.add_argument('--lang', choices=['en', 'de', 'es'], help=_('language of the messages (default: system)'))
    o = a.parse_args(argv)
    jobs = [o.video] if o.rgb else [sorted(o.video)] if o.combine else o.video
    for v in jobs:
        p = Params(mode=o.mode, select_percent=o.select, local_selection=not o.no_local, tile=o.tile,
                   bayer=o.bayer, debayer=o.debayer, processes=o.processes,
                   flow_scale=4 if o.fast else 2, fix_defects=not o.no_defects,
                   flow_preset='none' if o.no_warp else 'medium',
                   two_pass=o.two_pass, ref_first_video=not o.ref_all,
                   dispersion=not o.no_adc, common_overlap=o.common_overlap, bin2=o.bin2, track_moons=not o.no_moons,
                   derotate=o.derot, derot_axis=o.axis, derot_sign={'auto': 0, 'right': 1, 'left': -1, 'rechts': 1, 'links': -1}[o.sign],
                   derot_tilt=o.tilt, impact_check=o.impacts, impact_sigma=o.impact_sigma,
                   calib_dark=o.dark, calib_flat=o.flat, calib_dark_mode=o.dark_mode,
                   light_weight=not o.no_light_weight, noise_free_rank=not o.raw_sharpness, rgb=o.rgb)
        last = {}

        def prog(stage, f):
            k = int(f * 10)
            if last.get(stage) != k:
                last[stage] = k
                print('  %s %d %%' % (stage, k * 10), file=sys.stderr)
        def log(line, file=None):
            f = file or sys.stdout
            col = log_colour(line) if f.isatty() else None
            if col is None:
                print(line, file=f)
            else:                                   # coloured in the terminal
                print('\033[1;%sm%s\033[0m' % (LOG_ANSI[col], line), file=f)
        try:
            if o.rgb:
                from .rgb import RgbStacker
                s = RgbStacker(v, p, progress=prog, log=log)
            else:
                s = Stacker(v, p, progress=prog, log=log)
            img = s.run()
        except (CalibrationError, VideoMismatch) as ex:
            log((_('ERROR: %s\n%s') % (ex, '')).rstrip(), sys.stderr)
            sys.exit(1)
        out = output_name(v, p, o.outdir, s.info.get('ref_video'), s.info.get('ref_time'))
        save_tiff16(out, img, s.video.bit_depth)
        print('->', out)
        if o.rgb:
            for f in s.save(out, s.video.bit_depth):
                print('->', f)
        if s.info.get('impact'):
            from .impact import save_report
            try:
                save_report(out, s.info['impact'], log=print, video=s.video)
            except Exception as ex:
                print(_('Impact report could not be saved: %s') % ex)


if __name__ == '__main__':
    main()
