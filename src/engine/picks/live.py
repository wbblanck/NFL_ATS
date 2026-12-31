"""Live grading of final predictions against the recorded league line (Phase 7 live plan).
No filtering; no skill claim before 256 graded games (docs/phase7_preregistration.md)."""
from __future__ import annotations

import datetime as dt
import math
import sys

import polars as pl

from engine import config
from engine.data import league_lines, store
from engine.picks import coverage, default_picks, final
from engine.picks.grading import Result, grade_league, is_half_point

MIN_GAMES_FOR_CLAIM = 256


def grade(sched: pl.DataFrame) -> dict:
    """Grade every final prediction and rewrite data/predictions/live_record.md. Returns the summary."""
    summary, rows = compute(sched)
    _write(rows, summary)
    return summary


def unique_predictions(preds: list[dict]) -> tuple[list[dict], list[dict]]:
    """One official prediction per game_id: the earliest created_at (file order breaks ties) is kept.
    Returns (kept, duplicates); a duplicate row is reported and never graded, so it cannot inflate W-L or the
    256-game count. Rows with `supersedes` set stay excluded, as everywhere else."""
    kept: dict[str, dict] = {}
    dups: list[dict] = []
    for p in sorted((p for p in preds if not p.get("supersedes")), key=lambda p: p.get("created_at") or ""):
        if p["game_id"] in kept:
            dups.append({"game_id": p["game_id"], "kept": kept[p["game_id"]]["prediction_id"],
                         "ignored": p["prediction_id"]})
        else:
            kept[p["game_id"]] = p
    return list(kept.values()), dups


def resolve_line(p: dict, lines) -> tuple[float | None, str, dict | None]:
    """The pool line to grade one prediction against, and where it came from.

    'frozen': the line stored in the prediction when it was made. Never replaced by a later edit of
    league_lines.csv; if the file now shows a different valid line, that is returned as a mismatch for the
    report, not used to grade.
    'file_after_pick': the prediction had no pool line (it was picked without one), so the line recorded
    afterwards is used, since that is what the pool graded.
    Returns (line, source, mismatch) with line None when the game cannot be graded (source says why)."""
    raw = (p.get("league_line") or "").strip()
    cur = lines.valid.get(p["game_id"])
    if raw:
        frozen = float(raw)
        if not is_half_point(frozen):
            return None, "frozen_line_invalid", None
        mm = None
        if cur is not None and float(cur["spread"]) != frozen:
            mm = {"game_id": p["game_id"], "frozen": frozen, "file": float(cur["spread"]), "file_line_id": cur["line_id"]}
        elif cur is None and lines.status(p["game_id"]) == league_lines.CONFLICTING:
            mm = {"game_id": p["game_id"], "frozen": frozen, "file": None, "file_line_id": "CONFLICT"}
        return frozen, "frozen", mm
    if cur is not None:
        return float(cur["spread"]), "file_after_pick", None
    return None, {league_lines.INVALID: "invalid_line", league_lines.CONFLICTING: "conflicting_lines"}.get(
        lines.status(p["game_id"]), "no_line"), None


def clv_points(pick: str, pool_line: float, ref_home_spread: float) -> float:
    """Closing-line value of one pick, in points, from the pick's side (docs/clv_preregistration.md).
    Both lines are home spreads (negative = home favored). A home pick gains when the pool line gives home more
    points than the reference line (pool - ref > 0); an away pick gains in the opposite case (ref - pool > 0).
    Descriptive only: it never changes a pick or a W-L grade."""
    sign = 1.0 if pick == "home" else -1.0
    return sign * (float(pool_line) - float(ref_home_spread))


def _clv_summary(rows: list[dict]) -> dict:
    """Mean closing-line value (vs the nflverse close) and lock-time line value (vs the Pinnacle or fallback market the
    pick used), over the graded rows that have the reference line."""
    out = {}
    for key, col in (("close", "clv_close"), ("lock", "clv_lock")):
        v = [r[col] for r in rows if r.get(col) is not None]
        n = len(v)
        mean = sum(v) / n if n else float("nan")
        sd = math.sqrt(sum((x - mean) ** 2 for x in v) / (n - 1)) if n > 1 else float("nan")
        out[key] = {"n": n, "mean": mean, "se": sd / math.sqrt(n) if n > 1 else float("nan"),
                    "positive": sum(x > 0 for x in v), "zero": sum(x == 0 for x in v)}
    return out


