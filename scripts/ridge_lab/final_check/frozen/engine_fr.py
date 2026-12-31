import sys; sys.path.insert(0,'/home/user/NFL_ATS/src')
from engine.hawk.games import franchise
import pandas as pd
_c={}
def fr(t):
    if t not in _c: _c[t]=str(franchise(pd.Series([t])).iloc[0])
    return _c[t]
