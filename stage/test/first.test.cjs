const test=require('node:test'), assert=require('node:assert/strict');
const {stats,sample}=require('./stats.cjs');
const {metrics}=require('../desktop/metrics.cjs');
test('a stall before the first frame counts in the gap and tails',()=>{
  const row=sample({times:[400,407,441,448]});
  assert.equal(row.max,400);
  assert.equal(row.late,2);
  assert.deepEqual(stats([1,2,3,4,5,70]),{median:3,n:6,p95:70,p99:70,max:70,late:1});
});
test('two layers send one total and one working set per turn',()=>{
  const seen=[];
  const receive=metrics({getAppMetrics:()=>[1024,2048].map(workingSetSize=>({memory:{workingSetSize}}))},
    (t,data,turn)=>seen.push([t,data.name,data.value,data.ref,turn]));
  for(const layer of ['pen','model','pen'])receive('late',{turn:3,value:2,layer});
  receive('visible',{turn:3,value:21,ref:45,about:'mark'});
  receive('stall',{value:100});
  assert.deepEqual(seen,[['measure','late_frames',4,undefined,3],['measure','memory_mb',3,undefined,3],
    ['measure','visible',21,45,3]]);
});
