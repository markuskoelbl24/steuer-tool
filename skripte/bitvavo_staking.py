#!/usr/bin/env python3
"""
Rechnet die Staking-Gutschriften eines Jahres in Euro um (§ 22 Nr. 3 EStG: Wert bei Zufluss).

Bitvavo nennt in der Transaktionsübersicht nur Coin-Mengen. Hier bekommt jede Gutschrift den
Schlusskurs ihres Tages. Ergebnis: „Bitvavo Staking <Jahr>.csv“ neben der PDF, zugleich der
Rechenweg fürs Finanzamt. Abgefragt werden nur öffentliche Kurse (Coin + Jahr), sonst geht
nichts nach draußen.

    python3 bitvavo_staking.py 2026
"""
import collections, csv, datetime, json, logging, os, re, subprocess, sys
from ordner import STEUER_FINANZEN, jahresordner

BEKANNT = {'staking', 'fixed_staking', 'buy', 'sell', 'deposit', 'withdrawal'}


def ergebnis_datei(jahr):
    return os.path.join(jahresordner(STEUER_FINANZEN, jahr), 'Bitvavo', f'Bitvavo Staking {jahr}.csv')


def volles_jahr(text, jahr):
    """Deckt die Übersicht das ganze Jahr ab? Ein Export vom September tut es nicht."""
    m = re.search(rf'Transaktionsübersicht:\s*{jahr}\s+\w+\s+(20\d\d)', text)
    if m:
        return int(m[1]) > jahr                             # „2026 … Januar 2027“ = nach Jahresende erstellt
    m = re.search(r'bis\s+einschließlich\s+(\d\d)-(\d\d)-(20\d\d)', text)
    return bool(m) and datetime.date(int(m[3]), int(m[2]), int(m[1])) >= datetime.date(jahr, 12, 31)


def buchungen(pfad, jahr):
    """[(Tag, Art, Coin, Menge)] und die Zahl der Zeilen, die nicht lesbar waren."""
    import pdfplumber
    logging.disable(logging.CRITICAL)
    with pdfplumber.open(pfad) as pdf:
        text = '\n'.join((s.extract_text() or '') for s in pdf.pages)
    zeilen = re.findall(rf'^.*\b{jahr}-\d\d-\d\d \d\d:\d\d:\d\d.*$', text, re.M)
    gelesen = [re.search(r'(20\d\d-\d\d-\d\d) \d\d:\d\d:\d\d (\w+) ([A-Z0-9]+) (-?[\d.]+)', z) for z in zeilen]
    return [(m[1], m[2].lower(), m[3], float(m[4])) for m in gelesen if m], sum(1 for m in gelesen if not m)


def tageskurse(coin, jahr):
    """{Tag: Schlusskurs in Euro}. Mit curl, weil Pythons eigener Abruf hier hängen blieb."""
    start = int(datetime.datetime(jahr, 1, 1, tzinfo=datetime.timezone.utc).timestamp() * 1000)
    ende = int(datetime.datetime(jahr + 1, 1, 1, tzinfo=datetime.timezone.utc).timestamp() * 1000)
    url = f'https://api.bitvavo.com/v2/{coin}-EUR/candles?interval=1d&limit=1000&start={start}&end={ende}'
    try:
        kerzen = json.loads(subprocess.run(['curl', '-s', '-m', '20', url], capture_output=True, text=True).stdout)
        return {datetime.datetime.fromtimestamp(k[0] / 1000, datetime.timezone.utc).strftime('%Y-%m-%d'): float(k[4])
                for k in kerzen}
    except (ValueError, TypeError, KeyError, IndexError):   # kein Netz oder Coin nicht gehandelt
        return {}


def summe(jahr):
    """Der ausgerechnete Betrag oder None."""
    try:
        with open(ergebnis_datei(jahr), encoding='utf-8-sig') as fh:
            letzte = [z for z in csv.reader(fh, delimiter=';') if z][-1]
        return float(letzte[-1].replace(',', '.')) if letzte[0] == 'Summe' else None
    except (OSError, ValueError, IndexError):
        return None


