"""Pattern C on 2026, a separate look written after the 2022-2024 check passed and before 2026 was scored. Reported only.
Same rule and cutoffs (disagree, recorded wind > 6, qd >= 1 on Ridge's side), pool line. The input differs in two ways, both forced:
qd uses the quarterback who started (known before kickoff; the depth-chart format changed), and 2025 is not read, so quarterback and team
histories skip a season. The previous-season league mean for 2026 is therefore 2024's. Only this one version is run.
    python season2026.py <disagree table> <bench table>"""
import os
import subprocess
import sys
import tempfile

FZ = "/tmp/lab/stats/frozen"
os.environ["RIDGE_LAB"], os.environ["MAXS"] = sys.argv[2], "2024"
src = open(FZ + "/football_candidate.py").read()
new = src.replace("range(1999,MAXS+1)])", "[*range(1999,2025),2026]])").replace("mu.get(s-1,mu[1999])", "mu.get(2024 if s==2026 else s-1,mu[1999])")
assert new.count("[*range(1999,2025),2026]") == 1 and new.count("2024 if s==2026") == 1
tmp = tempfile.mkdtemp()
open(tmp + "/fb2026.py", "w").write(new)
sys.path[:0] = [tmp, FZ]
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import bench  # noqa: E402
import fb2026 as fb  # noqa: E402

fb.HERE, fb.MAXS = "/tmp/lab/stats/dl/", 2026
p = fb.HERE + "pbp_2026.parquet"
if not os.path.exists(p):
    subprocess.run(["curl", "-sfL", "--retry", "3", "-o", p, fb.REL + "pbp/play_by_play_2026.parquet"], check=True)
g = pd.read_csv(fb.G + "nflverse_games.csv")
g[g.season != 2025].to_csv(tmp + "/nflverse_games.csv", index=False)
fb.G = tmp + "/"
B = bench.load()
assert not (B.season == 2025).any()
q = fb.make("actual", B).set_index("game_id").qd
x = pd.read_parquet(sys.argv[1])
x = x[(x.src == "pool") & ~x.push].copy()
x["qd"] = x.game_id.map(q)
print(len(x), "games; no wind value", int(x.f_wx_wind.isna().sum()), "; no qd", int(x.qd.isna().sum()))
kn = int(x.kn_right.sum())
for v in ("v2", "v3"):
    s = np.where(x[v + "_home"], 1, -1)
    k = x["disagree_" + v] & (x.f_wx_wind > 6) & (s * x.qd >= 1)
    w, n = int((~x.kn_right[k]).sum()), int(k.sum())
    print(f"Ridge {v}: disagree {int(x['disagree_' + v].sum())}; switched {n}: {w}-{n - w}; Key-number {kn}-{len(x) - kn} -> {kn + 2 * w - n}-{len(x) - kn - 2 * w + n}")
    print(x[k][["game_id", "line", "close", "qd", "f_wx_wind", "margin", "kn_right"]].round(1).to_string(index=False))
