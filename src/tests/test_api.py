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
    assert (
        await client.post("/api/v1/save", headers=auth, files={"file": ("foo", b"abc")})
    ).status_code in (
        404,
        405,
    )
    assert "x-map-save" not in (await client.get("/")).headers
