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
const RESULT_BYTES=768*1024;
const one=(array,fn,n)=>Array.isArray(array)&&array.length<=n&&array.every(fn);
const optional=(x,fn)=>x===undefined||fn(x);
const bounded=n=>v=>integer(v)&&v>0&&v<=n;
const block=n=>v=>typeof v==='string'&&[...v].length<=n;
const line=bounded(1e6);
const traceStep=p=>object(p)&&line(p.line)&&optional(p.out,block(200))&&
  optional(p.vars,vars=>one(vars,pair=>Array.isArray(pair)&&pair.length===2&&block(40)(pair[0])&&block(80)(pair[1]),12));
const cell=block(80);
const paths=a=>one(a,p=>one(p,q=>one(q,n=>Number.isInteger(n)&&n>=-32768&&n<=32767,2)&&q.length===2,64)&&p.length>=2,40)&&a.length>0;
function picture(data) {
  if(typeof data!=='string'||data.length>700000||data.length%4||!/^[A-Za-z0-9+/]+={0,2}$/.test(data))return false;
  const p=Buffer.from(data.slice(0,16),'base64');
  return p.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10]))||
    (p[0]===255&&p[1]===216&&p[2]===255)||
    (p.toString('latin1',0,4)==='RIFF'&&p.toString('latin1',8,12)==='WEBP');
}
const bodies={
  code:b=>optional(b.steps,a=>one(a,traceStep,200))&&optional(b.text,block(20000))&&optional(b.out,block(8000))&&optional(b.err,block(4000))&&
    optional(b.from,line)&&optional(b.marks,a=>one(a,line,40))&&optional(b.exit,x=>Number.isInteger(x)&&x>=-2147483648&&x<=2147483647),
  table:b=>optional(b.head,h=>one(h,cell,12))&&one(b.rows,r=>one(r,cell,12),60),
  image:b=>bounded(8192)(b.w)&&bounded(8192)(b.h)&&picture(b.data)&&optional(b.box,a=>Array.isArray(a)&&a.length===4&&
    a.every(n=>Number.isInteger(n)&&n>=-32768&&n<=32767)&&a[0]<=a[2]&&a[1]<=a[3])
};
function result(m){
  return integer(m.id)&&optional(m.open,x=>typeof x==='boolean')&&cell(m.title)&&optional(m.note,block(200))&&optional(m.of,integer)&&optional(m.say,integer)&&
    optional(m.ms,n=>integer(n)&&n<=3600000)&&['executed','calculated','extracted','generated','predicted','failed'].includes(m.origin)&&
    typeof m.kind==='string'&&Object.hasOwn(bodies,m.kind)&&object(m.body)&&bodies[m.kind](m.body);
}
const checks = {
  'build.start':m=>integer(m.id)&&cell(m.title)&&optional(m.eta_ms,n=>integer(n)&&n<=3600000),
  'build.line':m=>integer(m.id)&&block(8000)(m.line),
  'build.end':m=>integer(m.id)&&['ready','failed','cut'].includes(m.state),
  guide:()=>true,
  'result.more':m=>integer(m.id)&&optional(m.text,block(4000))&&optional(m.end,x=>typeof x==='boolean'),
  'result.step':m=>integer(m.id)&&bounded(200)(m.n)&&optional(m.say,integer),
  feel:m=>['proud','sorry','greet','puzzled'].includes(m.value),
  result,
  'result.close':m=>optional(m.all,x=>typeof x==='boolean')&&optional(m.ids,a=>one(a,integer,16)),
  body:m=>optional(m.to,p=>['left','right','top','bottom','away','here','home'].includes(p))&&
    optional(m.mood,p=>['quiet','natural','playful'].includes(p)),
  health, setting,
  state: m => ['idle', 'listening', 'thinking', 'speaking'].includes(m.value)
    && (m.level === undefined || (Number.isFinite(m.level) && m.level >= 0 && m.level <= 1)),
  heard: m => text(m.text, 2000),
  say: m => integer(m.id) && text(m.text, 1000) && integer(m.at_ms) && integer(m.dur_ms),
  tool: m => integer(m.id) && text(m.name, 40) && ['started', 'finished', 'failed'].includes(m.state)
    && (m.detail === undefined || text(m.detail, 80)) && (m.ms===undefined || (integer(m.ms) && m.ms<=3600000)),
  mark: m => integer(m.id) && ['circle', 'underline', 'arrow', 'point','box','bracket','correct','number','trace'].includes(m.kind)
    && optional(m.step,bounded(30)) && optional(m.on,integer) && optional(m.paths,paths)
    && (m.kind!=='trace'||m.paths!==undefined)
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
  saved({id,name,aliases}){
    this.parts.unshift({id,names:[...new Set([name,...aliases])].slice(0,12).map(s=>s.slice(0,40))});
    this.parts.length=Math.min(200,this.parts.length);
    this.hello();
  }
  hello(){
    this.send('hello', { scenes, parts:this.parts, can:['results','timed','trace','steps','live','guide','recipes'] });
  }
  start() {
    this.hello();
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
    if(typeof raw!=='string')return;
    const bytes=Buffer.byteLength(raw);
    if(bytes>RESULT_BYTES)return;
    let m;
    try { m = JSON.parse(raw); } catch { return; }
    if(bytes>65536&&m?.t!=='result')return;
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
module.exports = { Session, endpoint, RESULT_BYTES };
