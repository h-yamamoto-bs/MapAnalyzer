"""Create SWMM input from typed numeric values only. Never accept external control text."""

import json
import subprocess
import sys
import tempfile
from heapq import heappop, heappush
from math import ceil, dist
from pathlib import Path

from pydantic import Field

from .network import Graph, Record, adjacency, cosine


class Scenario(Record):
    graph: Graph
    rate: float = Field(12, gt=0, le=100000)
    duration: int = Field(600, ge=60, le=7200)
    supply: int = Field(180, ge=1, le=7200)
    slope: float = Field(0.5, ge=0, le=100)
    roughness: float = Field(0.013, ge=0.005, le=0.1)
    depth: float = Field(2, ge=0.1, le=100)
    surface: float = Field(2, ge=0.01, le=10000)
    routingStep: float = Field(0.25, ge=0.05, le=1)


def stamp(sec):
    return f"{sec // 3600:02}:{sec // 60 % 60:02}:{sec % 60:02}"


def prepare(run):
    graph = run.graph
    if run.supply > run.duration:
        raise ValueError("流入時間を計算時間以内にしてください")
    ns = {n.id: n for n in graph.nodes}
    adj = adjacency(graph)
    outlets = [n.id for n in graph.nodes if n.outlet]
    if not outlets:
        raise ValueError("平面図で放流口を設定してください")

    def length(a, b):
        return dist(ns[a].xy, ns[b].xy) * graph.scale

    queue = []
    d = {}
    base = {}
    for i in outlets:
        if sum(not e.closed for _, e in adj[i]) != 1:
            raise ValueError("放流口は開通した管が 1 本の端点に指定してください")
        base[i] = ns[i].elevation or 0
        d[i] = 0
        heappush(queue, (0, i))
    while queue:
        v, i = heappop(queue)
        if v > d[i]:
            continue
        for j, e in adj[i]:
            if e.closed:
                continue
            x = v + length(i, j)
            if x < d.get(j, float("inf")):
                d[j] = x
                base[j] = base[i]
                heappush(queue, (x, j))
    inlet = [n.id for n in graph.nodes if n.inlet]
    if not inlet:
        raise ValueError("平面図で流入点を 1 つ以上設定してください")
    if any(i not in d or i in outlets for i in inlet):
        raise ValueError("放流口へ到達できない、または放流口と重なる流入点があります")
    elev = {
        i: ns[i].elevation if ns[i].elevation is not None else base[i] + d[i] * run.slope / 100 for i in d
    }
    links = [e for e in graph.edges if e.a in d and not e.closed]
    if len(links) > 1500 or len(links) * run.duration > 1500000:
        raise ValueError("計算範囲または時間を絞ってください（最大 1500 区間・延べ 150 万区間秒）")
    step = max(1, ceil(run.duration / 180))
    lines = [
        "[TITLE]",
        "MapAnalyzer - provisional grades, verify before use",
        "[OPTIONS]",
        "FLOW_UNITS LPS",
        "FLOW_ROUTING DYNWAVE",
        "START_DATE 01/01/2025",
        "REPORT_START_DATE 01/01/2025",
        "END_DATE 01/01/2025",
        f"END_TIME {stamp(run.duration)}",
        f"REPORT_STEP {stamp(step)}",
        f"ROUTING_STEP {run.routingStep:.6f}",
        "VARIABLE_STEP 0.75",
        "MINIMUM_STEP 0.05",
        "THREADS 1",
        f"MIN_SURFAREA {run.surface}",
        "HEAD_TOLERANCE 0.0001",
        "MAX_TRIALS 15",
        "[JUNCTIONS]",
    ]
    # Subdividing a straight in the editor should not introduce a fictitious
    # storage node. Preserve actual bends, grade/diameter changes and all
    # specified levels. Each original segment still gets a result column.
    order = []
    incoming = {}
    outgoing = {}
    edges = {e.id: e for e in links}
    for e in links:
        a, b = (e.a, e.b) if d[e.a] >= d[e.b] else (e.b, e.a)
        if a in outlets or length(a, b) < 0.01:
            raise ValueError("放流口同士の直結・長さ 1 cm 未満の区間を修正してください")
        order.append((e.id, a, b))
        incoming.setdefault(b, []).append((e.id, a))
        outgoing.setdefault(a, []).append((e.id, b))
    hidden = set()
    for i in incoming.keys() & outgoing.keys():
        n = ns[i]
        if len(adj[i]) != 2 or n.inlet or n.outlet or n.elevation is not None:
            continue
        ((first, u),) = incoming[i]
        ((second, v),) = outgoing[i]
        if edges[first].diameter != edges[second].diameter or not d[u] > d[i] > d[v]:
            continue
        grade_in = (elev[u] - elev[i]) / length(u, i)
        grade_out = (elev[i] - elev[v]) / length(i, v)
        if abs(grade_in - grade_out) < 1e-7 and cosine(n, ns[u], ns[v]) < -0.99985:
            hidden.add(i)
    junctions = [i for i in d if i not in outlets and i not in hidden]
    lines.extend(f"N{i} {elev[i]:.6f} {run.depth} 0 0 0" for i in junctions)
    lines.append("[OUTFALLS]")
    lines.extend(f"N{i} {elev[i]:.6f} FREE NO" for i in outlets)
    lines.append("[CONDUITS]")
    owner = {}
    vertices = []
    pipes = []
    for eid, a, b in order:
        if a in hidden:
            continue
        pipes.append(eid)
        owner[eid] = eid
        span = length(a, b)
        while b in hidden:
            vertices.append((eid, b))
            ((next_id, v),) = outgoing[b]
            owner[next_id] = eid
            span += length(b, v)
            b = v
        lines.append(f"L{eid} N{a} N{b} {span:.6f} {run.roughness} 0 0 0 0")
    lines.append("[XSECTIONS]")
    lines.extend(f"L{i} CIRCULAR {edges[i].diameter / 1000} 0 0 0 1" for i in pipes)
    lines.append("[INFLOWS]")
    lines.extend(f"N{i} FLOW Q FLOW 1 {ns[i].inflow or run.rate} 0" for i in inlet)
    lines.extend(
        [
            "[TIMESERIES]",
            "Q 00:00:00 1",
            f"Q {stamp(run.supply)} 1",
            f"Q {stamp(run.supply + 1)} 0",
            "[COORDINATES]",
        ]
    )
    lines.extend(
        f"N{i} {ns[i].x * graph.scale:.6f} {-ns[i].y * graph.scale:.6f}" for i in d if i not in hidden
    )
    if vertices:
        lines.append("[VERTICES]")
        lines.extend(
            f"L{eid} {ns[i].x * graph.scale:.6f} {-ns[i].y * graph.scale:.6f}" for eid, i in vertices
        )
    return {
        "inp": "\n".join(lines) + "\n",
        "links": order,
        "conduitIds": [owner[i] for i, _, _ in order],
        "junctions": junctions,
        "outlets": outlets,
        "elevations": elev,
        "excluded": len(ns) - len(d),
        "assumed": sum(ns[i].elevation is None for i in d),
        "duration": run.duration,
        "step": step,
    }


