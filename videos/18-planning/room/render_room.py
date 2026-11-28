"""Video 18, The Other Side of the Desk: coding changed, planning didn't. Vertical 1080x1920.

Usage:  python3 videos/18-planning/room/render_room.py [--preview] [--stills] [--final]

One room, two corners. The coding corner time-lapses from 1965 to 2026: a year odometer spins, days flicker past
the window, calendar pages fly, the clock spins, and the machine on the desk morphs on Charlie's words (punch
cards, terminal, a beige PC, laptop, then an agent writing code by itself). A whip-pan to the other side of the
desk resets the year to 1965 and runs the same time-lapse over the planning corner, where nothing changes: the
same corkboard, the same sticky notes, the same hand dragging the same card, while a plant grows and dies, coffee
cups stack up and dust settles. The two corners slam into a split screen (2026 against 2010); the agent ships ten
changes before lunch while the notes go red and fall off by noon; a gust strips the board to reveal Dandy's map,
the first purple in the film, and the agent's finished work lights it up across the divide.

General-concept video: its own look, no Dandy Man, Dandy only at the end, end card without him. "Jira" is said
once and never shown. Built on render/stage.py for captions, sound, the finish pass and the render loop. Scene
times are cut to Charlie's recording (voiceover/room.json holds the word times).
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
from stage import clamp, ease_out, smooth, lerp, mix  # noqa: E402

W, H = S.W, S.H
VO = os.path.join(VIDEO, "voiceover", "room.json")
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
INK = (34, 30, 38)
DANDY, DANDY_HI = S.PURPLE, S.PURPLE_HI


@functools.lru_cache(None)
def inter(size, weight="Bold"):
    return S.font(f"Inter-{weight}.otf", size)


@functools.lru_cache(None)
def mono(size):
    return ImageFont.truetype(MONO, int(size))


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

    def arc(self, cx, cy, r, a0, a1, fill, width):
        self.d.arc(self._s([(cx - r, cy - r), (cx + r, cy + r)]), a0, a1, fill=fill, width=int(width * self.k))


def sprite(w, h, fn, k=3):
    im = Image.new("RGBA", (int(w * k), int(h * k)), (0, 0, 0, 0))
    fn(D(im, k))
    return im.resize((int(w), int(h)), Image.LANCZOS)


def put(img, spr, x, y, scale=1.0, rot=0.0, alpha=1.0, anchor="mid"):
    if alpha <= 0.01 or scale <= 0.01:
        return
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


# ---------------------------------------------------------------- the room's fixed layout (one 1080x1920 panel per corner)
WIN = (70, 500, 400, 900)          # window
CAL = (790, 520, 990, 760)         # wall calendar
CLOCK = (540, 600, 74)             # wall clock (cx, cy, r)
DESK_Y = 1200                      # desk top
BOARD = (250, 760, 830, 1150)      # corkboard on the planning wall
ERAS = [   # year, wall, wall pattern colour, desk top, desk front, floor
    dict(year=1965, wall=(176, 206, 186), pat=(160, 192, 172), desk=(126, 134, 146), front=(96, 104, 116), floor=(120, 92, 70)),
    dict(year=1980, wall=(214, 150, 92), pat=(190, 120, 70), desk=(150, 102, 62), front=(118, 78, 46), floor=(98, 76, 58)),
    dict(year=1995, wall=(120, 158, 160), pat=(104, 140, 144), desk=(214, 200, 170), front=(184, 170, 142), floor=(78, 84, 96)),
    dict(year=2010, wall=(222, 224, 226), pat=(208, 210, 214), desk=(244, 244, 244), front=(214, 214, 216), floor=(164, 132, 98)),
    dict(year=2026, wall=(40, 46, 64), pat=(48, 56, 76), desk=(30, 32, 40), front=(22, 24, 30), floor=(54, 50, 58)),
]
PLAN = dict(wall=(222, 206, 176), pat=(210, 192, 160), desk=(160, 116, 74), front=(128, 90, 56), floor=(110, 84, 62))


def _wall(d, c, era_i):
    d.rect(0, 0, W, DESK_Y + 40, fill=c["wall"])
    if era_i == 0:      # thin pinstripes
        for x in range(0, W, 46):
            d.rect(x, 0, x + 10, DESK_Y, fill=c["pat"])
    elif era_i == 1:    # 70s stripes, wide and warm
        for x in range(0, W, 180):
            d.rect(x, 0, x + 40, DESK_Y, fill=c["pat"])
            d.rect(x + 54, 0, x + 70, DESK_Y, fill=mix(c["pat"], (240, 200, 120), 0.5))
    elif era_i == 2:    # speckle
        rnd = random.Random(2)
        for _ in range(500):
            x, y = rnd.uniform(0, W), rnd.uniform(0, DESK_Y)
            d.ell(x, y, 3, fill=c["pat"])
    elif era_i == 4:    # faint grid
        for x in range(0, W, 90):
            d.rect(x, 0, x + 2, DESK_Y, fill=c["pat"])
        for y in range(0, DESK_Y, 90):
            d.rect(0, y, W, y + 2, fill=c["pat"])
    else:               # plain, with a skirting line
        d.rect(0, DESK_Y - 30, W, DESK_Y - 22, fill=c["pat"])


def _furniture(d, c, era_i=None, plan=False):
    x0, y0, x1, y1 = WIN   # the window: a hole the sky shows through
    frame = (240, 236, 228) if era_i != 4 else (70, 76, 96)
    d.rect(x0 - 18, y0 - 18, x1 + 18, y1 + 24, fill=frame, r=6)
    d.d.rectangle(d._s([(x0, y0), (x1, y1)]), fill=(0, 0, 0, 0))
    d.rect((x0 + x1) / 2 - 7, y0, (x0 + x1) / 2 + 7, y1, fill=frame)
    d.rect(x0, (y0 + y1) / 2 - 7, x1, (y0 + y1) / 2 + 7, fill=frame)
    d.rect(x0 - 30, y1 + 10, x1 + 30, y1 + 34, fill=mix(frame, (0, 0, 0), 0.12), r=4)
    cx0, cy0, cx1, cy1 = CAL   # calendar: frame and rings; the page is drawn live
    d.rect(cx0, cy0, cx1, cy1, fill=(246, 244, 238), r=6, outline=(70, 66, 70), width=3)
    d.rect(cx0, cy0, cx1, cy0 + 54, fill=(196, 64, 58), r=6)
    for rx in (cx0 + 50, cx1 - 50):
        d.ell(rx, cy0 + 4, 9, fill=(60, 58, 64))
    x, y, r = CLOCK
    d.ell(x, y, r + 10, fill=(50, 46, 52))
    d.ell(x, y, r, fill=(248, 246, 240))
    for i in range(12):
        a = i * math.pi / 6
        d.line([(x + math.sin(a) * r * 0.78, y - math.cos(a) * r * 0.78), (x + math.sin(a) * r * 0.9, y - math.cos(a) * r * 0.9)], fill=INK, width=4)
    d.rect(-20, DESK_Y, W + 20, DESK_Y + 46, fill=c["desk"], r=8)       # desk
    d.rect(0, DESK_Y + 40, W, H, fill=c["front"])
    d.rect(0, DESK_Y + 40, W, DESK_Y + 58, fill=mix(c["front"], (0, 0, 0), 0.25))
    d.rect(0, 1640, W, H, fill=c["floor"])


@functools.lru_cache(None)
def room(era_i):
    """The still parts of the coding corner in one era (transparent where the window glass is)."""
    c = ERAS[era_i]

    def draw(d):
        _wall(d, c, era_i)
        _furniture(d, c, era_i)
        _lamp(d, era_i)
        _mug(d, era_i)
    return sprite(W, H, draw, 2)


@functools.lru_cache(None)
def plan_room():
    def draw(d):
        _wall(d, PLAN, 3)
        _furniture(d, PLAN)
        x0, y0, x1, y1 = BOARD
        d.rect(x0 - 22, y0 - 22, x1 + 22, y1 + 22, fill=(118, 82, 52), r=8)
        d.rect(x0, y0, x1, y1, fill=(196, 152, 104))
        rnd = random.Random(9)
        for _ in range(900):
            d.ell(rnd.uniform(x0, x1), rnd.uniform(y0, y1), rnd.uniform(1, 3), fill=(176, 132, 88))
        for i in (1, 2):
            xx = x0 + (x1 - x0) * i / 3
            d.rect(xx - 2, y0 + 16, xx + 2, y1 - 16, fill=(150, 108, 70))
    return sprite(W, H, draw, 2)


def _lamp(d, e):
    x = 170
    if e == 0:    # gooseneck
        d.rect(x - 50, DESK_Y - 16, x + 50, DESK_Y, fill=(70, 80, 72), r=6)
        d.line([(x, DESK_Y - 12), (x + 10, DESK_Y - 160), (x + 70, DESK_Y - 210)], fill=(70, 80, 72), width=12)
        d.poly([(x + 40, DESK_Y - 250), (x + 120, DESK_Y - 200), (x + 70, DESK_Y - 170)], fill=(90, 110, 96))
    elif e == 1:  # mushroom
        d.rect(x - 40, DESK_Y - 14, x + 40, DESK_Y, fill=(220, 140, 60), r=6)
        d.rect(x - 8, DESK_Y - 150, x + 8, DESK_Y, fill=(220, 140, 60))
        d.ell(x, DESK_Y - 160, 80, 50, fill=(240, 170, 70))
    elif e == 2:  # halogen
        d.rect(x - 46, DESK_Y - 14, x + 46, DESK_Y, fill=(40, 40, 44), r=6)
        d.line([(x, DESK_Y - 10), (x - 20, DESK_Y - 140), (x + 40, DESK_Y - 220)], fill=(40, 40, 44), width=8)
        d.ell(x + 46, DESK_Y - 224, 26, 16, fill=(60, 60, 66))
    elif e == 3:  # white desk lamp
        d.rect(x - 46, DESK_Y - 14, x + 46, DESK_Y, fill=(250, 250, 250), r=7)
        d.line([(x, DESK_Y - 10), (x + 30, DESK_Y - 170), (x + 90, DESK_Y - 200)], fill=(240, 240, 240), width=12)
        d.poly([(x + 60, DESK_Y - 230), (x + 140, DESK_Y - 200), (x + 90, DESK_Y - 170)], fill=(250, 250, 250))
    else:         # light bar
        d.rect(x - 40, DESK_Y - 12, x + 40, DESK_Y, fill=(20, 20, 26), r=6)
        d.rect(x - 4, DESK_Y - 200, x + 4, DESK_Y, fill=(20, 20, 26))
        d.rect(x - 70, DESK_Y - 214, x + 70, DESK_Y - 196, fill=(240, 244, 255), r=8)


def _mug(d, e):
    x = 930
    col = [(240, 240, 232), (220, 120, 50), (60, 110, 170), (250, 250, 250), (30, 30, 36)][e]
    d.rect(x - 38, DESK_Y - 96, x + 38, DESK_Y, fill=col, r=10)
    d.arc(x + 40, DESK_Y - 52, 24, -90, 90, fill=col, width=12)
    d.rect(x - 34, DESK_Y - 92, x + 34, DESK_Y - 84, fill=mix(col, (0, 0, 0), 0.25), r=3)


# ---------------------------------------------------------------- the machines
SCREENS = {1: (346, 840, 724, 1080), 2: (338, 830, 686, 1060), 3: (346, 912, 734, 1150), 4: (250, 780, 830, 1150)}


@functools.lru_cache(None)
def machine(e):
    def keypunch(d):
        d.rect(250, 960, 830, 1200, fill=(110, 140, 170), r=16)           # body
        d.rect(250, 960, 830, 990, fill=(90, 118, 146), r=12)
        d.rect(290, 1010, 790, 1080, fill=(70, 90, 110), r=8)             # card track
        for i in range(10):
            d.rect(300 + i * 48, 1026, 336 + i * 48, 1064, fill=(240, 232, 200), r=3)
        d.rect(300, 1110, 780, 1180, fill=(60, 70, 84), r=10)             # keys
        for row in range(2):
            for i in range(12):
                d.rect(312 + i * 39, 1120 + row * 28, 342 + i * 39, 1142 + row * 28, fill=(232, 228, 214), r=4)
        d.poly([(560, 960), (760, 960), (740, 840), (580, 840)], fill=(110, 140, 170))  # hopper
        for i in range(8):
            d.rect(590 + i * 2, 850 + i * 12, 730 + i * 2, 866 + i * 12, fill=(244, 236, 206), outline=(200, 186, 150), width=1)

    def terminal(d):
        d.poly([(300, 800), (780, 800), (800, 1120), (280, 1120)], fill=(214, 204, 174))
        d.rect(320, 820, 750, 1100, fill=(180, 170, 140), r=26)
        d.rect(346, 840, 724, 1080, fill=(12, 22, 14), r=30)
        d.rect(320, 1130, 760, 1196, fill=(200, 190, 160), r=10)
        for i in range(14):
            d.rect(334 + i * 30, 1142, 358 + i * 30, 1160, fill=(160, 150, 124), r=3)
            d.rect(346 + i * 28, 1168, 368 + i * 28, 1186, fill=(160, 150, 124), r=3)

    def pc(d):
        d.rect(310, 800, 714, 1100, fill=(226, 218, 196), r=14)
        d.rect(338, 830, 686, 1060, fill=(20, 24, 30), r=6)
        d.rect(460, 1100, 560, 1150, fill=(210, 202, 178))
        d.rect(400, 1146, 620, 1170, fill=(214, 206, 182), r=6)
        d.rect(740, 870, 880, 1200, fill=(222, 214, 190), r=8)           # tower
        d.rect(760, 900, 860, 920, fill=(190, 182, 160), r=3)
        d.rect(760, 940, 860, 956, fill=(60, 60, 66), r=3)
        d.ell(810, 1150, 12, fill=(120, 200, 120))
        d.rect(300, 1172, 700, 1196, fill=(226, 218, 196), r=6)

    def laptop(d):
        d.poly([(330, 900), (750, 900), (760, 1164), (320, 1164)], fill=(190, 194, 202))
        d.rect(346, 912, 734, 1150, fill=(24, 26, 32), r=4)
        d.poly([(270, 1166), (810, 1166), (860, 1198), (220, 1198)], fill=(206, 210, 218))
        d.rect(480, 1170, 600, 1182, fill=(170, 174, 182), r=4)

    def agent(d):
        d.rect(234, 764, 846, 1166, fill=(14, 16, 22), r=18)
        d.rect(250, 780, 830, 1150, fill=(10, 12, 18), r=10)
        d.rect(500, 1166, 580, 1186, fill=(26, 28, 34))
        d.rect(430, 1184, 650, 1200, fill=(30, 32, 40), r=6)
        d.rect(640, 1172, 880, 1198, fill=(34, 36, 44), r=8)            # keyboard, pushed aside
    fn = [keypunch, terminal, pc, laptop, agent][e]
    return sprite(W, H, fn, 2)


CODE_COL = [(110, 190, 255), (240, 160, 90), (150, 220, 140), (220, 220, 230), (200, 140, 240)]


def screen(img, e, live, p_code=1.0):
    """What is on the machine's screen. live: seconds the era has been on."""
    if e == 0:
        return
    x0, y0, x1, y1 = SCREENS[e]
    d = ImageDraw.Draw(img, "RGBA")
    if e == 1:   # green text, typed slowly
        n = int(live * 18)
        f = mono(24)
        text = "10 PRINT \"HELLO\"\n20 GOTO 10\nRUN\nHELLO\nHELLO\nHELLO\nHELLO"
        shown = text[:n]
        for i, line in enumerate(shown.split("\n")[-7:]):
            d.text((x0 + 30, y0 + 24 + i * 30), line, font=f, fill=(90, 255, 120))
        if int(live * 3) % 2:
            d.rectangle((x0 + 30, y0 + 24 + min(6, shown.count("\n")) * 30 + 4, x0 + 46, y0 + 24 + min(6, shown.count("\n")) * 30 + 26), fill=(90, 255, 120))
        S.put_sprite(img, S._radial(400, (60, 255, 100), 2.0, 60), (x0 + x1) / 2, (y0 + y1) / 2, scale=1.1, alpha=0.7)
    elif e == 2:   # a desktop with two windows
        d.rectangle((x0, y0, x1, y1), fill=(0, 128, 128))
        d.rectangle((x0 + 24, y0 + 24, x1 - 60, y1 - 60), fill=(192, 192, 192), outline=(255, 255, 255), width=3)
        d.rectangle((x0 + 24, y0 + 24, x1 - 60, y0 + 50), fill=(0, 0, 128))
        d.rectangle((x0 + 34, y0 + 60, x1 - 70, y1 - 70), fill=(255, 255, 255))
        n = int(live * 10)
        for i in range(min(n, 6)):
            d.rectangle((x0 + 44, y0 + 72 + i * 22, x0 + 44 + 40 + (i * 37) % 160, y0 + 84 + i * 22), fill=(0, 0, 128))
        d.rectangle((x0, y1 - 30, x1, y1), fill=(192, 192, 192))
        d.rectangle((x0 + 6, y1 - 26, x0 + 70, y1 - 4), fill=(170, 170, 170), outline=(255, 255, 255))
    elif e == 3:   # an editor, a person typing
        d.rectangle((x0, y0, x0 + 60, y1), fill=(34, 36, 44))
        n = int(live * 14)
        rnd = random.Random(3)
        for i in range(min(n, 9)):
            ind = rnd.choice((0, 0, 24, 48))
            w_ = rnd.uniform(80, 220)
            col = rnd.choice(CODE_COL[:4])
            d.rounded_rectangle((x0 + 76 + ind, y0 + 20 + i * 24, x0 + 76 + ind + w_, y0 + 32 + i * 24), radius=4, fill=col)
    else:          # the agent: code writes itself, fast, nobody at the keys
        d.rectangle((x0, y0, x1, y1), fill=(10, 12, 18))
        d.rectangle((x1 - 170, y0, x1, y1), fill=(18, 20, 30))
        for i in range(4):
            d.rounded_rectangle((x1 - 154, y0 + 20 + i * 70, x1 - 16, y0 + 70 + i * 70), radius=10, fill=(36, 40, 56))
        rnd = random.Random(7)
        rows = int((y1 - y0 - 40) / 26)
        written = live * 34 * p_code
        scroll = max(0, int(written) - rows)
        for i in range(scroll, int(written) + 1):
            r = random.Random(i)
            ind = r.choice((0, 0, 24, 48, 72))
            w_ = r.uniform(70, 300)
            col = r.choice(CODE_COL)
            yy = y0 + 20 + (i - scroll) * 26
            frac = 1.0 if i < int(written) else written - int(written)
            if yy > y1 - 30:
                break
            d.rounded_rectangle((x0 + 24 + ind, yy, x0 + 24 + ind + w_ * frac, yy + 12), radius=4, fill=col)
        cx, cy = x0 + 24 + 300 * (written % 1), y0 + 20 + (int(written) - scroll) * 26
        S.put_sprite(img, S.HALO_C, min(cx, x1 - 200), min(cy, y1 - 30) + 6, scale=0.25, alpha=0.9)


