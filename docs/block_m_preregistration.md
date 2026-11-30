# Block M: does Pinnacle's open-to-lock move carry information the lock line does not?

Registered 2026-11-29 on Will's approval (audit B, item 5, block M). Research only: no pick, capture job or formula changes.
This is the one test of block M. It is run once, after the 2026 regular season, and it follows
`docs/disagreement_model_preregistration.md` (tiers, useful-effect bar).

## Question

If the lock-time market already holds all the information, the margin residual r = final margin + lock home spread has mean
zero whatever the line did earlier. Pinnacle's move from its open to the lock is m = lock_spread - open_spread (home-spread
points, negative = moved toward the home team). Does m predict r?

Note this is a test of market efficiency in the lock line. It is not a test of the Official pick (which follows the move
against the pool line and is already published).

## Data

- Lines: `data/lines/oddspapi_pinnacle_history.csv` (OddsPapi `/historical-odds`, Pinnacle only), built by
  `scripts/fetch/oddspapi_pinnacle_history.py`. `lock_spread` = the most balanced two-sided full-game home spread at
  kickoff minus 15 minutes. `open_spread` = the same, one hour after Pinnacle's first snapshot for the game (a guess at
  "line established"; fixed here and not tuned). Both come from the same history, so the test does not depend on our
  pick-time captures. On 108 matched picks the history lock line equals the pick-time market on 74 and is within a point on 103.
- Outcomes: nflverse 2026 regular-season results, margin = home score minus away score.
- Games: every 2026 regular-season game (weeks 1-18) with both lines and a result. At registration 164 games are stored,
  160 with both lines; about 270 are expected by the end of week 18.

## Disclosure: what had been looked at

Before registration I looked at coverage counts, the spread of m (SD 1.41 points, 124 of 160 non-zero, 68 with absolute move of
1 or more) and the agreement of the history lock line with our pick-time market. I did not join m to any result, win or margin.
Weeks 1-12 results are public, so this is a registration made before unblinding by me, not before the data existed.

## Test

- Statistic: slope b of r on m, ordinary least squares with an intercept, HC1 robust standard error.
- Decision: two-sided z test at 0.05. One test, no other feature is tested.
- Minimum games: 256 with both lines and a result. Fewer than that, no test is run and the report says so.
- Run once: `python scripts/audit_B/block_m_test.py --final`. The script refuses to run until every 2026 regular-season game
  has a result (checked: 104 games were still open on 2026-11-29), and writes `docs/block_m_report.md`.

## Power, stated before the run

SD of m is about 1.4 points and the SD of r is about 12.8, so with 270 games the standard error of b is about 0.55 margin
points per point of move. The smallest useful effect (a 0.86-point shift per SD of move, b of about 0.61) has about 20% power.
An effect that this test can reliably detect (about 1.5 points per point) would mean the market under-reacts by more than the
whole move, which I do not expect. So the likely result is "not significant", which means "no evidence", not "no effect".
The report states the 95% interval and whether it rules out the 0.86-point shift; with this sample size it probably will not.

## Reading the result

- p below 0.05: report it, do not change any pick, and require a replication on 2027 games before anything is proposed.
  A change to a pick needs Will's approval.
- Otherwise: block M is closed as untested-at-useful-power for 2026. Extending it to 2027 is Will's call.

## Not tested here

Pinnacle minus median gap and book count (the median at lock lives in the pick-time captures, available only for picked games),
and the total's move (not captured; the history script only maps spread markets). They stay descriptive.

## Weekly data pull

The history pull is incremental: it reads the stored CSV, fetches fixtures from one day before the latest stored kickoff, and
fetches history only for finished games not yet stored. That is one or two metered `/fixtures` requests a week of the
key's 250 a month (shared with kmodel); `/historical-odds` is free. It stops if fewer than 80 requests remain. It is dispatched
by hand on the research branch each Tuesday after Monday night's game, never on a schedule and never from `main`, so no data
reaches `main` without Will's "merge".
