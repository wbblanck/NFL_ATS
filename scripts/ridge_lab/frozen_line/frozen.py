"""Models aimed at the frozen Tuesday line; see PROTOCOL.md.   python frozen.py dev|final <fz folder> <disagree dev> <disagree final> <C dev> <final_predictions.csv>
Run from the repo root. TabPFN needs its own environment (tabpfn 10.3.0, scikit-learn 1.7)."""
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import binom

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fair as F  # noqa: E402

os.environ["TABPFN_ALLOW_CPU_LARGE_DATASET"], os.environ["TABPFN_DISABLE_TELEMETRY"] = "true", "1"
MODE, FZ, DEV, FIN, CDEV, FP = sys.argv[1:7]
T = FZ + "/tuesday_lines_2018_2022.csv"
logit = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
old = pd.read_parquet(DEV)
old["C"] = old.game_id.map(pd.read_parquet(CDEV).pred)
closes = old.drop_duplicates("game_id")[["game_id", "season", "close", "total", "margin"]].dropna()
fpred = pd.read_csv(FP).set_index("game_id")


def market2026():
    """Median sportsbook spread and, per book, spread and home price at the last capture within 6 hours of lock."""
    m = pd.read_csv("data/lines/market_captures.csv", low_memory=False)
    m = m[(m.status == "ok") & (m.minutes_to_lock >= 0) & (m.minutes_to_lock <= 360) & m.home_spread.notna()]
    m = m[~m.book.isin(["novig", "prophetx", "sxbet", "pinnacle"])]
    m = m[m.minutes_to_lock == m.groupby("game_id").minutes_to_lock.transform("min")].copy()
    m["p"] = (1 / m.home_price_decimal / 1.0476).where(m.home_price_decimal.between(1.5, 3)).fillna(.5)
    return m


def games():
    """dev: 2018-2021. final: those plus 2022 and 2026."""
    x = pd.read_parquet(FZ + "/fz_dev.parquet")
    x["C"] = x.game_id.map(old.drop_duplicates("game_id").set_index("game_id").C)
    x["L"] = x.rebuilt_pool
    if MODE == "final":
        y = pd.read_parquet(FZ + "/fz_2022.parquet")
        z = pd.read_parquet(FIN)
        z = z[z.src == "pool"].copy()
        z["L"], z["method"] = z.line, "real"
        m = market2026()
        z["now_s"], z["now_pj"], z["cap"] = z.game_id.map(m.groupby("game_id").home_spread.median()), np.nan, z.game_id.isin(m.game_id)
        z["now_s"] = z.now_s.fillna(z.close)
        z["cover"] = (z.margin > -z.L).astype(int)
        for q in (y, z):
            q["C"] = q.game_id.map(fpred.C)
        y["L"] = y.rebuilt_pool
        x = pd.concat([x, y, z], ignore_index=True)
        assert not (x.season == 2025).any()
        globals().update(M26=m)
    if os.environ.get("SMOKE"):                      # code check on shuffled results; TabPFN replaced by a constant
        i = np.random.default_rng(1).permutation(len(x))
        x["margin"] = (x.margin + x.L).to_numpy()[i] - x.L       # covering is now unrelated to every input: all designs should sit near 50%
        x["cover"] = (x.margin > -x.L).astype(int)
    return x


def older(w):
    """2010-2017 asb openers as L, whole numbers split into two half-weight rows."""
    o = old[(old.src == "asb") & old.season.between(2010, 2017)].dropna(subset=["line", "close", "C"]).sort_values(["season", "week", "game_id"])
    a, b, h = o[o.line % 1 != 0].assign(wt=1.0), o[o.line % 1 == 0].assign(wt=.5), None
    b1, b2 = b.assign(line=b.line - .5, alt=np.arange(len(b)) % 2), b.assign(line=b.line + .5, alt=1 - np.arange(len(b)) % 2)
    o = pd.concat([a.assign(alt=1), b1, b2], ignore_index=True)
    o["L"], o["now_s"], o["cover"] = o.line, o.close, (o.margin > -o.line).astype(int)
    o["h"] = F.fair(o.now_s, np.full(len(o), np.nan), np.full(len(o), np.nan), o.total, w)
    return o


