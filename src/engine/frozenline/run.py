"""Write the frozen-line models' rows for games just picked (comparison only; docs/frozen_line_tracking.md).

    python -m engine.frozenline.run [--window-minutes 55]

The pick lock run calls this after the official picks are saved and pushed, with a time limit and `|| true`: it reads the capture the
pick used and appends to data/predictions/imported_models.csv. It never reads or writes a pick rule, and a failure here only means these
models have no row for the game. A row written at or after the lock is dropped. Missed games stay missed."""
from __future__ import annotations

import argparse
import datetime as dt
import sys

from engine import config
from engine.data import store
from engine.frozenline import chance, market, table
from engine.picks import final
from engine.picks import imported_models as im

INPUT_FIELDS = ["game_id", "c", "v3", "generated_at"]
SOURCE = "engine.frozenline live run"


def inputs_path():
    """Team strength and Ridge v3 margins, appended by the Market Hawk lock run about 20 minutes before each lock."""
    return config.path("predictions") / "frozen_line_inputs.csv"


def _time(v) -> dt.datetime:
    return dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))


def chances(line: float, total, caps: list[tuple], kickoff: dt.datetime, c: float | None = None, v3: float | None = None,
            tab: dict | None = None) -> dict[str, tuple[float, bool]]:
    """model_id -> (home cover chance, tie). Without the strength input only the two pure market models are returned."""
    m = market.now(caps, total)
    if m is None:
        return {}
    now, h = m
    p = chance.p_cover(h, line, total)
    q = chance.path(line, market.history(caps, kickoff, total), total)
    even = lambda v: now == line and abs(v - .5) < .001          # price rounding on an unmoved line: a tie, so the away side
    out = {"fl_path": (q, even(q)), "fl_fair": (p, even(p))}
    if c is not None:
        out["fl_logit"] = (chance.logistic(line, now, p, c, v3), False)
        out["fl_fair_c"] = (chance.fair_c(line, h, c, total), False)
        t = table.lookup(tab, line, now, h, v3, c) if tab and v3 is not None else None
        if t is not None:
            out["fl_tabpfn"] = (t, False)
    return out


def _num(v) -> float | None:
    return float(v) if v not in (None, "") else None


def build(now: dt.datetime, window_minutes: float) -> list[dict]:
    have = {(r["game_id"], r["model_id"]) for r in store.read_rows(im.path())}
    due = [p for p in store.read_rows(final.predictions_path()) if not p.get("supersedes") and p.get("league_line") not in (None, "")
           and now < _time(p["lock_utc"]) <= now + dt.timedelta(minutes=window_minutes) and (p["game_id"], "fl_fair") not in have]
    if not due:
        return []
    ids = {p["game_id"] for p in due}
    caps = market.by_game(store.read_rows(config.path("lines") / "market_captures.csv"), ids)
    x = {r["game_id"]: r for r in store.read_rows(inputs_path())}
    rows = []
    for p in due:
        gid = p["game_id"]
        try:
            line, total, i = float(p["league_line"]), _num(p.get("market_total")), x.get(gid, {})
            got = chances(line, total, caps.get(gid, []), _time(p["kickoff_utc"]), _num(i.get("c")), _num(i.get("v3")),
                          table.load(int(p["season"]), int(p["week"])).get(gid))
        except Exception as e:                                      # noqa: BLE001  one bad game must not cost the others
            print(f"frozen-line models failed for {gid}: {e!r}", file=sys.stderr)
            continue
        if len(got) < len(im.FROZEN):
            print(f"{gid}: only {sorted(got)} could run", file=sys.stderr)
        for mid, (pr, tie) in got.items():
            rows.append({"game_id": gid, "model_id": mid, "pred_home_margin": round(chance.as_margin(pr, line, total, tie), 4),
                         "kind": "live", "source": SOURCE, "lock": _time(p["lock_utc"])})
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--window-minutes", type=float, default=55.0)
    a = ap.parse_args(argv)
    rows = build(dt.datetime.now(dt.timezone.utc), a.window_minutes)
    stamp = dt.datetime.now(dt.timezone.utc)
    ok = [{**{k: v for k, v in r.items() if k != "lock"}, "generated_at": stamp.strftime("%Y-%m-%dT%H:%M:%SZ")} for r in rows if stamp < r["lock"]]
    if len(ok) < len(rows):
        print(f"dropped {len(rows) - len(ok)} rows that would have been at or after their lock", file=sys.stderr)
    print("frozen-line models:", im.ingest(ok) if ok else "nothing to write")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
