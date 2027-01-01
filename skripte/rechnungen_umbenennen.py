#!/usr/bin/env python3
"""
Rechnungen im Belegordner automatisch auf "JJJJ-MM-TT Aussteller.pdf" umbenennen.

    python3 rechnungen_umbenennen.py              # Vorschau, laufendes Jahr
    python3 rechnungen_umbenennen.py --los         # tatsächlich umbenennen
    python3 rechnungen_umbenennen.py 2026          # Vorschau für ein anderes Jahr
    python3 rechnungen_umbenennen.py 2026 --los    # ... und umbenennen

Das Jahr als viertstelliges Argument — nötig, wenn im Januar noch Belege des
Vorjahres nachkommen. Ohne Angabe gilt das laufende Jahr.

Läuft VOR belege_uebersicht.py: einfach neue PDFs unbenannt in den Belegordner legen,
dieses Skript räumt auf, danach wie gewohnt weiter.

Zwei Sicherheitsregeln:
  - Bekannter Händler + eindeutiges Datum -> voll umbenannt.
  - Alles andere -> NIE geraten. Ist wenigstens das Datum eindeutig, wird nur das
    vorangestellt (der Rest des Namens bleibt), sonst bleibt die Datei ganz unangetastet.
    Lieber ein Name, den Markus noch von Hand fertigmacht, als ein falscher.
  - Nie überschreiben: bei Namenskollision haengt sich " (2)", " (3)", ... an.
"""
import os, re, sys, glob, unicodedata, warnings, datetime
warnings.filterwarnings("ignore")
import pdfplumber

# Jahr aus dem heutigen Datum, oder als viertstelliges Argument übergeben
# (Januar-Fall: Vorjahres-Belege nachtragen, ohne dieses Skript zu ändern).
KAEUFE = "/Users/_Markus/_Büro/_Rechnungen/_Käufe"


def _jahresordner(jahr):
    """Markus schreibt das laufende Jahr mit Unterstrich (_2026, steht dadurch oben),
    ältere ohne (2025). Angelegte Vorjahres-/Folgeordner können beides sein — darum
    beide Schreibweisen suchen, statt stumm eine zweite, leere Variante anzulegen.
    (Genau das wäre am 01.01.2027 passiert: Ordner "2027" existierte schon, das Skript
    hätte "_2027" erzeugt und "nichts zu tun" gemeldet.)"""
    for name in (f"_{jahr}", f"{jahr}"):
        pfad = os.path.join(KAEUFE, name)
        if os.path.isdir(pfad):
            return pfad
    pfad = os.path.join(KAEUFE, f"_{jahr}")
    os.makedirs(pfad, exist_ok=True)
    return pfad


_JAHR_ARG = next((a for a in sys.argv[1:] if re.fullmatch(r'\d{4}', a)), None)
ORDNER = _jahresordner(int(_JAHR_ARG) if _JAHR_ARG else datetime.date.today().year)
LOS = '--los' in sys.argv

# Bekannte Händler: Token -> Suchbegriffe, die im RECHNUNGSTEXT auftauchen.
# Bewusst getrennt von ALIAS in belege_uebersicht.py (dort wird der KONTOAUSZUG durchsucht,
# ein anderer Text mit anderen Treffern) — hier eine eigene, kleinere, geprüfte Liste.
HAENDLER = {
    'ionos':               ['ionos', '1&1', '1und1'],
    'telekom':             ['telekom'],
    # Nicht bloß 'apple': das steht auch als ARTIKEL auf fremden Rechnungen
    # ("Apple Pencil" bei Conrad) — die wurde dadurch als Apple-Rechnung benannt.
    # Diese drei stehen nur auf Rechnungen, die Apple selbst ausstellt.
    'apple':               ['apple distribution', 'apple account', 'itunes'],
    'thomann':             ['thomann'],
    'musicstore':          ['music store', 'musicstore'],
    'musicnotes':          ['musicnotes'],
    'noten':               ['stretta'],
    'visitenkarten':       ['flyeralarm', 'wirmachendruck', 'onlineprinters'],
    # Portobelege kommen von der Deutschen Post, nicht von DHL — das Wort "DHL" steht
    # dort nirgends. Als Suchwort traf 'dhl' deshalb NUR fremde Rechnungen, die DHL als
    # Versandart nennen (Kosmetik, Kleidung, Elektronik) und wurden als Porto gebucht.
    'dhl':                 ['deutsche post', 'dhl paket', 'dhl.de'],
    'claudeai':            ['anthropic'],
    'dreamland':           ['dreamland', 'musical company'],
    'landesjugendpopchor': ['landesjugendpopchor', 'popchor'],
}
# Hübscherer Name fürs Dateinamens-Feld als der reine Firmen-Token.
# Neuer Eintrag hier -> Gegenstück in belege_uebersicht.py (ANZEIGENAME_TOKEN) ergänzen,
# sonst erkennt das Skript den umbenannten Beleg beim nächsten Lauf nicht wieder.
ANZEIGENAME = {'thomann': 'Musikequipment'}

