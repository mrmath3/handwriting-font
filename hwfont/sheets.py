"""Build the capture-sheet PDFs and a manifest of every box's position.

Coordinates in the manifest are PDF points measured from the top-left of the page,
the same orientation as a rendered image, so extraction needs no flipping.
"""
import json
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont as FontFile
from reportlab.lib.colors import Color
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .fonts import find_unicode_font
from .inventory import Group, Line, parts

PAGE_W, PAGE_H = 612, 792
MX = 30
CONTENT_W = PAGE_W - 2 * MX
TOP, BOTTOM = 56, 34

# Row geometry (points). baseline is measured from the row's top edge.
NORMAL = dict(h=54, baseline=36, xh=10, cap=20)
TALL = dict(h=92, baseline=60, xh=10, cap=20)
HEADING_H = 30

GRID = Color(0.72, 0.77, 0.83)
GUIDE = Color(0.60, 0.68, 0.78)
GUIDE_SOFT = Color(0.80, 0.85, 0.90)
LABEL = Color(0.50, 0.54, 0.58)
STUB = Color(0.66, 0.68, 0.70)
TEXT = Color(0.15, 0.17, 0.20)
BAND = Color(0.915, 0.94, 0.975)


def geom(tall):
    return TALL if tall else NORMAL


def group_width(g, section_label_w):
    return (g.label_w or section_label_w) + g.n * g.cell_w


def pack_rows(section):
    """Group items into rows that fit the page width."""
    rows, cur, used = [], [], 0.0
    for it in section.items:
        if isinstance(it, Line):
            rows.append([it])
            continue
        w = group_width(it, section.label_w)
        if w > CONTENT_W + 0.01:
            raise ValueError(f"{it.key} is {w}pt wide, page content is {CONTENT_W}pt")
        if cur and (not section.pack or used + w > CONTENT_W + 0.01 or cur[0].tall != it.tall):
            rows.append(cur)
            cur, used = [], 0.0
        cur.append(it)
        used += w
    if cur:
        rows.append(cur)
    return rows


def line_height(part, ln):
    return part.tall_line_h if ln.tall else part.line_h


def paginate(part):
    """Assign each row to a page and y position. Returns a list of pages of placed items."""
    pages = [[]]
    y = TOP + 138  # page 1 carries the instruction box
    for sec in part.sections:
        rows = pack_rows(sec)
        first_h = geom(rows[0][0].tall)["h"] if not isinstance(rows[0][0], Line) else \
            line_height(part, rows[0][0])
        need = HEADING_H + (24 if sec.note else 0) + first_h
        if y + need > PAGE_H - BOTTOM:
            pages.append([])
            y = TOP
        pages[-1].append(("heading", sec, y))
        y += HEADING_H + (24 if sec.note else 0)
        for row in rows:
            if isinstance(row[0], Line):
                h = line_height(part, row[0])
            else:
                h = geom(row[0].tall)["h"]
            if y + h > PAGE_H - BOTTOM:
                pages.append([])
                y = TOP
            pages[-1].append(("row", row, y, sec))
            y += h
    return pages


def _wrap(text, width, font, size):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if pdfmetrics.stringWidth(t, font, size) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + [cur] if cur else lines