# ---------------------------------------------------------------- living parts of the room
def sky(img, night, tg, stars=True):
    x0, y0, x1, y1 = WIN
    day_top, day_bot = (120, 180, 236), (190, 220, 246)
    nt, nb = (12, 16, 40), (34, 40, 80)
    g = np.linspace(0, 1, y1 - y0)[:, None, None]
    top = np.array(mix(day_top, nt, night), np.float32)
    bot = np.array(mix(day_bot, nb, night), np.float32)
    arr = (top + (bot - top) * g) * np.ones((1, x1 - x0, 1), np.float32)
    im = Image.fromarray(arr.astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(im, "RGBA")
    if stars and night > 0.3:
        rnd = random.Random(4)
        for _ in range(30):
            x, y = rnd.uniform(0, x1 - x0), rnd.uniform(0, y1 - y0)
            d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(255, 255, 240, int(220 * (night - 0.3) / 0.7)))
    arc_ = (tg * 0.0)
    if night < 0.6:   # the sun crossing
        sx = (x1 - x0) * (0.15 + 0.7 * (1 - night))
        d.ellipse((sx - 34, 60 - 34, sx + 34, 60 + 34), fill=(255, 244, 200, int(255 * (1 - night / 0.6))))
    img.paste(im, (x0, y0))


