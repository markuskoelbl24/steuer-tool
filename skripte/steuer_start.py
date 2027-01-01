#!/usr/bin/env python3
"""
STEUER — der eine Starter. Gedacht für jemanden, der ein Jahr nicht hingesehen hat:
zeigt, was fürs Steuerjahr schon da ist, und führt zum jeweils NÄCHSTEN Schritt.

    python3 steuer_start.py          # Vorjahr, solange es nicht abgeschlossen ist, sonst laufendes
    python3 steuer_start.py 2026     # bestimmtes Jahr

Merkt sich nichts selbst: jeder Haken wird an den echten Dateien geprüft. Auch der Import
in die Browser-Tools — über deren Backup, weil ein Skript nicht in den Browser sehen kann.
Ausgewertet wird weiter in steuer_vorbereiten.py und ibkr_auswerten.py.

Welche Bescheinigungen erwartet werden, steht in _Steuer_Finanzen/_Regeln/unterlagen.txt (privat).
"""
import collections, csv, datetime, glob, importlib.util, json, os, re, shutil, subprocess, sys, time, unicodedata
import bitvavo_staking
from ordner import GENERATOR, KAEUFE, REGELN, STEUER_FINANZEN, BUERO, jahresordner

HIER = os.path.dirname(os.path.abspath(__file__))
STEUER_TOOL = os.path.join(HIER, '..', 'steuer-tool.html')
KAPITAL = os.path.join(HIER, '..', '..', 'steuer-kapital')
KAPITAL_TOOL = os.path.join(KAPITAL, 'steuer-kapital.html')
GENERATOR_TOOL = os.path.join(GENERATOR, 'xrechnung_generator.html')
BACKUP = os.path.join(STEUER_FINANZEN, '_Backup')
GIGS = os.path.join(BUERO, '_Rechnungen', '_Gigs')
UNTERLAGEN = os.path.join(REGELN, 'unterlagen.txt')
EINGANG = os.path.expanduser('~/Desktop/Rechnungen-Eingang')
# Safari lädt je nach Einstellung nach iCloud Drive statt in den lokalen Ordner.
LANDEPLAETZE = [os.path.expanduser(p) for p in
                ('~/Downloads', '~/Library/Mobile Documents/com~apple~CloudDocs/Downloads', '~/Desktop')]
MONATE = ['', 'Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August',
          'September', 'Oktober', 'November', 'Dezember']
HEUTE = datetime.date.today()

OK, FEHLT, SPAETER, HINWEIS = 'ok', 'fehlt', 'spaeter', 'hinweis'
ZEICHEN = {OK: '\033[32m✓\033[0m', FEHLT: '\033[31m✗\033[0m', SPAETER: '…', HINWEIS: '\033[33m!\033[0m'}


class Punkt:
    """Eine Zeile der Übersicht. tun = Funktion für Enter, knopf = was Enter macht."""
    def __init__(self, name, status, info='', anleitung=(), knopf='', tun=None, monat=0):
        self.name, self.status, self.info = name, status, info
        self.anleitung, self.knopf, self.tun = list(anleitung), knopf, tun
        self.monat = monat                                  # wann eine Bescheinigung üblicherweise kommt


# ---- Kleinkram ---------------------------------------------------------------
def nfc(s):
    return unicodedata.normalize('NFC', s)          # macOS liefert Umlaute teils zerlegt


def de(d):
    return d.strftime('%d.%m.%Y')


def oeffnen(*pfade):
    for p in pfade:
        if os.path.exists(p):
            subprocess.run(['open', os.path.realpath(p)])
        else:
            print(f"  Nicht gefunden: {p}")


def frage(text):
    try:
        return input(text).strip().lower()
    except EOFError:
        return 'q'


def dateien(ordner, rekursiv=True):
    if not os.path.isdir(ordner):
        return []
    if not rekursiv:
        return [os.path.join(ordner, f) for f in sorted(os.listdir(ordner)) if not f.startswith('.')]
    return [os.path.join(w, f) for w, _, fs in os.walk(ordner) for f in sorted(fs) if not f.startswith('.')]


