#!/usr/bin/env python3
"""
EIN Befehl für den ganzen Steuer-Durchlauf. Zum direkten Dransitzen gedacht:
läuft interaktiv im Terminal, öffnet am Ende selbst die nächsten Fenster.
Normalerweise ruft ihn der Starter auf: „STEUER.command“ in _Steuer_Finanzen (steuer_start.py).
Der führt auch durch die nächsten Schritte; dann öffnet dieses Skript selbst keine Fenster.

    python3 steuer_vorbereiten.py            # fragt nach dem Jahr (im Januar: Vorschlag Vorjahr)
    python3 steuer_vorbereiten.py 2026       # ganzes Jahr bzw. laufendes Jahr bis heute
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
from ordner import GENERATOR, KAEUFE, STEUER_FINANZEN, jahresordner

HIER = os.path.dirname(os.path.abspath(__file__))
# Jahr aus dem Stichtag-Argument (z. B. 2026-12-31), sonst aus dem heutigen Datum.
# Wichtig für den Januar: ohne das liefe der Abschluss für 2026 stillschweigend auf
# den Ordnern von 2027.
_STICHTAG = next((a for a in sys.argv[1:] if re.match(r'^\d{4}-\d{2}-\d{2}$', a)), None)
_HEUTE = datetime.date.today()
JAHR = (_STICHTAG[:4] if _STICHTAG
        else next((a for a in sys.argv[1:] if re.fullmatch(r'\d{4}', a)), None))
if not JAHR:
    _vorschlag = str(_HEUTE.year - 1 if _HEUTE.month == 1 else _HEUTE.year)
    JAHR = input(f"Welches Steuerjahr? [Enter = {_vorschlag}] ").strip() or _vorschlag
if not re.fullmatch(r'20\d{2}', JAHR) or int(JAHR) > _HEUTE.year:
    sys.exit(f"„{JAHR}“ ist kein mögliches Steuerjahr. Bitte neu starten.")
if not _STICHTAG and int(JAHR) < _HEUTE.year:
    _STICHTAG = f"{JAHR}-12-31"          # vergangenes Jahr: immer das ganze
BASIS = jahresordner(KAEUFE, JAHR)
JAHRES_ORDNER = jahresordner(STEUER_FINANZEN, JAHR)
IMP = os.path.join(JAHRES_ORDNER, "_Import")
ZUORDNUNG_DATEI = os.path.join(STEUER_FINANZEN, "_Regeln", "zuordnung.txt")
# Liegt in skripte/, also eine Ebene höher bis zum steuer-tool-Ordner, zwei bis Claude/.
STEUER_TOOL = os.path.join(HIER, '..', 'steuer-tool.html')
GENERATOR_TOOL = os.path.join(GENERATOR, 'xrechnung_generator.html')
os.makedirs(BASIS, exist_ok=True)
VOM_STARTER = bool(os.environ.get('STEUER_STARTER'))

if not VOM_STARTER:
    print("═" * 60)
    print(f" STEUERJAHR {JAHR} — vorher kurz checken:")
    print(f"  • Aktueller Kontoauszug liegt in {JAHRES_ORDNER}/Kontoauszüge {JAHR}/ ?")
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
        # Hier ABBRECHEN: sonst stünde unten „Alle Belege sind eingeordnet", obwohl gar
        # nicht ausgewertet wurde, und im Import-Ordner lägen noch die alten Dateien.
        print("\n" + "═" * 60)
        print(f"❌  ABGEBROCHEN bei „{titel}“ — es ist NICHTS fertig zum Import.")
        print("    Der Grund steht direkt darüber. Beheben, dann neu starten.")
        sys.exit(1)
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

if VOM_STARTER:
    sys.exit(0)                          # was jetzt dran ist, sagt der Starter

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
pruefliste = max(pruefliste, key=os.path.getmtime) if pruefliste else None   # H1 und H2 liegen nebeneinander

if offen:
    print(f"⚠️  NÄCHSTER SCHRITT: {offen} Beleg(e) prüfen")
    print(f"    Öffnet sich gleich automatisch: Prüfliste + zuordnung.txt.")
    print(f"    In der Prüfliste die PRÜFEN-Zeilen suchen, in zuordnung.txt je eine")
    print(f"    Zeile ergänzen (Format steht im Dateikopf), dann dieses Skript")
    print(f"    nochmal starten.")
    oeffnen(pruefliste, ZUORDNUNG_DATEI)
elif 'KEINE' in c:
    print("❌  NOCH NICHT VOLLSTÄNDIG — bitte noch nichts importieren.")
    print("    Oben unter „Import vorbereiten“ steht, was fehlt. Besorgen, dann neu starten.")
    if 'KEINE Quelle gefunden' in c:
        oeffnen(GENERATOR_TOOL)
    sys.exit(1)
else:
    print("✓  Alle Belege sind eingeordnet.")
    if os.path.isdir(IMP):
        print("\n   Bereit zum Import:")
        for f in sorted(x for x in os.listdir(IMP) if not x.startswith('.')):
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
