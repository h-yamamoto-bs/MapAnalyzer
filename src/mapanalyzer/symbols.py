"""Infer straight links between compact junction marks in a schematic.

A crossing without a mark is deliberately *not* a junction in this candidate.
All coordinates refer to the original page. No OCR or template is needed.
"""

from collections import defaultdict

import cv2 as cv
import numpy as np

from .network import make_graph


def fill_circles(mask):
    # Use the inner boundary so a line passing into a hollow marker does not
    # change its apparent roundness. Never alter the evidence for the links.
    if cv.countNonZero(cv.absdiff(mask[:, 1:], mask[:, :-1])) > 600000:
        return mask
    holes = []
    for curve in cv.findContours(mask, cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)[0]:
        if len(curve) < 7:
            continue
        _, _, w, h = cv.boundingRect(curve)
        if min(w, h) < 9 or max(w, h) > 144 or min(w, h) < 0.84 * max(w, h):
            continue
        area = cv.contourArea(curve, oriented=True)
        if not 0.65 < area / ((w - 1) * (h - 1)) < 0.88:
            continue
        _, radius = cv.minEnclosingCircle(curve)
        if area > 0.82 * np.pi * radius**2:
            holes.append(curve)
    if not holes or len(holes) > 2000:
        return mask
    return cv.drawContours(mask.copy(), holes, -1, 255, cv.FILLED)


def centers(mask):
    # Local maxima of the inscribed radius. Long ridges are strokes, not marks.
    distance = cv.distanceTransform(fill_circles(mask), cv.DIST_L2, 5)
    if distance.max() < 6:
        return None
    peaks = cv.dilate(distance, np.ones((9, 9), np.uint8))
    top = np.uint8((distance >= 4) & (distance >= peaks))
    del peaks
    if cv.countNonZero(top) > 80000:
        return None
    points = []
    for part in cv.findContours(top, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0]:
        x, y, w, h = cv.boundingRect(part)
        u, v = x + (w - 1) / 2, y + (h - 1) / 2
        radius = float(distance[round(v), round(u)])
        if max(w, h) > radius or radius > min(mask.shape) / 7:
            continue
        if u < radius or v < radius or u >= mask.shape[1] - radius or v >= mask.shape[0] - radius:
            continue
        points.append((u, v, radius))
    if len(points) < 3 or len(points) > 8000:
        return None
    p = np.array(points, np.float32)
    # A line intersection can also have a high local distance. Its arms occupy
    # too much of the surrounding ring for a narrow pipe entering a large symbol.
    t = np.arange(36) * (np.pi / 18)
    ring = np.stack((np.cos(t), np.sin(t)), axis=1).astype(np.float32)
    samples = p[:, None, :2] + 1.65 * p[:, None, 2:] * ring
    outer = cv.remap(mask, samples, None, cv.INTER_NEAREST)
    p = p[(outer > 0).mean(axis=1) < 0.39]
    if len(p) < 3:
        return None
    # Reject plateaus on thick bars and multiple peaks along the same ridge.
    samples = p[:, None, :2] + 1.55 * p[:, None, 2:] * ring
    arms = cv.remap(distance, samples, None, cv.INTER_LINEAR)
    p = p[arms.max(axis=1) < 0.74 * p[:, 2]]
    if not 3 <= len(p) <= 1200:
        return None
    return p[np.lexsort((p[:, 0], p[:, 1], -p[:, 2]))]