def simulate(run):
    model = prepare(run)
    with tempfile.TemporaryDirectory(prefix="map-hydro-") as td:
        folder = Path(td)
        (folder / "network.inp").write_text(model.pop("inp"), encoding="ascii")
        (folder / "request.json").write_text(json.dumps(model))
        try:
            p = subprocess.run(
                [sys.executable, "-I", str(Path(__file__).with_name("worker.py").resolve())],
                cwd=td,
                check=False,
                capture_output=True,
                timeout=50,
            )
        except subprocess.TimeoutExpired:
            raise ValueError("計算が 50 秒を超えました。区間数や計算時間を減らしてください")
        if p.returncode:
            rpt = folder / "network.rpt"
            detail = (
                " ".join(x.strip() for x in rpt.read_text(errors="replace").splitlines() if "ERROR" in x)
                if rpt.exists()
                else ""
            )
            raise ValueError(
                "SWMM 計算エラー " + (detail[:200] or "計算環境・管径・標高・接続を確認してください")
            )
        data = json.loads((folder / "response.json").read_text())
        data["localErrors"] = {int(k): v for k, v in data["localErrors"].items()}
        for f in data["frames"]:
            f["floodByNode"] = {int(k): v for k, v in f["floodByNode"].items()}
        return model | data | {"report": (folder / "network.rpt").read_text(errors="replace")}
