# Steuer-Tool

**→ [Tool öffnen](https://markuskoelbl24.github.io/steuer-tool/steuer-tool.html)**

Sammelt übers Jahr Einnahmen, Ausgaben und Fahrten und bereitet sie so auf, dass die
Steuererklärung nur noch abgeschrieben werden muss. Eine einzelne HTML-Datei, kein Build,
läuft per Doppelklick genauso wie über die Adresse oben.

## Was drin ist

| Bereich | Inhalt |
|---|---|
| Einnahmen & Ausgaben | Belege erfassen, Kategorien lernen mit; jede Ausgabe zeigt auf **selbständig**, **angestellt** oder **Sonderausgaben** und landet entsprechend in der EÜR, bei den Werbungskosten oder separat |
| Fahrtenbuch | Fahrten mit Zweck und Strecke; Sync mit dem Handy, damit unterwegs Eingetragenes am Mac ankommt |
| Werbungskosten | Alles zur angestellten Tätigkeit, inklusive Pendlerpauschale |
| Abschreibungen | Größere Anschaffungen über ihre Nutzungsdauer verteilt |
| Jahresübersicht | Summen je Bereich, Ausdruck als PDF |

Dazu: offene Rechnungen aus dem Rechnungs-Tool, damit fehlende Zahlungseingänge sichtbar sind.

## Die Python-Skripte drumherum

Belege umbenennen, prüfen, stempeln und für den Import bündeln — sechs Skripte, die
zusammenspielen. Karte und Jahresablauf: **[JAHRESABLAUF.md](JAHRESABLAUF.md)**.

## Daten

Alles liegt im `localStorage` des jeweiligen Browsers. Die **Fahrten** synchronisieren zusätzlich
über eine `fahrten.json` in einem **privaten** Repo — das ist der Weg vom Handy an den Mac.
Gelöschte Fahrten bleiben über Tombstones gelöscht und tauchen nicht wieder auf.

Der Zugangstoken bleibt ausschließlich im Browser und wird nie in die synchronisierte Datei
geschrieben. **Dieses Repo enthält ausschließlich Programmcode** — keine Beträge, keine Belege,
keine Fahrten.

## Einordnung

Das Tool rechnet mit der **Kilometerpauschale von 0,30 €**. Der Bereich heißt zwar
„Fahrtenbuch", ist aber bewusst eine Fahrtenliste und **kein ordnungsgemäßes Fahrtenbuch**
im Sinne des § 6 Abs. 1 Nr. 4 EStG — dafür fehlen Kilometerstände und die lückenlose Führung.
Für die Kilometerpauschale beim privaten PKW ist das der richtige Weg; für die 1-%-Regelung
wäre es keiner.

Eine Aufbereitung eigener Zahlen, keine Steuerberatung. Zweifelsfälle gehören zum Steuerberater.
