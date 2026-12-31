"""One row per 2018-2022 game against the rebuilt Tuesday-noon pool line (research only, 2026-12-31).

    python build_fz.py <espn_history folder> <disagree dev.parquet> <disagree final.parquet> <C dev parquet or -> <out folder>

The pool line is rebuilt_pool (branch claude/project-thread-7ztzac: Tuesday 12:00 ET line, whole numbers moved half a point the way the
price leans). Everything else is the same book's line as it stood 20 minutes before kickoff or earlier. Writes dev (2018-2021) and
hold (2022) separately so the development code never opens 2022 results."""
import sys

import numpy as np
import pandas as pd

D, DEV, FIN, OUT = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[-1]
ET = "America/New_York"


def nv(h, a):
    """Two-way no-vig home probability from American odds."""
    p = lambda x: np.where(x < 0, -x / (-x + 100.0), 100.0 / (x + 100.0))
    return p(h) / (p(h) + p(a))


g = pd.read_csv(f"{D}/games_2018_2022.csv")
g["kick"] = pd.to_datetime(g.gameday + " " + g.gametime).dt.tz_localize(ET)
g["noon"] = g.kick.dt.normalize() - pd.to_timedelta((g.kick.dt.dayofweek - 1) % 7, unit="D") + pd.Timedelta(hours=12)
r = pd.read_csv(f"{D}/rebuilt_pool_lines_2018_2022.csv")[["game_id", "rebuilt_pool", "home_spread", "method"]]
g = g.merge(r.rename(columns={"home_spread": "tue_raw"}), on="game_id").dropna(subset=["rebuilt_pool"])
sp = pd.read_csv(f"{D}/spread_movements_2018_2022.csv").dropna(subset=["home_spread", "home_odds", "away_odds"])
ml = pd.read_csv(f"{D}/moneyline_movements_2018_2022.csv").dropna(subset=["home_odds", "away_odds"])
sp, ml = sp[(sp.home_odds != 0) & (sp.away_odds != 0)], ml[(ml.home_odds != 0) & (ml.away_odds != 0)]
for m in (sp, ml):
    m["t"] = pd.to_datetime(m.line_date_utc, utc=True)
sp["pj"], ml["pm"] = nv(sp.home_odds, sp.away_odds), nv(ml.home_odds, ml.away_odds)
x = g[["game_id", "season", "week", "kick", "noon", "rebuilt_pool", "tue_raw", "method"]].copy()
cuts = {"tue": x.noon, "h72": x.kick - pd.Timedelta(hours=72), "h24": x.kick - pd.Timedelta(hours=24), "h3": x.kick - pd.Timedelta(hours=3),
        "now": x.kick - pd.Timedelta(minutes=20)}
for nm, c in cuts.items():
    c = np.maximum(c.dt.tz_convert("UTC"), x.noon.dt.tz_convert("UTC"))      # never before the pool line exists
    lim = pd.DataFrame({"game_id": x.game_id, "c": c})
    for m, cols in ((sp, ["home_spread", "pj"]), (ml, ["pm"])):
        z = m.merge(lim, on="game_id")
        z = z[z.t <= z.c].sort_values("t", kind="stable").groupby("game_id")[cols].last()
        for k in cols:
            x[f"{nm}_{ {'home_spread': 's'}.get(k, k)}"] = x.game_id.map(z[k])
z = sp.merge(x[["game_id", "noon", "kick"]], on="game_id")
z = z[(z.t > z.noon) & (z.t <= z.kick - pd.Timedelta(minutes=20))]
x["n_changes"] = x.game_id.map(z.groupby("game_id").size()).fillna(0)
base = pd.concat([pd.read_parquet(DEV), pd.read_parquet(FIN)], ignore_index=True)
base = base[base.src.isin(["asb"]) & base.season.between(2018, 2022)]
keep = [c for c in base.columns if c.startswith("f_")] + ["home_team", "away_team", "total", "v2", "v3", "margin"]
x = x.merge(base[["game_id", *keep]], on="game_id", how="inner")
x["cover"] = (x.margin > -x.rebuilt_pool).astype(int)                        # the pool line is always on a half point: no pushes
x["mv"] = x.now_s - x.rebuilt_pool                                           # negative: the market moved toward the home team
x[x.season <= 2021].to_parquet(f"{OUT}/fz_dev.parquet")
x[x.season == 2022].to_parquet(f"{OUT}/fz_2022.parquet")
print(len(g), "rebuilt lines;", x.groupby("season").size().to_dict(), "rows; missing late spread", int(x.now_s.isna().sum()), "late moneyline", int(x.now_pm.isna().sum()))
d = x[x.season <= 2021]
print("dev: share of games where the late line is within half a point", round((d.mv.abs() <= .5).mean(), 3), "| mv counts", d.mv.round(1).value_counts().head(8).to_dict())
