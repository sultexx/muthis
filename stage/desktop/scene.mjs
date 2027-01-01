import { activityFor, loadingFrames, frame, visible, watchGPU } from './pulse.mjs';
import { Space } from '../kit.js';
import {Papers} from './results.mjs';
import {Cues} from './cues.mjs';
import {AssemblyView} from './assembly.mjs';
import {Surface} from './surface.mjs';
import {Preparation} from './warm.mjs';
import {installLines} from './lines.mjs';
import { Part } from './part.mjs';
import { Ink } from '../ink.js';
import { Sheets, PAPER } from '../styles.js';
import { Engine } from '../scene-engine.js';
import { Gears } from '../scene-gears.js';
import { Circuit } from '../scene-circuit.js';
import { Cpu } from '../scene-cpu.js';
import { Rc } from '../scene-rc.js';
import { attachTags } from '../tags.js';
import { stage, preview } from './preview.mjs';
import { Calculation } from './calculation.mjs';
import { factsFor, rc } from './facts.mjs';
import { clamp, driveTransitions } from '../core.js';

const models = { engine: Engine, gears: Gears, circuit: Circuit, rc: Rc, cpu: Cpu };
if (preview) models.search=Calculation;
const $ = id => document.getElementById(id);
let broken=false,changes=[];
if(stage.benchmark)watchGPU();
function fail(event) {
  if(stage.debug)console.error(event?.error?.stack||event?.reason?.stack||'Scene failed');
  if (!broken) stage.action('broken');
  broken=true;
}
addEventListener('error',fail);
addEventListener('unhandledrejection',fail);
$('gl').addEventListener('webglcontextlost',fail);
const space = new Space($('gl'), preview || stage.debug), ink = new Ink($('ink'));
const app = {
  floating:!preview,ink, space, sheet: new Sheets($('sheet')), card: $('card'), four: $('four'),
  wake() { ink.dirty=true; wake(); },
  far(on, solid = on) { this.solid = solid; },
  room(style) { document.body.dataset.style = style; },
  lights(a, b, ms, solid) { this.far(!PAPER[b], solid); this.room(b); },
  panel() { this.room(this.scene.s.style); }
};
const { tagLayer,clearTags } = attachTags(app, $('tags'));
let scene, last = 0, turn = 0,serial,restore;
const surface=preview?null:new Surface(app,
  (t,set)=>receive({t,set,scene:scene.name,turn}),
  (type,a,b)=>{
    if(type==='hover'){mouse=a;hover();}
    if(type==='rotate')orbit(a,b);
    if(type==='pick')pickAt(a,b);
    if(type==='zoom')zoom(a);
    if(type==='reset')$('reset').click();
  });
const papers=surface?new Papers(surface):null;
const assembly=new AssemblyView();
function fit() {
  const [W,H]=surface?surface.size():[innerWidth,innerHeight];
  Object.assign(app,{W,H});
  if (W<300 || H<250) return;
  const h = H-(preview?70:48), w = Math.min(W-20,h*1.55);
  const R = app.R = { x: (W - w) / 2, y: preview?54:24, w, h };
  app.win = { right: R.x - 22 };
  app.wide = true;
  document.body.classList.add('wide');
  for (const [key, px] of Object.entries(R)) document.body.style.setProperty('--s' + key, px + 'px');
  space.size(W, H);
  ink.size(W, H, devicePixelRatio);
  scene?.resize?.(W, H);
  scene?.aim(0, true);
  wake();
}
// Scene transitions share one frame queue. The web prototype keeps browser timing.
const jobs=[];
let pending=null, finishing=false;
function wake() {
  if (!broken && scene && pending===null) pending=requestAnimationFrame(render);
}
driveTransitions(fn=>{
  if (finishing) fn(Infinity);
  else { jobs.push(fn); wake(); }
});
function finish() {
  finishing=true;
  for (const fn of jobs.splice(0)) fn(Infinity);
  for (const animation of document.getAnimations()) animation.finish();
  if (scene.b?.target) {
    for (const k of ['V','I']) Object.assign(scene.b.see[k],scene.b.target[k]);
  }
  if (scene.p && 'v' in scene.p)
    scene.p.v=scene.s.speed*(scene instanceof Engine?3.4:1.5);
  // Promise continuations from completed glides run before the next paint.
  wake();
}
function moving() {
  const s=scene.s;
  return (s.speed>0 && !(scene.name==='part' && s.explode)) || s.run || scene.p?.v>0 ||
    (scene instanceof Circuit && !PAPER[s.style] && s.flow);
}
function render(now) {
  pending=null;
  if (broken || !scene) return;
  const dt = Math.max(0,Math.min(.05,(now-last)/1000));
  last=now;
  for (const fn of jobs.splice(0)) fn(now);
  if (finishing) {
    space.rig.jump({});
    finishing=false;
    ink.dirty=true;
  } else space.rig.step(dt);
  if (space.rig.far()>.0001) ink.dirty=true;
  scene.frame(dt);
  if(surface&&scene.floor)scene.floor.visible=false;
  space.draw();
  if(openingFrame&&surface)surface.el.hidden=false;
  tagLayer();
  ink.frame();
  const active=jobs.length || moving() || space.rig.far()>.0001;
  frame(active);
  if(openingFrame){
    openingFrame=false;
    assembly.close();
    surface?.open(scene,restore);papers?.layout();
    if(scene.name==='part')scene.ready();
    report(openDropped);
  }
  surface?.project(!active);
  for(const m of changes.splice(0))visible(m);
  if(active) wake();
}

