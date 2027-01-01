"""Gemeinsame Ablageorte. Markus schreibt Jahre, an denen er noch arbeitet, mit
Unterstrich (_2026), abgeschlossene ohne (2024). Beide Schreibweisen gelten, sonst
entsteht stumm ein zweiter, leerer Jahresordner (so geschehen bis 01.01.2027)."""
import os, re

BUERO = "/Users/_Markus/_Büro"
KAEUFE = os.path.join(BUERO, "_Rechnungen", "_Käufe")
STEUER_FINANZEN = os.path.join(BUERO, "_Steuer_Finanzen")
REGELN = STEUER_FINANZEN + '/_Regeln'          # zuordnung, sonderfaelle, haendler_erkennung, unterlagen (.txt)
# Der Rechnungsgenerator liegt seit 15.12.2026 bei den Rechnungen, nicht mehr im Claude-Ordner.
GENERATOR = os.path.join(BUERO, "_Rechnungen", "xrechnung-generator")


def jahresordner(basis, jahr):
    for name in (f"_{jahr}", f"{jahr}"):
        pfad = os.path.join(basis, name)
        if os.path.isdir(pfad):
            return pfad
    # Markus fasst alte Jahre zusammen (2018-2024/2024)
    for sammel in sorted(os.listdir(basis)) if os.path.isdir(basis) else []:
        m = re.fullmatch(r"(20\d\d)-(20\d\d)", sammel)
        pfad = os.path.join(basis, sammel, str(jahr))
        if m and int(m[1]) <= int(jahr) <= int(m[2]) and os.path.isdir(pfad):
            return pfad
    return os.path.join(basis, f"_{jahr}")
