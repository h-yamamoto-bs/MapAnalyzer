"""Evaluate straight schematic pipes with junctions, arrows, labels and hatching."""

import csv
import random
from collections import defaultdict
from statistics import mean

import cv2 as cv
import numpy as np

from evalkit.benchmark import EX, ROOT, score
from mapanalyzer.vision import Settings, analyze, recommend

TYPES = ("header", "oblique", "copy", "overpass", "hollow", "missing", "covered")
W, H = 1500, 920


def drawing(style, seed):
    rng = random.Random(seed)
    image = np.full((H, W), rng.randint(247, 255), np.uint8)
    truth = np.zeros_like(image)
    reference = defaultdict(set)
    radius = rng.randint(8, 16)
    ink, width = rng.randint(7, 38), rng.choice([1, 2, 2, 3])
    jitter = 49 if style == "oblique" else 0
    cols = [x + rng.randint(-17, 17) for x in (154, 473, 813, 1121)]
    rows = [y + rng.randint(-15, 15) for y in (200, 440, 709)]
    nodes = [(x + rng.randint(-jitter, jitter), y + rng.randint(-jitter, jitter)) for y in rows for x in cols]
    nodes.append((1380, rows[2]))
    edges = [(i, i + 4) for i in range(8)] + [(8, 9), (9, 10), (10, 11), (11, 12)]
    edges.extend((i, i + 1) for i in range(4, 7) if rng.random() < 0.64)
    if style == "overpass":
        # These two networks pass over each other without sharing a node.
        nodes.extend([(72, 574), (628, 574), (1265, 574), (1265, 260)])
        edges.extend([(13, 14), (14, 15), (16, 15)])

    def label(s, x, y, size=0.55, bold=1, tone=45):
        cv.putText(image, s, (x, y), cv.FONT_HERSHEY_SIMPLEX, size, tone, bold, cv.LINE_AA)

    cv.rectangle(image, (32, 32), (W - 32, H - 32), 80, 2)
    cv.line(image, (32, 103), (W - 32, 103), 90, 1)
    cv.line(image, (32, 803), (W - 32, 803), 90, 1)
    label("PROCESS DRAINAGE   /   COLLECTION NETWORK", 66, 78, 0.90, 2)
    label("SCHEMATIC    SD - 04", 1162, 76, 0.65)
    label("UNIT 04     |     SERVICE BUILDING", 66, 857, 0.68, 2)
    label("ALL DIMENSIONS INDICATIVE      /      NOT TO SCALE", 875, 855, 0.56)
    for i in range(6):
        c, r = i % 3, i // 3
        x, y = (cols[c] + cols[c + 1]) // 2, (rows[r] + rows[r + 1]) // 2
        half = rng.randint(70, 89)
        cv.rectangle(image, (x - half, y - 54), (x + half, y + 54), 59, 2, cv.LINE_AA)
        for off in range(-half - 108, half, 14):
            ok, a, b = cv.clipLine(
                (x - half, y - 54, 2 * half, 108), (x + off, y + 54), (x + off + 108, y - 54)
            )
            if ok:
                cv.line(image, a, b, 108, 1, cv.LINE_AA)
        cv.rectangle(image, (x - 48, y - 16), (x + 48, y + 16), 250, -1)
        label("BAY 0" + str(i + 1), x - 37, y + 6, 0.57)
        anchor = nodes[4 * (r + 1) + c]
        for t in np.arange(0.0, 0.86, 0.09):
            a, b = [tuple(round(q + (p - q) * u) for q, p in zip((x, y + 49), anchor)) for u in (t, t + 0.04)]
            cv.line(image, a, b, 90, 1, cv.LINE_AA)
        cv.rectangle(image, (x - 8, y + 39), (x + 8, y + 55), ink, -1)
    for i, (a, b) in enumerate(edges):
        p, q = nodes[a], nodes[b]
        reference[p].add(q)
        reference[q].add(p)
        cv.line(truth, p, q, 1)
        v = np.array(q, dtype=float) - p
        direction = v / np.linalg.norm(v)
        normal = np.array([-direction[1], direction[0]])
        gap = rng.uniform(0.08, 0.17) if i < 8 and rng.random() < 0.75 else 0
        end = tuple(np.rint(q - gap * v).astype(int))
        cv.line(image, p, end, ink, width, cv.LINE_AA)
        marker = p + rng.uniform(0.37, 0.57) * v
        side = radius * rng.uniform(0.43, 0.83)
        arrow = [
            marker + direction * side,
            marker - direction * side - normal * side,
            marker - direction * side + normal * side,
        ]
        cv.fillConvexPoly(image, np.rint(arrow).astype(np.int32), ink, cv.LINE_AA)
        tx, ty = np.rint(marker - normal * 15).astype(int)
        label("P" + str(i + 1).zfill(2), tx if i < 8 else tx - 13, ty, 0.51, 1, 70)
    if style == "covered":
        for i in rng.sample(range(12), 3):
            a, b = edges[i]
            u = np.asarray(nodes[a])
            delta = np.asarray(nodes[b]) - u
            x, y = (tuple(np.rint(u + t * delta).astype(int)) for t in (0.31, 0.51))
            cv.line(image, x, y, 252, 32)
    missing = set(rng.sample(range(12), 4)) if style == "missing" else set()
    for i, (x, y) in enumerate(nodes):
        if i == 12:
            # The outlet uses a distinct symbol. Its centre is on the pipe.
            triangle = [(x - radius, y - radius), (x + radius, y - radius), (x, y + radius)]
            cv.fillConvexPoly(image, np.int32(triangle), ink, cv.LINE_AA)
            label("OUTFALL", x - 46, y + 43, 0.60, 2)
            continue
        if i in missing:
            label("J" + str(i + 1).zfill(2), x + radius + 5, y - 12, 0.58, 1)
            continue
        if style == "hollow" and i % 3 != 0:
            cv.circle(image, (x, y), radius, 252, -1)
            cv.circle(image, (x, y), radius, ink, 2, cv.LINE_AA)
        else:
            cv.circle(image, (x, y), radius, ink, -1, cv.LINE_AA)
        label("J" + str(i + 1).zfill(2), x + radius + 5, y - 12, 0.58, 1)
    if style == "copy":
        noise = np.random.default_rng(seed).normal(0, 12, image.shape)
        image = np.uint8(np.clip(cv.GaussianBlur(image, (5, 5), 0.82) + noise, 0, 255))
    quality = rng.randint(45, 67) if style == "copy" else rng.randint(84, 97)
    data = cv.imencode(".jpg", image, [cv.IMWRITE_JPEG_QUALITY, quality])[1].tobytes()
    return data, truth, reference


def evaluate(first, count, path):
    rows = []
    for style in TYPES:
        results = defaultdict(list)
        for seed in range(first, first + count):
            data, truth, reference = drawing(style, seed)
            res = analyze(data, Settings())
            previous = {k: v for k, v in res["results"].items() if k != "symbols"}
            prior = recommend(previous, Settings())[0]
            for mode, key in [
                ("initial", res["recommended"]),
                ("prior", prior),
                ("pixel", "pixel"),
                ("symbols", "symbols"),
            ]:
                candidate = res["results"].get(key)
                graph = candidate["graph"] if candidate else {"nodes": [], "edges": []}
                measures = score(graph, truth, reference)
                row = dict(
                    style=style, seed=seed, mode=mode, method=key, detected=int(bool(candidate)), **measures
                )
                rows.append(row)
                results[mode].append(row)
        for mode, group in results.items():
            print(
                style,
                mode,
                sum(r["detected"] for r in group),
                *[f"{mean(r[k] for r in group):.2%}" for k in ("f1", "junction_f1", "reachable_pairs")],
                flush=True,
            )
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    (EX / "symbols.jpg").write_bytes(drawing("header", 124167)[0])
    evaluate(412078935, 20, ROOT / "docs" / "accuracy-symbols.csv")
