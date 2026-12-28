# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""WarpStacker GUI (PyQt6 oder PyQt5)."""
import os
import sys
import time
import traceback
from types import SimpleNamespace

import numpy as np

try:
    from PyQt6 import QtCore, QtGui, QtWidgets
    QT6 = True
except ImportError:
    from PyQt5 import QtCore, QtGui, QtWidgets
    QT6 = False

from . import __version__
from .calibration import CalibrationError
from .engine import Params, Stacker, Cancelled, VideoMismatch, log_colour, save_tiff16
from .cli import output_name
from .video import open_video
from .rectime import recording_start
from . import i18n
from .i18n import _

Qt = QtCore.Qt
USER_ROLE = Qt.ItemDataRole.UserRole if QT6 else Qt.UserRole
DISPLAY_ROLE = Qt.ItemDataRole.DisplayRole if QT6 else Qt.DisplayRole
HORIZONTAL = Qt.Orientation.Horizontal if QT6 else Qt.Horizontal
USER_ROLE2 = int(getattr(USER_ROLE, 'value', USER_ROLE)) + 1     # frame size of a list entry
if QT6:
    ALIGN_CENTER = Qt.AlignmentFlag.AlignCenter
    KEEP_ASPECT = Qt.AspectRatioMode.KeepAspectRatio
    SMOOTH = Qt.TransformationMode.SmoothTransformation
    FMT_RGB = QtGui.QImage.Format.Format_RGB888
    FMT_GRAY = QtGui.QImage.Format.Format_Grayscale8
    HORIZONTAL = Qt.Orientation.Horizontal
    ANTIALIAS = QtGui.QPainter.RenderHint.Antialiasing
    DASH = Qt.PenStyle.DashLine
    NOPEN, NOBRUSH = Qt.PenStyle.NoPen, Qt.BrushStyle.NoBrush
    CAP_ROUND = Qt.PenCapStyle.RoundCap
else:
    ALIGN_CENTER = Qt.AlignCenter
    KEEP_ASPECT = Qt.KeepAspectRatio
    SMOOTH = Qt.SmoothTransformation
    FMT_RGB = QtGui.QImage.Format_RGB888
    FMT_GRAY = QtGui.QImage.Format_Grayscale8
    HORIZONTAL = Qt.Horizontal
    ANTIALIAS = QtGui.QPainter.Antialiasing
    DASH = Qt.DashLine
    NOPEN, NOBRUSH = Qt.NoPen, Qt.NoBrush
    CAP_ROUND = Qt.RoundCap

VIDEO_FILTER = 'Videos (*.avi *.AVI *.ser *.SER)'
VIDEO_EXT = ('.avi', '.ser')


def to_qimage(img):
    """float/uint image (BGR or mono) -> 8 bit QImage with a percentile stretch."""
    a = np.asarray(img, dtype=np.float32)
    lo, hi = np.percentile(a, 0.05), np.percentile(a, 99.95)
    a = np.clip((a - lo) * (255. / max(hi - lo, 1e-6)), 0, 255).astype(np.uint8)
    if a.ndim == 3:
        a = np.ascontiguousarray(a[..., ::-1])
        h, w, _u = a.shape
        q = QtGui.QImage(a.data, w, h, 3 * w, FMT_RGB)
    else:
        a = np.ascontiguousarray(a)
        h, w = a.shape
        q = QtGui.QImage(a.data, w, h, w, FMT_GRAY)
    return q.copy()


_INFO_CACHE = {}


def _quick_header(path):
    """(width, height, frames) from the first 64 KB of an AVI / SER file (no index scan)."""
    import struct
    with open(path, 'rb') as fh:
        head = fh.read(65536)
    if path.lower().endswith('.ser'):
        if len(head) < 42:
            return None
        w, h = struct.unpack_from('<ii', head, 26)
        n = struct.unpack_from('<i', head, 38)[0]
        return w, h, n
    k = head.find(b'avih')
    if k < 0 or len(head) < k + 48:
        return None
    n, = struct.unpack_from('<I', head, k + 8 + 16)
    w, h = struct.unpack_from('<II', head, k + 8 + 32)
    j = head.find(b'dmlh')                  # OpenDML: total frames over all RIFF parts
    if j >= 0 and len(head) >= j + 12:
        n = max(n, struct.unpack_from('<I', head, j + 8)[0])
    return w, h, n


def _video_info_cached(path):
    """'640 x 480, N Bilder' (header only), cached by path and modification time."""
    try:
        key = (path, os.path.getmtime(path))
    except OSError:
        return ''
    if key not in _INFO_CACHE:
        try:
            w, h, n = _quick_header(path)
            _INFO_CACHE[key] = _('%d x %d, %d frames') % (w, h, n) if n else '%d x %d' % (w, h)
        except Exception:
            _INFO_CACHE[key] = '?'
    return _INFO_CACHE[key]


class _SizeProxy(QtCore.QIdentityProxyModel):
    """File dialog model: the 'Type' column shows the frame size of AVI/SER files."""
    COL = 2

    def data(self, index, role=DISPLAY_ROLE):
        if index.isValid() and index.column() == self.COL and role == DISPLAY_ROLE:
            src = self.sourceModel()
            si = self.mapToSource(index)
            path = src.filePath(si) if hasattr(src, 'filePath') else ''
            if path.lower().endswith(VIDEO_EXT) and not src.isDir(si):
                return _video_info_cached(path)
        return super().data(index, role)

    def headerData(self, section, orientation, role=DISPLAY_ROLE):
        if section == self.COL and role == DISPLAY_ROLE and orientation == HORIZONTAL:
            return _('Frame size')
        return super().headerData(section, orientation, role)


class WheelGuard(QtCore.QObject):
    """Mouse wheel over a number field / drop-down list in the scrolling settings panel scrolls
    the panel instead of silently changing the setting (e.g. 'Tilt towards Earth' left
    'automatic'). The wheel changes a value only after the field was clicked."""

    def __init__(self, parent, scrollbar):
        super().__init__(parent)
        self.scrollbar = scrollbar

    def eventFilter(self, obj, ev):
        if ev.type() == (QtCore.QEvent.Type.Wheel if QT6 else QtCore.QEvent.Wheel) \
                and not obj.hasFocus():
            QtCore.QCoreApplication.sendEvent(self.scrollbar, ev)
            return True
        return False


class ImageView(QtWidgets.QLabel):
    def __init__(self, text=''):
        super().__init__(text)
        self.setAlignment(ALIGN_CENTER)
        self.setMinimumSize(200, 150)
        self._pix = None
        self.setStyleSheet('background:#111; color:#888')

    def set_image(self, img):
        self._pix = QtGui.QPixmap.fromImage(to_qimage(img))
        self._geom = None
        self._update()

    def set_geometry(self, geom, label='', rot=None, cm=None):
        """Overlay: planet outline, polar axis and a 15° grid (geom in image pixel coords).
        rot: +1 / -1 = direction of rotation along +e / -e (arrow), None = unknown.
        cm: (system, longitude) of the central meridian or None."""
        self._geom = geom
        self._geom_label = label
        self._geom_rot = rot
        self._geom_cm = cm
        self._update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._update()

    def _update(self):
        if self._pix is None:
            return
        pm = self._pix.scaled(self.size(), KEEP_ASPECT, SMOOTH)
        g = getattr(self, '_geom', None)
        if g is not None:
            s = pm.width() / self._pix.width()
            draw_geometry(pm, g, s, getattr(self, '_geom_label', ''), getattr(self, '_geom_rot', None),
                          getattr(self, '_geom_cm', None))
        self.setPixmap(pm)


