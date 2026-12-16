# Market Hawk models, ported (research only)

Five Market Hawk models run inside this repo so they no longer depend on Market Hawk's environment: `ridge_v3`, `ridge_v2`,
`xgb_v3_huber`, `blend_rx3` (mean of the `ridge_v3` and `xgb_v3` margins) and `c5` (mean of `ridge_v3`, `xgb_v3`,
`xgb_v3_huber`, `xgb_v3_shallow`). Raw model output only: no market anchor, no odds. They are the five tracked in
`docs/imported_models_tracking.md`. **Nothing here is imported by the pick pipeline, the lock runs or any workflow.**

## Where things are

| file in `src/engine/hawk/` | copied from Market Hawk | what it does |
|---|---|---|
| `games.py` | `data/games.py`, `holdout.py` | nflverse schedule/results, kickoff and label times, the 2025 rule |
| `panels.py` | `data/nflverse_ext.py` | play-by-play and injury files reduced to EPA, QB and weather panels |
| `elo.py`, `kalman.py` | `models/elo.py`, `models/bayesian.py` | as-of Elo and Kalman ratings (frozen constants) |
| `team_features.py` | `models/features.py` | point-in-time team features |
| `external.py` | `features/external.py` | EPA and expected-starter QB features |
| `weather.py` | `features/weather.py`, `data/stadiums.py` | five weather columns, stadium list, archived-forecast reader |
| `models.py` | `models/ridge_model.py`, `models/xgb_model.py` | ridge and XGBoost models, the two blends |
| `folds.py`, `walkforward.py` | `models/folds.py`, `models/runner.py` | weekly walk-forward refit |
| `backfill.py` | (new) | writes predictions in the `imported_models.csv` format |

Constants are frozen exactly as in Market Hawk (`tests/test_hawk_port.py` pins them). Only the nflverse wrappers and unused
panels (pace, injury snapshots) were left out. `xgboost` was already in the `model` extra; `pandas` was added to it.

## The 2025 rule

2025 is never read. `games.read_raw` drops 2025 rows as soon as the file is parsed, the panel builders skip 2025 and refuse a
panel that holds it, and `run_walkforward` raises if a 2025 game id reaches it. The 2026 folds therefore train on 1999-2024
plus the finished 2026 games: a one-season gap, the same as Market Hawk. Market Hawk also keeps a hash-checked manifest of
the 2025 game ids; here the rule is simply "season 2025".

## Data (never committed)

Everything the models read is rebuilt from public nflverse files into `data/raw/hawk/` (gitignored):

```
python -c "from engine.hawk import games, panels; games.download_games(refresh=True); panels.download(2026, refresh_seasons=(2026,))"
```

A cold build took under a minute and wrote about 3 MB. No odds, no Pinnacle data, no AusSportsBetting data and no Market Hawk
data file is read or written. The archived forecasts used for the weeks 1-13 backfill are Open-Meteo "Previous Runs" files
(model `jma_gsm`, `*_previous_day1` columns), one `<stadium_id>.json.gz` per stadium; they are not in the repo.

## Backfill and parity

```
python -m engine.hawk.backfill --season 2026 --forecast-dir <dir of stadium forecast files> --out <scratch dir>
python scripts/hawk_parity.py --ours <scratch dir>/imported_models_backfill_2026.csv --reference-dir <Market Hawk predictions_2026 dir>
```

`backfill` writes `kind=backfill` rows to the scratch directory only. It never writes `data/predictions/`.

Result of the first run (2026-12-10, finished 2026 regular-season weeks 1-13, **193 games, backfill, graded on the Bonsai pool
lines in `data/lines/league_lines.csv`**, home covers when margin > -spread):

| model | largest abs margin difference | mean abs difference | games with a different pick | ported W-L | Market Hawk W-L |
|---|---|---|---|---|---|
| ridge_v3 | 0 | 0 | 0 | 108-85 | 108-85 |
| ridge_v2 | 0 | 0 | 0 | 105-88 | 105-88 |
| xgb_v3_huber | 0 | 0 | 0 | 102-91 | 102-91 |
| blend_rx3 | 0 | 0 | 0 | 102-91 | 102-91 |
| c5 | 0 | 0 | 0 | 102-91 | 102-91 |

