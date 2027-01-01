# Steuer — der Ablauf

## Doppelklick auf „STEUER.command"

Liegt in `_Büro/_Steuer_Finanzen/` und ist der **einzige** Einstieg, für Belege, Kapitalerträge
und Jahresabschluss. Er zeigt, was schon da ist (✓), was fehlt (✗) und was erst später kommt (…),
und führt mit Enter zum nächsten Schritt. Man muss sich nichts merken.

- **Downloads nicht einsortieren:** Kontoauszug, IBKR-Report, Backups, Bescheinigungen in
  „Downloads" liegen lassen. Der Starter erkennt sie und legt sie nach Rückfrage ab.
- **Belege** in `Rechnungen-Eingang` auf dem Schreibtisch legen, Name egal.
- **Nur eine Sache erledigen:** Buchstabe tippen, z. B. `r` Rechnungen beschriften, `t` Steuer-Tool,
  `k` Steuer-Kapital.
- **Woher er das weiß:** Er prüft jedes Mal die echten Dateien. Ob ein Import im Browser geklappt
  hat, sieht er am Backup danach, deshalb ist „Backup" immer der letzte Klick.
- **Jahr:** das Vorjahr, bis dessen beide PDF-Berichte da sind, dann das laufende. Ein anderes
  Jahr: Jahreszahl eintippen.

Was er nicht abnehmen kann: Downloads bei Bank und Brokern, Zahlen aus Bescheinigungen eintragen
von Banken und Brokern, Krypto-CSV laden, Devisen-Zuordnung (§20/§23) prüfen.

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
  STEUER.command                   ← der eine Starter
  Steuer-Tool, Steuer-Kapital      ← Verknüpfungen, um direkt etwas einzutragen
  _Regeln/                         ← zuordnung, sonderfaelle, haendler_erkennung, unterlagen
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
nur über `STEUER.command`.

| Skript | Macht was |
|---|---|
| `steuer_start.py` | Der Starter: prüft den Stand, sortiert Downloads ein, ruft die anderen auf. |
| `rechnungen_umbenennen.py` | Unbenannte PDFs auf `JJJJ-MM-TT Aussteller.pdf`. Läuft automatisch als erster Schritt in `steuer_vorbereiten.py`. |
| `belege_uebersicht.py` | Der Kern: ordnet jeden Beleg zu (S/A/privat), gleicht mit dem Kontoauszug ab, schreibt die Prüfliste. |
| `belege_stempel.py` | Bibliothek — stempelt eine einzelne PDF. Original bleibt unverändert. |
| `belege_stempeln_alle.py` | Stempelt alle gebuchten Belege auf einmal. |
| `ordner.py` | Die Ablageorte an einer Stelle. Zieht ein Ordner um, nur hier ändern. |
| `import_vorbereiten.py` | Bündelt Rechnungen, Kontoauszug, Belege in `_Import/`. |
| `steuer_vorbereiten.py` | Belege-Teil des Starters: ruft die Beleg-Skripte nacheinander auf. |
| `ibkr_auswerten.py` *(steuer-kapital/)* | Wertet IBKR-XMLs aus, IBKR-Teil des Starters. |

Vier Selbstbedienungs-Dateien in `_Steuer_Finanzen/_Regeln/`, alle ohne Python-Kenntnisse:

- **`haendler_erkennung.txt`** — neuer Wiederkehrer (Abo o. ä.), damit
  `rechnungen_umbenennen.py` ihn im Rechnungstext erkennt und selbst richtig
  benennt. Blind selbst ergänzen, kein Abstimmungsbedarf, betrifft nur den
  Dateinamen.
- **`zuordnung.txt`** — neuer Händler, einfacher Fall (S/A/privat + Kategorie).
  Blind selbst ergänzen, kein Abstimmungsbedarf.
- **`sonderfaelle.txt`** — Fälle mit echtem Betrag (Gutschein, Anteil, nur eine
  Karte aus einer Sammelrechnung, Teilbetrag, Fixbetrag). Format steht im Dateikopf, aber
  bewusst nicht blind ergänzen — hier lohnt sich kurz Rücksprache.
- **`dauerposten.txt`** — was jedes Jahr ohne Rechnung vom Konto abgeht (Krankenversicherung,
  BU, Verband, Steuerbüro). Kommt automatisch mit in „3 Belege“. Versicherung gewechselt:
  nur den Suchtext ändern.
- **Bitvavo-Staking** braucht keine Regel: liegt die Jahresübersicht (PDF) da, rechnet der Starter
  den Eurobetrag aus und legt den Rechenweg als CSV daneben.
- **`unterlagen.txt`** — welche Bescheinigungen jedes Jahr kommen. Neue Bank: Zeile ergänzen.

</details>

<details>
<summary>Sonstige Verweise</summary>

- Offene Fragen ans Steuerbüro: `werkstatt/steuerberater.md`
- Bau-Entscheidungen, die nicht rückgängig gemacht werden sollen: Kommentare in den
  Skripten selbst und `werkstatt/bauprinzipien.md`

</details>
