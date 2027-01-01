import sys, json, time, os
from bench import *
from sklearn.linear_model import RidgeCV, HuberRegressor
from sklearn.pipeline import Pipeline
GRID=np.logspace(1,5,17)
def rcv(alpha=None):
    return Pipeline([("i",SimpleImputer(strategy="median",keep_empty_features=True)),("s",StandardScaler()),("ridge",RidgeCV(alphas=GRID))])
def plain(a):
    return Pipeline([("i",SimpleImputer(strategy="median",keep_empty_features=True)),("s",StandardScaler()),("ridge",Ridge(alpha=a))])
_b={}
def base(d,k="v2"):
    f=f"/tmp/lab/math/base_{k}.parquet"
    if k not in _b:
        if not os.path.exists(f): walk(d,V2 if k=="v2" else V3).to_frame().to_parquet(f)
        _b[k]=pd.read_parquet(f).pred
    return _b[k]
def log(d,name,p,ref="v2",note=""):
    b=base(d,ref)
    print("\n##",name,note); s=score(d,p,show=False); 
    import io,contextlib
    with contextlib.redirect_stdout(io.StringIO()): c=compare(d,b,p)
    line=f"- {name} | mae {s['mae']:.3f} rmse {s['rmse']:.3f} | open {s['ats_open']} close {s['ats_close']} | vs {ref}: d_mae {c['d_mae']:+.3f} (z {c['z_abs']:+.1f}) d_mse {c['d_mse']:+.2f} (z {c['z_sq']:+.1f}) | changed picks {c['b_wins']}-{c['a_wins']} {note}"
    print(line); open("/tmp/lab/math/log.md","a").write(line+"\n"); p.to_frame("pred").to_parquet(f"/tmp/lab/math/p_{name}.parquet")
    return p
SIDE=["elo","pf_l8","pa_l8","pf_std","pa_std","pf_prev","pa_prev","rest","off_epa_l8","def_epa_l8","off_epa_ewm","def_epa_ewm","off_pass_epa_ewm","def_pass_epa_ewm","qb_out","qb_epa"]
def sym(d):
    """difference form; season-to-date averages shrunk to last season with k=4 games"""
    x=d.copy()
    for h in ("home","away"):
        x[f"f_{h}_qb_out"]=x[f"f_{h}_qb_out"].fillna(0)
        for s in ("pf","pa"):
            g=x[f"f_{h}_gp_season"]; pv=x[f"f_{h}_{s}_prev"].fillna(x.f_level); pv=x.f_level+0.5*(pv-x.f_level)
            x[f"f_{h}_{s}_shr"]=(g*x[f"f_{h}_{s}_std"].fillna(0)+4*pv)/(g+4)
    for s in SIDE+["pf_shr","pa_shr"]:
        x["g_"+s]=x[f"f_home_{s}"]-x[f"f_away_{s}"]
    x["g_dome_hfa"]=x.f_is_dome
    return x
DIFF=["g_"+s for s in SIDE if s not in("pf_std","pa_std","elo")]+["g_pf_shr","g_pa_shr","f_kalman","f_elo_fair","f_neutral","f_div_game","f_league_margin_l256"]
