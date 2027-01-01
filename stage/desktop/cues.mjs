// Convert the main process stamp once. A delayed IPC dispatch must not shift
// either layer's sentence origin. Preview and unit tests use a virtual clock.
export const realtime={
  now:()=>performance.now(),later:(fn,ms)=>setTimeout(fn,ms),clear:id=>clearTimeout(id),
  stamp:m=>m.received==null?performance.now():m.received-performance.timeOrigin
};
export class Cues {
  entries=new Set();
  times=new Map();
  constructor(clock=realtime){this.clock=clock;}
  cancel(test=()=>true){
    for(const e of this.entries)if(test(e.m)){
      this.clock.clear(e.timer);
      this.entries.delete(e);
    }
  }
  receive(m){
    if(['turn.start','turn.cancel','offline'].includes(m.t)||m.t==='state'&&m.value==='idle'){
      this.cancel();this.start=null;this.times.clear();
    }
    if(m.t==='mark.clear'||m.t==='result.close'){
      const marks=m.t==='mark.clear';
      this.cancel(p=>(marks?p.t==='mark':p.t.startsWith('result'))&&(m.all||m.ids?.includes(p.id)));
    }
    if(m.t==='scene.open'||m.t==='scene.close')this.cancel(p=>p.t==='scene.set');
    if(m.t==='say')this.times.set(m.id,m.at_ms??0);
    else if(m.t==='state'&&m.value==='speaking')this.start??=this.clock.stamp?.(m)??this.clock.now();
    else return;
    for(const e of this.entries)this.arm(e);
  }
  wait(m,fn,lead=0){
    const id=m.t==='say'?m.id:m.t==='scene.set'?m.set?.step:m.say;
    if(id==null||m.restored){fn();return;}
    const e={id,m,fn,lead};
    this.entries.add(e);
    this.arm(e);
  }
  arm(e){
    const ms=this.times.get(e.id);
    if(e.timer!=null||ms==null||this.start==null&&e.id!==0)return;
    const now=this.clock.now(),at=(this.start??now)+ms;
    const fire=()=>{
      if(this.entries.delete(e))e.fn(Math.max(at,this.clock.now()));
    };
    if(now>=at-e.lead)fire();
    else e.timer=this.clock.later(fire,at-e.lead-now);
  }
}
