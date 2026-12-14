"""Optional, local outlet-label search. Never supply arbitrary OCR parameters."""

import json
import shutil
import subprocess
import sys
import unicodedata
from collections import defaultdict
from math import dist
from pathlib import Path

import cv2 as cv

from .network import Record
from .schemas import Label
from .vision import read_file
from .words import OUTLET_WORDS


class TextSearch(Record):
    engine: str
    languages: list[str]
    labels: list[Label]
    enhanced: bool = False


def run(args, png):
    try:
        r = subprocess.run(args, input=png, timeout=60, check=True, capture_output=True)
    except subprocess.TimeoutExpired as e:
        raise ValueError("文字認識が 60 秒を超えました。解析範囲を狭めてください") from e
    except (subprocess.CalledProcessError, OSError) as e:
        raise ValueError("文字認識を実行できませんでした。OCR の言語設定を確認してください") from e
    return r.stdout.decode("utf-8", errors="replace")


def rows(tsv, w, h):
    # Tesseract often separates Japanese into several adjacent tokens.
    grouped = defaultdict(list)
    for line in tsv.splitlines():
        items = line.split("\t", 11)
        if len(items) != 12 or items[0] != "5" or not items[11].strip():
            continue
        try:
            x, y, a, b = map(int, items[6:10])
        except ValueError:
            continue
        grouped[tuple(items[1:5])].append((items[11], x, y, x + a, y + b))
    for tokens in grouped.values():
        # Besides tight word boxes consider a line for labels split by the engine.
        for group in [[t] for t in tokens] + ([tokens] if len(tokens) > 1 else []):
            text = "".join(t[0] for t in group)
            x = (min(t[1] for t in group) + max(t[3] for t in group)) / (2 * w)
            y = (min(t[2] for t in group) + max(t[4] for t in group)) / (2 * h)
            yield text, x, y


def tesseract(png, w, h):
    exe = shutil.which("tesseract")
    if not exe:
        raise ValueError(
            "この環境では画像の文字認識を利用できません。Tesseract と日本語または英語の言語データが必要です。"
        )
    available = run([exe, "--list-langs"], b"").splitlines()
    languages = [lang for lang in ("jpn", "eng") if lang in available]
    if not languages:
        raise ValueError("Tesseract の jpn または eng 言語データを確認してください")
    report = run([exe, "stdin", "stdout", "-l", "+".join(languages), "--psm", "11", "tsv"], png)
    return "Tesseract", languages, rows(report, w, h)


def matches(lines, origin, size):
    found = []
    for text, x, y in lines:
        name = "".join(unicodedata.normalize("NFKC", text).upper().split())
        tag = next((word for word in OUTLET_WORDS if word in name), None)
        if not tag or not (0 <= x <= 1 and 0 <= y <= 1):
            continue
        pos = (round(origin[0] + x * size[0], 2), round(origin[1] + y * size[1], 2))
        if any(dist(pos, (l.x, l.y)) < 18 for l in found):
            continue
        found.append(Label(x=pos[0], y=pos[1], label=tag))
        if len(found) >= 80:
            break
    return found


def search(data, s):
    image = read_file(data, s)[0]
    x, y, w, h = s.roi or (0, 0, image.shape[1], image.shape[0])
    if x < 0 or y < 0 or w < 12 or h < 12 or x + w > image.shape[1] or y + h > image.shape[0]:
        raise ValueError("文字認識の範囲を確認してください")
    patch = image[y : y + h, x : x + w]
    if s.invert:
        patch = 255 - patch
    raw = patch
    for enhance in (False, True):
        factor = min(2, (3600 if enhance else 2800) / max(w, h))
        patch = cv.resize(
            raw, None, fx=factor, fy=factor, interpolation=cv.INTER_CUBIC if factor > 1 else cv.INTER_AREA
        )
        if enhance:
            gray = cv.cvtColor(patch, cv.COLOR_BGR2GRAY)
            smooth = cv.GaussianBlur(gray, (0, 0), 2.5)
            sharp = cv.addWeighted(gray, 2.9, smooth, -1.9, 0)
            _, patch = cv.threshold(sharp, 0, 255, cv.THRESH_BINARY + cv.THRESH_OTSU)
        engine, languages, lines = recognize(patch)
        labels = matches(lines, (x, y), (w, h))
        if labels or enhance:
            return TextSearch(engine=engine, languages=languages, labels=labels, enhanced=enhance)


def recognize(patch):
    png = cv.imencode(".png", patch)[1].tobytes()
    if sys.platform == "darwin":
        worker = Path(__file__).with_name("apple_text.py")
        try:
            languages, lines = json.loads(run([sys.executable, "-I", str(worker), *OUTLET_WORDS], png))
            engine = "Apple Vision"
        except (ValueError, TypeError):
            if not shutil.which("tesseract"):
                raise
            engine, languages, lines = tesseract(png, patch.shape[1], patch.shape[0])
    else:
        engine, languages, lines = tesseract(png, patch.shape[1], patch.shape[0])
    return engine, languages, lines
