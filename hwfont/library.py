"""Build the glyph library: every captured sample, normalized to a shared baseline.

    python3 -m hwfont.library build/library.json FILLED.pdf:MANIFEST.json [more pairs...]

Units stay in capture points, x measured from the sample's left ink edge, y up from the baseline.
"""
import json
import statistics
import sys
from pathlib import Path

from .strokes import collect

DESCENDERS = {"lc_g", "lc_p", "lc_q", "lc_y"}
BASELINE_KEEP = 0.35      # how much of each sample's own wobble above/below the line to keep
DIGIT_SCALE = 0.93        # digits written alone in boxes come out slightly large
_CHAR_ALIASES = {"p_apostrophe": ["’", "‘"], "p_dquote": ["“", "”"],
                 "p_minus": ["−", "–"]}


def chars_for(key, ref):
    """Which text characters a group of samples stands for."""
    if key.startswith(("lc_", "uc_", "dg_", "p_")):
        return [ref] + _CHAR_ALIASES.get(key, [])
    return []  # math, marks and exponents need the layout engine


def _transform(sample, scale, dy):
    x0 = sample["bbox"][0]

    def f(p):
        return [round((p[0] - x0) * scale, 3), round(p[1] * scale + dy, 3)]
    strokes = [[[c[0], *map(f, c[1:])] for c in s] for s in sample["strokes"]]
    centers = [[f(p) for p in line] for line in sample["centers"]]
    b = sample["bbox"]
    return {"strokes": strokes, "centers": centers, "width": round((b[2] - x0) * scale, 3),
            "bottom": round(b[1] * scale + dy, 3), "top": round(b[3] * scale + dy, 3)}


def normalize(samples):
    by_key = {}
    for s in samples:
        by_key.setdefault(s["key"], []).append(s)

    def med(keys, i):
        vals = [s["bbox"][i] for k in keys for s in by_key.get(k, [])]
        return statistics.median(vals) if vals else None

    x_keys = [f"lc_{c}" for c in "acemnorsuvwxz"]
    float_y = med(x_keys, 1) or 0.0                       # how far letters hover above the line
    x_top = (med(x_keys, 3) or 15.0) - float_y            # x-height once sitting on the line
    cap_keys = [f"uc_{c}" for c in "ABDEFHIKLMNPRT"]
    cap = (med(cap_keys, 3) or 29.0) - float_y

    glyphs = {}
    for key, group in by_key.items():
        chars = chars_for(key, group[0]["ref"])
        if not chars:
            continue
        sits = key.startswith(("lc_", "uc_", "dg_")) and key not in DESCENDERS | {"lc_j"}
        sits = sits or key in ("p_period", "p_exclaim", "p_question")
        scale = DIGIT_SCALE if key.startswith("dg_") else 1.0
        group_bottom, group_top = med([key], 1), med([key], 3)
        variants = []
        for s in sorted(group, key=lambda s: s["i"]):
            if sits:
                # bottom lands on the line, keeping a little of this sample's own wobble
                dy = BASELINE_KEEP * (s["bbox"][1] - group_bottom) * scale - s["bbox"][1] * scale
            elif key in DESCENDERS:
                dy = x_top - group_top  # line up the bowl with the other small letters
            else:
                dy = -float_y
            variants.append(_transform(s, scale, dy))
        glyphs[key] = {"chars": chars, "variants": variants}
    return {"x_height": round(x_top, 3), "cap_height": round(cap, 3), "glyphs": glyphs}


def build(out, pairs):
    samples = []
    for pair in pairs:
        pdf, manifest = pair.rsplit(":", 1)
        got, stray, empty = collect(pdf, manifest)
        print(f"{pdf}: {len(got)} samples, {stray} stray strokes, {len(empty)} required boxes empty")
        for key, i in empty[:20]:
            print(f"  empty: {key} box {i + 1}")
        samples += got
    lib = normalize(samples)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(lib))
    return lib


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    lib = build(sys.argv[1], sys.argv[2:])
    print(f"{len(lib['glyphs'])} characters, x-height {lib['x_height']}pt, cap height {lib['cap_height']}pt")
