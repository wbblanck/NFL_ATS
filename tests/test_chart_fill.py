import datetime as dt
import json

from engine import config
from engine.picks import chart_fill, curve


def test_missing_series_never_replaces_a_live_pick():
    proj = {"proj-poisson-v1": {"g1": {"proj_pick": "AAA"}},
            "proj-players-v3": {"g1": {"proj_pick": "AAA", "inputs": '{"flags": ["INJ_STATUS_MISSING"]}'}}}
    assert chart_fill.missing_series("g1", {"shadow_pick_keynum": "AAA"}, proj, {}) == ["v3"]   # not scored: filled
    assert chart_fill.missing_series("g1", {"shadow_pick_keynum": ""}, {}, {"v1": "AAA"}) == ["v3", "keynum"]
    assert chart_fill.missing_series("g2", None, proj, {}) == list(chart_fill.SERIES)


def test_captured_line_ignores_captures_after_the_pick_time_and_prefers_pinnacle():
    cut = dt.datetime(2026, 9, 6, 16, 40, tzinfo=dt.timezone.utc)

    def row(at, book, spread):
        return {"game_id": "g", "status": "ok", "captured_at": at, "capture_id": at, "book": book, "home_spread": spread}

    rows = [row("2026-09-05T12:00:00+00:00", "pinnacle", "-9.0"),
            row("2026-09-06T12:00:00+00:00", "a", "-3.0"), row("2026-09-06T12:00:00+00:00", "b", "-4.0"),
            row("2026-09-06T17:00:00+00:00", "pinnacle", "-7.0")]
    assert chart_fill.captured_line("g", cut, rows)[:2] == (-3.5, "capture:median")
    rows.append(row("2026-09-06T12:00:00+00:00", "pinnacle", "-2.5"))
    assert chart_fill.captured_line("g", cut, rows)[:2] == (-2.5, "capture:pinnacle")


def test_saved_fills_merge_with_week6_and_never_cover_a_live_official_pick():
    merged = curve.fill(2026)
    saved = json.loads(chart_fill.path().read_text())["games"]
    assert saved and all(g["game_id"] in merged for g in saved)
    live = {r["game_id"] for r in chart_fill._read(config.path("predictions") / "predictions.csv")}
    assert not [g["game_id"] for g in saved if "official" in g and g["game_id"] in live]
