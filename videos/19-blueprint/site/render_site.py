"""Video 19, The Blueprint: every crew builds from its own copy of the plan. Vertical 1080x1920.

Usage:  python3 videos/19-blueprint/site/render_site.py [--preview] [--stills] [--final]

A building going up at dusk, drawn as a tall cutaway: three floors, a crew on each, and on every floor an easel
holding that crew's own paper blueprint. Monday the framers slide a wall over on the second floor; nobody tells
the plumber on the first, who keeps running his riser up to where the wall used to be. By Friday the pipe punches
straight through the new kitchen island and sprays. The three paper copies, laid side by side, each put the wall
somewhere else. Then the crews turn into agent windows, still each on their own copy, until the copies fly up and
merge into one live blueprint (the only purple in the film): beams reach every agent, the wall moves again, and
every floor follows at once.

Metaphor video: its own look, no Dandy Man, Dandy named at the turn, end card without him. Built on
render/stage.py for captions, sound, the finish pass and the render loop. Timed to Charlie's read (voiceover/site.json, Nov 29); the draft captions stay below as a fallback.
"""
import argparse
import functools
import json
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO = os.path.abspath(os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(VIDEO, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "render"))
import stage as S  # noqa: E402
from stage import clamp, ease_out, smooth, lerp, mix, spring  # noqa: E402

W, H = S.W, S.H
VO = os.path.join(VIDEO, "voiceover", "site.json")
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
INK = (30, 28, 34)
DANDY, DANDY_HI = S.PURPLE, S.PURPLE_HI
WARN = S.WARN


@functools.lru_cache(None)
def inter(size, weight="Bold"):
    return S.font(f"Inter-{weight}.otf", size)


# ---------------------------------------------------------------- drawing helpers (drawn at k times size, then shrunk)
class D:
    def __init__(self, im, k):
        self.im, self.d, self.k = im, ImageDraw.Draw(im, "RGBA"), k

    def _s(self, pts):
        return [v * self.k for p in pts for v in p]

    def ell(self, cx, cy, rx, ry=None, fill=None, outline=None, width=0):
        ry = rx if ry is None else ry
        self.d.ellipse(self._s([(cx - rx, cy - ry), (cx + rx, cy + ry)]), fill=fill, outline=outline, width=int(width * self.k))

    def rect(self, x0, y0, x1, y1, fill=None, r=0, outline=None, width=0):
        self.d.rounded_rectangle(self._s([(x0, y0), (x1, y1)]), radius=r * self.k, fill=fill, outline=outline, width=int(width * self.k))

    def poly(self, pts, fill):
        self.d.polygon(self._s(pts), fill=fill)

    def line(self, pts, fill, width):
        self.d.line(self._s(pts), fill=fill, width=max(1, int(width * self.k)), joint="curve")

    def pie(self, cx, cy, r, a0, a1, fill):
        self.d.pieslice(self._s([(cx - r, cy - r), (cx + r, cy + r)]), a0, a1, fill=fill)


def sprite(w, h, fn, k=3):
    im = Image.new("RGBA", (int(w * k), int(h * k)), (0, 0, 0, 0))
    fn(D(im, k))
    return im.resize((int(w), int(h)), Image.LANCZOS)


def put(img, spr, x, y, scale=1.0, rot=0.0, alpha=1.0, anchor="mid", flip=False):
    if alpha <= 0.01 or scale <= 0.01:
        return
    if flip:
        spr = spr.transpose(Image.FLIP_LEFT_RIGHT)
    if abs(scale - 1) > 0.01:
        spr = spr.resize((max(1, int(spr.width * scale)), max(1, int(spr.height * scale))), Image.BILINEAR)
    if abs(rot) > 0.3:
        spr = spr.rotate(rot, Image.BILINEAR, expand=True)
    if alpha < 0.99:
        spr = spr.copy()
        spr.putalpha(spr.split()[3].point(lambda v: int(v * alpha)))
    ox = int(x - spr.width / 2)
    oy = int(y - spr.height) if anchor == "foot" else int(y - spr.height / 2)
    if ox >= img.width or oy >= img.height or ox + spr.width <= 0 or oy + spr.height <= 0:
        return
    img.alpha_composite(spr, (max(ox, 0), max(oy, 0)), (max(-ox, 0), max(-oy, 0)))


# ---------------------------------------------------------------- the site's fixed layout (a 1296x2304 panel; the wide shot shows all of it)
PW, PH = 1296, 2304
ZW = W / PW                          # wide-shot zoom: panel to screen
ROOF = (672, 690)                    # roof slab
FLOOR = {3: (690, 1010), 2: (1028, 1348), 1: (1366, 1686)}   # interior top, floor line
SLABS = [(1010, 1028), (1348, 1366), (1686, 1710)]
GROUND = 1710
BX0, BX1 = 160, 1136                 # outer face of the columns
IX0, IX1 = 184, 1112                 # interior
EASEL_X = 1030
SHEET_W, SHEET_H = 150, 110
WALL_OLD, WALL_NEW, WALL_LIVE = 600, 780, 900
JBOX_EARLY = 695                     # the electricians' own guess at the wall
ISLAND = (520, 700, 1268)            # x0, x1, top
PIPE_Y = 1650                        # the main along the first floor


def u_of(x):
    return (x - IX0) / (IX1 - IX0)


U_OLD, U_NEW, U_LIVE, U_ELEC = u_of(WALL_OLD), u_of(WALL_NEW), u_of(WALL_LIVE), u_of(JBOX_EARLY)


def sky_col(y):
    stops = [(0, (22, 40, 82)), (300, (52, 88, 138)), (520, (196, 138, 112)), (690, (250, 178, 104))]
    for (ya, ca), (yb, cb) in zip(stops, stops[1:]):
        if y <= yb:
            return mix(ca, cb, smooth((y - ya) / (yb - ya)))
    return stops[-1][1]