def calendar(img, page, flip=0.0, label=None):
    """The page shows a big number; flip (0..1) is a page tearing away."""
    x0, y0, x1, y1 = CAL
    d = ImageDraw.Draw(img, "RGBA")
    d.text(((x0 + x1) / 2, (y0 + y1) / 2 + 28), label or str(page), font=inter(96 if not label else 64, "Black"), fill=INK, anchor="mm")
    if flip > 0:
        p = clamp(flip)
        pg = Image.new("RGBA", (x1 - x0, y1 - y0 - 54), (246, 244, 238, 255))
        ImageDraw.Draw(pg).text(((x1 - x0) / 2, (y1 - y0 - 54) / 2), str(page - 1 if page > 1 else 31), font=inter(96, "Black"), fill=INK, anchor="mm")
        put(img, pg, (x0 + x1) / 2 + 80 * p, y0 + 54 + (y1 - y0 - 54) / 2 + 500 * p * p, rot=-60 * p, alpha=1 - p)


def clock(img, minutes, red=0.0):
    x, y, r = CLOCK
    d = ImageDraw.Draw(img, "RGBA")
    if red > 0:
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 120, 110, int(160 * red)))
    ha = (minutes / 720) * 2 * math.pi
    ma = (minutes / 60) * 2 * math.pi
    d.line((x, y, x + math.sin(ha) * r * 0.5, y - math.cos(ha) * r * 0.5), fill=INK, width=9)
    d.line((x, y, x + math.sin(ma) * r * 0.78, y - math.cos(ma) * r * 0.78), fill=INK, width=6)
    d.ellipse((x - 8, y - 8, x + 8, y + 8), fill=(200, 60, 50))


