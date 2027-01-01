const test=require('node:test'),assert=require('node:assert/strict');
global.matchMedia=()=>({matches:false});
const {Ink}=require('../ink.js');
const {strokes,lean,progress,arc,route,flightTime}=require('../desktop/hand.mjs');
const {contact}=require('../desktop/motion.mjs');
const ink=new Ink({getContext:()=>({})});
ink.measure=p=>p.str.length*p.size*.48;
test('a circle around a 40 by 16 word never takes the body around it',()=>{
  const box=[80,92,120,108];
  const samples=Array.from({length:55},(_,i)=>{
    const a=i*Math.PI/26-2.1;
    return contact([100+28*Math.cos(a),100+15.4*Math.sin(a)],box,.72,true).turn;
  });
  let degrees=0;
  for(let i=1;i<samples.length;i++){
    const d=samples[i]-samples[i-1];
    degrees+=Math.abs(Math.atan2(Math.sin(d),Math.cos(d)))*180/Math.PI;
  }
  assert.ok(degrees<=60,'body turned '+degrees);
});
test('sample the actual strokes and lifts, including the ends, at both display rates',()=>{
  const stats=require('./stats.cjs').stats;
  for(const hz of [60,144]){
    const turns=[],rates=[],speeds=[],accelerations=[],steps=[];
    for(const [w,h] of [[40,16],[144,48],[420,310]])for(const kind of
      ['circle','underline','correct','arrow','point','bracket','box','number','trace']){
      const box=[220,250,220+w,250+h];
      const parts=strokes(ink,{kind,box,order:1,note:'هنا',
        paths:[[[220,250],[220+w,250],[220+w,250+h]],[[220+w/2,250],[220+w/2,250+h]]]},
        1536,864,[40,180]);
      if(kind==='circle')assert.ok(parts[0].ms>=450&&parts[0].ms<=(w===40?600:900));
      if(kind==='underline')assert.ok(parts[0].ms>=250&&parts[0].ms<=400);
      if(kind==='correct')assert.equal(parts.length,3);
      let prev;
      for(const p of parts){
        const start=ink.point(p,0);
        if(prev){
          const ms=flightTime(prev,start);
          assert.ok(ms>=250&&ms<=450);
          assert.ok(Math.abs(arc(prev,start,1)[1]-start[1])<.01);
          assert.ok(arc(prev,start,.5)[1]<(prev[1]+start[1])/2);
        }
        let angle=0,total=0,point=start,velocity=[0,0];
        for(let i=1;i<=Math.ceil(p.ms*hz/1000);i++){
          const u=Math.min(1,i*1000/(hz*p.ms)),pose=lean([800,300],box,u,p.ms);
          const delta=Math.abs(pose.turn-angle)*180/Math.PI;
          rates.push(delta*hz);total+=delta;angle=pose.turn;
          const q=ink.point(p,progress(p,u)),v=q.map((x,j)=>(x-point[j])*hz);
          speeds.push(Math.hypot(...v));steps.push(Math.hypot(...v)/hz);
          accelerations.push(Math.hypot(...v.map((x,j)=>x-velocity[j]))*hz);
          point=q;velocity=v;
        }
        prev=point;turns.push(total);
      }
    }
    console.log(hz,{turn:stats(turns),degreesPerSec:stats(rates),speed:stats(speeds),acceleration:stats(accelerations),step:stats(steps)});
    assert.ok(Math.max(...turns)<=60&&Math.max(...rates)<=240);
    assert.ok(Math.max(...speeds)<3400&&Math.max(...accelerations)<250000&&Math.max(...steps)<3400/hz);
  }
});
test('a wire starts at the closest end, slows at a branch and never cuts the corner',()=>{
  const paths=[[[20,0],[20,80]],[[0,0],[80,0],[80,40]]];
  assert.deepEqual(route(paths,[81,40])[0],[[80,40],[80,0],[20,0],[0,0]]);
  const [p]=strokes(ink,{kind:'trace',box:[0,0,80,80],paths},960,600,[81,40]);
  for(const t of p.times.slice(1,-1)){
    const at=ms=>progress(p,ms/p.ms);
    assert.ok(at(t+5)-at(t-5)<at(t-45)-at(t-55));
  }
});
test('a numbered ring and its text move together when the adjoining word uses its usual spot',()=>{
  const {overlaps}=require('../desktop/hand.mjs');
  const box=[150,45,211,64],other=[94,43,143,69];
  const [ring,label]=strokes(ink,{kind:'number',box,step:12},960,540,[200,400],[other]);
  for(const word of [box,other])assert.equal(overlaps(label.rect,word),false);
  for(const [x,y] of ring.pts){
    assert.ok(x>=label.rect[0]&&x<=label.rect[2]&&y>=label.rect[1]&&y<=label.rect[3]);
  }
});
