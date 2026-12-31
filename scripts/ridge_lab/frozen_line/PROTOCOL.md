# Models built to beat the frozen Tuesday line: rules fixed before scoring (2026-12-31)

Research only. Question from the owner: the pool line is frozen on Tuesday at noon, so score new models on covering that line.

**Score:** correct picks against the frozen line L. Every game is picked. L is always a half point, so there are no pushes.
**Baseline (FOLLOW):** at 20 minutes before kickoff take the side the line has moved toward since L; away if equal.

**Lines.** 2018-2022: L rebuilt from one book's Tuesday-noon line (branch claude/project-thread-7ztzac). 2026: the real pool lines.
Late market 2018-2022: the same book 20 minutes before kickoff (spread, spread prices, moneyline). 2026: the last capture before lock, if within
6 hours of it: median spread of the sportsbooks (exchanges and Pinnacle left out), and the median of each book's fair margin, reading the home
price at a 4.76% margin; no moneyline. 2026 games without such a capture use the nflverse close at an even price, for every method.
2025 is never read.

**Designs** (three experts proposed them without seeing outcomes; duplicates merged)
- FAIR: late spread, its price and the moneyline turned into one fair margin; cover chance at L from a key-number margin distribution (`fair.py`).
- FAIR+C: FAIR plus team model C, weights learned against L (Bayes regression, `fair.post`). C was chosen on 2010-2021, so its 2018-2021 score is flattered.
- LOGIT: ridge logistic on covering L with FAIR's chance as a fixed offset; inputs: move, last-24-hour move, moneyline minus spread margin, v3 and C
  against the late line, each standardized on training rows; penalty 500.
- TABPFN: TabPFN version 2 classifier (base v2 weights) on covering L; inputs L, move, FAIR chance, fair margin + L, total, C + L, v3 + L, last-24-hour move, moneyline minus
  spread margin, week; 4 estimators, seed 0.
- XGB: the same inputs; 150 trees, depth 2, rate 0.03, at least 50 games a leaf.
- PATH: Bayes regression on the move split by time (before Tuesday noon rounding, to 72 h, 24 h, 3 h, now). 2018 falls back to FAIR. Not run on 2026.
- Reported only, no late market used: C against L; Ridge v2 against L; TABPFN-TUE (L, total, v2 + L, v3 + L, C + L, week).
`qd` is left out: its 2018-2021 results were already known to the experts and its 2026 form differs.

**Training.** Walk-forward by season. Older rows: 2010-2017 asb openers as L (a whole-number opener becomes two rows, L - 0.5 and L + 0.5, half weight each;
TABPFN has no weights, so it gets one of the two, alternating), late line = close at an even price. Finished rebuilt seasons are added with full weight
(Bayes designs: older rows weight 0.5). Key-number weights: closes from 2007 on, earlier seasons only.

**Development, 2018-2021 (1,009 games), one run.** The design with the largest net gain over FOLLOW advances if it gains at least 10 picks, gains in
at least 3 of 4 seasons, and its log loss is no worse than the plain late spread at an even price. If none does, FAIR is the primary design in the last step anyway.

**Final, one run, 2022 (266 games) and 2026 weeks 1-16 (240 games) together.** Primary test: on picks that differ from FOLLOW, exact one-sided test
against 50%, p <= 0.05, and above 50% in both seasons. Everything else is reported only. A pass means track it live, not change picks. Power is low: about 60 changed picks.

**Also reported:** by season, by how far the line moved, by how L was set, and without games whose Tuesday line was over 48 hours old.