def night_wash(img, night, lamp_xy=(240, 980)):
    if night <= 0.02:
        return img
    img = Image.blend(img, Image.new("RGBA", img.size, (16, 20, 52, 255)), 0.32 * night)
    S.put_sprite(img, S._radial(500, (255, 210, 140), 2.0, 110), *lamp_xy, scale=1.0, alpha=night)
    return img


@functools.lru_cache(None)
def note(col, seed, red=False):
    def draw(d):
        c = (232, 80, 70) if red else col
        d.rect(6, 10, 126, 128, fill=(0, 0, 0, 50), r=4)
        d.rect(0, 0, 120, 118, fill=c, r=3)
        d.rect(0, 0, 120, 22, fill=mix(c, (0, 0, 0), 0.1), r=3)
        rnd = random.Random(seed)
        for i in range(3):
            d.line([(14, 40 + i * 24), (14 + rnd.uniform(50, 92), 40 + i * 24)], fill=(60, 50, 50, 170), width=5)
        d.ell(60, 10, 7, fill=(200, 40, 40))
    return sprite(130, 132, draw)


NOTE_COLS = [(255, 226, 92), (255, 160, 190), (140, 206, 250), (190, 236, 140)]
COLX = [BOARD[0] + (BOARD[2] - BOARD[0]) * (i + 0.5) / 3 for i in range(3)]
NOTES = [  # column, row, colour, seed
    (0, 0, 0, 1), (0, 1, 1, 2), (0, 2, 2, 3), (1, 0, 2, 4), (1, 1, 0, 5), (2, 0, 3, 6), (2, 1, 1, 7)]


def note_xy(col, row):
    return COLX[col] + (row % 2) * 8 - 4, BOARD[1] + 80 + row * 120


@functools.lru_cache(None)
def hand():
    def draw(d):
        d.poly([(140, 70), (420, 40), (420, 150), (140, 130)], fill=(70, 90, 130))      # sleeve
        d.rect(120, 64, 160, 136, fill=(240, 240, 236), r=8)                               # cuff
        d.ell(90, 100, 44, 38, fill=(234, 190, 160))                                     # hand
        d.ell(56, 84, 18, 12, fill=(234, 190, 160))                                       # thumb
    return sprite(420, 200, draw)


@functools.lru_cache(None)
def plant(stage):
    """stage 0..5: sprout, growing, full, wilting, dead, (5 = dead and dry)."""
    def draw(d):
        d.poly([(40, 150), (160, 150), (146, 250), (54, 250)], fill=(190, 96, 64))
        d.rect(32, 140, 168, 160, fill=(170, 84, 56), r=6)
        h = [30, 70, 120, 110, 80, 60][stage]
        col = [(110, 190, 90), (90, 176, 80), (70, 160, 70), (150, 160, 70), (150, 120, 70), (130, 104, 70)][stage]
        lean = [0, 0, 0, 14, 34, 50][stage]
        for i, dx in enumerate((-30, 0, 30)):
            tip = (100 + dx + lean * (1 if dx >= 0 else 0.6), 146 - h + abs(dx) * 0.4 + (lean * 0.6 if stage >= 3 else 0))
            d.line([(100, 146), tip], fill=col, width=7)
            if stage < 5:
                n = 1 + min(stage, 2)
                for j in range(n):
                    t = (j + 1) / (n + 1)
                    lx, ly = lerp(100, tip[0], t), lerp(146, tip[1], t)
                    d.ell(lx + (16 if i != 1 else -16), ly, 18, 9, fill=col)
            if stage == 2:
                d.ell(*tip, 10, fill=(240, 120, 140))
    return sprite(200, 260, draw)


@functools.lru_cache(None)
def cup():
    def draw(d):
        d.poly([(20, 10), (100, 10), (90, 120), (30, 120)], fill=(246, 244, 236))
        d.rect(16, 0, 104, 16, fill=(70, 60, 56), r=4)
        d.rect(26, 50, 94, 80, fill=(150, 100, 66))
    return sprite(120, 124, draw)


@functools.lru_cache(None)
def dust_layer():
    rnd = np.random.default_rng(5)
    a = np.zeros((H, W), np.uint8)
    pts = rnd.integers(0, [W, H], size=(9000, 2))
    a[pts[:, 1], pts[:, 0]] = 200
    im = Image.fromarray(a).filter(ImageFilter.GaussianBlur(1.2))
    a = np.asarray(im).astype(np.float32) * 1.8
    grey = Image.new("RGBA", (W, H), (210, 204, 190, 0))
    grey.putalpha(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)))
    haze = Image.new("RGBA", (W, H), (190, 180, 160, 40))
    haze.alpha_composite(grey)
    return haze


@functools.lru_cache(None)
def cobweb():
    def draw(d):
        for a in range(0, 91, 15):
            r = math.radians(a)
            d.line([(0, 0), (math.cos(r) * 240, math.sin(r) * 240)], fill=(240, 240, 240, 180), width=2)
        for k in range(1, 6):
            pts = [(math.cos(math.radians(a)) * 46 * k, math.sin(math.radians(a)) * 46 * k) for a in range(0, 91, 15)]
            d.line(pts, fill=(240, 240, 240, 150), width=2)
    return sprite(250, 250, draw)


