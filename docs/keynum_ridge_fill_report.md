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
