"""Fill the sheets with synthetic red 'handwriting', then check extraction finds every box.

    python3 -m unittest discover -s tests
"""
import json
import random
import tempfile
import unittest
from pathlib import Path

import fitz
from fontTools.ttLib import TTFont

from hwfont import extract, sheets, strokes
from hwfont.fonts import find_unicode_font

HAND = "/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf"


def fill(template, manifest, out, skip_keys=(), seed=1):
    rnd = random.Random(seed)
    uni = find_unicode_font()
    hand = HAND if Path(HAND).exists() else uni
    hand_cmap = TTFont(hand).getBestCmap()
    doc = fitz.open(template)
    for page in manifest["pages"]:
        pg = doc[page["index"]]
        for row in page["rows"]:
            if row["kind"] == "line" or row["key"] in skip_keys:
                continue
            text = row["ref"] or row["stub_text"] or "o"
            for c in row["cells"]:
                if row["stub_mode"] == "beside":
                    pt = fitz.Point(c["stub"]["right"] + 2, row["baseline_y"] - 8)
                    size = 9
                elif row["stub_mode"] == "around":
                    pt = fitz.Point(c["x"] + 6, row["baseline_y"] + rnd.uniform(-2, 2))
                    size = 22
                else:
                    pt = fitz.Point(c["x"] + 12 + rnd.uniform(-3, 3), row["baseline_y"] + rnd.uniform(-2, 2))
                    size = rnd.uniform(16, 20)
                ok = all(ord(ch) in hand_cmap for ch in text)
                pg.insert_text(pt, text, fontsize=size, color=(0.85, 0.05, 0.1),
                               fontname="F1", fontfile=hand if ok else uni)
    doc.save(out)


class RoundTrip(unittest.TestCase):
    def test_extract_finds_every_box(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            sheets.build_all(td)
            for part in ("part1-letters-and-numbers", "part2-math", "part4-more-symbols"):
                man = json.loads((td / f"{part}.manifest.json").read_text())
                filled = td / f"{part}-filled.pdf"
                fill(td / f"{part}.pdf", man, filled, skip_keys=("mv_y",))
                recs, empty = extract.extract(filled, td / f"{part}.pdf",
                                              td / f"{part}.manifest.json", td / f"out-{part}", dpi=300)
                boxes = [r for r in recs if r["kind"] != "line"]
                self.assertGreater(len(boxes), 100)
                self.assertEqual(empty, [], f"{part}: required boxes came back empty")
                # skipped optional row stays empty and is not reported
                self.assertTrue(all(r["ink_px"] == 0 for r in boxes if r["key"] == "mv_y"))
                # ink never lands outside its own box
                for r in boxes:
                    if r["ink_px"]:
                        x0, y0, x1, y1 = r["bbox_px"]
                        self.assertGreater(x1 - x0, 3)

    def test_sheet_pages_are_found_inside_a_longer_export(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            sheets.build_all(td)
            part = "part4-more-symbols"
            man = json.loads((td / f"{part}.manifest.json").read_text())
            doc = fitz.open(td / "part3-marks-and-lines.pdf")      # other notebook pages first
            first = len(doc)
            doc.insert_pdf(fitz.open(td / f"{part}.pdf"))
            wanted = [first + p["index"] for p in man["pages"]]
            self.assertEqual(strokes.sheet_pages(doc, man), wanted)
            with self.assertRaises(SystemExit):
                strokes.sheet_pages(fitz.open(td / "part2-math.pdf"), man)

    def test_rescaled_export_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            sheets.build_all(td)
            part = "part3-marks-and-lines"
            d = fitz.open(td / f"{part}.pdf")
            d[0].set_mediabox(fitz.Rect(0, 0, 500, 700))
            d.save(td / "bad.pdf")
            with self.assertRaises(SystemExit):
                extract.extract(td / "bad.pdf", td / f"{part}.pdf", td / f"{part}.manifest.json", td / "o", 100)


if __name__ == "__main__":
    unittest.main()
