"""Run a complete example against an already running local MapAnalyzer server.
Only uses Python's standard library. Does not upload an external file.
"""

import json
import os
from pathlib import Path
from secrets import token_hex
from urllib.request import Request, urlopen

ROOT = f"http://127.0.0.1:{int(os.environ.get('MAP_PORT', '8765'))}/api/v1/"
HEADERS = {"Authorization": "Bearer " + os.environ["MAPANALYZER_TOKEN"]}


def call(path, body=None, content_type="application/json"):
    if isinstance(body, dict):
        body = json.dumps(body).encode()
    req = Request(ROOT + path, data=body, headers={**HEADERS, "Content-Type": content_type})
    with urlopen(req, timeout=90) as response:
        return response.read()


def main():
    data = call("examples/break.pdf")
    boundary = token_hex(16)
    payload = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="sample.pdf"\r\n'
            "Content-Type: application/pdf\r\n\r\n"
        ).encode()
        + data
        + (
            f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="settings"\r\n\r\n'
            '{"page":1,"resolution":1800}' + f"\r\n--{boundary}--\r\n"
        ).encode()
    )
    analysis = json.loads(call("analyze", payload, "multipart/form-data; boundary=" + boundary))
    result = analysis["results"]["vector"]
    g = result["graph"]
    (gap,) = result["gaps"]
    # These coordinate choices apply only to this known synthetic layout.
    start = min(g["nodes"], key=lambda n: n["x"])
    end = max(g["nodes"], key=lambda n: n["x"])
    request = {
        "graph": g,
        "operations": [
            {"action": "bridge", "id": gap["a"], "other": gap["b"]},
            {"action": "outlet", "id": end["id"]},
            {"action": "inlet", "id": start["id"]},
        ],
    }
    fixed = json.loads(call("edit", request))
    assert not fixed["gaps"]
    comparison = json.loads(call("compare", {"left": g, "right": fixed["graph"], "tolerance": 3}))
    assert comparison["right"]["runs"] and not comparison["left"]["runs"]
    scenario = {"graph": fixed["graph"], "rate": 12, "supply": 180, "duration": 600}
    result = json.loads(call("simulate", scenario))
    peak = max(sum(f["discharge"]) for f in result["frames"])
    print(
        f"SWMM {result['engine']} / peak {peak:.3f} L/s / SWMM error {result['error']:.4f}% "
        f"/ storage budget residual {1000 * result['balance']['residualM3']:.2f} L"
    )
    dest = Path("map-example-output")
    dest.mkdir(exist_ok=False)
    (dest / "changes.json").write_text(json.dumps(comparison, indent=2), encoding="utf-8")
    (dest / "network.rpt").write_text(result["report"], encoding="utf-8")
    (dest / "network.inp").write_bytes(call("swmm", scenario))
    (dest / "simulation.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
