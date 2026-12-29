# Steuer — der Ablauf

## Was will ich gerade?

- **Belege/Rechnungen aufräumen** (jederzeit, auch nur zwischendurch) → Doppelklick
  auf **„Steuer vorbereiten.command"** (liegt auf dem Schreibtisch). Fertig.
- **Kapitalerträge einpflegen** (IBKR/Krypto, meist nur zum Jahresende) → Doppelklick
  auf **„IBKR auswerten.command"** (auch auf dem Schreibtisch). Siehe unten für den
  Rest des Ablaufs dabei (IBKR-Export ist der einzige Schritt, der nicht per Klick geht).
- **Übergabe ans Steuerbüro fertig machen** → siehe ganz unten.

Beide `.command`-Dateien sind nur Verknüpfungen — die echten liegen in
`steuer-tool/` bzw. `steuer-kapital/` und lassen sich jederzeit neu auf den
Schreibtisch legen, falls das Icon mal verschwindet.

## Belege aufräumen / Steuer vorbereiten

Doppelklick auf **„Steuer vorbereiten.command"**. Macht Belege umbenennen, prüfen,
stempeln, bündeln in einem Rutsch — sagt am Ende selbst, was als Nächstes zu tun
ist, öffnet die passenden Fenster gleich mit. Das Skript checkt selbst vorher kurz,
ob Kontoauszug/neue Belege fehlen, und meldet sich, falls was aussteht.

- Läuft **automatisch bis heute** — kein Datum zu merken. Nur für einen bestimmten
  Stichtag (z. B. exakt Jahresende) im Terminal:
  `python3 steuer_vorbereiten.py 2026-12-31` (im `skripte/`-Unterordner).
- Skript sagt „Beleg(e) prüfen" → Zeile in `zuordnung.txt` ergänzen (Format steht im
  Dateikopf), Skript nochmal starten.
- Skript sagt „Rechnungen sind X Tage alt" → im Rechnungsgenerator unten „Einnahmen
  exportieren" klicken, Skript nochmal starten.
- Neue Rechnungen/Scans einfach in `Rechnungen-Eingang` auf dem Schreibtisch legen
  (Symlink, landet direkt im echten Ordner) — vor dem nächsten Doppelklick.

Sonst öffnet sich am Ende das Steuer-Tool, fertig zum Import.

## Kapitalerträge (IBKR/Krypto)

Nur der IBKR-Export selbst geht ausschließlich von Hand (Website-Download) —
der Rest ist wieder ein Klick.

1. IBKR: Flex Query fürs Jahr **und** Vorjahr laden — Modell-Auswahl **Optional**,
   volles Kalenderjahr, Enddatum **31.12.\<Jahr\>** (nicht 1.1. des Folgejahres!).
   Ablage: `_Büro/_Steuer_Finanzen/<Jahr>/IBKR/`.
2. Doppelklick auf **„IBKR auswerten.command"** (Schreibtisch). Öffnet danach
   automatisch Ordner + `steuer-kapital.html`.
3. Im Tool: **„⬆︎ Import"** → Datei wählen, Devisen-Zuordnung (§20/§23) prüfen.
4. Trade Republic/DEKA von Hand aus der Steuerbescheinigung eintragen.
5. Bitvavo-CSV laden, falls Krypto.

## Übergabe ans Steuerbüro

- Beide Tools: „📄 Als PDF" (Dateiname trägt automatisch das Jahr)
- Papierbelege: gestempelt in `_Käufe/_<Jahr>/_Gestempelt/`
- Falls IBKR/Krypto: `... Uebergabe Steuerbuero.md` + `.html`/`.pdf` selbst schreiben
  (Vorlage: Vorjahr), **eine Datei pro Steuerjahr**. Sobald verschickt, wandert das
  Set direkt nach `_Steuer_Finanzen/<Jahr>/` — dort liegen dann auch die fertigen
  Vorjahre zum Nachschlagen, nicht im `steuer-kapital`-Repo (siehe dessen README).
- **Nicht** die volle Transaktions-CSV/das komplette Rohkonto mitgeben — die
  Übergabe-Dateien enthalten schon die relevanten Buchungen samt Rechenweg, der Rest ist
  unnötiger Umfang (Jahre an fremden Aktien/Einzahlungen, teils IBANs).

---

<details>
<summary>Ordnerstruktur</summary>

