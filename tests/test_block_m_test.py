import importlib.util
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location(
    "bmt", Path(__file__).resolve().parents[1] / "scripts" / "audit_B" / "block_m_test.py")
bmt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bmt)


def test_slope_recovers_known_effect():
    rng = np.random.default_rng(1)
    m = rng.normal(0, 1.4, 4000)
    r = -0.8 * m + rng.normal(0, 12.8, 4000)
    t = bmt.slope_test(m, r)
    assert abs(t["b"] + 0.8) < 0.5 and t["p_two_sided"] < 0.05 and t["n"] == 4000


def test_null_has_no_effect_and_wide_interval():
    rng = np.random.default_rng(2)
    m = rng.normal(0, 1.4, 270)
    r = rng.normal(0, 12.8, 270)
    t = bmt.slope_test(m, r)
    assert t["ci95"][0] < 0 < t["ci95"][1] and t["se"] > 0.4
