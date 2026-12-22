"""Ported Market Hawk models (src/engine/hawk): holdout rule, frozen constants, blends, file format, no-leak refit."""
import gzip
import json

import numpy as np
import pytest

pd = pytest.importorskip("pandas")
pytest.importorskip("sklearn")
pytest.importorskip("scipy")

from engine.hawk import backfill, elo, folds, games as G, kalman, models, panels, weather  # noqa: E402
from engine.hawk.walkforward import run_walkforward  # noqa: E402
from engine.picks import imported_models as im  # noqa: E402


def _raw_games(rows):
    """A minimal nflverse games.csv frame."""
    cols = ["game_id", "season", "week", "game_type", "gameday", "gametime", "home_team", "away_team", "location",
            "home_score", "away_score", "home_rest", "away_rest", "div_game", "roof", "surface", "stadium_id"]
    return pd.DataFrame(rows, columns=cols)


def test_2025_is_dropped_when_the_file_is_read(tmp_path):
    raw = _raw_games([
        ["2024_01_A_B", 2024, 1, "REG", "2024-09-08", "13:00", "B", "A", "Home", 20, 17, 7, 7, 0, "outdoors", "grass", "BOS00"],
        ["2025_01_A_B", 2025, 1, "REG", "2025-09-07", "13:00", "B", "A", "Home", 24, 10, 7, 7, 0, "outdoors", "grass", "BOS00"],
        ["2026_01_A_B", 2026, 1, "REG", "2026-09-13", "13:00", "B", "A", "Home", None, None, 7, 7, 0, "outdoors", "grass", "BOS00"],
    ])
    p = tmp_path / "games.csv"
    raw.to_csv(p, index=False)
    g = G.load_games(p)
    assert list(g["season"]) == [2024, 2026]
    assert not G.is_holdout(g["game_id"]).any()
    assert G.is_holdout(pd.Series(["2025_18_X_Y", "2024_18_X_Y"])).tolist() == [True, False]


def test_walkforward_refuses_a_2025_game():
    g = pd.DataFrame({"game_id": ["2025_01_A_B"], "season": [2025]})
    with pytest.raises(AssertionError, match="holdout"):
        run_walkforward(g, [], [2026])


def test_panels_refuse_2025(tmp_path):
    for name in (panels.TEAM_PANEL, panels.QB_PANEL, panels.INJURY_PANEL):
        pd.DataFrame({"season": [2024, 2025]}).to_parquet(tmp_path / name, index=False)
    with pytest.raises(AssertionError, match="holdout"):
        panels.load_panels(tmp_path)


def test_label_time_is_the_next_wednesday_noon_eastern():
    ko = pd.Series(pd.to_datetime(["2026-09-13 17:00"], utc=True))          # Sunday 1 PM ET
    lab = G.label_available_at(ko).iloc[0].tz_convert("America/New_York")
    assert (lab.year, lab.month, lab.day, lab.hour, lab.weekday()) == (2026, 9, 16, 12, 2)


def test_frozen_constants():
    assert elo.EloParams() == elo.EloParams(k=25.0, hfa=35.0, mean=1505.0, regress=0.5, init=1500.0,
                                            b=0.0852689212242553, theta=5.995866671817541)
    k = kalman.KalmanParams()
    assert (k.h, k.sigma_m, k.tau_w, k.rho, k.tau_s) == (1.4896432908005999, 12.04238350275417, 0.8347519207357257,
                                                         0.562402169800117, 3.181714872336233)
    assert models.XGB_PARAMS == dict(n_estimators=100, max_depth=3, learning_rate=0.03, subsample=0.8, colsample_bytree=0.8,
                                     min_child_weight=20, reg_lambda=1.0, tree_method="hist", random_state=0, n_jobs=1,
                                     objective="reg:squarederror")
    assert models.RidgeModel.ALPHAS == (1.0, 10.0, 100.0, 1000.0, 10000.0)
    assert models.BLENDS == {"blend_rx3": ("ridge_v3", "xgb_v3"),
                             "c5": ("ridge_v3", "xgb_v3", "xgb_v3_huber", "xgb_v3_shallow")}
    assert models.PUBLISHED + models.EXTRA == tuple(im.MODELS)   # the ids the grading side accepts
    huber = models.build_component("xgb_v3_huber")
    assert huber.params["objective"] == "reg:pseudohubererror" and huber.params["huber_slope"] == 10.0
    shallow = models.build_component("xgb_v3_shallow")
    assert (shallow.params["max_depth"], shallow.params["n_estimators"], shallow.params["learning_rate"]) == (2, 200, 0.03)


