"""Chance that the home team covers a line, from the late market (numpy only). Fitted numbers are frozen in params.json.

Spreads are the home team's spread (negative = home favored). `mu` is the centre of the home margin distribution, which has extra
weight on key numbers. Same arithmetic as the research code that was scored (docs/frozen_line_tracking.md)."""
from __future__ import annotations

import json
from pathlib import Path
from statistics import NormalDist

import numpy as np

PARAMS = json.loads((Path(__file__).parent / "params.json").read_text())
W = np.array(PARAMS["key_weights"])
M, MU = np.arange(-70, 71), np.arange(-30, 30.001, .05)
MARGIN = 1.0476                   # a -110 / -110 market's built-in margin


def sigma(total) -> float:
    t = 45.0 if total is None or not np.isfinite(total) else float(total)
    return float(13.2 * np.sqrt(np.clip(t, 34, 60) / 45.0))


def _pmf(mu, sig: float) -> np.ndarray:
    q = W[np.abs(M)] * np.exp(-.5 * ((M[None] - np.atleast_1d(mu)[:, None]) / sig) ** 2)
    return q / q.sum(1, keepdims=True)


def _cover(q: np.ndarray, spread: float) -> np.ndarray:
    a, b = q[:, M > -spread].sum(1), q[:, M < -spread].sum(1)       # a push is dropped
    return a / (a + b)


def p_cover(mu: float, line: float, total) -> float:
    return float(_cover(_pmf(mu, sigma(total)), line)[0])


def fair_margin(spread: float, p: float, total) -> float:
    """The margin centre at which `spread` covers with chance `p`."""
    return float(np.interp(p, _cover(_pmf(MU, sigma(total)), spread), MU))


def price_chance(decimal) -> float:
    """Home cover chance in a book's price, with the standard margin removed; even when the price is missing or not a main line."""
    try:
        d = float(decimal)
    except (TypeError, ValueError):
        return .5
    return 1 / d / MARGIN if 1.5 <= d <= 3 else .5


def logit(p: float) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return float(np.log(p / (1 - p)))


def fair_c(line: float, h: float, c: float, total) -> float:
    b = PARAMS["fair_c"]
    return p_cover(-line + b[0] * (h + line) + b[1] * (c - h), line, total)


def path(line: float, h: list[float], total) -> float:
    """h: fair margins at Tuesday noon, 72, 24 and 3 hours before kickoff, and at the pick."""
    d = [h[0] + line] + [b - a for a, b in zip(h, h[1:])]
    return p_cover(-line + float(np.dot(d, PARAMS["path"])), line, total)


def logistic(line: float, now: float, p0: float, c: float, v3: float | None) -> float:
    """The fair chance nudged by five inputs. The 24-hour move and the moneyline gap are not collected in 2026: left at average."""
    k = PARAMS["logit"]
    x = {"mv": now - line, "v3n": None if v3 is None else v3 + now, "Cn": c + now}
    z = sum(b * (x[n] - m) / s for n, m, s, b in zip(k["cols"], k["mean"], k["sd"], k["coef"]) if x.get(n) is not None)
    return float(1 / (1 + np.exp(-(logit(p0) + z))))


def as_margin(p: float, line: float, total, tie: bool = False) -> float:
    """The margin the tracking file stores: above -line exactly when the model takes the home team."""
    if tie or round(p, 5) == .5:
        return -line
    return -line + sigma(total) * NormalDist().inv_cdf(min(max(p, .001), .999))
