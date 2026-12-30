const { test } = require('node:test');
const assert = require('node:assert/strict');
const { Session, endpoint } = require('../desktop/session.cjs');

function setup() {
  const sent = [], drawn = [];
  const session = new Session(raw => sent.push(JSON.parse(raw)), m => drawn.push(m));
  let seq = 0;
  const feed = (turn, t, extra = {}, n = ++seq) => {
    seq = n;
    session.read(JSON.stringify({ v: 1, turn, seq, t, ...extra }));
  };
  session.start();
  return { sent, drawn, feed, session };
}

test('stage mark extensions require bounded data, including a real correction and an order',()=>{
  const {feed,drawn}=setup();
  feed(1,'turn.start');
  const mark={id:1,box:[2,3,180,50]};
  for (const kind of ['box','bracket','correct','number']) feed(1,'mark',{...mark,kind,note:'text',order:2});
  for (const kind of ['correct','bracket','number']) feed(1,'mark',{...mark,kind,order:4});
  feed(1,'mark.replay');
  assert.deepEqual(drawn.map(m=>m.kind||m.t),['turn.start','box','bracket','correct','number','mark.replay']);
});

test('only the literal loopback socket with a one-time token can be used', () => {
  assert.equal(endpoint('ws://127.0.0.1:1234/?token=once'), true);
  for (const host of ['localhost', '127.1', '127.0.0.1@elsewhere', 'evil', '0.0.0.0']) {
    assert.equal(endpoint('ws://' + host + ':1234/?token=once'), false);
  }
  for (const url of [undefined, 'ws://127.0.0.1:1234/', 'ws://127.0.0.1:1234/?token=a&b=c',
                     'ws://127.0.0.1:99999/?token=value']) assert.equal(endpoint(url), false);
});

test('hello first, independent counters, repeats and late turns go nowhere', () => {
  const { sent, drawn, feed } = setup();
  assert.equal(sent[0].t, 'hello');
  assert.ok(sent[0].scenes.some(s => s.name === 'engine'));
  assert.ok(!sent[0].scenes.some(s => s.name === 'search'));
  feed(2, 'turn.start');
  feed(2, 'state', { value: 'thinking' });
  feed(2, 'state', { value: 'listening' }, 2);
  feed(2, 'turn.cancel');
  feed(2, 'say', { id: 0, text: 'late' });
  feed(2, 'turn.start');
  feed(3, 'turn.start');
  feed(2, 'turn.cancel');
  feed(2, 'scene.open', { scene: 'engine' });
  feed(3, 'sync');
  assert.deepEqual(drawn.map(m => m.t), ['turn.start', 'state', 'turn.cancel', 'turn.start']);
  assert.deepEqual(sent.map(m => [m.v, m.t, m.turn, m.seq]), [[1, 'hello', 0, 1], [1,'setting',0,2], [1, 'hello', 3, 3], [1,'setting',3,4]]);
});

test('request one snapshot on a gap, suppress partial updates and allow a same-turn snapshot', () => {
  const { sent, drawn, feed } = setup();
  feed(9, 'turn.start');
  feed(9, 'state', { value: 'thinking' }, 4);
  feed(9, 'state', { value: 'speaking' });
  feed(9, 'turn.start');
  feed(9, 'state', { value: 'idle' });
  assert.deepEqual(sent.map(m => m.t), ['hello', 'setting', 'sync']);
  assert.equal(sent[2].turn, 9);
  assert.deepEqual(drawn.map(m => m.t), ['turn.start', 'turn.start', 'state']);
  assert.equal(drawn[1].snapshot, true);
});

test('a cancellation across a gap is immediate and a snapshot cannot revive it', () => {
  const { drawn, feed, session } = setup();
  feed(1, 'turn.start');
  feed(1, 'turn.cancel', {}, 5);
  feed(1, 'turn.start');
  feed(1, 'mark', { kind: 'point', box: [10, 10, 10, 10], id: 1 });
  assert.deepEqual(drawn.map(m => m.t), ['turn.start', 'turn.cancel']);
  assert.doesNotThrow(() => session.read('not json'));
  feed(2, 'turn.start');
  feed(2, 'scene.open', { scene: 'search' });
  feed(2, 'mark', { id: 3, kind: 'arrow', box: [1, 2] });
  assert.equal(drawn.length, 3);
});
