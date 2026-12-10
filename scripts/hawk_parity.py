"""Parity check of the ported Market Hawk models against Market Hawk's own prediction files (docs/hawk_port.md).

    python scripts/hawk_parity.py --ours <imported_models_backfill_2026.csv> --reference-dir <dir with the Market Hawk parquets>

Reads, never writes: our backfill CSV (``python -m engine.hawk.backfill``), Market Hawk's ``blend_2026_backfill.parquet`` and
``top5_2026.parquet`` (ridge_v3, xgb_v3, ridge_v2, xgb_v3_huber, xgb_v3_shallow), the pool lines in data/lines/league_lines.csv and
the finished 2026 weeks 1-13 results in the cached nflverse games file. The reference blends are rebuilt the way Market Hawk
builds them (equal-weight mean of the parquet margins, summed in the listed order, divided by the count).

Per model it prints the largest and mean absolute margin difference over the graded games, the number of games where the
home/away pick against the pool line differs, and each side's W-L-(push) on the same games. Exit 1 if any margin differs
or any pick differs.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]

from engine.hawk.games import DEFAULT_CACHE, exclude_holdout  # noqa: E402
from engine.hawk.models import BLENDS, PUBLISHED  # noqa: E402
from engine.picks.imported_models import side  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ours", required=True)
    ap.add_argument("--reference-dir", required=True)
    ap.add_argument("--games", default=str(DEFAULT_CACHE))
    ap.add_argument("--lines", default=str(ROOT / "data" / "lines" / "league_lines.csv"))
    ap.add_argument("--season", type=int, default=2026)
    ap.add_argument("--max-week", type=int, default=13)
    a = ap.parse_args(argv)

    ours = pd.read_csv(a.ours, float_precision="round_trip")       # exact float round trip
    ref_dir = Path(a.reference_dir)
    parts = pd.concat([pd.read_parquet(ref_dir / f) for f in ("blend_2026_backfill.parquet", "top5_2026.parquet")])
    wide = parts.drop_duplicates(["game_id", "model_id"]).pivot(index="game_id", columns="model_id", values="pred_margin")
    ref = {}
    for m in PUBLISHED:
        if m in BLENDS:
            cols = [wide[c] for c in BLENDS[m]]
            ref[m] = sum(cols) / len(cols)
        else:
            ref[m] = wide[m]

    games = exclude_holdout(pd.read_csv(a.games, low_memory=False))
    g = games[(games.season == a.season) & (games.game_type == "REG") & (games.week <= a.max_week) & games.home_score.notna()]
    g = g[["game_id", "home_score", "away_score"]].copy()
    g["margin"] = g.home_score - g.away_score
    lines = pd.read_csv(a.lines).drop_duplicates("game_id")[["game_id", "spread"]]
    g = g.merge(lines, on="game_id", how="left").set_index("game_id")
    print(f"graded games: {len(g)}; without a pool line: {int(g.spread.isna().sum())}")
    g = g[g.spread.notna()]
    truth = pd.Series("push", index=g.index).mask(g.margin > -g.spread, "home").mask(g.margin < -g.spread, "away")

    def grade(pred: pd.Series):
        s = pd.Series({gid: side(pred[gid], g.spread[gid]) for gid in g.index})
        w, l_, p = int((s == truth).sum()), int(((s != truth) & (truth != "push")).sum()), int((truth == "push").sum())
        return s, f"{w}-{l_}" + (f"-{p}" if p else "")

    bad = False
    print(f"{'model':14} {'games':>5} {'max |diff|':>11} {'mean |diff|':>12} {'pick diffs':>10}  {'ours':>8} {'Market Hawk':>11}")
    for m in PUBLISHED:
        mine = ours[ours.model_id == m].set_index("game_id")["pred_home_margin"]
        missing = g.index.difference(mine.index).tolist() + g.index.difference(ref[m].index).tolist()
        if missing:
            print(m, "MISSING predictions for", missing[:5])
            bad = True
            continue
        d = (mine.loc[g.index] - ref[m].loc[g.index]).abs()
        sa, ra = grade(mine)
        sb, rb = grade(ref[m])
        diffs = list(g.index[sa != sb])
        print(f"{m:14} {len(g):>5} {d.max():>11.3g} {d.mean():>12.3g} {len(diffs):>10}  {ra:>8} {rb:>11}")
        if diffs:
            print("   games with a different pick:", diffs)
        bad |= bool(d.max() > 0 or diffs)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
