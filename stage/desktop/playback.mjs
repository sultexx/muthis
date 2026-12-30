// Virtual time belongs to the preview only. No timers or objects survive a discarded scene.
export class Clock {
  time = 0;
  serial = 0;
  frames = new Map();
  alarms = new Map();
  now = () => this.time;
  raf = fn => { this.frames.set(++this.serial,fn); return this.serial; };
  cancel = id => this.frames.delete(id);
  later = (fn,ms) => { this.alarms.set(++this.serial,{fn,at:this.time+ms}); return this.serial; };
  clear = id => this.alarms.delete(id);
  tick(ms) {
    this.time += ms;
    for (const [id,alarm] of this.alarms) if (alarm.at<=this.time) {
      this.clear(id);
      alarm.fn();
    }
    for (const id of [...this.frames.keys()]) {
      const fn = this.frames.get(id);
      this.cancel(id);
      fn?.(this.time);
    }
  }
}

// Same gaps as the loopback rehearsal. The recordings themselves are read unchanged.
export function timeline(rows) {
  let at = 0;
  return rows.map(m => {
    const item = { at, m };
    if (m.t==='state') at += ({speaking:0,idle:1200})[m.value] ?? 850;
    if (m.t==='say') at += m.at_ms ? 40 : 180;
    if (m.t==='tool') at += m.state==='started' ? 900 : 400;
    if (m.t==='mark') at += m.turn===4 ? 220 : 2150;
    if (m.t==='scene.open') at += 4600;
    if (['scene.set','undo','redo'].includes(m.t)) at += 3300;
    return item;
  });
}
export class Player {
  constructor(send, tick) { this.send=send; this.tick=tick; this.rate=1; }
  load(rows, end = null) {
    this.rows=rows; this.index=0; this.time=0; this.playing=true;
    this.end=end ?? rows.at(-1).at+(rows.some(row=>row.m.t==='mark')?6500:1700);
    this.advance(0);
  }
  advance(ms, step = false) {
    // Single-step lands on the next message, even when two share a timestamp.
    const next = this.rows[this.index];
    if (step && !next && !Number.isFinite(this.end)) { this.playing=false; return; }
    const stop = step ? (next?.at ?? this.end) : Math.min(this.end,this.time+ms*this.rate);
    const move = to => {
      while (this.time<to) {
        const dt = Math.min(16,to-this.time);
        this.time+=dt;
        this.tick(dt);
      }
    };
    while (this.index<this.rows.length && this.rows[this.index].at<=stop) {
      const {at,m} = this.rows[this.index++];
      move(at);
      this.send(m);
      this.tick(0);
      if (step) break;
    }
    move(stop);
    if (step || this.time===this.end) this.playing=false;
  }
}
