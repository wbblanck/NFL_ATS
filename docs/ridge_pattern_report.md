# When is Ridge right and Key-number wrong? Pattern search

Research only, 2026-12-31. Three Opus 5.6 experts (football analyst, mathematician, statistician) searched separately, then compared notes.
The picks and the dashboard are unchanged.

**Answer: one possible pattern, not proven.** Take Ridge instead of Key-number when all three hold:

1. The two models disagree.
2. The wind is over 6 mph.
3. The starting quarterback on Ridge's side is better, by at least 1 point, than his team's recent results already show, compared with the
   other team's.

## The record

Ridge v2 on the games the rule would switch. Every record is a backtest.

| Seasons | Line used | Ridge's record | Role |
|---|---|---|---|
| 2007-2016 | AusSportsBetting / SBRO opening line | 64-45 / 63-40 | where the pattern was found |
| 2017-2021 | AusSportsBetting / SBRO opening line | 33-23 / 31-21 | first check, one of three patterns taken there |
| 2022-2024 | bet365 opening line | 20-12 | final check, all games |
| 2026 through week 16 | pool line | 7-8 | this season, all games |
| **2022-2026 together** | | **27-20 (57%)** | p = 0.19 |

## Why it is not proven

- **The final check passed at first, then weakened.** The registered run went 18-7 on 2022-2024 (p = 0.02). It had skipped 112 outdoor
  games because their recorded wind was missing. With the wind read from the official play-by-play text, those games went 2-5, and the full
  2022-2024 record is 20-12 (p = 0.11), which would not have passed (22 wins needed).
- **2026 is about even:** 7-8. The first run there went 1-4 and the games skipped for missing wind went 6-4.
- **It came out of a very large search.** The statistician scored 20,262 combinations. When the results were shuffled at random, 77% of
  searches found a best pattern at least as good as the real best one.
- **Nobody has a good reason for the wind part.** The quarterback part makes sense, but it does not work in domes or light wind.
- Before the final check the experts put the chance that it is real at 10% to 15%.

## How much it would be worth

About 12 games a season. In 2022-2026 it would have added 7 wins in four seasons, about 2 a season, if the 57% held.

## What else they found

- **Why Ridge usually loses these games (about 47% wins):** Key-number mostly follows the line's move, so Ridge is usually betting against
  the move. The mathematician's formula for that predicts Ridge's record almost exactly (453 wins expected, 454 actual in 2007-2016).
- **Clearly bad times to switch to Ridge:** opening lines of exactly 3 (62-98 and 49-81), Ridge more than 5 points off the line (20-35 and
  19-23), and moves of 2.5 points or more against Ridge (58-78 and 25-27).
- **Looked good, then failed:** road trips over 790 miles to a covered stadium (83-60, then 32-46), high totals with Ridge on the favorite,
  and moves that touch no key number.
- **No use:** division rematches, Thursday games, late season, rest, blowouts, fading big moves.

## Limits

- Key-number is rebuilt here with the closing line, which comes after the lock. 2025 was not used.
- 2022-2024 uses the depth-chart starter; 2026 uses the quarterback who started, and quarterback histories skip 2025.
- Wind is recorded, not forecast. A live version would need the forecast.
- nflverse is missing recorded wind for 72% of outdoor games in 2026, 46% in 2022 and 17% in 2023.
- 2022-2024 and 2026 have now been used for this idea. Only new games can test it further.

Code: `scripts/ridge_lab/disagree.py` and `scripts/ridge_lab/pattern_check/`.
