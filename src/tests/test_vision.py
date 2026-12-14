import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2 as cv
import numpy as np
import pytest
from PIL import Image

from mapanalyzer.network import Graph, Operation, adjacency, edit, gaps
from mapanalyzer.vision import Settings, analyze, read_file, trace

EX = Path(__file__).resolve().parents[2] / "examples"


def draw(file="west.pdf", **options):
    return analyze((EX / file).read_bytes(), Settings(**options))


def graph(doc, key):
    return Graph.model_validate(doc["results"][key]["graph"])


def test_vector_and_raster_agree():
    d = draw()
    g = graph(d, "vector")
    assert len(d["results"]) == 10
    assert d["outletLabels"][0]["label"] == "OUTFALL"
    assert d["width"] == 1800 and d["height"] == 1200
    assert len(g.nodes) == 47 and len(g.edges) == 50 and len(g.groups) == 16
    assert g.nodes[-1].xy == (1700, 1070)
    assert sorted(map(len, adjacency(g).values())) == sorted(map(len, adjacency(graph(d, "hybrid")).values()))
    assert d["results"]["pixel"]["graph"]["edges"] != d["results"]["hybrid"]["graph"]["edges"]
    assert all(not n.outlet and not n.inlet for n in g.nodes)


def test_gap_proposal_not_automatic():
    d = draw("break.pdf")
    for key in ["hybrid", "vector"]:
        g = graph(d, key)
        (pair,) = gaps(g)
        assert 20 < pair["pixels"] < 35
        fixed = edit(g, [Operation(action="connect", id=pair["a"], other=pair["b"])])
        assert not gaps(fixed)
        assert len(g.edges) == len(fixed.edges) - 1


def test_page_color_region_and_scaling():
    d = draw("book.pdf", page=3, color="#0088bf")
    assert d["pages"] == 5
    assert len(graph(d, "color").edges) == 50
    d = draw("west.pdf", resolution=1200, roi=(100, 100, 400, 400))
    g = graph(d, "vector")
    assert g.edges and all(100 <= n.x < 500 and 100 <= n.y < 500 for n in g.nodes)
    with pytest.raises(ValueError):
        draw("book.pdf", page=6)
    with pytest.raises(ValueError):
        draw("west.pdf", roi=(0, 0, 1900, 500))


def test_circle_preserved_and_parallel_not_merged():
    mask = np.zeros((210, 330), np.uint8)
    cv.circle(mask, (100, 100), 70, 255, 3)
    cv.line(mask, (210, 20), (210, 180), 255, 3)
    cv.line(mask, (220, 20), (220, 180), 255, 3)
    g = trace(mask, Settings())
    adj = adjacency(g)
    assert len(g.groups) == 3
    assert sum(len(v) == 1 for v in adj.values()) == 4
    assert len(g.edges) == len(g.nodes) - 2


@pytest.mark.parametrize("gap", [2, 5, 12, 25, 38])
def test_broken_single_pixel_lines(gap):
    mask = np.zeros((160, 560), np.uint8)
    mask[75, 40:240] = 255
    mask[75, 240 + gap : 485] = 255
    g = trace(mask, Settings(width=1))
    assert len(g.edges) == 2 and len(gaps(g)) == 1
    assert gaps(g)[0]["pixels"] == gap + 1


def test_transparent_tiff_inversion():
    first = Image.new("RGBA", (160, 100), (0, 0, 0, 0))
    second = Image.new("RGB", (160, 100), "black")
    for x in range(10, 140):
        second.putpixel((x, 30), (255, 255, 255))
    b = io.BytesIO()
    first.save(b, format="TIFF", save_all=True, append_images=[second])
    assert not graph(analyze(b.getvalue(), Settings()), "pixel").edges
    assert len(graph(analyze(b.getvalue(), Settings(page=2, invert=True, width=1)), "pixel").edges) == 1


def test_serialized_pdfium():
    data = (EX / "book.pdf").read_bytes()
    with ThreadPoolExecutor(max_workers=3) as pool:
        outputs = list(pool.map(lambda n: read_file(data, Settings(page=n))[2], range(1, 6)))
    assert outputs == [5] * 5


def test_vector_style_override():
    doc = draw("dashed.pdf", width=19)
    style = next(k for k in doc["pdfStyles"] if "#181818" in k)
    assert style.endswith("破線") and "vector" not in doc["results"]
    assert len(graph(draw("dashed.pdf", width=19, pdf_styles=[style]), "vector").edges) == 50


@pytest.mark.parametrize("file,res", [("grated.pdf", 1800), ("grated.png", 1200), ("grated.png", 1800)])
def test_grating_collapses_cells_and_preserves_real_loops(file, res):
    d = draw(file, resolution=res)
    assert d["recommended"] == "grating"
    g = graph(d, "grating")
    adj = adjacency(g)
    assert sum(len(v) > 2 for v in adj.values()) == 19 and len(g.edges) - len(g.nodes) + 1 == 4
    assert len(graph(d, "pixel").edges) > 8 * len(g.edges)


def test_diagonal_dashes_do_not_change_raw_pixel_drawing():
    a = np.full((420, 600), 255, np.uint8)
    for x in range(20, 560, 20):
        cv.line(a, (x, 20 + x // 2), (x + 10, 25 + x // 2), 0, 4)
    d = analyze(cv.imencode(".png", a)[1].tobytes(), Settings())
    assert len(graph(d, "dashes").edges) == 1
    assert len(graph(d, "pixel").edges) == 0


def test_small_void_filter_optional():
    mask = np.zeros((240, 500), np.uint8)
    cv.line(mask, (50, 150), (450, 150), 255, 8)
    for i in [60, 100, 125, 200, 405]:
        cv.circle(mask, (i, 150), 1, 0, -1)
    assert len(trace(mask, Settings(), denoise=False).edges) > 1
    assert len(trace(mask, Settings(), denoise=True).edges) == 1
