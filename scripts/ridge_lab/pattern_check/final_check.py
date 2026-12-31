"""The one final check of pattern C ("quarterback value, wind over 6 mph"). Rules: PROTOCOL.md. Nothing here is tuned.

  counts only:  final_check.py --table T --bench B --dry-run            (no result is computed or printed)
  final, once:  final_check.py --table T --bench B --confirm-final --out new.csv
  proof (dev):  final_check.py --table /tmp/pat/dev.parquet --bench /tmp/lab/dev.parquet --seasons 2017-2021 --prove

T = output of scripts/ridge_lab/disagree.py; B = the bench table the quarterback value needs. 2025 is refused in both tables, and
the schedule and injury files are cut at the last test season while being read, so no 2025 row reaches any table."""
import argparse, csv, hashlib, os, sys, tempfile
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ[k] = "1"
sys.dont_write_bytecode = True
FZ = "/tmp/lab/stats/frozen"; DL = "/tmp/lab/stats/dl/"
SHA = {"football_candidate.py": "0da314bb334c", "bench.py": "a9930dc3b269", "engine_fr.py": "d5bb31283ad8"}
PRIMARY, OTHER, SRC, WIND, QD, LEVEL = "v2", "v3", "asb", 6.0, 1.0, 0.05            # frozen
ap = argparse.ArgumentParser()
ap.add_argument("--table", required=True); ap.add_argument("--bench", required=True); ap.add_argument("--seasons", default="2022-2024")
ap.add_argument("--out"); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--confirm-final", action="store_true"); ap.add_argument("--prove", action="store_true")
a = ap.parse_args(); lo, hi = map(int, a.seasons.split("-")); SEAS = list(range(lo, hi + 1)); final = hi > 2021
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()[:12]
for f, h in SHA.items(): assert sha(f"{FZ}/{f}") == h, f"frozen/{f} was changed"
assert hi <= 2024, "2025 is never read and 2026 is not scored"
assert not (final and a.prove), "proof is for seasons up to 2021"
if final and not a.dry_run:
    assert a.confirm_final and a.out, "needs --confirm-final and --out"; assert SEAS == [2022, 2023, 2024], "the final check is 2022-2024"
assert not (a.out and os.path.exists(a.out)), "output exists: this check is run once"
os.environ["RIDGE_LAB"] = a.bench; os.environ["MAXS"] = str(hi); sys.path.insert(0, FZ)
import numpy as np, pandas as pd
from scipy.stats import binom
import bench, football_candidate as fb
assert bench.__file__.startswith(FZ) and fb.__file__.startswith(FZ)
print("table", sha(a.table), "| bench", sha(a.bench), "| script", sha(__file__))

# ---------------------------------------------------------------- tables
T, B = pd.read_parquet(a.table), bench.load()
for n, t in (("table", T), ("bench", B)): assert not (t.season == 2025).any() and not t.game_id.str.startswith("2025").any(), f"2025 rows in {n}"
assert B.game_id.is_unique and not T.duplicated(["game_id", "src"]).any()
late = T[(T.season > hi) & (T.src == "pool")]
B = B[B.season <= hi].reset_index(drop=True); T = T[T.season.isin(SEAS) & (T.game_type == "REG")].copy()
assert T.game_id.isin(B.game_id).all(), "a game is missing from the bench table"
assert (T.margin == T.game_id.map(B.set_index("game_id").margin)).all() and (T.margin == T.home_score - T.away_score).all()
assert T[["line", "close", "kn_p_home", "v2", "v3"]].notna().all().all()
chk = {"kn_home": T.kn_p_home > .5, "push": T.margin == -T.line, "home_cover": T.margin > -T.line}
for v in ("v2", "v3"): chk[v + "_home"] = T[v] + T.line > 0; chk["disagree_" + v] = chk[v + "_home"] != chk["kn_home"]
chk["kn_right"] = chk["kn_home"] == chk["home_cover"]
for c, x in chk.items(): assert (T[c].astype(bool) == x).all(), f"column {c} does not follow from the raw columns"

# ---------------------------------------------------------------- quarterback value, frozen depth-chart code
def cut(tmp):
    os.makedirs(tmp + "/panels")
    with open(fb.G + "nflverse_games.csv", newline="") as f, open(tmp + "/nflverse_games.csv", "w", newline="") as g:
        r, w = csv.reader(f), csv.writer(g); h = next(r); w.writerow(h); i = h.index("season")
        for row in r:
            if int(row[i]) <= hi: w.writerow(row)
    pd.read_parquet(fb.G + "panels/injuries.parquet", filters=[("season", "<=", hi)]).to_parquet(tmp + "/panels/injuries.parquet")
fb.HERE = DL
for y in range(1999, hi + 1):
    assert os.path.exists(f"{DL}pbp_{y}.parquet") and (y < 2001 or os.path.exists(f"{DL}dc_{y}.parquet")), f"play-by-play or depth chart missing for {y}"
