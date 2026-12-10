"""Season walk-forward runner with weekly rolling origins.

Copied from Market Hawk ``models/runner.py`` (``run_walkforward``; the metric helpers are left out). For each weekly origin
every model is fit on the labelled games whose labels are available before the week's first prediction time, then predicts
the week's games from a copy whose scores and label times are blanked, so a model cannot read the outcomes it predicts.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from engine.hawk.folds import PREDICTION_COLUMNS, season_folds, validate_predictions, week_origins
from engine.hawk.games import is_holdout


def _blank_outcomes(games: pd.DataFrame) -> pd.DataFrame:
    g = games.copy()
    g["home_score"] = np.nan
    g["away_score"] = np.nan
    g["label_available_at_utc"] = pd.NaT
    return g


def run_walkforward(games: pd.DataFrame, models, test_seasons, min_train_seasons: int = 3,
                    verbose: bool = False) -> pd.DataFrame:
    """Run every model over the same season/week fold table. Returns a prediction frame."""
    if is_holdout(games["game_id"]).any():
        raise AssertionError("holdout games passed to run_walkforward")
    games = games.reset_index(drop=True)
    by_id = games.set_index("game_id", drop=False)
    out = []
    for fold in season_folds(games, test_seasons, min_train_seasons):
        for o in week_origins(games, fold):
            train = by_id.loc[sorted(o.train_game_ids)].reset_index(drop=True)
            test = _blank_outcomes(by_id.loc[sorted(o.test_game_ids)].reset_index(drop=True))
            for m in models:
                p = m.fit(train).predict(test)
                if set(p["game_id"]) != set(o.test_game_ids) or len(p) != len(o.test_game_ids):
                    raise AssertionError(f"{m.model_id} did not return one row per test game")
                p = p.copy()
                p["model_id"] = m.model_id
                p["fold_id"] = o.fold_id
                p["train_end_utc"] = o.train_end_utc
                out.append(p[list(PREDICTION_COLUMNS)])
            if verbose:
                print(f"fold {fold.fold_id} week {o.week} done", flush=True)
    preds = pd.concat(out, ignore_index=True)
    preds["train_end_utc"] = pd.to_datetime(preds["train_end_utc"], utc=True)
    return validate_predictions(preds)
