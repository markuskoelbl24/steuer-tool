# Steuer — der Ablauf

## Was will ich gerade?

- **Belege/Rechnungen aufräumen** (jederzeit, auch nur zwischendurch) → Doppelklick
  auf **„Steuer vorbereiten.command"** (liegt in `_Steuer_Finanzen/`). Fertig.
- **Kapitalerträge einpflegen** (IBKR/Krypto, meist nur zum Jahresende) → Doppelklick
  auf **„IBKR auswerten.command"** (liegt daneben). Siehe unten für den
  Rest des Ablaufs dabei (IBKR-Export ist der einzige Schritt, der nicht per Klick geht).
- **Übergabe ans Steuerbüro fertig machen** → siehe ganz unten.

Beide Starter liegen seit 01.01.2027 direkt bei den Steuerunterlagen und gelten für jedes
Jahr. Die Programme selbst bleiben in `steuer-tool/` und `steuer-kapital/`; die Starter
finden sie über einen festen Pfad.

**Vorher und nachher sichern:** In beiden Tools „Backup" klicken und die Datei nach
`_Steuer_Finanzen/_Backup/` legen. Einnahmen und Ausgaben stehen sonst nur im Browser.

## Belege aufräumen / Steuer vorbereiten

Doppelklick auf **„Steuer vorbereiten.command"**. Macht Belege umbenennen, prüfen,
stempeln, bündeln in einem Rutsch — sagt am Ende selbst, was als Nächstes zu tun
ist, öffnet die passenden Fenster gleich mit. Das Skript checkt selbst vorher kurz,
ob Kontoauszug/neue Belege fehlen, und meldet sich, falls was aussteht.

- Fragt zuerst nach dem **Steuerjahr** — Enter nimmt den Vorschlag (im Januar das Vorjahr,
  sonst das laufende). Ein vergangenes Jahr wird immer bis 31.12. ausgewertet.
- Steht am Ende **„❌ ABGEBROCHEN"** oder **„NOCH NICHT VOLLSTÄNDIG"**: nichts importieren,
  der Grund steht darüber.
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

1. IBKR: Flex Query fürs Steuerjahr laden — Modell-Auswahl **Optional**,
   volles Kalenderjahr, Enddatum **31.12.\<Jahr\>** (nicht 1.1. des Folgejahres!).
   Ablage: `_Büro/_Steuer_Finanzen/_<Jahr>/IBKR/`. Die Vorjahre werden mitgebraucht, aber
   nur **einmal**: Liegen sie schon in ihrem eigenen Jahresordner, findet das Skript sie dort.
2. Doppelklick auf **„IBKR auswerten.command"**. Öffnet danach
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
  Steuer vorbereiten.command       ← Starter Belege
  IBKR auswerten.command           ← Starter Kapitalerträge
  _Backup/                         ← Sicherungen beider Steuer-Tools
  _2026/Kontoauszüge 2026/         ← hier CSV ablegen
  _2026/_Import/                   ← entsteht automatisch
  _2026/IBKR/                      ← Flex-Query-XML + ibkr-2026.json

_Büro/_Rechnungen/_Käufe/_2026/    ← Belege (PDFs), bewusst getrennt

~/Desktop/Rechnungen-Eingang       ← Symlink auf obigen Ordner (praktischer
                                      Landeplatz für neue PDFs, kein Zwischenschritt)

~/Documents/Claude/steuer-tool/    ← Code (öffentliches Repo — keine echten Daten!)
  steuer-tool.html, README.md, JAHRESABLAUF.md,
  skripte/                        ← die Python-Skripte, nichts zum Anfassen
~/Documents/Claude/steuer-kapital/ ← Code + IBKR-Auswertung
```

Code ≠ Daten (öffentliche Repos), Rechnungen ≠ übrige Unterlagen (eigener Ordner).
Unterstrich = daran wird noch gearbeitet (`_2026`), ohne = abgeschlossen (`2024`). Die Skripte
verstehen beide Schreibweisen (`skripte/ordner.py`), umbenennen ist also jederzeit erlaubt.

</details>

<details>
<summary>Was die Skripte tun</summary>

Alle liegen in `steuer-tool/skripte/` — normalerweise nie einzeln anfassen,
nur über die `.command`-Datei bzw. `steuer_vorbereiten.py`.

| Skript | Macht was |
|---|---|
| `rechnungen_umbenennen.py` | Unbenannte PDFs auf `JJJJ-MM-TT Aussteller.pdf`. Läuft automatisch als erster Schritt in `steuer_vorbereiten.py`. |
| `belege_uebersicht.py` | Der Kern: ordnet jeden Beleg zu (S/A/privat), gleicht mit dem Kontoauszug ab, schreibt die Prüfliste. |
| `belege_stempel.py` | Bibliothek — stempelt eine einzelne PDF. Original bleibt unverändert. |
| `belege_stempeln_alle.py` | Stempelt alle gebuchten Belege auf einmal. |
| `ordner.py` | Die Ablageorte an einer Stelle. Zieht ein Ordner um, nur hier ändern. |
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
