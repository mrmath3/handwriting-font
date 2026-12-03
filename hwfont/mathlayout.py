r"""Lay out math in handwriting. A small LaTeX-like language, written between dollar signs:

    x^2   x^{n+1}   x_1   \frac{a}{b}   \sqrt{x+1}   \sqrt[3]{8}   |x-3|   \int_0^1   \lim_{x \to 2}
    \pi \theta \Delta \Sigma \infty \delta \pm \cdot \div \ne \approx \le \ge \to \implies
    \therefore \uparrow \downarrow \cup    f'(x)    \sin \cos \tan \sec \csc \cot \ln \log

x, y, z and t use the writer's variable shapes. Multiplication is a dot (* or \cdot).
Parentheses, bars and integrals grow to fit tall contents such as fractions.
"""
import re

from .shapes import Box, fit, join

FUNCTIONS = ("sin", "cos", "tan", "sec", "csc", "cot", "log", "lim", "ln")
COMMANDS = {
    "pi": "g_pi", "theta": "g_theta", "Delta": "g_delta_u", "Sigma": "g_sigma_u", "infty": "g_infty",
    "delta": "g_delta_l", "pm": "o_pm", "cdot": "o_cdot", "div": "o_div", "ne": "o_neq", "neq": "o_neq",
    "approx": "o_approx", "le": "o_leq", "leq": "o_leq", "ge": "o_geq", "geq": "o_geq", "to": "o_arrow",
    "rightarrow": "o_arrow", "implies": "o_implies", "Rightarrow": "o_implies",
    "therefore": "o_therefore", "uparrow": "o_up", "downarrow": "o_down", "cup": "o_union",
    "prime": "o_prime", "int": "big_integral",
}
CHARS = {"*": "o_cdot", "'": "o_prime", "-": "p_minus", "−": "p_minus"}
BINARY = {"p_plus", "p_minus", "p_equals", "p_less", "p_greater", "o_pm", "o_cdot", "o_div", "o_neq",
          "o_approx", "o_leq", "o_geq", "o_arrow", "o_implies", "o_union"}
_SUP_CHARS = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹ⁿˣ", "0123456789nx"))
_SUP_KEYS = {"-": "minus", "−": "minus", "+": "plus", "(": "lparen", ")": "rparen", "/": "slash"}
_TOKEN = re.compile(r"\\[A-Za-z]+|\\.|(?:%s)(?![A-Za-z])|\S" % "|".join(FUNCTIONS))


# ---------------------------------------------------------------- parsing
def parse(source):
    tokens = _TOKEN.findall(source)
    pos = 0

    def group():
        nonlocal pos
        if pos >= len(tokens):
            raise ValueError(f"math ends too soon: {source}")
        if tokens[pos] != "{":
            return [atom()]
        pos += 1
        body = sequence("}")
        if pos >= len(tokens):
            raise ValueError(f"missing }} in: {source}")
        pos += 1
        return body

    def atom():
        nonlocal pos
        tok = tokens[pos]
        if tok == "{":
            return ("group", group())
        pos += 1
        name = tok[1:] if tok.startswith("\\") else tok
        if tok == "\\frac":
            return ("frac", group(), group())
        if tok == "\\sqrt":
            index = None
            if pos < len(tokens) and tokens[pos] == "[":
                pos += 1
                index = sequence("]")
                pos += 1
            return ("sqrt", index, group())
        if name in FUNCTIONS:
            return ("func", name)
        if tok in ("\\left", "\\right", "\\,", "\\ ", "\\;"):
            return ("group", [])
        if tok.startswith("\\"):
            if name in COMMANDS:
                return ("sym", COMMANDS[name])
            if len(name) == 1:
                return ("char", name)
            raise ValueError(f"unknown math command: {tok}")
        return ("char", tok)

    def sequence(closer=None):
        nonlocal pos
        out = []
        while pos < len(tokens) and tokens[pos] != closer:
            tok = tokens[pos]
            if tok in "^_" or tok in _SUP_CHARS:
                kind = "sub" if tok == "_" else "sup"
                pos += 1
                body = [("char", _SUP_CHARS[tok])] if tok in _SUP_CHARS else group()
                base = out.pop() if out else ("group", [])
                if base[0] != "script":
                    base = ("script", base, None, None)
                sub, sup = base[2], base[3]
                if kind == "sup":
                    sup = (sup or []) + body
                else:
                    sub = body
                out.append(("script", base[1], sub, sup))
            else:
                out.append(atom())
        return out

    return sequence()


