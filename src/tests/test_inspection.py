import cv2 as cv
import numpy as np
import pytest

from mapanalyzer.inspection import inspect
from mapanalyzer.network import Operation, edit, make_graph
from mapanalyzer.vision import Settings


def sample():
    img = np.full((740, 930), 255, np.uint8)
    img[155:701, 300] = 0
    img[370:410, 300] = 255
    return img, make_graph([(300, 155), (300, 700)], [(0, 1)])


def encode(img):
    return cv.imencode(".png", img)[1].tobytes()


def test_find_blank_over_tile_boundary_and_cut_in_reverse_preserving_pipe():
    img, g = sample()
    g.nodes[0].inlet = True
    g.nodes[1].outlet = True
    g.edges[0].diameter = 450
    g.edges[0].closed = True
    report = inspect(encode(img), Settings(), g, radius=2)
    assert report.length == 545
    assert report.count == 1 and 35 <= report.unsupported <= 37
    span = report.spans[0]
    assert span.interior and span.edge == 0
    changed = edit(
        g,
        [
            Operation(
                action="cut",
                id=span.edge,
                x=span.end[0],
                y=span.end[1],
                to_x=span.start[0],
                to_y=span.start[1],
            )
        ],
    )
    assert len(g.edges) == 1 and len(changed.edges) == 2 and len(changed.nodes) == 4
    assert all(e.closed and e.manual and e.diameter == 450 and e.group == 0 for e in changed.edges)
    assert changed.nodes[0].inlet and changed.nodes[1].outlet
    assert not inspect(encode(img), Settings(), changed).count


@pytest.mark.parametrize("left,right", [(155, 385), (412, 412), (411.7, 412.1), (110, 404), (422, 810)])
def test_cut_rejects_an_invalid_interval(left, right):
    _, g = sample()
    with pytest.raises(ValueError):
        edit(g, [Operation(action="cut", id=0, x=300, y=left, to_x=300, to_y=right)])
    assert g.edges[0].b == 1


def test_scan_inverted_strokes_and_exclude_other_colors():
    img, g = sample()
    plain = inspect(encode(img), Settings(), g)
    assert plain == inspect(encode(255 - img), Settings(invert=True), g)
    color = cv.cvtColor(img, cv.COLOR_GRAY2BGR)
    color[370:410, 300] = (255, 0, 0)
    data = encode(color)
    assert inspect(data, Settings(), g).count == 0
    assert inspect(data, Settings(color="#000000"), g) == plain
    assert inspect(data, Settings(color="#000000"), g, minimum=80).count == 0


def test_unmarked_edge_at_boundary_is_flagged_but_not_offered_for_cut():
    img, g = sample()
    img[:200] = 255
    r = inspect(encode(img), Settings(), g)
    assert not r.spans[0].interior
    assert r.spans[0].start == g.nodes[0].xy
    g.nodes[1].y = 910
    with pytest.raises(ValueError, match="範囲外"):
        inspect(encode(img), Settings(), g)
