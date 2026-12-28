"""Fit and evaluate the three synthetic scenarios."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_curve, roc_auc_score
from threadpoolctl import threadpool_limits
from . import panel, models

def metrics(y,p):
    fpr,tpr,_=roc_curve(y,p)
    return dict(gini=float(2*roc_auc_score(y,p)-1),ks=float((tpr-fpr).max()),
                ap=float(average_precision_score(y,p)))

def rank_data(y,p):
    order=np.argsort(p,kind='stable')
    first=np.r_[0,np.flatnonzero(np.diff(p[order]))+1]
    return order,first,y[order]

def weighted_gini(rank,w):
    order,first,y=rank
    weights=w[order]
    pos=np.add.reduceat(y*weights,first)
    neg=np.add.reduceat((1-y)*weights,first)
    return float(np.dot(pos,2*np.cumsum(neg)-neg)/(pos.sum()*neg.sum())-1)

def bootstrap(df,scores,n=1000):
    # Clustered and paired; all test months of a sampled fund receive the same weight.
    rng=np.random.default_rng(0)
    codes,uniq=pd.factorize(df.fund)
    count=len(uniq)
    y=df.y.to_numpy(int)
    ranks={k:rank_data(y,p) for k,p in scores.items()}
    pairs=[('B','A'),('C','A'),('C','B'),('C','blind')]
    draws=[]
    for _ in range(n):
        w=np.bincount(rng.integers(0,count,count),minlength=count)[codes]
        if not 0<w@y<w.sum(): continue
        ginis={k:weighted_gini(r,w) for k,r in ranks.items()}
        draws.append([ginis[a]-ginis[b] for a,b in pairs])
    return {a+'-'+b:np.percentile(np.array(draws)[:,i],[2.5,97.5]).tolist()
            for i,(a,b) in enumerate(pairs)}

def summary(train,test,scores):
    df=test[0]
    def part(d):
        return dict(n=len(d),funds=d.fund.nunique(),events=int(d.y.sum()),rate=d.y.mean(),
                    connected=d.nb_n.gt(0).mean(),named=d.n_cedentes.gt(0).mean())
    def section(d):
        out=part(d)
        out['metrics']={k:metrics(d.y.to_numpy(int),p[d.index]) for k,p in scores.items()} if d.y.nunique()==2 else {}
        return out
    return dict(train=part(train[0]),test=section(df),
        years={key:section(group) for key,group in df.groupby(df.month.str[:4])},
        ci=bootstrap(df,scores))

def lab(test,branches,scores,local,summary):
    # Compact synthetic-only payload. All 240 eligible peers are present each month.
    df,paths=test
    rows=[]
    assert len(df)==240*27
    for t,group in df.groupby('month'):
        assert len(group)==240 and group.fund.is_monotonic_increasing
        start=group.index[0]
        paths_by_row=[[] for _ in group.index]
        for r in paths.loc[paths.month.eq(t)].itertuples():
            paths_by_row[r.i-start].append([int(r.peer[1:])-1,int(r.cedente[1:]),int(r.share),int(r.peer_share)])
        rows.append(dict(month=t,rows=[
            [round(r.d,9),round(r.dchg3,9),round(local[r.Index],10),int(r.y),round(r.rise,9),
             round(scores['B'][r.Index],10),round(scores['C'][r.Index],10),paths_by_row[r.Index-start],
             int(r.n_cedentes)]
            for r in group.itertuples()]))
    return dict(summary=summary,months=rows,B=branches['B'],C=branches['C'])

def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf8')

def evaluate(funds,edges,name,out):
    df,paths=panel.features(funds,edges)
    df=panel.targets(df)
    train=panel.split(df,paths,panel.TRAIN)
    test=panel.split(df,paths,panel.TEST)
    branches,scores,local=models.run(train,test)
    result=summary(train,test,scores)
    out.mkdir(parents=True,exist_ok=True)
    save(out/(name+'_results.json'),dict(source=name,synthetic=True,summary=result,models=branches))
    pred=test[0][['fund','month','y','rise','nb_n']].copy()
    for k,s in scores.items(): pred[k]=s
    pred.to_csv(out/(name+'_scores.csv'),index=False,float_format='%.12g')
    print(name,json.dumps(result,ensure_ascii=False,indent=2))
    print({k:(m['iterations'],m['status']) for k,m in branches.items()})
    return lab(test,branches,scores,local,result)

def main():
    out = Path(__file__).resolve().parents[1] / "results"
    with threadpool_limits(limits=1):
        payload = {}
        for name, on in [("controle", False), ("transmissao", True), ("alerta", False)]:
            funds, edges = panel.simulate(on, directed=(name == "alerta"))
            payload[name] = evaluate(funds, edges, name, out)
        save(out / "synthetic.json", payload)


if __name__ == "__main__":
    main()