@functools.lru_cache(None)
def shell():
    """Everything that never moves: sky, city, crane, scaffold, the concrete frame, back walls, kitchen, earth."""
    im = Image.new("RGBA", (PW, PH), (0, 0, 0, 255))
    g = np.array([sky_col(y) for y in range(PH)], np.float32)[:, None, :] * np.ones((1, PW, 1), np.float32)
    im.paste(Image.fromarray(g.astype(np.uint8)).convert("RGBA"))
    S.put_sprite(im, S._radial(700, (255, 200, 120), 1.6, 150), 330, 640, scale=1.0)

    def draw(d):
        d.ell(330, 640, 74, fill=(255, 222, 150))                               # the low sun
        rnd = random.Random(11)
        for _ in range(7):                                                       # clouds
            cx, cy = rnd.uniform(0, PW), rnd.uniform(380, 560)
            d.ell(cx, cy, rnd.uniform(90, 180), rnd.uniform(12, 22), fill=(250, 196, 160, 90))
        x = -20
        while x < PW:                                                            # the city behind
            w_, h_ = rnd.uniform(50, 120), rnd.uniform(40, 210)
            d.rect(x, 700 - h_, x + w_, 720, fill=(46, 58, 86))
            for wy in range(int(700 - h_ + 14), 690, 26):
                for wx in range(int(x + 10), int(x + w_ - 10), 22):
                    if rnd.random() < 0.18:
                        d.rect(wx, wy, wx + 8, wy + 10, fill=(255, 214, 140, 200))
            x += w_ + rnd.uniform(4, 16)
        # crane: mast, jib, counter-jib, cab, cable and a hanging beam
        cy0 = 150
        d.rect(70, cy0, 112, GROUND, fill=(232, 168, 40))
        for y in range(cy0, GROUND, 42):
            d.line([(72, y), (110, y + 42)], fill=(160, 110, 24), width=4)
            d.line([(110, y), (72, y + 42)], fill=(160, 110, 24), width=4)
        d.rect(-10, cy0 - 26, PW + 10, cy0, fill=(232, 168, 40))
        for x in range(0, PW, 44):
            d.line([(x, cy0 - 24), (x + 44, cy0 - 2)], fill=(160, 110, 24), width=3)
        d.rect(-10, cy0 - 6, 50, cy0 + 40, fill=(96, 100, 110))
        d.rect(112, cy0, 176, cy0 + 56, fill=(244, 184, 60), r=6)
        d.rect(124, cy0 + 10, 166, cy0 + 34, fill=(150, 200, 230), r=3)
        d.line([(1200, cy0), (1200, 470)], fill=(60, 56, 60), width=3)
        d.rect(1186, 470, 1214, 490, fill=(60, 56, 60), r=3)
        d.rect(1140, 492, 1262, 512, fill=(170, 80, 60), r=2)
        # scaffold on the right
        for sx in (1166, 1256):
            d.rect(sx - 5, ROOF[0] - 40, sx + 5, GROUND, fill=(150, 156, 166))
        for y in (ROOF[0] - 20,) + tuple(f[1] for f in FLOOR.values()):
            d.rect(1150, y - 10, 1276, y, fill=(176, 130, 80))
        for (ya, yb) in ((ROOF[0], 1010), (1028, 1348), (1366, 1686)):
            d.line([(1166, yb), (1256, ya)], fill=(130, 136, 146), width=5)
        # earth, footings, the ground outside, materials
        d.rect(-10, GROUND, PW + 10, PH, fill=(96, 68, 46))
        for y in range(GROUND + 30, PH, 60):
            d.rect(-10, y, PW + 10, y + 3, fill=(84, 58, 40))
        for fx in (BX0, BX1 - 24):
            d.rect(fx - 30, GROUND, fx + 54, GROUND + 90, fill=(150, 148, 150))
        d.rect(-10, GROUND - 8, PW + 10, GROUND + 4, fill=(120, 90, 62))
        for i in range(5):                                                       # lumber
            d.rect(1150 + i * 4, GROUND - 22 - i * 14, 1290, GROUND - 10 - i * 14, fill=(214, 172, 116), outline=(170, 128, 80), width=2)
        for i in range(4):                                                       # pipe stack
            for j in range(4 - i):
                d.ell(18 + j * 22 + i * 11, GROUND - 14 - i * 19, 11, fill=(190, 110, 62), outline=(130, 70, 40), width=2)
        # the building: back walls first, then the concrete frame on top
        for n, (y0, y1) in FLOOR.items():
            d.rect(IX0, y0, IX1, y1, fill=(132, 104, 82))
            for x in range(IX0 + 20, IX1, 64):                                  # studs
                d.rect(x, y0, x + 14, y1, fill=(204, 168, 116))
                d.rect(x + 11, y0, x + 14, y1, fill=(170, 136, 92))
            d.rect(IX0, y0, IX1, y0 + 14, fill=(196, 160, 110))
            d.rect(IX0, y1 - 14, IX1, y1, fill=(196, 160, 110))
            d.rect(IX0, y0 + (y1 - y0) * 0.45, IX1, y0 + (y1 - y0) * 0.45 + 10, fill=(190, 154, 104))
            for px0 in (IX0 + 340, IX0 + 660) if n != 2 else (IX0 + 660,):      # some sheathing
                d.rect(px0, y0 + 14, px0 + 190, y1 - 14, fill=(214, 184, 134, 230))
                d.line([(px0 + 6, y0 + 40), (px0 + 184, y1 - 40)], fill=(196, 164, 116), width=3)
        y0, y1 = FLOOR[2]                                                        # second floor: the kitchen wall is finished
        d.rect(IX0, y0 + 14, 452, y1 - 14, fill=(232, 226, 212))
        d.rect(200, y1 - 150, 440, y1, fill=(244, 240, 232), r=4)               # lower cabinets
        for x in range(200, 440, 80):
            d.rect(x + 8, y1 - 124, x + 72, y1 - 10, fill=(232, 226, 214), r=4, outline=(200, 194, 182), width=2)
            d.rect(x + 34, y1 - 70, x + 46, y1 - 64, fill=(120, 120, 126), r=2)
        d.rect(194, y1 - 160, 446, y1 - 146, fill=(70, 74, 82), r=3)            # counter top
        d.rect(200, y0 + 40, 440, y0 + 130, fill=(244, 240, 232), r=4)          # upper cabinets
        for x in range(200, 440, 80):
            d.rect(x + 8, y0 + 48, x + 72, y0 + 122, fill=(232, 226, 214), r=4, outline=(200, 194, 182), width=2)
        for n, (y0, y1) in FLOOR.items():                                        # work lights
            d.line([(640, y0 + 14), (640, y0 + 64)], fill=(40, 40, 44), width=3)
            d.ell(640, y0 + 74, 12, fill=(255, 240, 200))
        d.rect(BX0, ROOF[0], BX0 + 24, GROUND, fill=(162, 162, 168))            # columns
        d.rect(BX1 - 24, ROOF[0], BX1, GROUND, fill=(162, 162, 168))
        d.rect(BX0 + 18, ROOF[0], BX0 + 24, GROUND, fill=(132, 132, 140))
        d.rect(BX1 - 24, ROOF[0], BX1 - 18, GROUND, fill=(132, 132, 140))
        for ya, yb in [ROOF] + SLABS:                                            # slabs
            d.rect(BX0 - 10, ya, BX1 + 10, yb, fill=(178, 176, 178))
            d.rect(BX0 - 10, yb - 5, BX1 + 10, yb, fill=(140, 138, 142))
        for x in range(BX0 + 20, BX1 - 10, 44):                                  # rebar on the open roof
            d.line([(x, ROOF[0] + 2), (x + 3, ROOF[0] - 34)], fill=(150, 90, 62), width=4)
    layer = sprite(PW, PH, draw, 2)
    im.alpha_composite(layer)
    for n, (y0, y1) in FLOOR.items():                                            # warm light from each work lamp
        S.put_sprite(im, S._radial(900, (255, 206, 140), 2.2, 70), 640, y0 + 90, scale=1.0)
    return im


# ---------------------------------------------------------------- blueprints
BLUE = dict(bg=(28, 76, 146), grid=(52, 104, 176), line=(236, 244, 255), soft=(170, 200, 240))
LIVE = dict(bg=(54, 22, 110), grid=(82, 46, 150), line=(244, 238, 255), soft=(190, 170, 240))


@functools.lru_cache(None)
def sheet(w, h, u_q, pipe_q=None, live=False, strip=False):
    """A blueprint of the second floor. u_q: the partition wall's position (thousandths). pipe_q: the plumber's X."""
    c = LIVE if live else BLUE
    u = u_q / 1000

    def draw(d):
        d.rect(0, 0, w, h, fill=c["bg"], r=max(3, w * 0.015))
        step = max(8, w / 26)
        for i in range(1, int(w / step) + 1):
            d.line([(i * step, 0), (i * step, h)], fill=c["grid"], width=max(1, w / 500))
        for i in range(1, int(h / step) + 1):
            d.line([(0, i * step), (w, i * step)], fill=c["grid"], width=max(1, w / 500))
        m = w * 0.04
        d.rect(m * 0.5, m * 0.5, w - m * 0.5, h - m * 0.5, outline=c["soft"], width=max(1, w / 300))
        ph = h * (0.74 if strip else 1.0)
        px0, py0, px1, py1 = w * 0.06, ph * 0.12, w * 0.76, ph * 0.88
        lw = max(2, w * 0.012)
        d.rect(px0, py0, px1, py1, outline=c["line"], width=lw)
        d.rect(px0 + lw, py0 + lw, px0 + (px1 - px0) * 0.28, py0 + (py1 - py0) * 0.2, fill=c["soft"] + (120,))   # cabinets
        ix0, ix1 = px0 + (px1 - px0) * u_of(ISLAND[0]), px0 + (px1 - px0) * u_of(ISLAND[1])
        d.rect(ix0, py0 + (py1 - py0) * 0.42, ix1, py0 + (py1 - py0) * 0.62, outline=c["soft"], width=max(1, lw * 0.6))
        wx = px0 + (px1 - px0) * u
        d.rect(wx - lw * 0.9, py0, wx + lw * 0.9, py0 + (py1 - py0) * 0.74, fill=c["line"])            # the wall, with a door gap
        d.line([(wx, py1 - (py1 - py0) * 0.02), (wx + (py1 - py0) * 0.22, py1 - (py1 - py0) * 0.24)], fill=c["soft"], width=max(1, lw * 0.5))
        if pipe_q is not None:
            px = px0 + (px1 - px0) * pipe_q / 1000
            py = py0 + (py1 - py0) * 0.52
            r = max(4, w * 0.022)
            d.line([(px - r, py - r), (px + r, py + r)], fill=(255, 120, 110), width=max(2, lw * 0.8))
            d.line([(px - r, py + r), (px + r, py - r)], fill=(255, 120, 110), width=max(2, lw * 0.8))
        tx0 = w * 0.8                                                            # title block
        d.rect(tx0, py0, w - m, py1, outline=c["soft"], width=max(1, lw * 0.5))
        for i in range(5):
            yy = py0 + (py1 - py0) * (0.14 + i * 0.17)
            d.line([(tx0 + w * 0.02, yy), (tx0 + w * (0.1 if i % 2 else 0.13), yy)], fill=c["soft"], width=max(1, lw * 0.6))
        if strip:
            d.line([(m, ph + h * 0.01), (w - m, ph + h * 0.01)], fill=c["soft"], width=max(1, lw * 0.4))
    return sprite(w, h, draw, 3 if w < 400 else 2)


