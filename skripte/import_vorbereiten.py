#!/usr/bin/env python3
"""
Sammelt alles, was das Steuer-Tool importieren soll, in EINEM Ordner: _Import/

Holt selbstständig:
  - den neuesten Generator-Export (Steuer-Export ODER Sicherung) aus ~/Downloads
    bzw. dem Generator-Ordner und macht daraus die Rechnungsliste
  - den neuesten Kontoauszug (…umsatz.CSV) aus ~/Downloads
  - die Beleg-Buchungen (erzeugt belege_uebersicht.py), ergänzt um Dauerposten vom Konto
    (Krankenversicherung, Verband …; Regeln in _Regeln/dauerposten.txt)

Damit muss nur noch im Steuer-Tool „⤴ Dateien importieren" -> Ordner -> alles auswählen.
"""
import csv as csvlib
import json, os, re, sys, glob, shutil, time, datetime
from ordner import GENERATOR, KAEUFE, REGELN, STEUER_FINANZEN, jahresordner

# Viertstelliges Argument schlägt das heutige Jahr (steuer_vorbereiten.py gibt es mit).
JAHR = next((a for a in sys.argv[1:] if re.fullmatch(r'\d{4}', a)), None) or str(datetime.date.today().year)
BASIS = jahresordner(KAEUFE, JAHR)
DOWNLOADS = os.path.expanduser("~/Downloads")
# Fester Ablageort für Kontoauszüge — Markus' eigenes Archiv, existiert dort seit 2018.
KONTO_ORDNER = jahresordner(STEUER_FINANZEN, JAHR)
# Import-Bündel liegt bewusst HIER drin, nicht im steuer-tool-Repo (öffentlich!) —
# damit private Kontodaten/Rechnungen nie in Git landen. Bis 02.09.2026 lag das
# separat unter ~/Documents/Claude/_Steuer-Import; jetzt bei den übrigen echten
# Steuerunterlagen desselben Jahres, statt an einem dritten Ort.
ZIEL = os.path.join(KONTO_ORDNER, "_Import")


def neueste(muster_liste):
    treffer = []
    for m in muster_liste:
        treffer += glob.glob(m, recursive=True)   # recursive erlaubt "**"-Muster
    treffer = [t for t in treffer if os.path.isfile(t)]
    return max(treffer, key=os.path.getmtime) if treffer else None


def rechnungen_aus(pfad):
    """Liest Rechnungen aus Steuer-Export ODER aus einer Generator-Sicherung."""
    with open(pfad, encoding='utf-8') as fh:
        d = json.load(fh)
    # a) fertiger Steuer-Export
    if d.get('_typ') == 'xrechnung-einnahmen':
        return d.get('posten', [])
    # b) Sicherung -> Archiv auspacken
    daten = (d.get('data') or {})
    if 'xrechnung_archiv' in daten:
        arch = json.loads(daten['xrechnung_archiv'])
        out = []
        for e in arch:
            try:
                det = json.loads(e.get('daten') or '{}')
            except Exception:
                det = {}
            out.append({'nr': e.get('nr', ''), 'datum': e.get('datum', ''),
                        'firma': e.get('firma', ''), 'betrag': e.get('betrag', 0),
                        'projekt': (det.get('rProjekt') or '').strip()})
        return out
    return []


