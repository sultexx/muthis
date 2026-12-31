const test=require('node:test'),assert=require('node:assert/strict');
test('a fast approach can start one squeeze in eight seconds',async()=>{
  const {Awake}=await import('../desktop/awake.mjs');
  const a=new Awake(),body={x:300,y:50};
  for(const t of [100,500,8400]){
    a.move({x:100,y:50},body,t,false);a.move({x:260,y:50},body,t+35,false);
    assert.equal(a.pose(body,t+130,'natural',false,false).squeeze>0,t!==500);
  }
  assert.equal(a.pose(body,8500,'quiet',false,false).squeeze,undefined);
  assert.ok(a.pose(body,8500,'natural',false,false).gaze[0]<0);
  assert.equal(a.pose(body,8500,'natural',true,false).gaze[0],0);
});
test('placements fit and away avoids occupied corners',async()=>{
  const {place}=await import('../desktop/awake.mjs');
  const settings={corner:'bottom-right',size:.72};
  for(const to of ['left','right','top','bottom','here','home','away']){
    const p=place(to,1500,800,settings,{x:1490,y:2},[[0,0,300,300],[1200,400,1500,800]]);
    assert.ok(p.x>0&&p.x<1&&p.y>0&&p.y<1);
    if(to==='away')assert.ok(p.x<.5&&p.y>.5);
  }
});
