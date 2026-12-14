from pathlib import Path

import cv2 as cv
import numpy as np
import pytest

from mapanalyzer.guide import Mark, extract
from mapanalyzer.vision import Settings

EX = Path(__file__).resolve().parents[2] / "examples"


def sample(rows, *, invert=False):
    img = np.full((320, 700, 3), 255, np.uint8)
    for y, (color, width) in rows.items():
        cv.line(img, (50, y), (650, y), color, width, cv.LINE_AA)
    return cv.imencode(".png", 255 - img if invert else img)[1].tobytes()


def guides(keep, exclude):
    return [Mark(x=300, y=y, pipe=p) for p, ys in [(True, keep), (False, exclude)] for y in ys]


def check_rows(result, ys):
    assert len(result.graph.edges) == len(ys)
    for y in ys:
        points = [n for n in result.graph.nodes if abs(n.y - y) < 2]
        assert max(n.x for n in points) - min(n.x for n in points) >= 582


def test_full_page_and_inverse_scan():
    for invert in (False, True):
        image = sample(
            {60: ((140, 140, 140), 5), 100: ((140, 140, 140), 5), 200: ((35, 35, 35), 5)}, invert=invert
        )
        check_rows(extract(image, Settings(invert=invert), guides([60], [200])), [60, 100])


def test_multicolor_ignores_negative_and_retains_image_coordinates():
    image = sample(
        {40: ((225, 80, 55), 4), 100: ((225, 80, 55), 4), 150: ((20, 150, 15), 4), 210: ((190, 105, 50), 4)}
    )
    result = extract(image, Settings(roi=(20, 60, 660, 220)), guides([101, 150], [210]))
    check_rows(result, [100, 150])
    with pytest.raises(ValueError, match="範囲"):
        extract(image, Settings(roi=(20, 60, 660, 220)), guides([40], [210]))


def test_same_ink_uses_thickness_and_warns_on_indistinguishable_examples():
    image = sample(
        {45: ((25, 25, 25), 2), 100: ((25, 25, 25), 5), 150: ((25, 25, 25), 5), 220: ((25, 25, 25), 16)}
    )
    result = extract(image, Settings(), guides([100], [45, 220]))
    check_rows(result, [100, 150])
    assert len(result.notes) == 2
    same = extract(image, Settings(), guides([100], [150]))
    assert "似ています" in same.notes[0]


def test_blank_and_missing_positive():
    image = sample({})
    for pos in ([], [130]):
        with pytest.raises(ValueError, match="排水管"):
            extract(image, Settings(), guides(pos, [40]))


def test_pdf_png_with_same_points():
    for path in ["west.png", "west.pdf"]:
        result = extract((EX / path).read_bytes(), Settings(), guides([898], [55]))
        assert len(result.graph.edges) >= 40
        assert sum(n.x > 1680 and abs(n.y - 1070) < 5 for n in result.graph.nodes) == 1


def test_repeated_bays_remove_common_frames_and_protect_user_marks():
    from mapanalyzer.guide import marks_type

    points = marks_type.validate_json((EX / "repeated-marks.json").read_bytes())
    data = (EX / "repeated.jpg").read_bytes()
    before = extract(data, Settings(), points)
    after = extract(data, Settings(), points, patterns=True)
    assert 35 < len(after.graph.edges) < len(before.graph.edges) * 0.5
    assert any("区画" in s for s in after.notes)
    assert any(n.x > 1273 and abs(n.y - 714) < 5 for n in after.graph.nodes)
    # A positive mark on the very same frame vetoes automatic removal.
    protect = extract(data, Settings(), [*points, Mark(x=259, y=42, pipe=True)], patterns=True)
    assert any("見送り" in s for s in protect.notes)
    with pytest.raises(ValueError, match="除外線"):
        extract(data, Settings(), points[:1], patterns=True)


def test_thick_obstacle_support_never_bridges_white_space():
    img = np.full((270, 600, 3), 255, np.uint8)
    cv.line(img, (100, 30), (100, 235), (20, 20, 20), 12)
    cv.line(img, (50, 123), (550, 123), (20, 20, 20), 3)
    img[:, 290:302] = 255
    marks = [Mark(x=174, y=123, pipe=True), Mark(x=100, y=63, pipe=False)]
    g = extract(cv.imencode(".png", img)[1].tobytes(), Settings(), marks).graph
    assert len(g.edges) == 2
    for edge in g.edges:
        a, b = [g.nodes[i] for i in (edge.a, edge.b)]
        assert (a.x < 296) == (b.x < 296)
        assert abs(a.y - 123) <= 2 and abs(b.y - 123) <= 2


def test_midtone_is_conditional():
    from mapanalyzer.vision import analyze

    data = (EX / "grayworks.jpg").read_bytes()
    result = analyze(data, Settings())
    assert result["recommended"] == "midtones"
    g = result["results"]["midtones"]["graph"]
    assert 38 < len(g["edges"]) < 65
    assert any(n["x"] > 1270 and abs(n["y"] - 714) < 6 for n in g["nodes"])
    assert "midtones" not in analyze(data, Settings(color="#999999"))["results"]