# Neue Wiederkehrer (Abos, regelmäßige Händler) selbst eintragen, ohne dieses
# Skript anzufassen — Format im Dateikopf. Ergänzt HAENDLER/ANZEIGENAME oben.
HAENDLER_ERKENNUNG_DATEI = "/Users/_Markus/_Büro/_Steuer_Finanzen/_Regeln/haendler_erkennung.txt"


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]', '', s.lower())


def _lies_haendler_erkennung():
    neu_h, neu_a = {}, {}
    if not os.path.exists(HAENDLER_ERKENNUNG_DATEI):
        return neu_h, neu_a
    for zeile in open(HAENDLER_ERKENNUNG_DATEI, encoding='utf-8'):
        zeile = zeile.split('#')[0].strip()
        if not zeile:
            continue
        teile = [t.strip() for t in zeile.split('|')]
        if len(teile) < 2 or not teile[1]:
            print(f"  ! haendler_erkennung.txt: Zeile übersprungen (braucht Token + Suchbegriffe): {zeile}")
            continue
        tok = norm(teile[0])
        neu_h[tok] = [k.strip().lower() for k in teile[1].split(',') if k.strip()]
        if len(teile) > 2 and teile[2]:
            neu_a[tok] = teile[2]
    return neu_h, neu_a


_neu_h, _neu_a = _lies_haendler_erkennung()
if _neu_h:
    print(f"  {len(_neu_h)} Händler aus haendler_erkennung.txt übernommen: {', '.join(sorted(_neu_h))}")
HAENDLER.update(_neu_h)
ANZEIGENAME.update(_neu_a)

# Bei "Datum" NICHT anspringen, wenn eines dieser Wörter direkt davorsteht —
# sonst landet z. B. das Lieferdatum statt des Rechnungsdatums im Dateinamen.
# Schon in der Form, die normwort() erzeugt (Umlaute entfernt, nicht ersetzt:
# "fällig" -> "fallig", NICHT "faellig") — sonst vergleicht _gesperrt() Äpfel mit Birnen.
DATUM_SPERRWORT = {'liefer', 'fallig', 'versand', 'bestell', 'geburts', 'vertrags'}

# Ausgeschriebener Monat, z. B. Apple-Rechnungen: "25. August 2026".
MONATE = {'januar': 1, 'jan': 1, 'februar': 2, 'feb': 2, 'märz': 3, 'maerz': 3, 'mrz': 3,
          'april': 4, 'apr': 4, 'mai': 5, 'juni': 6, 'jun': 6, 'juli': 7, 'jul': 7,
          'august': 8, 'aug': 8, 'september': 9, 'sept': 9, 'sep': 9,
          'oktober': 10, 'okt': 10, 'november': 11, 'nov': 11, 'dezember': 12, 'dez': 12}
_MONAT_RE = '|'.join(sorted(MONATE, key=len, reverse=True))   # lang vor kurz, sonst frisst "mai" den Anfang von "märz" o.ä. nie — Sicherheit halber sortiert
NUM = r'(\d{1,2})\.(\d{1,2})\.(\d{2,4})'                      # 25.08.2026
# Punkt hinter dem Tag optional: Amazon schreibt "21 Dez 2026" ohne, Apple "25. August 2026" mit.
WORT = r'(\d{1,2})\.?\s*(' + _MONAT_RE + r')\.?\s*(\d{4})'    # 25. August 2026 / 21 Dez 2026


