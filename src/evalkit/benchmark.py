"""Independent one-pixel centreline and graph connectivity tests. No generated truth is sent to the API."""

import csv
import json
from collections import defaultdict
from itertools import combinations, pairwise
from math import dist
from pathlib import Path
from statistics import mean

import cv2 as cv
import numpy as np

from mapanalyzer.vision import Settings, analyze

ROOT = Path(__file__).resolve().parents[2]
EX = ROOT / "examples"
SCORES = ROOT / "docs" / "accuracy.csv"
RADIUS = 3
N = 8


def truth_graph(paths):
    # Split reference segments analytically at all geometric intersections.
    def sub(p, q):
        return p[0] - q[0], p[1] - q[1]

    def cross(u, v):
        return u[0] * v[1] - u[1] * v[0]

    def key(p):
        return tuple(round(float(v), 3) for v in p)

    segs = [(a, b) for path in paths for a, b in pairwise(path)]
    points = [{key(a), key(b)} for a, b in segs]
    for (i, (a, b)), (j, (c, d)) in combinations(enumerate(segs), 2):
        u = sub(b, a)
        v = sub(d, c)
        det = cross(u, v)
        if abs(det) < 1e-6:
            continue
        t = cross(sub(c, a), v) / det
        f = cross(sub(c, a), u) / det
        if -1e-6 <= t <= 1.000001 and -1e-6 <= f <= 1.000001:
            p = key((a[0] + t * u[0], a[1] + t * u[1]))
            points[i].add(p)
            points[j].add(p)
    adj = defaultdict(set)
    for (a, b), ps in zip(segs, points):
        line = sorted(ps, key=lambda p: dist(p, a))
        for p, q in pairwise(line):
            adj[p].add(q)
            adj[q].add(p)
    return adj


def count_parts(adj):
    ids = {}
    for i in adj:
        if i in ids:
            continue
        stack = [i]
        while stack:
            v = stack.pop()
            if v not in ids:
                ids[v] = i
                stack.extend(adj[v])
    return ids


def score(graph, truth, ref):
    pred = np.zeros_like(truth)
    coords = {n["id"]: (n["x"], n["y"]) for n in graph["nodes"]}
    adj = defaultdict(set)
    for e in graph["edges"]:
        a, b = e["a"], e["b"]
        adj[a].add(b)
        adj[b].add(a)
        cv.line(pred, tuple(np.rint(coords[a]).astype(int)), tuple(np.rint(coords[b]).astype(int)), 1)

    def frac(a, b):
        return a / b if b else 0

    ker = cv.getStructuringElement(cv.MORPH_ELLIPSE, (2 * RADIUS + 1, 2 * RADIUS + 1))
    precision = frac(int((pred & cv.dilate(truth, ker)).sum()), int(pred.sum()))
    r = frac(int((truth & cv.dilate(pred, ker)).sum()), int(truth.sum()))

    def f1(x, y):
        return frac(2 * x * y, x + y)

    # One-to-one matching, greedy by distance, identical vertex degree required.
    forks = {i for i in adj if len(adj[i]) >= 3}
    target = {i for i in ref if len(ref[i]) >= 3}
    candidates = sorted(
        (dist(coords[a], b), a, b)
        for a in forks
        for b in target
        if len(adj[a]) == len(ref[b]) and dist(coords[a], b) <= 6
    )
    used = set()
    hit = set()
    for _, a, b in candidates:
        if a not in used and b not in hit:
            used.add(a)
            hit.add(b)
    parts = count_parts(adj)
    expected = count_parts(ref)
    ends = [p for p in ref if len(ref[p]) == 1]
    matched = {}
    for p in ends:
        if not coords:
            continue
        n = min(coords, key=lambda i: dist(coords[i], p))
        if dist(p, coords[n]) <= 9:
            matched[p] = parts.get(n)
    pairs = [(a, b) for a, b in combinations(ends, 2) if expected[a] == expected[b]]
    reached = sum(a in matched and b in matched and matched[a] == matched[b] for a, b in pairs)
    return {
        "precision": precision,
        "recall": r,
        "f1": f1(precision, r),
        "junction_f1": frac(2 * len(hit), len(forks) + len(target)),
        "reachable_pairs": frac(reached, len(pairs)),
        "parts": len(set(parts.values())),
        "reference_parts": len(set(expected.values())),
        "cycles": len(graph["edges"]) - len(adj) + len(set(parts.values())),
        "reference_cycles": sum(map(len, ref.values())) // 2 - len(ref) + len(set(expected.values())),
    }


