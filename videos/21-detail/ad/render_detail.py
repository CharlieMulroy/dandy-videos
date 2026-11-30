"""Video 21, The Plan Nobody Wanted to Write. Vertical 1080x1920.

Usage:  python3 videos/21-detail/ad/render_detail.py [--stills] [--final]

A clean product pitch, no mascot. It opens on a backlog avalanche: dozens of near-empty tickets slide in and pile
up, then blow away to leave one. Its cursor types "TODO: add details later" and the due date goes overdue. It sits alone, then docks at the top while the same task appears below as a Dandy piece. An agent and a database plug
in underneath: real column names fly up from the database into Inputs, the agent writes Outputs, what it feeds and
its checks. A column is renamed in the database and the piece updates itself while the ticket gathers an
"Edited 3 weeks ago" stamp. Ends on the two held together, then the ad end card.

Reuses the Ad Stage pieces from videos/20-ad-plan/ad/render_ad.py (phrases, captions, agent window, end card).
Scene times are draft targets until Charlie records (voiceover/detail.json: file, offset_s, lines, as in 19).
"""
import argparse
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO = os.path.abspath(os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(VIDEO, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "render"))
sys.path.insert(0, os.path.join(ROOT, "videos", "20-ad-plan", "ad"))
import stage as S  # noqa: E402
import render_ad as A  # noqa: E402
from stage import clamp, ease_out, smooth, lerp, mix, spring  # noqa: E402
from finish import finish  # noqa: E402
from checks import run_all  # noqa: E402

C, FPS = S.CONTRACT, S.FPS
CV = A.CANVAS["vertical"]
W, H = CV["w"], CV["h"]
VO = os.path.join(VIDEO, "voiceover", "detail.json")
SLUG = "21-detail"
PURPLE, PURPLE_HI, SOFT, TEXT, CYAN = S.PURPLE, S.PURPLE_HI, S.SOFT, S.TEXT, S.CHECKER
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
_mono = {}


def mono(size):
    if size not in _mono:
        _mono[size] = ImageFont.truetype(MONO, size)
    return _mono[size]


# ---------------------------------------------------------------- timing (draft targets until Charlie records)
T = dict(
    blow=1.75, one=1.95, type=3.0, overdue=9.9, dock=12.4,
    card=12.7, agent=13.3, title=15.2,
    db=17.1, in_label=17.8, inputs=(18.0, 18.45, 18.9),
    in_pulse=23.4, outputs=(25.5, 25.85, 26.2), feeds=(26.9, 27.25), checks=27.8,
    rename=29.0, rename_land=29.8, stamp=29.4, feeds_pulse=30.1, recheck=30.5,
    compare=31.6, end=36.6, total=41.0,
)
CUTS = [("thin", 0.0), ("why", 5.6), ("turn", 12.4), ("data", 14.8), ("detail", 23.0), ("change", 28.4), ("compare", 31.6), ("end", T["end"])]
PHRASES = [  # text, scene, in, out
    ("Plans were|always thin.", "thin", -1.0, 5.4),
    ("Nobody wanted|to write the detail.", "why", 5.7, 12.2),
    ("AI agents|don't mind.", "turn", 12.5, 14.6),
    ("Built on|your real data.", "data", 14.9, 22.8),
    ("Agents write|the detail.", "detail", 23.1, 28.2),
    ("Always|current.", "change", 28.5, 31.4),
    ("More detail.|More care.", "compare", 31.7, 36.4),
]
DRAFT_CAPTIONS = [
    (0.4, 2.6, "Software plans have always been thin."), (2.7, 5.4, "A title, a sentence, maybe a due date."),
    (5.8, 7.6, "Not because the details didn't matter."), (7.7, 9.6, "Because nobody wanted to write them,"),
    (9.7, 10.9, "and nobody had time"), (10.9, 12.2, "to keep them current."),
    (12.6, 14.6, "AI agents don't have that problem."),
    (15.0, 16.0, "With Dandy,"), (16.0, 17.0, "your agents write the plan."),
    (17.1, 18.0, "They connect to"), (18.0, 19.2, "your real data sources,"),
    (19.3, 20.1, "so the plan is built"), (20.1, 21.0, "on what actually exists,"), (21.1, 22.8, "not what someone remembered."),
    (23.2, 25.4, "They record what every piece takes in,"), (25.5, 26.7, "what it produces,"), (26.8, 28.2, "and what depends on it."),
    (28.6, 29.9, "And when something changes,"), (29.9, 31.2, "they update it."),
    (31.8, 33.8, "The detail no person would ever write,"), (33.9, 35.0, "kept current by the ones"), (35.0, 36.2, "doing the work."),
    (36.8, 37.5, "Dandy."), (37.6, 40.0, "The planning tool built for AI agents."),
]

