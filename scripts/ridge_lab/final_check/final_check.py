"""The one final check (see PROTOCOL.md). Works from any folder; writes only next to this file (dl/) and to --out.

  final:  RIDGE_LAB=<table> /tmp/v/bin/python -W ignore /tmp/lab/stats/final_check.py --seasons 2022-2024 --confirm-final --out <new.csv>
  proof:  RIDGE_LAB=/tmp/lab/dev.parquet /tmp/v/bin/python -W ignore /tmp/lab/stats/final_check.py --seasons 2019-2021 --prove --out <new.csv>

Nothing here is tuned. The model code is frozen/ (byte copies, hash-checked)."""
import argparse, hashlib, os, subprocess, sys
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ[k] = "1"
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); FZ = os.path.join(HERE, "frozen")
SHA = {"bench.py": "a9930dc3", "engine_fr.py": "d5bb3128", "final.py": "78883b50", "football_candidate.py": "0da314bb",
       "kal.py": "dc3b6c7a", "kal_params.json": "2f4d611c", "lib.py": "eaab8153"}
ap = argparse.ArgumentParser()
ap.add_argument("--seasons", required=True, help="test seasons, e.g. 2022-2024"); ap.add_argument("--extra", type=int, default=2026, help="reported-only season")
ap.add_argument("--out", required=True); ap.add_argument("--confirm-final", action="store_true"); ap.add_argument("--prove", action="store_true")
a = ap.parse_args(); lo, hi = map(int, a.seasons.split("-")); SEAS = list(range(lo, hi + 1))
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
for f, h in SHA.items(): assert sha(f"{FZ}/{f}").startswith(h), f"frozen/{f} was changed"
assert sha("/tmp/lab/math/kal_params.json").startswith(SHA["kal_params.json"]), "math/kal_params.json was changed (final.py reads it)"
assert os.path.exists(os.environ.get("RIDGE_LAB", "")), "set RIDGE_LAB to the table"
assert not os.path.exists(a.out), "output exists: this check is run once"
assert hi <= 2021 or a.confirm_final, "seasons after 2021 need --confirm-final"
assert hi <= 2024
os.environ["MAXS"] = str(max(hi, 2021)); sys.path.insert(0, FZ)
import numpy as np, pandas as pd, sklearn, scipy
from scipy.stats import t as tdist
import bench, lib, kal, final, football_candidate as fb
from bench import V2, V3, walk
assert all(os.path.dirname(os.path.abspath(m.__file__)) == FZ for m in (bench, lib, kal, final, fb)), "wrong module picked up"

# ------------------------------------------------------------------ table checks
full = bench.load(); print("table", os.environ["RIDGE_LAB"], sha(os.environ["RIDGE_LAB"])[:12], full.shape, "| python", sys.version.split()[0], "numpy", np.__version__, "pandas", pd.__version__, "sklearn", sklearn.__version__)
assert not (full.season == 2025).any() and not full.game_id.str.startswith("2025").any(), "2025 rows present"
assert len(V3) == 54 and all("_wx_" in c for c in V3[-5:]) and not any("_wx_" in c for c in V2), "input columns differ from dev.parquet"
assert hashlib.sha256(",".join(V3).encode()).hexdigest()[:12] == "5aba4d20b864", "input columns or their order differ from dev.parquet"
assert full.game_id.is_unique and full.margin.notna().all() and full.label_available_at_utc.dtype == full.prediction_time_utc.dtype
assert (full.margin == full.home_score - full.away_score).all() and set(SEAS) <= set(full.season)
d = full[full.season <= hi].reset_index(drop=True)          # the test never sees a later row

# ------------------------------------------------------------------ depth-chart files, then the forecasts
fb.HERE = os.path.join(HERE, "dl") + "/"
for y in range(1999, fb.MAXS + 1):
    for n, u in ((f"pbp_{y}", f"pbp/play_by_play_{y}"), (f"dc_{y}", f"depth_charts/depth_charts_{y}")):
        p = f"{fb.HERE}{n}.parquet"
        if (y >= 2001 or n[0] == "p") and not os.path.exists(p):
            subprocess.run(["curl", "-sfL", "--retry", "3", "-o", p + ".tmp", fb.REL + u + ".parquet"], check=True); pd.read_parquet(p + ".tmp", columns=["season"]); os.replace(p + ".tmp", p)