let loading=false, backlog=[],generation=0,openingFrame=false,openDropped;
let previousPart;
function clear(){
  if(!scene)return;
  finish();
  cancelAnimationFrame(pending);
  pending=null;finishing=false;
  space.split=null;
  space.flash.intensity=0;
  scene.leave?.();
  if(scene.name==='part'){
    if(previousPart&&previousPart!==scene)disposePart(previousPart);
    previousPart=scene;
    scene.floor.visible=false;
  }
  scene=app.scene=null;
  clearTags();ink.clear();ink.dirty=true;app.sheet.hide();
  $('pieces')?.remove();$('drive').replaceChildren();$('readout').replaceChildren();
  $('machine').hidden=true;
  $('part').textContent='';
  pointing=mouse=drag=null;
  clearTimeout(hoverTimer);hoverTimer=null;
  changes=[];
  openingFrame=false;
  frame(false);
}
function disposePart(part){
  part.root.removeFromParent();part.floor.removeFromParent();
  for(const root of [part.root,part.floor])root.traverse(o=>{
    o.geometry?.dispose();
    if(o.material)for(const mat of [].concat(o.material))mat.dispose();
  });
}
function shapeChanged(target,set){
  const s=target.s;
  return (target instanceof Engine&&set.stroke!==undefined&&set.stroke!==s.stroke)||
    (target instanceof Gears&&((set.z1??s.z1)!==s.z1||(set.z2??s.z2)!==s.z2));
}

