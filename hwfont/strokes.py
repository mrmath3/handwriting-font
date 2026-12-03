"""Read pen strokes as vector shapes from a filled sheet, and assign each to its box.

Apple's PDF export (Files / Markup) keeps every stroke as an Ink annotation whose
appearance is a filled vector outline, so no tracing is needed. Flattened exports from
other apps have no annotations; use hwfont.extract for those.

Output paths use PDF points from the top-left of the page, the same as the manifest.
A path is a list of commands: ("M", p), ("L", p), ("C", p1, p2, p3), ("Z",).
"""
import json
import re
from pathlib import Path

import fitz

_NUMBER = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)$")


def _parse(stream, to_page):
    """Turn a form XObject content stream into filled path commands."""
    path, args, cur = [], [], None
    for tok in stream.split():
        if _NUMBER.match(tok):
            args.append(float(tok))
            continue
        if tok == "m":
            cur = to_page(*args[-2:])
            path.append(("M", cur))
        elif tok == "l":
            cur = to_page(*args[-2:])
            path.append(("L", cur))
        elif tok in ("c", "v", "y"):
            pts = [to_page(args[i], args[i + 1]) for i in range(0, len(args), 2)]
            if tok == "v":
                pts = [cur] + pts
            elif tok == "y":
                pts = pts + [pts[-1]]
            path.append(("C", *pts[-3:]))
            cur = pts[-1]
        elif tok == "h":
            path.append(("Z",))
        elif tok == "re":
            pass  # only used for the clip rectangle
        elif tok == "n":
            path = []  # discard the clip path
        elif tok == "f*":
            raise ValueError("even-odd ink fill is not supported")
        elif tok == "cm":
            raise ValueError("unexpected transform inside an ink appearance")
        args = []
    return path


def bounds(path):
    xs = [p[0] for cmd in path for p in cmd[1:]]
    ys = [p[1] for cmd in path for p in cmd[1:]]
    return min(xs), min(ys), max(xs), max(ys)


def read_strokes(pdf):
    """Return a list per page of strokes, each a path in top-left page coordinates."""
    doc = fitz.open(pdf)
    pages = []
    for page in doc:
        height = page.rect.height
        strokes = []
        for annot in page.annots() or []:
            if annot.type[1] != "Ink":
                continue
            kind, ref = doc.xref_get_key(annot.xref, "AP/N")
            if kind != "xref":
                raise ValueError(f"page {page.number + 1}: ink stroke without an appearance")
            form = int(ref.split()[0])
            if doc.xref_get_key(form, "Matrix")[0] != "null":
                raise ValueError("ink appearance with a Matrix is not supported")
            box = [float(v) for v in doc.xref_get_key(form, "BBox")[1].strip("[]").split()]
            rect = [float(v) for v in doc.xref_get_key(annot.xref, "Rect")[1].strip("[]").split()]
            sx = (rect[2] - rect[0]) / (box[2] - box[0])
            sy = (rect[3] - rect[1]) / (box[3] - box[1])

            def to_page(x, y, box=box, rect=rect, sx=sx, sy=sy):
                return (rect[0] + (x - box[0]) * sx, height - (rect[1] + (y - box[1]) * sy))

            path = _parse(doc.xref_stream(form).decode("latin1"), to_page)
            if path:
                # InkList is the pen's centerline, used when a font needs a heavier pen
                lines = [[(round(x, 3), round(y, 3)) for x, y in line] for line in annot.vertices or []]
                strokes.append((path, lines))
        pages.append(strokes)
    return pages


def collect_lines(filled_pdf, manifest_path):
    """The whole handwritten lines: [{key, text, tall, strokes, centers}], baseline at y = 0, y up."""
    man = json.loads(Path(manifest_path).read_text())
    pages = read_strokes(filled_pdf)
    out = []
    for page in man["pages"]:
        for row in page["rows"]:
            if row["kind"] != "line":
                continue
            r, base = row["rect"], row["baseline_y"]
            got = []
            for path, lines in pages[page["index"]]:
                x0, y0, x1, y1 = bounds(path)
                if r["y"] <= (y0 + y1) / 2 < r["y"] + r["h"]:
                    got.append((path, lines))

            def local(p, x=r["x"], base=base):
                return (round(p[0] - x, 3), round(base - p[1], 3))
            out.append({
                "key": row["key"], "text": row["text"], "tall": row["tall"],
                "strokes": [[(c[0], *map(local, c[1:])) for c in path] for path, _ in got],
                "centers": [[local(p) for p in ln] for _, lines in got for ln in lines]})
    return out


def collect(filled_pdf, manifest_path):
    """Group strokes by box. Returns (samples, stray_count, empty_required_boxes)."""
    man = json.loads(Path(manifest_path).read_text())
    pages = read_strokes(filled_pdf)
    if len(pages) != len(man["pages"]):
        raise SystemExit("Page count differs from the template. Export the whole sheet, unchanged.")
    if not any(pages):
        raise SystemExit("No vector pen strokes found. This export is flattened; use hwfont.extract instead.")
    samples, stray, empty = [], 0, []
    for page in man["pages"]:
        boxes = [(row, c) for row in page["rows"] for c in row["cells"]]
        got = {}
        for path, lines in pages[page["index"]]:
            x0, y0, x1, y1 = bounds(path)
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            for n, (_, c) in enumerate(boxes):
                if c["x"] <= cx < c["x"] + c["w"] and c["y"] <= cy < c["y"] + c["h"]:
                    got.setdefault(n, []).append((path, lines))
                    break
            else:
                stray += 1
        for n, (row, c) in enumerate(boxes):
            if n not in got:
                if not row["optional"]:
                    empty.append((row["key"], c["i"]))
                continue
            # make coordinates relative to the box's left edge and the writing baseline, y up
            def local(p, c=c, row=row):
                return (round(p[0] - c["x"], 3), round(row["baseline_y"] - p[1], 3))
            paths = [[(cmd[0], *map(local, cmd[1:])) for cmd in path] for path, _ in got[n]]
            centers = [[local(p) for p in line] for _, lines in got[n] for line in lines]
            allb = [bounds(s) for s in paths]
            stub = c.get("stub")
            samples.append({
                "stub": None if not stub else [round(stub["x"] - c["x"], 3), round(stub["right"] - c["x"], 3),
                                               stub["size"]],
                "key": row["key"], "ref": row["ref"], "i": c["i"], "strokes": paths, "centers": centers,
                "bbox": [min(b[0] for b in allb), min(b[1] for b in allb),
                         max(b[2] for b in allb), max(b[3] for b in allb)]})
    return samples, stray, empty
