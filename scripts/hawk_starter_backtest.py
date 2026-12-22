"""Backtest of ``ridge_v3_qb`` against ``ridge_v3`` on 2015-2024 regular seasons (research only, never used to pick).

    python scripts/hawk_starter_backtest.py --depth-dir <folder of depth_charts_<season>.parquet> --out <csv>

Rules fixed before the first scored run:

* Same walk-forward as the ported models (weekly refit, 2025 never loaded). One fit per week; three predictions from it:
  ``base`` (previous-game starter, i.e. ridge_v3), ``chart`` (starter from that week's nflverse depth chart, injury
  Out/Doubtful skipped) and ``actual`` (the quarterback who did start: a ceiling no live model can beat on this input).
* Weather is the recorded game weather for all three.
* Line: nflverse closing spread (not the pool line, which does not exist for past seasons). Pushes dropped.
* Primary: W-L on the games where ``chart`` (and, separately, ``actual``) picks the other side from ``base``,
  two-sided binomial against 50%.
* Secondary: overall W-L, and margin error (mean absolute) compared game by game with ``base``.

The old weekly depth charts carry no timestamp, unlike the 2026 feed the live model reads.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binomtest

from engine.hawk import games as G
from engine.hawk.external import QB_OUT_STATUSES, default_panels
from engine.hawk.games import franchise
from engine.hawk.models import WeatherRidge
from engine.hawk.walkforward import run_walkforward

SEASONS = range(2015, 2025)
CUTOFF = pd.Timedelta(minutes=40)


def _fr(team: str) -> str:
    return str(franchise(pd.Series([team])).iloc[0])


def chart_starters(depth_dir: Path, games: pd.DataFrame, injuries: pd.DataFrame) -> dict:
    inj = injuries[injuries["report_status"].isin(QB_OUT_STATUSES)]
    inj = inj.assign(fr=franchise(inj["team"]).astype(str), dm=pd.to_datetime(inj["date_modified"], utc=True, errors="coerce"))
    out_q = {k: g for k, g in inj.groupby(["season", "week", "fr"])}
    charts = {}
    for s in SEASONS:
        d = pd.read_parquet(depth_dir / f"depth_charts_{s}.parquet")
        d = d[(d.position == "QB") & (d.game_type == "REG") & d.gsis_id.notna()].copy()
        d["fr"] = franchise(d.club_code).astype(str)
        d["rank"] = pd.to_numeric(d.depth_team, errors="coerce")
        for (week, fr), g in d.groupby(["week", "fr"]):
            charts[(s, int(week), fr)] = g.sort_values(["rank", "gsis_id"]).gsis_id.tolist()
    listed = {}
    for r in games.itertuples():
        for team in (r.home_team, r.away_team):
            fr = _fr(team)
            ids = charts.get((r.season, r.week, fr))
            if not ids:
                continue
            i = out_q.get((r.season, r.week, fr))
            out = set() if i is None else set(i[~(i.dm >= r.kickoff_utc - CUTOFF)].gsis_id)
            ok = [p for p in ids if p not in out]
            if ok:
                listed[(r.game_id, fr)] = ok[0]
    return listed


class Three(WeatherRidge):
    """ridge_v3 that also records its margin under two other starter lists."""

    def __init__(self, chart: dict, actual: dict):
        super().__init__("ridge_v3")
        self.lists, self.other = {"chart": chart, "actual": actual}, []

    def predict(self, games):
        base = super().predict(games)
        row = {"game_id": base.game_id.to_numpy()}
        for name, listed in self.lists.items():
            self._listed_now = listed
            try:
                p = super().predict(games).set_index("game_id")
            finally:
                self._listed_now = None
            row[name] = p.loc[row["game_id"], "pred_margin"].to_numpy()
        self.other.append(pd.DataFrame(row))
        return base


def ats(pred: pd.Series, line: pd.Series, margin: pd.Series) -> pd.Series:
    """1 win, 0 loss, NaN push. ``line``: nflverse spread_line (positive = home favored)."""
    won = ((pred > line) == (margin > line)).astype(float)
    return won.where(margin != line)


def report(x: pd.DataFrame) -> None:
    print(f"{len(x)} regular-season games with a closing line, 2015-2024")
    for v in ("base", "chart", "actual"):
        w = ats(x[v], x.spread_line, x.margin).dropna()
        print(f"{v:7s} {int(w.sum())}-{int(len(w) - w.sum())} ({w.mean():.1%})  margin error {np.abs(x[v] - x.margin).mean():.3f}")
    print(f"closing line margin error {np.abs(x.spread_line - x.margin).mean():.3f}")
    for v in ("chart", "actual"):
        d = x[((x[v] > x.spread_line) != (x.base > x.spread_line)) & (x.margin != x.spread_line)]
        w = int(ats(d[v], d.spread_line, d.margin).sum())
        diff = np.abs(x[v] - x.margin) - np.abs(x.base - x.margin)
        moved = (x[v] - x.base).abs() > 0.01
        print(f"{v} vs base: picks differ {len(d)}, {v} went {w}-{len(d) - w} "
              f"(p={binomtest(w, len(d)).pvalue:.3f}); margin error change {diff.mean():+.4f} "
              f"(se {diff.std() / np.sqrt(len(diff)):.4f}), {diff[moved].mean():+.3f} on {int(moved.sum())} games it moved")
        by = d.assign(w=ats(d[v], d.spread_line, d.margin)).groupby("season").w.agg(["sum", "count"])
        print("  by season:", ", ".join(f"{s} {int(a)}-{int(n - a)}" for s, (a, n) in by.iterrows()))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--depth-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    games = G.load_games()
    games = games[(games.season <= max(SEASONS)) & games.home_score.notna()].reset_index(drop=True)
    target = games[games.season.isin(SEASONS) & (games.game_type == "REG")]
    raw = G.read_raw()
    raw = raw[raw.game_id.isin(target.game_id)]
    actual = {(r.game_id, _fr(t)): q for r in raw.itertuples()
              for t, q in ((r.home_team, r.home_qb_id), (r.away_team, r.away_qb_id)) if pd.notna(q)}
    chart = chart_starters(Path(a.depth_dir), target, default_panels()["injuries"])
    hit = [chart.get(k) == q for k, q in actual.items()]
    print(f"depth chart named the actual starter {sum(hit)} of {len(hit)} ({np.mean(hit):.1%})", flush=True)
    model = Three(chart, actual)
    base = run_walkforward(games, [model], list(SEASONS))
    x = base[["game_id", "pred_margin"]].rename(columns={"pred_margin": "base"}).merge(pd.concat(model.other), on="game_id")
    x = x.merge(target[["game_id", "season", "home_score", "away_score"]], on="game_id")
    x = x.merge(raw[["game_id", "spread_line"]], on="game_id").dropna(subset=["spread_line"])
    x["margin"] = x.home_score - x.away_score
    x.to_csv(a.out, index=False)
    report(x)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
