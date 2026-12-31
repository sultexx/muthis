// Only the main process sees the address. The renderer never creates a socket.
const { health,setting } = require('./preferences.cjs');
const scenes = [
  ['part','Named model by id • select, isolate, cut, explode, speed, cam'],
  ['engine', 'Four-stroke cutaway engine • stroke, speed, explode, cam, pv'],
  ['gears', 'Pair of gears • tooth counts z1 and z2, speed, explode'],
  ['circuit', 'DC voltage and currents • R1 through R4, step, height, flow'],
  ['rc', 'Charging capacitor • R, C, step, run'],
  ['cpu', 'Processor and instructions • step, st, n, count']
].map(([name, about]) => ({ name, about }));
const endpoint = value => {
  const match = /^ws:\/\/127\.0\.0\.1:([1-9]\d{0,4})\/\?token=[\w-]{1,256}$/.exec(value);
  return !!match && Number(match[1]) <= 65535;
};
const integer = x => Number.isSafeInteger(x) && x >= 0;
const object = x => x && typeof x === 'object' && !Array.isArray(x);
const text = (s, n) => typeof s === 'string' && s.length <= 2 * n;
const checks = {
  health, setting,
  state: m => ['idle', 'listening', 'thinking', 'speaking'].includes(m.value)
    && (m.level === undefined || (Number.isFinite(m.level) && m.level >= 0 && m.level <= 1)),
  heard: m => text(m.text, 2000),
  say: m => integer(m.id) && text(m.text, 1000) && integer(m.at_ms) && integer(m.dur_ms),
  tool: m => integer(m.id) && text(m.name, 40) && ['started', 'finished', 'failed'].includes(m.state)
    && (m.detail === undefined || text(m.detail, 80)) && (m.ms===undefined || (integer(m.ms) && m.ms<=3600000)),
  mark: m => integer(m.id) && ['circle', 'underline', 'arrow', 'point','box','bracket','correct','number'].includes(m.kind)
    && Array.isArray(m.box) && m.box.length === 4 && m.box.every(v=>Number.isFinite(v) && Math.abs(v)<=32768)
    && m.box[0]<=m.box[2] && m.box[1]<=m.box[3]
    && (m.say === undefined || integer(m.say))
    && (m.kind!=='number' || [1,2,3].includes(m.order))
    && (!['correct','bracket'].includes(m.kind) || !!m.note)
    && (m.note === undefined || text(m.note, 60)),
  'mark.replay': () => true,
  'mark.clear': m => m.ids === undefined || (Array.isArray(m.ids) && m.ids.every(integer)),
  'scene.open': m => scenes.some(s => s.name === m.scene) && (m.set === undefined || object(m.set)),
  'scene.set': m => scenes.some(s => s.name === m.scene) && object(m.set),
  'scene.close': () => true, undo: () => true, redo: () => true
};

class Session {
  constructor(write, draw, preferences={voice:1},parts=[]) {
    this.parts=parts.slice(0,200).map(({id,name,aliases})=>({id,names:[...new Set([name,...aliases])].slice(0,12).map(s=>s.slice(0,40))}));
    this.preferences=preferences;
    this.write = write;
    this.draw = draw;
    this.sent = this.seen = this.turn = 0;
    this.waiting = this.cancelled = false;
  }
  send(t, fields = {}, turn=this.turn) {
    this.write(JSON.stringify({ v: 1, turn, seq: ++this.sent, t, ...fields }));
  }
  start() {
    this.send('hello', { scenes, parts:this.parts });
    this.send('setting',{key:'voice',value:this.preferences.voice});
  }
  report(turn,fields,closed) {
    if (!fields) {
      this.scene=null;
      if (closed) this.send('scene.close',{scene:closed});
    } else if (turn===this.turn && !this.waiting) {
      this.scene=fields;
      this.send('scene.state',fields);
    }
  }
  read(raw) {
    if (typeof raw !== 'string' || Buffer.byteLength(raw) > 65536) return;
    let m;
    try { m = JSON.parse(raw); } catch { return; }
    if (m?.v !== 1 || typeof m.t !== 'string' || !integer(m.turn) || !integer(m.seq) || m.seq <= this.seen) return;
    // Sequence numbers are connection-wide. A late packet also consumes its number.
    const gap = m.seq !== this.seen + 1;
    this.seen = m.seq;
    if (gap) {
      this.waiting = true;
      this.send('sync');
    }
    if (m.turn < this.turn) return;
    if (m.t === 'turn.cancel') {
      if (!this.cancelled || this.turn !== m.turn) this.draw(m);
      this.cancelled = true;
      this.turn = m.turn;
      return;
    }
    if (m.turn === this.turn && this.cancelled) return;
    if (m.t === 'turn.start') {
      const snapshot = this.waiting || this.turn === m.turn;
      this.waiting = this.cancelled = false;
      this.turn = m.turn;
      this.draw({ ...m, snapshot });
      return;
    }
    if (m.turn !== this.turn || this.waiting) return;
    if (m.t === 'sync') {
      this.start();
      if (this.scene) this.send('scene.state', this.scene);
    } else if (Object.hasOwn(checks, m.t) && checks[m.t](m)) this.draw(m);
  }
}
module.exports = { Session, endpoint };
