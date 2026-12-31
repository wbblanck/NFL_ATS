# Improving Ridge v2 and v3: what three experts found

Research only, 2026-12-31. Three Opus 5.6 experts (football analyst, mathematician, statistician) worked separately, challenged each other
over three rounds, and agreed on one version to test. The picks and the dashboard are unchanged.

**Answer: they found a more accurate Ridge on 2010-2021, but it did not clearly beat Ridge v2 on the later seasons, and it won no more
games. Keep Ridge v2 and v3 as they are, as comparisons.**

## What they agreed on

- Ridge's main gap is missing information, not its math. It is about 0.23 points a game less accurate than the closing line.
- The most useful missing information is how the betting market has rated each team in games already played.
- Ridge does badly when a team changes quarterback. In those games it trails the closing line by 0.64 points, against 0.13 in the rest.
- A more accurate margin did not mean more winning picks.

## The version they chose

"Version C" is Ridge v2 plus a team rating built from past closing lines and results, trained mostly on past closing lines. It never reads
the line of the game it is picking. A second version adds the quarterback change from the depth chart.

| 2010-2021, 3,088 games (used to build it) | Ridge v2 | Version C |
|---|---|---|
| Average miss, points | 10.520 | 10.402 |
| Against the AusSportsBetting opening line | 1529-1482 (50.8%) | 1540-1471 (51.1%) |

## The one final test

The rules and code were saved before the test (commit 2746f4d) and it was run once. Neither version passed.

| 2022-2024, 815 games | Average miss, points | Against the bet365 opening line |
|---|---|---|
| Ridge v2 | 9.728 | 423-375 (53.0%) |
| Ridge v3 | 9.761 | 424-374 (53.1%) |
| Version C | 9.690 | 425-373 (53.3%) |
| Version C plus quarterback change | 9.673 | 425-373 (53.3%) |
| Closing line | 9.418 | |

- Version C against Ridge v2: 0.037 points closer, well within luck (p = 0.47 on the main measure, squared error). Changed picks went 77-75.
- Adding the quarterback change: 0.017 points closer, also within luck (p = 0.29). Changed picks went 24-24.
- 2026 through week 16, 240 games on the pool line, rerun after the games and not part of the test: version C missed by 9.640 points against
  9.770 for Ridge v2, but went 123-117 against 126-114. Changed picks went 32-35.

## Where the experts changed their minds

- **Football analyst** withdrew a quarterback betting angle (836-724) after the statistician showed it depended on one source of opening
  lines. On the other source (AusSportsBetting) it was 822-750.
- **Mathematician** withdrew a 54.0% record for version C (51.1% on AusSportsBetting lines) and a rule for blending Ridge with the market.
- **Statistician** had reported no weak spot, then accepted the quarterback-change one.

## What did not help

Travel and rest, new coaches, teams with nothing to play for, preseason win totals, injuries beyond the quarterback, pass rush, removing
garbage time or turnover luck, weather, weighting recent seasons more, different penalties or loss functions, and key-number picks.

## What this means for the pool

Taking the side the line moved toward did much better than any Ridge version: 392-285 (57.9%) in 2022-2024 and 95-69 (57.9%) in 2026, on
games where the line moved. That uses the closing line, which comes after the lock, so the live pick will do somewhat worse. The official
pick already follows this rule.

## Limits

- The AusSportsBetting file takes its lines from Pinnacle for 2014 to early 2018 and bet365 from late 2018 to early 2025. The book before 2014 is not known here.
- About 170 versions were tried on 2010-2021, so gains there are flattered.
- 2022-2024 was not fully fresh: Will's other projects had already tested ratings from past closing lines and quarterback terms on data that
  includes those seasons. Those tests also found small, unproven gains.
- With 815 games the test had about an 80% chance of confirming a gain as large as in 2010-2021, and 30% for one half that size (the
  statistician's estimate). A small real gain is still possible.
- Old depth charts have no publication time, so the quarterback version may know slightly more than it would have live.
- Past seasons use recorded weather. The 2026 records here differ from the tracked ones (127-113 and 132-108) because of that and because
  the models were rerun on current data. 2025 was not used.

Code: `scripts/ridge_lab/`.