# ---------------------------------------------------------------- the ticket
TITLE = "Customer report"
TODO = "TODO: add details later"
TK_W, TK_H = 860, 300
TK_SOLO, TK_DOCK = (540, 900, 1.0), (540, 625, 0.7)


def ticket_sprite(tg):
    im = Image.new("RGBA", (TK_W, TK_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle((0, 0, TK_W - 1, TK_H - 1), radius=24, fill=(246, 246, 250, 255))
    d.text((36, 24), "TASK 142", font=A.font("SemiBold", 24), fill=(140, 144, 160))
    d.text((36, 60), TITLE, font=A.font("Bold", 46), fill=(34, 36, 48))
    f = A.font("Medium", 32)
    txt = TODO[:int(clamp((tg - T["type"]) * 10, 0, len(TODO)))]
    d.text((36, 134), txt, font=f, fill=(110, 114, 130))
    if T["one"] + 0.3 < tg < T["dock"] and (int(tg * 2.5) % 2 == 0 or T["type"] < tg < T["type"] + len(TODO) / 10):
        cx = 36 + f.getlength(txt) + 4
        d.rectangle((cx, 136, cx + 3, 170), fill=(60, 64, 80))
    d.rounded_rectangle((36, 190, 520, 200), radius=5, fill=(230, 232, 240))
    d.ellipse((36, 236, 80, 280), fill=(196, 200, 214))
    late = tg >= T["overdue"]
    label = "Overdue" if late else "Due Friday"
    fp = A.font("SemiBold", 28)
    pw = fp.getlength(label) + 40
    d.rounded_rectangle((TK_W - 36 - pw, 234, TK_W - 36, 282), radius=24, fill=(255, 224, 224) if late else (230, 232, 240))
    d.text((TK_W - 36 - pw / 2, 258), label, font=fp, fill=(176, 30, 34) if late else (90, 94, 110), anchor="mm")
    sa = clamp((tg - T["stamp"]) / 0.4)
    if sa > 0:
        d.text((100, 242), "Edited 3 weeks ago", font=A.font("Medium", 26), fill=(120, 124, 140, int(255 * sa)))
    return im


def ticket_place(tg):
    p = smooth((tg - T["dock"]) / 0.7)
    x, y, s = (lerp(a, b, p) for a, b in zip(TK_SOLO, TK_DOCK))
    dim = lerp(1.0, 0.6, p) if tg < T["compare"] else lerp(0.6, 1.0, smooth((tg - T["compare"]) / 0.5))
    return x, y, s, dim


def draw_ticket(img, tg):
    x, y, s, dim = ticket_place(tg)
    intro = clamp((tg - T["one"]) / 0.4)
    if intro <= 0:
        return
    s *= lerp(0.8, 1.0, spring(intro))
    dim *= clamp(intro * 1.5)
    spr = ticket_sprite(tg)
    if s < 0.995:
        spr = spr.resize((int(TK_W * s), int(TK_H * s)), Image.LANCZOS)
    if dim < 0.99:
        spr.putalpha(spr.split()[3].point(lambda v: int(v * dim)))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((x - spr.width / 2 + 6, y - spr.height / 2 + 14, x + spr.width / 2 + 6, y + spr.height / 2 + 16),
                                         radius=24, fill=(0, 0, 0, int(110 * dim)))
    img.alpha_composite(sh)
    img.alpha_composite(spr, (int(x - spr.width / 2), int(y - spr.height / 2)))


def ticket_title_box(docked):
    x, y, s = TK_DOCK if docked else TK_SOLO
    x0, y0 = x - TK_W * s / 2 + 36 * s, y - TK_H * s / 2 + 60 * s
    return (x0, y0, x0 + A.font("Bold", 46).getlength(TITLE) * s, y0 + 54 * s)


# ---------------------------------------------------------------- the opening: a backlog avalanche
MINI_W, MINI_H = 340, 124
_minis = {}


def mini(seed):
    """A near-empty ticket from the backlog: a title bar, one short line, a date pill."""
    if seed not in _minis:
        r = random.Random(seed)
        im = Image.new("RGBA", (MINI_W, MINI_H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im, "RGBA")
        d.rounded_rectangle((0, 0, MINI_W - 1, MINI_H - 1), radius=14, fill=(246, 246, 250, 255), outline=(206, 208, 220, 255), width=2)
        d.rounded_rectangle((18, 20, 18 + r.uniform(120, 230), 38), radius=6, fill=(54, 58, 74, 255))
        d.rounded_rectangle((18, 54, 18 + r.uniform(40, 110), 64), radius=5, fill=(214, 216, 226, 255))
        d.ellipse((18, 84, 42, 108), fill=(196, 200, 214, 255))
        d.rounded_rectangle((MINI_W - 96, 84, MINI_W - 18, 108), radius=12, fill=(255, 224, 224, 255) if r.random() < 0.4 else (230, 232, 240, 255))
        _minis[seed] = im.rotate(r.uniform(-9, 9), Image.BICUBIC, expand=True)
    return _minis[seed]


def avalanche(img, tg):
    if tg > T["blow"] + 0.6:
        return
    r = random.Random(21)
    k = 0
    for row_ in range(7):
        for col in range(3):
            k += 1
            rx = 200 + col * 340 + r.uniform(-40, 40)
            ry = 600 + row_ * 112 + r.uniform(-24, 24)
            side = r.choice((-1, 1))
            sx, sy = (rx + side * 1100, ry + r.uniform(-200, 200)) if r.random() < 0.75 else (rx + r.uniform(-200, 200), ry + 1300)
            t0 = r.uniform(-1.3, 0.75)
            p = ease_out((tg - t0) / 0.5)
            if p <= 0:
                continue
            x, y = lerp(sx, rx, p), lerp(sy, ry, p)
            q = clamp((tg - T["blow"] - r.uniform(0, 0.12)) / 0.45)
            if q > 0:
                dx, dy = rx - 540, ry - 1000
                n = math.hypot(dx, dy) or 1
                x, y = x + (1 if dx >= 0 else -1) * 1500 * q * q, y + dy / n * 260 * q * q
            spr = mini(k)
            if q > 0:
                spr = spr.copy()
                spr.putalpha(spr.split()[3].point(lambda v: int(v * (1 - q))))
            ox, oy = int(x - spr.width / 2), int(y - spr.height / 2)
            if -spr.width < ox < W and -spr.height < oy < H:
                img.alpha_composite(spr, (max(ox, 0), max(oy, 0)), (max(-ox, 0), max(-oy, 0)))


# ---------------------------------------------------------------- the Dandy piece
CARD = (90, 770, 990, 1230)
COL_L, COL_R, ROW_Y, ROW_H, ROW_W = 120, 560, 928, 56, 400
INPUTS = [("customer_id", "id"), ("plan", "text"), ("signup_date", "date")]
OUTPUTS = [("customer_id", "id"), ("plan_tier", "text"), ("months_active", "number")]
FEEDS = ["Billing dashboard", "Weekly email"]
DB_XY = (250, 1318)
AGENT_XY = (770, 1325)
CARD_TITLE_XY = (176, 794)


def card_title_box():
    x, y = CARD_TITLE_XY
    return (x, y, x + A.font("Bold", 42).getlength(TITLE), y + 50)


def row(d, x, y, name, tag, a, flash=0.0):
    if a <= 0:
        return
    d.rounded_rectangle((x, y, x + ROW_W, y + 46), radius=10, fill=mix((52, 36, 84), (150, 232, 255), 0.5 * flash) + (int(255 * a),))
    d.text((x + 14, y + 5), name, font=mono(30), fill=TEXT + (int(255 * a),))
    d.text((x + ROW_W - 14, y + 23), tag, font=A.font("Medium", 22), fill=SOFT + (int(255 * a),), anchor="rm")


def check_badge(d, x, y, a, pulse=0.0):
    if a <= 0:
        return
    s = spring(a)
    f = A.font("SemiBold", 26)
    label = "3 checks passing"
    w = f.getlength(label) + 62
    col = mix((40, 172, 100), (150, 255, 190), pulse)
    d.rounded_rectangle((x - w, y, x, y + 46), radius=23, fill=(24, 60, 44, int(255 * clamp(a * 2))), outline=col + (255,), width=2)
    cx, cy, r = x - w + 25, y + 23, 12 * s
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col + (255,))
    d.line((cx - 6 * s, cy, cx - 2 * s, cy + 5 * s, cx + 6 * s, cy - 5 * s), fill=(255, 255, 255), width=3)
    d.text((x - w + 46, y + 23), label, font=f, fill=(214, 255, 230, int(255 * clamp(a * 2))), anchor="lm")


def draw_card(img, tg):
    a = clamp((tg - T["card"]) / 0.45)
    if a <= 0:
        return
    x0, y0, x1, y1 = CARD
    glow = 0.5 + 0.5 * math.sin(clamp((tg - T["compare"]) / 1.6) * math.pi) if tg >= T["compare"] else 0.5
    S.put_sprite(img, S.GLOW_P, (x0 + x1) / 2, (y0 + y1) / 2, scale=2.4, alpha=a * glow)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay, "RGBA")
    pop = 20 * (1 - spring(a))
    d.rounded_rectangle((x0 + pop, y0 + pop, x1 - pop, y1 - pop), radius=28, fill=(30, 18, 56, 240), outline=PURPLE_HI + (255,), width=3)
    if a > 0.9:
        lay.alpha_composite(S.hat(46), (116, 792))
        if tg >= T["title"]:
            n = int(clamp((tg - T["title"]) * 22, 0, len(TITLE)))
            d.text(CARD_TITLE_XY, TITLE[:n], font=A.font("Bold", 42), fill=TEXT + (255,))
        check_badge(d, 960, 796, clamp((tg - T["checks"]) / 0.4), math.sin(clamp((tg - T["recheck"]) / 0.6) * math.pi))
        la = clamp((tg - T["in_label"]) / 0.3)
        d.text((COL_L, ROW_Y - 46), "INPUTS", font=A.font("SemiBold", 24), fill=SOFT + (int(255 * la),))
        inp = math.sin(clamp((tg - T["in_pulse"]) / 0.8) * math.pi)
        for i, (name, tag) in enumerate(INPUTS):
            ra = clamp((tg - T["inputs"][i] - 0.45) / 0.2)
            fl = inp * 0.6
            if i == 1:
                if tg >= T["rename_land"]:
                    name = "plan_name"
                fl = max(fl, 1 - clamp((tg - T["rename_land"]) / 0.7) if tg >= T["rename_land"] else 0)
            row(d, COL_L, ROW_Y + i * ROW_H, name, tag, ra, fl)
        oa = clamp((tg - T["outputs"][0] + 0.2) / 0.3)
        d.text((COL_R, ROW_Y - 46), "OUTPUTS", font=A.font("SemiBold", 24), fill=SOFT + (int(255 * oa),))
        for i, (name, tag) in enumerate(OUTPUTS):
            ra = clamp((tg - T["outputs"][i]) / 0.25)
            row(d, COL_R, ROW_Y + i * ROW_H, name, tag, ra, 1 - clamp((tg - T["outputs"][i]) / 0.6) if ra > 0 else 0)
        fa = clamp((tg - T["feeds"][0] + 0.2) / 0.3)
        d.text((COL_L, 1112), "FEEDS", font=A.font("SemiBold", 24), fill=SOFT + (int(255 * fa),))
        fx = COL_L
        fp = math.sin(clamp((tg - T["feeds_pulse"]) / 0.7) * math.pi)
        for i, name in enumerate(FEEDS):
            ca = clamp((tg - T["feeds"][i]) / 0.3)
            f = A.font("Medium", 28)
            w = f.getlength(name) + 40
            if ca > 0:
                s = spring(ca)
                d.rounded_rectangle((fx, 1150 + 8 * (1 - s), fx + w, 1198 + 8 * (1 - s)), radius=24, fill=mix((52, 36, 84), PURPLE_HI, 0.6 * fp) + (255,),
                                    outline=SOFT + (255,), width=2)
                d.text((fx + w / 2, 1174 + 8 * (1 - s)), name, font=f, fill=TEXT + (255,), anchor="mm")
            fx += w + 18
    if a < 0.99:
        lay.putalpha(lay.split()[3].point(lambda v: int(v * a)))
    img.alpha_composite(lay)


def draw_db(img, tg):
    a = clamp((tg - T["db"]) / 0.4)
    if a <= 0:
        return
    x, y = DB_XY
    flash = math.sin(clamp((tg - T["rename"]) / 0.7) * math.pi)
    col = mix(CYAN, (255, 255, 255), 0.7 * flash)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay, "RGBA")
    d.line((x, CARD[3], x, y - 52), fill=PURPLE_HI + (150,), width=12)       # the connection up into the piece
    d.line((x, CARD[3], x, y - 52), fill=SOFT + (255,), width=4)
    w, h, e = 62, 78, 16
    d.rectangle((x - w, y - h / 2, x + w, y + h / 2), fill=(20, 44, 60, 255))
    for yy in (y + h / 2, y, y - h / 2):
        d.ellipse((x - w, yy - e, x + w, yy + e), fill=(26, 60, 80, 255), outline=col + (255,), width=3)
    d.line((x - w, y - h / 2, x - w, y + h / 2), fill=col + (255,), width=3)
    d.line((x + w, y - h / 2, x + w, y + h / 2), fill=col + (255,), width=3)
    d.text((x, y + h / 2 + 40), "customers", font=mono(26), fill=SOFT + (255,), anchor="mm")
    if a < 0.99:
        lay.putalpha(lay.split()[3].point(lambda v: int(v * a)))
    img.alpha_composite(lay)


