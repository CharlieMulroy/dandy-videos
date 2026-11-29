"""Video 20, Who's Keeping the Plan?: the first paid ad. Square 1080x1080 (LinkedIn feed) and vertical 1080x1920.

Usage:  python3 videos/20-ad-plan/ad/render_ad.py [--preview] [--stills] [--final] [--canvas square|vertical|both]

A straight pitch, no metaphor, built to play muted. Three agent windows type fast; each wipes clean (a fresh
session) while a tracker board between them goes stale. The windows dock on the left, the board turns into the
Dandy map, cables plug the agents in, light runs map to agent (they read it) and agent to map (they update it),
and the finished pieces tick to done. The agents step away and the map shows the whole project at a glance.
End card without Dandy Man, with "Book a demo".

One 1080x620 visual stage is drawn per frame and placed into both canvases; the key phrase and captions are laid
out per canvas. Shared pieces come from render/stage.py (void, edges, sounds) and render/finish.py; QA runs
render/checks.py on both canvases before any frame is drawn. Scene times are draft targets until Charlie records
(voiceover/ad.json: file, offset_s, durations, lines, as in 18).
"""
import argparse
import functools
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO = os.path.abspath(os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(VIDEO, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "render"))
import stage as S  # noqa: E402
from stage import clamp, ease_out, smooth, lerp, mix, spring, wrap  # noqa: E402
from finish import finish  # noqa: E402
from checks import run_all  # noqa: E402

C = S.CONTRACT
FPS = S.FPS
VO = os.path.join(VIDEO, "voiceover", "ad.json")
SLUG = "20-ad-plan"
PURPLE, PURPLE_HI, SOFT, TEXT, GOLD, WARN, CARD = S.PURPLE, S.PURPLE_HI, S.SOFT, S.TEXT, S.GOLD, S.WARN, S.CARD
CYAN = S.CHECKER
VW, VH = 1080, 620                                   # the visual stage
MARGIN = int(1080 * C["layout"]["outer_margin_pct_of_short_edge"])
CANVAS = {
    "square": dict(w=1080, h=1080, vis_y=270, phrase_y=96, phrase_size=60, hook_size=66, cap=40,
                   safe=(MARGIN, MARGIN, 1080 - MARGIN, 1080 - MARGIN)),
    "vertical": dict(w=1080, h=1920, vis_y=600, phrase_y=300, phrase_size=78, hook_size=88, cap=44,
                     safe=(MARGIN, C["layout"]["vertical_safe_top_px"], 1080 - MARGIN, 1920 - C["layout"]["vertical_safe_bottom_px"])),
}


@functools.lru_cache(None)
def font(weight, size):
    return S.font(f"Inter-{weight}.otf", int(size))


# ---------------------------------------------------------------- timing (draft targets until Charlie records)
T = dict(
    hook_out=3.15,
    resets=(3.8, 4.25, 4.7), phrase_a=3.6, phrase_a_out=7.3,
    board_in=7.5, board_text=7.9, stale=8.6, phrase_b=7.6, phrase_b_out=10.4,
    dock=10.7, panel=10.8, nodes=11.4, edges=12.2, phrase_c=10.8, phrase_c_out=13.05,
    phrase_d=13.3, cables=14.6, reads=15.6, building=16.0, writes=17.6, done=(18.0, 18.35), phrase_d_out=19.2,
    away=19.5, center=19.5, phrase_e=19.7, states=(19.9, 21.2), deps=22.1, glance=23.7, phrase_e_out=26.0,
    end=26.2, total=29.5,
)
CUTS = [("hook", 0.0), ("scratch", 3.4), ("stale", 7.5), ("turn", 10.6), ("live", 13.2), ("overview", 19.4), ("end", T["end"])]
STILL = 0.4

DRAFT_CAPTIONS = [
    (0.3, 1.9, "Your team's AI agents build fast."), (1.95, 3.3, "But who's keeping the plan?"),
    (3.5, 5.2, "Every agent starts from scratch,"), (5.25, 6.4, "none of them know"), (6.4, 7.6, "what the others changed,"),
    (7.65, 10.3, "and your plan is out of date by lunch."),
    (10.7, 11.8, "Dandy is the planning tool"), (11.8, 13.2, "built for AI agents."), (13.3, 15.3, "Your project lives as one live map."),
    (15.4, 17.35, "Every agent reads it before it builds"), (17.4, 19.2, "and updates it when it's done."),
    (19.5, 20.8, "So you see what's built,"), (20.8, 22.0, "what's in progress,"), (22.05, 23.55, "and what depends on what,"),
    (23.6, 25.9, "without reading a line of code."),
    (26.4, 28.8, "Book a demo at dandylabs.dev."),
]

