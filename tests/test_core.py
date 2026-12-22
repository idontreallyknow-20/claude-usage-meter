"""The rules the widget lives by: the newest reading wins, a window past its reset never shows its old number, and a
reading that has sat a while says how old it is instead of passing as live."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import meter_core as core  # noqa: E402

NOW = 1_800_000_000  # seconds


def reading(account="main", at=NOW - 60, week=(42, NOW + 3 * 86400 + 4 * 3600), five=(5, NOW + 80 * 60)):
    limits = {}
    if week:
        limits["seven_day"] = {"used_percentage": week[0], "resets_at": week[1]}
    if five:
        limits["five_hour"] = {"used_percentage": five[0], "resets_at": five[1]}
    return core.parse({"at": at * 1000, "rate_limits": limits}, account)


def rows(view):
    return {r.label: r for r in view.rows}


def test_fresh_reading_shows_both_windows_with_reset_countdowns():
    v = core.view([reading()], NOW)
    assert v.kind == "ok"
    r = rows(v)
    assert (r["week"].pct, r["week"].note, r["week"].state) == (42, "3d 4h", "fresh")
    assert (r["5h"].pct, r["5h"].note, r["5h"].state) == (5, "1h 20m", "fresh")


def test_window_past_its_reset_never_shows_the_old_number():
    v = core.view([reading(five=(97, NOW - 1))], NOW)
    r = rows(v)["5h"]
    assert r.pct is None and r.state == "reset" and r.note == "reset"
    assert rows(v)["week"].pct == 42  # the week window is still live


def test_old_reading_says_its_age_instead_of_the_countdown():
    v = core.view([reading(at=NOW - 2 * 3600)], NOW)
    r = rows(v)["week"]
    assert r.pct == 42 and r.state == "old" and r.note == "2h ago"


def test_newest_reading_wins_across_accounts():
    v = core.view([reading("main", at=NOW - 600, week=(10, NOW + 86400)), reading("max", at=NOW - 30)], NOW)
    assert rows(v)["week"].pct == 42 and v.account == "max"


def test_no_readings_at_all():
    assert core.view([], NOW).kind == "none"


def test_reading_without_a_reset_time_expires_after_its_window_length():
    v = core.view([reading(at=NOW - 6 * 3600, five=(30, None))], NOW)
    assert rows(v)["5h"].pct is None and rows(v)["5h"].state == "reset"
    v = core.view([reading(at=NOW - 60, five=(30, None))], NOW)
    assert rows(v)["5h"].pct == 30


def test_missing_window_reads_no_data():
    r = rows(core.view([reading(five=None)], NOW))["5h"]
    assert r.pct is None and r.state == "none"


def test_percent_is_clamped_and_rounded_and_iso_reset_times_parse():
    rd = core.parse({"at": (NOW - 5) * 1000, "rate_limits": {
        "seven_day": {"utilization": 100.6, "resets_at": "2027-02-01T08:00:00Z"},
        "five_hour": {"used_percentage": -3, "resets_at": NOW + 60}}}, "main")
    r = rows(core.view([rd], NOW))
    assert r["week"].pct == 100 and r["5h"].pct == 0


def test_bool_nan_and_text_values_are_not_numbers():
    rd = core.parse({"at": (NOW - 5) * 1000, "rate_limits": {
        "seven_day": {"used_percentage": True, "resets_at": NOW + 60},
        "five_hour": {"used_percentage": float("nan"), "resets_at": NOW + 60}}}, "main")
    assert rd is None
    assert core.parse({"at": "soon", "rate_limits": {"seven_day": {"used_percentage": 5}}}, "main") is None


def test_reading_time_in_seconds_is_understood_too():
    rd = core.parse({"at": NOW - 60, "rate_limits": {"seven_day": {"used_percentage": 9, "resets_at": NOW + 600}}}, "x")
    assert rows(core.view([rd], NOW))["week"].state == "fresh"


def test_reading_a_little_in_the_future_counts_as_fresh():
    assert rows(core.view([reading(at=NOW + 120)], NOW))["week"].state == "fresh"


def test_reading_far_in_the_future_or_infinite_is_ignored():
    v = core.view([reading("bad", at=NOW + 86400, week=(99, NOW + 999)), reading("main", at=NOW - 60)], NOW)
    assert v.account == "main" and rows(v)["week"].pct == 42
    assert core.parse({"at": float("inf"), "rate_limits": {"seven_day": {"used_percentage": 5}}}, "x") is None


def test_load_skips_broken_files(tmp_path):
    (tmp_path / "limits-main.json").write_text(json.dumps({"at": (NOW - 9) * 1000, "rate_limits": {
        "seven_day": {"used_percentage": 7, "resets_at": NOW + 999}}}))
    (tmp_path / "limits-max.json").write_text("{not json")
    (tmp_path / "other.json").write_text("{}")
    got = core.load(str(tmp_path))
    assert [r.account for r in got] == ["main"]


def test_a_failing_read_shows_waiting_not_old_numbers():
    def boom():
        raise OSError("disk went away")
    v, err = core.safe_view(boom, NOW)
    assert v.kind == "none" and isinstance(err, OSError)
    v, err = core.safe_view(lambda: [reading()], NOW)
    assert v.kind == "ok" and err is None


def test_countdown_and_age_wording():
    assert core.span(59) == "1m" and core.span(3600) == "1h 0m" and core.span(26 * 3600) == "1d 2h"
    assert core.ago(30) == "just now" and core.ago(600) == "10m ago" and core.ago(3 * 86400) == "3d ago"
