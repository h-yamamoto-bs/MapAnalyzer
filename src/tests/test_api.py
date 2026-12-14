import httpx
import pytest

from mapanalyzer.api import create_app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=create_app("session-test"))
    async with httpx.AsyncClient(transport=transport, base_url="http://local.test") as api:
        yield api


auth = {"Authorization": "Bearer session-test"}


async def test_auth_and_static(client):
    assert (await client.get("/api/v1/health")).status_code == 200
    assert (await client.get("/openapi.json")).json()["paths"]["/api/v1/edit"]
    assert (await client.get("/api/v1/examples/west.pdf")).status_code == 401
    assert (
        await client.get("/api/v1/examples/west.pdf", headers={"Authorization": "Bearer bad"})
    ).status_code == 401
    assert (await client.get("/api/v1/examples/not-a-drawing", headers=auth)).status_code == 422
    assert (await client.get("/api/v1/settings", headers=auth)).json()["properties"]["resolution"][
        "maximum"
    ] == 4800
    res = await client.get("/")
    assert res.status_code == 200 and "no-store" in res.headers["cache-control"]


async def test_workflow(client):
    file = (await client.get("/api/v1/examples/break.pdf", headers=auth)).content
    res = await client.post(
        "/api/v1/analyze", headers=auth, files={"file": ("test.pdf", file)}, data={"settings": '{"page":1}'}
    )
    assert res.status_code == 200
    result = res.json()["results"]["vector"]
    g = result["graph"]
    (pair,) = result["gaps"]
    req = {
        "graph": g,
        "operations": [
            {"action": "connect", "id": pair["a"], "other": pair["b"]},
            {"action": "outlet", "id": g["nodes"][-1]["id"]},
            {"action": "inlet", "id": 0},
        ],
    }
    res = await client.post("/api/v1/edit", headers=auth, json=req)
    assert res.status_code == 200 and res.json()["gaps"] == []
    scenario = {"graph": res.json()["graph"], "rate": 15}
    assert "[OUTFALLS]" in (await client.post("/api/v1/swmm", headers=auth, json=scenario)).text
    res = await client.post("/api/v1/simulate", headers=auth, json=scenario)
    assert res.status_code == 200 and max(f["discharge"][0] for f in res.json()["frames"]) > 0


async def test_errors_are_not_internal(client):
    for data, opts in [(b"bad", "{}"), (b"%PDF-1.5\nabc", "{}"), (b"", '{"page":0}'), (b"", "invalid")]:
        assert (
            await client.post(
                "/api/v1/analyze", headers=auth, files={"file": ("bad", data)}, data={"settings": opts}
            )
        ).status_code == 422
    for action in ["merge", "edge", "move", "outlet", "connect", "split", "delete", "scale"]:
        r = await client.post(
            "/api/v1/edit",
            headers=auth,
            json={"graph": {"nodes": [], "edges": [], "groups": []}, "operations": [{"action": action}]},
        )
        assert r.status_code == 422, action


async def test_web_has_no_native_save_and_no_unauthenticated_upload(client):
    assert (await client.post("/api/v1/analyze", content=b"not multipart")).status_code == 401
    assert (await client.post("/api/v1/save", headers=auth, files={"file": ("foo", b"abc")})).status_code in (
        404,
        405,
    )
    assert "x-map-save" not in (await client.get("/")).headers


async def test_bidirectional_compare(client):
    from mapanalyzer.network import make_graph

    a = make_graph([(20, 0), (50, 0)], [(0, 1)]).model_dump()
    b = make_graph([(20, 0), (60, 0)], [(0, 1)]).model_dump()
    req = {"left": a, "right": b, "tolerance": 3}
    assert (await client.post("/api/v1/compare", json=req)).status_code == 401
    response = await client.post("/api/v1/compare", headers=auth, json=req)
    assert response.status_code == 200
    data = response.json()
    assert data["left"]["runs"] == []
    assert data["right"]["runs"][0]["length"] == pytest.approx(7)
    req["tolerance"] = -1
    assert (await client.post("/api/v1/compare", headers=auth, json=req)).status_code == 422


