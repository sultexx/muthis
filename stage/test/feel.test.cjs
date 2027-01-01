const test=require('node:test'),assert=require('node:assert/strict');
const {Session}=require('../desktop/session.cjs');
test('only supported gestures enter the renderer',()=>{
  const seen=[],s=new Session(()=>{},m=>seen.push(m.value));
  for(const [i,value] of ['greet','sorry','puzzled','proud','made-up'].entries())
    s.read(JSON.stringify({v:1,seq:i+1,turn:0,t:'feel',value}));
  assert.deepEqual(seen,['greet','sorry','puzzled','proud']);
});
test('states outlive gestures and consecutive thinking cycles differ',()=>{
  const {expression,gesture}=require('../desktop/expressions.mjs');
  assert.notDeepEqual(expression('thinking',2000),expression('thinking',5200));
  assert.ok(expression('thinking',1000).gaze[1]<0);
  assert.ok(expression('listening',400,1).squeeze>expression('listening',400,0).squeeze);
  for(const name of ['proud','sorry','puzzled','greet','cut']){
    assert.ok(gesture(name,300));
    assert.equal(gesture(name,1201),null);
    assert.equal(gesture(name,300,true),null);
  }
});
