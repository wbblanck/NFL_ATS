"""The five ported models: ridge_v3, ridge_v2, xgb_v3_huber, blend_rx3 and c5 (raw output only: no market anchor, no odds).

Copied from Market Hawk ``models/ridge_model.py`` and ``models/xgb_model.py``; the constants are frozen.

* Ridge: median imputer with missingness indicators, StandardScaler, Ridge; alpha from (1, 10, 100, 1000, 10000) by mean
  absolute error on an inner season split (fit on seasons < V, score on V, V = last complete training season), then refit
  every week on all labelled games.
* XGBoost (parameters fixed a priori from wbblanck/nfl-betting-model): 100 trees, max_depth 3, eta 0.03, subsample 0.8,
  colsample_bytree 0.8, min_child_weight 20, lambda 1, seed 0. Variants: ``xgb_v3_huber`` (pseudo-Huber loss, slope 10,
  base score 2 for margin / 45 for total) and ``xgb_v3_shallow`` (depth 2, 200 trees).
* ``ridge_v2`` = team features + EPA + QB status. ``ridge_v3`` / ``xgb_v3*`` add the five weather columns (training rows use
  recorded weather, predicted games use the day-ahead forecast).
* ``blend_rx3`` = mean of the ridge_v3 and xgb_v3 predicted margins. ``c5`` = mean of ridge_v3, xgb_v3, xgb_v3_huber and
  xgb_v3_shallow margins. (xgb_v3 and xgb_v3_shallow are components only; they are not published as models.)
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from engine.hawk.external import EXTERNAL_COLUMNS
from engine.hawk.folds import labelled, prediction_frame, train_end
from engine.hawk.team_features import FEATURE_COLUMNS, XGB_FEATURES, team_features
from engine.hawk.weather import WEATHER_COLUMNS

TARGETS = ("margin", "total")


def _targets(g: pd.DataFrame) -> dict[str, np.ndarray]:
    return {"margin": (g["home_score"] - g["away_score"]).to_numpy(float),
            "total": (g["home_score"] + g["away_score"]).to_numpy(float)}


class FeatureModel:
    """Base: weekly refit on point-in-time features, inner-season SD/hyperparameter selection.

    ``extra`` names columns from ``features.external`` (nflverse EPA and QB status) appended to
    ``features``; they are built from the same training history, so the as-of rule is unchanged.
    """

    model_id = "feature_base"
    features: tuple[str, ...] = FEATURE_COLUMNS
    extra: tuple[str, ...] = ()

    def __init__(self):
        self._inner_cache: dict = {}
        self._feat_cache: pd.DataFrame | None = None
        self._feat_hist: dict[str, tuple[float, float]] = {}
        self._feat_max_label = None

    def _train_features(self, hist: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
        """Features for training rows, reusing rows computed at an earlier refit when provably unchanged.

        A cached row r has T_r < label_r <= max old label. If the new history
        contains the old one with identical scores and every added game has a
        label after the old maximum, no added game can enter r's as-of window,
        so r's features are unchanged. Otherwise everything is recomputed.
        """
        ok = self._feat_cache is not None
        if ok:
            ids = hist["game_id"].tolist()
            old = np.fromiter((i in self._feat_hist for i in ids), bool, len(ids))
            ok = old.sum() == len(self._feat_hist) and all(
                self._feat_hist[i] == (a, b) for i, a, b in
                zip(hist.loc[old, "game_id"].tolist(), hist.loc[old, "home_score"].tolist(),
                    hist.loc[old, "away_score"].tolist()))
            added = hist.loc[~old, "label_available_at_utc"]
            ok = ok and (added.empty or added.min() > self._feat_max_label)
        cache = self._feat_cache if ok else None
        need = rows if cache is None else rows[~rows["game_id"].isin(cache.index)]
        fresh = self._all_features(hist, need)
        fresh.index = need["game_id"].to_numpy()
        cache = fresh if cache is None else pd.concat([cache, fresh])
        self._feat_cache = cache
        self._feat_hist = dict(zip(hist["game_id"].tolist(), zip(hist["home_score"].tolist(), hist["away_score"].tolist())))
        self._feat_max_label = hist["label_available_at_utc"].max()
        out = cache.loc[rows["game_id"].to_numpy()]
        out.index = rows.index
        return out

    def _all_features(self, hist: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
        base = team_features(hist, rows)
        if not self.extra:
            return base
        if getattr(self, "_ext_hist_ref", None) is not hist:
            from engine.hawk.external import ExternalFeatures

            self._ext, self._ext_hist_ref = ExternalFeatures(hist), hist
        return base.join(self._ext.features(rows, getattr(self, "_listed_now", None))[list(self.extra)])

    # subclasses implement
    def _make(self, target: str, hp):
        raise NotImplementedError

    def _grid(self, target: str) -> list:
        return [None]

    def _inner(self, X: pd.DataFrame, y: dict, seasons: np.ndarray, val_season: int):
        """Pick hyperparameters per target on (seasons < V) -> V; return (hp, residual sd)."""
        key = (val_season, len(X.columns))
        if key in self._inner_cache:
            return self._inner_cache[key]
        tr, va = seasons < val_season, seasons == val_season
        res = {}
        for t in TARGETS:
            best = None
            for hp in self._grid(t):
                if tr.sum() < 50 or va.sum() < 20:
                    best = (np.inf, hp, np.nan)
                    break
                m = self._make(t, hp).fit(X[tr], y[t][tr])
                r = y[t][va] - m.predict(X[va])
                mae = float(np.mean(np.abs(r)))
                if best is None or mae < best[0]:
                    best = (mae, hp, float(np.sqrt(np.mean(r ** 2))))
            res[t] = (best[1], best[2])
        self._inner_cache[key] = res
        return res

    def fit(self, games: pd.DataFrame) -> "FeatureModel":
        hist = games.loc[labelled(games)].sort_values(["kickoff_utc", "game_id"])
        self.history_ = hist
        self.train_end_ = train_end(hist)
        rows = hist[hist["season"] > hist["season"].min()]
        X = self._train_features(hist, rows)[list(self.features)]
        y = _targets(rows)
        seasons = rows["season"].to_numpy(int)
        complete = hist.loc[hist["game_type"] == "SB", "season"]
        val_season = int(complete.max()) if len(complete) else int(seasons.max())
        self.inner_ = self._inner(X, y, seasons, val_season)
        self.models_ = {t: self._make(t, self.inner_[t][0]).fit(X, y[t]) for t in TARGETS}
        return self

    def predict(self, games: pd.DataFrame) -> pd.DataFrame:
        X = self._all_features(self.history_, games)[list(self.features)]
        pm = self.models_["margin"].predict(X)
        pt = self.models_["total"].predict(X)
        sm, stt = self.inner_["margin"][1], self.inner_["total"][1]
        pw = norm.cdf(pm / sm) if np.isfinite(sm) and sm > 0 else np.nan
        return prediction_frame(games, self.model_id, self.train_end_, pred_margin=pm, pred_total=pt,
                                pred_margin_sd=sm, pred_total_sd=stt, pred_home_win_prob=pw)


class RidgeModel(FeatureModel):
    """GameModel: Ridge on point-in-time team features (alpha by inner season split)."""

    ALPHAS = (1.0, 10.0, 100.0, 1000.0, 10000.0)

    def __init__(self, model_id: str = "ridge_v1", extra: tuple[str, ...] = ()):
        super().__init__()
        self.model_id = model_id
        self.extra = tuple(extra)
        self.features = tuple(FEATURE_COLUMNS) + self.extra

    def _grid(self, target):
        return list(self.ALPHAS)

    def _make(self, target, alpha):
        return make_pipeline(SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
                             StandardScaler(), Ridge(alpha=alpha))




class WeatherRidge(RidgeModel):
    """``ridge_v3``: ridge_v2 plus game weather (``weather.py``).

    Training rows use recorded weather. Predicted games use ``forecasts`` (``weather.archived_forecasts``
    output) where given, else recorded weather (walk-forward backtests: optimistic), else NaN.
    """

    def __init__(self, model_id: str = "ridge_v3", forecasts: pd.DataFrame | None = None):
        super().__init__(model_id, EXTERNAL_COLUMNS)
        self.features = self.features + tuple(WEATHER_COLUMNS)
        self.forecasts = forecasts
        self._wx = None

    def _weather(self):
        if self._wx is None:
            from engine.hawk.weather import WeatherFeatures

            self._wx = WeatherFeatures(forecasts=self.forecasts)
        return self._wx

    def set_forecasts(self, forecasts: pd.DataFrame | None) -> "WeatherRidge":
        self.forecasts, self._wx = forecasts, None
        return self

    def _all_features(self, hist: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
        base = super()._all_features(hist, rows)
        return base.join(self._weather().features(rows))

    def _train_features(self, hist, rows):
        # training rows never take a forecast: a forecast is only for games not yet played
        saved, self._wx = self.forecasts, None
        self.forecasts = None
        try:
            return super()._train_features(hist, rows)
        finally:
            self.forecasts, self._wx = saved, None



class ListedStarterRidge(WeatherRidge):
    """``ridge_v3_qb``: ridge_v3, fit the same way, told the listed starting quarterbacks of the games it predicts.

    Training rows are untouched; only ``predict`` reads ``listed`` ((game_id, franchise) -> player id)."""

    def __init__(self, listed: dict, forecasts: pd.DataFrame | None = None):
        super().__init__("ridge_v3_qb", forecasts)
        self.listed = listed

    def predict(self, games: pd.DataFrame) -> pd.DataFrame:
        self._listed_now = self.listed
        try:
            return super().predict(games)
        finally:
            self._listed_now = None


XGB_PARAMS = dict(n_estimators=100, max_depth=3, learning_rate=0.03, subsample=0.8, colsample_bytree=0.8,
                  min_child_weight=20, reg_lambda=1.0, tree_method="hist", random_state=0, n_jobs=1,
                  objective="reg:squarederror")


class XGBModel(FeatureModel):
    features = XGB_FEATURES

    def __init__(self, params: dict | None = None, model_id: str = "xgb_v1", extra: tuple[str, ...] = ()):
        super().__init__()
        self.params = dict(XGB_PARAMS, **(params or {}))
        self.model_id = model_id
        self.extra = tuple(extra)
        self.features = tuple(XGB_FEATURES) + self.extra

    def _make(self, target, hp):
        from xgboost import XGBRegressor

        return XGBRegressor(**self.params)


class WeatherXGB(XGBModel):
    """XGBoost on the xgb_v2 features plus the five weather columns (same weather source rules as ridge_v3).

    Training rows use recorded weather. Predicted games use ``forecasts`` (``weather.archived_forecasts`` output)
    where given, else recorded weather (walk-forward backtests: optimistic), else NaN.
    """

    def __init__(self, model_id: str = "xgb_v3", params: dict | None = None, forecasts=None):
        super().__init__(params=params, model_id=model_id, extra=EXTERNAL_COLUMNS)
        self.features = self.features + tuple(WEATHER_COLUMNS)
        self.forecasts = forecasts
        self._wx = None

    def _make(self, target, hp):
        from xgboost import XGBRegressor

        params = dict(self.params)
        if params.get("objective") == "reg:pseudohubererror":
            # pseudo-Huber starts from base_score and has bounded gradients: from the default 0.5 it cannot reach a
            # total near 45 in 100 small steps (smoke test 2022: predictions ~720). Start at the a-priori league
            # averages instead (total 45, home margin 2); not tuned on results. Deviation logged in the experiment.
            params["base_score"] = 45.0 if target == "total" else 2.0
        return XGBRegressor(**params)

    def _weather(self):
        if self._wx is None:
            from engine.hawk.weather import WeatherFeatures

            self._wx = WeatherFeatures(forecasts=self.forecasts)
        return self._wx

    def set_forecasts(self, forecasts) -> "WeatherXGB":
        self.forecasts, self._wx = forecasts, None
        return self

    def _all_features(self, hist, rows):
        return super()._all_features(hist, rows).join(self._weather().features(rows))

    def _train_features(self, hist, rows):
        # training rows never take a forecast: a forecast is only for games not yet played
        saved, self._wx = self.forecasts, None
        self.forecasts = None
        try:
            return super()._train_features(hist, rows)
        finally:
            self.forecasts, self._wx = saved, None


# ---------------------------------------------------------------------------------------------- registry
#: published model ids (what imported_models.csv carries) -> the components whose predicted margins are averaged
BLENDS: dict[str, tuple[str, ...]] = {
    "blend_rx3": ("ridge_v3", "xgb_v3"),
    "c5": ("ridge_v3", "xgb_v3", "xgb_v3_huber", "xgb_v3_shallow"),
}
#: every model that is actually fit (the five published ids are these plus the two blends)
COMPONENTS: tuple[str, ...] = ("ridge_v3", "ridge_v2", "xgb_v3", "xgb_v3_huber", "xgb_v3_shallow")
PUBLISHED: tuple[str, ...] = ("ridge_v3", "ridge_v2", "xgb_v3_huber", "blend_rx3", "c5")
#: comparison models added in NFL_ATS, not ported from Market Hawk (so not part of the parity check)
EXTRA: tuple[str, ...] = ("ridge_v3_qb",)


def build_component(model_id: str, forecasts: pd.DataFrame | None = None):
    """A fresh, unfit model for one component id."""
    if model_id == "ridge_v3":
        return WeatherRidge("ridge_v3", forecasts)
    if model_id == "ridge_v2":
        return RidgeModel("ridge_v2", EXTERNAL_COLUMNS)
    if model_id == "xgb_v3":
        return WeatherXGB("xgb_v3", forecasts=forecasts)
    if model_id == "xgb_v3_huber":
        return WeatherXGB("xgb_v3_huber", dict(objective="reg:pseudohubererror", huber_slope=10.0), forecasts)
    if model_id == "xgb_v3_shallow":
        return WeatherXGB("xgb_v3_shallow", dict(max_depth=2, n_estimators=200, learning_rate=0.03), forecasts)
    raise KeyError(model_id)
