"""Cut a filled-in capture sheet into one ink image per box.

    python3 -m hwfont.extract FILLED.pdf TEMPLATE.pdf TEMPLATE.manifest.json OUT_DIR [--dpi 600]

Ink is whatever differs from the blank template, so any pen color works and the printed
grid, guides, labels and gray stubs never count as ink. Each box is saved as an 8-bit PNG
(255 = ink) covering the whole box, so position relative to the baseline is preserved.
"""
import argparse
import json
from pathlib import Path

import fitz
import numpy as np
from PIL import Image

INK_THRESHOLD = 60  # per-channel difference from the template


def render(pdf, dpi):
    doc = fitz.open(pdf)
    pages = []
    for page in doc:
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        pages.append(np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, 3).copy())
    return pages, [(p.rect.width, p.rect.height) for p in doc]


def ink_mask(filled, blank):
    diff = np.abs(filled.astype(np.int16) - blank.astype(np.int16)).max(axis=2)
    return (diff > INK_THRESHOLD).astype(np.uint8) * 255


def extract(filled_pdf, template_pdf, manifest, out_dir, dpi=600):
    man = json.loads(Path(manifest).read_text())
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    filled, fsz = render(filled_pdf, dpi)
    blank, bsz = render(template_pdf, dpi)
    if len(filled) != len(blank):
        raise SystemExit(f"Page count differs: filled {len(filled)}, template {len(blank)}. "
                         "Export the whole sheet as PDF without adding or removing pages.")
    for i, (a, b) in enumerate(zip(fsz, bsz)):
        if abs(a[0] - b[0]) > 1 or abs(a[1] - b[1]) > 1:
            raise SystemExit(f"Page {i + 1} size differs from the template ({a} vs {b}); "
                             "the export was rescaled, so box positions would be wrong.")
    k = dpi / 72.0
    records, empty = [], []
    for page in man["pages"]:
        mask = ink_mask(filled[page["index"]], blank[page["index"]])
        for row in page["rows"]:
            if row["kind"] == "line":
                r = row["rect"]
                x0, y0, x1, y1 = (int(round(v * k)) for v in (r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]))
                crop = mask[y0:y1, x0:x1]
                d = out / "lines"
                d.mkdir(exist_ok=True)
                Image.fromarray(crop).save(d / f"{row['key']}.png")
                records.append({"key": row["key"], "kind": "line", "page": page["index"],
                                "ink_px": int((crop > 0).sum())})
                continue
            d = out / row["key"]
            d.mkdir(exist_ok=True)
            for c in row["cells"]:
                x0, y0 = int(round(c["x"] * k)), int(round(c["y"] * k))
                x1, y1 = int(round((c["x"] + c["w"]) * k)), int(round((c["y"] + c["h"]) * k))
                crop = mask[y0 + 2:y1 - 2, x0 + 2:x1 - 2]  # skip the printed box edge itself
                ys, xs = np.nonzero(crop)
                rec = {"key": row["key"], "i": c["i"], "page": page["index"], "kind": row["kind"],
                       "optional": row["optional"], "ink_px": int(len(xs)),
                       "baseline_px": round((row["baseline_y"] - c["y"]) * k - 2, 1)}
                if len(xs):
                    rec["bbox_px"] = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
                    rec["touches_edge"] = bool(xs.min() <= 1 or ys.min() <= 1 or
                                               xs.max() >= crop.shape[1] - 2 or ys.max() >= crop.shape[0] - 2)
                    Image.fromarray(crop).save(d / f"{c['i']}.png")
                elif not row["optional"]:
                    empty.append((row["key"], c["i"]))
                records.append(rec)
    (out / "cells.json").write_text(json.dumps({"dpi": dpi, "cells": records}, indent=1))
    return records, empty


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("filled")
    ap.add_argument("template")
    ap.add_argument("manifest")
    ap.add_argument("out")
    ap.add_argument("--dpi", type=int, default=600)
    a = ap.parse_args()
    recs, empty = extract(a.filled, a.template, a.manifest, a.out, a.dpi)
    boxes = [r for r in recs if r["kind"] != "line"]
    filled = [r for r in boxes if r["ink_px"]]
    edge = [r for r in filled if r.get("touches_edge")]
    print(f"{len(filled)} of {len(boxes)} boxes have ink; {len(empty)} required boxes are empty; "
          f"{len(edge)} samples touch a box edge")
    for key, i in empty[:40]:
        print(f"  empty: {key} box {i + 1}")
    for r in edge[:40]:
        print(f"  touches edge: {r['key']} box {r['i'] + 1}")


if __name__ == "__main__":
    main()