def draw_agent(img, tg):
    a = clamp((tg - T["agent"]) / 0.4)
    if a <= 0:
        return
    x, y = AGENT_XY
    d = ImageDraw.Draw(img, "RGBA")
    d.line((x, CARD[3], x, y - 76), fill=PURPLE_HI + (int(150 * a),), width=12)
    d.line((x, CARD[3], x, y - 76), fill=SOFT + (int(255 * a),), width=4)
    A.agent_window(img, x, y, 320, 150, (tg - T["agent"]) * 6, 5, alpha=a, linked=a)


def token(img, text, p, src, dst, col=PURPLE):
    """A value on its way into the piece."""
    if not 0 < p < 1:
        return
    q = smooth(p)
    x, y = lerp(src[0], dst[0], q), lerp(src[1], dst[1], q) - 60 * math.sin(q * math.pi)
    a = int(255 * min(1, p * 6, (1 - p) * 5))
    f = mono(28)
    w = f.getlength(text) + 32
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle((x - w / 2, y - 24, x + w / 2, y + 24), radius=12, fill=col + (a,), outline=(255, 255, 255, a), width=2)
    d.text((x, y), text, font=f, fill=(255, 255, 255, a), anchor="mm")


def frame(tg):
    img = A.background("vertical", tg)
    draw_card(img, tg)
    draw_db(img, tg)
    draw_agent(img, tg)
    avalanche(img, tg)
    draw_ticket(img, tg)
    for i, (name, _) in enumerate(INPUTS):                      # column names come up from the database
        token(img, name, (tg - T["inputs"][i]) / 0.5, DB_XY, (COL_L + ROW_W / 2, ROW_Y + i * ROW_H + 23), (20, 90, 120))
    for i, (name, _) in enumerate(OUTPUTS):                     # the agent writes what the piece produces
        token(img, name, (tg - T["outputs"][i] + 0.45) / 0.5, AGENT_XY, (COL_R + ROW_W / 2, ROW_Y + i * ROW_H + 23))
    token(img, "plan_name", (tg - T["rename"] - 0.3) / 0.5, DB_XY, (COL_L + ROW_W / 2, ROW_Y + ROW_H + 23), (20, 90, 120))
    for text, _, t_in, t_out in PHRASES:
        if t_in - 0.05 <= tg <= t_out + 0.05:
            pa = 1 - ease_out((tg - (t_out - 0.25)) / 0.25) if t_in < 0 else A.phrase_alpha(tg, t_in, t_out)
            A.draw_phrase(img, CV, text, pa, rise=0 if t_in < 0 else 1 - ease_out((tg - t_in) / 0.3))
    return img


