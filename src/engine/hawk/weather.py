"""Game-weather features for ridge_v3 and the xgb_v3 family, the stadium list, and the archived-forecast reader.

Copied from Market Hawk ``features/weather.py`` and ``data/stadiums.py`` (feature registry v3, approved by Will 2026-11-29).
Five game-level columns; dome and retractable-roof games (and neutral fills) get the value in brackets:

=============  =================================================================================  =====
wx_outdoor     1 for outdoor stadiums (nflverse ``roof`` "outdoors"; blank roof at a stadium listed  [0]
               in ``STADIUMS``)
wx_wind        wind, mph                                                                          [0]
wx_wind_10     max(wind - 10, 0)                                                                  [0]
wx_cold        max(40 - temperature F, 0)                                                         [0]
wx_precip      1 if rain or snow                                                                  [0]
=============  =================================================================================  =====

Two sources, chosen per row:

* **Training rows: recorded weather.** nflverse ``games.csv`` ``temp`` / ``wind`` and the play-by-play ``weather`` text
  (rain/snow words, ignoring "chance of"), from the ``game_weather`` panel.
* **Games being predicted: a stadium forecast**, averaged over kickoff .. kickoff + 3 h (4 hourly values, the whole game);
  rain/snow = forecast precipitation >= 1.0 mm. It overrides the recorded value for those games. An outdoor game with
  neither is NaN (median-imputed with an indicator inside the model).

Backfill forecasts: ``archived_forecasts`` reads Open-Meteo "Previous Runs" files (model jma_gsm, ``*_previous_day1``
columns, UTC), one ``<stadium_id>.json.gz`` per stadium, the same files Market Hawk used for the weeks 1-13 reference.
"""
from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd


#-------------------- stadiums
STADIUMS: dict[str, tuple[float, float]] = {
    "BAL00": (39.2780, -76.6227),   # M&T Bank Stadium
    "BOS00": (42.0909, -71.2643),   # Gillette Stadium
    "BUF00": (42.7738, -78.7870),   # Highmark Stadium
    "CAR00": (35.2258, -80.8528),   # Bank of America Stadium
    "CHI98": (41.8623, -87.6167),   # Soldier Field
    "CIN00": (39.0955, -84.5161),   # Paycor Stadium
    "CLE00": (41.5061, -81.6995),   # Huntington Bank Field
    "DEN00": (39.7439, -105.0201),  # Empower Field at Mile High
    "FRA00": (50.0686, 8.6455),     # Deutsche Bank Park, Frankfurt
    "GER00": (48.2188, 11.6247),    # Allianz Arena, Munich
    "GNB00": (44.5013, -88.0622),   # Lambeau Field
    "JAX00": (30.3239, -81.6373),   # EverBank Stadium
    "KAN00": (39.0489, -94.4839),   # Arrowhead Stadium
    "LAX97": (33.8644, -118.2611),  # StubHub Center / Dignity Health Sports Park
    "LAX99": (34.0141, -118.2879),  # LA Memorial Coliseum
    "LON00": (51.5560, -0.2796),    # Wembley Stadium
    "LON01": (51.4560, -0.3415),    # Twickenham Stadium
    "LON02": (51.6043, -0.0664),    # Tottenham Hotspur Stadium
    "MEX00": (19.3029, -99.1505),   # Estadio Azteca / Banorte
    "MIA00": (25.9580, -80.2389),   # Hard Rock Stadium
    "MIN98": (44.9765, -93.2245),   # TCF Bank Stadium (2014-15)
    "NAS00": (36.1665, -86.7713),   # Nissan Stadium
    "NYC01": (40.8135, -74.0745),   # MetLife Stadium
    "OAK00": (37.7516, -122.2005),  # Oakland Coliseum
    "PHI00": (39.9008, -75.1675),   # Lincoln Financial Field
    "PIT00": (40.4468, -80.0158),   # Acrisure Stadium
    "SAO00": (-23.5453, -46.4742),  # Arena Corinthians, Sao Paulo
    "SDG00": (32.7831, -117.1196),  # Qualcomm Stadium
    "SEA00": (47.5952, -122.3316),  # Lumen Field
    "SFO01": (37.4030, -121.9700),  # Levi's Stadium
    "TAM00": (27.9759, -82.5033),   # Raymond James Stadium
    "WAS00": (38.9077, -76.8645),   # Northwest Stadium
}


