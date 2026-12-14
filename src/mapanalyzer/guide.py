"""Interactive extraction from examples of pipe and non-pipe strokes.

The colour model belongs to one page. It neither persists a classifier nor
uses samples or ground truth from other drawings.
"""

from functools import lru_cache
from math import ceil
from time import perf_counter
from typing import Annotated

import cv2 as cv
import numpy as np
from pydantic import Field, StrictBool, TypeAdapter

from .network import Record, gaps, taps
from .schemas import Detection
from .tones import paper
from .vision import read_file, rectangle_candidates, trace


class Mark(Record):
    x: float = Field(ge=0, le=4800)
    y: float = Field(ge=0, le=4800)
    pipe: StrictBool


marks_type = TypeAdapter(Annotated[list[Mark], Field(min_length=1, max_length=32)])


class Guided(Detection):
    notes: list[str]


@lru_cache(maxsize=1)
def palette():
    # Quantise each channel to 5 bits. The cost of comparing prototypes is
    # bounded even for an A0 scan. Avoid a page-sized float array per sample.
    i = np.arange(32768, dtype=np.uint16)
    colors = np.column_stack((i >> 10, (i >> 5) & 31, i & 31)).astype(np.uint8) * 8 + 4
    return cv.cvtColor(colors[None], cv.COLOR_BGR2Lab)[0].astype(np.float32)


def table(positive, negative, tolerance):
    def distance(samples):
        best = np.full(32768, np.inf, np.float32)
        for color in samples:
            delta = palette() - color
            best = np.minimum(best, np.einsum("ij,ij->i", delta, delta))
        return best

    accept = distance(positive)
    reject = distance([*negative, np.array([255, 128, 128], np.float32)])
    return ((accept < reject) & (accept <= tolerance**2)).astype(np.uint8) * 255


def pick(image, x, y):
    # Prefer the selected stroke. If the click misses by a couple of pixels,
    # search a tiny neighbourhood for ink, biased toward nearby pixels.
    x0, y0 = max(0, x - 3), max(0, y - 3)
    patch = image[y0 : y + 4, x0 : x + 4]
    yy, xx = np.indices(patch.shape[:2])
    d = np.hypot(xx + x0 - x, yy + y0 - y)
    darkness = 255 - patch.min(axis=2).astype(np.float32)
    score = darkness / (1 + d**2 * 0.36)
    i, j = np.unravel_index(np.argmax(score), patch.shape[:2])
    x, y = int(j + x0), int(i + y0)
    if darkness[i, j] < 14:
        return x, y, None
    color = cv.cvtColor(image[y : y + 1, x : x + 1], cv.COLOR_BGR2Lab)[0, 0]
    return x, y, color.astype(np.float32)


