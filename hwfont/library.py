"""Build the glyph library: every captured sample, normalized to a shared baseline.

    python3 -m hwfont.library build/library.json FILLED.pdf:MANIFEST.json [more pairs...]

Include the Part 3 pair to size letters the way they come out in real sentences. A tuning.json
beside the first filled PDF can correct individual sizes (see normalize).
Units stay in capture points, x measured from the sample's left ink edge, y up from the baseline.
"""
import json
import statistics
import sys
from pathlib import Path

from .calibrate import calibrate
from .strokes import collect, collect_lines

BASELINE_KEEP = 0.35      # how much of each sample's own wobble above/below the line to keep
SUP_SCALE, SUP_BOTTOM = 1.3, 1.12     # exponents: size against the box, height in x-heights
SUB_SCALE, SUB_TOP = 1.25, 0.3
COMMA_TOP = 0.2           # a comma's head rests on the line, in x-heights above it
FIT_LIMITS = (0.75, 1.6)  # how far a symbol may be resized to its sheet's intended size

SITS = {f"mv_{c}" for c in "xzteka"} | {"mv_n", "g_pi", "g_theta", "g_delta_u", "g_sigma_u",
                                         "p_period", "p_exclaim", "p_question", "mk_check", "mk_cross"}
DESCENDERS = {"lc_g", "lc_p", "lc_q", "lc_y", "mv_y"}

_ALIASES = {"p_apostrophe": ["’", "‘"], "p_dquote": ["“", "”"],
            "p_minus": ["−", "–"], "o_cdot": ["⋅"], "p_tilde": ["∼"], "p_slash": ["∕"],
            "p_colon": ["∶"], "o_leq": ["≦"], "o_geq": ["≧"], "o_arrow": ["⟶"], "o_implies": ["⟹"],
            "o_larrow": ["⟵"], "o_lrarrow": ["⟷"], "o_iff": ["⟺"], "o_perp": ["⟂"],
            "o_parallel": ["‖"], "o_compose": ["◦"], "o_emptyset": ["⌀"], "o_ellipsis": ["⋯"],
            "o_langle": ["〈", "\u2329"], "o_rangle": ["〉", "\u232a"],
            "g_eps": ["ϵ"], "g_phi": ["ϕ"], "mk_star": ["★"]}
_MATH_ITALIC = {"mv_x": "\U0001d465", "mv_y": "\U0001d466", "mv_z": "\U0001d467", "mv_t": "\U0001d461"}
_SUP = dict(zip([*"0123456789nxytkabmru", "minus", "plus", "lparen", "rparen"],
                "⁰¹²³⁴⁵⁶⁷⁸⁹ⁿˣʸᵗᵏᵃᵇᵐʳᵘ⁻⁺⁽⁾"))
_SUB = dict(zip([*"0123456789nikax", "minus", "plus"], "₀₁₂₃₄₅₆₇₈₉ₙᵢₖₐₓ₋₊"))  # Unicode has no subscript b
_SINGLE = {"big_integral": "∫", "root_s": "√", "cuberoot_m": "∛", "mk_check": "✓", "mk_cross": "✗",
           "mk_star": "☆", "mk_smile": "☺"}


def chars_for(key, ref):
    """Which text characters a group of samples stands for."""
    prefix, _, tail = key.partition("_")
    if prefix in ("lc", "uc", "dg", "p", "g", "o"):
        return [ref] + _ALIASES.get(key, [])
    if key in _MATH_ITALIC:
        return [_MATH_ITALIC[key]]
    if prefix == "sup":
        return [_SUP[tail]] if tail in _SUP else []
    if prefix == "sub":
        return [_SUB[tail]] if tail in _SUB else []
    return [_SINGLE[key]] + _ALIASES.get(key, []) if key in _SINGLE else []


def _transform(sample, sx, sy, dy):
    """Scale a sample about (its left ink edge, the baseline), then move it up by dy."""
    x0 = sample["bbox"][0]

    def f(p):
        return [round((p[0] - x0) * sx, 3), round(p[1] * sy + dy, 3)]
    b = sample["bbox"]
    out = {"strokes": [[[c[0], *map(f, c[1:])] for c in s] for s in sample["strokes"]],
           "centers": [[f(p) for p in line] for line in sample["centers"]],
           "width": round((b[2] - x0) * sx, 3),
           "bottom": round(b[1] * sy + dy, 3), "top": round(b[3] * sy + dy, 3)}
    if sample.get("stub"):
        left, right, size = sample["stub"]
        out["stub"] = [round((left - x0) * sx, 3), round((right - x0) * sx, 3), size]
        out["lead"] = round((x0 - right) * sx, 3)   # distance from the base letter to this ink
    return out


def _fitted(group, scale=None):
    """Size and place samples to the intended span their sheet declares (sample["fit"]).

    The group's median height (or width, for flat shapes) becomes the intended one. A span
    starting on the line sits the samples there; any other span centers them in it. Placement
    ignores how the writer hovered, and each sample keeps a little of its own wobble.
    """
    fit = group[0]["fit"]
    low, high = fit["low"], fit["high"]
    axis = 0 if fit["width"] else 1
    size = statistics.median(s["bbox"][axis + 2] - s["bbox"][axis] for s in group)
    if scale is None:
        wanted = fit["width"] or high - low
        scale = min(max(wanted / max(size, 0.1), FIT_LIMITS[0]), FIT_LIMITS[1])

    def anchor(s):
        return s["bbox"][1] if low == 0 else (s["bbox"][1] + s["bbox"][3]) / 2
    middle = statistics.median(map(anchor, group))
    target = 0 if low == 0 else (low + high) / 2
    return [_transform(s, scale, scale, target + (BASELINE_KEEP * (anchor(s) - middle) - anchor(s)) * scale)
            for s in group]


