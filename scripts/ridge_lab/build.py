"""Build the table the Ridge improvement experiments share (research only, 2026-12-31; never used to pick).

    python scripts/ridge_lab/build.py <last season> <out.parquet>

One row per finished game up to <last season>, every ridge_v3 input computed as of kickoff - 24 h, plus the result, the
nflverse close and the opening line (SBRO to 2021, bet365 2022-2024, pool line 2026). Spreads are home spreads (negative = home favored).
2025 is never read."""
import sys

import numpy as np
import polars as pl

from engine.backtest import gap2022
from engine.backtest import total as T
from engine.hawk import games as G
from engine.hawk.folds import labelled, prediction_time
from engine.hawk.models import WeatherRidge


def main(last: int, out: str) -> None:
    g = G.load_games()
    g = g[(g.season <= last) & g.home_score.notna()].sort_values(["kickoff_utc", "game_id"]).reset_index(drop=True)
    g = g[labelled(g)].reset_index(drop=True)
    m = WeatherRidge()
    rows = g[g.season > g.season.min()]
    X = m._train_features(g, rows)
    x = X[list(m.features)].astype(float)
    x.columns = ["f_" + c for c in x.columns]
    keep = ["game_id", "season", "week", "game_type", "home_team", "away_team", "kickoff_utc", "label_available_at_utc",
            "home_score", "away_score"]
    d = rows[keep].join(x)
    d["prediction_time_utc"] = prediction_time(rows)
    d["margin"] = d.home_score - d.away_score
    df, sched = T.load()
    reg = sched.filter(pl.col("game_type") == "REG")
    b = gap2022.match(gap2022.load_xlsx(), reg.filter(pl.col("season").is_between(2022, 2024))).select("game_id", "b_open")
    ln = df.join(b, on="game_id", how="left").filter(pl.col("season") <= last).to_pandas()
    ln["open"] = np.where(ln.season <= 2021, ln.open, ln.b_open).astype(float)
    if last >= 2026:                              # 2026: the real pool line
        from engine.data import league_lines
        pool = {r["game_id"]: float(r["spread"]) for r in league_lines.load()}
        ln["open"] = np.where(ln.season == 2026, ln.game_id.map(pool), ln.open).astype(float)
    ln = ln[ln.season != 2025]
    d = d.merge(ln[["game_id", "close", "open", "total"]], on="game_id", how="left")
    d.to_parquet(out)
    print(d.shape, d.season.min(), d.season.max(), "open lines", int(d.open.notna().sum()))


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2])
