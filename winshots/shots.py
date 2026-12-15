"""Windows screenshots of the WarpStacker GUI (run by .github/workflows/winshots.yml)."""
import os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
LANG = sys.argv[1] if len(sys.argv) > 1 else 'de'
OUT = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else 'shots')
os.makedirs(OUT, exist_ok=True)
from warpstacker import i18n
i18n.set_language(LANG)
from warpstacker import gui
from PyQt5 import QtWidgets, QtCore, QtGui

app = QtWidgets.QApplication(sys.argv[:1])
print('Qt style:', app.style().objectName(), ' screen:', app.primaryScreen().geometry(), flush=True)
w = gui.MainWindow()
w.resize(1500, 1000)
w.move(20, 20)
w.show()
w.mode.setCurrentIndex(0)                       # planet
w.outdir.setText(os.path.join(OUT, 'stack'))
w._add([os.path.join(ROOT, 'winshots', 'Jupiter.avi')])
n = [0]


def shot(name):
    app.processEvents()
    time.sleep(0.3)
    app.processEvents()
    scr = app.primaryScreen()
    fg = w.frameGeometry()
    # real screen grab (with Windows title bar) and Qt's own rendering of the window as fallback
    scr.grabWindow(0, fg.x(), fg.y(), fg.width(), fg.height()).save(
        os.path.join(OUT, '%02d_%s_%s.png' % (n[0], name, LANG)))
    w.grab().save(os.path.join(OUT, 'qt_%02d_%s_%s.png' % (n[0], name, LANG)))
    n[0] += 1
    print('shot', name, flush=True)


def first():
    w.show_first_frame(0)
    w.tabs.setCurrentWidget(w.v_frame)
    shot('bild')
    app.primaryScreen().grabWindow(0).save(os.path.join(OUT, 'desktop_%s.png' % LANG))
    w.start()
    QtCore.QTimer.singleShot(1500, lambda: shot('laeuft'))
    poll()


def poll():
    if w.thread is not None and not w.thread.isRunning() and w.b_start.isEnabled():
        QtCore.QTimer.singleShot(1000, after)
    else:
        QtCore.QTimer.singleShot(500, poll)


def after():
    for name, tab in (('ergebnis', w.v_result), ('referenz', w.v_ref), ('ranking', w.p_rank),
                      ('ausrichtung', w.p_shift), ('bild_fertig', w.v_frame), ('hilfe', w.about)):
        w.tabs.setCurrentWidget(tab)
        shot(name)
    # settings panel scrolled down
    sb = w._settings_scroll.verticalScrollBar()
    sb.setValue(sb.maximum())
    shot('einstellungen_unten')
    app.quit()


QtCore.QTimer.singleShot(3000, first)
QtCore.QTimer.singleShot(15 * 60 * 1000, app.quit)   # safety
app.exec_()
os._exit(0)
