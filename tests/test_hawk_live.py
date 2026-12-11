"""Live-run forecast arithmetic for the ported Market Hawk models (engine.hawk.live)."""
import pytest

pd = pytest.importorskip("pandas")
pytest.importorskip("sklearn")
pytest.importorskip("scipy")

from engine.hawk import live  # noqa: E402


def _saved(temp, wind, rain, start="2026-12-11T00:00"):
    t = pd.date_range(start, periods=8, freq="h").strftime("%Y-%m-%dT%H:%M").tolist()
    return {"stadiums": ["BOS00"], "data": [{"hourly": {"time": t, "temperature_2m": temp, "wind_speed_10m": wind,
                                                         "precipitation": rain}}]}


def _wk(roof="outdoors"):
    return pd.DataFrame({"game_id": ["g1"], "roof": [roof], "kickoff_utc": [pd.Timestamp("2026-12-11 01:15", tz="UTC")],
                         "stadium_id": ["BOS00"]})


def test_window_is_kickoff_to_kickoff_plus_three_hours_with_flag_and_cold_rule():
    # hours 01..04 are the window; hour 00 and 05+ must not count
    s = _saved([99, 30, 32, 34, 36, 99, 99, 99], [99, 10, 12, 14, 16, 99, 99, 99], [9, 0, 0.5, 0.5, 0, 9, 9, 9])
    r = live.live_forecast_frame(_wk(), s).iloc[0]
    assert r.fc_wind_mph == pytest.approx(13.0) and r.fc_temp_f == pytest.approx(33.0) and r.fc_precip_mm == 1.0


def test_mild_weather_uses_sixty_and_light_rain_is_not_a_flag():
    s = _saved([50] * 8, [5] * 8, [0.2] * 8)
    r = live.live_forecast_frame(_wk(), s).iloc[0]
    assert r.fc_temp_f == 60.0 and r.fc_precip_mm == 0.0       # 4 x 0.2 mm = 0.8 mm < 1 mm


def test_domes_unknown_stadiums_and_short_windows_are_skipped():
    s = _saved([40] * 8, [5] * 8, [0] * 8)
    assert live.live_forecast_frame(_wk("dome"), s).empty
    assert live.live_forecast_frame(_wk().assign(stadium_id="XXX00"), s).empty
    short = _saved([40] * 8, [5] * 8, [0] * 8, start="2026-12-11T03:00")      # window runs past the end of the data
    assert live.live_forecast_frame(_wk(), short).empty


def test_a_partly_played_week_gives_rows_only_for_the_unplayed_games():
    wk = pd.DataFrame({"game_id": ["thu", "sun"], "home_score": [24.0, float("nan")]})
    assert live.unplayed(wk).game_id.tolist() == ["sun"]
    with pytest.raises(SystemExit, match="already finished"):
        live.unplayed(wk.iloc[:1])