WEATHER_COLUMNS: tuple[str, ...] = ("wx_outdoor", "wx_wind", "wx_wind_10", "wx_cold", "wx_precip")
PRECIP = re.compile(r"rain|snow|shower|drizzle|sleet|flurr", re.I)
NOT_PRECIP = re.compile(r"chance|no rain|0 ?%|0 percent", re.I)
FORECAST_PRECIP_MM = 1.0


def precip_flag(text: pd.Series) -> pd.Series:
    """1.0 / 0.0 from nflverse play-by-play weather text ("Rain Temp: 45 F ..."); NaN when blank."""
    t = text.fillna("").astype(str)
    cond = t.str.split(r"Temp|Humidity|Wind", n=1, regex=True).str[0]
    flag = cond.str.contains(PRECIP) & ~cond.str.contains(NOT_PRECIP)
    return flag.astype(float).where(t.ne(""), np.nan)


def _frame(index, outdoor, wind, temp, precip) -> pd.DataFrame:
    outdoor = np.asarray(outdoor, bool)
    wind, temp, precip = (np.asarray(x, float) for x in (wind, temp, precip))
    return pd.DataFrame({
        "wx_outdoor": outdoor.astype(float),
        "wx_wind": np.where(outdoor, wind, 0.0),
        "wx_wind_10": np.where(outdoor, np.maximum(wind - 10, 0), 0.0),
        "wx_cold": np.where(outdoor, np.maximum(40 - temp, 0), 0.0),
        "wx_precip": np.where(outdoor, precip, 0.0),
    }, index=index)


def recorded_table(raw_games: pd.DataFrame, weather_text: pd.DataFrame | None) -> pd.DataFrame:
    """game_id -> recorded weather features. ``raw_games``: nflverse games.csv rows (roof, stadium_id, temp, wind)."""
    g = raw_games[["game_id", "roof", "stadium_id", "temp", "wind"]].drop_duplicates("game_id")
    if weather_text is not None and len(weather_text):
        g = g.merge(weather_text[["game_id", "weather"]].drop_duplicates("game_id"), on="game_id", how="left")
    else:
        g = g.assign(weather=np.nan)
    roof = g["roof"].astype("string").str.lower()
    outdoor = roof.eq("outdoors").fillna(False) | (roof.isna() & g["stadium_id"].isin(set(STADIUMS)))
    return _frame(g["game_id"].to_numpy(), outdoor.to_numpy(), pd.to_numeric(g["wind"], errors="coerce"),
                  pd.to_numeric(g["temp"], errors="coerce"), precip_flag(g["weather"]))


def forecast_table(forecasts: pd.DataFrame) -> pd.DataFrame:
    """game_id -> forecast weather features from ``data.weather.game_forecasts`` output (rows with a forecast)."""
    f = forecasts[forecasts["fc_wind_mph"].notna() | ~forecasts["outdoor"].astype(bool)]
    prec = np.where(f["fc_precip_mm"].notna(), (f["fc_precip_mm"] >= FORECAST_PRECIP_MM).astype(float), np.nan)
    return _frame(f["game_id"].to_numpy(), f["outdoor"].astype(bool).to_numpy(), f["fc_wind_mph"],
                  f["fc_temp_f"], prec)


class WeatherFeatures:
    """Weather columns for game rows: forecast where supplied, else recorded."""

    def __init__(self, recorded: pd.DataFrame | None = None, forecasts: pd.DataFrame | None = None):
        self.recorded = recorded if recorded is not None else default_recorded()
        self.forecast = forecast_table(forecasts) if forecasts is not None and len(forecasts) else None

    def features(self, rows: pd.DataFrame) -> pd.DataFrame:
        ids = rows["game_id"].to_numpy()
        out = self.recorded.reindex(ids)
        if self.forecast is not None:
            fc = self.forecast.reindex(ids)
            has = fc["wx_outdoor"].notna().to_numpy()
            out.loc[has] = fc.loc[has].to_numpy()
        out.index = rows.index
        return out[list(WEATHER_COLUMNS)].astype(float)


