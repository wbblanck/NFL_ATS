"""Regenerate Market Hawk predictions inside NFL_ATS (walk-forward, by week) and write them in the imported-models format.

    python -m engine.hawk.backfill --season 2026 --forecast-dir <dir of <stadium_id>.json.gz> --out <dir>

Writes into ``--out`` (never into the repo's data/predictions):

* ``hawk_components_<season>.parquet``  every fitted component's margin and total per game (parity checks use this)
* ``imported_models_backfill_<season>.csv``  the five published models in ``data/predictions/imported_models.csv`` format,
  ``kind=backfill``, one row per (game_id, model_id)

Each test week is predicted by models refit on the labelled games before it (1999-2024 plus the finished games of the
season so far; 2025 is never read), with the archived day-ahead forecast as the weather input.
"""
from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

import pandas as pd

from engine.hawk import games as G
from engine.hawk import panels, starters
from engine.hawk.external import default_panels
from engine.hawk.models import BLENDS, COMPONENTS, EXTRA, PUBLISHED, ListedStarterRidge, build_component
from engine.hawk.walkforward import run_walkforward
from engine.hawk.weather import archived_forecasts

SOURCE = "engine.hawk walk-forward backfill"


def listed_model(depth: str | Path, target: pd.DataFrame, fc: pd.DataFrame) -> ListedStarterRidge:
    """``ridge_v3_qb`` with the listed starters of the ``target`` games, from a saved depth-chart file."""
    listed = starters.listed_starters(starters.load(depth), target, default_panels()["injuries"])
    return ListedStarterRidge(listed, fc)


def publish(components: pd.DataFrame) -> pd.DataFrame:
    """Component margins (long: game_id, model_id, pred_margin) -> the five published models' margins (long)."""
    wide = components.pivot(index="game_id", columns="model_id", values="pred_margin")
    out = {}
    for m in PUBLISHED:
        if m in BLENDS:
            parts = [wide[c] for c in BLENDS[m]]
            out[m] = sum(parts) / len(parts)        # same order of operations as Market Hawk's combo files
        else:
            out[m] = wide[m]
    out.update({m: wide[m] for m in EXTRA if m in wide})
    long = pd.DataFrame(out).stack().rename("pred_home_margin").reset_index()
    long.columns = ["game_id", "model_id", "pred_home_margin"]
    return long


def to_rows(published: pd.DataFrame, kind: str, generated_at: str) -> pd.DataFrame:
    r = published.copy()
    r["generated_at"], r["kind"], r["source"] = generated_at, kind, SOURCE
    r["model_order"] = r["model_id"].map({m: i for i, m in enumerate(PUBLISHED + EXTRA)})
    r = r.sort_values(["game_id", "model_order"]).drop(columns="model_order")
    return r[["game_id", "model_id", "pred_home_margin", "generated_at", "kind", "source"]].reset_index(drop=True)


def run_backfill(season: int, forecast_dir: str | Path, out_dir: str | Path, verbose: bool = True,
                 depth: str | Path | None = None) -> tuple[Path, Path]:
    if season in G.HOLDOUT_SEASONS:
        raise SystemExit(f"{season} is the locked holdout")
    games = G.load_games()
    games = games[(games.season < season) | ((games.season == season) & games.home_score.notna())].reset_index(drop=True)
    fc = archived_forecasts(games[games.season == season], forecast_dir)
    if verbose:
        print(f"{int((games.season == season).sum())} finished {season} games; archived forecasts for {len(fc)} outdoor games",
              flush=True)
    models = [build_component(m, fc) for m in COMPONENTS]
    if depth:
        models.append(listed_model(depth, games[games.season == season], fc))
    preds = run_walkforward(games, models, [season], verbose=verbose)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    comp_path = out / f"hawk_components_{season}.parquet"
    preds.to_parquet(comp_path, index=False)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = to_rows(publish(preds), "backfill", now)
    csv_path = out / f"imported_models_backfill_{season}.csv"
    rows.to_csv(csv_path, index=False)
    return comp_path, csv_path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--season", type=int, required=True)
    ap.add_argument("--forecast-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--build-data", action="store_true", help="download nflverse games and panels first")
    ap.add_argument("--depth", help="nflverse depth-chart parquet; adds ridge_v3_qb")
    a = ap.parse_args(argv)
    if a.build_data:
        G.download_games(refresh=True)
        panels.download(a.season, refresh_seasons=(a.season,))
    comp, csv_ = run_backfill(a.season, a.forecast_dir, a.out, depth=a.depth)
    print("wrote", comp, csv_)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
