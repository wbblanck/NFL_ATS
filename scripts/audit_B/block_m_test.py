"""Block M test (docs/block_m_preregistration.md): run ONCE, after the 2026 regular season is complete.

Primary statistic: slope b of r = margin + lock_spread on m = lock_spread - open_spread (Pinnacle,
OddsPapi history, home-spread points, negative = home favored), OLS with HC1 robust standard error,
two-sided z test at 0.05, over 2026 regular-season games that have both lines.
Refuses to run until every 2026 regular-season game has a result, so it cannot be peeked at early.
Usage: python scripts/audit_B/block_m_test.py --final [--out PATH]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HIST = ROOT / "data" / "lines" / "oddspapi_pinnacle_history.csv"
MIN_GAMES = 256
USEFUL_SHIFT = 0.86          # points; same bar as the development-tier test


def slope_test(m: np.ndarray, r: np.ndarray) -> dict:
    """OLS r = a + b*m with HC1 robust SE for b; two-sided normal p; useful-effect power note."""
    m, r = np.asarray(m, float), np.asarray(r, float)
    n = len(m)
    X = np.column_stack([np.ones(n), m])
    beta = np.linalg.lstsq(X, r, rcond=None)[0]
    e = r - X @ beta
    xtx_inv = np.linalg.inv(X.T @ X)
    meat = (X * e[:, None] ** 2).T @ X
    cov = xtx_inv @ meat @ xtx_inv * n / (n - 2)
    se = math.sqrt(cov[1, 1])
    z = beta[1] / se
    p = math.erfc(abs(z) / math.sqrt(2))
    sd_m = float(np.std(m, ddof=1))
    return {"n": n, "b": float(beta[1]), "se": se, "z": float(z), "p_two_sided": p,
            "ci95": (float(beta[1] - 1.96 * se), float(beta[1] + 1.96 * se)),
            "sd_move": sd_m, "shift_per_sd": float(beta[1] * sd_m), "shift_se": se * sd_m,
            "rules_out_useful": bool(abs(beta[1]) * sd_m + 1.645 * se * sd_m < USEFUL_SHIFT)
            if abs(z) < 1.96 else False}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", action="store_true", help="required: confirms this is the one registered run")
    ap.add_argument("--out", default=str(ROOT / "docs" / "block_m_report.md"))
    a = ap.parse_args()
    if not a.final:
        print("Pass --final to run the registered test (once, after the regular season).")
        return 1
    import csv

    sys.path.insert(0, str(ROOT / "src"))
    import polars as pl

    from engine.backtest.alt_markets import schedule
    sched, _ = schedule()
    s26 = sched.filter(pl.col("season") == 2026, pl.col("game_type") == "REG")
    pending = s26.filter(pl.col("result").is_null()).height
    if pending:
        print(f"Not final: {pending} 2026 regular-season games have no result yet. No test run.")
        return 1
    res = {(r["home_team"], r["away_team"]): r["result"]
           for r in s26.select("home_team", "away_team", "result").to_dicts()}
    from engine.teams import to_canonical
    res = {(to_canonical(h), to_canonical(w)): v for (h, w), v in res.items()}
    rows = list(csv.DictReader(open(HIST, newline="")))
    m, r, miss = [], [], 0
    for x in rows:
        k = (x["home_team"], x["away_team"])
        if k not in res or x["open_spread"] == "" or x["lock_spread"] == "":
            miss += 1
            continue
        lock, op = float(x["lock_spread"]), float(x["open_spread"])
        m.append(lock - op)
        r.append(res[k] + lock)
    if len(m) < MIN_GAMES:
        print(f"Only {len(m)} games with both lines and a result (need {MIN_GAMES}). No test run.")
        return 1
    t = slope_test(np.array(m), np.array(r))
    lines = ["# Block M report (registered test, run once)", "",
             f"Games used: {t['n']} (skipped for a missing line or result: {miss}).",
             f"Slope of margin residual on Pinnacle open-to-lock move: {t['b']:+.3f} points per point "
             f"(SE {t['se']:.3f}, 95% interval {t['ci95'][0]:+.2f} to {t['ci95'][1]:+.2f}).",
             f"z {t['z']:+.2f}, two-sided p {t['p_two_sided']:.3f}. One SD of move (+/-{t['sd_move']:.2f} points) "
             f"shifts the expected margin by {t['shift_per_sd']:+.2f} +/- {t['shift_se']:.2f} points.",
             f"Passes at 0.05: {'yes' if t['p_two_sided'] < 0.05 else 'no'}. "
             f"Rules out the 0.86-point useful shift at the 95% one-sided bound: "
             f"{'yes' if t['rules_out_useful'] else 'no'}."]
    Path(a.out).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
