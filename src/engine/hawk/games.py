"""nflverse schedule/results loader and the 2025 holdout rule for the ported Market Hawk models.

Copied from Market Hawk ``src/nfl_market/data/games.py`` and ``holdout.py``, trimmed to what the five models use.

Holdout: the 2025 season is never read by these models. Every loader drops 2025 rows the moment the file is parsed, and
the walk-forward runner refuses any frame that still holds one. The 2026 folds therefore train on 1999-2024 plus the
finished 2026 games: a one-season gap, exactly as in Market Hawk. (Market Hawk also keeps a hash-checked manifest of the
2025 game ids; here the rule is simply "season 2025", which covers the same games.)

Time handling
-------------
* ``gameday`` + ``gametime`` are US/Eastern wall-clock, converted to UTC. 1999 has no ``gametime``: those rows get 13:00 ET.
* ``label_available_at_utc`` = the next Wednesday 12:00 US/Eastern strictly after the kickoff's Eastern date (a game's
  final score may be used for training only from then). Games without a final score have NaT.
* nflverse lines (``spread_line`` and the rest) are never loaded here: the models take no market input.
* ``home_qb_id`` / ``away_qb_id`` are post-game starters and are never returned.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from engine import config

HOLDOUT_SEASONS: frozenset[int] = frozenset({2025})
NFLVERSE_GAMES_URL = "https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv"
RAW_DIR = config.ROOT / "data" / "raw" / "hawk"          # gitignored; rebuilt from nflverse
DEFAULT_CACHE = RAW_DIR / "nflverse_games.csv"
EASTERN = "America/New_York"
DEFAULT_GAMETIME = "13:00"

#: Relocated franchises -> current code (franchise continuity for ratings).
FRANCHISE_MAP: dict[str, str] = {"OAK": "LV", "SD": "LAC", "STL": "LA"}

GAME_COLUMNS: tuple[str, ...] = (
    "game_id", "season", "week", "game_type", "kickoff_utc", "home_team", "away_team", "neutral_site",
    "home_score", "away_score", "label_available_at_utc",
)
SCHEDULE_EXTRAS: tuple[str, ...] = (
    "home_rest", "away_rest", "div_game", "roof", "surface", "home_franchise", "away_franchise", "kickoff_time_imputed",
)


def is_holdout(game_ids: pd.Series) -> pd.Series:
    """True for any game of a holdout season (nflverse ids start with the season)."""
    season = pd.to_numeric(game_ids.astype(str).str[:4], errors="coerce")
    return season.isin(HOLDOUT_SEASONS)


def exclude_holdout(games: pd.DataFrame) -> pd.DataFrame:
    mask = is_holdout(games["game_id"])
    if "season" in games.columns:
        mask = mask | games["season"].isin(HOLDOUT_SEASONS)
    return games.loc[~mask].copy()


def download_games(cache: str | Path = DEFAULT_CACHE, refresh: bool = False, timeout: float = 60.0) -> Path:
    """Download nflverse games.csv to ``cache`` unless it already exists."""
    cache = Path(cache)
    if cache.exists() and not refresh:
        return cache
    import requests
    cache.parent.mkdir(parents=True, exist_ok=True)
    r = requests.get(NFLVERSE_GAMES_URL, timeout=timeout)
    r.raise_for_status()
    tmp = cache.with_suffix(".tmp")
    tmp.write_bytes(r.content)
    tmp.replace(cache)
    return cache


def franchise(team: pd.Series) -> pd.Series:
    return team.replace(FRANCHISE_MAP)


def kickoff_utc(gameday: pd.Series, gametime: pd.Series) -> tuple[pd.Series, pd.Series]:
    """US/Eastern local gameday+gametime -> tz-aware UTC. Returns (kickoff, imputed flag)."""
    imputed = gametime.isna()
    local = pd.to_datetime(gameday.astype(str) + " " + gametime.fillna(DEFAULT_GAMETIME).astype(str),
                           format="%Y-%m-%d %H:%M")
    ko = local.dt.tz_localize(EASTERN, ambiguous="NaT", nonexistent="shift_forward").dt.tz_convert("UTC")
    return ko, imputed


def label_available_at(kickoff: pd.Series) -> pd.Series:
    """Next Wednesday 12:00 US/Eastern strictly after the kickoff's Eastern date."""
    local = kickoff.dt.tz_convert(EASTERN)
    day = local.dt.normalize().dt.tz_localize(None)
    ahead = (2 - day.dt.weekday) % 7
    ahead = ahead.where(ahead != 0, 7)
    wed = day + pd.to_timedelta(ahead, unit="D") + pd.Timedelta(hours=12)
    return wed.dt.tz_localize(EASTERN).dt.tz_convert("UTC")


def read_raw(path: str | Path | None = None) -> pd.DataFrame:
    """The nflverse games file with every holdout-season row already dropped."""
    p = Path(path) if path is not None else DEFAULT_CACHE
    if not p.exists():
        raise FileNotFoundError(f"{p} not found; run download_games() (source {NFLVERSE_GAMES_URL})")
    return exclude_holdout(pd.read_csv(p, low_memory=False))


def load_games(path: str | Path | None = None) -> pd.DataFrame:
    """One row per game with GAME_COLUMNS + SCHEDULE_EXTRAS, sorted by kickoff; 2025 is never included."""
    raw = read_raw(path)
    ko, imputed = kickoff_utc(raw["gameday"], raw["gametime"])
    out = pd.DataFrame({
        "game_id": raw["game_id"].astype(str),
        "season": raw["season"].astype(int),
        "week": raw["week"].astype(int),
        "game_type": raw["game_type"].astype(str),
        "kickoff_utc": ko,
        "home_team": raw["home_team"].astype(str),
        "away_team": raw["away_team"].astype(str),
        "neutral_site": raw["location"].astype(str).str.lower().eq("neutral"),
        "home_score": pd.to_numeric(raw["home_score"], errors="coerce").astype(float),
        "away_score": pd.to_numeric(raw["away_score"], errors="coerce").astype(float),
    })
    final = out["home_score"].notna() & out["away_score"].notna()
    out["label_available_at_utc"] = label_available_at(ko).where(final)
    out["home_rest"] = pd.to_numeric(raw["home_rest"], errors="coerce").astype(float)
    out["away_rest"] = pd.to_numeric(raw["away_rest"], errors="coerce").astype(float)
    out["div_game"] = pd.to_numeric(raw["div_game"], errors="coerce").fillna(0).astype(bool)
    out["roof"] = raw["roof"].astype("string")
    out["surface"] = raw["surface"].astype("string")
    out["home_franchise"] = franchise(out["home_team"])
    out["away_franchise"] = franchise(out["away_team"])
    out["kickoff_time_imputed"] = imputed.to_numpy()
    if out["game_id"].duplicated().any():
        raise ValueError("duplicate game_id in nflverse games")
    if out["kickoff_utc"].isna().any():
        raise ValueError("unparseable kickoff time")
    cols = list(GAME_COLUMNS) + list(SCHEDULE_EXTRAS)
    return out[cols].sort_values(["kickoff_utc", "game_id"]).reset_index(drop=True)
