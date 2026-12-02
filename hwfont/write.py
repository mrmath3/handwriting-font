"""Write text into a PDF in the captured handwriting.

    python3 -m hwfont.write build/library.json "Good start! Check your signs." out.pdf

Every character picks one of its samples, never the one just used for that character, and gets a
small random change in size, tilt, height and spacing. Spacing follows the letters' real shapes.
From other code:

    hand = Hand.load("build/library.json", seed=7)
    hand.draw(canvas, "Where did the 3 come from?", x, y, cap=12, weight=0.7)
"""
import argparse
import json
import math
import random
from pathlib import Path

from reportlab.lib.colors import Color
from reportlab.pdfgen.canvas import FILL_NON_ZERO, Canvas

RED = (0.82, 0.07, 0.13)
NATIVE_PEN = 0.75   # width of the captured ink, in capture points
BAND = 2.0          # height of the slices used to fit neighboring letters together
OPERATORS = {"p_plus", "p_minus", "p_equals"}


class Hand:
    def __init__(self, library, seed=None):
        self.lib = library
        self.rng = random.Random(seed)
        self.xh, self.cap = library["x_height"], library["cap_height"]
        self.gap = 0.21 * self.xh
        self.table = {ch: key for key, g in library["glyphs"].items() for ch in g["chars"]}
        self.recent = {}
        self._profiles = {}

    @classmethod
    def load(cls, path, seed=None):
        return cls(json.loads(Path(path).read_text()), seed)

    def missing(self, text):
        return sorted({c for c in text if c not in self.table and c not in " \n"})

    def _pick(self, key):
        variants = self.lib["glyphs"][key]["variants"]
        recent = self.recent.setdefault(key, [])
        choices = [i for i in range(len(variants)) if i not in recent]
        i = self.rng.choice(choices)
        recent.append(i)
        del recent[:max(0, len(recent) - min(len(variants) - 1, 2))]
        return i, variants[i]

    def _profile(self, key, i):
        if (key, i) not in self._profiles:
            v = self.lib["glyphs"][key]["variants"][i]
            prof = {}
            for line in v["centers"]:
                for (ax, ay), (bx, by) in zip(line, line[1:] or line):
                    steps = int(max(abs(bx - ax), abs(by - ay))) + 1
                    for s in range(steps + 1):
                        x, y = ax + (bx - ax) * s / steps, ay + (by - ay) * s / steps
                        band = math.floor(y / BAND)
                        lo, hi = prof.get(band, (x, x))
                        prof[band] = (min(lo, x), max(hi, x))
            self._profiles[(key, i)] = prof
        return self._profiles[(key, i)]

    def _advance(self, prev, nxt):
        """Distance from one letter's left edge to the next's, from their actual shapes."""
        (pk, pi, pv), (nk, ni, _) = prev, nxt
        a, b = self._profile(pk, pi), self._profile(nk, ni)
        reach = [a[band][1] - b[other][0] for band in a for other in (band - 1, band, band + 1) if other in b]
        width = pv["width"]
        fit = max(reach) if reach else width * 0.8
        return min(max(fit, width * 0.55), width) + self.gap

    def layout(self, text):
        """Place one line of text. Returns (placed glyphs, total width) in capture points."""
        bad = self.missing(text)
        if bad:
            raise ValueError(f"no handwriting captured yet for: {' '.join(bad)}")
        placed, x, wobble, prev = [], 0.0, 0.0, None
        slope = math.tan(math.radians(self.rng.gauss(0, 0.3)))
        for ch in text:
            if ch == " ":
                if prev:
                    x += prev[2]["width"]
                x += 0.74 * self.xh * self.rng.uniform(0.85, 1.2)
                prev = None
                continue
            key = self.table[ch]
            i, v = self._pick(key)
            if prev:
                x += self._advance(prev, (key, i, v)) + self.rng.gauss(0, 0.25)
                if {key, prev[0]} & OPERATORS:
                    x += 0.15 * self.xh  # signs get a little air, so "+1" does not close up
            wobble = 0.8 * wobble + self.rng.gauss(0, 0.28)
            placed.append({"v": v, "x": x, "y": wobble + slope * x,
                           "scale": self.rng.gauss(1, 0.022), "angle": self.rng.gauss(0, 0.9)})
            prev = (key, i, v)
        return placed, x + (prev[2]["width"] if prev else 0)

    def draw(self, canvas, text, x, y, cap=12.0, weight=0.7, color=RED):
        """Draw one line with its baseline starting at (x, y). Returns its width in PDF points.

        cap is the height of a capital letter and weight the pen width, both in PDF points.
        """
        k = cap / self.cap
        placed, width = self.layout(text)
        ink = Color(*color)
        extra = max(0.0, weight - NATIVE_PEN * k)
        for g in placed:
            canvas.saveState()
            canvas.translate(x + g["x"] * k, y + g["y"] * k)
            canvas.rotate(g["angle"])
            canvas.scale(k * g["scale"], k * g["scale"])
            canvas.setFillColor(ink)
            canvas.setStrokeColor(ink)
            canvas.setLineWidth(extra / k)
            canvas.setLineCap(1)
            canvas.setLineJoin(1)
            for stroke in g["v"]["strokes"]:
                path = canvas.beginPath()
                for cmd in stroke:
                    if cmd[0] == "M":
                        path.moveTo(*cmd[1])
                    elif cmd[0] == "L":
                        path.lineTo(*cmd[1])
                    elif cmd[0] == "C":
                        path.curveTo(*cmd[1], *cmd[2], *cmd[3])
                    else:
                        path.close()
                canvas.drawPath(path, fill=1, stroke=1 if extra else 0, fillMode=FILL_NON_ZERO)
            canvas.restoreState()
        return width * k


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("library")
    ap.add_argument("text", help="use \\n between lines")
    ap.add_argument("out")
    ap.add_argument("--cap", type=float, default=12.0, help="capital letter height in points")
    ap.add_argument("--weight", type=float, default=0.7, help="pen width in points")
    ap.add_argument("--seed", type=int)
    a = ap.parse_args()
    hand = Hand.load(a.library, a.seed)
    c = Canvas(a.out, pagesize=(612, 792))
    y = 720.0
    for line in a.text.replace("\\n", "\n").split("\n"):
        hand.draw(c, line, 54, y, a.cap, a.weight)
        y -= a.cap * 2.2
    c.save()


if __name__ == "__main__":
    main()