def ink_mask(image, gray, lut, *, chromatic):
    # Lookup in bands to bound peak working memory.
    out = np.empty_like(gray)
    for start in range(0, len(out), 256):
        band = image[start : start + 256]
        indices = (band[:, :, 0].astype(np.uint16) >> 3) << 10
        indices |= (band[:, :, 1].astype(np.uint16) >> 3) << 5
        indices |= band[:, :, 2] >> 3
        out[start : start + 256] = lut[indices]
    if chromatic:
        # At a crossing of two differently coloured pipes, JPEG subsampling
        # can create a narrow stripe in neither colour. Retain only ink.
        bridge = cv.morphologyEx(out, cv.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        return out | (bridge & cv.inRange(gray, 0, 215))
    # Suppress pale anti-aliasing fringes along a rejected dark border.
    darker = cv.erode(gray, None)
    near_reject = cv.dilate((out == 0).astype(np.uint8), None)
    out[(cv.subtract(gray, darker) > 36) & (near_reject != 0)] = 0
    return out


def through_obstacles(ink, thin, obstacle_radius):
    """Continue well-supported runs across a *printed* obstruction.

    Use the same angle for opening and closing. Mixing support from
    perpendicular runs tends to create spurious branches at a wall.
    """
    through = np.zeros_like(ink)
    reach = min(46, round(7 * obstacle_radius))
    extension = min(24, round(3.5 * obstacle_radius))
    for angle in np.linspace(0, np.pi, 12, endpoint=False):

        def kernel(length, angle=angle):
            dx, dy = round(length * np.cos(angle)), round(length * np.sin(angle))
            k = np.zeros((2 * abs(dy) + 1, 2 * abs(dx) + 1), np.uint8)
            cv.line(k, (abs(dx) - dx, abs(dy) - dy), (abs(dx) + dx, abs(dy) + dy), 1)
            return k

        base = kernel(8)
        support = cv.morphologyEx(thin, cv.MORPH_OPEN, base, borderValue=0)
        aligned = cv.morphologyEx(support, cv.MORPH_CLOSE, kernel(reach), borderValue=0)
        continuous = cv.dilate(aligned, kernel(extension)) & ink
        through |= cv.morphologyEx(continuous, cv.MORPH_OPEN, base, borderValue=0)
    return ink & cv.dilate(through, None)


def separate_width(mask, samples, notes, settings, patterns):
    """Handle two strokes with similar ink but distinct local thickness."""
    if not any(not p for p, _, _ in samples):
        return mask
    dt = cv.distanceTransform(mask, cv.DIST_L2, 5)
    good, bad = [], []
    for pipe, x, y in samples:
        # Measure the local inscribed radius, not the offset of the click
        # from the stroke boundary.
        r = float(dt[max(0, y - 3) : y + 4, max(0, x - 3) : x + 4].max())
        if r:
            (good if pipe else bad).append(r)
    if not good or not bad:
        return mask
    small = [r for r in bad if r <= min(good) - 0.85]
    large = [r for r in bad if r >= max(good) + 0.85]
    if len(small) + len(large) < len(bad):
        if patterns:
            reduced = repeated_strokes(mask, settings, samples, notes)
            if reduced is not None:
                return reduced
        notes.append("排水管と除外線の色と太さが似ています。同じ見た目の線は手動で選別してください。")
    if small:
        cutoff = (max(small) + min(good)) / 2
        radius = min(60, max(1, round(min(good)) - 1))
        core = (dt >= cutoff).astype(np.uint8) * 255
        mask &= cv.dilate(core, cv.getStructuringElement(cv.MORPH_ELLIPSE, (2 * radius + 1,) * 2))
        notes.append("細い除外線を参考にしました。細い枝が消えていないか確認してください。")
    if large:
        cutoff = (min(large) + max(good)) / 2
        radius = min(60, max(1, round(cutoff)))
        core = (dt >= cutoff).astype(np.uint8) * 255
        thin = mask & ~cv.dilate(core, cv.getStructuringElement(cv.MORPH_ELLIPSE, (2 * radius + 1,) * 2))
        # Restore aligned thin strokes *through* an inked obstruction. A
        # genuine white gap is never filled here. The result is a proposal.
        mask = through_obstacles(mask, thin, min(large))
        notes.append(
            "太い除外線との重なりを直線方向に追跡しました。端点の過延長、曲線の欠け、交点の接続を確認してください。"
        )
    return mask


def repeated_strokes(ink, settings, samples, notes):
    """Align similar rectangular bays by centre and vote on recurring ink.

    Only used by explicit request. Limit total patch area and reject
    overlapping windows so nearby copies of one frame cannot vote twice.
    """
    h, w = ink.shape
    rects = rectangle_candidates(ink, settings, include_border=True)
    discard = np.zeros_like(ink)
    groups = []
    occupied = np.zeros_like(ink)
    padding = 12
    for a, b, c, d, t in sorted(rects, key=lambda r: (r[0] - r[2]) * (r[1] - r[3]), reverse=True):
        # A negative sample on a single frame also rejects its outline.
        for positive, x, y in samples:
            if (
                not positive
                and a - t <= x <= c + t
                and b - t <= y <= d + t
                and min(abs(x - a), abs(x - c), abs(y - b), abs(y - d)) <= t
            ):
                cv.rectangle(discard, (a, b), (c, d), 255, t + 4)
                break
        if min(c - a, d - b) < settings.minimum:
            continue
        group = next(
            (
                g
                for g in groups
                if abs((g[0][2] - g[0][0]) - (c - a)) <= 6 and abs((g[0][3] - g[0][1]) - (d - b)) <= 6
            ),
            None,
        )
        if group is None:
            groups.append([(a, b, c, d, t)])
        else:
            group.append((a, b, c, d, t))
    count = 0
    inspected = 0
    for group in groups:
        if len(group) < 3:
            continue
        pw = round(np.median([c - a for a, b, c, d, _ in group])) + 2 * padding
        ph = round(np.median([d - b for a, b, c, d, _ in group])) + 2 * padding
        patches, pending = [], []
        for a, b, c, d, _ in group:
            x, y = round((a + c - pw) / 2), round((b + d - ph) / 2)
            if not (0 <= x <= w - pw and 0 <= y <= h - ph):
                continue
            roi = np.s_[y : y + ph, x : x + pw]
            inspected += pw * ph
            if inspected > ink.size * 8:
                raise ValueError("矩形の重なりが多すぎます。解析範囲を絞るか設備の除去を解除してください")
            if cv.countNonZero(occupied[roi]) > 0.15 * pw * ph:
                continue
            if any(max(0, pw - abs(x - u)) * max(0, ph - abs(y - v)) > 0.15 * pw * ph for u, v in pending):
                continue
            pending.append((x, y))
            patches.append(roi)
        if len(patches) < 3:
            continue
        votes = np.zeros((ph, pw), np.uint16)
        for roi in patches:
            votes += cv.dilate(ink[roi], None) > 0
        common = (votes >= ceil(len(patches) * 0.65)).astype(np.uint8) * 255
        if cv.countNonZero(common) < (pw + ph):
            continue
        for roi in patches:
            occupied[roi] = 255
            discard[roi] |= common
        count += len(patches)
    if not cv.countNonZero(discard):
        notes.append("除外線を含む矩形や繰り返しを見つけられませんでした。")
        return None
    if any(positive and discard[y, x] for positive, x, y in samples):
        notes.append("排水管の見本が共通の輪郭に重なるため、設備の除去を見送りました。")
        return None
    result = through_obstacles(ink, ink & ~discard, 5)
    if any(
        positive and not np.any(result[max(0, y - 3) : y + 4, max(0, x - 3) : x + 4])
        for positive, x, y in samples
    ):
        notes.append("排水管の見本が欠けるため、設備の除去を見送りました。")
        return None
    notes.append(
        f"共通の輪郭（{count}区画）と除外指定された枠を調べました。繰り返し配管の欠けや誤接続を確認してください。"
    )
    return result


def extract(data, settings, marks, *, patterns=False):
    if patterns and not any(not p.pipe for p in marks):
        raise ValueError("設備の除去には除外線の見本を置いてください")
    if not any(p.pipe for p in marks):
        raise ValueError("排水管の中心に見本を1点以上置いてください")
    started = perf_counter()
    image = read_file(data, settings)[0]
    h, w = image.shape[:2]
    x0, y0, width, height = settings.roi or (0, 0, w, h)
    if min(x0, y0) < 0 or min(width, height) < 2 or x0 + width > w or y0 + height > h:
        raise ValueError("解析範囲が図面外です")
    roi = image[y0 : y0 + height, x0 : x0 + width]
    if settings.invert:
        roi = 255 - roi
    gray = cv.cvtColor(roi, cv.COLOR_BGR2GRAY)
    notes = []
    # Equalise slow changes of paper brightness before sampling the ink.
    # Do not amplify deep shadows or extensive filled areas.
    base = paper(gray)
    if base is not None:
        roi = cv.merge([cv.divide(c, base, scale=248) for c in cv.split(roi)])
        gray = cv.cvtColor(roi, cv.COLOR_BGR2GRAY)
        notes.append("用紙の明るさのむらを補正しました。濃い塗りつぶしの周辺を確認してください。")
    del base
    positive, negative, strokes = [], [], []
    for i, mark in enumerate(marks, 1):
        if not (x0 <= mark.x < x0 + width and y0 <= mark.y < y0 + height):
            raise ValueError(f"見本 {i} が解析範囲の外にあります")
        u, v = min(width - 1, round(mark.x) - x0), min(height - 1, round(mark.y) - y0)
        x, y, color = pick(roi, u, v)
        if color is None:
            if mark.pipe:
                raise ValueError(f"見本 {i} 付近に線がありません。排水管の中心を選んでください")
            continue
        (positive if mark.pipe else negative).append(color)
        strokes.append((mark.pipe, x, y, color))
    # If two examples have indistinguishable colour, let thickness decide.
    distinct = [c for c in negative if all(np.linalg.norm(c - p) >= 12 for p in positive)]
    chromatic = any(np.linalg.norm(c[1:] - 128) > 26 for c in positive)
    spread = 0.93 if chromatic else (0.64 if max(c[0] for c in positive) <= 85 else 0.35)
    lut = table(positive, distinct, max(8, settings.color_range * spread))
    ink = ink_mask(roi, gray, lut, chromatic=chromatic)
    if cv.countNonZero(ink) > 0.55 * ink.size:
        raise ValueError("一致する面積が広すぎます。背景を避けて見本を置き直してください")
    if len(distinct) < len(negative):
        width_samples = [
            (pipe, x, y)
            for pipe, x, y, c in strokes
            if pipe or any(np.linalg.norm(c - p) < 12 for p in positive)
        ]
        ink = separate_width(ink, width_samples, notes, settings, patterns)
    elif patterns:
        notes.append("排水管と除外線の色に差があるため、見本の色を使って抽出しました。")
    if not cv.countNonZero(ink):
        raise ValueError("見本に一致する線がありません。見本の位置と色の許容差を見直してください")
    mask = np.zeros((h, w), np.uint8)
    mask[y0 : y0 + height, x0 : x0 + width] = ink
    graph = trace(mask, settings, denoise=settings.denoise)
    if not graph.edges:
        raise ValueError("見本に合う長い線がありません。見本や最小の連結範囲を見直してください")
    return Guided(
        graph=graph,
        gaps=gaps(graph),
        taps=taps(graph),
        notes=notes,
        ms=round(1000 * (perf_counter() - started)),
    )