def normwort(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z]', '', s.lower())


def _gueltig(datum):
    """'2026-04-00' ist kein Datum. Stufe 4-6 bauen den String ohne Kalenderprüfung
    zusammen — ohne diesen Filter landet ein unmöglicher Tag im Dateinamen und
    belege_uebersicht.py steigt beim Einlesen aus."""
    try:
        datetime.date(*(int(x) for x in datum.split('-')))
        return True
    except Exception:
        return False


def finde_datum(txt):
    """Eindeutiges Rechnungsdatum finden. Uneindeutig oder nichts gefunden -> None,
    lieber nichts vorschlagen als raten."""
    datum = _finde_datum_roh(txt)
    if datum and _gueltig(datum):
        return datum
    # Gesperrte Schrift: pdfplumber schiebt Leerzeichen MITTEN in die Zahl
    # ("Rechnungsdatum 2 0.04.2026" bei der Deutschen Post). Dann findet Stufe 1 nichts
    # und Stufe 5 liest "0.04.2026" = Tag 0. Zweiter Versuch auf gekittetem Text:
    # Leerzeichen zwischen zwei Ziffern weg. Nur hier, nicht bei den Beträgen —
    # dort würde aus "Menge 1 2,70 €" sonst 12,70 €.
    # Nur die beschrifteten Stufen: Kitten klebt in Tabellen auch Zahlen zusammen, die
    # nichts miteinander zu tun haben ("Kundennr. Rechnungsnr. Datum" bei A.T.U wird zu
    # 2576686117128643117.11.2026). Die ungerichteten Stufen würden dann aus Versehen
    # das Bestelldatum nehmen — lieber gar kein Datum vorschlagen.
    gekittet = re.sub(r'(?<=\d)[ \t](?=\d)', '', txt)
    if gekittet != txt:
        datum = _finde_datum_roh(gekittet, nur_label=True)
        if datum and _gueltig(datum):
            return datum
    return None


def _finde_datum_roh(txt, nur_label=False):
    low = txt.lower()
    # 1) explizit "Rechnungsdatum: …" — höchste Sicherheit, numerisch oder ausgeschrieben.
    # Auch zusammengezogene Beschriftungen zählen dazu ("Rechnungs-/Lieferdatum" bei A.T.U,
    # "Rechnungsdatum /Lieferdatum" bei Amazon): fängt es mit "rechnungs" an und endet auf
    # "datum", ist es das Rechnungsdatum — Liefer-/Bestelldatum allein bleibt gesperrt (2).
    RDAT = r'rechnungs[\w\s/.-]{0,12}datum'
    m = re.search(RDAT + r'\D{0,15}' + NUM, low)
    if m:
        return _baue_datum(m)
    m = re.search(RDAT + r'\D{0,15}' + WORT, low)
    if m:
        return _baue_datum_wort(m)
    # 2) "…datum: …", aber nicht Liefer-/Fällig-/Bestelldatum etc. — und nicht der
    # E-Mail-Header "Datum: 26. August 2026 um 05:34", wenn die Rechnung als Mail-PDF
    # vorliegt (Apple u. a.): daran erkennbar, dass direkt "um HH:MM" folgt.
    for m in re.finditer(r'(\w*)\s*datum\D{0,15}' + NUM, low):
        if not _gesperrt(m.group(1)) and not _ist_mail_zeitstempel(low, m.end()):
            return _baue_datum(m, 2)
    for m in re.finditer(r'(\w*)\s*datum\D{0,15}' + WORT, low):
        if not _gesperrt(m.group(1)) and not _ist_mail_zeitstempel(low, m.end()):
            return _baue_datum_wort(m, 2)
    # 3) "Rechnung" als eigene Überschrift, direkt gefolgt vom Datum — kein Label mit
    # ":", aber sehr zuverlässig (u. a. Apple-Bestätigungsmails: "Rechnung\n25. August
    # 2026", getrennt vom E-Mail-Header und vom Verlängerungsdatum). \b verhindert
    # Treffer in "Rechnungsdatum"/"Rechnungsnummer" — die sind oben schon behandelt.
    m = re.search(r'\brechnung\b\D{0,10}' + NUM, low)
    if m:
        return _baue_datum(m)
    m = re.search(r'\brechnung\b\D{0,10}' + WORT, low)
    if m:
        return _baue_datum_wort(m)
    if nur_label:
        return None          # ungerichtete Stufen 4-6 nur auf dem Originaltext
    # 4) ISO-Datum irgendwo im Text, wenn es nur EIN eindeutiges gibt
    iso = {m.group(0) for m in re.finditer(r'\b20\d{2}-\d{2}-\d{2}\b', txt)}
    if len(iso) == 1:
        return iso.pop()
    # 5) TT.MM.JJJJ irgendwo im Text, wenn es nur EIN eindeutiges Datum gibt
    # (bewusst 4-stelliges "20xx"-Jahr verlangt statt der lockeren NUM-Konstante —
    # sonst greift diese ungerichtete Stufe zu leicht auf Versions- o.ä. Nummern)
    alle = {(m.group(1), m.group(2), m.group(3))
            for m in re.finditer(r'\b(\d{1,2})\.(\d{1,2})\.(20\d{2})\b', low)}
    if len(alle) == 1:
        t, mo, j = alle.pop()
        kand = f"{j}-{int(mo):02d}-{int(t):02d}"
        if _gueltig(kand):              # sonst weiter zu Stufe 6 statt aufzugeben
            return kand
    # 6) "25. August 2026" irgendwo im Text, wenn es nur EIN eindeutiges Datum gibt
    alle_wort = {(m.group(1), MONATE[m.group(2)], m.group(3)) for m in re.finditer(WORT, low)}
    if len(alle_wort) == 1:
        t, mo, j = alle_wort.pop()
        return f"{j}-{int(mo):02d}-{int(t):02d}"
    return None


