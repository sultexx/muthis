const { test }=require('node:test');
const assert=require('node:assert/strict');
const { settings,health }=require('../desktop/preferences.cjs');
test('reject non-finite preferences, unsupported states and unverified status',()=>{
  assert.deepEqual(settings({corner:'away',size:2,pace:'2',voice:Infinity,answers:true,other:4}),settings());
  const row={service:'mic',ok:true,checked_ms:Date.now(),hint:'one line'};
  assert.equal(health(row),true);
  for (const patch of [{ok:1},{checked_ms:0},{service:'other'},{hint:'a\nb'},{hint:'A'.repeat(121)}])
    assert.equal(health({...row,...patch}),false);
});
