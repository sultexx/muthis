const { test } = require('node:test');
const assert = require('node:assert/strict');
const { Motion, SPEED, home, beside, contact } = require('../desktop/motion.mjs');
test('retargets, overshoot, exact nib contact and speed cap at different rates', () => {
  for (const hz of [30,60,144,240]) {
    const m = new Motion(0,0);
    let overshoot = false;
    for (let i=0;i<hz*3;i++) {
      const [x,y] = [m.x,m.y];
      const goal = i < hz ? {x:500,y:0} : i < hz*1.1 ? {x:3800,y:2000} : contact([220,380],[210,340,320,380],.72);
      m.move(goal,1/hz,false,i >= hz*1.1);
      assert.ok(Math.hypot(x-m.x,y-m.y) <= SPEED/hz+1e-6);
      if (i < hz && m.x>500) overshoot = true;
    }
    assert.ok(overshoot);
    assert.ok(Math.abs(m.x+54*.72*Math.sin(m.turn)-220)<.01);
    assert.ok(Math.abs(m.y-54*.72*Math.cos(m.turn)-380)<.01);
  }
});
test('reduced motion only moves while invisible, then fades in', () => {
  const m = new Motion(0,0);
  for (let i=0;i<30;i++) {
    const before = m.x;
    m.move({x:500,y:450},.01,true);
    if (before!==m.x) assert.equal(m.alpha,0);
  }
  assert.equal(m.x,500); assert.equal(m.alpha,1);
});
test('a late display callback cannot spend two frames of travel in one jump',()=>{
  const m=new Motion(200,120);
  m.move({x:1400,y:760},.034,false);
  assert.ok(Math.hypot(m.x-200,m.y-120)<=SPEED/60+1e-6);
});
test('the resting side avoids the pointer and other text', () => {
  assert.ok(home(800,600,'top-left',1)[0]<90);
  const box = [250,200,400,225], cursor = {x:467,y:213};
  const [x,y] = beside(box,800,600,.9,cursor,[[120,120,230,350]]);
  assert.ok(y<160 || y>275);
  assert.ok(Math.hypot(x-cursor.x,y-cursor.y)>100);
});
