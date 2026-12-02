"""Library, font and writer, on made-up strokes (no real handwriting in the repo)."""
import json
import tempfile
import unittest
from pathlib import Path

from fontTools.ttLib import TTFont
from reportlab.pdfgen.canvas import Canvas

from hwfont import font, library, strokes
from hwfont.write import Hand


def sample(key, ref, i, bottom=1.0, height=15.0):
    x, y, w = 10.0 + i, bottom, 6.0 + i * 0.3
    path = [("M", (x, y)), ("L", (x + w, y)), ("C", (x + w, y + 3), (x + w, y + 6), (x + w, y + height)),
            ("L", (x, y + height)), ("Z",)]
    return {"key": key, "ref": ref, "i": i, "strokes": [path],
            "centers": [[(x, y), (x + w, y + height / 2), (x, y + height)]], "bbox": [x, y, x + w, y + height]}


def make_library():
    samples = [sample("lc_a", "a", i) for i in range(8)]
    samples += [sample("lc_g", "g", i, bottom=-11, height=29) for i in range(6)]
    samples += [sample("p_minus", "-", i, bottom=8, height=1) for i in range(3)]
    return library.normalize(samples)


class Parsing(unittest.TestCase):
    def test_clip_is_dropped_and_curves_kept(self):
        stream = "q Q q 0 0 9 9 re W n /Cs3 cs 0 0 0 sc 1 1 m 2 2 l 3 3 4 4 5 5 c h f Q"
        path = strokes._parse(stream, lambda x, y: (x, y))
        self.assertEqual([c[0] for c in path], ["M", "L", "C", "Z"])


class FontAndWriter(unittest.TestCase):
    def test_letters_sit_on_the_line(self):
        lib = make_library()
        for v in lib["glyphs"]["lc_a"]["variants"]:
            self.assertAlmostEqual(v["bottom"], 0, places=1)
        self.assertLess(lib["glyphs"]["lc_g"]["variants"][0]["bottom"], -8)

    def test_font_has_rotation_and_alternates(self):
        with tempfile.TemporaryDirectory() as td:
            lib = Path(td) / "lib.json"
            lib.write_text(json.dumps(make_library()))
            for weight in (1.5, 0):
                out = Path(td) / "f.ttf"
                info = font.build(lib, out, "Test Hand", weight)
                f = TTFont(out)
                self.assertEqual(info["samples"], 17)
                self.assertIn("GSUB", f)
                cmap = f.getBestCmap()
                self.assertEqual(cmap[ord("a")], "lc_a.s0")
                self.assertEqual(cmap[0x2212], "p_minus.s0")
                self.assertIn(font.PUA + 16, cmap)

    def test_writer_never_repeats_back_to_back_and_refuses_unknown_text(self):
        with tempfile.TemporaryDirectory() as td:
            hand = Hand(make_library(), seed=1)
            placed, width = hand.layout("aaaaaaaaaaaaaaaaaaaa")
            self.assertTrue(all(a["v"] is not b["v"] for a, b in zip(placed, placed[1:])))
            self.assertGreater(width, 0)
            with self.assertRaises(ValueError):
                hand.layout("z")
            c = Canvas(str(Path(td) / "o.pdf"))
            hand.draw(c, "aga - ga", 20, 20)
            c.save()


if __name__ == "__main__":
    unittest.main()