# ---------------------------------------------------------------- QA, sound, render
def qa_scenes(starts, durs, captions):
    out = []
    for sid, _ in CUTS:
        if sid == "end":
            out.append(A.end_card_scene("vertical", durs["end"]))
            continue
        laid = []
        for text, psid, t_in, t_out in PHRASES:
            if psid == sid:
                lines, _, _, box = A.phrase_layout(CV, text)
                laid.append(S.text_el("phrase", text.replace("|", " "), box, role="headline", lines=lines, enter_at=max(0, t_in - starts[sid]),
                                      exit_at=t_out - starts[sid]))
        laid.append(S.text_el("ticket title", TITLE, ticket_title_box(sid not in ("thin", "why")), enter_at=T["one"] if sid == "thin" else 0))
        if sid not in ("thin", "why", "turn"):
            laid.append(S.text_el("piece title", TITLE, card_title_box()))
        for i, (s, e, tx) in enumerate(captions):
            t0, t1 = s - starts[sid], e - starts[sid]
            if t1 > 0 and t0 < durs[sid]:
                laid.append(dict(name=f"caption {i}", type="caption", bbox=A.caption_layout(CV, tx)[5], enter_at=max(0, t0), exit_at=min(durs[sid], t1)))
        out.append(dict(id=sid, type="stage", duration=durs[sid], laid_out=laid))
    return out


