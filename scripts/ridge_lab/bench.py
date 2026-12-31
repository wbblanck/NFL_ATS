"""Fast walk-forward bench for Ridge experiments (research only). Reads the table from build.py; no other data.

    from bench import load, V2, V3, walk, score, compare
    d = load(); base = walk(d, V3); score(d, base)
    new = walk(d, V3 + ["f_mine"], alpha=None, make=..., target=..., weight=..., first_train=...)
    compare(d, base, new)

`walk` refits every week on games whose result was public before the week's first prediction time, picks alpha on the last
complete season as ridge_v3 does (or uses the fixed `alpha`), and predicts regular-season games of `seasons`.
A new column must use only information from before that game's prediction_time_utc.
"""
import os

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

PATH = os.environ.get("RIDGE_LAB", "/tmp/lab/dev.parquet")
ALPHAS = (1.0, 10.0, 100.0, 1000.0, 10000.0)


def load(path=None):
    return pd.read_parquet(path or PATH)


_cols = [c for c in load().columns if c.startswith("f_")] if os.path.exists(PATH) else []
V3 = _cols
V2 = _cols[:-5]          # the last five are weather


def ridge(alpha):
    return make_pipeline(SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True), StandardScaler(),
                         Ridge(alpha=alpha))


def walk(d, cols, seasons=range(2010, 2022), alpha=None, make=ridge, target="margin", offset=None, weight=None,
         first_train=None):
    """Series game_id -> predicted home margin. target: column to fit. offset: column added back to the prediction (fit
    target must already have it subtracted). weight(train, cutoff) -> sample weights for the final Ridge step.
    first_train: drop training seasons before it."""
    out = {}
    a_cache = {}
    lab, T = d.label_available_at_utc, d.prediction_time_utc
    usable = d[target].notna()
    X, y = d[cols].to_numpy(float), d[target].to_numpy(float)
    for s in seasons:
        S = d[d.season == s]
        for w in sorted(S.week.unique()):
            wk = (d.season == s) & (d.week == w)
            cutoff = T[wk].min()
            tr = ((lab < cutoff) & usable).to_numpy()
            if first_train:
                tr &= (d.season >= first_train).to_numpy()
            te = (wk & (d.game_type == "REG")).to_numpy()
            if not te.any():
                continue
            sw = lambda mask: {} if weight is None else {"ridge__sample_weight": np.asarray(weight(d[mask], cutoff), float)}
            a = alpha
            if a is None:
                v = int(d.season[tr & (d.game_type == "SB").to_numpy()].max())
                if v not in a_cache:
                    i, j = tr & (d.season < v).to_numpy(), tr & (d.season == v).to_numpy()
                    a_cache[v] = min(ALPHAS, key=lambda h: np.abs(y[j] - make(h).fit(X[i], y[i], **sw(i)).predict(X[j])).mean())
                a = a_cache[v]
            p = make(a).fit(X[tr], y[tr], **sw(tr)).predict(X[te])
            if offset is not None:
                p = p + d[offset].to_numpy(float)[te]
            out.update(zip(d.game_id[te], p))
    return pd.Series(out, name="pred")


def _ats(p, line, margin):
    ok = line.notna() & (margin != -line) & (p != -line)
    return ((p > -line) == (margin > -line))[ok]


def score(d, p, show=True):
    x = d.set_index("game_id").loc[p.index]
    r = {"games": len(p), "mae": float((p - x.margin).abs().mean()), "rmse": float(((p - x.margin) ** 2).mean() ** 0.5)}
    c = x.close.notna()
    r["close_mae"] = float((-x.close - x.margin)[c].abs().mean())
    for k in ("open", "close"):
        a = _ats(p, x[k], x.margin)
        r["ats_" + k] = f"{int(a.sum())}-{int((~a).sum())} ({a.mean():.1%})"
    if show:
        print(r)
    return r


def compare(d, a, b):
    """b against a on the same games: margin error change (negative = b better) with a season-week clustered z, and W-L of b on
    the games where the two pick different sides of the opening line."""
    i = a.index.intersection(b.index)
    x = d.set_index("game_id").loc[i]
    e = (b[i] - x.margin).abs() - (a[i] - x.margin).abs()
    q = (b[i] - x.margin) ** 2 - (a[i] - x.margin) ** 2
    z = {}
    for n, v in (("abs", e), ("sq", q)):
        s = (v - v.mean()).groupby([x.season, x.week]).sum()
        z[n] = float(v.mean() / (np.sqrt((s ** 2).sum()) / len(v)))
    ok = x.open.notna() & (x.margin != -x.open)
    df = ok & ((a[i] > -x.open) != (b[i] > -x.open))
    w = int(((b[i] > -x.open) == (x.margin > -x.open))[df].sum())
    r = {"games": len(i), "d_mae": float(e.mean()), "z_abs": z["abs"], "d_mse": float(q.mean()), "z_sq": z["sq"],
         "differ_open": int(df.sum()), "b_wins": w, "a_wins": int(df.sum()) - w}
    print(r)
    return r
