"""Reference code for the mathematician's designs. Nothing here reads a file or scores a pick; margins are passed in for TRAINING rows only.
All spreads: home spread, negative = home favored. mu = location of the home margin distribution, positive = home better."""
import numpy as np
from scipy.stats import norm
M=np.arange(-70,71); MU=np.arange(-30,30.001,.05); K=np.abs(M)
def sigma(total,s0=13.2): return s0*np.sqrt(np.clip(np.nan_to_num(total,nan=45.),34,60)/45.)
def pmf(mu,sig,w):
    """P(margin=m) proportional to w[|m|]*normal((m-mu)/sig); mu array -> rows"""
    q=w[K]*np.exp(-.5*((M[None]-np.atleast_1d(mu)[:,None])/sig)**2); return q/q.sum(1,keepdims=True)
def cov(q,s):
    """chance home covers spread s, pushes dropped"""
    a=q[:,M>-s].sum(1); b=q[:,M<-s].sum(1); return a/(a+b)
def solve(s,p,sig,w): return float(np.interp(p,cov(pmf(MU,sig,w),s),MU))      # mu that makes the no-vig price fair
def fit_w(close,total,margin,iters=15,shrink=20,kmax=30):
    """key-number weights from past games: observed/expected count of each |margin|, shrunk toward 1"""
    w=np.ones(71); sg=np.round(sigma(np.asarray(total,float)),1); close=np.asarray(close,float)
    O=np.bincount(np.minimum(np.abs(np.asarray(margin,int)),70),minlength=71).astype(float)
    for _ in range(iters):
        E=np.zeros(71)
        for g in np.unique(sg):
            i=sg==g; Q=pmf(MU,g,w); us,cnt=np.unique(close[i],return_counts=True)
            for s,c in zip(us,cnt):
                q=pmf(np.interp(.5,cov(Q,s),MU),g,w)[0]; E+=c*np.bincount(K,q,minlength=71)
        w[:kmax+1]*=((O+shrink)/(E+shrink))[:kmax+1]
    return w
def fair(s,pj,pm,total,w,wm=.3,cal=.95,maxgap=2.):
    """one fair margin from spread + spread price (weight .7) and moneyline (.3)"""
    out=np.empty(len(s))
    for i,(a,b,c,t) in enumerate(zip(s,pj,pm,sigma(np.asarray(total,float)))):
        m=solve(a,b if np.isfinite(b) else .5,t,w)
        if np.isfinite(c):
            k=cal*solve(0.,c,t,w)
            if abs(k-m)<=maxgap: m=(1-wm)*m+wm*k
        out[i]=m
    return out
def pcover(mu,L,total,w): return np.array([cov(pmf(m,t,w),l)[0] for m,l,t in zip(mu,L,sigma(np.asarray(total,float)))])
def post(X,y,wt,b0,sd,noise=13.2):
    """Bayes linear regression, no intercept, known noise: returns posterior mean and standard error"""
    X=np.asarray(X,float);wt=np.asarray(wt,float);A=np.diag(1/np.square(sd))+(X*wt[:,None]).T@X/noise**2
    V=np.linalg.inv(A);return V@(np.asarray(b0)/np.square(sd)+(X*wt[:,None]).T@np.asarray(y)/noise**2),np.sqrt(np.diag(V))
# Design 1: P=pcover(h,L)                       h=fair(now_s,now_pj,now_pm,total,w)
# Design 2: b=post([h+L, C-h], margin+L, wt, [1,0],[.25,.15]);  mu*=-L+b1*(h+L)+b2*(C-h);  P=pcover(mu*,L)
# Design 3: D0=h_tue+L, D1=h_72-h_tue, D2=h_24-h_72, D3=h_3-h_24, D4=h-h_3;  b=post(D, margin+L, 1, [1]*5,[.25]*5);  mu*=-L+D@b
if __name__=='__main__':   # synthetic check only
    r=np.random.default_rng(0);tw=np.ones(71);tw[[3,7]]=2.5,1.7;n=20000;s=r.integers(-20,21,n)/2;t=np.full(n,45.)
    m=np.empty(n,int)
    for v in np.unique(s): i=s==v;m[i]=r.choice(M,i.sum(),p=pmf(solve(v,.5,sigma(45.),tw),sigma(45.),tw)[0])
    w=fit_w(s,t,m);print('recovered w3,w7,w5',w[[3,7,5]].round(2))
    mu=fair([-3.,-3.,-7.],[.5,.48,.5],[np.nan]*3,[45]*3,tw);print(mu.round(2),pcover(mu,[-3.5,-2.5,-7.5],[45]*3,tw).round(3))
    X=r.normal(0,2.5,(3000,2));print(post(X,X@[1,.2]+r.normal(0,13.2,3000),np.ones(3000),[1,0],[.25,.15]))
