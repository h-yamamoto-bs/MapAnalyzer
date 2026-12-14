"""Optional, local outlet-label search. Never supply arbitrary OCR parameters."""

import json
import re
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

terms = re.compile("|".join(map(re.escape, OUTLET_WORDS)) + r"|(?<![A-Z])OUT[-_]?\d{1,4}(?!\d)")


def normalized(text):
    return "".join(unicodedata.normalize("NFKC", text).upper().split())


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


def rows(tsv, w, h, pattern=terms):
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
        grouped[tuple(items[1:5])].append((normalized(items[11]), x, y, x + a, y + b))
    for tokens in grouped.values():
        # Use the boxes covered by the matched term, not the centre of a whole
        # line that may include other labels, coordinates and equipment IDs.
        chars, owners = [], []
        for i, (token, left, top, _, bottom) in enumerate(tokens):
            if i and left - tokens[i - 1][3] > 2 * (bottom - top):
                chars.append("|")
                owners.append(i)
            chars.append(token)
            owners.extend([i] * len(token))
        for match in pattern.finditer("".join(chars)):
            group = tokens[owners[match.start()] : owners[match.end() - 1] + 1]
            x = (min(t[1] for t in group) + max(t[3] for t in group)) / (2 * w)
            y = (min(t[2] for t in group) + max(t[4] for t in group)) / (2 * h)
            yield match.group(), x, y


def tesseract(png, w, h, single_line=False, pattern=terms):
    exe = shutil.which("tesseract")
    if not exe:
        raise ValueError(
            "この環境では画像の文字認識を利用できません。Tesseract と日本語または英語の言語データが必要です。"
        )
    available = run([exe, "--list-langs"], b"").splitlines()
    # A second pass uses Japanese first for isolated annotations in a tight ROI.
    order = ("jpn", "eng") if single_line else ("eng", "jpn")
    languages = [lang for lang in order if lang in available]
    if not languages:
        raise ValueError("Tesseract の jpn または eng 言語データを確認してください")
    report = run(
        [
            exe,
            "stdin",
            "stdout",
            "-l",
            "+".join(languages),
            "--psm",
            "13" if single_line else "11",
            "-c",
            "tessedit_create_tsv=1",
        ],
        png,
    )
    return "Tesseract", languages, rows(report, w, h, pattern)


def matches(lines, origin, size, pattern=terms):
    found = []
    for text, x, y in lines:
        name = normalized(text)
        hit = pattern.search(name)
        if not hit or not (0 <= x <= 1 and 0 <= y <= 1):
            continue
        pos = (round(origin[0] + x * size[0], 2), round(origin[1] + y * size[1], 2))
        if any(dist(pos, (l.x, l.y)) < 18 for l in found):
            continue
        found.append(Label(x=pos[0], y=pos[1], label=hit.group()))
        if len(found) >= 80:
            break
    return found


def search(data, s, term=""):
    term = term.strip()
    if any(not c.isprintable() for c in term) or len(term) > 40:
        raise ValueError("検索語は40文字以内の表示可能な文字で指定してください")
    pattern = re.compile(re.escape(normalized(term))) if term else terms
    image, _, _, _, native, _ = read_file(data, s, words=(term,) if term else OUTLET_WORDS)
    x, y, w, h = s.roi or (0, 0, image.shape[1], image.shape[0])
    if x < 0 or y < 0 or w < 12 or h < 12 or x + w > image.shape[1] or y + h > image.shape[0]:
        raise ValueError("文字認識の範囲を確認してください")
    if term:
        hits = [label for label in native if x <= label["x"] < x + w and y <= label["y"] < y + h]
        if hits:
            return TextSearch(engine="PDF", languages=[], labels=hits)
    patch = image[y : y + h, x : x + w]
    if s.invert:
        patch = 255 - patch
    raw = patch
    engine = None
    for enhance in (False, True):
        origin, size = (x, y), (w, h)
        single_line = False
        factor = min(2, (3600 if enhance else 2800) / max(w, h))
        patch = cv.resize(
            raw, None, fx=factor, fy=factor, interpolation=cv.INTER_CUBIC if factor > 1 else cv.INTER_AREA
        )
        if enhance:
            gray = cv.cvtColor(patch, cv.COLOR_BGR2GRAY)
            smooth = cv.GaussianBlur(gray, (0, 0), 2.5)
            sharp = cv.addWeighted(gray, 2.9, smooth, -1.9, 0)
            _, patch = cv.threshold(sharp, 0, 255, cv.THRESH_BINARY + cv.THRESH_OTSU)
            if engine == "Tesseract":
                # Page segmentation can skip a single isolated word on blank
                # paper. Retain exact page coordinates when cropping the margins.
                left, top, a, b = cv.boundingRect(255 - patch)
                if 10 <= b <= 200 and 2 * b <= a <= 14 * b:
                    ph, pw = patch.shape
                    i, j = max(0, left - 12), max(0, top - 12)
                    patch = patch[j : top + b + 12, i : left + a + 12]
                    origin = x + i * w / pw, y + j * h / ph
                    size = patch.shape[1] * w / pw, patch.shape[0] * h / ph
                    single_line = True
        if term:
            engine, languages, lines = recognize(patch, single_line, pattern)
        else:
            engine, languages, lines = recognize(patch, single_line)
        labels = matches(lines, origin, size, pattern)
        if labels or enhance:
            return TextSearch(engine=engine, languages=languages, labels=labels, enhanced=enhance)


def recognize(patch, single_line=False, pattern=terms):
    png = cv.imencode(".png", patch)[1].tobytes()
    if sys.platform == "darwin" and not single_line:
        worker = Path(__file__).with_name("apple_text.py")
        try:
            languages, lines = json.loads(run([sys.executable, "-I", str(worker), *OUTLET_WORDS], png))
            engine = "Apple Vision"
        except (ValueError, TypeError):
            if not shutil.which("tesseract"):
                raise
            engine, languages, lines = tesseract(png, patch.shape[1], patch.shape[0], pattern=pattern)
    else:
        engine, languages, lines = tesseract(png, patch.shape[1], patch.shape[0], single_line, pattern)
    return engine, languages, lines