def datum_aus_dateiname(name):
    """Letzte Rettung, wenn im Text mehrere Daten nebeneinander stehen (z. B. Rechnungs-
    und Leistungsdatum in einer Tabellenzeile, die beim Auslesen zerfällt): viele Händler
    setzen das Rechnungsdatum in den Dateinamen. Nur bei genau EINEM Datum im Namen."""
    # Kein \b als Grenze: im Dateinamen steht oft ein Unterstrich davor
    # ("RE14952_17.09.2026"), und _ zählt als Wortzeichen — \b greift dort nicht.
    treffer = set()
    for m in re.finditer(r'(?<!\d)(20\d{2})-(\d{2})-(\d{2})(?!\d)', name):
        treffer.add((m.group(1), m.group(2), m.group(3)))
    for m in re.finditer(r'(?<!\d)(\d{1,2})\.(\d{1,2})\.(20\d{2})(?!\d)', name):
        treffer.add((m.group(3), f"{int(m.group(2)):02d}", f"{int(m.group(1)):02d}"))
    return "-".join(treffer.pop()) if len(treffer) == 1 else None


def _gesperrt(vorwort):
    # "fälligkeitsdatum" -> vorwort "fälligkeits": die Sperrwurzel "fallig" steht am
    # ANFANG des Wortstamms (deutsche Komposita hängen den Rest hinten an) -> startswith.
    w = normwort(vorwort)
    return any(w.startswith(sp) for sp in DATUM_SPERRWORT)


def _ist_mail_zeitstempel(low, ende):
    """True, wenn direkt hinter dem gefundenen Datum "um HH:MM" folgt — dann ist es
    der Versandzeitpunkt einer als PDF gesicherten E-Mail, nicht das Rechnungsdatum."""
    return bool(re.match(r'\s*um\s+\d{1,2}:\d{2}', low[ende:ende + 20]))


def _baue_datum(m, off=1):
    t, mo, j = m.group(off), m.group(off + 1), m.group(off + 2)
    j = ('20' + j) if len(j) == 2 else j
    try:
        import datetime
        datetime.date(int(j), int(mo), int(t))  # wirft bei Unsinn (32.13.) einen Fehler
    except Exception:
        return None
    return f"{j}-{int(mo):02d}-{int(t):02d}"


def _baue_datum_wort(m, off=1):
    t, monat, j = m.group(off), MONATE[m.group(off + 1)], m.group(off + 2)
    try:
        import datetime
        datetime.date(int(j), monat, int(t))
    except Exception:
        return None
    return f"{j}-{monat:02d}-{int(t):02d}"


