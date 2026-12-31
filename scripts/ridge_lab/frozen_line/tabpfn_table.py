"""Precompute TabPFN's cover chance for one week's games over the late inputs it cannot know yet (late spread, price lean, v3, C).

    TABPFN_CKPT=<v2 weights> python tabpfn_table.py <week> <train.parquet from export.py> <inputs csv: game_id,C,v3> <out.json> [shift]

The lock run then only looks numbers up (src/engine/frozenline/table.py), so GitHub needs neither the model nor its training rows, which hold
AusSportsBetting openers and are never committed. Run once a week after the pool lines are in and before the first lock.
shift: moves the grid's centre by that many points, to test the lookup on a past week."""
import itertools
import json
import os
import sys

os.environ["TABPFN_ALLOW_CPU_LARGE_DATASET"], os.environ["TABPFN_DISABLE_TELEMETRY"] = "true", "1"
sys.path.insert(0, "src")
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from engine.frozenline import chance as ch  # noqa: E402
from engine.frozenline import market  # noqa: E402

week, train, inp, out = int(sys.argv[1]), *sys.argv[2:5]
shift = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0
BIG = ["L", "mv", "P0", "hL", "total", "CL", "v3L", "mv24", "ml_gap", "week"]
lines = pd.read_csv("data/lines/league_lines.csv").query("season == 2026 and week == @week").drop_duplicates("game_id", keep="last").set_index("game_id").spread.astype(float)
x = pd.read_csv(inp).set_index("game_id").loc[lines.index]
tot = pd.read_csv("data/raw/hawk/nflverse_games.csv", low_memory=False).set_index("game_id").total_line
caps = pd.read_csv("data/lines/market_captures.csv", low_memory=False, dtype=str, keep_default_na=False).to_dict("records")
caps = market.by_game(caps, set(lines.index))
DH, dV, dC = [-.6, -.3, 0., .3, .6], [-4., -2., 0., 2., 4.], [-3., 0., 3.]
T, R = {}, []
for g, L in lines.items():
    last = max(c[0] for c in caps[g])
    cur = float(np.median([c[2] for c in caps[g] if c[0] == last]))
    t = float(tot[g]) if np.isfinite(tot[g]) else 45.0
    now = np.arange(np.floor(min(L, cur) - 2.5), np.ceil(max(L, cur) + 2.5) + .01, .5).tolist()
    v, c = [round(float(x.v3[g]) + shift + d, 2) for d in dV], [round(float(x.C[g]) + shift + d, 2) for d in dC]
    T[g] = {"line": L, "total": t, "now": now, "dh": DH, "v3": v, "c": c}
    f = {s: ch.fair_margin(s, .5, t) for s in now}
    p0 = {(s, d): ch.p_cover(f[s] + d, L, t) for s in now for d in DH}
    R += [(L, s - L, p0[s, d], f[s] + d + L, t, cc + L, vv + L, np.nan, np.nan, week) for s, d, vv, cc in itertools.product(now, DH, v, c)]
from tabpfn import TabPFNClassifier  # noqa: E402
from tabpfn.constants import ModelVersion  # noqa: E402

tr = pd.read_parquet(train)
m = TabPFNClassifier.create_default_for_version(ModelVersion.V2, device="cpu", random_state=0, n_estimators=4, ignore_pretraining_limits=True, model_path=os.environ["TABPFN_CKPT"])
p = m.fit(tr[BIG].to_numpy(float), tr.cover.to_numpy()).predict_proba(np.array(R, float))[:, 1]
i = 0
for g, t in T.items():
    n = len(t["now"]) * len(DH) * len(dV) * len(dC)
    t["p"] = [round(float(v), 4) for v in p[i:i + n]]
    i += n
json.dump(T, open(out, "w"), separators=(",", ":"))
print(len(T), "games", len(R), "points", os.path.getsize(out) // 1024, "KB")
