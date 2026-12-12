"""Season table for the dashboard: each model's record by week. Live weeks come from the graded picks;
2026 weeks 1-2 (before live tracking) come from the backtest in data/backtests/early2026.json and are marked. Week 6
games where a model has no live pick are filled from data/backtests/week6_fill.json: a 'fill' row for live games
(counted in the dashboard's live totals, labelled) and a backtest row for ARI@LA, which had no pick row."""
from __future__ import annotations

import json
import sys

from engine import config

MODELS = [("official", "Official pick"), ("keynum", "Key-number variant"), ("v3", "Player projection"),
          ("v1", "Team-only projection"), ("hybrid", "Hybrid")]
LIVE_KEY = {"official": "result", "keynum": "shadow_result", "v1": "proj_proj-poisson-v1",
            "v3": "proj_proj-players-v3", "hybrid": "hybrid"}


def _wl(v) -> str | None:
    v = (v or "").strip()
    return v[-1] if v[-1:] in ("W", "L") else None


def backtest_rows(season: int) -> list[dict]:
    p = config.ROOT / "data" / "backtests" / "early2026.json"
    if season != 2026 or not p.exists():
        return []
    return json.loads(p.read_text())["games"]


def fill_rows(season: int) -> dict:
    from engine.picks.curve import fill
    return fill(season)


def build(graded: list[dict], season: int, hawk: dict | None = None, weeks_of: dict | None = None) -> list[dict]:
    """[{week, kind: 'backtest'|'fill'|'live', rec: {model: [W, L]}}] in week order. 'fill' holds the week 6 backtest
    for live games a model had no pick for; it counts toward the live totals on the dashboard."""
    weeks: dict[tuple[int, str], dict] = {}

    def add_bt(r: dict, models, kind: str = "backtest") -> None:
        w = weeks.setdefault((int(r["week"]), kind), {m: [0, 0] for m, _ in MODELS})
        for m in models:
            if r.get(m):
                w[m][0 if r[m] == r["covered"] else 1] += 1

    for r in backtest_rows(season):
        add_bt(r, [m for m, _ in MODELS])
    live = {r.get("game_id"): r for r in graded if int(r["season"]) == season}
    for gid, r in fill_rows(season).items():          # only the models with no live pick for that game
        g = live.get(gid)
        if g is None:                                 # no pick row at all (ARI@LA): a plain backtest game
            add_bt(r, [m for m, _ in MODELS])
        else:                                         # a live game: the fill counts toward the live totals
            add_bt(r, [m for m, _ in MODELS if not _wl(g.get(LIVE_KEY[m]))], kind="fill")
    for r in graded:
        if int(r["season"]) != season:
            continue
        w = weeks.setdefault((int(r["week"]), "live"), {m: [0, 0] for m, _ in MODELS})
        for m, _ in MODELS:
            x = _wl(r.get(LIVE_KEY[m]))
            if x:
                w[m][0 if x == "W" else 1] += 1
    out = [{"week": wk, "kind": kind, "rec": rec} for (wk, kind), rec in sorted(weeks.items())]
    if hawk and weeks_of:
        try:                                          # comparison-only: never lets a problem here empty the table
            hawk_by_week(out, hawk, weeks_of)
        except Exception as e:                        # noqa: BLE001
            print("hawk week table unavailable:", repr(e), file=sys.stderr)
    return out


def hawk_by_week(rows: list[dict], hawk: dict, weeks_of: dict) -> None:
    """Add 'hk': {model_id: [W, L, live W, live L]} to one row per week: the live row if the week has one, else the backtest
    row (week 6's 'fill' row never carries it). hawk: imported_models.per_game, weeks_of: game_id -> week. Comparison only:
    the house models' 'rec' is untouched, and the live W-L here counts only predictions written before lock."""
    per: dict[int, dict] = {}
    for gid, by_model in hawk.items():
        wk = weeks_of.get(gid)
        if wk is None:
            continue
        for mid, (basis, wl) in by_model.items():
            c = per.setdefault(int(wk), {}).setdefault(mid, [0, 0, 0, 0])
            c[0 if wl == "W" else 1] += 1
            if basis == "live":
                c[2 if wl == "W" else 3] += 1
    for wk, rec in per.items():
        target = next((r for r in rows if r["week"] == wk and r["kind"] == "live"), None) or \
                 next((r for r in rows if r["week"] == wk and r["kind"] == "backtest"), None)
        if target is not None:                       # a week the table has no row for is left out, never invented
            target["hk"] = rec
