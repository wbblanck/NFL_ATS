import datetime as dt

import pandas as pd
import pytest

from engine.hawk import lockrun as L
from engine.picks import imported_models as im

UTC = dt.timezone.utc
T = lambda h, m=0, d=13: dt.datetime(2026, 12, d, h, m, tzinfo=UTC)


def _games():
    k = lambda h, m=0, d=13: pd.Timestamp(T(h, m, d))
    return pd.DataFrame({"game_id": ["a", "b", "c", "d", "e"], "week": [14] * 5,
                         "kickoff_utc": [k(18), k(18), k(21, 5), k(1, 20, 14), k(18)],
                         "home_score": [None, None, None, None, 20.0], "away_team": list("vwxyz"), "home_team": list("ABCDE")})


def test_due_is_unplayed_games_whose_lock_is_ahead_and_in_the_window_without_rows():
    g = _games()
    # now 12:00 ET = 17:00Z; the 18:00Z kickoffs lock at 17:45Z; window 55 -> up to 17:55Z
    d = L.due(g, T(17), 55, set())
    assert list(d.game_id) == ["a", "b"]                         # c locks 20:50Z, d the next day, e is played
    assert list(L.due(g, T(17), 55, {"a"}).game_id) == ["b"]      # a already has all five rows
    assert L.due(g, T(17, 46), 55, set()).empty                   # the lock has passed: never due, never written late
    assert list(L.due(g, T(20, 10), 75, set()).game_id) == ["c"]   # the 3:05 PM style 75-minute window
    assert list(L.due(g, T(17), 55, set()).lock_utc.dt.strftime("%H:%M")) == ["17:45", "17:45"]


def test_covered_needs_all_five_models_of_any_kind():
    rows = [{"game_id": "a", "model_id": m} for m in im.HAWK] + [{"game_id": "b", "model_id": "ridge_v3"}]
    assert L.covered(rows) == {"a"}


def test_sleep_until_waits_in_slices_and_returns_when_reached():
    clock = [pd.Timestamp(T(10))]
    slept = []
    L._sleep_until(pd.Timestamp(T(10, 2)), now=lambda: clock[0], sleep=lambda s: (slept.append(s), clock.__setitem__(0, clock[0] + pd.Timedelta(seconds=s))))
    assert slept == [30, 30, 30, 30] and clock[0] == pd.Timestamp(T(10, 2))
    L._sleep_until(pd.Timestamp(T(9)), now=lambda: clock[0], sleep=lambda s: pytest.fail("must not sleep"))


def test_retry_gives_up_at_the_deadline_and_never_returns_a_stale_result():
    clock = [pd.Timestamp(T(10))]
    adv = lambda s: clock.__setitem__(0, clock[0] + pd.Timedelta(seconds=s))
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise SystemExit("Open-Meteo did not answer")
        return "ok"
    assert L._retry(flaky, pd.Timestamp(T(11)), "x", now=lambda: clock[0], sleep=adv) == "ok" and len(calls) == 3
    with pytest.raises(SystemExit, match="no rows written"):
        L._retry(lambda: (_ for _ in ()).throw(SystemExit("429")), pd.Timestamp(T(10, 1)), "live forecast", now=lambda: clock[0], sleep=adv)


def test_a_brief_nflverse_404_is_retried_not_fatal(monkeypatch, tmp_path):
    clock = [pd.Timestamp(T(17))]
    sleep = lambda s: clock.__setitem__(0, clock[0] + pd.Timedelta(seconds=s))
    calls = {"games": 0, "panels": 0}

    def flaky(name):
        def f(*a, **k):
            calls[name] += 1
            if calls[name] < 3:
                raise OSError("404 Client Error: Not Found")
        return f
    monkeypatch.setattr(L.G, "download_games", flaky("games"))
    monkeypatch.setattr(L.panels, "download", flaky("panels"))
    monkeypatch.setattr(L.G, "load_games", lambda: _games().assign(season=2026, home_score=20.0))    # nothing left to play: stops after the refresh
    monkeypatch.setattr(L.im.store, "read_rows", lambda p: [])
    assert L.run(55, 25, 8, tmp_path, False, now=lambda: clock[0], sleep=sleep) == 0
    assert calls == {"games": 3, "panels": 3}
    monkeypatch.setattr(L.G, "download_games", lambda **k: (_ for _ in ()).throw(OSError("404")))
    with pytest.raises(SystemExit, match="no rows written"):
        L.run(55, 25, 8, tmp_path, False, now=lambda: clock[0], sleep=sleep)
