"""Key-number with Ridge v3 filling its gaps (owner question 2026-12-31). Research only, never used to pick.

    python scripts/keynum_ridge_fill.py ridge <first season> <last season> <out.csv>   # walk-forward margins, slow part
    python scripts/keynum_ridge_fill.py score <ridge csv> [<ridge csv> ...]            # records, fast part

Rules fixed before any combined record was computed (not pre-registered: both models' own 2026 records were known):

* PRIMARY "no move": Key-number's pick, but Ridge v3's pick when the market line equals the pool line.
* Secondary: "small move" (Ridge when the move is 0.5 or less), "coin flip" (Ridge when Key-number's cover chance is
  within 2 points of 50%), "reverse" (Ridge's pick, but Key-number's when Ridge is within 1 point of the pool line).
* A combo can differ from its main model only where the two models disagree inside the gap, so the test is the
  W-L of the filler on those games, two-sided binomial against 50%.

2026: pool line; picks as on the season chart (live where recorded, otherwise backtest or rerun).
2015-2021: SBRO opening line as pool-line stand-in; 2022-2024: bet365 opening line (AusSportsBetting, not in git).
  Market = nflverse close. Key-number is fit on earlier seasons only; Ridge v3 is refit weekly, recorded weather.
2025 is not used (Ridge v3 never reads it). The past seasons were used before for key-number ideas: not a clean test.
"""
from __future__ import annotations

import csv
import json
import os
import sys

import numpy as np
import pandas as pd

MODEL = os.environ.get("RIDGE", "ridge_v3")      # RIDGE=ridge_v2 reruns everything with Ridge v2 (owner request)
RULES = ("no move", "small move", "coin flip", "reverse")


def ridge(first: int, last: int, out: str) -> None:
    from engine.hawk import games as G
    from engine.hawk.models import EXTERNAL_COLUMNS, RidgeModel, WeatherRidge
    from engine.hawk.walkforward import run_walkforward
    games = G.load_games()
    games = games[(games.season <= last) & games.home_score.notna()].reset_index(drop=True)
    p = run_walkforward(games, [RidgeModel("ridge_v2", EXTERNAL_COLUMNS) if MODEL == "ridge_v2" else WeatherRidge()], list(range(first, last + 1)))
    p[["game_id", "season", "week", "pred_margin"]].to_csv(out, index=False)


def past(files: list[str]) -> pd.DataFrame:
    import polars as pl

    from engine.backtest import gap2022
    from engine.backtest import total as T
    from engine.models.margin_dist import MarginDist
    df, sched = T.load()
    reg = sched.filter(pl.col("game_type") == "REG")
    m = gap2022.match(gap2022.load_xlsx(), reg.filter(pl.col("season").is_between(2022, 2024))).select("game_id", "b_open")
    d = df.join(m, on="game_id", how="left").to_pandas()
    d["line"] = np.where(d.season <= 2021, d.open, d.b_open).astype(float)
    d["market"] = d.close
    r = pd.concat([pd.read_csv(f) for f in files])[["game_id", "week", "pred_margin"]].drop_duplicates("game_id")
    x = d[d.line.notna()].merge(r, on="game_id")
    x = x[x.margin != -x.line].reset_index(drop=True)
    x["p"] = np.nan
    for s in x.season.unique():
        tr = df.filter(pl.col("season") < int(s))
        md = MarginDist("keynum").fit(tr["close"].to_numpy(), tr["margin"].to_numpy())
        k = x.season == s
        over, push = md.sf(-x.line[k], x.market[k]), 0.0
        at_least = md.sf(-x.line[k] - 0.5, x.market[k])          # whole-number line: P(cover) given no push
        push = np.where(x.line[k] % 1 == 0, at_least - over, 0.0)
        x.loc[k, "p"] = over / (1 - push)
    x["kn"], x["rg"] = x.p > 0.5, x.pred_margin > -x.line
    x["cover"] = x.margin > -x.line
    x["kn_live"] = x["rg_live"] = False
    return x


