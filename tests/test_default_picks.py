"""Default (early) picks: saved only before lock, stand only without a final pick, kept out of the Official record."""
import csv
import datetime as dt
import json

import polars as pl

from engine.data import market, store
from engine.picks import coverage, default_picks as D
from engine.picks import final, live, preview
from streamlit_app import live as strip
from tests.conftest import FIX
from tests.test_final_picks import _with_history
from tests.test_integrity import CLE, GB, _lines

EVENTS = json.loads((FIX / "parlay_nfl_spreads_trimmed.json").read_text())
UTC = dt.timezone.utc
GID = "2026_03_CAR_CLE"
LOCK = dt.datetime(2026, 9, 27, 16, 45, tzinfo=UTC)
EARLY = LOCK - dt.timedelta(hours=30)


def _setup(root, week3_schedule, when=EARLY, lines=CLE):
    _lines(root, lines)
    sched = _with_history(week3_schedule)
    market.capture(sched, now=when, events=EVENTS, all_games=True)
    return sched


def _played(sched, home=30, away=10):
    hit = pl.col("game_id") == GID
    if "home_score" not in sched.columns:
        sched = sched.with_columns(pl.lit(None, pl.Int64).alias("home_score"), pl.lit(None, pl.Int64).alias("away_score"))
    return sched.with_columns(pl.when(hit).then(home).otherwise(pl.col("home_score")).alias("home_score"),
                              pl.when(hit).then(away).otherwise(pl.col("away_score")).alias("away_score"),
                              pl.when(hit).then(home - away).otherwise(pl.col("result")).alias("result"))


def test_saves_the_dashboards_early_pick_once_until_something_changes(tmp_root, week3_schedule):
    sched = _setup(tmp_root, week3_schedule)
    rows = D.save(sched, EARLY)
    assert [r["game_id"] for r in rows] == [GID]                       # only the game with a pool line
    shown = {r["game_id"]: r for r in preview.build(sched, 2026, 3, EARLY)}[GID]
    assert shown["status"] == "provisional" and rows[0]["pick_team"] == shown["pick"]
    assert D.save(sched, EARLY + dt.timedelta(hours=1)) == []          # nothing changed
    moved = [dict(r, home_spread=float(r["home_spread"]) - 6, captured_at=(EARLY + dt.timedelta(hours=2)).isoformat())
             for r in store.read_rows(tmp_root / "data/lines/market_captures.csv") if r["game_id"] == GID]
    store.append_rows(tmp_root / "data/lines/market_captures.csv", market.FIELDS, moved)
    assert len(D.save(sched, EARLY + dt.timedelta(hours=3))) == 1      # the market moved: a new row, the old one is kept
    assert len(store.read_rows(D.path())) == 2 and D.latest()[GID]["pick_team"] == "CLE"
    assert store.read_rows(final.predictions_path()) == []             # the final-pick file is never touched


def test_nothing_is_saved_at_or_after_the_lock_and_late_rows_are_ignored(tmp_root, week3_schedule):
    sched = _setup(tmp_root, week3_schedule)
    for now in (LOCK - dt.timedelta(minutes=4), LOCK, LOCK + dt.timedelta(hours=1)):
        assert D.save(sched, now) == []
    row = {"saved_at": LOCK.isoformat(), "lock_utc": LOCK.isoformat(), "game_id": GID}
    assert D.latest([row]) == {}


def test_default_stands_only_after_lock_and_without_a_final_pick(tmp_root, week3_schedule):
    sched = _setup(tmp_root, week3_schedule)
    D.save(sched, EARLY)
    assert D.standing(set(), LOCK - dt.timedelta(minutes=1)) == {}
    assert set(D.standing(set(), LOCK)) == {GID} and D.standing({GID}, LOCK) == {}
    card = lambda now: {r["game_id"]: r for r in preview.build(sched, 2026, 3, now)}[GID]
    after = card(LOCK + dt.timedelta(minutes=1))
    assert after["status"] == "default" and after["pick"] == D.latest()[GID]["pick_team"] and after["league_line"] == 2.5


