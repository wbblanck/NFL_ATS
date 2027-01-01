import datetime as dt
import json
from pathlib import Path

import pytest

from engine.data import store
from engine.frozenline import chance as ch
from engine.frozenline import market, run, table
from engine.picks import final
from engine.picks import imported_models as im

UTC = dt.timezone.utc
KICK = dt.datetime(2026, 12, 27, 18, tzinfo=UTC)          # Sunday 1 PM ET; the pool line froze Tuesday Dec 22, 12 PM ET
LOCK = KICK - dt.timedelta(minutes=15)
ROOT = Path(__file__).resolve().parents[1]


def _cap(hours, spread, price="1.909", book="dk", gid="g1"):
    at = KICK - dt.timedelta(hours=hours)
    return {"status": "ok", "book": book, "game_id": gid, "captured_at": at.isoformat(), "home_spread": str(spread),
            "home_price_decimal": price, "minutes_to_lock": str((LOCK - at).total_seconds() / 60)}


def test_even_price_on_the_pool_line_is_a_tie_and_goes_to_away():
    caps = market.by_game([_cap(.4, -3.5)])["g1"]
    got = run.chances(-3.5, 45, caps, KICK)
    assert set(got) == {"fl_path", "fl_fair"} and got["fl_fair"][1]      # no strength input: only the market models
    assert im.side(ch.as_margin(*[got["fl_fair"][0], -3.5, 45], tie=True), -3.5) == "away"


def test_side_follows_the_move_and_the_price():
    c = lambda s, p="1.909": run.chances(-3.5, 45, market.by_game([_cap(.4, s, p)])["g1"], KICK)["fl_fair"][0]
    assert c(-5.5) > .5 > c(-2.5)                                    # market moved toward home / toward away
    assert c(-3.5, "1.80") > .5 > c(-3.5, "2.02")                     # unmoved: the side the price leans to
    for p in (c(-5.5), c(-2.5)):
        assert (im.side(ch.as_margin(p, -3.5, 45), -3.5) == "home") == (p > .5)


def test_market_ignores_old_late_and_excluded_captures():
    rows = [_cap(.4, -3, book="pinnacle"), _cap(.1, -9), _cap(8, -4)]    # Pinnacle, after lock, more than six hours old
    caps = market.by_game(rows)["g1"]
    assert [c[2] for c in caps] == [-4.0] and market.now(caps, 45) is None and run.chances(-3.5, 45, caps, KICK) == {}


def test_history_uses_the_last_capture_at_or_before_each_time():
    caps = market.by_game([_cap(130, -1), _cap(80, -2), _cap(30, -3), _cap(5, -4), _cap(.4, -5)])["g1"]
    f = lambda s: pytest.approx(ch.fair_margin(s, ch.price_chance("1.909"), 45), abs=1e-9)
    assert market.history(caps, KICK, 45) == [f(-1), f(-2), f(-3), f(-4), f(-5)]
    assert market.history(market.by_game([_cap(.4, -5)])["g1"], KICK, 45) == [f(-5)] * 5


def test_table_lookup_interpolates_and_refuses_another_line():
    t = {"line": -3.5, "total": 45, "now": [-4, -3], "dh": [-1, 1], "v3": [0, 2], "c": [0, 2], "p": [.4] * 8 + [.6] * 8}
    h = ch.fair_margin(-3.5, .5, 45)
    assert table.lookup(t, -3.5, -3.5, h, 1, 1) == pytest.approx(.5)
    assert table.lookup(t, -3.5, -9, h, 50, -50) == pytest.approx(.4)
    assert table.lookup(t, -2.5, -3.5, h, 1, 1) is None


def _files(monkeypatch, tmp_path, preds, caps, inputs=()):
    monkeypatch.setattr(final, "predictions_path", lambda: tmp_path / "predictions.csv")
    monkeypatch.setattr(im, "path", lambda: tmp_path / "imported.csv")
    monkeypatch.setattr(run, "inputs_path", lambda: tmp_path / "inputs.csv")
    real = store.read_rows
    monkeypatch.setattr(store, "read_rows", lambda p: preds if Path(p).name == "predictions.csv" else caps if Path(p).name == "market_captures.csv"
                        else list(inputs) if Path(p).name == "inputs.csv" else real(p))


