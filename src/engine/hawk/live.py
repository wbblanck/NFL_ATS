"""Live weekly predictions for the five ported models (research only, never used to pick).

    python -m engine.hawk.live --season 2026 --week 14 --forecast-dir <archived stadium forecasts> \\
        --live-forecast <saved Open-Meteo forecast json> --out <dir>

Same walk-forward as the backfill, with the target week's games still unplayed: each model is refit on the games finished
before the week's first prediction time and predicts the week's games from a copy with scores blanked. Weather:

* games already played this season: the archived day-ahead forecast files (as in the backfill);
* the target week's outdoor games: a CURRENT forecast from Open-Meteo's forecast API, saved by the caller. Averages over
  kickoff .. kickoff + 3 h, wind in mph, temperature in F, precipitation as the 0/1 flag (sum >= 1 mm), the same arithmetic as
  ``weather.archived_forecasts``. This is NOT the day-ahead archived forecast the models were scored on, and a forecast made
  days ahead is noisier; the closer to kickoff it is fetched, the closer it is to that input.

Writes ``imported_models_live_<season>_w<week>.csv`` (kind=live, generated_at = now) into ``--out`` and never into
data/predictions. A live row only counts as live if it is committed before the game's lock (docs/imported_models_tracking.md).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.hawk import games as G
from engine.hawk.backfill import listed_model, publish, to_rows
from engine.hawk.models import COMPONENTS, build_component
from engine.hawk.walkforward import run_walkforward
from engine.hawk.weather import FC_HOURS, FC_PRECIP_MM, archived_forecasts

SOURCE = "engine.hawk live run"
STRENGTH = "frozen_line_inputs.csv"


def live_forecast_frame(wk: pd.DataFrame, saved: dict) -> pd.DataFrame:
    """Forecast rows (archived_forecasts' shape) for the target week's outdoor games from a saved multi-location response.

    ``wk``: game_id, roof, kickoff_utc, stadium_id. ``saved``: {"stadiums": [ids in request order], "data": [one Open-Meteo
    response per location with hourly time, temperature_2m (F), wind_speed_10m (mph), precipitation (mm)]}."""
    by_sid = dict(zip(saved["stadiums"], saved["data"]))
    rows = []
    outdoor = wk["roof"].astype("string").str.lower().eq("outdoors").fillna(False)
    for gid, k, sid in zip(wk.loc[outdoor, "game_id"], wk.loc[outdoor, "kickoff_utc"], wk.loc[outdoor, "stadium_id"]):
        loc = by_sid.get(sid)
        if loc is None:
            continue
        h = pd.DataFrame(loc["hourly"])
        h["time"] = pd.to_datetime(h["time"], utc=True)
        h = h.set_index("time").sort_index()
        k = pd.Timestamp(k).floor("h")
        w = h.loc[k:k + pd.Timedelta(hours=FC_HOURS - 1)]
        if len(w) < FC_HOURS or w[["temperature_2m", "wind_speed_10m", "precipitation"]].isna().any().any():
            continue
        temp = float(w["temperature_2m"].mean())
        rows.append({"game_id": gid, "outdoor": True, "fc_wind_mph": float(w["wind_speed_10m"].mean()),
                     "fc_temp_f": float(40 - max(40 - temp, 0)) if temp < 40 else 60.0,
                     "fc_precip_mm": float(w["precipitation"].sum() >= FC_PRECIP_MM)})
    return pd.DataFrame(rows, columns=["game_id", "outdoor", "fc_wind_mph", "fc_temp_f", "fc_precip_mm"])


def unplayed(target: pd.DataFrame) -> pd.DataFrame:
    """The target week's games that have no score yet. A week already partly played (a Thursday game) is fine: only the
    unplayed games get live rows. A fully played week is a backfill, not a live run."""
    left = target[target.home_score.isna()]
    if left.empty:
        raise SystemExit("every game of that week is already finished; run the backfill, not a live run")
    return left


def run_live(season: int, week: int, forecast_dir: str | Path, live_forecast: str | Path, out_dir: str | Path,
             verbose: bool = True, depth: str | Path | None = None) -> tuple[Path, pd.DataFrame]:
    if season in G.HOLDOUT_SEASONS:
        raise SystemExit(f"{season} is the locked holdout")
    games = G.load_games()
    games = games[(games.season < season) | ((games.season == season) & (games.week <= week))].reset_index(drop=True)
    cur = games[games.season == season]
    played, target = cur[cur.home_score.notna()], cur[cur.week == week]
    todo = unplayed(target)
    raw = G.read_raw()[["game_id", "stadium_id"]]
    saved = json.loads(Path(live_forecast).read_text())
    fc = pd.concat([archived_forecasts(played, forecast_dir),
                    live_forecast_frame(todo[["game_id", "roof", "kickoff_utc"]].merge(raw, on="game_id", how="left"),
                                        {"stadiums": saved["stadiums"], "data": saved["data"]})], ignore_index=True)
    if verbose:
        print(f"{len(played)} finished and {len(todo)} unplayed target games; forecasts for {len(fc)} outdoor games "
              f"({int(fc.game_id.isin(todo.game_id).sum())} of them live)", flush=True)
    models = [build_component(m, fc) for m in COMPONENTS]
    if depth:
        models.append(listed_model(depth, todo, fc))
    preds = run_walkforward(games, models, [season], verbose=verbose)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    pub = publish(preds[preds.game_id.isin(todo.game_id)])
    rows = to_rows(pub, "live", now)
    rows["source"] = SOURCE
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"imported_models_live_{season}_w{week:02d}.csv"
    rows.to_csv(path, index=False)
    (out / STRENGTH).unlink(missing_ok=True)
    try:      # team strength for the frozen-line models (docs/frozen_line_tracking.md); it must never cost these models their rows
        from engine.frozenline.strength import from_ridge
        c = from_ridge(models[COMPONENTS.index("ridge_v3")], todo.reset_index(drop=True))
        v3 = pub[pub.model_id == "ridge_v3"].set_index("game_id").pred_home_margin
        pd.DataFrame({"c": c, "v3": v3.reindex(c.index), "generated_at": now}).rename_axis("game_id").to_csv(out / STRENGTH)
    except Exception as e:      # noqa: BLE001
        print(f"team strength not available ({e!r}); the frozen-line models that need it are skipped", flush=True)
    return path, rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--season", type=int, required=True)
    ap.add_argument("--week", type=int, required=True)
    ap.add_argument("--forecast-dir", required=True)
    ap.add_argument("--live-forecast", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--depth", help="nflverse depth-chart parquet; adds ridge_v3_qb")
    a = ap.parse_args(argv)
    path, rows = run_live(a.season, a.week, a.forecast_dir, a.live_forecast, a.out, depth=a.depth)
    print("wrote", path, len(rows), "rows,", rows.game_id.nunique(), "games")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
