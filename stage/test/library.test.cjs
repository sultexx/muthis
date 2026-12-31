const {test}=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const parts=path.join(__dirname,'../parts');
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-6,a+' vs '+b);

test('each saved assembly resolves by id and alias without evaluating its source',async()=>{
  const {library}=require('../desktop/library.cjs');
  const index=library(parts);
  const rows=await index.list();
  assert.deepEqual(rows.map(p=>p.id).sort(),fs.readdirSync(parts,{withFileTypes:true}).filter(r=>r.isDirectory()).map(r=>r.name).sort());
  const first=await index.asset('esp32_s3');
  assert.equal((await index.asset('ESP32-S3')).bytes,first.bytes);
  assert.equal((await index.asset('إي إس بي')).meta.id,'esp32_s3');
  assert.equal((await index.asset('محرك خطوات')).meta.id,'stepper');
  for(const id of ['../parts','constructor','toString','','..',null,{}]) await assert.rejects(()=>index.asset(id));
});
test('an unfinished build cannot hide saved models, and a completed one opens on the next request',async t=>{
  const out=path.join(__dirname,'out');
  fs.mkdirSync(out,{recursive:true});
  const root=fs.mkdtempSync(path.join(out,'local-parts-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const copy=id=>fs.cpSync(path.join(parts,id),path.join(root,id),{recursive:true});
  copy('servo');
  fs.mkdirSync(path.join(root,'drone'));
  fs.writeFileSync(path.join(root,'drone','part.json'),'{');
  const index=require('../desktop/library.cjs').library(root);
  assert.deepEqual((await index.list()).map(p=>p.id),['servo']);
  assert.equal((await index.asset('servo')).meta.id,'servo');
  await assert.rejects(index.asset('drone'));
  copy('drone');
  assert.equal((await index.asset('درون')).meta.id,'drone');
  assert.equal((await index.list()).length,2);
  const reopened=require('../desktop/library.cjs').library(root);
  assert.deepEqual((await reopened.asset('drone')).bytes,(await index.asset('drone')).bytes);
});

test('a blueprint separates layers along the viewing axis and restores measured views on assembly',async()=>{
  const {viewFor}=await import('../desktop/joints.mjs');
  for (const id of ['breadboard','ball_bearing','servo','dc_motor']) {
    const m=require('../parts/'+id+'/part.json');
    const plan={style:'plan',cam:'auto',explode:0};
    assert.deepEqual(viewFor(m,plan),m.projection?m.views.front:m.views.side);
    assert.deepEqual(viewFor(m,{...plan,explode:1,cam:'side'}),m.views.side);
    if(m.projection){
      assert.deepEqual(viewFor(m,{...plan,explode:1}),m.views.apart);
      assert.deepEqual(viewFor(m,{...plan,explode:.6}),m.views.apart);
    }
  }
});

test('rotation stops at the inspected rest pose before any group separates',async()=>{
  const {transition}=await import('../desktop/joints.mjs');
  const start=19.3;
  assert.equal(transition(0,1,start,0).angle,start);
  for(let step=0;step<=100;step++){
    const {angle,e}=transition(0,1,start,step/100);
    if (e>0) near(angle,0);
  }
  assert.deepEqual(transition(0,1,start,1),{angle:0,e:1});
  assert.deepEqual(transition(.4,0,0,1),{angle:0,e:0});
});
test('the two rod eyes follow the throw and slider over two revolutions',async()=>{
  const {pose}=await import('../desktop/joints.mjs');
  const engine=require('../parts/engine/part.json');
  const part=id=>engine.parts.find(p=>p.id===id);
  for(let i=0;i<=720;i++) {
    const t=i*Math.PI/180, r=pose(part('rod'),t),p=pose(part('piston'),t);
    near(r.x,34*Math.sin(t));near(34+r.y,34*Math.cos(t));
    near(r.x-126.4*Math.sin(r.rotation),0);
    near(r.y+126.4*Math.cos(r.rotation),p.y+126.4);
    near(pose(part('camIn'),t).rotation,pose(part('crank'),t).rotation/2);
    if(i===90)near(pose(part('valveIn'),t).y,-10.4);
    if(i===630)near(pose(part('valveOut'),t).y,-10.4);
  }
});
test('drives reproduce the tooth counts and seven balls stay on the pitch circle',async()=>{
  const {pose}=await import('../desktop/joints.mjs');
  const ratio=(name,id)=>require('../parts/'+name+'/part.json').parts.find(p=>p.id===id).ratio;
  near(ratio('stepper','output'),1/64);
  near(ratio('gear_pair','wheel'),-.5);
  near(ratio('servo','output'),ratio('servo','wiper'));
  const balls=require('../parts/ball_bearing/part.json').parts.filter(p=>p.orbit);
  assert.equal(balls.length,7);
  for (const p of balls)for(let i=0;i<256;i++){
    const q=pose(p,i*.1);
    near(Math.hypot(q.x+p.pivot[0],q.y+p.pivot[1]),7.5);
  }
});
