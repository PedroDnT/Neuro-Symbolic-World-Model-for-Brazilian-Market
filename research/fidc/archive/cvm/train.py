"""Train archived variants on normalized local monthly files."""
import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit, logit
from threadpoolctl import threadpool_limits
from lightgbm import LGBMClassifier
from synthetic.src import panel
from . import fields as orig, models
from .verify import verify_inference
from .metrics import summarize

root = Path(__file__).resolve().parent
work = root / "cvm_work"
out = root / "cvm_results"
new=sum(orig.NEW.values(),[])
silo=sum(orig.EXTENDED.values(),[])
doc=['fnet_'+g for g in ('age','rating','rule','fact')]
def fields(universe,variant):
    fields={'base':[],'new':new,'silo':silo,'all':new+silo,'doc':doc,'complete':new+silo+doc,
            **orig.NEW,**orig.EXTENDED}[variant]
    # The VI-only comparison has no access to V to compute receivables, target or early payments.
    return [k for k in fields if universe!='VI' or k!='early_retained_nav']


def load(name):
    return pd.read_csv(work / name, dtype={"fund": str, "cedente": str},
                       float_precision="round_trip")


@lru_cache(maxsize=1)
def prepare(universe):
    if universe not in ("VVI", "VI"):
        raise ValueError("Unknown universe")
    raw = load("aging.csv")
    sides = ["VI"] if universe == "VI" else ["V", "VI"]

    def total(field, minimum=0):
        return raw[[side + "_" + field for side in sides]].sum(axis=1, min_count=minimum)

    od, due = total("od"), total("due")
    known = total("od", 1).notna() | total("due", 1).notna()
    recv = (od + due).where(known)
    retained = raw.V_od.fillna(0) + raw.V_due.fillna(0) if universe == "VVI" else 0
    funds = raw[["fund", "month"]].assign(
        recv=recv, d=od / recv.where(recv > 0),
        over90_share=total("od90") / od.where(od > 0),
        due30_share=total("due30") / due.where(due > 0),
        retention_share=retained / recv.where(recv > 0))
    edges = load("edges.csv").groupby(["fund", "month", "cedente"], as_index=False).share.max()
    df, paths = panel.features(funds, edges)
    df = panel.targets(df)
    return [panel.split(df, paths, p) for p in (panel.TRAIN, panel.TEST)]


def read(universe, variant):
    cols = fields(universe, variant)
    parts = prepare(universe)
    if not cols:
        return (*parts, cols)
    extra = load("extra.csv")
    for key in cols:
        if key.endswith("_nav"):
            extra[key] = np.sign(extra[key]) * np.log1p(extra[key].abs())
    result = []
    for x, paths in parts:
        merged = x.merge(extra[["fund", "month", *cols]], on=["fund", "month"],
                         how="left", validate="1:1", sort=False)
        np.testing.assert_array_equal(merged.row.to_numpy()[paths.i], paths.row.to_numpy())
        result.append((merged, paths))
    return (*result, cols)


def persist(universe,variant,family,df,scores,info):
    folder=out/universe/family
    folder.mkdir(parents=True,exist_ok=True)
    selected=df[['fund','month','y','rise','nb_n']].copy()
    for k,v in scores.items():selected[k]=v
    ov,m=summarize(selected)
    for suffix,frame in [('scores',selected),('overview',ov),('monthly',m)]:
        frame.to_csv(folder/(variant+'_'+suffix+'.csv'),index=False,float_format='%.17g')
    (folder/(variant+'_run.json')).write_text(json.dumps(info,ensure_ascii=False,indent=2,allow_nan=False))
    print(universe,variant,family,ov[['model','n','events','reviews','captured','gini']].to_string(index=False),flush=True)
def neural(universe,variant):
    train,test,cols=read(universe,variant)
    models.A=panel.A+cols
    branches,scores,_=models.run(train,test)
    check=verify_inference(test,branches,scores,models.forward,extra_features=cols)
    persist(universe,variant,'demo',test[0],scores,dict(check=check,features=models.A,weights=branches))
def fit_lgb(train,test,cols):
    # Identical LightGBM settings, seeds and fund-month order as the pre-registered script.
    order=train.sort_values(['fund','month']).index.to_numpy()
    tr,te=np.zeros(len(train)),np.zeros(len(test))
    for seed in orig.SEEDS:
        m=LGBMClassifier(**orig.LGB,random_state=seed,n_jobs=2)
        m.fit(train.loc[order,cols],train.loc[order,'y'])
        tr+=m.predict_proba(train[cols])[:,1]/len(orig.SEEDS)
        te+=m.predict_proba(test[cols])[:,1]/len(orig.SEEDS)
    return tr,te
def boosted(universe,variant):
    train,test,cols=read(universe,variant)
    models.A=panel.A
    f=orig.A_FEATURES+cols
    local,base=fit_lgb(train[0],test[0],f)
    _,b=fit_lgb(train[0],test[0],f+orig.NET_FEATURES)
    # New exploratory C: same learned message as the demo on the frozen LightGBM A.
    # Offset is in-sample on training rows, never fitted on holdout labels.
    branch=models.fit(train,'C',logit(np.clip(local,1e-10,1-1e-10)))
    unlabeled=(test[0].drop(columns=['y','rise','known','eligible']),test[1])
    delta=models.forward(unlabeled,branch)
    c=expit(logit(np.clip(base,1e-10,1-1e-10))+delta)
    isolated=test[0].nb_n.eq(0).to_numpy()
    assert (delta[isolated]==0).all()
    c[isolated]=base[isolated]
    persist(universe,variant,'lgb',test[0],{'A':base,'B':b,'C':c},dict(features=f,LGB=orig.LGB,seeds=orig.SEEDS,correction=branch))
def single_groups():
    rows=[]
    for universe in ['VVI','VI']:
        for group in [*orig.NEW,*orig.EXTENDED]:
            tr,te,cols=read(universe,group)
            _,p=fit_lgb(tr[0],te[0],orig.A_FEATURES+cols)
            ov,m=summarize(te[0].assign(A=p,B=p,C=p))
            rows.append(dict(universe=universe,group=group,**ov.iloc[0].to_dict()))
            print(rows[-1],flush=True)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out/'individual_groups.csv',index=False)
if __name__=='__main__':
    with threadpool_limits(limits=1,user_api='blas'):
        if sys.argv[1]=='groups':single_groups()
        else:
            fn={'lgb':boosted,'demo':neural}[sys.argv[1]]
            for u in ("VVI", "VI"):
                for variant in sys.argv[2:] or ["base"]:
                    fn(u, variant)
