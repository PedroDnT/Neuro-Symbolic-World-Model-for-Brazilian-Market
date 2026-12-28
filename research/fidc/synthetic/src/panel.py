"""Construct point-in-time features for the three simulations."""
import numpy as np
import pandas as pd

TRAIN = ('2021-04','2023-05')
TEST = ('2024-01','2026-03')
A = ['d','dchg3','dchg6','log_recv','over90_share','due30_share','retention_share',
     'top_cedente_share','n_cedentes','months_reported']
B = ['nb_n','nb_dchg3_mean','nb_dchg3_max','nb_d_mean']
C = ['peer_d','peer_dchg3','share','peer_share']
KEY = ['month','fund']

def simulate(transmit, seed=26122026, *, directed=False):
    """Paired simulations. All share the same random draws. No label is drawn or edited directly."""
    g = np.random.default_rng(seed)
    n = 240
    dates = pd.period_range('2021-01','2026-10',freq='M').astype(str)
    m = len(dates)
    z = g.normal(size=n)
    size = 12e6 + g.lognormal(np.log(65e6),.8,n)
    # Funds 1..160 touch two pools of four, 161..200 one private originator, rest none.
    # Reconstitute links each January. One pool can carry material exposures.
    edges = []
    shocks = g.uniform(size=(m,n)) < (.009+.079/(1+np.exp(-1.6*z)))
    propagated = np.zeros((m,n))
    # Illustrative positive control only. The first member reports a visible early pulse.
    prelude = np.zeros((m,n))
    warnings = np.random.default_rng(seed+1).uniform(size=(m,40))<.10
    for t,date in enumerate(dates):
        if not t%12:
            core = g.permutation(160).reshape(-1,4)
            small = g.permutation(160).reshape(-1,4)
            weights = g.integers(29,60,(40,4))
            weights[:,3] = g.integers(5,18,40)
            if directed: weights[:,0]=70
            weak = g.integers(2,14,(40,4))
            private = g.integers(10,60,40)
        for groups,shares,base in [(core,weights,1),(small,weak,41)]:
            for h,grp in enumerate(groups):
                for k,i in enumerate(grp):
                    edges.append((date,f'F{i+1:03}',f'C{base+h:03}',shares[h,k]))
                if directed and base==1 and warnings[t,h]:
                    prelude[t,grp[0]]=.16
                    if t+3<m: propagated[t+3,grp[1:3]]=.085
                elif transmit and not directed and t+3<m:
                    large = grp[shares[h]>=25]
                    hit = shocks[t,large]
                    # Only a different fund's primary pulse, never a propagated one.
                    propagated[t+3,large] = np.maximum(propagated[t+3,large],
                        .085*((hit.sum()-hit.astype(int))>0))
        for k,w in enumerate(private):
            edges.append((date,f'F{k+161:03}',f'C{k+81:03}',w))
    noise = g.normal(0,.005,(m,n))
    for t in range(1,m):
        noise[t] += .64*noise[t-1]
    d = np.clip(.037+.012*z+noise+shocks*g.uniform(.075,.12,(m,n))+propagated+prelude,.002,.90)
    def indicator(mu,scale):
        return np.clip(mu+scale*z+g.normal(0,.09,(m,n)),0,1).ravel()
    funds = pd.DataFrame(dict(month=np.repeat(dates,n),
        fund=np.tile([f'F{i+1:03}' for i in range(n)],m),d=d.ravel(),
        recv=(size*g.uniform(.94,1.06,(m,n))).ravel(),over90_share=indicator(.36,.09),
        due30_share=indicator(.4,-.05),retention_share=indicator(.54,.08)))
    return funds,pd.DataFrame(edges,columns=KEY+['cedente','share'])

def features(funds, edges):
    """No future conditioning on a peer. Construct paths from all reported edges first."""
    if funds.duplicated(KEY).any() or edges.duplicated(KEY+['cedente']).any():
        raise ValueError('Expected unique fund/month and fund/month/originator keys')
    df = funds.sort_values(KEY).reset_index(drop=True).copy()
    df['t'] = pd.PeriodIndex(df.month, freq='M').astype('int64')
    df['log_recv'] = np.log1p(df.recv.where(df.recv>0))
    df['months_reported'] = df.d.notna().groupby(df.fund).cumsum()
    lookup = df.set_index(['fund','t']).d
    for k in (3,6):
        idx = pd.MultiIndex.from_arrays([df.fund,df.t-k])
        df[f'dchg{k}'] = df.d - lookup.reindex(idx).to_numpy()
    counts = edges.groupby(KEY).agg(top_cedente_share=('share','max'),n_cedentes=('cedente','nunique'))
    df = df.join(counts,on=KEY)
    df['n_cedentes'] = df.n_cedentes.fillna(0)
    df['row'] = df.index
    # j -> cedente -> i. A pair sharing two cedentes has two paths in C, one peer in B.
    e = edges.merge(df[KEY+['row','d','dchg3']],on=KEY,how='left')
    peer = e.rename(columns={'fund':'peer','share':'peer_share','d':'peer_d','dchg3':'peer_dchg3'})
    paths = e.dropna(subset=['row'])[KEY+['row','cedente','share']].merge(
        peer.drop(columns='row'),on=['month','cedente'],how='inner')
    paths = paths.loc[paths.fund.ne(paths.peer)].reset_index(drop=True)
    paths['row'] = paths.row.astype(int)
    stats = paths.drop_duplicates(['row','peer']).groupby('row').agg(
        nb_n=('peer','nunique'),nb_dchg3_mean=('peer_dchg3','mean'),
        nb_dchg3_max=('peer_dchg3','max'),nb_d_mean=('peer_d','mean'))
    df = df.join(stats)
    df['nb_n'] = df.nb_n.fillna(0)
    return df,paths

def targets(df):
    """Attach outcomes after feature construction. A month is a calendar month, not a row."""
    df = df.copy()
    lookup = df.set_index(['fund','t']).d
    future = np.column_stack([lookup.reindex(pd.MultiIndex.from_arrays(
        [df.fund,df.t+k])).to_numpy() for k in range(2,8)])
    df['known'] = np.isfinite(future).sum(axis=1)
    df['rise'] = np.where(np.isfinite(future),future,-np.inf).max(axis=1)-df.d
    df['eligible'] = df.d.notna() & df.dchg3.notna() & df.recv.ge(10e6) & df.known.ge(3)
    df['y'] = (df.rise>=.05).astype(int).where(df.eligible)
    return df

def split(df,paths,period):
    sel = df.loc[df.eligible & df.month.between(*period)].reset_index(drop=True).copy()
    sub = paths.loc[paths.row.isin(sel.row)].reset_index(drop=True).copy()
    sub['i'] = pd.Index(sel.row).get_indexer(sub.row)
    if not len(sel) or sel.y.nunique()!=2:
        raise ValueError('Split empty or single class')
    return sel,sub