with tempfile.TemporaryDirectory() as tmp:
    cut(tmp); fb.G = tmp + "/"; inj = pd.read_parquet(tmp + "/panels/injuries.parquet"); inj = inj[inj.report_status.isin(["Out", "Doubtful"])]
    for y in SEAS:
        q = pd.read_parquet(f"{DL}dc_{y}.parquet"); n = len(q[(q.position == "QB") & q.gsis_id.notna()][["club_code", "week"]].drop_duplicates()); m = int((inj.season == y).sum())
        print(f"{y}: quarterback depth charts for {n} team-weeks, {m} Out/Doubtful rows"); assert n > 480 and m > 300, f"depth chart or injury data missing for {y}"
    QDV = fb.make("dc", B).set_index("game_id").qd
T["qd"] = T.game_id.map(QDV); assert T.qd.notna().all()
print("games without a wind value (never switched):", int(T[T.src == SRC].f_wx_wind.isna().sum()))

# ---------------------------------------------------------------- the rule and the report
def switched(x, v, qd="qd"):
    s = np.where(x[v + "_home"], 1, -1); return x["disagree_" + v].astype(bool) & (x.f_wx_wind > WIND) & (s * x[qd] >= QD) & ~x.push.astype(bool)
need = lambda n: next((w for w in range(n + 1) if binom.sf(w - 1, n, .5) <= LEVEL), None)
def result(x, v, qd="qd"):
    k = switched(x, v, qd); r = (~x.kn_right.astype(bool))[k]; g = r.groupby(x.season[k]).agg(["sum", "size"]).reindex(SEAS, fill_value=0).astype(int)
    return int(r.sum()), len(r), g
def report(x, v, verdict):
    w, n, g = result(x, v); p = binom.sf(w - 1, n, .5) if n else 1.0
    print(f"\nRidge {v} on switched games: {w}-{n - w}" + (f" ({w / n:.1%}), one-sided p against 50% {p:.3f}" if n else "") + " | " + ", ".join(f"{s}: {r['sum']}-{r['size'] - r['sum']}" for s, r in g.iterrows()))
    m = 2 * g["sum"] - g["size"]; b = m.idxmax(); w2, n2 = w - g.loc[b, "sum"], n - g.loc[b, "size"]; print(f"  without its best season ({b}): {w2}-{n2 - w2}")
    y = x[~x.push.astype(bool)]; kn = int(y.kn_right.sum()); N = len(y); new = kn + 2 * w - n
    print(f"  all {N} games: Key-number alone {kn}-{N - kn} ({kn / N:.1%}); with the switch {new}-{N - new} ({new / N:.1%}), {2 * w - n:+d} wins")
    if verdict:
        ok = p <= LEVEL and 2 * w2 > n2; print(f"  VERDICT: {'PASS' if ok else 'NOT SHOWN'} (needs {need(n)}+ wins in {n} games: {p <= LEVEL}; above 50% without the best season: {bool(2 * w2 > n2)})")
M = T[T.src == SRC]; assert set(M.season) == set(SEAS), f"no {SRC} rows for some season"
for v in (PRIMARY, OTHER):
    n = int(switched(M, v).sum()); c = need(n); print(f"Ridge {v}: {n} switched games; wins needed {c}" + (f"; a true 60% pattern passes {binom.sf(c - 1, n, .6):.0%} of the time" if c is not None else "; too few to pass"))
if len(late): print(f"2026: {late.game_id.nunique()} pool-line games in the table. MISSING by rule: no comparable depth chart, so no quarterback value; not scored, not in the pass mark.")
if a.dry_run: print("dry run: no results computed"); sys.exit()
print(f"\n===== {a.seasons}, line source {SRC} ====="); report(M, PRIMARY, True); print("\nreported only, no pass mark:"); report(M, OTHER, False)
if a.out: M.assign(switch_v2=switched(M, "v2"), switch_v3=switched(M, "v3"))[["game_id", "season", "week", "home_team", "away_team", "line", "close", "margin", "push", "kn_home", "v2", "v3", "qd", "f_wx_wind", "kn_right", "switch_v2", "switch_v3"]].to_csv(a.out, index=False); print("saved", a.out)

if a.prove:
    T["qd_old"] = T.game_id.map(pd.read_parquet("/tmp/lab/football/feat/qb_dc.parquet").qd); print("\nPROOF, 2017-2021: search report | this script, search's qd file | this script, frozen qd")
    print(f"qd: correlation {np.corrcoef(T.qd, T.qd_old)[0, 1]:.5f}, largest difference {(T.qd - T.qd_old).abs().max():.3f} points")
    OLD = {("v2", "sbro"): (31, 21), ("v2", "asb"): (34, 24), ("v3", "sbro"): (30, 19), ("v3", "asb"): (34, 23)}
    for (v, s), o in OLD.items():
        x = T[T.src == s]; w, n, _ = result(x, v, "qd_old"); w2, n2, _ = result(x, v); print(f"  {v} {s}: {o[0]}-{o[1]} | {w}-{n - w} {'MATCH' if (w, n - w) == o else 'DIFFERENT'} | {w2}-{n2 - w2}")
