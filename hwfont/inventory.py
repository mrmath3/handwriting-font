"""What the writer is asked to write: parts, sections, and groups of boxes.

A Group is one target character (or mark) with n boxes, one handwritten sample per box.
Groups are packed into rows; a Section is a titled run of rows; a Part becomes one PDF.
"""
from dataclasses import dataclass, field

CELL = 60  # default box width in points


@dataclass
class Group:
    key: str            # unique id, used in the manifest and as the glyph name
    ref: str            # reference character printed in the label (may be empty)
    name: str           # short caption under the reference
    n: int              # number of boxes
    cell_w: float = CELL
    tall: bool = False  # tall row: extra room above and below (integral, radicals, circles)
    stub: str = ""      # gray text printed in each box
    stub_mode: str = ""  # "beside" (write next to it: exponents) or "around" (draw around it)
    optional: bool = False
    label_w: float = 0  # 0 = let the section decide


@dataclass
class Line:
    """A whole line to copy (test set). Not turned into glyphs."""
    key: str
    text: str
    tall: bool = False


@dataclass
class Section:
    title: str
    note: str
    items: list
    label_w: float = 62
    pack: bool = True


@dataclass
class Part:
    slug: str
    title: str
    sections: list = field(default_factory=list)
    # guide heights and gray-text size in points; match these to how large the writer writes
    xh: float = 15
    cap: float = 29
    stub_size: float = 29
    line_h: float = 78
    tall_line_h: float = 112


# lowercase sample counts by how often the letter appears in English
_LC_8 = "etaoinsr"
_LC_4 = "vkxjqz"


def _lower():
    out = []
    for ch in "abcdefghijklmnopqrstuvwxyz":
        n = 8 if ch in _LC_8 else 4 if ch in _LC_4 else 6
        name = "x in words" if ch == "x" else ""
        out.append(Group(f"lc_{ch}", ch, name, n))
    return out


def _upper():
    return [Group(f"uc_{ch}", ch, "", 4) for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]


def _digits():
    return [Group(f"dg_{d}", d, "", 6) for d in "0123456789"]


def _punct():
    spec = [
        ("period", ".", "period", 6), ("comma", ",", "comma", 4), ("question", "?", "question", 4),
        ("exclaim", "!", "exclaim", 4), ("colon", ":", "colon", 3), ("semicolon", ";", "semicolon", 3),
        ("apostrophe", "'", "apostr.", 3), ("dquote", '"', "quote", 3),
        ("minus", "-", "minus", 6), ("plus", "+", "plus", 6), ("equals", "=", "equals", 6),
        ("slash", "/", "slash", 4), ("asterisk", "*", "asterisk", 3), ("hash", "#", "hash", 3),
        ("percent", "%", "percent", 4), ("ampersand", "&", "and", 3),
        ("less", "<", "less", 4), ("greater", ">", "greater", 4),
        ("tilde", "~", "tilde", 3), ("degree", "°", "degree", 3),
        ("lparen", "(", "( open", 5), ("rparen", ")", ") close", 5),
        ("lbracket", "[", "[ open", 3), ("rbracket", "]", "] close", 3),
        ("lbrace", "{", "{ open", 3), ("rbrace", "}", "} close", 3), ("bar", "|", "bar", 3),
    ]
    return [Group(f"p_{k}", ref, nm, n) for k, ref, nm, n in spec]


def _math_letters():
    out = [Group("mv_x", "x", "x variable", 6)]
    for ch in "yztenka":
        out.append(Group(f"mv_{ch}", ch, "optional", 4, optional=True))
    return out


def _greek():
    spec = [("pi", "π", "pi", 6), ("theta", "θ", "theta", 4), ("delta_u", "Δ", "Delta", 4),
            ("sigma_u", "Σ", "Sigma", 4), ("infty", "∞", "infinity", 4), ("delta_l", "δ", "delta", 3)]
    return [Group(f"g_{k}", ref, nm, n) for k, ref, nm, n in spec]


def _operators():
    spec = [("pm", "±", "plus/minus", 3), ("cdot", "·", "dot (times)", 4), ("div", "÷", "divide", 3),
            ("neq", "≠", "not equal", 3), ("approx", "≈", "approx", 3), ("leq", "≤", "less/equal", 4),
            ("geq", "≥", "greater/eq", 4), ("arrow", "→", "arrow", 5), ("implies", "⇒", "implies", 3),
            ("therefore", "∴", "therefore", 3), ("up", "↑", "up", 3), ("down", "↓", "down", 3),
            ("union", "∪", "union", 3), ("prime", "′", "prime f'(x)", 5)]
    return [Group(f"o_{k}", ref, nm, n) for k, ref, nm, n in spec]


def _large():
    return [
        Group("big_integral", "∫", "integral", 6, tall=True),
        Group("big_bar", "|", "abs value bar", 6, tall=True),
        Group("big_lparen", "(", "tall (", 4, tall=True),
        Group("big_rparen", ")", "tall )", 4, tall=True),
        Group("frac_short", "─", "fraction bar", 4, tall=True),
        Group("frac_long", "──", "long fraction bar", 4, cell_w=120, tall=True),
        Group("root_s", "√", "root over 9", 6, tall=True, stub="9", stub_mode="around"),
        Group("root_m", "√", "root over x+1", 4, cell_w=120, tall=True, stub="x+1", stub_mode="around"),
        Group("cuberoot_m", "∛", "cube root x+1", 4, cell_w=120, tall=True, stub="x+1", stub_mode="around"),
    ]


