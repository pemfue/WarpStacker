# -*- coding: utf-8 -*-
# WarpStacker - Copyright (C) 2026 Peter Müller, Corralejo, Las Palmas, España
# SPDX-License-Identifier: GPL-3.0-or-later  (see licenses/)
"""Languages: English (source texts), German and Spanish.

Every text shown to the user is written in English and passed through _(). For German and Spanish
the tables DE and ES below give the translation; a missing entry falls back to English. Choose the
language with set_language() before building the user interface (GUI: menu Settings >
Language, console: --lang, everywhere: environment variable WARPSTACKER_LANG=en|de|es).
Default: the language of the system (German / Spanish if LANG starts with "de" / "es",
else English).
"""
import locale
import os

LANGUAGES = {'en': 'English', 'de': 'Deutsch', 'es': 'Español'}


def _system_language():
    env = os.environ.get('WARPSTACKER_LANG')
    if env in LANGUAGES:
        return env
    for var in ('LC_ALL', 'LC_MESSAGES', 'LANG', 'LANGUAGE'):
        v = os.environ.get(var, '')
        if v:
            return v[:2].lower() if v[:2].lower() in LANGUAGES else 'en'
    loc = ''
    if os.name == 'nt':                  # Windows: language of the user interface ('de_DE')
        try:
            import ctypes
            lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            loc = locale.windows_locale.get(lcid, '')
        except Exception:
            loc = ''
    if not loc:
        try:
            loc = locale.getlocale()[0] or ''
        except Exception:
            loc = ''
    low = loc.lower()
    for code, names in (('de', ('german', 'deutsch')), ('es', ('spanish', 'español', 'espanol')),
                        ('en', ('english',))):
        if low[:2] == code or low.startswith(names):
            return code
    return 'en'


LANG = _system_language()


def set_language(lang):
    """'en' or 'de' (anything else: system language)."""
    global LANG
    LANG = lang if lang in LANGUAGES else _system_language()


def _(text):
    table = TABLES.get(LANG)
    return table.get(text, text) if table else text


