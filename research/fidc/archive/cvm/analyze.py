"""Paired fund bootstrap. Re-form each monthly queue including repeated funds."""
from pathlib import Path
import pandas as pd
import numpy as np
from synthetic.src.evaluate import rank_data,weighted_gini
out=Path(__file__).resolve().parent / 'cvm_results'
def read(p):
    return pd.read_csv(p,dtype={'fund':str},float_precision='round_trip')
def compute(d,key,w,codes):
    y=d.y.to_numpy(np.int64)
    scores=d[key].to_numpy()
    rank=rank_data(y,scores)
    ginis=np.array([weighted_gini(rank,x[codes].astype(np.int64)) for x in w])
    hits=np.zeros(len(w),np.int64)
    for _,month in d.groupby('month'):
        idx=month.sort_values([key,'fund'],ascending=[False,True]).index.to_numpy()
        count=w[:,codes[idx]]
        k=(count.sum(axis=1)+9)//10
        c=count.cumsum(axis=1,dtype=np.int32)
        h=(count*y[idx].astype(np.int16)).cumsum(axis=1,dtype=np.int32)
        pivot=(c>=k[:,None]).argmax(1)
        ix=(np.arange(len(w)),pivot)
        hits+=h[ix]-(c[ix]-k)*y[idx[pivot]]
    return ginis,hits
def summary():
    for suffix in ['overview','monthly']:
        frames=[]
        for p in sorted(out.glob('*/*/*_'+suffix+'.csv')):
            u,f,filename=p.relative_to(out).parts
            frames.append(read(p).assign(universe=u,family=f,variant=filename.split('_')[0]))
        data=pd.concat(frames,ignore_index=True)
        data.to_csv(out/(suffix+'.csv'),index=False)
def boot(u,n=1000):
    base=read(out/u/'lgb/base_scores.csv')
    codes,uniq=pd.factorize(base.fund,sort=True)
    nf=len(uniq)
    rng=np.random.default_rng(0)
    w=np.array([np.ones(nf,dtype=int)]+[np.bincount(rng.integers(0,nf,nf),minlength=nf) for i in range(n)],dtype=np.int16)
    rows=[]
    for fam,plan in [('lgb',{'base':'ABC','new':'A','silo':'A','all':'ABC','doc':'A','complete':'ABC'}),('demo',{'base':'ABC','all':'ABC','complete':'ABC'})]:
        metrics={}
        for v,keys in plan.items():
            s=read(out/u/fam/(v+'_scores.csv'))
            assert s[['fund','month','y']].equals(base[['fund','month','y']])
            ov=read(out/u/fam/(v+'_overview.csv')).set_index('model')
            for key in keys:
                gg,hh=compute(s,key,w,codes)
                assert abs(gg[0]-ov.loc[key,'gini'])<1e-12 and hh[0]==ov.loc[key,'captured']
                metrics[v+'_'+key]=[gg,hh]
        for k,(gg,hh) in metrics.items():
            variant,model=k.split('_')
            comparisons=[]
            if model!='A':comparisons.append(variant+'_A')
            if model=='C':comparisons.append(variant+'_B')
            if variant=='all':comparisons.append('base_'+model)
            if variant=='complete':comparisons.append('all_'+model)
            if variant in ('doc','silo','new','complete') and model=='A':comparisons.append('base_A')
            for ref in comparisons:
                data=dict(universe=u,family=fam,model=k,reference=ref,reps=n)
                for j,name in enumerate(['gini','hits']):
                    delta=metrics[k][j]-metrics[ref][j]
                    data[name]=delta[0]
                    data[name+'_lo'],data[name+'_hi']=np.percentile(delta[1:],[2.5,97.5])
                rows.append(data)
        print('Done',u,fam,flush=True)
    return rows
if __name__=='__main__':
    rows=boot('VVI')+boot('VI')
    pd.DataFrame(rows).to_csv(out/'paired.csv',index=False)
    summary()