# Ein bekannter Name kann auf einer FREMDEN Rechnung stehen: als Versandart
# ("Lieferung: DHL Standard" auf der Kosmetik-Rechnung), als Zahlungsweg
# ("Bezahlt mit Apple Pay") oder als Artikel ("Apple Pencil" auf der Conrad-Rechnung).
# Dann ist er nicht der Aussteller. Solche Fundstellen zählen nicht mit.
HAENDLER_SPERRKONTEXT = re.compile(
    r'lieferung|lieferart|liefert|geliefert|versandart|versanddienst|versandweg'
    r'|versendung|versendet|verschickt|zustellung|paketdienst|transport'
    r'|bezahlt mit|bezahlung mit|zahlungsart|zahlungsmittel|zahlungsweise'
    # Manche Shops hängen die englische Übersetzung an ("the delivery was by
    # standard … by Deutsche Post") — ohne diese Wörter rutscht der Versanddienst
    # über die zweite Fassung doch noch durch.
    r'|delivery|shipping|shipped|dispatch|paid with|payment method')
# Fenster davor, in dem ein Sperrwort zählt. Großzügig, weil der Hinweis weit weg stehen
# kann ("Versendung erfolgte per Standard am 31.08.2026 10:09:35 durch Deutsche Post").
# Ungefährlich, weil EIN sauberer Fund reicht: auf der eigenen Rechnung steht der
# Aussteller mehrfach, im Briefkopf ohne Liefer-/Zahlungsgerede davor.
SPERR_FENSTER = 70


def _trifft(low, kw):
    """Kommt kw im Text vor, ohne im Liefer-/Zahlungszusammenhang zu stehen?"""
    for m in re.finditer(re.escape(kw), low):
        if not HAENDLER_SPERRKONTEXT.search(low[max(0, m.start() - SPERR_FENSTER):m.start()]):
            return True
    return False


def finde_haendler(txt):
    low = txt.lower()
    treffer = [tok for tok, kws in HAENDLER.items() if any(_trifft(low, kw) for kw in kws)]
    return treffer[0] if len(treffer) == 1 else None   # mehrdeutig -> lieber nichts


# Apple ist nur der Zwischenhändler — meist steckt iCloud dahinter, manchmal eine App,
# ein Buch oder Hörbuch. Die Warenzeile steht auf Apple-Rechnungen (Mail-Export wie
# App-Store-Export, geprüft) immer direkt nach "Apple Account: <mail>" und vor dem
# ersten Preis, z. B. "Apple Account:...\niCloud 9,99 €" -> "iCloud".
# iCloud ist an echten Rechnungen geprüft. App/Buch/Hörbuch sind Bestwissen ohne
# eigene Testrechnung -- lieber prüfen, sobald die erste davon reinkommt.
_APPLE_PRODUKT_RE = r'apple account:?\s*\S*\s*\n\s*([^\n€]+?)\s*\d{1,3}(?:\.\d{3})*,\d{2}\s*€'
APPLE_KATEGORIE = {
    'icloud': 'iCloud',
    'hörbuch': 'Hörbuch', 'hoerbuch': 'Hörbuch', 'audiobook': 'Hörbuch',
    'e-book': 'Buch', 'ebook': 'Buch', 'buch': 'Buch',
    'app store': 'App', 'in-app': 'App',
}


def apple_produkt(txt):
    low = txt.lower()
    m = re.search(_APPLE_PRODUKT_RE, low)
    # Ohne Warenzeile NICHT den ganzen Text durchsuchen: im Apple-Fußtext stehen
    # "Apple Books", "App Store" und "iCloud" auf JEDER Rechnung — so wurden
    # App-Käufe (BlitzerPro, ScreenZen) als "Buch" benannt. Lieber nur der Kopf;
    # findet sich dort nichts, bleibt es beim neutralen "Apple".
    zeile = m.group(1).strip() if m else low[:600]
    for stichwort, kategorie in APPLE_KATEGORIE.items():
        # Mit Wortgrenze: "buch" steckt sonst in "Abbuchung von Store-Guthaben" —
        # so wurde aus jedem App-Kauf ein "Buch".
        if re.search(r'\b' + re.escape(stichwort) + r'\b', zeile):
            return kategorie
    return None   # nichts Bekanntes erkannt -> beim allgemeinen "Apple" bleiben


