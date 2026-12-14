from math import sqrt

import pytest

from mapanalyzer.compare import Comparison, compare, coverage
from mapanalyzer.network import Operation, adjacency, edit, make_graph


def test_difference_and_transfer():
    left = make_graph([(0, 10), (220, 10)], [(0, 1)])
    right = make_graph([(0, 10), (60, 10), (114, 10), (220, 10)], [(0, 1), (2, 3)])
    result = compare(Comparison(left=left, right=right, tolerance=4))
    assert result.left.total == 220
    assert result.left.matched == 174
    assert result.right.matched == result.right.total == 166
    (run,) = result.left.runs
    assert (run.x, run.to_x, run.length) == (64, 110, 46)
    fixed = edit(
        right,
        [Operation(action="insert", x=run.x, y=run.y, to_x=run.to_x, to_y=run.to_y, snap=4, diameter=450)],
    )
    assert len(fixed.nodes) == 4 and len(fixed.edges) == 3
    assert fixed.edges[-1].manual and fixed.edges[-1].diameter == 450
    assert not coverage(left, fixed, 4).runs
    assert not coverage(fixed, left, 4).runs


def test_crossing_and_reversed_runs():
    a = make_graph([(20, 20), (120, 120)], [(1, 0)])
    b = make_graph([(20, 120), (120, 20)], [(0, 1)])
    out = coverage(a, b, 3.5)
    assert out.total == pytest.approx(100 * sqrt(2))
    assert out.matched == pytest.approx(7)
    assert len(out.runs) == 2
    assert all(r.length == pytest.approx((out.total - 7) / 2) for r in out.runs)
    assert coverage(a, a, 0.1).runs == []
    assert coverage(a, make_graph([], []), 1).matched == 0


def test_import_snaps_to_pipe_and_rejects_ambiguous_ends():
    trunk = make_graph([(0, 50), (120, 50)], [(0, 1)])
    op = Operation(action="insert", x=55, y=12, to_x=55, to_y=47)
    joined = edit(trunk, [op])
    assert len(joined.nodes) == 4 and len(joined.edges) == 3
    assert len(adjacency(joined)[3]) == 3
    assert joined.nodes[3].xy == (55, 50)
    with pytest.raises(ValueError):
        edit(joined, [op])
    overpass = make_graph([(0, 50), (120, 50), (55, 53), (55, 128)], [(0, 1), (2, 3)])
    overpass.nodes[2].y = 50
    overpass = edit(overpass, [Operation(action="split", id=0, x=55, y=50)])
    with pytest.raises(ValueError, match="複数"):
        edit(overpass, [op])
    with pytest.raises(ValueError):
        edit(trunk, [Operation(action="insert", x=22, y=49, to_x=33, to_y=51)])
    assert len(trunk.edges) == 1


def test_offset_and_multiple_overlaps_count_once():
    a = make_graph([(0, 5), (150, 5)], [(0, 1)])
    b = make_graph([(0, 8), (90, 8), (70, 8), (170, 8)], [(1, 0), (2, 3)])
    assert coverage(a, b, 3).matched == pytest.approx(150)
    assert coverage(a, b, 2).matched == 0


def test_projection_near_a_junction_reuses_an_existing_point():
    g = make_graph([(310, 100), (310, 315), (310, 510), (500, 315)], [(0, 1), (1, 2), (1, 3)])
    added = edit(g, [Operation(action="insert", x=149, y=315, to_x=307, to_y=314.0125, snap=3)])
    assert len(added.edges) == 4 and len(added.nodes) == 5
    assert added.edges[-1].b == 1
