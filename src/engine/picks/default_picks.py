"""Default picks: the early pick, saved before a game's lock, that stands if the final (lock-time) run fails.

Owner decision 2026-12-22, after 20 of 191 games (2026 weeks 3-15) ended with no pick although most had an early pick on
the dashboard. The rule is the live pick rule on the latest captured market (engine.picks.preview), nothing new.

* Saved to data/predictions/default_picks.csv, append-only: a new row only when a game's pick, pool line or market changed.
  The game's default is its last row. Rows are written by the published dashboard build and the market-capture workflow.
* Only before the lock: nothing is saved within SAVE_MARGIN_MIN of it, and a row stamped at or after its game's lock is
  ignored by every reader. Defaults are never written or changed after the fact, so earlier missed games stay missed.
* A final pick always replaces the default. predictions.csv is untouched: the lock run does not read this file.
* Kept apart in the records: a default that stood has its own class (DEFAULT_PICK) and its own W-L line in live_record.md. It
  is not in the Official record, which stays final picks only, nor in any tracked-model comparison.
"""
from __future__ import annotations

import datetime as dt

import polars as pl

from engine import config
from engine.data import store

FIELDS = ["saved_at", "season", "week", "game_id", "home_team", "away_team", "kickoff_utc", "lock_utc", "league_line",
          "market", "market_captured_at", "drift", "p_home_cover", "pick_team", "flags"]
SAVE_MARGIN_MIN = 5      # the commit and push need a moment: never save a default this close to the lock
AHEAD_DAYS = 8


def path():
    return config.path("predictions") / "default_picks.csv"


def _t(v) -> dt.datetime:
    return v if isinstance(v, dt.datetime) else dt.datetime.fromisoformat(str(v))


def latest(rows: list[dict] | None = None) -> dict[str, dict]:
    """game_id -> its default: the last row saved before that game's lock."""
    out: dict[str, dict] = {}
    for r in store.read_rows(path()) if rows is None else rows:
        if _t(r["saved_at"]) >= _t(r["lock_utc"]):
            continue
        cur = out.get(r["game_id"])
        if cur is None or _t(r["saved_at"]) >= _t(cur["saved_at"]):
            out[r["game_id"]] = r
    return out


def standing(final_ids: set[str], now: dt.datetime, rows: list[dict] | None = None) -> dict[str, dict]:
    """Defaults that count: the lock has passed and there is no final pick."""
    return {g: r for g, r in latest(rows).items() if g not in final_ids and _t(r["lock_utc"]) <= now}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def save(sched: pl.DataFrame, now: dt.datetime | None = None, ahead_days: int = AHEAD_DAYS) -> list[dict]:
    """Append the current early pick of every upcoming game with a pool line, a captured market and no final pick, when it
    differs from the game's last saved default. Returns the rows written."""
    from engine.picks import preview
    now = now or dt.datetime.now(dt.timezone.utc)
    up = sched.filter((pl.col("lock_utc") > now + dt.timedelta(minutes=SAVE_MARGIN_MIN))
                      & (pl.col("lock_utc") <= now + dt.timedelta(days=ahead_days)))
    if up.height == 0:
        return []
    locks = dict(zip(up["game_id"].to_list(), up["lock_utc"].to_list()))
    last, new = latest(), []
    for season, week in sorted(set(zip(up["season"].to_list(), up["week"].to_list()))):
        for r in preview.build(sched, season, week, now):
            if r["game_id"] not in locks or r["status"] != "provisional" or not r.get("pick") \
                    or r.get("league_line") is None or r.get("market") is None:
                continue
            old = last.get(r["game_id"])
            if old and (old["pick_team"], _num(old["league_line"]), _num(old["market"])) == \
                    (r["pick"], float(r["league_line"]), float(r["market"])):
                continue
            new.append({"saved_at": now.isoformat(timespec="seconds"), "season": season, "week": week,
                        "game_id": r["game_id"], "home_team": r["home"], "away_team": r["away"],
                        "kickoff_utc": r["kickoff_utc"], "lock_utc": locks[r["game_id"]].isoformat(),
                        "league_line": r["league_line"], "market": r["market"], "market_captured_at": r["market_time"],
                        "drift": r["drift"], "p_home_cover": None if r["p_home"] is None else round(float(r["p_home"]), 4),
                        "pick_team": r["pick"], "flags": r["flags"].replace("PROVISIONAL", "DEFAULT")})
    store.append_rows(path(), FIELDS, new)
    return new


def text(r: dict) -> str:
    """'GB +2.5': the default side with its pool spread."""
    line = float(r["league_line"])
    v = line if r["pick_team"] == r["home_team"] else -line
    return f"{r['pick_team']} {v:+.1f}"


def failure_alert(final_ids: set[str], now: dt.datetime, window_minutes: float, rows: list[dict] | None = None) -> str:
    """Phone text for a lock run that crashed: the default picks of the games still to lock in the window. Reads only the
    saved file, never the schedule, whose download can be what failed. '' when there is nothing to name."""
    end = now + dt.timedelta(minutes=window_minutes)
    due = [r for g, r in latest(rows).items() if g not in final_ids and now < _t(r["lock_utc"]) <= end]
    if not due:
        return ""
    due.sort(key=lambda r: (r["lock_utc"], r["game_id"]))
    return ("FINAL RUN FAILED, retrying. Default picks until a final pick arrives: "
            + " · ".join(f"{r['away_team']}@{r['home_team']} {text(r)}" for r in due))


def grade(defaults: dict[str, dict], scores: dict[str, dict]) -> dict:
    """W-L of the defaults that stood, on the pool line stored in each one."""
    from engine.picks.grading import Result, grade_league
    out = []
    for g, r in sorted(defaults.items(), key=lambda kv: (kv[1]["kickoff_utc"], kv[0])):
        s = scores.get(g)
        res = None
        if s is not None:
            home = grade_league(s["home_score"], s["away_score"], float(r["league_line"])) is Result.HOME_COVER
            res = "W" if (r["pick_team"] == r["home_team"]) == home else "L"
        out.append({"game_id": g, "week": r["week"], "season": r["season"], "pick": r["pick_team"],
                    "league_line": float(r["league_line"]), "saved_at": r["saved_at"], "result": res,
                    "score": "" if s is None else f"{s['away_score']}-{s['home_score']}"})
    return {"W": sum(x["result"] == "W" for x in out), "L": sum(x["result"] == "L" for x in out),
            "pending": sum(x["result"] is None for x in out), "rows": out}
