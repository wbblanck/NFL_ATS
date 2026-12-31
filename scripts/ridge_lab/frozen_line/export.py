"""Freeze the 2026 versions of the frozen-line models for the live tracker (src/engine/frozenline), and check they reproduce the scored run.

    TABPFN_CKPT=<v2 weights> python export.py final <same arguments as frozen.py> <out folder>

Writes params.json (fitted numbers only, no lines) and train.parquet (TabPFN's training rows: contains AusSportsBetting openers, so it must
never be committed). Nothing is refitted on 2026: the training rows are the ones the final check used (2010-2018 and 2018-2022)."""
import json
import os
import sys

out = sys.argv.pop()
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "frozen.py")).read()
exec(compile(src.split("\nif MODE == \"dev\":")[0], "frozen.py", "exec"))

s = 2026
k = pd.concat([closes, extra]); k = pd.concat([k, extra[extra.season < s]]).drop_duplicates("game_id")
w = F.fit_w(k.close, k.total, k.margin)
o = prep(older(w), w)
a = prep(x[x.season <= s].drop(columns=["h"], errors="ignore").copy(), w)
te, new = a[a.season == s].copy(), a[a.season < s].assign(wt=1.0, alt=1)
tr = pd.concat([o, new], ignore_index=True)
b, _ = F.post(np.column_stack([tr.hL, tr.C - tr.h]), tr.margin + tr.L, np.where(tr.season <= 2017, .5 * tr.wt, 1.), [1, 0], [.25, .15])
ok = np.isfinite(path(new, w)).all(1)
bp, _ = F.post(path(new, w)[ok], (new.margin + new.L)[ok], np.ones(ok.sum()), [1] * 5, [.25] * 5)
mu, sd = tr[LOG].mean(), tr[LOG].std()
A, bl, off, y, wt = ((tr[LOG] - mu) / sd).fillna(0).to_numpy(), np.zeros(len(LOG)), logit(tr.P0.to_numpy()), tr.cover.to_numpy(), tr.wt.to_numpy()
for _ in range(30):
    p = 1 / (1 + np.exp(-(off + A @ bl)))
    bl += np.linalg.solve((A * (wt * p * (1 - p))[:, None]).T @ A + 500 * np.eye(len(bl)), A.T @ (wt * (y - p)) - 500 * bl)
old_run = pd.read_parquet(FZ + "/final_scored.parquet").set_index("game_id").loc[te.game_id]
fc = F.pcover((-te.L + b[0] * te.hL + b[1] * (te.C - te.h)).to_numpy(), te.L.to_numpy(), te.total, w)
B = ((te[LOG] - mu) / sd).fillna(0).to_numpy()
lg = 1 / (1 + np.exp(-(logit(te.P0.to_numpy()) + B @ bl)))
print("largest difference from the scored run: FAIR", np.abs(te.P0.to_numpy() - old_run.FAIR.to_numpy()).max(), "FAIR+C", np.abs(fc - old_run["FAIR+C"].to_numpy()).max(), "LOGIT", np.abs(lg - old_run.LOGIT.to_numpy()).max())
print("PATH rows", ok.sum(), "of", len(new), "weights", bp.round(3), "| FAIR+C", b.round(4), "| LOGIT", dict(zip(LOG, bl.round(4))))
json.dump({"trained_through": int(new.season.max()), "key_weights": [round(float(v), 8) for v in w], "fair_c": b.tolist(), "path": bp.tolist(),
           "logit": {"cols": LOG, "mean": mu.tolist(), "sd": sd.tolist(), "coef": bl.tolist()}}, open(out + "/params.json", "w"), indent=1)
t = tr[tr.alt == 1]
t[BIG + ["cover"]].to_parquet(out + "/train.parquet")
te[["game_id", "week", "L", "now_s", "h", "total", "C", "v3", "P0", "cover", "mv24", "ml_gap"]].assign(PATH_old=old_run.PATH.to_numpy(), FAIRC=old_run["FAIR+C"].to_numpy(), LOGIT=old_run.LOGIT.to_numpy(), TABPFN=old_run.TABPFN.to_numpy()).to_parquet(out + "/te2026.parquet")
print("NaN in 2026 inputs", te[["now_s", "h", "total", "C", "v3", "mv24", "ml_gap"]].isna().sum().to_dict(), "train rows", len(t))
