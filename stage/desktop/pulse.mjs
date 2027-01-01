// Same epoch in both isolated renderers and in the main process.
import { stage,preview } from './preview.mjs';
const now=()=>performance.timeOrigin+performance.now();
const layer=location.pathname.includes('scene')?'model':'pen';
let gaps=[];
let active, last, painted=0, activity='', late=0, timer;
const send=(type,data)=>stage.action(type,{layer,...data});
if(stage.endurance)new PerformanceObserver(list=>{
  for(const {startTime,duration} of list.getEntries())if(duration>=75)
    send('longTask',{at:Math.round(performance.timeOrigin+startTime),duration});
}).observe({type:'longtask'});
export function visible(m) {
  if (!m?.received || preview) return;
  if(active?.ref===m.seq)active.drawn=true;
  requestAnimationFrame(()=>send('visible',{ref:m.seq,turn:m.turn,about:m.t,value:now()-m.received}));
}
export function frame(moving) {
  if (preview) return;
  const time=now();
  if(stage.endurance){
    if(last)gaps.push(time-last);
    if(gaps.length>=120||(!moving&&gaps.length)){
      send('ticks',{gaps});gaps=[];
    }
  }
  if(last && time-last>33) {
    late++;
    if(time-last>100) send('stall',{value:time-last,about:layer+' '+activity,
      ...(stage.endurance?{at:Math.round(last),until:Math.round(time),hidden:document.hidden}:{})});
  }
  painted=time;
  last=moving?time:0;
}
// Track the model page while an asynchronous asset is in flight. Waiting
// for a read is visible latency. A blocked frame is a separate observation.
export function loadingFrames(stillLoading){
  if(preview)return;
  const tick=()=>{
    if(!stillLoading())return;
    frame(true);
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}
export function activityFor(m) {
  if (preview) return;
  if (m.t==='probe') {probe(m);return true;}
  if (m.t==='turn.start') late=0;
  // A burst can deliver two commands with stamps before the same completed
  // paint. The second command must not rewind either renderer's frame clock.
  if (!last&&m.received&&['scene.open','mark','tool','turn.cancel','scene.set'].includes(m.t))
    last=Math.max(painted,m.ready??m.received);
  if (m.t==='turn.cancel'||(m.t==='state'&&m.value==='idle')) send('late',{value:late,turn:m.turn});
  if(m.received && !['cursor','locate'].includes(m.t)) activity=[m.t,m.scene,m.set?.style].filter(Boolean).join(' ');
  return false;
}
// In the benchmark only, sample page availability separately from content
// submission. A still drawing does not need a render loop in production.
export function watchGPU() {
  const gl=WebGL2RenderingContext.prototype;
  for(const name of ['createProgram','bufferData','bufferSubData']) {
    const original=gl[name];
    gl[name]=function(...args){
      if(active) {
        if(name==='createProgram') active.programs++;
        else {
          const i=name==='bufferData'?1:2, data=args[i];
          const bytes=typeof data==='number'?0:(args[4]||data.length||data.byteLength)*(data.BYTES_PER_ELEMENT||1);
          active.bytes+=bytes;active.batch+=bytes;
        }
      }
      return original.apply(this,args);
    };
  }
}
function probe(m) {
  cancelAnimationFrame(timer);
  if(active) send('samples',active);
  active=null;
  if(!m.span)return;
  const a=active={ref:m.seq,times:[],programs:0,bytes:0,batch:0,maxBatch:0};
  function tick(){
    const time=now();
    a.times.push(time-m.received);
    a.maxBatch=Math.max(a.maxBatch,a.batch);a.batch=0;
    if(time-m.received<m.span || (!a.drawn&&layer==='model'&&!m.close&&time-m.received<7500) || (layer==='model'&&a.times.length<6))timer=requestAnimationFrame(tick);
    else {send('samples',a);active=null;}
  }
  timer=requestAnimationFrame(tick);
}
