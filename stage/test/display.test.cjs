const { test }=require('node:test');
const assert=require('node:assert/strict');
const { monitor }=require('../desktop/display.cjs');
const primary={id:1,bounds:{x:0,y:0,width:1536,height:864}},second={id:2,bounds:{x:-1280,y:-80,width:1280,height:720}};
const screen={getPrimaryDisplay:()=>primary,screenToDipPoint:({x,y})=>({x:x/1.5,y:y/1.5}),
  getAllDisplays:()=>[primary,second]};
test('an explicit physical point chooses the monitor without offsetting monitor-local marks',()=>{
  assert.equal(monitor(screen,[-960,100]),second);
  for (const value of [null,{},[],['left',1],[Infinity,0],[-4500,0],undefined])
    assert.equal(monitor(screen,value),primary);
});
