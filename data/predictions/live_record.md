# Live record vs the league line

Updated 2027-01-01T00:56:17+00:00 by `python -m engine grade`. Every final prediction is graded; nothing is filtered.

**101-86** (187 graded), win rate 0.540 ± 0.036 (SE). Pending: 1. Ungradable (no league line recorded): 0. Late picks included: 0.

No skill claim is made: fewer than 256 graded games (pre-registered).

Of these, 9 were picked with no market line (blind fallback to the away team, flag NO_MARKET): 6-3. The 178 picks made with a market line: 95-83.

Closing-line value (docs/clv_preregistration.md), in points from the pick's side, positive means the pool line was better than the reference: against the nflverse close, mean +0.82 ± 0.08 (SE) over 187 graded games (121 positive, 59 zero); against the lock-time market the pick used, mean +0.89 over 178 games (equal to the size of the move, since the pick follows it). Descriptive: it does not change any pick or any win-loss grade.

By pick class (one per pick): live Pinnacle 80-71; live median 6-6; stale market (picked more than 15 min before lock) 9-5; blind away fallback 6-3; no usable pool line at pick time 0-1.
Coverage: 208 scheduled games past lock, 187 final picks recorded, 1 on the default (early) pick, 20 missed. Classes: live Pinnacle 151, live median 12, stale market 14, late 0, blind fallback 9, invalid input 1. Missed games are not graded and are not in the record.

Default picks (the early pick saved before lock, used because the final run made no pick; not in the record above): 1-0. Final and default picks together: 102-86.
- 2026_16_GB_CHI: GB, league line (home) -3.5, saved 2026-12-22T17:17Z, 19-21 W

Shadow key-number estimator (recorded, not used to pick): 97-81; it disagreed with the live pick 40 times and won 21 of those.

Score-projection models (tracked comparisons, not used to pick): proj-players-v3 86-83 (5 excluded: injury statuses not yet published); proj-poisson-v1 92-82.

Hybrid (tracked, docs/hybrid_tracking.md): 98-89; it picked differently from the live pick 37 times: hybrid right 17, live right 20.

Market Hawk models (tracked comparisons, never used to pick; pick = home if predicted home margin > -pool spread, graded on the pool line frozen in the Official prediction, else the recorded pool line). Backfill = rerun after the games were played, not a live record. The five were the top five of 17 on 2026 weeks 1-13, so their backfill record is selection-biased; only live rows (written before lock) are a fair test. ridge_v3_qb was added 2026-12-22 (Ridge v3 told the listed starting quarterback) and is not one of the five.
- Ridge v3 (ridge_v3): all pool-line games 132-108 on 240 (live 22-17, backfill 110-91); on the 187 games the Official pick was graded on 103-84, took the other side 80 times (model right 41, Official right 39).
- Ridge v2 (ridge_v2): all pool-line games 127-113 on 240 (live 20-19, backfill 107-94); on the 187 games the Official pick was graded on 100-87, took the other side 77 times (model right 38, Official right 39).
- XGBoost v3 (Huber) (xgb_v3_huber): all pool-line games 126-114 on 240 (live 21-18, backfill 105-96); on the 187 games the Official pick was graded on 101-86, took the other side 88 times (model right 44, Official right 44).
- Ridge v3 + XGBoost v3 blend (blend_rx3): all pool-line games 125-115 on 240 (live 20-19, backfill 105-96); on the 187 games the Official pick was graded on 99-88, took the other side 74 times (model right 36, Official right 38).
- Ridge v3 + 3 XGBoost variants (c5): all pool-line games 126-114 on 240 (live 21-18, backfill 105-96); on the 187 games the Official pick was graded on 100-87, took the other side 81 times (model right 40, Official right 41).
- Ridge v3 + listed starter (ridge_v3_qb): all pool-line games 130-110 on 240 (live 6-7, backfill 124-103); on the 187 games the Official pick was graded on 101-86, took the other side 78 times (model right 39, Official right 39).

