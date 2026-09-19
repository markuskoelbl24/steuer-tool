#!/usr/bin/env python3
"""
Buchungsstempel für Belege — Original bleibt unverändert, gestempelte Kopie wird erzeugt.

Grundprinzip: der Stempel ist JEDERZEIT NEU ERZEUGBAR aus den Metadaten (belege.json).
Nie die PDF von Hand bearbeiten — Metadaten korrigieren und neu stempeln.

Drei Platzierungs-Stufen, in dieser Reihenfolge:
  1) FREIFLÄCHE  — echte Leerstelle auf Seite 1 (normale Rechnungs-PDFs).
                   Seiteninhalt (Text/Bilder/Rahmen) wandert in ein Belegungsraster,
                   gesucht wird die leerste Stelle, bevorzugt oben rechts.
  2) WEISSER STREIFEN — bei Vollseiten-Fotos (Kassenbons): Seitenformat bleibt A4,
                   das Foto wird ~5 % verkleinert nach unten gesetzt, oben entsteht
                   ein weißer Streifen für den Stempel. Nichts wird verdeckt,
                   es bleibt EINE Seite, und der Ausdruck bleibt 1:1 A4.
  3) ZUSATZSEITE — nur als Notfall, wenn selbst der Streifen nicht reicht.
"""
import io, os, warnings
warnings.filterwarnings("ignore")
import pdfplumber
from reportlab.pdfgen import canvas
from reportlab.lib.colors import black, white
from pypdf import PdfReader, PdfWriter, PageObject, Transformation

CELL = 4          # Raster-Auflösung in pt für die Freiflächen-Suche
MARGIN = 14       # Sicherheitsabstand zum Blattrand (Druckerrand)
STRIP = 42        # Höhe des weißen Streifens für Foto-Scans


# ---------------------------------------------------------------- Freifläche
def _content_boxes(page):
    """Bounding-Boxes des Seiteninhalts (pdfplumber-Koordinaten: top von oben)."""
    boxes = []
    W = float(page.width); H = float(page.height)
    page_area = W * H
    for ch in page.chars:
        boxes.append((ch['x0'], ch['top'], ch['x1'], ch['bottom']))
    for im in page.images:
        boxes.append((im['x0'], im['top'], im['x1'], im['bottom']))
    for coll in (page.rects, page.curves, page.lines):
        for o in coll:
            w = abs(o['x1'] - o['x0']); h = abs(o['bottom'] - o['top'])
            # ganzseitige Flächen (weißer Hintergrund, Seitenrahmen) ignorieren,
            # sonst gilt die ganze Seite als belegt
            if w * h > 0.40 * page_area:
                continue
            boxes.append((min(o['x0'], o['x1']), min(o['top'], o['bottom']),
                          max(o['x0'], o['x1']), max(o['top'], o['bottom'])))
    return boxes


