"""Write feedback into a PDF in the captured handwriting.

    python3 -m hwfont.write build/library.json 'Careful: $(x+h)^2 \\ne x^2+h^2$' out.pdf

Plain text is written as text. Text between dollar signs is math (see hwfont.mathlayout).
Every character picks one of its samples, never the one just used for that character, and gets a
small random change in size, tilt, height and spacing. From other code:

    hand = Hand.load("build/library.json", seed=7)
    hand.draw(canvas, "Where did the 3 come from?", x, y)
    hand.circle(canvas, (x0, y0, x1, y1))     # circle something on the page
"""
import argparse
import json
import math
import random
from pathlib import Path

from reportlab.lib.colors import Color
from reportlab.pdfgen.canvas import FILL_NON_ZERO, Canvas

from .shapes import Box, fit, join

RED = (0.82, 0.07, 0.13)
SIZE = 7.0          # default height of small letters, PDF points
WEIGHT = 0.8        # default pen width, PDF points
NATIVE_PEN = 0.75   # width of the captured ink, in capture points
OPERATORS = {"p_plus", "p_minus", "p_equals"}
# keyboards type look-alikes of captured symbols: Option+J on a Mac gives U+2206, not the Greek capital delta
ALIASES = {"\u2206": "\u0394", "\u25b3": "\u0394", "\u2219": "\u22c5", "\u2022": "\u22c5", "\u2211": "\u03a3", "\u00b5": "\u03bc"}


