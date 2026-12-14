"""Find long networks printed lighter than the rest of a monochrome plan."""

import cv2 as cv
import numpy as np


def histogram(gray):
    return cv.calcHist([gray], [0], None, [256], [0, 256]).ravel()


def paper(gray):
    """Approximate low-frequency lighting without amplifying deep fills."""
    smooth = cv.GaussianBlur(gray, (7, 7), 1.2)
    base = cv.blur(cv.dilate(smooth, np.ones((37, 37), np.uint8)), (31, 31))
    limits = np.searchsorted(histogram(base).cumsum(), np.array([0.05, 0.95]) * gray.size)
    if np.ptp(limits) > 15:
        return np.maximum(base, 150)
    return None


def midtones(image, gray, s):
    if s.color or s.pdf_styles:
        return None
    x, y, w, h = s.roi or (0, 0, gray.shape[1], gray.shape[0])
    if min(w, h) < 64:
        return None
    sample = image[y : y + h : 5, x : x + w : 5]
    # Distinct coloured inks can have the same luminance. Use the colour
    # methods in that case, not a luminance-only split.
    if np.mean(np.ptp(sample, axis=2) > 35) > 0.002:
        return None
    work = gray[y : y + h, x : x + w]
    hist = histogram(work)
    quantiles = np.array([0.01, 0.91]) * work.size
    lo, hi = np.searchsorted(hist.cumsum(), quantiles)
    if hi - lo < 84:
        return None
    base = paper(work)
    if base is not None:
        work = cv.divide(work, base, scale=248)
        hist = histogram(work)
        lo, hi = np.searchsorted(hist.cumsum(), quantiles)
    del base
    curve = cv.GaussianBlur(hist[:, None], (1, 23), 0, sigmaY=5).ravel()
    # Ignore the darkest ink and the paper itself. Test a few intermediate
    # histogram modes, requiring a connected stroke with real spatial extent.
    peaks = [
        k
        for k in range(max(int(lo) + 46, 60), min(210, int(hi) - 35))
        if curve[k] > 0.00055 * work.size and curve[k] == max(curve[k - 8 : k + 9])
    ]
    for k in sorted(peaks, key=lambda k: -curve[k])[:3]:
        raw = cv.inRange(work, k - 21, k + 21)
        raw[cv.subtract(work, cv.erode(work, None)) > 36] = 0
        r = max(1, s.width // 2)
        opened = cv.morphologyEx(
            raw, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_ELLIPSE, (r * 2 + 1,) * 2)
        )
        if cv.countNonZero(opened) < max(s.minimum * 10, work.size * 0.002):
            continue
        filled = raw & cv.dilate(opened, None, iterations=2)
        _, labs, stats, _ = cv.connectedComponentsWithStats(filled)
        spans = stats[:, 2] * stats[:, 3]
        plausible = (
            (spans > work.size * 0.18) & (stats[:, 4] > work.size * 0.002) & (stats[:, 4] < work.size * 0.18)
        )
        if plausible[1:].any():
            keep = stats[:, 2:4].max(axis=1) >= s.minimum
            keep[0] = False
            page = np.zeros_like(gray)
            page[y : y + h, x : x + w] = keep[labs].astype(np.uint8) * 255
            return page
    return None
