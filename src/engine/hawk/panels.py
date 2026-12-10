"""nflverse play-by-play and injury reports reduced to small panels for the EPA, QB-status and weather features.

Copied from Market Hawk ``src/nfl_market/data/nflverse_ext.py`` (the pace panel and the injury-snapshot store are left
out). Sources (CC-BY 4.0, nflverse):

* play-by-play ``play_by_play_<season>.parquet`` (1999 onward)
* injuries ``injuries_<season>.parquet`` (2009 onward)

The 2025 season is never downloaded. Raw play-by-play is reduced on download and deleted; only the panels below are kept,
under ``data/raw/hawk/panels/`` (gitignored).

``team_game_epa.parquet``  one row per (game_id, team): offensive and defensive plays and EPA sums, pass splits.
``qb_game.parquet``        one row per (game_id, team, player_id): QB dropbacks and QB EPA.
``injuries.parquet``       nflverse injury rows (final weekly report), ``date_modified`` as UTC (missing from 2025 on, so
                           2026 rows have none and count as already public; see ``external.py``).
``game_weather.parquet``   one row per game: the play-by-play ``weather`` text (recorded at the game; training rows).

Play-by-play also carries ``vegas_wp``, ``spread_line`` and ``total_line`` (the nflverse line, capture time unknown);
those columns are never read here.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

from engine.hawk.games import HOLDOUT_SEASONS, RAW_DIR

PBP_URL = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{season}.parquet"
INJURIES_URL = "https://github.com/nflverse/nflverse-data/releases/download/injuries/injuries_{season}.parquet"
EXT_DIR = RAW_DIR / "panels"
FIRST_PBP_SEASON = 1999
FIRST_INJURY_SEASON = 2009
PBP_COLUMNS = ["game_id", "season", "posteam", "defteam", "pass", "rush", "epa", "success", "qb_dropback",
               "qb_epa", "id", "weather"]
TEAM_PANEL, QB_PANEL, INJURY_PANEL, WEATHER_PANEL = (
    "team_game_epa.parquet", "qb_game.parquet", "injuries.parquet", "game_weather.parquet")


def reduce_weather(pbp: pd.DataFrame, season: int) -> pd.DataFrame:
    """game_id -> first non-empty play-by-play ``weather`` text of one season."""
    if "weather" not in pbp.columns:
        return pd.DataFrame(columns=["game_id", "season", "weather"])
    # every game gets a row (weather None when the season has no text, e.g. 1999-2000), so the season counts as built
    w = pbp.groupby("game_id", as_index=False)["weather"].first()
    w["season"] = int(season)
    return w[["game_id", "season", "weather"]]


def reduce_pbp(pbp: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Reduce one season of play-by-play to the team-game EPA panel and the QB-game panel."""
    p = pbp[pbp["posteam"].notna() & pbp["epa"].notna() & ((pbp["pass"] == 1) | (pbp["rush"] == 1))].copy()
    p["is_pass"] = (p["pass"] == 1).astype(float)
    p["is_rush"] = 1.0 - p["is_pass"]
    p["pass_epa"] = p["epa"] * p["is_pass"]
    p["rush_epa"] = p["epa"] * p["is_rush"]
    agg = dict(plays=("epa", "size"), epa=("epa", "sum"), succ=("success", "sum"), pass_plays=("is_pass", "sum"),
               pass_epa=("pass_epa", "sum"), rush_plays=("is_rush", "sum"), rush_epa=("rush_epa", "sum"))
    off = p.groupby(["game_id", "posteam"]).agg(**agg).reset_index().rename(columns={"posteam": "team"})
    dfn = p.groupby(["game_id", "defteam"]).agg(**agg).reset_index().rename(columns={"defteam": "team"})
    team = off.merge(dfn, on=["game_id", "team"], suffixes=("_off", "_def"), how="outer")
    team["season"] = p["season"].astype(int).to_numpy()[0] if len(p) else pd.NA
    db = p[(p["qb_dropback"] == 1) & p["id"].notna()]
    qb = (db.groupby(["game_id", "posteam", "id"]).agg(dropbacks=("qb_epa", "size"), qb_epa=("qb_epa", "sum"))
          .reset_index().rename(columns={"posteam": "team", "id": "player_id"}))
    qb["season"] = team["season"].iloc[0] if len(team) else pd.NA
    return team, qb


def _seasons(first: int, last: int) -> list[int]:
    return [s for s in range(first, last + 1) if s not in HOLDOUT_SEASONS]