# ---------------------------------------------------------------- layout
def _key(hand, node):
    kind, value = node[0], node[1]
    if kind == "sym":
        return value
    if value in CHARS:
        return CHARS[value]
    if hand.has(f"mv_{value}"):
        return f"mv_{value}"
    if value not in hand.table:
        raise ValueError(f"no handwriting captured yet for: {value}")
    return hand.table[value]


def _tall(hand, box):
    return box.height > 3.4 * hand.xh


def _spread(hand, key, low, high):
    """A tall symbol stretched to reach from low to high."""
    box = hand.glyph(key)
    bottom, h = -box.desc, box.height or 1.0
    widen = min(max(((high - low) / h) ** 0.4, 0.85), 1.3)
    return box.map(lambda x, y: (x * widen, low + (y - bottom) * (high - low) / h))


def _fence(hand, plain, big, inner):
    if inner is not None and _tall(hand, inner):
        box = _spread(hand, big, -inner.desc - 0.15 * hand.xh, inner.asc + 0.15 * hand.xh)
    else:
        box = hand.glyph(plain)
    box.key = plain
    return box


def _text_run(hand, word):
    box = hand.text(word)
    box.key = "func"
    return box


def sequence(hand, nodes):
    items = []
    i = 0
    while i < len(nodes):
        node = nodes[i]
        base = node[1] if node[0] == "script" else node
        if base == ("char", "(") or base == ("char", "|"):
            close = ("char", ")" if base[1] == "(" else "|")
            depth, j = 0, i + 1
            while j < len(nodes):
                inner = nodes[j][1] if nodes[j][0] == "script" else nodes[j]
                if inner == close and depth == 0:
                    break
                if base[1] == "(":
                    depth += inner == ("char", "(")
                    depth -= inner == ("char", ")")
                j += 1
            if j < len(nodes):
                body = sequence(hand, nodes[i + 1:j])
                plain, big = ("p_lparen", "big_lparen") if base[1] == "(" else ("p_bar", "big_bar")
                items.append(_fence(hand, plain, big, body))
                body.key = None
                items.append(body)
                end = nodes[j]
                plain, big = ("p_rparen", "big_rparen") if base[1] == "(" else ("p_bar", "big_bar")
                closing = _fence(hand, plain, big, body)
                if end[0] == "script":
                    closing = scripts(hand, closing, end[2], end[3])
                items.append(closing)
                i = j + 1
                continue
        items.append(layout(hand, node))
        i += 1

    xh = hand.xh
    parts, x, prev, before, integral = [], 0.0, None, None, False
    for box in items:
        key = box.key
        unary = before is None or before in BINARY | {"p_lparen", "p_comma"}
        if prev is not None:
            x += fit(prev, box) + hand.gap + hand.rng.gauss(0, 0.25)
            if key in BINARY and not unary:
                x += 0.55 * xh
            if before in BINARY and not prev.unary:
                x += 0.55 * xh
            if before == "func" and key != "p_lparen" or key == "func" and before not in BINARY:
                x += 0.65 * xh
            if before == "p_comma":
                x += 0.45 * xh
            if before == "p_lparen" or key == "p_rparen":
                x += 0.1 * xh
            if before in ("root", "frac", "big_integral"):
                x += 0.35 * xh
            if integral and key == "lc_d":
                x += 0.45 * xh              # room before the "dx"
        box.unary = key in BINARY and unary
        integral = integral or key == "big_integral"
        parts.append(box.moved(x, 0))
        prev, before = box, key
    out = join(parts)
    out.width = x + (prev.width if prev else 0)
    return out


