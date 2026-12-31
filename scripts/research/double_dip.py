"""Double Dip on the pool lines (research only; nothing here picks, writes data/predictions or feeds the dashboard).

    python scripts/research/double_dip.py fit <season> <out folder> [forecast folder]
    python scripts/research/double_dip.py grade <out folder> <rebuilt_pool_lines_2018_2022.csv>

margin = 0.25 ridge_v3 + 0.50 xgb_v3 + 0.25 xgb_v3_huber (c5 reweighted). No-weather version: the same weights on
ridge_v2 and the two XGBoost models without WEATHER_COLUMNS. Home covers when margin > -spread.

Rules fixed before 2018-2022 was scored: the weights are not touched; the main number is the weather version's W-L against
50% on the rebuilt Tuesday-noon lines, 2018-2022 (the weights were chosen on 2026, so 2026 cannot test them); second, its
W-L on the games where it and c5 pick different sides. 2025 is never read (the ported loader drops it).
"""
import sys
from pathlib import Path

import pandas as pd
from scipy.stats import binomtest

from engine.hawk import games as G
from engine.hawk.external import EXTERNAL_COLUMNS
from engine.hawk.models import XGBModel, WeatherXGB, build_component
from engine.hawk.walkforward import run_walkforward
from engine.hawk.weather import archived_forecasts

HUBER = dict(objective="reg:pseudohubererror", huber_slope=10.0)


class NoWeatherXGB(XGBModel):
    """xgb_v3's settings and features without the weather columns; WeatherXGB's rule for the Huber starting value."""
    _make = WeatherXGB._make


def share_training_features(models: list) -> None:
    """Build each week's training features once (weather model, a superset of the others' columns) instead of once per model."""
    build, memo = models[0]._train_features, {}

    def cached(hist, rows):
        key = (len(hist), hist.label_available_at_utc.max())
        if key not in memo:
            memo.clear()
            memo[key] = build(hist, rows)
        return memo[key]
    for m in models:
        m._train_features = cached


def fit(season: int, out: Path, forecast_dir: str | None) -> None:
    g = G.load_games()
    g = g[(g.season < season) | ((g.season == season) & g.home_score.notna())].reset_index(drop=True)
    models = [build_component("ridge_v2"), NoWeatherXGB(model_id="xgb_nw", extra=EXTERNAL_COLUMNS),
              NoWeatherXGB(HUBER, "xgb_huber_nw", EXTERNAL_COLUMNS)]
    if season != 2026 or forecast_dir:              # 2026 weather models need the day-ahead forecasts
        fc = archived_forecasts(g[g.season == season], forecast_dir) if forecast_dir else None
        models = [build_component(m, fc) for m in ("ridge_v3", "xgb_v3", "xgb_v3_huber", "xgb_v3_shallow")] + models
    share_training_features(models)
    p = run_walkforward(g, models, [season])
    p.pivot(index="game_id", columns="model_id", values="pred_margin").to_parquet(out / f"components_{season}.parquet")
    print(season, len(p) // len(models), "games")


def combine(w: pd.DataFrame) -> pd.DataFrame:
    o = pd.DataFrame({"double_dip_nw": .25 * w.ridge_v2 + .5 * w.xgb_nw + .25 * w.xgb_huber_nw, "ridge_v2": w.ridge_v2})
    if "ridge_v3" in w:
        o["double_dip"] = .25 * w.ridge_v3 + .5 * w.xgb_v3 + .25 * w.xgb_v3_huber
        o["c5"] = (w.ridge_v3 + w.xgb_v3 + w.xgb_v3_huber + w.xgb_v3_shallow) / 4
        o["ridge_v3"], o["xgb_v3_huber"] = w.ridge_v3, w.xgb_v3_huber
    return o


def record(ok: pd.Series) -> str:
    w, n = int(ok.sum()), len(ok)
    return f"{w}-{n - w} ({w / n:.1%}, p={binomtest(w, n).pvalue:.2f})" if n else "0-0"


def report(name: str, x: pd.DataFrame, cols: list[str]) -> None:
    """x: spread, margin (home minus away) and one predicted margin per column."""
    push = x.margin == -x.spread
    print(f"\n{name}: {len(x)} games, {int(push.sum())} pushes dropped")
    x = x[~push]
    home = x.margin > -x.spread
    side = pd.DataFrame({c: x[c] > -x.spread for c in cols})
    for c in cols:
        ok = side[c] == home
        by = "" if x.season.nunique() == 1 else " | " + ", ".join(
            f"{s} {int(v.sum())}-{int((~v).sum())}" for s, v in ok.groupby(x.season))
        print(f"  {c:14s} {record(ok)}  margin error {(x[c] - x.margin).abs().mean():.2f}{by}")
    print(f"  line margin error {(x.margin + x.spread).abs().mean():.2f}; always away {record(~home)}")
    for a in [c for c in ("double_dip", "double_dip_nw") if c in cols]:
        for b in cols:
            d = side[a] != side[b]
            if a != b and d.any():
                print(f"  {a} differs from {b} on {int(d.sum())}: {a} {record((side[a] == home)[d])}")


def stored_2026() -> pd.DataFrame:
    """The committed rows, live where live: xgb_v3 = 2 blend_rx3 - ridge_v3, so Double Dip follows exactly."""
    r = pd.read_csv("data/predictions/imported_models.csv").sort_values("generated_at").drop_duplicates(["game_id", "model_id"])
    w = r.pivot(index="game_id", columns="model_id", values="pred_home_margin")
    w["double_dip"] = .25 * w.ridge_v3 + .5 * (2 * w.blend_rx3 - w.ridge_v3) + .25 * w.xgb_v3_huber
    return w[["double_dip", "c5", "ridge_v3", "ridge_v2", "xgb_v3_huber", "blend_rx3"]]


def grade(out: Path, rebuilt: str) -> None:
    g = G.load_games().set_index("game_id")
    res = pd.DataFrame({"season": g.season, "week": g.week, "margin": g.home_score - g.away_score}).dropna()
    pool = pd.read_csv("data/lines/league_lines.csv").drop_duplicates("game_id", keep="last").set_index("game_id").spread
    s = stored_2026()
    report("2026 weeks 1-16, real pool lines, committed rows", s.join(res, how="inner").join(pool.rename("spread"), how="inner"), list(s))
    f = combine(pd.read_parquet(out / "components_2026.parquet"))
    x = f.join(res, how="inner").join(pool.rename("spread"), how="inner")
    report("2026 weeks 1-16, real pool lines, full rerun", x, list(f))
    if "double_dip" in f:
        j = f.join(s, rsuffix="_stored", how="inner")
        d = (j.double_dip - j.double_dip_stored).abs()
        print(f"  rerun vs committed Double Dip: {int((d < 1e-9).sum())} of {len(d)} games identical, largest gap {d.max():.2f}")
    line = pd.read_csv(rebuilt).set_index("game_id").rebuilt_pool.dropna().rename("spread")
    f = combine(pd.concat([pd.read_parquet(out / f"components_{s}.parquet") for s in range(2018, 2023)]))
    report("2018-2022, rebuilt Tuesday-noon lines (stand-ins)", f.join(res, how="inner").join(line, how="inner"), list(f))


if __name__ == "__main__":
    if sys.argv[1] == "fit":
        fit(int(sys.argv[2]), Path(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None)
    else:
        grade(Path(sys.argv[2]), sys.argv[3])
