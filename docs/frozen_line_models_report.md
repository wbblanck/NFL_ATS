# New models built to beat the frozen Tuesday line

Research only, 2026-12-31. No picks changed. Rules and code were committed before scoring (`scripts/ridge_lab/frozen_line/PROTOCOL.md`).

**Answer: six new models aimed at the frozen line did not clearly beat following the line move.** The best is about two wins a season ahead,
which is within luck. Models that ignore the late line did much worse.

## What was graded

Every pick is graded on covering the frozen line, for 1,515 games:

- **2018-2022, 1,275 games:** the Tuesday-noon line rebuilt from one book's time-stamped history. These are stand-ins, not the real pool lines.
- **2026 weeks 1-16, 240 games:** the real pool lines. 188 use odds captured near lock; 52 use the closing line.

All records are backtests. 2025 was not used, and 2023-2024 have no Tuesday-noon history.

## Results

| Method | 2018-2021 | 2022 | 2026 (real pool lines) | All |
|---|---|---|---|---|
| Follow the move (away if none) | 556-453 | 152-114 | 134-106 | 842-673 (55.6%) |
| PATH: when the line moved | 558-451 | 160-106 | 136-104 | 854-661 (56.4%) |
| FAIR: spread, its price and moneyline | 551-458 | 162-104 | 136-104 | 849-666 (56.0%) |
| LOGIT: FAIR plus learned corrections | 560-449 | 153-113 | 133-107 | 846-669 (55.8%) |
| FAIR+C: plus the best team model | 551-458 | 154-112 | 139-101 | 844-671 (55.7%) |
| TABPFN version 2 | 552-457 | 154-112 | 136-104 | 842-673 (55.6%) |
| XGB: boosted trees | 542-467 | 143-123 | 128-112 | 813-702 (53.7%) |
| Team model C, no late line | 518-491 | 141-125 | 123-117 | 782-733 (51.6%) |
| Ridge v2, no late line | 499-510 | 143-123 | 126-114 | 768-747 (50.7%) |
| TABPFN, no late line | 510-499 | 131-135 | 125-115 | 766-749 (50.6%) |

FAIR and PATH are shown after the tie fix below. PATH could not be built for 2026, so its 2026 picks are FAIR's.

## The final check first looked like a pass

No model met the bar on 2018-2021 (at least 10 more correct picks than following the move). FAIR was then the primary design for the one final run.
As coded, its changed picks went 51-34 on 2022 and 2026 (p = 0.04), a pass. A check found an error: the rule says to take the away team when the chance is
exactly even, but rounding in 2026 prices turned 31 even games into home picks. With that fixed the changed picks go 38-26 (p = 0.08), and 16-14 in
2026. It does not pass. Over all seasons the changed picks are 98-91 (p = 0.33).

## Where the wins come from

- **Line moved:** following it went 647-501 (56.4%). New models rarely change these picks and gain nothing.
- **Line did not move, 367 games:** always taking the away team went 195-172. FAIR went 204-163: 121-97 on 2018-2021, 43-29 in 2022, 40-37 in 2026.
  This is the only place with a possible gain, and it is not proven.

## Limits

- The rebuilt line used Tuesday's price to round whole numbers, a rule not yet confirmed on new games.
- Model C was chosen on 2010-2021, so its 2018-2021 numbers are flattered.
- TabPFN's current version (3.5) could not be downloaded here; version 2 base weights were used.
- 2022 and 2026 are now used for this idea.
