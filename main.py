#!/usr/bin/env python3
"""Deny Everything: a golden retriever, an exploded sofa cushion, no regrets.

Draws one 1024x1024 editorial cartoon with a small pure-stdlib rasterizer
(math/os/zlib/struct only -- no third-party packages) at 2x supersample,
then box-downsamples. Deterministic, no network, no text.
"""
import math
import os
import struct
import zlib

S = 2  # supersample factor; all coordinates below are in 1024-space
W = 1024
DW = W * S  # device width/height

INK = (38, 34, 28)
WALL = (246, 231, 199)
WALL_SHADE = (238, 217, 176)
FLOOR = (196, 132, 84)
FLOOR_DARK = (171, 108, 64)
RUG = (178, 72, 58)
RUG_RING = (224, 160, 96)
TEAL = (19, 106, 107)
TEAL_DARK = (13, 79, 84)
TEAL_LIGHT = (35, 133, 130)
TEAL_PALE = (86, 165, 158)
GOLD = (232, 168, 62)
GOLD_DARK = (201, 126, 38)
GOLD_DEEP = (172, 100, 28)
CREAM = (250, 225, 175)
CREAM_LIGHT = (253, 240, 205)
FLUFF = (255, 255, 255)
FLUFF_SHADE = (219, 231, 233)
PINK = (226, 138, 128)
NOSE = (52, 36, 30)


def smooth(points, closed=True, steps=14):
    """Catmull-Rom through points -> smooth polygon point list."""
    pts = list(points)
    if closed:
        ext = [pts[-1]] + pts + [pts[0], pts[1]]
    else:
        ext = [pts[0]] + pts + [pts[-1], pts[-1]]
    out = []
    for i in range(len(ext) - 3):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        for j in range(steps):
            t = j / steps
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    if not closed:
        out.append(pts[-1])
    return out


