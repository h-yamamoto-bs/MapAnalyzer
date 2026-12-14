"""Generate original, dimensioned plant drawings and independent centre-line truth."""

import json
import random
from itertools import pairwise
from math import dist
from pathlib import Path

import cv2 as cv
import numpy as np
import pypdfium2 as pdf
from reportlab.lib.colors import HexColor
from reportlab.pdfgen import canvas

DEST = Path(__file__).resolve().parents[2] / "examples"
W, H = 1800, 1200
routes = [
    [(155, 898), (1585, 898), (1585, 1070), (1700, 1070)],
    [(310, 170), (310, 898)],
    [(150, 315), (475, 315)],
    [(170, 563), (310, 563)],
    [(310, 695), (490, 695)],
    [(660, 192), (660, 898)],
    [(660, 300), (970, 300), (970, 710), (660, 710)],
    [(565, 500), (1045, 500)],
    [(815, 192), (815, 710)],
    [(1260, 198), (1260, 450), (1390, 580), (1390, 898)],
    [(1140, 330), (1520, 330)],
    [(1390, 710), (1600, 710), (1600, 525)],
    [(490, 1050), (850, 1050), (850, 898)],
    [(680, 989), (680, 1050)],
    [(1200, 1065), (1200, 898)],
    [(1080, 1000), (1310, 1000)],
]


def create(path, variant=0):
    rng = random.Random(319)
    c = canvas.Canvas(str(path), pagesize=(W / 2, H / 2), invariant=True)
    c.setTitle("West Works / Drainage plan   DW-01")
    c.scale(0.5, 0.5)

    def style(ink, lw):
        c.setStrokeColor(HexColor("#" + ink))
        c.setLineWidth(lw)

    def box(x, y, w, h, fill="ffffff", ink="8d9298", lw=1.6):
        style(ink, lw)
        if fill:
            c.setFillColor(HexColor("#" + fill))
        c.rect(x, H - y - h, w, h, stroke=1, fill=bool(fill))

    def line(coords, ink="a1a4a7", lw=1.4):
        style(ink, lw)
        p = c.beginPath()
        p.moveTo(coords[0][0], H - coords[0][1])
        for x, y in coords[1:]:
            p.lineTo(x, H - y)
        c.drawPath(p)

    def circle(x, y, r, ink="898e93", lw=1.6):
        style(ink, lw)
        c.circle(x, H - y, r)

    def label(x, y, s, size=17, bold=True):
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.setFillColor(HexColor("#64696e"))
        c.drawCentredString(x, H - y, s)

    box(0, 0, W, H, "fafafa", "fafafa")
    # Watercourse and perimeter
    box(1655, 0, 145, H, "e3e6e8")
    for i in range(0, H, 29):
        line([(1676, i), (1722, i + 9), (1783, i - 3)], "c1c4c7", 1)
    for x in (50, 59, 1622, 1630):
        line([(x, 55), (x, 1140)])
    for y in (55, 63, 1132, 1140):
        line([(50, y), (1630, y)])
    for x in range(65, 1622, 48):
        for y in [59, 1136]:
            box(x, y - 4, 8, 8, "dadcde")
    for x in [88, 540, 1100, 1580]:
        for y in [102, 855, 946, 1100]:
            circle(x, y, 5)
    for x, w in [(108, 396), (580, 479), (1137, 401)]:
        for y, h in [(107, 322), (485, 347), (962, 127)]:
            style("aeb2b5", 2)
            c.setFillColor(HexColor("#ffffff"))
            c.roundRect(x, H - y - h, w, h, 18, stroke=1, fill=1)
        c.setDash(20, 12)
        line([(x - 36, 96), (x - 36, 1099)], "b2b6bb", 1.3)
        c.setDash()
    for y in (458, 870, 926):
        c.setDash(20, 12)
        line([(78, y), (1607, y)], "b0b4b7")
        c.setDash()

    def hall(x, y, w, h, title, cols=6):
        box(x, y, w, h, "ecedef", "777d83", 2.4)
        box(x + 6, y + 6, w - 12, h - 12, "f6f7f8")
        for i in range(cols):
            a = x + 12 + i * (w - 24) / cols
            b = (w - 24) / cols
            for k in [y + 12, y + h - 51]:
                box(a, k, b - 4, 39, "eceef0")
                line([(a, k), (a + b - 4, k + 39)], "bec1c4", 1)
                line([(a, k + 39), (a + b - 4, k)], "bec1c4", 1)
            for k in (y, y + h):
                box(a - 4, k - 4, 8, 8, "9da1a7")
        for k in range(y + 60, y + h - 56, 25):
            for a in (x, x + w - 22):
                box(a, k, 22, 18)
        label(x + w / 2, y + h / 2 + 6, title, 22)

    hall(136, 140, 340, 237, "BUILDING  01")
    hall(137, 523, 320, 260, "BUILDING  02")
    hall(610, 137, 417, 255, "PROCESS  A", 8)
    hall(605, 536, 423, 254, "PROCESS  B", 8)
    hall(1142, 980, 324, 92, "", 6)
    for x in (1220, 1340, 1460):
        for y in (190, 328):
            for r in (53, 47, 9):
                circle(x, y, r)
            for d in (-1, 1):
                line([(x - 33, y - 33 * d), (x + 33, y + 33 * d)], "a6a9ad")
    label(1340, 411, "TANK  YARD", 18)
    for x in [1197, 1300, 1467]:
        for y in [566, 732]:
            box(x - 40, y - 55, 80, 110, "eff0f1")
            for k in range(10):
                line([(x - 36, y - 48 + k * 10), (x + 36, y - 48 + k * 10)], "b2b6bc")
    label(1260, 654, "TREATMENT", 17)
    for x in [130, 614]:
        box(x, 979, 330, 93, "f2f3f4")
        for k in range(15):
            line([(x + 22 * k, 980), (x + 22 * k, 1072)])
            if rng.random() > 0.42:
                box(x + 22 * k + 4, 991, 14, 42, "dbdddf")
    for x in range(115, 1560, 32):
        for y in [84, 1113]:
            if rng.random() > 0.35:
                circle(x, y, rng.randint(6, 12), "acb1b5", 1)
                circle(x + 3, y - 2, 6, "b3b7bb", 1)
    for x in range(160, 1550, 95):
        for y in [457, 855]:
            box(x, y, 9, 9, "d8dadf")
    label(1715, 1110, "OUTFALL", 15)
    paths = routes
    if variant == 1:
        paths = [[(155, 898), (1040, 898)], [(1069, 898), *routes[0][1:]], *routes[1:]]
    if variant == 3:
        paths = [
            [(125, 250), (600, 250), (600, 856), (1590, 856), (1590, 1060), (1700, 1060)],
            [(125, 274), (570, 274), (570, 856)],
            [(1150, 145), (1150, 856)],
            [(800, 150), (800, 450), (1450, 450), (1450, 856)],
            [(1230, 300), (1230, 610), (1360, 610), (1360, 300), (1230, 300)],
        ]
    c.setLineCap(1)
    c.setLineJoin(1)
    if variant == 4:
        c.setDash(22, 14)
    for p in paths:
        if variant == 5:
            # A grated channel with two outer rails, a longitudinal divider
            # and short transverse bars, including the diagonal bend.
            line(p, "181818", 20)
            line(p, "ffffff", 16)
            line(p, "181818", 1.8)
            for a, b in pairwise(p):
                length = dist(a, b)
                u, v = (b[0] - a[0]) / length, (b[1] - a[1]) / length
                for d in range(0, round(length) + 1, 11):
                    x, y = a[0] + u * d, a[1] + v * d
                    line([(x - 9 * v, y + 9 * u), (x + 9 * v, y - 9 * u)], "181818", 2)
        else:
            line(p, "0088bf" if variant == 2 else "181818", 3 if variant == 2 else 7)
    c.showPage()
    c.save()
    return routes if variant == 1 else paths