def dauerposten(auszug, belege):
    """Wiederkehrende Abbuchungen ohne Rechnung aus dem Kontoauszug -> (Posten, Meldungen)."""
    datei = os.path.join(REGELN, 'dauerposten.txt')
    if not auszug or not os.path.exists(datei):
        return [], []
    zeilen = []
    with open(auszug, encoding='iso-8859-1') as fh:
        for r in csvlib.DictReader(fh, delimiter=';'):
            def feld(*teile):
                return next((v or '' for k, v in r.items() if k and any(t in k.lower() for t in teile)), '')
            m = re.fullmatch(r'(\d{2})\.(\d{2})\.(?:20)?(\d{2})', feld('buchungstag').strip())
            try:
                betrag = float((r.get('Betrag') or '').replace('.', '').replace(',', '.'))
            except ValueError:
                continue
            if m and '20' + m[3] == JAHR:
                zeilen.append((f'20{m[3]}-{m[2]}-{m[1]}', betrag,
                               (feld('zahlungspflichtiger') + ' ' + feld('verwendungszweck')).lower()))
    zeilen.sort()
    voll = bool(zeilen) and zeilen[-1][0] >= f'{JAHR}-12-28'      # erst dann ist die Anzahl aussagekräftig
    posten, meldung, benutzt = [], [], set()
    with open(datei, encoding='utf-8') as fh:
        regeln = [z.strip() for z in fh if z.strip() and not z.lstrip().startswith('#')]
    for regel in regeln:
        f = [t.strip() for t in regel.split('|')]
        ziel = {'s': 'selbst', 'a': 'angestellt', 'so': 'sonder'}.get(f[2].lower()) if len(f) == 6 else None
        suche = [t.strip().lower() for t in f[0].split('+') if t.strip()]
        if not ziel or not suche or f[1].lower() not in ('aus', 'ein') or not f[5].isdigit():
            meldung.append(f'⚠️ dauerposten.txt: Zeile unlesbar: {regel}')
            continue
        ein = f[1].lower() == 'ein'
        name = f[4].replace('{VJ}', str(int(JAHR) - 1))
        n = 0
        for i, (tag, betrag, text) in enumerate(zeilen):
            if i in benutzt or (betrag > 0) != ein or not all(s in text for s in suche):
                continue
            benutzt.add(i)
            n += 1
            # Liegt dazu doch eine Rechnung bei den Belegen, zählt die — sonst stünde es doppelt drin.
            if any(b.get('datum') == tag and abs(float(b.get('betrag') or 0) - abs(betrag)) < 0.005 for b in belege):
                meldung.append(f'{name} vom {tag[8:]}.{tag[5:7]}.: schon als Beleg da')
                continue
            posten.append({'datei': '', 'datum': tag, 'typ': 'ein' if ein else 'aus', 'betrag': round(abs(betrag), 2),
                           'kategorie': f[3], 'text': name.replace('{Q}', str((int(tag[5:7]) + 2) // 3)), 'ziel': ziel,
                           'konto': 'B', 'zahlungsart': 'B', 'notiz': 'aus dem Kontoauszug', 'quelle': 'konto'})
        if voll and n != int(f[5]):
            meldung.append(f'⚠️ {name}: {n}× gefunden, {f[5]}× erwartet')
    posten.sort(key=lambda p: p['datum'])
    for i, p in enumerate(posten, 1):
        p['belegnr'] = f'K{JAHR[2:]}-{i:02d}'
    return posten, meldung


os.makedirs(ZIEL, exist_ok=True)
bericht = []

# ---- 1) Rechnungen -----------------------------------------------------------
quelle = neueste([
    os.path.join(DOWNLOADS, "Einnahmen fuer Steuer-Tool*.json"),
    os.path.join(DOWNLOADS, "XRechnung-Sicherung*.json"),
    os.path.join(GENERATOR, "Einnahmen fuer Steuer-Tool*.json"),
    os.path.join(GENERATOR, "XRechnung-Sicherung*.json"),
    os.path.join(BASIS, "Einnahmen fuer Steuer-Tool*.json"),
])
if quelle:
    posten = rechnungen_aus(quelle)
    # Entwürfe raus: ohne Betrag oder ohne Empfänger ist nichts zu buchen
    posten = [p for p in posten if (p.get('betrag') or 0) > 0 and str(p.get('nr') or '').strip()]
    # Stand in den Dateinamen: im Auswahldialog sofort sichtbar, ob der Export alt ist
    stand_iso = time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(quelle)))
    for alt in glob.glob(os.path.join(ZIEL, f"1 Rechnungen {JAHR}*.json")):
        os.remove(alt)
    ziel = os.path.join(ZIEL, f"1 Rechnungen {JAHR} (Stand {stand_iso}).json")
    with open(ziel, 'w', encoding='utf-8') as fh:
        json.dump({'_typ': 'xrechnung-einnahmen', '_stand': stand_iso,
                   'posten': posten}, fh, ensure_ascii=False, indent=1)
    stand = time.strftime('%d.%m.%Y %H:%M', time.localtime(os.path.getmtime(quelle)))
    tage = int((time.time() - os.path.getmtime(quelle)) / 86400)
    warn = '   ⚠️ Export ist ' + str(tage) + ' Tage alt — neu exportieren?' if tage >= 3 else ''
    bericht.append(f"Rechnungen:  {len(posten):>3} Stück   (Stand {stand}){warn}")
else:
    bericht.append("Rechnungen:  KEINE Quelle gefunden — im Generator einmal exportieren")

