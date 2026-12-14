"""Numerical sensitivity of one synthetic network. No measured flow data."""

import csv
from itertools import product
from pathlib import Path

from mapanalyzer.hydraulic import Scenario, simulate
from mapanalyzer.network import Graph
from mapanalyzer.vision import Settings, analyze

ROOT = Path(__file__).resolve().parents[2]


def measure(graph, rate, duration, step):
    result = simulate(Scenario(graph=graph, rate=rate, duration=duration, routingStep=step))
    balance = result["balance"]
    assert len(result["outlets"]) == 1
    return {
        "engine": result["engine"],
        "inlet_lps": rate,
        "duration_s": duration,
        "max_step_s": step,
        "internal_peak_lps": round(result["outfallPeaks"][0], 5),
        "sample_peak_lps": max(f["discharge"][0] for f in result["frames"]),
        "sample_period_s": result["step"],
        "inflow_l": round(1000 * balance["inflowM3"], 4),
        "outflow_l": round(1000 * balance["outflowM3"], 4),
        "overflow_l": round(1000 * balance["floodM3"], 4),
        "final_storage_l": round(1000 * balance["finalM3"], 4),
        "residual_l": round(1000 * balance["residualM3"], 4),
        "residual_pct": round(balance["relativePercent"], 5),
        "swmm_error_pct": round(result["error"], 5),
        "worst_reported_node_pct": max(map(abs, result["localErrors"].values()), default=None),
        "nodes_not_converged": sum(n["nonConverged"] > 0 for n in result["nodeStats"]),
    }


if __name__ == "__main__":
    data = (ROOT / "examples" / "west.pdf").read_bytes()
    graph = Graph.model_validate(analyze(data, Settings())["results"]["vector"]["graph"])
    min(graph.nodes, key=lambda n: n.x).inlet = True
    max(graph.nodes, key=lambda n: n.x).outlet = True
    rows = [measure(graph, *p) for p in product((12, 35, 130), (600, 1200, 1800, 3600), (0.25, 0.1, 0.05))]
    with (ROOT / "docs" / "flow-sensitivity.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
