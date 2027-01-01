from lib import *
from scipy.optimize import minimize
def prep(d):
    ren={"OAK":"LV","SD":"LAC","STL":"LA","LAR":"LA"}
    h=d.home_team.replace(ren); a=d.away_team.replace(ren); t={k:i for i,k in enumerate(sorted(set(h)|set(a)))}
    H=h.map(t).to_numpy(); A=a.map(t).to_numpy(); 
    wk=[]; cur=None; lab=d.label_available_at_utc; T=d.prediction_time_utc
    lab_n=lab.astype("int64").to_numpy(); T_n=T.astype("int64").to_numpy()
    g=d.groupby(["season","week"],sort=True).indices
    return dict(H=H,A=A,n=len(t),lab=lab_n,T=T_n,g=g,cl=-d.close.to_numpy(float),mar=d.margin.to_numpy(float),neu=d.f_neutral.to_numpy(float),m0=d.f_league_margin_l256.to_numpy(float))
def run(P,q,qoff,rho,sl,sr,use_line=True,use_res=True,last=2021,hq=0.02):
    """state = 32 team ratings (points) + home edge; observe past closing lines (sd sl) and past margins (sd sr)"""
    n=P["n"]; x=np.zeros(n+1); x[n]=2.6; V=np.eye(n+1)*25.; V[n,n]=.25
    out=np.full(len(P["H"]),np.nan); done=np.zeros(len(out),bool); order=np.argsort(P["lab"]); ptr=0; ps=None
    for (s,w),idx in P["g"].items():
        if s>last: break
        cut=P["T"][idx].min()
        ob=[]
        while ptr<len(order) and P["lab"][order[ptr]]<cut: ob.append(order[ptr]); ptr+=1
        for i in ob:
            h,a=P["H"][i],P["A"][i]; e=0. if P["neu"][i] else 1.
            for on,yy,r in((use_line,P["cl"][i],sl*sl),(use_res,P["mar"][i],sr*sr)):
                if not on or not np.isfinite(yy): continue
                g=V[:,h]-V[:,a]+e*V[:,n]; S=g[h]-g[a]+e*g[n]+r; k=g/S
                x=x+k*(yy-(x[h]-x[a]+e*x[n])); V=V-np.outer(k,g)
        if ps is not None and s!=ps:
            x[:n]*=rho; V[:n,:n]*=rho*rho; V[:n,n]*=rho; V[n,:n]*=rho; V[range(n),range(n)]+=qoff**2; V[n,n]+=.04
        elif ps is not None: V[range(n),range(n)]+=q*q
        V[n,n]+=hq**2; ps=s
        e=1-P["neu"][idx]; out[idx]=x[P["H"][idx]]-x[P["A"][idx]]+e*x[n]
    return out
def tune(d,P,x0,**k):
    m=((d.season>=2001)&(d.season<=2009)&d.close.notna()&(d.game_type=="REG")).to_numpy(); y=P["cl"]
    def f(t): 
        q,qo,sl,sr=np.exp([t[0],t[1],t[3],t[4]]); r=1/(1+np.exp(-t[2])); o=run(P,q,qo,r,sl,sr,last=2009,**k); return ((o-y)[m]**2).mean()
    r=minimize(f,x0,method="Nelder-Mead",options=dict(maxfev=110,xatol=.03,fatol=.003)); t=r.x
    return r.fun**.5,[*np.exp(t[:2]),1/(1+np.exp(-t[2])),*np.exp(t[3:5])]
if __name__=="__main__":
    d=load(); P=prep(d); t0=time.time(); run(P,.8,3,.7,1.5,13); print(time.time()-t0)
    x0=[np.log(.9),np.log(2.5),.8,np.log(1.5),np.log(13)]
    f,p=tune(d,P,x0); print("line+res: rmse to next close 2001-09",f,np.round(p,3)); json.dump(p,open("kal_params.json","w"))