class Hand:
    def __init__(self, library, seed=None):
        self.lib = library
        self.rng = random.Random(seed)
        self.xh = library["x_height"]
        self.axis = library.get("axis", 0.55 * self.xh)
        self.gap = 0.19 * self.xh
        self.space = library.get("space", 0.9) * self.xh
        self.table = {ch: key for key, g in library["glyphs"].items() for ch in g["chars"]}
        for typed, captured in ALIASES.items():
            if captured in self.table:
                self.table.setdefault(typed, self.table[captured])
        self.recent = {}

    @classmethod
    def load(cls, path, seed=None):
        return cls(json.loads(Path(path).read_text()), seed)

    def has(self, key):
        return key in self.lib["glyphs"]

    def variant(self, key):
        """A random sample of a symbol, avoiding the ones just used."""
        if key not in self.lib["glyphs"]:
            raise ValueError(f"no handwriting captured yet for: {key}")
        variants = self.lib["glyphs"][key]["variants"]
        recent = self.recent.setdefault(key, [])
        i = self.rng.choice([i for i in range(len(variants)) if i not in recent])
        recent.append(i)
        del recent[:max(0, len(recent) - min(len(variants) - 1, 2))]
        return variants[i]

    def glyph(self, key):
        v = self.variant(key)
        box = Box.from_variant(v, key).jittered(self.rng.gauss(1, 0.022), self.rng.gauss(0, 0.9))
        if "lead" in v:
            box.lead = v["lead"]
        return box

    def missing(self, text):
        return sorted({c for c in text if c not in self.table and not c.isspace()})

    def text(self, text):
        """Lay out one run of plain text."""
        bad = self.missing(text)
        if bad:
            raise ValueError(f"no handwriting captured yet for: {' '.join(bad)}")
        parts, x, prev = [], 0.0, None
        for ch in text:
            if ch.isspace():
                if prev:
                    x += prev.width
                    prev = None
                x += self.space * self.rng.uniform(0.82, 1.2)
                continue
            box = self.glyph(self.table[ch])
            if prev:
                x += fit(prev, box) + self.gap + self.rng.gauss(0, 0.25)
                if {box.key, prev.key} & OPERATORS:
                    x += 0.15 * self.xh  # signs get a little air, so "+1" does not close up
                if box.key in ("p_colon", "p_semicolon", "p_question", "p_exclaim"):
                    x += 0.12 * self.xh
            parts.append(box.moved(x, 0))
            prev = box
        out = join(parts)
        out.width = x + (prev.width if prev else 0)
        return out

    def compose(self, text):
        """Lay out a line that may mix plain text and $math$. Returns a Box."""
        from .mathlayout import math_box

        pieces = text.split("$")
        if len(pieces) % 2 == 0:
            raise ValueError("unmatched $ in text")
        parts, x = [], 0.0
        for i, piece in enumerate(pieces):
            is_math = i % 2 == 1
            core = piece if is_math else piece.strip(" ")
            spaces_before = 0 if is_math else len(piece) - len(piece.lstrip(" "))
            x += self.space * spaces_before
            if not core:
                continue
            box = math_box(self, core) if is_math else self.text(core)
            parts.append(box.moved(x, 0))
            x += box.width
            spaces_after = 0 if is_math else len(piece) - len(piece.rstrip(" "))
            x += self.space * spaces_after if spaces_after else self.gap * 1.5
        out = self._settle(join(parts))
        return out

    def _settle(self, box):
        """Let the line drift slightly, the way a hand does."""
        slope = math.tan(math.radians(self.rng.gauss(0, 0.3)))
        phase, wave = self.rng.uniform(0, 6.3), self.rng.uniform(0.35, 0.75)

        def f(x, y):
            return (x, y + slope * x + wave * math.sin(x / (4.5 * self.xh) + phase))
        out = box.map(f)
        out.width = box.width
        return out

    def draw_box(self, canvas, box, x, y, size=SIZE, weight=WEIGHT, color=RED):
        """Draw a Box with its baseline origin at (x, y). size is the small-letter height in points."""
        k = size / self.xh
        ink = Color(*color)
        extra = max(0.0, weight - NATIVE_PEN * k)
        canvas.saveState()
        canvas.setFillColor(ink)
        canvas.setStrokeColor(ink)
        canvas.setLineWidth(extra)
        canvas.setLineCap(1)
        canvas.setLineJoin(1)
        for stroke in box.strokes:
            path = canvas.beginPath()
            for cmd in stroke:
                pts = [v for p in cmd[1:] for v in (x + p[0] * k, y + p[1] * k)]
                if cmd[0] == "M":
                    path.moveTo(*pts)
                elif cmd[0] == "L":
                    path.lineTo(*pts)
                elif cmd[0] == "C":
                    path.curveTo(*pts)
                else:
                    path.close()
            canvas.drawPath(path, fill=1, stroke=1 if extra else 0, fillMode=FILL_NON_ZERO)
        canvas.restoreState()
        return box.width * k

    def draw(self, canvas, text, x, y, size=SIZE, weight=WEIGHT, color=RED):
        """Write one line starting at (x, y). Returns its width in PDF points."""
        return self.draw_box(canvas, self.compose(text), x, y, size, weight, color)

    def measure(self, box, size=SIZE):
        """(width, ascent, descent) in PDF points."""
        k = size / self.xh
        return box.width * k, box.asc * k, box.desc * k

    # --- marks placed around things already on the page ---
    def _stretch(self, key, x0, y0, x1, y1):
        box = Box.from_variant(self.variant(key), key)
        w, low, h = box.width or 1.0, -box.desc, box.height or 1.0
        return box.map(lambda x, y: (x0 + x * (x1 - x0) / w, y0 + (y - low) * (y1 - y0) / h))

    def circle(self, canvas, rect, size=SIZE, weight=WEIGHT, color=RED):
        """Circle the rectangle (x0, y0, x1, y1), given in PDF points."""
        k = size / self.xh
        x0, y0, x1, y1 = (v / k for v in rect)
        pad_x, pad_y = 0.3 * (y1 - y0) + 0.25 * self.xh, 0.22 * (y1 - y0) + 0.25 * self.xh
        x0, y0, x1, y1 = x0 - pad_x, y0 - pad_y, x1 + pad_x, y1 + pad_y
        shapes = [s for s in ("mk_circle_s", "mk_circle_m", "mk_circle_l") if self.has(s)]

        def aspect(key):
            v = self.lib["glyphs"][key]["variants"][0]
            return v["width"] / (v["top"] - v["bottom"])
        target = (x1 - x0) / (y1 - y0)
        key = min(shapes, key=lambda s: abs(math.log(aspect(s) / target)))
        self.draw_box(canvas, self._stretch(key, x0, y0, x1, y1), 0, 0, size, weight, color)

    def underline(self, canvas, x0, x1, y, size=SIZE, weight=WEIGHT, color=RED):
        k = size / self.xh
        self.draw_box(canvas, self._stretch("mk_underline", x0 / k, y / k - 0.16 * self.xh, x1 / k, y / k),
                      0, 0, size, weight, color)

    def mark(self, canvas, kind, x, y, size=SIZE, weight=WEIGHT, color=RED):
        """kind is "check" or "cross"."""
        self.draw_box(canvas, self.glyph(f"mk_{kind}"), x, y, size, weight, color)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("library")
    ap.add_argument("text", help="put math between dollar signs; a real newline starts a new line")
    ap.add_argument("out")
    ap.add_argument("--size", type=float, default=SIZE, help="small-letter height in points")
    ap.add_argument("--weight", type=float, default=WEIGHT, help="pen width in points")
    ap.add_argument("--seed", type=int)
    a = ap.parse_args()
    hand = Hand.load(a.library, a.seed)
    c = Canvas(a.out, pagesize=(612, 792))
    y = 720.0
    for line in a.text.split("\n"):
        box = hand.compose(line)
        _, asc, desc = hand.measure(box, a.size)
        y -= max(asc - 2.5 * a.size, 0)
        hand.draw_box(c, box, 54, y, a.size, a.weight)
        y -= max(desc, a.size) + 2.8 * a.size
    c.save()


if __name__ == "__main__":
    main()
