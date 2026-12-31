# Double Dip on the pool lines

Research only, 2026-12-31. No picks, tracked models or dashboard changed.

**Answer: Double Dip went 123-117 (51.2%) on the 2026 pool lines, weeks 1-16. That is below the equal-weight c5 (126-114) and
Ridge v3 (132-108), and it shows no edge on earlier seasons either.**

Formula: margin = 0.25 x ridge_v3 + 0.50 x xgb_v3 + 0.25 x xgb_v3_huber. Home covers when margin > -spread.

## 2026 weeks 1-16, real pool lines, 240 games

First column: the predictions saved in `data/predictions/imported_models.csv` (201 games rerun after the fact, 39 written before
lock). Double Dip was not itself saved before any game; it is worked out from those saved numbers (xgb_v3 = 2 x blend_rx3 -
ridge_v3), so its whole record is after the fact. Second column: every model rerun today, with archived day-ahead forecasts.

| Model | Saved predictions | Full rerun today |
|---|---|---|
| Double Dip, with weather | 123-117 (51.2%) | 124-116 (51.7%) |
| Double Dip, no weather | not saved | 128-112 (53.3%) |
| c5 (equal weights) | 126-114 (52.5%) | 127-113 (52.9%) |
| Ridge v3 | 132-108 (55.0%) | 131-109 (54.6%) |
| Ridge v2 | 127-113 (52.9%) | 128-112 (53.3%) |
| XGBoost v3 (Huber) | 126-114 (52.5%) | 122-118 (50.8%) |

- Double Dip and c5 picked different sides in only 3 games. Double Dip lost all 3.
- The weights were chosen after seeing 2026 results, as one of 35 mixes, so these records flatter it if anything.

## 2018-2022, rebuilt Tuesday-noon lines, 1,275 games

The weights were not chosen on these seasons, which makes this the fairer test. The lines are stand-ins rebuilt from one book's
history, not the real pool lines. The rules were written in the script before scoring. All records are backtests.

| Model | Record | 2018 | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|
| Double Dip, with weather | 643-632 (50.4%) | 122-117 | 122-127 | 137-115 | 124-145 | 138-128 |
| Double Dip, no weather | 625-650 (49.0%) | 122-117 | 121-128 | 128-124 | 117-152 | 137-129 |
| c5 (equal weights) | 643-632 (50.4%) | 124-115 | 125-124 | 132-120 | 123-146 | 139-127 |
| Ridge v3 | 647-628 (50.7%) | 123-116 | 124-125 | 139-113 | 121-148 | 140-126 |

Double Dip and c5 differed on 36 games and split them 18-18.

## Limits

- Weather for 2018-2022 is what was recorded at the game, not a forecast, which favors the weather versions.
- The no-weather version pairs the two weather-free XGBoost models with ridge_v2. That reading of the original was not checked.
- Today's rerun does not match the saved predictions exactly (largest Double Dip gap 0.92 points). The unmodified ported code gives
  the same numbers as this script today, so the likely cause is nflverse revising its data (a guess, not checked).
  For games saved before lock, the forecast and injury reports also differ.
- 2025 was not used.

Code: `scripts/research/double_dip.py`. Lines for 2018-2022: `rebuilt_pool_lines_2018_2022.csv` on branch `claude/project-thread-7ztzac`.
