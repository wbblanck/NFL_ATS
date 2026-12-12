"""Market Hawk comparison models: pick rule, file validation, live vs backfill, and grading (docs/imported_models_tracking.md)."""
import csv
import datetime as dt

from engine.data import store
from engine.picks import imported_models as im
from engine.picks import live
from tests.test_integrity import GB, _one_pick, _lines

HDR = ",".join(im.FIELDS)
GID = "2026_03_ATL_GB"      # ATL@GB final 21-24 in the fixture; pool line GB -6.5, so away (ATL) covers


def _write(root, rows):
    p = root / "data" / "predictions" / "imported_models.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(HDR + "\n" + "".join(",".join(map(str, r)) + "\n" for r in rows))


def test_pick_rule_home_covers_when_margin_beats_minus_spread():
    assert im.side(7.0, -6.5) == "home"        # predicts home by 7, home gives 6.5
    assert im.side(6.0, -6.5) == "away"
    assert im.side(-1.0, 2.5) == "home"        # home is a 2.5-point underdog, predicted to lose by 1: it covers
    assert im.side(-2.0, 2.5) == "home"        # -2 > -2.5
    assert im.side(-3.0, 2.5) == "away"


def test_a_tie_goes_to_away():
    assert im.side(-6.5, 6.5) == "away"


def test_bad_rows_are_reported_and_others_kept():
    ok = {"game_id": GID, "model_id": "ridge_v3", "pred_home_margin": "3.1", "generated_at": "2026-09-24T12:00:00Z",
          "kind": "live", "source": "t"}
    bad = [dict(ok, model_id="not_registered"), dict(ok, game_id=""), dict(ok, kind="maybe"),
           dict(ok, pred_home_margin="nan"), dict(ok, pred_home_margin="x"), dict(ok, generated_at="2026-09-24T12:00:00"),
           dict(ok, generated_at="yesterday")]
    kept, issues = im.load([ok] + bad)
    assert list(kept) == [(GID, "ridge_v3")] and len(issues) == len(bad)
    assert all(i["kind"] == "INVALID_ROW" for i in issues)


def test_earliest_row_wins_and_a_later_rewrite_is_ignored():
    a = {"game_id": GID, "model_id": "c5", "pred_home_margin": "3", "generated_at": "2026-09-24T12:00:00Z", "kind": "live"}
    b = dict(a, pred_home_margin="9", generated_at="2026-09-27T20:00:00Z")
    for order in ([a, b], [b, a]):
        kept, issues = im.load(order)
        assert kept[(GID, "c5")]["margin"] == 3.0 and [i["kind"] for i in issues] == ["DUPLICATE_IGNORED"]


def _row(margin, at, kind="live", mid="ridge_v3"):
    return {"game_id": GID, "model_id": mid, "pred_home_margin": margin, "generated_at": at, "kind": kind, "source": "t"}


def test_live_needs_to_be_written_before_lock_else_late_and_ungraded(tmp_root, week3_schedule):
    played = _one_pick(tmp_root, week3_schedule)               # official picked ATL? whichever: model rows are independent
    lock = [r for r in played.to_dicts() if r["game_id"] == GID][0]["lock_utc"]
    before = (lock - dt.timedelta(hours=2)).isoformat()
    after = (lock + dt.timedelta(minutes=1)).isoformat()
    _write(tmp_root, [[GID, "ridge_v3", 3.0, before, "live", "t"],        # picks away, away covers: W, live
                      [GID, "ridge_v2", 10.0, before, "backfill", "t"],   # picks home, loses: L, backfill
                      [GID, "c5", 10.0, after, "live", "t"]])             # labelled live but written after lock
    s = live.compute(played)[0]["imported_models"]
    assert (s["ridge_v3"]["live"], s["ridge_v3"]["backfill"], s["ridge_v3"]["all"]) == (
        {"W": 1, "L": 0}, {"W": 0, "L": 0}, {"W": 1, "L": 0})
    assert (s["ridge_v2"]["live"], s["ridge_v2"]["backfill"]) == ({"W": 0, "L": 0}, {"W": 0, "L": 1})
    assert s["c5"]["late"] == 1 and s["c5"]["all"] == {"W": 0, "L": 0}
    assert s["xgb_v3_huber"]["all"] == {"W": 0, "L": 0}


def test_grades_on_the_frozen_pool_line_not_a_later_file_edit(tmp_root, week3_schedule):
    played = _one_pick(tmp_root, week3_schedule)               # frozen line GB -6.5
    lock = [r for r in played.to_dicts() if r["game_id"] == GID][0]["lock_utc"]
    _write(tmp_root, [[GID, "ridge_v3", 4.0, (lock - dt.timedelta(hours=1)).isoformat(), "live", "t"]])
    _lines(tmp_root, "2026_03_ATL_GB,2026,3,GB,ATL,-1.5,GB,edited,z\n")   # at -1.5 the model would pick home and win
    s = live.compute(played)[0]["imported_models"]["ridge_v3"]
    assert s["all"] == {"W": 1, "L": 0}                         # 4 < 6.5 -> away, away covered; the edit is not used