# ---------------------------------------------------------------- Dandy's map (the first purple in the film)
MAP_NODES = [(0.22, 0.25), (0.62, 0.2), (0.4, 0.55), (0.8, 0.55), (0.25, 0.85), (0.62, 0.86)]
MAP_EDGES = [(0, 2), (1, 2), (1, 3), (2, 4), (2, 5), (3, 5)]


def map_xy(i, rect=BOARD):
    x0, y0, x1, y1 = rect
    u, v = MAP_NODES[i]
    return x0 + (x1 - x0) * u, y0 + (y1 - y0) * v


def dandy_map(img, reveal, lit, rect=BOARD, glow=1.0):
    """reveal 0..1 brings the map up; lit[i] 0..1 lights node i."""
    if reveal <= 0:
        return
    x0, y0, x1, y1 = rect
    S.put_sprite(img, S.GLOW_P, (x0 + x1) / 2, (y0 + y1) / 2, scale=1.5, alpha=0.9 * reveal * glow)
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle((x0, y0, x1, y1), radius=14, fill=(26, 14, 50, int(255 * reveal)), outline=DANDY_HI + (int(255 * reveal),), width=5)
    for a, b in MAP_EDGES:
        pa, pb = map_xy(a, rect), map_xy(b, rect)
        d.line((*pa, *pb), fill=S.SOFT + (int(200 * reveal),), width=5)
    for i in range(len(MAP_NODES)):
        cx, cy = map_xy(i, rect)
        l = lit[i] if i < len(lit) else 0.0
        if l > 0:
            S.put_sprite(img, S.GLOW_P, cx, cy, scale=0.45, alpha=l)
        d = ImageDraw.Draw(img, "RGBA")
        col = mix((70, 44, 120), DANDY_HI, l)
        d.rounded_rectangle((cx - 58, cy - 32, cx + 58, cy + 32), radius=12, fill=col + (int(255 * reveal),), outline=S.SOFT + (int(255 * reveal),), width=3)
        for j in range(2):
            d.rounded_rectangle((cx - 40, cy - 14 + j * 18, cx - 40 + (60 if j else 80), cy - 6 + j * 18), radius=3, fill=(235, 225, 255, int(220 * reveal)))
        if l > 0.5:
            d.line([(cx + 30, cy - 4), (cx + 38, cy + 6), (cx + 50, cy - 12)], fill=(255, 255, 255, int(255 * reveal)), width=5)


# ---------------------------------------------------------------- timing (seconds in Charlie's recording)
T = dict(
    title_out=0.75, lapse1=1.0,
    punch=4.49, terminal=5.29, pc=5.78, laptop=6.19, agent=7.44,
    whip=9.45, whip_land=10.45,
    lapse2=11.44, lapse2_end=16.6, drag=14.89,
    split=17.16, twenty_ten=20.94,
    ship0=22.13, lunch=24.0, notes_fall=24.74, noon=26.19,
    coding=26.98, gust=28.14, reveal=28.63,
    with_dandy=29.84, live_map=31.33, agents=(32.92, 33.66, 34.34),
    end=35.6, total=39.14,
)
CUTS = [("code", 0.0), ("whip", T["whip"]), ("plan", T["whip_land"]), ("split", T["split"]), ("dandy", T["with_dandy"]), ("end", T["end"])]
START = {sid: at for sid, at in CUTS}
DUR = {sid: round((CUTS[i + 1][1] if i + 1 < len(CUTS) else T["total"]) - at, 3) for i, (sid, at) in enumerate(CUTS)}
STILL = 0.4
ERA_AT = [0.0, T["terminal"], T["pc"], T["laptop"], T["agent"]]


def era_at(tg):
    e = 0
    for i, at in enumerate(ERA_AT):
        if tg >= at:
            e = i
    return e


# ---------------------------------------------------------------- the two corners, drawn whole
def lapse(tg, a, b, days):
    """Time-lapse clock between tg=a and tg=b: returns (days elapsed, night 0..1)."""
    p = clamp((tg - a) / (b - a)) if b > a else 0.0
    dd = days * p
    night = 0.5 - 0.5 * math.cos(dd * 2 * math.pi) if 0 < p < 1 else 0.0
    return dd, night


def coding_panel(tg):
    e = era_at(tg)
    dd, night = lapse(tg, T["lapse1"], T["agent"], 9)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    sky(img, night, tg)
    img.alpha_composite(room(e))
    flash = max(0.0, 1 - (tg - ERA_AT[e]) / 0.18) if e > 0 else 0.0
    pop_ = 1 + 0.06 * math.sin(clamp((tg - ERA_AT[e]) / 0.3) * math.pi) if e > 0 else 1.0
    m = machine(e)
    if abs(pop_ - 1) > 0.005:
        m = m.resize((int(W * pop_), int(H * pop_)), Image.BILINEAR)
        img.alpha_composite(m, (int(W / 2 - m.width / 2), int(DESK_Y - DESK_Y * pop_)) if False else (int(W / 2 - m.width / 2), int(DESK_Y * (1 - pop_))))
    else:
        img.alpha_composite(m)
    screen(img, e, tg - ERA_AT[e])
    if e == 0 and tg >= T["punch"]:   # punch cards fan out on the word
        p = ease_out((tg - T["punch"]) / 0.4)
        for i in range(5):
            put(img, card_spr(), 330 + i * 30 * p, 1150 - i * 10 * p, rot=(i - 2) * 8 * p, alpha=p)
    page = 1 + int(dd * 30) % 31
    calendar(img, page, flip=(dd * 30) % 1 if 0 < dd < 9 else 0)
    clock(img, (dd * 1440) % 720 if dd else 600)
    img = night_wash(img, night)
    if flash > 0:
        img = Image.blend(img, Image.new("RGBA", img.size, (255, 255, 255, 255)), 0.6 * flash)
    return img


@functools.lru_cache(None)
def card_spr():
    def draw(d):
        d.rect(0, 0, 180, 80, fill=(244, 236, 206), r=4, outline=(200, 186, 150), width=2)
        d.poly([(0, 0), (18, 0), (0, 18)], fill=(0, 0, 0, 0))
        for i in range(30):
            d.rect(14 + (i * 37) % 150, 14 + (i * 13) % 52, 18 + (i * 37) % 150, 22 + (i * 13) % 52, fill=(60, 50, 40))
    return sprite(180, 80, draw)