```
_Büro/_Steuer_Finanzen/            ← EIN Ort für alle echten Steuerunterlagen
  zuordnung.txt, sonderfaelle.txt,
  haendler_erkennung.txt           ← Regeln, jahresübergreifend
  2026/Kontoauszüge 2026/          ← hier CSV ablegen
  2026/_Import/                    ← entsteht automatisch
  2026/IBKR/                       ← Flex-Query-XMLs

_Büro/_Rechnungen/_Käufe/_2026/    ← Belege (PDFs), bewusst getrennt

~/Desktop/Rechnungen-Eingang       ← Symlink auf obigen Ordner (praktischer
                                      Landeplatz für neue PDFs, kein Zwischenschritt)
~/Desktop/Steuer vorbereiten.command  ← Symlink, Doppelklick statt Terminal
~/Desktop/IBKR auswerten.command      ← dito, für Kapitalerträge

~/Documents/Claude/steuer-tool/    ← Code (öffentliches Repo — keine echten Daten!)
  steuer-tool.html, README.md, JAHRESABLAUF.md,
  Steuer vorbereiten.command       ← das "Original" hinter dem Schreibtisch-Symlink
  skripte/                        ← die sechs Python-Skripte, nichts zum Anfassen
~/Documents/Claude/steuer-kapital/ ← Code + IBKR-Auswertung + IBKR auswerten.command
```

Code ≠ Daten (öffentliche Repos), Rechnungen ≠ übrige Unterlagen (eigener Ordner).
Das Jahr (`_2026` usw.) wird überall automatisch aus dem heutigen Datum ermittelt,
nirgends mehr von Hand pflegen — Ausnahme: Anfang Januar, wenn noch Vorjahres-Belege
nachgetragen werden, kurz in den betroffenen Skripten von Hand zurückstellen.

</details>

<details>
<summary>Was die Skripte tun</summary>

Alle sechs liegen in `steuer-tool/skripte/` — normalerweise nie einzeln anfassen,
nur über die `.command`-Datei bzw. `steuer_vorbereiten.py`.

| Skript | Macht was |
|---|---|
| `rechnungen_umbenennen.py` | Unbenannte PDFs auf `JJJJ-MM-TT Aussteller.pdf`. Läuft automatisch als erster Schritt in `steuer_vorbereiten.py`. |
| `belege_uebersicht.py` | Der Kern: ordnet jeden Beleg zu (S/A/privat), gleicht mit dem Kontoauszug ab, schreibt die Prüfliste. |
| `belege_stempel.py` | Bibliothek — stempelt eine einzelne PDF. Original bleibt unverändert. |
| `belege_stempeln_alle.py` | Stempelt alle gebuchten Belege auf einmal. |
| `import_vorbereiten.py` | Bündelt Rechnungen, Kontoauszug, Belege in `_Import/`. |
| `steuer_vorbereiten.py` | Der Kurzweg-Befehl — ruft alle oberen automatisch auf. Dahinter steckt „Steuer vorbereiten.command". |
| `ibkr_auswerten.py` *(steuer-kapital/)* | Wertet IBKR-XMLs aus, eigener Ordner/Ablauf. Dahinter steckt „IBKR auswerten.command". |

Drei Selbstbedienungs-Dateien in `_Steuer_Finanzen/`, alle ohne Python-Kenntnisse:

- **`haendler_erkennung.txt`** — neuer Wiederkehrer (Abo o. ä.), damit
  `rechnungen_umbenennen.py` ihn im Rechnungstext erkennt und selbst richtig
  benennt. Blind selbst ergänzen, kein Abstimmungsbedarf, betrifft nur den
  Dateinamen.
- **`zuordnung.txt`** — neuer Händler, einfacher Fall (S/A/privat + Kategorie).
  Blind selbst ergänzen, kein Abstimmungsbedarf.
- **`sonderfaelle.txt`** — Fälle mit echtem Betrag (Gutschein, Anteil, nur eine
  Karte aus einer Sammelrechnung, Teilbetrag, Fixbetrag). Format steht im Dateikopf, aber
  bewusst nicht blind ergänzen — hier lohnt sich kurz Rücksprache.

</details>

<details>
<summary>Sonstige Verweise</summary>

- Offene Fragen ans Steuerbüro: `werkstatt/steuerberater.md`
- Bau-Entscheidungen, die nicht rückgängig gemacht werden sollen: Kommentare in den
  Skripten selbst und `werkstatt/bauprinzipien.md`

</details>
