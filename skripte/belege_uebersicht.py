#!/usr/bin/env python3
"""
Prüfübersicht aller Belege -> CSV zum Durchsehen in Numbers/Excel.

Zuordnung (S/A/privat/nicht buchen) kommt aus VORSCHLAG weiter unten, je Händler-Token.
Unbekannte Händler -> Sicherheit=PRÜFEN, buchen='?' -> NICHT im Import-JSON, bis VORSCHLAG
ergänzt ist. Die CSV ist reine Lesekopie zum Prüfen, sie wird nirgends zurückgelesen —
eine Korrektur muss in VORSCHLAG passieren (oder später direkt im Steuer-Tool).

Wichtig:
- Betrag = BRUTTO (Kleinunternehmer §19 -> kein Vorsteuerabzug, Brutto ist die relevante Zahl).
- Der tatsächlich gezahlte Kontobetrag hat Vorrang vor der PDF-Heuristik.
- Kontoabgang != Rechnungssumme != absetzbar  -> drei getrennte Spalten.
- Privatzeilen des Kontoauszugs werden nur durchlaufen und verworfen, nie ausgegeben.
"""
import os, re, sys, csv, glob, datetime, unicodedata, warnings
warnings.filterwarnings("ignore")
import pdfplumber
from ordner import STEUER_FINANZEN, jahresordner

# Automatisch aus dem heutigen Datum, damit hier nichts von Hand gepflegt werden muss.
# Ausnahme: Anfang Januar noch Vorjahres-Belege nachtragen -> kurz von Hand auf das
# Vorjahr zurückstellen, dann wieder normal.
# Viertstelliges Argument schlägt das heutige Jahr: "belege_uebersicht.py 2026" wertet
# auch im Januar 2027 noch 2026 aus (steuer_vorbereiten.py gibt es automatisch mit).
_JAHR_ARG = next((a for a in sys.argv[1:] if re.fullmatch(r'\d{4}', a)), None)
JAHR = int(_JAHR_ARG) if _JAHR_ARG else datetime.date.today().year
# Markus schreibt nur das laufende Jahr mit Unterstrich — ältere Ordner heißen "2025".
ORDNER = next((p for p in (f"/Users/_Markus/_Büro/_Rechnungen/_Käufe/_{JAHR}",
                           f"/Users/_Markus/_Büro/_Rechnungen/_Käufe/{JAHR}")
               if os.path.isdir(p)), f"/Users/_Markus/_Büro/_Rechnungen/_Käufe/_{JAHR}")
# Fester Ablageort für Kontoauszüge — Markus' eigenes Archiv, existiert dort seit 2018.
KONTO_ORDNER = jahresordner(STEUER_FINANZEN, JAHR)
# Kontoauszug: über alle bekannten Orte hinweg die neueste Datei gewinnt (Mtime).
def _finde_konto():
    IMP = os.path.join(KONTO_ORDNER, "_Import")
    kand = (glob.glob(IMP + "/*.csv") + glob.glob(IMP + "/*.CSV")
            + glob.glob(ORDNER + "/*umsatz*.CSV") + glob.glob(ORDNER + "/*umsatz*.csv")
            # rekursiv, weil die Unterordner-Benennung ("Kontoauszüge 2026" o.ä.) variieren kann
            + glob.glob(KONTO_ORDNER + "/**/*umsatz*.CSV", recursive=True)
            + glob.glob(KONTO_ORDNER + "/**/*umsatz*.csv", recursive=True))
    kand = [k for k in kand if "Pruefliste" not in k]
    if not kand:
        raise SystemExit("Kein Kontoauszug gefunden — CSV nach "+KONTO_ORDNER+" legen.")
    return max(kand, key=os.path.getmtime)
KONTO  = _finde_konto()

# ---- Sonderfälle: Gutscheine, Anteile, Nur-eine-Karte, Fixbeträge -----------
# Alles hier sind echte Beträge, die die Buchung direkt beeinflussen — Datei liegt
# bewusst in _Steuer_Finanzen (privat), NICHT im öffentlichen steuer-tool-Repo.
# Format je Zeile: TYP | Feld | Feld | ... (siehe Kopf der Datei selbst).
SONDERFAELLE_DATEI = "/Users/_Markus/_Büro/_Steuer_Finanzen/_Regeln/sonderfaelle.txt"


# Teilbetrag für GENAU EINEN Beleg (Datum + Händler): nur einzelne Artikel der Rechnung
# sind betrieblich. ANTEIL/NUR_EINE_KARTE gelten dagegen für jeden Beleg des Händlers.
TEILBETRAG = {}