def test_game_with_no_official_pick_is_graded_on_the_file_line_but_not_the_official_row(tmp_root, week3_schedule):
    from tests.test_final_picks import _with_history
    from tests.test_integrity import _played
    _lines(tmp_root, GB)
    played = _played(_with_history(week3_schedule))             # no prediction rows written at all
    lock = [r for r in played.to_dicts() if r["game_id"] == GID][0]["lock_utc"]
    _write(tmp_root, [[GID, "ridge_v3", 10.0, (lock - dt.timedelta(hours=1)).isoformat(), "backfill", "t"]])
    s = live.compute(played)[0]["imported_models"]["ridge_v3"]
    assert s["all"] == {"W": 0, "L": 1} and s["official"]["W"] + s["official"]["L"] == 0


def test_official_overlap_and_disagreement_counts(tmp_root, week3_schedule):
    played = _one_pick(tmp_root, week3_schedule)
    rows = store.read_rows(live.final.predictions_path())
    off_side = rows[0]["pick"]                                  # 'home' or 'away'
    lock = [r for r in played.to_dicts() if r["game_id"] == GID][0]["lock_utc"]
    margin = 10.0 if off_side == "away" else 3.0                # the other side from Official
    _write(tmp_root, [[GID, "ridge_v3", margin, (lock - dt.timedelta(hours=1)).isoformat(), "live", "t"]])
    o = live.compute(played)[0]["imported_models"]["ridge_v3"]["official"]
    assert o["W"] + o["L"] == 1 and o["differ"] == 1 and o["model_only"] + o["official_only"] == 1


def test_record_file_states_backfill_and_selection(tmp_root, week3_schedule):
    played = _one_pick(tmp_root, week3_schedule)
    lock = [r for r in played.to_dicts() if r["game_id"] == GID][0]["lock_utc"]
    _write(tmp_root, [[GID, "ridge_v3", 3.0, (lock - dt.timedelta(hours=1)).isoformat(), "backfill", "t"]])
    live.grade(played)
    text = (tmp_root / "data/predictions/live_record.md").read_text()
    assert "Market Hawk models" in text and "Ridge v3 (ridge_v3): all pool-line games 1-0 on 1 (live 0-0, backfill 1-0)" in text
    assert "selection-biased" in text


def test_no_file_means_no_section_and_no_error(tmp_root, week3_schedule):
    played = _one_pick(tmp_root, week3_schedule)
    s = live.compute(played)[0]
    assert all(x["all"] == {"W": 0, "L": 0} for x in s["imported_models"].values()) and s["imported_models_issues"] == []
    live.grade(played)
    assert "Market Hawk models" not in (tmp_root / "data/predictions/live_record.md").read_text()


def test_ingest_is_append_only_and_reports_bad_rows_and_unknown_games(tmp_root):
    a = {"game_id": GID, "model_id": "ridge_v3", "pred_home_margin": "3.0", "generated_at": "2026-09-24T12:00:00Z",
         "kind": "live", "source": "mh"}
    r = im.ingest([a, dict(a, game_id="2026_99_X_Y"), dict(a, model_id="nope")], known_games={GID})
    assert r["appended"] == 1 and len(r["problems"]) == 2
    # a second import with a changed number for the same key writes nothing and changes nothing
    r2 = im.ingest([dict(a, pred_home_margin="9.0", generated_at="2026-09-26T12:00:00Z"), dict(a, model_id="c5")], known_games={GID})
    assert (r2["appended"], r2["already_present"], r2["problems"]) == (1, 1, [])
    rows = store.read_rows(im.path())
    assert [(x["model_id"], float(x["pred_home_margin"])) for x in rows] == [("ridge_v3", 3.0), ("c5", 3.0)]
    assert list(rows[0]) == im.FIELDS


def test_a_broken_file_never_blocks_grading(tmp_root, week3_schedule):
    played = _one_pick(tmp_root, week3_schedule)
    p = tmp_root / "data" / "predictions" / "imported_models.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"\xff\xfe not,a,csv\n\x00\x00")
    s = live.compute(played)[0]
    assert (s["W"], s["L"], s["N"]) == (1, 0, 1)             # the Official record is untouched
    live.grade(played)                                        # and the record file is still written


def test_per_game_ties_out_with_grade_and_leaves_out_late_and_unlined_rows(tmp_root, week3_schedule):
    played = _one_pick(tmp_root, week3_schedule)
    lock = [r for r in played.to_dicts() if r["game_id"] == GID][0]["lock_utc"]
    _write(tmp_root, [[GID, "ridge_v3", 4.0, (lock - dt.timedelta(hours=1)).isoformat(), "live", "t"],
                      [GID, "ridge_v2", 4.0, (lock + dt.timedelta(hours=1)).isoformat(), "live", "t"],      # late: not graded
                      [GID, "c5", 4.0, (lock + dt.timedelta(days=1)).isoformat(), "backfill", "t"]])
    s, _ = live.compute(played)
    per = s["imported_models_games"][GID]
    assert per == {"ridge_v3": ["live", "W"], "c5": ["backfill", "W"]}
    g = s["imported_models"]
    assert g["ridge_v3"]["all"] == {"W": 1, "L": 0} and g["c5"]["all"] == {"W": 1, "L": 0} and g["ridge_v2"]["late"] == 1