Frozen-line models (tracked comparisons, never used to pick; built 2026-12-31 for the Tuesday pool line, added because each won over 55% of 1,515 backtest games). They were chosen after weeks 1-16 were played, so those weeks (backfill) flatter them; only live rows (written before lock) are a fair test. None was shown to beat following the line move.
- Path: how the line moved (fl_path): all pool-line games 135-105 on 240 (live 0-0, backfill 135-105); on the 187 games the Official pick was graded on 105-82, took the other side 30 times (model right 17, Official right 13).
- Fair: late spread and its price (fl_fair): all pool-line games 136-104 on 240 (live 0-0, backfill 136-104); on the 187 games the Official pick was graded on 105-82, took the other side 24 times (model right 14, Official right 10).
- Logit: Fair + small adjustments (fl_logit): all pool-line games 133-107 on 240 (live 0-0, backfill 133-107); on the 187 games the Official pick was graded on 106-81, took the other side 29 times (model right 17, Official right 12).
- Fair+C: Fair + team strength (fl_fair_c): all pool-line games 139-101 on 240 (live 0-0, backfill 139-101); on the 187 games the Official pick was graded on 112-75, took the other side 35 times (model right 23, Official right 12).
- TabPFN: pretrained table model (fl_tabpfn): all pool-line games 136-104 on 240 (live 0-0, backfill 136-104); on the 187 games the Official pick was graded on 106-81, took the other side 29 times (model right 17, Official right 12).

Grading integrity: each game is graded once. 186 graded on the pool line stored in its prediction at pick time; 1 had no pool line at pick time and use the line recorded afterwards.

