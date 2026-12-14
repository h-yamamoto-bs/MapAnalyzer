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

    def read(patch):
        shapes.append(patch.shape)
        return "local", ["eng"], [("OUTLET", 0.5, 0.5)] if len(shapes) > 1 else []

    monkeypatch.setattr("mapanalyzer.ocr.recognize", read)
    result = search((EX / "west.png").read_bytes(), Settings(roi=(1400, 900, 400, 300)))
    assert result.enhanced and len(shapes) == 2
    assert result.labels[0].x == 1600 and result.labels[0].y == 1050


@pytest.mark.skipif(sys.platform != "darwin" and not shutil.which("tesseract"), reason="No local OCR engine")
def test_ocr_installed():
    image = np.full((400, 1000), 255, np.uint8)
    cv.putText(image, "OUTFALL", (360, 240), cv.FONT_HERSHEY_SIMPLEX, 2.3, 0, 4, cv.LINE_AA)
    result = search(cv.imencode(".png", image)[1].tobytes(), Settings())
    assert any(n.label == "OUTFALL" and 400 < n.x < 650 and 150 < n.y < 260 for n in result.labels)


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