def lies_json(pfad):
    try:
        with open(pfad, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception:
        return None


def mtime(pfad):
    return os.path.getmtime(pfad) if pfad and os.path.exists(pfad) else 0


def enthaelt(text, ausdruck):
    """'tr + steuerbericht / tr + steuerreport' -> alle Wörter einer Alternative kommen vor.
    Kurze Wörter (bis 3 Zeichen) müssen einzeln stehen, sonst träfe „tr“ auch „Vertrag“."""
    t = ' ' + re.sub(r'[^0-9a-zäöüß]+', ' ', nfc(text).lower()) + ' '
    for alternative in ausdruck.split('/'):
        woerter = [re.sub(r'[^0-9a-zäöüß]+', ' ', nfc(w).lower()).strip() for w in alternative.split('+')]
        woerter = [w for w in woerter if w]
        if woerter and all((f' {w} ' in t) if len(w) <= 3 else (w in t) for w in woerter):
            return True
    return False


def passt_zum_jahr(name, jahr):
    """Jahreszahlen im Dateinamen: nur ältere -> gehört woanders hin. Das Folgejahr zählt mit,
    weil Bescheinigungen mit ihrem Ausstellungsdatum heißen („2027-01-15 Lohnsteuer…“)."""
    jahre = {int(j) for j in re.findall(r'(?<!\d)20\d{2}(?!\d)', name)}
    return not jahre or jahr in jahre or jahr + 1 in jahre


def gilt_fuer(text, jahr):
    """Das Ausstellungsdatum liegt im Folgejahr, deshalb reicht „Jahreszahl kommt vor“ nicht:
    steht irgendwo „Kalenderjahr 2025“ oder „31.12.2025“, zählt nur das."""
    genannt = set(re.findall(r'(?:kalenderjahr|steuerjahr|zeitraum|jahr)\s*:?\s*(20\d{2})', text.lower()))
    genannt |= set(re.findall(r'31\.\s?12\.\s?(20\d{2})', text))
    if genannt:
        return str(jahr) in genannt
    anzahl = collections.Counter(re.findall(r'(?<!\d)20\d{2}(?!\d)', text))
    # sonst das häufigste Jahr; bei Gleichstand das frühere (das spätere ist das Ausstellungsdatum)
    return bool(anzahl) and str(jahr) == min(anzahl, key=lambda j: (-anzahl[j], j))


_PDF = {}


def pdf_text(pfad):
    schluessel = (pfad, mtime(pfad))
    if schluessel not in _PDF:
        try:
            import logging
            import pdfplumber
            logging.disable(logging.CRITICAL)
            with pdfplumber.open(pfad) as pdf:
                _PDF[schluessel] = '\n'.join((s.extract_text() or '') for s in pdf.pages[:2])
        except Exception:
            _PDF[schluessel] = ''
    return _PDF[schluessel]


# ---- Kontoauszug, IBKR, Backups lesen ----------------------------------------
def lies_konto(pfad):
    """[(Datum, Betrag, Empfänger)] aus der Sparkassen-CSV."""
    def zahl(s):
        return float(s.replace('.', '').replace(',', '.'))
    try:
        with open(pfad, encoding='iso-8859-1') as fh:
            zeilen = list(csv.reader(fh, delimiter=';'))
        kopf = zeilen[0]
        i_tag = next(i for i, k in enumerate(kopf) if 'Buchungstag' in k)
        i_bet = next(i for i, k in enumerate(kopf) if k.strip() == 'Betrag')
        i_emp = next(i for i, k in enumerate(kopf) if 'Zahlungspflichtiger' in k)
    except Exception:
        return []
    aus = []
    for z in zeilen[1:]:
        m = re.match(r'(\d\d)\.(\d\d)\.(\d\d(?:\d\d)?)$', z[i_tag].strip()) if len(z) > max(i_tag, i_bet, i_emp) else None
        if m:
            j = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
            try:
                aus.append((datetime.date(j, int(m[2]), int(m[1])), zahl(z[i_bet]), z[i_emp].strip()))
            except ValueError:
                pass
    return aus


def konto_stand(pfad):
    """Tag des Exports: aus dem Dateinamen (20270101-…), sonst Änderungsdatum."""
    m = re.match(r'(20\d{2})(\d{2})(\d{2})', os.path.basename(pfad))
    try:
        return datetime.date(int(m[1]), int(m[2]), int(m[3]))
    except (TypeError, ValueError):
        return datetime.date.fromtimestamp(mtime(pfad))


def lies_flex(pfad):
    """(von, bis, erzeugt) einer IBKR-Flex-XML oder None."""
    try:
        with open(pfad, encoding='utf-8', errors='ignore') as fh:
            kopf = fh.read(4000)
    except OSError:
        return None
    if '<FlexStatement ' not in kopf:
        return None
    wert = lambda n: (re.search(n + r'="(\d{8})', kopf) or [None, ''])[1]
    return wert('fromDate'), wert('toDate'), wert('whenGenerated')


def backups(art):
    """Sicherungen eines Tools, neueste zuerst: [(Zeitpunkt, Pfad, Inhalt)]."""
    aus = []
    for p in dateien(BACKUP):
        name = os.path.basename(p)
        ist_kapital = name.startswith('steuer-kapital-backup')
        if not name.endswith('.json') or not (ist_kapital if art == 'kapital' else name.startswith('steuer-backup')):
            continue
        d = lies_json(p)
        if not isinstance(d, dict):
            continue
        zeit = mtime(p)
        if d.get('exported'):
            try:
                zeit = datetime.datetime.fromisoformat(str(d['exported']).replace('Z', '+00:00')).timestamp()
            except ValueError:
                pass
        aus.append((zeit, p, d))
    return sorted(aus, key=lambda x: x[0], reverse=True)


# ---- Downloads einsortieren --------------------------------------------------
def lies_unterlagen():
    aus = []
    if os.path.exists(UNTERLAGEN):
        with open(UNTERLAGEN, encoding='utf-8') as fh:
            for zeile in fh:
                if not zeile.strip() or zeile.lstrip().startswith('#'):
                    continue
                t = [x.strip() for x in nfc(zeile).split('|')]
                if len(t) < 6 or not t[4].isdigit() or not 1 <= int(t[4]) <= 12:
                    print(f"  ! unterlagen.txt: Zeile übersprungen: {zeile.strip()}")
                    continue
                aus.append(dict(name=t[0], datei=t[1], pdf=t[2], ordner='' if t[3] in ('', '-') else t[3],
                                monat=int(t[4]), woher=t[5]))
    return aus


def ziel_fuer(pfad, jahr):
    """(Zielordner, Dateiname) für einen erkannten Download, sonst None. Im Zweifel None."""
    name = nfc(os.path.basename(pfad))
    endung = os.path.splitext(name)[1].lower()
    if re.match(r'steuer(-kapital)?-backup.*\.json$', name):
        return BACKUP, name
    if re.match(r'(XRechnung-Sicherung|Einnahmen fuer Steuer-Tool).*\.json$', name):
        return GENERATOR, name
    m = (re.match(r'(20\d{2}) Steuer-Bericht.*\.(pdf|xlsx)$', name)
         or re.match(r'Steuer-Übersicht.*?(20\d{2}).*\.(pdf)$', name))
    if m:
        return jahresordner(STEUER_FINANZEN, m[1]), name
    if endung == '.xml':
        f = lies_flex(pfad)
        if f and f[0][:4] and f[0][:4] == f[1][:4]:
            return os.path.join(jahresordner(STEUER_FINANZEN, f[0][:4]), 'IBKR'), name
        return None
    if endung == '.csv' and 'umsatz' in name.lower():
        jahre = collections.Counter(b[0].year for b in lies_konto(pfad))
        if jahre:
            j = jahr if jahre.get(jahr) else jahre.most_common(1)[0][0]
            return os.path.join(jahresordner(STEUER_FINANZEN, j), f'Kontoauszüge {j}'), name
        return None
    # Bescheinigungen gibt es erst nach Jahresende; ältere PDFs gar nicht erst öffnen.
    if mtime(pfad) < time.mktime((jahr + 1, 1, 1, 0, 0, 0, 0, 0, -1)):
        return None
    treffer = []
    for u in lies_unterlagen():
        ziel = os.path.join(jahresordner(STEUER_FINANZEN, jahr), u['ordner']).rstrip('/')
        # Exporte ohne Bankname im Dateinamen („Transaktionen 2026“) fängt der PDF-Text unten.
        if enthaelt(name, u['datei']) and passt_zum_jahr(name, jahr):
            treffer.append((ziel, name))
        elif endung == '.pdf' and u['pdf'] not in ('', '-'):
            t = pdf_text(pfad)
            if 'übergabe' in nfc(t).lower():                # eigene Papiere fürs Steuerbüro
                continue
            if enthaelt(t, u['pdf']) and gilt_fuer(t, jahr):
                treffer.append((ziel, f"{u['name']} {jahr}.pdf"))
    return treffer[0] if len(treffer) == 1 else None


_abgelehnt, _gewarnt = set(), set()


def downloads_ablegen(jahr):
    gefunden = []
    for ort in LANDEPLAETZE:
        try:
            inhalt = dateien(ort, rekursiv=False)
        except PermissionError:
            if ort not in _gewarnt:
                _gewarnt.add(ort)
                print(f"\n  ! Kein Zugriff auf {ort}. Erlauben: Systemeinstellungen → Datenschutz & "
                      "Sicherheit → Dateien & Ordner → Terminal.")
            continue
        for p in inhalt:
            if os.path.isfile(p) and p not in _abgelehnt:
                z = ziel_fuer(p, jahr)
                if z:
                    gefunden.append((p, z))
    if not gefunden:
        return
    print("\nNeue Dateien gefunden:")
    for p, (ordner, name) in gefunden:
        neu = '' if name == nfc(os.path.basename(p)) else f"  (neuer Name: {name})"
        print(f"  • {os.path.basename(p)}\n      → {os.path.relpath(ordner, BUERO)}{neu}")
    if frage("Dorthin verschieben? [J/n] ") in ('', 'j', 'ja', 'y'):
        for p, (ordner, name) in gefunden:
            os.makedirs(ordner, exist_ok=True)
            stamm, endung = os.path.splitext(name)
            ziel, n = os.path.join(ordner, name), 2
            while os.path.exists(ziel):                    # nie etwas überschreiben
                ziel, n = os.path.join(ordner, f"{stamm} ({n}){endung}"), n + 1
            shutil.move(p, ziel)
        print("  ✓ abgelegt")
    else:
        _abgelehnt.update(p for p, _ in gefunden)


# ---- Die einzelnen Prüfungen -------------------------------------------------
def im_browser(*pfade):
    def tun():
        oeffnen(*pfade)
        frage("\n  Wenn du dort fertig bist: Enter ")
    return tun


def skript(pfad, *argumente):
    def tun():
        print()
        print('  Läuft, das kann eine Minute dauern …\n', flush=True)
        subprocess.call([sys.executable, pfad] + list(argumente), cwd=os.path.dirname(pfad),
                        env=dict(os.environ, STEUER_STARTER='1'))
        frage("\n  Weiter mit Enter ")
    return tun


def p_bausteine():
    fehlt = [m for m in ('pdfplumber', 'reportlab', 'pypdf') if importlib.util.find_spec(m) is None]
    if fehlt:
        return Punkt('PDF-Bausteine', FEHLT, 'fehlen (' + ', '.join(fehlt) + ')',
                     ['Passiert manchmal nach einem macOS-Update. Diese Zeile ins Terminal kopieren:',
                      '  /usr/bin/python3 -m pip install --user pdfplumber reportlab pypdf',
                      'Klappt das nicht: Claude fragen.'])


def p_ordner(jahr):
    if jahr < HEUTE.year - 1:                               # Archiv, da wird nichts mehr angelegt
        return None
    soll = [(jahresordner(STEUER_FINANZEN, j), j) for j in sorted({jahr, HEUTE.year})]
    kaeufe = [jahresordner(KAEUFE, j) for j in sorted({jahr, HEUTE.year})]
    if all(os.path.isdir(o) for o, _ in soll) and all(os.path.isdir(k) for k in kaeufe):
        return None
    fehlende = [j for (o, j), k in zip(soll, kaeufe) if not (os.path.isdir(o) and os.path.isdir(k))]

    def tun():
        for (o, j), k in zip(soll, kaeufe):
            for u in (f'Kontoauszüge {j}', 'IBKR', 'Trade Republic', 'Bitvavo', 'Scans'):
                os.makedirs(os.path.join(o, u), exist_ok=True)
            os.makedirs(k, exist_ok=True)
        print("  ✓ angelegt")
    return Punkt('Jahresordner', FEHLT, 'fehlt für ' + ', '.join(map(str, fehlende)), [], 'Ordner anlegen', tun)


def p_backup(importiert, tage=30):
    b = backups('steuer')
    schritte = ['Das Steuer-Tool öffnet sich. Unten beim Eintrag-Formular auf „⤓ Backup“ klicken.',
                'Die Datei darf in Downloads landen, ich lege sie danach selbst ab.',
                'Ist das Tool LEER, obwohl etwas drin sein müsste? Nichts eintippen, sondern',
                'unten „⤴ Backup zurückspielen“ → neueste Datei aus _Steuer_Finanzen/_Backup.']
    tun = im_browser(STEUER_TOOL)
    if not b:
        return Punkt('Backup Steuer-Tool', FEHLT, 'noch keins vorhanden', schritte, 'Steuer-Tool öffnen', tun)
    stand = datetime.date.fromtimestamp(b[0][0])
    anzahl = [len(x[2].get('eintraege') or []) for x in b]
    if len(anzahl) > 1 and anzahl[0] < 0.8 * max(anzahl[1:]):
        return Punkt('Backup Steuer-Tool', FEHLT,
                     f'ACHTUNG: nur {anzahl[0]} Buchungen, früher waren es {max(anzahl[1:])}',
                     ['Im Browser scheinen Daten zu fehlen. Im Steuer-Tool „⤴ Backup zurückspielen“ → ältere Datei',
                      'aus _Steuer_Finanzen/_Backup wählen, dann neu sichern. Im Zweifel Claude fragen.'],
                     'Steuer-Tool und Backups öffnen', im_browser(BACKUP, STEUER_TOOL))
    if importiert or (HEUTE - stand).days <= tage:
        return Punkt('Backup Steuer-Tool', OK, f'vom {de(stand)}')
    return Punkt('Backup Steuer-Tool', FEHLT, f'veraltet, vom {de(stand)}', schritte, 'Steuer-Tool öffnen', tun)


def neuester_konto(jahr):
    alle = [p for p in dateien(jahresordner(STEUER_FINANZEN, jahr))
            if 'umsatz' in os.path.basename(p).lower() and p.lower().endswith('.csv')]
    return max(alle, key=lambda p: (konto_stand(p), mtime(p))) if alle else None


def p_konto(jahr):
    p = neuester_konto(jahr)
    schritte = [f'Online-Banking der Sparkasse → Umsätze → Zeitraum 01.01.{jahr} bis '
                + (f'31.12.{jahr}' if jahr < HEUTE.year else 'heute'),
                '→ exportieren als CSV-CAMT (V8). In Downloads lassen, ich lege sie ab.']
    warten = lambda: frage("\n  Wenn die Datei heruntergeladen ist: Enter ") and None
    if not p:
        return Punkt('Kontoauszug', FEHLT, 'fehlt', schritte, 'nachsehen, ob er da ist', warten)
    b = [x for x in lies_konto(p) if x[0].year == jahr]
    stand = konto_stand(p)
    if not b:
        return Punkt('Kontoauszug', FEHLT, f'enthält keine Buchungen aus {jahr}', schritte, 'nachsehen', warten)
    bis_monat = 12 if jahr < HEUTE.year else max(x[0] for x in b).month
    luecken = [MONATE[m] for m in range(1, bis_monat + 1) if not any(x[0].month == m for x in b)]
    if luecken:
        return Punkt('Kontoauszug', FEHLT, 'keine Buchungen in ' + ', '.join(luecken), schritte, 'nachsehen', warten)
    if (jahr < HEUTE.year and stand.year == jahr) or (jahr == HEUTE.year and (HEUTE - stand).days > 31):
        return Punkt('Kontoauszug', FEHLT, f'zu alt, vom {de(stand)}', schritte, 'nachsehen', warten)
    return Punkt('Kontoauszug', OK, f'{len(b)} Buchungen, letzte vom {de(max(x[0] for x in b))}')


def p_rechnungen(jahr):
    """Vergleicht die Rechnungs-PDFs bei den Gigs mit dem neuesten Export des Generators."""
    k = str(jahr)[2:]
    nummern = {m[1] for p in dateien(GIGS)
               for m in [re.match(r'20\d{2}-\d{2}-\d{2} (' + k + r'\d{3})\b', os.path.basename(p))] if m}
    exporte = [p for p in dateien(GENERATOR, rekursiv=False)
               if re.match(r'(XRechnung-Sicherung|Einnahmen fuer Steuer-Tool).*\.json$', os.path.basename(p))]
    schritte = ['Der Rechnungsgenerator öffnet sich. Unten „Einnahmen exportieren“ klicken.']
    tun = im_browser(GENERATOR_TOOL)
    if not exporte:
        return Punkt('Eigene Rechnungen', FEHLT, 'noch kein Export', schritte, 'Generator öffnen', tun)
    p = max(exporte, key=mtime)
    with open(p, encoding='utf-8') as fh:
        drin = set(re.findall(r'(?<!\d)' + k + r'\d{3}(?!\d)', fh.read()))
    fehlt = sorted(nummern - drin)
    if fehlt:
        return Punkt('Eigene Rechnungen', FEHLT, 'im Export fehlen ' + ', '.join(fehlt), schritte, 'Generator öffnen', tun)
    return Punkt('Eigene Rechnungen', OK, f'Export vom {de(datetime.date.fromtimestamp(mtime(p)))}')


def flex_report(jahr):
    """(Pfad, Mangel) des besten Steuer-Reports für das Jahr."""
    bester = (None, 'fehlt')
    for p in sorted(glob.glob(os.path.join(STEUER_FINANZEN, '**', 'IB*', '*.xml'), recursive=True), key=mtime):
        f = lies_flex(p)
        if not f or f[0][:4] != str(jahr):
            continue
        if (f[0], f[1]) != (f'{jahr}0101', f'{jahr}1231'):
            bester = (None, 'umfasst nicht das ganze Jahr') if not bester[0] else bester
        elif f[2] <= f'{jahr}1231':
            bester = (None, 'wurde vor Jahresende gezogen') if not bester[0] else bester
        else:
            with open(p, encoding='utf-8', errors='ignore') as fh:
                lots = 'levelOfDetail="CLOSED_LOT"' in fh.read()
            bester = (p, '') if lots else ((None, 'enthält keine „Closed Lots“') if not bester[0] else bester)
    return bester


def p_ibkr_report(jahr):
    p, mangel = flex_report(jahr)
    if p:
        return Punkt('IBKR-Report', OK, 'ganzes Jahr')
    return Punkt('IBKR-Report', FEHLT, mangel,
                 ['Auf der Website von Interactive Brokers: Flex-Abfrage „Steuer-Report“ ausführen,',
                  f'Zeitraum 01.01.{jahr} bis 31.12.{jahr} (nicht 1.1.!), Modell „Optional“, Format XML.'],
                 'nachsehen, ob er da ist', lambda: frage("\n  Wenn die Datei heruntergeladen ist: Enter "))


def p_ibkr_json(jahr):
    p, _ = flex_report(jahr)
    if not p:
        return None
    j = ibkr_json(jahr)
    if mtime(j) >= mtime(p):
        return Punkt('IBKR ausgewertet', OK)
    return Punkt('IBKR ausgewertet', FEHLT, 'noch nicht', [], 'auswerten',
                 skript(os.path.join(KAPITAL, 'ibkr_auswerten.py'), str(jahr)))


def ibkr_json(jahr):
    treffer = glob.glob(os.path.join(jahresordner(STEUER_FINANZEN, jahr), 'IB*', f'ibkr-{jahr}.json'))
    return treffer[0] if treffer else None


def pruefliste(jahr):
    listen = [p for p in glob.glob(os.path.join(jahresordner(KAEUFE, jahr), f'Beleg-Pruefliste-{jahr}*.csv'))]
    if not listen:
        return None, []
    p = max(listen, key=mtime)
    with open(p, encoding='utf-8-sig') as fh:
        return p, list(csv.DictReader(fh, delimiter=';'))


def belege_json(jahr):
    return os.path.join(jahresordner(STEUER_FINANZEN, jahr), '_Import', f'3 Belege {jahr}.json')


def p_belege(jahr):
    """Aktuell = die Liste kennt genau die vorhandenen PDFs und ist neuer als Auszug und Regeln."""
    liste, zeilen = pruefliste(jahr)
    ordner = jahresordner(KAEUFE, jahr)
    # Belege mit Datum aus einem anderen Jahr lässt die Auswertung bewusst liegen — hier genauso.
    pdfs = {nfc(os.path.basename(p)) for p in dateien(ordner, rekursiv=False) if p.lower().endswith('.pdf')
            and (os.path.basename(p).startswith(str(jahr)) or not re.match(r'20\d{2}-\d{2}-\d{2}', os.path.basename(p)))}
    tun = skript(os.path.join(HIER, 'steuer_vorbereiten.py'), str(jahr))
    gruende = []
    if not liste or not os.path.exists(belege_json(jahr)):
        gruende.append('noch nicht')
    else:
        neu = pdfs - {nfc(z['Datei']) for z in zeilen}
        weg = {nfc(z['Datei']) for z in zeilen} - pdfs
        if neu or weg:
            gruende.append(f'{len(neu)} neu oder umbenannt' if neu else f'{len(weg)} entfernt')
        if mtime(neuester_konto(jahr)) > mtime(liste):
            gruende.append('neuer Kontoauszug')
        if max(mtime(os.path.join(REGELN, f)) for f in ('zuordnung.txt', 'sonderfaelle.txt')) > mtime(liste) \
                or mtime(os.path.join(REGELN, 'dauerposten.txt')) > mtime(belege_json(jahr)):
            gruende.append('Regeln geändert')
    if gruende:
        return Punkt('Belege ausgewertet', FEHLT, ', '.join(gruende),
                     [f'Liegen alle Belege in {os.path.relpath(ordner, BUERO)}? Dann los.'], 'auswerten', tun)
    return Punkt('Belege ausgewertet', OK, f'{len(zeilen)} Belege')


def p_einordnen(jahr):
    liste, zeilen = pruefliste(jahr)
    offen = [z for z in zeilen if z.get('Sicherheit') in ('PRÜFEN', 'unsicher')]
    if not liste:
        return None
    if not offen:
        return Punkt('Belege eingeordnet', OK, 'keiner offen')
    text = [f"• {z['Datei']}  ({z['Betrag_Beleg']} €): {z['Notiz']}" for z in offen[:12]]
    gutschein = [z for z in offen if 'sonderfaelle.txt' in z['Notiz']]
    oeffne = []
    if len(offen) > len(gutschein):
        oeffne.append('zuordnung.txt')
        text.append('Neuer Händler: in zuordnung.txt eine Zeile ergänzen (oben in der Datei steht, wie).')
    if gutschein:
        oeffne.append('sonderfaelle.txt')
        text += ['Gutschein: in sonderfaelle.txt eine Zeile ergänzen, z. B.'] + [
            f"  GUTSCHEIN | {z['Datei'][:10]} | {z['Datei'][10:-4].split()[0]}"
            f" | {z['Betrag_Beleg']} | {(re.search(r'ca[.] ([0-9.,]+)', z['Notiz']) or ['', '?'])[1]} | geschenkt bekommen" for z in gutschein]
    return Punkt('Belege eingeordnet', FEHLT, f'{len(offen)} offen',
                 text + ['Dann sichern. Unsicher, ob absetzbar? Claude fragen.'],
                 ' und '.join(oeffne) + ' öffnen', im_browser(*[os.path.join(REGELN, f) for f in oeffne]))


def fehlende_belege(jahr):
    """Abbuchungen von Firmen, zu denen es sonst Belege gibt (Telefon, Hosting) — nur ein Hinweis."""
    _, zeilen = pruefliste(jahr)
    konto = neuester_konto(jahr)
    if not zeilen or not konto:
        return []
    sammler = ('paypal', 'amazon', 'koelbl', 'kölbl')      # dahinter stecken wechselnde Händler
    firmen = {z['Konto_Empfaenger'] for z in zeilen if z['Konto_Empfaenger'] and z['absetzbar_EUR']
              and not any(s in z['Konto_Empfaenger'].lower() for s in sammler)}
    belegt = {(z['Abfluss_Datum'], z['Abfluss_Betrag'], z['Konto_Empfaenger']) for z in zeilen}
    aus = []
    for tag, betrag, empf in lies_konto(konto):
        if tag.year == jahr and betrag < 0:
            e = next((f for f in firmen if empf.startswith(f) or f.startswith(empf[:28])), None) if empf else None
            text = f'{-betrag:.2f}'.replace('.', ',')
            if e and (de(tag), text, e) not in belegt:
                aus.append((tag, text, empf))
    return sorted(aus)


def p_fehlende(jahr):
    f = fehlende_belege(jahr)
    if f:
        return Punkt('Fehlende Rechnungen', HINWEIS, f'{len(f)} Abbuchungen ohne Beleg',
                     [f'{de(t)}  {b:>9} €  {e}' for t, b, e in f[:6]]
                     + ([f'… und {len(f) - 6} weitere'] if len(f) > 6 else [])
                     + ['Tipp: IONOS z. B. gibt alle Rechnungen eines Jahres auf einmal her. Doppelte zählen nur einmal.'])


def p_doppelte(jahr):
    _, zeilen = pruefliste(jahr)
    d = [z for z in zeilen if 'DOPPELT — ' in z['Notiz']]
    if d:
        return Punkt('Doppelte Belege', HINWEIS, 'zählen nur einmal, können gelöscht werden', [z['Datei'] for z in d])


def steuertool_importiert(jahr):
    """(fertig?, Text). Vergleicht die Import-Datei mit der neuesten Sicherung des Steuer-Tools."""
    datei = belege_json(jahr)
    posten = (lies_json(datei) or {}).get('posten') or []
    b = backups('steuer')
    if not posten:
        return False, 'noch nichts vorbereitet'
    if not b:
        return False, 'noch nicht gesichert'
    vorrat = collections.Counter((e.get('datum'), round(float(e.get('betrag') or 0), 2)) for e in b[0][2].get('eintraege') or [])
    drin = 0
    for p in posten:
        s = (p.get('datum'), round(float(p.get('betrag') or 0), 2))
        if vorrat[s] > 0:
            vorrat[s] -= 1
            drin += 1
    if drin >= 0.9 * len(posten):
        return True, f'{drin} von {len(posten)} Buchungen sind drin'
    return False, f'{drin} von {len(posten)} Buchungen in der letzten Sicherung'


def p_import_steuer(jahr):
    fertig, text = steuertool_importiert(jahr)
    if fertig:
        return Punkt('Im Steuer-Tool', OK, text)
    return Punkt('Im Steuer-Tool', FEHLT, text,
                 ['1. Ganz oben bei „Offene Rechnungen“: „⤴ Dateien importieren“ → alle drei Dateien (⌘A).',
                  '   Oder die drei Dateien aus dem Finder dort hineinziehen.',
                  '2. „x eindeutige jetzt buchen“',
                  '3. „⤓ Backup“ klicken. Daran erkenne ich, dass es geklappt hat.'],
                 'Import-Ordner und Steuer-Tool öffnen', im_browser(os.path.dirname(belege_json(jahr)), STEUER_TOOL))


def p_import_kapital(jahr):
    j = ibkr_json(jahr)
    if not j:
        return None
    b = backups('kapital')
    drin = ((b[0][2].get('years') or {}).get(str(jahr)) or {}).get('quellen') or [] if b else []
    soll = (lies_json(j) or {}).get('quellen') or []
    if soll and all(any(all(q.get(k) == v for k, v in s.items()) for q in drin) for s in soll):
        return Punkt('Im Steuer-Kapital-Tool', OK, 'IBKR-Werte stimmen überein')
    return Punkt('Im Steuer-Kapital-Tool', FEHLT, 'IBKR-Werte noch nicht in der letzten Sicherung',
                 [f'1. „⬆︎ Import“ → {os.path.basename(j)}', '2. „⬇︎ Backup (JSON)“ klicken. Daran erkenne ich, dass es geklappt hat.'],
                 'IBKR-Ordner und Tool öffnen', im_browser(os.path.dirname(j), KAPITAL_TOOL))


def p_staking(jahr):
    """Erst wenn die Bitvavo-Übersicht fürs ganze Jahr da ist. Fertig, wenn der Betrag im Backup steht."""
    datei = bitvavo_staking.ergebnis_datei(jahr)
    pdf = next((p for p in dateien(os.path.dirname(datei)) if p.lower().endswith('.pdf')
                and bitvavo_staking.volles_jahr(pdf_text(p), jahr)), None)
    if not pdf:
        return None
    betrag = bitvavo_staking.summe(jahr)
    if betrag is None or mtime(pdf) > mtime(datei):
        return Punkt('Bitvavo Staking', FEHLT, 'noch nicht ausgerechnet',
                     ['Ich rechne jede Gutschrift mit dem Kurs ihres Tages in Euro um.'], 'ausrechnen',
                     skript(os.path.join(HIER, 'bitvavo_staking.py'), str(jahr)))
    euro = f'{betrag:.2f}'.replace('.', ',') + ' €'
    b = backups('kapital')
    quellen = ((b[0][2].get('years') or {}).get(str(jahr)) or {}).get('quellen') or [] if b else []
    if abs(sum(float(q.get('staking') or 0) for q in quellen if q.get('typ') == 'krypto') - betrag) < 0.05:
        return Punkt('Bitvavo Staking', OK, f'{euro} eingetragen')
    return Punkt('Bitvavo Staking', FEHLT, f'{euro} noch nicht in der letzten Sicherung',
                 [f'1. Jahr {jahr}, Quelle „Bitvavo“ bearbeiten (fehlt sie: neu anlegen, Typ Krypto).',
                  f'2. Bei „Staking-Rewards §22 Nr.3“ {euro[:-2]} eintragen, speichern.',
                  '3. „⬇︎ Backup (JSON)“ klicken. Daran erkenne ich, dass es geklappt hat.'],
                 'Steuer-Kapital öffnen', im_browser(KAPITAL_TOOL))


def p_unterlagen(jahr):
    # Ohne Jahreszahl im Namen zählt eine Datei nur, wenn sie nach Jahresende entstand: ein Export
    # vom September sieht sonst aus wie der fürs ganze Jahr.
    ende = time.mktime((jahr + 1, 1, 1, 0, 0, 0, 0, 0, -1))
    vorhanden = [nfc(os.path.basename(p)) for p in dateien(jahresordner(STEUER_FINANZEN, jahr))
                 if re.search(r'(?<!\d)20\d{2}(?!\d)', os.path.basename(p)) or mtime(p) >= ende]
    aus = []
    for u in lies_unterlagen():
        if any(enthaelt(n, u['datei']) and passt_zum_jahr(n, jahr) for n in vorhanden):
            aus.append(Punkt(u['name'], OK))
        elif HEUTE < datetime.date(jahr + 1, u['monat'], 1) or HEUTE.year == jahr + 1 and HEUTE.month == u['monat']:
            aus.append(Punkt(u['name'], SPAETER, f"kommt meist im {MONATE[u['monat']]} · {u['woher']}", monat=u['monat']))
        else:
            aus.append(Punkt(u['name'], FEHLT, 'müsste da sein',
                             [f"Woher: {u['woher']}", 'In Downloads oder auf den Schreibtisch legen, ich lege es ab.',
                              'Gibt es das nicht mehr? Zeile in unterlagen.txt löschen.'],
                             'nachsehen, ob es da ist', lambda: frage("\n  Wenn die Datei da ist: Enter ")))
    return aus


def berichte(jahr):
    namen = [nfc(os.path.basename(p)) for p in dateien(jahresordner(STEUER_FINANZEN, jahr), rekursiv=False)]
    return (any(re.match(rf'{jahr} Steuer-Bericht.*\.pdf$', n) for n in namen),
            any(re.match(rf'Steuer-Übersicht.*{jahr}.*\.pdf$', n) for n in namen))


def p_berichte(jahr, bereit):
    a, b = berichte(jahr)
    aus = []
    for da, name, tool in ((a, 'PDF aus dem Steuer-Tool', STEUER_TOOL), (b, 'PDF aus Steuer-Kapital', KAPITAL_TOOL)):
        if da:
            aus.append(Punkt(name, OK))
        elif not bereit:
            aus.append(Punkt(name, SPAETER, 'ganz zum Schluss'))
        else:
            aus.append(Punkt(name, FEHLT, 'fürs Steuerbüro', [
                'Vorher: Bescheinigungen eingetragen? Pauschalen fürs Jahr einmal von Claude prüfen lassen.',
                f'Jahr {jahr} einstellen → „📄 Als PDF“ → sichern. Der Name passt schon.'], 'Tool öffnen', im_browser(tool)))
    return aus


def p_eingang(jahr):
    """Der Schreibtisch-Ordner muss aufs laufende Jahr zeigen, sobald das alte ausgewertet ist."""
    if not os.path.islink(EINGANG) or jahr != HEUTE.year - 1:
        return None
    neu = jahresordner(KAEUFE, HEUTE.year)
    if os.path.realpath(EINGANG) != os.path.realpath(jahresordner(KAEUFE, jahr)):
        return None

    def tun():
        os.makedirs(neu, exist_ok=True)
        os.remove(EINGANG)                                  # nur die Verknüpfung, kein Ordner
        os.symlink(neu, EINGANG)
        print(f"  ✓ zeigt jetzt auf {os.path.basename(neu)}")
    return Punkt('Rechnungen-Eingang', FEHLT, f'zeigt noch auf {jahr}',
                 [f'Neue Belege vom Schreibtisch landen sonst im alten Jahr. Nachzügler für {jahr} dann',
                  f'direkt in {os.path.relpath(jahresordner(KAEUFE, jahr), BUERO)} legen.'], f'auf {HEUTE.year} umstellen', tun)


def beschriften(jahr):
    """Nur die neuen PDFs benennen: Vorschau, Rückfrage, dann umbenennen."""
    befehl = [sys.executable, os.path.join(HIER, 'rechnungen_umbenennen.py'), str(jahr)]
    print('\n  Ich lese die neuen Rechnungen …\n', flush=True)
    aus = subprocess.run(befehl, capture_output=True, text=True)
    print(aus.stdout + aus.stderr)
    if 'würden umbenannt' in aus.stdout and not re.search(r'^0 Datei', aus.stdout, re.M):
        if frage('  So umbenennen? [J/n] ') in ('', 'j', 'ja', 'y'):
            subprocess.call(befehl + ['--los'])
    frage('\n  Weiter mit Enter ')


# ---- Ablauf ------------------------------------------------------------------
def uebersicht(jahr):
    """[(Überschrift, [Punkte])] in der Reihenfolge, in der man es erledigt."""
    laufend = jahr == HEUTE.year
    fertig, _ = steuertool_importiert(jahr)
    vorab = [p_bausteine(), p_ordner(jahr), p_backup(fertig, 60 if laufend else 30)]
    holen = [p_konto(jahr), p_rechnungen(jahr)] + ([] if laufend else [p_ibkr_report(jahr)])
    belege = [p_belege(jahr)]
    if belege[0].status == OK:                              # sonst zeigte das den Stand vom letzten Lauf
        belege += [p_einordnen(jahr), p_doppelte(jahr), p_fehlende(jahr)]
    if laufend:
        gruppen = [('Vorab', vorab), ('Herunterladen', holen), ('Auswerten', belege), ('Importieren', [p_import_steuer(jahr)])]
    else:
        belege_ok = all(p is None or p.status in (OK, HINWEIS) for p in belege)
        unterlagen = p_unterlagen(jahr)
        arbeit = [p_import_steuer(jahr), p_import_kapital(jahr), p_staking(jahr)]
        bereit = all(p is None or p.status in (OK, HINWEIS) for p in vorab + holen + belege + arbeit + unterlagen)
        gruppen = [('Vorab', vorab), ('Herunterladen', holen),
                   ('Auswerten', belege + [p_ibkr_json(jahr), p_eingang(jahr) if belege_ok else None]),
                   ('Importieren', arbeit), ('Bescheinigungen', unterlagen), ('Abschluss', p_berichte(jahr, bereit))]
    return [(t, [p for p in ps if p]) for t, ps in gruppen if any(ps)]


def zeige(jahr, gruppen):
    print('\n' + '═' * 64 + f"\n  STEUER {jahr}" + ('   (laufendes Jahr)' if jahr == HEUTE.year else '') + '\n' + '═' * 64)
    for titel, punkte in gruppen:
        print(f"\n  {titel}")
        # Was erst in späteren Monaten kommt, in einer Zeile: sonst passt es nicht auf einen Blick.
        spaeter = [p for p in punkte if p.status == SPAETER and p.monat and p.monat != HEUTE.month]
        for p in punkte:
            if p in spaeter:
                continue
            print(f"   {ZEICHEN[p.status]} {p.name:<26} {p.info}")
            if p.status == HINWEIS:
                for z in p.anleitung:
                    print(f"       {z}")
        for m in sorted({p.monat for p in spaeter}):
            print(f"   {ZEICHEN[SPAETER]} {'im ' + MONATE[m]:<26} {', '.join(p.name for p in spaeter if p.monat == m)}")


def standardjahr():
    vorjahr = HEUTE.year - 1
    return HEUTE.year if all(berichte(vorjahr)) else vorjahr


def main():
    arg = next((a for a in sys.argv[1:] if re.fullmatch(r'20\d{2}', a)), None)
    jahr = int(arg) if arg else standardjahr()
    uebersprungen = set()
    while True:
        if sys.stdout.isatty():
            print('\033[2J\033[3J\033[H', end='')           # jede Übersicht beginnt oben im Fenster
        downloads_ablegen(jahr)
        gruppen = uebersicht(jahr)
        zeige(jahr, gruppen)
        alle = [p for _, ps in gruppen for p in ps]
        offen = next((p for p in alle if p.status == FEHLT and p.name not in uebersprungen), None)
        print('\n' + '─' * 64)
        if offen:
            print(f"  NÄCHSTER SCHRITT: {offen.name} — {offen.info}\n")
            for z in offen.anleitung:
                print(f"    {z}")
            if offen.anleitung:
                print()
            if offen.tun:
                print(f"  [Enter] {offen.knopf}")
            print("  [w] überspringen")
        else:
            wartet = [p for p in alle if p.status == SPAETER]
            liegen = [p.name for p in alle if p.status == FEHLT]
            if liegen:
                print("  Übersprungen: " + ', '.join(liegen))
            elif wartet:
                print("  Im Moment nichts zu tun. Starte mich wieder, wenn neue Bescheinigungen da sind.")
            else:
                print(f"  ✓ {jahr} ist fertig." if jahr < HEUTE.year else "  ✓ Alles auf dem neuesten Stand.")
        print("\n  Oder direkt:")
        print("  [r] Rechnungen beschriften   [b] Belege auswerten    [i] IBKR auswerten")
        print("  [t] Steuer-Tool öffnen       [k] Steuer-Kapital öffnen")
        print("  [Jahreszahl] anderes Jahr    [q] Ende")
        a = frage("  > ")
        if a == 'q' or (a == '' and not offen):
            break
        if a == '' and offen.tun:
            offen.tun()
        elif a == 'w' and offen:
            uebersprungen.add(offen.name)
        elif a == 'r':
            beschriften(jahr)
        elif a == 't':
            oeffnen(STEUER_TOOL)
        elif a == 'k':
            oeffnen(KAPITAL_TOOL)
        elif a == 'b':
            skript(os.path.join(HIER, 'steuer_vorbereiten.py'), str(jahr))()
        elif a == 'i':
            skript(os.path.join(KAPITAL, 'ibkr_auswerten.py'), str(jahr))()
        elif re.fullmatch(r'20\d{2}', a) and int(a) <= HEUTE.year:
            jahr, uebersprungen = int(a), set()
    print("\n  Bis zum nächsten Mal.")


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n  Abgebrochen.")
