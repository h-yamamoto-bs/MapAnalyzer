"""Local PDF/raster readers and independent mask generators."""

import base64
import itertools
from ctypes import byref, c_float, c_int, c_uint
from functools import lru_cache
from io import BytesIO
from math import dist, sqrt
from threading import Lock
from time import perf_counter

import cv2 as cv
import numpy as np
import pypdfium2 as pdf
from PIL import Image, ImageOps
from pydantic import Field
from pypdfium2 import raw

from .network import Graph, Record, gaps, make_graph, taps
from .symbols import symbols
from .tones import midtones
from .words import OUTLET_WORDS

pdf_lock = Lock()
cv.setNumThreads(2)


class Settings(Record):
    page: int = Field(1, ge=1)
    resolution: int = Field(1800, ge=800, le=4800)
    threshold: int = Field(125, ge=1, le=254)
    width: int = Field(3, ge=1, le=30)
    minimum: int = Field(55, ge=5, le=2000)
    gap: int = Field(0, ge=0, le=100)
    tolerance: float = Field(2.5, ge=0.5, le=20)
    color: str | None = Field(None, pattern="^#[0-9a-fA-F]{6}$")
    color_range: int = Field(60, ge=1, le=255)
    roi: tuple[int, int, int, int] | None = None
    invert: bool = False
    denoise: bool = True
    pdf_styles: list[str] = Field(default_factory=list, max_length=150)


def vectors(page, bitmap, scale, s, styles):
    conv = bitmap.get_posconv(page)
    mask = np.zeros((bitmap.height, bitmap.width), np.uint8)
    found = 0
    count = 0
    for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH]):
        count += 1
        if count > 120000:
            raise ValueError("PDF の線要素が多すぎます")
        fill = c_int()
        stroke = c_int()
        w = c_float()
        if not raw.FPDFPath_GetDrawMode(obj, byref(fill), byref(stroke)) or not stroke.value:
            continue
        raw.FPDFPageObj_GetStrokeWidth(obj, byref(w))
        m = obj.get_matrix()
        parent = obj.container
        while parent:
            m = m.multiply(parent.get_matrix())
            parent = parent.container
        pt = w.value * sqrt(abs(m.a * m.d - m.b * m.c))
        width = pt * scale
        rgba = [c_uint() for _ in range(4)]
        r, g, b, a = 0, 0, 0, 255
        if raw.FPDFPageObj_GetStrokeColor(obj, *(byref(v) for v in rgba)):
            r, g, b, a = [k.value for k in rgba]
        if not a:
            continue
        dashed = raw.FPDFPageObj_GetDashCount(obj) > 0
        key = f"#{r:02x}{g:02x}{b:02x} {pt:.3f} pt " + ("破線" if dashed else "実線")
        styles[key] = styles.get(key, 0) + 1
        if s.pdf_styles:
            if key not in s.pdf_styles:
                continue
        else:
            if width + 0.03 < s.width and not (s.width == 1 and width < 1):
                continue
            if s.color:
                if dist((r, g, b), bytes.fromhex(s.color[1:])) > s.color_range:
                    continue
            elif (255 - max(r, g, b) if s.invert else min(r, g, b)) > s.threshold:
                continue
        pts = []
        controls = []
        for idx in range(raw.FPDFPath_CountSegments(obj)):
            count += 1
            if count > 400000:
                raise ValueError("PDF の線要素が多すぎます")
            seg = raw.FPDFPath_GetPathSegment(obj, idx)
            x, y = c_float(), c_float()
            raw.FPDFPathSegment_GetPoint(seg, byref(x), byref(y))
            pos = conv.to_bitmap(*m.on_point(x.value, y.value))
            kind = raw.FPDFPathSegment_GetType(seg)
            if kind == raw.FPDF_SEGMENT_MOVETO:
                if len(pts) > 1:
                    cv.polylines(mask, [np.int32(pts)], False, 255, 1)
                    found += 1
                pts = [pos]
                controls = []
            elif kind == raw.FPDF_SEGMENT_BEZIERTO and pts:
                controls.append(pos)
                if len(controls) == 3:
                    a, b, c, d = np.array([pts[-1], *controls])
                    for t in np.linspace(0, 1, 25)[1:]:
                        pts.append(
                            np.rint(
                                (1 - t) ** 3 * a
                                + 3 * (1 - t) ** 2 * t * b
                                + 3 * (1 - t) * t * t * c
                                + t**3 * d
                            )
                        )
                    controls = []
            else:
                pts.append(pos)
            if raw.FPDFPathSegment_GetClose(seg) and pts:
                pts.append(pts[0])
        if len(pts) > 1:
            cv.polylines(mask, [np.int32(pts)], False, 255, 1)
            found += 1
    return mask if found else None


def outlet_labels(page, bitmap, words=OUTLET_WORDS):
    """Only text with real coordinates, never infer discharge from colour."""
    text = page.get_textpage()
    conv = bitmap.get_posconv(page)
    labels = []
    indices = set()
    for word in words:
        search = text.search(word)
        while len(labels) < 80 and (match := search.get_next()):
            i, count = match
            if i in indices:
                continue
            indices.update(range(i, i + count))
            boxes = [text.get_charbox(i + k) for k in range(count)]
            x = (min(b[0] for b in boxes) + max(b[2] for b in boxes)) / 2
            y = (min(b[1] for b in boxes) + max(b[3] for b in boxes)) / 2
            px, py = conv.to_bitmap(x, y)
            labels.append({"x": px, "y": py, "label": word})
        search.close()
    return labels


