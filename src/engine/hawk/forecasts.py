"""Download the weather forecasts the ported models read (research only; nothing here touches picks).

    python -m engine.hawk.forecasts archive --season 2026 --through 2026-12-10 --out data/raw/hawk/forecasts_2026
    python -m engine.hawk.forecasts live --season 2026 --week 15 --out data/raw/hawk/live_forecast_w15.json

``archive``: Open-Meteo previous-runs endpoint, model jma_gsm, ``*_previous_day1`` columns, mph / F / mm, UTC, from
<season>-09-01. One file per outdoor stadium, ``<stadium_id>.json.gz`` holding ``{"hourly": {...}}``. Rebuilt this way the
backfill reproduces all five Market Hawk records (docs/hawk_port.md).

``live``: Open-Meteo forecast API, one batched request for the target week's outdoor stadiums, saved as
``{"stadiums": [...], "data": [one response per stadium], "fetched_utc": ...}`` for ``engine.hawk.live``.

Open-Meteo rate-limits the shared cloud address (HTTP 429, connection resets): every request retries with growing waits.
"""
from __future__ import annotations

import argparse
import gzip
import json
import subprocess
import time
from pathlib import Path

from engine.hawk import games as G
from engine.hawk.weather import STADIUMS

ARCHIVE_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
LIVE_URL = "https://api.open-meteo.com/v1/forecast"
UNITS = "wind_speed_unit=mph&temperature_unit=fahrenheit&precipitation_unit=mm&timezone=UTC"
ARCHIVE_VARS = "temperature_2m_previous_day1,wind_speed_10m_previous_day1,precipitation_previous_day1"
LIVE_VARS = "temperature_2m,wind_speed_10m,precipitation"
BATCH = 8


def _get(url: str, tries: int = 8, wait: float = 6.0, sleep=time.sleep):
    for i in range(tries):
        r = subprocess.run(["curl", "-sS", "-m", "60", "-w", "\n%{http_code}", url], capture_output=True, text=True)
        body, _, code = r.stdout.rpartition("\n")
        if code == "200":
            return json.loads(body)
        sleep(wait * (i + 1))
    raise SystemExit(f"Open-Meteo did not answer after {tries} tries: {url[:90]}")


def _coords(ids):
    return "latitude=" + ",".join(str(STADIUMS[i][0]) for i in ids) + "&longitude=" + ",".join(str(STADIUMS[i][1]) for i in ids)


def outdoor_stadiums(season: int, week: int | None = None) -> list[str]:
    g = G.load_games()
    g = g[g.season == season] if week is None else g[(g.season == season) & (g.week == week)]
    x = g[["game_id", "roof"]].merge(G.read_raw()[["game_id", "stadium_id"]], on="game_id")
    ids = sorted(x[x.roof.astype("string").str.lower().eq("outdoors")].stadium_id.unique())
    unknown = [i for i in ids if i not in STADIUMS]
    if unknown:
        raise SystemExit(f"no coordinates for stadiums {unknown}")
    return ids


def split_locations(response, ids: list[str]) -> list[dict]:
    """One Open-Meteo response per requested location: a single location comes back as a dict, several as a list."""
    locs = response if isinstance(response, list) else [response]
    if len(locs) != len(ids):
        raise SystemExit(f"asked for {len(ids)} locations, got {len(locs)}")
    return locs


def fetch_archive(season: int, through: str, out_dir: str | Path, get=_get) -> int:
    ids = outdoor_stadiums(season)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for k in range(0, len(ids), BATCH):
        b = ids[k:k + BATCH]
        url = f"{ARCHIVE_URL}?{_coords(b)}&hourly={ARCHIVE_VARS}&models=jma_gsm&{UNITS}&start_date={season}-09-01&end_date={through}"
        for sid, loc in zip(b, split_locations(get(url), b)):
            with gzip.open(out / f"{sid}.json.gz", "wt") as f:
                json.dump({"hourly": loc["hourly"]}, f)
    return len(ids)


def fetch_live(season: int, week: int, out_path: str | Path, get=_get) -> int:
    ids = outdoor_stadiums(season, week)
    url = f"{LIVE_URL}?{_coords(ids)}&hourly={LIVE_VARS}&{UNITS}&forecast_days=7"
    data = split_locations(get(url), ids)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(json.dumps({"stadiums": ids, "fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                          "data": data}))
    return len(ids)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("archive")
    a.add_argument("--season", type=int, required=True)
    a.add_argument("--through", required=True, help="last date, YYYY-MM-DD (the day before today at most)")
    a.add_argument("--out", required=True)
    lv = sub.add_parser("live")
    lv.add_argument("--season", type=int, required=True)
    lv.add_argument("--week", type=int, required=True)
    lv.add_argument("--out", required=True)
    n = ap.parse_args(argv)
    if n.season in G.HOLDOUT_SEASONS:
        raise SystemExit(f"{n.season} is the locked holdout")
    k = fetch_archive(n.season, n.through, n.out) if n.cmd == "archive" else fetch_live(n.season, n.week, n.out)
    print(f"saved forecasts for {k} stadiums")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