def compute(sched: pl.DataFrame) -> tuple[dict, list[dict]]:
    """The graded summary and one row per graded game, with no file written (the dashboard reads this)."""
    all_preds = store.read_rows(final.predictions_path())
    preds, dups = unique_predictions(all_preds)
    lines = league_lines.load_checked(sched)
    problems = lines.problems()
    for i in problems:
        print("LEAGUE LINE PROBLEM, row skipped:", league_lines.format_issue(i), file=sys.stderr)
    scores = {r["game_id"]: r for r in sched.filter(pl.col("result").is_not_null()).select(
        "game_id", "home_score", "away_score").to_dicts()}
    closes = {}
    if "spread_line" in sched.columns:
        closes = {r["game_id"]: -float(r["spread_line"]) for r in sched.filter(
            pl.col("result").is_not_null(), pl.col("spread_line").is_not_null()).select("game_id", "spread_line").to_dicts()}
    rows, pending, no_line = [], 0, 0
    ungradable: dict[str, list[str]] = {}
    mismatches, sources = [], {"frozen": 0, "file_after_pick": 0}
    for p in preds:
        g = scores.get(p["game_id"])
        if g is None:
            pending += 1
            continue
        line, src, mm = resolve_line(p, lines)
        if mm:
            mismatches.append(mm)
        if line is None:
            no_line += 1
            ungradable.setdefault(src, []).append(p["game_id"])
            continue
        sources[src] += 1
        res = grade_league(g["home_score"], g["away_score"], line)
        won = (p["pick"] == "home") == (res is Result.HOME_COVER)
        sh = p.get("shadow_pick_keynum") or ""
        home = p["home_team"]
        try:
            lock_mkt = float(p.get("market_at_lock"))
        except (TypeError, ValueError):
            lock_mkt = None
        clv_close = clv_points(p["pick"], line, closes[p["game_id"]]) if p["game_id"] in closes else None
        clv_lock = clv_points(p["pick"], line, lock_mkt) if lock_mkt is not None else None
        sh_won = None if not sh else ((sh == home) == (res is Result.HOME_COVER))
        rows.append({"season": p["season"], "week": p["week"], "game_id": p["game_id"], "pick": p["pick_team"],
                     "shadow_pick": sh, "shadow_result": "" if sh_won is None else ("W" if sh_won else "L"),
                     "league_line": line, "line_source": src, "score": f"{g['away_score']}-{g['home_score']}",
                     "result": "W" if won else "L", "late": "LATE_AFTER_LOCK" in (p["flags"] or ""),
                     "no_market": "NO_MARKET" in (p["flags"] or "").split(";"),
                     "clv_close": clv_close, "clv_lock": clv_lock, "class": coverage.classify(p)})
    w = sum(r["result"] == "W" for r in rows); n = len(rows)
    rate = w / n if n else float("nan")
    se = math.sqrt(rate * (1 - rate) / n) if n else float("nan")
    summary = {"W": w, "L": n - w, "N": n, "win_rate": rate, "se": se, "pending": pending,
               "ungradable_no_league_line": no_line,
               "ungradable_by_reason": ungradable,
               "duplicate_predictions": dups,
               "line_reconciliation": {"graded_on_frozen_line": sources["frozen"],
                                       "graded_on_line_recorded_after_pick": sources["file_after_pick"],
                                       "frozen_vs_file_mismatches": mismatches},
               "league_line_problems": [league_lines.format_issue(i) for i in problems],
               "late_picks": sum(r["late"] for r in rows),
               "claim_allowed": n >= MIN_GAMES_FOR_CLAIM}
    # Picks made with no market line at all are blind "always away" fallbacks (rule missing_input_fallback_away); the
    # headline record includes them, so the split is reported next to it (audit 2026-11-09, finding M1).
    nm = [r for r in rows if r["no_market"]]
    mk = [r for r in rows if not r["no_market"]]
    summary["by_market"] = {"no_market": {"W": sum(r["result"] == "W" for r in nm), "N": len(nm)},
                            "with_market": {"W": sum(r["result"] == "W" for r in mk), "N": len(mk)}}
    summary["clv"] = _clv_summary(rows)
    # One class per pick (engine.picks.coverage), so every subset record ties back to prediction ids; plus the
    # scheduled games whose lock passed with no pick at all (owner decision 2026-11-26, audit A).
    summary["by_class"] = {c: {"W": sum(r["result"] == "W" for r in rows if r["class"] == c),
                               "N": sum(r["class"] == c for r in rows)} for c in coverage.CLASSES if c not in (coverage.DEFAULT_PICK, coverage.MISSING_PICK)}
    summary["coverage"] = None
    if "kickoff_utc" in sched.columns:
        season = max((int(p["season"]) for p in preds), default=None)
        rep = coverage.report(sched, preds, dt.datetime.now(dt.timezone.utc), season=season, defaults=default_picks.latest())
        summary["coverage"] = {k: v for k, v in rep.items() if k != "rows"}   # rows: python -m engine coverage
    # Early picks that stood because the final run failed: graded apart, never in W/L/N above (owner decision 2026-12-22).
    summary["defaults"] = default_picks.grade(
        default_picks.standing({p["game_id"] for p in preds}, dt.datetime.now(dt.timezone.utc)), scores)
    dis = [r for r in rows if r["shadow_pick"] and r["shadow_pick"] != r["pick"]]
    summary["shadow_keynum"] = {"W": sum(r["shadow_result"] == "W" for r in rows if r["shadow_result"]),
                                "L": sum(r["shadow_result"] == "L" for r in rows if r["shadow_result"]),
                                "disagreements": len(dis),
                                "keynum_wins_in_disagreements": sum(r["shadow_result"] == "W" for r in dis)}
    # Projection models, graded per version. For proj-players-v3, rows whose game-status injury report was not
    # published at the run (INJ_STATUS_MISSING) are excluded from its score and counted separately (fixed in
    # docs/players_v3_report.md before any 2026 v3 result existed).
    projs: dict = {}
    for r in store.read_rows(final.projections_path()):
        projs.setdefault(r.get("model_version") or "proj-poisson-v1", {})[r["game_id"]] = r
    summary["projection_models"] = {}
    for version, by_game in sorted(projs.items()):
        w_ = l_ = flagged = 0
        for r in rows:
            pj = by_game.get(r["game_id"])
            if not pj or not pj.get("proj_pick"):
                continue
            if "INJ_STATUS_MISSING" in (pj.get("inputs") or ""):
                flagged += 1
                continue
            g = scores[r["game_id"]]
            res = grade_league(g["home_score"], g["away_score"], r["league_line"])
            won = (pj["proj_pick"] == pj["home_team"]) == (res is Result.HOME_COVER)
            w_ += won; l_ += (not won)
            r[f"proj_{version}"] = f"{pj['proj_pick']} {'W' if won else 'L'}"
        summary["projection_models"][version] = {"W": w_, "L": l_, "excluded_inj_status_missing": flagged}
    summary["projection_model"] = summary["projection_models"].get("proj-poisson-v1", {"W": 0, "L": 0})
    # Hybrid (tracked, docs/hybrid_tracking.md): live pick on 1+ pt moves, v1's pick otherwise.
    from engine.picks import hybrid
    by_pred = {p["game_id"]: p for p in preds}
    v1 = projs.get("proj-poisson-v1", {})
    hw = hl = h_only = l_only = 0
    for r in rows:
        p = by_pred[r["game_id"]]
        team, src = hybrid.pick(p["pick_team"], p.get("drift"), (v1.get(r["game_id"]) or {}).get("proj_pick"))
        g = scores[r["game_id"]]
        res = grade_league(g["home_score"], g["away_score"], r["league_line"])
        won = (team == p["home_team"]) == (res is Result.HOME_COVER)
        hw += won; hl += (not won)
        if team != r["pick"]:
            h_only += won; l_only += (not won)
        r["hybrid"] = f"{team} {'W' if won else 'L'}"
        r["hybrid_source"] = src
    summary["hybrid"] = {"W": hw, "L": hl, "differ": h_only + l_only, "hybrid_only": h_only, "live_only": l_only}
    # Market Hawk models (tracked, docs/imported_models_tracking.md): graded against the same pool lines, never used to pick.
    from engine.picks import imported_models as im
    try:                                  # comparison-only: a problem here must never block grading or the lock run
        kept, im_issues = im.load()
        locks = ({r["game_id"]: r["lock_utc"] for r in sched.select("game_id", "lock_utc").to_dicts() if r["lock_utc"] is not None}
                 if "lock_utc" in sched.columns else {})
        graded_official = {r["game_id"]: by_pred[r["game_id"]] for r in rows}
        summary["imported_models"] = im.grade(kept, graded_official, lines, scores, locks,
                                              lambda pred: resolve_line(pred, lines)[:2])
        summary["imported_models_issues"] = im.issue_lines(im_issues)
        summary["imported_models_games"] = im.per_game(kept, graded_official, lines, scores, locks,
                                                       lambda pred: resolve_line(pred, lines)[:2])
    except Exception as e:                # noqa: BLE001
        print("imported_models unavailable:", repr(e), file=sys.stderr)
        summary["imported_models"], summary["imported_models_issues"] = {}, [f"imported_models failed: {e!r}"]
        summary["imported_models_games"] = {}
    return summary, rows


