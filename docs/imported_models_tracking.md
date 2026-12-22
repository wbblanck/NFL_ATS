# Market Hawk models: tracked comparisons

Set up 2026-12-10 on Will's request ("copy the top 5 models that beat 52.4%", then "yes set these up as comparisons"). They are
tracked and graded beside the Official pick. **They never make a pick, and nothing here touches the pick pipeline** (lock runs,
`predictions.csv`, `line_freeze.csv`, the Official record).

## The five

Chosen as the top five of 17 Market Hawk models, graded on the Bonsai pool lines for 2026 weeks 1-13 (193 games, straight W-L,
reconstructed rather than live):

| model_id | what it is | weeks 1-13, 193 games |
|---|---|---|
| ridge_v3 | ridge regression on team, EPA, QB status, game weather | 108-85 |
| ridge_v2 | ridge_v3 without weather | 105-88 |
| xgb_v3_huber | gradient boosted trees, Huber loss, with weather | 102-91 |
| blend_rx3 | mean of ridge_v3 and xgb_v3 predicted margins | 102-91 |
| c5 | mean of ridge_v3, xgb_v3, xgb_v3_huber, xgb_v3_shallow | 102-91 |

Records are from Market Hawk's 2026-12-10 report (its project files, not this repo). **They were picked because they were the
best of 17 on those same 193 games, so that record overstates what to expect.** 108-85 is 56.0%, one-sided p about 0.057 before
accounting for choosing the best of 17 correlated models. Only rows written before lock count as a fair test.

## Sixth comparison: `ridge_v3_qb` (added 2026-12-22, owner request)

Not a Market Hawk model. It is `ridge_v3`, fit the same way on the same training rows, told the **listed starting
quarterback** of each game it predicts. The other five assume whoever threw the most in the team's previous game.

- Listed starter: the top QB on the team's latest nflverse depth-chart snapshot at or before kickoff - 40 min, skipping
  QBs the injury report had as Out or Doubtful (`src/engine/hawk/starters.py`). It is a depth chart, not a press release.
- Only the quarterback EPA input changes, and only when the listed starter differs from the assumed one. Dropbacks short
  of the 200 shrinkage count then use replacement level (-0.15), so a quarterback with no record is not rated average.
- On 2026 weeks 1-15 (446 team-games) the listing named the actual starter 428 times, the previous-game rule 388.
- The definition above was fixed before any `ridge_v3_qb` pick was graded. Its base, `ridge_v3`, was picked as the best of
  the five so far, and weeks 1-15 are backfill, so only live rows are a fair test.
- A failed depth-chart download skips this model only; the five still run.

## Pick rule (frozen)

Home if predicted home margin (home minus away points) > -pool_spread, otherwise away. The pool spread is the home team's spread,
negative = home favored, so the home team covers when margin > -spread (same convention as `engine.picks.grading`). Pool lines are
half points; an exact tie goes to away.

## The file and its two kinds of row

`data/predictions/imported_models.csv`, append-only, columns `game_id, model_id, pred_home_margin, generated_at, kind, source`.

- **live**: written before the game's lock (kickoff - 15 min). It counts as live only if `generated_at` is before the lock. A row
  labelled live but generated at or after lock is reported as late and is not graded.
- **backfill**: the model rerun walk-forward after the games were played (trained only on earlier games). Always shown with that
  label, never added to the live record.

One row per (game_id, model_id): the earliest `generated_at` wins and a later row is reported, never substituted
(`python -m engine import-hawk` also never changes a row already in the file). This mirrors the repo rule that picks are never
written or backfilled after the fact. What makes a live row believable is the push time of the Market Hawk commit that carried it,
since `generated_at` is the exporter's own clock.

## How it is graded

Against the pool line frozen in the Official prediction for that game (`line_freeze.csv` / the prediction's `league_line`); for a
game with no Official prediction (a missed lock), against the pool line recorded in `league_lines.csv`. Bad or conflicting lines
are skipped by the same rules as the Official record (`docs/line_integrity.md`).

Every Market Hawk record is stated four ways in `data/predictions/live_record.md` (written by `python -m engine grade`):

1. all pool-line games, W-L and games,
2. of those, live W-L and backfill W-L separately,
3. the games the Official pick was also graded on (the like-for-like comparison; this is what the dashboard row shows),
4. on those, how often the model took the other side from the Official pick and who was right.

The dashboard lists them under their own divider, "Market Hawk models, tracked for comparison, not contenders".

## Statistics: outside the registered Holm family

`docs/tracked_models_preregistration.md` fixes the Holm family at four models (v1, v3, Hybrid, Key-number) and says a fifth model
enlarges it from its first counted game. **These five are not added to it.** They were chosen after seeing 193 games, so their
weeks 1-13 record cannot be a test, and adding five correlated models to the family would cost power on the four that were
registered first. If Will wants any of them to count, that needs a short amendment, forward live rows only, and a decision on
the family size (Holm over 9, or a separate family). Until then this is descriptive.

## Getting rows in

The five models now run inside this repo (`src/engine/hawk/`, `docs/hawk_port.md`), so nothing depends on Market Hawk's environment.
`python -m engine.hawk.backfill` writes the 2026 backfill rows in this file's format into a scratch folder, and
`python -m engine import-hawk --file <csv>` validates them and appends the rows not already present; `python -m engine grade`
and the dashboard then pick them up. The backfill rows have not been committed: that is a decision for Will, since the five
were the best of 17 on these games.

Market Hawk's own export script (`scripts/export_nfl_ats_comparisons.py`, market-hawk PR 30) writes the same format and was the
first route; it is no longer needed, except as a cross-check against Market Hawk's parquet files.

**Not built: the weekly job that writes live rows before each lock.** Until it exists the live record for these models reads 0-0.
Open points for it: a live run would use the current forecast, not the archived day-ahead forecast the models were scored on (not
tested), and Open-Meteo rate-limits the shared cloud address, so the job should be tried in GitHub Actions first.
Parity of the port with Market Hawk (193 games, all five records equal) is in `docs/hawk_port.md`.