def supported(mask, p):
    # Test evidence along the chord plus its flanks. Dotted catchment leaders
    # and hatching have a substantially lower on-axis/off-axis contrast.
    pairs = []
    for i, (x, y, r) in enumerate(p):
        d2 = np.square(p[:, 0] - x) + np.square(p[:, 1] - y)
        take = (p[:, 2] >= 0.5 * r) & (d2 > (4.2 * r) ** 2) & (d2 < (105 * r) ** 2)
        possible = np.flatnonzero(take[i + 1 :]) + i + 1
        nearest = possible[np.argsort(d2[possible], kind="stable")[:64]]
        pairs.extend((i, k) for k in nearest)
    if not pairs:
        return []
    t = np.linspace(0, 1, 80, dtype=np.float32)[None, :, None]
    distance = cv.distanceTransform(255 - mask, cv.DIST_L2, 3)
    links = []
    for start in range(0, len(pairs), 1024):
        batch = np.array(pairs[start : start + 1024])
        a, b = p[batch[:, 0]], p[batch[:, 1]]
        delta = b[:, :2] - a[:, :2]
        direction = delta / np.linalg.norm(delta, axis=1, keepdims=True)
        left = a[:, :2] + 1.30 * a[:, 2:] * direction
        right = b[:, :2] - 1.30 * b[:, 2:] * direction
        xy = left[:, None, :] + t * (right - left)[:, None, :]
        normal = np.stack((-direction[:, 1], direction[:, 0]), axis=1)[:, None, :]
        width = a[:, None, 2:]

        # Bilinear sampling tolerates sub-pixel offsets on an oblique 1 px line.
        def sample(offset, xy=xy, normal=normal):
            return cv.remap(mask, xy + normal * offset, None, cv.INTER_LINEAR) > 50

        # The incenter of a triangular outlet can be offset from the pipe axis.
        margin = np.maximum(1.3, a[:, 2:] * 0.39)
        ink = cv.remap(distance, xy, None, cv.INTER_LINEAR) <= margin
        sides = (sample(0.73 * width).mean(axis=1) + sample(-0.73 * width).mean(axis=1)) / 2
        flank = (sample(0.55 * width).mean(axis=1) + sample(-0.55 * width).mean(axis=1)) / 2
        # Leave a short space for a junction name at either end. A material
        # break in the middle still rejects the link.
        keep = (
            (ink.mean(axis=1) >= 0.76)
            & (ink[:, 18:-18].mean(axis=1) >= 0.94)
            & (sides <= 0.32)
            & (flank <= 0.36)
        )
        links.extend((int(i), int(j)) for i, j in batch[keep])
    return links


def fit_chord(mask, a, b):
    """Robust transverse profile fit. Avoid mistaking nearby dashes for an unbroken shaft."""
    delta = b[:2] - a[:2]
    span = float(np.linalg.norm(delta))
    unit = delta / span
    normal = np.array([-unit[1], unit[0]], np.float32)
    radius = float(max(a[2], b[2]))
    t = np.linspace(1.3 * a[2] / span, 1 - 1.3 * b[2] / span, 96, dtype=np.float32)
    extent = min(28, max(3, round(0.57 * radius)))
    sweep = np.arange(-extent, extent + 1, dtype=np.float32)
    axis = a[:2] + t[:, None] * delta
    xy = axis[:, None, :] + sweep[None, :, None] * normal
    profiles = cv.remap(mask, xy, None, cv.INTER_LINEAR)
    # Trim arrowheads, blank rows, wide overlaps and outlying annotation ink.
    hits = profiles > 82
    count = hits.sum(axis=1)
    if (count > 0).mean() < 0.73:
        return None
    use = (count > 0) & (count <= max(4.0, 0.86 * radius))
    mid = (hits * sweep).sum(axis=1) / np.maximum(count, 1)
    for _ in range(2):
        if use.sum() < len(t) * 0.48:
            return None
        u, v = t[use], mid[use]
        x, y = u.mean(), v.mean()
        k = float((v - y) @ (u - x) / max(1e-5, (u - x) @ (u - x)))
        c = float(y - k * x)
        use &= np.abs(mid - (k * t + c)) <= max(1.4, 0.11 * radius)
    if abs(c) > 0.48 * radius or abs(k + c) > 0.48 * radius:
        return None
    # Re-check support along one fitted straight line, with no dilation along its length.
    line = axis + (k * t + c)[:, None] * normal
    rays = line[:, None, :] + np.float32([-0.8, 0, 0.8])[None, :, None] * normal
    support = cv.remap(mask, rays, None, cv.INTER_LINEAR).max(axis=1) > 55
    if support.mean() < 0.75 or support[22:-22].mean() < 0.92:
        return None
    return normal * c, normal * (k + c)


