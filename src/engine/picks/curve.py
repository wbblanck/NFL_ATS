"""Season path for the dashboard: cumulative (wins - losses) game by game against the pool line for the official
pick, the four tracked models (hybrid, team-only v1, player v3, key-number variant) and two no-skill baselines (always the pool-line favorite, always the home team), with the 95% band
a coin-flipper lands in. Live games use the picks recorded at lock.

Owner rule (2026-12-31): every series covers the same games. Where a series has no live pick, a backtest fills it:
2026 weeks 1-2 from data/backtests/early2026.json, later gaps from data/backtests/week6_fill.json and chart_fill.json
(engine.picks.chart_fill). Each game lists the series that were not picked live under 'bt' (for a Market Hawk series,
rerun after the games), with a reason under 'how' when it is not a plain backtest. This replaces, for the chart only, the
2026-11-26 rule that the official line is never filled.

The verdict, the live count and every record elsewhere on the page still use only picks actually recorded at lock.
None of this touches the official or live record."""
from __future__ import annotations

import json
import math

import polars as pl

from engine import config
from engine.data import league_lines, store
from engine.picks import final
from engine.picks.grading import Result, grade_league

SERIES = [("official", "Official pick"), ("hybrid", "Hybrid"), ("v1", "Team-only projection"),
          ("v3", "Player projection"), ("keynum", "Key-number variant"), ("favorite", "Always the favorite"),
          ("home", "Always the home team")]
# graded live row field per tracked model ('TEAM W' or a bare 'W'/'L' for keynum, see engine.picks.live).
# v3 games without a published injury report are left out of its score there, so they are left out here too.
LIVE_FIELD = {"hybrid": "hybrid", "v1": "proj_proj-poisson-v1", "v3": "proj_proj-players-v3"}


def _team(v) -> str | None:
    v = (v or "").strip()
    return v.split(" ")[0] or None


def _backtest(season: int) -> dict:
    p = config.ROOT / "data" / "backtests" / "early2026.json"
    if season != 2026 or not p.exists():
        return {}
    return {g["game_id"]: g for g in json.loads(p.read_text())["games"]}


def fill(season: int) -> dict:
    """Backtest picks for games where a series has no live pick: {game_id: {model: team, 'covered': team, 'how': {}}}."""
    out: dict[str, dict] = {}
    if season != 2026:
        return out
    for name in ("week6_fill.json", "chart_fill.json"):
        p = config.ROOT / "data" / "backtests" / name
        for g in json.loads(p.read_text())["games"] if p.exists() else []:
            old = out.get(g["game_id"], {})
            out[g["game_id"]] = {**g, **old, "how": {**g.get("how", {}), **old.get("how", {})}}
    return out


MODELS = ("official", "hybrid", "v1", "v3", "keynum")


def hawk_series() -> list[tuple[str, str]]:
    """The tracked Market Hawk and frozen-line models as chart series ('hk_<model_id>'), appended after the house series."""
    from engine.picks.imported_models import FROZEN, HAWK
    return [(f"hk_{m}", f"{lab} (Market Hawk)") for m, lab in HAWK.items()] + [(f"hk_{m}", lab) for m, lab in FROZEN.items()]


def build(sched: pl.DataFrame, season: int, live_rows: list[dict], hawk: dict | None = None) -> dict:
    """{'games': [{id, label, week, kind, d: {series: +1/-1}, bt: [series], how: {series: why}}], 'cum': {series: [..]},
    'band': [..], 'verdict': str}
    hawk: {game_id: {model_id: [basis, 'W'|'L']}} from imported_models.per_game (comparison only). When given, the
    Market Hawk and frozen-line models are extra series 'hk_<model_id>' on every game they have a graded prediction for; one that was rerun
    after the games is listed in the game's 'bt'. They never touch the verdict."""
    lines = {r["game_id"]: r for r in league_lines.load()}
    preds = {p["game_id"]: p for p in store.read_rows(final.predictions_path()) if not p.get("supersedes")}
    graded = {r["game_id"]: r for r in live_rows}
    bt = _backtest(season)
    fl = fill(season)
    done = sched.filter(pl.col("season") == season, pl.col("result").is_not_null()).sort("kickoff_utc", "game_id")
    hk = hawk_series() if hawk else []
    games, cum = [], {k: [] for k, _ in SERIES + hk}
    tot = {k: 0 for k, _ in SERIES + hk}
    for g in done.iter_rows(named=True):
        gid = g["game_id"]
        ln = lines.get(gid)
        if ln is None:
            continue
        line = float(ln["spread"])
        res = grade_league(g["home_score"], g["away_score"], line)
        if res is Result.PUSH:
            continue
        home_cov = res is Result.HOME_COVER
        win = lambda team: None if team is None else (team == g["home_team"]) == home_cov
        live = gid in preds and gid in graded
        if live:
            gr = graded[gid]
            picks = {"official": preds[gid]["pick_team"], "keynum": gr.get("shadow_pick") or None,
                     **{k: _team(gr.get(f)) for k, f in LIVE_FIELD.items()}}
        else:
            picks = {k: None for k in MODELS}
        replay = {} if live else bt.get(gid, {})
        f = fl.get(gid, {})
        filled = [k for k in MODELS if picks.get(k) is None and (replay.get(k) or f.get(k))]
        for k in filled:
            picks[k] = replay.get(k) or f[k]
        how = {k: v for k, v in f.get("how", {}).items() if k in filled}
        picks["favorite"] = g["home_team"] if line < 0 else g["away_team"]
        picks["home"] = g["home_team"]
        d = {}
        for k, team in picks.items():
            w = win(team)
            if w is not None:
                tot[k] += 1 if w else -1
                d[k] = 1 if w else -1
            cum[k].append(tot[k])
        for k, _ in hk:
            r = (hawk or {}).get(gid, {}).get(k[3:])
            if r:
                if r[0] != "live":
                    filled.append(k)
                tot[k] += 1 if r[1] == "W" else -1
                d[k] = 1 if r[1] == "W" else -1
            cum[k].append(tot[k])
        games.append({"id": gid, "label": f"{g['away_team']} @ {g['home_team']}", "week": int(g["week"]),
                      "kind": "live" if live else "backtest", "d": d, **({"bt": filled} if filled else {}),
                      **({"how": how} if how else {})})
    n = len(games)
    band = [round(1.96 * math.sqrt(i + 1), 2) for i in range(n)]
    out = {"games": games, "cum": cum, "band": band}
    mine = [g["d"]["official"] for g in games if "official" in g["d"] and "official" not in g.get("bt", [])]
    n_live = len(mine)                                         # graded live official picks only
    if n_live:
        w, net = mine.count(1), sum(mine)
        z = net / math.sqrt(n_live)
        out["verdict"] = ("Above the luck band" if z > 1.96 else "Below the luck band" if z < -1.96 else
                          "Inside the luck band: too early to tell skill from luck") + \
            (f" (live official picks only: {w}-{n_live - w} on {n_live} graded, {net:+d} net wins; "
             f"a coin-flipper would be within ±{round(1.96 * math.sqrt(n_live))}. Backtest games are drawn on the chart "
             "but never count here.)")
    out["live_official_graded"] = n_live
    return out