def draw_geometry(pm, g, s, label='', rot=None, cm=None):
    """Draw outline, grid (every 15°) and polar axis of the planet onto pixmap pm (scale s).
    The grid follows the tilt of the axis towards the observer (hidden parts left out).
    rot = +1 / -1: arrow along the equator in the direction in which the clouds move.
    cm = (system, central meridian longitude in deg): with rot known the meridians are drawn at
    multiples of 15° of that system, longitude 0° thick and labelled, every 30° labelled."""
    import math
    p = QtGui.QPainter(pm)
    p.setRenderHint(ANTIALIAS)
    r = math.radians

    def line(pts3):
        seg = []
        for lat, lon in pts3:
            x, y, z = g.project(math.cos(lat) * math.sin(lon), math.sin(lat),
                                math.cos(lat) * math.cos(lon))
            if z >= 0:
                seg.append(QtCore.QPointF(x * s, y * s))
            elif seg:
                if len(seg) > 1:
                    p.drawPolyline(QtGui.QPolygonF(seg))
                seg = []
        if len(seg) > 1:
            p.drawPolyline(QtGui.QPolygonF(seg))
    p.setPen(QtGui.QPen(QtGui.QColor(80, 220, 255, 150), 1))
    for lat in range(-75, 90, 15):
        line([(r(lat), r(l)) for l in range(-180, 181, 3)])
    # meridians: with known central meridian and direction of rotation at the longitudes of the
    # planet's system (west longitude L lies at grid angle rot * (CM - L): the clouds move
    # towards the west limb), otherwise relative to the centre
    absolute = bool(cm) and bool(rot)
    mer = [(rot * (cm[1] - L), L) for L in range(0, 360, 15)] if absolute else \
        [(lon, None) for lon in range(-180, 180, 15)]
    for lon, _L in mer:
        line([(r(b), r(lon)) for b in range(-90, 91, 3)])
    if absolute:
        p.setPen(QtGui.QPen(QtGui.QColor(120, 255, 140, 240), 3))
        line([(r(b), r(rot * cm[1])) for b in range(-90, 91, 2)])
        fm = p.fontMetrics()
        for lon, L in mer:
            if L % 30:
                continue
            d = (lon + 180.) % 360. - 180.
            if abs(d) > 80:                       # hidden or too close to the limb to read
                continue
            # label just above the equator crossing (the meridians meet at the poles)
            x, y, z = g.project(math.sin(r(d)), 0., math.cos(r(d)))
            nx, ny, _z = g.project(0., 1., 0.)
            ux, uy = nx - g.cx, ny - g.cy
            Ln = max(math.hypot(ux, uy), 1e-6)
            up = -1. if uy / Ln > 0 else 1.         # towards the upper pole in the image
            txt = '%d° (%s)' % (L, cm[0]) if (L == 0 and cm[0]) else '%d°' % L
            w = fm.horizontalAdvance(txt) if hasattr(fm, 'horizontalAdvance') else fm.width(txt)
            tx = x * s + up * 9 * ux / Ln
            ty = y * s + up * 9 * uy / Ln
            pt = QtCore.QPointF(tx - w / 2, ty)
            p.setPen(QtGui.QColor(0, 0, 0, 200))
            for ox, oy in ((1, 1), (-1, -1), (1, -1), (-1, 1)):
                p.drawText(pt + QtCore.QPointF(ox, oy), txt)
            p.setPen(QtGui.QColor(120, 255, 140) if L == 0 else QtGui.QColor(160, 235, 255))
            p.drawText(pt, txt)
    # equator a bit stronger
    p.setPen(QtGui.QPen(QtGui.QColor(80, 220, 255, 230), 1.5))
    line([(0., r(l)) for l in range(-180, 181, 3)])
    # outline (limb): ellipse with semi axes re and the apparent polar radius
    p.setPen(QtGui.QPen(QtGui.QColor(255, 220, 60, 220), 1.5))
    p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(
        (g.cx + math.cos(t) * g.re * g.e[0] + math.sin(t) * g.ra * g.a[0]) * s,
        (g.cy + math.cos(t) * g.re * g.e[1] + math.sin(t) * g.ra * g.a[1]) * s)
        for t in [k * math.pi / 60 for k in range(121)]]))
    # polar axis through the poles, extended beyond the limb
    p.setPen(QtGui.QPen(QtGui.QColor(255, 80, 80, 230), 2))
    n = g.project(0., 1., 0.)
    sp = g.project(0., -1., 0.)
    dx, dy = n[0] - g.cx, n[1] - g.cy
    L = 1.25 * g.ra / max(math.hypot(dx, dy), 1e-6)
    p.drawLine(QtCore.QPointF((g.cx - L * dx) * s, (g.cy - L * dy) * s),
               QtCore.QPointF((g.cx + L * dx) * s, (g.cy + L * dy) * s))
    # mark the visible pole
    p.setBrush(QtGui.QColor(255, 80, 80))
    for q in (n, sp):
        if q[2] > 0.02 * g.re:
            p.drawEllipse(QtCore.QPointF(q[0] * s, q[1] * s), 4, 4)
    p.setBrush(NOBRUSH)
    if rot:
        # direction of rotation: arrow on the front side along the equator (as the clouds move)
        lons = [r(l) for l in range(-50, 51, 2)]
        if rot < 0:
            lons = lons[::-1]
        pts = []
        for lon in lons:
            x, y, z = g.project(math.sin(lon), 0., math.cos(lon))
            pts.append(QtCore.QPointF(x * s, y * s))
        col = QtGui.QColor(255, 150, 30, 240)
        pen = QtGui.QPen(col, 3)
        pen.setCapStyle(CAP_ROUND)
        p.setPen(pen)
        p.drawPolyline(QtGui.QPolygonF(pts))
        tip, prev = pts[-1], pts[-4]
        ang = math.atan2(tip.y() - prev.y(), tip.x() - prev.x())
        hl = max(10., 0.12 * g.re * s)
        head = [tip] + [QtCore.QPointF(tip.x() - hl * math.cos(ang + d),
                                       tip.y() - hl * math.sin(ang + d)) for d in (0.45, -0.45)]
        p.setBrush(col)
        p.setPen(QtGui.QPen(col, 1))
        p.drawPolygon(QtGui.QPolygonF([head[1], head[0], head[2]]))
        p.setBrush(NOBRUSH)
    if label:
        p.setPen(QtGui.QColor(255, 220, 60))
        for k, ln in enumerate(label.split('\n')):
            p.drawText(8, 18 + 16 * k, ln)
    p.end()


def derotation_dir_word(geom, user):
    """'to the right' / 'to the left' (horizontal axis: 'downwards' / 'upwards') for user sign."""
    ev = geom.e
    if abs(ev[0]) >= abs(ev[1]):
        return _('to the right') if user > 0 else _('to the left')
    return _('downwards') if user > 0 else _('upwards')


