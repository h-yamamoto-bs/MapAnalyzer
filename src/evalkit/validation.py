"""Fixed evaluation suite: non-orthogonal runs, pitched meshes, varied backgrounds."""

import cv2 as cv
import numpy as np

from mapanalyzer.vision import Settings


def validation_cases(seed=930081, count=36, prefix="validation"):
    for index in range(count):
        rng = np.random.default_rng(seed + index)
        kind = ["solid", "pencil", "colour", "faint", "same-weight", "break"][index % 6]
        h, w = 890, 1360
        mat = np.full((h, w, 3), 246, np.uint8)
        # Plant boundaries, service road, repeated equipment and dimension strings.
        for x in (42, 56, 1280, 1294):
            cv.line(mat, (x, 36), (x, 835), (143,) * 3, 2)
        for j in range(3):
            for i in range(4):
                x, y = 92 + i * 300, 60 + j * 264
                a, b = rng.integers([155, 148], [269, 230])
                ink = (int(rng.integers(85, 201)),) * 3 if kind != "same-weight" else (37,) * 3
                weight = int(rng.integers(1, 3)) if kind != "same-weight" else 4
                cv.rectangle(mat, (x, y), (x + a, y + b), ink, weight, cv.LINE_AA)
                if (i + j) % 2:
                    for r in (41, 49):
                        cv.circle(mat, (x + 88, y + 95), r, ink, 2, cv.LINE_AA)
                else:
                    for e in range(0, a - 10, 19):
                        cv.line(mat, (x + e, y), (x + e, y + 45), ink, 1, cv.LINE_AA)
                cv.putText(
                    mat,
                    f"AREA {i + 1}-{j + 1}",
                    (x + 20, y + b - 24),
                    cv.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    ink,
                    2,
                    cv.LINE_AA,
                )
        shift = int(rng.integers(-30, 30))
        xs = sorted(rng.integers([168, 394, 650, 904], [240, 486, 740, 976]).tolist())
        paths = [[(108, 651 + shift), (1015, 651 + shift), (1150, 511 + shift), (1258, 511 + shift)]]
        for i, x in enumerate(xs):
            paths.append([(x - 53, 110 + shift), (x, 181 + shift), (x, 651 + shift)])
            paths.append([(x - 86, 519 + shift), (x + 80, 519 + shift)])
        paths.append([(xs[0], 256 + shift), (xs[-1], 256 + shift)])
        paths.append([(xs[1], 392 + shift), (xs[-1], 392 + shift)])
        paths.append([(1070, 117), (1150, 197), (1150, 511 + shift)])
        rot = cv.getRotationMatrix2D((660, 440), rng.uniform(-7, 7), rng.uniform(0.89, 1.02))
        truth = [[(rot @ [x, y, 1]).tolist() for x, y in path] for path in paths]
        weight = {"pencil": 1, "same-weight": 4}.get(kind, int(rng.integers(4, 9)))
        color = {"colour": (178, 53, 27), "faint": (151,) * 3, "same-weight": (37,) * 3}.get(
            kind, (19,) * 3
        )
        for path in truth:
            cv.polylines(mat, [np.rint(path).astype("int32")], False, color, weight, cv.LINE_AA)
        if kind == "break":
            for x in [589, 996]:
                a, b = np.rint(rot @ [x, 651 + shift, 1]).astype(int)
                cv.circle(mat, (a, b), int(rng.integers(9, 15)), (245,) * 3, -1)
        if index % 3 == 0:
            mat = cv.GaussianBlur(mat, (3, 3), 0.7)
        noisy = np.clip(mat.astype(float) + rng.normal(0, rng.uniform(2, 9), (h, w, 1)), 0, 255).astype(
            np.uint8
        )
        yield (
            f"{prefix}-{kind}-{index:02}",
            cv.imencode(".jpg", noisy, [cv.IMWRITE_JPEG_QUALITY, int(rng.integers(62, 93))])[1].tobytes(),
            truth,
            Settings(),
        )