def normalize(samples, lines=(), tuning=None):
    """tuning: optional {"scale": {key: factor}, "exponent_scale": factor} to correct sizes by eye."""
    tuning = tuning or {}
    fixed, sup_scale = tuning.get("scale", {}), tuning.get("exponent_scale", SUP_SCALE)
    by_key = {}
    for s in samples:
        by_key.setdefault(s["key"], []).append(s)

    def med(keys, i):
        vals = [s["bbox"][i] for k in keys for s in by_key.get(k, [])]
        return statistics.median(vals) if vals else None

    x_keys = [f"lc_{c}" for c in "acemnorsuvwxz"]
    float_y = med(x_keys, 1) or 0.0                       # how far letters hover above the line
    x_top = (med(x_keys, 3) or 15.0) - float_y            # x-height once sitting on the line

    boxes = {"_xh": x_top}
    for key, group in by_key.items():
        if key.startswith(("lc_", "uc_", "dg_", "p_")):
            boxes[key] = (group[0]["ref"], statistics.median(s["bbox"][3] - s["bbox"][1] for s in group))
    cal = calibrate(list(lines), boxes)
    operator = min(max(cal["classes"].get("p_", 1.0) * 1.1, 1.0), 1.3)

    glyphs = {}
    for key, group in by_key.items():
        prefix = key.partition("_")[0]
        group = sorted(group, key=lambda s: s["i"])
        bottom, top = med([key], 1), med([key], 3)
        scale = fixed.get(key, cal["factors"].get(key, operator if prefix == "o" else 1.0))
        if group[0].get("fit"):
            # a tuning.json scale replaces the automatic fit
            glyphs[key] = {"chars": chars_for(key, group[0]["ref"]), "variants": _fitted(group, fixed.get(key))}
            continue
        variants = []
        for s in group:
            b = s["bbox"]
            sits = key in SITS or (prefix in ("lc", "uc", "dg") and key not in DESCENDERS | {"lc_j"})
            if prefix == "sup":
                dy = SUP_BOTTOM * x_top + BASELINE_KEEP * (b[1] - bottom) - b[1] * sup_scale
                v = _transform(s, sup_scale, sup_scale, dy)
            elif prefix == "sub":
                dy = SUB_TOP * x_top + BASELINE_KEEP * (b[3] - top) - b[3] * SUB_SCALE
                v = _transform(s, SUB_SCALE, SUB_SCALE, dy)
            elif sits:
                # bottom lands on the line, keeping a little of this sample's own wobble
                v = _transform(s, scale, scale, (BASELINE_KEEP * (b[1] - bottom) - b[1]) * scale)
            elif key in DESCENDERS:
                v = _transform(s, scale, scale, x_top - top * scale)   # bowl lines up with small letters
            elif prefix in ("big", "frac", "root", "cuberoot", "mk"):
                v = _transform(s, 1, 1, -float_y)
            elif key == "p_comma":
                # written alone in a box it drifts low, so hang it from the line instead
                dy = COMMA_TOP * x_top + BASELINE_KEEP * (b[3] - top) * scale - b[3] * scale
                v = _transform(s, scale, scale, dy)
            else:
                # signs and punctuation grow around their own middle, so they stay at the same height
                middle = (bottom + top) / 2 - float_y
                v = _transform(s, scale, scale, middle * (1 - scale) - float_y * scale)
            variants.append(v)
        glyphs[key] = {"chars": chars_for(key, group[0]["ref"]), "variants": variants}

    cap_keys = [f"uc_{c}" for c in "ABDEFHIKLMNPRT"]
    caps = [v["top"] for k in cap_keys for v in glyphs.get(k, {}).get("variants", [])]
    minus = [(v["top"] + v["bottom"]) / 2 for v in glyphs.get("p_minus", {}).get("variants", [])]
    return {"x_height": round(x_top, 3),
            "cap_height": round(statistics.median(caps) if caps else x_top * 1.9, 3),
            "axis": round(statistics.median(minus) if minus else x_top * 0.55, 3),
            "space": cal["space"], "classes": cal["classes"], "glyphs": glyphs}


def build(out, pairs):
    samples, lines = [], []
    for pair in pairs:
        pdf, manifest = pair.rsplit(":", 1)
        got, stray, empty = collect(pdf, manifest)
        whole = collect_lines(pdf, manifest)
        extra = f", {len(whole)} whole lines" if whole else ""
        print(f"{pdf}: {len(got)} samples{extra}, {stray - sum(len(w['strokes']) for w in whole)} stray strokes, "
              f"{len(empty)} required boxes empty")
        for key, i in empty[:20]:
            print(f"  empty: {key} box {i + 1}")
        samples += got
        lines += [w for w in whole if w["strokes"]]
    tuning = Path(pairs[0].rsplit(":", 1)[0]).parent / "tuning.json"
    lib = normalize(samples, lines, json.loads(tuning.read_text()) if tuning.exists() else None)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(lib))
    return lib


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    lib = build(sys.argv[1], sys.argv[2:])
    print(f"{len(lib['glyphs'])} symbols, x-height {lib['x_height']}, cap height {lib['cap_height']}, "
          f"word space {lib['space']} x-heights, size classes {lib['classes']}")
