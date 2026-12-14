import shutil
import sys
from io import BytesIO
from pathlib import Path

import cv2 as cv
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from mapanalyzer.ocr import matches, rows, search
from mapanalyzer.vision import Settings

EX = Path(__file__).resolve().parents[2] / "examples"


def test_tsv_and_japanese_spacing():
    sample = "\n".join(
        f"5\t1\t1\t1\t1\t{i + 1}\t{10 + 20 * i}\t30\t20\t20\t80\t{letter}"
        for i, letter in enumerate("放流口")
    )
    labels = matches(rows(sample, 200, 100), (20, 60), (400, 200))
    assert len(labels) == 1
    assert labels[0].label == "放流口" and labels[0].x == 100 and labels[0].y == 140
    terms = matches(
        [("DRYER", 0.3, 0.4), ("最終 放 流 口", 0.6, 0.5), ("outＦＡＬＬ ", 0.2, 0.4)], (0, 0), (1000, 500)
    )
    assert [term.label for term in terms] == ["最終放流口", "OUTFALL"]


def test_enhance_roi_and_position(monkeypatch):
    shapes = []

    def read(patch, single_line):
        assert not single_line
        shapes.append(patch.shape)
        return "local", ["eng"], [("OUTLET", 0.5, 0.5)] if len(shapes) > 1 else []

    monkeypatch.setattr("mapanalyzer.ocr.recognize", read)
    result = search((EX / "west.png").read_bytes(), Settings(roi=(1400, 900, 400, 300)))
    assert result.enhanced and len(shapes) == 2
    assert result.labels[0].x == 1600 and result.labels[0].y == 1050


def test_tsv_word_location_ignores_nearby_annotation():
    words = [(0, "P-01"), (80, "最終"), (120, "放流"), (160, "口"), (380, "OUTFALL")]
    tsv = "\n".join(f"5\t1\t1\t1\t1\t{i}\t{x}\t5\t40\t20\t85\t{s}" for i, (x, s) in enumerate(words))
    labels = matches(rows(tsv, 500, 50), (0, 0), (500, 50))
    assert [(m.label, m.x) for m in labels] == [("最終放流口", 140), ("OUTFALL", 400)]
    assert not list(rows(tsv.replace("160\t5", "300\t5").replace("OUTFALL", "note"), 500, 50))


def test_tesseract_single_line_keeps_roi_position(monkeypatch):
    image = np.full((400, 1000), 255, np.uint8)
    cv.putText(image, "OUTFALL", (360, 240), cv.FONT_HERSHEY_SIMPLEX, 2.3, 0, 4, cv.LINE_AA)
    calls = []

    def read(patch, single_line):
        calls.append(single_line)
        return "Tesseract", ["eng"], [("OUTFALL", 0.5, 0.5)] if single_line else []

    monkeypatch.setattr("mapanalyzer.ocr.recognize", read)
    result = search(cv.imencode(".png", image)[1].tobytes(), Settings(roi=(222, 120, 530, 160)))
    assert calls == [False, True] and result.enhanced
    assert abs(result.labels[0].x - 512) < 3 and abs(result.labels[0].y - 216) < 3


@pytest.mark.skipif(sys.platform != "darwin" and not shutil.which("tesseract"), reason="No local OCR engine")
def test_ocr_installed():
    image = np.full((400, 1000), 255, np.uint8)
    cv.putText(image, "OUTFALL", (360, 240), cv.FONT_HERSHEY_SIMPLEX, 2.3, 0, 4, cv.LINE_AA)
    result = search(cv.imencode(".png", image)[1].tobytes(), Settings())
    assert any(n.label == "OUTFALL" and 400 < n.x < 650 and 150 < n.y < 260 for n in result.labels), result


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS Vision smoke test")
def test_japanese_vision():
    font = Path("/System/Library/Fonts/Hiragino Sans GB.ttc")
    if not font.is_file():
        pytest.skip("No CJK system font")
    im = Image.new("RGB", (1200, 600), "white")
    draw = ImageDraw.Draw(im)
    draw.text((400, 310), "最終放流口", fill="black", font=ImageFont.truetype(str(font), 26))
    b = BytesIO()
    im.save(b, format="PNG")
    result = search(b.getvalue(), Settings())
    if "ja-JP" not in result.languages:
        pytest.skip("No Japanese Vision language")
    assert any(n.label.endswith("放流口") and 400 < n.x < 560 and 300 < n.y < 370 for n in result.labels)


def test_numbered_outlets_and_custom_literal(monkeypatch):
    words = [("Out1", 0.1, 0.5), ("LAYOUT3", 0.25, 0.5), ("OUT-012", 0.6, 0.5), ("Out_3", 0.72, 0.5)]
    assert [m.label for m in matches(words, (0, 0), (1000, 1200))] == ["OUT1", "OUT-012", "OUT_3"]

    def read(patch, single_line, pattern):
        return "local", ["jpn"], [("放流[１]", 0.22, 0.5), ("放流1", 0.62, 0.5)]

    monkeypatch.setattr("mapanalyzer.ocr.recognize", read)
    labels = search((EX / "west.png").read_bytes(), Settings(), term="放流[1]").labels
    assert len(labels) == 1 and labels[0].label == "放流[1]"
