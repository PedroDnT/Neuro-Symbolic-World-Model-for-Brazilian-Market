// Run from synthetic with node checks/verify.cjs
const fs = require('fs'),assert=require('node:assert/strict');
const lib=require('../src/math.js');
const data=JSON.parse(fs.readFileSync('results/synthetic.json','utf8'));
const html=fs.readFileSync('dist/index.html','utf8');
const embedded=html.match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/);
assert.ok(embedded);
assert.ok(JSON.stringify(JSON.parse(embedded[1]))===JSON.stringify(data));
assert.deepEqual(lib.ranking([[0,0,1],[0,0,3],[0,0,1]], 'A'), [1,0,2]);
let err=0, rowsSeen=0;
for (const [name,world] of Object.entries(data)) {
  assert.equal(world.months.length,27);
  for(const {rows} of world.months){
    assert.equal(rows.length,240);
    rows.forEach((r,i)=>{
      const pred=lib.infer(world,rows,i);
      err=Math.max(err,Math.abs(r[5]-pred.B),Math.abs(r[6]-pred.C));
      const masked=lib.infer(world,rows,i,new Set(r[7].map((_,j)=>j)));
      assert.equal(masked.C,pred.A);
      assert.equal(masked.B,pred.A);
      assert.equal(masked.agg.length,0);
      assert.ok(r[7].every(p=>p[0]!==i));
      assert.equal(pred.agg[0]||0,new Set(r[7].map(p=>p[0])).size);
      rowsSeen++;
    });
  }
  for(const cap of [1,12,24,48,120,240]){
    const scores=lib.triage(world.months,cap);
    for(const v of Object.values(scores)){
      assert.equal(v.total,world.summary.test.events);
      assert.equal(v.alerts,27*cap);
      assert.ok(v.precision<=1 && v.recall<=1);
      if(cap===240)assert.equal(v.recall,1);
    }
    if(cap===24)console.log(name,Object.values(scores).map(({tp,precision,recall})=>[tp,precision,recall]));
  }
}
console.log({rowsSeen,err});
assert.equal(rowsSeen,19440);
assert.ok(err<1e-6);
