import { Space } from '../kit.js';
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
import { clamp } from '../core.js';

const models = { engine: Engine, gears: Gears, circuit: Circuit, rc: Rc, cpu: Cpu };
if (preview) models.search=Calculation;
const $ = id => document.getElementById(id);
let broken=false;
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
  wake() { ink.dirty=true; },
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
}
function render(now) {
  if (broken) return;
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  space.rig.step(dt);
  if (scene instanceof Calculation && space.rig.far()>.00001) ink.dirty=true;
  scene.frame(dt);
  space.draw();
  tagLayer();
  ink.frame();
  requestAnimationFrame(render);
}

function receive(m) {
  turn=m.turn;
  const opening = m.t === 'scene.open';
  if (opening) {
    $('name').textContent=({search:'حساب النبضات · مثال تجريبي',engine:'المحرك',gears:'الترسان',cpu:'المعالج',rc:'المكثّف',circuit:'الدائرة'})[m.scene];
    scene = app.scene = new models[m.scene](app);
    scene.enter();
  }
  const store = scene.store;
  const { ok, dropped } = store.clean(m.set || {});
  if (opening) {
    // The three step-based lessons otherwise start on an empty page.
    if (store.schema.step) ok.step ??= store.schema.step.num[1];
    if (scene instanceof Engine || scene instanceof Gears) {
      store.s.style = ok.style ?? store.s.style;
      scene.tidy();
    }
  }
  if (m.t === 'undo') store.undo();
  if (m.t === 'redo') store.redo();
  if (opening || m.t === 'scene.set') store.set(ok, { quiet: opening });
  app.panel();
  if (opening) {
    scene.aim(0, true);
    requestAnimationFrame(render);
  }
  if (opening || m.t==='scene.set' || m.t==='undo' || m.t==='redo') $('part').textContent='';
  report(dropped);
}
function report(dropped=[],picked) {
  const store=scene.store;
  const { look, ...state } = store.s; // v1 only accepts flat fields
  const facts = scene.describe?.().facts || '';
  stage.report(turn, {
    scene: scene.name, state, keys: Object.keys(store.schema).filter(k => k !== 'look'),
    facts: facts.match(/.{1,150}/gu)?.slice(0, 20) || [], selected: picked ?? state.sel ?? null, dropped
  });
}

export function pickAt(x,y) {
  const id=scene instanceof Rc && !PAPER[scene.s.style] ? space.hit(x,y,scene.scope.root)?.part.name : scene.hit(x,y);
  const field=scene.store.schema.sel;
  if (field) scene.store.set({sel:field.ids.includes(id)?id:null},{quiet:true,by:'out'});
  const ar=scene.parts?.[id]?.info.ar;
  $('part').textContent=!id?'':ar || (scene instanceof Rc ? (id==='curve'?'منحنى الشحن':id) :
    scene instanceof Circuit ? id==='Vs'?'مصدر الجهد':'المقاومة '+id : scene.name_of?.(id) || id);
  report([],id);
  return id;
}
export function view() { return {...space.rig.g}; }
export function orbit(dx,dy) {
  if (PAPER[scene.s.style]) return;
  const rig=space.rig;
  rig.time=.14;
  rig.g.yaw-=dx*.008;
  rig.g.pitch=clamp(rig.g.pitch+dy*.006,-.12,Math.PI/2);
  scene.turned=true;
}
export function zoom(dy) {
  const rig=space.rig;
  rig.time=.16;
  rig.g.zoom=clamp(rig.g.zoom-dy*.0012,Math.log(9),Math.log(360));
}
let drag;
addEventListener('pointerdown',e=>{
  if (!scene || e.button!==0 || e.target.closest('button')) return;
  const mode=e.target.closest('header')?'move':e.target===$('grip')?'resize':'rotate';
  const r=window.frameElement;
  drag={mode,id:e.pointerId,x:e.screenX,y:e.screenY,left:r?.offsetLeft??screenX,top:r?.offsetTop??screenY,
    w:innerWidth,h:innerHeight,moved:0};
  e.target.setPointerCapture(e.pointerId);
});
addEventListener('pointermove',e=>{
  if (drag?.id!==e.pointerId) return;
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
$('reset').onclick=()=>{scene.turned=false; scene.aim(.4);};
$('pin').onclick=()=>{
  const on=$('pin').getAttribute('aria-pressed')!=='true';
  $('pin').setAttribute('aria-pressed',on);
  $('pin').textContent=on?'مثبّت':'تثبيت';
  stage.action('pin',on);
};
$('close').onclick=()=>stage.action('close');

fit();
addEventListener('resize', fit);
stage.receive(receive);
