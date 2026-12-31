import datetime as dt
import json

from engine.picks import dashboard as D

UTC = dt.timezone.utc


def _k(day, h, m=0):                      # an Eastern (EDT, UTC-4) wall-clock kickoff, as UTC
    return dt.datetime(2026, 9, day, h, m, tzinfo=dt.timezone(dt.timedelta(hours=-4))).astimezone(UTC)


def test_slots_group_by_day_and_gap_with_readable_labels():
    ko = {"thu": _k(24, 20, 15), "s1": _k(27, 13), "s2": _k(27, 13), "s3": _k(27, 16, 5), "s4": _k(27, 16, 25),
          "snf": _k(27, 20, 20), "mnf": _k(28, 20, 15)}
    idx, meta = D.slots_for(ko)
    assert [m["day"] for m in meta] == ["Thursday", "Sunday", "Sunday", "Sunday", "Monday"]
    assert [m["times"] for m in meta] == ["8:15 PM", "1:00 PM", "4:05 & 4:25 PM", "8:20 PM", "8:15 PM"]
    assert idx["s1"] == idx["s2"] and idx["s3"] == idx["s4"] and idx["s2"] != idx["s3"]


def test_slot_label_spans_meridiem():
    _, meta = D.slots_for({"a": _k(27, 11, 30), "b": _k(27, 13)})
    assert meta[0]["times"] == "11:30 AM & 1:00 PM"


def test_signal_buckets():
    assert D._signal(0)[0] == "flat" and D._signal("0.5")[0] == "lean" and D._signal(-1)[0] == "strong"
    assert D._signal(None)[0] == "none" and D._signal("UNAVAILABLE")[0] == "none"


def _row(gid, ko, status, **kw):
    base = {"game_id": gid, "away": "AAA", "home": "BBB", "kickoff_utc": ko.isoformat(), "league_line": -3.5,
            "market": -3.0, "drift": 0.5, "p_home": 0.47, "p_away": 0.53, "pick": "AAA", "status": status,
            "market_books": 15, "market_time": (ko - dt.timedelta(minutes=20)).isoformat(),
            "proj_home": 24.0, "proj_away": 20.0, "proj_pick": "BBB", "proj_version": "proj-players-v3",
            "proj_flags": "", "home_score": None, "away_score": None}
    return {**base, **kw}


def _payload(html):
    start = html.index("const D=") + len("const D=")
    return json.JSONDecoder().raw_decode(html[start:])[0]


def test_render_merges_results_locks_and_next_pick():
    now = dt.datetime(2026, 9, 27, 12, 0, tzinfo=UTC)
    rows = [_row("g1", _k(27, 13), "final", home_score=24, away_score=16),
            _row("g2", _k(27, 20, 20), "provisional", market_time=(now - dt.timedelta(minutes=5)).isoformat())]
    results = {"g1": {"result": "L", "proj_proj-players-v3": "BBB W"}}
    live = {"W": 0, "L": 1, "N": 1, "claim_at": 256, "projection_models": {
        "proj-poisson-v1": {"W": 1, "L": 0}, "proj-players-v3": {"W": 1, "L": 0}}}
    html = D.render(rows, 2026, 3, live, now, results)
    d = _payload(html)
    assert "__DATA__" not in html and d["record"] == "0-1" and d["graded"] == 1 and d["claim_at"] == 256
    g1, g2 = d["games"]
    assert g1["res"] == "L" and g1["pres"] == "W" and g1["lead"] == 20 and g1["at"] == "12:40 PM"
    assert g1["hs"] == 24 and g1["as"] == 16
    assert g2["res"] is None and g2["pick_at"] == "8:00 PM"
    assert d["next_lock"] == {"at": "8:00 PM", "game": "AAA @ BBB"}
    assert [m["label"] for m in d["models"]] == ["Official pick", "Team-only projection", "Player projection"]
    assert d["games"][0]["slot"] != d["games"][1]["slot"]


def test_render_without_results_or_projection_models_still_works():
    now = dt.datetime(2026, 9, 27, 12, 0, tzinfo=UTC)
    d = _payload(D.render([_row("g1", _k(27, 13), "provisional")], 2026, 3, {"N": 0, "W": 0, "L": 0}, now))
    assert d["record"] == "0-0" and d["models"] == [{"label": "Official pick", "W": 0, "L": 0}]
    assert d["games"][0]["res"] is None and d["games"][0]["pres"] is None


def test_render_carries_the_score_breakdown_and_its_controls():
    now = dt.datetime(2026, 9, 27, 12, 0, tzinfo=UTC)
    side = {"baseline": 21.8, "total": 24.0, "items": [{"key": "off", "label": "BBB offense", "pts": 2.2, "note": ""}]}
    rows = [_row("g1", _k(27, 13), "provisional", proj_why={"home": side, "away": {**side, "total": 20.0}, "model": "v"})]
    html = D.render(rows, 2026, 3, {"N": 0, "W": 0, "L": 0}, now)
    assert _payload(html)["games"][0]["xp"]["home"]["total"] == 24.0
    for needle in ("How each score was built", "How the projected score was built", "Biggest drivers", "xclose"):
        assert needle in html
    assert _payload(D.render([_row("g2", _k(27, 13), "provisional")], 2026, 3, {"N": 0, "W": 0, "L": 0}, now))["games"][0]["xp"] is None