def _sup():
    out = [Group(f"sup_{d}", d, "exponent", 3, stub="x", stub_mode="beside") for d in "0123456789"]
    for ch in "nxytka":
        out.append(Group(f"sup_{ch}", ch, "exponent", 3, stub="x", stub_mode="beside"))
    for k, ch, nm in [("minus", "-", "exp. minus"), ("plus", "+", "exp. plus"), ("lparen", "(", "exp. open"),
                      ("rparen", ")", "exp. close"), ("slash", "/", "exp. slash")]:
        out.append(Group(f"sup_{k}", ch, nm, 2, stub="x", stub_mode="beside"))
    return out


def _sub():
    out = []
    for ch in "0123nik":
        out.append(Group(f"sub_{ch}", ch, "subscript", 2, stub="x", stub_mode="beside"))
    return out


def _marks():
    return [
        Group("mk_check", "✓", "check mark", 8),
        Group("mk_cross", "✗", "wrong mark", 6),
        Group("mk_circle_s", "○", "circle around 7", 6, tall=True, stub="7", stub_mode="around"),
        Group("mk_circle_m", "○", "circle around 2x+3", 4, cell_w=120, tall=True, stub="2x+3", stub_mode="around"),
        Group("mk_circle_l", "○", "circle around x²−4x+3", 3, cell_w=160, tall=True, stub="x²−4x+3", stub_mode="around"),
        Group("mk_underline", "", "underline x+1", 4, cell_w=120, stub="x+1", stub_mode="around"),
    ]


def _lines():
    text = [
        "Good start! Check your signs.",
        "Where did the 3 come from?",
        "Show more work here, please.",
        "-2 sign error     +1 setup     8/10",
        "Careful: (x + h)² is not x² + h²",
        "Units? 5 cm²",
        "See me after class. Nice improvement!",
        "Almost! Re-read the question.",
        "f(x) = 3x² − 5x + 1",
        "f'(x) = 6x − 5     g(t) = sin t + cos t",
        "∫ (2x + 1) dx = x² + x + C",
        "e^x     ln x     π/2     θ = 30°",
        "√(x + 4) ≥ 0     |x − 3| < 2     ∛8 = 2",
    ]
    out = [Line(f"line_{i + 1:02d}", t) for i, t in enumerate(text)]
    out += [
        Line("line_14", "Stacked fraction:  (x² − 4) over (x − 2)", tall=True),
        Line("line_15", "Quadratic formula:  x = (−b ± √(b² − 4ac)) over 2a", tall=True),
        Line("line_16", "Limit:  lim as x→2 of (x² − 4) over (x − 2) = 4", tall=True),
    ]
    return out


def parts():
    p1 = Part("part1-letters-and-numbers", "Part 1: Letters, numbers, punctuation", [
        Section("Lowercase letters",
                "Write each letter the way you write it inside a word. Rows with more boxes are letters you use most.",
                _lower(), label_w=62, pack=False),
        Section("Capital letters", "Same idea, capitals.", _upper(), label_w=36),
        Section("Digits", "Write each digit the way you write it in a score or a problem.", _digits(),
                label_w=62, pack=False),
        Section("Punctuation and basic symbols", "Brackets and parentheses are normal text size here.",
                _punct(), label_w=36),
    ], xh=10, cap=20)  # Part 1 sets no size: whatever you write here is measured and used
    p2 = Part("part2-math", "Part 2: Math", [
        Section("Math letters",
                "The x row is required: write x the way you write the variable in math. Rows marked optional: "
                "fill them only if your math version looks different from your normal letter, otherwise leave the row empty.",
                _math_letters(), label_w=36),
        Section("Greek letters and constants", "", _greek(), label_w=36),
        Section("Operators and arrows", "The dot is how you write multiplication.", _operators(), label_w=36),
        Section("Large symbols",
                "Tall rows. Fraction bars: draw a horizontal bar about as long as the box. "
                "Roots: draw the whole root sign around the gray text. For the cube root, include the small 3.",
                _large(), label_w=62, pack=False),
        Section("Exponents",
                "Write the exponent beside the gray x, up where you would put it in a real expression.",
                _sup(), label_w=44),
        Section("Subscripts", "Write the subscript beside the gray x, down where you would put it.",
                _sub(), label_w=44),
    ])
    p3 = Part("part3-marks-and-lines", "Part 3: Marks and whole lines", [
        Section("Check marks, wrong marks, circles, underline",
                "Circles: circle the gray text the way you circle a student's mistake. Underline: underline the gray text.",
                _marks(), label_w=62, pack=False),
        Section("Whole lines",
                "Copy each gray line once on the line below it. These are not used to build the font. "
                "They are the test set: later I will compare them against the finished font. "
                "Where it says fraction, write it stacked like you would on an exam.",
                _lines()),
    ])
    return [p1, p2, p3]
