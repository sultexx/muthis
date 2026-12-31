const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {Session}=require('../desktop/session.cjs');
const rows=fs.readFileSync(path.resolve(__dirname,'../../examples/results/results.jsonl'),'utf8').trim().split(/\r?\n/);
test('all shared result and body examples reach the stage',()=>{
  const seen=[],s=new Session(()=>{},m=>seen.push(m));
  rows.forEach(row=>s.read(row));
  assert.deepEqual(seen.map(m=>m.seq),rows.map(row=>JSON.parse(row).seq));
});
test('only bounded result frames may exceed 64 KiB and images must be raster data',()=>{
  const seen=[],s=new Session(()=>{},m=>seen.push(m));
  let seq=0;
  const send=(t,m={})=>s.read(JSON.stringify({v:1,turn:1,t,seq:++seq,...m}));
  send('turn.start');
  const image=rows.map(r=>JSON.parse(r)).find(m=>m.kind==='image');
  const data=image.body.data;
  const img={id:1,title:'example',origin:'calculated',kind:'image',body:{w:3,h:2,data:data.slice(0,16)+'A'.repeat(140000)}};
  send('result',img);
  for(const data of ['https://example.com',Buffer.from('<svg></svg>').toString('base64'),'A'.repeat(700004)])send('result',{...img,body:{...img.body,data}});
  send('result',{...img,extra:'X'.repeat(780000)});
  send('state',{value:'idle',ignored:'X'.repeat(65536)});
  assert.deepEqual(seen.map(m=>m.seq),[1,2]);
});
test('hello advertises every local part and aliases without model data',async()=>{
  const catalog=await require('../desktop/library.cjs').library(path.join(__dirname,'../parts')).list();
  const seen=[];
  new Session(row=>seen.push(JSON.parse(row)),()=>{},{voice:1},catalog).start();
  assert.equal(seen[0].parts.length,catalog.length);
  const servo=seen[0].parts.find(p=>p.id==='servo');
  assert.ok(servo.names.some(n=>/SG90/i.test(n)));
  assert.deepEqual(Object.keys(servo),['id','names']);
});