def sheet_at(w, h, u, pipe_u=None, live=False, strip=False):
    return sheet(int(w), int(h), int(round(u * 1000)), None if pipe_u is None else int(round(pipe_u * 1000)), live, strip)


def easel(img, n, sh, alpha=1.0, pop=0.0, shine=-1.0):
    """The A-frame on floor n, with sheet sprite sh on it (sh None: an empty easel)."""
    y1 = FLOOR[n][1]
    cy = y1 - 175
    d = ImageDraw.Draw(img, "RGBA")
    for dx in (-52, 52):
        d.line((EASEL_X + dx * 0.7, cy, EASEL_X + dx, y1 - 2), fill=(150, 108, 66), width=8)
    d.line((EASEL_X, cy - 50, EASEL_X + 6, y1 - 2), fill=(130, 92, 56), width=7)
    d.rectangle((EASEL_X - 66, cy + SHEET_H / 2 - 4, EASEL_X + 66, cy + SHEET_H / 2 + 6), fill=(150, 108, 66))
    if sh is not None:
        put(img, sh, EASEL_X, cy, scale=1 + 0.08 * pop, alpha=alpha)
        if 0 <= shine <= 1:     # a glint across the paper
            g = Image.new("RGBA", (SHEET_W, SHEET_H), (0, 0, 0, 0))
            gx = -60 + shine * (SHEET_W + 120)
            ImageDraw.Draw(g).polygon([(gx, 0), (gx + 40, 0), (gx - 10, SHEET_H), (gx - 50, SHEET_H)], fill=(255, 255, 255, 120))
            put(img, g, EASEL_X, cy)


def easel_xy(n):
    return EASEL_X, FLOOR[n][1] - 175


# ---------------------------------------------------------------- workers
SKIN = [(236, 192, 156), (198, 142, 104), (150, 100, 72), (226, 176, 138)]
HATS = dict(elec=(250, 204, 40), framer=(246, 246, 240), framer2=(240, 128, 40), plumb=(70, 132, 214))


@functools.lru_cache(None)
def worker(hat, skin, fa, ba, step=0, tool=None, eyes="dot"):
    """A crew member in a hard hat and vest, facing right, feet at the bottom middle.
    fa, ba: front and back arm angles in degrees from straight down (positive swings forward)."""
    def arm(d, sx, sy, a, colour):
        r = math.radians(a)
        ex, ey = sx + math.sin(r) * 30, sy + math.cos(r) * 30
        hx, hy = ex + math.sin(r) * 28, ey + math.cos(r) * 28
        d.line([(sx, sy), (ex, ey), (hx, hy)], fill=colour, width=14)
        d.ell(hx, hy, 8, fill=SKIN[skin])
        return hx, hy, r

    def draw(d):
        shirt, pants = (84, 104, 136), (52, 66, 98)
        arm(d, 82, 96, ba, mix(shirt, (0, 0, 0), 0.2))
        d.rect(74 - step, 150, 90 - step, 210, fill=pants, r=4)                 # legs
        d.rect(92 + step, 150, 108 + step, 210, fill=mix(pants, (0, 0, 0), 0.15), r=4)
        d.rect(68 - step, 204, 92 - step, 218, fill=(76, 54, 38), r=5)
        d.rect(90 + step, 204, 116 + step, 218, fill=(76, 54, 38), r=5)
        d.rect(66, 84, 116, 158, fill=shirt, r=14)                              # torso and vest
        d.rect(68, 90, 86, 152, fill=(206, 232, 64), r=6)
        d.rect(96, 90, 114, 152, fill=(206, 232, 64), r=6)
        d.rect(68, 128, 114, 135, fill=(236, 236, 236))
        d.rect(84, 70, 98, 86, fill=SKIN[skin])                                 # neck, head
        d.ell(92, 60, 22, fill=SKIN[skin])
        if eyes == "big":
            for ex in (91, 104):
                d.ell(ex, 58, 6, fill=(255, 255, 255))
                d.ell(ex + 1, 58, 3, fill=INK)
            d.ell(100, 72, 4, 5, fill=INK)
        else:
            for ex in (93, 104):
                d.ell(ex, 59, 2.6, fill=INK)
            d.line([(96, 70), (104, 69)], fill=INK, width=2)
        d.pie(92, 56, 26, 180, 360, hat)                                         # hard hat
        d.rect(64, 52, 126, 60, fill=mix(hat, (0, 0, 0), 0.12), r=3)
        d.rect(89, 31, 95, 54, fill=mix(hat, (255, 255, 255), 0.3), r=2)
        hx, hy, r = arm(d, 100, 96, fa, shirt)
        if tool == "hammer":
            ux, uy = math.cos(r), -math.sin(r)       # along the forearm's normal
            tx, ty = hx + math.sin(r) * 30, hy + math.cos(r) * 30
            d.line([(hx, hy), (tx, ty)], fill=(150, 104, 60), width=7)
            d.line([(tx - ux * 14, ty - uy * 14), (tx + ux * 14, ty + uy * 14)], fill=(110, 116, 126), width=12)
        elif tool == "wrench":
            tx, ty = hx + math.sin(r) * 34, hy + math.cos(r) * 34
            d.line([(hx, hy), (tx, ty)], fill=(150, 156, 166), width=8)
            d.ell(tx, ty, 9, fill=(150, 156, 166))
    return sprite(180, 222, draw)


def q(a, s=6):
    return int(round(a / s) * s)


def draw_worker(img, w, tg):
    """w: dict(n, x, kind, pose, face, alpha, eyes, phase)."""
    ph = tg * 7 + w.get("phase", 0)
    pose = w["pose"]
    step = 0
    tool = dict(framer="hammer", framer2="hammer", plumb="wrench").get(w["kind"])
    if pose == "work":
        fa, ba = 96 + 40 * math.sin(ph), 18
    elif pose == "reach":
        fa, ba = 160 + 14 * math.sin(ph), 150 - 14 * math.sin(ph)
    elif pose == "push":
        fa, ba = 84, 80
        step = int(5 * math.sin(tg * 14))
        tool = None
    elif pose == "wrench":
        fa, ba = 70 + 22 * math.sin(ph * 0.8), 30
    else:
        fa, ba = 12, -8
    hat = HATS[w["kind"]]
    spr = worker(hat, w.get("skin", 0), q(fa), q(ba), step, tool, w.get("eyes", "dot"))
    y1 = FLOOR[w["n"]][1]
    put(img, spr, w["x"], y1 + 2, anchor="foot", alpha=w.get("alpha", 1.0), flip=w.get("face", 1) < 0)


