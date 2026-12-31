# Frozen-line models (tracked comparisons)

Five models built on 2026-12-31 for one question: which side of the pool line, frozen on Tuesday, will cover, given what the market says right before
lock? Will asked for the ones above 55% to be added to the dashboard's list the same day. **They never pick.** They are outside the Holm family, like the
Market Hawk models, and nothing in `engine.picks.final` reads them.

| id | Reads | 2018-2022 backtest, rebuilt Tuesday lines (1,275) | 2026 weeks 1-16 backtest, real pool lines (240) | Both (1,515) |
|---|---|---|---|---|
| `fl_path` | how the line moved since Tuesday, in five steps | 718-557 | 135-105 | 853-662 (56.3%) |
| `fl_fair` | the late spread and its price, adjusted for key numbers | 713-562 | 136-104 | 849-666 (56.0%) |
| `fl_logit` | Fair, nudged by Ridge v3 and team strength | 713-562 | 133-107 | 846-669 (55.8%) |
| `fl_fair_c` | Fair plus 14% of the gap to team strength | 705-570 | 139-101 | 844-671 (55.7%) |
| `fl_tabpfn` | a pretrained table model on ten inputs | 706-569 | 136-104 | 842-673 (55.6%) |

Following the line move (the away side when it did not move), which is close to the Official rule, went 842-673 (55.6%) on the same games. **No model was shown
to beat it.** The five were chosen after all of these games were played, so the backtest flatters them. Only live rows are a fair test.

`fl_path` had no 2026 line history in the scored run and copied `fl_fair` (136-104). The tracker uses the 2026 captures instead (188 games have one near
lock; the rest still copy `fl_fair`), with the same frozen weights, which gives 135-105. The two differ on 17 of 240 games.

## How rows are written

* **Frozen numbers:** `src/engine/frozenline/params.json`, fitted on 2010-2022. Nothing is refitted on 2023, 2024 or 2026; 2025 is never read.
* **Team strength (`C`) and Ridge v3:** computed by the Market Hawk lock run and appended to `data/predictions/frozen_line_inputs.csv` about 20 minutes before lock.
* **Models:** `python -m engine.frozenline.run`, called by `lock-run.yml` after the official picks are saved, pushed and sent. It reads the capture the pick
  used, has a 90-second limit, and cannot fail the run. Rows go to `data/predictions/imported_models.csv`, append-only, `kind=live`, dropped if at or after lock.
* If the strength numbers are missing, only `fl_path` and `fl_fair` get rows. A missed game stays missed.
* `pred_home_margin` holds the model's cover chance written as a margin, so the file's one rule (home if margin > -pool line) gives the model's side. It is not a
  score forecast. An exact tie (unmoved line, even price) goes to the away side, as in the scored run.
* **TabPFN** cannot run on GitHub: its training rows include AusSportsBetting openers, which are never committed. Its answers are computed ahead for a grid of late
  spreads, price leans, Ridge v3 and strength values (`data/frozen_line/tabpfn_2026_wNN.json`), and the lock run looks them up.
  **Each week needs a new table after the pool lines are in** (script `scripts/ridge_lab/frozen_line/tabpfn_table.py` on the research branch). Without one it has no row.

Backfill rows carry the source `frozen-line backtest 2026-12-31`. Full study: `docs/frozen_line_models_report.md` on branch `claude/project-thread-u1z93g`.