def test_final_pick_is_unchanged_by_a_default_and_replaces_it(tmp_root, week3_schedule):
    sched = _setup(tmp_root, week3_schedule)
    D.save(sched, EARLY)
    now = LOCK - dt.timedelta(minutes=5)
    with_default = final.run(sched, now=now, window_minutes=6, events=EVENTS, totals=[])
    final.predictions_path().unlink()
    D.path().unlink()
    without = final.run(sched, now=now, window_minutes=6, events=EVENTS, totals=[])
    skip = {"prediction_id"}
    assert [{k: v for k, v in r.items() if k not in skip} for r in with_default] == \
           [{k: v for k, v in r.items() if k not in skip} for r in without]
    assert GID in {r["game_id"] for r in with_default}


def test_records_keep_defaults_apart(tmp_root, week3_schedule):
    sched = _setup(tmp_root, week3_schedule, lines=CLE + GB)
    D.save(sched, EARLY)
    gb = final.run(sched, now=dt.datetime(2026, 9, 25, 0, 0, tzinfo=UTC) - dt.timedelta(minutes=5), events=EVENTS, totals=[])
    assert [r["game_id"] for r in gb] == ["2026_03_ATL_GB"]             # the only final pick
    s = live.grade(_played(sched))
    assert s["N"] == 0 and s["pending"] == 1                            # Official: the final pick only
    d = s["defaults"]
    assert d["W"] + d["L"] == 1 and d["rows"][0]["game_id"] == GID
    assert (d["rows"][0]["result"] == "W") == (d["rows"][0]["pick"] == "CLE")
    assert s["coverage"]["counts"][coverage.DEFAULT_PICK] == 1
    md = (tmp_root / "data/predictions/live_record.md").read_text()
    assert "**0-0** (0 graded)" in md and "Default picks (the early pick saved before lock" in md and GID in md
    assert f"| {GID} |" not in md                                       # not in the Official table


def test_coverage_and_crash_alerts_name_the_default(tmp_root, week3_schedule):
    sched = _setup(tmp_root, week3_schedule)
    D.save(sched, EARLY)
    want = D.text(D.latest()[GID])
    rep = coverage.report(sched.filter(pl.col("game_id") == GID), [], LOCK + dt.timedelta(hours=1), season=2026, defaults=D.latest())
    assert rep["counts"][coverage.DEFAULT_PICK] == 1 and rep["counts"][coverage.MISSING_PICK] == 0 and rep["prediction_rows"] == 0
    assert f"DEFAULT PICK STANDS: {GID} {want}" in coverage.alert_text(rep, LOCK + dt.timedelta(hours=1))
    txt = D.failure_alert(set(), LOCK - dt.timedelta(minutes=8), 90)
    assert txt.startswith("FINAL RUN FAILED") and f"CAR@CLE {want}" in txt
    assert D.failure_alert({GID}, LOCK - dt.timedelta(minutes=8), 90) == ""      # already has its final pick
    assert D.failure_alert(set(), LOCK, 90) == ""                                # too late to act on


def test_needs_one_off_job_carries_the_default():
    ko = dt.datetime(2026, 12, 25, 18, 0, tzinfo=UTC)
    sched = pl.DataFrame({"game_id": ["g"], "season": [2026], "week": [16], "kickoff_utc": [ko]})
    d = {"g": {"pick_team": "GB", "home_team": "CHI", "league_line": "-2.5"}}
    now = ko - dt.timedelta(days=1)
    assert "default pick GB +2.5" in coverage.alert_text(coverage.report(sched, [], now, defaults=d), now)


def test_live_strip_uses_the_default_and_labels_it(tmp_path):
    p = tmp_path / "data/predictions"
    p.mkdir(parents=True)
    (p / "predictions.csv").write_text(",".join(final.FIELDS) + "\n")
    row = {f: "" for f in D.FIELDS} | {"saved_at": EARLY.isoformat(), "lock_utc": LOCK.isoformat(), "game_id": GID,
                                       "home_team": "CLE", "away_team": "CAR", "league_line": "2.5", "pick_team": "CLE"}
    with open(p / "default_picks.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=D.FIELDS)
        w.writeheader()
        w.writerow(row)
    got = strip.load_picks(tmp_path)[("CLE", "CAR")]
    g = {"home": {"code": "CLE", "score": 7}, "away": {"code": "CAR", "score": 0}}
    assert strip.cards([g], {("CLE", "CAR"): got})[0]["pick"][0] == {
        "who": "Default pick", "team": "CLE", "line": "+2.5", "cls": "cov", "txt": "Covering by 9.5"}