export function partMetrics() { return scene.metrics(); }
async function receive(m,queued=false) {
  if(assembly.receive(m))return;
  if(m.t==='scene.open'||m.t==='scene.close'){
    generation++;serial=m.serial;restore=m.restore;
    clear();
    surface?.close(m.t==='scene.close');
    loading=false;backlog=[];
  }
  // A queued action already entered the frame clock on arrival. Replaying
  // its original stamp here would count every loading frame a second time.
  if(!queued&&(activityFor(m)||papers?.receive(m)||surface?.handle(m)))return;
  if(['offline','say','body'].includes(m.t))return;
  if(m.t==='state'){if(prep)prep.busy=m.value!=='idle';return;}
  if(prep&&m.t==='turn.cancel')prep.busy=false;
  if(m.t==='scene.close'){visible(m);return;}
  if(m.t==='turn.cancel'&&!scene&&!loading){frame(false);return;}
  if(m.t==='turn.cancel'&&loading&&loading!=='scene.open'){
    // A shape worker may finish after F9. Keep the last displayed shape.
    ++generation;loading=false;backlog=[];
  }
  const ticket=generation;
  if (loading) {
    if(m.t==='turn.cancel')backlog=backlog.filter(row=>row.t!=='scene.set'&&row.t!=='undo'&&row.t!=='redo');
    backlog.push(m);return;
  }
  if(m.t==='scene.open'){
    loading=m.t;
    loadingFrames(()=>loading&&ticket===generation);
    let next;
    try{
      if(m.scene==='part'){
        const start=performance.now();
        if(previousPart&&previousPart.meta.id===m.set?.id){
          next=previousPart;previousPart=null;
          next.store.reset();
          next.p={e:0,angle:0};next.turned=false;
          next.start=start;next.phases=[start,start,start,start];
          for(const p of Object.values(next.L.parts))p.glow(0);
          space.box([0,0,0],7.1);
        }else{
          const asset=await (preview?parent.stage:window.stage).asset(m.set?.id);
          if(ticket!==generation)return;
          next=await Part.create(app,asset,start);
          if(prep){
            await prep.library;
            await prep.looks(next);
            await prep.prepare(next.root);
          }
          if(ticket!==generation){disposePart(next);return;}
          m={...m,set:{...m.set,id:asset.meta.id}};
        }
        next.control=(t,set)=>receive({t,set,scene:'part',turn});
        $('name').textContent=next.meta.ar;
      }else{
        next=prep?await prep.get(m.scene):new models[m.scene](app);
        if(ticket!==generation)return;
        $('name').textContent=({search:'حساب النبضات · مثال تجريبي',engine:'المحرك',gears:'الترسان',cpu:'المعالج',rc:'المكثّف',circuit:'الدائرة'})[m.scene];
      }
      scene=app.scene=next;
      if(next.defaultDrawing)next.reline=()=>installLines(next.parts,next.defaultDrawing);
      next.enter();
      next.resize?.(app.W,app.H);
    }catch(e){
      if(ticket===generation){console.error(e);fail();}
      return;
    }
    loading=false;
  }
  if(!scene)return;
  turn=m.turn;
  if (m.t==='turn.cancel') { finish();return; }
  if (m.t==='turn.start') { if(!openingFrame)report();return; }
  const opening = m.t === 'scene.open';
  const store = scene.store;
  const { ok, dropped } = store.clean(m.set || {});
  const target=m.t==='undo'?store.past.at(-1):m.t==='redo'?store.future.at(-1):ok;
  if(prep&&target&&shapeChanged(scene,target)){
    loading=m.t;
    const bytes=await stage.drawing(scene.name,{...scene.s,...target});
    if(ticket!==generation)return;
    loading=false;
    const parts=scene.parts;
    scene.reline=()=>installLines(parts,bytes);
  }
  if(opening||m.t==='scene.set')changes.push(m);
  if (opening) {
    // The three step-based lessons otherwise start on an empty page.
    if (store.schema.step) ok.step ??= store.schema.step.num[1];
    if (scene instanceof Engine || scene instanceof Gears || scene.name==='part') {
      store.s.style = ok.style ?? store.s.style;
      scene.tidy();
      if (scene.name==='part' && ok.style==='ink') scene.drawInk();
    }
  }
  if (m.t === 'undo') store.undo();
  if (m.t === 'redo') store.redo();
  if (opening || m.t === 'scene.set') store.set(ok, { quiet: opening });
  app.panel();
  if (opening) {
    scene.aim(0, true);
  }
  wake();
  if (opening || m.t==='scene.set' || m.t==='undo' || m.t==='redo') $('part').textContent='';
  if(scene.name==='part')scene.updatePanel();
  if(opening){
    scene.aim(0,true);
    openingFrame=true;
    openDropped=dropped;
    cancelAnimationFrame(pending);render(performance.now());
  }else {surface?.update();report(dropped);}
  for (const row of backlog.splice(0)) receive(row,true);
}
let pointing=null, hoverTimer, lastHover=-Infinity, mouse;
function report(dropped=[],picked) {
  const store=scene.store, state=store.s;
  stage.report(turn, {
    scene: scene.name, state, keys: Object.keys(store.schema),
    facts: factsFor(scene), selected: picked ?? state.sel ?? null,
    pointing, dropped:dropped.slice(0,40).map(x=>x.slice(0,80))
  },serial);
}
export function hit(x,y) {
  if (!scene||(preview&&y<45)) return null;
  return (scene instanceof Rc && !PAPER[scene.s.style] ? space.hit(x,y,scene.scope.root)?.part.name : scene.hit(x,y)) ?? null;
}
function hover() {
  if (!scene || hoverTimer) return;
  const gap=201-(performance.now()-lastHover);
  if (gap>0) {
    hoverTimer=setTimeout(()=>{hoverTimer=null;hover();},Math.ceil(gap));
    return;
  }
  const id=mouse?hit(...mouse):null;
  if (id===pointing) return;
  lastHover=performance.now();
  pointing=id;
  report();
}
function leave() { mouse=null;hover(); }
addEventListener('pointerleave',leave);
document.documentElement.addEventListener('pointerleave',leave);
addEventListener('blur',leave);