def scripts(hand, base, sub, sup):
    parts = [base]
    width = base.width
    for body, kind in ((sup, "sup"), (sub, "sub")):
        if body is None:
            continue
        xh = hand.xh
        if base.key == "big_integral":
            small = sequence(hand, body).scaled(0.55)
            y = base.asc - small.asc * 0.8 if kind == "sup" else -base.desc - small.asc * 0.45
            x = base.width + (0.25 * xh if kind == "sup" else -0.05 * xh)
        elif base.key == "func" and base.word == "lim" and kind == "sub":
            small = sequence(hand, body).scaled(0.7)
            y = -small.asc - 0.2 * xh
            x = (base.width - small.width) / 2
        else:
            keys = [f"{kind}_{_SUP_KEYS.get(n[1], n[1])}" if n[0] == "char" else None for n in body]
            if keys and all(k and hand.has(k) for k in keys):
                # captured exponents and subscripts already sit at the right height
                glyphs, at, prev = [], 0.0, None
                for k in keys:
                    g = hand.glyph(k)
                    if prev:
                        at += fit(prev, g) + hand.gap * 0.7
                    glyphs.append(g.moved(at, 0))
                    prev = g
                small = join(glyphs)
                lead = min(max(hand.lib["glyphs"][keys[0]]["variants"][0].get("lead", 0), 0.3), 0.3 * xh)
                y = 0.0
            else:
                small = sequence(hand, body).scaled(0.62)
                lead = 0.15 * xh
                y = 1.12 * xh + small.desc if kind == "sup" else 0.3 * xh - small.asc
            if kind == "sup":
                y += max(0.0, base.asc - 1.5 * xh) * 0.6    # climb above tall bases
            else:
                y -= max(0.0, base.desc - 0.3 * xh)
            x = base.width + lead
        placed = small.moved(x, y)
        parts.append(placed)
        width = max(width, x + small.width)
    out = join(parts)
    out.width, out.key = width, base.key
    return out


def fraction(hand, num, den):
    xh = hand.xh
    top, bottom = sequence(hand, num).scaled(0.93), sequence(hand, den).scaled(0.93)
    width = max(top.width, bottom.width) + 0.45 * xh
    key = "frac_long" if width > 3.4 * xh and hand.has("frac_long") else "frac_short"
    bar = hand.glyph(key)
    middle = (bar.asc - bar.desc) / 2
    w = bar.width or 1.0
    bar = bar.map(lambda x, y: (x * width / w, hand.axis + (y - middle)))
    top = top.moved((width - top.width) / 2 + hand.rng.gauss(0, 0.5), hand.axis + 0.28 * xh + top.desc)
    bottom = bottom.moved((width - bottom.width) / 2 + hand.rng.gauss(0, 0.5), hand.axis - 0.28 * xh - bottom.asc)
    out = join([bar, top, bottom])
    out.width, out.key = width, "frac"
    return out


def root(hand, index, body):
    xh = hand.xh
    inner = sequence(hand, body)
    cube = index == [("char", "3")]
    if cube:
        key = "cuberoot_m"
    else:
        key = "root_s" if inner.width < 1.4 * xh and hand.has("root_s") else "root_m"
    v = hand.variant(key)
    sign = Box.from_variant(v, key)
    points = [p for line in sign.centers for p in line]
    top, low = sign.asc, -sign.desc
    corner = min(p[0] for p in points if p[1] > top - 0.2 * (top - low)) + 1.0
    start = max(v["stub"][0], corner + 0.2 * xh)            # where the contents begin
    old_end, tail = sign.width, 3.0
    new_end = start + inner.width + 0.45 * xh
    stretch = max(new_end - tail - corner, 1.0) / max(old_end - tail - corner, 1.0)
    need = inner.asc + 0.35 * xh
    rise = max(need / top, 0.85)
    drop = max(inner.desc / max(-low, 0.5 * xh), 1.0)

    def f(x, y):
        if x > old_end - tail:
            x += new_end - old_end
        elif x > corner:
            x = corner + (x - corner) * stretch
        return (x, y * (rise if y > 0 else drop))
    sign = sign.map(f)
    parts = [sign, inner.moved(start, 0)]
    if index and not cube:
        small = sequence(hand, index).scaled(0.55)
        parts.append(small.moved(0, sign.asc * 0.55))
    out = join(parts)
    out.width, out.key = max(new_end, start + inner.width), "root"
    return out


def layout(hand, node):
    kind = node[0]
    if kind == "group":
        out = sequence(hand, node[1])
        out.key = None
        return out
    if kind == "func":
        out = _text_run(hand, node[1])
        out.word = node[1]
        return out
    if kind == "frac":
        return fraction(hand, node[1], node[2])
    if kind == "sqrt":
        return root(hand, node[1], node[2])
    if kind == "script":
        return scripts(hand, layout(hand, node[1]), node[2], node[3])
    return hand.glyph(_key(hand, node))


def math_box(hand, source):
    return sequence(hand, parse(source))
