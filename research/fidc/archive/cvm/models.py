"""Small neural models, trained from scratch with exact backpropagation and L2 shrinkage.
All branches operate on fund-months. C is a learned, shared, nonlinear message on each
typed path j -> c -> i, pooled before the binary loss. No IDs, pretrained GFM or future labels.
"""
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from synthetic.src.panel import A, B, C

def standardize(values,stats=None):
    x = np.asarray(values,dtype=float)
    if stats is None:
        med = np.array([np.median(v[np.isfinite(v)]) if np.isfinite(v).any() else 0. for v in x.T])
        filled = np.where(np.isfinite(x),x,med)
        stats = dict(median=med.tolist(),mean=filled.mean(axis=0).tolist(),
                     scale=np.maximum(filled.std(axis=0),1e-6).tolist())
    z = (np.where(np.isfinite(x),x,stats['median'])-stats['mean'])/stats['scale']
    return np.clip(z,-6,6), stats

def unpack(params,p,h):
    end = p*h
    return params[:end].reshape(p,h),params[end:end+h],params[end+h:-1],params[-1]

def objective(params,x,i,scale,offset,y,h,penalty):
    w,b,v,a = unpack(params,x.shape[1],h)
    hidden = np.tanh(x@w+b)
    logits = offset + np.bincount(i, (hidden@v+a)*scale, minlength=len(y))
    loss = np.mean(np.logaddexp(0,logits)-y*logits)+.5*penalty*(params@params)
    dr = ((expit(logits)-y)/len(y))[i]*scale
    dh = (dr[:,None]*v)*(1-hidden**2)
    grad = np.r_[(x.T@dh).ravel(),dh.sum(axis=0),hidden.T@dr,dr.sum()]
    return loss,grad+penalty*params

def prepare(data,mode,stats=None):
    df,paths = data
    if mode=='A':
        raw,i = df[A],np.arange(len(df))
    elif mode=='B':
        sel = df.nb_n.gt(0)
        raw,i = df.loc[sel,B],np.flatnonzero(sel)
    else:
        raw,i = paths[C if mode=='C' else C[:2]],paths.i.to_numpy(dtype=int)
    if not len(i) and stats is None:
        raise ValueError('Training requires paths')
    x,stats = standardize(raw,stats)
    scale = 1/np.sqrt(np.bincount(i,minlength=len(df))[i])
    return x,i,scale,stats

def fit(data,mode,offset,h=8,penalty=.0008):
    x,i,s,stats = prepare(data,mode)
    y = data[0].y.to_numpy(int)
    rng = np.random.default_rng(23)
    init = rng.normal(0,.24,(x.shape[1]+2)*h+1)
    opt = minimize(objective,init,args=(x,i,s,offset,y,h,penalty),
                   jac=True,method='L-BFGS-B',options=dict(maxiter=3000,ftol=1e-9,gtol=1e-6))
    if not np.isfinite(opt.fun): raise ValueError('non-finite loss')
    w,b,v,a = unpack(opt.x,x.shape[1],h)
    return dict(mode=mode,stats=stats,w=w.tolist(),b=b.tolist(),v=v.tolist(),a=float(a),
                iterations=int(opt.nit),status=str(opt.message),loss=float(opt.fun))

def forward(data,model):
    x,i,s,_ = prepare(data,model['mode'],model['stats'])
    message = np.tanh(x@model['w']+model['b'])@model['v']+model['a']
    return np.bincount(i, message*s,minlength=len(data[0]))

def run(train,test):
    # Freeze the local predictor. Both alternatives only learn corrections on connected rows.
    models = {'A':fit(train,'A',np.zeros(len(train[0])))}
    local = forward(train,models['A'])
    for k in ('B','C','blind'):
        models[k] = fit(train,k,local)
    logits = {k:forward(test,model) for k,model in models.items()}
    scores = {k:expit(v if k=='A' else v+logits['A']) for k,v in logits.items()}
    return models,scores,logits['A']