export function pickAt(x,y) {
  const id=hit(x,y);
  wake();
  const field=scene.store.schema.sel;
  if (scene.name==='part') { scene.control('scene.set',{sel:id}); return id; }
  if (field) scene.store.set({sel:field.ids.includes(id)?id:null},{quiet:true,by:'out'});
  const ar=scene.parts?.[id]?.info.ar;
  $('part').textContent=!id?'':ar || (scene instanceof Rc ? rc[id]?.[0] || id :
    scene instanceof Circuit ? id==='Vs'?'مصدر الجهد':'المقاومة '+id : scene.name_of?.(id) || id);
  report([],id);
  return id;
}
export function view() { return {...space.rig.g}; }
export function orbit(dx,dy) {
  if (preview && PAPER[scene.s.style] && scene.name!=='part') return;
  wake();
  const rig=space.rig;
  rig.time=.14;
  rig.g.yaw-=dx*.008;
  rig.g.pitch=clamp(rig.g.pitch+dy*.006,-.12,Math.PI/2);
  scene.turned=true;
}
export function zoom(dy) {
  wake();
  const rig=space.rig;
  rig.time=.16;
  rig.g.zoom=clamp(rig.g.zoom-dy*.0012,Math.log(1.5),Math.log(360));
}
let drag;
addEventListener('pointerdown',e=>{
  if (!scene || e.button!==0 || e.target.closest('button,select,#machine')) return;
  const mode=e.target.closest('header')?'move':e.target===$('grip')?'resize':'rotate';
  const r=window.frameElement;
  drag={mode,id:e.pointerId,x:e.screenX,y:e.screenY,left:r?.offsetLeft??screenX,top:r?.offsetTop??screenY,
    w:innerWidth,h:innerHeight,moved:0};
  e.target.setPointerCapture(e.pointerId);
});
addEventListener('pointermove',e=>{
  if (!drag) { mouse=e.target.closest?.('header,#machine')?null:[e.clientX,e.clientY];hover();return; }
  if (drag.id!==e.pointerId) return;
  const dx=e.screenX-drag.x, dy=e.screenY-drag.y;
  drag.moved+=Math.abs(dx)+Math.abs(dy);
  if (drag.mode==='rotate') {
    drag.x=e.screenX; drag.y=e.screenY;
    if (drag.moved>4) orbit(dx,dy);
  } else {
    const move=drag.mode==='move';
    stage.action('bounds',{x:drag.left+(move?dx:0),y:drag.top+(move?dy:0),
      width:drag.w+(move?0:dx),height:drag.h+(move?0:dy)});
  }
});
addEventListener('pointercancel',()=>{drag=null;});
addEventListener('pointerup',e=>{
  if (drag?.id!==e.pointerId) return;
  if (drag.mode==='rotate' && drag.moved<=4) pickAt(e.clientX,e.clientY);
  drag=null;
});
addEventListener('wheel',e=>{ if(scene) { e.preventDefault(); zoom(e.deltaY); } },{passive:false});
$('reset').onclick=()=>{scene.turned=false; scene.aim(.4);wake();};
$('close').onclick=()=>stage.action('close');

fit();
const prep=preview?null:new Preparation(space,app,models);
prep?.warm().catch(e=>{console.error(e);fail();});
export const loadingStep=()=>[prep?.step,document.hidden,space.r.info.programs.length,space.r.info.programs.filter(p=>!p.isReady()).length];
export const prepared=()=>prep?.ready??null;
addEventListener('resize', fit);
const cues=new Cues(window.previewClock);
stage.receive(m=>{
  cues.receive(m);
  if(m.t==='result.more'){
    const queued=[...cues.entries].find(e=>e.m.t==='result'&&e.m.id===m.id);
    if(queued){
      queued.m.body.text=((queued.m.body.text||'')+(m.text||'')).slice(0,20000);
      if(m.end)queued.m.open=false;
      return;
    }
  }
  if(m.t==='scene.set'&&m.set?.step||m.t==='result.step'||m.t==='result'){
    cues.wait(m,at=>receive({...m,say:undefined,ready:at==null?undefined:performance.timeOrigin+at}));
  }else receive(m);
});