def _lies_sonderfaelle():
    gutscheine, anteil, nur_eine_karte, fixbetrag = [], {}, {}, {}
    if not os.path.exists(SONDERFAELLE_DATEI):
        return gutscheine, anteil, nur_eine_karte, fixbetrag
    for zeile in open(SONDERFAELLE_DATEI, encoding='utf-8'):
        zeile = zeile.split('#')[0].strip()
        if not zeile:
            continue
        teile = [t.strip() for t in zeile.split('|')]
        typ = teile[0].upper()
        if typ == 'GUTSCHEIN':
            if len(teile) < 6:
                print(f"  ! sonderfaelle.txt: GUTSCHEIN-Zeile übersprungen (braucht 5 Felder): {zeile}")
                continue
            try:
                d = datetime.date(*map(int, teile[1].split('-')))
            except Exception:
                print(f"  ! sonderfaelle.txt: Datum unlesbar: {teile[1]}")
                continue
            rech, gut = eur(teile[3]), eur(teile[4])
            if rech is None or gut is None or gut <= 0 or gut > rech:
                print(f"  ! sonderfaelle.txt: Beträge unplausibel: {zeile}")
                continue
            gutscheine.append(dict(datum=d, tok=token(teile[2]), rechnung=rech, gutschein=gut,
                                    notiz=(teile[5] if len(teile) > 5 else ''), benutzt=False))
        elif typ == 'TEILBETRAG':
            try:
                d = datetime.date(*map(int, teile[1].split('-')))
                TEILBETRAG[(d, token(teile[2]))] = (float(teile[3].replace('.', '').replace(',', '.')),
                                                   teile[4] if len(teile) > 4 else '')
            except Exception:
                print(f"  ! sonderfaelle.txt: TEILBETRAG-Zeile unlesbar (Datum | Händler | Betrag | Notiz): {zeile}")
        elif typ == 'ANTEIL':
            if len(teile) < 3:
                print(f"  ! sonderfaelle.txt: ANTEIL-Zeile übersprungen (braucht 2 Felder): {zeile}")
                continue
            try:
                anteil[token(teile[1])] = int(teile[2])
            except Exception:
                print(f"  ! sonderfaelle.txt: ANTEIL-Prozentsatz unlesbar: {zeile}")
        elif typ in ('NUR_EINE_KARTE', 'FIXBETRAG'):
            if len(teile) < 3:
                print(f"  ! sonderfaelle.txt: {typ}-Zeile übersprungen (braucht 2 Felder): {zeile}")
                continue
            betrag = eur(teile[2])
            if betrag is None:
                print(f"  ! sonderfaelle.txt: {typ}-Betrag unlesbar: {zeile}")
                continue
            (nur_eine_karte if typ == 'NUR_EINE_KARTE' else fixbetrag)[token(teile[1])] = betrag
        else:
            print(f"  ! sonderfaelle.txt: unbekannter Zeilentyp '{teile[0]}': {zeile}")
    return gutscheine, anteil, nur_eine_karte, fixbetrag

# Stichtag: Fallback für einen direkten Lauf dieses Skripts (Form datetime.date(J,M,T)
# bewusst beibehalten — steuer_vorbereiten.py ersetzt genau dieses Muster bei jedem
# Start neu, auf heute oder das übergebene Datum). Läuft dieses Skript mal direkt und
# der Wert unten ist alt: einfach auf ein aktuelles Datum setzen, oder über
# steuer_vorbereiten.py starten, das erledigt es automatisch.
BIS    = datetime.date(2026, 12, 31)
_LABEL = "H1" if BIS.month <= 6 else "H2"
AUSGABE = os.path.join(ORDNER, f"Beleg-Pruefliste-{JAHR}-{_LABEL}.csv")


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]', '', s.lower())


# Hübscherer Dateiname als der reine Firmenname (z. B. "Musikequipment" statt "Thomann").
# Quelle der Wahrheit ist rechnungen_umbenennen.py — hier nur die Rückrichtung: taucht der
# Anzeigename als erstes Dateinamens-Wort auf, wird er auf den bekannten Token zurückgeführt,
# damit VORSCHLAG/ALIAS/etc. ganz normal weiter über den FIRMEN-Token laufen.
ANZEIGENAME_TOKEN = {'musikequipment': 'thomann'}


def token(name):
    """Händler aus zuordnung.txt/sonderfaelle.txt: beide Schreibweisen gelten, „Musikequipment“
    (steht im Dateinamen) wie „Thomann“."""
    return ANZEIGENAME_TOKEN.get(norm(name), norm(name))


def eur(s):
    s = (s or '').strip().replace('.', '').replace(',', '.')
    try:
        return float(s)
    except Exception:
        return None


def de(v):
    return ("%.2f" % v).replace('.', ',') if v is not None else ''


# ---- Aussteller -> Suchbegriffe im Kontoauszug -------------------------------
ALIAS = {
    'apple': ['apple', 'itunes'], 'icloud': ['apple', 'itunes'],
    'blitzerpro': ['apple', 'itunes'], 'blitzerpro2': ['apple', 'itunes'],
    'screenzen': ['apple', 'itunes'],
    'telekom': ['telekom'], 'ionos': ['ionos', '1u1', '1und1'],
    # Derselbe Anbieter: hieß früher 360 Wallstreet, jetzt Finanzleben. Im Kontoauszug
    # stehen je nach Monat beide Namen, deshalb beide Suchbegriffe.
    'finanzleben': ['wallstreet', 'finanzleben'],
    '360wallstreet': ['wallstreet'], '360': ['wallstreet'],
    'districtv': ['district'], 'distictv': ['district'],
    'dhl': ['dhl', 'post'], 'versandmarke': ['dhl', 'post'],
    'horbuch': ['apple', 'itunes'], 'appleguthaben': ['apple', 'itunes'],
    'dreamland': ['musicalcompany', 'dreamland'],
    'shopapotheke': ['apotheke'], 'stimmpflege': ['apotheke'], 'musicnotes': ['musicnotes'],
    'immocation': ['immocation', 'digistore', 'elopage'],
    'menshealth': ['motorpresse', 'menshealth', 'presseve'],
    'einhorn': ['einhorn'], 'haargel': ['amazon'],
    'claude': ['anthropic', 'claude'], 'noten': ['stretta', 'noten', 'musicnotes', 'virtualsheet'],
    'visitenkarten': ['flyeralarm', 'wirmachendruck', 'onlineprinters', 'druck'],
    'landesjugendpopchor': ['popchor', 'landesjugend'],
    'liftkarte': [], 'parkticket': [], 'mittagessen': [], 'bescheinigung': [],
}

# Zahlung aus Apple-Store-Guthaben: taucht im Bankauszug NICHT auf.
# Abflussdatum = Kaufdatum des Belegs, Zahlungsart 'G'.
GUTHABEN = {'apple', 'icloud', 'blitzerpro', 'blitzerpro2', 'screenzen', 'horbuch'}

