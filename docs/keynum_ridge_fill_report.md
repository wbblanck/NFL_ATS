# Key-number with Ridge v3 filling its gaps

Research only, 2026-12-31. Script: `scripts/keynum_ridge_fill.py`; its rules were committed (8e477ad) before any
combined record was computed. Not pre-registered: both models' own 2026 records were already known.

**Result: the two can be combined, but it does not win more.** In 2026 the combination has the same record as
Key-number alone, 134-106.

## Main rule: Key-number, but Ridge v3 when the market line equals the pool line

| Games (graded on) | Key-number alone | Ridge v3 alone | Combined | Games where the pick changes | Ridge v3 on those |
|---|---|---|---|---|---|
| 2026 weeks 1-16, 240 games (pool line) | 134-106 | 132-108 | 134-106 | 22 | 11-11 |
| 2015-2024, 2,533 games (opening line) | 1414-1119 (55.8%) | 1321-1212 (52.2%) | 1424-1109 (56.2%) | 192 | 101-91 (p = 0.52) |

2026 mixes picks: Key-number 178 live and 62 backtest; Ridge v3 39 live and 201 rerun after the games. On the 178 live
Key-number games the changed picks went 10-4; on the 62 backtest games they went 1-7.

## Other definitions of a gap

| Rule | 2026 (240 games) | 2015-2024 (2,533 games) | Changed picks, 2015-2024 |
|---|---|---|---|
| Ridge v3 when the line moved 0.5 or less | 134-106 | 1421-1112 (56.1%) | 233-226 |
| Ridge v3 when Key-number is within 2 points of 50% | 130-110 | 1389-1144 (54.8%) | 137-162 |
| Reverse: Ridge v3, Key-number when Ridge v3 is within 1 point of the line | 123-117 | 1362-1171 (53.8%) | 202-161 |

The reverse order improves Ridge v3 in past seasons but stays behind Key-number alone in both periods.

## Limits

- Past seasons have no pool line. 2015-2021 uses the SBRO opening line and 2022-2024 the bet365 opening line, with the
  nflverse close as the market. Pushes are dropped. 2025 is not used because Ridge v3 never reads it.
- Those seasons were already used for key-number ideas, so they are not a clean test. Ridge v3 uses recorded weather there.
- Ridge v3 was the best of 17 Market Hawk models on 2026 weeks 1-13, so its 2026 record is flattered.
- About 22 picks a season change, so a small real gain could not be seen.

## Follow-up: switch only where Key-number is wrong and Ridge v3 is right

Script: `scripts/keynum_ridge_switch.py` (rules committed as a6ad7a2 before the run). Those games are known only after
the final score, so the question is whether anything known before kickoff points to them.

| Games (graded on) | Opposite picks | Only Key-number right | Only Ridge v3 right | Both wrong |
|---|---|---|---|---|
| 2026 weeks 1-16, 240 (pool line) | 92 | 47 | 45 | 61 |
| 2022-2024, 798 (bet365 opening line) | 332 | 182 | 150 | 194 |
| 2015-2021, 1,735 (SBRO opening line) | 705 | 383 | 322 | 453 |

With perfect hindsight 2026 would be 179-61. A switching rule learned on 2015-2021 from eight pre-kickoff inputs:

| Tested on | Picks switched | Ridge v3 on those | Key-number alone | With the rule |
|---|---|---|---|---|
| 2022-2024 | 69 | 29-40 | 454-344 | 443-355 |
| 2026 (pool line) | 41 | 23-18 (p = 0.53) | 134-106 | 139-101 |
| 2015-2024, each season scored by a rule fit on the others | 175 | 84-91 | 1414-1119 | 1407-1126 |

Switching when Ridge v3 is at least 2, 3, 4, 5 or 6 points from the line did not help consistently either
(2015-2021: 120-147, 60-79, 30-43, 12-19, 3-9; 2026: 21-26, 12-17, 10-9, 5-5, 4-2).

**Result: no usable signal found.** The +5 in 2026 is within luck, and the same rule lost 11 wins in 2022-2024.

## Ridge v2 instead of Ridge v3

Same scripts and rules with `RIDGE=ridge_v2` (owner request). This is a second look at the same games. **Result: no better.**

| | Ridge v3 | Ridge v2 |
|---|---|---|
| Own 2026 record, 240 games, pool line | 132-108 | 127-113 |
| 2026 games only that model got right (only Key-number right) | 45 (47) | 45 (52) |
| Fill no-move games, 2026: combined | 134-106 | 134-106 |
| Fill no-move games, 2015-2024: combined (Key-number alone 1414-1119) | 1424-1109 | 1422-1111 |
| Learned switching rule, 2026: switched picks, then combined | 23-18, 139-101 | 25-21, 138-102 |
| Learned switching rule, 2022-2024 (Key-number alone 454-344) | 29-40, 443-355 | 35-60, 429-369 |
| Learned switching rule, each 2015-2024 season scored by the others | 84-91, 1407-1126 | 84-114, 1384-1149 |
| Reverse (Ridge main, Key-number when Ridge is within 1 point), 2026 | 123-117 | 119-121 |

The two Ridge models are nearly the same model: v3 is v2 plus weather, and over 2015-2024 their predicted margins are 0.47
points apart on average.