def bypasses_mark(centers, a, b):
    """A long link may not jump over another junction to hide a broken span."""
    delta = b[:2] - a[:2]
    length = np.linalg.norm(delta)
    along = delta / length
    relative = centers[:, :2] - a[:2]
    projected = relative @ along
    deviation = np.abs(relative[:, 0] * along[1] - relative[:, 1] * along[0])
    radius = max(a[2], b[2])
    return np.any(
        (centers[:, 2] >= 0.82 * radius)
        & (projected >= 1.7 * radius)
        & (projected <= length - 1.7 * radius)
        & (deviation <= 0.65 * radius)
    )


def components(pairs):
    adj = defaultdict(set)
    for i, j in pairs:
        adj[i].add(j)
        adj[j].add(i)
    visited = set()
    for i in adj:
        if i in visited:
            continue
        todo = [i]
        part = set()
        while todo:
            v = todo.pop()
            if v not in part:
                part.add(v)
                todo.extend(adj[v] - part)
        visited.update(part)
        yield part, adj


def connect(p, links):
    # Mid-pipe arrowheads also have an inscribed radius, usually much
    # smaller than a repeated junction. Prefer the true end on the same ray.
    edges = set()
    for part, adj in components(links):
        if len(part) < 3:
            continue
        radius = float(np.median(sorted((p[k, 2] for k in part), reverse=True)[:5]))
        major = {k for k in part if p[k, 2] >= 0.76 * radius}
        if radius < 6 or len(major) < 3:
            continue
        chosen = set()
        for i in part:
            start = p[i, :2]
            selected = []
            for j in sorted(adj[i], key=lambda k: (k not in major, np.linalg.norm(p[k, :2] - start), k)):
                if i not in major and j not in major:
                    continue
                v = p[j, :2] - start
                length = np.linalg.norm(v)
                direction = v / length
                for idx, (prev, unit, span) in enumerate(selected):
                    if (
                        np.dot(direction, unit) < 0.97
                        or abs(direction[0] * unit[1] - direction[1] * unit[0]) * min(length, span)
                        > 0.85 * radius
                    ):
                        continue
                    # A smaller in-line marker followed by one of comparable
                    # size is often a direction arrow before a terminal symbol.
                    if prev not in major and length > span and p[j, 2] >= 0.95 * p[prev, 2]:
                        selected[idx] = (j, direction, length)
                    break
                else:
                    selected.append((j, direction, length))
            chosen.update((i, j) for j, _, _ in selected)
        edges.update((i, j) for i, j in chosen if i < j and (j, i) in chosen)
    return sorted(edges)


def symbols(dark, settings, gray=None):
    if settings.roi:
        x, y, w, h = settings.roi
        mask = dark[y : y + h, x : x + w]
    else:
        x = y = 0
        mask = dark
    if min(mask.shape) < 26:
        return None
    points = centers(mask)
    if points is None:
        return None
    if gray is not None and not settings.color and settings.denoise:
        # End symbols need dark cores. The narrow stroke between them may
        # only cover a fraction of a pixel on a scanned or blurred drawing.
        patch = gray[y : y + mask.shape[0], x : x + mask.shape[1]]
        cutoff = settings.threshold + round((255 - settings.threshold) * 0.4)
        mask = cv.inRange(patch, 0, cutoff)
    rough = supported(mask, points)
    if not 2 <= len(rough) <= 5000:
        return None
    fits = {}
    for i, j in rough:
        if bypasses_mark(points, points[i], points[j]):
            continue
        fit = fit_chord(mask, points[i], points[j])
        if fit is not None:
            fits[i, j] = fit
    edges = connect(points, fits)
    # Correct a terminal symbol's centre when its incenter is off the pipe axis.
    degree = defaultdict(int)
    for i, j in edges:
        degree[i] += 1
        degree[j] += 1
    for pair in edges:
        for k, shift in zip(pair, fits[pair]):
            if degree[k] == 1:
                points[k, :2] += shift
    if len(edges) < 2 or len(edges) > 4000:
        return None
    used = sorted({i for pair in edges for i in pair})
    ids = {k: i for i, k in enumerate(used)}
    coords = [(float(points[k, 0]) + x, float(points[k, 1]) + y) for k in used]
    return make_graph(coords, [(ids[i], ids[j]) for i, j in edges])
