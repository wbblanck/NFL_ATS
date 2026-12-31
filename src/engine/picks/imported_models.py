"""Tracked comparison models: Market Hawk's (docs/imported_models_tracking.md) and the frozen-line models (docs/frozen_line_tracking.md).
Never used to pick.

Market Hawk predicts the home margin (home minus away points) for each game. This module reads those numbers from
data/predictions/imported_models.csv, turns each into a side against the pool line, and grades it. Nothing here writes
a prediction, changes a pick, or touches the pick pipeline.

Pick rule (frozen): home if predicted home margin > -pool_spread, otherwise away. The pool spread is the home team's
spread, negative = home favored, so the home team covers when margin > -spread. Pool lines are half points, so a
prediction exactly on -spread (a tie) is not expected; it goes to away.

Every row carries `kind` and `generated_at`:
  live      the row was written before the game's lock (kickoff - 15 min). Only a live row counts as live. A row labelled
            live but generated at or after lock is reported as LATE and is not graded at all.
  backfill  the model was rerun after the games were played (walk-forward, trained only on earlier games). It is shown,
            always labelled, and never added to the live record.
One row per (game_id, model_id): the earliest `generated_at` is kept; a later row for the same key is reported and ignored,
so a prediction can never be replaced after the fact.
"""
from __future__ import annotations

import datetime as dt
import math

from engine import config
from engine.data import store
from engine.picks.grading import Result, grade_league

FIELDS = ["game_id", "model_id", "pred_home_margin", "generated_at", "kind", "source"]
KINDS = ("live", "backfill")

# The five registered 2026-12-10 (Will: "Yes set these up as comparisons"). Chosen as the top five of 17 Market Hawk models on
# 2026 weeks 1-13 against the pool line, so their weeks 1-13 record is selection-biased; only live rows are a fair test.
HAWK = {
    "ridge_v3": "Ridge v3",
    "ridge_v2": "Ridge v2",
    "xgb_v3_huber": "XGBoost v3 (Huber)",
    "blend_rx3": "Ridge v3 + XGBoost v3 blend",
    "c5": "Ridge v3 + 3 XGBoost variants",
    "ridge_v3_qb": "Ridge v3 + listed starter",
}
# Registered 2026-12-31 (Will: "Add the models to the list that are above 55%"): the designs aimed at the frozen pool line that won over 55% of
# 1,515 backtest games. Run by engine.frozenline, stored in the same file, graded the same way (docs/frozen_line_tracking.md).
FROZEN = {
    "fl_path": "Path: how the line moved",
    "fl_fair": "Fair: late spread and its price",
    "fl_logit": "Logit: Fair + small adjustments",
    "fl_fair_c": "Fair+C: Fair + team strength",
    "fl_tabpfn": "TabPFN: pretrained table model",
}
MODELS = {**HAWK, **FROZEN}


def path():
    return config.path("predictions") / "imported_models.csv"


def side(pred_home_margin: float, pool_spread: float) -> str:
    """'home' or 'away': the side the predicted margin covers against the pool line (negative spread = home favored)."""
    return "home" if float(pred_home_margin) > -float(pool_spread) else "away"


def _parse_time(v) -> dt.datetime | None:
    try:
        t = dt.datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None        # naive times are rejected: lock comparisons need an unambiguous instant


def load(rows: list[dict] | None = None) -> tuple[dict[tuple[str, str], dict], list[dict]]:
    """(kept, issues). kept: (game_id, model_id) -> row with `margin` (float) and `at` (aware datetime) added.
    A bad row is reported and skipped; it never blocks the others."""
    rows = store.read_rows(path()) if rows is None else rows
    kept: dict[tuple[str, str], dict] = {}
    issues: list[dict] = []
    for n, r in enumerate(rows, start=2):
        gid, mid = (r.get("game_id") or "").strip(), (r.get("model_id") or "").strip()
        why = None
        if not gid:
            why = "missing game_id"
        elif mid not in MODELS:
            why = f"model_id {mid!r} is not one of the registered models"
        elif (r.get("kind") or "").strip() not in KINDS:
            why = f"kind must be one of {KINDS}"
        else:
            try:
                m = float(r.get("pred_home_margin"))
                if not math.isfinite(m):
                    raise ValueError
            except (TypeError, ValueError):
                why = "pred_home_margin is not a number"
            at = _parse_time(r.get("generated_at"))
            if why is None and at is None:
                why = "generated_at must be an ISO time with a time zone"
        if why:
            issues.append({"kind": "INVALID_ROW", "game_id": gid, "model_id": mid, "line": n, "message": why})
            continue
        row = {**r, "game_id": gid, "model_id": mid, "kind": r["kind"].strip(), "margin": m, "at": at}
        old = kept.get((gid, mid))
        if old is None:
            kept[(gid, mid)] = row
        elif at < old["at"]:               # earlier wins; the replaced row is reported, not silently dropped
            issues.append({"kind": "DUPLICATE_IGNORED", "game_id": gid, "model_id": mid, "line": n,
                           "message": "a later duplicate replaced by an earlier one"})
            kept[(gid, mid)] = row
        else:
            issues.append({"kind": "DUPLICATE_IGNORED", "game_id": gid, "model_id": mid, "line": n,
                           "message": f"duplicate of an earlier row (kept generated_at {old['at'].isoformat()})"})
    return kept, issues