def ist_gutschrift(txt):
    """Nur wenn „(Ihre) Gutschrift“ allein in einer Zeile steht, also als Überschrift. Das bloße
    Wort steht auch in Telekom- und Apple-Fußtexten. belege_uebersicht.py bucht eine Gutschrift
    am Dateinamen erkannt als Erstattung statt als Ausgabe."""
    return bool(re.search(r'^\s*(?:ihre\s+)?(?:gutschrift|stornorechnung)\s*$', txt, re.I | re.M))


def zielname(ordner, name):
    """Kollisionsfrei: haengt bei Bedarf (2), (3), ... an, überschreibt nie."""
    ziel = os.path.join(ordner, name)
    if not os.path.exists(ziel):
        return ziel
    stamm, ext = os.path.splitext(name)
    n = 2
    # Zählweise wie von Hand: "… 2", nicht "… (2)" — zwei Rechnungen am selben Tag
    # beim selben Händler sind bei Markus "Ionos WebDomain 1 / 2".
    while os.path.exists(os.path.join(ordner, f"{stamm} {n}{ext}")):
        n += 1
    return os.path.join(ordner, f"{stamm} {n}{ext}")


def main():
    print(f"Ordner: {ORDNER}")   # sichtbar machen, auf welches Jahr geschaut wird
    kandidaten = [f for f in sorted(glob.glob(os.path.join(ORDNER, "*.pdf")) +
                                     glob.glob(os.path.join(ORDNER, "*.PDF")))
                  if not re.match(r'^\d{4}-\d{2}-\d{2}\s', os.path.basename(f))]
    if not kandidaten:
        print("Nichts zu tun — alle PDFs sind schon im Format JJJJ-MM-TT benannt.")
        return

    voll, teil, offen = [], [], []
    aus_name = 0
    for pfad in kandidaten:
        alt = os.path.basename(pfad)
        try:
            with pdfplumber.open(pfad) as pdf:
                txt = "".join((p.extract_text() or "") + "\n" for p in pdf.pages[:2])
        except Exception as e:
            offen.append((alt, f"PDF nicht lesbar ({e})"))
            continue

        datum = finde_datum(txt)
        if not datum:
            datum = datum_aus_dateiname(alt)
            if datum:
                aus_name += 1
        haendler = finde_haendler(txt)

        if datum and haendler:
            if haendler == 'apple':
                name_teil = apple_produkt(txt) or ANZEIGENAME.get(haendler, haendler.capitalize())
            else:
                name_teil = ANZEIGENAME.get(haendler, haendler.capitalize())
            neu = f"{datum} {name_teil}{' Gutschrift' if ist_gutschrift(txt) else ''}.pdf"
            voll.append((alt, neu, pfad))
        elif datum:
            stamm = os.path.splitext(alt)[0]
            neu = f"{datum} {stamm}.pdf"
            teil.append((alt, neu, pfad))
        else:
            offen.append((alt, "Datum nicht eindeutig erkannt"))

    def zeig(titel, liste):
        if not liste:
            return
        print(f"\n{titel} ({len(liste)}):")
        for row in liste:
            if len(row) == 3:
                print(f"   {row[0]}\n     -> {row[1]}")
            else:
                print(f"   {row[0]}   [{row[1]}]")

    zeig("Vollständig erkannt (Datum + Händler)", voll)
    zeig("Nur Datum erkannt — Name bitte von Hand nachschärfen", teil)
    zeig("Nicht eindeutig — bitte komplett von Hand benennen", offen)

    if not LOS:
        print(f"\n{len(voll) + len(teil)} Datei(en) würden umbenannt, {len(offen)} bleiben unangetastet.")
        if aus_name:
            print(f"Bei {aus_name} davon stammt das Datum aus dem Dateinamen (im Text standen mehrere) — kurz gegenprüfen.")
        print("Vorschau — nichts wurde verändert. Mit --los tatsächlich umbenennen.")
        return

    n = 0
    for alt, neu, pfad in voll + teil:
        ziel = zielname(ORDNER, neu)
        os.rename(pfad, ziel)
        n += 1
    print(f"\n{n} Datei(en) umbenannt.")


if __name__ == "__main__":
    main()
