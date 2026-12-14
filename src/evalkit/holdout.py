"""Separate layouts with branch, diagonal and curved segments for a final evaluation."""

import cv2 as cv
import numpy as np

from mapanalyzer.vision import Settings


def independent_cases(seed=88291, count=24, prefix="holdout"):
    for index in range(count):
        rng = np.random.default_rng(seed + index)
        kind = ["shaded", "narrow", "colour", "lowcontrast", "overprint", "broken"][index % 6]
        # Full-width collector and a smooth turn, fed by nonuniform side branches.
        x, y = (int(v) for v in rng.integers([920, 480], [1040, 570]))
        rad = int(rng.integers(42, 90))
        turn = [(x + rad * np.sin(t), y + rad * (1 - np.cos(t))) for t in np.linspace(0, np.pi / 2, 25)]
        paths = [[(55, y), *turn, (x + rad, 754)]]
        for u in range(150, 900, 178):
            a = u + int(rng.integers(-36, 36))
            b = int(rng.integers(55, 190))
            paths.append([(a, y), (a, 330), (a - 48, 270), (a - 48, b)])
            paths.append([(a - 86, 397), (a + 54, 397)])
        paths.extend([[(305, 660), (570, 660), (570, y)], [(570, 660), (742, 660), (742, y)]])
        rot = cv.getRotationMatrix2D((600, 400), rng.uniform(-3, 3), 1)
        routes = [[(rot @ [a, b, 1]).tolist() for a, b in path] for path in paths]
        img = np.full((800, 1200, 3), 249, np.uint8)
        for _ in range(24):
            u, v = (int(t) for t in rng.integers([10, 10], [1000, 685]))
            a, b = (int(t) for t in rng.integers([50, 54], [178, 102]))
            ink = (int(rng.integers(55, 167)),) * 3
            cv.rectangle(img, (u, v), (u + a, v + b), ink, 2 if kind == "overprint" else 1, cv.LINE_AA)
            cv.circle(img, (u + a // 2, v + b // 2), int(min(a, b) / 3), ink, 1, cv.LINE_AA)
            cv.putText(img, f"TK-{u}", (u, v - 3), cv.FONT_HERSHEY_SIMPLEX, 0.55, ink, 1, cv.LINE_AA)
        width = {"narrow": 1, "overprint": 2, "colour": 3}.get(kind, 5)
        color = {"colour": (25, 118, 216), "lowcontrast": (138,) * 3}.get(kind, (20,) * 3)
        for path in routes:
            cv.polylines(img, [np.rint(path).astype(np.int32)], False, color, width, cv.LINE_AA)
        if kind == "broken":
            for px in [248, 635, 875]:
                u, v, _ = np.rint(rot @ [px, y, 1]).astype(int).tolist() + [1]
                cv.rectangle(img, (u - 9, v - 6), (u + 9, v + 6), (245,) * 3, -1)
        if kind == "shaded":
            img = cv.GaussianBlur(img, (5, 5), 0.9)
            img = img.astype(float) * np.linspace(0.62, 0.99, 1200)[None, :, None]
        img = np.clip(img + rng.normal(0, 4, (*img.shape[:2], 1)), 0, 255).astype("uint8")
        yield (
            f"{prefix}-{kind}-{index:02}",
            cv.imencode(".jpg", img, [cv.IMWRITE_JPEG_QUALITY, 75])[1].tobytes(),
            routes,
            Settings(),
        )