class Occupancy:
    """Belegungsraster + Integralbild -> Rechteck-Abfragen in O(1)."""

    def __init__(self, page):
        self.W = float(page.width); self.H = float(page.height)
        self.nx = int(self.W // CELL) + 2
        self.ny = int(self.H // CELL) + 2
        grid = [[0] * (self.nx + 1) for _ in range(self.ny + 1)]
        for (x0, t0, x1, t1) in _content_boxes(page):
            cx0 = max(0, int(x0 // CELL)); cx1 = min(self.nx - 1, int(x1 // CELL))
            cy0 = max(0, int(t0 // CELL)); cy1 = min(self.ny - 1, int(t1 // CELL))
            for cy in range(cy0, cy1 + 1):
                row = grid[cy]
                for cx in range(cx0, cx1 + 1):
                    row[cx] = 1
        self.I = [[0] * (self.nx + 1) for _ in range(self.ny + 1)]
        for y in range(self.ny):
            acc = 0
            Ir = self.I[y + 1]; Ip = self.I[y]; gr = grid[y]
            for x in range(self.nx):
                acc += gr[x]
                Ir[x + 1] = Ip[x + 1] + acc

    def busy(self, x, top, w, h):
        cx0 = max(0, int(x // CELL)); cx1 = min(self.nx, int((x + w) // CELL) + 1)
        cy0 = max(0, int(top // CELL)); cy1 = min(self.ny, int((top + h) // CELL) + 1)
        I = self.I
        return (I[cy1][cx1] - I[cy0][cx1] - I[cy1][cx0] + I[cy0][cx0])


def find_spot(page, w, h, step=6):
    """Leerste Position für ein w×h-Kästchen. Rückgabe (x, top, busy) in pdfplumber-Koords."""
    occ = Occupancy(page)
    W, H = occ.W, occ.H
    if w + 2 * MARGIN > W or h + 2 * MARGIN > H:
        return None
    best = None; fallback = None
    y = MARGIN
    while y + h <= H - MARGIN:
        x = MARGIN
        while x + w <= W - MARGIN:
            b = occ.busy(x, y, w, h)
            if b == 0:
                d = (W - (x + w)) ** 2 + y ** 2      # oben-rechts bevorzugen
                if best is None or d < best[2]:
                    best = (x, y, d)
            if fallback is None or b < fallback[2]:
                fallback = (x, y, b)
            x += step
        y += step
    return (best[0], best[1], 0) if best else fallback


# ---------------------------------------------------------------- Stempel-Layout
def fmt_eur(v):
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def belegnr(jahr, nr):
    """Kurzform: 26-004"""
    return f"{str(jahr)[-2:]}-{int(nr):03d}"


FONTS = {"nr": ("Helvetica-Bold", 8), "zahl": ("Helvetica-Bold", 9.5),
         "teil": ("Helvetica-Oblique", 7.2)}


def stamp_lines(meta):
    """Variante B: Beleg-Nr + Zahlungszeile (+ optionale Teilbetrags-Zeile)."""
    lines = [("nr", meta["belegnr"]),
             ("zahl", f"{meta['abfluss']} · {meta['art']} · {fmt_eur(meta['betrag'])}")]
    if meta.get("teil"):
        lines.append(("teil", meta["teil"]))
    return lines


def measure(lines):
    c = canvas.Canvas(io.BytesIO())
    wmax = 0.0; h = 0.0
    for kind, txt in lines:
        f, sz = FONTS[kind]
        wmax = max(wmax, c.stringWidth(txt, f, sz))
        h += sz + 2.6
    pad = 6
    return wmax + 2 * pad + 2, h + 2 * pad, pad


def draw_stamp(c, x_left, y_bottom, lines, pad, boxw, boxh):
    c.saveState()
    c.setFillColor(white); c.setStrokeColor(black); c.setLineWidth(0.9)
    c.roundRect(x_left, y_bottom, boxw, boxh, 2.5, stroke=1, fill=1)
    c.setFillColor(black)
    y = y_bottom + boxh - pad
    for kind, txt in lines:
        f, sz = FONTS[kind]
        y -= sz
        c.setFont(f, sz)
        c.drawString(x_left + pad + 1, y, txt)
        y -= 2.6
    c.restoreState()


# ---------------------------------------------------------------- Stempeln
def stamp_pdf(src, dst, meta):
    """Stempelt Seite 1. Rückgabe: 'freifläche' | 'streifen' | 'zusatzseite'."""
    lines = stamp_lines(meta)
    boxw, boxh, pad = measure(lines)

    with pdfplumber.open(src) as pdf:
        pg = pdf.pages[0]
        pw = float(pg.width); ph = float(pg.height)
        spot = find_spot(pg, boxw, boxh)

    reader = PdfReader(src)
    writer = PdfWriter()
    cells = (boxw / CELL) * (boxh / CELL)
    free = spot is not None and spot[2] <= 0.02 * cells

    # ---- 1) echte Freifläche auf Seite 1
    if free:
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(pw, ph))
        draw_stamp(c, spot[0], ph - spot[1] - boxh, lines, pad, boxw, boxh)
        c.save(); buf.seek(0)
        p0 = reader.pages[0]
        p0.merge_page(PdfReader(buf).pages[0])
        writer.add_page(p0)
        for p in reader.pages[1:]:
            writer.add_page(p)
        mode = "freifläche"

    # ---- 2) weißer Streifen oben: Format bleibt, Inhalt rutscht verkleinert nach unten
    #        Streifenhöhe richtet sich nach dem Stempel (+8 pt Luft oben/unten),
    #        darf aber nie mehr als 12 % der Seite kosten.
    elif (boxh + 16) <= 0.12 * ph:
        strip = boxh + 16
        avail = ph - strip
        s = avail / ph                       # ~0,95
        new = PageObject.create_blank_page(width=pw, height=ph)
        orig = reader.pages[0]
        tx = (pw - pw * s) / 2               # horizontal zentriert
        orig.add_transformation(Transformation().scale(s, s).translate(tx, 0))
        new.merge_page(orig)
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(pw, ph))
        # rechts oben — immer an derselben Stelle wie im Freiflächen-Modus,
        # damit sich der Ordner schnell durchblättern lässt
        draw_stamp(c, pw - MARGIN - boxw, ph - 8 - boxh, lines, pad, boxw, boxh)
        c.save(); buf.seek(0)
        new.merge_page(PdfReader(buf).pages[0])
        writer.add_page(new)
        for p in reader.pages[1:]:
            writer.add_page(p)
        mode = "streifen"

    # ---- 3) Notfall: Zusatzseite
    else:
        for p in reader.pages:
            writer.add_page(p)
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(pw, ph))
        c.setFont("Helvetica-Bold", 11)
        c.drawString(MARGIN + 20, ph - 60, "Buchungsangaben zum Beleg")
        c.setFont("Helvetica", 8.5)
        c.drawString(MARGIN + 20, ph - 74, "(kein Platz auf dem Beleg — Original unverändert)")
        draw_stamp(c, pw - MARGIN - boxw, ph - MARGIN - boxh, lines, pad, boxw, boxh)
        c.save(); buf.seek(0)
        writer.add_page(PdfReader(buf).pages[0])
        mode = "zusatzseite"

    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "wb") as f:
        writer.write(f)
    return mode