_RECORDED: pd.DataFrame | None = None


def default_recorded() -> pd.DataFrame:
    """Recorded table from the cached nflverse games.csv and the play-by-play weather panel (loaded once)."""
    global _RECORDED
    if _RECORDED is None:
        from engine.hawk.games import read_raw
        from engine.hawk.panels import load_weather_panel

        _RECORDED = recorded_table(read_raw(), load_weather_panel())
    return _RECORDED


def set_recorded(table: pd.DataFrame | None) -> None:
    """Override (tests) or reset the cached recorded table."""
    global _RECORDED
    _RECORDED = table


# ------------------------------------------------------------------ archived (day-ahead) forecasts
FC_HOURS = 4            # kickoff .. kickoff + 3 h
FC_PRECIP_MM = 1.0


def archived_forecasts(games: pd.DataFrame, fc_dir: str | Path, raw_games: pd.DataFrame | None = None) -> pd.DataFrame:
    """Day-ahead forecasts for ``games`` in the shape ``forecast_table`` reads (games with a forecast only).

    Same arithmetic as Market Hawk's ``weather_backtest.forecast_features`` + ``segment_oof.archived_forecasts`` with
    ``FC_HOURS = 4``: outdoor = nflverse roof "outdoors"; window = the hours kickoff .. kickoff + 3 h of the
    ``*_previous_day1`` columns; precipitation is stored as the 0/1 flag (sum >= 1.0 mm), and temperature as
    ``40 - cold`` when cold, else 60 F, because the models only use "degrees below 40".
    """
    if raw_games is None:
        from engine.hawk.games import read_raw

        raw_games = read_raw()
    raw = raw_games[["game_id", "stadium_id"]]
    g = games[["game_id", "roof", "kickoff_utc"]].merge(raw, on="game_id", how="left")
    outdoor = g["roof"].astype("string").str.lower().eq("outdoors").fillna(False)
    vals = {}
    for sid, grp in g[outdoor].groupby("stadium_id"):
        f = Path(fc_dir) / f"{sid}.json.gz"
        if not f.exists():
            continue
        h = pd.DataFrame(json.load(gzip.open(f, "rt"))["hourly"])
        h["time"] = pd.to_datetime(h["time"], utc=True)
        h = h.set_index("time").sort_index()
        for gid, k in zip(grp["game_id"], grp["kickoff_utc"]):
            k = k.floor("h")
            w = h.loc[k:k + pd.Timedelta(hours=FC_HOURS - 1)]
            if len(w) < FC_HOURS or w.isna().any().any():
                continue
            vals[gid] = (w["wind_speed_10m_previous_day1"].mean(), w["temperature_2m_previous_day1"].mean(),
                         float(w["precipitation_previous_day1"].sum() >= FC_PRECIP_MM))
    out = pd.DataFrame(index=g["game_id"].to_numpy(), columns=list(WEATHER_COLUMNS), dtype=float)
    out["wx_outdoor"] = outdoor.to_numpy(float)
    for c in ("wx_wind", "wx_wind_10", "wx_cold", "wx_precip"):
        out.loc[~outdoor.to_numpy(), c] = 0.0
    if vals:
        v = pd.DataFrame.from_dict(vals, orient="index", columns=["wind", "temp", "precip"])
        out.loc[v.index, "wx_wind"] = v["wind"]
        out.loc[v.index, "wx_wind_10"] = np.maximum(v["wind"] - 10, 0)
        out.loc[v.index, "wx_cold"] = np.maximum(40 - v["temp"], 0)
        out.loc[v.index, "wx_precip"] = v["precip"]
    fc = pd.DataFrame({"game_id": out.index, "outdoor": out["wx_outdoor"].eq(1).to_numpy(),
                       "fc_wind_mph": out["wx_wind"].to_numpy(float),
                       "fc_temp_f": (40 - out["wx_cold"]).where(out["wx_cold"] > 0, 60.0).to_numpy(float),
                       "fc_precip_mm": out["wx_precip"].to_numpy(float)})
    return fc[fc.outdoor & fc.fc_wind_mph.notna()].reset_index(drop=True)