def exclaim(img, x, y, p, mark="!"):
    if p <= 0:
        return
    s = spring(p)
    d = ImageDraw.Draw(img, "RGBA")
    r = 30 * s
    d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 236, 120, int(255 * min(1, p * 3))), outline=INK, width=4)
    d.text((x, y + 2), mark, font=inter(max(8, int(44 * s)), "Black"), fill=INK, anchor="mm")


# ---------------------------------------------------------------- the moving parts of the building
def partition(img, x, moving=0.0):
    """The second-floor stud wall, faced with drywall."""
    y0, y1 = FLOOR[2]
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle((x - 22, y0 + 14, x + 22, y1), fill=(226, 220, 206))
    d.rectangle((x + 14, y0 + 14, x + 22, y1), fill=(196, 190, 176))
    d.rectangle((x - 22, y0 + 14, x + 22, y0 + 24), fill=(196, 160, 110))
    d.rectangle((x - 22, y1 - 10, x + 22, y1), fill=(196, 160, 110))
    for k in range(3):
        d.line((x - 10 + k * 10, y0 + 80, x - 10 + k * 10, y0 + 82), fill=(180, 174, 160), width=2)
    if moving > 0.05:
        for i in range(5):
            yy = y0 + 60 + i * 52
            d.line((x - 40 - 70 * moving, yy, x - 30, yy), fill=(255, 255, 255, int(160 * moving)), width=4)


def island(img, cracked=0.0):
    x0, x1, top = ISLAND
    y1 = FLOOR[2][1]
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle((x0, top + 14, x1, y1), fill=(92, 122, 150))
    for x in range(x0 + 10, x1 - 10, 56):
        d.rectangle((x, top + 26, x + 46, y1 - 10), outline=(70, 98, 126), width=3)
    d.rectangle((x0 - 8, top, x1 + 8, top + 16), fill=(236, 232, 224))
    if cracked > 0:
        cx = WALL_OLD
        rnd = random.Random(5)
        for k in range(6):
            a = rnd.uniform(-math.pi, 0) if k < 3 else rnd.uniform(0, math.pi)
            ln = 30 + 50 * cracked * rnd.random()
            d.line((cx, top + 8, cx + math.cos(a) * ln, top + 8 + abs(math.sin(a)) * ln * 0.5), fill=INK, width=3)


def plumbing(img, main_to, riser_x=None, riser_top=None, cap=False):
    """The copper main along the first floor, optionally with a riser going up from riser_x to riser_top."""
    d = ImageDraw.Draw(img, "RGBA")
    cu, cu_d = (204, 116, 62), (150, 80, 42)
    d.rectangle((IX0, PIPE_Y - 8, main_to, PIPE_Y + 8), fill=cu)
    d.rectangle((IX0, PIPE_Y + 4, main_to, PIPE_Y + 8), fill=cu_d)
    for x in range(IX0 + 60, int(main_to) - 10, 120):
        d.rectangle((x, PIPE_Y - 12, x + 12, PIPE_Y + 12), fill=cu_d)
    if cap:
        d.rounded_rectangle((main_to - 4, PIPE_Y - 12, main_to + 12, PIPE_Y + 12), radius=4, fill=(120, 124, 132))
    if riser_x is not None and riser_top is not None and riser_top < PIPE_Y:
        d.rounded_rectangle((riser_x - 12, PIPE_Y - 12, riser_x + 12, PIPE_Y + 12), radius=6, fill=cu_d)
        d.rectangle((riser_x - 8, riser_top, riser_x + 8, PIPE_Y), fill=cu)
        d.rectangle((riser_x + 3, riser_top, riser_x + 8, PIPE_Y), fill=cu_d)


def wiring(img, box_x):
    y0, y1 = FLOOR[3]
    d = ImageDraw.Draw(img, "RGBA")
    d.line((IX0, y0 + 30, box_x, y0 + 30), fill=(40, 40, 44), width=6)
    d.line((box_x, y0 + 30, box_x, y0 + 150), fill=(40, 40, 44), width=6)
    d.rounded_rectangle((box_x - 22, y0 + 150, box_x + 22, y0 + 204), radius=4, fill=(150, 154, 162), outline=(90, 94, 100), width=3)
    d.line((box_x, y0 + 204, box_x, y1), fill=(110, 116, 126), width=8)       # conduit down into the wall below


def spray(img, tg, t0):
    """Water from the burst riser, falling back into the kitchen."""
    if tg < t0:
        return
    d = ImageDraw.Draw(img, "RGBA")
    top = ISLAND[2] - 76
    rnd = random.Random(2)
    for i in range(70):
        vx, vy, off = rnd.uniform(-220, 220), rnd.uniform(380, 560), rnd.uniform(0, 0.8)
        if tg - t0 < off:
            continue
        age = (tg - t0 - off) % 0.8
        x = WALL_OLD + vx * age
        y = top - vy * age + 0.5 * 1500 * age * age
        a = int(220 * (1 - age / 0.8))
        r = 5 + 3 * rnd.random()
        d.ellipse((x - r, y - r * 1.4, x + r, y + r * 1.4), fill=(186, 222, 255, a))
    S.put_sprite(img, S._radial(200, (200, 230, 255), 2.0, 90), WALL_OLD, top - 40, scale=1.0, alpha=min(1, (tg - t0) / 0.3))


def debris(img, tg, t0, x, y):
    p = (tg - t0) / 0.7
    if not 0 < p < 1:
        return
    d = ImageDraw.Draw(img, "RGBA")
    rnd = random.Random(int(x + y))
    for _ in range(14):
        vx, vy = rnd.uniform(-260, 260), rnd.uniform(200, 420)
        t = p * 0.7
        px, py = x + vx * t, y - vy * t + 0.5 * 1400 * t * t
        r = rnd.uniform(4, 9)
        d.rectangle((px - r, py - r, px + r, py + r), fill=(170, 168, 170, int(255 * (1 - p))))


def notes(img, x, y, tg, t0):
    """Whistling: music notes drifting up from the plumber."""
    if tg < t0:
        return
    d = ImageDraw.Draw(img, "RGBA")
    for k in range(3):
        age = (tg - t0 + k * 0.5) % 1.5
        a = int(255 * min(1, age * 4) * (1 - age / 1.5))
        nx, ny = x + 30 * math.sin(age * 4 + k) + k * 18, y - age * 90
        d.ellipse((nx - 9, ny - 6, nx + 7, ny + 6), fill=(255, 250, 236, a))
        d.line((nx + 6, ny, nx + 6, ny - 34), fill=(255, 250, 236, a), width=4)
        d.line((nx + 6, ny - 34, nx + 18, ny - 26), fill=(255, 250, 236, a), width=4)


# ---------------------------------------------------------------- agent windows
CODE_COL = [(96, 212, 204), (240, 164, 86), (146, 222, 122), (206, 212, 226)]
WIN_W, WIN_H = 290, 186


@functools.lru_cache(None)
def window_base(linked=False):
    def draw(d):
        d.rect(0, 0, WIN_W, WIN_H, fill=(18, 22, 32), r=14, outline=(DANDY_HI if linked else (70, 78, 96)), width=4 if linked else 3)
        d.rect(3, 3, WIN_W - 3, 32, fill=(36, 42, 58), r=12)
        for i, c in enumerate(((240, 96, 86), (240, 190, 70), (96, 200, 112))):
            d.ell(20 + i * 20, 18, 6, fill=c)
        sx, sy = WIN_W - 24, 18                                                  # the agent's spark
        d.poly([(sx, sy - 10), (sx + 3, sy - 3), (sx + 10, sy), (sx + 3, sy + 3), (sx, sy + 10), (sx - 3, sy + 3), (sx - 10, sy), (sx - 3, sy - 3)],
               fill=(150, 232, 255))
    return sprite(WIN_W, WIN_H, draw)


