"""Learn real proportions from the whole handwritten lines.

Letters written alone in boxes come out a different size than letters inside a sentence. Each plain
word whose separate ink blobs match its letter count tells us how tall those letters are in context,
and how wide the writer leaves word spaces.
"""
import statistics

from .strokes import bounds

X_LETTERS = "acemnorsuvwxz"
SHRINK = 4          # observations needed before a letter's own measurement counts for half


def clusters(strokes, overlap=0.35):
    """Merge strokes that sit on top of each other (dots, crossbars) into character blobs."""
    out = []
    for b in sorted((bounds(s) for s in strokes), key=lambda b: b[0]):
        if out:
            a = out[-1]
            shared = min(a[2], b[2]) - max(a[0], b[0])
            if shared / max(0.5, min(a[2] - a[0], b[2] - b[0])) > overlap:
                out[-1] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                continue
        out.append(list(b))
    return out


def observe(lines):
    """Return ({char: [(bottom, top)]}, [word gaps]) from lines of plain words."""
    seen, word_gaps = {}, []
    for line in lines:
        if line["tall"] or any(c in line["text"] for c in "=∫√|"):
            continue
        blobs, words = clusters(line["strokes"]), line["text"].split()
        if len(blobs) < len(words):
            continue
        gaps = [blobs[i + 1][0] - blobs[i][2] for i in range(len(blobs) - 1)]
        cuts = sorted(sorted(range(len(gaps)), key=lambda i: -gaps[i])[:len(words) - 1])
        word_gaps += [gaps[i] for i in cuts]
        start = 0
        for word, end in zip(words, [c + 1 for c in cuts] + [len(blobs)]):
            group, start = blobs[start:end], end
            if len(group) == len(word):
                for ch, b in zip(word, group):
                    seen.setdefault(ch, []).append((b[1], b[3]))
    return seen, word_gaps


def _weighted_median(pairs):
    pairs = sorted(pairs)
    half, run = sum(w for _, w in pairs) / 2, 0
    for value, weight in pairs:
        run += weight
        if run >= half:
            return value


def calibrate(lines, boxes):
    """boxes: {key: (chars, median box height)} plus the box x-height under "_xh".

    Returns {"factors": {key: scale}, "classes": {prefix: scale}, "space": word space in x-heights}.
    """
    seen, word_gaps = observe(lines)
    heights = [t - b for ch in X_LETTERS for b, t in seen.get(ch, [])]
    if len(heights) < 10:
        return {"factors": {}, "classes": {}, "space": 0.9}
    context = statistics.median(heights)
    shrink = context / boxes["_xh"]
    ratios = {}
    letters = {k: v for k, v in boxes.items() if k != "_xh"}
    for key, (ch, box_height) in letters.items():
        if ch in seen and box_height > 6:
            h = statistics.median(t - b for b, t in seen[ch])
            ratios[key] = (min(max(h / box_height / shrink, 0.75), 1.6), len(seen[ch]))
    classes = {}
    for prefix in ("lc_", "uc_", "dg_", "p_"):
        pairs = [r for k, r in ratios.items() if k.startswith(prefix)]
        classes[prefix] = _weighted_median(pairs) if pairs else 1.0
    factors = {}
    for key in boxes:
        prefix = key[:key.find("_") + 1]
        if key == "_xh" or prefix not in classes:
            continue
        base = classes[prefix]
        own, n = ratios.get(key, (base, 0))
        factors[key] = round(base + (own - base) * n / (n + SHRINK), 3)
    space = statistics.median(word_gaps) / context if word_gaps else 0.9
    return {"factors": factors, "classes": classes, "space": round(min(max(space * 0.93, 0.7), 1.7), 3)}
