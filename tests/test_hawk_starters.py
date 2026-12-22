import pandas as pd
import pytest

pytest.importorskip("sklearn")

from engine.hawk import starters as S
from engine.hawk.backfill import publish
from engine.hawk.external import ExternalFeatures, QB_REPLACEMENT


def _t(s):
    return pd.Timestamp(s, tz="UTC")


GAMES = pd.DataFrame([{"game_id": "g", "season": 2026, "week": 3, "home_team": "ARI", "away_team": "NYJ",
                       "kickoff_utc": _t("2026-09-27 17:00")}])
NO_INJ = pd.DataFrame(columns=["season", "week", "team", "gsis_id", "report_status", "date_modified"])


def _depth(rows):
    d = pd.DataFrame(rows, columns=["dt", "fr", "gsis_id", "pos_rank"])
    d["dt"] = pd.to_datetime(d["dt"], utc=True)
    return d


DEPTH = _depth([["2026-09-26 07:00", "ARI", "old", 1],
                ["2026-09-27 07:00", "ARI", "starter", 1], ["2026-09-27 07:00", "ARI", "backup", 2],
                ["2026-09-27 17:00", "ARI", "after_kickoff", 1],
                ["2026-09-10 07:00", "NYJ", "stale", 1]])


def test_latest_snapshot_before_the_cutoff_and_stale_teams_left_out():
    assert S.listed_starters(DEPTH, GAMES, NO_INJ) == {("g", "ARI"): "starter"}


def test_a_quarterback_ruled_out_before_the_cutoff_is_skipped_but_not_on_a_later_report():
    inj = pd.DataFrame([{"season": 2026, "week": 3, "team": "ARI", "gsis_id": "starter", "report_status": "Out",
                         "date_modified": "2026-09-26T18:00:00Z"}])
    assert S.listed_starters(DEPTH, GAMES, inj) == {("g", "ARI"): "backup"}
    later = inj.assign(date_modified="2026-09-27T20:00:00Z")
    assert S.listed_starters(DEPTH, GAMES, later) == {("g", "ARI"): "starter"}


def test_a_listed_starter_with_no_record_is_replacement_level_not_average():
    f = ExternalFeatures.__new__(ExternalFeatures)
    f.players = {"vet": (pd.array([1]).to_numpy(), pd.array([0.0, 500.0]).to_numpy(), pd.array([0.0, 50.0]).to_numpy())}
    assert f._listed_value("nobody", 10) == pytest.approx(QB_REPLACEMENT)
    assert f._listed_value("vet", 10) == pytest.approx(50.0 / 700.0)      # 200+ dropbacks: the model's own formula


def test_publish_adds_the_extra_model_without_touching_the_five():
    ids = ["ridge_v3", "ridge_v2", "xgb_v3", "xgb_v3_huber", "xgb_v3_shallow"]
    comp = pd.DataFrame({"game_id": "g", "model_id": ids, "pred_margin": [1.0, 2.0, 3.0, 4.0, 5.0]})
    five = publish(comp)
    six = publish(pd.concat([comp, pd.DataFrame([{"game_id": "g", "model_id": "ridge_v3_qb", "pred_margin": 9.0}])]))
    assert len(five) == 5 and len(six) == 6
    pd.testing.assert_frame_equal(six[six.model_id != "ridge_v3_qb"].reset_index(drop=True), five.reset_index(drop=True))
