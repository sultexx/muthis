const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {Session}=require('../desktop/session.cjs');
const {Clock}=require('../desktop/playback.mjs');
const rows=fs.readFileSync(path.join(__dirname,'../../examples/walk/walk.jsonl'),'utf8').trim().split(/\r?\n/).map(JSON.parse);
test('step records, live code and guide are bounded data',()=>{
  const seen=[],s=new Session(()=>{},m=>seen.push(m));
  let seq=0;
  const send=m=>s.read(JSON.stringify({...m,turn:1,seq:++seq}));
  const papers=rows.filter(m=>m.turn>=2&&m.turn<=4&&m.t!=='turn.start');
  send(rows[0]);papers.forEach(send);
  const code=rows.find(m=>m.body?.steps);
  for(const steps of [[{line:1,vars:[['x',{}]]}],Array(201).fill({line:2}),[{line:0}]])
    send({...code,body:{...code.body,steps}});
  send({...code,open:1});
  send({t:'result.more',id:1,text:'x'.repeat(4001)});
  send({t:'result.step',id:1,n:0});
  assert.deepEqual(seen.map(m=>m.t),['turn.start',...papers.map(m=>m.t)]);
});
test('notes, numbers and captions leave the recorded targets readable at three scales',()=>{
  global.matchMedia=()=>({matches:false});
  const {Ink}=require('../ink.js'),{freeRect,overlaps,strokes}=require('../desktop/hand.mjs');
  const ink=new Ink({getContext:()=>({})});
  ink.measure=p=>p.str.length*p.size*.58;
  const targets=[];
  for(const dir of ['tests/v6/messages','examples/v6_messages']){
    const folder=path.resolve(__dirname,'../..',dir);
    for(const file of fs.readdirSync(folder).filter(f=>f.endsWith('.jsonl'))){
      const marks=fs.readFileSync(path.join(folder,file),'utf8').trim().split(/\r?\n/).map(JSON.parse).filter(m=>m.t==='mark');
      targets.push(...marks);
    }
  }
  targets.push(...rows.filter(m=>m.t==='mark'&&m.on==null));
  assert.ok(targets.length>=10);
  for(const d of [1,1.25,1.5]){
    const W=1920/d,H=1080/d;
    const boxes=targets.map(m=>m.box.map(x=>x/d));
    for(const [i,m] of targets.entries()){
      const target=boxes[i],other=boxes[(i+1)%boxes.length];
      const parts=strokes(ink,{...m,box:target,note:m.note||'المكان المقصود'},W,H,[50,50],[other]);
      const avoid=[target,other];
      for(const rect of [parts.at(-1).rect,freeRect(target,26,26,W,H,[...avoid,parts.at(-1).rect])]){
        assert.ok(!avoid.some(a=>overlaps(a,rect)));
        avoid.push(rect);
      }
      const caption=freeRect(target,510,56,W,H,avoid);
      assert.ok(!avoid.some(a=>overlaps(a,caption)));
      assert.ok(caption[0]>=0&&caption[1]>=0&&caption[2]<=W&&caption[3]<=H);
    }
  }
});
test('all three wires arrive, rejecting malformed paths and impossible steps',()=>{
  const seen=[],s=new Session(()=>{},m=>seen.push(m));
  for(const m of rows.filter(m=>m.turn===1))s.read(JSON.stringify(m));
  const mark=rows[4];
  let seq=12;
  for(const bad of [{paths:[[]]},{paths:[[[0,0],[1,1,1]]]},{step:31},{on:-1},{paths:[]}])
    s.read(JSON.stringify({...mark,...bad,seq:++seq}));
  assert.deepEqual(seen.map(m=>m.seq),Array.from({length:12},(_,i)=>i+1));
});
test('one speech origin, missing or late sentences, bounded approach and cancellation',()=>{
  const {Cues}=require('../desktop/cues.mjs');
  const clock=new Clock(),seen=[],c=new Cues(clock);
  const schedule=(m,lead=0)=>c.wait(m,at=>seen.push([m.t,clock.now(),at]),lead);
  schedule(rows[4],350);schedule({t:'result.step',say:1});
  schedule({t:'scene.set',set:{step:1}});
  c.receive({...rows[7],at_ms:1000});
  clock.tick(5000);assert.equal(seen.length,0);
  c.receive(rows[8]);clock.tick(649);assert.equal(seen.length,0);
  clock.tick(1);clock.tick(350);
  assert.deepEqual(seen,[['mark',5650,6000],['result.step',6000,6000],['scene.set',6000,6000]]);
  schedule(rows[5],400);clock.tick(5000);assert.equal(seen.length,3);
  c.receive(rows[9]);assert.deepEqual(seen.at(-1),['mark',11000,11000]);
  schedule(rows[6]);c.receive({t:'turn.cancel'});c.receive(rows[10]);c.receive(rows[8]);
  clock.tick(10000);assert.equal(seen.length,4);
  schedule({...rows[5],say:7});c.receive({t:'state',value:'idle'});
  c.receive({t:'say',id:7,at_ms:0});clock.tick(1);assert.equal(seen.length,4);
});
