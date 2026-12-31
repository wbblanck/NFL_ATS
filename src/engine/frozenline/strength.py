"""Team-strength margin ("C") for the week's games: an input to three of the frozen-line models (docs/frozen_line_tracking.md).

A Ridge on home-minus-away differences of the ridge_v3 inputs (no weather) plus a rating learned from PAST closing lines and results.
It never reads a line of the week it predicts. Same arithmetic as the scored research version. Needs pandas and scikit-learn, so it runs
inside the Market Hawk lock run, which has already built the inputs."""
from __future__ import annotations

import numpy as np
import pandas as pd

from engine.hawk import games as G
from engine.hawk.folds import prediction_time

SIDE = ["pf_l8", "pa_l8", "pf_prev", "pa_prev", "rest", "off_epa_l8", "def_epa_l8", "off_epa_ewm", "def_epa_ewm", "off_pass_epa_ewm",
        "def_pass_epa_ewm", "qb_out", "qb_epa"]
COLS = [f"g_{s}" for s in SIDE] + ["g_pf_shr", "g_pa_shr", "f_kalman", "f_elo_fair", "f_neutral", "f_div_game", "f_league_margin_l256", "k_mkt"]
# weekly drift, off-season drift, carry-over, closing-line sd, result sd: tuned on 2001-2009, frozen
RATING = (0.8692752719515847, 1.785204992134959, 0.609671094227144, 2.3004662232147597, 4.502214090296576)
ALPHAS = np.logspace(1, 5, 17)


def market_rating(d: pd.DataFrame) -> np.ndarray:
    """Home margin implied by team ratings filtered from past closing lines and results; a game counts only once its label is out."""
    q, q_off, rho, sl, sr = RATING
    h, a = G.franchise(d.home_team.replace({"LAR": "LA"})), G.franchise(d.away_team.replace({"LAR": "LA"}))
    idx = {t: i for i, t in enumerate(sorted(set(h) | set(a)))}
    H, A, n = h.map(idx).to_numpy(), a.map(idx).to_numpy(), len(idx)
    done = d.label_available_at_utc.notna().to_numpy()
    lab = pd.to_datetime(d.label_available_at_utc, utc=True)
    order = [i for i in np.argsort(lab.fillna(pd.Timestamp.max.tz_localize("UTC")).to_numpy(), kind="stable") if done[i]]
    T, line, margin, neu = pd.to_datetime(d.prediction_time_utc, utc=True), -d.close.to_numpy(float), d.margin.to_numpy(float), d.f_neutral.to_numpy(float)
    x, V = np.zeros(n + 1), np.eye(n + 1) * 25.0
    x[n], V[n, n] = 2.6, .25
    out, ptr, last, r = np.full(len(d), np.nan), 0, None, np.arange(n)
    for (season, _), ix in d.groupby(["season", "week"], sort=True).indices.items():
        cut = T.iloc[ix].min()
        while ptr < len(order) and lab.iloc[order[ptr]] < cut:
            i = order[ptr]
            ptr += 1
            e = 0.0 if neu[i] else 1.0
            for y, var in ((line[i], sl * sl), (margin[i], sr * sr)):
                if not np.isfinite(y):
                    continue
                g = V[:, H[i]] - V[:, A[i]] + e * V[:, n]
                k = g / (g[H[i]] - g[A[i]] + e * g[n] + var)
                x = x + k * (y - (x[H[i]] - x[A[i]] + e * x[n]))
                V = V - np.outer(k, g)
        if last is not None and season != last:
            x[:n] *= rho
            V[:n, :n] *= rho * rho
            V[:n, n] *= rho
            V[n, :n] *= rho
            V[r, r] += q_off ** 2
            V[n, n] += .04
        elif last is not None:
            V[r, r] += q * q
        V[n, n] += .02 ** 2
        last = season
        out[ix] = x[H[ix]] - x[A[ix]] + (1 - neu[ix]) * x[n]
    return out


def _inputs(d: pd.DataFrame) -> pd.DataFrame:
    x = d.copy()
    for h in ("home", "away"):
        x[f"f_{h}_qb_out"] = x[f"f_{h}_qb_out"].fillna(0)
        for s in ("pf", "pa"):                      # season-to-date average, shrunk to half of last season's gap with 4 games' weight
            g = x[f"f_{h}_gp_season"]
            prev = x.f_level + .5 * (x[f"f_{h}_{s}_prev"].fillna(x.f_level) - x.f_level)
            x[f"f_{h}_{s}_shr"] = (g * x[f"f_{h}_{s}_std"].fillna(0) + 4 * prev) / (g + 4)
    for s in [*SIDE, "pf_shr", "pa_shr"]:
        x[f"g_{s}"] = x[f"f_home_{s}"] - x[f"f_away_{s}"]
    x["k_mkt"] = market_rating(x)
    return x


def predict(train: pd.DataFrame, train_x: pd.DataFrame, target: pd.DataFrame, target_x: pd.DataFrame) -> pd.Series:
    """game_id -> predicted home margin for one week's `target` games. *_x: ridge_v3 inputs, same row order as the games."""
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import RidgeCV
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    raw = G.read_raw().set_index("game_id")
    use = raw.game_type.eq("REG") & raw.total_line.notna()
    keep = ["game_id", "season", "week", "game_type", "home_team", "away_team", "kickoff_utc", "label_available_at_utc", "home_score", "away_score"]
    parts = []
    for g, x, played in ((train, train_x, True), (target, target_x, False)):
        p = pd.concat([g[keep].reset_index(drop=True), x.astype(float).add_prefix("f_").reset_index(drop=True)], axis=1)
        p["prediction_time_utc"] = prediction_time(g).to_numpy()
        if not played:                              # never let a score or a line of the predicted week in
            p[["home_score", "away_score"]], p["label_available_at_utc"] = np.nan, pd.NaT
        p["close"] = -p.game_id.map(raw.spread_line.where(use)) if played else np.nan
        parts.append(p)
    for p in parts:
        p["label_available_at_utc"] = pd.to_datetime(p.label_available_at_utc, utc=True)
        p["prediction_time_utc"] = pd.to_datetime(p.prediction_time_utc, utc=True)
    d = pd.concat(parts, ignore_index=True)
    d["margin"] = d.home_score - d.away_score
    d = _inputs(d)
    n = len(parts[0])
    y = .25 * d.margin - .75 * d.close
    fit = (np.arange(len(d)) < n) & y.notna().to_numpy()
    m = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(), RidgeCV(alphas=ALPHAS))
    m.fit(d.loc[fit, COLS].to_numpy(float), y[fit])
    return pd.Series(m.predict(d.iloc[n:][COLS].to_numpy(float)), index=d.game_id.iloc[n:].to_numpy())


def from_ridge(model, target: pd.DataFrame) -> pd.Series:
    """The same, from a fitted ridge_v3 (engine.hawk.models.WeatherRidge): its training games and cached inputs, and the week's games."""
    hist = model.history_
    rows = hist[hist["season"] > hist["season"].min()]
    cols = list(model.features)
    return predict(rows, model._train_features(hist, rows)[cols], target, model._all_features(hist, target)[cols])
