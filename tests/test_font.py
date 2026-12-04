"""Library, layout, font and writer on made-up strokes for every box on the sheets.

No real handwriting is stored in the repository.
"""
import json
import tempfile
import unittest
from pathlib import Path

from fontTools.ttLib import TTFont
from reportlab.pdfgen.canvas import Canvas

from hwfont import font, library, mathlayout, strokes
from hwfont.inventory import Line, parts
from hwfont.write import Hand


def sample(g, i):
    bottom, height, w = 1.0, 15.0, 6.0 + i * 0.3
    if g.key.startswith("sup_"):
        bottom, height = 15.0, 8.0
    elif g.key.startswith("sub_"):
        bottom, height = -4.0, 7.0
    elif g.tall:
        bottom, height = 0.0, 55.0
    elif g.key.startswith("uc_"):
        height = 28.0
    elif g.key == "p_minus":
        bottom, height = 8.0, 1.0
    x, y = 24.0, bottom
    path = [("M", (x, y)), ("L", (x + w, y)), ("C", (x + w, y + 1), (x + w, y + 2), (x + w, y + height)),
            ("L", (x, y + height)), ("Z",)]
    stub = [x + 4, x + 22, 29] if g.stub else None
    fit = {"low": g.band[0], "high": g.band[1], "width": g.fit_w} if g.band else None
    return {"fit": fit, "key": g.key, "ref": g.ref, "i": i, "strokes": [path], "stub": stub,
            "centers": [[(x, y), (x, y + height), (x + w, y + height)]], "bbox": [x, y, x + w, y + height]}


def make_library():
    groups = [g for p in parts() for s in p.sections for g in s.items if not isinstance(g, Line)]
    return library.normalize([sample(g, i) for g in groups for i in range(g.n)])


LIB = make_library()


class Parsing(unittest.TestCase):
    def test_clip_is_dropped_and_curves_kept(self):
        stream = "q Q q 0 0 9 9 re W n /Cs3 cs 0 0 0 sc 1 1 m 2 2 l 3 3 4 4 5 5 c h f Q"
        path = strokes._parse(stream, lambda x, y: (x, y))
        self.assertEqual([c[0] for c in path], ["M", "L", "C", "Z"])

    def test_math_tree(self):
        tree = mathlayout.parse(r"\frac{x^2}{2} + \sin t")
        self.assertEqual([n[0] for n in tree], ["frac", "char", "func", "char"])
        with self.assertRaises(ValueError):
            mathlayout.parse(r"\nonsense")


class Fit(unittest.TestCase):
    def test_symbols_come_out_at_the_size_their_sheet_declares(self):
        def group(low, high, width=0, bottom=7.0, height=16.0, w=20.0):
            return [{"key": "o_new", "ref": "∩", "i": i, "strokes": [], "centers": [], "stub": None,
                     "fit": {"low": low, "high": high, "width": width},
                     "bbox": [10, bottom + i, 10 + w, bottom + i + height]} for i in range(3)]
        sits = library.normalize(group(0, 22))["glyphs"]["o_new"]
        self.assertEqual(sits["chars"], ["∩"])
        mid = sits["variants"][1]
        self.assertAlmostEqual(mid["bottom"], 0, places=2)
        self.assertAlmostEqual(mid["top"], 22, places=2)
        centered = library.normalize(group(-11, 15, bottom=2.0, height=20.0))["glyphs"]["o_new"]["variants"][1]
        self.assertAlmostEqual((centered["bottom"] + centered["top"]) / 2, 2, places=2)
        flat = library.normalize(group(6, 18, width=25, height=8.0))["glyphs"]["o_new"]["variants"][1]
        self.assertAlmostEqual(flat["width"], 25, places=2)
        tuned = library.normalize(group(0, 22), tuning={"scale": {"o_new": 1.0}})["glyphs"]["o_new"]["variants"][1]
        self.assertAlmostEqual(tuned["top"] - tuned["bottom"], 16, places=2)

    def test_every_new_symbol_can_be_typed(self):
        hand = Hand(LIB, seed=3)
        self.assertEqual(hand.missing("∠≅⊥∥∘∩∈∉⊂⊆∅ℝℤℚℕ∀∃¬∧∨∵≡∝←↔⇔↦↗↘↖↙αβγελμρστφω$ℓ″^…☆☺⌊⌋⌈⌉⟨⟩₋₊ₓᵇᵐʳᵘ∼⟹‖µ"), [])


class Layout(unittest.TestCase):
    def test_every_construct_lays_out_and_draws(self):
        hand = Hand(LIB, seed=2)
        cases = [r"x^2+x_1", r"\frac{x^2-4}{x-2}", r"\sqrt{x+4} \ge 0", r"\sqrt[3]{8}=2", r"|x-3|<2",
                 r"\int_0^1 (2x+1) dx", r"\lim_{x \to 2} f'(x)", r"(\frac{1}{2})^3", r"e^{-x^2} \cdot 3*4",
                 r"\pi \theta \Delta \Sigma \infty \delta \pm \div \ne \approx \le \implies \cup", "x² − 1"]
        with tempfile.TemporaryDirectory() as td:
            c = Canvas(str(Path(td) / "o.pdf"))
            for src in cases:
                self.assertGreater(hand.draw(c, f"See ${src}$ here.", 20, 200), 0, src)
            hand.circle(c, (10, 10, 60, 20))
            hand.underline(c, 10, 60, 8)
            hand.mark(c, "check", 5, 5)
            c.save()

    def test_fraction_is_taller_than_a_line_and_variables_differ_from_letters(self):
        hand = Hand(LIB, seed=2)
        self.assertGreater(hand.compose(r"$\frac{1}{2}$").height, 2 * hand.compose("12").height * 0.7)
        self.assertEqual(mathlayout.layout(hand, ("char", "x")).key, "mv_x")
        self.assertEqual(hand.text("x").width > 0, True)

    def test_unknown_text_is_refused_and_samples_rotate(self):
        hand = Hand(LIB, seed=1)
        with self.assertRaises(ValueError):
            hand.compose("umbrella ☂")
        picks = [id(hand.variant("lc_a")) for _ in range(30)]
        self.assertTrue(all(a != b for a, b in zip(picks, picks[1:])))


class Font(unittest.TestCase):
    def test_letters_sit_on_the_line(self):
        for v in LIB["glyphs"]["lc_a"]["variants"]:
            self.assertAlmostEqual(v["bottom"], 0, places=1)

    def test_font_has_rotation_math_and_alternates(self):
        with tempfile.TemporaryDirectory() as td:
            lib = Path(td) / "lib.json"
            lib.write_text(json.dumps(LIB))
            for weight in (1.75, 0):
                out = Path(td) / "f.ttf"
                info = font.build(lib, out, "Test Hand", weight)
                f = TTFont(out)
                self.assertIn("GSUB", f)
                cmap = f.getBestCmap()
                self.assertEqual(cmap[ord("a")], "lc_a.s0")
                self.assertEqual(cmap[ord("²")], "sup_2.s0")
                self.assertEqual(cmap[0x1D465], "mv_x.s0")
                self.assertIn(font.PUA + info["samples"] - 1, cmap)


if __name__ == "__main__":
    unittest.main()
