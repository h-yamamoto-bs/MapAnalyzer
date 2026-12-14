from math import dist
from pathlib import Path

import cv2 as cv
import numpy as np
import pytest

from mapanalyzer.follow import follow
from mapanalyzer.network import Operation, adjacency, edit, make_graph
from mapanalyzer.vision import Settings


def curved(gap=0, invert=False):
    img = np.full((400, 550), 255, np.uint8)
    cv.polylines(img, [np.int32([(40, 40), (400, 40), (400, 320), (510, 210)])], False, 0, 5)
    cv.line(img, (40, 180), (520, 180), 70, 2)
    if gap:
        img[100 : 100 + gap, 300:450] = 255
    return cv.imencode(".png", 255 - img if invert else img)[1].tobytes()


@pytest.mark.parametrize("gap,invert", [(0, False), (18, True), (44, False)])
def test_follows_elbow_through_crossing_and_measures_blank(gap, invert):
    route = follow(curved(gap, invert), Settings(invert=invert), [(40, 40), (510, 210)])
    assert 770 < route.length < 820
    assert route.unsupported == pytest.approx(max(gap - 2, 0), abs=1)
    assert min(dist(v, (400, 40)) for v in route.points) < 7
    assert min(dist(v, (400, 320)) for v in route.points) < 11


def test_exact_waypoint_and_bounds():
    curve = curved()
    points = [(40, 40), (400, 40), (400, 320), (510, 210)]
    path = follow(curve, Settings(), points)
    assert all(p in path.points for p in points)
    with pytest.raises(ValueError):
        follow(curve, Settings(), [(0, 0), (900, 310)])
    with pytest.raises(ValueError):
        follow(curve, Settings(), [(40, 40), (41, 40)])


def test_route_split_only_ends_preserve_existing_groups():
    g = make_graph(
        [(10, 20), (400, 20), (10, 300), (400, 300), (10, 190), (400, 190)], [(0, 1), (2, 3), (4, 5)]
    )
    pts = [(40, 22), (188, 126), (188, 299)]
    v = edit(g, [Operation(action="route", points=pts, diameter=246)])
    assert len(v.edges) == 7 and len(v.groups) == 4
    assert [e.diameter for e in v.edges[-2:]] == [246, 246]
    assert v.edges[-1].group == v.edges[-2].group
    assert sum(len(a) == 3 for a in adjacency(v).values()) == 2
    assert v.edges[2].model_dump() == g.edges[2].model_dump()
    assert len(g.edges) == 3


def test_follow_pdf_real_anchor_gap():
    doc = Path(__file__).resolve().parents[2] / "examples" / "break.pdf"
    path = follow(doc.read_bytes(), Settings(), [(1040, 898), (1069, 898)])
    assert len(path.points) == 2 and path.length == 29 and path.unsupported == 18
