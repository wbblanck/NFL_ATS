"""Market Hawk lock run: live rows for the five tracked models, timed by the same lock windows as the pick lock runs.

    python -m engine.hawk.lockrun --window-minutes 55 --lead-minutes 25 [--dry-run]

Dispatched by the same cron jobs that start the pick lock run (docs/scheduling.md), with the same window. One pass:

1. refresh the nflverse games and the current season's panels (the older panels come from the runner's cache);
2. find the unplayed games whose lock (kickoff - 15 min) falls inside the window and that have no rows yet;
3. wait until ``--lead-minutes`` before the earliest of those locks, so the forecast is as fresh as the lock allows;
4. fetch the day-ahead archive for finished games and a current forecast for the week (retrying until
   ``--give-up-minutes`` before the earliest lock; a forecast that cannot be fetched fails the run, it is never reused);
5. run the five models and append their rows (``kind=live``, ``generated_at`` = now) for the due games whose lock is still
   ahead. Rows are append-only (earliest wins), so a game is never written twice and never rewritten.

Comparison only: nothing here reads or writes a pick, and the pick lock run does not wait for it. A row written at or after a
game's lock is dropped, not written. The caller commits and pushes the file before the lock (the push time is the proof).
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from pathlib import Path

import pandas as pd

from engine.hawk import forecasts
from engine.hawk import games as G
from engine.hawk import panels, starters
from engine.hawk.live import STRENGTH, run_live
from engine.picks import imported_models as im

LOCK_LEAD = dt.timedelta(minutes=15)       # kickoff - 15 min, the pool's lock
REFRESH_RETRY_MINUTES = 12                 # the jobs start about 45 min before the lock and the models run 25 min before it


def lock_of(kickoff) -> pd.Timestamp:
    return pd.Timestamp(kickoff) - LOCK_LEAD


def covered(rows: list[dict]) -> set[str]:
    """Game ids that already have a row for every Market Hawk model (any kind): nothing more to write for them."""
    seen: dict[str, set] = {}
    for r in rows:
        seen.setdefault((r.get("game_id") or "").strip(), set()).add((r.get("model_id") or "").strip())
    return {g for g, m in seen.items() if set(im.HAWK) <= m}


def due(games: pd.DataFrame, now: dt.datetime, window_minutes: float, done: set[str]) -> pd.DataFrame:
    """Unplayed games whose lock is still ahead and within ``window_minutes``, without rows yet, earliest lock first."""
    now = pd.Timestamp(now)
    k = pd.to_datetime(games["kickoff_utc"], utc=True)
    lock = k - LOCK_LEAD
    keep = games.home_score.isna() & (lock > now) & (lock <= now + pd.Timedelta(minutes=window_minutes)) & ~games.game_id.isin(done)
    out = games[keep].copy()
    out["lock_utc"] = lock[keep]
    return out.sort_values(["lock_utc", "game_id"]).reset_index(drop=True)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _sleep_until(t: pd.Timestamp, now=_utcnow, sleep=time.sleep) -> None:
    while True:
        left = (t - pd.Timestamp(now())).total_seconds()
        if left <= 0:
            return
        sleep(min(left, 30))


def _retry(fn, until: pd.Timestamp, what: str, now=_utcnow, sleep=time.sleep, pause: float = 20.0):
    """Call fn until it works or ``until`` passes. Open-Meteo rate-limits often (HTTP 429); fn retries a few times itself."""
    n = 0
    while True:
        n += 1
        try:
            return fn()
        except (SystemExit, Exception) as e:                    # noqa: BLE001  (SystemExit: the downloader's give-up)
            print(f"{what}: attempt {n} failed: {str(e)[:160]}", file=sys.stderr, flush=True)
            if pd.Timestamp(now()) + pd.Timedelta(seconds=pause) >= until:
                raise SystemExit(f"{what} failed before the give-up time; no rows written") from e
            sleep(pause)


def _save_strength(src: Path, lock: dict) -> None:
    """Append the team-strength numbers of the due games for the frozen-line models (engine.frozenline.run). Never raises."""
    try:
        from engine.frozenline import run as fl
        have = {r["game_id"] for r in im.store.read_rows(fl.inputs_path())}
        rows = [r for r in (im.store.read_rows(src) if src.exists() else [])
                if r["game_id"] in lock and r["game_id"] not in have and pd.Timestamp(r["generated_at"]) < lock[r["game_id"]]]
        print("team strength rows:", im.store.append_rows(fl.inputs_path(), fl.INPUT_FIELDS, rows))
    except Exception as e:                                      # noqa: BLE001
        print(f"team strength rows not saved: {e!r}", file=sys.stderr)


def run(window_minutes: float, lead_minutes: float, give_up_minutes: float, work: Path, dry_run: bool,
        refresh: bool = True, now=_utcnow, sleep=time.sleep) -> int:
    # nflverse files answer 404 for a moment while they are being replaced (2026-12-31: one 404 cost BAL@CIN its rows)
    tries_end = pd.Timestamp(now()) + pd.Timedelta(minutes=REFRESH_RETRY_MINUTES)
    if refresh:
        _retry(lambda: G.download_games(refresh=True), tries_end, "nflverse schedule", now, sleep)
    games = G.load_games()
    cur = games[games.kickoff_utc.notna()]
    season = int(cur[cur.home_score.isna()].season.min()) if cur.home_score.isna().any() else int(cur.season.max())
    if refresh:
        _retry(lambda: panels.download(season, refresh_seasons=(season,)), tries_end, "nflverse panels", now, sleep)
    rows = im.store.read_rows(im.path())
    todo = due(games[games.season == season], now(), window_minutes, covered(rows))
    if todo.empty:
        print(f"nothing due: no unplayed game without rows has a lock within {window_minutes:g} min of {pd.Timestamp(now()):%Y-%m-%d %H:%MZ}")
        return 0
    first = todo.lock_utc.min()
    print("due:", ", ".join(f"{a}@{h} (lock {l:%a %H:%MZ})" for a, h, l in zip(todo.away_team, todo.home_team, todo.lock_utc)), flush=True)
    _sleep_until(first - pd.Timedelta(minutes=lead_minutes), now, sleep)
    give_up = first - pd.Timedelta(minutes=give_up_minutes)
    if pd.Timestamp(now()) >= give_up:
        raise SystemExit("too close to the first lock to run the models; no rows written")
    through = (pd.Timestamp(now()).normalize() - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    fc_dir = Path(G.RAW_DIR) / f"forecasts_{season}"
    _retry(lambda: forecasts.fetch_archive(season, through, fc_dir), give_up, "forecast archive", now, sleep)
    written = []
    depth = None
    try:
        depth = starters.download(season) if refresh else starters.depth_path(season)
        if not depth.exists():
            depth = None
    except Exception as e:  # the listed-starter model is extra: it must never cost the other five their rows
        print(f"depth chart not available ({e}); ridge_v3_qb skipped", file=sys.stderr)
        depth = None
    for week, wk in todo.groupby("week"):
        live_json = Path(G.RAW_DIR) / f"live_forecast_w{int(week):02d}.json"
        _retry(lambda: forecasts.fetch_live(season, int(week), live_json), give_up, "live forecast", now, sleep)
        try:
            path, out = run_live(season, int(week), fc_dir, live_json, work, depth=depth)
        except Exception as e:
            if depth is None:
                raise
            print(f"run with ridge_v3_qb failed ({e}); running the five without it", file=sys.stderr)
            path, out = run_live(season, int(week), fc_dir, live_json, work)
        ids = set(wk.game_id)
        out = out[out.game_id.isin(ids)].copy()
        # never write a row at or after its game's lock (a slow run must not slip a late row in)
        lock = dict(zip(wk.game_id, wk.lock_utc))
        stamp = pd.to_datetime(out["generated_at"], utc=True)
        ok = stamp < out["game_id"].map(lock)
        if not ok.all():
            print(f"dropped {int((~ok).sum())} rows generated at or after their lock", file=sys.stderr)
        out = out[ok]
        out_path = work / f"hawk_lockrun_w{int(week):02d}.csv"
        out.to_csv(out_path, index=False)
        written.append((out_path, len(out)))
        if not dry_run:
            _save_strength(work / STRENGTH, lock)
    total = sum(n for _, n in written)
    print(f"{total} live rows ready ({', '.join(f'{p.name}: {n}' for p, n in written)}); "
          f"{(first - pd.Timestamp(now())).total_seconds() / 60:.0f} min before the earliest lock", flush=True)
    if dry_run:
        print("dry run: nothing written to data/predictions")
        return 0
    known = set(games.game_id)
    for p, n in written:
        if n:
            res = im.ingest(im.store.read_rows(p), known_games=known)
            print(f"{p.name}: appended {res['appended']}, already present {res['already_present']}"
                  + (f", problems {res['problems']}" if res["problems"] else ""))
    return 0 if total else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--window-minutes", type=float, default=55.0, help="games whose lock is within this many minutes")
    ap.add_argument("--lead-minutes", type=float, default=25.0, help="run the models this long before the earliest lock")
    ap.add_argument("--give-up-minutes", type=float, default=8.0, help="stop retrying the forecast this long before the lock")
    ap.add_argument("--work", default="/tmp/hawk_lockrun")
    ap.add_argument("--dry-run", action="store_true", help="run everything but append nothing to data/predictions")
    ap.add_argument("--no-refresh", action="store_true", help="skip the nflverse downloads (tests)")
    a = ap.parse_args(argv)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    return run(a.window_minutes, a.lead_minutes, a.give_up_minutes, work, a.dry_run, refresh=not a.no_refresh)


if __name__ == "__main__":
    raise SystemExit(main())
