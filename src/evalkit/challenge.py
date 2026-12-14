"""Paired collector and bypass plans. No pipe metadata goes into the image reader."""

from itertools import pairwise
from math import dist

import cv2 as cv
import numpy as np

from mapanalyzer.vision import Settings

KINDS = ("base", "photocopy", "dash", "dual", "mixed", "gaps", "equipment")


def layouts(seed=777043, count=21, prefix="challenge"):
    """A new family of drawings with randomized branch counts and structure."""
    for i in range(count):
        rng = np.random.default_rng(seed + i)
        kind = KINDS[i % len(KINDS)]
        h, w = 940, 1520
        image = np.full((h, w, 3), 250, np.uint8)
        # Floor plan: dimensions, roads, stacked bays, rolling equipment, labels.
        for x in (55, 66, 1450, 1461):
            cv.line(image, (x, 40), (x, 875), (139,) * 3, 1)
        for y in (52, 62, 445, 478, 870, 882):
            cv.line(image, (60, y), (1460, y), (138,) * 3, 1)
        for x in range(110, 1420, 130):
            cv.line(image, (x, 33), (x, 65), (98,) * 3, 1)
            cv.putText(
                image, str(x - 110), (x + 5, 42), cv.FONT_HERSHEY_SIMPLEX, 0.5, (90,) * 3, 1, cv.LINE_AA
            )
        for j in range(2):
            x = 88
            while x < 1280:
                y = j * 410 + int(rng.integers(85, 130))
                a, b = map(int, rng.integers([148, 218], [303, 310]))
                ink = (int(rng.integers(89, 165)),) * 3
                wall = 1 if kind != "equipment" else 4
                if kind == "equipment":
                    ink = (31,) * 3
                cv.rectangle(image, (x, y), (x + a, y + b), ink, wall, cv.LINE_AA)
                cv.rectangle(image, (x + 9, y + 8), (x + a - 8, y + b - 8), ink, 1, cv.LINE_AA)
                for t in [0, 1]:
                    if rng.uniform() < 0.55:
                        cv.circle(image, (x + a // 2, y + 53 + 105 * t), 39, ink, wall, cv.LINE_AA)
                        cv.circle(image, (x + a // 2, y + 53 + 105 * t), 30, ink, 1, cv.LINE_AA)
                    else:
                        for p in range(x + 16, x + a - 20, 23):
                            cv.rectangle(
                                image, (p, y + 23 + 107 * t), (p + 17, y + 93 + 107 * t), ink, 1, cv.LINE_AA
                            )
                cv.putText(
                    image,
                    f"Unit {x:04d}",
                    (x + 15, y + b - 16),
                    cv.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    ink,
                    2,
                    cv.LINE_AA,
                )
                x += a + int(rng.integers(36, 95))
        # Two headers. Optional connecting risers, non-orthogonal branch tips,
        # alternating feeds and an actual final discharge leg.
        paths = []
        ys = [int(rng.integers(317, 382)), int(rng.integers(733, 790))]
        for j, y in enumerate(ys):
            paths.append([(144, y), (1240, y), (1346, y - 82), (1430, y - 82)])
            xs = [int(x + rng.integers(-30, 30)) for x in np.linspace(231, 1155, int(rng.integers(4, 7)))]
            for k, x in enumerate(xs):
                y0 = y - int(rng.integers(130, 210))
                m = 1 if k % 2 else -1
                paths.append([(x, y), (x, y0), (x + 50 * m, y0 - 51)])
                if rng.uniform() < 0.5:
                    paths.append([(x - 52, y - 74), (x + 63, y - 74)])
            if j:
                paths.append([(xs[0], y - 112), (xs[-1], y - 112)])
        if kind != "dual":
            for x in rng.choice([344, 644, 957, 1175], size=int(rng.integers(1, 4)), replace=False):
                x = int(x)
                paths.append([(x, ys[0]), (x, ys[1])])
        tilt = rng.uniform(-3.8, 3.8)
        matrix = cv.getRotationMatrix2D((760, 470), tilt, rng.uniform(0.93, 1.0))
        truth = [[(matrix @ [x, y, 1]).tolist() for x, y in path] for path in paths]
        for j, path in enumerate(truth):
            width = int(rng.integers(3, 8)) if kind == "mixed" else 4
            color = (31,) * 3 if kind != "dual" else ((177, 70, 10) if path[0][1] > 480 else (11, 116, 198))
            if kind == "dash":
                for a, b in pairwise(path):
                    length = dist(a, b)
                    for k in range(0, int(length), 33):
                        ends = [
                            tuple(
                                np.rint(np.array(a) + (np.array(b) - a) * min(1, x / length)).astype("int32")
                            )
                            for x in (k, k + 22)
                        ]
                        cv.line(image, *ends, color, width, cv.LINE_AA)
            else:
                cv.polylines(image, [np.rint(path).astype("int32")], False, color, width, cv.LINE_AA)
            if kind == "mixed" and len(path) == 3:
                # A symbol around the junction belongs to the drawing only.
                cv.circle(image, tuple(np.rint(path[0]).astype("int32")), 10, color, 2, cv.LINE_AA)
        if kind == "gaps":
            for a, b in [(1292, ys[1] - 40), (1292, ys[0] - 40)]:
                p = tuple(np.rint(matrix @ [a, b, 1]).astype("int32"))
                cv.circle(image, p, int(rng.integers(7, 15)), (250,) * 3, -1)
        if kind == "photocopy":
            image = cv.GaussianBlur(image, (7, 7), 1.3)
            image = image.astype(float) * np.linspace(0.58, 0.99, w)[None, :, None] + 17
        image = np.clip(image + rng.normal(0, rng.uniform(1, 7), (h, w, 1)), 0, 255).astype("uint8")
        data = cv.imencode(".jpg", image, [cv.IMWRITE_JPEG_QUALITY, int(rng.integers(57, 94))])[1].tobytes()
        yield f"{prefix}-{kind}-{i:02}", data, truth, Settings()