def events():
    ev = [(T["type"] + i / 10, "tick", dict(gain=0.1), -0.2) for i in range(len(TODO))]
    ev += [(0.05 + 0.16 * i, "pop", dict(gain=0.16, f=300 + 40 * (i % 5)), -0.6 + 0.3 * (i % 5)) for i in range(10)]
    ev += [(0.0, "whoosh", dict(gain=0.26, dur=0.9), 0.0), (T["blow"], "whoosh", dict(gain=0.34, dur=0.6), 0.0), (T["one"] + 0.1, "pop", dict(gain=0.26, f=520), 0.0)]
    ev += [(T["overdue"], "pop", dict(gain=0.28, f=170), 0.3), (T["dock"], "whoosh", dict(gain=0.28, dur=0.6), 0.0),
           (T["card"] + 0.1, "chime", dict(gain=0.28, f0=784), 0.0), (T["agent"], "pop", dict(gain=0.22, f=620), 0.4),
           (T["db"], "pop", dict(gain=0.22, f=420), -0.4)]
    for i in range(3):
        ev.append((T["inputs"][i], "zip", dict(gain=0.14), -0.4))
        ev.append((T["inputs"][i] + 0.45, "pop", dict(gain=0.2, f=560 + 60 * i), -0.3))
        ev.append((T["outputs"][i], "pop", dict(gain=0.2, f=680 + 60 * i), 0.3))
    for i in range(2):
        ev.append((T["feeds"][i], "pop", dict(gain=0.2, f=500 + 80 * i), -0.2))
    ev += [(T["checks"], "chime", dict(gain=0.22, f0=1175), 0.3), (T["rename"], "zip", dict(gain=0.2), -0.4),
           (T["rename_land"], "pop", dict(gain=0.26, f=740), -0.3), (T["feeds_pulse"], "tick", dict(gain=0.2), 0.0),
           (T["recheck"], "chime", dict(gain=0.2, f0=1320), 0.3), (T["compare"], "whoosh", dict(gain=0.22, dur=0.5), 0.0),
           (T["end"] + 0.2, "chime", dict(gain=0.3, f0=660), 0.0)]
    return ev