# ---- Vorschlag: Zuordnung / Kategorie / buchen -------------------------------
# ('S'|'A'|'privat', Kategorie, buchen, Notiz, Sicherheit)
# Notizen bewusst ohne echte Beträge/Daten — reine Kategorie-Begründung, siehe
# Werkstatt-Wächter 02.09.2026 (private Zahlen gehören nicht in ein öffentliches Repo).
VORSCHLAG = {
    'ionos':        ('S', 'Services & Abos', 'ja', 'Webhosting/Domain twointunemusic.de', 'sicher'),
    'telekom':      ('S', 'Services & Abos', 'ja', 'Handy 80 % S — wie 2025. Über dem Werbungskosten-Pauschbetrag ist A/S steuerlich neutral (mit Steuerberater geklärt)', 'sicher'),
    'icloud':       ('S', 'Services & Abos', 'ja', '100 % S', 'sicher'),
    'apple':        ('S', 'Services & Abos', 'ja', '100 % S', 'sicher'),
    'claude':       ('A', 'Fortbildung', 'ja', '', 'sicher'),
    'claudeai':     ('A', 'Fortbildung', 'ja', 'Jahresabo per Kreditkarte — steht NICHT im Kontoauszug, Abfluss = Rechnungsdatum (siehe KREDITKARTE)', 'sicher'),
    'thomann':      ('S', 'Musikzubehör', 'ja', 'Musikhaus — bei über 800 € netto: AfA statt Sofortabzug', 'sicher'),
    'musicstore':   ('S', 'Musikzubehör', 'ja', 'Musikhaus — bei über 800 € netto: AfA statt Sofortabzug', 'sicher'),
    'musicnotes':   ('S', 'Musikzubehör', 'ja', 'Noten', 'sicher'),
    'noten':        ('S', 'Musikzubehör', 'ja', 'Noten', 'sicher'),
    'visitenkarten': ('S', 'Bürobedarf', 'ja', 'Werbemittel Duo', 'sicher'),
    'dhl':          ('S', 'Bürobedarf', 'ja', 'Porto/Versand', 'sicher'),
    'versandmarke': ('S', 'Bürobedarf', 'ja', 'Porto/Versand', 'sicher'),
    'liftkarte':    ('A', 'Fortbildung', 'ja', 'Skipass Lehrerfortbildung (Bescheinigung liegt bei)', 'sicher'),
    'parkticket':   ('A', 'Fortbildung', 'ja', 'Parken bei Lehrerfortbildung', 'sicher'),
    'bescheinigung': ('A', '', 'NEIN', 'Nachweis fürs Finanzamt — kein Zahlbeleg, nicht buchen', 'sicher'),
    'mittagessen':  ('A', '', 'NEIN', 'Über die Verpflegungspauschale im Fahrtenbuch abgedeckt und dort eingetragen — hier NICHT buchen, sonst doppelt', 'sicher'),
    'landesjugendpopchor': ('S', 'Fortbildung', 'ja', 'S, nur EINE Karte; weitere Dateien dazu sind die Eintrittskarten (siehe NUR_EINE_KARTE)', 'sicher'),
    'districtv':    ('privat', '', 'NEIN', 'Kaffeebestellung = privat', 'sicher'),
    'distictv':     ('privat', '', 'NEIN', 'Kaffeebestellung = privat', 'sicher'),
    'dreamland':    ('S', 'Fortbildung', 'ja', 'S, nur EINE Karte (siehe NUR_EINE_KARTE) — Rechnung umfasst mehrere Karten', 'sicher'),
    '360wallstreet': ('privat', '', 'NEIN', 'Börsendienst: Kosten der Kapitalanlage sind wegen Sparer-Pauschbetrag NICHT abziehbar (§20 Abs.9)', 'sicher'),
    '360':          ('privat', '', 'NEIN', 'Börsendienst: nicht abziehbar (§20 Abs.9)', 'sicher'),
    'immocation':   ('privat', '', 'NEIN', 'Immobilienkurs: nicht absetzbar (geklärt 29.12.2026)', 'sicher'),
    'menshealth':   ('privat', '', 'NEIN', 'Allgemeine Zeitschrift', 'sicher'),
    'shopapotheke': ('privat', '', 'NEIN', '', 'sicher'),
    'haargel':      ('privat', '', 'NEIN', '', 'sicher'),
    'einhorn':      ('privat', '', 'NEIN', '', 'sicher'),
    'blitzerpro':   ('privat', '', 'NEIN', 'App privat', 'sicher'),
    'blitzerpro2':  ('privat', '', 'NEIN', 'App privat', 'sicher'),
    'screenzen':    ('privat', '', 'NEIN', 'App privat', 'sicher'),
}

# Neue Händler selbst eintragen, ohne dieses Skript anzufassen — einfache Fälle
# (S/A/privat + Kategorie). Für Sonderfälle mit echten Beträgen siehe sonderfaelle.txt.
# Ergänzt/überschreibt VORSCHLAG, Python-Syntax bleibt außen vor.
ZUORDNUNG_DATEI = "/Users/_Markus/_Büro/_Steuer_Finanzen/_Regeln/zuordnung.txt"