def plan_panel(tg, wall_year=None, notes_state=None, board_map=None):
    """notes_state: per note (dx, dy, rot, alpha, red). board_map: (reveal, lit)."""
    dd, night = lapse(tg, T["lapse2"], T["lapse2_end"], 9)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    sky(img, night, tg)
    img.alpha_composite(plan_room())
    life = clamp((tg - T["lapse2"]) / (T["lapse2_end"] - T["lapse2"])) if tg >= T["lapse2"] else 0.0
    if tg > T["lapse2_end"]:
        life = 1.0
    if board_map:
        dandy_map(img, *board_map)
    moving = 0 if not notes_state else None
    for k, (col, row, ci, seed) in enumerate(NOTES):
        x, y = note_xy(col, row)
        st = notes_state[k] if notes_state else (0, 0, 0, 1, False)
        dx, dy, rot, a, red = st
        if notes_state is None and k == 1:   # the same card, dragged over and over
            cyc = ((tg - T["whip_land"]) % 1.6) / 1.6 if tg > T["whip_land"] else 0
            p = smooth(clamp(cyc / 0.7))
            dx, dy = (COLX[1] - COLX[0]) * p, (note_xy(1, 2)[1] - y) * p
            if cyc > 0.85:
                a = 1 - (cyc - 0.85) / 0.15
            hx, hy = x + dx, y + dy
        put(img, note(NOTE_COLS[ci], seed, red), x + dx, y + dy, rot=rot, alpha=a)
    if notes_state is None and tg > T["whip_land"]:
        put(img, hand(), hx + 200, hy + 20, alpha=1.0)
    stage = min(5, int(life * 6.99)) if life < 1 else 5
    if life > 0 and life < 1:
        stage = int(life * 6 * 2) % 6   # it grows and dies, twice
    put(img, plant(stage if tg >= T["lapse2"] else 0), 180, DESK_Y + 4, anchor="foot")
    ncups = int(life * 9) if tg >= T["lapse2"] else 1
    for i in range(max(1, ncups)):
        put(img, cup(), 880 + (i % 3) * 14 - 14, DESK_Y + 2 - i * 44, rot=(i % 2) * 4 - 2, anchor="foot")
    page = 1 + int(dd * 30) % 31
    if wall_year:
        calendar(img, 0, label=wall_year)
    else:
        calendar(img, page, flip=(dd * 30) % 1 if 0 < dd < 9 else 0)
    clock(img, (dd * 1440) % 720 if dd else 600)
    if life > 0:
        img.alpha_composite(Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 0)), dust_layer(), min(1.0, life)))
        put(img, cobweb(), 125, 125, alpha=life)
        put(img, cobweb().transpose(Image.FLIP_LEFT_RIGHT), W - 125, 125, alpha=max(0, life - 0.3))
    img = night_wash(img, night, lamp_xy=(560, 980))
    return img


def view(panel, zoom, cx, cy):
    """A camera on a panel: zoom >= 1 about (cx, cy)."""
    w, h = W / zoom, H / zoom
    x0 = clamp(cx - w / 2, 0, W - w)
    y0 = clamp(cy - h / 2, 0, H - h)
    return panel.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + w, y0 + h))


# ---------------------------------------------------------------- the year odometer
def odometer(img, year, cx, cy, size=1.0, alpha=1.0, glow=0.0):
    """Four rolling digits. year may be fractional; each digit rolls into the next."""
    dw, dh = 96 * size, 132 * size
    x0 = cx - dw * 2 - 6 * size
    d = ImageDraw.Draw(img, "RGBA")
    if glow > 0:
        S.put_sprite(img, S.GLOW_P, cx, cy, scale=1.0 * size, alpha=glow)
    d.rounded_rectangle((x0 - 14 * size, cy - dh / 2 - 12 * size, x0 + dw * 4 + 26 * size, cy + dh / 2 + 12 * size), radius=18 * size,
                        fill=(20, 18, 26, int(235 * alpha)), outline=(240, 236, 226, int(200 * alpha)), width=max(2, int(4 * size)))
    f = inter(int(104 * size), "Black")
    for i in range(4):
        place = 10 ** (3 - i)
        v = year / place
        dig = int(v) % 10
        frac = v - int(v)
        if i < 3:   # higher digits only roll while the one below wraps
            low = year % place
            frac = clamp((low - (place - 1)) / 1.0) if place > 1 else frac
        else:
            frac = year - int(year)
        bx = x0 + i * (dw + 4 * size)
        cell = Image.new("RGBA", (int(dw), int(dh)), (40, 36, 46, int(255 * alpha)))
        cd = ImageDraw.Draw(cell)
        for k, n in ((0, dig), (1, (dig + 1) % 10)):
            yy = dh / 2 - frac * dh + k * dh
            cd.text((dw / 2, yy), str(n), font=f, fill=(250, 246, 236, int(255 * alpha)), anchor="mm")
        g = np.zeros((int(dh), 1), np.float32)
        g[:, 0] = np.abs(np.linspace(-1, 1, int(dh))) ** 2 * 110
        shade = Image.fromarray(np.repeat(g, int(dw), 1).astype(np.uint8))
        cell.alpha_composite(Image.merge("RGBA", (Image.new("L", cell.size, 0),) * 3 + (shade,)))
        img.alpha_composite(cell, (int(bx), int(cy - dh / 2)))


def odo_box(cx, cy, size=1.0):
    dw, dh = 96 * size, 132 * size
    x0 = cx - dw * 2 - 6 * size
    return (x0 - 14 * size, cy - dh / 2 - 12 * size, x0 + dw * 4 + 26 * size, cy + dh / 2 + 12 * size)


ODO = (540, 345)
ODO_SPLIT = [(270, 330), (810, 330)]


def year_code(tg):
    """1965 creeping forward, then a jump to each era's year on the word that names it."""
    if tg < T["punch"]:
        return 1965 + 4 * smooth(clamp((tg - T["lapse1"]) / (T["punch"] - T["lapse1"])))
    keys = [(T["punch"], 1969, 1970), (T["terminal"], 1970, 1980), (T["pc"], 1980, 1995), (T["laptop"], 1995, 2010), (T["agent"], 2010, 2026)]
    at, ya, yb = [k for k in keys if k[0] <= tg][-1]
    return ya + (yb - ya) * smooth(clamp((tg - at) / 0.35))


# ---------------------------------------------------------------- scenes
def s_code(t, dur, tg):
    z = 1.25 + 0.12 * smooth(tg / T["whip"])
    img = view(coding_panel(tg), z, 540, lerp(900, 960, smooth(tg / T["whip"])))
    odometer(img, year_code(tg), *ODO)
    a = 1 - ease_out((tg - T["title_out"]) / 0.35)
    if a > 0:
        headline(img, ["Coding changed.", "Planning didn't."], 640, 96, alpha=a)
    return img


def headline(img, lines, y, size, alpha=1.0):
    d = ImageDraw.Draw(img, "RGBA")
    f = inter(size, "Black")
    b = headline_box(lines, y, size)
    d.rounded_rectangle((b[0] - 30, b[1] - 24, b[2] + 30, b[3] + 20), radius=28, fill=(20, 18, 26, int(200 * alpha)))
    for i, line in enumerate(lines):
        d.text((W / 2, y + i * size * 1.15 + size * 0.55), line, font=f, fill=(255, 252, 244, int(255 * alpha)), anchor="mm",
               stroke_width=int(size * 0.09), stroke_fill=(20, 18, 26, int(255 * alpha)))


