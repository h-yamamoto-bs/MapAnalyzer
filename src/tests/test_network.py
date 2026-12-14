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


def test_extend_t_and_preserve_attributes():
    from mapanalyzer.network import taps

    g = make_graph(
        [(100, 40), (100, 80), (10, 100), (420, 100), (0, 105), (440, 105)], [(0, 1), (2, 3), (4, 5)]
    )
    g = apply(g, "edge", id=0, diameter=165)
    g = apply(g, "edge", id=1, diameter=700)
    (candidate,) = taps(g)
    assert candidate == {"node": 1, "edge": 1, "x": 100.0, "y": 100.0, "pixels": 20.0, "createsCycle": False}
    assert not taps(g, 12)
    extended = apply(g, "extend", id=1, other=1)
    assert not taps(extended)
    assert len(adjacency(extended)[6]) == 3
    assert extended.edges[-1].diameter == 165
    assert extended.edges[-1].group == g.edges[0].group
    assert extended.edges[-2].diameter == 700
    assert not taps(apply(g, "outlet", id=1))
    assert not taps(apply(g, "edge", id=0, closed=True))
    with pytest.raises(ValueError):
        apply(g, "extend", id=0, other=1)
    with pytest.raises(ValueError):
        apply(g, "extend", id=1, other=0)


def test_angled_extension_only_toward_open_edge():
    from mapanalyzer.network import taps

    g = make_graph([(20, 20), (90, 90), (115, 95), (95, 115)], [(0, 1), (2, 3)])
    (candidate,) = taps(g)
    assert candidate["x"] == 105 and candidate["y"] == 105
    assert candidate["pixels"] == pytest.approx(21.21)
    assert not taps(apply(g, "edge", id=1, closed=True))


def test_batch_keep_assign_remove_atomic():
    source = make_graph(
        [(0, 50), (10, 50), (100, 50), (300, 50), (420, 50)], [(0, 1), (1, 2), (2, 3), (3, 4)]
    )
    g = apply(source, "batch", ids=[1, 2], mode="newGroup", diameter=250, closed=True)
    assert len(g.groups) == 2 and g.edges[1].group == g.edges[2].group == 1
    assert g.edges[2].closed and g.edges[2].diameter == 250
    assert not g.edges[3].closed and g.edges[3].diameter == 300
    assert not source.edges[1].closed
    g = apply(g, "batch", ids=[1, 2], group=0, closed=False)
    assert len(g.groups) == 1 and not g.edges[1].closed
    g = apply(g, "batch", ids=[0, 2, 3], mode="keep")
    assert len(g.nodes) == 5
    g = apply(g, "batch", ids=[0, 3], mode="delete")
    assert [v.id for v in g.nodes] == [2, 3] and len(g.edges) == 1
    for ids in ([], [2, 2], [0, 1], [2, 4]):
        with pytest.raises(ValueError):
            apply(g, "batch", ids=ids, mode="keep")
    assert len(g.nodes) == 2


def test_overflow_and_report():
    result = simulate(Scenario(graph=line(), depth=0.45, rate=150, duration=180, supply=150))
    assert result["junctions"] == [0]
    assert "Flow Routing Continuity" in result["report"]
    peak = max(result["frames"], key=lambda f: f["flood"])
    assert peak["flood"] > 1
    assert peak["floodByNode"] == {0: peak["flood"]}
    assert peak["nodeDepths"][0] == pytest.approx(0.45)
    assert not result["frames"][0]["floodByNode"]


def test_balanced_outfalls_and_nonuniform_last_step():
    g = make_graph([(400, 100), (100, 100), (700, 100)], [(0, 1), (0, 2)])
    g = apply(apply(apply(g, "inlet", id=0), "outlet", id=2), "outlet", id=1)
    sim = simulate(Scenario(graph=g, rate=12, duration=603, supply=300))
    assert sim["outlets"] == [1, 2]
    assert sim["frames"][-1]["t"] == 603 and sim["frames"][-2]["t"] == 600
    peak = max(sim["frames"], key=lambda f: sum(f["discharge"]))
    left, right = peak["discharge"]
    assert 5.5 < left < 6.5
    assert left == pytest.approx(right, abs=0.01)
    assert abs(sim["error"]) < 1


def test_volume_balance_independent_of_report_rounding_and_duplicate_conduits():
    a = simulate(Scenario(graph=line(), rate=12, duration=180, supply=150, depth=0.45))
    b = a["balance"]
    assert b["inflowM3"] == pytest.approx(1.806, abs=0.005)
    assert b["residualM3"] == pytest.approx(b["inflowM3"] + b["initialM3"] - b["finalM3"] - b["outflowM3"])
    assert b["relativePercent"] == pytest.approx(a["error"], abs=0.02)
    assert a["nodeStats"][0]["id"] == 0
    assert len(a["outfallPeaks"]) == 1
    assert a["outfallPeaks"][0] >= max(f["discharge"][0] for f in a["frames"]) - 0.00001
    assert len(a["localErrors"]) <= 5
    original = simulate(Scenario(graph=line()))
    split = simulate(Scenario(graph=apply(line(), "split", id=0, x=105, y=50)))
    assert split["balance"] == original["balance"]
    assert "ROUTING_STEP 0.100" in prepare(Scenario(graph=line(), routingStep=0.1))["inp"]


def test_flood_volume_includes_between_frame_peaks():
    a = simulate(Scenario(graph=line(), rate=150, duration=600, supply=180, depth=0.45))
    assert a["balance"]["floodM3"] > 0
    assert a["balance"]["floodM3"] == pytest.approx(sum(n["floodM3"] for n in a["nodeStats"]), abs=0.0001)
    assert a["nodeStats"][0]["maxFlood"] >= max(f["flood"] for f in a["frames"]) - 0.00001
    assert len(a["localErrors"]) <= 5


def test_independent_aligned_networks_can_suppress_false_repair_suggestions():
    for gap in [3, 10, 20, 35, 45]:
        g = make_graph([(0, 75), (160, 75), (160 + gap, 75), (350, 75)], [(0, 1), (2, 3)])
        assert len(gaps(g)) == 1
        ignored = apply(g, "ignoreRepair", id=1)
        assert not gaps(ignored)
        assert ignored.edges == g.edges and ignored.nodes[1].ignoreRepair
        assert gaps(apply(ignored, "ignoreRepair", id=1))
        assert not gaps(apply(g, "inlet", id=2))
        assert not gaps(apply(g, "outlet", id=1))
        assert not gaps(apply(g, "edge", id=0, closed=True))


def test_merge_keeps_levels_and_declines_conflicting_values():
    g = make_graph([(0, 10), (80, 10), (80, 10), (190, 10)], [(0, 1), (2, 3)])
    g = apply(g, "elevation", id=2, elevation=1.4)
    merged = apply(g, "merge", id=1, other=2)
    assert merged.nodes[1].elevation == 1.4
    with pytest.raises(ValueError):
        apply(apply(g, "elevation", id=1, elevation=2), "merge", id=1, other=2)


def test_nearly_facing_ends_use_the_same_straight_line_as_preview():
    g = make_graph([(50, 28), (100, 10), (125, 10), (175, 28)], [(0, 1), (2, 3)])
    (pair,) = gaps(g)
    assert "corner" not in pair and pair["pixels"] == 25
    fixed = apply(g, "bridge", id=pair["a"], other=pair["b"])
    assert len(fixed.nodes) == 4
    assert {fixed.edges[-1].a, fixed.edges[-1].b} == {1, 2}