def agent_window(img, cx, cy, tg, seed, alpha=1.0, scale=1.0, linked=False, check=0.0):
    if alpha <= 0.01:
        return
    win = window_base(linked).copy()
    d = ImageDraw.Draw(win, "RGBA")
    rows = 7
    written = tg * 9 + seed * 3
    scroll = max(0, int(written) - rows)
    for i in range(scroll, int(written) + 1):
        r = random.Random(i * 31 + seed)
        ind, ww = r.choice((0, 0, 18, 36)), r.uniform(60, 190)
        frac = 1.0 if i < int(written) else written - int(written)
        yy = 44 + (i - scroll) * 19
        if yy > WIN_H - 18:
            break
        d.rounded_rectangle((16 + ind, yy, 16 + ind + ww * frac, yy + 9), radius=3, fill=r.choice(CODE_COL))
    put(img, win, cx, cy, scale=scale, alpha=alpha)
    if check > 0:
        s = spring(check)
        bx, by = cx + WIN_W / 2 * scale - 6, cy - WIN_H / 2 * scale + 6
        dd = ImageDraw.Draw(img, "RGBA")
        r = 26 * s
        dd.ellipse((bx - r, by - r, bx + r, by + r), fill=(40, 172, 100), outline=(230, 255, 240), width=3)
        dd.line([(bx - 12 * s, by), (bx - 3 * s, by + 10 * s), (bx + 13 * s, by - 10 * s)], fill=(255, 255, 255), width=max(2, int(6 * s)), joint="curve")


AGENT_X = {3: 430, 2: 420, 1: 600}


def agent_xy(n):
    return AGENT_X[n], FLOOR[n][1] - 150


def sparkle(img, x, y, p, col=(220, 244, 255)):
    if not 0 < p < 1:
        return
    d = ImageDraw.Draw(img, "RGBA")
    for k in range(10):
        a = k * math.pi / 5
        r0, r1 = 40 + 90 * p, 60 + 130 * p
        d.line((x + math.cos(a) * r0, y + math.sin(a) * r0, x + math.cos(a) * r1, y + math.sin(a) * r1), fill=col + (int(255 * (1 - p)),), width=5)


# ---------------------------------------------------------------- camera
def cam(panel, zoom, cx, cy, shake=0.0, tg=0.0):
    w, h = W / zoom, H / zoom
    cx += math.sin(tg * 63) * shake * 14
    cy += math.cos(tg * 71) * shake * 14
    x0 = clamp(cx - w / 2, 0, PW - w)
    y0 = clamp(cy - h / 2, 0, PH - h)
    return panel.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + w, y0 + h))


def wide(panel):
    return panel.resize((W, H), Image.BILINEAR)


def to_screen(x, y):
    """Panel to screen in the wide shot."""
    return x * ZW, y * ZW


# ---------------------------------------------------------------- timing, set to Charlie's read (voiceover/site.json, Nov 29)
T = dict(
    title_out=1.3, own_copy=4.7, glints=(5.9, 6.2, 6.5),                       # "its own copy of the blueprint"
    monday=7.6, push=8.75, push_end=9.5, sheet_update=9.6,                     # the wall moves on "moves a wall"
    tilt=9.85, tilt_end=10.45, whistle=10.4,                                   # down to the plumber on "nobody tells"
    friday=11.4, rise=12.2, slab=12.7, burst=13.2, spray=13.3, stare=13.75, puzzled=14.0,   # bursts on "through"
    plans=14.6, rings=17.1, guide=17.8,                                        # rings on "different plans"
    agents=18.5, morph=(19.3, 19.6, 19.9), own_version=22.9,                   # crews turn on "AI agents"
    live=25.0, lift=25.25, merge=26.0, label=26.3, beams=27.6, reads=28.3,     # "one live blueprint", "every agent reads"
    change=30.3, wall=30.6, update=30.9, checks=(31.5, 31.7, 31.9),            # "every change updates it"
    end=33.0, total=39.12,                                                     # music runs on under the end card
)
CUTS = [("site", 0.0), ("monday", T["monday"]), ("friday", T["friday"]), ("plans", T["plans"]), ("agents", T["agents"]),
        ("live", T["live"]), ("end", T["end"])]
START = {sid: at for sid, at in CUTS}
DUR = {sid: round((CUTS[i + 1][1] if i + 1 < len(CUTS) else T["total"]) - at, 3) for i, (sid, at) in enumerate(CUTS)}
STILL = 0.4

# draft captions: the script's narration at a steady read, one line per cue
DRAFT_CAPTIONS = [
    (0.5, 1.6, "Picture a job site."), (1.7, 2.9, "Every crew is fast."), (3.0, 4.2, "Every crew is good."),
    (4.3, 5.9, "And every crew has its own copy"), (5.9, 7.5, "of the blueprint."),
    (7.9, 9.6, "Monday, someone moves a wall."), (9.7, 11.2, "Nobody tells the plumber."),
    (11.5, 13.1, "By Friday, the pipes run straight"), (13.1, 14.8, "through the new kitchen."),
    (15.1, 16.6, "Nobody did bad work."), (16.7, 18.6, "They just built from different plans."),
    (18.9, 21.2, "That's a team of AI agents today."), (21.3, 22.9, "Fast, skilled, and each working"),
    (22.9, 25.4, "from its own version of the plan."),
    (25.7, 27.6, "Dandy is one live blueprint."), (27.7, 28.8, "Every agent reads it"), (28.8, 30.0, "before they build."),
    (30.1, 32.3, "Every change updates it for everyone."),
    (32.5, 33.6, "Dandy."), (33.7, 35.7, "The planning tool built for AI agents."),
]


# ---------------------------------------------------------------- the world at a moment
CREW = [
    dict(n=3, x=430, kind="elec", pose="reach", skin=1, phase=0.0),
    dict(n=2, x=360, kind="framer2", pose="work", skin=0, phase=1.3),
    dict(n=2, x=520, kind="framer", pose="work", skin=2, phase=0.4),
    dict(n=1, x=660, kind="plumb", pose="wrench", skin=3, phase=0.9, face=-1),
]


def world(tg, st):
    """st: wall, jbox, island, crack, riser_top, main_to, riser_x, cap, spray_t0, workers, sheets {n: (sprite, alpha, pop, shine)},
    windows {n: dict(alpha, scale, linked, check)}, fx (callables drawn last)."""
    img = shell().copy()
    wiring(img, st.get("jbox", JBOX_EARLY))
    if st.get("island", 0) > 0:
        island(img, st.get("crack", 0.0))
    plumbing(img, st.get("main_to", WALL_OLD), st.get("riser_x"), st.get("riser_top"), st.get("cap", False))
    partition(img, st.get("wall", WALL_OLD), st.get("wall_moving", 0.0))
    for n in (3, 2, 1):
        sh = st.get("sheets", {}).get(n)
        if sh is None:
            easel(img, n, None)
        else:
            easel(img, n, sh[0], *sh[1:])
    if st.get("spray_t0") is not None:
        spray(img, tg, st["spray_t0"])
    for w in st.get("workers", []):
        draw_worker(img, w, tg)
    for n, wv in st.get("windows", {}).items():
        x, y = agent_xy(n)
        agent_window(img, x, y, tg, n, **wv)
    for f in st.get("fx", []):
        f(img)
    return img


def early_sheets(fr_u=U_OLD, pops=None, shines=None):
    pops, shines = pops or {}, shines or {}
    return {3: (sheet_at(SHEET_W, SHEET_H, U_ELEC), 1.0, pops.get(3, 0), shines.get(3, -1)),
            2: (sheet_at(SHEET_W, SHEET_H, fr_u), 1.0, pops.get(2, 0), shines.get(2, -1)),
            1: (sheet_at(SHEET_W, SHEET_H, U_OLD, U_OLD), 1.0, pops.get(1, 0), shines.get(1, -1))}


def blip(tg, at, dur=0.5):
    """0 -> 1 -> 0 over dur seconds from at."""
    p = (tg - at) / dur
    return math.sin(clamp(p) * math.pi) if 0 < p < 1 else 0.0


