"""Editable graph in image pixels. Intersections only connect by shared node ID."""

from collections import defaultdict
from itertools import combinations
from math import dist, hypot
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Node(Record):
    id: int = Field(ge=0, le=100000000)
    x: float = Field(ge=0, le=10000)
    y: float = Field(ge=0, le=10000)
    outlet: bool = False
    inlet: bool = False
    inflow: float | None = Field(None, gt=0, le=100000)
    elevation: float | None = Field(None, ge=-10000, le=10000)

    @property
    def xy(self):
        return self.x, self.y


class Edge(Record):
    id: int = Field(ge=0, le=100000000)
    a: int
    b: int
    group: int = Field(ge=0, le=100000000)
    diameter: float = Field(default=300, ge=1, le=20000)
    closed: bool = False
    manual: bool = False


class Line(Record):
    id: int = Field(ge=0, le=100000000)
    name: str = Field(min_length=1, max_length=80)
    color: str = Field(pattern="^#[0-9a-fA-F]{6}$")


class Graph(Record):
    nodes: list[Node] = Field(max_length=12000)
    edges: list[Edge] = Field(max_length=16000)
    groups: list[Line] = Field(max_length=16000)
    scale: float = Field(default=0.1, ge=0.00001, le=10000)

    @model_validator(mode="after")
    def check(self):
        if any(n.inlet and n.outlet for n in self.nodes):
            raise ValueError("流入点と放流口は別の点にしてください")
        for rows in (self.nodes, self.edges, self.groups):
            if len({r.id for r in rows}) != len(rows):
                raise ValueError("ID が重複しています")
        n = {v.id: v for v in self.nodes}
        g = {v.id for v in self.groups}
        pairs = set()
        for e in self.edges:
            if e.a not in n or e.b not in n or e.group not in g:
                raise ValueError("参照先がありません")
            pair = tuple(sorted((e.a, e.b)))
            if pair in pairs or dist(n[e.a].xy, n[e.b].xy) < 0.01:
                raise ValueError("重複または長さゼロの区間です")
            pairs.add(pair)
        return self


palette = [
    "#1469e8",
    "#00a383",
    "#ec7921",
    "#9056dd",
    "#e04776",
    "#008bb6",
    "#ad8320",
    "#4354bf",
    "#669e24",
    "#cf4c29",
]


def new_group(i):
    from colorsys import hsv_to_rgb

    color = (
        palette[i]
        if i < len(palette)
        else "#{:02x}{:02x}{:02x}".format(
            *tuple(round(255 * v) for v in hsv_to_rgb((i * 0.61803398875) % 1, 0.75, 0.78))
        )
    )
    return Line(id=i, name=f"ライン {i + 1:02}", color=color)


def adjacency(graph):
    adj = defaultdict(list)
    for e in graph.edges:
        adj[e.a].append((e.b, e))
        adj[e.b].append((e.a, e))
    return adj


def cosine(origin, one, two):
    u, v = one.x - origin.x, one.y - origin.y
    x, y = two.x - origin.x, two.y - origin.y
    return (u * x + v * y) / max(1e-12, hypot(u, v) * hypot(x, y))


