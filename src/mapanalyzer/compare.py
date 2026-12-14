"""Compare the lengths of two centerline drawings in a shared pixel frame."""

from collections import defaultdict
from math import ceil, hypot, sqrt

from pydantic import Field

from .network import Graph, Record


class Comparison(Record):
    left: Graph
    right: Graph
    tolerance: float = Field(3, ge=0.1, le=30)


class Run(Record):
    edge: int
    x: float
    y: float
    to_x: float
    to_y: float
    length: float


class Coverage(Record):
    total: float
    matched: float
    runs: list[Run]
    omitted: int


class Differences(Record):
    left: Coverage
    right: Coverage


def intervals(a, b, c, d, r):
    """Clip AB against the corridor around CD, including its round ends.

    Parameter t is the distance along AB. Return zero or more intervals,
    potentially overlapping. A perpendicular crossing covers only 2r.
    """
    x, y = b.x - a.x, b.y - a.y
    u, v = d.x - c.x, d.y - c.y
    length = hypot(x, y)
    span = hypot(u, v)
    x, y = x / length, y / length
    u, v = u / span, v / span
    for p in (c, d):
        dx, dy = p.x - a.x, p.y - a.y
        along = dx * x + dy * y
        square = r * r - (dx * y - dy * x) ** 2
        if square > 0:
            off = sqrt(square)
            start = max(0.0, along - off)
            end = min(length, along + off)
            if start < end:
                yield start, end

    dx, dy = a.x - c.x, a.y - c.y
    lo, hi = 0.0, length
    for init, rate, lower, upper in (
        (dx * u + dy * v, x * u + y * v, 0, span),
        (dx * v - dy * u, x * v - y * u, -r, r),
    ):
        if abs(rate) < 1e-12:
            if not lower - 1e-9 <= init <= upper + 1e-9:
                return
        else:
            t0 = (lower - init) / rate
            t1 = (upper - init) / rate
            lo, hi = max(lo, min(t0, t1)), min(hi, max(t0, t1))
            if lo >= hi:
                return
    yield lo, hi


def grid(a, b):
    # Segments are sampled at intervals of at most half a cell. With a
    # tolerance <= 30px the nearest two samples are <= 94px apart.
    count = ceil(hypot(b.x - a.x, b.y - a.y) / 64)
    return {
        (int((a.x + (b.x - a.x) * i / count) // 128), int((a.y + (b.y - a.y) * i / count) // 128))
        for i in range(count + 1)
    }


def coverage(first, second, tolerance):
    """Unmatched spans in first, ignoring direction, grouping and attributes."""
    targets = {n.id: n for n in second.nodes}
    index = defaultdict(list)
    segments = {}
    limit = "比較する区間が密集しています。解析範囲または線種を絞ってください"
    if (
        sum(hypot(targets[e.a].x - targets[e.b].x, targets[e.a].y - targets[e.b].y) for e in second.edges)
        > 10_000_000
    ):
        raise ValueError(limit)
    for e in second.edges:
        a, b = targets[e.a], targets[e.b]
        segments[e.id] = (a, b)
        for key in grid(a, b):
            index[key].append(e.id)
    nodes = {n.id: n for n in first.nodes}
    total = missing = 0.0
    runs = []
    work = 0
    for edge in first.edges:
        a, b = nodes[edge.a], nodes[edge.b]
        dx, dy = b.x - a.x, b.y - a.y
        length = hypot(dx, dy)
        total += length
        nearby = set()
        for i, j in grid(a, b):
            for u in range(i - 1, i + 2):
                for v in range(j - 1, j + 2):
                    items = index.get((u, v), ())
                    work += len(items) + 1
                    if work > 4_000_000:
                        raise ValueError(limit)
                    nearby.update(items)
        matches = sorted(region for k in nearby for region in intervals(a, b, *segments[k], tolerance))
        until = 0.0
        for start, end in [*matches, (length, length)]:
            if start - until > 1e-6:
                missing += start - until
                if len(runs) > 50000:
                    raise ValueError(limit)
                runs.append(
                    Run(
                        edge=edge.id,
                        x=a.x + dx * until / length,
                        y=a.y + dy * until / length,
                        to_x=a.x + dx * start / length,
                        to_y=a.y + dy * start / length,
                        length=start - until,
                    )
                )
            until = max(until, end)
    runs.sort(key=lambda r: -r.length)
    return Coverage(
        total=total, matched=max(0, total - missing), runs=runs[:2000], omitted=max(0, len(runs) - 2000)
    )


def compare(data: Comparison):
    return Differences(
        left=coverage(data.left, data.right, data.tolerance),
        right=coverage(data.right, data.left, data.tolerance),
    )