HOOK = ["Your agents build fast.", "Who's keeping the plan?"]
PHRASES = [  # text, scene, in, out
    ("Every session|starts from scratch.", "scratch", T["phrase_a"], T["phrase_a_out"]),
    ("The plan is stale|by lunch.", "stale", T["phrase_b"], T["phrase_b_out"]),
    ("The planning tool|built for AI agents.", "turn", T["phrase_c"], T["phrase_c_out"]),
    ("One live plan|your agents keep current.", "live", T["phrase_d"], T["phrase_d_out"]),
    ("See the whole project.|No code required.", "overview", T["phrase_e"], T["phrase_e_out"]),
]


# ---------------------------------------------------------------- the key phrase, per canvas
def fit(text_lines, size, max_w, weight="Black"):
    """Shrink until every line fits the safe width."""
    while size > 30 and max(font(weight, size).getlength(t) for t in text_lines) > max_w:
        size -= 2
    return size


def phrase_layout(cv, text, hook=False):
    max_w = cv["safe"][2] - cv["safe"][0] - 20
    if hook:
        lines = HOOK
        size = fit(lines, cv["hook_size"], max_w)
    else:
        lines = text.split("|")
        size = fit(lines, cv["phrase_size"], max_w)
    lh = size * 1.15
    w = max(font("Black", size).getlength(t) for t in lines)
    y = cv["phrase_y"]
    return lines, size, lh, (cv["w"] / 2 - w / 2, y, cv["w"] / 2 + w / 2, y + len(lines) * lh)


def draw_phrase(img, cv, text, alpha, hook=False, rise=0.0):
    if alpha <= 0.01:
        return
    lines, size, lh, box = phrase_layout(cv, text, hook)
    d = ImageDraw.Draw(img, "RGBA")
    f = font("Black", size)
    for i, line in enumerate(lines):
        col = SOFT if (i == len(lines) - 1 and len(lines) > 1) else TEXT
        d.text((cv["w"] / 2, box[1] + i * lh + 20 * rise), line, font=f, fill=col + (int(255 * alpha),), anchor="ma")


def phrase_alpha(tg, t_in, t_out):
    return min(ease_out((tg - t_in) / 0.3), 1 - ease_out((tg - (t_out - 0.25)) / 0.25))


# ---------------------------------------------------------------- pieces of the visual stage (stage coords)
CODE_COL = [(96, 212, 204), (240, 164, 86), (146, 222, 122), (206, 212, 226)]


def agent_window(img, cx, cy, w, h, written, seed, alpha=1.0, flash=0.0, linked=0.0):
    """A coding agent's session: a dark window whose lines type themselves. written: lines so far."""
    if alpha <= 0.01:
        return
    x0, y0 = cx - w / 2, cy - h / 2
    a = int(255 * alpha)
    if linked > 0:
        S.put_sprite(img, S.GLOW_P, cx, cy, scale=w / 360, alpha=0.55 * linked * alpha)
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle((x0 + 4, y0 + 10, x0 + w + 4, y0 + h + 12), radius=16, fill=(0, 0, 0, int(100 * alpha)))
    d.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=14, fill=(16, 18, 28, a), outline=mix((84, 90, 116), PURPLE_HI, linked) + (a,), width=3)
    tb = max(20, h * 0.17)
    d.rounded_rectangle((x0 + 3, y0 + 3, x0 + w - 3, y0 + tb), radius=12, fill=(36, 40, 56, a))
    r = tb * 0.17
    for i, c in enumerate(((240, 96, 86), (240, 190, 70), (96, 200, 112))):
        d.ellipse((x0 + 16 + i * 3.2 * r - r, y0 + tb / 2 + 1 - r, x0 + 16 + i * 3.2 * r + r, y0 + tb / 2 + 1 + r), fill=c + (a,))
    sx, sy, k = x0 + w - 18, y0 + tb / 2 + 1, tb * 0.3
    d.polygon([(sx, sy - k), (sx + k * 0.3, sy - k * 0.3), (sx + k, sy), (sx + k * 0.3, sy + k * 0.3), (sx, sy + k), (sx - k * 0.3, sy + k * 0.3),
               (sx - k, sy), (sx - k * 0.3, sy - k * 0.3)], fill=CYAN + (a,))
    lh = max(10, h * 0.1)
    rows = max(1, int((h - tb - 14) / lh))
    scroll = max(0, int(written) - rows)
    bar = max(5, lh * 0.48)
    for i in range(scroll, int(written) + 1):
        rr = random.Random(i * 31 + seed)
        ind, ww = rr.choice((0, 0, 1, 2)) * w * 0.06, rr.uniform(0.25, 0.68) * w
        frac = 1.0 if i < int(written) else written - int(written)
        yy = y0 + tb + 10 + (i - scroll) * lh
        if yy + bar > y0 + h - 6:
            break
        d.rounded_rectangle((x0 + 14 + ind, yy, x0 + 14 + ind + ww * frac, yy + bar), radius=3, fill=rr.choice(CODE_COL) + (a,))
    if flash > 0:   # a fresh session: the window blanks out
        d.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=14, fill=(255, 255, 255, int(200 * flash * alpha)))