class Plot(QtWidgets.QWidget):
    """Tiny plot widget: ranking curve or shift scatter (no matplotlib needed)."""

    def __init__(self, kind):
        super().__init__()
        self.kind = kind
        self.data = None
        self.setMinimumSize(200, 150)

    def set_data(self, **d):
        self.data = d
        self.update()

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        p.setRenderHint(ANTIALIAS)
        p.fillRect(self.rect(), QtGui.QColor('#111'))
        if not self.data:
            p.setPen(QtGui.QColor('#888'))
            p.drawText(self.rect(), int(ALIGN_CENTER), _('no data yet'))
            return
        m = 36
        w, h = self.width() - 2 * m, self.height() - 2 * m
        p.setPen(QtGui.QColor('#555'))
        p.drawRect(m, m, w, h)
        if self.kind == 'rank':
            qa = self.data['quality']
            q = np.sort(qa)[::-1]
            n_sel = self.data['n_stack']
            qmax = q.max() + 1e-12
            thr = q[min(n_sel, len(q)) - 1] / qmax if len(q) else 0.
            h1 = int(h * 0.45)                    # top: sorted curve, bottom: over time
            p.drawRect(m, m + h1 + m, w, h - h1 - m)
            xs = m + np.arange(len(q)) * w / max(len(q) - 1, 1)
            ys = m + h1 - q / qmax * h1
            pts = [QtCore.QPointF(float(x), float(y)) for x, y in zip(xs, ys)]
            p.setPen(QtGui.QPen(QtGui.QColor('#4fc3f7'), 1.5))
            p.drawPolyline(QtGui.QPolygonF(pts))
            xsel = m + n_sel * w / max(len(q) - 1, 1)
            p.setPen(QtGui.QPen(QtGui.QColor('#ffb74d'), 1, DASH))
            p.drawLine(QtCore.QPointF(xsel, m), QtCore.QPointF(xsel, m + h1))
            p.setPen(QtGui.QColor('#ccc'))
            p.drawText(m + 4, m - 8, _('Sharpness (sorted, brightness normalised, noise removed), stacked: %s')
                       % self.data['label'])
            p.drawText(m - 14, m + h1 + 4, '0')
            # quality over time (frame index), min..max scaled
            idx = self.data.get('index')
            if idx is not None and len(qa):
                y0, hh2 = m + h1 + m, h - h1 - m
                lo, hi = float(qa.min()), float(qa.max()) + 1e-12
                n_all = max(int(self.data.get('n_frames', idx.max() + 1)) - 1, 1)
                px = m + idx * w / n_all
                py = y0 + hh2 - (qa - lo) / (hi - lo) * hh2
                sel = qa / qmax >= thr
                for mask, col in ((~sel, '#4fc3f7'), (sel, '#ffb74d')):
                    p.setPen(NOPEN)
                    p.setBrush(QtGui.QColor(col))
                    for x, y in zip(px[mask], py[mask]):
                        p.drawEllipse(QtCore.QPointF(float(x), float(y)), 1.3, 1.3)
                p.setBrush(NOBRUSH)
                p.setPen(QtGui.QColor('#ccc'))
                tr = float(self.data.get('trend', 0.))
                p.drawText(m + 4, y0 - 8, _('Sharpness over time (orange = best %d), end against start: %+.0f %%') % (n_sel, -tr + 0.))
                p.drawText(m, y0 + hh2 + 16, _('frame 0'))
                p.drawText(m + w - 60, y0 + hh2 + 16, str(n_all + 1))
        else:
            dx, dy, ok = self.data['dx'], self.data['dy'], np.asarray(self.data['ok'])
            gust = self.data.get('gust')
            gust = np.zeros(len(ok), bool) if gust is None else np.asarray(gust)
            # centre = typical position of the used frames (not the sharpest frame, which can lie
            # off when it was taken during a wind gust)
            if ok.any():
                dx = dx - float(np.median(dx[ok]))
                dy = dy - float(np.median(dy[ok]))
            r = max(float(np.abs(np.r_[dx, dy]).max()), 5.) * 1.1
            cx, cy = m + w / 2, m + h / 2
            sc = min(w, h) / (2 * r)
            p.setPen(QtGui.QColor('#444'))
            p.drawLine(QtCore.QPointF(cx, m), QtCore.QPointF(cx, m + h))
            p.drawLine(QtCore.QPointF(m, cy), QtCore.QPointF(m + w, cy))
            for mask, col in ((ok, '#81c784'), (~ok & ~gust, '#e57373'), (gust, '#ffb74d')):
                p.setPen(QtGui.QColor(col))
                p.setBrush(QtGui.QColor(col))
                for x, y in zip(dx[mask], dy[mask]):
                    p.drawEllipse(QtCore.QPointF(cx + x * sc, cy + y * sc), 2, 2)
            p.setPen(QtGui.QColor('#ccc'))
            p.drawText(m + 4, m - 8, _('Frame offset (pixels), ±%.0f px; red = rejected, orange = wind gust') % r)
        p.end()


