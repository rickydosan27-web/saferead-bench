"""Pure-Python planar homography helpers (no numpy)."""

from __future__ import annotations

import math


def solve_homography(src, dst) -> tuple[float, ...]:
    """Return 8 coefficients (h33 = 1) mapping four src points onto four dst points."""
    rows = []
    for (x, y), (u, v) in zip(src, dst, strict=True):
        rows.append([x, y, 1, 0, 0, 0, -u*x, -u*y, u])
        rows.append([0, 0, 0, x, y, 1, -v*x, -v*y, v])
    n = 8
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(rows[r][col]))
        if abs(rows[pivot][col]) < 1e-12:
            raise ValueError("Degenerate point correspondence")
        rows[col], rows[pivot] = rows[pivot], rows[col]
        for r in range(n):
            if r != col:
                factor = rows[r][col] / rows[col][col]
                rows[r] = [a - factor*b for a, b in zip(rows[r], rows[col])]
    return tuple(rows[i][n] / rows[i][i] for i in range(n))


def apply(h, x: float, y: float) -> tuple[float, float]:
    a, b, c, d, e, f, g, k = h
    w = g*x + k*y + 1
    return (a*x + b*y + c) / w, (d*x + e*y + f) / w


def quad(h, box) -> list[list[float]]:
    x0, y0, x1, y1 = box
    return [[round(v, 3) for v in apply(h, x, y)] for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def bounds(q) -> list[int]:
    xs, ys = [p[0] for p in q], [p[1] for p in q]
    return [math.floor(min(xs)), math.floor(min(ys)), math.ceil(max(xs)), math.ceil(max(ys))]


def inside(q, size) -> bool:
    w, h = size
    return all(0 <= x <= w and 0 <= y <= h for x, y in q)


def outside(q, size, margin: float = 0.0) -> bool:
    """True when every corner lies at least `margin` px beyond one frame edge."""
    w, h = size
    xs, ys = [p[0] for p in q], [p[1] for p in q]
    return max(xs) <= -margin or min(xs) >= w + margin or max(ys) <= -margin or min(ys) >= h + margin