| Season | Week | Game | Pick | League line (home) | Score (away-home) | Result | Shadow pick |
|---|---|---|---|---|---|---|---|
| 2026 | 3 | 2026_03_LAC_BUF | LAC | -7.5 | 16-24 | L | LAC L |
| 2026 | 3 | 2026_03_CAR_CLE | CLE | +2.5 | 18-21 | W | CAR L |
| 2026 | 3 | 2026_03_NYJ_DET | NYJ | -6.5 | 24-31 | L | NYJ L |
| 2026 | 3 | 2026_03_HOU_IND | IND | +2.5 | 17-19 | W | IND W |
| 2026 | 3 | 2026_03_NE_JAX | JAX | -2.5 | 6-35 | W | JAX W |
| 2026 | 3 | 2026_03_KC_MIA | MIA | +11.5 | 24-10 | L | MIA L |
| 2026 | 3 | 2026_03_TEN_NYG | TEN | -3.5 | 7-12 | L | TEN L |
| 2026 | 3 | 2026_03_CIN_PIT | PIT | +3.5 | 27-30 | W | PIT W |
| 2026 | 3 | 2026_03_SEA_WAS | SEA | +7.5 | 31-33 | L | WAS W |
| 2026 | 3 | 2026_03_ARI_SF | ARI | -8.5 | 30-36 | W | ARI W |
| 2026 | 3 | 2026_03_MIN_TB | MIN | +1.5 | 23-16 | W | MIN W |
| 2026 | 3 | 2026_03_BAL_DAL | BAL | +2.5 | 34-31 | W | BAL W |
| 2026 | 3 | 2026_03_LV_NO | LV | -3.5 | 35-27 | W | LV W |
| 2026 | 3 | 2026_03_LA_DEN | DEN | +2.5 | 26-30 | W | DEN W |
| 2026 | 3 | 2026_03_PHI_CHI | PHI | +3.5 | 7-27 | L | CHI W |
| 2026 | 4 | 2026_04_PIT_CLE | PIT | +2.5 | 24-27 | L | PIT L |
| 2026 | 4 | 2026_04_IND_WAS | IND | +3.5 | 30-13 | W | IND W |
| 2026 | 4 | 2026_04_TEN_BAL | TEN | -11.5 | 18-24 | W | TEN W |
| 2026 | 4 | 2026_04_NE_BUF | BUF | -6.5 | 29-26 | L | NE W |
| 2026 | 4 | 2026_04_NYJ_CHI | NYJ | -3.5 | 12-23 | L | NYJ L |
| 2026 | 4 | 2026_04_JAX_CIN | JAX | -2.5 | 22-17 | W | CIN L |
| 2026 | 4 | 2026_04_DAL_HOU | HOU | -2.5 | 34-30 | L | HOU L |
| 2026 | 4 | 2026_04_ARI_NYG | ARI | +0.5 | 24-36 | L | ARI L |
| 2026 | 4 | 2026_04_LA_PHI | LA | +2.5 | 24-20 | W | LA W |
| 2026 | 4 | 2026_04_GB_TB | TB | +3.5 | 17-14 | W | TB W |
| 2026 | 4 | 2026_04_MIA_MIN | MIA | -11.5 | 10-15 | W | MIA W |
| 2026 | 4 | 2026_04_KC_LV | KC | +4.5 | 30-27 | L | LV W |
| 2026 | 4 | 2026_04_LAC_SEA | LAC | -7.5 | 23-30 | W | LAC W |
| 2026 | 4 | 2026_04_DEN_SF | SF | -2.5 | 14-24 | W | SF W |
| 2026 | 4 | 2026_04_DET_CAR | DET | +3.5 | 26-32 | L | CAR W |
| 2026 | 5 | 2026_05_TB_DAL | DAL | -8.5 | 24-16 | L | TB W |
| 2026 | 5 | 2026_05_PHI_JAX | JAX | -6.5 | 17-19 | L | JAX L |
| 2026 | 5 | 2026_05_CHI_GB | GB | +2.5 | 7-31 | W | GB W |
| 2026 | 5 | 2026_05_CIN_MIA | MIA | +7.5 | 31-24 | W | MIA W |
| 2026 | 5 | 2026_05_LV_NE | LV | -3.5 | 17-45 | L | LV L |
| 2026 | 5 | 2026_05_MIN_NO | MIN | +1.5 | 23-13 | W | MIN W |
| 2026 | 5 | 2026_05_CLE_NYJ | CLE | -2.5 | 12-17 | L | NYJ W |
| 2026 | 5 | 2026_05_IND_PIT | PIT | -2.5 | 22-34 | W | PIT W |
| 2026 | 5 | 2026_05_HOU_TEN | TEN | +7.5 | 26-3 | L | TEN L |
| 2026 | 5 | 2026_05_NYG_WAS | NYG | -3.5 | 27-27 | W | NYG W |
| 2026 | 5 | 2026_05_BUF_LA | LA | -2.5 | 37-34 | L | LA L |
| 2026 | 6 | 2026_06_SEA_DEN | SEA | +2.5 | 14-17 | L | SEA L |
| 2026 | 6 | 2026_06_HOU_JAX | HOU | -2.5 | 34-31 | W | JAX L |
| 2026 | 6 | 2026_06_CHI_ATL | CHI | +3.5 | 31-23 | W |   |
| 2026 | 6 | 2026_06_BAL_CLE | BAL | +4.5 | 10-13 | L |   |
| 2026 | 6 | 2026_06_TEN_IND | TEN | -6.5 | 26-20 | W |   |
| 2026 | 6 | 2026_06_NYJ_NE | NYJ | -7.5 | 19-26 | W |   |
| 2026 | 6 | 2026_06_NO_NYG | NO | -1.5 | 34-27 | W |   |
| 2026 | 6 | 2026_06_CAR_PHI | CAR | -1.5 | 25-14 | W |   |
| 2026 | 6 | 2026_06_PIT_TB | PIT | +2.5 | 26-19 | W |   |
| 2026 | 6 | 2026_06_LAC_KC | LAC | -8.5 | 6-22 | L |   |
| 2026 | 6 | 2026_06_BUF_LV | BUF | +5.5 | 33-30 | L |   |
| 2026 | 6 | 2026_06_DAL_GB | DAL | -1.5 | 13-23 | L | DAL L |
| 2026 | 6 | 2026_06_WAS_SF | WAS | -7.5 | 17-23 | W | WAS W |
| 2026 | 7 | 2026_07_NE_CHI | NE | -3.5 | 24-30 | L | NE L |
| 2026 | 7 | 2026_07_SF_ATL | ATL | +3.5 | 20-29 | W | ATL W |
| 2026 | 7 | 2026_07_CIN_BAL | CIN | -2.5 | 35-13 | W | CIN W |
| 2026 | 7 | 2026_07_TB_CAR | TB | -3.5 | 43-13 | W | TB W |
| 2026 | 7 | 2026_07_NYG_HOU | HOU | -9.5 | 27-21 | L | NYG W |
| 2026 | 7 | 2026_07_IND_MIN | MIN | -6.5 | 10-16 | L | IND W |
| 2026 | 7 | 2026_07_MIA_NYJ | MIA | -4.5 | 28-25 | W | MIA W |
| 2026 | 7 | 2026_07_CLE_TEN | CLE | +1.5 | 27-24 | W | CLE W |
| 2026 | 7 | 2026_07_DEN_ARI | DEN | +4.5 | 30-16 | W | ARI L |
| 2026 | 7 | 2026_07_KC_SEA | SEA | -2.5 | 3-20 | W | SEA W |
| 2026 | 7 | 2026_07_DAL_PHI | PHI | +4.5 | 38-21 | L | PHI L |
| 2026 | 8 | 2026_08_CAR_GB | CAR | -3.5 | 19-27 | L | CAR L |
| 2026 | 8 | 2026_08_BAL_BUF | BAL | -4.5 | 10-36 | L | BAL L |
| 2026 | 8 | 2026_08_TEN_CIN | CIN | -10.5 | 36-43 | L | CIN L |
| 2026 | 8 | 2026_08_ARI_DAL | DAL | -6.5 | 33-30 | L | ARI W |
| 2026 | 8 | 2026_08_MIN_DET | MIN | -3.5 | 15-19 | L | MIN L |
| 2026 | 8 | 2026_08_IND_JAX | JAX | -7.5 | 7-42 | W | JAX W |
| 2026 | 8 | 2026_08_LV_NYJ | NYJ | -0.5 | 38-33 | L | NYJ L |
| 2026 | 8 | 2026_08_CLE_PIT | CLE | -3.5 | 6-27 | L | CLE L |
| 2026 | 8 | 2026_08_ATL_TB | TB | -1.5 | 0-16 | W | TB W |
| 2026 | 8 | 2026_08_LAC_LA | LAC | -6.5 | 9-24 | L | LAC L |
| 2026 | 8 | 2026_08_KC_DEN | DEN | +1.5 | 24-28 | W | DEN W |
| 2026 | 8 | 2026_08_NE_MIA | MIA | +7.5 | 24-19 | W | MIA W |
| 2026 | 8 | 2026_08_PHI_WAS | WAS | -3.5 | 10-27 | W | WAS W |
| 2026 | 8 | 2026_08_CHI_SEA | CHI | -3.5 | 34-17 | W | CHI W |
| 2026 | 9 | 2026_09_JAX_BAL | BAL | +9.5 | 33-10 | L | BAL L |
| 2026 | 9 | 2026_09_CIN_ATL | CIN | +3.5 | 34-17 | W | ATL L |
| 2026 | 9 | 2026_09_DEN_CAR | DEN | +2.5 | 26-21 | W | DEN W |
| 2026 | 9 | 2026_09_DAL_IND | IND | +6.5 | 27-23 | W | IND W |
| 2026 | 9 | 2026_09_NYJ_KC | NYJ | -9.5 | 12-35 | L | NYJ L |
| 2026 | 9 | 2026_09_DET_MIA | MIA | +7.5 | 19-9 | L | MIA L |
| 2026 | 9 | 2026_09_CLE_NO | NO | -2.5 | 22-23 | L | NO L |
| 2026 | 9 | 2026_09_NYG_PHI | PHI | +3.5 | 19-11 | L | PHI L |
| 2026 | 9 | 2026_09_LA_WAS | WAS | +5.5 | 20-13 | L | WAS L |
| 2026 | 9 | 2026_09_HOU_LAC | HOU | +4.5 | 44-22 | W | LAC L |
| 2026 | 9 | 2026_09_LV_SF | LV | -9.5 | 17-38 | L | LV L |
| 2026 | 9 | 2026_09_GB_NE | NE | -2.5 | 45-27 | L | NE L |
| 2026 | 9 | 2026_09_ARI_SEA | ARI | -10.5 | 3-17 | L | ARI L |
| 2026 | 9 | 2026_09_TB_CHI | TB | -6.5 | 24-27 | W | TB W |
| 2026 | 9 | 2026_09_BUF_MIN | MIN | +3.5 | 23-6 | L | MIN L |
| 2026 | 10 | 2026_10_WAS_NYG | WAS | -2.5 | 24-21 | W | WAS W |
| 2026 | 10 | 2026_10_NE_DET | NE | -3.5 | 10-35 | L | NE L |
| 2026 | 10 | 2026_10_KC_ATL | KC | +3.5 | 35-13 | W | ATL L |
| 2026 | 10 | 2026_10_HOU_CLE | CLE | +4.5 | 24-27 | W | CLE W |
| 2026 | 10 | 2026_10_MIN_GB | MIN | -5.5 | 30-10 | W | MIN W |
| 2026 | 10 | 2026_10_MIA_IND | IND | -2.5 | 22-24 | L | IND L |
| 2026 | 10 | 2026_10_CAR_NO | CAR | -1.5 | 20-17 | W | NO L |
| 2026 | 10 | 2026_10_BUF_NYJ | BUF | +8.5 | 31-12 | W | NYJ L |
| 2026 | 10 | 2026_10_JAX_TEN | JAX | +10.5 | 40-23 | W | TEN L |
| 2026 | 10 | 2026_10_PIT_CIN | PIT | -3.5 | 18-38 | L | PIT L |
| 2026 | 10 | 2026_10_LAC_BAL | LAC | -5.5 | 23-20 | W | LAC W |
| 2026 | 11 | 2026_11_IND_HOU | HOU | -12.5 | 3-26 | W | IND L |
| 2026 | 11 | 2026_11_MIA_BUF | BUF | -16.5 | 9-26 | W | BUF W |
| 2026 | 11 | 2026_11_BAL_CAR | BAL | -3.5 | 33-35 | W | BAL W |
| 2026 | 11 | 2026_11_NO_CHI | NO | -12.5 | 13-21 | W | NO W |
| 2026 | 11 | 2026_11_TEN_DAL | TEN | -8.5 | 30-51 | L | TEN L |
| 2026 | 11 | 2026_11_TB_DET | TB | -6.5 | 21-31 | L | TB L |
| 2026 | 11 | 2026_11_ARI_KC | ARI | -15.5 | 7-34 | L | ARI L |
| 2026 | 11 | 2026_11_JAX_NYG | NYG | +6.5 | 18-23 | W | NYG W |
| 2026 | 11 | 2026_11_NYJ_LAC | NYJ | -3.5 | 27-24 | W | NYJ W |
| 2026 | 11 | 2026_11_LV_DEN | DEN | -10.5 | 24-38 | W | LV L |
| 2026 | 11 | 2026_11_MIN_SF | MIN | -3.5 | 10-35 | L | MIN L |
| 2026 | 11 | 2026_11_CIN_WAS | WAS | +7.5 | 20-22 | W | WAS W |
| 2026 | 12 | 2026_12_PHI_DAL | DAL | -8.5 | 39-38 | L | DAL L |
| 2026 | 12 | 2026_12_KC_BUF | BUF | -2.5 | 10-13 | W | BUF W |
| 2026 | 12 | 2026_12_DEN_PIT | DEN | +2.5 | 5-27 | L | DEN L |
| 2026 | 12 | 2026_12_NO_CIN | NO | -10.5 | 9-19 | W | NO W |
| 2026 | 12 | 2026_12_BAL_HOU | BAL | -6.5 | 23-26 | W | BAL W |
| 2026 | 12 | 2026_12_NYG_IND | IND | +6.5 | 34-30 | W | IND W |
| 2026 | 12 | 2026_12_TEN_JAX | TEN | -14.5 | 20-37 | L | TEN L |
| 2026 | 12 | 2026_12_NYJ_MIA | NYJ | +3.5 | 23-12 | W | NYJ W |
| 2026 | 12 | 2026_12_ATL_MIN | ATL | -6.5 | 14-28 | L | ATL L |
| 2026 | 12 | 2026_12_NE_LAC | NE | -1.5 | 35-10 | W | NE W |
| 2026 | 12 | 2026_12_WAS_ARI | ARI | +7.5 | 27-17 | L | ARI L |
| 2026 | 12 | 2026_12_SEA_SF | SEA | -3.5 | 17-20 | W | SEA W |
| 2026 | 12 | 2026_12_LV_CLE | CLE | -4.5 | 16-13 | L | CLE L |
| 2026 | 12 | 2026_12_CAR_TB | TB | -2.5 | 38-20 | L | TB L |
| 2026 | 13 | 2026_13_KC_LA | LA | +2.5 | 17-10 | L | LA L |
| 2026 | 13 | 2026_13_DET_ATL | DET | +5.5 | 20-12 | W | DET W |
| 2026 | 13 | 2026_13_JAX_CHI | JAX | -3.5 | 9-27 | L | JAX L |
| 2026 | 13 | 2026_13_CIN_CLE | CLE | +7.5 | 10-27 | W | CLE W |
| 2026 | 13 | 2026_13_GB_NO | NO | +6.5 | 33-20 | L | NO L |
| 2026 | 13 | 2026_13_SF_NYG | SF | +5.5 | 33-23 | W | SF W |
| 2026 | 13 | 2026_13_LAC_TB | LAC | -7.5 | 12-20 | L | LAC L |
| 2026 | 13 | 2026_13_WAS_TEN | TEN | +5.5 | 20-27 | W | TEN W |
| 2026 | 13 | 2026_13_PHI_ARI | ARI | +5.5 | 38-39 | W | ARI W |
| 2026 | 13 | 2026_13_MIA_DEN | DEN | -14.5 | 10-41 | W | DEN W |
| 2026 | 13 | 2026_13_CAR_MIN | MIN | -6.5 | 17-30 | W | CAR L |
| 2026 | 13 | 2026_13_BUF_NE | NE | +9.5 | 24-26 | W | NE W |
| 2026 | 13 | 2026_13_HOU_PIT | HOU | +2.5 | 10-13 | L | HOU L |
| 2026 | 13 | 2026_13_DAL_SEA | DAL | -6.5 | 10-36 | L | DAL L |
| 2026 | 14 | 2026_14_MIN_NE | NE | +5.5 | 10-9 | W | NE W |
| 2026 | 14 | 2026_14_TB_BAL | TB | -2.5 | 33-32 | W | BAL L |
| 2026 | 14 | 2026_14_NO_CAR | CAR | -5.5 | 35-52 | W | NO L |
| 2026 | 14 | 2026_14_ATL_CLE | ATL | -4.5 | 13-27 | L | ATL L |
| 2026 | 14 | 2026_14_TEN_DET | DET | -8.5 | 24-31 | L | TEN W |
| 2026 | 14 | 2026_14_CHI_MIA | MIA | +17.5 | 29-23 | W | MIA W |
| 2026 | 14 | 2026_14_DEN_NYJ | NYJ | +3.5 | 24-22 | W | NYJ W |
| 2026 | 14 | 2026_14_IND_PHI | IND | -3.5 | 27-0 | W | IND W |
| 2026 | 14 | 2026_14_HOU_WAS | HOU | +2.5 | 19-22 | L | HOU L |
| 2026 | 14 | 2026_14_KC_CIN | KC | +2.5 | 20-30 | L | KC L |
| 2026 | 14 | 2026_14_LAC_LV | LAC | -3.5 | 41-18 | W | LAC W |
| 2026 | 14 | 2026_14_NYG_SEA | SEA | -6.5 | 10-38 | W | SEA W |
| 2026 | 14 | 2026_14_LA_SF | LA | -5.5 | 12-27 | L | LA L |
| 2026 | 14 | 2026_14_BUF_GB | BUF | +2.5 | 40-37 | W | BUF W |
| 2026 | 14 | 2026_14_PIT_JAX | PIT | -6.5 | 9-27 | L | PIT L |
| 2026 | 15 | 2026_15_SF_LAC | LAC | +10.5 | 31-21 | W | LAC W |
| 2026 | 15 | 2026_15_CIN_CAR | CIN | +3.5 | 20-45 | L | CAR W |
| 2026 | 15 | 2026_15_MIA_GB | MIA | -13.5 | 7-28 | L | MIA L |
| 2026 | 15 | 2026_15_JAX_HOU | HOU | -3.5 | 16-10 | L | JAX W |
| 2026 | 15 | 2026_15_CLE_NYG | CLE | -2.5 | 13-21 | L | NYG W |
| 2026 | 15 | 2026_15_BAL_PIT | BAL | -2.5 | 13-13 | W | PIT L |
| 2026 | 15 | 2026_15_NO_TB | TB | -6.5 | 32-20 | L | NO W |
| 2026 | 15 | 2026_15_IND_TEN | IND | -1.5 | 14-20 | L | TEN W |
| 2026 | 15 | 2026_15_ATL_WAS | ATL | -5.5 | 22-21 | W | ATL W |
| 2026 | 15 | 2026_15_NYJ_ARI | NYJ | +3.5 | 35-14 | W | NYJ W |
| 2026 | 15 | 2026_15_DET_MIN | MIN | -3.5 | 27-24 | L | DET W |
| 2026 | 15 | 2026_15_NE_KC | NE | -10.5 | 23-20 | W | NE W |
| 2026 | 16 | 2026_16_HOU_PHI | HOU | +6.5 | 17-13 | L | PHI W |
| 2026 | 16 | 2026_16_BUF_DEN | DEN | +3.5 | 24-20 | L | DEN L |
| 2026 | 16 | 2026_16_LA_SEA | SEA | -3.5 | 13-20 | W | LA L |
| 2026 | 16 | 2026_16_CIN_IND | CIN | +7.5 | 41-23 | W | CIN W |
| 2026 | 16 | 2026_16_WAS_MIN | MIN | -6.5 | 17-10 | L | WAS W |
| 2026 | 16 | 2026_16_TB_ATL | TB | +2.5 | 26-9 | W | TB W |
| 2026 | 16 | 2026_16_CLE_BAL | BAL | -2.5 | 20-23 | W | BAL W |
| 2026 | 16 | 2026_16_LAC_MIA | LAC | +4.5 | 22-20 | L | MIA W |
| 2026 | 16 | 2026_16_ARI_NO | NO | -6.5 | 16-41 | W | ARI L |
| 2026 | 16 | 2026_16_NE_NYJ | NYJ | -1.5 | 0-34 | W | NYJ W |
| 2026 | 16 | 2026_16_CAR_PIT | PIT | +3.5 | 16-6 | L | PIT L |
| 2026 | 16 | 2026_16_TEN_LV | TEN | -2.5 | 10-16 | L | LV W |
| 2026 | 16 | 2026_16_SF_KC | KC | +3.5 | 9-20 | W | KC W |
| 2026 | 16 | 2026_16_JAX_DAL | DAL | +4.5 | 30-24 | L | DAL L |
| 2026 | 16 | 2026_16_NYG_DET | DET | -6.5 | 10-17 | W | NYG L |