class Sheet:
    def __init__(self, part, font_path, out_dir):
        self.part, self.out_dir = part, Path(out_dir)
        self.font_path = font_path
        pdfmetrics.registerFont(TTFont("HW-Sans", font_path))
        self.font = "HW-Sans"
        self.outlines = FontFile(font_path)
        self.manifest = {"part": part.slug, "title": part.title, "page_size_pt": [PAGE_W, PAGE_H],
                         "geometry": {"normal": dict(NORMAL, xh=part.xh, cap=part.cap),
                                      "tall": dict(TALL, xh=part.xh, cap=part.cap)}, "pages": []}

    # --- drawing helpers (y is measured from the top of the page) ---
    def _line(self, c, x1, y1, x2, y2, color, width=0.5, dash=None):
        c.setStrokeColor(color)
        c.setLineWidth(width)
        c.setDash(*(dash or ([], 0)))
        c.line(x1, PAGE_H - y1, x2, PAGE_H - y2)

    def _text(self, c, x, y, s, size, color, anchor="left"):
        c.setFillColor(color)
        c.setFont(self.font, size)
        y = PAGE_H - y
        if anchor == "center":
            c.drawCentredString(x, y, s)
        else:
            c.drawString(x, y, s)

    def build(self):
        pages = paginate(self.part)
        out = self.out_dir / f"{self.part.slug}.pdf"
        c = Canvas(str(out), pagesize=(PAGE_W, PAGE_H))
        c.setTitle(self.part.title)
        c.setAuthor("handwriting-font kit")
        for pi, items in enumerate(pages):
            mpage = {"index": pi, "rows": []}
            self._header(c, pi, len(pages))
            if pi == 0:
                self._instructions(c)
            for it in items:
                if it[0] == "heading":
                    self._heading(c, it[1], it[2])
                else:
                    self._row(c, it[1], it[2], it[3], mpage)
            c.showPage()
            self.manifest["pages"].append(mpage)
        c.save()
        (self.out_dir / f"{self.part.slug}.manifest.json").write_text(json.dumps(self.manifest, indent=1))
        return out, len(pages)

    def _header(self, c, pi, total):
        self._text(c, MX, 30, f"Handwriting font kit  |  {self.part.title}", 9, LABEL)
        c.setFillColor(LABEL)
        c.setFont(self.font, 9)
        c.drawRightString(PAGE_W - MX, PAGE_H - 30, f"page {pi + 1} of {total}")

    def _instructions(self, c):
        top = TOP
        h = 124
        c.setStrokeColor(GRID)
        c.setLineWidth(0.8)
        c.rect(MX, PAGE_H - top - h, CONTENT_W, h, stroke=1, fill=0)
        self._text(c, MX + 10, top + 18, "How to fill this in", 12, TEXT)
        steps = [
            "1.  Open this PDF in your grading app. Pick your grading pen thickness. Any color works.",
            "2.  In every box, write the character shown at the left of the row. One sample per box.",
            "3.  Write quickly, like you do on an exam. Do not copy the box before it. Boxes should differ.",
            "4.  Letters may cross the gray lines. Stay inside the box. Gray text in a box is a guide only.",
            "5.  Rows marked optional can stay empty. Everything else is needed.",
            "6.  When done, export as PDF (not as an image) and save it next to this file.",
        ]
        y = top + 36
        for s in self.part.steps or steps:
            self._text(c, MX + 10, y, s, 9.5, TEXT)
            y += 14.5

    def _heading(self, c, sec, y):
        self._text(c, MX, y + 18, sec.title, 13, TEXT)
        if sec.note:
            lines = _wrap(sec.note, CONTENT_W, self.font, 8.5)
            for i, ln in enumerate(lines[:2]):
                self._text(c, MX, y + 31 + 10 * i, ln, 8.5, LABEL)

    def _row(self, c, row, y, sec, mpage):
        if isinstance(row[0], Line):
            self._line_row(c, row[0], y, mpage)
            return
        x = MX
        g0 = dict(geom(row[0].tall), xh=self.part.xh, cap=self.part.cap)
        for g in row:
            lw = g.label_w or sec.label_w
            self._group(c, g, x, y, lw, g0, mpage)
            x += lw + g.n * g.cell_w
        # row separator
        self._line(c, MX, y + g0["h"], MX + CONTENT_W, y + g0["h"], GRID, 0.4)

    def _group(self, c, g, x0, y0, lw, gm, mpage):
        base = y0 + gm["baseline"]
        # label: reference glyph and caption
        if g.band:
            self._example(c, g, x0, base, lw, gm)
        elif g.ref:
            self._text(c, x0 + lw / 2, base, g.ref, 20, LABEL, "center")
        cap_lines = _wrap(g.name, lw - 2, self.font, 6.5) if g.name else []
        # a sized example with a descender fills the space below the line, so its caption goes above
        top = base - g.band[1] - 3 if g.band and g.band[0] < -5 else base + 11
        for i, ln in enumerate(cap_lines[:2]):
            self._text(c, x0 + lw / 2, top + 7.5 * i, ln, 6.5, LABEL, "center")
        cells = []
        for i in range(g.n):
            cx = x0 + lw + i * g.cell_w
            c.setStrokeColor(GRID)
            c.setLineWidth(0.6)
            c.setDash([], 0)
            if g.band:
                c.setFillColor(BAND)
                c.rect(cx, PAGE_H - (base - g.band[0]), g.cell_w, g.band[1] - g.band[0], stroke=0, fill=1)
            c.rect(cx, PAGE_H - (y0 + gm["h"]), g.cell_w, gm["h"], stroke=1, fill=0)
            self._line(c, cx, base, cx + g.cell_w, base, GUIDE, 0.6)
            self._line(c, cx, base - gm["xh"], cx + g.cell_w, base - gm["xh"], GUIDE_SOFT, 0.5, ([2, 2], 0))
            self._line(c, cx, base - gm["cap"], cx + g.cell_w, base - gm["cap"], GUIDE_SOFT, 0.5, ([2, 2], 0))
            stub_info = None
            if g.stub:
                stub_info = self._stub(c, g, cx, base)
            cells.append({"i": i, "x": cx, "y": y0, "w": g.cell_w, "h": gm["h"], "stub": stub_info})
        mpage["rows"].append({
            "key": g.key, "ref": g.ref, "name": g.name, "kind": "tall" if g.tall else "normal",
            "optional": g.optional, "stub_mode": g.stub_mode, "stub_text": g.stub,
            "baseline_y": base, "xheight_y": base - gm["xh"], "cap_y": base - gm["cap"],
            **({"fit": {"low": g.band[0], "high": g.band[1], "width": g.fit_w}} if g.band else {}),
            "cells": cells})

    def _example(self, c, g, x0, base, lw, gm):
        """The reference glyph in the label column, drawn at the size and height to write it."""
        lo, hi = g.band
        ch = g.show or g.ref
        glyphs = self.outlines.getGlyphSet()
        pen = BoundsPen(glyphs)
        glyphs[self.outlines.getBestCmap()[ord(ch)]].draw(pen)
        left, bottom, right, top = pen.bounds
        upm = self.outlines["head"].unitsPerEm
        size = (g.fit_w / (right - left) if g.fit_w else (hi - lo) / (top - bottom)) * upm
        size = min(size, (lw - 3) / (right - left) * upm)
        k = size / upm
        if lo == 0:
            y = base + bottom * k                                   # ink bottom on the line
        else:
            y = base - (lo + hi) / 2 + (bottom + top) / 2 * k       # ink centered in the strip
        self._line(c, x0 + 2, base, x0 + lw, base, GUIDE_SOFT, 0.5)
        self._text(c, x0 + lw / 2 - (left + right) / 2 * k, y, ch, size, LABEL)

    def _stub(self, c, g, cx, base):
        size = self.part.stub_size if self.part.slug != "part1-letters-and-numbers" else 16
        w = pdfmetrics.stringWidth(g.stub, self.font, size)
        if g.stub_mode == "beside":
            x = cx + 8
            self._text(c, x, base, g.stub, size, STUB)
            return {"text": g.stub, "x": x, "right": x + w, "size": size, "baseline": base}
        x = cx + (g.cell_w - w) / 2
        self._text(c, x, base, g.stub, size, STUB)
        return {"text": g.stub, "x": x, "right": x + w, "size": size, "baseline": base}

    def _line_row(self, c, ln, y, mpage):
        h = line_height(self.part, ln)
        self._text(c, MX, y + 12, ln.text, 10.5, STUB)
        base = y + h - (46 if ln.tall else 22)  # stacked fractions need room below the bar
        self._line(c, MX, base, MX + CONTENT_W, base, GUIDE, 0.6)
        self._line(c, MX, base - self.part.xh, MX + CONTENT_W, base - self.part.xh, GUIDE_SOFT, 0.5, ([2, 2], 0))
        self._line(c, MX, y + h, MX + CONTENT_W, y + h, GRID, 0.4)
        mpage["rows"].append({"key": ln.key, "kind": "line", "text": ln.text, "tall": ln.tall,
                              "rect": {"x": MX, "y": y + 16, "w": CONTENT_W, "h": h - 16},
                              "baseline_y": base, "cells": []})


def build_all(out_dir, only=()):
    """only: slugs to build. Never rebuild a sheet that has already been filled in."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    font = find_unicode_font()
    results = []
    for part in parts():
        if only and part.slug not in only:
            continue
        pdf, n = Sheet(part, font, out_dir).build()
        results.append((pdf, n))
    return results


if __name__ == "__main__":
    import sys
    dest = sys.argv[1] if len(sys.argv) > 1 else "sheets"
    for pdf, n in build_all(dest, sys.argv[2:]):
        print(pdf, n, "pages")
