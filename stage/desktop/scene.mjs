import { Space } from '../kit.js';
import { Ink } from '../ink.js';
import { Sheets, PAPER } from '../styles.js';
import { Engine } from '../scene-engine.js';
import { Gears } from '../scene-gears.js';
import { Circuit } from '../scene-circuit.js';
import { Cpu } from '../scene-cpu.js';
import { Rc } from '../scene-rc.js';
import { attachTags } from '../tags.js';
import { stage } from './preview.mjs';

const models = { engine: Engine, gears: Gears, circuit: Circuit, rc: Rc, cpu: Cpu };
const $ = id => document.getElementById(id);
const space = new Space($('gl')), ink = new Ink($('ink'));
const app = {
  ink, space, sheet: new Sheets($('sheet')), card: $('card'), four: $('four'),
  far(on, solid = on) { this.solid = solid; },
  room(style) { document.body.dataset.style = style; },
  lights(a, b, ms, solid) { this.far(!PAPER[b], solid); this.room(b); },
  panel() { this.room(this.scene.s.style); }
};
const { tagLayer } = attachTags(app, $('tags'));
let scene, last = 0;
function fit() {
  const W = app.W = innerWidth, H = app.H = innerHeight;
  const w = Math.min(W - 24, H * 1.22), h = H * 0.78;
  const R = app.R = { x: (W - w) / 2, y: H * 0.035, w, h };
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
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  space.rig.step(dt);
  scene.frame(dt);
  space.draw();
  tagLayer();
  ink.frame();
  requestAnimationFrame(render);
}

function receive(m) {
  const opening = m.t === 'scene.open';
  if (opening) {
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
  const { look, ...state } = store.s; // v1 only accepts flat fields
  const facts = scene.describe?.().facts || '';
  stage.report(m.turn, {
    scene: scene.name, state, keys: Object.keys(store.schema).filter(k => k !== 'look'),
    facts: facts.match(/.{1,150}/gu)?.slice(0, 20) || [], selected: state.sel ?? null, dropped
  });
}

fit();
addEventListener('resize', fit);
stage.receive(receive);