def prep(x, w):
    """Fair margin h, FAIR chance P0 and model inputs."""
    if "h" not in x:
        x["h"] = F.fair(x.now_s, x.now_pj, x.now_pm, x.total, w)
        sg = F.sigma(x.total.to_numpy(float))
        ms = np.array([F.solve(s, p if np.isfinite(p) else .5, g, w) for s, p, g in zip(x.now_s, x.now_pj, sg)])
        mm = np.array([.95 * F.solve(0., p, g, w) if np.isfinite(p) else np.nan for p, g in zip(x.now_pm, sg)])
        x["ml_gap"], x["mv24"] = mm - ms, x.now_s - x.h24_s if "h24_s" in x else np.nan
        k = x.season == 2026
        if k.any():                                     # median over books of each book's fair margin; no moneyline, no 24-hour snapshot
            m, tot = M26, x[k].set_index("game_id").total
            m = m[m.game_id.isin(tot.index)]
            mu = pd.Series([F.solve(s, p, g, w) for s, p, g in zip(m.home_spread, m.p, F.sigma(m.game_id.map(tot).to_numpy(float)))], index=m.game_id)
            x.loc[k, "h"] = x[k].game_id.map(mu.groupby(level=0).median()).fillna(x[k].h)
    for c in ("ml_gap", "mv24"):
        if c not in x:
            x[c] = np.nan
    x["P0"] = F.pcover(x.h.to_numpy(), x.L.to_numpy(), x.total, w)
    x["mv"], x["hL"], x["CL"], x["v2L"], x["v3L"] = x.now_s - x.L, x.h + x.L, x.C + x.L, x.v2 + x.L, x.v3 + x.L
    x["v3n"], x["Cn"] = x.v3 + x.now_s, x.C + x.now_s
    return x


LOG, BIG, TUE = ["mv", "mv24", "ml_gap", "v3n", "Cn"], ["L", "mv", "P0", "hL", "total", "CL", "v3L", "mv24", "ml_gap", "week"], ["L", "total", "v2L", "v3L", "CL", "week"]


def offset_logit(tr, te, lam=500.):
    mu, sd = tr[LOG].mean(), tr[LOG].std()
    A, B = ((tr[LOG] - mu) / sd).fillna(0).to_numpy(), ((te[LOG] - mu) / sd).fillna(0).to_numpy()
    b, o, y, wt = np.zeros(len(LOG)), logit(tr.P0.to_numpy()), tr.cover.to_numpy(), tr.wt.to_numpy()
    for _ in range(30):
        p = 1 / (1 + np.exp(-(o + A @ b)))
        b += np.linalg.solve((A * (wt * p * (1 - p))[:, None]).T @ A + lam * np.eye(len(b)), A.T @ (wt * (y - p)) - lam * b)
    return 1 / (1 + np.exp(-(logit(te.P0.to_numpy()) + B @ b)))


def tabpfn(tr, te, cols):
    if os.environ.get("SMOKE"):
        return np.full(len(te), .51)
    from tabpfn import TabPFNClassifier
    from tabpfn.constants import ModelVersion
    c = TabPFNClassifier.create_default_for_version(ModelVersion.V2, device="cpu", random_state=0, n_estimators=4, ignore_pretraining_limits=True, model_path=os.environ["TABPFN_CKPT"])
    t = tr[tr.alt == 1]
    return c.fit(t[cols].to_numpy(float), t.cover.to_numpy()).predict_proba(te[cols].to_numpy(float))[:, 1]


def xgb(tr, te):
    import xgboost
    c = xgboost.XGBClassifier(n_estimators=150, max_depth=2, learning_rate=.03, min_child_weight=12.5, random_state=0, n_jobs=2)
    return c.fit(tr[BIG], tr.cover, sample_weight=tr.wt).predict_proba(te[BIG])[:, 1]


def path(x, w):
    H = [F.fair(x[k + "_s"], x[k + "_pj"], x[k + "_pm"], x.total, w) for k in ("tue", "h72", "h24", "h3", "now")]
    return np.column_stack([H[0] + x.L, *[H[i] - H[i - 1] for i in range(1, 5)]])


