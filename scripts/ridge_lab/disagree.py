"""Table of Key-number and Ridge picks for the pattern search (research only, 2026-12-31).

    python scripts/ridge_lab/disagree.py <bench table> <first> <last> <out.parquet>

One row per game and opening-line source (src = sbro, asb, or pool for 2026). Key-number is fit on closes of earlier seasons and sees the
nflverse close as the market; Ridge v2/v3 are the bench walk-forward. 2025 is never read. The asb lines stay out of git."""
import os
import sys

import numpy as np
import pandas as pd
import polars as pl

os.environ["RIDGE_LAB"] = sys.argv[1]
from bench import V2, V3, load, walk  # noqa: E402

from engine import config  # noqa: E402
from engine.backtest import gap2022  # noqa: E402
from engine.backtest import total as T  # noqa: E402
from engine.data import league_lines  # noqa: E402
from engine.models.margin_dist import MarginDist  # noqa: E402

first, last, out = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
d = load()
seasons = [s for s in range(first, last + 1) if s in set(d.season)]
df, sched = T.load()
reg = sched.filter(pl.col("game_type") == "REG", pl.col("season").is_in(seasons))
asb = gap2022.match(gap2022.load_xlsx(), reg.filter(pl.col("season") <= 2024)).select("game_id", "b_open").to_pandas()
b = d[d.season.isin(seasons) & (d.game_type == "REG")].copy()
b["v2"], b["v3"] = b.game_id.map(walk(d, V2, seasons=seasons)), b.game_id.map(walk(d, V3, seasons=seasons))
sb = df.select("game_id", "open").to_pandas().dropna()
src = [("sbro", dict(zip(sb.game_id, sb.open))), ("asb", dict(zip(asb.game_id, asb.b_open)))]
if last >= 2026:
    src.append(("pool", {r["game_id"]: float(r["spread"]) for r in league_lines.load()}))
fits = {}
for s in seasons:
    tr = df.filter(pl.col("season") < s)
    fits[s] = MarginDist("keynum").fit(tr["close"].to_numpy(), tr["margin"].to_numpy())
rows = []
for name, lines in src:
    x = b.assign(src=name, line=b.game_id.map(lines).astype(float))
    x = x[x.line.notna() & x.close.notna()].copy()
    for s, g in x.groupby("season"):
        over = fits[s].sf(-g.line, g.close)
        push = np.where(g.line % 1 == 0, fits[s].sf(-g.line - 0.5, g.close) - over, 0.0)
        x.loc[g.index, "kn_p_home"] = over / (1 - push)
    rows.append(x)
x = pd.concat(rows, ignore_index=True)
x["kn_home"] = x.kn_p_home > 0.5
x["move"] = x.close - x.line                     # negative: the market moved toward the home team
for v in ("v2", "v3"):
    x[v + "_edge"] = x[v] + x.line               # positive: Ridge has the home team ahead of the line
    x[v + "_home"] = x[v + "_edge"] > 0
    x["disagree_" + v] = x[v + "_home"] != x.kn_home
x["push"] = x.margin == -x.line
x["home_cover"] = x.margin > -x.line
x["kn_right"] = x.kn_home == x.home_cover
x = x.drop(columns=["open"])
x.to_parquet(out)
y = x[~x.push]
for (n, v), g in [((n, v), y[(y.src == n) & y["disagree_" + v]]) for n in y.src.unique() for v in ("v2", "v3")]:
    if last <= 2021:
        print(n, v, len(y[y.src == n]), "games; disagree", len(g), "Ridge right", int((~g.kn_right).sum()))
print(x.shape, x.season.min(), x.season.max())
