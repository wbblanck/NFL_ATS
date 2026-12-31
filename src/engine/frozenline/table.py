"""TabPFN's chance, looked up from a table computed before the week's first lock (it cannot run on GitHub; docs/frozen_line_tracking.md)."""
from __future__ import annotations

import itertools
import json

import numpy as np

from engine import config
from engine.frozenline.chance import fair_margin

AXES = ("now", "dh", "v3", "c")


def load(season: int, week: int) -> dict:
    p = config.ROOT / "data" / "frozen_line" / f"tabpfn_{season}_w{week:02d}.json"
    return json.loads(p.read_text()) if p.exists() else {}


def lookup(t: dict, line: float, now: float, h: float, v3: float, c: float) -> float | None:
    """Straight-line interpolation between grid points; an input beyond the grid is held at its edge. None if the pool line is not
    the one the table was made for."""
    if t is None or float(t["line"]) != float(line):
        return None
    at = {"now": now, "dh": h - fair_margin(now, .5, t["total"]), "v3": v3, "c": c}
    p = np.array(t["p"]).reshape([len(t[a]) for a in AXES])
    side = []
    for a in AXES:
        g = t[a]
        x = min(max(at[a], g[0]), g[-1])
        i = min(int(np.searchsorted(g, x, side="right")) - 1, len(g) - 2)
        f = (x - g[i]) / (g[i + 1] - g[i])
        side.append(((i, 1 - f), (i + 1, f)))
    return float(sum(p[tuple(i for i, _ in k)] * np.prod([f for _, f in k]) for k in itertools.product(*side)))