def _basis(row: dict, lock: dt.datetime | None) -> str:
    """'live', 'backfill' or 'late' (labelled live but not generated before lock, or lock unknown)."""
    if row["kind"] == "backfill":
        return "backfill"
    return "live" if lock is not None and row["at"] < lock else "late"


def grade(kept: dict, official: dict[str, dict], lines, scores: dict[str, dict], locks: dict[str, dt.datetime],
          line_for_official) -> dict:
    """Grade every imported prediction on a finished game that has a pool line.

    official: game_id -> official prediction row, only for games the Official pick was graded on (gives the line frozen
    at pick time and the official side).
    lines: league_lines.LineSet. scores: game_id -> {home_score, away_score}. locks: game_id -> lock instant (UTC).
    line_for_official(pred) -> (line, source): live.resolve_line, passed in to avoid a circular import.

    Returns {model_id: {...}} with, for each registered model:
      all:      W, L over every graded game with a pool line, split into live / backfill; late rows are counted apart.
      official: the same, on only the games the Official pick was graded on (the dashboard's like-for-like row), plus how
                often the model took the other side from the Official pick and who was right on those.
    """
    out = {m: {"label": lab, "all": {"W": 0, "L": 0}, "live": {"W": 0, "L": 0}, "backfill": {"W": 0, "L": 0},
               "late": 0, "ungraded_no_line": 0,
               "official": {"W": 0, "L": 0, "differ": 0, "model_only": 0, "official_only": 0}}
           for m, lab in MODELS.items()}
    for (gid, mid), row in sorted(kept.items()):
        g = scores.get(gid)
        if g is None:
            continue
        o = official.get(gid)
        line = line_for_official(o)[0] if o is not None else None     # the line frozen in the official prediction
        if line is None:
            cur = lines.valid.get(gid)
            line = float(cur["spread"]) if cur is not None else None
        m = out[mid]
        basis = _basis(row, locks.get(gid))
        if basis == "late":
            m["late"] += 1
            continue
        if line is None:
            m["ungraded_no_line"] += 1
            continue
        res = grade_league(g["home_score"], g["away_score"], line)
        won = (side(row["margin"], line) == "home") == (res is Result.HOME_COVER)
        k = "W" if won else "L"
        m["all"][k] += 1
        m[basis][k] += 1
        if o is not None:                               # a game the Official pick was graded on
            m["official"][k] += 1
            o_won = (o["pick"] == "home") == (res is Result.HOME_COVER)
            if side(row["margin"], line) != o["pick"]:
                m["official"]["differ"] += 1
                m["official"]["model_only"] += won
                m["official"]["official_only"] += o_won
    return out


def per_game(kept: dict, official: dict[str, dict], lines, scores: dict[str, dict], locks: dict[str, dt.datetime],
             line_for_official) -> dict[str, dict[str, list]]:
    """{game_id: {model_id: [basis, 'W'|'L']}} for every graded prediction `grade` counts (same line, same basis rule),
    so the season chart and the week table tie out to the record. Late rows and games with no pool line are left out."""
    out: dict[str, dict[str, list]] = {}
    for (gid, mid), row in sorted(kept.items()):
        g = scores.get(gid)
        if g is None:
            continue
        basis = _basis(row, locks.get(gid))
        if basis == "late":
            continue
        o = official.get(gid)
        line = line_for_official(o)[0] if o is not None else None
        if line is None:
            cur = lines.valid.get(gid)
            line = float(cur["spread"]) if cur is not None else None
        if line is None:
            continue
        res = grade_league(g["home_score"], g["away_score"], line)
        if res is Result.PUSH:                      # pool lines are half points, so this does not happen
            continue
        won = (side(row["margin"], line) == "home") == (res is Result.HOME_COVER)
        out.setdefault(gid, {})[mid] = [basis, "W" if won else "L"]
    return out


def ingest(incoming: list[dict], known_games: set[str] | None = None) -> dict:
    """Append new rows from a Market Hawk export to the file. Append-only: a (game_id, model_id) already in the file is never
    changed or replaced, whatever the incoming row says. Invalid rows and rows for games not in the schedule (when
    `known_games` is given) are reported and not written. Whether a `live` row counts as live is decided at grading from its
    generated_at against the game's lock, not here, so a Tuesday import of rows written before the weekend locks is fine; what
    makes such a row believable is the push time of the Market Hawk commit that carried it (docs/imported_models_tracking.md).
    Returns counts and the problems found."""
    ok, issues = load(incoming)
    have = {(r.get("game_id"), r.get("model_id")) for r in store.read_rows(path())}
    new, skipped = [], 0
    for key, r in sorted(ok.items()):
        if known_games is not None and key[0] not in known_games:
            issues.append({"kind": "UNKNOWN_GAME", "game_id": key[0], "model_id": key[1], "line": 0,
                           "message": "game_id is not in the schedule"})
        elif key in have:
            skipped += 1
        else:
            new.append({"game_id": r["game_id"], "model_id": r["model_id"], "pred_home_margin": r["margin"],
                        "generated_at": r["at"].astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "kind": r["kind"], "source": r.get("source") or ""})
    store.append_rows(path(), FIELDS, new)
    return {"appended": len(new), "already_present": skipped, "problems": issue_lines(issues)}


def issue_lines(issues: list[dict]) -> list[str]:
    return [f"{i['kind']} {i.get('model_id', '')} {i.get('game_id', '')} (file line {i['line']}): {i['message']}" for i in issues]
