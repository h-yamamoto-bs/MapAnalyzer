"""Label four strokes on an independent synthetic plant, then compare extraction.

Run as a module from the project root with PYTHONPATH=src. There is no label
lookup inside MapAnalyzer. These marks are supplied to /guide by the caller.
"""

import csv
import json
import random
from statistics import mean

import cv2 as cv
import numpy as np

from evalkit.benchmark import EX, ROOT, score, truth_graph
from mapanalyzer.guide import Mark, extract
from mapanalyzer.vision import Settings, analyze

CONDITIONS = ("pale", "wide", "narrow", "colors", "shadow", "occluded", "identical")
W, H = 1320, 840


def plant(style, seed):
    rng = random.Random(seed)
    p, q = rng.randint(344, 376), rng.randint(453, 490)
    cols = [i + rng.randint(-26, 26) for i in (176, 356, 568, 742, 943, 1117)]
    paths = [[(94, p), (1165, p), (1235, p + 70), (1235, 714), (1280, 714)], [(130, q), (1137, q)]]
    for i, x in enumerate(cols):
        top = rng.randint(128, 209) if i != 2 else p
        bottom = rng.randint(611, 744) if i != 4 else q
        paths.append([(x, top), (x, bottom)])
    paths += [
        [(cols[0], 252), (cols[1], 252)],
        [(cols[2] - 65, 580), (cols[3], 580)],
        [(cols[3], 302), (cols[4], 302)],
        [(cols[5] - 75, 582), (cols[5] + 52, 582)],
    ]
    target = np.zeros((H, W), np.uint8)
    for path in paths:
        cv.polylines(target, [np.int32(path)], False, 1)
    bg = rng.randint(241, 254)
    img = np.full((H, W, 3), bg, np.uint8)
    wall = (rng.randint(20, 45),) * 3
    colors = [(rng.randint(136, 165),) * 3] * 2
    weight = rng.choice([4, 5, 6])
    pen = rng.randint(2, 4)
    if style in ("wide", "narrow", "identical"):
        colors = [wall] * 2
        if style == "wide":
            weight, pen = rng.choice([6, 7, 8]), 2
        elif style == "narrow":
            weight, pen = 3, rng.choice([9, 10, 11])
        else:
            pen = weight
    if style == "colors":
        colors = [(168, 65, 17), (60, 144, 21)]
        wall = (18, 97, 182)
    light = (194, 194, 194)
    cv.rectangle(img, (36, 42), (1292, 800), wall, pen, cv.LINE_AA)
    for x in range(54, 1292, 75):
        cv.line(img, (x, 51), (x, 60), light, 1)
    for i in range(3):
        for j in range(2):
            x = 80 + i * 390 + rng.randint(-7, 7)
            y = (88, 527)[j] + rng.randint(-6, 6)
            cv.rectangle(img, (x, y), (x + 324, y + 214), wall, pen, cv.LINE_AA)
            cv.rectangle(img, (x + 10, y + 10), (x + 314, y + 204), light, 1, cv.LINE_AA)
            for k in range(4):
                u = x + 24 + 72 * k
                cv.rectangle(img, (u, y + 29), (u + 54, y + 83), wall, pen, cv.LINE_AA)
                cv.line(img, (u, y + 29), (u + 54, y + 83), light, 1, cv.LINE_AA)
                cv.circle(img, (u + 27, y + 161), 23, wall, pen, cv.LINE_AA)
            cv.putText(
                img,
                "AREA " + str(i + 3 * j + 1),
                (x + 108, y + 120),
                cv.FONT_HERSHEY_SIMPLEX,
                0.7,
                wall,
                2,
                cv.LINE_AA,
            )
    cv.putText(img, "OUTFALL", (1160, 757), cv.FONT_HERSHEY_SIMPLEX, 0.67, wall, 2, cv.LINE_AA)
    for i, path in enumerate(paths):
        cv.polylines(img, [np.int32(path)], False, colors[i % 2], weight, cv.LINE_AA)
    if style == "occluded":
        for x in [291, 664, 1019]:
            cv.line(img, (x, p - 49), (x, p + 41), wall, 14, cv.LINE_AA)
    if style == "shadow":
        bg = np.linspace(0.66, 1.0, W)
        blur = cv.GaussianBlur(img, (5, 5), 1)
        noise = np.random.default_rng(seed).normal(0, 6, (H, W, 1))
        img = np.clip(blur * bg[None, :, None] + noise, 0, 255).astype(np.uint8)
    quality = rng.randint(69, 94)
    data = cv.imencode(".jpg", img, [cv.IMWRITE_JPEG_QUALITY, quality])[1].tobytes()
    marks = [
        Mark(x=x, y=y + rng.randint(-1, 1), pipe=good)
        for x, y, good in [(480, p, True), (850, q, True), (465, 42, False), (844, 800, False)]
    ]
    return data, marks, target, truth_graph(paths)


def report(n, start, path):
    rows = []
    for condition in CONDITIONS:
        by_mode = {"auto": [], "guided": [], "patterns": []}
        for seed in range(start, start + n):
            data, marks, target, ref = plant(condition, seed)
            s = Settings()
            doc = analyze(data, s)
            key = doc["recommended"]
            graphs = {"auto": doc["results"][key]["graph"]}
            for mode in ("guided", "patterns"):
                try:
                    graphs[mode] = extract(data, s, marks, patterns=mode == "patterns").graph.model_dump()
                except ValueError:
                    graphs[mode] = {"nodes": [], "edges": []}
            for mode, g in graphs.items():
                metrics = score(g, target, ref)
                by_mode[mode].append(metrics)
                rows.append(
                    dict(
                        style=condition,
                        seed=seed,
                        mode=mode,
                        method=key if mode == "auto" else mode,
                        **metrics,
                    )
                )
        print(
            condition,
            *(
                " ".join(
                    [mode]
                    + [f"{mean(r[k] for r in results):.2%}" for k in ("f1", "junction_f1", "reachable_pairs")]
                )
                for mode, results in by_mode.items()
            ),
            flush=True,
        )
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def example():
    for name, style in [("grayworks", "pale"), ("repeated", "identical")]:
        data, points, _, _ = plant(style, 77253)
        (EX / (name + ".jpg")).write_bytes(data)
        (EX / (name + "-marks.json")).write_text(
            json.dumps([p.model_dump() for p in points], indent=2) + "\n"
        )


if __name__ == "__main__":
    example()
    report(20, 619481287, ROOT / "docs" / "accuracy-guided.csv")