def _lies_zuordnung_datei():
    if not os.path.exists(ZUORDNUNG_DATEI):
        return {}
    out = {}
    for zeile in open(ZUORDNUNG_DATEI, encoding='utf-8'):
        zeile = zeile.split('#')[0].strip()
        if not zeile:
            continue
        teile = [t.strip() for t in zeile.split('|')]
        if len(teile) < 3:
            print(f"  ! zuordnung.txt: Zeile übersprungen (braucht mind. 3 Felder): {zeile}")
            continue
        tok = token(teile[0])
        ziel_roh = teile[1].strip().lower()
        if ziel_roh not in ('s', 'a', 'privat'):
            print(f"  ! zuordnung.txt: Ziel unklar (S/A/privat erwartet): {zeile}")
            continue
        ziel = {'s': 'S', 'a': 'A', 'privat': 'privat'}[ziel_roh]
        kat = teile[2] if len(teile) > 2 else ''
        notiz = teile[3] if len(teile) > 3 else ''
        buchen = 'NEIN' if ziel == 'privat' else 'ja'
        out[tok] = (ziel, kat, buchen, notiz, 'sicher')
    return out


_neu = _lies_zuordnung_datei()
if _neu:
    print(f"  {len(_neu)} Händler aus zuordnung.txt übernommen: {', '.join(sorted(_neu))}")
VORSCHLAG.update(_neu)

# --- Sonderfälle -------------------------------------------------------------
# ANTEIL/NUR_EINE_KARTE/FIXBETRAG kommen jetzt aus sonderfaelle.txt (siehe oben,
# _lies_sonderfaelle) — bewusst NICHT hier hartcodiert, gleiches Prinzip wie
# zuordnung.txt: echte Beträge gehören nicht in den öffentlichen Code.
# Ein Beleg -> ZWEI Buchungen (nur nötig, wenn ein Beleg auf A UND S aufgeteilt wird;
# beim Handy bewusst NICHT mehr: über dem Werbungskosten-Pauschbetrag ist A/S neutral,
# deshalb geht alles nach S — die Mechanik bleibt für künftige Fälle erhalten).
SPLIT = {}
# Per Kreditkarte gezahlt -> nicht im Sparkassen-Auszug; Abfluss = Rechnungsdatum.
KREDITKARTE = {'claudeai'}

SUM_KEYS = ['rechnungsbetrag', 'gesamt', 'total', 'zu zahlen', 'endbetrag', 'bruttobetrag']
# 'summe' bewusst NICHT als Stichwort: es trifft "Zwischensumme" = NETTO
# (Apple: Zwischensumme 8,40 statt brutto 9,99). Diese Wörter schließen eine Zeile aus:
NICHT_SUM = ['zwischensumme', 'netto', 'ohne ust', 'zzgl', 'mehrwertsteuer', 'mwst', 'ust.']


GELD = r'(\d{1,3}(?:\.\d{3})*,\d{2})'          # deutsch: 1.234,56
GELD_EN = r'(\d{1,3}(?:,\d{3})*\.\d{2})'       # englisch: 1,234.56 (Claude/Apple/US-Shops)


def geld(s, englisch=False):
    """Betrag aus String; englisches Format hat Punkt als Dezimaltrenner."""
    s = (s or '').strip()
    if englisch:
        s = s.replace(',', '')
        try:
            return float(s)
        except Exception:
            return None
    return eur(s)


# Eindeutige Bruttoformulierungen, wörtlich auf der Rechnung — deutsch und englisch.
EXAKT_DE = [r'zu\s*zahlender\s*betrag\D{0,12}' + GELD,
            r'rechnungsbetrag(?:\s*von)?\D{0,12}' + GELD,
            r'gesamtbetrag\D{0,12}' + GELD,
            r'(?:rechnungs|end)summe\D{0,12}' + GELD]
EXAKT_EN = [r'amount\s*paid\D{0,12}' + GELD_EN,
            r'order\s*total\D{0,12}' + GELD_EN,
            r'(?<!excluding tax )\btotal\D{0,12}' + GELD_EN]


def ist_fremdwaehrung(txt):
    """USD/GBP-Rechnung: der Euro-Betrag kann nur aus dem Kontoabgang kommen.
    'EUR' im Text schließt es aus — sonst schlägt ein $ aus dem OCR-Rauschen
    eines Foto-Bons fälschlich an (Liftkarte weist 'EUR 204,00' aus)."""
    low = txt.lower()
    if '€' in txt or 'eur' in low:
        return False
    return bool(re.search(r'\$\s*\d|\busd\b|\bgbp\b', low))


def betrag_aus_pdf(txt):
    """BRUTTO (Kleinunternehmer: kein Vorsteuerabzug -> Brutto zählt)."""
    flat = re.sub(r'[ \t]+', ' ', txt.lower())
    for pat in EXAKT_DE:
        m = re.search(pat, flat)
        if m and geld(m.group(1)):
            return geld(m.group(1))
    for pat in EXAKT_EN:
        m = re.search(pat, flat)
        if m and geld(m.group(1), True):
            return geld(m.group(1), True)

    def alle(s):
        de_ = [geld(x) for x in re.findall(r'(?<![\d.])' + GELD + r'(?!\d)', s)]
        en_ = [geld(x, True) for x in re.findall(r'(?<![\d,])' + GELD_EN + r'(?!\d)', s)]
        return [v for v in de_ + en_ if v]
    kand = []
    for line in txt.splitlines():
        low = line.lower()
        if any(k in low for k in SUM_KEYS) and not any(k in low for k in NICHT_SUM):
            kand += alle(line)
    if kand:
        return max(kand)
    rest = alle(txt)
    return max(rest) if rest else None


GUTSCHEIN_WORT = r'gutschein|gutscheincode|wertgutschein|geschenkgutschein|voucher|gift\s?card'


