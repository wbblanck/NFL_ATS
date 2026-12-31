"""2026 weeks 1-16 rows for the tracker, from the scored run, and a check that the live code gives the same answers.

    python backfill_2026.py <te2026.parquet from export.py> <out.csv>

FAIR, FAIR+C, LOGIT and TABPFN are the scored chances. PATH had no line history in the scored run and copied FAIR; here it uses the 2026
captures (game by game, frozen weights from 2018-2022), falling back to FAIR where a game has none."""
import csv
import datetime as dt
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "src")
from engine.frozenline import chance as ch, market  # noqa: E402
from engine.picks import imported_models as im  # noqa: E402

t = pd.read_parquet(sys.argv[1]).set_index("game_id")
raw = list(csv.DictReader(open("data/lines/market_captures.csv")))
caps = market.by_game(raw, set(t.index))
kick = {r["game_id"]: dt.datetime.fromisoformat(r["kickoff_utc"]) for r in raw if r["kickoff_utc"]}
rows, diff, n_path = [], {k: 0.0 for k in ("fair", "c", "logit")}, 0
stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
for g, r in t.iterrows():
    cap = caps.get(g, [])
    m = market.now(cap, r.total)
    path = r.P0
    if m:
        now, h = m
        p = ch.p_cover(h, r.L, r.total)
        diff["fair"] = max(diff["fair"], abs(p - r.P0))
        diff["c"] = max(diff["c"], abs(ch.fair_c(r.L, h, r.C, r.total) - r.FAIRC))
        diff["logit"] = max(diff["logit"], abs(ch.logistic(r.L, now, p, r.C, r.v3) - r.LOGIT))
        path = ch.path(r.L, market.history(cap, kick[g], r.total), r.total)
        n_path += 1
    even = lambda v: r.now_s == r.L and abs(v - .5) < .001
    for mid, v, tie in (("fl_path", path, even(path)), ("fl_fair", r.P0, even(r.P0)), ("fl_logit", r.LOGIT, False), ("fl_fair_c", r.FAIRC, False), ("fl_tabpfn", r.TABPFN, False)):
        rows.append({"game_id": g, "model_id": mid, "pred_home_margin": round(ch.as_margin(v, r.L, r.total, tie), 4), "generated_at": stamp, "kind": "backfill",
                     "source": "frozen-line backtest 2026-12-31"})
d = pd.DataFrame(rows)
d["home"] = [im.side(p, t.L[g]) == "home" for p, g in zip(d.pred_home_margin, d.game_id)]
d["won"] = d.home == (d.game_id.map(t.cover) == 1)
print("live code vs scored run, largest difference in chance:", {k: float(f"{v:.1e}") for k, v in diff.items()}, "| games with captures", n_path, "of", len(t))
for m, x in d.groupby("model_id", sort=False):
    print(m, f"{x.won.sum()}-{(~x.won).sum()}", "| closest call", round(float(np.min(np.abs(x.pred_home_margin + x.game_id.map(t.L)))), 4))
a, b = (d[d.model_id == k].set_index("game_id").home for k in ("fl_path", "fl_fair"))
print("Path differs from Fair on", int((a != b).sum()), "games")
d[im.FIELDS].to_csv(sys.argv[2], index=False)
