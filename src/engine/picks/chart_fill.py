"""Backtest picks for the games a chart series has no live pick for, so every line on the season chart covers the same
games (owner request 2026-12-31). HYPOTHETICAL: written to data/backtests/chart_fill.json only, never to
predictions.csv, projections.csv, the live record or the standings.

    python -m engine.picks.chart_fill          # adds what is missing; never changes a game already filled

Week 6's earlier fill (data/backtests/week6_fill.json) and the weeks 1-2 replays (early2026.json) are used as they are.

Rules, fixed before any filled pick was graded. Every input is dated before the game's kickoff.
  Official   1. the early default pick, if one was saved before the lock (data/predictions/default_picks.csv);
             2. else the published reconstruction (data/hypothetical/missed_picks_2026-10-20.csv);
             3. else the engine's pick rule on Pinnacle's line at the lock from OddsPapi history;
             4. else the engine's pick rule on the last market capture at or before kickoff - 20 min
                (Pinnacle, else the median of books).
             The margin model is fit on games finished before the pick; the total is nflverse's (as in 2).
  Key-number the shadow margin model on the same market line.
  v1, v3     the frozen projection models on data dated before the game, against the pool line. v3 uses the injury
             report as downloaded now (the 2026 release has no timestamps), so it is approximate. Where v3 did record a
             pick at lock but it is not scored because the injury report was not out, that recorded pick is used.
  Hybrid     the live pick (or the filled Official pick) on a 1+ point move, else the v1 pick.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import sys

import polars as pl

from engine import config
from engine.data import league_lines, store
from engine.picks import curve, default_picks, final, hybrid
from engine.picks.grading import Result, grade_league

SERIES = ("official", "hybrid", "v1", "v3", "keynum")
PICK_LEAD = dt.timedelta(minutes=20)
FINISHED_AFTER = dt.timedelta(hours=4)          # engine.picks.hypothetical: a result is usable once the game has ended
V1, V3 = "proj-poisson-v1", "proj-players-v3"


def path():
    return config.ROOT / "data" / "backtests" / "chart_fill.json"


def _ts(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def _read(p) -> list[dict]:
    if not p.exists():
        return []
    with open(p, newline="") as fh:
        return list(csv.DictReader(fh))


def history_line(g: dict, rows: list[dict]) -> float | None:
    """Pinnacle's home spread at the lock, from OddsPapi history."""
    for r in rows:
        if (r["home_team"], r["away_team"]) == (g["home_team"], g["away_team"]) and r["lock_spread"] \
                and abs(_ts(r["kickoff_utc"]) - g["kickoff_utc"]) < dt.timedelta(days=1):
            return float(r["lock_spread"])
    return None


def captured_line(game_id: str, cutoff: dt.datetime, rows: list[dict]) -> tuple[float, str, str] | None:
    """(home spread, source, captured_at) from the last capture at or before `cutoff`."""
    from engine.data import market
    mine = [r for r in rows if r["game_id"] == game_id and r["status"] == "ok" and _ts(r["captured_at"]) <= cutoff]
    if not mine:
        return None
    last = max(mine, key=lambda r: _ts(r["captured_at"]))
    cons = market.consensus([{**r, "home_spread": float(r["home_spread"])} for r in mine
                             if r["capture_id"] == last["capture_id"]], reference_book=final.MARKET_BOOK)
    if cons["reference"] is not None:
        return cons["reference"], "capture:pinnacle", last["captured_at"]
    return cons["median"], "capture:median", last["captured_at"]


def missing_series(game_id: str, pred: dict | None, proj: dict, have: dict) -> list[str]:
    """The series with no live pick and no fill yet for one game."""
    need = []
    for k in SERIES:
        if have.get(k):
            continue
        if pred is None:
            need.append(k)
        elif k == "v1" and not (proj.get(V1, {}).get(game_id) or {}).get("proj_pick"):
            need.append(k)
        elif k == "v3":
            r = proj.get(V3, {}).get(game_id)
            if not r or not r.get("proj_pick") or "INJ_STATUS_MISSING" in (r.get("inputs") or ""):
                need.append(k)
        elif k == "keynum" and not pred.get("shadow_pick_keynum"):
            need.append(k)
    return need


