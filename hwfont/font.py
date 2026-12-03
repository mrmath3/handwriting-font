"""Compile the glyph library into a TrueType font whose letters rotate through their samples.

    python3 -m hwfont.font build/library.json build/MyHand.ttf [--name "My Hand"] [--weight 1.75]

Each character gets STATES copies, one per position in a repeating cycle. A `calt` rule moves each
glyph to the state after the one before it, so neighboring repeats of a letter use different samples.
Every sample also has its own code point from U+E000 for software that cannot apply `calt`.
--weight is the pen width in capture points; 0 keeps the original ink with its pressure changes.
"""
import argparse
import json
import math
import zlib
from pathlib import Path

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen

UPM = 1000
XH_UNITS = 330        # height of small letters in font units
STATES = 8
PUA = 0xE000


def simplify(points, tol=0.1):
    """Ramer-Douglas-Peucker thinning of a pen centerline."""
    if len(points) < 3:
        return points
    (ax, ay), (bx, by) = points[0], points[-1]
    length = math.hypot(bx - ax, by - ay)
    best, at = 0.0, 0
    for i, (px, py) in enumerate(points[1:-1], 1):
        d = abs((bx - ax) * (ay - py) - (ax - px) * (by - ay)) / length if length > 1e-6 \
            else math.hypot(px - ax, py - ay)
        if d > best:
            best, at = d, i
    if best <= tol:
        return [points[0], points[-1]]
    return simplify(points[:at + 1], tol)[:-1] + simplify(points[at:], tol)


def capsule(a, b, r):
    """A segment drawn with a round pen. Always wound the same way, so overlaps merge."""
    angle = math.atan2(b[1] - a[1], b[0] - a[0])
    pts = []
    for center, start in ((b, angle - math.pi / 2), (a, angle + math.pi / 2)):
        for s in range(5):
            t = start + math.pi * s / 4
            pts.append((center[0] + r * math.cos(t), center[1] + r * math.sin(t)))
    return pts


def outline(variant, units, shift, weight):
    pen = TTGlyphPen(None)

    def f(p):
        return (round((p[0] + shift) * units), round(p[1] * units))
    if weight:
        for line in variant["centers"]:
            line = simplify(line)
            for a, b in zip(line, line[1:] or line):
                pts = [f(p) for p in capsule(a, b, weight / 2)]
                pen.moveTo(pts[0])
                for p in pts[1:]:
                    pen.lineTo(p)
                pen.closePath()
    else:
        quad = Cu2QuPen(pen, max_err=1.0)
        for stroke in variant["strokes"]:
            is_open = False
            for cmd in stroke:
                if cmd[0] == "M":
                    if is_open:
                        quad.closePath()
                    quad.moveTo(f(cmd[1]))
                    is_open = True
                elif cmd[0] == "L":
                    quad.lineTo(f(cmd[1]))
                elif cmd[0] == "C":
                    quad.curveTo(*map(f, cmd[1:]))
                elif is_open:
                    quad.closePath()
                    is_open = False
            if is_open:
                quad.closePath()
    return pen.glyph()


def state_variant(key, state, n):
    """Which sample a character shows in a given state; each character starts and steps differently."""
    seed = zlib.crc32(key.encode())
    step = 1 if (seed >> 8) % 2 else n - 1
    return (seed + state * step) % n


def build(library, out, name="My Hand", weight=1.75):
    lib = json.loads(Path(library).read_text())
    units = XH_UNITS / lib["x_height"]
    gap = 0.19 * lib["x_height"]
    shift = (gap + weight) / 2
    space = lib.get("space", 0.9) * lib["x_height"]

    order, glyphs, metrics, cmap = [".notdef"], {}, {".notdef": (500, 0)}, {}
    glyphs[".notdef"] = TTGlyphPen(None).glyph()
    keys = sorted(lib["glyphs"])
    pua = PUA
    for key in keys:
        for i, v in enumerate(lib["glyphs"][key]["variants"]):
            g = f"{key}.v{i}"
            order.append(g)
            lead = max(v.get("lead", 0), 0) if key.startswith(("sup_", "sub_")) else 0
            glyphs[g] = outline(v, units, shift + lead, weight)
            # a typed root sign lets the next character sit under its bar
            under_bar = key == "root_s" and v.get("stub") and v["stub"][0] > 0
            advance = v["stub"][0] if under_bar else v["width"] + lead + 2 * shift
            metrics[g] = (round(advance * units), 0)
            cmap[pua] = g
            pua += 1
    states = [[] for _ in range(STATES)]
    typed = [k for k in keys if lib["glyphs"][k]["chars"]]
    for key in typed + ["space"]:
        for s in range(STATES):
            g = f"{key}.s{s}"
            order.append(g)
            states[s].append(g)
            pen = TTGlyphPen(dict.fromkeys(order))
            if key == "space":
                metrics[g] = (round(space * (0.85 + 0.05 * ((s * 3) % STATES)) * units), 0)
            else:
                n = len(lib["glyphs"][key]["variants"])
                base = f"{key}.v{state_variant(key, s, n)}"
                pen.addComponent(base, (1, 0, 0, 1, 0, 0))
                metrics[g] = metrics[base]
            glyphs[g] = pen.glyph()
        if key == "space":
            cmap[32] = cmap[160] = "space.s0"
        else:
            for ch in lib["glyphs"][key]["chars"]:
                cmap[ord(ch)] = f"{key}.s0"

    tops = [v["top"] for g in lib["glyphs"].values() for v in g["variants"]]
    bottoms = [v["bottom"] for g in lib["glyphs"].values() for v in g["variants"]]
    # line spacing follows ordinary letters; tall signs such as the integral may reach past it
    ascent = min(round((max(tops) + weight) * units), 1000)
    descent = max(round((min(bottoms) - weight) * units), -450)

    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyphs)
    table = fb.font["glyf"]
    for g in order:
        table[g].recalcBounds(table)
        metrics[g] = (metrics[g][0], getattr(table[g], "xMin", 0))
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=ascent, descent=descent)
    fb.setupNameTable({"familyName": name, "styleName": "Regular", "fullName": name,
                       "psName": name.replace(" ", "") + "-Regular", "uniqueFontIdentifier": name,
                       "version": "Version 0.1"})
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-300, sTypoLineGap=100,
                usWinAscent=ascent, usWinDescent=-descent,
                sxHeight=XH_UNITS, sCapHeight=round(lib["cap_height"] * units))
    fb.setupPost()

    fea = [f"@S{s} = [{' '.join(states[s])}];" for s in range(STATES)]
    fea += ["feature calt {", "  lookup rotate {"]
    fea += [f"    sub @S{s} @S0' by @S{s + 1};" for s in range(STATES - 1)]
    fea += ["  } rotate;", "} calt;"]
    addOpenTypeFeaturesFromString(fb.font, "\n".join(fea))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    fb.save(out)
    return {"glyphs": len(order), "samples": pua - PUA}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("library")
    ap.add_argument("out")
    ap.add_argument("--name", default="My Hand")
    ap.add_argument("--weight", type=float, default=1.75)
    a = ap.parse_args()
    print(build(a.library, a.out, a.name, a.weight))


if __name__ == "__main__":
    main()