def gutschein_im_pdf(txt):
    """Summe erkennbarer Gutschein-Abzüge. Nur ein HINWEIS: gebucht wird
    ausschliesslich, was in sonderfaelle.txt steht — geraten wird hier nichts.
    Verlangt ein Minuszeichen ODER eine Zeile, die nur aus „Gutschein 40,00 EUR“ besteht (so
    listet Thomann ihn als Zahlungsart) — sonst schlagen Werbezeilen an."""
    summe = 0.0
    for line in (txt or '').splitlines():
        low = line.lower()
        if not re.search(GUTSCHEIN_WORT, low):
            continue
        werte = [geld(x) for x in re.findall(r'-\s*' + GELD, line)]
        if not werte and re.fullmatch(r'\s*(?:' + GUTSCHEIN_WORT + r')\s*:?\s*' + GELD + r'\s*(?:eur|€)?\s*', line, re.I):
            werte = [geld(x) for x in re.findall(GELD, line)]
        werte = [v for v in werte if v]
        if werte:
            summe += max(werte)
    return round(summe, 2) or None


def typ_aus_text(txt, datei=''):
    low = txt.lower(); t = []
    # Gutschrift NUR am Dateinamen erkennen (Markus benennt sie selbst so).
    # Im Text steht das Wort auch harmlos, z. B. bei Telekom in der Werbezeile
    # „Rechnungsarchiv inklusive Gutschriften…" -> sonst falsch als Gutschrift markiert.
    if 'gutschrift' in datei.lower() or 'storno' in datei.lower():
        t.append('Gutschrift')
    if 'bescheinigung' in low:
        t.append('Bescheinigung')
    if any(k in low for k in ['ticket', 'einlass', 'platz:']):
        t.append('Ticket')
    if 'rechnung' in low:
        t.append('Rechnung')
    if any(k in low for k in ['beleg', 'quittung', 'kassenbon']):
        t.append('Bon')
    return '/'.join(t) or '—'


# ---- Belege einlesen ---------------------------------------------------------
GUTSCHEINE, ANTEIL, NUR_EINE_KARTE, FIXBETRAG = _lies_sonderfaelle()
belege = []
for f in sorted(glob.glob(ORDNER + "/*.pdf")):
    b = os.path.basename(f)
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', b)
    if not m:
        continue                                   # ohne Datum -> separat klären
    d = datetime.date(int(m[1]), int(m[2]), int(m[3]))
    if d > BIS or d.year < JAHR:
        continue
    rest = re.sub(r'^\d{4}-\d{2}-\d{2}\s*', '', b)[:-4].strip()
    _roh_tok = norm(rest.split()[0]) if rest.split() else norm(rest)
    tok = ANZEIGENAME_TOKEN.get(_roh_tok, _roh_tok)
    try:
        with pdfplumber.open(f) as pdf:
            txt = "".join((p.extract_text() or "") + "\n" for p in pdf.pages[:2])
    except Exception:
        txt = ""
    scan = len(re.sub(r'\s', '', txt)) < 400 and 'bescheinigung' not in txt.lower()
    bel = dict(datei=b, datum=d, aussteller=rest, tok=tok,
               typ=typ_aus_text(txt, b) + (' (Foto)' if scan else ''),
               fremd=ist_fremdwaehrung(txt),
               betrag=FIXBETRAG.get(tok) or betrag_aus_pdf(txt))
    # Eingelöster Gutschein: Rechnung und Kontoabgang gehen auseinander.
    # absetzbar = volle Rechnung, gesucht wird im Auszug der Restbetrag.
    treffer = [g for g in GUTSCHEINE if not g['benutzt'] and g['tok'] == tok
               and abs((g['datum'] - d).days) <= 21]
    if treffer:
        g = min(treffer, key=lambda x: abs((x['datum'] - d).days))
        g['benutzt'] = True
        bel['betrag'] = g['rechnung']
        bel['gutschein'] = g['gutschein']
        bel['gutschein_notiz'] = g['notiz']
    elif gutschein_im_pdf(txt):
        # In der Rechnung steht ein Gutschein, aber nicht in sonderfaelle.txt ->
        # nicht raten, sondern melden.
        bel['gutschein_fehlt'] = gutschein_im_pdf(txt)
    bel['zahl'] = round((bel['betrag'] or 0) - bel.get('gutschein', 0), 2) or bel['betrag']
    bel['text'] = re.sub(r'\s+', '', txt)
    belege.append(bel)

# Dieselbe Rechnung zweimal abgelegt (Wortlaut identisch): nur eine zählt. Sonst wird doppelt
# gebucht, und die zweite nimmt dem nächsten Monat auch noch den Kontoabgang weg. Fotos haben
# kaum Text und bleiben außen vor.
_erste, doppelte = {}, []
for bel in sorted(belege, key=lambda b: (len(b['datei']), b['datei'])):
    if len(bel['text']) >= 200 and bel['text'] in _erste:
        bel['doppelt_von'] = _erste[bel['text']]
        doppelte.append(bel)
        print(f"  ! Doppelt: {bel['datei']} ist dieselbe Rechnung wie {bel['doppelt_von']} — wird nicht gebucht")
    else:
        _erste[bel['text']] = bel['datei']
belege = [b for b in belege if 'doppelt_von' not in b]

ungenutzt = [g for g in GUTSCHEINE if not g['benutzt']]
for g in ungenutzt:
    print(f"  ! sonderfaelle.txt: kein Beleg zu '{g['tok']}' am {g['datum']:%d.%m.%Y} gefunden")

