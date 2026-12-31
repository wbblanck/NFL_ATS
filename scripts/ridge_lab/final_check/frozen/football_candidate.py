"""Self-contained candidate. Usage (dev):  ./run.sh candidate.py
Final check: RIDGE_LAB=<table with 2022-24> MAXS=2024 ./run.sh candidate.py  (run dl_all() first; season 2025 is refused).
make(kind) -> table with columns qd, mkt, t (= margin - qd); then
  p = walk(d, [c for c in V2 if 'qb' not in c] + ['qd','mkt'], target='t', offset='qd', seasons=...)     # v2 form
  same + V3[-5:]                                                                                           # v3 form
kind='dc'  : first QB on the week's depth chart who is not Out/Doubtful before prediction time (conservative)
kind='actual': the QB who started (what the live listed-starter feed gives ~40 min before kickoff; a ceiling)"""
import os,subprocess
from bench import *
from engine_fr import fr
MAXS=int(os.environ.get('MAXS',2021)); assert MAXS<=2024
HERE='/tmp/lab/football/dl/'; G='/home/user/NFL_ATS/data/raw/hawk/'; REL='https://github.com/nflverse/nflverse-data/releases/download/'
ALPHA,CARRY,K,PRIOR,DEC,DROPBACKS,HL,LAM=.10,.5,200.,-.12,.97,35.,16.,.3
ns=lambda s:pd.to_datetime(s,utc=True).astype('datetime64[ns, UTC]').astype('int64').to_numpy()
def dl_all():
    for s in range(1999,MAXS+1):
        for o,u in ((f'pbp_{s}',f'pbp/play_by_play_{s}'),(f'dc_{s}',f'depth_charts/depth_charts_{s}')):
            if (s>=2001 or o[0]=='p') and not os.path.exists(HERE+o+'.parquet'):
                subprocess.run(['curl','-sfL','-o',HERE+o+'.parquet',REL+u+'.parquet'],check=True)
