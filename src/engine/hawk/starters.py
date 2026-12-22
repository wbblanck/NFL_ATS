"""Listed starting quarterbacks from nflverse depth charts, for the ``ridge_v3_qb`` comparison model (never used to pick).

A game's listed starter for a team is the QB with the best ``pos_rank`` in the team's latest depth-chart snapshot taken at
or before the cutoff (kickoff - 40 min), skipping quarterbacks the injury report had as Out or Doubtful before the cutoff.
A team with no snapshot in the previous ``MAX_AGE`` gets no entry, so the model falls back to its usual expected starter.
The snapshots are timestamped, so a rerun after the game reads what was listed before it.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from engine.hawk import games as G
from engine.hawk.external import QB_OUT_STATUSES
from engine.hawk.games import franchise
from engine.hawk.panels import _fetch

URL = "https://github.com/nflverse/nflverse-data/releases/download/depth_charts/depth_charts_{season}.parquet"
CUTOFF_LEAD = pd.Timedelta(minutes=40)
MAX_AGE = pd.Timedelta(days=7)


def depth_path(season: int) -> Path:
    return Path(G.RAW_DIR) / f"depth_charts_{season}.parquet"


def download(season: int, path: str | Path | None = None) -> Path:
    """A fresh copy of the season's depth charts. The old file is removed first so a failed fetch cannot leave a stale one."""
    path = Path(path) if path else depth_path(season)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    _fetch(URL.format(season=season), path)
    return path


def load(path: str | Path) -> pd.DataFrame:
    d = pd.read_parquet(path, columns=["dt", "team", "gsis_id", "pos_abb", "pos_rank"])
    d = d[(d.pos_abb == "QB") & d.gsis_id.notna()].copy()
    d["dt"] = pd.to_datetime(d["dt"], utc=True)
    d["fr"] = franchise(d["team"]).astype(str)
    return d


def listed_starters(depth: pd.DataFrame, games: pd.DataFrame, injuries: pd.DataFrame) -> dict[tuple[str, str], str]:
    """(game_id, franchise) -> gsis_id of the listed starter for both teams of every game in ``games``."""
    inj = injuries[injuries["report_status"].isin(QB_OUT_STATUSES)]
    inj = inj.assign(fr=franchise(inj["team"]).astype(str),
                     dm=pd.to_datetime(inj["date_modified"], utc=True, errors="coerce"))
    by_team = {fr: d for fr, d in depth.groupby("fr")}
    out = {}
    for r in games.itertuples():
        cut = pd.Timestamp(r.kickoff_utc) - CUTOFF_LEAD
        for team in (r.home_team, r.away_team):
            fr = str(franchise(pd.Series([team])).iloc[0])
            d = by_team.get(fr)
            if d is None:
                continue
            d = d[(d.dt <= cut) & (d.dt >= cut - MAX_AGE)]
            if d.empty:
                continue
            d = d[d.dt == d.dt.max()].sort_values("pos_rank")
            i = inj[(inj.season == r.season) & (inj.week == r.week) & (inj.fr == fr) & ~(inj.dm >= cut)]
            ok = d[~d.gsis_id.isin(set(i.gsis_id))]
            if len(ok):
                out[(r.game_id, fr)] = ok.gsis_id.iloc[0]
    return out