The ported margins equal the Market Hawk parquet margins to the last bit. Feeding the same CSV through
`python -m engine import-hawk` and `python -m engine grade` (in a scratch copy of the repo) gave the same five records on
193 games. These are backfill records, not live; the five were also the best of 17 on these same games.

Same environment both ways: Python 3.13, pandas 3.0.5, numpy 2.5.3, scikit-learn 1.10.0, scipy 1.18.1, xgboost 3.4.1.
Market Hawk's own code, run in this environment, also reproduced its parquet files exactly. Different library versions could
move the XGBoost numbers; that has not been tested.

## Things that differ from what a live run would do (stated, not tested)

* **Weather input.** The backfill uses each game's day-ahead archived forecast (`jma_gsm`). A live run would call the
  current forecast API; whether its numbers match the archive has not been checked.
* **Injury status.** From 2025 on nflverse injury rows have no timestamp, so the backfill (and Market Hawk's reference)
  treat every 2026 report row in the file as public before the game, including changes made late in the week. A live
  row sees only what the file shows at run time. The backfill may therefore be slightly better informed than a live row.
* **Stadium handling.** Ported from Market Hawk `main`. Its open PR 33 changes roof handling for a few international games
  and one London game; that is not here, and the reference predictions do not include it either.

## Rebuilding the forecast archive, and a live run (added 2026-12-11)

The 2026 archive can be rebuilt from Open-Meteo's previous-runs endpoint, one request per batch of stadiums: model `jma_gsm`,
hourly `temperature_2m_previous_day1`, `wind_speed_10m_previous_day1`, `precipitation_previous_day1`, units mph / F / mm,
UTC, from 2026-09-01. Saved as `data/raw/hawk/forecasts_2026/<stadium_id>.json.gz` (`{"hourly": {...}}`). Rebuilt this way, the
backfill reproduces all five Market Hawk records on the 193 games (108-85, 105-88, 102-91 x3) without any Market Hawk file. The
shared cloud address is often rate-limited by Open-Meteo (HTTP 429), so the requests may need retries.

`python -m engine.hawk.live --season 2026 --week 14 --forecast-dir <archive> --live-forecast <saved json> --out <dir>` runs the
same walk-forward with the target week still unplayed and writes `kind=live` rows to a scratch folder. For the target week's
outdoor games it uses a current forecast (Open-Meteo forecast API, one batched request, same window and arithmetic), not the
archived day-ahead forecast; that difference is untested. A row counts as live only if it is committed before the game's lock,
and rows are append-only (the earliest wins), so run it close to kickoff, not days ahead.

## Lock-aligned run (`hawk-lock-run.yml`)

`python -m engine.hawk.lockrun` writes the live rows on the same lock windows as the pick lock run, so nothing depends on a
person or a session being awake. `.github/workflows/hawk-lock-run.yml` is dispatched with the same `window_minutes` as a pick
lock run (the cron jobs in `docs/scheduling.md`; a one-off job for a Saturday or Friday game covers it too, as long as it
dispatches this workflow as well).

1. Refresh the nflverse games and this season's panels (older panels come from the runner's cache).
2. Pick the unplayed games whose lock is still ahead, inside the window, with no rows yet.
3. Wait until `lead_minutes` (25) before the earliest of those locks.
4. Fetch the day-ahead archive and a current forecast, retrying until 8 minutes before that lock. If it cannot be fetched
   the run fails and writes nothing: a stale forecast is never reused (a missed lock stays missed).
5. Run the five models, drop any row not generated before its game's lock, append the rest (append-only), commit and push.

It is comparison only: it never reads or writes a pick and the pick lock run does not wait for it. `dry_run: true` runs
everything and writes nothing (use it to warm the panels cache and to test).
