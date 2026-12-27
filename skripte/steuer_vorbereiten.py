#!/usr/bin/env python3
"""
EIN Befehl für den ganzen Steuer-Durchlauf. Zum direkten Dransitzen gedacht:
läuft interaktiv im Terminal, öffnet am Ende selbst die nächsten Fenster.
Einfacher per Doppelklick: "Steuer vorbereiten.command" eine Ebene höher.

    python3 steuer_vorbereiten.py            # bis heute
    python3 steuer_vorbereiten.py 2026-12-31 # bis zu einem bestimmten Stichtag (Jahresende)

Macht nacheinander:
  0. Rechnungen umbenennen — Vorschau zeigen, auf Zuruf wirklich umbenennen
  1. Belege auswerten   — PDFs + Kontoauszug -> Prüfliste (CSV) + Buchungen (JSON)
  2. Belege stempeln    — gestempelte Kopien nach _Gestempelt/ (Originale bleiben)
  3. Import vorbereiten — Rechnungen + Kontoauszug + Belege gebündelt nach _Import/

Am Ende steht IMMER eine einzige, unmissverständliche nächste Aktion da — offene
Punkte (Prüfliste + zuordnung.txt) werden automatisch geöffnet, oder bei null offenen
Punkten gleich der Import-Ordner und das Steuer-Tool selbst.
"""
import os, sys, re, json, glob, subprocess, datetime

HIER = os.path.dirname(os.path.abspath(__file__))
# Jahr aus dem Stichtag-Argument (z. B. 2026-12-31), sonst aus dem heutigen Datum.
# Wichtig für den Januar: ohne das liefe der Abschluss für 2026 stillschweigend auf
# den Ordnern von 2027.
_STICHTAG = next((a for a in sys.argv[1:] if re.match(r'^\d{4}-\d{2}-\d{2}$', a)), None)
JAHR = _STICHTAG[:4] if _STICHTAG else str(datetime.date.today().year)
# Das laufende Jahr schreibt Markus mit Unterstrich (_2026), ältere ohne — beide zulassen,
# sonst entsteht ein zweiter, leerer Ordner.
_KAEUFE = "/Users/_Markus/_Büro/_Rechnungen/_Käufe"
BASIS = next((p for p in (os.path.join(_KAEUFE, f"_{JAHR}"), os.path.join(_KAEUFE, JAHR))
              if os.path.isdir(p)), os.path.join(_KAEUFE, f"_{JAHR}"))
STEUER_FINANZEN = "/Users/_Markus/_Büro/_Steuer_Finanzen"
IMP = os.path.join(STEUER_FINANZEN, JAHR, "_Import")
ZUORDNUNG_DATEI = os.path.join(STEUER_FINANZEN, "zuordnung.txt")
# Liegt in skripte/, also eine Ebene höher bis zum steuer-tool-Ordner, zwei bis Claude/.
STEUER_TOOL = os.path.join(HIER, '..', 'steuer-tool.html')
GENERATOR_TOOL = os.path.join(HIER, '..', '..', 'xrechnung-generator', 'xrechnung_generator.html')
os.makedirs(BASIS, exist_ok=True)

print("═" * 60)
print(" Vorher kurz checken:")
print(f"  • Aktueller Kontoauszug liegt in {STEUER_FINANZEN}/{JAHR}/Kontoauszüge {JAHR}/ ?")
print(f"  • Neue Belege liegen in Rechnungen-Eingang auf dem Schreibtisch (bzw. schon in {BASIS})?")
print(" Falls nein: erst erledigen. Sonst läuft's jetzt einfach durch.")
print("═" * 60)


def lauf(skript, titel):
    print(f"\n── {titel} " + "─" * max(0, 46 - len(titel)))
    # JAHR mitgeben: sonst nehmen die Folgeskripte das HEUTIGE Jahr. Im Januar
    # 2027 mit Stichtag 2026 schauten sie sonst in den Ordner _2027 und fanden nichts.
    r = subprocess.run([sys.executable, os.path.join(HIER, skript), JAHR],
                       capture_output=True, text=True)
    aus = (r.stdout or '') + (r.stderr or '')
    # Rauschen der PDF-Bibliothek unterdrücken
    zeilen = [z for z in aus.splitlines() if 'Ignoring wrong pointing object' not in z]
    print('\n'.join(zeilen).strip() or '(keine Ausgabe)')
    if r.returncode != 0:
        print(f"   ⚠️  {skript} endete mit Fehler {r.returncode}")
    return '\n'.join(zeilen)


def oeffnen(*pfade):
    for p in pfade:
        if os.path.exists(p):
            subprocess.run(['open', p])


