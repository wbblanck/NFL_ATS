# Final check: frozen protocol

Written 2026-12-31, before any 2022+ season was scored. Run once by the lead. Nothing is retuned afterwards.

**Test games:** regular season 2022-2024. Weekly refits use only games already finished.

| Test | New | Against |
|---|---|---|
| 1 (primary) | C, the mathematician's candidate | v2 |
| 2 | C + `qd` (depth chart, free weight) | C |

**Pass mark, each test. All three are needed:**
1. Lower squared margin error, one-sided p below 5% after Holm across both tests (season-week clusters, t with weeks - 1 degrees of freedom).
2. Lower absolute margin error.
3. Lower squared error in at least 2 of the 3 seasons.

If only test 2 passes, `qd` helps C, but C is not shown to beat v2.

**Reported, never a pass mark:** errors of v2, v3, C, C + `qd`, the opener and the close; W-L against the bet365 opener and the close; W-L on changed picks.

**Reported separately:** C, v2 and v3 on finished 2026 games against the pool line. No `qd`: the depth-chart format changed. 2025 is never read.

**Limits, stated now**
- 2022-2024 is not fully blind: earlier studies scored related past-line and quarterback ideas there.
- Power, estimated for about 816 games at the strictest Holm step: test 1 about 80% if the gain is as large as in 2010-2021, 30% if half. Test 2 about 28%. "Not shown" does not mean "no gain".
- Old depth charts have no publication time.
- A pass means a better forecast, not more wins. C stays a comparison model; the official pick does not change.

**If the script stops:** fix only the file or data problem, record it, and rerun. Once a verdict has printed, there is no second run.