# ---------------------------------------------------------------- scenes
def headline(img, lines, y, size, alpha=1.0):
    d = ImageDraw.Draw(img, "RGBA")
    f = inter(size, "Black")
    b = headline_box(lines, y, size)
    d.rounded_rectangle((b[0] - 30, b[1] - 24, b[2] + 30, b[3] + 20), radius=28, fill=(18, 24, 40, int(205 * alpha)))
    for i, line in enumerate(lines):
        d.text((W / 2, y + i * size * 1.15 + size * 0.55), line, font=f, fill=(255, 250, 240, int(255 * alpha)), anchor="mm")


def headline_box(lines, y, size):
    f = inter(size, "Black")
    w = max(f.getlength(line) for line in lines) + size * 0.2
    return (W / 2 - w / 2, y - size * 0.05, W / 2 + w / 2, y + len(lines) * size * 1.15)


TITLE = ["Three crews.", "Three blueprints."]
TITLE_Y, TITLE_SIZE = 300, 92


def s_site(t, dur, tg):
    p = smooth(tg / T["monday"])
    shines = {n: clamp((tg - at) / 0.5) if tg >= at else -1 for n, at in zip((3, 2, 1), T["glints"])}
    pops = {n: blip(tg, at, 0.4) for n, at in zip((3, 2, 1), T["glints"])}
    st = dict(wall=WALL_OLD, riser_x=WALL_OLD, riser_top=lerp(1520, 1450, smooth(tg / T["monday"])), workers=CREW,
              sheets=early_sheets(pops=pops, shines=shines))
    img = cam(world(tg, st), lerp(ZW, 0.9, p), 648, lerp(1152, 1190, p))
    a = 1 - ease_out((tg - T["title_out"]) / 0.4)
    if a > 0:
        headline(img, TITLE, TITLE_Y, TITLE_SIZE, alpha=a)
    return img


def chip(img, text, p, y=272):
    """A day-of-the-week tag: a calendar page that drops in."""
    if p <= 0:
        return
    s = spring(p)
    b = chip_box(text, y)
    oy = -60 * (1 - s)
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle((b[0] + 6, b[1] + oy + 8, b[2] + 6, b[3] + oy + 8), radius=18, fill=(0, 0, 0, 90))
    d.rounded_rectangle((b[0], b[1] + oy, b[2], b[3] + oy), radius=18, fill=(250, 248, 242))
    d.rounded_rectangle((b[0], b[1] + oy, b[2], b[1] + oy + 26), radius=18, fill=(214, 70, 60))
    d.rectangle((b[0], b[1] + oy + 14, b[2], b[1] + oy + 26), fill=(214, 70, 60))
    d.text(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2 + oy + 14), text, font=inter(64, "Black"), fill=INK, anchor="mm")


def chip_box(text, y=272):
    w = inter(64, "Black").getlength(text) + 80
    return (W / 2 - w / 2, y, W / 2 + w / 2, y + 120)


def s_monday(t, dur, tg):
    pw = (tg - T["push"]) / (T["push_end"] - T["push"])
    wall = lerp(WALL_OLD, WALL_NEW, spring(clamp(pw))) if pw > 0 else WALL_OLD
    moving = math.sin(clamp(pw) * math.pi) if 0 < pw < 1 else 0.0
    crew = [dict(c) for c in CREW]
    fa = crew[2]
    if tg >= T["push"] - 0.25:
        fa.update(pose="push", x=wall - 82)
    if tg >= T["push_end"] + 0.15:
        fa.update(pose="stand", x=WALL_NEW - 82)
    su = smooth((tg - T["sheet_update"]) / 0.5)
    sheets = early_sheets(fr_u=lerp(U_OLD, U_NEW, su), pops={2: blip(tg, T["sheet_update"], 0.6)})
    fx = []
    if 0 < su < 1:
        fx.append(lambda im: sparkle(im, *easel_xy(2), su))
    fx.append(lambda im: notes(im, 690, FLOOR[1][1] - 230, tg, T["whistle"]))
    fx.append(lambda im: dust(im, wall, moving))
    riser_top = lerp(1450, FLOOR[1][0] + 2, smooth((tg - T["tilt"]) / (T["friday"] - T["tilt"])))
    st = dict(wall=wall, wall_moving=moving, riser_x=WALL_OLD, riser_top=riser_top, workers=crew, sheets=sheets, fx=fx)
    p_in = smooth((tg - T["monday"]) / 0.6)
    p_tilt = smooth((tg - T["tilt"]) / (T["tilt_end"] - T["tilt"]))
    z = lerp(0.9, 1.5, p_in)
    cx = lerp(648, 800, p_in)
    cy = lerp(lerp(1190, 1188, p_in), 1526, p_tilt)
    img = cam(world(tg, st), z, cx, cy)
    chip(img, "MONDAY", clamp((tg - T["monday"] - 0.1) / 0.5))
    return img


def dust(img, x, moving):
    if moving <= 0.05:
        return
    d = ImageDraw.Draw(img, "RGBA")
    y1 = FLOOR[2][1]
    rnd = random.Random(int(x))
    for _ in range(10):
        dx, dy, r = rnd.uniform(-60, 10), rnd.uniform(-30, 0), rnd.uniform(10, 24)
        d.ellipse((x - 30 + dx - r, y1 - 10 + dy - r, x - 30 + dx + r, y1 - 10 + dy + r), fill=(230, 220, 200, int(110 * moving)))


def s_friday(t, dur, tg):
    rise = smooth((tg - T["rise"]) / (T["burst"] - T["rise"] + 0.15))
    top = lerp(FLOOR[1][0] + 2, ISLAND[2] - 76, rise)
    crew = [dict(c) for c in CREW]
    crew[2].update(pose="stand", x=698)
    stare = tg >= T["stare"]
    if stare:
        crew[1].update(pose="stand", eyes="big", face=1)
        crew[2].update(eyes="big", face=-1)
    if tg >= T["puzzled"]:
        crew[3].update(pose="stand", eyes="big")
    fx = [lambda im: debris(im, tg, T["slab"], WALL_OLD, FLOOR[2][1]), lambda im: debris(im, tg, T["burst"], WALL_OLD, ISLAND[2])]
    fx.append(lambda im: exclaim(im, 360 + 8, FLOOR[2][1] - 270, clamp((tg - T["stare"]) / 0.5)))
    fx.append(lambda im: exclaim(im, 698 - 8, FLOOR[2][1] - 270, clamp((tg - T["stare"] - 0.12) / 0.5)))
    fx.append(lambda im: exclaim(im, 660, FLOOR[1][1] - 270, clamp((tg - T["puzzled"]) / 0.5), "?"))
    st = dict(wall=WALL_NEW, island=1.0, crack=clamp((tg - T["burst"]) / 0.3), riser_x=WALL_OLD, riser_top=top,
              spray_t0=T["spray"], workers=crew, sheets=early_sheets(fr_u=U_NEW), fx=fx)
    shake = max(blip(tg, T["slab"], 0.35), blip(tg, T["burst"], 0.4))
    p = smooth((tg - T["friday"]) / 0.6)
    img = cam(world(tg, st), lerp(1.5, 1.2, p), lerp(800, 690, p), lerp(1526, 1330, p), shake=shake, tg=tg)
    chip(img, "FRIDAY", clamp((tg - T["friday"] - 0.1) / 0.5))
    return img


# the three paper copies, side by side
PLAN_W, PLAN_H = 720, 270
PLAN_X0 = (W - PLAN_W) / 2
PLAN_Y = [352, 712, 1072]
PLAN_SHEETS = [("Framing", U_NEW, None), ("Plumbing", U_OLD, U_OLD), ("Electrical", U_ELEC, None)]
LABEL_SIZE = 42


@functools.lru_cache(None)
def table():
    im = Image.new("RGBA", (W, H), (24, 30, 44, 255))
    d = ImageDraw.Draw(im, "RGBA")
    rnd = random.Random(3)
    for y in range(0, H, 6):                     # wood grain on a dark drafting table
        d.line((0, y, W, y + rnd.uniform(-3, 3)), fill=(34, 40, 56, 255) if rnd.random() < 0.3 else (28, 34, 50, 255), width=2)
    S.put_sprite(im, S._radial(1200, (255, 214, 160), 2.2, 60), W / 2, 780, scale=1.0)
    return im