def test_publish_blends_and_rows_are_valid_for_the_grading_side():
    ids = ["g1", "g2"]
    comp = {"ridge_v3": [3.0, -1.0], "ridge_v2": [2.0, 0.5], "xgb_v3": [1.0, 1.0], "xgb_v3_huber": [4.0, 2.0],
            "xgb_v3_shallow": [0.0, 3.0]}
    long = pd.DataFrame([{"game_id": gid, "model_id": m, "pred_margin": v[i]} for m, v in comp.items() for i, gid in enumerate(ids)])
    pub = backfill.publish(long).set_index(["game_id", "model_id"])["pred_home_margin"]
    assert pub["g1", "blend_rx3"] == 2.0 and pub["g2", "blend_rx3"] == 0.0
    assert pub["g1", "c5"] == (3.0 + 1.0 + 4.0 + 0.0) / 4 and pub["g2", "c5"] == (-1.0 + 1.0 + 2.0 + 3.0) / 4
    assert pub["g1", "ridge_v3"] == 3.0 and pub["g1", "xgb_v3_huber"] == 4.0
    rows = backfill.to_rows(pub.reset_index(), "backfill", "2026-12-11T00:00:00Z")
    assert list(rows.columns) == im.FIELDS and len(rows) == 10
    kept, issues = im.load(rows.astype(str).to_dict("records"))
    assert not issues and len(kept) == 10


def test_archived_forecast_window_and_flags(tmp_path):
    hours = pd.date_range("2026-09-13 15:00", periods=8, freq="h", tz="UTC")
    h = {"time": [t.strftime("%Y-%m-%dT%H:%M") for t in hours],
         "wind_speed_10m_previous_day1": [10, 12, 14, 16, 30, 30, 30, 30],
         "temperature_2m_previous_day1": [30.0] * 8,
         "precipitation_previous_day1": [0.5, 0.5, 0.0, 0.0, 0, 0, 0, 0]}
    with gzip.open(tmp_path / "BOS00.json.gz", "wt") as f:
        json.dump({"hourly": h}, f)
    games = pd.DataFrame({"game_id": ["2026_01_A_B"], "roof": ["outdoors"],
                          "kickoff_utc": [pd.Timestamp("2026-09-13 17:00", tz="UTC")]})
    raw = pd.DataFrame({"game_id": ["2026_01_A_B"], "stadium_id": ["BOS00"]})
    fc = weather.archived_forecasts(games, tmp_path, raw)
    assert len(fc) == 1 and fc.fc_wind_mph[0] == np.mean([14, 16, 30, 30])        # kickoff 17:00 .. 20:00 inclusive
    assert fc.fc_precip_mm[0] == 0.0                                              # 0.0 mm in the window: dry
    wx = weather.WeatherFeatures(recorded=pd.DataFrame(columns=weather.WEATHER_COLUMNS), forecasts=fc).features(games)
    assert wx.loc[0, "wx_wind_10"] == 12.5                                        # mean 22.5 mph, 10 mph threshold
    assert wx.loc[0, "wx_cold"] == 10.0 and wx.loc[0, "wx_outdoor"] == 1.0


def _league(seasons=(2020, 2021, 2022, 2023), teams=8, weeks=14, seed=0):
    rng = np.random.default_rng(seed)
    strength = rng.normal(0, 4, teams)
    rows = []
    for s in seasons:
        for w in range(1, weeks + 1):
            order = rng.permutation(teams)
            for i in range(0, teams, 2):
                h, a = int(order[i]), int(order[i + 1])
                m = strength[h] - strength[a] + 2 + rng.normal(0, 10)
                hs = max(0, round(22 + m / 2)); as_ = max(0, round(22 - m / 2))
                day = pd.Timestamp(f"{s}-09-07") + pd.Timedelta(days=7 * (w - 1))
                rows.append(dict(game_id=f"{s}_{w:02d}_T{a}_T{h}", season=s, week=w, game_type="REG",
                                 kickoff_utc=(day + pd.Timedelta(hours=17)).tz_localize("UTC"),
                                 home_team=f"T{h}", away_team=f"T{a}", neutral_site=False,
                                 home_score=float(hs), away_score=float(as_), home_rest=7.0, away_rest=7.0,
                                 div_game=False, roof="outdoors", surface="grass", kickoff_time_imputed=False))
    g = pd.DataFrame(rows)
    g["label_available_at_utc"] = G.label_available_at(g["kickoff_utc"])
    g["home_franchise"], g["away_franchise"] = g["home_team"], g["away_team"]
    return g.sort_values(["kickoff_utc", "game_id"]).reset_index(drop=True)


def test_a_prediction_never_depends_on_the_score_of_the_game_it_predicts():
    pytest.importorskip("xgboost")
    g = _league()
    last = g[g.season == 2023]
    target = last[last.week == 5].iloc[0]
    changed = g.copy()
    changed.loc[changed.game_id == target.game_id, ["home_score", "away_score"]] = [60.0, 0.0]

    def run(frame):
        ms = [models.RidgeModel("ridge_x"), models.XGBModel(model_id="xgb_x")]
        return run_walkforward(frame, ms, [2023]).set_index(["game_id", "model_id"])["pred_margin"]

    a, b = run(g), run(changed)
    for m in ("ridge_x", "xgb_x"):
        assert a[target.game_id, m] == b[target.game_id, m]             # its own score is blanked
        assert np.isfinite(a.xs(m, level="model_id")).all()
    later = g[(g.season == 2023) & (g.week == 9)].iloc[0].game_id
    assert a[later, "ridge_x"] != b[later, "ridge_x"]                   # a finished earlier game does feed later weeks
