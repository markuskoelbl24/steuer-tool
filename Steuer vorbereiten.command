#!/bin/zsh
cd "$(dirname "$0")/skripte"
# /usr/bin/python3 statt "python3": nur das System-Python hat pdfplumber/reportlab/pypdf.
# Seit Homebrew-Python im Pfad steht, lief der Doppelklick sonst in ModuleNotFoundError.
# Die Teilskripte starten über sys.executable, erben also dieselbe Laufzeit.
/usr/bin/python3 steuer_vorbereiten.py
echo ""
read -s -k 1 "?Fertig — beliebige Taste zum Schließen drücken..."   # zsh-Form; -n/-p ist bash
