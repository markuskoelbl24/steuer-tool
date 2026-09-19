#!/bin/zsh
cd "$(dirname "$0")/skripte"
python3 steuer_vorbereiten.py
echo ""
read -n 1 -s -r -p "Fertig — beliebige Taste zum Schließen drücken..."
