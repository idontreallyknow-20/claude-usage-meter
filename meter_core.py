"""What the Claude meter shows, decided from the status line's saved readings. No drawing, no windows: pure rules.

Source: Claude Code hands its status line the plan's rate_limits every 10 s while a terminal session is open.
~/.claude/statusline/statusline.js saves the latest as limits-<account>.json: {"at": unix ms, "rate_limits": {
"seven_day": {"used_percentage", "resets_at"}, "five_hour": {...}}}.

Rules:
- The newest reading (any account) is the one shown, whole: the two logins can be on different plans, so a week from
  one and a 5h from the other would describe no real plan. The status line always saves both windows together.
- A window whose reset time has passed never shows its old number: it reads "reset" until a new reading arrives.
- A reading older than STALE_AFTER shows its age ("2h ago") in place of the countdown, so it can't pass as live.
"""
import datetime
import glob
import json
import math
import os
from dataclasses import dataclass, field

STALE_AFTER = 30 * 60  # s
FUTURE_SLACK = 5 * 60  # s: clock drift allowed; readings stamped further ahead are ignored
WINDOWS = (("seven_day", "week", 7 * 86400), ("five_hour", "5h", 5 * 3600))
DATA_DIR = os.path.join(os.path.expanduser("~"), ".claude", "statusline")


@dataclass
class Reading:
    account: str
    at: float  # unix seconds
    limits: dict = field(default_factory=dict)  # key -> (pct float, reset unix seconds or None)


@dataclass
class Row:
    label: str
    pct: int | None
    note: str
    state: str  # fresh / old / reset / none


@dataclass
class View:
    kind: str  # ok / none
    rows: list = field(default_factory=list)
    account: str = ""


def _reset_seconds(v):
    if isinstance(v, (int, float)):
        return float(v) / 1000 if v > 1e11 else float(v)  # seconds, or ms if someone hands ms
    if isinstance(v, str) and v:
        try:
            return datetime.datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def parse(obj, account):
    """One saved file's JSON -> Reading, or None when it holds nothing usable."""
    try:
        at = float(obj["at"])
    except (KeyError, TypeError, ValueError):
        return None
    if not math.isfinite(at):
        return None
    at = at / 1000 if at > 1e11 else at  # the status line writes ms; take seconds too
    limits = {}
    for key, _, _ in WINDOWS:
        w = (obj.get("rate_limits") or {}).get(key)
        if not isinstance(w, dict):
            continue
        pct = w.get("used_percentage", w.get("utilization"))
        if isinstance(pct, bool) or not isinstance(pct, (int, float)) or pct != pct:  # no true/false, no NaN
            continue
        limits[key] = (float(pct), _reset_seconds(w.get("resets_at")))
    return Reading(account, at, limits) if limits else None


def load(data_dir=DATA_DIR):
    out = []
    for path in glob.glob(os.path.join(data_dir, "limits-*.json")):
        account = os.path.basename(path)[len("limits-"):-len(".json")]
        try:
            with open(path, encoding="utf-8") as f:
                r = parse(json.load(f), account)
        except (OSError, ValueError):
            continue
        if r:
            out.append(r)
    return out


def span(sec):
    """A countdown: 1d 2h / 3h 5m / 12m."""
    m = max(1, int(round(sec / 60)))
    if m >= 1440:
        return f"{m // 1440}d {m % 1440 // 60}h"
    if m >= 60:
        return f"{m // 60}h {m % 60}m"
    return f"{m}m"


def ago(sec):
    if sec < 60:
        return "just now"
    m = int(sec // 60)
    if m < 60:
        return f"{m}m ago"
    if m < 1440:
        return f"{m // 60}h ago"
    return f"{m // 1440}d ago"


def safe_view(loader, now):
    """view(loader(), now), but any failure reads as "waiting" (View none) rather than leaving old numbers up.
    Returns (view, error or None)."""
    try:
        return view(loader(), now), None
    except Exception as e:  # noqa: BLE001 - the widget must never freeze on a stale number
        return View("none"), e


def view(readings, now):
    readings = [x for x in readings if x.at <= now + FUTURE_SLACK]  # a time far ahead is a bad file, not a reading
    if not readings:
        return View("none")
    r = max(readings, key=lambda x: x.at)
    age = max(0.0, now - r.at)
    rows = []
    for key, label, length in WINDOWS:
        if key not in r.limits:
            rows.append(Row(label, None, "no data", "none"))
            continue
        pct, reset = r.limits[key]
        if reset is None:
            reset = r.at + length  # no reset time given: it can be no later than one window after the reading
            known = False
        else:
            known = True
        if reset <= now:
            rows.append(Row(label, None, "reset", "reset"))
            continue
        p = int(round(min(100.0, max(0.0, pct))))
        if age > STALE_AFTER:
            rows.append(Row(label, p, ago(age), "old"))
        else:
            rows.append(Row(label, p, span(reset - now) if known else "", "fresh"))
    return View("ok", rows, r.account)