BOARD = (290, 150, 790, 470)
BOARD_TEXT = "Updated 3 days ago"
BOARD_TEXT_SIZE = 28


def board_text_box():
    x0, y0 = BOARD[0] + 62, BOARD[1] + 16
    return (x0, y0, x0 + font("SemiBold", BOARD_TEXT_SIZE).getlength(BOARD_TEXT), y0 + BOARD_TEXT_SIZE * 1.2)


def board(img, alpha, stale, text_a):
    """A task tracker nobody has touched: three columns of cards, greying as it goes stale."""
    if alpha <= 0.01:
        return
    x0, y0, x1, y1 = BOARD
    a = int(255 * alpha)
    d = ImageDraw.Draw(img, "RGBA")
    panel = mix((228, 230, 238), (150, 152, 162), stale)
    d.rounded_rectangle((x0 + 6, y0 + 14, x1 + 6, y1 + 16), radius=18, fill=(0, 0, 0, int(110 * alpha)))
    d.rounded_rectangle((x0, y0, x1, y1), radius=18, fill=panel + (a,))
    d.rounded_rectangle((x0, y0, x1, y0 + 62), radius=18, fill=mix(panel, (0, 0, 0), 0.12) + (a,))
    d.rectangle((x0, y0 + 40, x1, y0 + 62), fill=mix(panel, (0, 0, 0), 0.12) + (a,))
    cx, cy = x0 + 36, y0 + 31                                                     # clock icon
    d.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), outline=(90, 92, 104, a), width=3)
    d.line((cx, cy, cx, cy - 9, cx, cy, cx + 7, cy + 3), fill=(90, 92, 104, a), width=3)
    if text_a > 0:
        b = board_text_box()
        d.text((b[0], b[1]), BOARD_TEXT, font=font("SemiBold", BOARD_TEXT_SIZE), fill=mix((70, 72, 84), (176, 30, 34), stale) + (int(255 * text_a * alpha),))
    colw = (x1 - x0 - 40) / 3
    rnd = random.Random(4)
    for c in range(3):
        cx0 = x0 + 20 + c * colw
        d.rounded_rectangle((cx0 + 6, y0 + 78, cx0 + colw - 6, y0 + 96), radius=6, fill=mix(panel, (0, 0, 0), 0.2) + (a,))
        for k in range(3 - (c == 2)):
            cy0 = y0 + 110 + k * 92
            red = clamp((stale - 0.25 - 0.12 * (c * 3 + k)) / 0.3) if (c + k) % 2 == 0 else 0.0
            d.rounded_rectangle((cx0 + 6, cy0, cx0 + colw - 6, cy0 + 76), radius=10, fill=mix((252, 252, 255), (190, 190, 198), stale) + (a,),
                                outline=mix((210, 212, 222), WARN, red) + (a,), width=3 if red > 0 else 2)
            d.rectangle((cx0 + 6, cy0 + 10, cx0 + 12, cy0 + 66), fill=mix(rnd.choice([(96, 160, 240), (240, 170, 70), (120, 200, 120)]), (150, 150, 160), stale) + (a,))
            for j in range(2):
                d.rounded_rectangle((cx0 + 22, cy0 + 18 + j * 22, cx0 + 22 + (colw - 50) * (0.9 - 0.3 * j), cy0 + 28 + j * 22), radius=4,
                                    fill=mix((150, 154, 170), (120, 122, 132), stale) + (a,))


# the Dandy map: five pieces of a project and what depends on what
NODES = dict(login=("Login", 470, 110), billing=("Billing", 830, 110), reports=("Reports", 650, 310),
             search=("Search", 470, 510), alerts=("Alerts", 830, 510))
ORDER = ["login", "billing", "reports", "search", "alerts"]
EDGES = [("login", "reports"), ("billing", "reports"), ("reports", "search"), ("reports", "alerts")]
NW, NH = 220, 88
SHIFT = -110                                          # the map's move to centre once the agents step away
PANEL = (320, 4, 980, 616)
DOCK = [(175, 110, "login"), (175, 310, "reports"), (175, 510, "search")]
DOCK_W, DOCK_H = 150, 96
TITLE_SIZE = 34


def nbox(key, dx=0.0):
    _, x, y = NODES[key]
    return (x - NW / 2 + dx, y - NH / 2, x + NW / 2 + dx, y + NH / 2)


def title_box(key, dx=0.0):
    b = nbox(key, dx)
    t = NODES[key][0]
    w = font("Bold", TITLE_SIZE).getlength(t)
    return (b[0] + 24, (b[1] + b[3]) / 2 - TITLE_SIZE * 0.62, b[0] + 24 + w, (b[1] + b[3]) / 2 + TITLE_SIZE * 0.62)