def make(kind='dc',d=None):
    d=(load() if d is None else d).copy(); d=d[d.season<=MAXS].reset_index(drop=True); T=ns(d.prediction_time_utc)
    g=pd.read_csv(G+'nflverse_games.csv');g=g[g.season<=MAXS].copy()
    lab=pd.Series(ns(d.label_available_at_utc),index=d.game_id).to_dict()
    g['label']=[lab.get(i,pd.Timestamp(x,tz='UTC').value+5*86400*10**9) for i,x in zip(g.game_id,g.gameday)]
    g['played']=g.home_score.notna(); L=g.set_index('game_id').label
    # ---- QB values
    pb=pd.concat([pd.read_parquet(f'{HERE}pbp_{s}.parquet',columns=['game_id','season','qb_dropback','qb_epa','id','rush','passer_player_id']) for s in range(1999,MAXS+1)])
    qbs=set(g.home_qb_id.dropna())|set(g.away_qb_id.dropna())|set(pb.passer_player_id.dropna().value_counts().loc[lambda v:v>50].index)
    q=pb[pb.id.isin(qbs)&((pb.qb_dropback==1)|(pb.rush==1))&pb.qb_epa.notna()].copy(); q['e']=q.qb_epa.clip(-4.5,4.5)
    mu=q.groupby('season').e.mean(); q['e']-=q.season.map(lambda s:mu.get(s-1,mu[1999]))      # previous season's league mean: no look-ahead
    q=q.groupby(['id','game_id']).agg(n=('e','size'),e=('e','sum')).reset_index(); q['label']=q.game_id.map(L); q=q.sort_values(['id','label'])
    P={i:(x.label.to_numpy(),x.n.to_numpy(float),x.e.to_numpy(float)) for i,x in q.groupby('id')}
    def val(i,t):
        if i not in P: return PRIOR
        l,n,e=P[i];m=np.searchsorted(l,t);w=DEC**np.arange(m-1,-1,-1.)
        return ((w*e[:m]).sum()+K*PRIOR)/((w*n[:m]).sum()+K)
    # ---- starters
    side=lambda s:pd.DataFrame({'game_id':g.game_id,'season':g.season,'label':g.label,'day':g.gameday,'fr':g[s+'_team'].map(fr),'qb':g[s+'_qb_id']})
    tg=pd.concat([side('home'),side('away')]).sort_values(['fr','day']); act=tg.set_index(['game_id','fr']).qb.to_dict()
    H={k:x for k,x in tg[tg.qb.notna()].groupby('fr')}
    OUT={};DC={}
    if kind=='dc':
        i=pd.read_parquet(G+'panels/injuries.parquet');i=i[(i.season<=MAXS)&i.report_status.isin(['Out','Doubtful'])]
        for s,w,t,p,x in zip(i.season.astype(int),i.week.astype(int),i.team,i.gsis_id,pd.to_datetime(i.date_modified,utc=True,errors='coerce')): OUT[(s,w,fr(t),p)]=-1 if pd.isna(x) else x.value
        for s in range(2001,MAXS+1):
            c=pd.read_parquet(f'{HERE}dc_{s}.parquet');c=c[(c.position=='QB')&c.depth_position.fillna('QB').str.contains('QB')&c.week.notna()&c.gsis_id.notna()]
            c=c.assign(r=pd.to_numeric(c.depth_team,errors='coerce')).sort_values('r',kind='stable')
            for w,t,p in zip(c.week.astype(int),c.club_code,c.gsis_id): DC.setdefault((s,w,fr(t)),[]).append(p)
    def one(gid,f,t,s,w):
        x=H[f];m=int(np.searchsorted(x.label.to_numpy(),t));h=x.iloc[max(0,m-30):m];prev=h.qb.iloc[-1] if m else None
        if kind=='actual': st=act.get((gid,f))
        else:
            c=DC.get((s,w,f)) or [prev]; ok=[p for p in c if OUT.get((s,w,f,p),T.max()+1)>=t]; st=(ok or c[-1:])[0]
        if not isinstance(st,str): st=prev
        n=len(h);wt=ALPHA*(1-ALPHA)**np.arange(n-1,-1,-1.)*CARRY**(s-h.season.to_numpy()); v={p:val(p,t) for p in set(h.qb)}
        return DROPBACKS*(val(st,t)-(wt*np.array([v[p] for p in h.qb])).sum()) if n else 0.
    Z=[(a,fr(b),fr(c),t,s,w) for a,b,c,t,s,w in zip(d.game_id,d.home_team,d.away_team,T,d.season,d.week)]
    d['qd']=[one(a,b,t,s,w)-one(a,c,t,s,w) for a,b,c,t,s,w in Z]; d['t']=d.margin-d.qd
    # ---- ratings from the closing lines of games already played
    x=d[d.close.notna()].sort_values('label_available_at_utc',kind='stable'); tm=sorted({fr(t) for t in set(d.home_team)|set(d.away_team)}); ix={t:i for i,t in enumerate(tm)}; n=len(tm)
    h=x.home_team.map(fr).map(ix).to_numpy();a=x.away_team.map(fr).map(ix).to_numpy();X=np.zeros((len(x),n+1));r=np.arange(len(x));X[r,h]=1;X[r,a]=-1;X[:,n]=1-x.f_neutral.to_numpy()
    l=ns(x.label_available_at_utc);S=x.season.to_numpy();W=x.week.to_numpy();Y=-x.close.to_numpy(float);R=np.diag([LAM]*n+[1e-3]);cache={};o=np.zeros(len(d))
    for j,(b,c,t,s,w) in enumerate(zip(d.home_team,d.away_team,T,d.season,d.week)):
        m=int(np.searchsorted(l,t))
        if m<30: continue
        if (m,s,w) not in cache:
            z=slice(max(0,m-1100),m);age=np.where(S[z]==s,w-W[z],w+17-W[z]+21*(s-S[z]-1))
            u=X[z]*(.5**(np.maximum(age,0)/HL)*CARRY**(s-S[z]))[:,None];cache[m,s,w]=np.linalg.solve(X[z].T@u+R,u.T@Y[z])
        co=cache[m,s,w];o[j]=co[ix[fr(b)]]-co[ix[fr(c)]]
    d['mkt']=o
    return d
if __name__=='__main__':
    dl_all(); N=[c for c in V2 if 'qb' not in c]; ss=range(2010,2022) if MAXS==2021 else range(2022,MAXS+1)
    for k in ('dc','actual'):
        d=make(k)
        for nm,ex,ref in (('v2 form',[],V2),('v3 form',V3[-5:],V3)):
            print('\n',k,nm);p=walk(d,N+['qd','mkt']+ex,target='t',offset='qd',seasons=ss);score(d,p);compare(d,walk(d,ref,seasons=ss),p)