def make_graph(points, segments):
    """Chain through bends and pair opposing arms at forks. Keep cycles intact."""
    nodes = [Node(id=i, x=x, y=y) for i, (x, y) in enumerate(points)]
    edges = [Edge(id=i, a=a, b=b, group=0) for i, (a, b) in enumerate(segments)]
    if not edges:
        return Graph(nodes=[], edges=[], groups=[])
    graph = Graph(nodes=nodes, edges=edges, groups=[new_group(0)])
    adj = adjacency(graph)
    parent = list(range(len(edges)))

    def root(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for k, arms in adj.items():
        pairs = sorted(
            (cosine(nodes[k], nodes[a], nodes[b]), e.id, f.id) for (a, e), (b, f) in combinations(arms, 2)
        )
        used = set()
        for dot, i, j in pairs:
            if (dot < -0.72 or len(arms) == 2) and i not in used and j not in used:
                parent[root(i)] = root(j)
                used.update([i, j])
    lengths = defaultdict(float)
    for e in edges:
        lengths[root(e.id)] += dist(nodes[e.a].xy, nodes[e.b].xy)
    rank = {r: i for i, r in enumerate(sorted(lengths, key=lengths.get, reverse=True))}
    graph.groups = [new_group(i) for i in range(len(rank))]
    for e in edges:
        e.group = rank[root(e.id)]
    return graph


def corner(a, b, c, d):
    """Intersection of rays leaving segments c->a and d->b, near the gap."""
    u, v = a.x - c.x, a.y - c.y
    w, z = b.x - d.x, b.y - d.y
    det = u * z - v * w
    if abs(det) < 0.55 * hypot(u, v) * hypot(w, z):
        return None
    dx, dy = b.x - a.x, b.y - a.y
    t = (dx * z - dy * w) / det
    s = (dx * v - dy * u) / det
    if t < 0 or s < 0:
        return None
    p = a.x + t * u, a.y + t * v
    if min(p) < 0 or max(p) > 10000:
        return None
    if dist(a.xy, p) + dist(b.xy, p) > 1.55 * dist(a.xy, b.xy):
        return None
    return {"x": round(p[0], 3), "y": round(p[1], 3)}


def shortest_path(graph, start, end):
    from heapq import heappop, heappush

    adj = adjacency(graph)
    nodes = {n.id: n for n in graph.nodes}
    if start not in nodes or end not in nodes or start == end:
        raise ValueError("別の 2 点を選択してください")
    q = [(0, start)]
    best = {start: 0}
    previous = {}
    while q:
        cost, i = heappop(q)
        if i == end:
            break
        if cost > best[i]:
            continue
        for j, e in adj[i]:
            d = cost + dist(nodes[i].xy, nodes[j].xy)
            if not e.closed and d < best.get(j, float("inf")):
                best[j] = d
                previous[j] = (i, e.id)
                heappush(q, (d, j))
    if end not in previous:
        raise ValueError("経路がありません。断線・閉塞を確認してください")
    route = []
    while end != start:
        end, e = previous[end]
        route.append(e)
    return route[::-1]


def gaps(graph, limit=45):
    """Propose facing ends only, never connect automatically."""
    nodes = {n.id: n for n in graph.nodes}
    adj = adjacency(graph)
    buckets = defaultdict(list)
    matches = []
    for k, arms in adj.items():
        if len(arms) != 1:
            continue
        a = nodes[k]
        x, y = int(a.x // limit), int(a.y // limit)
        for i in range(x - 1, x + 2):
            for j in range(y - 1, y + 2):
                for b in buckets[i, j]:
                    d = dist(a.xy, b.xy)
                    if not 0.01 < d <= limit or arms[0][0] == b.id:
                        continue
                    c = nodes[arms[0][0]]
                    v = nodes[adj[b.id][0][0]]
                    pair = {"a": a.id, "b": b.id, "pixels": round(d, 2)}
                    if cosine(a, c, b) < -0.90 and cosine(b, v, a) < -0.90:
                        matches.append(pair)
                    elif (p := corner(a, b, c, v)) is not None:
                        matches.append(pair | {"corner": p})
                    if len(matches) > 2000:
                        return sorted(matches, key=lambda r: r["pixels"])[:200]
        buckets[x, y].append(a)
    return sorted(matches, key=lambda r: r["pixels"])[:200]


class Operation(Record):
    action: Literal[
        "connect",
        "move",
        "split",
        "delete",
        "cross",
        "merge",
        "outlet",
        "inlet",
        "edge",
        "line",
        "scale",
        "new",
        "eraseGroup",
        "deleteNode",
        "joinGroup",
        "elevation",
        "trace",
        "isolate",
        "diameters",
        "bridge",
        "inflow",
    ]
    id: int = 0
    other: int | None = None
    x: float | None = Field(None, ge=0, le=10000)
    y: float | None = Field(None, ge=0, le=10000)
    group: int | None = None
    name: str | None = None
    color: str | None = None
    diameter: float | None = None
    closed: bool | None = None
    scale: float | None = None
    elevation: float | None = None
    inflow: float | None = None


def edit(graph, ops):
    graph = graph.model_copy(deep=True)
    ns = {n.id: n for n in graph.nodes}
    es = {e.id: e for e in graph.edges}
    gs = {g.id: g for g in graph.groups}

    def uid(items):
        return max(items, default=-1) + 1

    def add(x, y):
        i = uid(ns)
        ns[i] = Node(id=i, x=x, y=y)
        return i

    def connect(a, b, g=None, base=None):
        if g is None:
            g = uid(gs)
            gs[g] = new_group(g)
        i = uid(es)
        e = base.model_copy() if base else Edge(id=i, a=a, b=b, group=g)
        e.id = i
        e.a = a
        e.b = b
        e.manual = True
        es[i] = e

    def prune(ids):
        used = {i for e in es.values() for i in [e.a, e.b]}
        for i in ids - used:
            ns.pop(i, None)

    for op in ops:
        i = op.id
        j = op.other
        match op.action:
            case "trace":
                route = shortest_path(graph, i, j)
                gid = uid(gs)
                gs[gid] = new_group(gid)
                for eid in route:
                    es[eid].group = gid
            case "isolate":
                if i not in ns:
                    raise ValueError("起点がありません")
                adj = adjacency(graph)
                keep = set()
                stack = [i]
                while stack:
                    v = stack.pop()
                    if v in keep:
                        continue
                    keep.add(v)
                    stack.extend(a for a, _ in adj[v])
                es = {k: e for k, e in es.items() if e.a in keep}
                ns = {k: n for k, n in ns.items() if k in keep}
            case "diameters":
                if i not in gs:
                    raise ValueError("ラインが見つかりません")
                for e in es.values():
                    if e.group == i:
                        e.diameter = op.diameter
            case "bridge":
                adj = adjacency(graph)
                if len(adj[i]) != 1 or len(adj[j]) != 1:
                    raise ValueError("両端点を選択してください")
                u, e = adj[i][0]
                v, f = adj[j][0]
                bend = corner(ns[i], ns[j], ns[u], ns[v])
                if bend and min(dist(ns[t].xy, (bend["x"], bend["y"])) for t in (i, j)) > 1:
                    k = add(**bend)
                    connect(i, k, e.group, e)
                    connect(k, j, e.group, e)
                else:
                    connect(i, j, e.group, e)
                previous_group = f.group
                for h in es.values():
                    if h.group == previous_group:
                        h.group = e.group
            case "move":
                ns[i].x = op.x
                ns[i].y = op.y
            case "new":
                add(op.x, op.y)
            case "connect":
                a = i if i >= 0 else uid(ns) - 1
                if j is None:
                    j = add(op.x, op.y)
                elif j == -1:
                    j = uid(ns) - 1
                connect(a, j, op.group)
            case "delete":
                e = es.pop(i)
                prune({e.a, e.b})
            case "eraseGroup":
                ids = set()
                for k, e in list(es.items()):
                    if e.group == i:
                        ids.update([e.a, e.b])
                        del es[k]
                del gs[i]
                prune(ids)
            case "deleteNode":
                ids = {i}
                for k, e in list(es.items()):
                    if i in (e.a, e.b):
                        ids.update([e.a, e.b])
                        del es[k]
                prune(ids)
            case "split":
                e = es[i]
                a = ns[e.a]
                b = ns[e.b]
                dx = b.x - a.x
                dy = b.y - a.y
                t = ((op.x - a.x) * dx + (op.y - a.y) * dy) / (dx * dx + dy * dy)
                if not 0 < t < 1:
                    raise ValueError("区間の内側を指定してください")
                k = add(a.x + t * dx, a.y + t * dy)
                connect(k, e.b, e.group, e)
                e.b = k
                e.manual = True
            case "cross":
                arms = [(e.b if e.a == i else e.a, e) for e in es.values() if i in (e.a, e.b)]
                if len(arms) != 4:
                    raise ValueError("4 方向の交点を選択してください")
                _, u, v = min(
                    (cosine(ns[i], ns[a], ns[b]), e.id, f.id) for (a, e), (b, f) in combinations(arms, 2)
                )
                k = add(*ns[i].xy)
                for eid in [u, v]:
                    e = es[eid]
                    if e.a == i:
                        e.a = k
                    else:
                        e.b = k
                    e.manual = True
            case "merge":
                if i == j:
                    raise ValueError("別の点を選択してください")
                ns[i].outlet |= ns[j].outlet
                ns[i].inlet |= ns[j].inlet
                for k, e in list(es.items()):
                    if j not in (e.a, e.b):
                        continue
                    if i in (e.a, e.b):
                        del es[k]
                        continue
                    if e.a == j:
                        e.a = i
                    else:
                        e.b = i
                    e.manual = True
                del ns[j]
            case "outlet" | "inlet":
                n = ns[i]
                setattr(n, op.action, not getattr(n, op.action))
                if op.action == "outlet":
                    n.inlet = False
                else:
                    n.outlet = False
            case "edge":
                e = es[i]
                for attr in ("diameter", "closed", "group"):
                    if getattr(op, attr) is not None:
                        setattr(e, attr, getattr(op, attr))
            case "joinGroup":
                if i == j or j not in gs or i not in gs:
                    raise ValueError("統合先を選んでください")
                for e in es.values():
                    if e.group == i:
                        e.group = j
            case "line":
                if op.name is not None:
                    gs[i].name = op.name
                if op.color is not None:
                    gs[i].color = op.color
            case "inflow":
                ns[i].inflow = op.inflow
            case "elevation":
                ns[i].elevation = op.elevation
            case "scale":
                graph.scale = op.scale
        used = {e.group for e in es.values()}
        graph = Graph.model_validate(
            {
                "nodes": [n.model_dump() for n in ns.values()],
                "edges": [e.model_dump() for e in es.values()],
                "groups": [g.model_dump() for g in gs.values() if g.id in used],
                "scale": graph.scale,
            }
        )
    return graph
