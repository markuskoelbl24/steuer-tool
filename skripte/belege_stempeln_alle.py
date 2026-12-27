#!/usr/bin/env python3
"""
Stempelt alle gebuchten Belege aus dem Import-JSON -> Unterordner _Gestempelt/.

Originale bleiben unverändert. Jederzeit wiederholbar: der Stempel wird aus den
Metadaten neu erzeugt, vorhandene gestempelte Dateien werden überschrieben.
Ein Beleg mit mehreren Buchungen (Aufteilung A+S) bekommt EINEN Stempel mit Summe.
"""
import json, os, sys, glob, collections, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from belege_stempel import stamp_pdf, fmt_eur

# Automatisch aus dem heutigen Datum. Ein viertstelliges Argument schlägt es —
# so stempelt "… 2026" auch im Januar 2027 noch die Belege von 2026.
_JAHR_ARG = next((a for a in sys.argv[1:] if a.isdigit() and len(a) == 4), None)
_JAHR = _JAHR_ARG or str(datetime.date.today().year)
# Markus schreibt nur das laufende Jahr mit Unterstrich — ältere Ordner heißen "2025".
ORDNER = next((p for p in (f"/Users/_Markus/_Büro/_Rechnungen/_Käufe/_{_JAHR}",
                           f"/Users/_Markus/_Büro/_Rechnungen/_Käufe/{_JAHR}")
               if os.path.isdir(p)), f"/Users/_Markus/_Büro/_Rechnungen/_Käufe/_{_JAHR}")
ZIEL = os.path.join(ORDNER, "_Gestempelt")
# Per Glob statt festem Namen -> unabhängig davon, ob belege_uebersicht.py gerade
# H1, H2 oder einen anderen Zeitraum ins Dateinamen-Etikett schreibt.
_kand = sorted(glob.glob(os.path.join(ORDNER, "Beleg-Pruefliste-*-import.json")),
               key=os.path.getmtime)
if not _kand:
    raise SystemExit("Kein Import-JSON gefunden — erst belege_uebersicht.py laufen lassen.")
IMPORT = _kand[-1]

posten = json.load(open(IMPORT, encoding='utf-8'))['posten']

# Buchungen pro Beleg-Nr bündeln (ein Beleg kann mehrere Buchungen haben)
pro_beleg = collections.OrderedDict()
for p in posten:
    pro_beleg.setdefault(p['belegnr'], []).append(p)

os.makedirs(ZIEL, exist_ok=True)
stat = collections.Counter()
for nr, bu in pro_beleg.items():
    erste = bu[0]
    src = os.path.join(ORDNER, erste['datei'])
    if not os.path.exists(src):
        print(f"  FEHLT: {erste['datei']}"); stat['fehlt'] += 1; continue

    summe = round(sum(b['betrag'] for b in bu), 2)
    art = erste.get('zahlungsart') or ('K' if erste.get('konto') == 'K' else 'B')
    datum = '.'.join(reversed(erste['datum'].split('-')))

    # Zusatzzeile nur, wenn der gebuchte Betrag vom Rechnungsbetrag abweicht
    teil = None
    voll = erste.get('voll')
    if erste['typ'] == 'ein':
        teil = 'Gutschrift — als Betriebseinnahme erfasst'
    elif voll and abs(voll - summe) > 0.005:
        teil = f"abzugsfähig: {fmt_eur(summe)} von {fmt_eur(voll)} ({erste.get('anteil')} %)"
    elif len(bu) > 1:
        teil = ' + '.join(f"{fmt_eur(b['betrag'])} {'A' if b['ziel']=='angestellt' else 'S'}" for b in bu)

    meta = dict(belegnr=nr, abfluss=datum, art=art, betrag=summe, teil=teil)
    basis, ext = os.path.splitext(erste['datei'])
    dst = os.path.join(ZIEL, f"{basis} [{nr}]{ext}")
    modus = stamp_pdf(src, dst, meta)
    stat[modus] += 1
    print(f"  {nr}  {erste['datei'][:38]:40} {fmt_eur(summe):>10}  {art:2}  {modus}")

print(f"\n{sum(stat[k] for k in ('freifläche','streifen','zusatzseite'))} Belege gestempelt -> {ZIEL}")
for k, v in stat.items():
    print(f"   {k:14} {v}")
