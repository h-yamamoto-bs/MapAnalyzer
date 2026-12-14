"""Find straight portions of edited pipes that lack ink on the original page."""

from heapq import heappush, heapreplace
from math import ceil, dist

import cv2 as cv
import numpy as np

from .follow import Blank, ink_features
from .network import Record
from .vision import read_file


class Interruption(Blank):
    edge: int
    interior: bool


class Inspection(Record):
    length: float
    unsupported: float
    count: int
    spans: list[Interruption]


def inspect(data, settings, graph, radius=2, minimum=7):
    image = read_file(data, settings)[0]
    h, w = image.shape[:2]
    nodes = {v.id: v.xy for v in graph.nodes}
    if any(x > w or y > h for x, y in nodes.values()):
        raise ValueError("図面の範囲外の点があります。解析時のページと解像度を確認してください")
    if sum(dist(nodes[e.a], nodes[e.b]) for e in graph.edges) > 8_000_000:
        raise ValueError("検査の対象が長すぎます。対象のラインを絞ってください")
    # Use the same local contrast and color test as interactive tracing.
    # Overlap rows to avoid seams in the background estimator.
    near = np.empty((h, w), np.uint8)
    for y in range(0, h, 384):
        start = max(0, y - 80)
        end = min(h, y + 384)
        ink, _ = ink_features(image[start : end + 80], settings, need_strength=False)
        near[y:end] = ink[y - start : end - start]
    del image
    if radius:
        kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE, (radius * 2 + 1,) * 2)
        near = cv.dilate(near, kernel)

    total = 0.0
    unsupported = 0.0
    count = 0
    longest = []
    for edge in graph.edges:
        a, b = nodes[edge.a], nodes[edge.b]
        length = dist(a, b)
        steps = max(1, ceil(length))
        total += length
        samples = np.linspace(a, b, 2 * steps + 1)[1::2]
        x, y = np.clip(np.rint(samples).astype(int), 0, [w - 1, h - 1]).T
        blank = 1 - near[y, x]
        unsupported += float(blank.sum()) * length / steps
        if not blank.any():
            continue
        spans = np.flatnonzero(np.diff(np.r_[0, blank, 0])).reshape(-1, 2)
        lengths = (spans[:, 1] - spans[:, 0]) * length / steps
        for index in np.flatnonzero(lengths >= minimum):
            k, z = spans[index]
            run = float(lengths[index])
            item = (run, -count, edge.id, a, b, k / steps, z / steps)
            count += 1
            if len(longest) < 200:
                heappush(longest, item)
            elif item > longest[0]:
                heapreplace(longest, item)
    spans = []
    for run, _, edge, a, b, k, z in sorted(longest, reverse=True):
        start, end = [tuple(u + (v - u) * t for u, v in zip(a, b)) for t in (k, z)]
        spans.append(
            Interruption(
                edge=edge, start=start, end=end, pixels=run, interior=min(dist(start, a), dist(b, end)) >= 1.0
            )
        )
    return Inspection(length=total, unsupported=unsupported, count=count, spans=spans)
