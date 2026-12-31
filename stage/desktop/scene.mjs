import { activityFor, frame, visible, watchGPU } from './pulse.mjs';
import { Space } from '../kit.js';
import { Part, prepareMaterials } from './part.mjs';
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
function fail() {
  if (!broken) stage.action('broken');
  broken=true;
}
addEventListener('error',fail);
addEventListener('unhandledrejection',fail);
$('gl').addEventListener('webglcontextlost',fail);
const space = new Space($('gl')), ink = new Ink($('ink'));
const app = {
  ink, space, sheet: new Sheets($('sheet')), card: $('card'), four: $('four'),
  wake() { ink.dirty=true; wake(); },
  far(on, solid = on) { this.solid = solid; },
  room(style) { document.body.dataset.style = style; },
  lights(a, b, ms, solid) { this.far(!PAPER[b], solid); this.room(b); },
  panel() { this.room(this.scene.s.style); }
};
const { tagLayer } = attachTags(app, $('tags'));
let scene, last = 0, turn = 0;
function fit() {
  const W = app.W = innerWidth, H = app.H = innerHeight;
  if (W<300 || H<250) return;
  const h = H-70, w = Math.min(W-20,h*1.55);
  const R = app.R = { x: (W - w) / 2, y: 54, w, h };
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
  if (broken) return;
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
  space.draw();
  tagLayer();
  ink.frame();
  const active=jobs.length || moving() || space.rig.far()>.0001;
  frame(active);
  for(const m of changes.splice(0))visible(m);
  if(active) wake();
}

let loading=false, backlog=[];
export function partMetrics() { return scene.metrics(); }
async function receive(m) {
  if(activityFor(m))return;
  if (loading) { backlog.push(m);return; }
  if (m.t==='scene.open' && m.scene==='part') {
    loading=true;
    const start=performance.now();
    const asset=await (preview?parent.stage:window.stage).asset(m.set?.id);
    scene=app.scene=await Part.create(app,asset,start);
    m={...m,set:{...m.set,id:asset.meta.id}};
    scene.control=(t,set)=>receive({t,set,scene:'part',turn});
    $('name').textContent=asset.meta.ar;
    loading=false;
  }
  turn=m.turn;
  if (m.t==='turn.cancel') { finish();return; }
  if (m.t==='turn.start') { report();return; }
  if(m.t==='scene.open'||m.t==='scene.set')changes.push(m);
  const opening = m.t === 'scene.open';
  if (opening && m.scene!=='part') {
    $('name').textContent=({search:'حساب النبضات · مثال تجريبي',engine:'المحرك',gears:'الترسان',cpu:'المعالج',rc:'المكثّف',circuit:'الدائرة'})[m.scene];
    scene = app.scene = new models[m.scene](app);
    scene.enter();
  }
  const store = scene.store;
  const { ok, dropped } = store.clean(m.set || {});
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
  if (scene.name==='part') {
    scene.updatePanel();
    if (opening) {
      scene.aim(0,true);
      cancelAnimationFrame(pending);
      render(performance.now());
      scene.ready();
    }
  }
  if(opening) releaseMaterials?.();
  report(dropped);
  for (const row of backlog.splice(0)) receive(row);
}
let pointing=null, hoverTimer, lastHover=-Infinity, mouse;
function report(dropped=[],picked) {
  const store=scene.store, state=store.s;
  stage.report(turn, {
    scene: scene.name, state, keys: Object.keys(store.schema),
    facts: factsFor(scene), selected: picked ?? state.sel ?? null,
    pointing, dropped:dropped.slice(0,40).map(x=>x.slice(0,80))
  });
}
function hit(x,y) {
  if (y<45) return null;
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
  if (PAPER[scene.s.style] && scene.name!=='part') return;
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
const releaseMaterials=preview?null:prepareMaterials(space);
addEventListener('resize', fit);
stage.receive(receive);