# ---- Kontoabgänge einlesen (Privates läuft nur durch) -----------------------
abgaenge = []
eingaenge = []          # Zahlungseingänge (für Gutschriften/Erstattungen)
with open(KONTO, encoding='iso-8859-1') as fh:
    for row in csv.DictReader(fh, delimiter=';'):
        v = eur(row.get('Betrag'))
        if v is None or v == 0:
            continue                 # Eingänge NICHT hier wegwerfen — s. `if v > 0` unten
        t = row['Buchungstag'].strip()
        dd = None
        for fmt in ('%d.%m.%y', '%d.%m.%Y'):
            try:
                dd = datetime.datetime.strptime(t, fmt).date(); break
            except Exception:
                pass
        if not dd:
            continue
        if v > 0:
            # EINGÄNGE separat halten: Gutschriften/Erstattungen brauchen ihr Zuflussdatum
            eingaenge.append(dict(datum=dd, betrag=round(v, 2),
                                  wer=row.get('Beguenstigter/Zahlungspflichtiger', '').strip(),
                                  hay=norm(row.get('Beguenstigter/Zahlungspflichtiger', '') + ' ' +
                                           row.get('Verwendungszweck', ''))))
            continue
        abgaenge.append(dict(datum=dd, betrag=round(-v, 2),
                             text=row.get('Buchungstext', '').strip(),
                             wer=row.get('Beguenstigter/Zahlungspflichtiger', '').strip(),
                             hay=norm(row.get('Beguenstigter/Zahlungspflichtiger', '') + ' ' +
                                      row.get('Verwendungszweck', '')),
                             used=False))

# ---- Zuordnen in vier Pässen, vom sichersten zum unsichersten.
#      Reihenfolge ist entscheidend: der lockere Händler-Match darf NICHT vorher
#      eine Sammelabbuchung (z. B. 6,00 = 2x3,00 Ionos) für einen Einzelbeleg verbrauchen.
from itertools import combinations

for bel in belege:
    bel['ab'] = None
    bel['match'] = ''
    # Nicht gegen den Bankauszug matchen:
    #  - Gutschriften erscheinen nie als Abbuchung (sonst verbrauchen sie fremde Abgänge)
    #  - Guthaben-Zahlungen (Apple) laufen gar nicht über das Konto
    bel['skip_match'] = ('Gutschrift' in bel['typ']) or (bel['tok'] in GUTHABEN) or (bel['tok'] in KREDITKARTE)


def kandidaten(bel, kws, betrag, von, bis, nur_haendler):
    out = []
    for a in abgaenge:
        if a['used']:
            continue
        if nur_haendler and not any(k in a['hay'] for k in kws):
            continue
        tage = (a['datum'] - bel['datum']).days
        if not (von <= tage <= bis):
            continue
        if betrag is not None and abs(a['betrag'] - betrag) >= 0.005:
            continue
        out.append(a)
    return out


# Pass 1 — Händler UND exakter Betrag  (höchste Sicherheit)
# Fremdwährungsbelege ausgenommen: ihr Betrag ist kein Euro, ein Betragsvergleich
# würde Dollar mit Euro vergleichen (z. B. Musicnotes-Rechnung in USD vs. Euro-Abgang).
for bel in sorted(belege, key=lambda x: x['datum']):
    kws = ALIAS.get(bel['tok'], [bel['tok']])
    if bel['skip_match'] or bel.get('fremd') or not kws or not bel['zahl']:
        continue
    k = kandidaten(bel, kws, bel['zahl'], -3, 45, True)
    if k:
        t = min(k, key=lambda a: abs((a['datum'] - bel['datum']).days))   # nicht k[0]!
        t['used'] = True; bel['ab'] = t; bel['match'] = 'Händler+Betrag'

# Pass 2 — Sammelabbuchung: mehrere Belege desselben Ausstellers = ein Abgang
gruppen = {}
for b in belege:
    if not b['ab'] and b['zahl'] and not b['skip_match']:
        gruppen.setdefault(b['tok'], []).append(b)
for tok, grp in gruppen.items():
    if len(grp) < 2:
        continue
    for n in (2, 3):
        # Nur Belege aus demselben Zeitraum können zusammen abgebucht worden sein
        # (sonst paart es z. B. Februar mit März). Enge Kombis zuerst versuchen.
        kombis = [c for c in combinations(sorted(grp, key=lambda x: x['datum']), n)
                  if (max(x['datum'] for x in c) - min(x['datum'] for x in c)).days <= 10]
        kombis.sort(key=lambda c: (max(x['datum'] for x in c) - min(x['datum'] for x in c)).days)
        for combo in kombis:
            if any(c['ab'] for c in combo):
                continue
            s = round(sum(c['zahl'] for c in combo), 2)
            erster = min(combo, key=lambda c: c['datum'])
            k = kandidaten(erster, None, s, -3, 45, False)
            if k:
                # mehrere gleich hohe Abbuchungen möglich -> die zeitlich nächste nehmen
                treffer = min(k, key=lambda a: abs((a['datum'] - erster['datum']).days))
                treffer['used'] = True
                for c in combo:
                    c['ab'] = treffer
                    c['match'] = f'Sammel {n}er' + ('' if len(k) == 1 else ' (Datum gewählt)')
                # KEIN break: weitere Paare desselben Ausstellers (andere Monate) folgen noch

# Pass 3 — nur exakter Betrag (rettet PayPal, wo der Händler nicht im Zweck steht)
for bel in sorted(belege, key=lambda x: x['datum']):
    if bel['ab'] or bel['skip_match'] or bel.get('fremd') or not bel['zahl']:
        continue
    k = kandidaten(bel, None, bel['zahl'], -3, 21, False)
    if len(k) == 1:                              # nur bei Eindeutigkeit
        k[0]['used'] = True; bel['ab'] = k[0]; bel['match'] = 'nur Betrag'
    elif len(k) > 1:
        t = min(k, key=lambda a: abs((a['datum'] - bel['datum']).days))
        t['used'] = True; bel['ab'] = t; bel['match'] = 'nur Betrag (Datum gewählt)'

