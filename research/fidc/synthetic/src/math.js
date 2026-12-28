'use strict';
// r = [d, change_3m, logit_A, y, maxRise, pB, pC, paths, nOriginators].
// Each path holds [peerIndex, originatorNumber, targetSharePct, peerSharePct].
const sig = x=>1/(1+Math.exp(-x));
function mlp(model,raw) {
  const {w,b,v,a,stats}=model;
  const x=raw.map((n,j)=>Math.max(-6,Math.min(6,((Number.isFinite(n)?n:stats.median[j])-stats.mean[j])/stats.scale[j])));
  return v.reduce((s,t,k)=>s+t*Math.tanh(x.reduce((z,d,j)=>z+w[j][k]*d,b[k])),a);
}
function infer(world,rows,i,off=new Set()){
  const r=rows[i], active=r[7].filter((p,j)=>!off.has(j));
  const peers=[...new Set(active.map(p=>p[0]))];
  const changes=peers.map(n=>rows[n][1]);
  const mean=v=>v.reduce((a,b)=>a+b,0)/v.length;
  const agg=peers.length?[peers.length,mean(changes),Math.max(...changes),mean(peers.map(n=>rows[n][0]))]:[];
  const msg=r[7].map(([j,c,si,sj],k)=>off.has(k)?0:mlp(world.C,[rows[j][0],rows[j][1],si,sj])/Math.sqrt(active.length));
  const b=agg.length?mlp(world.B,agg):0;
  const c=msg.reduce((s,m)=>s+m,0);
  return {A:sig(r[2]),B:sig(r[2]+b),C:sig(r[2]+c),agg,msg,c,b};
}
function prob(r,k){return k==='A'?sig(r[2]):r[k==='B'?5:6]}
function ranking(rows,k){
  return rows.map((r,i)=>i).sort((i,j)=>prob(rows[j],k)-prob(rows[i],k)||i-j);
}
function triage(months,cap){
  const out={};
  for(const key of ['A','B','C']){
    const counts=months.map(({rows})=>ranking(rows,key).slice(0,cap).reduce((n,i)=>n+rows[i][3],0));
    const tp=counts.reduce((a,b)=>a+b,0);
    const total=months.reduce((a,{rows})=>a+rows.reduce((s,r)=>s+r[3],0),0);
    out[key]={tp,total,alerts:cap*months.length,precision:tp/(cap*months.length),recall:tp/total,counts};
  }
  return out;
}
if(typeof module!=='undefined') module.exports={infer,triage,ranking,prob};