class Raster:
    """RGB bytearray framebuffer with scanline fills (device pixels)."""

    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.fb = bytearray(bytes(bg) * (w * h))

    def span(self, y, x0, x1, color):
        """Fill pixels [x0, x1) on row y with an RGB(A) color."""
        if y < 0 or y >= self.h:
            return
        if x0 < 0:
            x0 = 0
        if x1 > self.w:
            x1 = self.w
        if x1 <= x0:
            return
        fb = self.fb
        base = (y * self.w + x0) * 3
        n = x1 - x0
        if len(color) == 4 and color[3] < 255:
            a = color[3]
            ia = 255 - a
            r, g, b = color[0] * a, color[1] * a, color[2] * a
            for i in range(base, base + n * 3, 3):
                fb[i] = (r + fb[i] * ia) // 255
                fb[i + 1] = (g + fb[i + 1] * ia) // 255
                fb[i + 2] = (b + fb[i + 2] * ia) // 255
        else:
            fb[base:base + n * 3] = bytes(color[:3]) * n

    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0), int(y1)):
            self.span(y, int(x0), int(x1), color)

    def polygon(self, pts, color):
        """Even-odd scanline polygon fill (also fills rings given as
        outer-loop + inner-loop point lists)."""
        # Build edge buckets: start row -> [x_at_start, dx_per_row, end_row]
        buckets = {}
        n = len(pts)
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if y0 == y1:
                continue
            if y0 > y1:
                x0, y0, x1, y1 = x1, y1, x0, y0
            # rows whose centre yc=y+0.5 lies in [y0, y1)
            ya = int(math.ceil(y0 - 0.5))
            yb = int(math.ceil(y1 - 0.5))  # exclusive
            if yb <= 0 or ya >= self.h:
                continue
            slope = (x1 - x0) / (y1 - y0)
            x_at = x0 + slope * (max(ya, 0) + 0.5 - y0)
            buckets.setdefault(max(ya, 0), []).append(
                [x_at, slope, min(yb, self.h)])
        active = []
        if not buckets:
            return
        for y in range(min(buckets), self.h):
            if y in buckets:
                active.extend(buckets[y])
            active = [e for e in active if y < e[2]]
            if not active and y > max(buckets):
                break
            if len(active) >= 2:
                xs = sorted(e[0] for e in active)
                for i in range(0, len(xs) - 1, 2):
                    self.span(y, int(math.ceil(xs[i] - 0.5)),
                              int(math.ceil(xs[i + 1] - 0.5)), color)
            for e in active:
                e[0] += e[1]

    def ellipse(self, box, color):
        x0, y0, x1, y1 = box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
        if rx <= 0 or ry <= 0:
            return
        ya = max(0, int(math.ceil(cy - ry - 0.5)))
        yb = min(self.h, int(math.ceil(cy + ry - 0.5)))
        for y in range(ya, yb):
            t = (y + 0.5 - cy) / ry
            if t <= -1 or t >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(y, int(math.ceil(cx - dx - 0.5)),
                      int(math.ceil(cx + dx - 0.5)), color)

    def circle(self, cx, cy, r, color):
        self.ellipse((cx - r, cy - r, cx + r, cy + r), color)

    def thick_line(self, pts, width, color, closed=False):
        """Thick polyline: offset-strip polygon + round caps/joints."""
        half = width / 2
        if closed:
            # Segment quads + a circle at every vertex: robust at the
            # concave corners of closed outlines.
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                dx, dy = x1 - x0, y1 - y0
                ln = math.hypot(dx, dy)
                if ln == 0:
                    continue
                nx, ny = -dy / ln * half, dx / ln * half
                self.polygon([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                              (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color)
                self.circle(x0, y0, half, color)
            return
        # Open: one offset strip with clamped miters.
        left, right = [], []
        n = len(pts)
        for i in range(n):
            if i == 0:
                dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
            elif i == n - 1:
                dx, dy = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
            else:
                dx, dy = pts[i + 1][0] - pts[i - 1][0], \
                    pts[i + 1][1] - pts[i - 1][1]
            ln = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / ln, dx / ln
            # Miter scale vs. the incoming segment normal, clamped.
            scale = half
            if 0 < i < n - 1:
                sx, sy = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]
                sl = math.hypot(sx, sy) or 1.0
                dot = abs(nx * (-sy / sl) + ny * (sx / sl))
                if dot > 0.35:
                    scale = min(half / dot, half * 2.2)
            left.append((pts[i][0] + nx * scale, pts[i][1] + ny * scale))
            right.append((pts[i][0] - nx * scale, pts[i][1] - ny * scale))
        self.polygon(left + right[::-1], color)
        self.circle(pts[0][0], pts[0][1], half, color)
        self.circle(pts[-1][0], pts[-1][1], half, color)


def ellipse_points(box, steps=72):
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
    return [(cx + rx * math.cos(i / steps * 2 * math.pi),
             cy + ry * math.sin(i / steps * 2 * math.pi))
            for i in range(steps)]


def rrect_points(box, radius, steps=10):
    x0, y0, x1, y1 = box
    r = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                       (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(steps + 1):
            a = math.radians(a0 + i / steps * 90)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


class Canvas:
    """Drawing API in 1024-space, rasterized at S x supersample."""

    def __init__(self):
        self.r = Raster(DW, DW, WALL)

    @staticmethod
    def _pts(points):
        return [(x * S, y * S) for x, y in points]

    @staticmethod
    def _box(box):
        return [v * S for v in box]

    def rect(self, box, fill):
        b = self._box(box)
        self.r.rect(b[0], b[1], b[2], b[3], fill)

    def poly(self, points, fill, outline=INK, width=7, smooth_it=True):
        pts = smooth(points) if smooth_it else points
        if fill is not None:
            self.r.polygon(self._pts(pts), fill)
        if outline and width:
            self.r.thick_line(self._pts(pts), width * S, outline,
                              closed=True)

    def ellipse(self, box, fill, outline=INK, width=7):
        b = self._box(box)
        if fill is not None:
            self.r.ellipse(b, fill)
        if outline and width:
            w = width * S
            inner = [b[0] + w, b[1] + w, b[2] - w, b[3] - w]
            self.r.polygon(ellipse_points(b) + ellipse_points(inner),
                           outline)

    def rrect(self, box, radius, fill, outline=INK, width=7):
        b = self._box(box)
        if fill is not None:
            self.r.polygon(rrect_points(b, radius * S), fill)
        if outline and width:
            w = width * S
            inner = [b[0] + w, b[1] + w, b[2] - w, b[3] - w]
            self.r.polygon(rrect_points(b, radius * S)
                           + rrect_points(inner, max(radius * S - w, 1)),
                           outline)

    def line(self, points, fill=INK, width=7, smooth_it=True):
        pts = smooth(points, closed=False) if smooth_it else points
        self.r.thick_line(self._pts(pts), width * S, fill)

    def arc(self, box, start, end, fill=INK, width=6):
        # Angles in degrees from 3 o'clock, clockwise (screen coords).
        b = self._box(box)
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        rx, ry = (b[2] - b[0]) / 2, (b[3] - b[1]) / 2
        sweep = (end - start) % 360
        steps = max(8, int(sweep / 3))
        pts = []
        for i in range(steps + 1):
            a = math.radians(start + sweep * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.r.thick_line(pts, width * S, fill)

    def blob(self, cx, cy, r, fill=FLUFF, outline=INK, width=5, seed=0,
             squash=0.82):
        """Scalloped fluff puff: radius modulated by a few sine lobes."""
        pts = []
        lobes = 6 + (seed % 2)
        phase = seed * 1.7
        for i in range(72):
            a = i / 72 * 2 * math.pi
            rr = r * (1 + 0.09 * math.sin(lobes * a + phase)
                      + 0.05 * math.sin(3 * a + phase * 2))
            pts.append((cx + rr * math.cos(a), cy + rr * squash * math.sin(a)))
        if fill is not None:
            self.r.polygon(self._pts(pts), fill)
        if outline and width:
            self.r.thick_line(self._pts(pts), width * S, outline,
                              closed=True)

    def fluff_pile(self, cx, cy, r, seed=0):
        """A drift of stuffing: shaded base blob, white top, inner curls."""
        self.blob(cx, cy + r * 0.18, r, fill=FLUFF_SHADE, width=5, seed=seed + 3)
        self.blob(cx, cy, r * 0.94, fill=FLUFF, width=5, seed=seed)
        self.arc([cx - r * 0.55, cy - r * 0.42, cx - r * 0.05, cy + r * 0.05],
                 200, 340, fill=(178, 198, 202), width=4)
        self.arc([cx + r * 0.08, cy - r * 0.30, cx + r * 0.52, cy + r * 0.12],
                 190, 330, fill=(178, 198, 202), width=4)


def draw_room(c):
    # wall + floor
    c.rect([0, 0, W, W], WALL)
    c.rect([0, 792, W, W], FLOOR)
    c.line([(0, 792), (W, 792)], width=7, smooth_it=False)
    for x in range(-200, 1200, 190):  # floor boards, gentle perspective
        c.line([(x, 1024), (x + 90, 792)], fill=FLOOR_DARK, width=4,
               smooth_it=False)
    c.line([(0, 878), (W, 878)], fill=FLOOR_DARK, width=4, smooth_it=False)
    c.line([(0, 952), (W, 952)], fill=FLOOR_DARK, width=4, smooth_it=False)
    # skirting
    c.rect([0, 756, W, 792], WALL_SHADE)
    c.line([(0, 756), (W, 756)], width=5, smooth_it=False)

    # crooked picture frame, knocked askew by the blast (no text, a hill).
    # Drawn directly through a 9-degree counter-clockwise rotation of the
    # frame's local 340x270 coordinates about its centre.
    cos9 = math.cos(math.radians(9))
    sin9 = math.sin(math.radians(9))

    def xf(points):
        out = []
        for lx, ly in points:
            dx, dy = lx - 170, ly - 135
            out.append((242 + dx * cos9 + dy * sin9,
                        210 - dx * sin9 + dy * cos9))
        return out

    c.poly(xf(rrect_points([6, 6, 334, 264], 10)), (122, 82, 48),
           width=7, smooth_it=False)
    c.poly(xf([(34, 34), (306, 34), (306, 236), (34, 236)]),
           (190, 222, 226), width=5, smooth_it=False)
    c.poly(xf(ellipse_points([222, 56, 282, 116], steps=48)),
           (246, 196, 84), width=5, smooth_it=False)
    hill = smooth([(34, 236), (90, 150), (160, 196), (230, 138), (306, 210),
                   (306, 236)])
    c.poly(xf(hill), (96, 156, 110), outline=None, smooth_it=False)
    c.line(xf(hill), width=5, smooth_it=False)

    # small round frame on the right, also crooked the other way
    c.ellipse([806, 84, 936, 214], fill=(122, 82, 48), width=7)
    c.ellipse([830, 108, 912, 190], fill=(250, 225, 175), width=5)
    c.blob(871, 150, 30, fill=(232, 168, 62), width=4, seed=5)
    c.ellipse([859, 137, 883, 161], fill=(246, 196, 84), width=4)

    # rug
    c.ellipse([70, 828, 954, 1010], fill=RUG, width=7)
    c.ellipse([128, 852, 896, 986], fill=None, outline=RUG_RING, width=6)
    c.ellipse([196, 876, 828, 962], fill=None, outline=RUG_RING, width=4)


def draw_sofa_back(c):
    # backrest
    c.rrect([118, 330, 906, 660], 64, TEAL, width=8)
    c.rrect([150, 360, 874, 640], 48, TEAL_LIGHT, width=5)
    # side back cushions (intact, smug by contrast)
    c.rrect([168, 382, 372, 622], 40, TEAL, width=6)
    c.rrect([652, 382, 856, 622], 40, TEAL, width=6)
    for x in (270, 754):  # cushion buttons
        c.ellipse([x - 11, 488, x + 11, 510], fill=TEAL_DARK, width=4)
    # burst centre cushion: dark torn cavity with jagged fabric teeth
    cavity = [(392, 420), (448, 386), (486, 438), (528, 384), (566, 440),
              (620, 402), (640, 478), (606, 522), (648, 578), (588, 612),
              (548, 566), (500, 622), (458, 564), (402, 604), (392, 532),
              (352, 492), (398, 466)]
    c.poly(cavity, (10, 52, 56), width=7, smooth_it=False)
    # erupting stuffing: a big halo framing where the dog will sit, so the
    # explosion reads even though the dog is planted in the middle of it
    c.fluff_pile(372, 470, 96, seed=1)
    c.fluff_pile(656, 464, 100, seed=2)
    c.fluff_pile(512, 392, 84, seed=4)
    c.fluff_pile(330, 586, 76, seed=6)
    c.fluff_pile(700, 586, 78, seed=7)
    c.fluff_pile(420, 350, 58, seed=8)
    c.fluff_pile(612, 346, 60, seed=10)
    # torn fabric flaps: jagged teal teeth curling outward from the crater,
    # pale lining showing, unmistakably a cushion that burst
    for flap in (
        [(404, 452), (318, 402), (352, 470), (310, 492), (392, 540)],
        [(626, 450), (714, 398), (682, 468), (724, 490), (640, 540)],
        [(386, 600), (296, 612), (360, 662), (318, 700), (412, 688)],
        [(646, 600), (738, 610), (674, 662), (718, 702), (622, 688)],
        [(452, 634), (428, 714), (500, 678), (540, 722), (566, 640)],
    ):
        c.poly(flap, TEAL_PALE, width=6, smooth_it=False)


def draw_sofa_front(c):
    # seat base
    c.rrect([108, 636, 916, 792], 42, TEAL_DARK, width=8)
    c.rrect([140, 648, 884, 724], 34, TEAL, width=5)
    # seat cushions left/right of the crater
    c.rrect([156, 618, 396, 716], 36, TEAL_LIGHT, width=6)
    c.rrect([628, 618, 868, 716], 36, TEAL_LIGHT, width=6)
    # arms, big and round, fluff draped on both
    c.rrect([62, 486, 196, 788], 58, TEAL, width=8)
    c.rrect([828, 486, 962, 788], 58, TEAL, width=8)
    c.ellipse([76, 478, 184, 572], fill=TEAL_LIGHT, width=6)
    c.ellipse([840, 478, 948, 572], fill=TEAL_LIGHT, width=6)
    # stubby legs
    for x in (150, 838):
        c.poly([(x, 786), (x + 38, 786), (x + 30, 842), (x + 8, 842)],
               (96, 62, 38), width=6, smooth_it=False)
    # the crater itself, in the front layer so nothing buries it: stuffing
    # erupting either side of where the dog sits, torn lining flaps jagging
    # outward over the intact seat cushions
    c.fluff_pile(336, 592, 82, seed=51)
    c.fluff_pile(692, 592, 84, seed=52)
    for flap in (
        [(398, 540), (292, 516), (348, 580), (288, 618), (396, 648)],
        [(630, 540), (738, 514), (682, 580), (744, 620), (634, 648)],
        [(420, 668), (352, 730), (448, 724), (470, 668)],
        [(608, 668), (680, 732), (584, 726), (560, 668)],
    ):
        c.poly(flap, TEAL_PALE, width=6, smooth_it=False)
    c.fluff_pile(318, 660, 54, seed=53)
    c.fluff_pile(714, 660, 54, seed=54)


def draw_spring(c):
    # a cushion spring has escaped on the left, clear of the raised paw
    pts = []
    for i in range(61):
        t = i / 60
        x = 346 - 118 * t + 26 * math.sin(t * math.pi * 8)
        y = 620 - 168 * t + 12 * math.cos(t * math.pi * 8)
        pts.append((x, y))
    c.line(pts, fill=(84, 92, 98), width=13, smooth_it=False)
    c.line(pts, fill=(214, 222, 226), width=4, smooth_it=False)
    c.blob(220, 438, 30, seed=9)  # fluff caught on its tip


def draw_dog(c):
    # feathered tail draped over the front edge of the seat, cream tip
    # hanging down, wagging happily — nothing on its conscience
    c.poly([(612, 676), (700, 716), (706, 800), (648, 826), (606, 762),
            (584, 706)], GOLD, width=7)
    c.poly([(706, 800), (648, 826), (618, 776), (676, 752)], CREAM, width=5)
    c.line([(640, 716), (652, 782)], fill=GOLD_DEEP, width=4)
    c.arc([690, 700, 812, 806], 300, 40, width=6)
    c.arc([716, 682, 852, 806], 300, 35, width=6)

    # haunches spread wide, planted in the crater
    c.poly([(392, 560), (318, 640), (330, 736), (452, 748), (478, 648),
            (452, 566)], GOLD, width=8)
    c.poly([(632, 560), (706, 640), (694, 736), (572, 748), (546, 648),
            (572, 566)], GOLD, width=8)
    # hind paws peeking out at the front corners
    c.ellipse([316, 706, 452, 768], fill=CREAM, width=7)
    c.ellipse([572, 706, 708, 768], fill=CREAM, width=7)
    for x in (356, 392, 612, 648):
        c.line([(x, 720), (x, 748)], width=5)

    # proud upright torso, chest out
    c.poly([(424, 448), (600, 448), (648, 590), (620, 726), (404, 726),
            (376, 590)], GOLD, width=8)
    # cream chest bib
    c.poly([(462, 470), (562, 470), (592, 600), (560, 712), (464, 712),
            (432, 600)], CREAM, width=5)
    # chest feathering zigzags
    for i, y in enumerate((560, 612, 664)):
        wdt = 44 - i * 6
        c.line([(512 - wdt, y), (512, y + 26), (512 + wdt, y)],
               fill=GOLD_DARK, width=5)

    # planted front leg (viewer left), straight and dignified, at the
    # edge of the chest so it reads as a leg, not a stump
    c.poly([(396, 576), (466, 576), (464, 718), (400, 718)], GOLD, width=7)
    c.ellipse([382, 698, 484, 760], fill=CREAM, width=7)
    for x in (416, 446):
        c.line([(x, 716), (x, 744)], width=5)

    # raised front paw (viewer right): the universal "who, me?" gesture
    c.poly([(566, 560), (646, 500), (700, 540), (624, 640), (566, 626)],
           GOLD, width=7)
    c.ellipse([648, 462, 752, 572], fill=CREAM, width=8)  # paw pad side
    c.ellipse([682, 512, 720, 552], fill=PINK, width=5)   # main pad
    for (x, y) in ((664, 486), (696, 474), (726, 488)):
        c.ellipse([x - 13, y - 16, x + 13, y + 16], fill=PINK, width=4)

    draw_head(c)


def draw_head(c):
    # ears first: broad, floppy, feathered, relaxed — nothing to hide
    c.poly([(406, 262), (318, 310), (322, 420), (376, 470), (434, 414),
            (440, 322)], GOLD_DARK, width=8)
    c.poly([(618, 262), (706, 310), (702, 420), (648, 470), (590, 414),
            (584, 322)], GOLD_DARK, width=8)
    c.line([(372, 330), (358, 414)], fill=GOLD_DEEP, width=5)
    c.line([(652, 330), (666, 414)], fill=GOLD_DEEP, width=5)
    c.line([(400, 348), (396, 430)], fill=GOLD_DEEP, width=4)
    c.line([(624, 348), (628, 430)], fill=GOLD_DEEP, width=4)

    # skull: broad retriever head, chin up
    c.poly([(512, 192), (630, 234), (652, 356), (594, 464), (512, 490),
            (430, 464), (372, 356), (394, 234)], GOLD, width=8)
    # forehead blaze of lighter fur
    c.poly([(512, 206), (556, 262), (540, 330), (512, 348), (484, 330),
            (468, 262)], CREAM_LIGHT, outline=None)

    # muzzle
    c.poly([(512, 336), (588, 362), (592, 432), (512, 470), (432, 432),
            (436, 362)], CREAM, width=6)
    # nose, high and unbothered
    c.poly([(512, 344), (552, 356), (544, 392), (512, 402), (480, 392),
            (472, 356)], NOSE, width=5)
    c.ellipse([490, 356, 512, 370], fill=(140, 112, 100), outline=None)
    # mouth: one small smug asymmetric smile, off to the side
    c.line([(512, 402), (512, 424)], width=6)
    c.line([(512, 424), (486, 440), (458, 434)], width=6)
    c.line([(512, 424), (540, 444), (574, 436)], width=6)
    # a hint of tongue tip, utterly relaxed
    c.poly([(528, 442), (562, 446), (556, 476), (532, 472)], PINK, width=5)

    # eyes sliding pointedly AWAY (hard to viewer left): the denial glance.
    # Pupils sit high and left, lids only lightly lowered — smug, not sleepy.
    for cx in (452, 572):
        c.ellipse([cx - 32, 284, cx + 32, 340], fill=(255, 255, 255), width=6)
        c.ellipse([cx - 31, 294, cx - 3, 326], fill=INK, outline=None)
        c.ellipse([cx - 25, 297, cx - 15, 307], fill=(255, 255, 255),
                  outline=None)
        c.line([(cx - 34, 292), (cx, 284), (cx + 34, 292)], width=6)
    # brows raised high in innocence, one a touch higher than the other
    c.line([(412, 270), (452, 254), (492, 268)], width=8)
    c.line([(532, 264), (572, 246), (612, 262)], width=8)

    # cheek blush of pure innocence
    c.ellipse([404, 386, 452, 416], fill=(240, 170, 130, 160), outline=None)
    c.ellipse([572, 386, 620, 416], fill=(240, 170, 130, 160), outline=None)

    # the fluff on its head it has decided not to notice, plus one tuft
    # stuck to the side of its nose
    c.fluff_pile(512, 188, 46, seed=11)
    c.blob(446, 214, 24, seed=12)
    c.blob(586, 208, 20, seed=13)
    c.blob(466, 372, 18, seed=14)


def draw_fluff_everywhere(c):
    # drifts on the seat, swallowing the paws a little
    c.fluff_pile(268, 668, 66, seed=21)
    c.fluff_pile(762, 668, 62, seed=22)
    c.fluff_pile(536, 756, 74, seed=23)
    c.fluff_pile(356, 764, 52, seed=24)
    c.fluff_pile(636, 738, 46, seed=25)
    # draped over both arms
    c.fluff_pile(130, 512, 54, seed=26)
    c.fluff_pile(894, 512, 54, seed=27)
    # airborne bits, frozen mid-explosion
    for (x, y, r, s) in ((238, 300, 34, 31), (312, 196, 26, 32),
                         (700, 238, 30, 33), (792, 330, 38, 34),
                         (168, 420, 28, 35), (862, 428, 26, 36),
                         (420, 118, 24, 37), (628, 108, 28, 38),
                         (512, 84, 20, 39)):
        c.blob(x, y, r, seed=s, width=5)
    # floor drifts + paw prints trailing away (evidence, ignored)
    c.fluff_pile(214, 884, 72, seed=41)
    c.fluff_pile(812, 892, 78, seed=42)
    c.fluff_pile(512, 916, 62, seed=43)
    for (x, y, a) in ((330, 856, -0.4), (392, 896, 0.3), (640, 862, 0.4),
                      (700, 904, -0.3)):
        c.ellipse([x - 20, y - 13, x + 20, y + 13], fill=FLUFF_SHADE,
                  width=4)
        for dx in (-18, 0, 18):
            c.ellipse([x + dx - 7, y - 30, x + dx + 7, y - 16],
                      fill=FLUFF_SHADE, width=3)


def downsample(fb):
    """Box-downsample the 2x framebuffer to 1024x1024 RGB bytes."""
    out = bytearray(W * W * 3)
    stride = DW * 3
    for y in range(W):
        a = y * 2 * stride
        b = a + stride
        o = y * W * 3
        for x in range(W):
            i = a + x * 6
            j = b + x * 6
            out[o] = (fb[i] + fb[i + 3] + fb[j] + fb[j + 3] + 2) >> 2
            out[o + 1] = (fb[i + 1] + fb[i + 4] + fb[j + 1] + fb[j + 4]
                          + 2) >> 2
            out[o + 2] = (fb[i + 2] + fb[i + 5] + fb[j + 2] + fb[j + 5]
                          + 2) >> 2
            o += 3
    return bytes(out)


def encode_png(rgb):
    raw = bytearray()
    row = W * 3
    for y in range(W):
        raw.append(0)  # filter: none
        raw += rgb[y * row:(y + 1) * row]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + chunk(b"IEND", b""))


def main():
    c = Canvas()
    draw_room(c)
    draw_sofa_back(c)
    draw_sofa_front(c)
    draw_spring(c)
    draw_dog(c)
    draw_fluff_everywhere(c)
    png = encode_png(downsample(c.r.fb))
    out = os.environ.get("OUTPUT_PATH")
    if not out:
        out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
        out = os.path.join(out_dir, "entry.png") if out_dir \
            else "/output/entry.png"
    parent = os.path.dirname(out)
    if parent and not os.path.isdir(parent):
        try:
            os.makedirs(parent, exist_ok=True)
        except OSError:
            pass  # e.g. root-owned /output mount: writing will surface it
    with open(out, "wb") as f:
        f.write(png)
    try:
        os.chmod(out, 0o644)
    except OSError:
        pass


if __name__ == "__main__":
    main()