# Pass 4 — Händler ohne Betragsgleichheit (unsicher, muss geprüft werden)
for bel in sorted(belege, key=lambda x: x['datum']):
    if bel['ab'] or bel['skip_match']:
        continue
    kws = ALIAS.get(bel['tok'], [bel['tok']])
    if not kws:
        continue
    k = kandidaten(bel, kws, None, -3, 45, True)
    if k:
        # den zeitlich NÄCHSTEN Abgang nehmen, nicht den ersten in CSV-Reihenfolge
        # (sonst zieht die Februar-Rechnung die März-Abbuchung an sich)
        treffer = min(k, key=lambda a: abs((a['datum'] - bel['datum']).days))
        treffer['used'] = True
        bel['ab'] = treffer
        bel['match'] = 'Händler+Datum' if bel.get('fremd') else 'Händler, Betrag WEICHT AB'

# ---- CSV schreiben ----------------------------------------------------------
nr = 0
rows = []
posten_json = []
for bel in doppelte:                       # erst nach dem Kontoabgleich wieder dazu
    bel['ab'], bel['match'] = None, ''
belege += doppelte
for bel in sorted(belege, key=lambda x: (x['datum'], x['datei'])):
    z, kat, buchen, notiz, sicher = VORSCHLAG.get(bel['tok'], ('', '', '?', 'nicht zugeordnet — bitte einordnen', 'PRÜFEN'))
    if 'Gutschrift' in bel['typ']:
        buchen, sicher = 'EINNAHME', 'sicher'
        notiz = 'GUTSCHRIFT wurde ausgezahlt (Konto-EINGANG) — als BETRIEBSEINNAHME gebucht, nicht als Ausgabe'
    # Eintrittskarte OHNE Rechnung ist kein Zahlbeleg (z. B. Popchor-Tickets 18.04.
    # gehören zur Rechnung vom 05.02.) -> gebucht wird immer nur die Rechnung.
    if 'Ticket' in bel['typ'] and 'Rechnung' not in bel['typ'] and 'Bon' not in bel['typ']:
        buchen, sicher = 'NEIN', 'sicher'
        notiz = 'Eintrittskarte, kein Zahlbeleg — gebucht wird die zugehörige Rechnung'
    if bel.get('doppelt_von'):
        buchen, sicher = 'NEIN', 'sicher'
        notiz = f"DOPPELT — dieselbe Rechnung wie {bel['doppelt_von']}, kann gelöscht werden"
    # Fremdwährungsrechnung ohne Kontoabgang: der Betrag auf dem Beleg ist NICHT in Euro.
    if bel.get('fremd') and not bel['ab']:
        sicher = 'PRÜFEN'
        notiz = (notiz + ' · ' if notiz else '') + 'ACHTUNG Fremdwährung (USD): Betrag ist kein Euro-Wert — Euro-Betrag vom Kontoauszug/Kreditkarte nachtragen'
    ab = bel['ab']
    art = ''
    guthaben = bel['tok'] in GUTHABEN or bel['tok'] in KREDITKARTE
    if ab:
        art = 'B'
    elif bel['tok'] in KREDITKARTE:
        art = 'KK'
    elif guthaben:
        art = 'G'
    elif bel['tok'] in ('liftkarte', 'parkticket', 'mittagessen'):
        art = 'K'
    betrag_gezahlt = ab['betrag'] if ab else None
    matchart = bel.get('match', '')
    # Apple-Guthaben: Kaufdatum = Abflussdatum, Betrag = Belegbetrag (kein Bankabgang vorhanden)
    abfluss_datum = ab['datum'].strftime('%d.%m.%Y') if ab else (bel['datum'].strftime('%d.%m.%Y') if guthaben else '')
    if guthaben:
        betrag_gezahlt = bel['betrag']
        matchart = 'Guthaben (Kaufdatum)'
    sammel = matchart.startswith('Sammel')
    if sammel:
        notiz = (notiz + ' · ' if notiz else '') + f"Sammelabbuchung {de(betrag_gezahlt)} € umfasst mehrere Belege — hier nur dieser"
    # Bemessungsgrundlage: bei 1:1-Match der wirklich gezahlte Betrag,
    # bei Sammelabbuchung bzw. ohne Match der Belegbetrag
    basis = bel['betrag'] if (sammel or betrag_gezahlt is None) else betrag_gezahlt
    # Gutschein: der Abgang zeigt nur den Restbetrag — absetzbar ist die volle Rechnung.
    if bel.get('gutschein'):
        basis = bel['betrag']
        notiz = (notiz + ' · ' if notiz else '') + (
            f"davon {de(bel['gutschein'])} € Gutschein (Kontoabgang nur {de(bel['zahl'])} €)"
            + (f" — {bel['gutschein_notiz']}" if bel.get('gutschein_notiz') else ""))
    teil = TEILBETRAG.get((bel['datum'], bel['tok']))
    # Privates wird nicht gebucht, und ein Teilbetrag ist schon von Hand gerechnet:
    # in beiden Fällen ist die Gutschein-Warnung gegenstandslos.
    if bel.get('gutschein_fehlt') and buchen == 'ja' and not teil:
        sicher = 'PRÜFEN'
        notiz = (notiz + ' · ' if notiz else '') + (
            f"Rechnung nennt einen Gutschein (ca. {de(bel['gutschein_fehlt'])} €), "
            f"er steht aber nicht in sonderfaelle.txt — Zeile ergänzen, sonst wird zu wenig abgesetzt")
    if teil and buchen == 'ja':
        basis = teil[0]
        notiz = (notiz + ' · ' if notiz else '') + f"nur {de(basis)} € von {de(bel['betrag'])} €" + (f": {teil[1]}" if teil[1] else '')
    # Nur eine von mehreren Karten absetzbar
    if bel['tok'] in NUR_EINE_KARTE and buchen == 'ja':
        basis = NUR_EINE_KARTE[bel['tok']]
        notiz = (notiz + ' · ' if notiz else '') + f"nur 1 Karte à {de(basis)} € von {de(bel['betrag'])} €"

    # Gutschrift: als Betriebseinnahme mit dem ZUFLUSS-Datum (Kontoeingang gleicher Höhe)
    if buchen == 'EINNAHME':
        treffer = [x for x in eingaenge if abs(x['betrag'] - (bel['betrag'] or -1)) < 0.005
                   and -3 <= (x['datum'] - bel['datum']).days <= 60]
        if treffer:
            zu = min(treffer, key=lambda x: abs((x['datum'] - bel['datum']).days))
            abfluss_datum = zu['datum'].strftime('%d.%m.%Y')
            bel['zufluss'] = zu['datum']
            betrag_gezahlt = zu['betrag']
            art = 'B'
            matchart = 'Eingang (Erstattung)'

    # Buchungen bilden: normal eine, bei SPLIT mehrere aus demselben Beleg
    if buchen == 'EINNAHME' and bel['betrag']:
        buchungen = [('S', 100, bel['betrag'])]
    elif buchen == 'ja' and bel['tok'] in SPLIT:
        buchungen = [(ziel, pct, round(basis * pct / 100, 2)) for ziel, pct in SPLIT[bel['tok']]]
    elif buchen == 'ja' and z in ('S', 'A'):
        pct = ANTEIL.get(bel['tok'], 100)
        buchungen = [(z, pct, round(basis * pct / 100, 2))]
    else:
        buchungen = [(z, '', None)]                       # nicht buchen / offen

    nummer = ''
    if buchen == 'EINNAHME' or (buchen == 'ja' and (bel['tok'] in SPLIT or z in ('S', 'A'))):
        nr += 1
        nummer = f"26-{nr:03d}"                            # eine Nr pro BELEG, auch bei zwei Buchungen

    for ziel, pct, betr in buchungen:
        rows.append([
            nummer, bel['datei'], bel['datum'].strftime('%d.%m.%Y'), bel['aussteller'], bel['typ'],
            de(bel['betrag']),
            abfluss_datum,
            de(betrag_gezahlt),
            art,
            de(betr) if betr is not None else '',
            (str(pct) if pct != '' else ''),
            ziel, kat, notiz, sicher,
            matchart, (ab['wer'][:28] if ab else ''),
        ])
        # ---- Zeile fürs Import-JSON (nur was wirklich gebucht wird) ----
        if betr is None or not nummer:
            continue
        # Abfluss-/Zuflussdatum als ISO; ohne Match das Belegdatum als Näherung
        iso = (bel['zufluss'] if bel.get('zufluss') else
               (ab['datum'] if ab else bel['datum'])).strftime('%Y-%m-%d')
        posten_json.append(dict(
            belegnr=nummer,
            datei=bel['datei'],
            datum=iso,
            typ=('ein' if buchen == 'EINNAHME' else 'aus'),
            betrag=betr,
            # Anteil nur mitgeben, wenn wirklich gemischt -> Tool zeigt dann "voll" + %
            **({'voll': bel['betrag'], 'anteil': pct} if (pct != '' and pct != 100 and bel['betrag']) else {}),
            kategorie=kat or 'Sonstiges',
            text=bel['aussteller'],
            ziel=('angestellt' if ziel == 'A' else 'selbst'),
            konto=('K' if art == 'K' else 'B'),   # Tool kennt nur B/K; G und KK laufen letztlich über die Bank
            zahlungsart=art,
            notiz=notiz,
        ))