def run(x, seasons):
    out = []
    for s in seasons:
        k = closes[closes.season < s] if s <= 2022 else pd.concat([closes, extra])
        k = pd.concat([k, extra[extra.season < s]]).drop_duplicates("game_id")
        w = F.fit_w(k.close, k.total, k.margin)
        o = prep(older(w), w)
        a = prep(x[x.season <= s].drop(columns=["h"], errors="ignore").copy(), w)
        te, new = a[a.season == s].copy(), a[a.season < s].assign(wt=1.0, alt=1)
        tr = pd.concat([o, new], ignore_index=True)
        te["even"] = F.pcover(F.fair(te.now_s, np.full(len(te), np.nan), np.full(len(te), np.nan), te.total, w), te.L.to_numpy(), te.total, w)
        te["FAIR"] = te.P0
        b, _ = F.post(np.column_stack([tr.hL, tr.C - tr.h]), tr.margin + tr.L, np.where(tr.season <= 2017, .5 * tr.wt, 1.), [1, 0], [.25, .15])
        te["FAIR+C"] = F.pcover((-te.L + b[0] * te.hL + b[1] * (te.C - te.h)).to_numpy(), te.L.to_numpy(), te.total, w)
        te["LOGIT"], te["XGB"], te["TABPFN"] = offset_logit(tr, te), xgb(tr, te), tabpfn(tr, te, BIG)
        te["PATH"] = te.FAIR
        if len(new) and s <= 2022:
            bp, _ = F.post(path(new, w), new.margin + new.L, np.ones(len(new)), [1] * 5, [.25] * 5)
            te["PATH"] = F.pcover((-te.L + path(te, w) @ bp).to_numpy(), te.L.to_numpy(), te.total, w)
        te["C only"], te["Ridge v2 only"], te["TABPFN-TUE"] = .5 + te.CL / 1000, .5 + te.v2L / 1000, tabpfn(tr, te, TUE)
        print(s, "trained on", len(tr), "rows; weights h, C:", b.round(3), "| key weights 3,7:", w[[3, 7]].round(2), flush=True)
        out.append(te)
    return pd.concat(out, ignore_index=True)


NEWS = ["FAIR", "FAIR+C", "LOGIT", "TABPFN", "XGB", "PATH", "C only", "Ridge v2 only", "TABPFN-TUE"]
wl = lambda r: f"{int(r.sum())}-{int((~r).sum())}"


def table(r, title):
    f = (r.now_s < r.L).to_numpy()
    y = (r.cover == 1).to_numpy()
    print(f"\n{title}: {len(r)} games. FOLLOW {wl(f == y)} ({(f == y).mean():.1%})")
    ll = lambda p: -np.mean(np.log(np.where(y, p, 1 - p)))
    print(f"  log loss, plain late spread {ll(r.even.to_numpy()):.4f}")
    for n in NEWS:
        h = (r[n].round(5) > .5).to_numpy()
        c = h != f
        g, t = int((h == y)[c].sum()), int(c.sum())
        by = "  ".join(f"{s}:{int((h == y)[c & (r.season == s)].sum())}-{int((f == y)[c & (r.season == s)].sum())}" for s in sorted(r.season.unique()))
        l = "" if n in ("C only", "Ridge v2 only") else f"log loss {ll(np.clip(r[n].to_numpy(), .01, .99)):.4f}"
        print(f"  {n:14s} {wl(h == y):>8s} ({(h == y).mean():.1%})  changed picks {g}-{t - g} (net {2 * g - t:+d}, p {binom.sf(g - 1, t, .5):.3f}) | {by} | {l}")


M26 = None
x = games()
extra = x[["game_id", "season", "now_s", "total", "margin"]].rename(columns={"now_s": "close"}).dropna()
extra = extra[extra.season <= 2022]
if MODE == "dev":
    assert x.season.max() == 2021
    r = run(x, [2018, 2019, 2020, 2021])
    os.environ.get("SMOKE") or r.to_parquet(FZ + "/dev_scored.parquet")
    table(r, "Development 2018-2021")
    q = pd.read_csv(T).set_index("game_id").tue_1200_age_h
    table(r[~(r.game_id.map(q) > 48)], "Without stale Tuesday lines")
else:
    r = run(x, [2022, 2026])
    os.environ.get("SMOKE") or r.to_parquet(FZ + "/final_scored.parquet")
    table(r, "Final 2022 and 2026")
    table(r[r.season == 2026], "2026, real pool lines")
    table(r[(r.season == 2026) & (r.cap == True)], "2026, games with a capture near lock")  # noqa: E712
a = (r.now_s - r.L).abs()
for lo, hi, n in ((0, 0, "no move"), (.01, .5, "moved up to half a point"), (.51, 99, "moved more")):
    table(r[(a >= lo) & (a <= hi)], n)
for m in r.method.unique():
    table(r[r.method == m], "L set by: " + m)