def wall_x_screen(u):
    return PLAN_X0 + PLAN_W * (0.06 + 0.70 * u)


def label_box(i):
    f = inter(LABEL_SIZE, "Bold")
    name = PLAN_SHEETS[i][0]
    y = PLAN_Y[i] - 64
    return (PLAN_X0, y, PLAN_X0 + f.getlength(name), y + LABEL_SIZE * 1.15)


def s_plans(t, dur, tg):
    img = table().copy()
    d = ImageDraw.Draw(img, "RGBA")
    for i, (name, u, pu) in enumerate(PLAN_SHEETS):
        p = ease_out((t - 0.18 * i) / 0.55)
        if p <= 0:
            continue
        x = PLAN_X0 + PLAN_W / 2 + (1 - p) * 900
        y = PLAN_Y[i] + PLAN_H / 2
        S.put_sprite(img, S._radial(500, (0, 0, 0), 1.4, 120), x + 10, y + 24, scale=1.6, alpha=p)
        put(img, sheet_at(PLAN_W, PLAN_H, u, pu), x, y, rot=(1 - p) * (8 if i % 2 else -8))
        d = ImageDraw.Draw(img, "RGBA")
        b = label_box(i)
        d.text((b[0] + (1 - p) * 900, b[1]), name, font=inter(LABEL_SIZE, "Bold"), fill=(236, 240, 248, int(255 * p)))
    for i, (name, u, pu) in enumerate(PLAN_SHEETS):            # a red ring round each sheet's wall, one after another
        p = clamp((tg - T["rings"] - 0.2 * i) / 0.45)
        if p <= 0:
            continue
        cx = wall_x_screen(u)
        cy = PLAN_Y[i] + PLAN_H * (0.12 + 0.37 * 0.76 + 0.02)
        rx, ry = 54, 112
        d.arc((cx - rx, cy - ry, cx + rx, cy + ry), -90, -90 + 360 * ease_out(p), fill=WARN, width=8)
    g = clamp((tg - T["guide"]) / 0.4)                          # the framers' wall, dropped through all three
    if g > 0:
        gx = wall_x_screen(U_NEW)
        y0, y1 = PLAN_Y[0] - 10, PLAN_Y[0] - 10 + (PLAN_Y[2] + PLAN_H + 20 - PLAN_Y[0]) * ease_out(g)
        y = y0
        while y < y1:
            d.line((gx, y, gx, min(y + 22, y1)), fill=(255, 255, 255, 230), width=5)
            y += 36
    return img


def windows_for(tg, linked=0.0, checks=None):
    checks = checks or {}
    out = {}
    for n, at in zip((3, 2, 1), T["morph"]):
        p = clamp((tg - at) / 0.45)
        if p > 0:
            out[n] = dict(alpha=p, scale=lerp(0.55, 1.0, spring(p)), linked=linked > 0.5, check=checks.get(n, 0.0))
    return out


def crew_fading(tg):
    crew = [dict(c) for c in CREW]
    crew[2].update(pose="work", x=700)
    morph = dict(zip((3, 2, 1), T["morph"]))
    for c in crew:
        at = morph[c["n"]]
        c["alpha"] = 1 - clamp((tg - at) / 0.35)
    return [c for c in crew if c["alpha"] > 0.01]


def s_agents(t, dur, tg):
    pops = {n: blip(tg, T["own_version"] + 0.3 * k, 0.5) for k, n in enumerate((3, 2, 1))}
    shines = {n: clamp((tg - T["own_version"] - 0.3 * k) / 0.5) if tg >= T["own_version"] + 0.3 * k else -1 for k, n in enumerate((3, 2, 1))}
    fx = []
    for n, at in zip((3, 2, 1), T["morph"]):
        x, y = agent_xy(n)
        fx.append(lambda im, x=x, y=y, at=at: sparkle(im, x, y, (tg - at) / 0.5))
    st = dict(wall=WALL_NEW, island=1.0, main_to=WALL_OLD, cap=True, workers=crew_fading(tg), windows=windows_for(tg),
              sheets=early_sheets(fr_u=U_NEW, pops=pops, shines=shines), fx=fx)
    return wide(world(tg, st))


# the live blueprint, floating in the sky
LIVE_BOX = (230, 262, 850, 552)
LIVE_LABEL = "One live plan"
LIVE_LABEL_SIZE = 50


def live_label_box():
    f = inter(LIVE_LABEL_SIZE, "Bold")
    x0, y0, x1, y1 = LIVE_BOX
    return (x0 + 38, y1 - 66, x0 + 38 + f.getlength(LIVE_LABEL), y1 - 66 + LIVE_LABEL_SIZE * 1.15)


def live_sheet(img, reveal, u, glow=1.0, label=0.0):
    if reveal <= 0:
        return
    x0, y0, x1, y1 = LIVE_BOX
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    S.put_sprite(img, S.GLOW_P, cx, cy, scale=2.0, alpha=min(1, 0.9 * reveal * glow))
    put(img, sheet_at(x1 - x0, y1 - y0, u, live=True, strip=True), cx, cy, scale=lerp(0.6, 1.0, spring(reveal)), alpha=clamp(reveal * 1.6))
    if label > 0:
        b = live_label_box()
        ImageDraw.Draw(img, "RGBA").text((b[0], b[1]), LIVE_LABEL, font=inter(LIVE_LABEL_SIZE, "Bold"), fill=(255, 255, 255, int(255 * label)))


def beam_ends(n):
    x, y = agent_xy(n)
    sx, sy = to_screen(x, y - WIN_H / 2)
    return ((LIVE_BOX[0] + LIVE_BOX[2]) / 2 + (n - 2) * -120, LIVE_BOX[3] - 6), (sx, sy)


def beams(img, p, pulse_at, tg):
    if p <= 0:
        return
    d = ImageDraw.Draw(img, "RGBA")
    for n in (3, 2, 1):
        (ax, ay), (bx, by) = beam_ends(n)
        ex, ey = lerp(ax, bx, ease_out(p)), lerp(ay, by, ease_out(p))
        d.line((ax, ay, ex, ey), fill=DANDY_HI + (110,), width=14)
        d.line((ax, ay, ex, ey), fill=(220, 204, 255, 200), width=4)
    for at in pulse_at:
        q_ = (tg - at) / 0.55
        if 0 < q_ < 1:
            for n in (3, 2, 1):
                (ax, ay), (bx, by) = beam_ends(n)
                x, y = lerp(ax, bx, smooth(q_)), lerp(ay, by, smooth(q_))
                S.put_sprite(img, S.GLOW_P, x, y, scale=0.35, alpha=1.0)
                ImageDraw.Draw(img, "RGBA").ellipse((x - 10, y - 10, x + 10, y + 10), fill=(255, 255, 255))


