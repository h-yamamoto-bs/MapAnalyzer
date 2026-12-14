import pytest

from mapanalyzer.hydraulic import Scenario, prepare, simulate
from mapanalyzer.network import Operation, adjacency, edit, gaps, make_graph


def apply(g, action, **kw):
    return edit(g, [Operation(action=action, **kw)])


def line():
    g = make_graph([(10, 50), (310, 50), (710, 50)], [(0, 1), (1, 2)])
    return edit(g, [Operation(action="inlet", id=0), Operation(action="outlet", id=2)])


def test_edits_and_atomic_validation():
    g = line()
    g = apply(g, "edge", id=0, diameter=450)
    g = apply(g, "split", id=0, x=150, y=59)
    assert g.nodes[3].xy == (150, 50) and g.edges[-1].diameter == 450
    g = apply(g, "move", id=3, x=150, y=60)
    assert g.nodes[3].xy == (150, 60)
    g = apply(g, "connect", id=3, x=150, y=160)
    assert len(g.groups) == 2
    g = apply(g, "joinGroup", id=1, other=0)
    assert len(g.groups) == 1
    g = apply(g, "line", name="幹線", color="#FFaa00")
    assert g.groups[0].name == "幹線"
    g = apply(g, "delete", id=3)
    assert len(g.nodes) == 4
    with pytest.raises(ValueError):
        edit(g, [Operation(action="move", id=3, x=400, y=400), Operation(action="connect", id=0, other=3)])
    assert g.nodes[3].xy == (150, 60)
    assert not apply(g, "eraseGroup").nodes


def test_four_way_crossing():
    g = make_graph([(90, 90), (25, 90), (155, 90), (90, 20), (90, 170)], [(0, i) for i in range(1, 5)])
    separate = apply(g, "cross", id=0)
    adj = adjacency(separate)
    assert len(adj[0]) == len(adj[5]) == 2
    assert {v for v, _ in adj[5]} in ({1, 2}, {3, 4})
    assert not gaps(separate)
    assert len(adjacency(apply(separate, "merge", id=0, other=5))[0]) == 4


def test_dynamic_wave():
    g = apply(line(), "elevation", id=0, elevation=1.25)
    run = Scenario(graph=g)
    model = prepare(run)
    assert "DYNWAVE" in model["inp"] and "N0 1.250000" in model["inp"]
    result = simulate(run)
    assert result["frames"][0]["t"] == 0 and result["frames"][-1]["t"] == 600
    assert result["assumed"] == 2 and result["excluded"] == 0
    assert abs(result["error"]) < 1
    assert 5 < max(f["discharge"][0] for f in result["frames"]) < 15
    assert all(f["flood"] == 0 for f in result["frames"])
    assert all(len(f["flows"]) == 2 for f in result["frames"])


def test_blocked_and_invalid_outfalls():
    with pytest.raises(ValueError):
        prepare(Scenario(graph=apply(line(), "edge", id=0, closed=True)))
    with pytest.raises(ValueError):
        prepare(Scenario(graph=apply(line(), "outlet", id=1)))
    with pytest.raises(ValueError):
        prepare(Scenario(graph=apply(line(), "outlet", id=2)))
    with pytest.raises(ValueError):
        prepare(Scenario(graph=line(), duration=60, supply=90))


def test_corner_and_trace():
    g = make_graph(
        [(10, 10), (100, 10), (125, 28), (125, 100), (200, 200), (200, 300)], [(0, 1), (2, 3), (4, 5)]
    )
    (gap,) = gaps(g)
    assert gap["corner"] == {"x": 125, "y": 10}
    g = apply(g, "bridge", id=gap["a"], other=gap["b"])
    assert len(g.edges) == 5 and len(g.groups) == 2 and not gaps(g)
    g = apply(g, "isolate", id=0)
    assert len(g.nodes) == 5 and len(g.groups) == 1
    g = apply(g, "trace", id=0, other=3)
    assert len(g.groups) == 1
    g = apply(g, "diameters", id=g.groups[0].id, diameter=450)
    assert all(e.diameter == 450 for e in g.edges)


def test_measured_outlet_and_local_inflow():
    g = apply(line(), "elevation", id=2, elevation=23)
    g = apply(g, "inflow", id=0, inflow=10)
    model = prepare(Scenario(graph=g))
    assert model["elevations"][0] == pytest.approx(23.35)
    a = simulate(Scenario(graph=g, rate=1))
    b = simulate(Scenario(graph=line(), rate=10))
    assert max(f["discharge"][0] for f in a["frames"]) == pytest.approx(
        max(f["discharge"][0] for f in b["frames"]), abs=0.01
    )
    assert 0 < max(max(f["depths"]) for f in a["frames"]) < 0.3


def test_connect_to_segment():
    g = line()
    n = apply(g, "new", x=90, y=100)
    updated = edit(
        n, [Operation(action="split", id=0, x=90, y=52), Operation(action="connect", id=3, other=-1)]
    )
    assert len(adjacency(updated)[4]) == 3


def test_editor_split_does_not_change_storage_or_flow():
    original = line()
    split = apply(original, "split", id=0, x=185, y=50)
    a = simulate(Scenario(graph=original))
    b = simulate(Scenario(graph=split))
    assert len(set(b["conduitIds"])) == 1
    assert len(b["links"]) == 3
    assert [f["discharge"] for f in a["frames"]] == [f["discharge"] for f in b["frames"]]
    fixed = apply(split, "elevation", id=3, elevation=0.25)
    assert 3 in prepare(Scenario(graph=fixed))["junctions"]