def map_node(img, key, dx, alpha, state=None, state_a=1.0, pulse=0.0, pop=1.0):
    if alpha <= 0.01:
        return
    b = nbox(key, dx)
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    s = spring(pop)
    b = (cx - NW / 2 * s, cy - NH / 2 * s, cx + NW / 2 * s, cy + NH / 2 * s)
    if pulse > 0:
        S.put_sprite(img, S.GLOW_P, cx, cy, scale=0.7, alpha=0.9 * pulse * alpha)
    a = int(255 * alpha)
    d = ImageDraw.Draw(img, "RGBA")
    edge = SOFT
    if state == "done":
        edge = mix(SOFT, PURPLE_HI, state_a)
    elif state == "building":
        edge = mix(SOFT, CYAN, state_a)
    edge = mix(edge, (255, 255, 255), 0.6 * pulse)
    d.rounded_rectangle((b[0] + 4, b[1] + 10, b[2] + 4, b[3] + 12), radius=18, fill=(0, 0, 0, int(100 * alpha)))
    d.rounded_rectangle(b, radius=18, fill=mix(CARD, PURPLE, 0.3 * pulse) + (a,), outline=edge + (a,), width=3)
    if s > 0.9:
        tb = title_box(key, dx)
        d.text((tb[0], tb[1]), NODES[key][0], font=font("Bold", TITLE_SIZE), fill=TEXT + (a,))
        ix, iy, r = b[2] - 34, cy, 15
        sa = int(255 * alpha * state_a)
        if state == "done":
            d.ellipse((ix - r, iy - r, ix + r, iy + r), fill=PURPLE_HI + (sa,))
            d.line((ix - 7, iy, ix - 2, iy + 6, ix + 8, iy - 6), fill=(255, 255, 255, sa), width=4)
        elif state == "building":
            d.ellipse((ix - r, iy - r, ix + r, iy + r), outline=CYAN + (sa,), width=4)
            rr = 6 + 2 * math.sin(pulse * 6)
            d.ellipse((ix - rr, iy - rr, ix + rr, iy + rr), fill=CYAN + (sa,))
        elif state == "next":
            d.ellipse((ix - r, iy - r, ix + r, iy + r), outline=SOFT + (sa,), width=4)


def panel(img, alpha, dx=0.0, glow=1.0):
    if alpha <= 0.01:
        return
    x0, y0, x1, y1 = PANEL
    x0, x1 = x0 + dx, x1 + dx
    S.put_sprite(img, S.GLOW_P, (x0 + x1) / 2, (y0 + y1) / 2, scale=1.8, alpha=0.45 * alpha * glow)
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle((x0, y0, x1, y1), radius=26, fill=(30, 18, 56, int(215 * alpha)), outline=PURPLE_HI + (int(200 * alpha),), width=3)
    hat = S.hat(40)
    if alpha < 0.99:
        hat = hat.copy()
        hat.putalpha(hat.split()[3].point(lambda v: int(v * alpha)))
    img.alpha_composite(hat, (int(x0 + 20), int(y0 + 14)))


def edge_boxes(a, b, dx):
    return nbox(a, dx), nbox(b, dx)


def cable(img, i, p, alpha=1.0, pulse=None, back=False):
    """Agent i's cable from its docked window to its piece of the map. pulse: 0..1 along it."""
    if p <= 0 or alpha <= 0.01:
        return
    x, y, key = DOCK[i]
    ax, ay = x + DOCK_W / 2, y
    nb = nbox(key)
    bx, by = nb[0], (nb[1] + nb[3]) / 2
    ex = lerp(ax, bx, ease_out(p))
    d = ImageDraw.Draw(img, "RGBA")
    d.line((ax, ay, ex, by), fill=PURPLE_HI + (int(120 * alpha),), width=14)
    d.line((ax, ay, ex, by), fill=SOFT + (int(240 * alpha),), width=4)
    if p >= 0.98:
        d.ellipse((bx - 8, by - 8, bx + 8, by + 8), fill=SOFT + (int(255 * alpha),))
    if pulse is not None and 0 < pulse < 1:
        q = smooth(pulse)
        px = lerp(bx, ax, q) if back else lerp(ax, bx, q)
        S.put_sprite(img, S.HALO, px, ay, scale=0.32, alpha=1.0)
        ImageDraw.Draw(img, "RGBA").ellipse((px - 9, ay - 9, px + 9, ay + 9), fill=(255, 255, 255, 255))


# ---------------------------------------------------------------- the stage at a moment
ROW = [(225, 330), (540, 330), (855, 330)]
SPREAD = [(205, 120), (875, 120), (540, 540)]
BIG = (270, 190)
SMALL = (230, 150)