def s_live(t, dur, tg):
    lift = clamp((tg - T["lift"]) / (T["merge"] - T["lift"]))
    reveal = clamp((tg - T["merge"] + 0.2) / 0.5)
    u = lerp(U_NEW, U_LIVE, spring(clamp((tg - T["change"]) / 0.5)))
    pw = clamp((tg - T["wall"]) / 0.6)
    wall = lerp(WALL_NEW, WALL_LIVE, spring(pw)) if pw > 0 else WALL_NEW
    up = clamp((tg - T["update"]) / 0.6)
    main_to = lerp(WALL_OLD, WALL_LIVE, smooth(up))
    riser = clamp((tg - T["update"] - 0.45) / 0.5)
    jbox = lerp(JBOX_EARLY, WALL_LIVE, spring(up)) if up > 0 else JBOX_EARLY
    sheets = early_sheets(fr_u=U_NEW)
    if lift > 0:
        sheets = {n: (s[0], 0.0, 0, -1) for n, s in sheets.items()}
    checks = {n: clamp((tg - at) / 0.45) for n, at in zip((3, 2, 1), T["checks"])}
    st = dict(wall=wall, wall_moving=math.sin(pw * math.pi) if 0 < pw < 1 else 0, island=1.0, main_to=max(WALL_OLD, main_to),
              cap=up <= 0, riser_x=WALL_LIVE if riser > 0 else None, riser_top=lerp(PIPE_Y, FLOOR[1][0] + 2, smooth(riser)) if riser > 0 else None,
              jbox=jbox, windows=windows_for(tg + 99, linked=1.0 if tg >= T["beams"] + 0.4 else 0.0, checks=checks), sheets=sheets)
    fx = []
    for n in (3, 2, 1):
        fx.append(lambda im, n=n: sparkle(im, *agent_xy(n), (tg - T["update"] - 0.1) / 0.5, (214, 198, 255)))
    st["fx"] = fx
    img = wide(world(tg, st))
    if 0 < lift < 1 or (lift >= 1 and reveal < 1):     # the paper copies fly up and become one
        for k, n in enumerate((3, 2, 1)):
            sx, sy = to_screen(*easel_xy(n))
            p = smooth(clamp((tg - T["lift"] - 0.08 * k) / (T["merge"] - T["lift"])))
            tx, ty = (LIVE_BOX[0] + LIVE_BOX[2]) / 2, (LIVE_BOX[1] + LIVE_BOX[3]) / 2
            x, y = lerp(sx, tx, p), lerp(sy, ty, p) - 120 * math.sin(p * math.pi)
            put(img, early_sheets(fr_u=U_NEW)[n][0], x, y, scale=lerp(ZW, 1.6, p), rot=(1 - p) * 20 * (k - 1), alpha=1 - clamp((p - 0.8) / 0.2))
    beams(img, clamp((tg - T["beams"]) / 0.5), [T["reads"], T["update"] - 0.25], tg)
    live_sheet(img, reveal, u, glow=1 + 0.6 * blip(tg, T["change"], 0.7), label=clamp((tg - T["label"]) / 0.4))
    _last["img"] = img
    return img


_last = {}


def s_end(t, dur, tg):
    """The shared end card, without Dandy Man."""
    last = _last.get("img") or s_live(0, 1, T["end"] - 0.01)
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


FNS = dict(site=s_site, monday=s_monday, friday=s_friday, plans=s_plans, agents=s_agents, live=s_live, end=s_end)
SCENES = [(sid, DUR[sid], FNS[sid]) for sid, _ in CUTS]
CAPTIONS = DRAFT_CAPTIONS
if os.path.exists(VO):
    with open(VO) as _f:
        CAPTIONS = [tuple(c) for c in json.load(_f)["lines"]]
assert all(len(S.caption_lines(c[2])) == 1 for c in CAPTIONS), [c[2] for c in CAPTIONS if len(S.caption_lines(c[2])) > 1]


def qa_scenes(starts, durs, captions):
    el = S.text_el

    def caps(sid):
        return S.caption_els(captions, starts[sid], durs[sid])

    out = []
    for sid, _ in CUTS:
        if sid == "end":
            out.append(dict(id="end", type="end_card", duration=durs["end"], laid_out=[]))
            continue
        laid = []
        if sid == "site":
            laid.append(el("title", " ".join(TITLE), headline_box(TITLE, TITLE_Y, TITLE_SIZE), role="headline", lines=TITLE,
                           exit_at=T["title_out"] + 0.4))
        if sid == "monday":
            laid.append(el("day", "MONDAY", chip_box("MONDAY"), role="headline"))
        if sid == "friday":
            laid.append(el("day", "FRIDAY", chip_box("FRIDAY"), role="headline"))
        if sid == "plans":
            for i, (name, _, _) in enumerate(PLAN_SHEETS):
                laid.append(el(f"label {i}", name, label_box(i)))
        if sid == "live":
            laid.append(dict(name="live blueprint", type="sprite", bbox=LIVE_BOX, background=True))
            laid.append(el("live label", LIVE_LABEL, live_label_box(), enter_at=T["label"] - starts["live"]))
        out.append(dict(id=sid, type="stage", duration=durs[sid], laid_out=laid + caps(sid)))
    return out


def events(starts, durs):
    """A light bed of site sounds; Charlie's voice and music come later."""
    ev = []
    for i in range(22):                                   # hammers and wrenches, off the beat
        ev.append((0.6 + i * 0.32, "tick", dict(gain=0.16 + 0.06 * (i % 3 == 0)), -0.3 + 0.3 * (i % 3)))
    for at in T["glints"]:
        ev.append((at, "chime", dict(gain=0.12, f0=1320), 0.4))
    ev += [(T["monday"], "whoosh", dict(gain=0.3, dur=0.5), 0.0), (T["monday"] + 0.15, "pop", dict(gain=0.32, f=520), 0.0),
           (T["push"], "whoosh", dict(gain=0.36, dur=0.8), 0.3), (T["push_end"], "pop", dict(gain=0.36, f=120), 0.3),
           (T["sheet_update"], "zip", dict(gain=0.16), 0.5), (T["tilt"], "whoosh", dict(gain=0.22, dur=0.5), 0.0)]
    for i in range(4):
        ev.append((T["whistle"] + 0.25 * i, "chime", dict(gain=0.08, f0=[1047, 1175, 1319, 1175][i]), -0.2))
    ev += [(T["friday"], "whoosh", dict(gain=0.28, dur=0.5), 0.0), (T["friday"] + 0.15, "pop", dict(gain=0.32, f=520), 0.0),
           (T["slab"], "pop", dict(gain=0.5, f=90), 0.0), (T["slab"], "tick", dict(gain=0.3), 0.0),
           (T["burst"], "pop", dict(gain=0.5, f=80), 0.0), (T["burst"], "tick", dict(gain=0.34), 0.0),
           (T["spray"], "whoosh", dict(gain=0.3, dur=2.4), -0.2), (T["stare"], "pop", dict(gain=0.24, f=900), -0.3),
           (T["stare"] + 0.12, "pop", dict(gain=0.24, f=980), 0.3), (T["puzzled"], "pop", dict(gain=0.2, f=760), 0.0)]
    for i in range(3):
        ev.append((T["plans"] + 0.18 * i, "whoosh", dict(gain=0.22, dur=0.45), 0.4))
        ev.append((T["rings"] + 0.2 * i, "zip", dict(gain=0.14), 0.0))
    ev.append((T["guide"], "pop", dict(gain=0.26, f=300), 0.0))
    ev.append((T["agents"], "whoosh", dict(gain=0.3, dur=0.5), 0.0))
    for k, at in enumerate(T["morph"]):
        ev.append((at, "chime", dict(gain=0.16, f0=880 + 110 * k), -0.4 + 0.4 * k))
    for k in range(3):
        ev.append((T["own_version"] + 0.3 * k, "pop", dict(gain=0.18, f=600 + 60 * k), 0.5))
    ev += [(T["lift"], "whoosh", dict(gain=0.36, dur=0.8), 0.2), (T["merge"], "chime", dict(gain=0.34, f0=784), 0.0),
           (T["beams"], "zip", dict(gain=0.2), 0.0), (T["reads"], "chime", dict(gain=0.16, f0=1175), 0.0),
           (T["change"], "zip", dict(gain=0.2), 0.0), (T["wall"], "whoosh", dict(gain=0.3, dur=0.6), 0.3)]
    for k, at in enumerate(T["checks"]):
        ev.append((at, "pop", dict(gain=0.28, f=660 + 90 * k), -0.4 + 0.4 * k))
    ev.append((T["end"] + 0.2, "chime", dict(gain=0.3, f0=660), 0.0))
    return ev


SPEC = dict(video_dir=VIDEO, slug="19-blueprint", look_tag="site", look="job site", end_card="without Dandy Man", scenes=SCENES,
            captions=CAPTIONS, qa_scenes=qa_scenes, events=events, still_s=STILL, voiceover=VO)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--final", action="store_true")
    a = ap.parse_args()
    sys.exit(0 if S.render_video(SPEC, a.preview, a.stills, a.final) else 1)
