"""Editable graph in image pixels. Intersections only connect by shared node ID."""

from collections import defaultdict
from itertools import combinations, pairwise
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
    ignoreRepair: bool = False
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


def open_components(adj):
    """Component labels considering only links that are open in the model."""
    components = {}
    for i in adj:
        if i in components:
            continue
        todo = [i]
        while todo:
            j = todo.pop()
            if j in components:
                continue
            components[j] = i
            todo.extend(k for k, e in adj[j] if not e.closed)
    return components


def rank_suggestions(rows):
    return sorted(rows, key=lambda r: (r["createsCycle"], r["pixels"]))[:200]


def gaps(graph, limit=45):
    """Propose facing ends only, never connect automatically."""
    nodes = {n.id: n for n in graph.nodes}
    adj = adjacency(graph)
    components = open_components(adj)
    buckets = defaultdict(list)
    matches = []
    visits = 0
    for k, arms in adj.items():
        if len(arms) != 1 or arms[0][1].closed or nodes[k].inlet or nodes[k].outlet or nodes[k].ignoreRepair:
            continue
        a = nodes[k]
        x, y = int(a.x // limit), int(a.y // limit)
        for i in range(x - 1, x + 2):
            for j in range(y - 1, y + 2):
                for b in buckets[i, j]:
                    visits += 1
                    if visits > 1000000:
                        return rank_suggestions(matches)
                    d = dist(a.xy, b.xy)
                    if not 0.01 < d <= limit or arms[0][0] == b.id:
                        continue
                    c = nodes[arms[0][0]]
                    v = nodes[adj[b.id][0][0]]
                    pair = {
                        "a": a.id,
                        "b": b.id,
                        "pixels": round(d, 2),
                        "createsCycle": components[a.id] == components[b.id],
                    }
                    left, right = cosine(a, c, b), cosine(b, v, a)
                    if left < -0.90 and right < -0.90:
                        matches.append(pair)
                    elif (p := corner(a, b, c, v)) is not None:
                        if min(dist(n.xy, (p["x"], p["y"])) for n in (a, b)) > 1:
                            pair["corner"] = p
                        matches.append(pair)
                    elif not pair["createsCycle"] and min(left, right) < -0.992 and max(left, right) < -0.5:
                        # A break just before a bend may leave only one arm
                        # on the original axis. Show the direct option explicitly.
                        matches.append(pair | {"bend": True})
                    if len(matches) > 2000:
                        return rank_suggestions(matches)
        buckets[x, y].append(a)
    return rank_suggestions(matches)


def tee_target(end, prev, a, b, limit):
    """Intersect the outgoing ray with the open interior of the target."""
    ux, uy = end.x - prev.x, end.y - prev.y
    vx, vy = b.x - a.x, b.y - a.y
    cross = ux * vy - uy * vx
    if abs(cross) < 0.65 * hypot(ux, uy) * hypot(vx, vy):
        return None
    dx, dy = a.x - end.x, a.y - end.y
    t = (dx * vy - dy * vx) / cross
    p = (dx * uy - dy * ux) / cross
    if not 0 < p < 1 or min(p, 1 - p) * hypot(vx, vy) < 3:
        return None
    distance = t * hypot(ux, uy)
    if not 0.05 < distance <= limit:
        return None
    return {"x": a.x + p * vx, "y": a.y + p * vy, "pixels": round(distance, 2)}


def taps(graph, limit=45):
    """Propose a perpendicular extension, one nearest eligible segment per end."""
    adj = adjacency(graph)
    nodes = {n.id: n for n in graph.nodes}
    buckets = defaultdict(list)
    size = max(16, limit)
    for n in graph.nodes:
        if len(adj[n.id]) != 1 or n.inlet or n.outlet or n.ignoreRepair:
            continue
        i, e = adj[n.id][0]
        if not e.closed and dist(n.xy, nodes[i].xy) >= 6:
            buckets[int(n.x // size), int(n.y // size)].append((n, nodes[i]))
    best = {}
    components = open_components(adj)
    if not buckets:
        return []
    visits = 0
    for edge in graph.edges:
        if edge.closed:
            continue
        a, b = nodes[edge.a], nodes[edge.b]
        # Sample an edge at intervals <= one cell. The closest sample to any
        # candidate is within 1.5 cells, even on the longest diagonals.
        count = int(dist(a.xy, b.xy) / size) + 1
        tested = set()
        for k in range(count + 1):
            x = int((a.x + (b.x - a.x) * k / count) // size)
            y = int((a.y + (b.y - a.y) * k / count) // size)
            for i in range(x - 2, x + 3):
                for j in range(y - 2, y + 3):
                    if (i, j) in tested:
                        continue
                    tested.add((i, j))
                    visits += 1
                    if visits > 1000000:
                        return rank_suggestions(best.values())
                    for end, prev in buckets.get((i, j), ()):
                        visits += 1
                        if end.id in (edge.a, edge.b) or prev.id in (edge.a, edge.b):
                            continue
                        point = tee_target(end, prev, a, b, limit)
                        if point and (end.id not in best or point["pixels"] < best[end.id]["pixels"]):
                            best[end.id] = {
                                "node": end.id,
                                "edge": edge.id,
                                "createsCycle": components[end.id] == components[a.id],
                                **point,
                            }
    return rank_suggestions(best.values())


class Operation(Record):
    action: Literal[
        "connect",
        "move",
        "split",
        "cut",
        "extend",
        "insert",
        "route",
        "batch",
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
        "ignoreRepair",
        "inflow",
    ]
    id: int = 0
    other: int | None = None
    x: float | None = Field(None, ge=0, le=10000)
    y: float | None = Field(None, ge=0, le=10000)
    to_x: float | None = Field(None, ge=0, le=10000)
    to_y: float | None = Field(None, ge=0, le=10000)
    snap: float = Field(3, ge=0, le=30)
    points: list[tuple[float, float]] = Field(default_factory=list, max_length=512)
    ids: list[int] = Field(default_factory=list, max_length=16000)
    mode: Literal["assign", "newGroup", "delete", "keep"] = "assign"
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

    def snap(x, y, tolerance):
        """Attach an imported endpoint, splitting a nearby pipe if necessary."""
        if x is None or y is None:
            raise ValueError("取り込む区間の両端を指定してください")
        p = (x, y)
        eps = 1e-6
        candidates = sorted((dist(n.xy, p), n.id) for n in ns.values() if dist(n.xy, p) <= tolerance + eps)
        if candidates:
            d, k = candidates[0]
            if len(candidates) > 1 and candidates[1][0] - d < eps:
                raise ValueError("接続する点が複数あります。平面図で個別に接続してください")
            return k
        hits = []
        for e in es.values():
            a, b = ns[e.a], ns[e.b]
            dx, dy = b.x - a.x, b.y - a.y
            u = ((x - a.x) * dx + (y - a.y) * dy) / (dx * dx + dy * dy)
            if not 0 < u < 1:
                continue
            q = (a.x + u * dx, a.y + u * dy)
            if dist(p, q) <= tolerance + eps:
                hits.append((dist(p, q), e.id, q))
        if not hits:
            return add(x, y)
        hits.sort()
        d, edge, q = hits[0]
        if len(hits) > 1 and hits[1][0] - d < eps:
            raise ValueError("接続先の管が複数あります。平面図で個別に接続してください")
        e = es[edge]
        # A run stops on the boundary of the reference corridor. Its
        # projection may lie a fraction of a pixel away from a real junction.
        # Avoid adding a short artificial pipe in that case.
        near = [n for n in ns.values() if dist(n.xy, q) <= min(3, tolerance) + eps]
        if len(near) > 1:
            raise ValueError("接続先の点が複数あります。平面図で個別に接続してください")
        if len(near) == 1 and near[0].id in (e.a, e.b):
            return near[0].id
        k = add(*q)
        connect(k, e.b, e.group, e)
        e.b = k
        e.manual = True
        return k

    for op in ops:
        i = op.id
        j = op.other
        match op.action:
            case "batch":
                chosen = set(op.ids)
                if not chosen or len(chosen) != len(op.ids) or not chosen.issubset(es):
                    raise ValueError("一括変更する区間を重複なく選択してください")
                if op.mode in {"delete", "keep"}:
                    removed = chosen if op.mode == "delete" else es.keys() - chosen
                    affected = {v for eid in removed for v in (es[eid].a, es[eid].b)}
                    for eid in removed:
                        del es[eid]
                    prune(affected)
                else:
                    group = op.group
                    if op.mode == "newGroup":
                        group = uid(gs)
                        gs[group] = new_group(group)
                    if op.diameter is None and op.closed is None and group is None:
                        raise ValueError("変更する属性を指定してください")
                    for eid in chosen:
                        e = es[eid]
                        if group is not None:
                            e.group = group
                        if op.diameter is not None:
                            e.diameter = op.diameter
                        if op.closed is not None:
                            e.closed = op.closed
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
                # Nearly facing ends can have intersecting rays. Keep the
                # straight bridge shown by gaps() in that case.
                direct = cosine(ns[i], ns[u], ns[j]) < -0.90 and cosine(ns[j], ns[v], ns[i]) < -0.90
                bend = None if direct else corner(ns[i], ns[j], ns[u], ns[v])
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
            case "cut":
                # Keep both outer pieces and all original hydraulic parameters.
                # Reject stale measurements if an endpoint has moved off axis.
                e = es[i]
                a, b = ns[e.a].xy, ns[e.b].xy
                dx, dy = b[0] - a[0], b[1] - a[1]
                cuts = []
                for x, y in ((op.x, op.y), (op.to_x, op.to_y)):
                    if x is None or y is None:
                        raise ValueError("切り離す範囲の両端が必要です")
                    t = ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy)
                    p = (a[0] + t * dx, a[1] + t * dy)
                    if not 0 < t < 1 or dist(p, (x, y)) > 0.05 or min(dist(a, p), dist(b, p)) < 0.999:
                        raise ValueError("区間の両端から1 px以上内側の2点を指定してください")
                    cuts.append((t, p))
                (_, left), (_, right) = sorted(cuts)
                if dist(left, right) < 0.999:
                    raise ValueError("切り離す長さは1 px以上必要です")
                connect(add(*right), e.b, e.group, e)
                e.b = add(*left)
                e.manual = True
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
            case "route":
                if len(op.points) < 2:
                    raise ValueError("経路に 2 点以上指定してください")
                a = snap(*op.points[0], op.snap)
                b = snap(*op.points[-1], op.snap)
                if a == b:
                    raise ValueError("両端が同じ点になりました。接続範囲を小さくしてください")
                group = op.group
                if group is None:
                    group = uid(gs)
                    gs[group] = new_group(group)
                points = [a]
                for x, y in op.points[1:-1]:
                    if min(dist(ns[points[-1]].xy, (x, y)), dist(ns[b].xy, (x, y))) >= 0.5:
                        points.append(add(x, y))
                points.append(b)
                for u, v in pairwise(points):
                    connect(u, v, group)
                    if op.diameter is not None:
                        es[max(es)].diameter = op.diameter
            case "insert":
                a = snap(op.x, op.y, op.snap)
                b = snap(op.to_x, op.to_y, op.snap)
                if a == b or any({a, b} == {e.a, e.b} for e in es.values()):
                    raise ValueError("接続先が同じ、または既に区間があります。比較の許容幅を調整してください")
                connect(a, b, op.group)
                if op.diameter is not None:
                    es[max(es)].diameter = op.diameter
                if op.closed is not None:
                    es[max(es)].closed = op.closed
            case "extend":
                arms = adjacency(graph)[i]
                e = es[j]
                if len(arms) != 1 or e.closed or arms[0][1].closed or ns[i].outlet or ns[i].inlet:
                    raise ValueError("開通した区間と、流入点・放流口以外の端点を選んでください")
                prev, source = arms[0]
                if prev in (e.a, e.b) or i in (e.a, e.b):
                    raise ValueError("接続済みの区間です")
                point = tee_target(ns[i], ns[prev], ns[e.a], ns[e.b], 500)
                if not point:
                    raise ValueError("端点の延長線が区間と交わりません")
                k = add(point["x"], point["y"])
                connect(k, e.b, e.group, e)
                e.b = k
                e.manual = True
                connect(i, k, source.group, source)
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
                for field in ("inflow", "elevation"):
                    value = getattr(ns[j], field)
                    old = getattr(ns[i], field)
                    if old is not None and value is not None and old != value:
                        raise ValueError("重なる点に異なる管底高または流入量があります。値を確認してください")
                    if value is not None:
                        setattr(ns[i], field, value)
                ns[i].ignoreRepair |= ns[j].ignoreRepair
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
            case "ignoreRepair":
                ns[i].ignoreRepair = not ns[i].ignoreRepair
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