async def test_follow(client):
    file = (await client.get("/api/v1/examples/break.pdf", headers=auth)).content

    async def request(points):
        return await client.post(
            "/api/v1/follow", headers=auth, files={"file": ("page.pdf", file)}, data={"anchors": points}
        )

    assert (await request("[[0,1]]")).status_code == 422
    assert (await request("[[10,10],[21000,2]]")).status_code == 422
    result = await request("[[1040,898],[1069,898]]")
    assert result.status_code == 200 and result.json()["unsupported"] == 18


async def test_ocr_search_without_mutating_the_graph(client, monkeypatch):
    monkeypatch.setattr(
        "mapanalyzer.ocr.recognize", lambda img, single_line: ("local", ["eng"], [("Outfall", 0.95, 0.9)])
    )
    file = (await client.get("/api/v1/examples/west.png", headers=auth)).content
    result = await client.post("/api/v1/labels", headers=auth, files={"file": ("page.png", file)})
    assert result.status_code == 200
    assert result.json()["labels"] == [{"label": "OUTFALL", "x": 1710, "y": 1080}]
    assert "graph" not in result.json()


async def test_docs_match_the_live_web_endpoints(client):
    import json

    from evalkit.specs import DOCS

    for path, name in [("/api/v1/settings", "settings.schema"), ("/openapi.json", "openapi")]:
        live = (await client.get(path, headers=auth)).json()
        assert live == json.loads((DOCS / (name + ".json")).read_text(encoding="utf-8"))


async def test_stroke_examples(client):
    import json

    data = (await client.get("/api/v1/examples/west.pdf", headers=auth)).content

    async def guide(marks):
        return await client.post(
            "/api/v1/guide",
            headers=auth,
            files={"file": ("plan.pdf", data)},
            data={"marks": json.dumps(marks)},
        )

    pipe = {"x": 450, "y": 898, "pipe": True}
    wall = {"x": 300, "y": 55, "pipe": False}
    response = await guide([pipe, wall])
    assert response.status_code == 200 and len(response.json()["graph"]["edges"]) >= 40
    for bad in ([], [wall], [pipe] * 33, [{**pipe, "x": 1900}], [{**pipe, "pipe": "false"}]):
        assert (await guide(bad)).status_code == 422


async def test_image_inspection_upload_modes_and_cut(client):
    import json

    data = (await client.get("/api/v1/examples/symbols.jpg", headers=auth)).content
    inputs = {"file": ("symbols.jpg", data)}
    result = await client.post("/api/v1/analyze", headers=auth, files=inputs)
    assert result.status_code == 200 and result.json()["recommended"] == "symbols"
    graph = result.json()["results"]["symbols"]["graph"]
    raw = json.dumps(graph)
    result = await client.post("/api/v1/inspect", headers=auth, files=inputs, data={"graph": raw})
    assert result.status_code == 200, result.text[:100]
    report = result.json()
    assert report["count"] == 4 and len(report["spans"]) == 4
    files = {**inputs, "graph": ("network.json", raw, "application/json")}
    result = await client.post("/api/v1/inspect", headers=auth, files=files)
    assert result.json() == report
    assert (
        await client.post("/api/v1/inspect", headers=auth, files=files, data={"minimum": 0})
    ).status_code == 422
    assert (await client.post("/api/v1/inspect", files=files)).status_code == 401
    gap = report["spans"][0]
    x, y = gap["start"]
    u, v = gap["end"]
    op = {"action": "cut", "id": gap["edge"], "x": x, "y": y, "to_x": u, "to_y": v}
    response = await client.post("/api/v1/edit", headers=auth, json={"graph": graph, "operations": [op]})
    assert len(response.json()["graph"]["edges"]) == len(graph["edges"]) + 1
    op["x"] += 4
    assert (
        await client.post("/api/v1/edit", headers=auth, json={"graph": graph, "operations": [op]})
    ).status_code == 422


async def test_custom_label_uses_native_pdf_text(client):
    file = (await client.get("/api/v1/examples/west.pdf", headers=auth)).content
    response = await client.post(
        "/api/v1/labels", headers=auth, files={"file": ("map.pdf", file)}, data={"term": "TANK YARD"}
    )
    obj = response.json()
    assert obj["engine"] == "PDF" and len(obj["labels"]) == 1 and obj["labels"][0]["x"] == 1340
    assert (
        await client.post(
            "/api/v1/labels", headers=auth, files={"file": ("map.pdf", file)}, data={"term": "a" * 41}
        )
    ).status_code == 422
