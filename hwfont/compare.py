"""A blind test: each whole line you wrote, beside the same line made by the library.

    python3 -m hwfont.compare build/library.json FILLED.pdf MANIFEST.json build/blind-test.pdf

The two versions of each line appear as A and B in random order; the last page is the answer key.
"""
import argparse
import random
import re
import statistics

from reportlab.lib.colors import Color
from reportlab.pdfgen.canvas import Canvas

from .calibrate import X_LETTERS, observe
from .shapes import Box
from .strokes import bounds, collect_lines
from .write import SIZE, WEIGHT, Hand

# the sheet's gray prompts, written the way feedback text is written
AS_TEXT = {
    "line_05": r"Careful: $(x+h)^2$ is not $x^2+h^2$",
    "line_06": r"Units?   $5$ cm²",
    "line_09": r"$f(x)=3x^2-5x+1$",
    "line_10": r"$f'(x)=6x-5$     $g(t)=\sin t+\cos t$",
    "line_11": r"$\int (2x+1) dx = x^2+x+C$",
    "line_12": r"$e^x$     $\ln x$     $\pi/2$     $\theta=30°$",
    "line_13": r"$\sqrt{x+4} \ge 0$     $|x-3|<2$     $\sqrt[3]{8}=2$",
    "line_14": r"$\frac{x^2-4}{x-2}$",
    "line_15": r"$x=\frac{-b\pm\sqrt{b^2-4ac}}{2a}$",
    "line_16": r"$\lim_{x \to 2} \frac{x^2-4}{x-2}=4$",
}


def real_box(line):
    left = min(bounds(s)[0] for s in line["strokes"])
    box = Box(line["strokes"], line["centers"])
    return box.map(lambda x, y: (x - left, y))


def build(library, filled, manifest, out, size=SIZE, weight=WEIGHT, seed=4):
    lines = [l for l in collect_lines(filled, manifest) if l["strokes"]]
    seen, _ = observe(lines)
    context = statistics.median(t - b for ch in X_LETTERS for b, t in seen.get(ch, []))
    hand, rng = Hand.load(library, seed), random.Random(seed)
    c = Canvas(out, pagesize=(612, 792))
    c.setTitle("Which one is real?")
    gray = Color(0.35, 0.35, 0.35)
    y, answers, number = 756.0, [], 0
    for line in lines:
        text = re.sub(" {3,}", "  ", AS_TEXT.get(line["key"], line["text"]))
        mine = real_box(line)
        made = hand.compose(text)
        # the real line is drawn at the scale that gives it the same small-letter height
        pair = [("real", mine, size * hand.xh / context), ("made", made, size)]
        rng.shuffle(pair)
        heights = [(b.asc * s / hand.xh, b.desc * s / hand.xh) for _, b, s in pair]
        need = sum(max(a, 2 * size) + max(d, size) + 9 for a, d in heights) + 16
        if y - need < 40:
            c.showPage()
            y = 756.0
        number += 1
        c.setFont("Helvetica", 9)
        c.setFillColor(gray)
        c.drawString(40, y, f"{number}.")
        for letter, (kind, box, s), (asc, desc) in zip("AB", pair, heights):
            y -= max(asc, 2 * size) + 4
            c.setFont("Helvetica", 9)
            c.setFillColor(gray)
            c.drawString(56, y, letter)
            hand.draw_box(c, box, 78, y, s, weight)
            y -= max(desc, size) + 5
        answers.append(f"{number}: {'A' if pair[0][0] == 'real' else 'B'}")
        y -= 8
        c.setStrokeColor(Color(0.85, 0.85, 0.85))
        c.line(40, y + 4, 572, y + 4)
        y -= 8
    c.showPage()
    c.setFont("Helvetica", 11)
    c.drawString(54, 740, "Answer key: which letter was really handwritten")
    for i, a in enumerate(answers):
        c.drawString(54, 714 - 18 * i, a)
    c.save()
    return number


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("library")
    ap.add_argument("filled")
    ap.add_argument("manifest")
    ap.add_argument("out")
    a = ap.parse_args()
    print(build(a.library, a.filled, a.manifest, a.out), "pairs")


if __name__ == "__main__":
    main()