# ---- 2) Kontoauszug ----------------------------------------------------------
csv = neueste([os.path.join(DOWNLOADS, "*umsatz*.CSV"), os.path.join(DOWNLOADS, "*umsatz*.csv"),
               os.path.join(BASIS, "*umsatz*.CSV"), os.path.join(BASIS, "*umsatz*.csv"),
               # rekursiv, weil die Unterordner-Benennung ("Kontoauszüge 2026" o.ä.) variieren kann
               os.path.join(KONTO_ORDNER, "**", "*umsatz*.CSV"),
               os.path.join(KONTO_ORDNER, "**", "*umsatz*.csv"),
               # auch die bereits abgelegte Datei wiedererkennen (sie heißt dann anders)
               os.path.join(ZIEL, "2 Kontoauszug*.csv")])
if csv:
    # Stand aus dem Dateinamen (Sparkasse: 20260729-…-umsatz.CSV) — das Änderungsdatum
    # taugt nicht, es springt beim Kopieren auf „heute".
    name = os.path.basename(csv)
    m = re.search(r'(20\d{2})(\d{2})(\d{2})', name) or re.search(r'Stand (20\d{2})-(\d{2})-(\d{2})', name)
    if m:
        stand_iso = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    else:
        stand_iso = time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(csv)))
    ziel = os.path.join(ZIEL, f"2 Kontoauszug {JAHR} (Stand {stand_iso}).csv")
    if os.path.abspath(csv) != os.path.abspath(ziel):
        if os.path.dirname(os.path.abspath(csv)) == os.path.abspath(ZIEL):
            os.replace(csv, ziel)        # liegt schon hier -> nur umbenennen, kein Duplikat
        else:
            shutil.copy2(csv, ziel)      # ERST kopieren …
    for alt in glob.glob(os.path.join(ZIEL, f"2 Kontoauszug {JAHR}*.csv")):
        if os.path.abspath(alt) != os.path.abspath(ziel):
            os.remove(alt)               # … DANN alte Stände wegräumen
    tage = (time.time() - time.mktime(time.strptime(stand_iso, '%Y-%m-%d'))) / 86400
    warn = f'   ⚠️ Auszug ist {int(tage)} Tage alt — neu laden?' if tage >= 7 else ''
    bericht.append(f"Kontoauszug: Stand {'.'.join(reversed(stand_iso.split('-')))}{warn}")
else:
    bericht.append("Kontoauszug: KEINE CSV gefunden — im Online-Banking exportieren")

# ---- 3) Beleg-Buchungen ------------------------------------------------------
belege = neueste([os.path.join(BASIS, "Beleg-Import-*.json"),
                  os.path.join(BASIS, "*-import.json"),   # so heisst die Datei aus belege_uebersicht.py
                  os.path.join(ZIEL, "3 Belege*.json")])
if belege:
    ziel = os.path.join(ZIEL, f"3 Belege {JAHR}.json")
    if os.path.abspath(belege) != os.path.abspath(ziel):
        shutil.copy2(belege, ziel)
    for alt in glob.glob(os.path.join(ZIEL, f"3 Belege {JAHR}*.json")):
        if os.path.abspath(alt) != os.path.abspath(ziel):
            os.remove(alt)               # frühere Namen ("…-H1") nicht danebenstehen lassen
    with open(ziel, encoding='utf-8') as fh:
        d = json.load(fh)
    # Beim zweiten Lauf stehen die Dauerposten schon drin: erst raus, dann frisch dazu.
    d['posten'] = [p for p in d.get('posten', []) if p.get('quelle') != 'konto']
    n = len(d['posten'])
    auszug = glob.glob(os.path.join(ZIEL, f"2 Kontoauszug {JAHR}*.csv"))
    dauer, meldungen = dauerposten(auszug[0] if auszug else None, d['posten'])
    d['posten'] += dauer
    with open(ziel, 'w', encoding='utf-8') as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
    bericht.append(f"Belege:      {n:>3} Buchungen")
    bericht.append(f"Dauerposten: {len(dauer):>3} Buchungen vom Konto (stehen mit in „3 Belege“)")
    bericht += ['  ' + m for m in meldungen]
else:
    bericht.append("Belege:      keine — erst belege_uebersicht.py laufen lassen")

print("Import-Ordner:", ZIEL)
for b in bericht:
    print("  " + b)
print("\nIm Steuer-Tool: „⤴ Dateien importieren“ → diesen Ordner → alles auswählen (⌘A).")
