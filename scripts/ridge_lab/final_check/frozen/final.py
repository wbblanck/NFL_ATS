"""Candidate for the one final check. Usage: from final import candidate; p = candidate(d, seasons, weather=False)
d = the bench table (any seasons). No current-week line is read: only closing lines and results of games already labelled."""
from lib import *
import kal
KP=[0.869,1.785,0.61,2.3,4.502]   # weekly drift, off-season drift, carry-over, line sd, result sd: tuned on 2001-2009 only
def candidate(d, seasons=range(2010,2022), weather=False):
    full=json.load(open("/tmp/lab/math/kal_params.json"))
    s=sym(d); s["k_mkt"]=kal.run(kal.prep(d),*full,last=int(d.season.max()))
    s["tb"]=0.25*s.margin-0.75*s.close
    cols=DIFF+["k_mkt"]+([c for c in V3 if "_wx_" in c] if weather else [])
    return walk(s,cols,seasons=seasons,make=rcv,alpha=1.0,target="tb")   # alpha arg ignored: rcv picks by leave-one-out
if __name__=="__main__":
    d=load(); p=candidate(d); old=pd.read_parquet("p_diff_mkt_target_w0.25.parquet").pred; print("repro",(p-old).abs().max(), len(DIFF)+1,"inputs")
    # leak test: corrupt every line and score from 2015 week 8 on; week-8 predictions must not move
    e=d.copy(); m=(e.season>2015)|((e.season==2015)&(e.week>=8)); rng=np.random.default_rng(0)
    e.loc[m,"close"]=rng.normal(0,20,m.sum()); e.loc[m,"margin"]=rng.normal(0,40,m.sum()); e.loc[m,"open"]=rng.normal(0,20,m.sum())
    q=candidate(e,[2015]); i=d.game_id[(d.season==2015)&(d.week<=8)&(d.game_type=="REG")]; j=d.game_id[(d.season==2015)&(d.week==9)&(d.game_type=="REG")]
    print("leak test wk<=8 max diff",(p[i]-q[i]).abs().max()," wk9 (should move)",(p[j]-q[j]).abs().max())
    compare(d,pd.read_parquet("p_v2_loo.parquet").pred,p); compare(d,base(d,"v3"),p)
    x=d.set_index("game_id").loc[p.index]; r=x.margin+x.open; z=p+x.open; print("open mae same games",r.abs().mean(), "C mae same",(p-x.margin)[x.open.notna()].abs().mean(),"v2",(base(d)-x.margin)[x.open.notna()].abs().mean())