kopf = ['Nr_vorl', 'Datei', 'Belegdatum', 'Aussteller', 'Typ',
        'Betrag_Beleg', 'Abfluss_Datum', 'Abfluss_Betrag', 'Zahlungsart',
        'absetzbar_EUR', 'Anteil_%', 'Zuordnung_S_A_privat', 'Kategorie', 'Notiz', 'Sicherheit',
        'Match_Art', 'Konto_Empfaenger']
with open(AUSGABE, 'w', encoding='utf-8-sig', newline='') as fh:
    w = csv.writer(fh, delimiter=';')
    w.writerow(kopf)
    w.writerows(rows)

# ---- Kurzbericht -----------------------------------------------------------
I = {name: i for i, name in enumerate(kopf)}          # Spaltennamen statt Positionen
gematcht = sum(1 for b in belege if b['ab'])
summe = sum(eur(r[I['absetzbar_EUR']]) or 0 for r in rows)
print(f"Belege 01.01.{JAHR}–{BIS.strftime('%d.%m.%Y')}: {len(belege)}   Buchungszeilen: {len(rows)}   Kontoabgang zugeordnet: {gematcht}")
print(f"  absetzbar gesamt (Vorschlag): {de(round(summe, 2))} €")
for label, test in [
    ("Buchungen S/A", lambda r: r[I['Zuordnung_S_A_privat']] in ('S', 'A') and r[I['absetzbar_EUR']] != ''),
    ("privat / nicht buchen", lambda r: r[I['Zuordnung_S_A_privat']] == 'privat'),
    ("MUSS GEPRÜFT WERDEN", lambda r: r[I['Sicherheit']] in ('PRÜFEN', 'unsicher')),
]:
    print(f"  {label:24} {sum(1 for r in rows if test(r))}")

# ---- Import-JSON fürs Steuertool -------------------------------------------
import json
IMPORT = AUSGABE.replace('.csv', '-import.json')
with open(IMPORT, 'w', encoding='utf-8') as fh:
    json.dump({'typ': 'belege', 'version': 1, 'zeitraum': f'{JAHR}-01-01..{BIS.isoformat()}',
               'posten': posten_json}, fh, ensure_ascii=False, indent=1)
print(f"\n{len(posten_json)} Buchungen im Import-JSON")
print("CSV:   ", AUSGABE)
print("JSON:  ", IMPORT)
