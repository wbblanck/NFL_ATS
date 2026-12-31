import pandas as pd,numpy as np
from scipy.stats import binom
d=pd.read_parquet('/tmp/fz/dev_scored.parquet');f=pd.read_parquet('/tmp/fz/final_scored.parquet')
a=pd.concat([d,f]);a['fol']=a.now_s<a.L;a['fair']=a.FAIR.round(5)>.5;y=a.cover==1
for n,g in [('dev',a.season<=2021),('final',a.season>=2022),('all',a.season>0)]:
    c=g&(a.fol!=a.fair);w=(a.fair==y)[c].sum();t=c.sum();print(n,'FOLLOW',(a.fol==y)[g].sum(),g.sum()-(a.fol==y)[g].sum(),'FAIR',(a.fair==y)[g].sum(),g.sum()-(a.fair==y)[g].sum(),'changed',w,t-w,round(binom.sf(w-1,t,.5),3))
    z=g&(a.now_s==a.L);print('   unmoved',z.sum(),'FAIR',(a.fair==y)[z].sum(),z.sum()-(a.fair==y)[z].sum(),'away',(~y)[z].sum(),y[z].sum(),'changed to home covers')
# independent 2026 check: average home price at the consensus spread, no model
m=pd.read_csv('data/lines/market_captures.csv',low_memory=False);m=m[(m.status=='ok')&m.minutes_to_lock.between(0,360)&~m.book.isin(['novig','prophetx','sxbet','pinnacle'])]
m=m[m.minutes_to_lock==m.groupby('game_id').minutes_to_lock.transform('min')]
x=a[(a.season==2026)&(a.now_s==a.L)].set_index('game_id');q=m[m.game_id.isin(x.index)].copy();q['L']=q.game_id.map(x.L)
s=q[q.home_spread==q.L].groupby('game_id').home_price_decimal.agg(['median','size']);x=x.join(s)
x['simple']=x['median']<1.909
k=x['median'].notna();print('2026 unmoved with prices',k.sum(),'| price lean picks right',((x.simple==(x.cover==1))[k]).sum(),'| agrees with FAIR',(x.simple==x.fair)[k].mean().round(3))
print(x[k][['L','median','size','FAIR','cover']].sort_values('median').round(3).iloc[::6].to_string())
v=x[k];print('home share picked by FAIR on unmoved',v.fair.mean())
print('--- treating a chance within 0.001 of even as a tie (away, or the moved side)')
a['tie']=(a.FAIR-.5).abs()<.001; a['fair2']=np.where(a.tie&(a.now_s==a.L),False,a.fair)
for n,g in [('dev',a.season<=2021),('2022',a.season==2022),('2026',a.season==2026),('final',a.season>=2022),('all',a.season>0)]:
    c=g&(a.fol!=a.fair2);w=(a.fair2==y)[c].sum();t=c.sum();z=g&(a.now_s==a.L)
    print(n,'near-ties on unmoved',(a.tie&z).sum(),'FAIR',(a.fair2==y)[g].sum(),g.sum()-(a.fair2==y)[g].sum(),'changed',w,t-w,round(binom.sf(w-1,t,.5),3),'| unmoved FAIR',(a.fair2==y)[z].sum(),z.sum()-(a.fair2==y)[z].sum())
print('=== all');
for n in ['FAIR','FAIR+C','LOGIT','TABPFN','XGB','PATH','C only','Ridge v2 only','TABPFN-TUE']:
    h=(a[n].round(5)>.5)
    if n=='FAIR': h=a.fair2
    r=[]
    for g in (a.season<=2021,a.season==2022,a.season==2026,a.season>0): r.append(f"{(h==y)[g].sum()}-{(h!=y)[g].sum()}")
    print(n,r,round((h==y).mean()*100,1))
print('FOLLOW',[f"{(a.fol==y)[g].sum()}-{(a.fol!=y)[g].sum()}" for g in (a.season<=2021,a.season==2022,a.season==2026,a.season>0)],(a.fol==y).mean())
g=a.now_s!=a.L;print('moved FOLLOW',(a.fol==y)[g].sum(),(a.fol!=y)[g].sum())
z=~g
print('unmoved any design', {n:((a[n].round(5)>.5)==y)[z].mean().round(3) for n in ['FAIR','TABPFN','XGB','PATH','LOGIT']})
h=np.where((a.now_s==a.L)&((a.PATH-.5).abs()<.001),False,a.PATH.round(5)>.5)
print('PATH ties fixed',[f"{(h==y)[g].sum()}-{(h!=y)[g].sum()}" for g in (a.season<=2021,a.season==2022,a.season==2026,a.season>0)])
