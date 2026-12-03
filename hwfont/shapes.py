"""A Box is a piece of handwriting: ink outlines placed relative to a baseline origin.

Units are capture points, y up. Boxes are moved and stretched by transforming their points,
so the pen width added at drawing time stays even however much a shape is stretched.
"""
import math

BAND = 2.0          # height of the slices used to fit neighboring shapes together


class Box:
    def __init__(self, strokes=(), centers=(), width=0.0, asc=0.0, desc=0.0, key=None):
        self.strokes, self.centers = list(strokes), list(centers)
        self.width, self.asc, self.desc, self.key = width, asc, desc, key
        self._profile = None

    @classmethod
    def from_variant(cls, v, key=None):
        return cls(v["strokes"], v["centers"], v["width"], v["top"], -v["bottom"], key)

    @property
    def height(self):
        return self.asc + self.desc

    def map(self, f):
        """A copy with every point passed through f(x, y) -> (x, y). Metrics are re-measured."""
        strokes = [[[c[0], *[f(*p) for p in c[1:]]] for c in s] for s in self.strokes]
        centers = [[f(*p) for p in line] for line in self.centers]
        pts = [p for s in strokes for c in s for p in c[1:]]
        if not pts:
            return Box(strokes, centers, self.width, self.asc, self.desc, self.key)
        return Box(strokes, centers, max(p[0] for p in pts), max(p[1] for p in pts),
                   -min(p[1] for p in pts), self.key)

    def moved(self, dx, dy):
        return Box([[[c[0], *[(p[0] + dx, p[1] + dy) for p in c[1:]]] for c in s] for s in self.strokes],
                   [[(p[0] + dx, p[1] + dy) for p in line] for line in self.centers],
                   self.width + dx, self.asc + dy, self.desc - dy, self.key)

    def scaled(self, k):
        return self.map(lambda x, y: (x * k, y * k))

    def jittered(self, scale, angle):
        cx, cy = self.width / 2, (self.asc - self.desc) / 2
        co, si = math.cos(math.radians(angle)) * scale, math.sin(math.radians(angle)) * scale

        def f(x, y):
            return (cx + (x - cx) * co - (y - cy) * si, cy + (x - cx) * si + (y - cy) * co)
        out = self.map(f)
        out.width = self.width
        return out

    def profile(self):
        """{band: (leftmost, rightmost)} of the pen's path."""
        if self._profile is None:
            prof = {}
            for line in self.centers:
                for (ax, ay), (bx, by) in zip(line, line[1:] or line):
                    steps = int(max(abs(bx - ax), abs(by - ay))) + 1
                    for s in range(steps + 1):
                        x, y = ax + (bx - ax) * s / steps, ay + (by - ay) * s / steps
                        band = math.floor(y / BAND)
                        lo, hi = prof.get(band, (x, x))
                        prof[band] = (min(lo, x), max(hi, x))
            self._profile = prof
        return self._profile


def fit(prev, nxt):
    """Distance from prev's origin to nxt's so their shapes nest the way handwriting does."""
    a, b = prev.profile(), nxt.profile()
    reach = [a[band][1] - b[other][0] for band in a for other in (band - 1, band, band + 1) if other in b]
    width = prev.width
    near = max(reach) if reach else width * 0.8
    return min(max(near, width * 0.55), width)


def join(parts):
    """Combine boxes that are already positioned."""
    parts = [p for p in parts if p is not None]
    if not parts:
        return Box()
    return Box([s for p in parts for s in p.strokes], [c for p in parts for c in p.centers],
               max(p.width for p in parts), max(p.asc for p in parts), max(p.desc for p in parts))