def headline_box(lines, y, size):
    f = inter(size, "Black")
    w = max(f.getlength(line) for line in lines) + size * 0.2
    return (W / 2 - w / 2, y - size * 0.05, W / 2 + w / 2, y + len(lines) * size * 1.15)


def hblur(img, amount):
    """Horizontal motion blur: the average of shifted copies."""
    if amount < 2:
        return img
    arr = np.asarray(img.convert("RGB")).astype(np.float32)
    n = 9
    acc = np.zeros_like(arr)
    for i in range(n):
        sh = int((i / (n - 1) - 0.5) * amount)
        acc += np.roll(arr, sh, axis=1)
    return Image.fromarray((acc / n).astype(np.uint8)).convert("RGBA")


def s_whip(t, dur, tg):
    """A whip-pan to the other side of the desk; the year snaps back to 1965 as it lands."""
    p = smooth(clamp((tg - (T["whip"] + 0.15)) / 0.55))
    speed = math.sin(p * math.pi)
    left = view(coding_panel(min(tg, T["whip"] + 0.2)), 1.37, 540, 960)
    right = view(plan_panel(T["whip_land"]), 1.25, 540, 900)
    strip = Image.new("RGBA", (W * 2, H))
    strip.paste(left, (0, 0))
    strip.paste(right, (W, 0))
    ox = int(p * W)
    img = strip.crop((ox, 0, ox + W, H))
    img = hblur(img, 260 * speed)
    yr = 2026 if p < 0.5 else 1965
    odometer(img, yr, *ODO, alpha=1 - speed * 0.7)
    return img


def s_plan(t, dur, tg):
    z = 1.25 + 0.12 * smooth((tg - T["whip_land"]) / (T["split"] - T["whip_land"]))
    img = view(plan_panel(tg), z, 540, 920)
    if tg < T["lapse2"]:
        yr = 1965
    else:
        yr = 1965 + 61 * smooth(clamp((tg - T["lapse2"]) / (T["lapse2_end"] - T["lapse2"])))
    odometer(img, yr, *ODO)
    return img


HALF = 540


def half(panel, cx=540, cy=900, zoom=1.25):
    """The middle of a panel, one half-screen wide."""
    w, h = HALF / zoom, H / zoom
    return panel.resize((HALF, H), Image.BILINEAR, box=(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2))


def notes_wrong(tg):
    """Notes go red and fall off, one at a time, landing by noon. After the gust, the rest blow away."""
    out = []
    order = [3, 0, 5, 1, 4]
    for k in range(len(NOTES)):
        st = [0, 0, 0, 1, False]
        if k in order:
            at = lerp(T["notes_fall"], T["noon"] - 0.2, order.index(k) / (len(order) - 1))
            red_at = at - 0.5
            if tg >= red_at:
                st[4] = True
                st[2] = 6 * math.sin((tg - red_at) * 30) * max(0.0, 1 - (tg - red_at) / 0.5)
            if tg >= at:
                f = tg - at
                st[1] = 1400 * f * f
                st[2] = 50 * f * (1 if k % 2 else -1)
        if tg >= T["gust"]:
            f = tg - T["gust"] - 0.05 * k
            if f > 0:
                st[0] = 2200 * f * f
                st[1] += -200 * f
                st[2] += 200 * f
        out.append(tuple(st))
    return out


def s_split(t, dur, tg):
    slam = clamp((tg - T["split"]) / 0.35)
    bounce = 1 - smooth(slam) + 0.06 * math.sin(clamp((tg - T["split"] - 0.35) / 0.3) * math.pi)
    stuck = tg >= T["twenty_ten"] - 0.1
    reveal = smooth((tg - T["reveal"]) / 0.6)
    right_panel = plan_panel(tg, wall_year="2010" if stuck else None, notes_state=notes_wrong(tg), board_map=(reveal, [0] * 6) if reveal > 0 else None)
    noon_t = clamp((tg - T["ship0"]) / (T["noon"] - T["ship0"]))
    minutes = 540 + 180 * noon_t   # nine to noon
    left = coding_panel(T["agent"] + 0.6 + (tg - T["split"]) * 0.8)
    clock(left, minutes)
    clock(right_panel, minutes, red=clamp((tg - T["noon"]) / 0.2) * (1 - clamp((tg - T["noon"] - 0.6) / 0.5)))
    img = Image.new("RGBA", (W, H), (12, 10, 16, 255))
    lh, rh = half(left), half(right_panel)
    img.paste(lh, (int(-HALF * bounce), 0))
    img.paste(rh, (int(HALF + HALF * bounce), 0))
    if tg >= T["coding"]:   # "coding changed": the left side brightens for a beat
        g = max(0.0, 1 - abs(tg - T["coding"] - 0.3) / 0.6)
        S.put_sprite(img, S.HALO_C, 270, 980, scale=2.2, alpha=0.5 * g)
    if tg >= T["gust"]:     # wind lines across the right half
        d = ImageDraw.Draw(img, "RGBA")
        g = clamp((tg - T["gust"]) / 0.8) * (1 - clamp((tg - T["gust"] - 0.8) / 0.4))
        for i in range(9):
            x = HALF + ((tg - T["gust"]) * 2400 + i * 170) % 900 - 300
            y = 700 + i * 60
            d.line((x, y, x + 200, y - 8), fill=(255, 255, 255, int(150 * g)), width=5)
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle((HALF - 5, 0, HALF + 5, H), fill=(250, 248, 240, int(255 * slam)))
    odometer(img, 2026, *ODO_SPLIT[0], size=0.62, alpha=slam)
    ry = 2010 if stuck else 2026
    odometer(img, ry, *ODO_SPLIT[1], size=0.62, alpha=slam)
    n = int(clamp((tg - T["ship0"]) / (T["lunch"] - T["ship0"])) * 10) if tg >= T["ship0"] else 0
    if n > 0:
        shipped(img, n, 270, 1240, pop=max(0.0, 1 - (tg - (T["ship0"] + (n - 1) * (T["lunch"] - T["ship0"]) / 10)) / 0.25))
    return img


def shipped(img, n, cx, cy, pop=0.0):
    s = 1 + 0.18 * pop
    d = ImageDraw.Draw(img, "RGBA")
    b = shipped_box(cx, cy, n)
    b = (cx - (cx - b[0]) * s, cy - (cy - b[1]) * s, cx + (b[2] - cx) * s, cy + (b[3] - cy) * s)
    d.rounded_rectangle(b, radius=30 * s, fill=(30, 150, 90, 240), outline=(230, 255, 240), width=4)
    d.line([(b[0] + 30 * s, cy), (b[0] + 46 * s, cy + 16 * s), (b[0] + 74 * s, cy - 18 * s)], fill=(255, 255, 255), width=int(9 * s), joint="curve")
    d.text((b[0] + 96 * s, cy), str(n), font=inter(int(60 * s), "Black"), fill=(255, 255, 255), anchor="lm")