def render(stills=False, final=False):
    vo = json.load(open(VO)) if os.path.exists(VO) else None
    starts = {sid: at for sid, at in CUTS}
    total = float((vo or {}).get("total", T["total"]))
    durs = {sid: (CUTS[i + 1][1] if i + 1 < len(CUTS) else total) - at for i, (sid, at) in enumerate(CUTS)}
    captions = DRAFT_CAPTIONS
    if vo and "lines" in vo:
        ln = vo["lines"]
        captions = [(s - 0.05, min(e + 0.3, ln[i + 1][0] - 0.08) if i + 1 < len(ln) else e + 0.3, tx) for i, (s, e, tx) in enumerate(ln)]
    for c in captions:
        assert len(A.caption_layout(CV, c[2])[0]) == 1, c[2]
    out = os.path.join(VIDEO, "out")
    os.makedirs(out, exist_ok=True)
    problems = [f"{s}: {m}" for s, m in run_all(qa_scenes(starts, durs, captions), dict(w=W, h=H), C)]
    with open(os.path.join(out, "qa-detail-vertical.json"), "w") as f:
        json.dump(dict(canvas="vertical", look="ad stage", duration=total, problems=problems, end_card="without Dandy Man, Book a demo",
                       checks=["check_layout", "check_copy", "check_gold", "check_end_card"]), f, indent=2)
    if problems:
        print("QA FAILED:")
        for p in problems:
            print("  ", p)
        return False
    tmp = tempfile.mkdtemp(prefix="dandy-detail-")
    n = int(round(total * FPS))
    picks = {int(t * FPS) for t in (0, 0.9, 1.6, 1.95, 2.3, 4.6, 7.4, 10.5, 13.6, 16.5, 18.7, 21.5, 24, 26.4, 28, 29.6, 30.6, 34, 38.5)}
    last = None
    for i in range(n):
        if stills and i not in picks:
            continue
        tg = i / FPS
        if tg >= T["end"]:
            last = last or frame(T["end"] - 0.02)
            img = A.end_card("vertical", last, tg - T["end"])
        else:
            img = last = frame(tg)
        held = tg < 0.4
        fr = finish(img.convert("RGBA"), tg, 0.0 if held else tg - 0.4, bloom=0.5, grain=0.0 if held else 2.0, vignette=0.32,
                    drift=0.0 if held else 0.3 * smooth((tg - 0.4) / 1.2), zoom=1.02).convert("RGB")
        A.draw_caption(fr, CV, captions, tg)
        if stills:
            fr.save(os.path.join(out, f"still-{tg:05.1f}.png"))
        else:
            if i == 0:
                fr.save(os.path.join(out, "21-thumbnail.png"))
            fr.save(os.path.join(tmp, f"f{i:06d}.png"), compress_level=1)
    if stills:
        print("stills in", out)
        return True
    wav = os.path.join(out, "detail-bed.wav")
    S.build_bed(wav, total, events())
    mp4 = os.path.join(out, f"{SLUG}-vertical.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", os.path.join(tmp, "f%06d.png"), "-i", wav]
    if vo and vo.get("file"):
        fo = "afade=t=out:st={}:d={},".format(*vo["fade_out"]) if vo.get("fade_out") else ""
        fc = (f"[2:a]atrim=start={vo.get('offset_s', 0)},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
              f"{fo}volume={vo.get('voice_db', 3)}dB,apad=whole_dur={total}[v];[1:a]volume={vo.get('bed_db', -6)}dB[b];"
              f"[v][b]amix=inputs=2:normalize=0:duration=longest,atrim=0:{total},alimiter=limit=0.89:level=0[a]")
        cmd += ["-i", os.path.join(ROOT, vo["file"]), "-filter_complex", fc, "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18" if final else "21", "-preset", "slow" if final else "medium",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", mp4]
    subprocess.run(cmd, check=True)
    shutil.rmtree(tmp)
    print(f"rendered {mp4} ({total:.1f} s)")
    return True


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--final", action="store_true")
    a = ap.parse_args()
    sys.exit(0 if render(a.stills, a.final) else 1)