def _fetch(url: str, path: Path, timeout: float = 300.0) -> str:
    import requests

    with requests.get(url, stream=True, timeout=timeout) as r:
        r.raise_for_status()
        with open(path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(last_season: int, out_dir: str | Path = EXT_DIR, refresh_seasons: tuple[int, ...] = ()) -> Path:
    """Build or update the panels for seasons ``FIRST_*..last_season`` (2025 skipped).

    Seasons already in the panels are kept unless listed in ``refresh_seasons`` (use this for the live season).
    """
    import requests

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    man_path = out / "manifest.json"
    manifest = json.loads(man_path.read_text()) if man_path.exists() else {}

    def old(name):
        return pd.read_parquet(out / name) if (out / name).exists() else pd.DataFrame(columns=["season"])

    old_team, old_qb, old_inj, old_wx = old(TEAM_PANEL), old(QB_PANEL), old(INJURY_PANEL), old(WEATHER_PANEL)
    refresh = set(refresh_seasons)
    refresh |= set(old_team.season.astype(int)) - set(old_wx.season.astype(int))
    teams, qbs, injs = [old_team[~old_team.season.isin(refresh)]], [old_qb[~old_qb.season.isin(refresh)]], \
        [old_inj[~old_inj.season.isin(refresh)]]
    wxs = [old_wx[~old_wx.season.isin(refresh)]]
    have_pbp, have_inj = set(teams[0].season.astype(int)), set(injs[0].season.astype(int))
    for s in _seasons(FIRST_PBP_SEASON, last_season):
        if s in have_pbp:
            continue
        raw = out / f"pbp_{s}.parquet"
        try:
            manifest[f"pbp_{s}"] = _fetch(PBP_URL.format(season=s), raw)
        except requests.RequestException as exc:  # the live season's file may not exist yet in the preseason
            print(f"pbp {s}: {exc}")
            continue
        import pyarrow.parquet as pq

        names = set(pq.read_schema(raw).names)
        pbp = pd.read_parquet(raw, columns=[c for c in PBP_COLUMNS if c in names])
        t, q = reduce_pbp(pbp)
        raw.unlink()
        teams.append(t)
        qbs.append(q)
        wxs.append(reduce_weather(pbp, s))
    for s in _seasons(FIRST_INJURY_SEASON, last_season):
        if s in have_inj:
            continue
        raw = out / f"injuries_{s}.parquet"
        try:
            manifest[f"injuries_{s}"] = _fetch(INJURIES_URL.format(season=s), raw)
        except requests.RequestException as exc:
            print(f"injuries {s}: {exc}")
            continue
        inj = pd.read_parquet(raw)
        raw.unlink()
        if "date_modified" not in inj.columns:
            inj["date_modified"] = pd.NaT
        inj["date_modified"] = pd.to_datetime(inj["date_modified"], utc=True, errors="coerce")
        injs.append(inj)
    for name, frames in ((TEAM_PANEL, teams), (QB_PANEL, qbs), (INJURY_PANEL, injs), (WEATHER_PANEL, wxs)):
        df = pd.concat([f for f in frames if len(f)], ignore_index=True)
        if df["season"].astype(int).isin(HOLDOUT_SEASONS).any():
            raise AssertionError(f"holdout season in {name}")
        df.to_parquet(out / name, index=False)
    man_path.write_text(json.dumps(manifest, indent=1, sort_keys=True))
    return out


def load_weather_panel(out_dir: str | Path | None = None) -> pd.DataFrame:
    """The game weather panel, or an empty frame (with a warning) if it has not been built."""
    p = Path(out_dir or EXT_DIR) / WEATHER_PANEL
    if not p.exists():
        print(f"warning: {p} missing; build the panels with engine.hawk.panels.download (rain/snow will be NaN)")
        return pd.DataFrame(columns=["game_id", "season", "weather"])
    w = pd.read_parquet(p)
    if w["season"].astype(int).isin(HOLDOUT_SEASONS).any():
        raise AssertionError("holdout season in nflverse weather panel")
    return w


def load_panels(out_dir: str | Path = EXT_DIR) -> dict[str, pd.DataFrame]:
    """Load the three panels; raises FileNotFoundError with the fix if they are missing."""
    out = Path(out_dir)
    missing = [n for n in (TEAM_PANEL, QB_PANEL, INJURY_PANEL) if not (out / n).exists()]
    if missing:
        raise FileNotFoundError(f"{missing} missing in {out}; run engine.hawk.panels.download")
    panels = {"team": pd.read_parquet(out / TEAM_PANEL), "qb": pd.read_parquet(out / QB_PANEL),
              "injuries": pd.read_parquet(out / INJURY_PANEL)}
    for k, df in panels.items():
        if df["season"].astype(int).isin(HOLDOUT_SEASONS).any():
            raise AssertionError(f"holdout season in nflverse {k} panel")
    return panels
