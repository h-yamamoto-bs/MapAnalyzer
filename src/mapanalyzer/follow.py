"""Interactive fallback for a missing run. Read ink from the drawing, not a selected graph."""

import itertools
from math import ceil, dist, floor, hypot, sqrt
from typing import Annotated

import cv2 as cv
import numpy as np
from pydantic import Field, TypeAdapter

from .network import Record
from .vision import read_file

point = tuple[float, float]
anchors_type = TypeAdapter(Annotated[list[point], Field(min_length=2, max_length=12)])


class Blank(Record):
    start: point
    end: point
    pixels: float


class Followed(Record):
    points: list[point]
    length: float
    unsupported: float
    blanks: list[Blank]
    downsampled: bool


def ink_features(img, s, *, need_strength=True):
    if s.color:
        delta = np.array(list(bytes.fromhex(s.color[1:]))[::-1], np.float32)
        difference = img.astype(np.float32) - delta
        rgb = np.sqrt(np.sum(difference * difference, axis=2))
        ink = np.uint8(rgb <= s.color_range)
        if not need_strength:
            return ink, None
        strength = np.maximum(0, 1 - rgb / (s.color_range * 1.6))
    else:
        gray = cv.cvtColor(img, cv.COLOR_BGR2GRAY)
        if s.invert:
            gray = 255 - gray
        # Local contrast locates faint pencil marks, even on a sloping background.
        width = max(17, min(73, 2 * s.width + 7))
        background = cv.morphologyEx(gray, cv.MORPH_CLOSE, np.ones((width, width), np.uint8))
        contrast = cv.subtract(background, gray)
        ink = np.uint8((gray <= s.threshold) | (contrast >= 22))
        if not need_strength:
            return ink, None
        strength = np.maximum(
            (255 - gray).astype(np.float32) / 255, np.minimum(1, contrast.astype(np.float32) / 110)
        )
    return ink, strength


def features(img, s):
    ink, strength = ink_features(img, s)
    # Prefer the center of a stroke to its two edges. Keep a nonzero travel
    # cost even in solid black in order to discourage large detours.
    depth = cv.distanceTransform(ink, cv.DIST_L2, 5)
    center = np.minimum(depth, 30)
    cost = 0.038 + 0.21 / (center + 0.25) ** 1.6 + 0.10 * (1 - strength)
    cost[ink == 0] = 1
    return cost.astype(np.float32), ink


def leg(img, start, end, s):
    h, w = img.shape[:2]
    length = dist(start, end)
    if length < 2:
        raise ValueError("隣り合う指定点は 2 px 以上離してください")
    pad = int(min(640, max(80, length * 0.32)))
    x0, y0 = [max(0, floor(min(a, b)) - pad) for a, b in zip(start, end)]
    x1, y1 = [min(limit, ceil(max(a, b)) + pad + 1) for a, b, limit in zip(start, end, [w, h])]
    origin = np.array([x0, y0])
    crop = img[y0:y1, x0:x1]
    # Limit memory in the shortest-path map, including for large-format scans.
    factor = min(1.0, sqrt(1_500_000 / ((x1 - x0) * (y1 - y0))))
    if factor < 1:
        crop = cv.resize(crop, None, fx=factor, fy=factor, interpolation=cv.INTER_AREA)
    scale = np.array([crop.shape[1] / (x1 - x0), crop.shape[0] / (y1 - y0)])

    def pixel(p):
        limit = np.array([crop.shape[1] - 1, crop.shape[0] - 1])
        return np.clip(np.rint((np.asarray(p) - origin + 0.5) * scale - 0.5), 0, limit).astype(int)

    a, b = pixel(start), pixel(end)
    if np.array_equal(a, b):
        raise ValueError("指定点をもう少し離してください")
    cost, ink = features(crop, s)
    path = cv.segmentation_IntelligentScissorsMB()
    path.setWeights(0, 0, 1)
    path.applyImageFeatures(np.zeros_like(ink), np.zeros((*ink.shape, 2), np.float32), cost)
    path.buildMap(tuple(a.tolist()))
    line = path.getContour(tuple(b.tolist())).reshape(-1, 2)
    if len(line) < 2:
        raise ValueError("線を追跡できませんでした。途中にも点を指定してください")
    raw = (line + 0.5) / scale - 0.5 + origin
    raw[0], raw[-1] = start, end
    fitted = cv.approxPolyDP(raw.astype(np.float32), min(3, s.tolerance), False).reshape(-1, 2)
    if len(fitted) < 2:
        fitted = np.asarray([start, end])
    vertices = [tuple(map(float, v)) for v in fitted]
    vertices[0], vertices[-1] = start, end
    # Measure the fitted line against the ink within a one-pixel allowance.
    # Report contiguous blank spans as geometry so the preview can highlight them.
    near = cv.dilate(ink, np.ones((3, 3), np.uint8))
    blanks = []
    total = 0.0
    for u, v in itertools.pairwise(vertices):
        span = hypot(v[0] - u[0], v[1] - u[1])
        total += span
        steps = max(1, ceil(span))
        test = np.linspace(u, v, 2 * steps + 1)[1::2]
        x, y = pixel(test).T
        outside = 1 - near[y, x]
        breaks = np.nonzero(np.diff(np.r_[0, outside, 0]))[0]

        def at(i, steps=steps, u=u, v=v):
            return tuple(a + (b - a) * i / steps for a, b in zip(u, v))

        for k, z in breaks.reshape(-1, 2):
            blanks.append(Blank(start=at(k), end=at(z), pixels=span * (z - k) / steps))
    return vertices, blanks, total, factor < 1


def follow(data, s, anchors):
    img = read_file(data, s)[0]
    h, w = img.shape[:2]
    if any(not (0 <= x <= w and 0 <= y <= h) for x, y in anchors):
        raise ValueError("図面内に指定点を置いてください")
    result = Followed(points=[anchors[0]], length=0, unsupported=0, blanks=[], downsampled=False)
    for a, b in itertools.pairwise(anchors):
        try:
            vertices, blanks, length, small = leg(img, a, b, s)
        except cv.error as exc:
            raise ValueError("画像の追跡に失敗しました。指定点を増やして範囲を絞ってください") from exc
        result.points.extend(vertices[1:])
        if len(result.points) > 512:
            raise ValueError("点が多すぎます。区間を分けてください")
        result.length += length
        result.blanks.extend(blanks)
        result.unsupported += sum(g.pixels for g in blanks)
        result.downsampled |= small
    result.blanks.sort(key=lambda g: g.pixels, reverse=True)
    result.blanks = result.blanks[:500]
    return result