def rechne(pfad, jahr):
    alle, unlesbar = buchungen(pfad, jahr)
    gut = [b for b in alle if b[1] in ('staking', 'fixed_staking')]
    if unlesbar:
        print(f"  ! {unlesbar} Zeile(n) der PDF nicht lesbar. Bitte Claude fragen, ob etwas fehlt.")
    fremd = {b[1] for b in alle} - BEKANNT
    if fremd:
        print(f"  ! Unbekannte Buchungsart: {', '.join(sorted(fremd))}. Ist nicht mitgerechnet, bitte Claude fragen.")
    kurse = {c: tageskurse(c, jahr) for c in sorted({b[2] for b in gut})}
    fehlt = sorted({f'{c} am {t}' for t, _, c, _ in gut if t not in kurse[c]})
    if fehlt:
        print(f"  Kein Kurs für {', '.join(fehlt[:4])}{' …' if len(fehlt) > 4 else ''}.")
        print("  Internet an? Dann später noch einmal. Bleibt es dabei: Claude fragen. Es wurde nichts gespeichert.")
        return None
    zeilen = [(t, a, c, m, kurse[c][t], m * kurse[c][t]) for t, a, c, m in gut]
    je_coin = collections.defaultdict(lambda: [0, 0.0])
    for _, _, c, m, _, w in zeilen:
        je_coin[c][0] += m
        je_coin[c][1] += w
    gesamt = round(sum(z[-1] for z in zeilen), 2)
    dezimal = lambda x, n: f'{x:.{n}f}'.replace('.', ',')
    with open(ergebnis_datei(jahr), 'w', encoding='utf-8-sig', newline='') as fh:
        w = csv.writer(fh, delimiter=';')
        w.writerow(['Datum', 'Art', 'Coin', 'Menge', 'Schlusskurs_EUR', 'Wert_EUR'])
        for t, a, c, m, k, wert in zeilen:
            w.writerow([t, a, c, dezimal(m, 8), dezimal(k, 6), dezimal(wert, 4)])
        w.writerow(['Summe', '', '', '', 'Kurse: Bitvavo, Tagesschluss', dezimal(gesamt, 2)])
    print(f"  {len(gut)} Gutschriften in {jahr}:")
    for c, (m, wert) in sorted(je_coin.items(), key=lambda x: -x[1][1]):
        print(f"    {c:<6}{dezimal(m, 8):>18}   {dezimal(wert, 2):>9} €")
    print(f"    {'Summe':<24}   {dezimal(gesamt, 2):>9} €")
    print(f"  Rechenweg: {os.path.basename(ergebnis_datei(jahr))} (liegt neben der PDF)")
    if any(b[1] == 'sell' for b in alle):
        print("\n  ! Du hast auch verkauft. Dafür bei Bitvavo die komplette Historie als CSV laden und in")
        print("    Steuer-Kapital bei der Quelle Bitvavo unter „Bitvavo-CSV auswerten“ einlesen.")
    return gesamt


if __name__ == '__main__':
    jahr = int(next((a for a in sys.argv[1:] if re.fullmatch(r'20\d\d', a)), datetime.date.today().year - 1))
    ordner = os.path.dirname(ergebnis_datei(jahr))
    import pdfplumber
    logging.disable(logging.CRITICAL)
    for name in sorted(os.listdir(ordner)) if os.path.isdir(ordner) else []:
        if name.lower().endswith('.pdf'):
            with pdfplumber.open(os.path.join(ordner, name)) as pdf:
                kopf = '\n'.join((s.extract_text() or '') for s in pdf.pages[:2])
            if volles_jahr(kopf, jahr):
                sys.exit(0 if rechne(os.path.join(ordner, name), jahr) is not None else 1)
    sys.exit(f"  Keine Bitvavo-Übersicht für das ganze Jahr {jahr} gefunden.")
