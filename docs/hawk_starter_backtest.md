# Backtest of ridge_v3_qb, 2015-2024

Run once, 2026-12-22, with `scripts/hawk_starter_backtest.py`. The rules in that script's docstring were committed
before the run (commit 9e80359). Research only: nothing here touches picks.

**Verdict: knowing the starting quarterback barely changes this model.** Graded against the nflverse closing spread (not
the pool line), 2,623 regular-season games, pushes included in that count:

| Starter used | W-L | Win rate | Margin error (points) |
|---|---|---|---|
| Previous game's QB (ridge_v3) | 1290-1261 | 50.6% | 10.131 |
| Weekly depth chart (ridge_v3_qb stand-in) | 1300-1251 | 51.0% | 10.121 |
| QB who actually started (ceiling) | 1293-1258 | 50.7% | 10.111 |
| Closing line itself | | | 9.828 |

- Depth chart vs ridge_v3: the picks differ in 36 games; depth chart 23-13 (two-sided p 0.13, not significant).
- Actual starter vs ridge_v3: the picks differ in 27 games, 15-12 (p 0.70). Perfect knowledge did no better than the
  depth chart, so the 23-13 is most likely luck.
- Margin error falls by 0.01 point (depth chart) and 0.02 point (actual starter) across all games.
- Starter named correctly: depth chart 4,825 of 5,246 team-games (92.0%), previous-game rule 4,656 (88.8%). The 2026
  live feed did better (428 of 446).

Limits: the closing line already reflects the starter, so this cannot show whether late quarterback news helps against
the pool line, which is frozen on Tuesday. The old weekly depth charts have no timestamp. 2025 was not loaded.
