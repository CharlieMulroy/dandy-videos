"""Video 22, The Control Tower: an airport with no tower. Vertical 1080x1920.

Usage:  python3 videos/22-control-tower/airport/render_airport.py [--preview] [--stills] [--final]

An airport at night from above, one camera that never cuts. Every plane is an AI agent: fast, capable, ready to go.
There is no tower, only an empty pad. Every pilot flies off a flight plan of their own (a little paper card pops
over each plane), so two planes roll at each other down the same runway and brake nose to nose, one taxis into a
gate that is already taken, and one circles overhead, its trail growing, while nobody notices. The camera pulls
back to all three red lights at once. Then the tower rises and its cab lights purple, the first purple in the film:
one live plan. A radar sweep crosses the airport and gives every plane a purple route; each plane checks the tower
before it moves and pings it back when it lands. The same planes now take off, park and land in turn.

Metaphor video: its own look, no Dandy Man, end card without him. The wording keeps Dandy to "one live plan that
every agent checks and updates"; it does not claim Dandy directs or schedules agents. Built on render/stage.py for
captions, sound, the finish pass and the render loop. Timing is placeholder until Charlie records;
voiceover/airport.json (durations, lines, cues) replaces it.
"""
import argparse
import functools
import json
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO = os.path.abspath(os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(VIDEO, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "render"))
import stage as S  # noqa: E402
from stage import clamp, ease_out, smooth, lerp, mix  # noqa: E402

W, H = S.W, S.H
VO = os.path.join(VIDEO, "voiceover", "airport.json")
DANDY, DANDY_HI = S.PURPLE, S.PURPLE_HI
RED = (255, 70, 64)

# ---------------------------------------------------------------- palette (night; purple only once the tower is up)
GROUND = (9, 14, 24)
GRASS = (11, 19, 26)
TAXI = (30, 34, 45)
RUNWAY = (22, 24, 31)
APRON = (27, 31, 42)
EDGE_W = (255, 236, 200)
EDGE_B = (70, 120, 255)
YELLOW = (190, 160, 60)

# ---------------------------------------------------------------- the airport (world units; y grows down the screen)
RWY_A = (150, 640, 1450, 740)     # runway 09/27, upper
RWY_B = (150, 2050, 1450, 2150)   # runway 09/27, lower
A_Y, B_Y = 690, 2100
T1_Y, T2_Y = 880, 1910            # parallel taxiways
T3_X, T4_X = 270, 1330            # cross taxiways, west and east
APRON_R = (380, 960, 1220, 1300)
LANE_Y = 1010
TERMINAL = (420, 1300, 1180, 1470)
GATES = [520, 700, 880, 1060]
STAND_Y = 1200
PAD = (1470, 1230)
TOWER_H = 380
BX0, BY0, BX1, BY1 = -800, -800, 2600, 3600


def _rects():
    tw = 40
    out = []
    out.append(("taxi", (150, T1_Y - tw / 2, 1450, T1_Y + tw / 2)))
    out.append(("taxi", (150, T2_Y - tw / 2, 1450, T2_Y + tw / 2)))
    out.append(("taxi", (T3_X - tw / 2, T1_Y, T3_X + tw / 2, T2_Y)))
    out.append(("taxi", (T4_X - tw / 2, T1_Y, T4_X + tw / 2, T2_Y)))
    for x in (150, 800, 1450):
        out.append(("taxi", (x - tw / 2, RWY_A[3], x + tw / 2, T1_Y)))
        out.append(("taxi", (x - tw / 2, T2_Y, x + tw / 2, RWY_B[1])))
    for x in (520, 1100):
        out.append(("taxi", (x - tw / 2, T1_Y, x + tw / 2, APRON_R[1])))
    out.append(("taxi", (APRON_R[2], 1180 - tw / 2, PAD[0] - 60, 1180 + tw / 2)))
    return out


