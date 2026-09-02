#!/usr/bin/env python3
"""
EIN Befehl für den ganzen Steuer-Durchlauf. Zum direkten Dransitzen gedacht:
läuft interaktiv im Terminal, öffnet am Ende selbst die nächsten Fenster.

    python3 steuer_vorbereiten.py            # 1. Halbjahr (Standard aus belege_uebersicht.py)
    python3 steuer_vorbereiten.py 2026-12-31 # bis Jahresende

Macht nacheinander:
  0. Rechnungen umbenennen — Vorschau zeigen, auf Zuruf wirklich umbenennen
  1. Belege auswerten   — PDFs + Kontoauszug -> Prüfliste (CSV) + Buchungen (JSON)
  2. Belege stempeln    — gestempelte Kopien nach _Gestempelt/ (Originale bleiben)
  3. Import vorbereiten — Rechnungen + Kontoauszug + Belege gebündelt nach _Import/

Am Ende steht IMMER eine einzige, unmissverständliche nächste Aktion da — offene
Punkte (Prüfliste + zuordnung.txt) werden automatisch geöffnet, oder bei null offenen
Punkten gleich der Import-Ordner und das Steuer-Tool selbst.
"""
import os, sys, re, json, glob, subprocess

HIER = os.path.dirname(os.path.abspath(__file__))
JAHR = "2026"
BASIS = f"/Users/_Markus/_Büro/_Rechnungen/_Käufe/_{JAHR}"
STEUER_FINANZEN = "/Users/_Markus/_Büro/_Steuer_Finanzen"
IMP = os.path.join(STEUER_FINANZEN, JAHR, "_Import")
ZUORDNUNG_DATEI = os.path.join(STEUER_FINANZEN, "zuordnung.txt")


def lauf(skript, titel):
    print(f"\n── {titel} " + "─" * max(0, 46 - len(titel)))
    r = subprocess.run([sys.executable, os.path.join(HIER, skript)],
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
vorschau = subprocess.run([sys.executable, os.path.join(HIER, 'rechnungen_umbenennen.py')],
                          capture_output=True, text=True)
print(vorschau.stdout.strip() or '(keine Ausgabe)')
if re.search(r'würden umbenannt \((?!0\))', vorschau.stdout):
    antwort = input("\nJetzt wirklich umbenennen? [J/n] ").strip().lower()
    if antwort in ('', 'j', 'ja', 'y', 'yes'):
        subprocess.run([sys.executable, os.path.join(HIER, 'rechnungen_umbenennen.py'), '--los'])

# ---- Optionales Enddatum durchreichen ---------------------------------------
if len(sys.argv) > 1 and re.match(r'^\d{4}-\d{2}-\d{2}$', sys.argv[1]):
    p = os.path.join(HIER, 'belege_uebersicht.py')
    s = open(p, encoding='utf-8').read()
    j, m, t = sys.argv[1].split('-')
    s = re.sub(r'BIS\s*=\s*datetime\.date\(\d+,\s*\d+,\s*\d+\)',
               f'BIS    = datetime.date({int(j)}, {int(m)}, {int(t)})', s, count=1)
    open(p, 'w', encoding='utf-8').write(s)
    print(f"\nZeitraum bis {sys.argv[1]} gesetzt.")

# ---- 1-3) Die eigentliche Kette ---------------------------------------------
a = lauf('belege_uebersicht.py', 'Belege auswerten')
lauf('belege_stempeln_alle.py', 'Belege stempeln')
c = lauf('import_vorbereiten.py', 'Import vorbereiten')

GENERATOR_TOOL = os.path.join(HIER, '..', 'xrechnung-generator', 'xrechnung_generator.html')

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
    ziele = [IMP, os.path.join(HIER, 'steuer-tool.html')]
    if tage_rechnungen is not None:
        ziele.append(GENERATOR_TOOL)
    oeffnen(*ziele)
