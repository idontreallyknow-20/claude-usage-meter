"""Renders every state to PNG (tests/out/) so they can be looked at, and checks sizes and that the bar tracks the %."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import meter_core as core  # noqa: E402
import meter_render as mr  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
STATES = {
    "fresh": core.View("ok", [core.Row("week", 42, "3d 4h", "fresh"), core.Row("5h", 5, "1h 20m", "fresh")]),
    "hot": core.View("ok", [core.Row("week", 93, "14h 2m", "fresh"), core.Row("5h", 100, "38m", "fresh")]),
    "old": core.View("ok", [core.Row("week", 42, "2h ago", "old"), core.Row("5h", 61, "2h ago", "old")]),
    "reset": core.View("ok", [core.Row("week", 42, "3d 4h", "fresh"), core.Row("5h", None, "reset", "reset")]),
    "none": core.View("none"),
}


def test_every_state_renders_at_1x_and_2x():
    os.makedirs(OUT, exist_ok=True)
    for name, v in STATES.items():
        for s in (1, 2):
            img = mr.render(v, s)
            assert img.size == (round(mr.BASE_W * s), round(mr.BASE_H * s))
            img.save(os.path.join(OUT, f"{name}@{s}x.png"))


def test_bar_fill_follows_the_percentage():
    img = mr.render(STATES["fresh"], 1)
    y = 40
    x0 = mr.PAD
    filled = sum(1 for x in range(x0, x0 + mr.BLOCK) if img.getpixel((x, y)) == mr.LAMP)
    assert abs(filled - round(mr.BLOCK * 0.42)) <= 1


def test_hot_bar_turns_rose_and_reset_row_has_no_fill():
    img = mr.render(STATES["hot"], 1)
    assert img.getpixel((mr.PAD + 5, 40)) == mr.ROSE
    img = mr.render(STATES["reset"], 1)
    x0 = mr.PAD + mr.BLOCK + 2 * mr.PAD + 1
    assert all(img.getpixel((x, 40)) == mr.TRACK for x in range(x0, x0 + mr.BLOCK))


def _numeral_colours(img, x0):
    """Every non-background colour in the numeral band of one block (y 18 to 35, left 30 px)."""
    return {img.getpixel((x, y)) for x in range(x0, x0 + 30) for y in range(18, 36)} - {mr.NAVY}


def test_hot_numeral_is_rose_and_fresh_numeral_is_cream():
    assert mr.ROSE in _numeral_colours(mr.render(STATES["hot"], 1), mr.PAD)
    fresh = _numeral_colours(mr.render(STATES["fresh"], 1), mr.PAD)
    assert mr.CREAM in fresh and mr.ROSE not in fresh


def test_reset_row_draws_a_dash_not_a_number():
    img = mr.render(STATES["reset"], 1)
    x0 = mr.PAD + mr.BLOCK + 2 * mr.PAD + 1
    assert img.getpixel((x0 + 6, 27)) == mr.CREAM_2
    assert all(img.getpixel((x0 + 6, y)) == mr.NAVY for y in (20, 33))  # nothing above or below: a dash, not a glyph


def test_missing_font_fails_loudly(monkeypatch):
    import pytest
    monkeypatch.setattr(mr, "_MAPLE", os.path.join(OUT, "no-such-font.ttf"))
    monkeypatch.setattr(mr, "_cache", {})
    with pytest.raises(OSError):
        mr.render(STATES["fresh"], 1)