def stage_frame(tg):
    img = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
    # where the three agent windows are
    p_spread = smooth((tg - 3.45) / 0.7)
    p_dock = smooth((tg - T["dock"]) / 0.7)
    win_a = 1 - smooth((tg - T["away"]) / 0.5)
    resets = T["resets"]
    if win_a > 0:
        for i in range(3):
            if p_dock > 0:
                (sx, sy), (dx_, dy_, _) = SPREAD[i], DOCK[i]
                x, y = lerp(sx, dx_, p_dock), lerp(sy, dy_, p_dock)
                w, h = lerp(SMALL[0], DOCK_W, p_dock), lerp(SMALL[1], DOCK_H, p_dock)
            else:
                x, y = lerp(ROW[i][0], SPREAD[i][0], p_spread), lerp(ROW[i][1], SPREAD[i][1], p_spread)
                w, h = lerp(BIG[0], SMALL[0], p_spread), lerp(BIG[1], SMALL[1], p_spread)
            since = tg - resets[i] if tg >= resets[i] else tg + 3.0
            written = since * (7 if tg < resets[i] else 5) + (i * 2 if tg < resets[i] else 0)
            flash = max(0.0, 1 - abs(tg - resets[i]) / 0.18) if abs(tg - resets[i]) < 0.18 else 0.0
            linked = clamp((tg - T["cables"] - 0.5) / 0.4)
            agent_window(img, x, y, w, h, written, i * 7 + 1, alpha=win_a, flash=flash, linked=linked)
    # the stale board, then the map it turns into
    board_a = clamp((tg - T["board_in"]) / 0.4) * (1 - clamp((tg - T["panel"]) / 0.5))
    board(img, board_a, clamp((tg - T["stale"]) / 1.4), clamp((tg - T["board_text"]) / 0.3))
    if tg >= T["panel"]:
        dxm = SHIFT * smooth((tg - T["center"]) / 0.8)
        pa = clamp((tg - T["panel"]) / 0.5)
        glance = math.sin(clamp((tg - T["glance"]) / 1.6) * math.pi)
        panel(img, pa, dxm, glow=1 + 0.8 * glance)
        for k, (a, b) in enumerate(EDGES):
            ep = clamp((tg - T["edges"] - 0.12 * k) / 0.45)
            ba, bb = edge_boxes(a, b, dxm)
            hot = math.sin(clamp((tg - T["deps"] - 0.3 * k) / 0.5) * math.pi)
            S.edge(img, ba, bb, p=ep, hot=hot)
            S.edge_pulse(img, ba, bb, (tg - T["deps"] - 0.3 * k) / 0.5)
        for k, key in enumerate(ORDER):
            pop = clamp((tg - T["nodes"] - 0.12 * k) / 0.45)
            map_node(img, key, dxm, 1.0 if pop > 0 else 0.0, *node_state(key, tg), pop=pop)
        if tg < T["away"] + 0.5:                          # cables and the light running along them
            for i in range(3):
                cp = clamp((tg - T["cables"] - 0.15 * i) / 0.5)
                ca = 1 - smooth((tg - T["away"]) / 0.4)
                pulse = None
                back = False
                if T["reads"] + 0.15 * i < tg < T["reads"] + 0.15 * i + 0.6:
                    pulse, back = (tg - T["reads"] - 0.15 * i) / 0.6, True
                elif T["writes"] + 0.15 * i < tg < T["writes"] + 0.15 * i + 0.6:
                    pulse = (tg - T["writes"] - 0.15 * i) / 0.6
                cable(img, i, cp, ca, pulse, back)
    return img


def node_state(key, tg):
    """(state, state_alpha, pulse) for a map piece at tg."""
    pulse = 0.0
    if key == "billing":
        return ("done", 1.0, 0.0)
    if key == "login":
        st = "done" if tg >= T["done"][0] else "building" if tg >= T["building"] else None
        pulse = math.sin(clamp((tg - T["done"][0]) / 0.5) * math.pi)
        return (st, 1.0, pulse)
    if key == "reports":
        st = "done" if tg >= T["done"][1] else "building" if tg >= T["building"] else None
        pulse = math.sin(clamp((tg - T["done"][1]) / 0.5) * math.pi)
        return (st, 1.0, pulse)
    if key == "search":
        return ("building" if tg >= T["building"] else None, 1.0, 0.5 + 0.5 * math.sin(tg * 4) if tg >= T["building"] else 0.0)
    if key == "alerts":
        return ("next" if tg >= T["states"][1] else None, clamp((tg - T["states"][1]) / 0.3), 0.0)
    return (None, 1.0, 0.0)


# ---------------------------------------------------------------- canvases
@functools.lru_cache(None)
def crop_box(name):
    cv = CANVAS[name]
    top = (1920 - cv["h"]) / 2
    return (0, int(top), 1080, int(top + cv["h"]))


def background(name, tg):
    bg = S.void(tg)
    if name == "square":
        bg = bg.crop(crop_box(name))
    return bg.convert("RGBA")