class Worker(QtCore.QObject):
    progress = QtCore.pyqtSignal(str, float)
    log = QtCore.pyqtSignal(str)
    stacked = QtCore.pyqtSignal(object, object, object, str)     # img, ref, info, outfile
    note = QtCore.pyqtSignal(str, object)                         # intermediate result (key, value)
    finished = QtCore.pyqtSignal()

    def __init__(self, jobs):
        super().__init__()
        self.jobs = jobs
        self.job = (0, len(jobs))         # (current job 1.., number of jobs) for the status line
        self.stacker = None
        self.stop = False

    def run(self):
        for k, (path, params, outdir) in enumerate(self.jobs):
            if self.stop:
                break
            self.job = (k + 1, len(self.jobs))
            try:
                self.log.emit('WarpStacker %s — %s' % (__version__, ' + '.join(path) if isinstance(path, list) else path))
                cls = Stacker
                if params.rgb:
                    from .rgb import RgbStacker as cls
                self.stacker = cls(path, params, progress=self.progress.emit,
                                   log=self.log.emit, notify=self.note.emit)
                if self.stop:
                    raise Cancelled()
                img = self.stacker.run()
                out = output_name(path, params, outdir, self.stacker.info.get('ref_video'),
                                  self.stacker.info.get('ref_time'))
                save_tiff16(out, img, self.stacker.video.bit_depth)
                self.log.emit(_('Saved: %s') % out)
                if params.rgb:
                    for f in self.stacker.save(out, self.stacker.video.bit_depth):
                        self.log.emit(_('Saved: %s') % f)
                if self.stacker.info.get('impact'):
                    from .impact import save_report
                    try:
                        save_report(out, self.stacker.info['impact'], log=self.log.emit,
                                    video=self.stacker.video)
                    except Exception as ex:
                        self.log.emit(_('Impact report could not be saved: %s') % ex)
                self.stacked.emit(img, self.stacker.reference, self.stacker.info, out)
            except Cancelled:
                self.log.emit(_('Cancelled.'))
                break
            except (CalibrationError, VideoMismatch) as ex:
                self.log.emit(_('ERROR: %s\n%s') % (ex, ''))
            except Exception as ex:
                self.log.emit(_('ERROR: %s\n%s') % (ex, traceback.format_exc()))
        self.finished.emit()

    def cancel(self):
        self.stop = True
        if self.stacker is not None:
            self.stacker.cancel()


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.title = 'WarpStacker %s' % __version__
        self.setWindowTitle(self.title)
        self.settings = QtCore.QSettings('WarpStacker', 'WarpStacker')
        if not self.settings.allKeys():
            # renamed from WarpStack: take over the old settings once
            old_s = QtCore.QSettings('WarpStack', 'WarpStack')
            for key in old_s.allKeys():
                self.settings.setValue(key, old_s.value(key))
        self.thread = None
        self.worker = None

        # --- left: files + parameters
        self.files = QtWidgets.QListWidget()
        self.files.setAcceptDrops(True)
        self.files.currentRowChanged.connect(self.show_first_frame)
        b_add = QtWidgets.QPushButton(_('Add videos…'))
        b_add.clicked.connect(self.add_files)
        b_dir = QtWidgets.QPushButton(_('Add image folder…'))
        b_dir.setToolTip(_('A folder of single images (TIFF, PNG, FITS, DNG, CR2, CR3, ...) is\n'
                           'stacked like one video. Other formats: reader plug-ins in the\n'
                           'folder "plugins" (see plugins/README.txt).'))
        b_dir.clicked.connect(self.add_folder)
        b_del = QtWidgets.QPushButton(_('Remove'))
        b_del.clicked.connect(self.remove_file)

        self.mode = QtWidgets.QComboBox()
        self.mode.addItems([_('Planet'), _('Moon / surface')])
        self.bayer = QtWidgets.QComboBox()
        self.bayer.addItems([_('automatic'), 'RGGB', 'GRBG', 'GBRG', 'BGGR', 'Mono'])
        self.bayer.setToolTip(_('automatic: from the SER file header or the ASIAir settings file '
                                '(video.avi.txt), otherwise RGGB'))
        self.debayer = QtWidgets.QComboBox()
        self.debayer.addItems(['Bilinear', 'Edge aware', 'VNG'])
        self.pct = QtWidgets.QDoubleSpinBox()
        self.pct.setRange(1, 100)
        self.pct.setDecimals(0)
        self.pct.setSuffix(' %')
        self.local = QtWidgets.QCheckBox(_('Select best frames per image region'))
        self.norm = QtWidgets.QCheckBox(_('Normalise brightness'))
        self.lightw = QtWidgets.QCheckBox(_('Weight frames by light (clouds)'))
        self.lightw.setToolTip(_('Frames dimmed by thin clouds or haze carry less light and are noisier;\nthey count less in the stack (weight proportional to their light).\nUseful with passing cirrus. The ranking itself is never affected by brightness.'))
        self.defects = QtWidgets.QCheckBox(_('Remove hot/cold pixels'))
        self.adc = QtWidgets.QCheckBox(_('Correct atmospheric dispersion'))
        self.overlap_all = QtWidgets.QCheckBox(_('Only common overlap (like PSS)'))
        self.overlap_all.setToolTip(_('Keeps only the part of the image that ALL frames cover (no thin edges\n'
                                      'from few frames). With strong drift much of the field is lost.\n'
                                      'Replaces "Crop edges below". Planet mode never cuts the planet.'))
        self.overlap_all.toggled.connect(lambda on: self.coverage.setEnabled(not on))
        self.moons = QtWidgets.QCheckBox(_('Track moons (planet)'))
        self.moons.setToolTip(_('Moons outside the planet\'s disk, and with derotation "Jupiter" also moons and their\n'
                                'shadows in front of the disk (ephemeris).'))
        self.impacts = QtWidgets.QCheckBox(_('Search for impact flashes'))
        self.impacts.setToolTip(_('Checks ALL frames for short point-like flashes: planet mode on '
                                  'Jupiter / Saturn, Moon mode on the night side (earthshine).\n'
                                  'Result in the log and in the folder "Impacts" next to the stack '
                                  '(report, time curves, video clips).'))
        self.derot = QtWidgets.QComboBox()
        self.derot.addItems([_('Off'), 'Jupiter', 'Saturn', 'Mars'])
        self.derot.setToolTip(_('Rotate the planet in every frame back to the time of the reference\n(time from file names / frame rate / SER time stamps)'))
        self.axis = QtWidgets.QDoubleSpinBox()
        self.axis.setRange(-91, 90)
        self.axis.setDecimals(1)
        self.axis.setSuffix(' °')
        self.axis.setSpecialValueText(_('automatic'))
        self.axis.setToolTip(_('Direction of the polar axis in the image (0° = horizontal, 90° = vertical).\nautomatic: from the direction of the belts.'))
        self.dsign = QtWidgets.QComboBox()
        self.dsign.addItems([_('automatic'), _('Clouds move to the right'), _('Clouds move to the left')])
        self.dsign.setToolTip(_('In which direction do the cloud features move in the video (as\nWarpStacker shows the image)? automatic: comparison of early and\nlate frames. Rule of thumb without a mirror (no star diagonal):\nnorth up -> to the right, south up -> to the left.\nA star diagonal reverses this. Jupiter: the GRS lies in the south.'))
        self.tilt = QtWidgets.QDoubleSpinBox()
        self.tilt.setRange(-31, 30)
        self.tilt.setDecimals(1)
        self.tilt.setSuffix(' °')
        self.tilt.setSpecialValueText(_('automatic'))
        self.tilt.setToolTip(_('Tilt of the polar axis towards Earth (planetocentric latitude of Earth).\n> 0: the upper pole in the image is tilted towards us.\nautomatic: amount from the built-in ephemeris (date from the\nfile name), which pole faces us is tested while stacking.'))
        self.combine = QtWidgets.QCheckBox(_('All videos as one recording (4 GB parts)'))
        self.combine.setToolTip(_('The videos are sorted by name and stacked together.\nThe reference comes from one video only (rotation).'))
        self.rgb = QtWidgets.QCheckBox(_('Combine RGB (red, green, blue filter)'))
        self.rgb.setToolTip(_('For recordings through three filters: every colour is stacked on its own, with\n'
                              'derotation all three are rotated to the same time, the middle of the series.\n'
                              'Saves the colour image and the three single stacks.\n'
                              'Filter from the file name (R, G, B, red, green, blue), otherwise\n'
                              'the order in the list: red, green, blue.'))
        self.rgb_info = QtWidgets.QLabel()
        self.rgb_info.setWordWrap(True)
        self.rgb_info.hide()
        self.rgb.toggled.connect(lambda on: self.combine.setEnabled(not on))
        self.bin2 = QtWidgets.QCheckBox(_('Binning 2x2 (oversampled recordings)'))
        self.bin2.setToolTip(_('Every 2x2 pixels become one pixel (mean), result half size.\nFor recordings finer than the optics can resolve, e.g. mono camera\nwith IR filter at long focal length: no detail lost, 4x faster, less noise.\nColour cameras: one colour pixel per Bayer cell.'))
        self.two_pass = QtWidgets.QCheckBox(_('Two passes (reference from the warp stack)'))
        self.two_pass.setToolTip(_('Pass 1 stacks against the reference from the best frames.\nPass 2 takes the warp corrected result as the new\nreference and stacks all frames again.'))
        # Warp accuracy, region size and the number of processes are no longer user settings
        # (0.15.0): fixed at the finest setting or chosen automatically
        self.overlap = QtWidgets.QSpinBox()
        self.overlap.setRange(10, 100)
        self.overlap.setSuffix(' %')
        self.overlap.setToolTip(_('Frames that share less than this fraction with the reference\n(planet at the frame edge, gust of wind) are rejected.'))
        self.coverage = QtWidgets.QSpinBox()
        self.coverage.setRange(10, 100)
        self.coverage.setSuffix(' %')
        self.coverage.setToolTip(_('Image edges covered by fewer than this fraction of the frames\nare cropped. In planet mode the crop never cuts into the planet.'))
        self.outdir = QtWidgets.QLineEdit()
        self.outdir.setPlaceholderText(_('next to the video'))
        b_out = QtWidgets.QPushButton('…')
        b_out.setMaximumWidth(30)
        b_out.clicked.connect(self.choose_outdir)
        od = QtWidgets.QHBoxLayout()
        od.addWidget(self.outdir)
        od.addWidget(b_out)
        # calibration: dark / bias and flat (image, video or folder)
        self.cal_dark = QtWidgets.QLineEdit()
        self.cal_flat = QtWidgets.QLineEdit()
        cal_rows = []
        for le, tip in ((self.cal_dark, _('Dark or bias: one image (TIFF, FITS, ...), a video or a folder\n'
                                          'of images (averaged). Same camera settings as the frames.')),
                        (self.cal_flat, _('Flat: one image, a video or a folder of images (averaged).\n'
                                          'Corrects dust shadows and vignetting.'))):
            le.setPlaceholderText(_('none'))
            le.setToolTip(tip)
            le.setClearButtonEnabled(True)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(le)
            for icon, folder in ((QtWidgets.QStyle.StandardPixmap.SP_FileIcon if QT6
                                  else QtWidgets.QStyle.SP_FileIcon, False),
                                 (QtWidgets.QStyle.StandardPixmap.SP_DirIcon if QT6
                                  else QtWidgets.QStyle.SP_DirIcon, True)):
                b = QtWidgets.QToolButton()
                b.setIcon(self.style().standardIcon(icon))
                b.setToolTip(_('Choose a folder') if folder else _('Choose a file'))
                b.clicked.connect(lambda checked=False, e=le, f=folder: self._choose_calib(e, f))
                row.addWidget(b)
            cal_rows.append(row)
        self.cal_mode = QtWidgets.QComboBox()
        self.cal_mode.addItems([_('offset only (bias)'), _('whole dark, pixel by pixel')])
        self.cal_mode.setToolTip(_('Offset only: one number, the median of the dark / bias, is subtracted\n'
                                   '(enough for short exposures). Whole dark: subtracted pixel by pixel\n'
                                   '(also thermal signal and hot pixels of long exposures).\n'
                                   'The dark is subtracted from the frames and from the flat.'))

        form = QtWidgets.QFormLayout()
        form.addRow(_('Mode'), self.mode)
        form.addRow(_('Bayer pattern'), self.bayer)
        form.addRow(_('Debayering'), self.debayer)
        form.addRow(_('Best frames'), self.pct)
        form.addRow(self.local)
        form.addRow(self.norm)
        form.addRow(self.lightw)
        form.addRow(self.defects)
        form.addRow(self.adc)
        form.addRow(self.moons)
        form.addRow(self.impacts)
        form.addRow(_('Derotation'), self.derot)
        form.addRow(_('Polar axis'), self.axis)
        form.addRow(_('Direction'), self.dsign)
        form.addRow(_('Tilt towards Earth'), self.tilt)
        form.addRow(self.combine)
        form.addRow(self.rgb)
        form.addRow(self.rgb_info)
        form.addRow(self.bin2)
        form.addRow(self.two_pass)
        form.addRow(self.overlap_all)
        form.addRow(_('Minimum overlap'), self.overlap)
        form.addRow(_('Crop edges below'), self.coverage)
        form.addRow(_('Dark / bias'), cal_rows[0])
        form.addRow(_('Subtract'), self.cal_mode)
        form.addRow(_('Flat'), cal_rows[1])
        form.addRow(_('Output folder'), od)
        form.setVerticalSpacing(3)
        for cb in (self.mode, self.bayer, self.debayer, self.derot, self.dsign, self.cal_mode):
            cb.setSizeAdjustPolicy(
                QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon if QT6
                else QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(14)
        box = QtWidgets.QGroupBox(_('Settings'))
        box.setLayout(form)

        self.b_start = QtWidgets.QPushButton(_('Stack'))
        self.b_start.setStyleSheet('font-weight:bold; padding:6px')
        self.b_start.clicked.connect(self.start)
        self.b_stop = QtWidgets.QPushButton(_('Cancel'))
        self.b_stop.setEnabled(False)
        self.b_stop.clicked.connect(self.cancel)
        self.stage = QtWidgets.QLabel(_('ready'))
        self.bar = QtWidgets.QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)

        left = QtWidgets.QVBoxLayout()
        left.addWidget(QtWidgets.QLabel(_('Videos (drag & drop works too):')))
        self.files.setMinimumHeight(60)
        self.files.setMaximumHeight(110)
        left.addWidget(self.files, 0)
        fb = QtWidgets.QHBoxLayout()
        fb.addWidget(b_add)
        fb.addWidget(b_dir)
        fb.addWidget(b_del)
        left.addLayout(fb)
        # settings in a scroll area: on small screens (or with a panel at the bottom) the start
        # button and the progress bar below stay visible, the settings scroll instead
        scroll = QtWidgets.QScrollArea()
        scroll.setWidget(box)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame if QT6 else QtWidgets.QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff if QT6
                                            else Qt.ScrollBarAlwaysOff)
        scroll.setMinimumHeight(120)
        box.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred if QT6 else
                          QtWidgets.QSizePolicy.Preferred,
                          QtWidgets.QSizePolicy.Policy.Minimum if QT6 else
                          QtWidgets.QSizePolicy.Minimum)
        scroll.setMinimumWidth(box.minimumSizeHint().width()
                               + scroll.verticalScrollBar().sizeHint().width() + 4)
        self._settings_scroll = scroll
        self._wheel_guard = WheelGuard(self, scroll.verticalScrollBar())
        for w in box.findChildren((QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox)):
            w.setFocusPolicy(Qt.FocusPolicy.StrongFocus if QT6 else Qt.StrongFocus)
            w.installEventFilter(self._wheel_guard)
        left.addWidget(scroll, 4)
        sb = QtWidgets.QHBoxLayout()
        sb.addWidget(self.b_start)
        sb.addWidget(self.b_stop)
        left.addLayout(sb)
        left.addWidget(self.stage)
        left.addWidget(self.bar)
        lw = QtWidgets.QWidget()
        lw.setLayout(left)
        lw.setMaximumWidth(500)

        # --- right: previews + log
        self.tabs = QtWidgets.QTabWidget()
        self.v_frame = ImageView(_('Choose a video'))
        self.v_ref = ImageView(_('The reference appears during stacking'))
        self.v_result = ImageView(_('The result appears during stacking (with two passes already after pass 1)'))
        self.p_rank = Plot('rank')
        self.p_shift = Plot('shift')
        self.tabs.addTab(self.v_frame, _('Frame'))
        self.tabs.addTab(self.v_ref, _('Reference'))
        self.tabs.addTab(self.v_result, _('Result'))
        self.tabs.addTab(self.p_rank, _('Ranking'))
        self.tabs.addTab(self.p_shift, _('Alignment'))
        self.about = QtWidgets.QTextBrowser()
        self.about.setOpenLinks(False)
        self.about.anchorClicked.connect(self._open_about_link)
        from . import about
        self.about.setHtml(about.html(__version__))
        self.tabs.addTab(self.about, '?')
        self.logw = QtWidgets.QPlainTextEdit()
        self.logw.setReadOnly(True)
        self.logw.setMaximumBlockCount(5000)
        split = QtWidgets.QSplitter(Qt.Orientation.Vertical if QT6 else Qt.Vertical)
        split.addWidget(self.tabs)
        split.addWidget(self.logw)
        split.setSizes([600, 160])

        main = QtWidgets.QSplitter(HORIZONTAL)
        main.addWidget(lw)
        main.addWidget(split)
        main.setSizes([360, 900])
        self.setCentralWidget(main)
        # never larger than the free screen area (without task bars / panels)
        scr = QtWidgets.QApplication.primaryScreen()
        if scr is not None:
            ag = scr.availableGeometry()
            self.resize(min(1300, ag.width() - 20), min(820, ag.height() - 40))
        else:
            self.resize(1300, 820)
        self.setAcceptDrops(True)
        self.load_settings()
        self._build_menu()
        for wdg in (self.derot, self.mode, self.bayer, self.dsign):
            wdg.currentIndexChanged.connect(lambda *_: self._frame_overlay())
        self.axis.valueChanged.connect(lambda *_: self._frame_overlay())
        self.tilt.valueChanged.connect(lambda *_: self._frame_overlay())
        self.rgb.toggled.connect(lambda *_: self._show_filters())

    # ---- settings
    def load_settings(self):
        s = self.settings
        self.mode.setCurrentIndex(int(s.value('mode', 0)))
        b = s.value('bayer', 'auto')
        if b == 'auto':
            self.bayer.setCurrentIndex(0)
        else:
            self.bayer.setCurrentText(b)
        self.debayer.setCurrentText(s.value('debayer', 'Bilinear'))
        self.pct.setValue(float(s.value('pct', 50)))
        self.local.setChecked(s.value('local', 'true') in (True, 'true'))
        self.norm.setChecked(s.value('norm', 'true') in (True, 'true'))
        self.lightw.setChecked(s.value('light_weight', 'true') in (True, 'true'))
        self.defects.setChecked(s.value('defects', 'true') in (True, 'true'))
        self.combine.setChecked(s.value('combine', 'false') in (True, 'true'))
        self.rgb.setChecked(s.value('rgb', 'false') in (True, 'true'))
        self.adc.setChecked(s.value('adc', 'true') in (True, 'true'))
        self.overlap_all.setChecked(s.value('common_overlap', 'false') in (True, 'true'))
        self.coverage.setEnabled(not self.overlap_all.isChecked())
        self.moons.setChecked(s.value('moons', 'true') in (True, 'true'))
        self.impacts.setChecked(s.value('impacts', 'false') in (True, 'true'))
        dr = s.value('derot', 'off')
        self.derot.setCurrentIndex(('Jupiter', 'Saturn', 'Mars').index(dr) + 1
                                   if dr in ('Jupiter', 'Saturn', 'Mars') else 0)
        self.axis.setValue(float(s.value('axis', -91)))
        self.dsign.setCurrentIndex(int(s.value('dsign', 0)))
        self.tilt.setValue(float(s.value('tilt', -31)))
        self.two_pass.setChecked(s.value('two_pass', 'false') in (True, 'true'))
        self.bin2.setChecked(s.value('bin2', 'false') in (True, 'true'))
        self.outdir.setText(s.value('outdir', ''))
        self.overlap.setValue(int(s.value('overlap', 60)))
        self.coverage.setValue(int(s.value('coverage', 70)))
        self.cal_dark.setText(s.value('cal_dark', ''))
        self.cal_flat.setText(s.value('cal_flat', ''))
        self.cal_mode.setCurrentIndex(1 if s.value('cal_mode', 'offset') == 'dark' else 0)

    def save_settings(self):
        s = self.settings
        s.setValue('mode', self.mode.currentIndex())
        s.setValue('bayer', self._bayer_value())
        s.setValue('debayer', self.debayer.currentText())
        s.setValue('pct', self.pct.value())
        s.setValue('local', self.local.isChecked())
        s.setValue('norm', self.norm.isChecked())
        s.setValue('light_weight', self.lightw.isChecked())
        s.setValue('defects', self.defects.isChecked())
        s.setValue('combine', self.combine.isChecked())
        s.setValue('rgb', self.rgb.isChecked())
        s.setValue('adc', self.adc.isChecked())
        s.setValue('common_overlap', self.overlap_all.isChecked())
        s.setValue('moons', self.moons.isChecked())
        s.setValue('impacts', self.impacts.isChecked())
        s.setValue('derot', ('off', 'Jupiter', 'Saturn', 'Mars')[self.derot.currentIndex()])
        s.setValue('axis', self.axis.value())
        s.setValue('dsign', self.dsign.currentIndex())
        s.setValue('tilt', self.tilt.value())
        s.setValue('two_pass', self.two_pass.isChecked())
        s.setValue('bin2', self.bin2.isChecked())
        s.setValue('outdir', self.outdir.text())
        s.setValue('overlap', self.overlap.value())
        s.setValue('coverage', self.coverage.value())
        s.setValue('cal_dark', self.cal_dark.text().strip())
        s.setValue('cal_flat', self.cal_flat.text().strip())
        s.setValue('cal_mode', 'dark' if self.cal_mode.currentIndex() == 1 else 'offset')

    def _bayer_value(self):
        return 'auto' if self.bayer.currentIndex() == 0 else self.bayer.currentText()

    def params(self):
        return Params(mode='planet' if self.mode.currentIndex() == 0 else 'surface',
                      bayer=self._bayer_value(), debayer=self.debayer.currentText(),
                      select_percent=self.pct.value(), local_selection=self.local.isChecked(),
                      normalize=self.norm.isChecked(), light_weight=self.lightw.isChecked(),
                      min_overlap=self.overlap.value() / 100.,
                      min_coverage=self.coverage.value() / 100.,
                      fix_defects=self.defects.isChecked(),
                      two_pass=self.two_pass.isChecked(), dispersion=self.adc.isChecked(),
                      common_overlap=self.overlap_all.isChecked(), bin2=self.bin2.isChecked(),
                      rgb=self.rgb.isChecked(),
                      track_moons=self.moons.isChecked(),
                      impact_check=self.impacts.isChecked(),
                      derotate=('off', 'Jupiter', 'Saturn', 'Mars')[self.derot.currentIndex()],
                      derot_axis=None if self.axis.value() < -90 else self.axis.value(),
                      derot_sign=(0, 1, -1)[self.dsign.currentIndex()],
                      derot_tilt=None if self.tilt.value() < -30.5 else self.tilt.value(),
                      calib_dark=self.cal_dark.text().strip(),
                      calib_flat=self.cal_flat.text().strip(),
                      calib_dark_mode='dark' if self.cal_mode.currentIndex() == 1 else 'offset')

    # ---- files
    SORT_MODES = [('name', 'Name (A–Z)'), ('date_new', 'Date (newest first)'),
                  ('date_old', 'Date (oldest first)')]

    def _open_about_link(self, url):
        from . import about
        u = url.toString()
        if u == 'doc':
            u = QtCore.QUrl.fromLocalFile(about.doc_pdf())
        elif u == 'license':
            u = QtCore.QUrl.fromLocalFile(about.LICENSE_DIR)
        else:
            u = QtCore.QUrl(u)
        QtGui.QDesktopServices.openUrl(u)

    def _build_menu(self):
        # 'Settings' button left of the preview tabs (a menu bar was easy to overlook)
        m = QtWidgets.QMenu(_('Settings'), self)
        btn = QtWidgets.QToolButton()
        btn.setText(_('⚙ Settings'))
        btn.setMenu(m)
        btn.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup if QT6
                         else QtWidgets.QToolButton.InstantPopup)
        btn.setStyleSheet('QToolButton { font-weight: bold; padding: 3px 8px; }')
        self.tabs.setCornerWidget(btn, Qt.Corner.TopLeftCorner if QT6 else Qt.TopLeftCorner)
        self.settings_button = btn
        sm = m.addMenu(_('Sorting in the file dialog'))
        grp = QtWidgets.QActionGroup(self) if not QT6 else QtGui.QActionGroup(self)
        grp.setExclusive(True)
        cur = self.settings.value('sort_mode', 'name')
        self._sort_actions = {}
        for key, text in self.SORT_MODES:
            act = sm.addAction(_(text))
            act.setCheckable(True)
            act.setChecked(key == cur)
            act.triggered.connect(lambda checked=False, k=key: self.settings.setValue('sort_mode', k))
            grp.addAction(act)
            self._sort_actions[key] = act
        lm = m.addMenu('Language / Sprache / Idioma')
        lgrp = QtWidgets.QActionGroup(self) if not QT6 else QtGui.QActionGroup(self)
        lgrp.setExclusive(True)
        for code, name in i18n.LANGUAGES.items():
            act = lm.addAction(name)
            act.setCheckable(True)
            act.setChecked(code == i18n.LANG)
            act.triggered.connect(lambda checked=False, c=code: self._set_language(c))
            lgrp.addAction(act)

    def _set_language(self, code):
        self.settings.setValue('lang', code)
        if code != i18n.LANG:
            old = i18n.LANG
            i18n.set_language(code)          # message in the new language
            QtWidgets.QMessageBox.information(
                self, 'WarpStacker', _('The language changes after a restart of WarpStacker.'))
            i18n.set_language(old)

    def _choose_calib(self, edit, folder):
        d = self._file_dialog(_('Dark / bias') if edit is self.cal_dark else _('Flat'),
                              directory_mode=folder, any_file=True)
        if d:
            edit.setText(d[0])

    def _file_dialog(self, title, directory_mode=False, any_file=False):
        """Qt's own dialog (the native GTK one also matched e.g. 'x.avi.txt' = ASIAir info files),
        detail view, sorted as chosen under Einstellungen."""
        F = QtWidgets.QFileDialog
        dlg = F(self, title, self.settings.value('lastdir', ''))
        dlg.setOption(F.Option.DontUseNativeDialog if QT6 else F.DontUseNativeDialog, True)
        if directory_mode:
            dlg.setFileMode(F.FileMode.Directory if QT6 else F.Directory)
            dlg.setOption(F.Option.ShowDirsOnly if QT6 else F.ShowDirsOnly, True)
        elif any_file:
            dlg.setFileMode(F.FileMode.ExistingFile if QT6 else F.ExistingFile)
        else:
            dlg.setFileMode(F.FileMode.ExistingFiles if QT6 else F.ExistingFiles)
            dlg.setNameFilter(VIDEO_FILTER)
            # column "Type" shows the frame size of each video instead (read lazily, cached)
            dlg.setProxyModel(_SizeProxy(dlg))
        dlg.setViewMode(F.ViewMode.Detail if QT6 else F.Detail)
        dlg.resize(1200, 650)
        mode = self.settings.value('sort_mode', 'name')
        asc = Qt.SortOrder.AscendingOrder if QT6 else Qt.AscendingOrder
        desc = Qt.SortOrder.DescendingOrder if QT6 else Qt.DescendingOrder
        col, order = {'name': (0, asc), 'date_new': (3, desc), 'date_old': (3, asc)}.get(mode, (0, asc))
        for view in dlg.findChildren(QtWidgets.QTreeView):
            view.setColumnWidth(0, 520)
            view.setColumnWidth(3, 180)
            view.setColumnWidth(1, 110)
            view.setColumnWidth(2, 210)
            view.setSortingEnabled(True)
            view.sortByColumn(col, order)
        ok = dlg.exec() if QT6 else dlg.exec_()
        return dlg.selectedFiles() if ok else []

    @staticmethod
    def _video_info(path):
        """(width, height, frames) from the file header only, None if unreadable."""
        try:
            if os.path.isdir(path):          # image folder
                v = open_video(path)
                return int(v.width), int(v.height), int(v.number)
            r = _quick_header(path)
            if r:
                return tuple(int(x) for x in r)
            v = open_video(path)
            return int(v.width), int(v.height), int(v.number)
        except Exception:
            return None

    def add_files(self):
        self._add(self._file_dialog(_('Choose videos')))

    def add_folder(self):
        d = self._file_dialog(_('Choose a folder with images'), directory_mode=True)
        if d:
            self._add(d[:1])

    def _paths(self):
        return [self.files.item(k).data(USER_ROLE) for k in range(self.files.count())]

    def _add(self, fs):
        expanded = []
        folders = []
        for f in fs:
            if os.path.isdir(f) and not any(n.lower().endswith(VIDEO_EXT) for n in os.listdir(f)):
                # folder without videos: its images are one recording (TIFF, FITS, DNG, ...)
                from .imagefolder import scan, PLUGIN_ERRORS, readers
                readers()
                for pth, msg in PLUGIN_ERRORS:
                    self.log(_('Plug-in %s could not be loaded: %s') % (os.path.basename(pth), msg))
                del PLUGIN_ERRORS[:]
                if scan(f):
                    folders.append(f)
                else:
                    self.log(_('No readable images in the folder %s') % f)
                continue
            if os.path.isdir(f):           # dropped folder: all videos in it
                names = [os.path.join(f, n) for n in os.listdir(f)]
                mode = self.settings.value('sort_mode', 'name')
                if mode == 'name':
                    names.sort()
                else:
                    names.sort(key=os.path.getmtime, reverse=(mode == 'date_new'))
                expanded += names
            else:
                expanded.append(f)
        skipped = [f for f in expanded if not f.lower().endswith(VIDEO_EXT)]
        fs = [f for f in expanded if f.lower().endswith(VIDEO_EXT)]
        if skipped:
            self.log(_('Skipped (no AVI/SER): %s')
                     % ', '.join(os.path.basename(f) for f in skipped[:10])
                     + (' …' if len(skipped) > 10 else ''))
        for f in fs + folders:
            if f and f not in self._paths():
                try:
                    if os.path.isdir(f):
                        from .imagefolder import scan
                        gb = '%.2f GB' % (sum(os.path.getsize(x) for x in scan(f)[2]) / 1e9)
                    else:
                        gb = '%.2f GB' % (os.path.getsize(f) / 1e9)
                except (OSError, TypeError):
                    gb = '?'
                vi = self._video_info(f)
                size = _('%dx%d, %d frames, ') % vi[:3] if vi else _('not readable, ')
                label = '%s   (%s%s)' % (os.path.basename(os.path.normpath(f)), size, gb)
                it = QtWidgets.QListWidgetItem(label)
                it.setToolTip(f)
                if os.path.isdir(f):           # image folder: folder icon
                    sp = QtWidgets.QStyle.StandardPixmap.SP_DirIcon if QT6 else QtWidgets.QStyle.SP_DirIcon
                    it.setIcon(self.style().standardIcon(sp))
                it.setData(USER_ROLE, f)
                it.setData(USER_ROLE2, vi[:2] if vi else None)
                self.files.addItem(it)
                self.settings.setValue('lastdir', os.path.dirname(f))
        if self.files.currentRow() < 0 and self.files.count():
            self.files.setCurrentRow(0)
        self._mark_sizes()

    def _mark_sizes(self):
        """Videos whose frame size differs from the first one in red (cannot be combined)."""
        sizes = [self.files.item(k).data(USER_ROLE2) for k in range(self.files.count())]
        ref = next((tuple(x) for x in sizes if x), None)
        odd = []
        for k, sz in enumerate(sizes):
            it = self.files.item(k)
            bad = bool(sz) and ref is not None and tuple(sz) != ref
            it.setForeground(QtGui.QBrush(QtGui.QColor('#d03030') if bad else
                                          self.files.palette().text().color()))
            if bad:
                odd.append(os.path.basename(it.data(USER_ROLE)))
        if odd and odd != getattr(self, '_odd_logged', None):
            self.log(_('Attention: frame size differs from the first video (%dx%d): %s - these videos cannot be stacked together.') % (ref + (', '.join(odd),)))
        self._odd_logged = odd
        self._show_filters()

    def remove_file(self):
        r = self.files.currentRow()
        if r >= 0:
            self.files.takeItem(r)
            self._mark_sizes()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self._add([u.toLocalFile() for u in e.mimeData().urls()])

    def choose_outdir(self):
        d = self._file_dialog(_('Output folder'), directory_mode=True)
        if d:
            self.outdir.setText(d[0])

    def show_first_frame(self, row):
        if row < 0:
            return
        path = self.files.item(row).data(USER_ROLE)
        try:
            v = open_video(path)
            raw = v.frame(0)
            p = self.params()
            from .engine import _debayer, resolve_bayer
            p.bayer = resolve_bayer(v, p.bayer, path)[0]
            img = _debayer(raw, p)
            self._keep_first(path, raw, v)
            self.v_frame.set_image(img)
            self._frame_overlay(raw, p)
            self.tabs.setCurrentWidget(self.v_frame)
            self.log(_('%s: %d frames, %dx%d') % (os.path.basename(path), v.number, v.width,
                                                v.height))
            from .video import sidecar_text
            st_ = sidecar_text(path)
            if st_:
                self.log('--- %s ---\n%s' % st_)
        except Exception as ex:
            self.log(_('Cannot open video: %s') % ex)

    def _keep_first(self, path, raw, v):
        """Remember the first frame (and what resolve_bayer needs, not the whole video)."""
        self._first = (path, os.path.getmtime(path), raw,
                       SimpleNamespace(header_bayer=getattr(v, 'header_bayer', None),
                                       color=getattr(v, 'color', False)))

    def _frame_overlay(self, raw=None, p=None):
        """With derotation: show the detected planet geometry on the first frame."""
        p = p or self.params()
        if p.derotate not in ('Jupiter', 'Saturn', 'Mars') or p.mode != 'planet':
            if self.v_frame._pix is not None:
                self.v_frame.set_geometry(None)
            return
        try:
            if raw is None:
                row = self.files.currentRow()
                if row < 0:
                    return
                vpath = self.files.item(row).data(USER_ROLE)
                # Called during stacking too (direction of rotation found): the frame already
                # shown is kept, because opening a large AVI again reads through the whole file
                # and the window stands still meanwhile.
                first = getattr(self, '_first', None)
                if first and first[:2] == (vpath, os.path.getmtime(vpath)):
                    raw, vid = first[2:]
                else:
                    vid = open_video(vpath)
                    raw = vid.frame(0)
                    self._keep_first(vpath, raw, vid)
                from .engine import resolve_bayer
                p.bayer = resolve_bayer(vid, p.bayer, vpath)[0]
            from .engine import _half_mono
            from . import derotation
            row = self.files.currentRow()
            path = self.files.item(row).data(USER_ROLE) if row >= 0 else ''
            t_abs, t_src, t_ok = recording_start(path)
            if p.derot_tilt is None:
                B = abs(derotation.sub_earth_latitude(p.derotate, t_abs))
                tl = _('tilt %.1f° (ephemeris %s), which pole faces us: while stacking') \
                    % (B, time.strftime('%Y-%m-%d', time.localtime(t_abs)))
            else:
                B = p.derot_tilt
                tl = _('tilt %+.1f° (given, > 0 = upper pole towards us)') % B
            gh = derotation.estimate(_half_mono(raw, p.bayer), p.derotate, p.derot_axis, B)
            geom = gh.scaled(0.5)
            if p.derot_sign:
                user, how = p.derot_sign, _('given')
            elif path and path in getattr(self, '_derot_dir', {}):
                user, how = self._derot_dir[path], _('found automatically')
            else:
                user, how = None, None
            rot = user * derotation.image_sign(geom) if user else None
            arrow = (_('Arrow: clouds move %s (%s)') % (
                derotation_dir_word(geom, user), how)) if user else \
                _('Direction of rotation: found while stacking (automatic)')
            if t_ok:
                cm = derotation.central_meridian(p.derotate, t_abs)[0]
                cml = _('Central meridian %s at %s UTC (%s)') % (
                    derotation.central_meridian_text(p.derotate, t_abs),
                    time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(t_abs)), t_src)
                if not rot:
                    cml += '\n' + _('Longitudes in the grid as soon as the direction of rotation '
                                     'is known')
            else:
                cm, cml = None, _('Central meridian: no recording time found (only the file date)')
            self.v_frame.set_geometry(
                geom, _('First frame: axis %.1f°%s, radius %.0f px\n%s')
                % (geom.axis_deg, '' if p.derot_axis is None else _(' (given)'), geom.re, tl)
                + '\n' + arrow + '\n' + cml, rot, cm)
        except Exception as ex:
            self.log(_('Planet geometry in the first frame cannot be determined: %s') % ex)

    def _show_filters(self):
        """Which video is red, green, blue (below "Combine RGB")."""
        paths = self._paths()
        if not self.rgb.isChecked() or not paths:
            self.rgb_info.hide()
            return
        from . import rgb
        try:
            files, by_name = rgb.assign(paths)
            text = '\n'.join('%s: %s' % (rgb.colour_name(c), ', '.join(os.path.basename(f) for f in files[c]))
                             for c in rgb.COLOURS)
            text += '\n' + (_('(from the file names)') if by_name else _('(from the order in the list)'))
            self.rgb_info.setStyleSheet('')
        except rgb.RgbError as ex:
            text = str(ex)
            self.rgb_info.setStyleSheet('color:#d00000')
        self.rgb_info.setText(text)
        self.rgb_info.show()

    # ---- run
    def log(self, s):
        col = log_colour(s)
        if col is None:
            self.logw.appendPlainText(s)
        else:
            import html
            self.logw.appendHtml('<span style="color:%s; font-weight:bold">%s</span>'
                                 % (col, html.escape(s).replace('\n', '<br>')))
            self.logw.setCurrentCharFormat(QtGui.QTextCharFormat())   # next lines plain again

    def start(self):
        if not self.files.count():
            self.add_files()
            if not self.files.count():
                return
        self.save_settings()
        p = self.params()
        outdir = self.outdir.text().strip() or None
        paths = self._paths()
        self._stack_paths = list(paths)
        if p.rgb:
            jobs = [(paths, p, outdir)]
        elif self.combine.isChecked() and len(paths) > 1:
            jobs = [(sorted(paths), p, outdir)]
        else:
            jobs = [(f, p, outdir) for f in paths]
        self.thread = QtCore.QThread()
        self.worker = Worker(jobs)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.log.connect(self.log)
        self.worker.note.connect(self.on_note)
        self.worker.stacked.connect(self.on_stacked)
        self.worker.finished.connect(self.on_finished)
        self.b_start.setEnabled(False)
        self.b_stop.setEnabled(True)
        self.t_start = time.time()
        self.thread.start()

    def cancel(self):
        if self.worker:
            self.worker.cancel()
            self.stage.setText(_('cancelling…'))

    def on_progress(self, stage, f):
        k, n = self.worker.job if self.worker is not None else (1, 1)
        self.stage.setText('%s  %d %%   (Stack %d/%d)' % (stage, int(f * 100), max(k, 1), max(n, 1)))
        self.bar.setValue(int(f * 1000))
        # Redraw the whole window along with the bar, at most twice a second (Peter's idea): a
        # picture of another desktop left in the window by the system disappears by itself.
        now = time.time()
        if now - getattr(self, '_redrawn', 0.) >= 0.5:
            self._redrawn = now
            self.update()
            for wdg in self.findChildren(QtWidgets.QWidget):       # update() leaves out lists, log
                if wdg.isVisible():
                    wdg.update()

    def _remember_direction(self, user):
        """Direction found by the automatic (+1 right / -1 left): arrow in the 'Frame' tab."""
        if not hasattr(self, '_derot_dir'):
            self._derot_dir = {}
        for f in getattr(self, '_stack_paths', []):
            self._derot_dir[f] = user
        self._frame_overlay()

    def on_note(self, key, value):
        if key == 'derotation' and value.get('user'):
            self._remember_direction(value['user'])
        # intermediate results: tabs filled while stacking is still running
        elif key == 'alignment':
            self._show_alignment(value)
        elif key == 'reference':
            self.v_ref.set_image(value)
        elif key == 'pass1':
            self.v_result.set_image(value)

    def _show_alignment(self, info):
        label = (_('%d of %d frames') % (info['n_stack'], info['n_valid'])
                 + (_(' (per region)') if self.local.isChecked() else ''))
        okm = np.asarray(info['ok'])
        qv = np.asarray(info['quality'])
        k = max(len(qv) // 10, 1)
        trend = 100. * (1. - np.median(qv[okm][-k:]) / (np.median(qv[okm][:k]) + 1e-12)) \
            if okm.sum() > 20 else 0.
        self.p_rank.set_data(quality=qv[okm], n_stack=info['n_stack'], label=label,
                             index=np.nonzero(okm)[0], n_frames=len(qv), trend=trend)
        self.p_shift.set_data(dx=info['dx'], dy=info['dy'], ok=info['ok'], gust=info.get('gust'))

    def on_stacked(self, img, ref, info, out):
        imp = info.get('impact')
        if imp and imp.get('events_full'):
            from .impact import IMPACT_DIR
            ev = imp['events_full'][0]
            mb = QtWidgets.QMessageBox(self)
            mb.setWindowTitle(_('Impact flash?'))
            mb.setText(_('%d possible impact flash(es) found in %s.\n\nStrongest: frame %d at %.2f s, '
                         '%.1f sigma, x=%.0f y=%.0f.\n\nPlease check the frames around it; details '
                         'in the log and in %s') % (
                len(imp['events_full']), os.path.basename(out), ev['video_frame'], ev['peak_time_s'],
                ev['z_peak'], ev['pos_frame_px'][0], ev['pos_frame_px'][1],
                os.path.join(IMPACT_DIR, os.path.splitext(os.path.basename(out))[0] + '_impact.png')))
            mb.setModal(False)
            mb.show()
            self._impact_box = mb
        self.v_result.set_image(img)
        self.v_ref.set_image(ref)
        if info.get('derot_geom') is not None:
            gref = info['derot_geom'].visible().scaled(2.)       # reference is at half resolution
            d = info.get('derotation', {})
            tl = d.get('tilt', 0.) or 0.
            sg = d.get('sign')
            self.v_ref.set_geometry(gref, _('Derotation: axis %.1f°, %.1f min, clouds %s, tilt %.1f°%s')
                                    % (gref.axis_deg, d.get('minutes', 0),
                                       d.get('direction', '?'), abs(tl),
                                       '' if not tl else
                                       (_(' (upper pole towards us)') if tl > 0 else
                                        _(' (lower pole towards us)')))
                                    + ('\n' + _('Central meridian %s at %s UTC (reference)') % (
                                        d['cm'], time.strftime('%Y-%m-%d %H:%M:%S',
                                                               time.gmtime(d['cm_time'])))
                                       if d.get('cm') else ''), sg, d.get('cm0'))
            if d.get('user'):
                self._remember_direction(d['user'])
        self._show_alignment(info)
        self.tabs.setCurrentWidget(self.v_result)
        self.setWindowTitle('%s – %s' % (self.title, os.path.basename(out)))

    def on_finished(self):
        self.thread.quit()
        self.thread.wait()
        self.b_start.setEnabled(True)
        self.b_stop.setEnabled(False)
        self.stage.setText(_('done (%.0f s)') % (time.time() - self.t_start))
        self.bar.setValue(1000)

    def closeEvent(self, e):
        self.save_settings()
        if self.worker:
            self.worker.cancel()
        if self.thread is not None and self.thread.isRunning():
            self.thread.quit()
            self.thread.wait(5000)
        super().closeEvent(e)


def main():
    app = QtWidgets.QApplication(sys.argv)
    lang = QtCore.QSettings('WarpStacker', 'WarpStacker').value('lang', '')
    if lang:
        i18n.set_language(lang)
    w = MainWindow()
    w._add([a for a in sys.argv[1:] if os.path.isfile(a)])
    w.show()
    sys.exit(app.exec() if QT6 else app.exec_())


if __name__ == '__main__':
    main()