def _pred(gid="g1", **k):
    return {"game_id": gid, "season": "2026", "week": "99", "league_line": "-3.5", "market_total": "45", "supersedes": "",
            "kickoff_utc": KICK.isoformat(), "lock_utc": LOCK.isoformat(), **k}


def test_rows_only_for_games_already_picked_and_before_lock(monkeypatch, tmp_path):
    _files(monkeypatch, tmp_path, [_pred(), _pred("g2")], [_cap(.4, -4.5), _cap(.4, -4.5, gid="g3")],
           [{"game_id": "g1", "c": "5", "v3": "4"}])
    at = LOCK - dt.timedelta(minutes=3)
    rows = run.build(at, 55)
    assert {(r["game_id"], r["model_id"]) for r in rows} == {("g1", m) for m in ("fl_path", "fl_fair", "fl_logit", "fl_fair_c")}   # no table: no TabPFN
    assert run.build(LOCK, 55) == [] and run.build(LOCK - dt.timedelta(hours=3), 55) == []
    # a second pass writes nothing for a game that already has rows
    im.ingest([{**{k: v for k, v in r.items() if k != "lock"}, "generated_at": at.isoformat()} for r in rows])
    assert run.build(at, 55) == []


def test_a_broken_game_does_not_cost_the_others(monkeypatch, tmp_path):
    _files(monkeypatch, tmp_path, [_pred("bad", league_line="x"), _pred()], [_cap(.4, -4.5)])
    assert {r["game_id"] for r in run.build(LOCK - dt.timedelta(minutes=3), 55)} == {"g1"}


def test_the_lock_run_calls_it_only_after_the_picks_are_pushed_and_sent():
    y = (ROOT / ".github/workflows/lock-run.yml").read_text()
    pick, sent, ours = y.index("lock-run --wait"), y.rindex('notify "$T0"\n              #'), y.index("engine.frozenline.run")
    assert pick < sent < ours
    line = next(x for x in y.splitlines() if "engine.frozenline.run" in x)
    assert "timeout" in line and "||" in line
    assert y.index("publish-dashboard.yml", ours) > y.index("commit ||", ours)      # the page is rebuilt once the rows are pushed
    # the pick code never imports the comparison
    assert "frozenline" not in (ROOT / "src/engine/picks/final.py").read_text()


def test_committed_backtest_rows_reproduce_the_scored_records():
    rows = [r for r in store.read_rows(ROOT / "data/predictions/imported_models.csv") if r["model_id"] in im.FROZEN and r["kind"] == "backfill"]
    assert {m: sum(r["model_id"] == m for r in rows) for m in im.FROZEN} == dict.fromkeys(im.FROZEN, 240)
    assert json.loads((ROOT / "src/engine/frozenline/params.json").read_text())["trained_through"] == 2022


def test_strength_never_reads_the_week_it_predicts():
    pd = pytest.importorskip("pandas")
    np = pytest.importorskip("numpy")
    from engine.frozenline import strength
    n = 60
    k = pd.Series(pd.date_range("2024-09-08", periods=n, freq="3D", tz="UTC"))
    d = pd.DataFrame({"season": 2024, "week": np.arange(n) // 4 + 1, "home_team": ["A", "B"] * 30, "away_team": ["C", "D"] * 30, "f_neutral": 0.0,
                      "prediction_time_utc": k - pd.Timedelta(days=1), "label_available_at_utc": k + pd.Timedelta(days=2),
                      "close": -3.0, "margin": 7.0})
    a = strength.market_rating(d)
    e = d.copy()
    e.loc[40:, ["close", "margin"]] = 40.0
    b = strength.market_rating(e)
    assert (a[:40] == b[:40]).all() and a[-1] != b[-1]
