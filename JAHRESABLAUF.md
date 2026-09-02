# Steuer — der Ablauf

## Kurzweg

```bash
cd ~/Documents/Claude/steuer-tool
python3 steuer_vorbereiten.py
```

Macht Belege umbenennen, prüfen, stempeln, bündeln in einem Rutsch — sagt am Ende
selbst, was als Nächstes zu tun ist, öffnet die passenden Fenster gleich mit.

1. **Vorher:** aktueller Kontoauszug (CSV-CAMT) in
   `_Büro/_Steuer_Finanzen/<Jahr>/Kontoauszüge <Jahr>/`.
2. Skript sagt „Beleg(e) prüfen" → Zeile in `zuordnung.txt` ergänzen (Format steht im
   Dateikopf), Skript nochmal starten.
3. Skript sagt „Rechnungen sind X Tage alt" → im Rechnungsgenerator unten „Einnahmen
   exportieren" klicken, Skript nochmal starten.

Sonst öffnet sich am Ende das Steuer-Tool, fertig zum Import.

Für ein späteres Halbjahr/Jahresende: `python3 steuer_vorbereiten.py 2026-12-31`

## Kapitalerträge (IBKR/Krypto)

Separat, weil der IBKR-Export von der Website nur von Hand geht.

1. IBKR: Flex Query fürs Jahr **und** Vorjahr laden — Modell-Auswahl **Optional**,
   volles Kalenderjahr, Enddatum **31.12.\<Jahr\>** (nicht 1.1. des Folgejahres!).
   Ablage: `_Büro/_Steuer_Finanzen/<Jahr>/IBKR/`.
2. Terminal:
   ```bash
   cd ~/Documents/Claude/steuer-kapital
   python3 ibkr_auswerten.py
   ```
   Öffnet danach automatisch Ordner + `steuer-kapital.html`.
3. Im Tool: **„⬆︎ Import"** → Datei wählen, Devisen-Zuordnung (§20/§23) prüfen.
4. Trade Republic/DEKA von Hand aus der Steuerbescheinigung eintragen.
5. Bitvavo-CSV laden, falls Krypto.

## Übergabe ans Steuerbüro

- Beide Tools: „📄 Als PDF" (Dateiname trägt automatisch das Jahr)
- Papierbelege: gestempelt in `_Käufe/_<Jahr>/_Gestempelt/`
- `steuer-kapital/IBKR Uebergabe Steuerbuero.md` (falls IBKR)
- `steuer-kapital/TR Krypto Uebergabe Steuerbuero.md` (falls Krypto-Trades direkt bei TR,
  nicht über Bitvavo — die Bank-Bescheinigung selbst lässt Krypto ausdrücklich aus)
- **Nicht** die volle Transaktions-CSV/das komplette Rohkonto mitgeben — die
  Übergabe-Dateien enthalten schon die relevanten Buchungen samt Rechenweg, der Rest ist
  unnötiger Umfang (Jahre an fremden Aktien/Einzahlungen, teils IBANs).

---

<details>
<summary>Ordnerstruktur</summary>

```
_Büro/_Steuer_Finanzen/            ← EIN Ort für alle echten Steuerunterlagen
  zuordnung.txt, sonderfaelle.txt  ← Regeln, jahresübergreifend
  2026/Kontoauszüge 2026/          ← hier CSV ablegen
  2026/_Import/                    ← entsteht automatisch
  2026/IBKR/                       ← Flex-Query-XMLs

_Büro/_Rechnungen/_Käufe/_2026/    ← Belege (PDFs), bewusst getrennt

~/Documents/Claude/steuer-tool/    ← Code (öffentliches Repo — keine echten Daten!)
~/Documents/Claude/steuer-kapital/ ← Code + IBKR-Auswertung
```

Code ≠ Daten (öffentliche Repos), Rechnungen ≠ übrige Unterlagen (eigener Ordner).

</details>

<details>
<summary>Was die Skripte tun</summary>

| Skript | Macht was |
|---|---|
| `rechnungen_umbenennen.py` | Unbenannte PDFs auf `JJJJ-MM-TT Aussteller.pdf`. Läuft automatisch als erster Schritt in `steuer_vorbereiten.py`. |
| `belege_uebersicht.py` | Der Kern: ordnet jeden Beleg zu (S/A/privat), gleicht mit dem Kontoauszug ab, schreibt die Prüfliste. |
| `belege_stempel.py` | Bibliothek — stempelt eine einzelne PDF. Original bleibt unverändert. |
| `belege_stempeln_alle.py` | Stempelt alle gebuchten Belege auf einmal. |
| `import_vorbereiten.py` | Bündelt Rechnungen, Kontoauszug, Belege in `_Import/`. |
| `steuer_vorbereiten.py` | Der Kurzweg-Befehl — ruft alle oberen automatisch auf. |
| `ibkr_auswerten.py` *(steuer-kapital/)* | Wertet IBKR-XMLs aus, eigener Ordner/Ablauf. |

Zwei Selbstbedienungs-Dateien in `_Steuer_Finanzen/`, beide ohne Python-Kenntnisse:

- **`zuordnung.txt`** — neuer Händler, einfacher Fall (S/A/privat + Kategorie).
  Blind selbst ergänzen, kein Abstimmungsbedarf.
- **`sonderfaelle.txt`** — Fälle mit echtem Betrag (Gutschein, Anteil, nur eine
  Karte aus einer Sammelrechnung, Fixbetrag). Format steht im Dateikopf, aber
  bewusst nicht blind ergänzen — hier lohnt sich kurz Rücksprache.

</details>

<details>
<summary>Sonstige Verweise</summary>

- Offene Fragen ans Steuerbüro: `werkstatt/steuerberater.md`
- Bau-Entscheidungen, die nicht rückgängig gemacht werden sollen: Kommentare in den
  Skripten selbst und `werkstatt/bauprinzipien.md`

</details>