# ---- 0) Rechnungen umbenennen — Vorschau, dann auf Zuruf wirklich -----------
print("── Rechnungen umbenennen " + "─" * 22)
vorschau = subprocess.run([sys.executable, os.path.join(HIER, 'rechnungen_umbenennen.py'), JAHR],
                          capture_output=True, text=True)
print(vorschau.stdout.strip() or '(keine Ausgabe)')
_anzahl = re.search(r'(\d+) Datei\(en\) würden umbenannt', vorschau.stdout)
if _anzahl and int(_anzahl.group(1)) > 0:
    antwort = input("\nJetzt wirklich umbenennen? [J/n] ").strip().lower()
    if antwort in ('', 'j', 'ja', 'y', 'yes'):
        subprocess.run([sys.executable, os.path.join(HIER, 'rechnungen_umbenennen.py'), JAHR, '--los'])

# ---- Enddatum setzen: übergeben, sonst automatisch heute --------------------
enddatum = _STICHTAG or datetime.date.today().isoformat()
p = os.path.join(HIER, 'belege_uebersicht.py')
s = open(p, encoding='utf-8').read()
j, mo, t = enddatum.split('-')
s = re.sub(r'BIS\s*=\s*datetime\.date\(\d+,\s*\d+,\s*\d+\)',
           f'BIS    = datetime.date({int(j)}, {int(mo)}, {int(t)})', s, count=1)
open(p, 'w', encoding='utf-8').write(s)
print(f"\nZeitraum bis {enddatum} gesetzt.")

# ---- 1-3) Die eigentliche Kette ---------------------------------------------
a = lauf('belege_uebersicht.py', 'Belege auswerten')
lauf('belege_stempeln_alle.py', 'Belege stempeln')
c = lauf('import_vorbereiten.py', 'Import vorbereiten')

# ---- Fazit: EINE klare nächste Aktion, keine Optionen -----------------------
print("\n" + "═" * 60)
offen = 0
m = re.search(r'MUSS GEPRÜFT WERDEN\s+(\d+)', a)
if m:
    offen = int(m.group(1))

# Kommt aus einem ANDEREN Tool (Browser-localStorage, kein Datei-Zugriff) — das
# Skript kann es nicht selbst holen, nur merken, dass es alt ist.
tage_rechnungen = None
m2 = re.search(r'Export ist (\d+) Tage alt', c)
if m2:
    tage_rechnungen = int(m2.group(1))

pruefliste = glob.glob(os.path.join(BASIS, "Beleg-Pruefliste-*.csv"))
pruefliste = pruefliste[0] if pruefliste else None

if offen:
    print(f"⚠️  NÄCHSTER SCHRITT: {offen} Beleg(e) prüfen")
    print(f"    Öffnet sich gleich automatisch: Prüfliste + zuordnung.txt.")
    print(f"    In der Prüfliste die PRÜFEN-Zeilen suchen, in zuordnung.txt je eine")
    print(f"    Zeile ergänzen (Format steht im Dateikopf), dann dieses Skript")
    print(f"    nochmal starten.")
    oeffnen(pruefliste, ZUORDNUNG_DATEI)
else:
    print("✓  Alle Belege sind eingeordnet.")
    if os.path.isdir(IMP):
        print("\n   Bereit zum Import:")
        for f in sorted(os.listdir(IMP)):
            pfad = os.path.join(IMP, f)
            n = ''
            if f.endswith('.json'):
                try:
                    n = f"  ({len(json.load(open(pfad, encoding='utf-8')).get('posten', []))} Posten)"
                except Exception:
                    pass
            print(f"     {f}{n}")
    if tage_rechnungen is not None:
        print(f"\n⚠️  RECHNUNGEN SIND {tage_rechnungen} TAGE ALT")
        print(f"    Kommen aus dem Rechnungsgenerator, nicht aus diesem Skript —")
        print(f"    öffnet sich gleich mit. Falls seither neue Rechnungen dazukamen:")
        print(f'    dort unten „Einnahmen exportieren" klicken, Datei nach Downloads,')
        print(f"    dann dieses Skript nochmal starten. Sonst einfach weiter zu:")
    print(f"\n   NÄCHSTER SCHRITT: Öffnet sich gleich automatisch — im Steuer-Tool")
    print(f'   nur noch „⤴ Dateien importieren" → Import-Ordner → alles wählen (⌘A)')
    print(f'   → „x eindeutige jetzt buchen".')
    ziele = [IMP, STEUER_TOOL]
    if tage_rechnungen is not None:
        ziele.append(GENERATOR_TOOL)
    oeffnen(*ziele)