def _integrity_note(s: dict) -> str:
    rec, dups, probs = s["line_reconciliation"], s["duplicate_predictions"], s["league_line_problems"]
    out = [f"\nGrading integrity: each game is graded once. {rec['graded_on_frozen_line']} graded on the pool line stored in "
           f"its prediction at pick time; {rec['graded_on_line_recorded_after_pick']} had no pool line at pick time and use "
           "the line recorded afterwards."]
    if rec["frozen_vs_file_mismatches"]:
        out.append("**LINE MISMATCH** (graded on the frozen line; league_lines.csv now differs): " + "; ".join(
            f"{m['game_id']} frozen {m['frozen']:+.1f}, file {m['file'] if m['file'] is None else format(m['file'], '+.1f')}"
            for m in rec["frozen_vs_file_mismatches"]) + ".")
    if dups:
        out.append("**DUPLICATE PREDICTIONS** (first row graded, the rest ignored): " + "; ".join(
            f"{d['game_id']}" for d in dups) + ".")
    if s["ungradable_by_reason"]:
        out.append("Ungradable by reason: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in s["ungradable_by_reason"].items()) + ".")
    if probs:
        out.append("**LEAGUE LINE PROBLEMS** (rows skipped): " + " | ".join(probs))
    return "\n".join(out)


def _clv_note(s) -> str:
    c = s.get("clv") or {}
    cl, lk = c.get("close"), c.get("lock")
    if not cl or not cl["n"]:
        return ""
    f = lambda x: format(x, "+.2f")
    out = (f"\nClosing-line value (docs/clv_preregistration.md), in points from the pick's side, positive means the "
           f"pool line was better than the reference: against the nflverse close, mean {f(cl['mean'])} ± {cl['se']:.2f} (SE) "
           f"over {cl['n']} graded games ({cl['positive']} positive, {cl['zero']} zero)")
    if lk and lk["n"]:
        out += (f"; against the lock-time market the pick used, mean {f(lk['mean'])} over {lk['n']} games "
                f"(equal to the size of the move, since the pick follows it)")
    return out + ". Descriptive: it does not change any pick or any win-loss grade."


def _market_split(s) -> str:
    bm = s.get("by_market") or {}
    nm, mk = bm.get("no_market"), bm.get("with_market")
    if not nm or not nm["N"]:
        return ""
    return (f"\nOf these, {nm['N']} were picked with no market line (blind fallback to the away team, flag NO_MARKET): "
            f"{nm['W']}-{nm['N'] - nm['W']}. The {mk['N']} picks made with a market line: {mk['W']}-{mk['N'] - mk['W']}.")


def _class_split(s) -> str:
    bc = s.get("by_class") or {}
    if not bc:
        return ""
    names = {"LIVE_MARKET": "live Pinnacle", "LIVE_MEDIAN": "live median", "STALE_MARKET": "stale market (picked more "
             "than 15 min before lock)", "LATE_PICK": "after lock", "BLIND_FALLBACK": "blind away fallback",
             "INVALID_INPUT": "no usable pool line at pick time"}
    out = "\nBy pick class (one per pick): " + "; ".join(
        f"{names[c]} {x['W']}-{x['N'] - x['W']}" for c, x in bc.items() if x["N"]) + "."
    cov = s.get("coverage")
    if cov:
        out += "\n" + coverage.summary_line(cov) + " Missed games are not graded and are not in the record."
    return out


def _default_note(s) -> str:
    """Default (early) picks that stood because no final pick was made; stated apart from the Official record."""
    d = s.get("defaults")
    if not d or not d["rows"]:
        return ""
    return (f"\nDefault picks (the early pick saved before lock, used because the final run made no pick; not in the record above): "
            f"{d['W']}-{d['L']}" + (f", {d['pending']} pending" if d["pending"] else "")
            + f". Final and default picks together: {s['W'] + d['W']}-{s['L'] + d['L']}.\n"
            + "\n".join(f"- {r['game_id']}: {r['pick']}, league line (home) {r['league_line']:+.1f}, saved {r['saved_at'][:16]}Z, "
                        f"{r['score'] + ' ' + r['result'] if r['result'] else 'pending'}" for r in d["rows"]))


def _imported_note(s) -> str:
    """Market Hawk and frozen-line comparison models, each record stated in full (docs/imported_models_tracking.md, docs/frozen_line_tracking.md)."""
    from engine.picks.imported_models import FROZEN
    im = s.get("imported_models") or {}
    shown = {m: x for m, x in im.items() if x["all"]["W"] + x["all"]["L"] or x["late"]}
    out = []
    hawk, frozen = ({m: x for m, x in shown.items() if (m in FROZEN) == want} for want in (False, True))
    if hawk:
        out.append("\nMarket Hawk models (tracked comparisons, never used to pick; pick = home if predicted home margin > -pool "
                   "spread, graded on the pool line frozen in the Official prediction, else the recorded pool line). "
                   "Backfill = rerun after the games were played, not a live record. The five were the top five of 17 on "
                   "2026 weeks 1-13, so their backfill record is selection-biased; only live rows (written before lock) are a fair test. "
                   "ridge_v3_qb was added 2026-12-22 (Ridge v3 told the listed starting quarterback) and is not one of the five.")
    frozen_head = ("\nFrozen-line models (tracked comparisons, never used to pick; built 2026-12-31 for the Tuesday pool line, added because each won over "
                   "55% of 1,515 backtest games). They were chosen after weeks 1-16 were played, so those weeks (backfill) flatter them; only live rows "
                   "(written before lock) are a fair test. None was shown to beat following the line move.")
    for head, group in ((None, hawk), (frozen_head, frozen)):
        if head and group:
            out.append(head)
        for m, x in group.items():
            f = lambda d: f"{d['W']}-{d['L']}"
            o = x["official"]
            out.append(f"- {x['label']} ({m}): all pool-line games {f(x['all'])} on {x['all']['W'] + x['all']['L']} "
                       f"(live {f(x['live'])}, backfill {f(x['backfill'])}); on the {o['W'] + o['L']} games the Official pick was "
                       f"graded on {f(o)}, took the other side {o['differ']} times (model right {o['model_only']}, Official right "
                       f"{o['official_only']})" + (f"; {x['late']} rows labelled live but written after lock, not graded" if x["late"] else "") + ".")
    if s.get("imported_models_issues"):
        out.append("**COMPARISON MODEL FILE PROBLEMS** (rows skipped or ignored): " + " | ".join(s["imported_models_issues"]))
    return "\n".join(out)


def _write(rows, s):
    L = ["# Live record vs the league line\n",
         f"Updated {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} by `python -m engine grade`. "
         "Every final prediction is graded; nothing is filtered.\n",
         f"**{s['W']}-{s['L']}** ({s['N']} graded)" + (f", win rate {s['win_rate']:.3f} ± {s['se']:.3f} (SE)" if s["N"] else "")
         + f". Pending: {s['pending']}. Ungradable (no league line recorded): {s['ungradable_no_league_line']}. "
           f"Late picks included: {s['late_picks']}.\n",
         ("No skill claim is made: fewer than 256 graded games (pre-registered)." if not s["claim_allowed"]
          else "256+ games graded: the record can be compared with 50% and the 51.37% bar."),
         _market_split(s),
         _clv_note(s),
         _class_split(s),
         _default_note(s),
         f"\nShadow key-number estimator (recorded, not used to pick): {s['shadow_keynum']['W']}-"
         f"{s['shadow_keynum']['L']}; it disagreed with the live pick {s['shadow_keynum']['disagreements']} times "
         f"and won {s['shadow_keynum']['keynum_wins_in_disagreements']} of those.",
         "\nScore-projection models (tracked comparisons, not used to pick): " + ("; ".join(
             f"{v} {x['W']}-{x['L']}" + (f" ({x['excluded_inj_status_missing']} excluded: injury statuses not yet published)"
                                         if x.get("excluded_inj_status_missing") else "")
             for v, x in s.get("projection_models", {}).items()) or "none graded yet") + ".",
         (f"\nHybrid (tracked, docs/hybrid_tracking.md): {s['hybrid']['W']}-{s['hybrid']['L']}; it picked "
          f"differently from the live pick {s['hybrid']['differ']} times: hybrid right {s['hybrid']['hybrid_only']}, "
          f"live right {s['hybrid']['live_only']}.") if s.get("hybrid") else "",
         _imported_note(s),
         _integrity_note(s),
         "\n| Season | Week | Game | Pick | League line (home) | Score (away-home) | Result | Shadow pick |", "|---|---|---|---|---|---|---|---|"]
    L += [f"| {r['season']} | {r['week']} | {r['game_id']} | {r['pick']} | {r['league_line']:+.1f} | {r['score']} | "
          f"{r['result']}{' (late)' if r['late'] else ''} | {r['shadow_pick']} {r['shadow_result']} |" for r in rows]
    (config.path("predictions") / "live_record.md").write_text("\n".join(L) + "\n")