def compose(name, tg, st):
    cv = CANVAS[name]
    img = background(name, tg)
    img.alpha_composite(st, (0, cv["vis_y"]))
    if tg < T["hook_out"] + 0.3:
        a = 1.0 if tg < T["hook_out"] else 1 - ease_out((tg - T["hook_out"]) / 0.3)
        draw_phrase(img, cv, None, a, hook=True)
    for text, _, t_in, t_out in PHRASES:
        if t_in - 0.05 <= tg <= t_out + 0.05:
            pa = phrase_alpha(tg, t_in, t_out)
            draw_phrase(img, cv, text, pa, rise=1 - ease_out((tg - t_in) / 0.3))
    return img


def end_card(name, last, t):
    """The shared soft end card (no Dandy Man), with the ad's lines: dandylabs.dev and Book a demo."""
    cv = CANVAS[name]
    W, H = cv["w"], cv["h"]
    p = ease_out(t / 0.7)
    bg = last.convert("RGBA").filter(ImageFilter.GaussianBlur(int(18 * p)))
    bg.alpha_composite(Image.new("RGBA", bg.size, S._hex("background") + (int(226 * p),)))
    glow = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((W * 0.12, H * 0.22, W * 0.88, H * 0.78), fill=PURPLE + (int(120 * p),))
    bg.alpha_composite(glow.filter(ImageFilter.GaussianBlur(130)))
    lay = end_layout(name)
    a = ease_out((t - 0.3) / 0.5)
    if a > 0:
        hat = S.hat(lay["hat_h"]).copy()
        hat.putalpha(hat.split()[3].point(lambda v: int(v * a)))
        bg.alpha_composite(hat, (int(W / 2 - hat.width / 2), int(lay["hat_y"] + (1 - a) * 40)))
        d = ImageDraw.Draw(bg, "RGBA")
        d.text((W / 2, lay["word_y"]), "Dandy", font=lay["fw"], fill=TEXT + (int(255 * a),), anchor="ma")
        for i, (line, f, yy, gold) in enumerate(lay["lines"]):
            b = ease_out((t - 0.6 - 0.2 * i) / 0.45)
            d.text((W / 2, yy), line, font=f, fill=(GOLD if gold else SOFT) + (int(255 * b),), anchor="ma")
    return bg


@functools.lru_cache(None)
def end_layout(name):
    cv = CANVAS[name]
    W, H = cv["w"], cv["h"]
    sizes = C["type"]["vertical"]
    k = 1.0 if name == "vertical" else 0.82
    hat_h = int(200 * k)
    fw = S.font("Inter-Bold.otf", int(sizes["headline"] * 1.5 * k))
    fl = [S.font("Inter-Medium.otf", int(sizes["body"] * k)), S.font("Inter-SemiBold.otf", int(sizes["body"] * k))]
    total = hat_h + 52 + fw.size * 1.1 + 56 + fl[0].size * 1.2 + 52 + fl[1].size * 1.2
    top = (H - total) / 2 - (60 if name == "vertical" else 20)
    lay = dict(hat_h=hat_h, hat_y=top, fw=fw, word_y=top + hat_h + 52, lines=[])
    yy = lay["word_y"] + fw.size * 1.1 + 56
    for i, line in enumerate(C["copy_rules"]["end_card_lines_ad"]):
        lay["lines"].append((line, fl[i], yy, i == 1))
        yy += fl[i].size * 1.2 + 52
    return lay


def end_card_scene(name, duration):
    lay = end_layout(name)
    W = CANVAS[name]["w"]
    hw = S.hat(lay["hat_h"]).width
    laid = [dict(name="logo_hat", type="sprite", bbox=(W / 2 - hw / 2, lay["hat_y"], W / 2 + hw / 2, lay["hat_y"] + lay["hat_h"])),
            S.text_el("wordmark", "Dandy", (W / 2 - lay["fw"].getlength("Dandy") / 2, lay["word_y"], W / 2 + lay["fw"].getlength("Dandy") / 2,
                                            lay["word_y"] + lay["fw"].size * 1.1), role="headline")]
    for i, (line, f, yy, gold) in enumerate(lay["lines"]):
        lw = f.getlength(line)
        laid.append(S.text_el(f"end_line_{i}", line, (W / 2 - lw / 2, yy, W / 2 + lw / 2, yy + f.size * 1.15), gold=gold))
    return dict(id="end", type="end_card", duration=duration, laid_out=laid)


# ---------------------------------------------------------------- captions, per canvas
def caption_layout(cv, text):
    f = font("Bold", cv["cap"])
    lines = wrap(text, f, cv["safe"][2] - cv["safe"][0] - 40)
    lh, pad = f.size * 1.18, 20
    y = cv["safe"][3] - len(lines) * (lh + pad * 0.6) - 10
    w = max(f.getlength(l) for l in lines)
    box = (cv["w"] / 2 - w / 2 - pad, y - pad * 0.55, cv["w"] / 2 + w / 2 + pad, y + (len(lines) - 1) * (lh + pad * 0.6) + lh + pad * 0.3)
    return lines, f, lh, pad, y, box


