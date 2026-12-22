import pytest

from engine.data import nflverse


def test_retries_then_succeeds(monkeypatch):
    monkeypatch.setattr(nflverse.time, "sleep", lambda s: None)
    calls = []

    def flaky(**kw):
        calls.append(kw)
        if len(calls) < 3:
            raise ConnectionError("404 Not Found")
        return "ok"

    assert nflverse._with_retries(flaky, attempts=5, x=1) == "ok"
    assert len(calls) == 3 and calls[0] == {"x": 1}


def test_raises_after_last_attempt(monkeypatch):
    monkeypatch.setattr(nflverse.time, "sleep", lambda s: None)

    def always(**kw):
        raise ConnectionError("down")

    with pytest.raises(ConnectionError):
        nflverse._with_retries(always, attempts=3)
