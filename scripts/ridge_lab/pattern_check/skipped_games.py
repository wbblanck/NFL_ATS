"""Pattern C on the outdoor games both earlier runs skipped because nflverse had no recorded wind (116 in 2022-2024, 112 in 2026).
Written and committed before any of them was scored. Found after the 2022-2024 pass, so this is a follow-up, not the registered check.
Missing wind is read from the official play-by-play weather text ("Wind: NW 8 mph"; "calm" = 0), which exists for all of them and falls on
the same side of 6 mph as the recorded wind in 93% of 998 games that have both. Rule and cutoffs unchanged; Ridge v2 is the measure; qd as in
each earlier run (depth chart 2022-2024, actual starter 2026); asb opener 2022-2024, pool line 2026. One run.
    python skipped_games.py <disagree table> <bench table> <2022-24 csv from final_check.py> <folder of full play-by-play files>"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binom

src = (Path(__file__).parent / "season2026.py").read_text().split("x = pd.read_parquet(sys.argv[1])")[0]
exec(src)                                                     # gives q: the 2026 quarterback values, built exactly as before
t = pd.read_parquet(sys.argv[1])
dc = pd.read_csv(sys.argv[3]).set_index("game_id").qd
w = pd.concat([pd.read_parquet(f"{sys.argv[4]}/{s}.parquet", columns=["game_id", "weather"]).groupby("game_id").weather.first()
               for s in (2022, 2023, 2024, 2026)])


def wind(s):
    s = s if isinstance(s, str) else ""
    m = re.search(r"wind:?\s*[^0-9]*?(\d+)", s or "", re.I)
    return float(m[1]) if m else (0.0 if re.search("calm", s or "", re.I) else np.nan)


x = t[((t.src == "asb") & (t.season <= 2024)) | (t.src == "pool")].copy()
x = x[~x.push]
x["qd"] = np.where(x.season == 2026, x.game_id.map(q), x.game_id.map(dc))
miss = x.f_wx_wind.isna()
x["w2"] = np.where(miss, x.game_id.map(w).map(wind), x.f_wx_wind)
print("skipped games:", x[miss].groupby("season").size().to_dict(), "still without wind:", int(x.w2.isna().sum()))
for v in ("v2", "v3"):
    s = np.where(x[v + "_home"], 1, -1)
    k = x["disagree_" + v] & (x.w2 > 6) & (s * x.qd >= 1)
    for name, part in (("earlier runs", ~miss), ("skipped games", miss), ("all", miss | ~miss)):
        r = (~x.kn_right)[k & part]
        by = r.groupby(x.season).agg(["sum", "size"])
        n, a = len(r), int(r.sum())
        print(f"Ridge {v} {name:13s}: {a}-{n - a}, one-sided p {binom.sf(a - 1, n, .5) if n else 1:.3f} |",
              ", ".join(f"{i}: {int(b['sum'])}-{int(b['size'] - b['sum'])}" for i, b in by.iterrows()))