def draw_caption(img, cv, captions, tg):
    cue = next((c for c in captions if c[0] <= tg < c[1]), None)
    if cue is None:
        return
    a = min(1.0, (tg - cue[0]) / 0.2, (cue[1] - tg) / 0.2)
    lines, f, lh, pad, y, _ = caption_layout(cv, cue[2])
    d = ImageDraw.Draw(img, "RGBA")
    for i, line in enumerate(lines):
        tw = d.textlength(line, font=f)
        x, yy = cv["w"] / 2 - tw / 2, y + i * (lh + pad * 0.6)
        d.rounded_rectangle((x - pad, yy - pad * 0.55, x + tw + pad, yy + lh + pad * 0.3), radius=14, fill=(8, 5, 16, int(200 * a)))
        d.text((x, yy), line, font=f, fill=TEXT + (int(255 * a),))


# ---------------------------------------------------------------- QA: the settled layout of every scene, per canvas
def qa_scenes(name, starts, durs, captions):
    cv = CANVAS[name]
    vy = cv["vis_y"]

    def off(b, dx=0.0):
        return (b[0] + dx, b[1] + vy, b[2] + dx, b[3] + vy)

    out = []
    for sid, _ in CUTS:
        if sid == "end":
            out.append(end_card_scene(name, durs["end"]))
            continue
        laid = []
        if sid == "hook":
            lines, _, _, box = phrase_layout(cv, None, hook=True)
            laid.append(S.text_el("hook", " ".join(lines), box, role="headline", lines=lines, exit_at=T["hook_out"] + 0.3))
        for text, psid, t_in, t_out in PHRASES:
            if psid == sid:
                lines, _, _, box = phrase_layout(cv, text)
                laid.append(S.text_el("phrase", text.replace("|", " "), box, role="headline", lines=lines, enter_at=t_in - starts[sid], exit_at=t_out - starts[sid]))
        if sid == "stale":
            laid.append(S.text_el("board", BOARD_TEXT, off(board_text_box()), enter_at=T["board_text"] - starts[sid]))
        if sid in ("turn", "live", "overview"):
            dx = SHIFT if sid == "overview" else 0.0
            for key in ORDER:
                laid.append(S.text_el(f"node {key}", NODES[key][0], off(title_box(key, dx)), enter_at=max(0, T["nodes"] - starts[sid])))
        for i, (s, e, tx) in enumerate(captions):
            t0, t1 = s - starts[sid], e - starts[sid]
            if t1 > 0 and t0 < durs[sid]:
                laid.append(dict(name=f"caption {i}", type="caption", bbox=caption_layout(cv, tx)[5], enter_at=max(0, t0), exit_at=min(durs[sid], t1)))
        out.append(dict(id=sid, type="stage", duration=durs[sid], laid_out=laid))
    return out


# ---------------------------------------------------------------- sound (light: Charlie's voice and music come later)
def events():
    ev = []
    for i in range(10):
        ev.append((0.2 + i * 0.3, "tick", dict(gain=0.12), -0.4 + 0.4 * (i % 3)))
    for k, at in enumerate(T["resets"]):
        ev.append((at, "pop", dict(gain=0.3, f=240 - 30 * k), -0.5 + 0.5 * k))
    ev += [(T["board_in"], "whoosh", dict(gain=0.24, dur=0.5), 0.0), (T["stale"] + 0.6, "pop", dict(gain=0.26, f=160), 0.0),
           (T["dock"], "whoosh", dict(gain=0.3, dur=0.6), -0.4), (T["panel"] + 0.2, "chime", dict(gain=0.3, f0=784), 0.0)]
    for k in range(5):
        ev.append((T["nodes"] + 0.12 * k, "pop", dict(gain=0.22, f=520 + 60 * k), -0.2 + 0.2 * k))
    for k in range(3):
        ev.append((T["cables"] + 0.15 * k, "zip", dict(gain=0.16), -0.5))
        ev.append((T["reads"] + 0.15 * k, "tick", dict(gain=0.2), -0.3))
        ev.append((T["writes"] + 0.15 * k, "tick", dict(gain=0.2), 0.3))
    for k, at in enumerate(T["done"]):
        ev.append((at, "chime", dict(gain=0.24, f0=988 + 120 * k), 0.2))
    ev += [(T["away"], "whoosh", dict(gain=0.26, dur=0.6), 0.0)]
    for k in range(4):
        ev.append((T["deps"] + 0.3 * k, "pop", dict(gain=0.18, f=700 + 70 * k), 0.0))
    ev += [(T["glance"], "chime", dict(gain=0.2, f0=1175), 0.0), (T["end"] + 0.2, "chime", dict(gain=0.3, f0=660), 0.0)]
    return ev


