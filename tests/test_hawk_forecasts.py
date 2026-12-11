"""Forecast downloader for the ported models: batching, per-stadium files and the saved live format (no network)."""
import gzip
import json

import pytest

pytest.importorskip("pandas")
pytest.importorskip("sklearn")
pytest.importorskip("scipy")

from engine.hawk import forecasts as F  # noqa: E402


def test_single_location_is_a_dict_and_many_are_a_list_and_a_count_mismatch_stops():
    assert F.split_locations({"a": 1}, ["BOS00"]) == [{"a": 1}]
    assert len(F.split_locations([{"a": 1}, {"a": 2}], ["BOS00", "CLE00"])) == 2
    with pytest.raises(SystemExit, match="got 1"):
        F.split_locations({"a": 1}, ["BOS00", "CLE00"])


def test_archive_writes_one_gzip_per_stadium_in_batches(tmp_path, monkeypatch):
    ids = [f"S{i:02d}" for i in range(11)]
    monkeypatch.setattr(F, "outdoor_stadiums", lambda season, week=None: ids)
    monkeypatch.setattr(F, "STADIUMS", {i: (40.0, -80.0) for i in ids})
    calls = []

    def fake_get(url):
        calls.append(url)
        n = url.split("latitude=")[1].split("&")[0].count(",") + 1
        return [{"hourly": {"time": ["2026-09-01T00:00"], "wind_speed_10m_previous_day1": [5.0]}}] * n

    assert F.fetch_archive(2026, "2026-12-10", tmp_path, get=fake_get) == 11
    assert len(calls) == 2 and "models=jma_gsm" in calls[0] and "end_date=2026-12-10" in calls[0]
    assert "wind_speed_unit=mph" in calls[0] and "temperature_unit=fahrenheit" in calls[0]
    assert json.load(gzip.open(tmp_path / "S10.json.gz", "rt"))["hourly"]["wind_speed_10m_previous_day1"] == [5.0]


def test_live_file_has_stadiums_data_and_fetch_time(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "outdoor_stadiums", lambda season, week=None: ["BOS00", "CLE00"])
    monkeypatch.setattr(F, "STADIUMS", {"BOS00": (42.0, -71.2), "CLE00": (41.5, -81.7)})
    F.fetch_live(2026, 14, tmp_path / "x.json", get=lambda url: [{"hourly": {"time": []}}, {"hourly": {"time": []}}])
    d = json.loads((tmp_path / "x.json").read_text())
    assert d["stadiums"] == ["BOS00", "CLE00"] and len(d["data"]) == 2 and d["fetched_utc"].endswith("Z")


def test_holdout_season_is_refused():
    with pytest.raises(SystemExit, match="holdout"):
        F.main(["archive", "--season", "2025", "--through", "2025-12-01", "--out", "x"])