inj = pd.read_parquet(fb.G + "panels/injuries.parquet", columns=["season", "report_status", "date_modified"]); inj = inj[inj.report_status.isin(["Out", "Doubtful"])]
for y in SEAS:
    dc = pd.read_parquet(f"{fb.HERE}dc_{y}.parquet"); q = dc[(dc.position == "QB") & dc.gsis_id.notna()]; i = inj[inj.season == y]
    n = q[["club_code", "week"]].drop_duplicates().shape[0]; print(f"{y}: quarterback depth charts for {n} team-weeks | Out/Doubtful rows {len(i)}, with a time {i.date_modified.notna().mean():.0%}")
    assert n > 480 and len(i) > 300, f"depth chart or injury data missing for {y}"
qd = fb.make("dc", d).set_index("game_id").qd                # settings as frozen in football_candidate.py
P = {"v2": walk(d, V2, seasons=SEAS), "v3": walk(d, V3, seasons=SEAS), "C": final.candidate(d, SEAS)}
s = lib.sym(d); s["k_mkt"] = kal.run(kal.prep(d), *__import__("json").load(open("/tmp/lab/math/kal_params.json")), last=int(d.season.max()))
s["tb"] = 0.25 * s.margin - 0.75 * s.close; s["Q"] = s.game_id.map(qd); assert s.Q.notna().all()
fit = lambda cols: walk(s, cols, seasons=SEAS, make=lib.rcv, alpha=1.0, target="tb")
assert (fit(lib.DIFF + ["k_mkt"]) - P["C"]).abs().max() == 0, "C is not reproduced by the C + qd code path"
P["C+qd"] = fit(lib.DIFF + ["k_mkt", "Q"])

# ------------------------------------------------------------------ scoring
def frame(tab, P):
    P = pd.DataFrame(P); x = tab.set_index("game_id").loc[P.index, ["season", "week", "home_team", "away_team", "margin", "open", "close"]].join(P)
    assert P.notna().all().all() and np.isfinite(P.to_numpy()).all(); return x
def wl(x, p, ln, keep=None):
    k = x[ln].notna() & (x.margin != -x[ln]) & (x[p] != -x[ln])
    if keep is not None: k &= (x[p] > -x[ln]) != (x[keep] > -x[ln])
    w = ((x[p] > -x[ln]) == (x.margin > -x[ln]))[k]; n = len(w); return f"{int(w.sum())}-{int(n - w.sum())}" + (f" ({w.mean():.1%})" if n else "")
def cl(v, x):
    g = (v - v.mean()).groupby([x.season, x.week]).sum(); return float(v.mean()), float(v.mean() / (np.sqrt((g ** 2).sum()) / len(v))), len(g)
def pair(x, new, old):
    q = (x[new] - x.margin) ** 2 - (x[old] - x.margin) ** 2; e = (x[new] - x.margin).abs() - (x[old] - x.margin).abs()
    m, z, G = cl(q, x); ma, za, _ = cl(e, x); by = q.groupby(x.season).mean()
    print(f"{new} vs {old}: squared error {m:+.3f} (z {z:+.2f}, {G} weeks) | absolute error {ma:+.4f} (z {za:+.2f}) | squared error by season " + " ".join(f"{k}:{v:+.2f}" for k, v in by.items()))
    print(f"    changed picks, W-L of {new}: opener {wl(x, new, 'open', old)} | close {wl(x, new, 'close', old)}")
    return dict(p=float(tdist.cdf(z, G - 1)), mse=m, mae=ma, better=int((by < 0).sum()), z=z, za=za)
