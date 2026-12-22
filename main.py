#!/usr/bin/env python3
"""innocent-cat-mug: a square picture, drawn procedurally.

A house cat sits bolt upright beside a freshly knocked-over coffee mug,
wearing its most convincing innocent face -- while one paw is still
frozen in the air, dripping coffee, halfway to the scene of the crime.

Pure standard library: the scene is rasterised by hand (ellipses,
scanline polygons, ribbons) at 2x supersampling, box-downsampled for
antialiasing, and written as a PNG with zlib + struct.  No PIL, no
embedded image data.
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
SW, SH = W * SS, H * SS


def C(hexstr):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.pix = bytearray(SW * SH * 3)

    # -- low level -----------------------------------------------------
    def _span(self, y, x0, x1, color, alpha):
        """Fill horizontal span [x0, x1) on supersampled row y."""
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW, x1)
        if x1 <= x0:
            return
        base = (y * SW + x0) * 3
        n = x1 - x0
        if alpha >= 255:
            self.pix[base:base + n * 3] = bytes(color) * n
        else:
            a = alpha / 255.0
            ia = 1.0 - a
            r, g, b = color
            pix = self.pix
            for i in range(base, base + n * 3, 3):
                pix[i] = int(r * a + pix[i] * ia)
                pix[i + 1] = int(g * a + pix[i + 1] * ia)
                pix[i + 2] = int(b * a + pix[i + 2] * ia)

    def _px(self, x, y, color, alpha):
        if 0 <= x < SW and 0 <= y < SH:
            i = (y * SW + x) * 3
            if alpha >= 255:
                self.pix[i:i + 3] = bytes(color)
            else:
                a = alpha / 255.0
                ia = 1.0 - a
                for k in range(3):
                    self.pix[i + k] = int(color[k] * a + self.pix[i + k] * ia)

    # -- shapes (logical 1024-space coordinates) -----------------------
    def vgradient(self, y0, y1, top, bottom):
        for ly in range(int(y0), int(y1)):
            t = (ly - y0) / max(1.0, (y1 - y0))
            col = mix(top, bottom, t)
            for sy in range(ly * SS, (ly + 1) * SS):
                self._span(sy, 0, SW, col, 255)

    def rect(self, x, y, w, h, color, alpha=255):
        for sy in range(int(y * SS), int((y + h) * SS)):
            self._span(sy, int(x * SS), int((x + w) * SS), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry) + 1
        for y in range(y0, y1):
            dy = (y + 0.5 - cy) / ry
            if abs(dy) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - dy * dy)
            self._span(y, int(cx - dx), int(cx + dx), color, alpha)

    def rellipse(self, cx, cy, rx, ry, deg, color, alpha=255):
        """Rotated ellipse (per-pixel, for modest shapes)."""
        th = math.radians(deg)
        ct, st = math.cos(th), math.sin(th)
        ext = math.hypot(rx, ry)
        x0, x1 = int((cx - ext) * SS), int((cx + ext) * SS)
        y0, y1 = int((cy - ext) * SS), int((cy + ext) * SS)
        for y in range(y0, y1):
            ly = (y + 0.5) / SS - cy
            for x in range(x0, x1):
                lx = (x + 0.5) / SS - cx
                u = lx * ct + ly * st
                v = -lx * st + ly * ct
                if (u / rx) ** 2 + (v / ry) ** 2 <= 1.0:
                    self._px(x, y, color, alpha)

    def rrect(self, cx, cy, w, h, rad, deg, color, alpha=255):
        """Rotated rounded rectangle via signed distance."""
        th = math.radians(deg)
        ct, st = math.cos(th), math.sin(th)
        ext = math.hypot(w, h) / 2
        x0, x1 = int((cx - ext) * SS), int((cx + ext) * SS)
        y0, y1 = int((cy - ext) * SS), int((cy + ext) * SS)
        hw, hh = w / 2 - rad, h / 2 - rad
        for y in range(y0, y1):
            ly = (y + 0.5) / SS - cy
            for x in range(x0, x1):
                lx = (x + 0.5) / SS - cx
                u = abs(lx * ct + ly * st) - hw
                v = abs(-lx * st + ly * ct) - hh
                d = math.hypot(max(u, 0.0), max(v, 0.0)) + min(max(u, v), 0.0)
                if d <= rad:
                    self._px(x, y, color, alpha)

    def polygon(self, pts, color, alpha=255):
        """Scanline polygon fill."""
        sp = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in sp]
        y0, y1 = int(min(ys)), int(max(ys)) + 1
        n = len(sp)
        for y in range(y0, y1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, yy1 = sp[i]
                x2, yy2 = sp[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    nodes.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, int(nodes[i]), int(nodes[i + 1]), color, alpha)

    def capsule(self, x1, y1, x2, y2, r, color, alpha=255):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / max(2.0, r * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                         r, r, color, alpha)

    def bezier_pts(self, p0, p1, p2, p3, steps=48):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            mt = 1 - t
            x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
                 + 3 * mt * t * t * p2[0] + t ** 3 * p3[0])
            y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
                 + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])
            pts.append((x, y))
        return pts

    def stroke(self, pts, r, color, alpha=255):
        for i in range(len(pts) - 1):
            self.capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                         r, color, alpha)

    def ribbon(self, pts, width, color, alpha=255):
        """A constant-width ribbon along pts, filled once (even alpha)."""
        left, right = [], []
        for i, (x, y) in enumerate(pts):
            if i == 0:
                dx, dy = pts[1][0] - x, pts[1][1] - y
            elif i == len(pts) - 1:
                dx, dy = x - pts[-2][0], y - pts[-2][1]
            else:
                dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
            ln = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / ln * width / 2, dx / ln * width / 2
            left.append((x + nx, y + ny))
            right.append((x - nx, y - ny))
        self.polygon(left + right[::-1], color, alpha)
        self.ellipse(pts[0][0], pts[0][1], width / 2, width / 2, color, alpha)
        self.ellipse(pts[-1][0], pts[-1][1], width / 2, width / 2, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, r, color, alpha=255):
        steps = max(8, int(abs(a1 - a0) / 4))
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.stroke(pts, r, color, alpha)

    # -- output ----------------------------------------------------------
    def downsample(self):
        out = bytearray(W * H * 3)
        pix = self.pix
        for y in range(H):
            r0 = (2 * y) * SW * 3
            r1 = (2 * y + 1) * SW * 3
            ob = y * W * 3
            for x in range(W):
                i0 = r0 + 6 * x
                i1 = r1 + 6 * x
                o = ob + 3 * x
                out[o] = (pix[i0] + pix[i0 + 3] + pix[i1] + pix[i1 + 3]) >> 2
                out[o + 1] = (pix[i0 + 1] + pix[i0 + 4] + pix[i1 + 1] + pix[i1 + 4]) >> 2
                out[o + 2] = (pix[i0 + 2] + pix[i0 + 5] + pix[i1 + 2] + pix[i1 + 5]) >> 2
        return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


# ----------------------------------------------------------------------
# Palette
WALL_TOP, WALL_BOT = C("#f8ecd4"), C("#eecfa9")
WOOD, WOOD_D, WOOD_L = C("#b07a4a"), C("#8a5a33"), C("#c8925e")
OUTLINE = C("#5b3a29")
FUR, FUR_D, FUR_L = C("#f0a24e"), C("#d97f2e"), C("#f7bd7d")
CREAM = C("#fff3df")
PINK, PINK_D = C("#f49bb4"), C("#e26d8f")
EYE_G, EYE_D = C("#5da65a"), C("#2c2118")
TEAL, TEAL_D, TEAL_L = C("#1f8a8c"), C("#14666b"), C("#4db8ba")
COFFEE, COFFEE_D, COFFEE_L = C("#6b3d20"), C("#472712"), C("#96683c")
WHITE = C("#ffffff")


def draw(cv):
    # ---- room ---------------------------------------------------------
    cv.vgradient(0, 640, WALL_TOP, WALL_BOT)

    # window, top-left, morning light
    cv.rect(58, 48, 316, 384, C("#8a5a33"))
    cv.rect(74, 64, 284, 352, C("#bfe3f2"))
    for ly in range(64, 416):
        t = (ly - 64) / 352
        cv.rect(74, ly, 284, 1, mix(C("#a8d8f0"), C("#e8f6fb"), t))
    cv.ellipse(150, 140, 58, 58, C("#ffe9a8"), 90)        # halo first
    cv.ellipse(150, 140, 42, 42, C("#ffd76e"))            # sun
    for cx, cy, rx in ((250, 130, 62), (300, 150, 48), (140, 250, 55), (290, 300, 66)):
        cv.ellipse(cx, cy, rx, rx * 0.34, WHITE, 200)     # clouds
    # hills, clipped to the pane by construction
    cv.polygon([(74, 416), (74, 372), (120, 348), (190, 362), (240, 392),
                (240, 416)], C("#9ccb8e"))
    cv.polygon([(180, 416), (230, 378), (300, 366), (358, 392), (358, 416)],
               C("#7fb874"))
    cv.rect(58, 48, 316, 384, C("#000000"), 0)             # (frame redrawn below)
    cv.rect(206, 64, 14, 352, C("#8a5a33"))                # muntins
    cv.rect(74, 232, 284, 14, C("#8a5a33"))
    cv.rect(58, 48, 316, 16, C("#9c6a3d"))
    cv.rect(58, 416, 316, 16, C("#9c6a3d"))
    cv.rect(58, 48, 16, 384, C("#9c6a3d"))
    cv.rect(358, 48, 16, 384, C("#9c6a3d"))
    cv.rect(44, 428, 344, 18, C("#a97647"))                # sill

    # shelf with books + plant, top-right
    cv.rect(672, 212, 308, 16, C("#9c6a3d"))
    cv.rect(672, 212, 308, 5, C("#bb8a58"))
    book_cols = ["#c8553d", "#2a7f9e", "#e0a458", "#5d8a5a", "#7d5ba6"]
    bx = 692
    for i, col in enumerate(book_cols):
        bh = 118 - (i % 3) * 14
        cv.rect(bx, 212 - bh, 34, bh, C(col))
        cv.rect(bx, 212 - bh, 34, 10, mix(C(col), WHITE, 0.35))
        cv.rect(bx + 5, 212 - bh + 26, 24, 4, WHITE, 160)
        bx += 40
    # plant
    for ang, ln in ((-55, 78), (-30, 96), (-8, 104), (16, 92), (40, 76), (62, 58)):
        a = math.radians(ang - 90)
        tip = (918 + ln * math.cos(a), 150 + ln * math.sin(a))
        cv.capsule(918, 152, tip[0], tip[1], 7, C("#4e7d46"))
        cv.rellipse(tip[0], tip[1], 26, 12, ang, C("#63955a"))
    cv.polygon([(886, 150), (950, 150), (938, 212), (898, 212)], C("#c96f4a"))
    cv.rect(882, 140, 72, 16, C("#b25a38"))

    # framed picture: a fish, for no reason the cat will admit to
    cv.rect(452, 84, 150, 118, C("#8a5a33"))
    cv.rect(464, 96, 126, 94, C("#fdf6e3"))
    cv.ellipse(520, 143, 34, 17, C("#5b9bd5"))
    cv.polygon([(548, 143), (574, 126), (574, 160)], C("#5b9bd5"))
    cv.ellipse(504, 138, 4, 4, EYE_D)

    # ---- table ----------------------------------------------------------
    cv.polygon([(0, 646), (1024, 606), (1024, 1024), (0, 1024)], WOOD)
    for i, yy in enumerate((700, 772, 852, 940)):
        cv.capsule(-10, yy + 26, 1034, yy - 14, 3, WOOD_D, 110)
    for gx, gy, gl in ((120, 760, 150), (700, 700, 180), (240, 880, 200),
                       (820, 900, 160), (90, 960, 220), (560, 980, 180)):
        cv.capsule(gx, gy, gx + gl, gy - 6, 4, WOOD_L, 90)
    # window light pooling on the table
    cv.polygon([(90, 646), (380, 630), (620, 1024), (180, 1024)],
               C("#ffe9b8"), 46)

    # ---- coffee spill (before mug and paws) -----------------------------
    # keep the cast shadow faint and tight so the puddle itself, not the
    # shadow, is the dark shape the eye reads
    cv.ellipse(724, 956, 238, 50, C("#5e3c20"), 52)
    # irregular lobes: a main pool, a tongue reaching toward the cat,
    # and a thinner run-off to the right edge
    for cx, cy, rx, ry in ((712, 934, 226, 56), (552, 952, 118, 36),
                           (862, 948, 142, 42), (700, 904, 142, 34),
                           (946, 916, 64, 22), (478, 934, 54, 20),
                           (624, 972, 168, 32), (812, 976, 120, 26)):
        cv.ellipse(cx, cy, rx, ry, COFFEE)
    # glossy sheen, offset up-left like the window light
    for cx, cy, rx, ry in ((648, 922, 138, 24), (824, 940, 82, 16),
                           (566, 946, 62, 13)):
        cv.ellipse(cx, cy, rx, ry, COFFEE_L, 165)
    cv.ellipse(618, 914, 52, 10, C("#c99a63"), 150)       # bright glint
    for cx, cy, r in ((438, 976, 14), (976, 970, 17), (1004, 908, 11),
                      (508, 900, 10), (912, 868, 9), (632, 1002, 12),
                      (452, 908, 8), (986, 1000, 10)):
        cv.ellipse(cx, cy, r, r * 0.6, COFFEE)            # splashes

    # paw-prints pressed INTO the puddle, shrinking toward the cat:
    # Exhibit A, B and C.  Cream on coffee, small enough to read as
    # prints rather than a detached paw.
    for px, py, s, ang in ((782, 960, 1.0, -16), (686, 980, 0.78, -24),
                           (590, 956, 0.6, -8)):
        # warm tan, not bright cream: coffee-stained, toes tucked
        # close to the pad so it reads as one pressed print
        cv.rellipse(px, py, 25 * s, 18 * s, ang, C("#e6cf9f"), 185)
        for dx, dy in ((-26, -14), (-9, -21), (9, -21), (25, -13)):
            cv.ellipse(px + dx * s, py + dy * s, 9.5 * s, 12 * s,
                       C("#e6cf9f"), 185)

    # ---- cat shadow + tail ----------------------------------------------
    cv.ellipse(420, 928, 268, 52, C("#5e3c20"), 110)
    tail = cv.bezier_pts((268, 812), (128, 820), (104, 946), (300, 952))
    cv.stroke(tail, 40, OUTLINE)
    cv.stroke(tail, 34, FUR)
    for t in (0.18, 0.42, 0.66):
        i = int(t * (len(tail) - 1))
        x, y = tail[i]
        cv.capsule(x - 6, y - 30, x + 10, y + 30, 11, FUR_D)
    cv.ellipse(222, 946, 44, 30, FUR_L)                   # tail tip, clear of the foot
    cv.capsule(204, 922, 214, 970, 9, FUR_D)

    # ---- body -------------------------------------------------------------
    cv.ellipse(418, 742, 238, 208, OUTLINE)
    cv.ellipse(418, 736, 230, 200, FUR)
    cv.ellipse(418, 700, 196, 222, FUR)
    cv.ellipse(418, 778, 128, 152, CREAM)                 # belly
    # haunch stripes
    for sx, sy in ((238, 720), (228, 786), (598, 720), (608, 786)):
        cv.capsule(sx, sy - 34, sx + (14 if sx < 418 else -14), sy + 34, 12, FUR_D)
    # neat front leg (the alibi leg); top runs up under the chest
    # fluff (drawn later) so no rounded cap floats on the belly
    cv.capsule(348, 612, 342, 896, 40, OUTLINE)
    cv.capsule(348, 612, 342, 896, 34, FUR)
    cv.capsule(322, 796, 348, 782, 9, FUR_D)              # leg stripe
    cv.ellipse(342, 908, 52, 30, OUTLINE)
    cv.ellipse(342, 904, 48, 27, CREAM)
    for dx in (-20, 0, 20):
        cv.capsule(342 + dx, 890, 342 + dx, 906, 3, C("#d8c3a5"))
    # hind feet, primly together
    for fx in (248, 530):
        cv.ellipse(fx, 922, 64, 31, OUTLINE)
        cv.ellipse(fx, 918, 59, 27, FUR_L)
        for dx in (-22, 0, 22):
            cv.capsule(fx + dx, 902, fx + dx, 920, 3, FUR_D)

    # chest fluff: shallow scallops, not crown spikes
    cv.polygon([(372, 634), (398, 662), (418, 636), (440, 662), (464, 634),
                (466, 696), (418, 720), (370, 696)], CREAM)

    # ---- the guilty paw, frozen mid-air -----------------------------------
    cv.capsule(532, 688, 648, 618, 40, OUTLINE)
    cv.capsule(532, 688, 648, 618, 34, FUR)
    cv.capsule(578, 660, 600, 632, 12, FUR_D)              # arm stripe
    cv.rellipse(676, 606, 62, 50, -24, OUTLINE)
    cv.rellipse(676, 602, 57, 45, -24, CREAM)
    # toe beans, facing the viewer
    cv.rellipse(668, 616, 21, 16, -24, PINK)
    for dx, dy in ((-38, -22), (-14, -34), (12, -34), (34, -20)):
        cv.ellipse(676 + dx, 602 + dy, 10, 13, PINK)
    # coffee on the paw: the smoking gun
    cv.ellipse(700, 632, 20, 13, COFFEE)
    cv.ellipse(716, 618, 11, 8, COFFEE)
    cv.polygon([(694, 644), (706, 644), (700, 676)], COFFEE)   # drip
    cv.ellipse(700, 682, 8, 11, COFFEE)
    cv.ellipse(700, 716, 15, 6, COFFEE, 200)               # splash below

    # ---- head ---------------------------------------------------------------
    # ears, flattened sideways in studied nonchalance
    cv.polygon([(252, 330), (196, 128), (398, 232)], OUTLINE)
    cv.polygon([(584, 330), (640, 128), (438, 232)], OUTLINE)
    cv.polygon([(258, 318), (212, 148), (386, 238)], FUR)
    cv.polygon([(578, 318), (624, 148), (450, 238)], FUR)
    cv.polygon([(262, 292), (238, 188), (344, 244)], PINK)
    cv.polygon([(574, 292), (598, 188), (492, 244)], PINK)
    cv.polygon([(262, 292), (248, 220), (316, 252)], PINK_D)

    cv.ellipse(418, 398, 240, 212, OUTLINE)
    cv.ellipse(418, 392, 233, 205, FUR)
    cv.ellipse(292, 478, 104, 84, FUR)                     # cheeks
    cv.ellipse(544, 478, 104, 84, FUR)
    cv.ellipse(418, 300, 190, 110, FUR_L, 120)             # forehead light

    # forehead stripes
    for sx, ln in ((362, 52), (418, 64), (474, 52)):
        cv.capsule(sx, 196, sx, 196 + ln, 11, FUR_D)
    # cheek stripes
    for sx, sy, ex in ((216, 452, 286), (224, 500, 292),
                       (620, 452, 550), (612, 500, 544)):
        cv.capsule(sx, sy, ex, sy + 10, 10, FUR_D)

    # blush
    cv.ellipse(262, 520, 42, 24, PINK, 110)
    cv.ellipse(574, 520, 42, 24, PINK, 110)

    # muzzle
    cv.ellipse(418, 512, 116, 78, CREAM)
    cv.ellipse(362, 500, 58, 48, CREAM)
    cv.ellipse(474, 500, 58, 48, CREAM)

    # eyes: enormous, pupils jammed hard left-and-up -- the classic
    # "I am looking at literally anything else" side-glance
    for ex in (322, 514):
        cv.ellipse(ex, 404, 58, 68, WHITE)
        cv.ellipse(ex - 25, 396, 42, 56, EYE_G)
        cv.ellipse(ex - 33, 394, 17, 42, EYE_D)            # pupil, far left
        cv.ellipse(ex - 43, 366, 12, 16, WHITE)            # highlights
        cv.ellipse(ex - 18, 420, 7, 9, WHITE, 220)
        cv.arc(ex, 398, 58, 68, 195, 345, 7, OUTLINE)      # upper lid
        cv.arc(ex, 404, 58, 68, 25, 155, 4, OUTLINE)       # lower lid
    # raised innocent brows
    cv.arc(322, 322, 56, 34, 205, 335, 8, FUR_D)
    cv.arc(514, 322, 56, 34, 205, 335, 8, FUR_D)

    # nose + tiny "who, me?" mouth
    cv.polygon([(392, 482), (444, 482), (418, 508)], PINK_D)
    cv.ellipse(418, 486, 26, 11, PINK)
    cv.capsule(418, 508, 418, 524, 4, OUTLINE)
    cv.ellipse(418, 540, 11, 14, C("#8a4a3a"))
    cv.ellipse(418, 547, 7, 6, PINK)
    cv.arc(418, 540, 11, 14, 0, 360, 3, OUTLINE)

    # whiskers (right set stops short of stabbing the raised paw)
    for sx, sy, ex, ey in ((330, 500, 168, 468), (328, 524, 176, 524),
                           (332, 546, 196, 580), (506, 500, 624, 472),
                           (508, 524, 618, 522), (504, 546, 606, 574)):
        cv.capsule(sx, sy, ex, ey, 3, WHITE, 235)

    # erase the head outline's bottom arc where head meets body --
    # left in, it reads as a chin strap / collar.  Same fur over the
    # arc, then the chest fluff back on top.
    cv.arc(418, 398, 233, 205, 56, 124, 11, FUR)
    cv.polygon([(372, 634), (398, 662), (418, 636), (440, 662), (464, 634),
                (466, 696), (418, 720), (370, 696)], CREAM)

    # one guilty sweat drop, sliding down beside the right ear
    cv.polygon([(664, 330), (642, 384), (686, 384)], C("#7ec8e3"))
    cv.ellipse(664, 386, 23, 24, C("#7ec8e3"))
    cv.ellipse(656, 378, 7, 11, WHITE, 220)

    # coffee splatter on the muzzle edge -- evidence, denied
    for cx, cy, r in ((548, 536, 9), (574, 556, 6), (532, 562, 5),
                      (592, 532, 4)):
        cv.ellipse(cx, cy, r, r * 0.8, COFFEE)

    # ---- the mug, on its side ---------------------------------------------
    cv.ellipse(806, 918, 168, 34, C("#5e3c20"), 110)      # shadow
    # handle, sticking up -- a modest loop hugging the body, so it
    # reads as a mug handle and not a padlock shackle
    # low, asymmetric arch with both feet buried in the body, so it
    # cannot read as a padlock shackle standing off the mug
    handle = cv.bezier_pts((840, 782), (868, 676), (958, 690), (930, 832))
    cv.stroke(handle, 22, OUTLINE)
    cv.stroke(handle, 16, TEAL_D)
    cv.stroke(handle, 7, TEAL)
    # body
    cv.rrect(806, 824, 268, 188, 42, 16, OUTLINE)
    cv.rrect(806, 820, 258, 178, 40, 16, TEAL)
    cv.rrect(806, 782, 240, 62, 30, 16, TEAL_L, 170)      # top light
    cv.rrect(812, 884, 230, 44, 20, 16, TEAL_D, 160)      # underside shade
    # a painted stripe + heart on the mug
    cv.rrect(858, 824, 30, 170, 12, 16, C("#f4e3c2"))
    cv.ellipse(792, 806, 20, 20, C("#e26d8f"))
    cv.ellipse(824, 806, 20, 20, C("#e26d8f"))
    cv.polygon([(774, 814), (842, 814), (808, 856)], C("#e26d8f"))
    # base (right end)
    cv.rellipse(922, 858, 34, 82, 16, TEAL_D)
    cv.rellipse(918, 856, 24, 66, 16, TEAL)
    # mouth of the mug, facing the cat and the viewer
    cv.rellipse(688, 788, 62, 96, 16, OUTLINE)
    cv.rellipse(688, 786, 57, 91, 16, C("#f4e3c2"))
    cv.rellipse(690, 788, 46, 79, 16, COFFEE_D)
    cv.rellipse(682, 760, 26, 44, 16, COFFEE_L, 170)      # coffee sheen
    cv.rellipse(676, 724, 12, 22, 16, WHITE, 200)          # rim highlight
    # coffee still pouring out: a tapering sheet, not a table leg,
    # with a little splash crown where it lands
    cv.polygon([(652, 840), (694, 854), (690, 890), (686, 928),
                (664, 930), (660, 886)], COFFEE)
    cv.capsule(668, 852, 672, 920, 5, COFFEE_L, 170)      # stream sheen
    cv.ellipse(684, 934, 38, 13, COFFEE)
    for cx, cy, r in ((640, 922, 7), (726, 918, 6), (656, 906, 5),
                      (714, 902, 4)):
        cv.ellipse(cx, cy, r, r * 1.25, COFFEE)
    # steam curls, fresh spill: thin and faint, rising off the mug
    # mouth rather than hanging like string
    for x0, sway, top in ((668, -30, 548), (778, 40, 492)):
        pts = cv.bezier_pts((x0, 724), (x0 + sway, 660),
                            (x0 - sway, 606), (x0 + sway // 2, top), 40)
        # three tapering, fading segments instead of one even ribbon,
        # so the curl dissolves upward instead of hanging like string
        n = len(pts)
        for seg, (wd, al) in enumerate(((12, 82), (9, 58), (6, 36))):
            a = seg * (n - 1) // 3
            b = (seg + 1) * (n - 1) // 3 + 1
            cv.ribbon(pts[a:b], wd, WHITE, al)

    # clatter marks: it has *just* landed
    for sx, sy, ex, ey in ((946, 640, 970, 618), (966, 682, 992, 672),
                           (918, 618, 930, 590)):
        cv.capsule(sx, sy, ex, ey, 5, C("#c98a4b"), 200)

    # spoon, flung aside
    cv.capsule(884, 972, 968, 940, 7, C("#a9aeb6"))
    cv.rellipse(876, 976, 27, 16, -22, C("#8f959e"))
    cv.rellipse(876, 976, 24, 14, -22, C("#c3c8cf"))
    cv.rellipse(876, 976, 17, 9, -22, COFFEE_L)

    # soft vignette
    for i in range(46):
        a = int(3.2 * (46 - i) / 46 * 10)
        cv.rect(i * 2, i * 2, W - i * 4, 2, C("#7a4a26"), a // 4)
        cv.rect(i * 2, H - i * 2 - 2, W - i * 4, 2, C("#7a4a26"), a // 4)
        cv.rect(i * 2, i * 2, 2, H - i * 4, C("#7a4a26"), a // 4)
        cv.rect(W - i * 2 - 2, i * 2, 2, H - i * 4, C("#7a4a26"), a // 4)


def main():
    cv = Canvas()
    draw(cv)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    write_png(path, cv.downsample())
    print(f"wrote {path} ({W}x{H})")


if __name__ == "__main__":
    main()