def shipped_box(cx, cy, n):
    w = 96 + inter(60, "Black").getlength(str(n)) + 26
    return (cx - w / 2, cy - 42, cx + w / 2, cy + 42)


def s_dandy(t, dur, tg):
    """The divider melts; the agent's finished work lights the map across the room."""
    lit = [0.0] * 6
    order = [0, 2, 4, 1, 3, 5]
    for k, at in enumerate([T["live_map"]] + list(T["agents"]) + [T["agents"][2] + 0.4, T["agents"][2] + 0.8]):
        lit[order[k]] = clamp((tg - at - 0.35) / 0.3)
    pulse_map = max(0.0, 1 - abs(tg - T["live_map"] - 0.2) / 0.5)
    right_panel = plan_panel(tg, wall_year="2026" if tg >= T["with_dandy"] + 0.3 else "2010", notes_state=[(4000, 0, 0, 0, False)] * len(NOTES),
                             board_map=(1.0, lit, BOARD, 1 + pulse_map))
    left = coding_panel(T["agent"] + 0.6 + (tg - T["split"]) * 0.8)
    clock(left, 720)
    clock(right_panel, 720)
    img = Image.new("RGBA", (W, H))
    img.paste(half(left), (0, 0))
    img.paste(half(right_panel), (HALF, 0))
    melt = smooth((tg - T["with_dandy"]) / 0.8)
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle((HALF - 5, 0, HALF + 5, H), fill=(250, 248, 240, int(255 * (1 - melt))))
    if melt > 0:
        S.put_sprite(img, S.GLOW_P, HALF, 980, scale=1.6, alpha=0.5 * melt)
    for k, at in enumerate(T["agents"]):   # a pulse from the agent's screen to the piece it just finished
        p = clamp((tg - at) / 0.45)
        if 0 < p < 1:
            tx, ty = map_xy(order[k + 1])
            tx, ty = HALF + (tx - 324) * 1.25, (ty - 132) * 1.25
            sx, sy = 300, 1040
            x, y = lerp(sx, tx, smooth(p)), lerp(sy, ty, smooth(p)) - 120 * math.sin(p * math.pi)
            S.put_sprite(img, S.GLOW_P, x, y, scale=0.4, alpha=1.0)
            ImageDraw.Draw(img, "RGBA").ellipse((x - 12, y - 12, x + 12, y + 12), fill=(255, 255, 255))
    ry = 2010 + 16 * smooth(clamp((tg - T["with_dandy"]) / 0.5))
    odometer(img, 2026, *ODO_SPLIT[0], size=0.62)
    odometer(img, ry, *ODO_SPLIT[1], size=0.62, glow=0.6 * melt)
    _last["img"] = img
    return img


_last = {}


def s_end(t, dur, tg):
    """The shared end card, without Dandy Man."""
    last = _last.get("img") or s_dandy(0, 1, T["end"] - 0.01)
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


FNS = dict(code=s_code, whip=s_whip, plan=s_plan, split=s_split, dandy=s_dandy, end=s_end)
SCENES = [(sid, DUR[sid], FNS[sid]) for sid, _ in CUTS]
CAPTIONS = []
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
        if sid in ("code", "whip", "plan"):
            laid.append(el("year", "2026", odo_box(*ODO)))
        if sid == "code":
            laid.append(el("title", "Coding changed. Planning didn't.", headline_box(["Coding changed.", "Planning didn't."], 640, 96), role="headline",
                           lines=["Coding changed.", "Planning didn't."], exit_at=T["title_out"] + 0.35))
        if sid in ("split", "dandy"):
            laid += [el("year left", "2026", odo_box(*ODO_SPLIT[0], 0.62)), el("year right", "2010", odo_box(*ODO_SPLIT[1], 0.62))]
        if sid == "split":
            laid.append(el("shipped", "10", shipped_box(270, 1240, 10), enter_at=T["ship0"] - starts["split"]))
        out.append(dict(id=sid, type="stage", duration=durs[sid], laid_out=laid + caps(sid)))
    return out


def events(starts, durs):
    """Light touches only: Charlie's own music is in the recording."""
    ev = []
    for i in range(14):   # the odometer rattling through the first decade
        ev.append((T["lapse1"] + i * 0.25, "tick", dict(gain=0.12), -0.2))
    for k, at in enumerate([T["punch"], T["terminal"], T["pc"], T["laptop"], T["agent"]]):
        ev.append((at, "pop", dict(gain=0.3, f=300 + 120 * k), 0.0))
        ev.append((at, "tick", dict(gain=0.22), 0.0))
    ev += [(T["agent"] + 0.2, "chime", dict(gain=0.2, f0=1175), 0.0), (T["whip"] + 0.15, "whoosh", dict(gain=0.42, dur=0.6), 0.0),
           (T["whip_land"] - 0.05, "pop", dict(gain=0.32, f=140), 0.0)]
    for i in range(20):   # the same time-lapse on the planning side, faster rattle
        ev.append((T["lapse2"] + i * 0.25, "tick", dict(gain=0.12), 0.2))
    ev += [(T["split"], "pop", dict(gain=0.44, f=110), 0.0), (T["split"] + 0.05, "whoosh", dict(gain=0.3, dur=0.35), 0.0),
           (T["twenty_ten"] - 0.1, "pop", dict(gain=0.36, f=160), 0.5)]
    for k in range(10):
        ev.append((T["ship0"] + k * (T["lunch"] - T["ship0"]) / 10, "pop", dict(gain=0.2, f=700 + 40 * k), -0.5))
    for k in range(5):
        ev.append((lerp(T["notes_fall"], T["noon"] - 0.2, k / 4), "tick", dict(gain=0.24), 0.5))
    ev += [(T["noon"], "chime", dict(gain=0.32, f0=523), 0.5), (T["coding"] + 0.1, "zip", dict(gain=0.16), -0.5),
           (T["gust"], "whoosh", dict(gain=0.45, dur=0.9), 0.5), (T["reveal"] + 0.1, "chime", dict(gain=0.3, f0=784), 0.5),
           (T["with_dandy"], "whoosh", dict(gain=0.24, dur=0.7), 0.0), (T["live_map"] + 0.2, "chime", dict(gain=0.24, f0=988), 0.4)]
    for k, at in enumerate(T["agents"]):
        ev.append((at, "zip", dict(gain=0.16), -0.3))
        ev.append((at + 0.4, "pop", dict(gain=0.26, f=660 + 80 * k), 0.4))
    ev.append((T["end"] + 0.2, "chime", dict(gain=0.3, f0=660), 0.0))
    return ev


SPEC = dict(video_dir=VIDEO, slug="18-planning", look_tag="room", look="two-corner room", end_card="without Dandy Man", scenes=SCENES,
            captions=CAPTIONS, qa_scenes=qa_scenes, events=events, still_s=STILL, voiceover=VO)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--final", action="store_true")
    a = ap.parse_args()
    sys.exit(0 if S.render_video(SPEC, a.preview, a.stills, a.final) else 1)