def test_current_week_is_earliest_unfinished_else_last():
    import polars as pl
    from engine.picks.dashboard import current_week
    s = pl.DataFrame({"season": [2026] * 4, "week": [3, 4, 4, 5], "result": [3, -7, None, None]})
    assert current_week(s, 2026) == 4
    assert current_week(s.with_columns(pl.lit(1).alias("result")), 2026) == 5


def test_market_hawk_models_are_tracked_rows_on_the_officials_games():
    now = dt.datetime(2026, 9, 27, 12, 0, tzinfo=UTC)
    x = {"label": "Ridge v3", "all": {"W": 108, "L": 85}, "live": {"W": 0, "L": 0}, "backfill": {"W": 108, "L": 85},
         "official": {"W": 60, "L": 50}}
    empty = dict(x, label="Ridge v2", official={"W": 0, "L": 0})
    live = {"W": 64, "L": 53, "N": 117, "claim_at": 256, "imported_models": {"ridge_v3": x, "ridge_v2": empty}}
    d = _payload(D.render([_row("g1", _k(27, 13), "final", home_score=24, away_score=16)], 2026, 3, live, now))
    hawk = [m for m in d["models"] if m.get("group") == "hawk"]
    assert [(m["label"], m["W"], m["L"], m["tracked"]) for m in hawk] == [("Ridge v3 (Market Hawk, tracked)", 60, 50, True)]
    assert "all 193 pool-line games 108-85" in hawk[0]["note"] and "live 0-0" in hawk[0]["note"]


def test_market_hawk_picks_are_per_game_chips_with_basis_and_result(monkeypatch):
    from engine.picks import imported_models as im
    ko = _k(27, 13)
    lock = ko - dt.timedelta(minutes=15)

    def r(model, margin, kind, at):
        return {"game_id": "g1", "model_id": model, "kind": kind, "margin": margin, "at": at}
    kept = {("g1", "ridge_v3"): r("ridge_v3", -6.0, "live", lock - dt.timedelta(hours=3)),       # line -3.5: -6 > 3.5? no -> away
            ("g1", "ridge_v2"): r("ridge_v2", 5.0, "live", lock - dt.timedelta(hours=3)),         # 5 > 3.5 -> home
            ("g1", "c5"): r("c5", 5.0, "backfill", lock + dt.timedelta(days=1)),
            ("g1", "blend_rx3"): r("blend_rx3", 5.0, "live", lock + dt.timedelta(minutes=1))}    # after lock -> late
    monkeypatch.setattr(im, "load", lambda rows=None: (kept, []))
    got = D._hawk_picks([_row("g1", ko, "final", home_score=24, away_score=16)])["g1"]
    by = {x[0]: x for x in got}
    assert by["Ridge v3"] == ["Ridge v3", "AAA", "L", "live", "hawk"]      # home won by 8 > 3.5, away side loses
    assert by["Ridge v2"] == ["Ridge v2", "BBB", "W", "live", "hawk"]
    assert by["C5"][3] == "backfill" and by["Blend"][3] == "late"
    assert "XGB Huber" not in by                                    # no row for that model: no chip
    # not final: no result mark; a push (margin == -line) is not marked
    assert D._hawk_picks([_row("g1", ko, "provisional")])["g1"][0][2] is None
    assert D._hawk_picks([_row("g1", ko, "final", home_score=20, away_score=16.5)])["g1"][0][2] is None
    # the payload carries them per game, and a failure to load never breaks the page
    d = _payload(D.render([_row("g1", ko, "provisional")], 2026, 3, {"N": 0, "W": 0, "L": 0}, dt.datetime(2026, 9, 27, 12, tzinfo=UTC)))
    assert len(d["games"][0]["hk"]) == 4
    monkeypatch.setattr(im, "load", lambda rows=None: (_ for _ in ()).throw(OSError("x")))
    assert D._hawk_picks([_row("g1", ko, "provisional")]) == {}


def test_frozen_line_models_are_listed_in_their_own_group():
    from engine.picks import imported_models as im
    assert set(D.FROZEN_SHORT) == set(im.FROZEN) and set(D.HAWK_SHORT) == set(im.HAWK)
    x = {"label": "Fair", "all": {"W": 136, "L": 104}, "live": {"W": 0, "L": 0}, "backfill": {"W": 136, "L": 104}, "official": {"W": 98, "L": 80}}
    live = {"W": 98, "L": 80, "N": 178, "claim_at": 256, "imported_models": {"fl_fair": x}}
    d = _payload(D.render([_row("g1", _k(27, 13), "final", home_score=24, away_score=16)], 2026, 3, live, dt.datetime(2026, 9, 27, 12, tzinfo=UTC)))
    m = [m for m in d["models"] if m.get("group") == "frozen"]
    assert [(r["label"], r["W"], r["L"], r["tracked"]) for r in m] == [("Fair", 98, 80, True)]
    assert "all 240 pool-line games 136-104" in m[0]["note"] and "live 0-0" in m[0]["note"]
