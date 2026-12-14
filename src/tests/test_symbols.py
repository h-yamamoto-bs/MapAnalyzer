from math import dist

import cv2 as cv
import numpy as np
import pytest

from evalkit.schematic import drawing, score
from mapanalyzer.network import Graph, adjacency, open_components
from mapanalyzer.symbols import bypasses_mark, symbols
from mapanalyzer.vision import Settings, analyze


@pytest.mark.parametrize("style", ["header", "oblique", "hollow", "overpass"])
def test_arrowheads_labels_and_unmarked_crossings(style):
    data, truth, reference = drawing(style, 59403)
    result = analyze(data, Settings())
    g = result["results"]["symbols"]["graph"]
    measures = score(g, truth, reference)
    assert measures["f1"] > 0.985
    assert measures["junction_f1"] == 1
    assert measures["reachable_pairs"] == 1
    assert measures["incorrect_pairs"] == 0
    assert measures["cycles"] == measures["reference_cycles"]
    assert measures["parts"] == (2 if style == "overpass" else 1)
    assert len(g["edges"]) == sum(map(len, reference.values())) // 2


def test_disconnected_middle_cannot_be_skipped_and_roi_keeps_page_coordinates():
    mask = np.zeros((460, 1240), np.uint8)
    positions = [(u, 227) for u in (101, 315, 527, 714, 924, 1138)]
    cv.line(mask, positions[0], positions[-1], 255, 2)
    cv.line(mask, (590, 227), (637, 227), 0, 6)
    for p in positions:
        cv.circle(mask, p, 12, 255, -1)
    model = symbols(mask, Settings(roi=(40, 131, 1160, 212)))
    assert model is not None and len(model.edges) == 4
    assert len(set(open_components(adjacency(model)).values())) == 2
    assert all(min(dist(n.xy, p) for p in positions) < 1 for n in model.nodes)
    assert sorted(map(len, adjacency(model).values())) == [1, 1, 1, 1, 2, 2]
    points = np.float32([(0, 0, 12), (40, 0, 8), (110, 0, 12), (230, 0, 12)])
    assert bypasses_mark(points, points[0], points[3])
    assert not bypasses_mark(points, points[0], points[2])


@pytest.mark.parametrize("radius", [0, 2, 12, 40])
def test_plain_bars_no_marker_network(radius):
    mask = np.zeros((300, 650), np.uint8)
    if radius:
        for x in (55, 200, 380, 590):
            cv.line(mask, (x, 36), (x, 254), 255, radius)
        cv.line(mask, (30, 155), (620, 155), 255, radius)
    assert symbols(mask, Settings()) is None


def test_hatched_squares_and_labels_are_not_pipes():
    data, _, ref = drawing("header", 124167)
    result = analyze(data, Settings())
    assert result["recommended"] == "symbols"
    graph = Graph.model_validate(result["results"]["symbols"]["graph"])
    assert len(graph.nodes) == len(ref) == 13 and len(graph.edges) == 14
    assert all(min(dist(n.xy, p) for p in ref) < 1 for n in graph.nodes)
