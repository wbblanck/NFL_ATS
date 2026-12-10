"""Kalman (Glickman-Stern) margin rating, as-of: feeds the kalman / kalman_var features.

Copied from Market Hawk ``src/nfl_market/models/bayesian.py`` (``KalmanParams``, ``kalman_history``, ``kalman_asof``; the
model wrappers and the offense/defense extension are left out). Frozen constants are those of wbblanck/nfl-betting-model
``data/backtests/batch1_constants.json`` ["kalman"]: h = 1.48964, sigma_m = 12.04238, tau_w = 0.83475, rho = 0.56240,
tau_s = 3.18171; starting strength 0, variance 49. Margin = theta_home - theta_away + h (0 at neutral).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from engine.hawk.elo import _franchises
from engine.hawk.folds import labelled, prediction_time, to_ns


KALMAN_PRIOR_VAR = 49.0


@dataclass(frozen=True)
class KalmanParams:
    """Frozen constants: wbblanck/nfl-betting-model data/backtests/batch1_constants.json ["kalman"]."""

    h: float = 1.4896432908005999
    sigma_m: float = 12.04238350275417
    tau_w: float = 0.8347519207357257
    rho: float = 0.562402169800117
    tau_s: float = 3.181714872336233


def kalman_update(mh, vh, ma, va, margin, h, sigma_m):
    """One game (source ``update``): returns new (mh, vh, ma, va), the forecast and its variance."""
    pred = mh - ma + h
    s = vh + va + sigma_m ** 2
    r = margin - pred
    return mh + vh / s * r, vh - vh * vh / s, ma - va / s * r, va - va * va / s, pred, s


def kalman_history(history: pd.DataFrame, p: KalmanParams = KalmanParams()):
    """Run the filter over labelled games in (season, week, kickoff) order.

    Returns (per-game frame with pre-game forecast and post-game team states,
    {season: sorted weeks seen}). Each team plays at most once per week, so the
    per-game sequential update equals the source's week-batched update.
    """
    g = history.loc[labelled(history)].sort_values(["season", "week", "kickoff_utc", "game_id"])
    h, a = _franchises(g)
    M: dict[str, float] = {}
    V: dict[str, float] = {}
    cur = (None, None)
    out = np.empty((len(g), 6))
    for i, (ht, at, s, w, n, hs, as_) in enumerate(zip(h.tolist(), a.tolist(), g["season"].tolist(), g["week"].tolist(),
                                                       g["neutral_site"].tolist(), g["home_score"].tolist(),
                                                       g["away_score"].tolist())):
        if (s, w) != cur:
            if s != cur[0]:
                for t in M:
                    M[t] *= p.rho
                    V[t] = p.rho * p.rho * V[t] + p.tau_s ** 2
            else:
                for t in V:
                    V[t] += p.tau_w ** 2
            cur = (s, w)
        mh, vh = M.get(ht, 0.0), V.get(ht, KALMAN_PRIOR_VAR)
        ma, va = M.get(at, 0.0), V.get(at, KALMAN_PRIOR_VAR)
        nmh, nvh, nma, nva, pred, var = kalman_update(mh, vh, ma, va, float(hs - as_), 0.0 if n else p.h, p.sigma_m)
        M[ht], V[ht], M[at], V[at] = nmh, nvh, nma, nva
        out[i] = (pred, var, nmh, nvh, nma, nva)
    frame = pd.DataFrame(out, columns=["pred", "var", "home_m", "home_v", "away_m", "away_v"])
    for c in ("game_id", "season", "week", "kickoff_utc", "label_available_at_utc"):
        frame[c] = g[c].array
    frame["home_franchise"], frame["away_franchise"] = h.to_numpy(), a.to_numpy()
    weeks = {int(s): np.array(sorted(set(x)), int) for s, x in g.groupby("season")["week"]}
    return frame, weeks


def kalman_asof(history: pd.DataFrame, rows: pd.DataFrame, p: KalmanParams = KalmanParams()):
    """Team strength (mean, variance) for both sides of each row as of its T.

    Uses each team's state after its last game with label < T, then applies the
    source's between-week variance growth and between-season shrinkage up to the
    row's (season, week). Returns arrays (m_home, v_home, m_away, v_away, avail_ns).
    """
    kh, weeks = kalman_history(history, p)
    panel = pd.concat([
        pd.DataFrame({"team": kh["home_franchise"], "m": kh["home_m"], "v": kh["home_v"], "season": kh["season"],
                      "week": kh["week"], "ko": kh["kickoff_utc"], "label": kh["label_available_at_utc"]}),
        pd.DataFrame({"team": kh["away_franchise"], "m": kh["away_m"], "v": kh["away_v"], "season": kh["season"],
                      "week": kh["week"], "ko": kh["kickoff_utc"], "label": kh["label_available_at_utc"]}),
    ]).sort_values(["team", "season", "week", "ko"])
    by_team = {t: (to_ns(g["label"]), g["m"].to_numpy(), g["v"].to_numpy(), g["season"].to_numpy(int),
                   g["week"].to_numpy(int)) for t, g in panel.groupby("team")}
    T = to_ns(prediction_time(rows))
    hf, af = _franchises(rows)
    hf, af = hf.tolist(), af.tolist()
    seasons, wks = rows["season"].to_numpy(int), rows["week"].to_numpy(int)
    tw2 = p.tau_w ** 2
    res = np.empty((len(rows), 4))
    avail = np.full(len(rows), np.iinfo("int64").min, dtype="int64")

    def n_weeks(season, lo, hi, cur_week):
        """League weeks in ``season`` with lo < week <= hi (the predicted week counts as started)."""
        ws = weeks.get(season, np.empty(0, int))
        ws = np.union1d(ws, [cur_week]) if cur_week is not None else ws
        return int(np.sum((ws > lo) & (ws <= hi)))

    for i in range(len(rows)):
        s, w = seasons[i], wks[i]
        for j, team in ((0, hf[i]), (2, af[i])):
            m, v = 0.0, KALMAN_PRIOR_VAR
            if team in by_team:
                lab, mm, vv, ss, ww = by_team[team]
                n = int(np.searchsorted(lab, T[i], side="left"))
                if n > 0:
                    k = n - 1
                    m, v, sg, wg = mm[k], vv[k], ss[k], ww[k]
                    avail[i] = max(avail[i], lab[k])
                    if sg == s:
                        v += tw2 * n_weeks(s, wg, w, w)
                    else:
                        v += tw2 * n_weeks(sg, wg, 10 ** 6, None)
                        for _ in range(s - sg):
                            m *= p.rho
                            v = p.rho * p.rho * v + p.tau_s ** 2
                        ws = np.union1d(weeks.get(s, np.empty(0, int)), [w])
                        v += tw2 * n_weeks(s, ws.min(), w, w)
            res[i, j], res[i, j + 1] = m, v
    return res[:, 0], res[:, 1], res[:, 2], res[:, 3], avail
