#!/usr/bin/env python3
"""
Sammelt alles, was das Steuer-Tool importieren soll, in EINEM Ordner: _Import/

Holt selbstständig:
  - den neuesten Generator-Export (Steuer-Export ODER Sicherung) aus ~/Downloads
    bzw. dem Generator-Ordner und macht daraus die Rechnungsliste
  - den neuesten Kontoauszug (…umsatz.CSV) aus ~/Downloads
  - die Beleg-Buchungen (erzeugt belege_uebersicht.py)

Damit muss nur noch im Steuer-Tool „⤴ Dateien importieren" -> Ordner -> alles auswählen.
"""
import json, os, re, glob, shutil, time, datetime

# Wo dieses Skript selbst liegt. Alles, was im Claude-Ordner nebenan steht,
# wird von hier aus abgeleitet — nicht mit voller Adresse eingetragen. Ein fest
# verdrahteter Pfad ueberlebt kein Umbenennen und keinen anderen Rechner; genau daran
# sind hier schon zwei Skripte gescheitert (behoben 24.08.2026). Liegt in skripte/,
# also zwei Ebenen hoch bis zum Claude-Ordner.
HIER = os.path.dirname(os.path.abspath(__file__))
WERKSTATT = os.path.dirname(os.path.dirname(HIER))

# Automatisch aus dem heutigen Datum, damit hier nichts von Hand gepflegt werden muss.
# Ausnahme: Anfang Januar noch Vorjahres-Belege nachtragen -> kurz von Hand auf das
# Vorjahr zurückstellen, dann wieder normal.
JAHR = str(datetime.date.today().year)
BASIS = f"/Users/_Markus/_Büro/_Rechnungen/_Käufe/_{JAHR}"
GENERATOR = os.path.join(WERKSTATT, "xrechnung-generator")
DOWNLOADS = os.path.expanduser("~/Downloads")
# Fester Ablageort für Kontoauszüge — Markus' eigenes Archiv, existiert dort seit 2018.
KONTO_ORDNER = f"/Users/_Markus/_Büro/_Steuer_Finanzen/{JAHR}"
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
    ziel = os.path.join(ZIEL, f"3 Belege {JAHR}-H1.json")
    if os.path.abspath(belege) != os.path.abspath(ziel):
        shutil.copy2(belege, ziel)
    with open(ziel, encoding='utf-8') as fh:
        n = len(json.load(fh).get('posten', []))
    bericht.append(f"Belege:      {n:>3} Buchungen")
else:
    bericht.append("Belege:      keine — erst belege_uebersicht.py laufen lassen")

print("Import-Ordner:", ZIEL)
for b in bericht:
    print("  " + b)
print("\nIm Steuer-Tool: „⤴ Dateien importieren“ → diesen Ordner → alles auswählen (⌘A).")
