"""Draws the Claude meter as one image (PIL), so type is anti-aliased and the look is exact at any scale.

The house look of this PC (the lock-in prompt, the timer screen): deep navy ground, cream type, a short lamp-gold rule,
square corners. Numbers in Fraunces (as the timer's big numerals), labels and times in Maple Mono (measurements).
"""
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
NAVY = (11, 17, 34)
CREAM = (248, 242, 230)
CREAM_2 = (191, 188, 183)   # cream at 76% on navy
CREAM_3 = (144, 143, 144)   # cream at 56% on navy
TRACK = (44, 48, 61)        # cream at 14% on navy
RULE = (39, 44, 58)         # cream at 12% on navy
LAMP = (244, 197, 138)
ROSE = (234, 167, 189)

BASE_W, BASE_H = 305, 46
PAD, BLOCK = 14, 124
HOT = 90  # % from which the bar turns rose

_MAPLE = os.path.join(HERE, "fonts", "MapleMono-NF-Regular.ttf")  # bundled, OFL
_FRAUNCES = os.path.join(HERE, "fonts", "Fraunces-latin.ttf")       # bundled, OFL
_cache = {}


def _font(kind, px):
    """Both faces ship in fonts/. A missing file raises: a wrong face is worse than a visible failure."""
    key = (kind, px)
    if key not in _cache:
        if kind == "num":
            f = ImageFont.truetype(_FRAUNCES, px)
            want = {"Optical Size": min(144, max(9, px)), "Weight": 360}  # optical size to the pixel size, a light-book weight
            axes = f.get_variation_axes()
            f.set_variation_by_axes([want.get(a["name"].decode() if isinstance(a["name"], bytes) else a["name"], a["default"])
                                     for a in axes])
        else:
            f = ImageFont.truetype(_MAPLE, px)
        _cache[key] = f
    return _cache[key]


def _spaced(d, xy, text, font, fill, track, anchor_right=False):
    """Text with letter tracking (PIL has none). xy is the left (or right) end of the baseline."""
    widths = [d.textlength(c, font=font) for c in text]
    total = sum(widths) + track * max(0, len(text) - 1)
    x, y = xy
    if anchor_right:
        x -= total
    for c, w in zip(text, widths):
        d.text((x, y), c, font=font, fill=fill, anchor="ls")
        x += w + track
    return total


def render(view, scale=1.0):
    s = scale
    W, H = round(BASE_W * s), round(BASE_H * s)
    img = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(img)
    S = lambda v: round(v * s)  # noqa: E731
    d.rectangle([S(PAD), 0, S(PAD + 18) - 1, max(1, S(2)) - 1], fill=LAMP)  # the short gold rule
    label_f, note_f = _font("mono", S(9)), _font("mono", S(9.5))

    if view.kind != "ok":
        d.text((S(PAD), S(34)), "waiting for a Claude reading", font=_font("num", S(17)), fill=CREAM_2, anchor="ls")
        _spaced(d, (W - S(PAD), S(15)), "open claude code", note_f, CREAM_3, S(0.6), anchor_right=True)
        return img

    num_f, pct_f = _font("num", S(23)), _font("mono", S(10))
    for i, row in enumerate(view.rows[:2]):
        x0 = PAD + i * (BLOCK + 2 * PAD + 1)
        x1 = x0 + BLOCK
        if i:
            d.line([(S(x0 - PAD - 1), S(9)), (S(x0 - PAD - 1), S(BASE_H - 9))], fill=RULE, width=max(1, S(1)))
        _spaced(d, (S(x0), S(15)), row.label.upper(), label_f, CREAM_3, S(2.4))
        note_col = CREAM_3 if row.state in ("old", "reset", "none") else CREAM_2
        if row.note:
            _spaced(d, (S(x1), S(15)), row.note, note_f, note_col, S(0.6), anchor_right=True)
        if row.pct is None:
            d.rectangle([S(x0), S(27), S(x0 + 13) - 1, S(27) + max(1, S(2)) - 1], fill=CREAM_2)  # a drawn dash: nothing to report
        else:
            col = CREAM_3 if row.state != "fresh" else ROSE if row.pct >= HOT else CREAM
            w = d.textlength(str(row.pct), font=num_f)
            d.text((S(x0), S(35)), str(row.pct), font=num_f, fill=col, anchor="ls")
            d.text((S(x0) + w + S(2), S(35)), "%", font=pct_f, fill=CREAM_3, anchor="ls")
        by, bh = S(40), max(1, S(2))
        d.rectangle([S(x0), by, S(x1) - 1, by + bh - 1], fill=TRACK)
        if row.pct:
            fill = CREAM_3 if row.state != "fresh" else ROSE if row.pct >= HOT else LAMP
            d.rectangle([S(x0), by, S(x0) + max(1, round((S(x1) - S(x0)) * row.pct / 100)) - 1, by + bh - 1], fill=fill)
    return img
