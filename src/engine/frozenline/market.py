"""The late market as these models read it, from data/lines/market_captures.csv."""
from __future__ import annotations

import datetime as dt
from statistics import median
from zoneinfo import ZoneInfo

from engine.frozenline.chance import fair_margin, price_chance

ET = ZoneInfo("America/New_York")
SKIP = {"novig", "prophetx", "sxbet", "pinnacle"}     # exchanges and Pinnacle: left out in the scored version, so left out here
MAX_AGE_MIN = 360


def _t(v) -> dt.datetime:
    return dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))


def by_game(rows: list[dict], games: set[str] | None = None) -> dict[str, list[tuple]]:
    """game_id -> [(captured_at, minutes_to_lock, spread, price)] for the sportsbooks used, captures at or before lock."""
    out: dict[str, list] = {}
    for r in rows:
        if r["status"] != "ok" or r["book"] in SKIP or r["home_spread"] in ("", None) or (games is not None and r["game_id"] not in games):
            continue
        left = float(r["minutes_to_lock"])
        if left >= 0:
            out.setdefault(r["game_id"], []).append((_t(r["captured_at"]), left, float(r["home_spread"]), r["home_price_decimal"]))
    return out


def _fair(caps: list[tuple], total) -> float:
    return median(fair_margin(s, price_chance(p), total) for _, _, s, p in caps)


def now(caps: list[tuple], total) -> tuple[float, float] | None:
    """(median spread, fair margin) at the last capture, if it is at most six hours before lock."""
    if not caps or min(c[1] for c in caps) > MAX_AGE_MIN:
        return None
    left = min(c[1] for c in caps)
    last = [c for c in caps if c[1] == left]
    return median(c[2] for c in last), _fair(last, total)


def history(caps: list[tuple], kickoff: dt.datetime, total) -> list[float]:
    """Fair margins at Tuesday noon ET, 72, 24 and 3 hours before kickoff, and at the last capture: each is the last capture at or
    before that time (never before Tuesday noon), or the first one after it when there is none."""
    k = kickoff.astimezone(ET)
    day = k.date() - dt.timedelta(days=(k.weekday() - 1) % 7)
    noon = dt.datetime.combine(day, dt.time(12), ET)
    times = sorted({c[0] for c in caps})
    out = []
    for cut in (noon, *(max(noon, kickoff - dt.timedelta(hours=h)) for h in (72, 24, 3)), times[-1]):
        at = next((t for t in reversed(times) if t <= cut), times[0])
        out.append(_fair([c for c in caps if c[0] == at], total))
    return out