DE = {
    'WARNING: derotation is off! %s rotates by about %.0f pixels in %.1f min (radius %.0f px). Without derotation the result gets blurred from about %.1f min on.':
        'WARNUNG: Die Derotation ist ausgeschaltet! %s dreht sich um etwa %.0f Pixel in %.1f min (Radius %.0f px). Ohne Derotation wird das Ergebnis ab etwa %.1f min unscharf.',
    'Note: derotation is off. If this is Jupiter, it rotates by about %.0f pixels in %.1f min (radius %.0f px); more than %.1f min need derotation.':
        'Hinweis: Die Derotation ist ausgeschaltet. Falls das Jupiter ist, dreht er sich um etwa %.0f Pixel in %.1f min (Radius %.0f px); ab %.1f min ist eine Derotation nötig.',
    'Please set "Mode" to "Planet" and "Derotation" to "%s".':
        'Bitte „Modus“ auf „Planet“ und „Derotation“ auf „%s“ stellen.',
    'Please set "Derotation" to "%s".':
        'Bitte „Derotation“ auf „%s“ stellen.',
    ' (+%d more)':
        ' (+%d weitere)',
    ' (first video only)':
        ' (nur erstes Video)',
    ' (given)':
        ' (vorgegeben)',
    ' (lower pole towards us)':
        ' (unterer Pol zu uns)',
    ' (per region)':
        ' (pro Region)',
    ' (upper pole towards us)':
        ' (oberer Pol zu uns)',
    ' (upside down)':
        ' (auf dem Kopf)',
    ' (video %d, best image quality)':
        ' (Video %d, beste Bildqualität)',
    ' / upper pole %s':
        ' / oberer Pol %s',
    '%d frames':
        '%d Bilder',
    '%d of %d frames':
        '%d von %d Bildern',
    '%d videos combined: %s frames':
        '%d Videos zusammen: %s Bilder',
    '%d x %d, %d frames':
        '%d x %d, %d Bilder',
    '%dx%d, %d frames, ':
        '%dx%d, %d Bilder, ',
    '%s has a different frame size (%dx%d instead of %dx%d)':
        '%s hat eine andere Bildgröße (%dx%d statt %dx%d)',
    '%s of %d frames: %.1f s':
        '%s von %d Bildern: %.1f s',
    '%s: %d frames, %dx%d':
        '%s: %d Bilder, %dx%d',
    '%s: %d frames, %dx%d%s':
        '%s: %d Bilder, %dx%d%s',
    ', colour':
        ', Farbe',
    '2nd pass with the reference from the warp corrected stack':
        '2. Durchlauf mit Referenz aus dem warp-korrigierten Stack',
    'AVI without video format':
        'AVI ohne Videoformat',
    'Add videos…':
        'Videos hinzufügen…',
    'Alignment':
        'Ausrichtung',
    'Binning 2x2 (oversampled recordings)':
        'Binning 2x2 (überabgetastete Aufnahmen)',
    'Every 2x2 pixels become one pixel (mean), result half size.\nFor recordings finer than the optics can resolve, e.g. mono camera\nwith IR filter at long focal length: no detail lost, 4x faster, less noise.\nColour cameras: one colour pixel per Bayer cell.':
        'Je 2x2 Pixel werden zu einem Pixel gemittelt, Ergebnis halb so groß.\nFür Aufnahmen, die feiner abgetastet sind, als die Optik auflöst, z. B. Mono-Kamera\nmit IR-Filter bei langer Brennweite: kein Detailverlust, 4x schneller, weniger Rauschen.\nFarbkameras: ein Farbpixel pro Bayer-Zelle.',
    '2x2 binning of every frame (oversampled recordings, result half size)':
        '2x2-Binning jedes Bildes (überabgetastete Aufnahmen, Ergebnis halb so groß)',
    'Binning 2x2: %dx%d':
        'Binning 2x2: %dx%d',
    'colour from each Bayer cell':
        'Farbe aus jeder Bayer-Zelle',
    'All videos as one recording (4 GB parts)':
        'Alle Videos als eine Aufnahme (4-GB-Teile)',
    'Analysis':
        'Analyse',
    'Analysis: %.1f s':
        'Analyse: %.1f s',
    'Attention: frame size differs from the first video (%dx%d): %s - these videos cannot be stacked together.':
        'Achtung: andere Bildgröße als das erste Video (%dx%d): %s - diese Videos können nicht zusammen gestackt werden.',
    'Bayer pattern':
        'Bayer-Muster',
    'Best frames':
        'Beste Bilder',
    'Cancel':
        'Abbrechen',
    'Cancelled.':
        'Abgebrochen.',
    'Cannot open the video':
        'Video kann nicht geöffnet werden',
    'Cannot open video: %s':
        'Kann Video nicht öffnen: %s',
    'Choose a video':
        'Video wählen',
    'Choose videos':
        'Videos wählen',
    'Clouds move to the left':
        'Wolken ziehen nach links',
    'Clouds move to the right':
        'Wolken ziehen nach rechts',
    'Combine several videos into one recording, even with a rotated camera':
        'Mehrere Videos als eine Aufnahme kombinieren, auch mit gedrehter Kamera',
    'Compressed AVI (%r)':
        'Komprimiertes AVI (%r)',
    'Contact:':
        'Kontakt:',
    'Correct atmospheric dispersion':
        'Atmosphärische Dispersion korrigieren',
    'Date (newest first)':
        'Datum (neueste oben)',
    'Date (oldest first)':
        'Datum (älteste oben)',
    'Derotation %s: recording time %.1f min (time from %s), rotation %.1f°, axis %.1f°%s, radius %.0f px':
        'Derotation %s: Aufnahmedauer %.1f min (Zeit aus %s), Drehung %.1f°, Achse %.1f°%s, Radius %.0f px',
    'Derotation for Jupiter, Saturn and Mars (spheroid geometry, ephemeris, automatic direction)':
        'Derotation für Jupiter, Saturn und Mars (Kugelgeometrie, Ephemeride, Drehrichtung automatisch)',
    'Note: in front of Jupiter\'s disk: %s. They get blurred, because "Track moons" is off.':
        'Hinweis: vor Jupiters Scheibe: %s. Sie verwischen, weil „Monde nachführen“ aus ist.',
    'Moons outside the planet\'s disk, and with derotation "Jupiter" also moons and their\nshadows in front of the disk (ephemeris).':
        'Monde außerhalb der Planetenscheibe, bei Derotation „Jupiter“ auch Monde und ihre\nSchatten vor der Scheibe (Ephemeride).',
    'Transits: no moon and no shadow in front of the disk during this recording':
        'Durchgänge: während dieser Aufnahme kein Mond und kein Schatten vor der Scheibe',
    'Transits: failed (%s), not corrected':
        'Durchgänge: fehlgeschlagen (%s), keine Korrektur',
    'Transits: no recording time found, moons and shadows in front of the disk are not corrected':
        'Durchgänge: keine Aufnahmezeit gefunden, Monde und Schatten vor der Scheibe werden nicht korrigiert',
    'Ganymede': 'Ganymed',
    'Io': 'Io',
    'Callisto': 'Kallisto',
    'Europa': 'Europa',
    'shadow of %s':
        'Schatten von %s',
    'Transits: in front of the disk according to the ephemeris: %s':
        'Durchgänge: laut Ephemeride vor der Scheibe: %s',
    'Transits: they move at most %.1f px relative to the clouds, no correction needed':
        'Durchgänge: höchstens %.1f px Bewegung gegenüber den Wolken, keine Korrektur nötig',
    'Moons in front of the disk':
        'Monde vor der Scheibe',
    'Note: these moons cannot be measured in front of the clouds; the correction relies on the recording time (clock right within a few minutes).':
        'Hinweis: Diese Monde sind vor den Wolken nicht messbar; die Korrektur verlässt sich auf die Aufnahmezeit (Uhr muss auf wenige Minuten stimmen).',
    'Note: none of them is visible at the calculated place, no correction. Please check the recording time (clock, time zone).':
        'Hinweis: an der berechneten Stelle ist nichts davon zu sehen, keine Korrektur. Bitte die Aufnahmezeit prüfen (Uhr, Zeitzone).',
    '  %s: moves only %.1f px relative to the clouds, no correction needed':
        '  %s: nur %.1f px Bewegung gegenüber den Wolken, keine Korrektur nötig',
    '  %s: found %.1f px beside the calculated place, moves %.1f px relative to the clouds':
        '  %s: gefunden, %.1f px neben der berechneten Stelle, wandert %.1f px gegenüber den Wolken',
    '  %s: not clearly visible, not corrected':
        '  %s: nicht deutlich zu sehen, keine Korrektur',
    '  %s: hardly stands out from the clouds, corrected along the calculated track, moves %.1f px relative to the clouds':
        '  %s: hebt sich kaum von den Wolken ab, nach der berechneten Bahn korrigiert, wandert %.1f px gegenüber den Wolken',
    '  %s: at the limb at the reference time, not corrected':
        '  %s: zur Referenzzeit am Planetenrand, keine Korrektur',
    'Transits: clouds and spots are stacked separately, each along its own track (%.1f s)':
        'Durchgänge: Wolken und Monde / Schatten werden getrennt gestackt, jeweils auf ihrer eigenen Bahn (%.1f s)',
    'Derotation prepared: %.1f s':
        'Derotation vorbereitet: %.1f s',
    'Derotation: %s pole in the image is tilted %.1f° towards us':
        'Derotation: %s Pol im Bild ist um %.1f° zu uns geneigt',
    'Derotation: axis %.1f°, %.1f min, clouds %s, tilt %.1f°%s':
        'Derotation: Achse %.1f°, %.1f min, Wolken %s, Neigung %.1f°%s',
    'Derotation: clouds move %s in the image (automatic)':
        'Derotation: Wolken ziehen im Bild %s (automatisch)',
    'Derotation: clouds move %s in the image (given)':
        'Derotation: Wolken ziehen im Bild %s (vorgegeben)',
    'Derotation: direction of rotation uncertain (difference %.4f). With %.1f° rotation a wrong direction makes at most about %.1f px; otherwise set it under "Direction".':
        'Derotation: Drehrichtung unsicher (Unterschied %.4f). Bei %.1f° Drehung macht eine falsche Richtung höchstens ca. %.1f px aus; sonst unter "Drehrichtung" vorgeben.',
    'Derotation: long recording (%.0f min) - reference only from the middle videos (%s)':
        'Derotation: lange Aufnahme (%.0f min) - Referenz nur aus den mittleren Videos (%s)',
    'Derotation: match early/late: ':
        'Derotation: Übereinstimmung früh/spät: ',
    'Derotation: reference from video %d of %d (best image quality: %s)':
        'Derotation: Referenz aus Video %d von %d (beste Bildqualität: %s)',
    'Derotation: reference time %.1f min after start (recording %.1f min)':
        'Derotation: Referenzzeit %.1f min nach Beginn (Aufnahme %.1f min)',
    'Derotation: rotation too small, not needed':
        'Derotation: Drehung zu klein, nicht nötig',
    'Derotation: tilt of the axis towards Earth %+.1f° (given)':
        'Derotation: Neigung der Achse zur Erde %+.1f° (vorgegeben)',
    'Derotation: tilt of the axis towards Earth %.1f° (ephemeris, %s %s)':
        'Derotation: Neigung der Achse zur Erde %.1f° (Ephemeride, %s %s)',
    'Direction':
        'Drehrichtung',
    'Direction of the polar axis in the image (0° = horizontal, 90° = vertical).\nautomatic: from the direction of the belts.':
        'Richtung der Polachse im Bild (0° = waagrecht, 90° = senkrecht).\nautomatisch: aus der Richtung der Bänder bestimmt.',
    'Dispersion corrected: red %+.2f/%+.2f px, blue %+.2f/%+.2f px (y/x)':
        'Dispersion korrigiert: Rot %+.2f/%+.2f px, Blau %+.2f/%+.2f px (y/x)',
    'ERROR: %s\n%s':
        'FEHLER: %s\n%s',
    'Error in a stacking process (see console)':
        'Fehler im Stacking-Prozess (siehe Konsole)',
    'First frame: axis %.1f°%s, radius %.0f px\n%s':
        'Erstes Bild: Achse %.1f°%s, Radius %.0f px\n%s',
    'Frame':
        'Bild',
    'Frame size':
        'Bildgröße',
    'Free software under the GNU General Public License v3 or later. Without any warranty.<br>Uses PyQt (GPL v3), Qt (LGPL v3), OpenCV (Apache 2.0) and NumPy (BSD).':
        'Freie Software unter der GNU General Public License v3 oder später. Ohne jede Gewährleistung.<br>Verwendet PyQt (GPL v3), Qt (LGPL v3), OpenCV (Apache 2.0) und NumPy (BSD).',
    'Global alignment':
        'Globale Ausrichtung',
    'Global alignment by phase correlation, even with large jumps caused by wind':
        'Globale Ausrichtung per Phasenkorrelation, auch bei großen Windsprüngen',
    'Global alignment: %.1f s, jumps up to %.0f px, %d of %d frames rejected':
        'Globale Ausrichtung: %.1f s, Sprünge bis %.0f px, %d von %d Bildern verworfen',
    'In which direction do the cloud features move in the video (as\nWarpStacker shows the image)? automatic: comparison of early and\nlate frames. Rule of thumb without a mirror (no star diagonal):\nnorth up -> to the right, south up -> to the left.\nA star diagonal reverses this. Jupiter: the GRS lies in the south.':
        'In welche Richtung ziehen die Wolkenstrukturen im Video (so wie\nWarpStacker das Bild zeigt)? automatisch: Vergleich der frühen und\nspäten Bilder. Faustregel ohne Spiegel (kein Zenitspiegel):\nNorden oben -> nach rechts, Süden oben -> nach links.\nEin Zenitspiegel kehrt das um. Jupiter: der GRF liegt südlich.',
    'Language':
        'Sprache',
    'Licences (folder licenses)':
        'Lizenzen (Ordner licenses)',
    'Local selection: %d regions, %d frames involved (%.1f s)':
        'Lokale Auswahl: %d Regionen, %d Bilder beteiligt (%.1f s)',
    'Manual: %s (not found)':
        'Dokumentation: %s (nicht gefunden)',
    'Mode':
        'Modus',
    'Moon / surface':
        'Mond / Oberfläche',
    'Moon outside the planet\'s disk at x=%.0f y=%.0f: moves %.1f px, S/N per frame about %.1f':
        'Mond außerhalb der Planetenscheibe bei x=%.0f y=%.0f: wandert %.1f px, S/R pro Einzelbild ca. %.1f',
    'Moon outside the planet\'s disk at x=%.0f y=%.0f: no measurable motion (%.1f ± %.1f px), no tracking needed':
        'Mond außerhalb der Planetenscheibe bei x=%.0f y=%.0f: keine messbare Bewegung (%.1f ± %.1f px), keine Nachführung nötig',
    'Moon tracking, hot/cold pixel removal, atmospheric dispersion correction':
        'Monde nachführen, Hot-/Cold-Pixel entfernen, atmosphärische Dispersion korrigieren',
    'Moons outside the planet\'s disk: %d found and tracked (%.1f s)':
        'Monde außerhalb der Planetenscheibe: %d gefunden und nachgeführt (%.1f s)',
    'Moons outside the planet\'s disk: none found':
        'Monde außerhalb der Planetenscheibe: keine gefunden',
    'Moons outside the planet\'s disk: the thin ring is left out of the search (moons in front of it are not tracked)':
        'Monde außerhalb der Planetenscheibe: der schmale Ring bleibt bei der Suche außen vor (Monde vor dem Ring werden nicht nachgeführt)',
    'Moons outside the planet\'s disk: none to track':
        'Monde außerhalb der Planetenscheibe: keine nachzuführen',
    'Moons outside the planet\'s disk: object at x=%.0f y=%.0f too close to the planet, not tracked':
        'Monde außerhalb der Planetenscheibe: Objekt bei x=%.0f y=%.0f zu nah am Planeten, nicht nachgeführt',
    'Moons outside the planet\'s disk: search failed (%s), no tracking':
        'Monde außerhalb der Planetenscheibe: Fehler bei der Suche (%s), keine Nachführung',
    'Moons outside the planet\'s disk: track at x=%.0f y=%.0f rejected (moves %.0f px, too fast)':
        'Monde außerhalb der Planetenscheibe: Spur bei x=%.0f y=%.0f verworfen (bewegt sich %.0f px, zu schnell)',
    'No frames in the video':
        'Keine Bilder im Video',
    'No image data found in the AVI':
        'Keine Bilddaten im AVI gefunden',
    'Normalise brightness':
        'Helligkeit angleichen',
    'Not a SER file':
        'Keine SER-Datei',
    'Not an AVI file':
        'Keine AVI-Datei',
    'Note: according to %s the Bayer pattern is %s, set is %s':
        'Hinweis: laut %s ist das Bayer-Muster %s, eingestellt ist %s',
    'Note: parts of the planet are only contained in some of the frames (planet near the frame edge in some videos) - more noise there.':
        'Hinweis: Teile des Planeten sind nur in einem Teil der Bilder enthalten (Planet in manchen Videos nahe am Bildrand) - dort mehr Rauschen.',
    'Off':
        'Aus',
    'Open the manual (PDF)':
        'Dokumentation (PDF) öffnen',
    'Output folder':
        'Ausgabeordner',
    'Parallel on all processor cores, videos > 4 GB read directly from the file':
        'Parallel auf allen Prozessorkernen, Videos > 4 GB direkt aus der Datei',
    'Pass 1 stacks against the reference from the best frames.\nPass 2 takes the warp corrected result as the new\nreference and stacks all frames again.':
        'Durchlauf 1 stackt gegen die Referenz aus den besten Bildern.\nDurchlauf 2 nimmt das warp-korrigierte Ergebnis als neue\nReferenz und stackt alle Bilder noch einmal.',
    'Pass 2: new reference from the warp corrected stack':
        'Durchlauf 2: neue Referenz aus dem warp-korrigierten Stack',
    'Planet geometry in the first frame cannot be determined: %s':
        'Planetengeometrie im ersten Bild nicht bestimmbar: %s',
    'Polar axis':
        'Polachse',
    'Ranking with brightness normalised sharpness, selection global or per image region':
        'Ranking mit helligkeitsnormierter Schärfe, Auswahl global oder pro Bildregion',
    'Reference':
        'Referenz',
    'Reference image: %.0f s after the start of %s':
        'Referenzbild: %.0f s nach Beginn von %s',
    'Reference from %d frames%s: %.1f s':
        'Referenz aus %d Bildern%s: %.1f s',
    'Remove':
        'Entfernen',
    'Remove hot/cold pixels':
        'Hot-/Cold-Pixel entfernen',
    'Result':
        'Ergebnis',
    'Rotate the planet in every frame back to the time of the reference\n(time from file names / frame rate / SER time stamps)':
        'Rotation des Planeten pro Bild auf die Zeit des Referenzbildes\nzurückrechnen (Zeit aus Dateinamen / Bildrate / SER-Zeitstempeln)',
    'Rotation between the videos: cannot be determined (%s)':
        'Drehung zwischen den Videos: nicht bestimmbar (%s)',
    'SER time stamps':
        'SER-Zeitstempel',
    'Saved: %s':
        'Gespeichert: %s',
    'Searching moons outside the planet\'s disk':
        'Monde außerhalb der Planetenscheibe suchen',
    'Select best frames per image region':
        'Beste Bilder pro Bildregion auswählen',
    'Sensor defects':
        'Sensorfehler',
    'Sensor defects: %d pixels corrected (%d hot, %d cold)':
        'Sensorfehler: %d Pixel korrigiert (%d heiß, %d kalt)',
    'Sensor defects: none found':
        'Sensorfehler: keine gefunden',
    'Settings':
        'Einstellungen',
    'Sharpness (sorted, brightness normalised), stacked: %s':
        'Schärfe (sortiert, helligkeitsnormiert), gestapelt: %s',
    'Sharpness over time (orange = best %d), end against start: %+.0f %%':
        'Schärfe über die Zeit (orange = beste %d), Ende gegen Anfang: %+.0f %%',
    'Skipped (no AVI/SER): %s':
        'Übersprungen (kein AVI/SER): %s',
    'Sorting in the file dialog':
        'Sortierung im Dateidialog',
    'Stack':
        'Stacken',
    'Stacker for planets and the Moon with a warp field.':
        'Stacker für Planeten und Mond mit Warp-Feld.',
    'Stacking of planetary and lunar videos (AVI, SER) without alignment boxes':
        'Stacking von Planeten- und Mondvideos (AVI, SER) ohne Ausrichtungs-Kästchen',
    'TIFF could not be written: %s':
        'TIFF konnte nicht geschrieben werden: %s',
    'The language changes after a restart of WarpStacker.':
        'Die Sprache wechselt nach einem Neustart von WarpStacker.',
    'The reference appears during stacking':
        'Referenz erscheint während des Stackens',
    'The result appears during stacking (with two passes already after pass 1)':
        'Ergebnis erscheint während des Stackens (bei zwei Durchläufen schon nach dem 1.)',
    'The videos are sorted by name and stacked together.\nThe reference comes from one video only (rotation).':
        'Videos werden nach Namen sortiert und zusammen gestackt.\nDie Referenz kommt nur aus dem ersten Video (Rotation).',
    'Tilt of the polar axis towards Earth (planetocentric latitude of Earth).\n> 0: the upper pole in the image is tilted towards us.\nautomatic: amount from the built-in ephemeris (date from the\nfile name), which pole faces us is tested while stacking.':
        'Neigung der Polachse zur Erde (planetozentrische Breite der Erde).\n> 0: der obere Pol im Bild ist zu uns geneigt.\nautomatisch: Betrag aus der eingebauten Ephemeride (Datum aus dem\nDateinamen), welcher Pol zu uns zeigt, wird beim Stacken getestet.',
    'Tilt towards Earth':
        'Neigung zur Erde',
    'Total: %.1f s':
        'Gesamt: %.1f s',
    'Track moons (planet)':
        'Monde nachführen (Planet)',
    'Two passes (reference from the warp stack)':
        'Zwei Durchläufe (Referenz aus Warp-Stack)',
    'Two passes (reference from the warp stack), 16 bit TIFF output':
        'Zwei Durchläufe (Referenz aus dem Warp-Stack), 16-bit-TIFF-Ausgabe',
    'Unsupported bit depth %d':
        'Nicht unterstützte Bittiefe %d',
    'Video %d: axis %.1f° (first video %.1f°) -> image rotated by %+.1f°%s (match %.3f, unturned %.3f, other side %.3f)':
        'Video %d: Achse %.1f° (erstes Video %.1f°) -> Bild um %+.1f° gedreht%s (Übereinstimmung %.3f, ungedreht %.3f, andersherum %.3f)',
    'Video %d: no reliable rotation found (match %.3f, unturned %.3f) -> not rotated':
        'Video %d: keine sichere Drehung gefunden (Übereinstimmung %.3f, ungedreht %.3f) -> nicht gedreht',
    'Video %d: same orientation as the first video (match %.3f)':
        'Video %d: gleiche Lage wie das erste Video (Übereinstimmung %.3f)',
    'Video %d: turned by %+.1f° against the first video%s (cross correlation %.3f, unturned %.3f) -> turned back':
        'Video %d: um %+.1f° gegenüber dem ersten Video verdreht%s (Kreuzkorrelation %.3f, ungedreht %.3f) -> zurückgedreht',
    'Video %d (%s) does not show the same planet as the first video (%s): size %.0f%%, shape difference %.2f (same planet: size 77-130%%, shape up to %.2f). Stacking stopped - please combine only videos of the same object.':
        'Video %d (%s) zeigt nicht denselben Planeten wie das erste Video (%s): Größe %.0f%%, Formunterschied %.2f (gleicher Planet: Größe 77-130%%, Form bis %.2f). Stacken abgebrochen - bitte nur Videos desselben Objekts kombinieren.',
    'Video %d: same orientation as the first video (cross correlation %.3f)':
        'Video %d: gleiche Lage wie das erste Video (Kreuzkorrelation %.3f)',
    'Video %d (%s) does not show the same region as the first video (%s): best cross correlation %.3f at any rotation (same region: about 0.6-1.0, limit 0.45). Stacking stopped - please combine only videos of the same region.':
        'Video %d (%s) zeigt nicht dieselbe Region wie das erste Video (%s): beste Kreuzkorrelation %.3f bei jeder Drehung (gleiche Region: etwa 0.6-1.0, Grenze 0.45). Stacken abgebrochen - bitte nur Videos derselben Region kombinieren.',
    'Note: video %d (%s): %d of %d frames rejected (too little overlap with the reference or wind gusts)':
        'Hinweis: Video %d (%s): %d von %d Bildern verworfen (zu wenig Überlappung mit der Referenz oder Windstöße)',
    'Video %d: orientation not clear (cross correlation %.3f, best %.3f at %+.1f°) -> not turned':
        'Video %d: Lage nicht eindeutig (Kreuzkorrelation %.3f, beste %.3f bei %+.1f°) -> nicht gedreht',
    'Videos (drag & drop works too):':
        'Videos (auch per Drag & Drop):',
    'Warp field: dense optical flow (DIS) per pixel, sub-pixel correction of every frame':
        'Warp-Feld: dichter optischer Fluss (DIS) pro Pixel, Subpixel-Entzerrung jedes Bildes',
    'WarpStacker %s (console)':
        'WarpStacker %s (Konsole)',
    'all videos as one recording (e.g. 4 GB parts), sorted by name':
        'alle Videos als eine Aufnahme (z. B. 4-GB-Teile), nach Namen sortiert',
    'assumed 10 ms per frame':
        'angenommen 10 ms pro Bild',
    'automatic':
        'automatisch',
    'away':
        'weg',
    'cancelling…':
        'breche ab…',
    'clouds %s%s %.4f':
        'Wolken %s%s %.4f',
    'date from %s':
        'Datum aus %s',
    'date from file name':
        'Datum aus Dateinamen',
    'derotation (planet mode)':
        'Derotation (Planet-Modus)',
    'derotation: clouds move to the right / left in the image (otherwise automatic)':
        'Derotation: Wolken ziehen im Bild nach rechts / links (sonst automatisch)',
    'do not remove hot/cold pixels':
        'Hot-/Cold-Pixel nicht entfernen',
    'do not track moons':
        'Monde nicht nachführen',
    'done (%.0f s)':
        'fertig (%.0f s)',
    'downwards':
        'nach unten',
    'duration %.1f s':
        'Dauer %.1f s',
    'exposure %.2f ms':
        'Belichtung %.2f ms',
    'file date':
        'Dateidatum',
    'file names (%.1f ms per frame)':
        'Dateinamen (%.1f ms pro Bild)',
    'flow at quarter resolution':
        'Fluss in viertel Auflösung',
    'frame 0':
        'Bild 0',
    'frame rate in the file header (%.1f ms per frame)':
        'Bildrate im Dateikopf (%.1f ms pro Bild)',
    'global shift only (comparison)':
        'nur globale Verschiebung (Vergleich)',
    'language of the messages (default: system)':
        'Sprache der Meldungen (Standard: System)',
    'lower':
        'unterer',
    'next to the video':
        'neben dem Video',
    'no data yet':
        'noch keine Daten',
    'no dispersion correction':
        'keine Dispersionskorrektur',
    'no known values':
        'keine bekannten Werte',
    'not readable, ':
        'nicht lesbar, ',
    'pause(s) between the files: %s min':
        'Pause(n) zwischen den Dateien: %s min',
    'polar axis in degrees (otherwise automatic)':
        'Polachse in Grad (sonst automatisch)',
    'ready':
        'bereit',
    'select per image region':
        'Auswahl pro Bildregion',
    'settings file (%.2f ms per frame)':
        'Einstellungsdatei (%.2f ms pro Bild)',
    'settings from %s%s: %s':
        'Einstellungen aus %s%s: %s',
    'tilt %+.1f° (given, > 0 = upper pole towards us)':
        'Neigung %+.1f° (vorgegeben, > 0 = oberer Pol zu uns)',
    'tilt %.1f° (ephemeris %s), which pole faces us: while stacking':
        'Neigung %.1f° (Ephemeride %s), welcher Pol zu uns zeigt: beim Stacken',
    'tilt of the axis towards Earth in degrees, > 0 = upper pole towards us (otherwise automatic from the ephemeris)':
        'Neigung der Achse zur Erde in Grad, > 0 = oberer Pol zu uns (sonst automatisch aus Ephemeride)',
    'to the left':
        'nach links',
    'to the right':
        'nach rechts',
    'today':
        'heute',
    'towards us':
        'zu uns',
    'upper':
        'oberer',
    'upwards':
        'nach oben',
    'with --combine: reference from all videos (default: first video only, with derotation the video with the best image quality)':
        'mit --combine: Referenz aus allen Videos (Standard: nur erstes Video, mit Derotation das Video mit der besten Bildqualität)',
    '⚙ Settings':
        '⚙ Einstellungen',
    'automatic: from the SER file header or the ASIAir settings file (video.avi.txt), otherwise RGGB':
        'automatisch: aus dem SER-Dateikopf oder der ASIAir-Einstellungsdatei (video.avi.txt), sonst RGGB',
    'Bayer pattern (auto: from the SER header or the ASIAir settings file, otherwise RGGB)':
        'Bayer-Muster (auto: aus dem SER-Kopf oder der ASIAir-Einstellungsdatei, sonst RGGB)',
    'the file header':
        'dem Dateikopf',
    'from the file header':
        'aus dem Dateikopf',
    'from %s':
        'aus %s',
    'not stored in the file, default':
        'nicht in der Datei angegeben, Standard',
    'Colour: %s (%s)':
        'Farbe: %s (%s)',
    'mono':
        'mono',
    'Stacking with %d instead of %d workers (free memory %.1f GB)':
        'Stacking mit %d statt %d Workern (freier Speicher %.1f GB)',
    'Out of memory: stacking again with %d workers':
        'Speicher reicht nicht: Stacking erneut mit %d Workern',
    'Not enough memory for stacking':
        'Nicht genug Speicher für das Stacking',
    'Arrow: clouds move %s (%s)':
        'Pfeil: Wolken ziehen %s (%s)',
    'given':
        'vorgegeben',
    'found in the last stacking':
        'beim letzten Stacken ermittelt',
    'Direction of rotation: found while stacking (automatic)':
        'Drehrichtung: wird beim Stacken ermittelt (automatisch)',
    'found automatically':
        'automatisch ermittelt',
    # 0.12.0 impact check
    'Impact check': 'Impakt-Prüfung',
    'Search for impact flashes (planet)': 'Nach Impakt-Blitzen suchen (Planet)',
    'Checks ALL frames for short point-like flashes (impacts on Jupiter / Saturn).\nResult in the log and as <name>_impact.png / .json next to the stack.': 'Prüft ALLE Frames auf kurze punktförmige Blitze (Einschläge auf Jupiter / Saturn).\nErgebnis im Protokoll und als <Name>_impact.png / .json neben dem Stack.',
    'Impact flash?': 'Impakt-Blitz?',
    '%d possible impact flash(es) found in %s.\n\nStrongest: frame %d at %.2f s, %.1f sigma, x=%.0f y=%.0f.\n\nPlease check the frames around it; details in the log and in %s': '%d möglicher Impakt-Blitz/Blitze in %s gefunden.\n\nStärkster: Frame %d bei %.2f s, %.1f Sigma, x=%.0f y=%.0f.\n\nBitte die Frames in der Umgebung prüfen; Details im Protokoll und in %s',
    'Impact check: %d frames, flash size %.1f px, averaged over %d frames%s, threshold %.1f sigma: %.1f s': 'Impakt-Prüfung: %d Frames, Blitzgröße %.1f px, gemittelt über %d Frames%s, Schwelle %.1f Sigma: %.1f s',
    ', sliding median over %.0f s': ', gleitender Median über %.0f s',
    'Impact check: no flash found (largest %.1f sigma in frame %d)': 'Impakt-Prüfung: kein Blitz gefunden (größter Wert %.1f Sigma in Frame %d)',
    'IMPACT FLASH? frames %d-%d, maximum in frame %d at %.2f s, %.1f sigma, at x=%.0f y=%.0f in the frame (%+.2f / %+.2f planet radii from the centre)': 'IMPAKT-BLITZ? Frames %d-%d, Maximum in Frame %d bei %.2f s, %.1f Sigma, bei x=%.0f y=%.0f im Frame (%+.2f / %+.2f Planetenradien vom Zentrum)',
    'Impact check: no planet found': 'Impakt-Prüfung: kein Planet gefunden',
    'Impact check failed: %s': 'Impakt-Prüfung fehlgeschlagen: %s',
    'Impact check saved: %s.png / .json': 'Impakt-Prüfung gespeichert: %s.png / .json',
    'Impact report could not be saved: %s': 'Impakt-Bericht konnte nicht gespeichert werden: %s',
    'threshold %.1f sigma': 'Schwelle %.1f Sigma',
    'largest significance per frame (sigma) over the time (s)': 'größte Signifikanz pro Frame (Sigma) über die Zeit (s)',
    'search all frames for impact flashes (planet mode)': 'alle Frames nach Impakt-Blitzen durchsuchen (Planetenmodus)',
    'threshold for impact flashes in sigma (default 7)': 'Schwelle für Impakt-Blitze in Sigma (Standard 7)',
    # 0.13.0 impact check on the Moon
    'Search for impact flashes': 'Nach Impakt-Blitzen suchen',
    'Checks ALL frames for short point-like flashes: planet mode on Jupiter / Saturn, Moon mode on the night side (earthshine).\nResult in the log and in the folder "Impacts" next to the stack (report, time curves, video clips).': 'Prüft ALLE Frames auf kurze punktförmige Blitze: im Planetenmodus auf Jupiter / Saturn, im Mondmodus auf der Nachtseite (Erdschein).\nErgebnis im Protokoll und im Ordner „Impacts“ neben dem Stack (Bericht, Zeitkurven, Videoausschnitte).',
    'search all frames for impact flashes (planet: Jupiter / Saturn, Moon: night side)': 'alle Frames nach Impakt-Blitzen durchsuchen (Planet: Jupiter / Saturn, Mond: Nachtseite)',
    'Impact check: no dark (night) side in the image, nothing to search': 'Impakt-Prüfung: keine dunkle (Nacht-)Seite im Bild, nichts zu durchsuchen',
    'Impact check (Moon): %d frames, dark area %.0f %% of the image, flash size %.1f px, threshold %.1f sigma: %.1f s': 'Impakt-Prüfung (Mond): %d Frames, dunkle Fläche %.0f %% des Bildes, Blitzgröße %.1f px, Schwelle %.1f Sigma: %.1f s',
    'Impact check: %d candidate(s) sorted out (single pixel %d, longer than %.1f s %d, moving object %d, fixed place on the sensor %d)': 'Impakt-Prüfung: %d Kandidat(en) aussortiert (Einzelpixel %d, länger als %.1f s %d, bewegtes Objekt %d, feste Stelle auf dem Sensor %d)',
    'IMPACT FLASH? frames %d-%d, maximum in frame %d at %.2f s, %.1f sigma, at x=%.0f y=%.0f in the frame': 'IMPAKT-BLITZ? Frames %d-%d, Maximum in Frame %d bei %.2f s, %.1f Sigma, bei x=%.0f y=%.0f im Frame',
    # 0.14.0 impact curves / clips
    'significance at this place (sigma), time from the maximum (s)': 'Signifikanz an dieser Stelle (Sigma), Zeit ab dem Maximum (s)',
    'brightness against the reference (%)': 'Helligkeit gegenüber der Referenz (%)',
    'frame %d, %.1f sigma': 'Frame %d, %.1f Sigma',
    'Impact clip could not be written: %s': 'Impakt-Videoausschnitt konnte nicht geschrieben werden: %s',
    'Impact check: time curves and video clips: %s': 'Impakt-Prüfung: Zeitkurven und Videoausschnitte: %s',
    # 0.14.3
    'Moons outside the planet\'s disk: %d found, none moves noticeably (no tracking needed)': 'Monde außerhalb der Planetenscheibe: %d gefunden, keiner bewegt sich merklich (keine Nachführung nötig)',
    # 0.15.0 automatic settings
    'Region size for the local selection: %d px (automatic)': 'Regionsgröße für die lokale Auswahl: %d px (automatisch)',
    'region size in px for --local (default: automatic)': 'Regionsgröße in px für --local (Standard: automatisch)',
    'Wind gusts: %d frames rejected (more than %.0f px away from the position of the neighbouring frames)': 'Windstöße: %d Bilder verworfen (mehr als %.0f px von der Position der Nachbarbilder entfernt)',
    'Frame offset (pixels), ±%.0f px; red = rejected, orange = wind gust': 'Bildversatz (Pixel), ±%.0f px; rot = verworfen, orange = Windstoß',
    'Sharpest frame %d lies %.0f px away from the typical position (wind gust?) - alignment again against frame %d': 'Schärfstes Bild %d liegt %.0f px neben der typischen Position (Windstoß?) - Ausrichtung erneut gegen Bild %d',
    ', %d incomplete frame(s) at the end skipped': ', %d unvollständige(s) Bild(er) am Ende übersprungen',
    ', only %d of %d frames from the header found': ', nur %d von %d Bildern laut Header gefunden',
    'Planet cut off by the frame edge: %d frames rejected': 'Planet vom Bildrand abgeschnitten: %d Bilder verworfen',
    # 0.16.0 image folders
    'no read() or EXTENSIONS': 'kein read() oder EXTENSIONS',
    'plug-in %s': 'Plug-in %s',
    'built-in': 'eingebaut',
    'No readable images in the folder %s': 'Keine lesbaren Bilder im Ordner %s',
    'folder: %d %s images, %s, %s': 'Ordner: %d %s-Bilder, %s, %s',
    'recording times of the images': 'Aufnahmezeiten der Bilder',
    'Canon burst: 30 frames/s': 'Canon-Serie: 30 Bilder/s',
    '%s has a different image size (%s instead of %dx%d)': '%s hat eine andere Bildgröße (%s statt %dx%d)',
    'Add image folder…': 'Bildordner hinzufügen…',
    'A folder of single images (TIFF, PNG, FITS, DNG, CR2, CR3, ...) is\nstacked like one video. Other formats: reader plug-ins in the\nfolder "plugins" (see plugins/README.txt).': 'Ein Ordner mit Einzelbildern (TIFF, PNG, FITS, DNG, CR2, CR3, ...) wird\nwie ein Video gestackt. Andere Formate: Lese-Plug-ins im Ordner\n„plugins“ (siehe plugins/README.txt).',
    'Choose a folder with images': 'Ordner mit Bildern wählen',
    'Plug-in %s could not be loaded: %s': 'Plug-in %s konnte nicht geladen werden: %s',
    'videos (AVI, SER) or folders of single images (TIFF, PNG, FITS, DNG, CR2, ...)': 'Videos (AVI, SER) oder Ordner mit Einzelbildern (TIFF, PNG, FITS, DNG, CR2, ...)',
    'Minimum overlap': 'Mindest-Überlappung',
    'Crop edges below': 'Ränder beschneiden ab',
    'Only common overlap (like PSS)': 'Nur gemeinsamer Überlapp (wie PSS)',
    'Keeps only the part of the image that ALL frames cover (no thin edges\nfrom few frames). With strong drift much of the field is lost.\nReplaces "Crop edges below". Planet mode never cuts the planet.':
        'Behält nur den Teil des Bildes, den ALLE Bilder abdecken (keine dünn belegten\nRänder). Bei starker Drift geht viel Bildfeld verloren.\nErsetzt „Ränder beschneiden ab“. Im Planetenmodus wird nie in den Planeten geschnitten.',
    'keep only the area covered by all frames (like PSS)': 'nur die Fläche behalten, die alle Bilder abdecken (wie PSS)',
    'Only the common overlap of all frames is kept': 'Nur der gemeinsame Überlapp aller Bilder wird behalten',
    'Frames that share less than this fraction with the reference\n(planet at the frame edge, gust of wind) are rejected.': 'Bilder, die weniger als diesen Anteil mit der Referenz gemeinsam haben\n(Planet am Bildrand, Windstoß), werden verworfen.',
    'Image edges covered by fewer than this fraction of the frames\nare cropped. In planet mode the crop never cuts into the planet.': 'Bildränder, die von weniger als diesem Anteil der Bilder bedeckt sind,\nwerden abgeschnitten. Im Planetenmodus wird nie in den Planeten geschnitten.',
    '%s has a different size (%s instead of %s)': '%s hat eine andere Größe (%s statt %s)',
    'Calibration file %s cannot be read: %s': 'Kalibrierdatei %s kann nicht gelesen werden: %s',
    'Calibration file not found: %s': 'Kalibrierdatei nicht gefunden: %s',
    'Calibration: dark %s subtracted pixel by pixel (%d frames, mean %.1f)': 'Kalibrierung: Dark %s pixelweise abgezogen (%d Bilder, Mittel %.1f)',
    'Calibration: flat %s (%d frames), darkest place %.0f %% of the mean': 'Kalibrierung: Flat %s (%d Bilder), dunkelste Stelle %.0f %% des Mittels',
    'Calibration: offset %.1f subtracted (median of %s, %d frames)': 'Kalibrierung: Offset %.1f abgezogen (Median von %s, %d Bilder)',
    'Choose a file': 'Datei wählen',
    'Choose a folder': 'Ordner wählen',
    'Dark / bias': 'Dark / Bias',
    'Dark or bias: one image (TIFF, FITS, ...), a video or a folder\nof images (averaged). Same camera settings as the frames.': 'Dark oder Bias: ein Einzelbild (TIFF, FITS, ...), ein Video oder ein Bildordner\n(wird gemittelt). Gleiche Kameraeinstellungen wie die Aufnahme.',
    'Flat': 'Flat',
    'Flat: one image, a video or a folder of images (averaged).\nCorrects dust shadows and vignetting.': 'Flat: ein Einzelbild, ein Video oder ein Bildordner (wird gemittelt).\nKorrigiert Staubschatten und Vignettierung.',
    'Offset only: one number, the median of the dark / bias, is subtracted\n(enough for short exposures). Whole dark: subtracted pixel by pixel\n(also thermal signal and hot pixels of long exposures).\nThe dark is subtracted from the frames and from the flat.': 'Nur Offset: eine Zahl, der Median des Darks / Bias, wird abgezogen\n(reicht bei kurzen Belichtungen). Ganzes Dark: pixelweise abgezogen\n(auch Wärmesignal und Hotpixel langer Belichtungen).\nDas Dark wird von den Bildern und vom Flat abgezogen.',
    'Subtract': 'Abziehen',
    'The flat %s is too dark (after subtracting the dark)': 'Das Flat %s ist zu dunkel (nach Abzug des Darks)',
    'dark or bias: image, video or folder of images (averaged)': 'Dark oder Bias: Bild, Video oder Bildordner (gemittelt)',
    'flat: image, video or folder of images (averaged)': 'Flat: Bild, Video oder Bildordner (gemittelt)',
    'none': 'keins',
    'offset only (bias)': 'nur Offset (Bias)',
    'offset: subtract only the median of the dark (bias); dark: pixel by pixel': 'offset: nur den Median des Darks abziehen (Bias); dark: pixelweise',
    'whole dark, pixel by pixel': 'ganzes Dark, pixelweise',
    'Note: mode "Moon / surface" is set, but the recording looks like a planet. Moon search, moon tracking and derotation only work in mode "Planet".': 'Hinweis: Modus „Mond / Oberfläche“ ist eingestellt, die Aufnahme sieht aber nach einem Planeten aus. Mondsuche, Nachführung der Monde und Derotation arbeiten nur im Modus „Planet“.',
    'Mode: %s': 'Modus: %s',
    'Moons: search switched off in the settings': 'Monde: Suche in den Einstellungen ausgeschaltet',
    'Moons outside the planet\'s disk: not searched, only %d frames selected (at least %d needed)': 'Monde außerhalb der Planetenscheibe: nicht gesucht, nur %d Frames ausgewählt (mindestens %d nötig)',
    'Moon outside the planet\'s disk at x=%.0f y=%.0f: motion not measurable in this short / unsteady recording (%.1f ± %.1f px), not tracked': 'Mond außerhalb der Planetenscheibe bei x=%.0f y=%.0f: Bewegung in dieser kurzen / unruhigen Aufnahme nicht messbar (%.1f ± %.1f px), nicht nachgeführt',
    'Best frames: about %d %% recommended for this recording (frames with at least 80 %% of the top sharpness, noise removed); set: %.0f %%': 'Beste Bilder: etwa %d %% empfohlen für diese Aufnahme (Bilder mit mindestens 80 %% der Spitzenschärfe, ohne Rauschanteil); eingestellt: %.0f %%',
    'select per image region (default)': 'Auswahl pro Bildregion (Standard)',
    'select whole frames only (no selection per image region)': 'nur ganze Bilder auswählen (keine Auswahl pro Bildregion)',
    'Central meridian %s at %s UTC (%s)': 'Zentralmeridian %s um %s UTC (%s)',
    'Central meridian %s at %s UTC (reference)': 'Zentralmeridian %s um %s UTC (Referenz)',
    'Central meridian at the reference time %s UTC (%s): %s':
        'Zentralmeridian zur Referenzzeit %s UTC (%s): %s',
    'Central meridian not computed: %s': 'Zentralmeridian nicht berechnet: %s',
    'time from %s': 'Zeit aus %s',
    'time from file name': 'Zeit aus dem Dateinamen',
    'now': 'jetzt',
    'time from SER header': 'Zeit aus dem SER-Dateikopf',
    'Central meridian: no recording time found (only the file date)':
        'Zentralmeridian: keine Aufnahmezeit gefunden (nur Dateidatum)',
    'Longitudes in the grid as soon as the direction of rotation is known':
        'Längengrade im Gitter, sobald die Drehrichtung bekannt ist',
    'Local selection: %d regions, per region the best %.0f %% (about %d frames); together %d frames involved, each only in its regions (%.1f s)':
        'Lokale Auswahl: %d Regionen, je Region die besten %.0f %% (etwa %d Bilder); zusammen %d Bilder beteiligt, jedes nur in seinen Regionen (%.1f s)',
    '%s: %d frames read, about %d of them used per region: %.1f s':
        '%s: %d Bilder gelesen, davon je Region etwa %d verwendet: %.1f s',
    'Weight frames by light (clouds)':
        'Bilder nach Lichtmenge gewichten (Wolken)',
    'Frames dimmed by thin clouds or haze carry less light and are noisier;\nthey count less in the stack (weight proportional to their light).\nUseful with passing cirrus. The ranking itself is never affected by brightness.':
        'Durch Schleierwolken oder Dunst abgedunkelte Bilder haben weniger Licht und mehr Rauschen;\nsie zählen im Stack weniger (Gewicht proportional zur Lichtmenge).\nNützlich bei durchziehenden Cirren. Das Ranking selbst hängt nie von der Helligkeit ab.',
    'do not weight frames by their light (default: darker frames, e.g. behind thin clouds, count less)':
        'Bilder nicht nach Lichtmenge gewichten (Standard: dunklere Bilder, z. B. hinter Schleierwolken, zählen weniger)',
    'rank by the sharpness including its noise part (before 0.18.7)':
        'Ranking mit Schärfe einschließlich Rauschanteil (wie vor 0.18.7)',
    'Brightness of the frames: %.0f %% to %.0f %% of the median (5 / 95 %% percentiles)':
        'Helligkeit der Bilder: %.0f %% bis %.0f %% des Medians (5- / 95-%%-Perzentil)',
    'Weighting by light: weights %.2f to %.2f':
        'Gewichtung nach Lichtmenge: Gewichte %.2f bis %.2f',
    'Sharpness (sorted, brightness normalised, noise removed), stacked: %s':
        'Schärfe (sortiert, helligkeitsnormiert, ohne Rauschanteil), gestackt: %s',
    'Ranking with noise-free, brightness independent sharpness, selection global or per image region':
        'Ranking mit rauschbereinigter, helligkeitsunabhängiger Schärfe, Auswahl global oder pro Bildregion',
    'combine RGB: one video each through a red, green and blue filter (filter from the file name, otherwise in this order)':
        'RGB zusammensetzen: je ein Video durch Rot-, Grün- und Blaufilter (Filter aus dem Dateinamen, sonst in dieser Reihenfolge)',
    'Combine RGB (red, green, blue filter)':
        'RGB zusammensetzen (Rot-, Grün-, Blaufilter)',
    'For recordings through three filters: every colour is stacked on its own, with\nderotation all three are rotated to the same time, the middle of the series.\nSaves the colour image and the three single stacks.\nFilter from the file name (R, G, B, red, green, blue), otherwise\nthe order in the list: red, green, blue.':
        'Für Aufnahmen durch drei Filter: Jede Farbe wird einzeln gestackt, mit Derotation\nwerden alle drei auf denselben Zeitpunkt gedreht, die Mitte der Serie.\nGespeichert werden das Farbbild und die drei einzelnen Stacks.\nFilter aus dem Dateinamen (R, G, B, rot, grün, blau), sonst\nReihenfolge in der Liste: Rot, Grün, Blau.',
    '(from the file names)':
        '(aus den Dateinamen)',
    '(from the order in the list)':
        '(nach der Reihenfolge in der Liste)',
    'The filter is not clear for every video. With more than three videos every file name must contain the filter as a separate word, e.g. _R_, _G_, _B_ or red, green, blue.':
        'Der Filter ist nicht bei jedem Video eindeutig. Bei mehr als drei Videos muss er in jedem Dateinamen als eigenes Wort stehen, z. B. _R_, _G_, _B_ oder rot, grün, blau.',
    'red':
        'Rot',
    'green':
        'Grün',
    'blue':
        'Blau',
    'Combine RGB needs at least three videos: red, green and blue':
        'RGB zusammensetzen braucht mindestens drei Videos: Rot, Grün und Blau',
    'Combine RGB: %s':
        'RGB zusammensetzen: %s',
    '%s: colour camera, only its %s channel is used':
        '%s: Farbkamera, nur der Kanal %s wird benutzt',
    'Combine RGB with derotation needs the recording time of every video (settings file, file name or SER header).':
        'RGB zusammensetzen mit Derotation braucht die Aufnahmezeit jedes Videos (Einstellungsdatei, Dateiname oder SER-Kopf).',
    'Common time: %s UTC (middle of %.1f min); red %+.1f, green %+.1f, blue %+.1f min':
        'Gemeinsamer Zeitpunkt: %s UTC (Mitte von %.1f min); Rot %+.1f, Grün %+.1f, Blau %+.1f min',
    'The three recordings have no common field':
        'Die drei Aufnahmen haben kein gemeinsames Bildfeld',
    'Note: moons and shadows are not visible at the calculated place, they are not corrected. Please check the recording time (clock, time zone).':
        'Hinweis: Monde und Schatten sind an der berechneten Stelle nicht zu sehen, sie werden nicht korrigiert. Bitte die Aufnahmezeit prüfen (Uhr, Zeitzone).',
    'Moons and shadows: found %.1f px beside the calculated place':
        'Monde und Schatten: %.1f px neben der berechneten Stelle gefunden',
    'filters from the file names':
        'Filter aus den Dateinamen',
    'filters from the order in the list':
        'Filter nach der Reihenfolge in der Liste',
    '%s: mono camera (no Bayer pattern visible)':
        '%s: Mono-Kamera (kein Bayer-Muster zu sehen)',
    'The recordings lie too far apart: %.0f min from the common time, at most %.0f min. Please choose one red, green and blue series.':
        'Die Aufnahmen liegen zu weit auseinander: %.0f min vom gemeinsamen Zeitpunkt, höchstens %.0f min. Bitte eine zusammengehörige Serie Rot, Grün, Blau wählen.',
    'Polar axis: red %.1f°, green %.1f°, blue %.1f°, used %.1f°':
        'Polachse: Rot %.1f°, Grün %.1f°, Blau %.1f°, verwendet %.1f°',
    'Match of the colours after derotation: ':
        'Übereinstimmung der Farben nach der Derotation: ',
    'Note: moons outside the planet\'s disk moved between the colours, they appear once per colour.':
        'Hinweis: Monde außerhalb der Planetenscheibe haben sich zwischen den Farben bewegt, sie erscheinen einmal je Farbe.',
    '%s shifted onto green by %+.2f/%+.2f px (y/x)':
        '%s um %+.2f/%+.2f px (y/x) auf Grün verschoben',
    'Note: the measured places of moons and shadows do not fit together in the three colours (%.1f px), they are not corrected':
        'Hinweis: Die gemessenen Orte der Monde und Schatten passen in den drei Farben nicht zusammen (%.1f px), sie werden nicht korrigiert',
    'Derotation of the %s recording failed':
        'Derotation der Aufnahme %s ist fehlgeschlagen',
    '  %s: at the limb in one of the colours or at the common time, not corrected':
        '  %s: in einer der Farben oder zum gemeinsamen Zeitpunkt am Rand, nicht korrigiert',
    '  %s: not inside the field in every colour, not corrected':
        '  %s: nicht in jeder Farbe im Bildfeld, nicht korrigiert',
    '  %s: moves with the clouds, no correction needed':
        '  %s: wandert mit den Wolken, keine Korrektur nötig',
    '  %s: moved by %.1f / %.1f / %.1f px (red / green / blue) to its place at the common time':
        '  %s: um %.1f / %.1f / %.1f px (Rot / Grün / Blau) an den Ort zum gemeinsamen Zeitpunkt gesetzt',
    'Note: the %s image could not be aligned exactly with the green one':
        'Hinweis: Das Bild %s ließ sich nicht genau auf das grüne ausrichten',
    'clouds to the right':
        'Wolken nach rechts',
    'clouds to the left':
        'Wolken nach links',
}