def pool2026() -> pd.DataFrame:
    import polars as pl

    from engine import config
    from engine.backtest import total as T
    from engine.data import nflverse, store
    from engine.models.margin_dist import MarginDist
    from engine.picks import curve, final, imported_models, live
    sched = nflverse.regular_season_schedule(save=False)[0]
    cur, _ = imported_models.load()
    preds = {p["game_id"]: p for p in store.read_rows(final.predictions_path()) if not p.get("supersedes")}
    fl, bt = curve.fill(2026), curve._backtest(2026)
    hyp = {r["game_id"]: r for r in csv.DictReader(open(config.ROOT / "data/hypothetical/missed_picks_2026-10-20.csv"))}
    from engine.data import league_lines
    lines = {r["game_id"]: float(r["spread"]) for r in league_lines.load()}
    tr = T.load()[0].filter(pl.col("season") < 2026)
    md = MarginDist("keynum").fit(tr["close"].to_numpy(), tr["margin"].to_numpy())
    rows = []
    for g in sched.filter(pl.col("season") == 2026, pl.col("result").is_not_null()).iter_rows(named=True):
        gid = g["game_id"]
        if gid not in lines or (gid, MODEL) not in cur:
            continue
        line, margin = lines[gid], g["home_score"] - g["away_score"]
        if margin == -line:
            continue
        p, f, b = preds.get(gid) or {}, fl.get(gid) or {}, bt.get(gid) or {}
        kn = p.get("shadow_pick_keynum") or b.get("keynum") or f.get("keynum")
        mkt = p.get("market_at_lock") if p.get("shadow_pick_keynum") else None
        mkt = mkt or b.get("market", None)
        if mkt is None:
            mkt = (f.get("market") or {}).get("spread") if isinstance(f.get("market"), dict) else None
        if mkt is None and gid in hyp:
            mkt = hyp[gid]["pinnacle_home_spread"]
        r = cur[(gid, MODEL)]
        ph = p.get("shadow_p_home_keynum") or (None if mkt in (None, "") else md.cover_probs(float(mkt), line)[0])
        rows.append({"game_id": gid, "season": 2026, "week": g["week"], "line": line, "market": mkt, "p": ph,
                     "margin": margin, "kn": None if kn is None else kn == g["home_team"],
                     "pred_margin": r["margin"], "rg": r["margin"] > -line, "cover": margin > -line,
                     "kn_live": bool(p.get("shadow_pick_keynum")), "rg_live": r["kind"] == "live"})
    x = pd.DataFrame(rows)
    x[["market", "p"]] = x[["market", "p"]].apply(pd.to_numeric)
    return x


def combos(x: pd.DataFrame) -> pd.DataFrame:
    x = x.copy()
    x["move"] = (x.market - x.line).abs()
    gap = {"no move": x.move == 0, "small move": x.move <= 0.5, "coin flip": (x.p - 0.5).abs() < 0.02,
           "reverse": (x.pred_margin + x.line).abs() < 1}
    for k in RULES:
        main, fill = (x.rg, x.kn) if k == "reverse" else (x.kn, x.rg)
        x[k], x["gap " + k] = np.where(gap[k], fill, main).astype(bool), gap[k]
    return x


def wl(pick, cover) -> str:
    w = int((pick == cover).sum())
    return f"{w}-{len(cover) - w} ({w / max(1, len(cover)):.1%})"


def report(x: pd.DataFrame, name: str) -> dict:
    from scipy.stats import binomtest
    x = x.assign(kn=x.kn.astype(bool), rg=x.rg.astype(bool))
    print(f"\n== {name}: {len(x)} games; Key-number {wl(x.kn, x.cover)}, {MODEL} {wl(x.rg, x.cover)}")
    same = x[x.kn == x.rg]
    diff = x[x.kn != x.rg]
    print(f"   same side {len(same)} games {wl(same.kn, same.cover)}; opposite {len(diff)}: Key-number {wl(diff.kn, diff.cover)}")
    out = {}
    for k in RULES:
        g = x[x["gap " + k]]
        main, fill = (g.rg, g.kn) if k == "reverse" else (g.kn, g.rg)
        d = main != fill
        w, n = int((fill[d] == g.cover[d]).sum()), int(d.sum())
        pv = binomtest(w, n).pvalue if n else 1.0
        print(f"   {k:10s} combo {wl(x[k], x.cover)}; gap {len(g)} games: main {wl(main, g.cover)}, filler {wl(fill, g.cover)}; "
              f"differ {n}, filler {w}-{n - w} (p={pv:.2f})")
        out[k] = {"combo": wl(x[k], x.cover), "gap_games": len(g), "differ": n, "filler_w": w, "p": round(pv, 3)}
    return out


def main(a: list[str]) -> int:
    if a[0] == "ridge":
        ridge(int(a[1]), int(a[2]), a[3])
        return 0
    n = pool2026()
    print("2026 rows", len(n), "| no Key-number pick:", int(n.kn.isna().sum()), "| no market line:", int(n.market.isna().sum()))
    n = combos(n[n.kn.notna()])
    res = {"2026": report(n, "2026 pool line, all games on the chart"),
           "2026 kn live": report(n[n.kn_live], "2026, Key-number live picks only"),
           "2026 both live": report(n[n.kn_live & n.rg_live], "2026, both picks live"),
           "2026 kn missing live": report(n[~n.kn_live], "2026, games with no live Key-number pick")}
    if a[1:]:
        x = combos(past(a[1:]))
        half = x[x.line % 1 == 0.5]
        for lab, lo, hi in (("2015-2021 SBRO open", 2015, 2021), ("2022-2024 bet365 open", 2022, 2024), ("2015-2024", 2015, 2024)):
            res[lab] = report(x[x.season.between(lo, hi)], lab)
            res[lab + " half"] = report(half[half.season.between(lo, hi)], lab + ", half-point lines only")
        print("\nPrimary by season (filler W-L on differing no-move games):")
        d = x[x["gap no move"] & (x.kn != x.rg)]
        print("  ", ", ".join(f"{s} {int((g.rg == g.cover).sum())}-{int((g.rg != g.cover).sum())}" for s, g in d.groupby("season")))
    print(json.dumps(res)[:0])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
