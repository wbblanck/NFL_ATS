"""Can pre-kickoff information tell when Ridge v3 is right and Key-number is wrong? (owner question 2026-12-31)
Research only, never used to pick.    python scripts/keynum_ridge_switch.py <ridge csv> [...]

Rules fixed before the first run. Only games where the two models pick opposite sides matter: exactly one is right.
* Learned rule: logistic regression (standardized inputs, C=1) of "Ridge v3 right" on the 2015-2021 disagreements. Inputs:
  size of the line move, Key-number's lean, Ridge v3's distance from the line, spread size, week, Key-number on the
  underdog, Key-number on the home team, line within half a point of 3 or 7. Switch to Ridge v3 when its chance is > 50%.
  Fit once, then scored on 2022-2024 and on 2026 (pool line). Also leave-one-season-out over 2015-2024.
* One-input rules, reported for every threshold: switch when Ridge v3 is at least 2, 3, 4, 5, 6 points from the line.
"""
import sys
from pathlib import Path

import numpy as np
from scipy.stats import binomtest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).parent))
from keynum_ridge_fill import MODEL, past, pool2026  # noqa: E402

F = ["move", "lean", "edge", "spread", "week", "kn_dog", "kn_home", "key"]


def feats(x):
    x = x.copy()
    x["kn"], x["rg"] = x.kn.astype(bool), x.rg.astype(bool)
    x["move"], x["lean"] = (x.market - x.line).abs(), (x.p - 0.5).abs()
    x["edge"], x["spread"] = (x.pred_margin + x.line).abs(), x.line.abs()
    x["kn_dog"] = (x.kn == (x.line > 0)).astype(int)
    x["kn_home"] = x.kn.astype(int)
    x["key"] = ((x.spread - 3).abs().le(0.5) | (x.spread - 7).abs().le(0.5)).astype(int)
    x["ridge_right"] = x.rg == x.cover
    return x


def show(name, x, d, sw):
    w, n = int(d.ridge_right[sw].sum()), int(sw.sum())
    base = int((x.kn == x.cover).sum())
    new, N = base + w - (n - w), len(x)
    p = binomtest(w, n).pvalue if n else 1.0
    print(f"  {name}: switched {n}, {MODEL} {w}-{n - w} (p={p:.2f}); Key-number alone {base}-{N - base} -> {new}-{N - new}")


def model():
    return make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=1000))


P, N = feats(past(sys.argv[1:])), feats(pool2026())
sets = {"2015-2021": P[P.season <= 2021], "2022-2024": P[P.season >= 2022], "2026 pool line": N,
        "2026 live Key-number": N[N.kn_live]}
dis = {k: v[v.kn != v.rg] for k, v in sets.items()}
print("Who was right (all games)")
for k, x in sets.items():
    d, s = dis[k], x[x.kn == x.rg]
    print(f"  {k}: {len(x)} games; both right {int((s.kn == s.cover).sum())}, both wrong {int((s.kn != s.cover).sum())}, "
          f"only Key-number right {int((~d.ridge_right).sum())}, only {MODEL} right {int(d.ridge_right.sum())}")
tr = dis["2015-2021"]
m = model().fit(tr[F], tr.ridge_right)
print("Learned rule, fit on 2015-2021 | coefficients", dict(zip(F, m[-1].coef_[0].round(2))))
for k, d in dis.items():
    q = m.predict_proba(d[F])[:, 1]
    print(f"  AUC {roc_auc_score(d.ridge_right, q):.3f}", end="")
    show(k + (" (fitted here)" if k == "2015-2021" else ""), sets[k], d, q > 0.5)
D = P[P.kn != P.rg]
q = np.full(len(D), np.nan)
for s in D.season.unique():
    k = (D.season == s).to_numpy()
    q[k] = model().fit(D[F][~k], D.ridge_right[~k]).predict_proba(D[F][k])[:, 1]
print(f"  AUC {roc_auc_score(D.ridge_right, q):.3f}", end="")
show("2015-2024 leave one season out", P, D, q > 0.5)
print("Switch when Ridge v3 is far from the line")
for t in (2, 3, 4, 5, 6):
    for k in ("2015-2021", "2022-2024", "2026 pool line"):
        show(f">= {t} pts, {k}", sets[k], dis[k], dis[k].edge >= t)