def variations():
    """Additional independent layouts with varied noise, widths, geometry and distractors."""
    for i in range(N):
        rng = np.random.default_rng(3301 + i)
        x, y = map(int, rng.integers([190, 215], [280, 295]))
        paths = [
            [(65, y), (820, y), (940, y + 120), (940, 620), (1090, 620)],
            [(x, 90), (x, 575)],
            [(x, 420), (700, 420), (700, 110)],
            [(470, 95), (470, 566)],
            [(x, 140), (700, 140)],
            [(790, 533), (940, 533)],
            [(82, 507), (x, 507)],
        ]
        for name, gray, width, noise, background in [
            ("clean", 26, 5, 1, 172),
            ("fine", 25, 1, 2, 159),
            ("angled", 45, 4, 9, 139),
            ("dark-walls", 31, 5, 4, 51),
            ("equal-stroke", 45, 3, 3, 45),
            ("faded", 149, 6, 7, 188),
            ("blue", 110, 3, 3, 80),
            ("dash-raster", 25, 5, 1, 175),
        ]:
            img = np.full((700, 1150, 3), 248, np.uint8)
            for col in range(6):
                for row in range(3):
                    u = 25 + col * 175
                    v = 35 + row * 202
                    ink = (background,) * 3
                    cv.rectangle(
                        img, (u, v), (u + 146, v + 148), ink, 3 if name == "equal-stroke" else 1, cv.LINE_AA
                    )
                    for k in range(5):
                        cv.line(img, (u + k * 28, v), (u + k * 28, v + 65), ink, 1, cv.LINE_AA)
                    cv.putText(
                        img,
                        f"P-{row}{col}",
                        (u + 7, v + 111),
                        cv.FONT_HERSHEY_SIMPLEX,
                        0.83,
                        ink,
                        2,
                        cv.LINE_AA,
                    )
            for path in paths:
                for a, b in pairwise(path):
                    ink = (199, 122, 0) if name == "blue" else (gray,) * 3
                    if name == "dash-raster":
                        length = dist(a, b)
                        for j in range(0, int(length), 35):
                            ends = [
                                tuple(
                                    np.rint(np.array(a) + (np.array(b) - a) * min(k / length, 1)).astype(
                                        int
                                    )
                                )
                                for k in (j, j + 21)
                            ]
                            cv.line(img, *ends, ink, width, cv.LINE_AA)
                    else:
                        cv.line(img, a, b, ink, width, cv.LINE_AA)
            target = paths
            if name == "angled":
                rot = cv.getRotationMatrix2D((575, 350), rng.uniform(-5, 5), 1)
                img = cv.warpAffine(img, rot, (1150, 700), borderValue=(255, 255, 255))
                target = [[(rot @ [a, b, 1]).tolist() for a, b in path] for path in paths]
            img = np.clip(img.astype(float) + rng.normal(0, noise, (*img.shape[:2], 1)), 0, 255).astype(
                "uint8"
            )
            yield f"{name}-{i:02}", cv.imencode(".png", img)[1].tobytes(), target, Settings()
            if name in ("faded", "fine"):
                yield (
                    f"{name}-tuned-{i:02}",
                    cv.imencode(".png", img)[1].tobytes(),
                    target,
                    Settings(threshold=183 if name == "faded" else 100, width=1 if name == "fine" else 3),
                )


def cases():
    truth = json.loads((EX / "truth.json").read_text())
    for path in sorted(EX.glob("*")):
        if path.stem in truth:
            yield path.name, path.read_bytes(), truth[path.stem], Settings()
    yield from variations()
    from evalkit.holdout import independent_cases

    yield from independent_cases()
    from evalkit.validation import validation_cases

    yield from validation_cases()
    yield from validation_cases(seed=6418301, count=60, prefix="final")


def main():
    rows = []
    for name, data, paths, settings in cases():
        result = analyze(data, settings)
        truth = np.zeros((result["height"], result["width"]), np.uint8)
        for path in paths:
            cv.polylines(truth, [np.rint(path).astype("int32")], False, 1)
        ref = truth_graph(paths)
        for k, v in result["results"].items():
            metrics = score(v["graph"], truth, ref)
            rows.append(
                dict(
                    case=name,
                    method=k,
                    initial=int(k == result["recommended"]),
                    **{k: round(v, 5) for k, v in metrics.items()},
                    gaps=len(v["gaps"]),
                )
            )
    with SCORES.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    groups = defaultdict(lambda: defaultdict(list))
    for row in rows:
        group = row["case"].rsplit("-", 1)[0]
        groups[group][row["method"]].append(row)
    for name, methods in groups.items():
        print(
            name,
            " ".join(
                f"{k} {mean(r['f1'] for r in rs):.3f}/{mean(r['junction_f1'] for r in rs):.3f}/{mean(r['reachable_pairs'] for r in rs):.3f}"
                for k, rs in methods.items()
            ),
        )


if __name__ == "__main__":
    main()