def _runway(d, T, r, nums):
    x0, y0, x1, y1 = r
    d.rectangle((*T(x0, y0), *T(x1, y1)), fill=RUNWAY)
    cy = (y0 + y1) / 2
    for x in range(int(x0 + 120), int(x1 - 120), 70):           # centreline
        d.rectangle((*T(x, cy - 3), *T(x + 40, cy + 3)), fill=(210, 210, 214))
    for x in (x0 + 8, x1 - 30):                                  # thresholds
        for k in range(8):
            yy = y0 + 10 + k * 11
            d.rectangle((*T(x, yy), *T(x + 22, yy + 6)), fill=(200, 200, 206))
    for x in (x0 + 200, x1 - 240):                               # touchdown zones
        for yy in (y0 + 18, y1 - 26):
            d.rectangle((*T(x, yy), *T(x + 40, yy + 8)), fill=(170, 170, 176))
    d.line((*T(x0, y0 + 3), *T(x1, y0 + 3)), fill=(150, 150, 156), width=2)
    d.line((*T(x0, y1 - 3), *T(x1, y1 - 3)), fill=(150, 150, 156), width=2)
    for (txt, x, rot) in nums:
        im = Image.new("RGBA", (120, 70), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((60, 35), txt, font=S.font("Inter-Bold.otf", 54), fill=(190, 190, 196), anchor="mm")
        im = im.rotate(rot, expand=True)
        px, py = T(x, cy)
        yield (im, px, py)


def bake():
    """The still airport, ground lights included, drawn once at one pixel per world unit."""
    if "img" in _bake:
        return _bake["img"]
    size = (BX1 - BX0, BY1 - BY0)

    def T(X, Y):
        return X - BX0, Y - BY0

    img = Image.new("RGB", size, GROUND)
    rnd = np.random.default_rng(3)
    noise = rnd.normal(0, 1.6, (size[1] // 8, size[0] // 8, 1))
    arr = np.asarray(img).astype(np.float32) + np.repeat(np.repeat(noise, 8, 0), 8, 1)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    rr = random.Random(5)
    for _ in range(160):   # grass patches
        x, y = rr.uniform(BX0, BX1), rr.uniform(BY0, BY1)
        w, h = rr.uniform(80, 300), rr.uniform(60, 200)
        d.ellipse((*T(x, y), *T(x + w, y + h)), fill=GRASS)
    # perimeter road and the city beyond the fence
    for (a, b) in (((-120, -120), (1720, -120)), ((-120, -120), (-120, 2420)), ((1720, -120), (1720, 2420)), ((-120, 2420), (1720, 2420))):
        d.line((*T(*a), *T(*b)), fill=(24, 26, 34), width=26)
    city = []
    for _ in range(1400):
        x, y = rr.uniform(BX0, BX1), rr.uniform(BY0, BY1)
        if -200 < x < 1800 and -200 < y < 2500:
            continue
        city.append((x, y, rr.choice(((255, 190, 110), (255, 214, 150), (190, 210, 255), (255, 170, 90)))))
    for kind, r in _rects():
        d.rectangle((*T(r[0], r[1]), *T(r[2], r[3])), fill=TAXI)
    d.rectangle((*T(APRON_R[0], APRON_R[1]), *T(APRON_R[2], APRON_R[3])), fill=APRON)
    labels = []
    labels += list(_runway(d, T, RWY_A, [("09", RWY_A[0] + 90, 90), ("27", RWY_A[2] - 90, -90)]))
    labels += list(_runway(d, T, RWY_B, [("09", RWY_B[0] + 90, 90), ("27", RWY_B[2] - 90, -90)]))
    for im, px, py in labels:
        img.paste(im, (int(px - im.width / 2), int(py - im.height / 2)), im)
    d = ImageDraw.Draw(img)
    # taxiway centrelines
    for y in (T1_Y, T2_Y):
        d.line((*T(150, y), *T(1450, y)), fill=YELLOW, width=3)
    for x in (T3_X, T4_X):
        d.line((*T(x, T1_Y), *T(x, T2_Y)), fill=YELLOW, width=3)
    d.line((*T(APRON_R[0] + 10, LANE_Y), *T(APRON_R[2] - 10, LANE_Y)), fill=YELLOW, width=3)
    for gx in GATES:   # stand lead-in lines and stop bars
        d.line((*T(gx, LANE_Y), *T(gx, STAND_Y + 40)), fill=YELLOW, width=3)
        d.line((*T(gx - 30, STAND_Y + 62), *T(gx + 30, STAND_Y + 62)), fill=YELLOW, width=4)
    # terminal and jet bridges
    x0, y0, x1, y1 = TERMINAL
    d.rectangle((*T(x0, y0), *T(x1, y1)), fill=(40, 44, 60))
    d.rectangle((*T(x0, y0), *T(x1, y0 + 12)), fill=(255, 214, 150))   # glass front, lit
    for k in range(6):
        xx = x0 + 60 + k * 120
        d.rectangle((*T(xx, y0 + 40), *T(xx + 70, y1 - 30)), fill=(48, 53, 72))
    for gx in GATES:
        d.rectangle((*T(gx - 34, STAND_Y + 70), *T(gx - 20, y0)), fill=(70, 74, 92))
    # the tower pad, empty
    px, py = PAD
    d.ellipse((*T(px - 80, py - 80), *T(px + 80, py + 80)), fill=(30, 34, 46))
    d.ellipse((*T(px - 46, py - 46), *T(px + 46, py + 46)), fill=(24, 27, 37))
    # lights: drawn on a dark layer, blurred, added on top
    lt = Image.new("RGB", size, (0, 0, 0))
    ld = ImageDraw.Draw(lt)
    dots = []
    for r in (RWY_A, RWY_B):
        for x in range(int(r[0]), int(r[2]) + 1, 50):
            dots += [(x, r[1] - 4, EDGE_W, 5), (x, r[3] + 4, EDGE_W, 5)]
        for y in range(int(r[1]), int(r[3]) + 1, 20):
            dots += [(r[0] - 6, y, (80, 255, 120), 5), (r[2] + 6, y, (80, 255, 120), 5)]
    for kind, r in _rects():
        if r[2] - r[0] > r[3] - r[1]:
            for x in range(int(r[0]), int(r[2]), 60):
                dots += [(x, r[1] - 3, EDGE_B, 3), (x, r[3] + 3, EDGE_B, 3)]
        else:
            for y in range(int(r[1]), int(r[3]), 60):
                dots += [(r[0] - 3, y, EDGE_B, 3), (r[2] + 3, y, EDGE_B, 3)]
    for x in range(APRON_R[0], APRON_R[2], 140):   # apron floodlights
        dots.append((x, APRON_R[1] - 10, (255, 220, 160), 6))
    for x, y, c in city:
        dots.append((x, y, c, 2.5))
    for x, y, c, r in dots:
        X, Y = T(x, y)
        ld.ellipse((X - r * 3, Y - r * 3, X + r * 3, Y + r * 3), fill=tuple(int(v * 0.35) for v in c))
    for x in range(APRON_R[0], APRON_R[2], 140):
        X, Y = T(x, APRON_R[1] + 120)
        ld.ellipse((X - 140, Y - 120, X + 140, Y + 120), fill=(46, 38, 26))
    X0, Y0 = T(TERMINAL[0], TERMINAL[1])
    ld.rectangle((X0, Y0 - 40, X0 + 760, Y0 + 10), fill=(60, 48, 30))
    lt = lt.filter(ImageFilter.GaussianBlur(9))
    out = Image.fromarray(np.clip(np.asarray(img).astype(np.int16) + np.asarray(lt).astype(np.int16), 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(out)
    for x, y, c, r in dots:
        X, Y = T(x, y)
        d.ellipse((X - r * 0.6, Y - r * 0.6, X + r * 0.6, Y + r * 0.6), fill=c)
    _bake["img"] = out
    return out


_bake = {}


# ---------------------------------------------------------------- camera: one move, never cut
CAM = []
STILL = 0.5


def cam(tg):
    for (t0, x0, y0, s0), (t1, x1, y1, s1) in zip(CAM, CAM[1:]):
        if tg <= t1:
            q = smooth((tg - t0) / (t1 - t0)) if t1 > t0 else 1.0
            return lerp(x0, x1, q), lerp(y0, y1, q), math.exp(lerp(math.log(s0), math.log(s1), q))
    return CAM[-1][1:]


def to_s(c, X, Y):
    cx, cy, s = c
    return W / 2 + (X - cx) * s, H / 2 + (Y - cy) * s


def film(c):
    cx, cy, s = c
    X0, Y0, X1, Y1 = cx - W / 2 / s, cy - H / 2 / s, cx + W / 2 / s, cy + H / 2 / s
    return bake().resize((W, H), Image.BOX if s < 1 else Image.BILINEAR, box=(X0 - BX0, Y0 - BY0, X1 - BX0, Y1 - BY0)).convert("RGBA")


# ---------------------------------------------------------------- planes
TAILS = [(255, 176, 70), (80, 200, 200), (110, 170, 255), (240, 240, 244), (130, 210, 120), (255, 140, 170), (200, 200, 210), (255, 210, 90)]


@functools.lru_cache(None)
def plane_spr(tail):
    k = 3
    im = Image.new("RGBA", (140 * k, 140 * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def P(pts):
        return [(x * k, y * k) for x, y in pts]
    body, wing = (234, 238, 246), (204, 210, 224)
    d.polygon(P([(66, 60), (6, 86), (6, 94), (66, 80), (74, 80), (134, 94), (134, 86), (74, 60)]), fill=wing)
    d.polygon(P([(66, 112), (40, 126), (40, 131), (66, 124), (74, 124), (100, 131), (100, 126), (74, 112)]), fill=wing)
    for ex in (36, 104):
        d.rounded_rectangle((ex * k - 5 * k, 66 * k, ex * k + 5 * k, 86 * k), radius=3 * k, fill=(150, 156, 172))
    d.rounded_rectangle((61 * k, 10 * k, 79 * k, 130 * k), radius=9 * k, fill=body)
    d.ellipse((61 * k, 4 * k, 79 * k, 26 * k), fill=body)
    d.rectangle((64 * k, 14 * k, 76 * k, 19 * k), fill=(40, 50, 70))
    d.rounded_rectangle((67 * k, 104 * k, 73 * k, 132 * k), radius=2 * k, fill=tail)
    return im.resize((140, 140), Image.LANCZOS)


@functools.lru_cache(None)
def shadow_spr(tail):
    a = plane_spr(tail).split()[3]
    sh = Image.new("RGBA", a.size, (0, 0, 0, 0))
    sh.putalpha(a.point(lambda v: int(v * 0.55)))
    return sh.filter(ImageFilter.GaussianBlur(2))


def _catmull(p0, p1, p2, p3, u):
    u2, u3 = u * u, u * u * u
    return tuple(0.5 * ((2 * p1[i]) + (-p0[i] + p2[i]) * u + (2 * p0[i] - 5 * p1[i] + 4 * p2[i] - p3[i]) * u2 + (-p0[i] + 3 * p1[i] - 3 * p2[i] + p3[i]) * u3)
                 for i in range(len(p1)))


class Plane:
    """keys: (t, x, y, alt). Smooth through the keys; a repeated position is a hold."""

    def __init__(self, keys, tail, h0=90.0, pre=None):
        self.keys, self.tail, self.h0, self.pre = keys, tail, h0, pre

    def pos(self, t):
        if self.pre and t < self.keys[0][0]:
            return self.pre(t)
        k = self.keys
        if t <= k[0][0]:
            return k[0][1:]
        if t >= k[-1][0]:
            return k[-1][1:]
        i = max(j for j in range(len(k) - 1) if k[j][0] <= t)
        p1, p2 = k[i][1:], k[i + 1][1:]
        p0 = k[i - 1][1:] if i > 0 else None
        p3 = k[i + 2][1:] if i + 2 < len(k) else None
        seg = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if seg < 0.5:
            return p1
        u = (t - k[i][0]) / (k[i + 1][0] - k[i][0])
        start_hold = p0 is None or math.hypot(p1[0] - p0[0], p1[1] - p0[1]) < 0.5
        end_hold = p3 is None or math.hypot(p3[0] - p2[0], p3[1] - p2[1]) < 0.5
        if start_hold:
            p0 = tuple(2 * a - b for a, b in zip(p1, p2))
        if end_hold:
            p3 = tuple(2 * b - a for a, b in zip(p1, p2))
        if start_hold and end_hold:
            u = smooth(u)
        elif start_hold:
            u = u * u * 0.5 + u * 0.5   # ease in from a hold
        elif end_hold:
            u = 1 - (1 - u) * (1 - u) * 0.5 - (1 - u) * 0.5   # ease out into a hold
        return _catmull(p0, p1, p2, p3, u)

    def heading(self, t):
        for dt in (0.04, 0.12, 0.3, 0.8, 2.0):
            a, b = self.pos(t - dt), self.pos(t + dt)
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 1.5:
                return math.degrees(math.atan2(b[0] - a[0], -(b[1] - a[1])))
        for back in range(1, 40):   # parked: keep the last heading it moved with
            a, b = self.pos(t - back * 0.5 - 0.3), self.pos(t - back * 0.5)
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 1.5:
                return math.degrees(math.atan2(b[0] - a[0], -(b[1] - a[1])))
        return self.h0


def circle_pos(t):
    a = -0.9 - t * (2 * math.pi / 6.0)
    r = 190 + 3.0 * t
    return 800 + r * math.cos(a), 300 + r * 0.8 * math.sin(a), 1.0


# timing: placeholder, replaced by voiceover/airport.json once Charlie records (see the end of this block)
C = dict(title_out=2.2, notower=6.0, chaos=9.0, roll=11.6, stop=13.0, gate_stop=15.5, circle_mark=17.2, whole=19.5, whole_big=21.1,
         rise=22.6, sweep=23.4, reveal=(23.9, 24.2, 24.5, 24.8), go_p3=24.4, go_p4=24.8, go_p6=27.0, go_p2=27.0,
         park_p4=28.0, land_p6=31.3, park_p3=32.2, resolve=29.5, close=33.5, end=36.5, total=39.5)
if os.path.exists(VO):
    with open(VO) as _f:
        C.update(json.load(_f).get("cues", {}))


def build():
    c = C
    g3 = c["go_p3"]
    P = {}
    P["p1"] = Plane([(0, 1950, B_Y, 1.0), (2.4, 1450, B_Y, 0.0), (4.6, 800, B_Y, 0.0), (6.2, 420, B_Y, 0.0), (7.2, 220, B_Y, 0.0), (7.9, 150, 2040, 0.0),
                     (8.6, 150, 1960, 0.0), (9.3, 210, T2_Y, 0.0), (16.0, 620, T2_Y, 0.0), (30.0, 1000, T2_Y, 0.0)], TAILS[0])
    P["p2"] = Plane([(0, 700, T1_Y, 0), (4.0, 200, T1_Y, 0), (4.8, 150, 840, 0), (5.6, 150, 760, 0), (6.4, 180, A_Y, 0), (7.0, 230, A_Y, 0),
                     (c["roll"], 230, A_Y, 0), (c["stop"], 720, A_Y, 0), (c["go_p2"], 720, A_Y, 0), (c["go_p2"] + 1.4, 1250, A_Y, 0),
                     (c["go_p2"] + 2.2, 1650, 680, 0.5), (c["go_p2"] + 3.4, 2300, 640, 1.2), (c["go_p2"] + 4.0, 2700, 620, 1.4)], TAILS[1])
    P["p3"] = Plane([(0, 1000, T1_Y, 0), (4.0, 1400, T1_Y, 0), (4.8, 1450, 840, 0), (5.6, 1450, 760, 0), (6.4, 1420, A_Y, 0), (7.0, 1370, A_Y, 0),
                     (c["roll"], 1370, A_Y, 0), (c["stop"], 880, A_Y, 0), (g3, 880, A_Y, 0), (g3 + 0.6, 935, 660, 0), (g3 + 1.2, 1020, A_Y, 0),
                     (g3 + 2.2, 1400, A_Y, 0), (g3 + 2.8, 1450, 760, 0), (g3 + 3.4, 1450, 850, 0), (g3 + 4.0, 1400, T1_Y, 0),
                     (c["park_p3"] - 1.6, 1100, T1_Y, 0), (c["park_p3"] - 0.8, 1100, 930, 0), (c["park_p3"], 1100, 975, 0)], TAILS[2], h0=-90)
    g4 = c["go_p4"]
    gs = c["gate_stop"]
    P["p4"] = Plane([(0, T3_X, 1760, 0), (gs - 9.5, T3_X, 1180, 0), (gs - 6.1, T3_X, 1050, 0), (gs - 5.3, 330, LANE_Y, 0), (gs - 3.5, 600, LANE_Y, 0),
                     (gs - 1.2, 840, LANE_Y, 0), (gs - 0.6, 876, 1030, 0), (gs, 880, 1062, 0), (g4, 880, 1062, 0), (g4 + 0.8, 925, LANE_Y, 0),
                     (g4 + 1.8, 1035, LANE_Y, 0), (g4 + 2.4, 1060, 1070, 0), (c["park_p4"], 1060, STAND_Y, 0)], TAILS[3], h0=0)
    g6 = c["go_p6"]
    P["p6"] = Plane([(g6 - 0.3, *circle_pos(g6 - 0.3)), (g6, *circle_pos(g6)), (g6 + 1.2, 180, 210, 1.0), (g6 + 2.1, -180, 300, 1.0), (g6 + 2.8, -330, 500, 0.9),
                     (g6 + 3.4, -160, A_Y, 0.6), (g6 + 3.9, 120, A_Y, 0.2), (c["land_p6"], 300, A_Y, 0.0), (c["land_p6"] + 1.4, 760, A_Y, 0.0),
                     (c["land_p6"] + 2.4, 900, A_Y, 0.0)], TAILS[4], pre=circle_pos)
    P["p5"] = Plane([(0, 880, STAND_Y, 0)], TAILS[5], h0=180)
    P["p7"] = Plane([(0, 520, STAND_Y, 0)], TAILS[6], h0=180)
    P["p8"] = Plane([(0, 700, STAND_Y, 0)], TAILS[7], h0=180)
    return P


PLANES = build()
ROUTES = {"p3": (C["reveal"][0], C["go_p3"], C["park_p3"]), "p2": (C["reveal"][1], C["go_p2"], C["go_p2"] + 3.4),
          "p4": (C["reveal"][2], C["go_p4"], C["park_p4"]), "p6": (C["reveal"][3], C["go_p6"], C["land_p6"] + 2.4)}
CAM[:] = [
    (0.0, 810, 1360, 0.74), (C["notower"] - 0.4, 830, 1300, 0.80),
    (C["notower"] + 1.4, 1380, 1240, 1.05), (C["chaos"], 1370, 1240, 1.09),
    (C["chaos"] + 0.9, 820, 1000, 0.78), (C["roll"] - 0.2, 800, 980, 0.80),
    (C["roll"] + 0.8, 800, 760, 1.02), (C["stop"] + 0.6, 800, 740, 1.08),
    (C["gate_stop"] - 1.2, 880, 1120, 1.08), (C["gate_stop"] + 0.4, 880, 1110, 1.16),
    (C["circle_mark"] - 0.6, 800, 420, 0.92), (C["whole"] - 0.1, 800, 430, 0.96),
    (C["whole"] + 1.4, 830, 1120, 0.74), (C["rise"] - 0.35, 1230, 1110, 0.98), (C["rise"] + 1.0, 1260, 1090, 1.04),
    (C["sweep"] + 1.4, 920, 1220, 0.73), (C["resolve"], 910, 1240, 0.73),
    (C["close"], 890, 1260, 0.72), (C["end"], 860, 1300, 0.66), (99, 860, 1300, 0.66),
]


# ---------------------------------------------------------------- live layers
def draw_plane(img, c, p, tg, shadow_only=False):
    x, y, alt = p.pos(tg)
    s = c[2] * (1 + 0.28 * alt)
    hd = p.heading(tg)
    if shadow_only:
        if alt > 0.02:
            spr = shadow_spr(p.tail).resize((max(2, int(140 * c[2])),) * 2, Image.BILINEAR).rotate(-hd, Image.BILINEAR, expand=True)
            sx, sy = to_s(c, x + 50 * alt, y + 80 * alt)
            img.alpha_composite(spr, (int(sx - spr.width / 2), int(sy - spr.height / 2))) if _inside(sx, sy) else None
        return
    sx, sy = to_s(c, x, y)
    if not _inside(sx, sy, 200):
        return
    spr = plane_spr(p.tail).resize((max(2, int(140 * s)),) * 2, Image.BILINEAR).rotate(-hd, Image.BILINEAR, expand=True)
    if alt <= 0.02:   # ground shadow, tight
        sh = shadow_spr(p.tail).resize((max(2, int(140 * s)),) * 2, Image.BILINEAR).rotate(-hd, Image.BILINEAR, expand=True)
        img.alpha_composite(sh, (int(sx - sh.width / 2 + 4), int(sy - sh.height / 2 + 6)))
    img.alpha_composite(spr, (int(sx - spr.width / 2), int(sy - spr.height / 2)))
    a = math.radians(hd)
    f, r = (math.sin(a), -math.cos(a)), (math.cos(a), math.sin(a))
    k = s
    d = ImageDraw.Draw(img, "RGBA")
    live = max(0.0, tg - STILL)
    blink = (live * 1.1 + hash(p.tail) % 7 * 0.13) % 1.0 < 0.12
    for side, col in ((-1, (255, 60, 60)), (1, (60, 255, 120))):
        lx, ly = sx + r[0] * 64 * k * side + f[0] * -12 * k, sy + r[1] * 64 * k * side + f[1] * -12 * k
        S.put_sprite(img, S.HALO, lx, ly, scale=0.06 * max(0.8, k * 1.6), alpha=0.7)
        d.ellipse((lx - 3, ly - 3, lx + 3, ly + 3), fill=col + (255,))
    if blink:
        tx, ty = sx - f[0] * 62 * k, sy - f[1] * 62 * k
        S.put_sprite(img, S.HALO, tx, ty, scale=0.12 * max(0.8, k * 1.6), alpha=1.0)
    if alt > 0.3 or tg < 3:   # landing lights on approach
        nx, ny = sx + f[0] * 70 * k, sy + f[1] * 70 * k
        S.put_sprite(img, S.HALO, nx + f[0] * 30 * k, ny + f[1] * 30 * k, scale=0.2 * k, alpha=0.55 * min(1, alt * 2 + (0.6 if tg < 3 else 0)))


def _inside(x, y, m=120):
    return -m < x < W + m and -m < y < H + m


def rabbit(img, c, tg):
    """Sequenced approach strobes running in to both runways."""
    live = max(0.0, tg - STILL)
    for (x0, y, dirn) in ((RWY_B[2] + 20, B_Y, 1), (RWY_A[0] - 20, A_Y, -1)):
        k = int(live * 14) % 10
        for i in range(10):
            X = x0 + dirn * (300 - i * 30)
            sx, sy = to_s(c, X, y)
            if i == k:
                S.put_sprite(img, S.HALO, sx, sy, scale=0.14, alpha=0.95)
            d = ImageDraw.Draw(img, "RGBA")
            d.ellipse((sx - 2, sy - 2, sx + 2, sy + 2), fill=(255, 250, 240, 160))


def trail(img, c, tg):
    """Where the circling plane has been: a spiral that keeps getting longer."""
    if tg < 0.2:
        return
    t_end = min(tg, C["go_p6"])
    pts, n = [], int(t_end * 20)
    for i in range(max(2, n)):
        t = t_end * i / max(1, n - 1)
        x, y, _ = circle_pos(t)
        pts.append(to_s(c, x, y))
    hl = clamp((tg - C["circle_mark"] + 1.2) / 0.6) * (1 - clamp((tg - C["reveal"][3]) / 0.8))
    col = mix((150, 160, 190), (255, 120, 110), hl)
    d = ImageDraw.Draw(img, "RGBA")
    for i in range(1, len(pts)):
        a = int((50 + 80 * hl) * (0.3 + 0.7 * i / len(pts)))
        d.line((*pts[i - 1], *pts[i]), fill=col + (a,), width=3)


def marker(img, sx, sy, a, tg, big=1.0):
    if a <= 0.01:
        return
    p = 0.5 + 0.5 * math.sin(tg * 8)
    S.put_sprite(img, S.GLOW_W, sx, sy, scale=0.5 * big, alpha=a * (0.5 + 0.5 * p))
    d = ImageDraw.Draw(img, "RGBA")
    r = (26 + 16 * p) * big
    d.ellipse((sx - r, sy - r, sx + r, sy + r), outline=RED + (int(255 * a),), width=5)
    d.ellipse((sx - 8, sy - 8, sx + 8, sy + 8), fill=RED + (int(255 * a),))


@functools.lru_cache(None)
def plan_card(seed):
    rnd = random.Random(seed)
    col = rnd.choice(((255, 214, 90), (140, 206, 250), (255, 160, 190), (190, 236, 140), (255, 180, 110)))
    im = Image.new("RGBA", (96, 112), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((4, 8, 92, 110), radius=8, fill=(0, 0, 0, 90))
    d.rounded_rectangle((0, 0, 88, 102), radius=8, fill=(248, 244, 232))
    d.rounded_rectangle((0, 0, 88, 24), radius=8, fill=col)
    d.rectangle((0, 14, 88, 24), fill=col)
    for i in range(4):
        d.line((12, 40 + i * 16, 12 + rnd.uniform(36, 64), 40 + i * 16), fill=(90, 90, 100), width=5)
    return im


def tower(img, c, tg):
    rise = ease_out((tg - C["rise"]) / 0.9)
    px, py = PAD
    bx, by = to_s(c, px, py)
    s = c[2]
    d = ImageDraw.Draw(img, "RGBA")
    if rise <= 0.01:   # the empty pad: a dashed outline of what should be there
        pulse = 0.5 + 0.5 * math.sin(tg * 4)
        a = 0.35 + 0.4 * pulse * clamp((tg - C["notower"] - 0.6) / 0.5)
        r = 62 * s
        for i in range(16):
            a0 = i * 22.5
            d.arc((bx - r, by - r, bx + r, by + r), a0, a0 + 12, fill=(150, 160, 190, int(255 * a)), width=max(2, int(4 * s)))
        q = ease_out((tg - C["notower"] - 1.6) / 0.35) * (1 - clamp((tg - C["chaos"] - 0.6) / 0.4))
        if q > 0:
            put_q(img, bx, by - 150 * s, q, s)
        return None
    h = TOWER_H * rise * s
    w = 44 * s
    d.rectangle((bx - w / 2, by - h, bx + w / 2, by), fill=(54, 58, 74))
    d.rectangle((bx + w / 6, by - h, bx + w / 2, by), fill=(40, 43, 56))
    d.ellipse((bx - 70 * s, by - 18 * s, bx + 70 * s, by + 18 * s), fill=(44, 48, 62))
    cab_y = by - h
    glow = clamp((tg - C["rise"] - 0.6) / 0.4)
    if glow > 0:
        S.put_sprite(img, S.GLOW_P, bx, cab_y - 30 * s, scale=1.4 * max(0.6, s), alpha=glow)
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(bx - 74 * s, cab_y - 8 * s), (bx + 74 * s, cab_y - 8 * s), (bx + 60 * s, cab_y + 10 * s), (bx - 60 * s, cab_y + 10 * s)], fill=(50, 54, 70))
    glass = mix((60, 66, 90), DANDY_HI, glow)
    d.polygon([(bx - 66 * s, cab_y - 62 * s), (bx + 66 * s, cab_y - 62 * s), (bx + 74 * s, cab_y - 8 * s), (bx - 74 * s, cab_y - 8 * s)], fill=glass)
    for k in (-1, 0, 1):
        d.line((bx + k * 34 * s, cab_y - 62 * s, bx + k * 38 * s, cab_y - 8 * s), fill=(40, 30, 70), width=max(1, int(3 * s)))
    d.rectangle((bx - 72 * s, cab_y - 74 * s, bx + 72 * s, cab_y - 62 * s), fill=(44, 48, 62))
    d.line((bx, cab_y - 74 * s, bx, cab_y - 130 * s), fill=(150, 156, 170), width=max(1, int(4 * s)))
    if int(max(0.0, tg) * 1.5) % 2:
        S.put_sprite(img, S.GLOW_W, bx, cab_y - 130 * s, scale=0.15, alpha=0.9)
    return bx, cab_y - 36 * s


def put_q(img, x, y, a, s):
    im = Image.new("RGBA", (160, 200), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((80, 100), "?", font=S.font("Inter-Black.otf", 150), fill=(236, 238, 248, 255), anchor="mm", stroke_width=8, stroke_fill=(20, 22, 32, 255))
    sc = max(0.3, s) * (0.6 + 0.4 * a)
    im = im.resize((int(160 * sc), int(200 * sc)), Image.BILINEAR)
    im.putalpha(im.split()[3].point(lambda v: int(v * a)))
    img.alpha_composite(im, (int(x - im.width / 2), int(y - im.height / 2)))


def sweep(img, c, tg):
    if tg < C["sweep"]:
        return
    bx, by = to_s(c, *PAD)
    t = tg - C["sweep"]
    strong = 1 - clamp((t - 2.6) / 1.0)
    ang = (t * 180 if t < 2.6 else 2.6 * 180 + (t - 2.6) * 60) % 360 - 90
    a_all = (0.25 + 0.75 * strong) * clamp(t / 0.3)
    R = 2600 * c[2]
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for i in range(10):
        d.pieslice((bx - R, by - R, bx + R, by + R), ang - 4 * (i + 1), ang - 4 * i, fill=DANDY_HI + (int(70 * a_all * (1 - i / 10)),))
    ex, ey = bx + math.cos(math.radians(ang)) * R, by + math.sin(math.radians(ang)) * R
    d.line((bx, by, ex, ey), fill=(220, 200, 255, int(200 * a_all)), width=4)
    if t < 2.8:   # rings spreading from the tower, once
        for k in range(3):
            rr = ((t * 900 + k * 400) % 1600) * c[2]
            d.ellipse((bx - rr, by - rr, bx + rr, by + rr), outline=DANDY_HI + (int(80 * strong * (1 - rr / (1600 * c[2]))),), width=3)
    img.alpha_composite(ov)


def routes(img, c, tg):
    d = ImageDraw.Draw(img, "RGBA")
    for name, (rev, t0, t1) in ROUTES.items():
        a = ease_out((tg - rev) / 0.5) * (1 - clamp((tg - t1 - 0.2) / 0.5))
        if a <= 0.01:
            continue
        p = PLANES[name]
        n = 48
        draw_p = clamp((tg - rev) / 0.6)
        pts = []
        for i in range(n + 1):
            t = lerp(t0, t1, i / n)
            if i / n > draw_p:
                break
            if t < tg:
                continue
            x, y, alt = p.pos(t)
            pts.append(to_s(c, x, y))
        if len(pts) < 2:
            continue
        flat = [v for q in pts for v in q]
        d.line(flat, fill=DANDY_HI + (int(90 * a),), width=14, joint="curve")
        for i in range(0, len(pts) - 1, 2):
            d.line((*pts[i], *pts[i + 1]), fill=(225, 205, 255, int(255 * a)), width=5)
        ex, ey = pts[-1]
        if draw_p >= 1:
            d.ellipse((ex - 9, ey - 9, ex + 9, ey + 9), fill=DANDY_HI + (int(255 * a),))


def ping(img, a_xy, b_xy, p):
    if not 0 < p < 1:
        return
    q = smooth(p)
    x, y = lerp(a_xy[0], b_xy[0], q), lerp(a_xy[1], b_xy[1], q) - 60 * math.sin(p * math.pi)
    S.put_sprite(img, S.GLOW_P, x, y, scale=0.35, alpha=1.0)
    ImageDraw.Draw(img, "RGBA").ellipse((x - 9, y - 9, x + 9, y + 9), fill=(255, 255, 255, 255))


# ---------------------------------------------------------------- text
TITLE = ["The airport", "with no tower"]
TITLE_Y, TITLE_SIZE = 300, 104


def title_box():
    f = S.font("Inter-Black.otf", TITLE_SIZE)
    w = max(f.getlength(t) for t in TITLE)
    return (W / 2 - w / 2, TITLE_Y, W / 2 + w / 2, TITLE_Y + len(TITLE) * TITLE_SIZE * 1.15)


def draw_title(img, tg):
    a = 1 - ease_out((tg - C["title_out"]) / 0.5)
    if a <= 0:
        return
    d = ImageDraw.Draw(img, "RGBA")
    b = title_box()
    d.rounded_rectangle((b[0] - 36, b[1] - 26, b[2] + 36, b[3] + 22), radius=30, fill=(8, 10, 20, int(190 * a)))
    f = S.font("Inter-Black.otf", TITLE_SIZE)
    for i, line in enumerate(TITLE):
        d.text((W / 2, TITLE_Y + i * TITLE_SIZE * 1.15 + TITLE_SIZE * 0.55), line, font=f, fill=(255, 250, 240, int(255 * a)), anchor="mm")


# ---------------------------------------------------------------- one frame
ORDER_GROUND = ["p5", "p7", "p8", "p1", "p2", "p3", "p4"]


def frame(tg):
    c = cam(tg)
    img = film(c)
    rabbit(img, c, tg)
    routes(img, c, tg)
    trail(img, c, tg)
    for name, p in PLANES.items():
        draw_plane(img, c, p, tg, shadow_only=True)
    airborne = []
    for name in ORDER_GROUND + ["p6"]:
        p = PLANES[name]
        if p.pos(tg)[2] > 0.05:
            airborne.append(p)
        else:
            draw_plane(img, c, p, tg)
    cab = tower(img, c, tg)
    for p in airborne:
        draw_plane(img, c, p, tg)
    # trouble, marked in red until each route is revealed
    off = {"rwy": C["reveal"][1] + 0.3, "gate": C["reveal"][2] + 0.3, "circ": C["reveal"][3] + 0.3}
    big = 1.0 + 0.35 * max(0.0, 1 - abs(tg - C["whole_big"]) / 1.2)
    marker(img, *to_s(c, 800, A_Y), ease_out((tg - C["stop"]) / 0.25) * (1 - clamp((tg - off["rwy"]) / 0.3)), tg, big)
    marker(img, *to_s(c, 880, 1128), ease_out((tg - C["gate_stop"]) / 0.25) * (1 - clamp((tg - off["gate"]) / 0.3)), tg, big)
    cx_, cy_, _ = PLANES["p6"].pos(tg)
    marker(img, *to_s(c, cx_, cy_ - 0), ease_out((tg - C["circle_mark"]) / 0.25) * (1 - clamp((tg - off["circ"]) / 0.3)), tg, big * 1.3)
    sweep(img, c, tg)
    # each plane carries its own flight plan
    for i, name in enumerate(["p1", "p2", "p3", "p4", "p6"]):
        a = ease_out((tg - C["chaos"] - 0.3 - 0.2 * i) / 0.25) * (1 - clamp((tg - C["roll"] + 0.2) / 0.4))
        if a > 0:
            x, y, _ = PLANES[name].pos(tg)
            sx, sy = to_s(c, x, y)
            card = plan_card(i)
            sc = 0.9 * a
            put_card = card.resize((max(2, int(card.width * sc)), max(2, int(card.height * sc))), Image.BILINEAR)
            img.alpha_composite(put_card, (int(sx - put_card.width / 2), int(sy - 70 * c[2] - put_card.height)))
    if cab:
        for k, name in enumerate(["p3", "p2", "p4", "p6"]):
            x, y, _ = PLANES[name].pos(tg)
            ping(img, cab, to_s(c, x, y), (tg - C["reveal"][k] - 0.1) / 0.5)
        for name, at in (("p4", C["park_p4"]), ("p6", C["land_p6"]), ("p3", C["park_p3"])):
            x, y, _ = PLANES[name].pos(tg)
            ping(img, to_s(c, x, y), cab, (tg - at) / 0.5)
    draw_title(img, tg)
    return img


# ---------------------------------------------------------------- scenes
CUTS = [("open", 0.0), ("notower", C["notower"]), ("chaos", C["chaos"]), ("whole", C["whole"]), ("tower", C["rise"]),
        ("resolve", C["resolve"]), ("close", C["close"]), ("end", C["end"])]
START = {sid: at for sid, at in CUTS}
DUR = {sid: round((CUTS[i + 1][1] if i + 1 < len(CUTS) else C["total"]) - at, 3) for i, (sid, at) in enumerate(CUTS)}
_last = {}


def s_live(t, dur, tg):
    img = frame(tg)
    _last["img"] = img
    return img


def s_end(t, dur, tg):
    """The shared end card, without Dandy Man."""
    last = _last.get("img") or frame(C["end"] - 0.01)
    p = ease_out(t / 0.8)
    bg = last.filter(ImageFilter.GaussianBlur(int(18 * p))).convert("RGBA")
    bg.alpha_composite(Image.new("RGBA", bg.size, S._hex("background") + (int(226 * p),)))
    glow = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((W * 0.12, H * 0.28, W * 0.88, H * 0.72), fill=S._hex("primary") + (int(120 * p),))
    bg.alpha_composite(glow.filter(ImageFilter.GaussianBlur(130)))
    d = ImageDraw.Draw(bg)
    sizes = S.CONTRACT["type"]["vertical"]
    a = ease_out((t - 0.35) / 0.5)
    if a > 0:
        hh = int(H * 0.11)
        hat = S.hat(hh).copy()
        hat.putalpha(hat.split()[3].point(lambda v: int(v * a)))
        bg.alpha_composite(hat, (int(W / 2 - hat.width / 2), int(H * 0.34 + (1 - a) * 40)))
        fh = S.font("Inter-Bold.otf", int(sizes["headline"] * 1.5))
        ty = H * 0.34 + hh + 40
        d.text((W / 2, ty), "Dandy", font=fh, fill=S._hex("text") + (int(255 * a),), anchor="ma")
        yy = ty + fh.size * 1.1 + 60
        for i, line in enumerate(S.CONTRACT["copy_rules"]["end_card_lines"]):
            b = ease_out((t - 0.7 - 0.2 * i) / 0.45)
            fl = S.font("Inter-Medium.otf", sizes["body" if i == 0 else "caption"])
            d.text((W / 2, yy), line, font=fl, fill=(S._hex("accent_gold") if i == 1 else S._hex("soft")) + (int(255 * b),), anchor="ma")
            yy += fl.size * 1.1 + 50
    return bg


FNS = {sid: (s_end if sid == "end" else s_live) for sid, _ in CUTS}
SCENES = [(sid, DUR[sid], FNS[sid]) for sid, _ in CUTS]

_CAPS = [
    (0.6, 2.1, "Picture an airport at night."), (2.3, 3.8, "Every plane is an AI agent."), (4.0, 5.8, "Fast. Capable. Ready to go."),
    (6.2, 7.5, "There's just one problem."), (7.8, 8.9, "No tower."),
    (9.1, 10.2, "Every pilot is flying"), (10.2, 11.4, "off their own flight plan."), (11.6, 12.4, "Two line up"), (12.4, 13.7, "for the same runway."),
    (13.9, 14.9, "One lands at a gate"), (14.9, 15.9, "that's already taken."), (16.1, 17.1, "One has been circling"), (17.1, 17.9, "for an hour,"),
    (18.0, 19.3, "and nobody knows."),
    (19.6, 20.9, "No pilot is the problem."), (21.0, 22.4, "Nobody can see the whole airport."),
    (22.6, 23.8, "Dandy is the tower."), (24.0, 24.9, "One live plan"), (25.0, 26.2, "that every agent checks"), (26.2, 27.2, "before it moves"),
    (27.3, 29.2, "and updates when it lands."),
    (29.7, 30.9, "Same planes."), (31.2, 32.8, "No near misses."),
    (33.6, 34.2, "Dandy."), (34.3, 35.2, "The planning tool"), (35.2, 36.3, "built for AI agents."),
]
CAPTIONS = _CAPS
if os.path.exists(VO):
    with open(VO) as _f:
        CAPTIONS = [tuple(x) for x in json.load(_f)["lines"]]
assert all(len(S.caption_lines(c[2])) == 1 for c in CAPTIONS), [c[2] for c in CAPTIONS if len(S.caption_lines(c[2])) > 1]


def qa_scenes(starts, durs, captions):
    el = S.text_el
    out = []
    for sid, _ in CUTS:
        if sid == "end":
            out.append(dict(id="end", type="end_card", duration=durs["end"], laid_out=[]))
            continue
        laid = []
        if sid == "open":
            laid.append(el("title", " ".join(TITLE), title_box(), role="headline", lines=TITLE, exit_at=C["title_out"] + 0.5))
        out.append(dict(id=sid, type="stage", duration=durs[sid], laid_out=laid + S.caption_els(captions, starts[sid], durs[sid])))
    return out


def events(starts, durs):
    c = C
    ev = [(0.3, "whoosh", dict(gain=0.26, dur=2.2), 0.6), (2.4, "tick", dict(gain=0.14), 0.4),
          (c["notower"] + 0.2, "whoosh", dict(gain=0.22, dur=1.2), 0.5), (c["notower"] + 1.6, "pop", dict(gain=0.26, f=180), 0.4)]
    ev += [(c["chaos"] + 0.3 + 0.2 * i, "pop", dict(gain=0.2, f=500 + 60 * i), -0.6 + 0.3 * i) for i in range(5)]
    ev += [(c["roll"], "whoosh", dict(gain=0.32, dur=1.4), -0.6), (c["roll"], "whoosh", dict(gain=0.32, dur=1.4), 0.6),
           (c["stop"] - 0.1, "zip", dict(gain=0.2), 0.0), (c["stop"], "pop", dict(gain=0.42, f=120), 0.0), (c["stop"] + 0.08, "tick", dict(gain=0.3), 0.0),
           (c["gate_stop"], "pop", dict(gain=0.36, f=140), 0.2), (c["gate_stop"] + 0.05, "tick", dict(gain=0.26), 0.2),
           (c["circle_mark"] - 0.8, "whoosh", dict(gain=0.2, dur=2.0), -0.3), (c["circle_mark"], "pop", dict(gain=0.3, f=200), -0.3)]
    ev += [(c["whole"] + 1.2 + 0.18 * i, "tick", dict(gain=0.24), -0.5 + 0.5 * i) for i in range(3)]
    ev += [(c["rise"], "whoosh", dict(gain=0.34, dur=1.0), 0.4), (c["rise"] + 0.6, "chime", dict(gain=0.32, f0=784), 0.4),
           (c["sweep"], "zip", dict(gain=0.24), 0.3)]
    ev += [(r, "pop", dict(gain=0.24, f=660 + 70 * i), 0.0) for i, r in enumerate(c["reveal"])]
    ev += [(c["go_p2"], "whoosh", dict(gain=0.4, dur=3.0), 0.5), (c["go_p6"] + 3.4, "whoosh", dict(gain=0.3, dur=1.6), -0.5),
           (c["park_p4"], "chime", dict(gain=0.24, f0=988), 0.1), (c["land_p6"], "chime", dict(gain=0.24, f0=1175), -0.2),
           (c["resolve"] + 0.2, "chime", dict(gain=0.22, f0=659), 0.0), (c["park_p3"], "chime", dict(gain=0.2, f0=880), 0.2),
           (c["end"] + 0.2, "chime", dict(gain=0.3, f0=660), 0.0)]
    return ev


SPEC = dict(video_dir=VIDEO, slug="22-control-tower", look_tag="airport", look="airport at night", end_card="without Dandy Man", scenes=SCENES,
            captions=CAPTIONS, qa_scenes=qa_scenes, events=events, still_s=STILL, voiceover=VO)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--final", action="store_true")
    a = ap.parse_args()
    sys.exit(0 if S.render_video(SPEC, a.preview, a.stills, a.final) else 1)