ES = {
    'WARNING: derotation is off! %s rotates by about %.0f pixels in %.1f min (radius %.0f px). Without derotation the result gets blurred from about %.1f min on.':
        'AVISO: ¡la derrotación está desactivada! %s gira unos %.0f píxeles en %.1f min (radio %.0f px). Sin derrotación el resultado sale borroso a partir de unos %.1f min.',
    'Note: derotation is off. If this is Jupiter, it rotates by about %.0f pixels in %.1f min (radius %.0f px); more than %.1f min need derotation.':
        'Nota: la derrotación está desactivada. Si es Júpiter, gira unos %.0f píxeles en %.1f min (radio %.0f px); a partir de %.1f min hace falta la derrotación.',
    'Please set "Mode" to "Planet" and "Derotation" to "%s".':
        'Ponga «Modo» en «Planeta» y «Derrotación» en «%s».',
    'Please set "Derotation" to "%s".':
        'Ponga «Derrotación» en «%s».',
    ' (+%d more)':
        ' (+%d más)',
    ' (first video only)':
        ' (solo el primer vídeo)',
    ' (given)':
        ' (indicado)',
    ' (lower pole towards us)':
        ' (polo inferior hacia nosotros)',
    ' (per region)':
        ' (por región)',
    ' (upper pole towards us)':
        ' (polo superior hacia nosotros)',
    ' (upside down)':
        ' (invertido)',
    ' (video %d, best image quality)':
        ' (vídeo %d, mejor calidad de imagen)',
    ' / upper pole %s':
        ' / polo superior %s',
    '%d frames':
        '%d imágenes',
    '%d of %d frames':
        '%d de %d imágenes',
    '%d videos combined: %s frames':
        '%d vídeos combinados: %s imágenes',
    '%d x %d, %d frames':
        '%d x %d, %d imágenes',
    '%dx%d, %d frames, ':
        '%dx%d, %d imágenes, ',
    '%s has a different frame size (%dx%d instead of %dx%d)':
        '%s tiene otro tamaño de imagen (%dx%d en lugar de %dx%d)',
    '%s of %d frames: %.1f s':
        '%s de %d imágenes: %.1f s',
    '%s: %d frames, %dx%d':
        '%s: %d imágenes, %dx%d',
    '%s: %d frames, %dx%d%s':
        '%s: %d imágenes, %dx%d%s',
    ', colour':
        ', color',
    '2nd pass with the reference from the warp corrected stack':
        '2.ª pasada con la referencia del apilado corregido con warp',
    'AVI without video format':
        'AVI sin formato de vídeo',
    'Add videos…':
        'Añadir vídeos…',
    'Alignment':
        'Alineación',
    'Binning 2x2 (oversampled recordings)':
        'Binning 2x2 (grabaciones sobremuestreadas)',
    'Every 2x2 pixels become one pixel (mean), result half size.\nFor recordings finer than the optics can resolve, e.g. mono camera\nwith IR filter at long focal length: no detail lost, 4x faster, less noise.\nColour cameras: one colour pixel per Bayer cell.':
        'Cada 2x2 píxeles se promedian en un píxel, resultado a la mitad de tamaño.\nPara grabaciones más finas de lo que resuelve la óptica, p. ej. cámara mono\ncon filtro IR a focal larga: sin pérdida de detalle, 4x más rápido, menos ruido.\nCámaras a color: un píxel de color por celda Bayer.',
    '2x2 binning of every frame (oversampled recordings, result half size)':
        'binning 2x2 de cada fotograma (grabaciones sobremuestreadas, resultado a la mitad de tamaño)',
    'Binning 2x2: %dx%d':
        'Binning 2x2: %dx%d',
    'colour from each Bayer cell':
        'color de cada celda Bayer',
    'All videos as one recording (4 GB parts)':
        'Combinar todos los vídeos (partes de 4 GB)',
    'Analysis':
        'Análisis',
    'Analysis: %.1f s':
        'Análisis: %.1f s',
    'Attention: frame size differs from the first video (%dx%d): %s - these videos cannot be stacked together.':
        'Atención: tamaño de imagen distinto del primer vídeo (%dx%d): %s - estos vídeos no se pueden apilar juntos.',
    'Bayer pattern':
        'Patrón Bayer',
    'Best frames':
        'Mejores imágenes',
    'Cancel':
        'Cancelar',
    'Cancelled.':
        'Cancelado.',
    'Cannot open the video':
        'No se puede abrir el vídeo',
    'Cannot open video: %s':
        'No se puede abrir el vídeo: %s',
    'Choose a video':
        'Elija un vídeo',
    'Choose videos':
        'Elegir vídeos',
    'Clouds move to the left':
        'Las nubes se mueven a la izquierda',
    'Clouds move to the right':
        'Las nubes se mueven a la derecha',
    'Combine several videos into one recording, even with a rotated camera':
        'Combinar varios vídeos en una grabación, incluso con la cámara girada',
    'Compressed AVI (%r)':
        'AVI comprimido (%r)',
    'Contact:':
        'Contacto:',
    'Correct atmospheric dispersion':
        'Corregir la dispersión atmosférica',
    'Date (newest first)':
        'Fecha (más reciente primero)',
    'Date (oldest first)':
        'Fecha (más antigua primero)',
    'Derotation':
        'Derrotación',
    'Derotation %s: recording time %.1f min (time from %s), rotation %.1f°, axis %.1f°%s, radius %.0f px':
        'Derrotación %s: duración %.1f min (tiempo de %s), giro %.1f°, eje %.1f°%s, radio %.0f px',
    'Derotation for Jupiter, Saturn and Mars (spheroid geometry, ephemeris, automatic direction)':
        'Derrotación para Júpiter, Saturno y Marte (geometría esferoidal, efemérides, sentido automático)',
    'Note: in front of Jupiter\'s disk: %s. They get blurred, because "Track moons" is off.':
        'Nota: delante del disco de Júpiter: %s. Salen borrosos porque «Seguir lunas» está desactivado.',
    'Moons outside the planet\'s disk, and with derotation "Jupiter" also moons and their\nshadows in front of the disk (ephemeris).':
        'Lunas fuera del disco del planeta y, con la derrotación «Júpiter», también las lunas y sus\nsombras delante del disco (efemérides).',
    'Transits: no moon and no shadow in front of the disk during this recording':
        'Tránsitos: ninguna luna ni sombra delante del disco durante esta grabación',
    'Transits: failed (%s), not corrected':
        'Tránsitos: error (%s), sin corrección',
    'Transits: no recording time found, moons and shadows in front of the disk are not corrected':
        'Tránsitos: no se encontró la hora de grabación, las lunas y sombras delante del disco no se corrigen',
    'Ganymede': 'Ganímedes',
    'Io': 'Ío',
    'Callisto': 'Calisto',
    'Europa': 'Europa',
    'shadow of %s':
        'sombra de %s',
    'Transits: in front of the disk according to the ephemeris: %s':
        'Tránsitos: delante del disco según las efemérides: %s',
    'Transits: they move at most %.1f px relative to the clouds, no correction needed':
        'Tránsitos: se mueven como máximo %.1f px respecto a las nubes, no hace falta corrección',
    'Moons in front of the disk':
        'Lunas delante del disco',
    'Note: these moons cannot be measured in front of the clouds; the correction relies on the recording time (clock right within a few minutes).':
        'Nota: estas lunas no se pueden medir delante de las nubes; la corrección se basa en la hora de grabación (el reloj debe ir bien, con pocos minutos de error).',
    'Note: none of them is visible at the calculated place, no correction. Please check the recording time (clock, time zone).':
        'Nota: ninguna se ve en el lugar calculado, sin corrección. Compruebe la hora de grabación (reloj, zona horaria).',
    '  %s: moves only %.1f px relative to the clouds, no correction needed':
        '  %s: solo se mueve %.1f px respecto a las nubes, no hace falta corrección',
    '  %s: found %.1f px beside the calculated place, moves %.1f px relative to the clouds':
        '  %s: encontrada a %.1f px del lugar calculado, se mueve %.1f px respecto a las nubes',
    '  %s: not clearly visible, not corrected':
        '  %s: no se ve claramente, sin corrección',
    '  %s: hardly stands out from the clouds, corrected along the calculated track, moves %.1f px relative to the clouds':
        '  %s: apenas destaca sobre las nubes, corregido según la trayectoria calculada, se mueve %.1f px respecto a las nubes',
    '  %s: at the limb at the reference time, not corrected':
        '  %s: en el limbo en el momento de referencia, sin corrección',
    'Transits: clouds and spots are stacked separately, each along its own track (%.1f s)':
        'Tránsitos: las nubes y las lunas / sombras se apilan por separado, cada una en su trayectoria (%.1f s)',
    'Derotation prepared: %.1f s':
        'Derrotación preparada: %.1f s',
    'Derotation: %s pole in the image is tilted %.1f° towards us':
        'Derrotación: el polo %s de la imagen está inclinado %.1f° hacia nosotros',
    'Derotation: axis %.1f°, %.1f min, clouds %s, tilt %.1f°%s':
        'Derrotación: eje %.1f°, %.1f min, nubes %s, inclinación %.1f°%s',
    'Derotation: clouds move %s in the image (automatic)':
        'Derrotación: las nubes se mueven %s en la imagen (automático)',
    'Derotation: clouds move %s in the image (given)':
        'Derrotación: las nubes se mueven %s en la imagen (indicado)',
    'Derotation: direction of rotation uncertain (difference %.4f). With %.1f° rotation a wrong direction makes at most about %.1f px; otherwise set it under "Direction".':
        'Derrotación: sentido de giro dudoso (diferencia %.4f). Con %.1f° de giro un sentido equivocado supone como mucho unos %.1f px; si no, indíquelo en "Sentido".',
    'Derotation: long recording (%.0f min) - reference only from the middle videos (%s)':
        'Derrotación: grabación larga (%.0f min) - referencia solo de los vídeos centrales (%s)',
    'Derotation: match early/late: ':
        'Derrotación: coincidencia inicio/final: ',
    'Derotation: reference from video %d of %d (best image quality: %s)':
        'Derrotación: referencia del vídeo %d de %d (mejor calidad de imagen: %s)',
    'Derotation: reference time %.1f min after start (recording %.1f min)':
        'Derrotación: momento de referencia %.1f min tras el inicio (grabación %.1f min)',
    'Derotation: rotation too small, not needed':
        'Derrotación: giro demasiado pequeño, no hace falta',
    'Derotation: tilt of the axis towards Earth %+.1f° (given)':
        'Derrotación: inclinación del eje hacia la Tierra %+.1f° (indicada)',
    'Derotation: tilt of the axis towards Earth %.1f° (ephemeris, %s %s)':
        'Derrotación: inclinación del eje hacia la Tierra %.1f° (efemérides, %s %s)',
    'Direction':
        'Sentido',
    'Direction of the polar axis in the image (0° = horizontal, 90° = vertical).\nautomatic: from the direction of the belts.':
        'Dirección del eje polar en la imagen (0° = horizontal, 90° = vertical).\nautomático: a partir de la dirección de las bandas.',
    'Dispersion corrected: red %+.2f/%+.2f px, blue %+.2f/%+.2f px (y/x)':
        'Dispersión corregida: rojo %+.2f/%+.2f px, azul %+.2f/%+.2f px (y/x)',
    'Error in a stacking process (see console)':
        'Error en un proceso de apilado (ver consola)',
    'First frame: axis %.1f°%s, radius %.0f px\n%s':
        'Primera imagen: eje %.1f°%s, radio %.0f px\n%s',
    'Frame':
        'Imagen',
    'Frame size':
        'Tamaño de imagen',
    'Free software under the GNU General Public License v3 or later. Without any warranty.<br>Uses PyQt (GPL v3), Qt (LGPL v3), OpenCV (Apache 2.0) and NumPy (BSD).':
        'Software libre bajo la GNU General Public License v3 o posterior. Sin ninguna garantía.<br>Usa PyQt (GPL v3), Qt (LGPL v3), OpenCV (Apache 2.0) y NumPy (BSD).',
    'Global alignment':
        'Alineación global',
    'Global alignment by phase correlation, even with large jumps caused by wind':
        'Alineación global por correlación de fase, incluso con grandes saltos por el viento',
    'Global alignment: %.1f s, jumps up to %.0f px, %d of %d frames rejected':
        'Alineación global: %.1f s, saltos de hasta %.0f px, %d de %d imágenes descartadas',
    'In which direction do the cloud features move in the video (as\nWarpStacker shows the image)? automatic: comparison of early and\nlate frames. Rule of thumb without a mirror (no star diagonal):\nnorth up -> to the right, south up -> to the left.\nA star diagonal reverses this. Jupiter: the GRS lies in the south.':
        '¿Hacia dónde se mueven las nubes en el vídeo (tal como\nWarpStacker muestra la imagen)? automático: comparación de las\nimágenes iniciales y finales. Regla sin espejo (sin diagonal):\nnorte arriba -> a la derecha, sur arriba -> a la izquierda.\nUna diagonal lo invierte. Júpiter: la GMR está en el sur.',
    'Language':
        'Idioma',
    'Licences (folder licenses)':
        'Licencias (carpeta licenses)',
    'Local selection: %d regions, %d frames involved (%.1f s)':
        'Selección local: %d regiones, %d imágenes usadas (%.1f s)',
    'Manual: %s (not found)':
        'Manual: %s (no encontrado)',
    'Mode':
        'Modo',
    'Moon / surface':
        'Luna / superficie',
    'Moon outside the planet\'s disk at x=%.0f y=%.0f: moves %.1f px, S/N per frame about %.1f':
        'Luna fuera del disco del planeta en x=%.0f y=%.0f: se mueve %.1f px, S/R por imagen aprox. %.1f',
    'Moon outside the planet\'s disk at x=%.0f y=%.0f: no measurable motion (%.1f ± %.1f px), no tracking needed':
        'Luna fuera del disco del planeta en x=%.0f y=%.0f: sin movimiento medible (%.1f ± %.1f px), no hace falta seguirla',
    'Moon tracking, hot/cold pixel removal, atmospheric dispersion correction':
        'Seguimiento de lunas, eliminación de píxeles calientes/fríos, corrección de la dispersión atmosférica',
    'Moons outside the planet\'s disk: %d found and tracked (%.1f s)':
        'Lunas fuera del disco del planeta: %d encontradas y seguidas (%.1f s)',
    'Moons outside the planet\'s disk: none found':
        'Lunas fuera del disco del planeta: no se encontró ninguna',
    'Moons outside the planet\'s disk: the thin ring is left out of the search (moons in front of it are not tracked)':
        'Lunas fuera del disco del planeta: el anillo fino queda fuera de la búsqueda (las lunas delante del anillo no se siguen)',
    'Moons outside the planet\'s disk: none to track':
        'Lunas fuera del disco del planeta: ninguna que seguir',
    'Moons outside the planet\'s disk: object at x=%.0f y=%.0f too close to the planet, not tracked':
        'Lunas fuera del disco del planeta: objeto en x=%.0f y=%.0f demasiado cerca del planeta, no se sigue',
    'Moons outside the planet\'s disk: search failed (%s), no tracking':
        'Lunas fuera del disco del planeta: fallo en la búsqueda (%s), sin seguimiento',
    'Moons outside the planet\'s disk: track at x=%.0f y=%.0f rejected (moves %.0f px, too fast)':
        'Lunas fuera del disco del planeta: trayectoria en x=%.0f y=%.0f descartada (se mueve %.0f px, demasiado rápido)',
    'No frames in the video':
        'No hay imágenes en el vídeo',
    'No image data found in the AVI':
        'No se encontraron datos de imagen en el AVI',
    'Normalise brightness':
        'Igualar el brillo',
    'Not a SER file':
        'No es un archivo SER',
    'Not an AVI file':
        'No es un archivo AVI',
    'Note: according to %s the Bayer pattern is %s, set is %s':
        'Aviso: según %s el patrón Bayer es %s, el ajustado es %s',
    'Note: parts of the planet are only contained in some of the frames (planet near the frame edge in some videos) - more noise there.':
        'Aviso: partes del planeta solo aparecen en algunas imágenes (planeta cerca del borde en algunos vídeos) - ahí hay más ruido.',
    'Off':
        'No',
    'Open the manual (PDF)':
        'Abrir el manual (PDF)',
    'Output folder':
        'Carpeta de salida',
    'Parallel on all processor cores, videos > 4 GB read directly from the file':
        'En paralelo en todos los núcleos, vídeos > 4 GB leídos directamente del archivo',
    'Pass 1 stacks against the reference from the best frames.\nPass 2 takes the warp corrected result as the new\nreference and stacks all frames again.':
        'La pasada 1 apila contra la referencia de las mejores imágenes.\nLa pasada 2 toma el resultado corregido con warp como nueva\nreferencia y apila todas las imágenes otra vez.',
    'Pass 2: new reference from the warp corrected stack':
        'Pasada 2: nueva referencia del apilado corregido con warp',
    'Planet':
        'Planeta',
    'Planet geometry in the first frame cannot be determined: %s':
        'No se puede determinar la geometría del planeta en la primera imagen: %s',
    'Polar axis':
        'Eje polar',
    'Ranking':
        'Clasificación',
    'Ranking with brightness normalised sharpness, selection global or per image region':
        'Clasificación por nitidez normalizada al brillo, selección global o por región de la imagen',
    'Reference':
        'Referencia',
    'Reference image: %.0f s after the start of %s':
        'Imagen de referencia: %.0f s después del inicio de %s',
    'Reference from %d frames%s: %.1f s':
        'Referencia de %d imágenes%s: %.1f s',
    'Remove':
        'Quitar',
    'Remove hot/cold pixels':
        'Eliminar píxeles calientes/fríos',
    'Result':
        'Resultado',
    'Rotate the planet in every frame back to the time of the reference\n(time from file names / frame rate / SER time stamps)':
        'Girar el planeta en cada imagen hasta el momento de la referencia\n(tiempo de los nombres de archivo / velocidad de imagen / marcas de tiempo SER)',
    'Rotation between the videos: cannot be determined (%s)':
        'Giro entre los vídeos: no se puede determinar (%s)',
    'SER time stamps':
        'marcas de tiempo SER',
    'Saved: %s':
        'Guardado: %s',
    'Searching moons outside the planet\'s disk':
        'Buscando lunas fuera del disco del planeta',
    'Select best frames per image region':
        'Elegir las mejores imágenes por región',
    'Sensor defects':
        'Defectos del sensor',
    'Sensor defects: %d pixels corrected (%d hot, %d cold)':
        'Defectos del sensor: %d píxeles corregidos (%d calientes, %d fríos)',
    'Sensor defects: none found':
        'Defectos del sensor: ninguno',
    'Settings':
        'Ajustes',
    'Sharpness (sorted, brightness normalised), stacked: %s':
        'Nitidez (ordenada, normalizada al brillo), apiladas: %s',
    'Sharpness over time (orange = best %d), end against start: %+.0f %%':
        'Nitidez en el tiempo (naranja = mejores %d), final frente a inicio: %+.0f %%',
    'Skipped (no AVI/SER): %s':
        'Omitidos (no son AVI/SER): %s',
    'Sorting in the file dialog':
        'Orden en el diálogo de archivos',
    'Stack':
        'Apilar',
    'Stacker for planets and the Moon with a warp field.':
        'Apilador para planetas y la Luna con campo warp.',
    'Stacking':
        'Apilado',
    'Stacking %d/2':
        'Apilado %d/2',
    'Stacking of planetary and lunar videos (AVI, SER) without alignment boxes':
        'Apilado de vídeos planetarios y lunares (AVI, SER) sin cajas de alineación',
    'TIFF could not be written: %s':
        'No se pudo escribir el TIFF: %s',
    'The language changes after a restart of WarpStacker.':
        'El idioma cambia al reiniciar WarpStacker.',
    'The reference appears during stacking':
        'La referencia aparece durante el apilado',
    'The result appears during stacking (with two passes already after pass 1)':
        'El resultado aparece durante el apilado (con dos pasadas ya tras la 1.ª)',
    'The videos are sorted by name and stacked together.\nThe reference comes from one video only (rotation).':
        'Los vídeos se ordenan por nombre y se apilan juntos.\nLa referencia procede de un solo vídeo (rotación).',
    'Tilt of the polar axis towards Earth (planetocentric latitude of Earth).\n> 0: the upper pole in the image is tilted towards us.\nautomatic: amount from the built-in ephemeris (date from the\nfile name), which pole faces us is tested while stacking.':
        'Inclinación del eje polar hacia la Tierra (latitud planetocéntrica de la Tierra).\n> 0: el polo superior de la imagen está inclinado hacia nosotros.\nautomático: valor de las efemérides integradas (fecha del nombre\nde archivo); qué polo mira hacia nosotros se prueba al apilar.',
    'Tilt towards Earth':
        'Inclinación hacia la Tierra',
    'Track moons (planet)':
        'Seguir lunas (planeta)',
    'Two passes (reference from the warp stack)':
        'Dos pasadas (referencia del apilado warp)',
    'Two passes (reference from the warp stack), 16 bit TIFF output':
        'Dos pasadas (referencia del apilado warp), salida TIFF de 16 bits',
    'Unsupported bit depth %d':
        'Profundidad de bits no soportada: %d',
    'Video %d: axis %.1f° (first video %.1f°) -> image rotated by %+.1f°%s (match %.3f, unturned %.3f, other side %.3f)':
        'Vídeo %d: eje %.1f° (primer vídeo %.1f°) -> imagen girada %+.1f°%s (coincidencia %.3f, sin girar %.3f, al revés %.3f)',
    'Video %d: no reliable rotation found (match %.3f, unturned %.3f) -> not rotated':
        'Vídeo %d: no se encontró un giro fiable (coincidencia %.3f, sin girar %.3f) -> sin girar',
    'Video %d: same orientation as the first video (match %.3f)':
        'Vídeo %d: misma orientación que el primer vídeo (coincidencia %.3f)',
    'Video %d: turned by %+.1f° against the first video%s (cross correlation %.3f, unturned %.3f) -> turned back':
        'Vídeo %d: girado %+.1f° respecto al primer vídeo%s (correlación cruzada %.3f, sin girar %.3f) -> girado de vuelta',
    'Video %d (%s) does not show the same planet as the first video (%s): size %.0f%%, shape difference %.2f (same planet: size 77-130%%, shape up to %.2f). Stacking stopped - please combine only videos of the same object.':
        'El vídeo %d (%s) no muestra el mismo planeta que el primero (%s): tamaño %.0f%%, diferencia de forma %.2f (mismo planeta: tamaño 77-130%%, forma hasta %.2f). Apilado cancelado - combine solo vídeos del mismo objeto.',
    'Video %d: same orientation as the first video (cross correlation %.3f)':
        'Vídeo %d: misma orientación que el primer vídeo (correlación cruzada %.3f)',
    'Video %d (%s) does not show the same region as the first video (%s): best cross correlation %.3f at any rotation (same region: about 0.6-1.0, limit 0.45). Stacking stopped - please combine only videos of the same region.':
        'El vídeo %d (%s) no muestra la misma región que el primero (%s): mejor correlación cruzada %.3f con cualquier giro (misma región: aprox. 0.6-1.0, límite 0.45). Apilado cancelado - combine solo vídeos de la misma región.',
    'Note: video %d (%s): %d of %d frames rejected (too little overlap with the reference or wind gusts)':
        'Nota: vídeo %d (%s): %d de %d imágenes descartadas (poco solapamiento con la referencia o ráfagas de viento)',
    'Video %d: orientation not clear (cross correlation %.3f, best %.3f at %+.1f°) -> not turned':
        'Vídeo %d: orientación no clara (correlación cruzada %.3f, mejor %.3f a %+.1f°) -> sin girar',
    'Videos (drag & drop works too):':
        'Vídeos (también arrastrando y soltando):',
    'Warp field: dense optical flow (DIS) per pixel, sub-pixel correction of every frame':
        'Campo warp: flujo óptico denso (DIS) por píxel, corrección subpíxel de cada imagen',
    'WarpStacker %s (console)':
        'WarpStacker %s (consola)',
    'all videos as one recording (e.g. 4 GB parts), sorted by name':
        'todos los vídeos como una grabación (p. ej. partes de 4 GB), ordenados por nombre',
    'assumed 10 ms per frame':
        'se suponen 10 ms por imagen',
    'automatic':
        'automático',
    'away':
        'alejado',
    'cancelling…':
        'cancelando…',
    'clouds %s%s %.4f':
        'nubes %s%s %.4f',
    'date from %s':
        'fecha de %s',
    'date from file name':
        'fecha del nombre de archivo',
    'derotation (planet mode)':
        'derrotación (modo planeta)',
    'derotation: clouds move to the right / left in the image (otherwise automatic)':
        'derrotación: las nubes se mueven a la derecha / izquierda en la imagen (si no, automático)',
    'do not remove hot/cold pixels':
        'no eliminar píxeles calientes/fríos',
    'do not track moons':
        'no seguir lunas',
    'done (%.0f s)':
        'terminado (%.0f s)',
    'downwards':
        'hacia abajo',
    'duration %.1f s':
        'duración %.1f s',
    'exposure %.2f ms':
        'exposición %.2f ms',
    'file date':
        'fecha del archivo',
    'file names (%.1f ms per frame)':
        'nombres de archivo (%.1f ms por imagen)',
    'flow at quarter resolution':
        'flujo a un cuarto de resolución',
    'frame 0':
        'imagen 0',
    'frame rate in the file header (%.1f ms per frame)':
        'velocidad de imagen en la cabecera (%.1f ms por imagen)',
    'global shift only (comparison)':
        'solo desplazamiento global (comparación)',
    'language of the messages (default: system)':
        'idioma de los mensajes (por defecto: el del sistema)',
    'lower':
        'inferior',
    'next to the video':
        'junto al vídeo',
    'no data yet':
        'todavía sin datos',
    'no dispersion correction':
        'sin corrección de dispersión',
    'no known values':
        'sin valores conocidos',
    'not readable, ':
        'no legible, ',
    'pause(s) between the files: %s min':
        'pausa(s) entre los archivos: %s min',
    'polar axis in degrees (otherwise automatic)':
        'eje polar en grados (si no, automático)',
    'ready':
        'listo',
    'select per image region':
        'selección por región de la imagen',
    'settings file (%.2f ms per frame)':
        'archivo de ajustes (%.2f ms por imagen)',
    'settings from %s%s: %s':
        'ajustes de %s%s: %s',
    'tilt %+.1f° (given, > 0 = upper pole towards us)':
        'inclinación %+.1f° (indicada, > 0 = polo superior hacia nosotros)',
    'tilt %.1f° (ephemeris %s), which pole faces us: while stacking':
        'inclinación %.1f° (efemérides %s), qué polo mira hacia nosotros: al apilar',
    'tilt of the axis towards Earth in degrees, > 0 = upper pole towards us (otherwise automatic from the ephemeris)':
        'inclinación del eje hacia la Tierra en grados, > 0 = polo superior hacia nosotros (si no, automática por efemérides)',
    'to the left':
        'a la izquierda',
    'to the right':
        'a la derecha',
    'today':
        'hoy',
    'towards us':
        'hacia nosotros',
    'upper':
        'superior',
    'upwards':
        'hacia arriba',
    'with --combine: reference from all videos (default: first video only, with derotation the video with the best image quality)':
        'con --combine: referencia de todos los vídeos (por defecto: solo el primer vídeo; con derrotación, el vídeo de mejor calidad)',
    '⚙ Settings':
        '⚙ Ajustes',
    'automatic: from the SER file header or the ASIAir settings file (video.avi.txt), otherwise RGGB':
        'automático: de la cabecera del archivo SER o del archivo de ajustes de ASIAir (video.avi.txt), si no RGGB',
    'Bayer pattern (auto: from the SER header or the ASIAir settings file, otherwise RGGB)':
        'patrón Bayer (auto: de la cabecera SER o del archivo de ajustes de ASIAir, si no RGGB)',
    'the file header':
        'la cabecera del archivo',
    'from the file header':
        'de la cabecera del archivo',
    'from %s':
        'de %s',
    'not stored in the file, default':
        'no indicado en el archivo, por defecto',
    'Colour: %s (%s)':
        'Color: %s (%s)',
    'mono':
        'mono',
    'Stacking with %d instead of %d workers (free memory %.1f GB)':
        'Apilado con %d en lugar de %d procesos (memoria libre %.1f GB)',
    'Out of memory: stacking again with %d workers':
        'Memoria insuficiente: apilado de nuevo con %d procesos',
    'Not enough memory for stacking':
        'No hay memoria suficiente para el apilado',
    'Arrow: clouds move %s (%s)':
        'Flecha: las nubes se mueven %s (%s)',
    'given':
        'indicado',
    'found in the last stacking':
        'determinado en el último apilado',
    'Direction of rotation: found while stacking (automatic)':
        'Sentido de giro: se determina al apilar (automático)',
    'found automatically':
        'determinado automáticamente',
    # 0.12.0 impact check
    'Impact check': 'Búsqueda de impactos',
    'Search for impact flashes (planet)': 'Buscar destellos de impacto (planeta)',
    'Checks ALL frames for short point-like flashes (impacts on Jupiter / Saturn).\nResult in the log and as <name>_impact.png / .json next to the stack.': 'Revisa TODOS los fotogramas en busca de destellos puntuales breves (impactos en Júpiter / Saturno).\nResultado en el registro y como <nombre>_impact.png / .json junto al apilado.',
    'Impact flash?': '¿Destello de impacto?',
    '%d possible impact flash(es) found in %s.\n\nStrongest: frame %d at %.2f s, %.1f sigma, x=%.0f y=%.0f.\n\nPlease check the frames around it; details in the log and in %s': '%d posible(s) destello(s) de impacto en %s.\n\nEl más fuerte: fotograma %d a %.2f s, %.1f sigma, x=%.0f y=%.0f.\n\nRevise los fotogramas cercanos; detalles en el registro y en %s',
    'Impact check: %d frames, flash size %.1f px, averaged over %d frames%s, threshold %.1f sigma: %.1f s': 'Búsqueda de impactos: %d fotogramas, tamaño del destello %.1f px, promedio de %d fotogramas%s, umbral %.1f sigma: %.1f s',
    ', sliding median over %.0f s': ', mediana móvil de %.0f s',
    'Impact check: no flash found (largest %.1f sigma in frame %d)': 'Búsqueda de impactos: ningún destello (máximo %.1f sigma en el fotograma %d)',
    'IMPACT FLASH? frames %d-%d, maximum in frame %d at %.2f s, %.1f sigma, at x=%.0f y=%.0f in the frame (%+.2f / %+.2f planet radii from the centre)': '¿DESTELLO DE IMPACTO? fotogramas %d-%d, máximo en el fotograma %d a %.2f s, %.1f sigma, en x=%.0f y=%.0f del fotograma (%+.2f / %+.2f radios desde el centro)',
    'Impact check: no planet found': 'Búsqueda de impactos: no se encontró el planeta',
    'Impact check failed: %s': 'La búsqueda de impactos falló: %s',
    'Impact check saved: %s.png / .json': 'Búsqueda de impactos guardada: %s.png / .json',
    'Impact report could not be saved: %s': 'No se pudo guardar el informe de impactos: %s',
    'threshold %.1f sigma': 'umbral %.1f sigma',
    'largest significance per frame (sigma) over the time (s)': 'significancia máxima por fotograma (sigma) en el tiempo (s)',
    'search all frames for impact flashes (planet mode)': 'buscar destellos de impacto en todos los fotogramas (modo planeta)',
    'threshold for impact flashes in sigma (default 7)': 'umbral para destellos de impacto en sigma (por defecto 7)',
    # 0.13.0 impact check on the Moon
    'Search for impact flashes': 'Buscar destellos de impacto',
    'Checks ALL frames for short point-like flashes: planet mode on Jupiter / Saturn, Moon mode on the night side (earthshine).\nResult in the log and in the folder "Impacts" next to the stack (report, time curves, video clips).': 'Revisa TODOS los fotogramas en busca de destellos puntuales breves: en modo planeta en Júpiter / Saturno, en modo Luna en el lado nocturno (luz cenicienta).\nResultado en el registro y en la carpeta «Impacts» junto al apilado (informe, curvas temporales, fragmentos de vídeo).',
    'search all frames for impact flashes (planet: Jupiter / Saturn, Moon: night side)': 'buscar destellos de impacto en todos los fotogramas (planeta: Júpiter / Saturno, Luna: lado nocturno)',
    'Impact check: no dark (night) side in the image, nothing to search': 'Búsqueda de impactos: no hay lado oscuro (nocturno) en la imagen, nada que buscar',
    'Impact check (Moon): %d frames, dark area %.0f %% of the image, flash size %.1f px, threshold %.1f sigma: %.1f s': 'Búsqueda de impactos (Luna): %d fotogramas, zona oscura %.0f %% de la imagen, tamaño del destello %.1f px, umbral %.1f sigma: %.1f s',
    'Impact check: %d candidate(s) sorted out (single pixel %d, longer than %.1f s %d, moving object %d, fixed place on the sensor %d)': 'Búsqueda de impactos: %d candidato(s) descartado(s) (píxel aislado %d, más de %.1f s %d, objeto en movimiento %d, lugar fijo del sensor %d)',
    'IMPACT FLASH? frames %d-%d, maximum in frame %d at %.2f s, %.1f sigma, at x=%.0f y=%.0f in the frame': '¿DESTELLO DE IMPACTO? fotogramas %d-%d, máximo en el fotograma %d a %.2f s, %.1f sigma, en x=%.0f y=%.0f del fotograma',
    # 0.14.0 impact curves / clips
    'significance at this place (sigma), time from the maximum (s)': 'significancia en este lugar (sigma), tiempo desde el máximo (s)',
    'brightness against the reference (%)': 'brillo frente a la referencia (%)',
    'frame %d, %.1f sigma': 'fotograma %d, %.1f sigma',
    'Impact clip could not be written: %s': 'No se pudo escribir el fragmento de vídeo del impacto: %s',
    'Impact check: time curves and video clips: %s': 'Búsqueda de impactos: curvas temporales y fragmentos de vídeo: %s',
    # 0.14.3
    'Moons outside the planet\'s disk: %d found, none moves noticeably (no tracking needed)': 'Lunas fuera del disco del planeta: %d encontradas, ninguna se mueve apreciablemente (no hace falta seguirlas)',
    # 0.15.0 automatic settings
    'Region size for the local selection: %d px (automatic)': 'Tamaño de región para la selección local: %d px (automático)',
    'region size in px for --local (default: automatic)': 'tamaño de región en px para --local (por defecto: automático)',
    'Wind gusts: %d frames rejected (more than %.0f px away from the position of the neighbouring frames)': 'Ráfagas de viento: %d imágenes descartadas (a más de %.0f px de la posición de las imágenes vecinas)',
    'Frame offset (pixels), ±%.0f px; red = rejected, orange = wind gust': 'Desplazamiento (píxeles), ±%.0f px; rojo = descartada, naranja = ráfaga',
    'Sharpest frame %d lies %.0f px away from the typical position (wind gust?) - alignment again against frame %d': 'La imagen más nítida %d está a %.0f px de la posición típica (¿ráfaga?) - nueva alineación contra la imagen %d',
    ', %d incomplete frame(s) at the end skipped': ', %d imagen(es) incompleta(s) al final omitida(s)',
    ', only %d of %d frames from the header found': ', solo %d de %d imágenes del encabezado encontradas',
    'Planet cut off by the frame edge: %d frames rejected': 'Planeta cortado por el borde de la imagen: %d imágenes descartadas',
    # 0.16.0 image folders
    'no read() or EXTENSIONS': 'sin read() o EXTENSIONS',
    'plug-in %s': 'plug-in %s',
    'built-in': 'integrado',
    'No readable images in the folder %s': 'No hay imágenes legibles en la carpeta %s',
    'folder: %d %s images, %s, %s': 'carpeta: %d imágenes %s, %s, %s',
    'recording times of the images': 'horas de captura de las imágenes',
    'Canon burst: 30 frames/s': 'ráfaga Canon: 30 imágenes/s',
    '%s has a different image size (%s instead of %dx%d)': '%s tiene otro tamaño de imagen (%s en lugar de %dx%d)',
    'Add image folder…': 'Añadir carpeta de imágenes…',
    'A folder of single images (TIFF, PNG, FITS, DNG, CR2, CR3, ...) is\nstacked like one video. Other formats: reader plug-ins in the\nfolder "plugins" (see plugins/README.txt).': 'Una carpeta de imágenes sueltas (TIFF, PNG, FITS, DNG, CR2, CR3, ...) se\napila como un vídeo. Otros formatos: plug-ins de lectura en la\ncarpeta «plugins» (véase plugins/README.txt).',
    'Choose a folder with images': 'Elegir una carpeta con imágenes',
    'Plug-in %s could not be loaded: %s': 'No se pudo cargar el plug-in %s: %s',
    'videos (AVI, SER) or folders of single images (TIFF, PNG, FITS, DNG, CR2, ...)': 'vídeos (AVI, SER) o carpetas de imágenes sueltas (TIFF, PNG, FITS, DNG, CR2, ...)',
    'Minimum overlap': 'Solapamiento mínimo',
    'Crop edges below': 'Recortar bordes bajo',
    'Only common overlap (like PSS)': 'Solo solapamiento común (como PSS)',
    'Keeps only the part of the image that ALL frames cover (no thin edges\nfrom few frames). With strong drift much of the field is lost.\nReplaces "Crop edges below". Planet mode never cuts the planet.':
        'Conserva solo la parte de la imagen que cubren TODAS las imágenes (sin bordes\ncon pocas imágenes). Con mucha deriva se pierde bastante campo.\nSustituye a «Recortar bordes bajo». En modo planeta nunca se recorta el planeta.',
    'keep only the area covered by all frames (like PSS)': 'conservar solo el área que cubren todas las imágenes (como PSS)',
    'Only the common overlap of all frames is kept': 'Solo se conserva el solapamiento común de todas las imágenes',
    'Frames that share less than this fraction with the reference\n(planet at the frame edge, gust of wind) are rejected.': 'Se descartan las imágenes que comparten menos de esta fracción\ncon la referencia (planeta en el borde, ráfaga de viento).',
    'Image edges covered by fewer than this fraction of the frames\nare cropped. In planet mode the crop never cuts into the planet.': 'Se recortan los bordes cubiertos por menos de esta fracción de las\nimágenes. En modo planeta nunca se recorta el planeta.',
    '%s has a different size (%s instead of %s)': '%s tiene otro tamaño (%s en lugar de %s)',
    'Calibration file %s cannot be read: %s': 'No se puede leer el archivo de calibración %s: %s',
    'Calibration file not found: %s': 'Archivo de calibración no encontrado: %s',
    'Calibration: dark %s subtracted pixel by pixel (%d frames, mean %.1f)': 'Calibración: dark %s restado píxel a píxel (%d fotogramas, media %.1f)',
    'Calibration: flat %s (%d frames), darkest place %.0f %% of the mean': 'Calibración: flat %s (%d fotogramas), zona más oscura %.0f %% de la media',
    'Calibration: offset %.1f subtracted (median of %s, %d frames)': 'Calibración: offset %.1f restado (mediana de %s, %d fotogramas)',
    'Choose a file': 'Elegir un archivo',
    'Choose a folder': 'Elegir una carpeta',
    'Dark / bias': 'Dark / bias',
    'Dark or bias: one image (TIFF, FITS, ...), a video or a folder\nof images (averaged). Same camera settings as the frames.': 'Dark o bias: una imagen (TIFF, FITS, ...), un vídeo o una carpeta\nde imágenes (se promedian). Mismos ajustes de cámara que la captura.',
    'Flat': 'Flat',
    'Flat: one image, a video or a folder of images (averaged).\nCorrects dust shadows and vignetting.': 'Flat: una imagen, un vídeo o una carpeta de imágenes (se promedian).\nCorrige sombras de polvo y viñeteo.',
    'Offset only: one number, the median of the dark / bias, is subtracted\n(enough for short exposures). Whole dark: subtracted pixel by pixel\n(also thermal signal and hot pixels of long exposures).\nThe dark is subtracted from the frames and from the flat.': 'Solo offset: se resta un número, la mediana del dark / bias\n(suficiente con exposiciones cortas). Dark completo: se resta píxel a píxel\n(también señal térmica y píxeles calientes de exposiciones largas).\nEl dark se resta de los fotogramas y del flat.',
    'Subtract': 'Restar',
    'The flat %s is too dark (after subtracting the dark)': 'El flat %s es demasiado oscuro (tras restar el dark)',
    'dark or bias: image, video or folder of images (averaged)': 'dark o bias: imagen, vídeo o carpeta de imágenes (promediadas)',
    'flat: image, video or folder of images (averaged)': 'flat: imagen, vídeo o carpeta de imágenes (promediadas)',
    'none': 'ninguno',
    'offset only (bias)': 'solo offset (bias)',
    'offset: subtract only the median of the dark (bias); dark: pixel by pixel': 'offset: restar solo la mediana del dark (bias); dark: píxel a píxel',
    'whole dark, pixel by pixel': 'dark completo, píxel a píxel',
    'Note: mode "Moon / surface" is set, but the recording looks like a planet. Moon search, moon tracking and derotation only work in mode "Planet".': 'Nota: está seleccionado el modo «Luna / superficie», pero la grabación parece un planeta. La búsqueda y el seguimiento de lunas y la derotación solo funcionan en el modo «Planeta».',
    'Mode: %s': 'Modo: %s',
    'Moons: search switched off in the settings': 'Lunas: búsqueda desactivada en los ajustes',
    'Moons outside the planet\'s disk: not searched, only %d frames selected (at least %d needed)': 'Lunas fuera del disco del planeta: no se buscaron, solo %d fotogramas seleccionados (se necesitan al menos %d)',
    'Moon outside the planet\'s disk at x=%.0f y=%.0f: motion not measurable in this short / unsteady recording (%.1f ± %.1f px), not tracked': 'Luna fuera del disco del planeta en x=%.0f y=%.0f: movimiento no medible en esta grabación corta / inestable (%.1f ± %.1f px), sin seguimiento',
    'Best frames: about %d %% recommended for this recording (frames with at least 80 %% of the top sharpness, noise removed); set: %.0f %%': 'Mejores imágenes: se recomienda aprox. %d %% para esta grabación (imágenes con al menos el 80 %% de la nitidez máxima, sin ruido); ajustado: %.0f %%',
    'select per image region (default)': 'selección por región de la imagen (por defecto)',
    'select whole frames only (no selection per image region)': 'seleccionar solo imágenes completas (sin selección por región)',
    'Central meridian %s at %s UTC (%s)': 'Meridiano central %s a las %s UTC (%s)',
    'Central meridian %s at %s UTC (reference)': 'Meridiano central %s a las %s UTC (referencia)',
    'Central meridian at the reference time %s UTC (%s): %s':
        'Meridiano central en la hora de referencia %s UTC (%s): %s',
    'Central meridian not computed: %s': 'Meridiano central no calculado: %s',
    'time from %s': 'hora de %s',
    'time from file name': 'hora del nombre del archivo',
    'now': 'ahora',
    'time from SER header': 'hora del encabezado SER',
    'Central meridian: no recording time found (only the file date)':
        'Meridiano central: no se encontró la hora de grabación (solo la fecha del archivo)',
    'Longitudes in the grid as soon as the direction of rotation is known':
        'Longitudes en la cuadrícula en cuanto se conozca el sentido de rotación',
    'Local selection: %d regions, per region the best %.0f %% (about %d frames); together %d frames involved, each only in its regions (%.1f s)':
        'Selección local: %d regiones, en cada región el mejor %.0f %% (unas %d imágenes); en total participan %d imágenes, cada una solo en sus regiones (%.1f s)',
    '%s: %d frames read, about %d of them used per region: %.1f s':
        '%s: %d imágenes leídas, de ellas unas %d usadas por región: %.1f s',
    'Weight frames by light (clouds)':
        'Ponderar imágenes por la luz (nubes)',
    'Frames dimmed by thin clouds or haze carry less light and are noisier;\nthey count less in the stack (weight proportional to their light).\nUseful with passing cirrus. The ranking itself is never affected by brightness.':
        'Las imágenes atenuadas por nubes finas o calima tienen menos luz y más ruido;\ncuentan menos en el apilado (peso proporcional a su luz).\nÚtil con cirros pasajeros. La clasificación nunca depende del brillo.',
    'do not weight frames by their light (default: darker frames, e.g. behind thin clouds, count less)':
        'no ponderar las imágenes por su luz (por defecto: las más oscuras, p. ej. tras nubes finas, cuentan menos)',
    'rank by the sharpness including its noise part (before 0.18.7)':
        'clasificar por la nitidez incluido el ruido (como antes de 0.18.7)',
    'Brightness of the frames: %.0f %% to %.0f %% of the median (5 / 95 %% percentiles)':
        'Brillo de las imágenes: %.0f %% a %.0f %% de la mediana (percentiles 5 / 95)',
    'Weighting by light: weights %.2f to %.2f':
        'Ponderación por la luz: pesos %.2f a %.2f',
    'Sharpness (sorted, brightness normalised, noise removed), stacked: %s':
        'Nitidez (ordenada, normalizada al brillo, sin ruido), apiladas: %s',
    'Ranking with noise-free, brightness independent sharpness, selection global or per image region':
        'Clasificación por nitidez sin ruido e independiente del brillo, selección global o por región de la imagen',
    'combine RGB: one video each through a red, green and blue filter (filter from the file name, otherwise in this order)':
        'componer RGB: un vídeo con filtro rojo, otro verde y otro azul (filtro según el nombre del archivo; si no, en este orden)',
    'Combine RGB (red, green, blue filter)':
        'Componer RGB (filtros rojo, verde, azul)',
    'For recordings through three filters: every colour is stacked on its own, with\nderotation all three are rotated to the same time, the middle of the series.\nSaves the colour image and the three single stacks.\nFilter from the file name (R, G, B, red, green, blue), otherwise\nthe order in the list: red, green, blue.':
        'Para grabaciones con tres filtros: cada color se apila por separado; con derotación\nlos tres se giran al mismo instante, el centro de la serie.\nSe guardan la imagen en color y los tres apilados individuales.\nFiltro según el nombre del archivo (R, G, B, rojo, verde, azul); si no,\nel orden de la lista: rojo, verde, azul.',
    '(from the file names)':
        '(según los nombres de archivo)',
    '(from the order in the list)':
        '(según el orden de la lista)',
    'The filter is not clear for every video. With more than three videos every file name must contain the filter as a separate word, e.g. _R_, _G_, _B_ or red, green, blue.':
        'El filtro no está claro en todos los vídeos. Con más de tres vídeos, cada nombre de archivo debe contener el filtro como palabra separada, p. ej. _R_, _G_, _B_ o rojo, verde, azul.',
    'red':
        'rojo',
    'green':
        'verde',
    'blue':
        'azul',
    'Combine RGB needs at least three videos: red, green and blue':
        'Componer RGB necesita al menos tres vídeos: rojo, verde y azul',
    'Combine RGB: %s':
        'Componer RGB: %s',
    '%s: colour camera, only its %s channel is used':
        '%s: cámara de color, solo se usa el canal %s',
    'Combine RGB with derotation needs the recording time of every video (settings file, file name or SER header).':
        'Componer RGB con derotación necesita la hora de grabación de cada vídeo (archivo de ajustes, nombre del archivo o cabecera SER).',
    'Common time: %s UTC (middle of %.1f min); red %+.1f, green %+.1f, blue %+.1f min':
        'Instante común: %s UTC (centro de %.1f min); rojo %+.1f, verde %+.1f, azul %+.1f min',
    'The three recordings have no common field':
        'Las tres grabaciones no tienen un campo común',
    'Note: moons and shadows are not visible at the calculated place, they are not corrected. Please check the recording time (clock, time zone).':
        'Nota: las lunas y sombras no se ven en el lugar calculado, no se corrigen. Compruebe la hora de grabación (reloj, zona horaria).',
    'Moons and shadows: found %.1f px beside the calculated place':
        'Lunas y sombras: encontradas a %.1f px del lugar calculado',
    'filters from the file names':
        'filtros según los nombres de archivo',
    'filters from the order in the list':
        'filtros según el orden de la lista',
    '%s: mono camera (no Bayer pattern visible)':
        '%s: cámara mono (sin patrón Bayer visible)',
    'The recordings lie too far apart: %.0f min from the common time, at most %.0f min. Please choose one red, green and blue series.':
        'Las grabaciones están demasiado separadas: %.0f min del instante común, como máximo %.0f min. Elija una sola serie de rojo, verde y azul.',
    'Polar axis: red %.1f°, green %.1f°, blue %.1f°, used %.1f°':
        'Eje polar: rojo %.1f°, verde %.1f°, azul %.1f°, usado %.1f°',
    'Match of the colours after derotation: ':
        'Coincidencia de los colores tras la derotación: ',
    'Note: moons outside the planet\'s disk moved between the colours, they appear once per colour.':
        'Nota: las lunas fuera del disco del planeta se movieron entre los colores, aparecen una vez por color.',
    '%s shifted onto green by %+.2f/%+.2f px (y/x)':
        '%s desplazado %+.2f/%+.2f px (y/x) sobre el verde',
    'Note: the measured places of moons and shadows do not fit together in the three colours (%.1f px), they are not corrected':
        'Nota: las posiciones medidas de lunas y sombras no concuerdan en los tres colores (%.1f px), no se corrigen',
    'Derotation of the %s recording failed':
        'Falló la derotación de la grabación %s',
    '  %s: at the limb in one of the colours or at the common time, not corrected':
        '  %s: en el limbo en uno de los colores o en el instante común, no se corrige',
    '  %s: not inside the field in every colour, not corrected':
        '  %s: no está dentro del campo en todos los colores, no se corrige',
    '  %s: moves with the clouds, no correction needed':
        '  %s: se mueve con las nubes, no necesita corrección',
    '  %s: moved by %.1f / %.1f / %.1f px (red / green / blue) to its place at the common time':
        '  %s: movida %.1f / %.1f / %.1f px (rojo / verde / azul) a su lugar en el instante común',
    'Note: the %s image could not be aligned exactly with the green one':
        'Nota: la imagen %s no se pudo alinear con exactitud con la verde',
    'clouds to the right':
        'nubes hacia la derecha',
    'clouds to the left':
        'nubes hacia la izquierda',
}

TABLES = {'de': DE, 'es': ES}