def table(x, models, opener):
    print(f"\n{'':6}{'abs err':>9}{'rmse':>8}   vs {opener:<22}{'vs close':<20} abs err by season")
    for n in models: e = (x[n] - x.margin); print(f"{n:6}{e.abs().mean():9.3f}{(e ** 2).mean() ** .5:8.3f}   {wl(x, n, 'open'):<25}{wl(x, n, 'close'):<20} " + " ".join(f"{k}:{v:.2f}" for k, v in e.abs().groupby(x.season).mean().items()))
    for ln in ("close", "open"):
        e = (-x[ln] - x.margin).dropna(); print(f"{ln:6}{e.abs().mean():9.3f}{(e ** 2).mean() ** .5:8.3f}   ({len(e)} games with this line)" + (f"; follow the move: {wl(x.assign(c=-x.close), 'c', 'open')}" if ln == "close" else ""))
X = frame(d, P); assert len(X) == ((d.season.isin(SEAS)) & (d.game_type == "REG")).sum()
print(f"\n===== TEST seasons {a.seasons}: {len(X)} regular-season games ====="); table(X, ["v2", "v3", "C", "C+qd"], "opener in the table"); print()
R = {"1. C vs v2": pair(X, "C", "v2"), "2. C+qd vs C": pair(X, "C+qd", "C")}
print("reported only:"); pair(X, "C", "v3"); pair(X, "C+qd", "v2")
need = int(np.ceil(2 * len(SEAS) / 3)); prev = 0.0; print(f"\nVERDICT (Holm over 2, one-sided 5%, t with weeks-1 df; needs lower absolute error and {need} of {len(SEAS)} seasons)")
for i, (n, r) in enumerate(sorted(R.items(), key=lambda kv: kv[1]["p"])):
    prev = max(prev, min(1.0, r["p"] * (2 - i))); ok = prev < 0.05 and r["mse"] < 0 and r["mae"] < 0 and r["better"] >= need
    print(f"  {n}: p {r['p']:.4f}, Holm p {prev:.4f} | absolute error lower: {r['mae'] < 0} | seasons better {r['better']}/{len(SEAS)} -> {'PASS' if ok else 'NOT SHOWN'}")

# ------------------------------------------------------------------ reported-only season (no pass mark, no qd)
out = X.assign(part="test")
if a.extra > hi and (full.season == a.extra).any():
    f = full[full.season <= a.extra].reset_index(drop=True); E = [a.extra]; r = f[(f.season == a.extra) & (f.game_type == "REG")]
    print(f"\n===== REPORTED ONLY {a.extra}: {len(r)} finished games, {int(r.open.notna().sum())} with a pool line, {int(r.close.notna().sum())} with a close =====")
    if r.close.isna().any(): print("WARNING: C learns from past closes; games without one add their score only")
    x = frame(f, {"v2": walk(f, V2, seasons=E), "v3": walk(f, V3, seasons=E), "C": final.candidate(f, E)}); table(x, ["v2", "v3", "C"], "pool line"); print(); pair(x, "C", "v2"); pair(x, "C", "v3"); out = pd.concat([out, x.assign(part="reported only")])
out.to_csv(a.out, index_label="game_id"); print("\nsaved", a.out, len(out), "rows")

# ------------------------------------------------------------------ proof against the forecasts saved in rounds 1-2
if a.prove:
    assert hi <= 2021; old = {"v2": "/tmp/lab/math/base_v2.parquet", "v3": "/tmp/lab/math/base_v3.parquet", "C": "/tmp/lab/math/p_diff_mkt_target_w0.25.parquet", "C+qd": "/tmp/lab/math/p_r2_C_qd_free_dc.parquet"}
    print("\nPROOF"); 
    for n, p in old.items(): z = pd.read_parquet(p).iloc[:, 0]; print(f"  {n}: largest difference from the saved forecast {(z.reindex(X.index) - X[n]).abs().max():.2e}")
    X["open"] = pd.read_parquet(HERE + "/c_b365.parquet").b_open.reindex(X.index); print("  on the bet365 opener:", {n: wl(X, n, "open") for n in old}, "| C changed vs v2", wl(X, "C", "open", "v2"), "| C+qd changed vs C", wl(X, "C+qd", "open", "C"))