def rectangle_candidates(base, s, *, include_border=False):
    """Walk horizontal and vertical scan lines separately.

    A drain running nearly parallel to a wall can fuse two runs into one
    connected component. Track runs with similar endpoints instead, then
    confirm the other two sides against the ink before removing anything.
    """

    def runs(mask):
        length = 2 * (s.minimum // 2) + 1
        strips = cv.morphologyEx(mask, cv.MORPH_OPEN, np.ones((1, length), np.uint8), borderValue=0)
        y, x = np.nonzero(np.diff(np.pad(strips, ((0, 0), (1, 1))), axis=1))
        if len(x) > 300000:
            raise ValueError("矩形候補が多いため範囲を指定してください")
        seen = {}
        lines = []
        for a, b, j in zip(x[::2].tolist(), x[1::2].tolist(), y[::2].tolist()):
            for dx in (0, 1, -1, 2, -2):
                prev = seen.get(a + dx)
                if prev and abs(prev[1] - b) <= 3 and prev[3] == j - 1:
                    prev[3] = j
                    seen[a] = prev
                    break
            else:
                seen[a] = [a, b, j, j]
                lines.append(seen[a])
        return sorted(
            [(a, b, (j + k) // 2, k - j + 1) for a, b, j, k in lines if k - j + 1 <= max(15, s.width * 3)]
        )

    rects = []
    tol = max(5, s.width * 2)
    checked = 0
    for transpose in (False, True):
        m = base.T if transpose else base
        r = runs(m)
        for idx, (x, u, y, w) in enumerate(r):
            for j in range(idx + 1, len(r)):
                a, b, v, h = r[j]
                if a - x > tol:
                    break
                checked += 1
                if checked > 1000000:
                    raise ValueError("矩形候補が多いため範囲を指定してください")
                if abs(b - u) > tol or not s.minimum < abs(y - v) < m.shape[0] * (
                    1 if include_border else 0.75
                ):
                    continue
                top, bottom = sorted((y, v))
                thickness = max(h, w)
                off = thickness // 2
                left = (a + x) // 2 + off
                right = (b + u) // 2 - 1 - off
                if right - left < s.minimum:
                    continue

                def supported(c, m=m, top=top, bottom=bottom):
                    run = m[top : bottom + 1, max(0, c - 2) : c + 3]
                    return np.any(run, axis=1).mean() >= 0.98

                if not supported(left) or not supported(right):
                    continue
                p = (top, left, bottom, right) if transpose else (left, top, right, bottom)
                if any(max(abs(j - k) for j, k in zip(p, q)) <= tol for q in rects):
                    continue
                rects.append((*p, thickness))
                if len(rects) > 1500:
                    raise ValueError("矩形候補が多いため範囲を指定してください")
    return rects


def directional(mask, reach, count, op):
    stable = np.zeros_like(mask)
    for angle in np.linspace(0, np.pi, count, endpoint=False):
        dx = round(reach * np.cos(angle))
        dy = round(reach * np.sin(angle))
        kernel = np.zeros((2 * abs(dy) + 1, 2 * abs(dx) + 1), np.uint8)
        cv.line(kernel, (abs(dx) - dx, abs(dy) - dy), (abs(dx) + dx, abs(dy) + dy), 1, 1)
        stable |= cv.morphologyEx(mask, op, kernel, borderValue=0)
    return stable


def suppress_repeats(mask, s):
    """Find repeated rectangular outlines from families of parallel runs.
    Kept separate from the default, as mesh cells can be genuine conduits.
    """
    base = mask
    if s.width > 1:
        r = s.width // 2
        base = cv.morphologyEx(
            mask, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        )
    strong = cv.morphologyEx(base, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_ELLIPSE, (5, 5)))
    if cv.countNonZero(strong) > 0.55 * cv.countNonZero(base):
        base = strong
    rects = rectangle_candidates(base, s)
    tol = max(5, 2 * s.width)
    discard = np.zeros_like(mask)
    repeated = []
    for x, y, r, b, t in rects:
        if (
            sum(
                (abs(u - a - r + x) <= tol and abs(v - c - b + y) <= tol)
                or abs(x - a) <= tol
                or abs(y - c) <= tol
                for a, c, u, v, _ in rects
            )
            >= 3
        ):
            repeated.append((x, y, r, b, t))
    # Many rooms may have different sizes. In this case also reject
    # tank outlines by requiring a longer straight stretch than a chord.
    equipment = len(rects) >= 4 and len(repeated) < 0.80 * len(rects)
    for x, y, r, b, t in rects if equipment else repeated:
        cv.rectangle(discard, (x, y), (r, b), 255, t + 2)
    if not cv.countNonZero(discard):
        return np.zeros_like(mask)
    clean = base & ~discard
    # A crossing needs aligned ink on both sides of a removed wall.
    bridge = directional(clean, max(7, min(2 * s.width, 30)), 32, cv.MORPH_CLOSE)
    clean |= bridge & base & discard
    if equipment:
        f = directional(clean, max(8, min(round(s.minimum * 0.54), 40)), 36, cv.MORPH_OPEN)
        return cv.dilate(f, None, iterations=2) & clean
    # Require a long run so adjoining glyphs don't survive with the pipes.
    filtered = directional(clean, max(4, min(s.minimum // 4, 18)), 24, cv.MORPH_OPEN)
    for _ in range(4):
        filtered = cv.dilate(filtered, None) & clean
    if s.denoise and cv.countNonZero(filtered):
        # Some widths are lost where two runs touch. Revisit only the
        # discarded ink with a long, directional support test.
        fringe = filtered.copy()
        for _ in range(3):
            fringe = cv.dilate(fringe, None) & base
        filtered |= directional(fringe, max(4, min(s.minimum // 4, 18)), 24, cv.MORPH_OPEN)
        partial = trace(filtered, s, denoise=True)
        for pair in gaps(partial, min(120, s.minimum * 2)):
            if "corner" in pair:
                continue
            a, b = [partial.nodes[pair[k]].xy for k in ("a", "b")]
            xx, yy = np.rint(np.linspace(a, b, max(2, round(pair["pixels"])))).astype(int).T
            if np.count_nonzero(mask[yy, xx]) >= 0.90 * len(xx):
                # Even on a strong match do not draw across unprinted space.
                margin = min(15, max(5, s.width + 2))
                x, y = max(0, min(xx) - margin), max(0, min(yy) - margin)
                roi = np.s_[y : max(yy) + margin + 1, x : max(xx) + margin + 1]
                ink = np.zeros_like(mask[roi])
                cv.line(
                    ink,
                    (int(xx[0] - x), int(yy[0] - y)),
                    (int(xx[-1] - x), int(yy[-1] - y)),
                    255,
                    2 * margin - 3,
                )
                filtered[roi] |= ink & mask[roi]
    return filtered


def hybrid(mask, minimum, width):
    """Find the dominant stroke radius among local distance maxima.
    Only retain support consistent with long strokes. No gap bridging here.
    """
    if not cv.countNonZero(mask) or cv.countNonZero(mask) > 0.55 * mask.size:
        return mask
    d = cv.distanceTransform(mask, cv.DIST_L2, 5)
    ridges = d[(d >= 1) & (d == cv.dilate(d, np.ones((3, 3), np.uint8)))]
    hist = np.bincount(np.minimum(40, np.rint(ridges)).astype(int), minlength=41)
    # A substantial mode is much less likely than a single peak to be a junction.
    candidates = [r for r in range(1, 31) if hist[r] >= max(minimum, 0.1 * hist.max())]
    radius = max(candidates, default=1)
    r = max(width // 2, round(radius * 0.79) - 1 if radius >= 5 else min(radius - 1, 2))
    if radius == 1 and width == 1:
        return mask
    raw_mask = mask
    if r:
        mask = cv.morphologyEx(
            mask, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        )
    # Multi-orientation opening, then recover a narrow margin at corners.
    reach = max(4, min(16, round(minimum * 0.22)))
    stable = directional(mask, reach, 18, cv.MORPH_OPEN)
    # Bounded reconstruction follows the original foreground through
    # stair-step bends, without joining distinct components.
    for _ in range(reach):
        stable = cv.dilate(stable, None) & mask
    # Recover short breaks created only by this filter. The original ink
    # must support the entire bridge. No dilation across blank space.
    for size in [(1, 2 * reach + 1), (2 * reach + 1, 1)] if hist[1] < hist.sum() * 0.4 else []:
        stable |= cv.morphologyEx(stable, cv.MORPH_CLOSE, np.ones(size, np.uint8), borderValue=0) & raw_mask
    return stable


def restore_dashes(mask, s, unfiltered=None):
    """Bridge aligned dash chains only if at least three separated runs support a line."""
    # A directional filter can erase the short strokes needed for
    # dashed lines. Preserve these when a drawing has many short marks.
    chain = False
    if unfiltered is not None and cv.countNonZero(unfiltered):
        stats = cv.connectedComponentsWithStats(unfiltered)[2][1:]
        span = stats[:, 2:4].max(axis=1)
        short = (span >= 5) & (span <= max(20, s.minimum))
        if short.sum() >= 6 and stats[short, 4].sum() > 0.45 * stats[:, 4].sum():
            mask = unfiltered
            chain = True
            if s.width >= 3:
                wide = cv.morphologyEx(
                    mask, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_ELLIPSE, (5, 5))
                )
                if cv.countNonZero(wide) > 0.62 * cv.countNonZero(mask):
                    mask = wide
    result = np.zeros_like(mask)
    skel = thin(mask)
    limit = max(6, min(52, s.minimum // 2))
    lines = cv.HoughLinesP(
        skel, 1, np.pi / 720, threshold=max(12, s.minimum // 2), minLineLength=s.minimum, maxLineGap=limit
    )
    if lines is None:
        return result
    support = cv.dilate(skel, np.ones((3, 3), np.uint8))
    spacings = []
    for x, y, u, v in lines[:6000, 0]:
        n = max(abs(u - x), abs(v - y)) + 1
        xx = np.rint(np.linspace(x, u, n)).astype(int)
        yy = np.rint(np.linspace(y, v, n)).astype(int)
        ink = support[yy, xx] > 0
        changes = np.diff(np.r_[False, ink, False].astype(int))
        start = np.flatnonzero(changes == 1)
        stop = np.flatnonzero(changes == -1)
        long = (stop - start) >= max(3, s.width)
        if long.sum() >= 3 and ink.mean() > 0.37 and max(start[1:] - stop[:-1]) <= limit:
            cv.line(result, (x, y), (u, v), 255, 2)
            if chain:
                changes = np.diff(np.r_[False, mask[yy, xx] > 0, False].astype(int))
                periods = np.flatnonzero(changes == 1)[1:] - np.flatnonzero(changes == -1)[:-1]
                spacings.extend(periods[(periods >= 2) & (periods <= limit)].tolist())
    if chain and len(spacings) >= 2:
        reach = max(4, min(22, round((float(np.median(spacings)) + 3) / 2)))
        return mask | directional(mask, reach, 18, cv.MORPH_CLOSE)
    if not cv.countNonZero(result):
        return result
    # Recover short runs and missing endpoints only in this opt-in result.
    result |= mask
    space = 2 * max(2, min(15, s.minimum // 5)) + 1
    for dims in [(space, 1), (1, space)]:
        result |= cv.morphologyEx(
            result, cv.MORPH_CLOSE, np.ones(dims, np.uint8), borderType=cv.BORDER_CONSTANT, borderValue=0
        )
    return result


def grating_mask(mask, s):
    """Find repeated cells inside a narrow channel outlined by two rails.

    A true mesh of separate pipes can look the same. Keep the pixel graph
    available separately and return an alternative only when cells repeat.
    """
    if not cv.countNonZero(mask) or cv.countNonZero(mask) > min(2_400_000, mask.size * 0.48):
        return None
    _, labels, stats, _ = cv.connectedComponentsWithStats(~mask, connectivity=4)
    x, y, w, h, area = stats.T
    max_cell = max(8, min(55, round(s.minimum * max(1.0, max(mask.shape) / 1800) / 2)))
    eligible = (
        (x > 0)
        & (y > 0)
        & (x + w < mask.shape[1])
        & (y + h < mask.shape[0])
        & (w >= 3)
        & (h >= 3)
        & (w <= max_cell)
        & (h <= max_cell)
        & (area >= 18)
        & (area > 0.36 * w * h)
        & (area < max_cell**2)
    )
    eligible[0] = False
    if eligible.sum() < 8:
        return None
    # Robust mode in log area; a row of small letters rarely matches the
    # count and density of similarly sized closed holes in one connected band.
    sizes = area[eligible]
    bins = np.rint(np.log2(sizes) * 2).astype(int)
    peak = np.bincount(bins).argmax()
    mode = 2 ** (peak / 2)
    typical = eligible & (area >= mode * 0.53) & (area <= mode * 1.90)
    if typical.sum() < 8:
        return None
    # Partial cells at corners can be much smaller than regular cells.
    # Fill them too, but only typical ones count as detection evidence.
    tiny = (
        (w <= max_cell)
        & (h <= max_cell)
        & (x > 0)
        & (y > 0)
        & (x + w < mask.shape[1])
        & (y + h < mask.shape[0])
    )
    tiny[0] = False
    raw = mask | (tiny.astype(np.uint8)[labels] * 255)
    seed = typical.astype(np.uint8)[labels]
    del labels
    # Erode out thin leaders or wall lines touching the grate.
    r = max(2, min(17, round(mode**0.5 * 0.35)))
    opened = cv.morphologyEx(
        raw, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    )
    _, connected, counts, _ = cv.connectedComponentsWithStats(opened)
    support = np.bincount(connected[seed > 0], minlength=len(counts))
    long = counts[:, 2:4].max(axis=1) >= max(s.minimum, 8 * r)
    dense = (support >= max(80, mode * 6)) & (support >= 0.16 * counts[:, 4])
    keep = long & dense
    keep[0] = False
    if not keep.any():
        return None
    strip = keep.astype(np.uint8)[connected] * 255
    if s.denoise:
        # Narrow the band using an observed radius to improve the position
        # of the skeleton at intersections. Do not split a thin branch.
        d = cv.distanceTransform(strip, cv.DIST_L2, 5)
        radius = min(32, max(1, round(float(np.percentile(d[strip > 0], 70))) - 1))
        eroded = cv.erode(strip, cv.getStructuringElement(cv.MORPH_ELLIPSE, (radius * 2 + 1, radius * 2 + 1)))
        if (
            cv.countNonZero(eroded) > 0.15 * cv.countNonZero(strip)
            and cv.connectedComponents(eroded)[0] == keep.sum() + 1
        ):
            strip = eroded
    return strip


def read_file(data, s, *, words=OUTLET_WORDS):
    warnings = []
    vec = None
    labels = []
    styles = {}
    if b"%PDF-" in data[:1024]:
        with pdf_lock, pdf.PdfDocument(data) as doc:
            pages = len(doc)
            if s.page > pages:
                raise ValueError(f"ページ番号は 1〜{pages} です")
            page = doc[s.page - 1]
            scale = s.resolution / max(page.get_size())
            bitmap = page.render(scale=scale)
            img = bitmap.to_numpy().copy()
            try:
                labels = outlet_labels(page, bitmap, words)
            except (pdf.PdfiumError, ValueError, TypeError, OverflowError, IndexError, cv.error):
                warnings.append("PDF の放流口ラベルを取得できませんでした")
            try:
                vec = vectors(page, bitmap, scale, s, styles)
            except (pdf.PdfiumError, ValueError, TypeError, OverflowError, IndexError, cv.error):
                warnings.append("PDF のパスを取得できないため、画像解析のみを実行しました")
    else:
        with Image.open(BytesIO(data), formats=["PNG", "JPEG", "TIFF", "WEBP", "BMP"]) as src:
            pages = getattr(src, "n_frames", 1)
            if s.page > pages:
                raise ValueError(f"ページ番号は 1〜{pages} です")
            src.seek(s.page - 1)
            if src.width * src.height > 60000000:
                raise ValueError("画像は 6000 万画素以下にしてください")
            src = ImageOps.exif_transpose(src)
            src.thumbnail((s.resolution, s.resolution), Image.Resampling.LANCZOS)
            rgba = src.convert("RGBA")
            rgb = Image.new("RGB", src.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            img = cv.cvtColor(np.asarray(rgb), cv.COLOR_RGB2BGR)
    if min(img.shape[:2]) < 12:
        raise ValueError("画像の短辺が小さすぎます")
    return img, vec, pages, warnings, labels, dict(sorted(styles.items(), key=lambda p: -p[1])[:150])


def detectors(img, vec, s):
    """Return lazy candidates. Most yield a mask, symbol inference yields a graph."""
    gray = cv.cvtColor(img, cv.COLOR_BGR2GRAY)
    if s.invert:
        gray = 255 - gray
    dark = cv.inRange(gray, 0, s.threshold)
    if s.color:
        delta = np.array(list(bytes.fromhex(s.color[1:]))[::-1], np.float32)
        dark = np.uint8(np.sum((img.astype(np.float32) - delta) ** 2, axis=2) <= s.color_range**2) * 255
    if s.roi:
        x, y, w, h = s.roi
        if min(x, y) < 0 or min(w, h) < 2 or x + w > gray.shape[1] or y + h > gray.shape[0]:
            raise ValueError("解析範囲が図面外です")
        region = np.zeros_like(gray)
        region[y : y + h, x : x + w] = 255
        dark &= region
        if vec is not None:
            vec &= region

    def clean(mask):
        if s.width <= 1:
            return mask
        # Odd symmetric footprint prevents a shift for even requested widths.
        r = s.width // 2
        k = cv.getStructuringElement(cv.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        return cv.morphologyEx(mask, cv.MORPH_OPEN, k)

    def hough():
        skel = thin(clean(dark))
        result = np.zeros_like(gray)
        lines = cv.HoughLinesP(
            skel,
            1,
            np.pi / 720,
            threshold=max(8, s.minimum // 3),
            minLineLength=max(6, s.minimum // 2),
            maxLineGap=max(2, s.gap),
        )
        if lines is not None:
            for x, y, u, v in lines[:, 0]:
                cv.line(result, (x, y), (u, v), 255, 2)
        return result

    def local():
        adapt = cv.adaptiveThreshold(gray, 255, cv.ADAPTIVE_THRESH_GAUSSIAN_C, cv.THRESH_BINARY_INV, 101, 18)
        if s.color:
            return clean(adapt & dark)
        roi_gray = gray[region > 0] if s.roi else gray
        cutoff, _ = cv.threshold(roi_gray, 0, 255, cv.THRESH_OTSU)
        ceiling = cv.inRange(gray, 0, min(245, round(cutoff)))
        if s.roi:
            ceiling &= region
        main = hybrid(adapt & ceiling, s.minimum, s.width)
        if s.denoise and s.width >= 3:
            core = cv.morphologyEx(main, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_ELLIPSE, (7, 7)))
            if cv.countNonZero(core) > 0.65 * cv.countNonZero(main):
                main &= cv.dilate(core, None, iterations=10)
        return main

    def strong():
        if s.color:
            return dark
        # Sample the dark tail and background mode, independently of the manual threshold.
        sample = gray[region > 0] if s.roi else gray
        lo, hi = np.percentile(sample, [0.2, 50])
        if hi - lo < 24:
            return np.zeros_like(gray)

        def contrast(fraction):
            a = cv.inRange(gray, 0, round(lo + fraction * (hi - lo)))
            if s.roi:
                a &= region
            return a

        a = contrast(0.18)
        if lo > 100:
            a = cv.morphologyEx(a, cv.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        inner = cv.erode(a, cv.getStructuringElement(cv.MORPH_CROSS, (3, 3)))
        # A largely one-pixel-wide drawing needs antialiasing fringes.
        if cv.countNonZero(inner) < 0.06 * cv.countNonZero(a):
            a = contrast(0.26)
            if s.denoise:
                # Include antialiased borders only near a concentration of
                # very dark pixels. Preserve faint lines when the seeds are sparse.
                size = 17
                freq = cv.boxFilter(contrast(0.11), cv.CV_32F, (size, size), normalize=False)
                active = cv.inRange(freq, 255 * size * 0.20, 1e9) & a
                for _ in range(2):
                    active = cv.dilate(active, None) & a
                before = cv.connectedComponentsWithStats(a)[2][1:, 2:4].max(initial=0)
                after = cv.connectedComponentsWithStats(active)[2][1:, 2:4].max(initial=0)
                if after > 0.80 * before:
                    a = active
        elif s.denoise and lo < 85:
            # Where the main line is thick enough, avoid lighter wall outlines.
            candidate = contrast(0.12)
            if cv.countNonZero(candidate) > 0.65 * cv.countNonZero(a):
                a = candidate
        _, lab, stats, _ = cv.connectedComponentsWithStats(a)
        span = stats[:, 2:4].max(axis=1)
        keep = span >= max(s.minimum, min(sample.shape) * 0.15 if not s.roi else s.minimum)
        keep[0] = False
        return keep.astype(np.uint8)[lab] * 255

    def chroma():
        color = cv.cvtColor(img, cv.COLOR_BGR2HSV)
        mask = cv.inRange(color, (0, 74, 38), (179, 255, 255))
        if s.roi:
            mask &= region
        return mask & dark if s.color else clean(mask)

    combined = None

    def multi():
        nonlocal combined
        if combined is None:
            combined = hybrid(dark, s.minimum, s.width)
        return combined

    methods = {
        "hybrid": multi,
        "contrast": strong,
        "repeats": lambda: suppress_repeats(dark, s),
        "dashes": lambda: restore_dashes(multi(), s, clean(dark)),
        "width": lambda: clean(dark),
        "pixel": lambda: dark,
        "hough": hough,
        "adaptive": local,
        "midtones": lambda: midtones(img, gray, s),
        "symbols": lambda: symbols(dark, s, gray),
        "color": chroma,
    }

    def grating():
        # At high resolution the bars of a grate are individually wide
        # enough to introduce spurious small forks at rail crossings.
        # Look for closed cells at the working scale first. Fall back to
        # native resolution for genuinely fine cells that vanished.
        scale = 1800 / max(dark.shape)
        if scale < 0.9 and min(dark.shape) * scale >= 12:
            sample = gray if not s.color and not s.roi else 255 - dark
            resized = cv.resize(sample, None, fx=scale, fy=scale, interpolation=cv.INTER_AREA)
            reduced = cv.inRange(resized, 0, s.threshold if sample is gray else 127)
            strip = grating_mask(reduced, s)
            if strip is not None:
                return strip
        return grating_mask(dark, s)

    methods["grating"] = grating
    if vec is not None:
        methods["vector"] = lambda: vec
    return methods


def thin(mask):
    if cv.countNonZero(mask) > min(2400000, mask.size * 0.55):
        raise ValueError("抽出面積が広すぎます。しきい値・色・解析範囲を調整してください")
    if cv.countNonZero(mask) and cv.distanceTransform(mask, cv.DIST_C, 3).max() > 100:
        raise ValueError("広い塗りつぶしがあります。対象を絞ってください")
    return cv.ximgproc.thinning(cv.copyMakeBorder(mask, 1, 1, 1, 1, cv.BORDER_CONSTANT))[1:-1, 1:-1]


def clean_ink(mask, s):
    """Suppress tiny enclosed specks and short protrusions in filtered masks."""
    if not cv.countNonZero(mask) or cv.countNonZero(mask) > mask.size * 0.55:
        return mask
    # Fill only enclosed holes. Never fill exterior gaps between distinct runs.
    _, labels, stats, _ = cv.connectedComponentsWithStats(~mask, connectivity=4)
    size = min(10, max(3, round(s.tolerance * 3)))
    x, y, w, h, area = stats.T
    holes = (
        (x > 0)
        & (y > 0)
        & (x + w < mask.shape[1])
        & (y + h < mask.shape[0])
        & (w <= size)
        & (h <= size)
        & (area <= size * size * 0.6)
    )
    holes[0] = False
    if holes.any():
        mask = mask | (holes.astype(np.uint8)[labels] * 255)
    if s.width >= 3:
        smooth = cv.morphologyEx(mask, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_ELLIPSE, (5, 5)))
        if cv.countNonZero(smooth) > 0.90 * cv.countNonZero(mask):
            # Only keep changes that preserve the foreground connectivity of
            # long lines. Thin lines may connect two large regions.
            def major(a):
                stats = cv.connectedComponentsWithStats(a)[2][1:, 2:4]
                return (stats.max(axis=1) >= s.minimum).sum()

            if major(smooth) <= major(mask):
                mask = smooth
    return mask


def trace(mask, s, *, denoise=False):
    """Collapse pixel junction clusters, walk every chain including pure rings."""
    if s.gap:
        for axis in [(s.gap + 1, 1), (1, s.gap + 1)]:
            size = tuple(v if v % 2 else v + 1 for v in axis)
            mask = (
                cv.morphologyEx(
                    mask,
                    cv.MORPH_CLOSE,
                    np.ones(size, np.uint8),
                    borderType=cv.BORDER_CONSTANT,
                    borderValue=0,
                )
                | mask
            )
    if denoise:
        mask = clean_ink(mask, s)
    if cv.countNonZero(mask) == 0:
        return make_graph([], [])
    if cv.countNonZero(mask) > mask.size * 0.55:
        raise ValueError("暗部が多すぎます。白黒反転または色指定を試してください")
    _num, labels, stats, _ = cv.connectedComponentsWithStats(mask)
    keep = stats[:, cv.CC_STAT_WIDTH : cv.CC_STAT_HEIGHT + 1].max(axis=1) >= s.minimum
    keep[0] = False
    skeleton = thin(keep.astype(np.uint8)[labels] * 255)
    yy, xx = np.nonzero(skeleton)
    if len(xx) > 220000:
        raise ValueError("線が密集しています。範囲を縮小するか最小線幅を上げてください")
    pixels = set(zip(xx.tolist(), yy.tolist()))
    adj = {}
    for x, y in pixels:
        neighbours = []
        for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            q = x + dx, y + dy
            if q in pixels and not (dx and dy and ((x + dx, y) in pixels or (x, y + dy) in pixels)):
                neighbours.append(q)
        adj[x, y] = neighbours
    anchors = {p for p in pixels if len(adj[p]) != 2}
    if len(anchors) > 30000:
        raise ValueError("交点が多すぎます。線色か範囲で絞り込んでください")
    center = {}
    for p in sorted(anchors):
        if p in center:
            continue
        cluster = {p}
        stack = [p]
        while stack:
            a = stack.pop()
            for q in adj[a]:
                if q in anchors and q not in cluster and len(adj[q]) >= 3 and len(adj[a]) >= 3:
                    cluster.add(q)
                    stack.append(q)
        c = tuple(round(sum(v) / len(cluster)) for v in zip(*cluster))
        for q in cluster:
            center[q] = c
    seen = set()
    segments = set()

    def walk(p):
        for q in adj[p]:
            if (p, q) in seen:
                continue
            path = [center.get(p, p)]
            a = p
            b = q
            while True:
                seen.add((a, b))
                seen.add((b, a))
                if b in anchors or b == p:
                    path.append(center.get(b, b))
                    break
                path.append(b)
                a, b = b, adj[b][0] if adj[b][1] == a else adj[b][1]
            if (
                denoise
                and (len(adj[p]) == 1 or len(adj[b]) == 1)
                and len(path) <= min(10, max(5, round(3 * s.tolerance)))
            ):
                continue
            if len(path) < max(s.width + 1, 5) and (len(adj[p]) == 1 or len(adj[b]) == 1):
                continue
            closed = path[0] == path[-1]
            simp = cv.approxPolyDP(np.int32(path), s.tolerance, closed).reshape(-1, 2).tolist()
            if closed and len(simp) >= 3:
                # OpenCV omits the closing sample and can rotate a ring's origin.
                if p in anchors:
                    nearest = min(range(len(simp)), key=lambda i: dist(simp[i], path[0]))
                    simp[nearest] = list(path[0])
                simp.append(simp[0])
            for a, b in itertools.pairwise(simp):
                if a != b:
                    segments.add(tuple(sorted([tuple(a), tuple(b)])))

    for a in sorted(anchors):
        walk(a)
    for p in sorted(pixels):
        if adj[p] and (p, adj[p][0]) not in seen:
            walk(p)
    points = sorted({p for seg in segments for p in seg})
    if len(points) > 10000:
        raise ValueError("点数が多すぎます。範囲・線幅・最小長を調整してください")
    ids = {p: i for i, p in enumerate(points)}
    return make_graph(points, [(ids[a], ids[b]) for a, b in sorted(segments)])


def encode(img):
    return "data:image/png;base64," + base64.b64encode(cv.imencode(".png", img)[1]).decode()


def recommend(results, settings):
    """Explainable initial view, independent of filenames, sample locations and truth."""

    def size(key):
        return len(results.get(key, {}).get("graph", {}).get("edges", []))

    @lru_cache(None)
    def span(key):
        g = results[key]["graph"]
        points = {n["id"]: (n["x"], n["y"]) for n in g["nodes"]}
        return sum(dist(points[e["a"]], points[e["b"]]) for e in g["edges"])

    if (
        size("grating")
        and not settings.pdf_styles
        and size("pixel") > 8 * size("grating")
        and (
            not size("hybrid")
            or span("grating") > 0.35 * span("hybrid")
            or span("grating") > 0.12 * span("pixel")
        )
    ):
        return "grating", "細かい網目が続く帯を見つけました。側溝の蓋か、独立した配管の網か確認してください。"
    if size("vector") and (settings.pdf_styles or size("vector") >= 0.05 * size("hybrid")):
        return "vector", "PDF の線データを利用できます。線種は解析設定から選べます。"
    if (
        size("symbols") >= 3
        and not settings.color
        and (not size("hybrid") or span("symbols") >= 0.18 * span("hybrid"))
        and (not size("color") or span("symbols") >= 0.7 * span("color"))
    ):
        return (
            "symbols",
            "節点記号の間で直線を検出しました。記号付近の空白を補います。記号のない交差は接続しません。",
        )
    if size("color") and (
        settings.color
        or size("color") > 2 * size("width")
        or (size("hybrid") and span("color") >= 0.7 * span("hybrid"))
    ):
        return "color", "彩色された線を検出しました。注記や凡例の混入を確認してください。"

    if size("midtones"):
        graph = results["midtones"]["graph"]
        degree = {n["id"]: 0 for n in graph["nodes"]}
        for edge in graph["edges"]:
            degree[edge["a"]] += 1
            degree[edge["b"]] += 1
        if sum(d >= 3 for d in degree.values()) >= 3 and sum(d == 1 for d in degree.values()) >= 3:
            return (
                "midtones",
                "黒い設備線より薄い濃度で広域の分岐を検出しました。壁や装置との取り違えを確認してください。",
            )

    @lru_cache(None)
    def network_extent(key):
        if not size(key):
            return 0, 0
        g = results[key]["graph"]
        nodes = {n["id"]: (n["x"], n["y"]) for n in g["nodes"]}
        links = {n: [] for n in nodes}
        for e in g["edges"]:
            links[e["a"]].append(e["b"])
            links[e["b"]].append(e["a"])
        best = 0
        components = 0
        done = set()
        for n in nodes:
            if n in done:
                continue
            components += 1
            todo = [n]
            points = []
            while todo:
                k = todo.pop()
                if k in done:
                    continue
                points.append(nodes[k])
                done.add(k)
                todo.extend(links[k])
            x, y = zip(*points)
            best = max(best, (max(x) - min(x)) * (max(y) - min(y)))
        return best, components

    def main_component(key):
        return network_extent(key)[0]

    if size("dashes") >= 3 and (
        size("dashes") >= 4 * max(size("width"), size("contrast"), size("hybrid"), size("adaptive"))
        or span("dashes")
        > 4 * max(span(k) if size(k) else 0 for k in ("hybrid", "contrast", "width", "adaptive"))
    ):
        return "dashes", "離れた短い線が続いています。破線と別系統の誤接続を確認してください。"
    # Thin ink can disappear when opened. Compare the spatial extent
    # of individual networks, so scattered labels do not outweigh a pipe.
    if size("contrast") and main_component("contrast") > 2.5 * max(
        main_component("hybrid"), main_component("adaptive"), 1
    ):
        return (
            "contrast",
            "細い連結線が広範囲に続いています。薄い線・短い独立線はほかの手法と比較してください。",
        )
    if (
        size("dashes") >= 3
        and (
            not size("adaptive")
            or span("adaptive") <= 1.4 * span("dashes")
            or main_component("dashes") > main_component("adaptive")
        )
        and (
            size("dashes") >= size("hybrid") * 4 or (size("hybrid") and span("dashes") >= 4 * span("hybrid"))
        )
    ):
        return (
            "dashes",
            "断続する線が多いため補完結果を表示します。隣接する別系統の誤接続を点検してください。",
        )
    # If global thresholding sees only scattered dark objects, look for
    # a spatially coherent network emerging under local thresholding.
    if (
        size("adaptive") >= 3
        and main_component("adaptive")
        > 3 * max(1, main_component("hybrid"), main_component("contrast"), main_component("width"))
        and span("adaptive") > 1.45 * max(span(k) if size(k) else 0 for k in ("hybrid", "contrast"))
    ):
        return "adaptive", "暗い線だけでは網が分断されます。周辺との濃度差から連続する線を検出しました。"

    # Reject destructive rectangle removal where it shatters the principal
    # network, while the high-contrast candidate already rejects the clutter.
    if (
        size("repeats")
        and size("contrast")
        and size("hybrid")
        and network_extent("repeats")[1] >= max(4, 3 * network_extent("contrast")[1])
        and main_component("contrast") >= 0.85 * main_component("repeats")
        and 0.5 * span("contrast") < span("repeats") < 0.85 * span("hybrid")
    ):
        return "contrast", "矩形を除くと網が大きく分断されるため、暗く連続する線を優先しました。"
    if (
        size("repeats")
        and size("hybrid")
        and span("repeats") < span("hybrid") * 0.85
        and not (
            size("contrast")
            and size("repeats") > 2 * size("contrast")
            and main_component("contrast") >= 0.80 * main_component("repeats")
        )
    ):
        return "repeats", "繰り返す矩形を除きました。網目状の配管が消えていないか原図と比較してください。"
    if (
        size("adaptive") >= 3
        and (not size("hybrid") or span("adaptive") > 3 * span("hybrid"))
        and (
            not size("contrast")
            or span("adaptive") > 1.25 * span("contrast")
            or (
                not size("hybrid")
                and size("adaptive") < size("contrast")
                and main_component("adaptive") >= 0.90 * main_component("contrast")
            )
            or (size("contrast") > 5 * size("adaptive") and span("adaptive") > 0.40 * span("contrast"))
        )
    ):
        return "adaptive", "周辺との濃度差から薄い線を検出しました。背景の混入を確認してください。"
    if (
        size("contrast")
        and size("hybrid")
        and size("width")
        and span("contrast") > 1.015 * span("hybrid")
        and (
            (size("contrast") <= 1.12 * size("hybrid") and span("contrast") < 1.15 * span("hybrid"))
            or (
                span("contrast") >= 0.87 * span("width")
                and size("contrast") < 0.80 * size("width")
                and span("contrast") > 1.15 * span("hybrid")
            )
        )
    ):
        return "contrast", "線幅が一定でない可能性があります。広い範囲で連続する濃い線を優先しました。"
    if size("contrast") and (
        not size("hybrid")
        or (size("hybrid") > 1.5 * size("contrast") and span("contrast") > 0.35 * span("hybrid"))
    ):
        return (
            "contrast",
            "濃い長い線を優先しました。薄い線・短い独立した線はほかの手法と比較してください。",
        )
    if size("hybrid"):
        if (
            size("width")
            and size("width") <= size("hybrid")
            and len(results["width"]["gaps"]) < len(results["hybrid"]["gaps"])
            and span("width") >= 0.98 * span("hybrid")
        ):
            return "width", "多方向フィルタより断線候補が少ない結果を表示します。"
        return "hybrid", "代表的な線幅と方向を推定しました。細い配管は連続ピクセルでも確認してください。"
    for key, note in [
        ("width", "一定以上の太さの線を検出しました。"),
        ("adaptive", "局所的な濃淡から細線を抽出しました。"),
        ("pixel", "細い線のつながりを優先しました。"),
        ("vector", "PDF の線データを検出しました。"),
        ("hough", "直線を検出しました。"),
        ("color", "色付きの線を検出しました。"),
        ("dashes", "断続する線を補いました。"),
    ]:
        if size(key):
            return key, note
    return next(iter(results)), "線を抽出できませんでした。最小線幅・しきい値を調整してください。"


def analyze(data, settings):
    img, vec, pages, warnings, labels, styles = read_file(data, settings)
    results = {}
    for key, fn in detectors(img, vec, settings).items():
        t = perf_counter()
        try:
            mask = fn()
            if mask is None:
                continue
            graph = (
                mask
                if isinstance(mask, Graph)
                else trace(
                    mask,
                    settings,
                    denoise=settings.denoise
                    and key
                    in {
                        "hybrid",
                        "repeats",
                        "color",
                        "contrast",
                        "adaptive",
                        "midtones",
                        "dashes",
                        "grating",
                    },
                )
            )
            if key == "grating" and mask.shape != img.shape[:2]:
                # Pixel-center mapping, including rounding of the shorter side.
                sx, sy = img.shape[1] / mask.shape[1], img.shape[0] / mask.shape[0]
                for n in graph.nodes:
                    n.x = round((n.x + 0.5) * sx - 0.5, 4)
                    n.y = round((n.y + 0.5) * sy - 0.5, 4)
            results[key] = {
                "graph": graph.model_dump(),
                "gaps": gaps(graph),
                "taps": taps(graph),
                "ms": round(1000 * (perf_counter() - t)),
            }
        except ValueError as exc:
            warnings.append(key + " · " + str(exc)[:150])
    if not results:
        raise ValueError("抽出に失敗しました。範囲や線幅を調整してください")
    h, w = img.shape[:2]
    selected, reason = recommend(results, settings)
    return {
        "recommended": selected,
        "reason": reason,
        "pdfStyles": styles,
        "outletLabels": labels,
        "width": w,
        "height": h,
        "image": encode(img),
        "pages": pages,
        "settings": settings.model_dump(),
        "results": results,
        "warnings": warnings,
    }