def build(sched: pl.DataFrame, season: int, team_games, v3_loader) -> list[dict]:
    """The fill rows for every finished week 3+ game with a pool line and a series missing (existing rows are kept)."""
    from engine.models import players_v3_live as L
    from engine.models import projection as P
    from engine.models.margin_dist import MarginDist

    old = {g["game_id"]: g for g in json.loads(path().read_text())["games"]} if path().exists() else {}
    have = curve.fill(season)
    preds = {p["game_id"]: p for p in store.read_rows(final.predictions_path()) if not p.get("supersedes")}
    proj: dict = {}
    for r in store.read_rows(final.projections_path()):
        proj.setdefault(r.get("model_version") or V1, {})[r["game_id"]] = r
    lines = {r["game_id"]: float(r["spread"]) for r in league_lines.load()}
    defaults = default_picks.latest()
    hyp = {r["game_id"]: r for r in _read(config.ROOT / "data" / "hypothetical" / "missed_picks_2026-10-20.csv")
           if r["status"] == "ok"}
    hist = _read(config.path("lines") / "oddspapi_pinnacle_history.csv")
    caps = _read(config.path("lines") / "market_captures.csv")

    todo = []
    done = sched.filter(pl.col("season") == season, pl.col("result").is_not_null(), pl.col("week") >= 3)
    for g in done.sort("kickoff_utc", "game_id").iter_rows(named=True):
        need = missing_series(g["game_id"], preds.get(g["game_id"]), proj, have.get(g["game_id"], {}))
        if need and g["game_id"] in lines:
            todo.append((g, need))
    if not todo:
        return list(old.values())

    feats, v3model = {}, None
    ids = [g["game_id"] for g, need in todo if "v3" in need]
    if ids:
        v3 = v3_loader(ids)
        v3model = v3["model"]
        feats = {(r["game_id"], r["team"]): r for r in v3["features"].iter_rows(named=True)}

    for g, need in todo:
        gid, line, home, away = g["game_id"], lines[g["game_id"]], g["home_team"], g["away_team"]
        res = grade_league(g["home_score"], g["away_score"], line)
        if res is Result.PUSH:
            continue
        row = old.get(gid) or {"game_id": gid, "week": int(g["week"]), "line": line,
                               "covered": home if res is Result.HOME_COVER else away, "how": {}}
        side = lambda p_home: home if p_home > 0.5 else away
        pred = preds.get(gid)
        picks = {"official": pred["pick_team"] if pred else row.get("official") or have.get(gid, {}).get("official")}
        drift = None
        if pred:
            drift = pred.get("drift")
        else:
            as_of = g["kickoff_utc"] - PICK_LEAD
            when = as_of - FINISHED_AFTER
            dist = final.fit_dist(sched, when)[0]
            d, h = defaults.get(gid), hyp.get(gid)
            if d:
                mkt, src, at = float(d["market"]), "default pick", d["saved_at"]
                picks["official"], drift = d["pick_team"], d["drift"]
                row["how"]["official"] = "early default pick"
            else:
                if h:
                    mkt, src, at = float(h["pinnacle_home_spread"]), "reconstruction", h["as_of_utc"]
                elif (x := history_line(g, hist)) is not None:
                    mkt, src, at = x, "oddspapi history:pinnacle", g["lock_utc"].isoformat()
                elif (c := captured_line(gid, as_of, caps)) is not None:
                    mkt, src, at = c
                else:
                    print(f"{gid}: no market line before the pick time, not filled", file=sys.stderr)
                    continue
                if h:
                    picks["official"], drift = h["pick_team"], h["drift"]
                else:
                    tdist, total = final.fit_total_dist(sched, when), g.get("total_line")
                    prob = (lambda a, b, T=total: tdist.cover_probs(a, b, T)) if tdist and total is not None else dist
                    dec = final.decide(line, mkt, None, prob)
                    picks["official"], drift = home if dec["pick"] == "home" else away, dec["drift"]
            if "official" in need:
                row["official"] = picks["official"]
                row["market"] = {"spread": mkt, "source": src, "as_of": str(at)}
            if "keynum" in need:
                shadow = MarginDist(kind=final.SHADOW).fit(dist.c, dist.m)
                row["keynum"] = side(shadow.cover_probs(mkt, line)[0])

        if "v1" in need or "v3" in need or "hybrid" in need:
            rt = P.fit(team_games, season * 25 + int(g["week"]), season, final.PROJ_H, final.PROJ_LAM)
            h_, a_ = P.FRANCHISE.get(home, home), P.FRANCHISE.get(away, away)
            q = rt.rates(h_, a_)

            def p_cover(q):
                pr = P.Projection(P.points_pmf(q["home_td"], q["home_fg"], rt.p_xp, rt.p_2),
                                  P.points_pmf(q["away_td"], q["away_fg"], rt.p_xp, rt.p_2))
                return pr.p_home_cover(line)

            rec = proj.get(V1, {}).get(gid) or {}
            v1_pick = rec.get("proj_pick") or side(p_cover(q))
            if "v1" in need:
                row["v1"] = v1_pick
            if "v3" in need:
                r3 = proj.get(V3, {}).get(gid) or {}
                fh, fa = feats.get((gid, h_)), feats.get((gid, a_))
                if r3.get("proj_pick"):
                    row["v3"] = r3["proj_pick"]
                    row["how"]["v3"] = "picked at lock, no injury report"
                elif fh and fa and not any(f[c] is None for f in (fh, fa) for c in v3model["features"]):
                    q3 = {f"{s}_{k}": q[f"{s}_{k}"] * L.multiplier(f, v3model, k)
                          for s, f in (("home", fh), ("away", fa)) for k in ("td", "fg")}
                    row["v3"] = side(p_cover(q3))
                else:
                    print(f"{gid}: v3 features missing, not filled", file=sys.stderr)
            if "hybrid" in need:
                row["hybrid"] = hybrid.pick(picks["official"], drift, v1_pick)[0]
        old[gid] = row
    return [old[k] for k in sorted(old)]


SOURCE = ("HYPOTHETICAL picks for games a chart series has no live pick for, made after the games from inputs dated before "
          "kickoff (rules: src/engine/picks/chart_fill.py). Used only by the dashboard's season chart and season-by-week "
          "table, marked as backtest; never part of the official or live record.")


def main() -> int:
    import nflreadpy as nfl

    from engine.data import nflverse
    from engine.models import players_v3_live as L
    from engine.models import projection as P

    season = 2026
    sched = nflverse.regular_season_schedule(save=False)[0]
    every = nflverse.pull("schedules", save=False)[0]
    team_games = P.team_games(nfl.load_team_stats(seasons=list(range(1999, season + 1))), every)
    rows = build(sched, season, team_games, L.loader(sched, every))
    path().write_text(json.dumps({"source": SOURCE, "games": rows}, indent=1) + "\n")
    print(f"{len(rows)} games in {path()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