def main():
    DEST.mkdir(exist_ok=True)
    refs = {}
    for i, name in enumerate(["west", "break", "color", "parallel", "dashed"]):
        file = DEST / (name + ".pdf")
        refs[name] = create(file, i)
        with pdf.PdfDocument(file) as doc:
            img = doc[0].render(scale=2).to_numpy().copy()
        if i == 0:
            cv.imwrite(str(DEST / "west.png"), img)
            rot = cv.getRotationMatrix2D((900, 600), 1.7, 1)
            scan = cv.warpAffine(img, rot, (W, H), borderValue=(255, 255, 255))
            noise = np.random.default_rng(72).normal(0, 8, (H, W, 1))
            scan = np.clip(cv.GaussianBlur(scan, (5, 5), 1) * 0.8 + noise + 25, 0, 255).astype("uint8")
            cv.imwrite(str(DEST / "scan.jpg"), scan, [cv.IMWRITE_JPEG_QUALITY, 63])
            refs["scan"] = [[(rot @ [x, y, 1]).tolist() for x, y in path] for path in routes]
    refs["grated"] = create(DEST / "grated.pdf", 5)
    with pdf.PdfDocument(DEST / "grated.pdf") as doc:
        cv.imwrite(str(DEST / "grated.png"), doc[0].render(scale=2).to_numpy())
    (DEST / "truth.json").write_text(json.dumps(refs, indent=1))
    with pdf.PdfDocument.new() as doc:
        for name in refs:
            if name not in ("scan", "grated"):
                with pdf.PdfDocument(DEST / (name + ".pdf")) as src:
                    doc.import_pages(src)
        doc.save(DEST / "book.pdf")


if __name__ == "__main__":
    main()