# ---------------------------------------------------------------- render
def render(names, preview=False, stills=False, final=False):
    vo = None
    if os.path.exists(VO):
        with open(VO) as f:
            vo = json.load(f)
    durs = {}
    for i, (sid, at) in enumerate(CUTS):
        nxt = CUTS[i + 1][1] if i + 1 < len(CUTS) else T["total"]
        durs[sid] = float((vo or {}).get("durations", {}).get(sid, round(nxt - at, 3)))
    starts, acc = {}, 0.0
    for sid, _ in CUTS:
        starts[sid] = acc
        acc += durs[sid]
    total = acc
    captions = DRAFT_CAPTIONS
    if vo and "lines" in vo:
        ln = vo["lines"]
        captions = [(s - 0.05, min(e + 0.3, ln[i + 1][0] - 0.08) if i + 1 < len(ln) else e + 0.3, tx) for i, (s, e, tx) in enumerate(ln)]
    out = os.path.join(VIDEO, "out")
    os.makedirs(out, exist_ok=True)
    ok = True
    for name in names:
        for c in captions:
            assert len(caption_layout(CANVAS[name], c[2])[0]) == 1, (name, c[2])
        qa = qa_scenes(name, starts, durs, captions)
        cvd = dict(w=CANVAS[name]["w"], h=CANVAS[name]["h"])
        problems = [f"{s}: {m}" for s, m in run_all(qa, cvd, C)]
        with open(os.path.join(out, f"qa-ad-{name}.json"), "w") as f:
            json.dump(dict(canvas=name, look="ad stage", duration=total, problems=problems, end_card="without Dandy Man, Book a demo",
                           checks=["check_layout", "check_copy", "check_gold", "check_end_card"],
                           scenes=[dict(id=s, start=round(starts[s], 2), duration=durs[s]) for s, _ in CUTS]), f, indent=2)
        if problems:
            ok = False
            print(f"QA FAILED ({name}):")
            for p in problems:
                print("  ", p)
    if not ok:
        return False
    step = 3 if preview else 1
    tmp = {n: tempfile.mkdtemp(prefix=f"dandy-ad-{n}-") for n in names}
    last = {}
    count = 0
    for sid, _ in CUTS:
        frames = int(round(durs[sid] * FPS))
        picks = {0, int(frames * 0.35), int(frames * 0.7), frames - 2}
        for i in range(frames):
            if i % step or (stills and i not in picks):
                continue
            t = i / FPS
            tg = starts[sid] + t
            st = stage_frame(tg) if sid != "end" else None
            for name in names:
                if sid == "end":
                    img = end_card(name, last[name], t)
                else:
                    img = compose(name, tg, st)
                    last[name] = img
                held = tg < STILL
                fr = finish(img.convert("RGBA"), t, 0.0 if held else tg - STILL, bloom=0.5, grain=0.0 if held else 2.0, vignette=0.32,
                            drift=0.0 if held else 0.3 * smooth((tg - STILL) / 1.2), zoom=1.02).convert("RGB")
                draw_caption(fr, CANVAS[name], captions, tg)
                if count == 0 and not stills:
                    fr.save(os.path.join(out, f"20-thumbnail-{name}.png"))
                if stills:
                    fr.save(os.path.join(out, f"still-{name}-{sid}-{t:04.1f}.png"))
                else:
                    fr.save(os.path.join(tmp[name], f"f{count:06d}.png"), compress_level=1)
            count += 1
    if stills:
        print("stills in", out)
        return True
    wav = os.path.join(out, "ad-bed.wav")
    S.build_bed(wav, total, events())
    for name in names:
        mp4 = os.path.join(out, f"{SLUG}-{name}.mp4")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS // step), "-i", os.path.join(tmp[name], "f%06d.png"), "-i", wav]
        if vo and vo.get("file") and not preview:
            hp = "" if vo.get("mixed") else "highpass=f=70,"
            fc = (f"[2:a]atrim=start={vo.get('offset_s', 0)},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
                  f"{hp}volume={vo.get('voice_db', 3)}dB,apad=whole_dur={total},asplit=2[v][vk];[1:a]volume={vo.get('bed_db', -6)}dB[b];"
                  f"[b][vk]sidechaincompress=threshold=0.03:ratio=4:attack=20:release=350[bd];"
                  f"[v][bd]amix=inputs=2:normalize=0:duration=longest,atrim=0:{total},afade=t=out:st={total - 1.0}:d=1.0,alimiter=limit=0.89:level=0[a]")
            cmd += ["-i", os.path.join(ROOT, vo["file"]), "-filter_complex", fc, "-map", "0:v", "-map", "[a]"]
        else:
            cmd += ["-map", "0:v", "-map", "1:a"]
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18" if final else "21", "-preset", "slow" if final else "medium",
                "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", mp4]
        subprocess.run(cmd, check=True)
        shutil.rmtree(tmp[name])
        print(f"rendered {mp4} ({total:.1f} s)")
    return True


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--canvas", default="both", choices=["square", "vertical", "both"])
    a = ap.parse_args()
    names = ["square", "vertical"] if a.canvas == "both" else [a.canvas]
    sys.exit(0 if render(names, a.preview, a.stills, a.final) else 1)
