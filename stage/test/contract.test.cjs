const { test }=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {Session}=require('../desktop/session.cjs');
const {Tools}=require('../desktop/tools.mjs');
const {setting}=require('../desktop/preferences.cjs');
const examples=path.resolve(__dirname,'../../examples');
function read(dir,file) {
  return fs.readFileSync(path.join(dir,file),'utf8').trim().split(/\r?\n/).map(line=>JSON.parse(line));
}
test('A12 all recorded core messages reach the stage intact',()=>{
  const dir=path.join(examples,'../tests/v6/messages');
  let count=0;
  for (const file of fs.readdirSync(dir).filter(f=>f.endsWith('.jsonl'))) {
    const rows=read(dir,file), seen=[];
    const peer=new Session(()=>{},({snapshot,...m})=>seen.push(m));
    for (const row of rows) peer.read(JSON.stringify(row));
    assert.deepEqual(seen,rows,file);
    count+=rows.length;
  }
  assert.ok(count>=62);
  console.log(count,'recorded messages');
});
test('A12 outbound recording covers both directions of the joint conversation',()=>{
  const rows=read(path.join(examples,'stage_messages'),'circuit.jsonl');
  const source=read(path.join(examples,'joint'),'circuit.jsonl');
  const states=rows.filter(m=>m.t==='scene.state');
  assert.equal(rows[0].t,'hello');
  assert.equal(rows[1].t,'setting');
  rows.forEach((row,i)=>{assert.equal(row.seq,i+1);assert.equal(row.v,1);});
  assert.deepEqual([...new Set(states.map(m=>m.turn))],[1,2,3,4]);
  assert.ok(states.some(m=>m.pointing && m.pointing!==m.selected));
  assert.ok(states.some(m=>m.dropped.length && m.state.R2===6));
  assert.equal(rows.at(-1).t,'scene.close');
  assert.equal(source.find(m=>m.t==='turn.cancel').turn,3);
  assert.equal(states.at(-1).state.R1,1);
});
test('A5 report changed numeric values including the original',async()=>{
  global.matchMedia=()=>({matches:false});
  const {Store}=await import('../core.js');
  const store=new Store('circuit',{R2:{num:[1,1e6]}},{},()=>{});
  for (const [given,want] of [[6,6],[0,1],[1e6+1,1e6]]) {
    const {ok,dropped}=store.clean({R2:given});
    assert.equal(ok.R2,want);
    assert.deepEqual(dropped,given===want?[]:['R2: '+given+' -> '+want]);
  }
});
test('A8 nonzero exit is a separate outcome, failures explain the supplied reason',()=>{
  const get=(state,detail)=>{
    const tools=new Tools();
    tools.receive({name:'run_code',state,detail,id:1},0);
    return tools.at(100)[0];
  };
  const err=get('finished','Docker · area.py · exit 1');
  assert.notEqual(err.state,get('finished','Docker · area.py · exit 0').state);
  assert.match(err.line,/area\.py.*خطأ/);
  const reasons=['not running','missing','refused','timeout','too_big','unsupported','no_text','no_credit','HTTP 403','failed'];
  const labels=reasons.map(x=>get('failed','Docker · area.py · '+x).line);
  assert.match(labels[0],/Docker.*شغّال/);
  assert.equal(new Set(labels).size,10);
  for (const text of labels) {assert.match(text,/[\u0600-\u06ff]/);assert.doesNotMatch(text,/area\.py/);}
});
test('A11 hello and resync send only the saved voice speed',()=>{
  const rows=[], peer=new Session(raw=>rows.push(JSON.parse(raw)),()=>{}, {voice:1.1,pace:1.8});
  peer.start();
  peer.read(JSON.stringify({t:'sync',v:1,turn:0,seq:1}));
  assert.deepEqual(rows.map(m=>m.t),['hello','setting','hello','setting']);
  assert.deepEqual(rows.filter(m=>m.t==='setting').map(m=>[m.key,m.value]),[['voice',1.1],['voice',1.1]]);
  for (const value of [.69,.7,1.2,1.21]) assert.equal(setting({key:'voice',value}),value>=.7 && value<=1.2);
});
