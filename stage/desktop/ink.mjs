import { activityFor, frame as pulse, visible } from './pulse.mjs';
import { Ink } from '../ink.js';
import { clamp } from '../core.js';
import { Drop, el } from '../study/drop.js';
import { Motion, home, beside } from './motion.mjs';
import {strokes,arc,lean,flightTime,progress,overlaps,freeRect} from './hand.mjs';
import {Cues,realtime} from './cues.mjs';
import {Awake,place} from './awake.mjs';
import { Tools } from './tools.mjs';
import { stage, preview } from './preview.mjs';

const ink = new Ink(document.querySelector('#marks'));
const pen = document.querySelector('#pen'), caption = document.querySelector('#caption');
const chip = document.querySelector('#chip'), marks = new Map();
const awake=new Awake();
let occupied=[],anchor,tear;
const settings = { mood:'natural',corner: 'bottom-right', size: .72, pace: 1 };
const reduce = matchMedia('(prefers-reduced-motion:reduce)');
const clock = window.previewClock || {...realtime,raf:f=>requestAnimationFrame(f),cancel:id=>cancelAnimationFrame(id)};
const cues=new Cues(clock), pictures=new Map(),waitingPage=new Map();
const mask = el('mask', {id:'clear',maskUnits:'userSpaceOnUse',x:0,y:0,width:'100%',height:'100%'}, pen);
el('rect', {width:'100%',height:'100%',fill:'white'},mask);
const holes = el('g', {fill:'black'}, mask);
const layer = el('g', {mask:'url(#clear)'}, pen);
const motion = new Motion(...home(innerWidth,innerHeight,settings.corner,settings.size));
const me = new Drop(layer, { ...motion, scale:settings.size });
// The same split nib as the drop. Its point, not its centre, sits on the ink.
const nib=el('g',{visibility:'hidden','data-nib':''},pen);
el('path',{d:'M0 0 L-5 -12 L0 -22 L5 -12 Z',fill:'#12272b',stroke:'white','stroke-width':2,'stroke-linejoin':'round'},nib);
el('path',{d:'M0 -2 V-10 M-1 -11 h2',stroke:'white','stroke-width':1.5},nib);
const timers = new Set();
let tip;
let loading=false,avoidKey, mood, frame, dpr, clearCaption, expire, cursor, asleep, textRight=0;
let last = clock.now(), activeUntil = last + 600, calm = reduce.matches;
function project(m,coords){
  const page=pictures.get(m.on);
  return coords.map((v,i)=>page?(i%2?page.y+v*page.ky:page.x+v*page.kx):v/dpr);
}
const toBox=m=>project(m,m.box);
const notes=mark=>[mark.badge,...mark.parts.map(it=>it.rect)].filter(Boolean);
const current=()=>[...marks.values()].findLast(m=>m.touch==null||m.touch<=clock.now());
function later(ms, f) {
  const id = clock.later(() => { timers.delete(id); f(); }, ms);
  timers.add(id);
  return id;
}
function stop(id) { clock.clear(id); timers.delete(id); }
function size() {
  dpr = devicePixelRatio;
  ink.size(innerWidth, innerHeight, dpr);
  for (const mark of marks.values()) layoutMark(mark);
  paint();
}
function layoutMark(mark){
  const m=mark.message,box=toBox(m),old=mark.parts;
  const avoid=[...marks.values()].filter(p=>p!==mark).flatMap(p=>[toBox(p.message),...notes(p)]);
  for(const e of cues.entries)if(e.m.t==='mark'&&e.m.on==null)avoid.push(toBox(e.m));
  if(m.on!=null)avoid.push(pictures.get(m.on).clip);
  const paths=m.paths?.map(p=>p.map(q=>project(m,q)));
  mark.from??=tip??[motion.x,motion.y];
  const parts=mark.parts=strokes(ink,{...m,box,paths},innerWidth,innerHeight,mark.from,avoid);
  if(old)parts.forEach((p,i)=>{
    p.p=old[i]?.p??0;p.plan=old[i]?.plan;
    if(p.plan)p.plan.side=beside(box,innerWidth,innerHeight,settings.size,null,avoid);
  });
  mark.side=null;
  if(m.step&&m.kind!=='number'){
    const label=parts.find(p=>p.rect)?.rect;
    if(label)avoid.push(label);
    mark.badge=freeRect(box,26,26,innerWidth,innerHeight,avoid,
      label?[label[2]+18,label[1]+22]:[box[0]-21,box[1]-12]);
  }
  ink.dirty=true;
}
function pages(items){
  pictures.clear();
  for(const p of items)pictures.set(p.id,p);
  for(const [id,mark] of marks)if(mark.message.on!=null){
    if(!pictures.has(mark.message.on)){stop(mark.timer);marks.delete(id);ink.dirty=true;}
    else layoutMark(mark);
  }
  for(const [id,m] of waitingPage)if(pictures.has(m.on)){waitingPage.delete(id);put(m);}
  paint();
}

function protection(boxes) {

  while (holes.childElementCount>boxes.length) holes.lastChild.remove();
  boxes.forEach(([x,y,r,b],i)=>{
    const rect = holes.children[i] || el('rect', {}, holes);
    for (const [k,v] of Object.entries({x,y,width:r-x,height:b-y})) {
      if (rect.getAttribute(k)!==String(v)) rect.setAttribute(k,v);
    }
  });
}
function rest(boxes) {
  const corner=anchor&&anchor.to!=='home'&&!asleep?
    [anchor.x*innerWidth,anchor.y*innerHeight]:home(innerWidth,innerHeight,settings.corner,settings.size);
  const near = box => {
    const avoid=boxes.filter(b=>b!==box);
    for (const {parts} of marks.values()) for (const p of parts) if (p.kind==='text') {
      const half=ink.measure(p)/2+12;
      avoid.push([p.x-half,p.y-27,p.x+half,p.y+12]);
    }
    if (textRight && marks.size && textRight+130*settings.size+22<innerWidth)
      box=[box[0],box[1],Math.max(textRight,box[2]),box[3]];
    return beside(box,innerWidth,innerHeight,settings.size,null,avoid);
  };
  const mark = current();
  let at = corner, gaze;
  if (mark) {
    const box = toBox(mark.message);
    at = mark.side??near(box);
    const a = Math.atan2((box[1]+box[3])/2-at[1],(box[0]+box[2])/2-at[0]);
    gaze = [10*Math.cos(a),8*Math.sin(a)];
  } else if (caption.textContent) at = near(boxes[0]);
  return { x:at[0], y:at[1], turn:0, gaze };
}
function aimNib(point,lift=0){
  tip=point;
  nib.setAttribute('visibility','visible');
  nib.setAttribute('transform',`translate(${point.join(' ')}) rotate(${26+lift*14}) scale(${1+lift*.14})`);
}
function write(mark,part,now,boxes) {
  const box=toBox(mark.message),start=ink.point(part,0);
  if(!part.plan){
    const origin=[motion.x,motion.y],up=tip??[motion.x,motion.y-54*settings.size];
    const side=mark.side??=beside(box,innerWidth,innerHeight,settings.size,null,boxes);
    const travel=Math.max(flightTime(up,start),flightTime(origin,side));
    const touch=mark.parts[0]===part && mark.touch!=null?Math.max(now,mark.touch):now+travel;
    // With little lead time, show the last stretch only. Never accelerate a stroke.
    const fraction=Math.min(1,(touch-now)/travel);
    if(fraction<1){
      for(let i=0;i<2;i++){
        origin[i]=side[i]+(origin[i]-side[i])*fraction;
        up[i]=start[i]+(up[i]-start[i])*fraction;
      }
    }
    const pad=46*settings.size;
    const covered=overlaps([origin[0]-pad,origin[1]-pad,origin[0]+pad,origin[1]+pad],box);
    part.plan={origin,up,side,begin:now,touch,covered:covered||fraction<.94,ms:part.ms/settings.pace};
  }
  const {origin,up,side,begin,touch,ms}=part.plan;
  motion.vx=motion.vy=0;
  if(now<touch){
    const u=(now-begin)/(touch-begin);
    [motion.x,motion.y]=arc(origin,side,u);
    motion.alpha=part.plan.covered?clamp((u-.58)*3,0,1):1;
    motion.turn=0;
    aimNib(arc(up,start,u),Math.sin(Math.PI*u));
  }else{
    const u=clamp((now-touch)/ms,0,1);
    motion.alpha=1;
    part.p=progress(part,u);
    Object.assign(motion,lean(side,box,u,ms));
    aimNib(ink.point(part,part.p));
    ink.dirty=true;
  }
  const a=Math.atan2(tip[1]-motion.y,tip[0]-motion.x);
  return [9*Math.cos(a),8*Math.sin(a)];
}
function redraw(now) {
  const g = ink.x;
  g.setTransform(dpr,0,0,dpr,0,0);
  g.clearRect(0,0,ink.w,ink.h);
  ink.dirty = false;
  const focus=current();
  for (const mark of marks.values()) {
    const {parts,message,badge}=mark;
    if(now<mark.touch)continue;
    const page=pictures.get(message.on);
    if(page&&!overlaps(page.clip,toBox(message),2))continue;
    const pale=message.step&&message.step!==focus?.message.step;
    const alpha=mark.alpha*(pale?.45:1);
    const wave=Math.sin(Math.PI*clamp((now-mark.pulse)/480,0,1))||0;
    if(badge){
      const x=badge[0]+13,y=badge[1]+13;
      g.globalAlpha=alpha;g.fillStyle=parts[0].color;
      g.beginPath();g.arc(x,y,12,0,Math.PI*2);g.fill();
      g.font='bold 14px "Readex Pro"';g.textAlign='center';g.fillStyle='white';g.fillText(message.step,x,y+5);
    }
    for (const part of parts) {
      g.globalAlpha = part.a = alpha;
      if (part.kind==='text' && part.p>0) {
        const w = ink.measure(part);
        g.fillStyle = '#ffffffef';
        g.beginPath();
        if (message.kind==='number') g.arc(part.x,part.y-8,14,0,2*Math.PI);
        else g.roundRect(part.x-w/2-9,part.y-26,w+18,38,9);
        g.fill();
      }
      if(page&&part.kind==='stroke'){
        const [x,y,r,b]=page.clip;
        g.save();g.beginPath();g.rect(x,y,r-x,b-y);g.clip();
      }
      ink.paint(part.kind==='stroke'&&(pale||wave)?{...part,w:pale?part.w*.57:part.w+3*wave,halo:pale?null:part.halo}:part);
      if(page&&part.kind==='stroke')g.restore();
    }
    // One wet bead at the start gives immediate feedback even on a long approach.
    if (!parts[0].p&&(!page||overlaps(page.clip,[...ink.point(parts[0],0),...ink.point(parts[0],0)]))) {
      g.globalAlpha=alpha;g.fillStyle = parts[0].color;
      g.beginPath(); g.arc(...ink.point(parts[0],0),3,0,2*Math.PI); g.fill();
    }
  }
}
const tools = new Tools(), slots = new Map();
function release(id) {
  const slot = slots.get(id);
  slot.copy?.g.remove();
  slot.copy?.trail.remove();
  slot.line.remove();
  slots.delete(id);
}
function showTools(now,dt,writing,boxes) {
  const items=tools.at(now);
  for (const id of slots.keys()) if (!tools.items.has(id)) release(id);
  chip.hidden=!items.length;
  const width=Math.min(275,innerWidth/(items.length+0.1));
  let primary;
  items.forEach((item,i)=>{
    if (!slots.has(item.id)) {
      const line=document.createElement('div');
      line.dataset.tool=item.name;
      chip.append(line);
      slots.set(item.id,{line});
    }
    const slot=slots.get(item.id);
    const right=Math.min(innerWidth*.8,innerWidth-width/2-10);
    const goal={x:Math.max(width*items.length-width/2,right)-i*width,y:innerHeight*.4,turn:0};
    if (boxes.some(([x,y,r,b])=>goal.x>=x-width/2 && goal.x<=r+width/2 && goal.y>=y-100 && goal.y<=b+60))
      goal.y=innerHeight*.19;
    if (i===0 && !writing) {
      primary={goal,shape:item.shape};
      if (slot.copy) { slot.copy.g.remove(); slot.copy.trail.remove(); slot.copy=null; }
    } else {
      if (!slot.copy) {
        slot.copy=new Drop(layer,{x:goal.x,y:goal.y,scale:settings.size});
        slot.slide=new Motion(goal.x,goal.y);
        if (!calm) slot.copy.born=.15;
      }
      slot.slide.move(goal,dt,calm);
      slot.copy.g.setAttribute('opacity',slot.slide.alpha);
      slot.copy.scale=settings.size;
      slot.copy.set(item.shape).step(dt,{...slot.slide,calm});
    }
    const line=slot.line;
    if (line.textContent!==item.line) line.textContent=item.line;
    line.dataset.state=item.state;
    line.style.maxWidth=(width-8)+'px';
    line.style.left=goal.x+'px';
    line.style.top=(goal.y+62*settings.size+6)+'px';
    line.style.visibility=cursor && Math.abs(cursor.x-goal.x)<width/2 && Math.abs(cursor.y-goal.y-62*settings.size-23)<40?'hidden':'';
  });
  return primary;
}
function paint() {
  clock.cancel(frame);
  const now = clock.now(), dt = clamp((now-last)/1000,0,.034);
  last = now;
  let fading=false;
  for (const [id,m] of marks) {
    if (now<m.end) continue;
    ink.dirty=true;
    m.alpha = Math.max(0,1-(now-m.end)/180);
    if (!m.alpha) {
      marks.delete(id);
      if (retiring.has(id)) {
        const next=retiring.get(id);
        retiring.delete(id);
        put(next);
      }
    }
    else fading=true;
  }
  const boxes = Array.from(marks.values(),m=>toBox(m.message));
  const labels=[...marks.values()].flatMap(notes),focus=current();
  if (caption.textContent) {
    const target=focus&&toBox(focus.message);
    if(target){
      const avoid=[...boxes,...labels,...[...pictures.values()].map(p=>p.clip)];
      if(focus.side){
        const [x,y]=focus.side,r=62*settings.size+6;
        avoid.push([x-r,y-r,x+r,y+r]);
      }
      const rect=freeRect(target,caption.offsetWidth,caption.offsetHeight,innerWidth,innerHeight,
        avoid);
      caption.style.left=(rect[0]+caption.offsetWidth/2)+'px';
      caption.style.top=rect[1]+'px';caption.style.bottom='auto';
    }else caption.removeAttribute('style');
    const r = caption.getBoundingClientRect();
    boxes.push([r.left,r.top,r.right,r.bottom]);
  }
  if(!preview){
    const key=JSON.stringify(boxes);
    if(key!==avoidKey){avoidKey=key;stage.action('obstacles',{boxes});}
  }
  let mark, part, settled = true, gaze;
  boxes.push(...labels,...[...pictures.values()].map(p=>p.clip));
  let pulsing=false;
  for (const item of marks.values()) {
    if(item.touch!=null&&now>=item.touch&&!item.shown){
      item.shown=true;visible(item.message);ink.dirty=true;
    }
    if(item.message.kind==='trace'&&!calm&&item.parts.every(p=>p.kind==='text'||p.p===1)){
      item.pulse??=now;
      if(now-item.pulse<500)pulsing=ink.dirty=true;
    }
    if (calm) {
      if(!(now<item.touch))for (const p of item.parts) if (p.p<1) { p.p=1; ink.dirty=true; }
    } else if(!retiring.has(item.message.id)){
      const next=item.parts.find(p=>p.p<1);
      if(next&&(!mark||item.touch!=null)){mark=item;part=next;}
    }
  }
  // When speech overlaps, the previous stroke keeps its own duration. Its
  // trailing label must never pull the body back from the current sentence.
  if(focus?.touch!=null)for(const item of marks.values()){
    if(item===focus)break;
    if(item.touch==null)continue;
    for(const p of item.parts)if(p.p<1){
      p.p=p.plan?progress(p,(now-p.plan.touch)/p.plan.ms):1;
      if(p.p<1)pulsing=true;
      ink.dirty=true;
    }
    if(mark===item)mark=null;
  }
  nib.setAttribute('visibility','hidden');
  if(stage.debug||preview)pen.dataset.steps=String([...marks.values()].filter(p=>p.message.step&&!(now<p.touch)).length);
  const tool=showTools(now,dt,!!mark||!!focus,boxes);
  if (mark) {
    gaze = write(mark,part,now,boxes);
    settled = false;
  } else {
    tip=null;
    const goal = tool?.goal ?? rest(boxes);
    gaze = goal.gaze;
    settled = motion.move(goal,dt,calm);
  }
  protection(boxes);
  if (ink.dirty) redraw(now);
  me.scale=settings.size*(asleep ? .59 : anchor?.to==='away' ? .72 : 1);
  me.set(mark ? 'pointing' : tool?.shape ?? (marks.size?'pointing':loading?'build':mood));
  me.g.setAttribute('opacity',motion.alpha);
  const mode=mood!=='idle'&&settings.mood==='playful'?'natural':settings.mood;
  const look=awake.pose(motion,now,mode,mood==='listening',calm||asleep);
  if(gaze)look.gaze=gaze;
  me.step(dt,{...motion,...(mark?{gaze}:look),pen:false,calm:calm||asleep});
  if(tear){
    const p=clamp((now-tear.start)/360,0,1);
    tear.dot.setAttribute('cy',tear.y+p*p*34);
    tear.dot.setAttribute('opacity',1-p*p);
    if(p>=1){tear.dot.remove();tear=null;}
  }
  if (!settled) activeUntil = Math.max(activeUntil,now+160);
  const active=pulsing || fading || tear || (!asleep&&awake.blinkEnd>now) || loading || slots.size || !settled || now<activeUntil || me.wet.length || (!calm && ['speaking','thinking'].includes(mood));
  pulse(active);
  if(active) frame = clock.raf(paint);
}

function doze() {
  stop(expire);
  expire = later(60000,()=>{ asleep=true; paint(); });
}
function reset(burst) {
  for (const id of timers) clock.clear(id);
  timers.clear();
  waitingPage.clear();
  tools.clear();
  tear?.dot.remove();tear=null;awake.nodEnd=0;
  for (const id of slots.keys()) release(id);
  mood = 'idle';
  asleep = false;
  chip.hidden = true;
  caption.textContent = '';
  marks.clear();tip=null;
  lastWord=0;
  retiring.clear();
  if (burst) previousMark=null;
  me.wet = [];
  me.trail.replaceChildren();
  me.level = 0;
  if (burst) {
    me.set('idle').go(motion.x,motion.y);
    me.lift();
    me.jump();
    me.vel.forEach(v=>v.fill(0));
    me.amount={};
    me.nib=1;
    me.mix.ink=me.mix.ripple=me.mix.pulse=0;
    if (!calm) me.burst();
  }
  ink.dirty = true;
  activeUntil = clock.now()+700;
  doze();
  paint();
}
let previousMark, lastWord=0;
const retiring=new Map();
function expireAfterAnswer() {
  for (const mark of marks.values()) {
    if (retiring.has(mark.message.id)) continue;
    stop(mark.timer);
    mark.end=Math.max(lastWord,clock.now())+6000;
    mark.timer=later(mark.end-clock.now(),paint);
  }
}
function put(m) {
  if(m.on!=null&&!pictures.has(m.on)){waitingPage.set(m.id,m);return;}
  stop(marks.get(m.id)?.timer);
  marks.delete(m.id);
  retiring.delete(m.id);
  const ordinary=[...marks.keys()].filter(id=>!marks.get(id).message.step);
  if (!m.step&&ordinary.length>=3) {
    // Each outgoing stroke keeps its slot until transparent, even on a burst.
    const id=ordinary.find(k=>!retiring.has(k)) ?? retiring.keys().next().value;
    const old=marks.get(id);
    stop(old.timer);
    if (!retiring.has(id)) old.end=clock.now();
    else retiring.delete(id);
    retiring.set(id,m);
    ink.dirty=true;
    return;
  }
  if(m.touch==null)visible(m);
  const mark={message:m,touch:m.touch,alpha:1,end:Infinity};
  layoutMark(mark);
  marks.set(m.id,mark);
  for(const p of marks.values())if(p!==mark&&notes(p).some(r=>overlaps(r,toBox(m))))layoutMark(p);
  if(mood==='idle') expireAfterAnswer();
  ink.dirty=true;
}
function say(m,at) {
  const end = at + (m.dur_ms || 4000);
  lastWord=Math.max(lastWord,end);
  if (mood==='idle') expireAfterAnswer();
  if (end<=clock.now()) { paint(); return; }
  stop(clearCaption);
  caption.textContent = m.text;
  visible(m);
  paint();
  clearCaption = later(Math.max(0,end-clock.now()), () => { caption.textContent = ''; paint(); });
}


function receive(m) {
  if(activityFor(m)) return;
  cues.receive(m);
  if(m.t==='pictures'){pages(m.items);return;}
  if(m.t==='loading'){
    loading=m.on;
    activeUntil=clock.now()+420;paint();return;
  }
  if (['tool','turn.cancel'].includes(m.t)) visible(m);
  if(m.t==='occupied'){occupied=m.boxes;return;}
  if (m.t==='layout') { textRight=m.textRight; return; }
  if (m.t==='locate') { stage.action('origin',{x:motion.x,y:motion.y,calm}); return; }
  if (m.t==='cursor') {
    const now=clock.now();
    awake.move(m,motion,now,settings.mood==='playful'&&mood==='idle');
    cursor=m;
    if(asleep){asleep=false;doze();}
    activeUntil=Math.max(activeUntil,now+405);
    paint();
    return;
  }
  if (m.t==='preferences') {
    Object.assign(settings,m.values);
    anchor=m.values.anchor;paint();return;
  }
  activeUntil = clock.now()+650;
  asleep = false;
  switch (m.t) {
    case 'offline': previousMark=null; reset(false); return;
    case 'turn.cancel': reset(true); return;
    case 'turn.start': reset(false); return;
    case 'state':
      mood = m.value;
      me.level = mood==='listening' ? m.level ?? 0 : 0;
      stop(expire);
      if (mood==='idle') {
        waitingPage.clear();
        for(const [id,mark] of marks)if(clock.now()<mark.touch)marks.delete(id);
        doze(); expireAfterAnswer(); if (!lastWord) caption.textContent='';
      }
      else for (const [id,mark] of marks) if(!retiring.has(id)) {
        stop(mark.timer);mark.end=Infinity;mark.alpha=1;
      }
      break;
    case 'heard': caption.textContent = m.text; break;
    case 'say': cues.wait(m,at=>say(m,at)); return;
    case 'body':
      if(m.mood)settings.mood=m.mood;
      if(m.to){
        const avoid=[...occupied,...[...marks.values()].map(p=>toBox(p.message))];
        if(caption.textContent){
          const r=caption.getBoundingClientRect();avoid.push([r.left,r.top,r.right,r.bottom]);
        }
        anchor=place(m.to,innerWidth,innerHeight,settings,cursor,avoid);
        stage.action('anchor',anchor);
      }
      if(mood==='idle')doze();
      break;
    case 'tool': {
      tools.receive(m,clock.now());
      if(!calm&&settings.mood!=='quiet'&&m.state!=='started'){
        const exit=/\bexit (-?\d+)\s*$/.exec(m.detail||'');
        if(m.state==='failed'||(exit&&Number(exit[1]))){
          tear?.dot.remove();
          const y=motion.y+9;
          tear={start:clock.now(),y,dot:el('circle',{cx:motion.x+12,cy:y,r:4,fill:'#f2380a'},layer)};
        }else if(m.name==='run_code'&&exit)awake.nodEnd=clock.now()+350;
      }
      break;
    }
    case 'mark':
      cues.cancel(p=>p.t==='mark'&&p.id===m.id);
      cues.wait(m,at=>{
        previousMark=m;
        put({...m,touch:at==null||calm?at:Math.max(at,clock.now()+82)});paint();
      },calm?0:450);
      return;
    case 'mark.replay':
      if (previousMark) put({...previousMark,say:undefined});
      break;
    case 'mark.clear':
      for(const id of waitingPage.keys())if(m.all||m.ids?.includes(id))waitingPage.delete(id);
      for (const [id,next] of retiring) if (m.all || m.ids?.includes(next.id)) retiring.delete(id);
      for (const id of m.all ? [...marks.keys()] : m.ids || []) {
        stop(marks.get(id)?.timer);
        marks.delete(id);
        const next=retiring.get(id);
        retiring.delete(id);
        if (next) put(next);
      }
      ink.dirty = true;
      break;
  }
  paint();
}

size();
reset(false);
reduce.addEventListener('change',e=>{ calm=e.matches; paint(); });
addEventListener('resize', size);
document.fonts.load('700 23px "Playpen Sans Arabic"', 'عربي ABC').then(size);
stage.receive(receive);
if(!preview){
  for(const kind of ['pointerdown','pointermove','pointerup','pointercancel','wheel','dblclick']){
    addEventListener(kind,e=>{
      if(kind==='pointermove'&&!e.buttons)return;
      if(kind==='pointerdown'&&e.isTrusted)e.target.setPointerCapture(e.pointerId);
      if(e.cancelable)e.preventDefault();
      stage.action('input',{kind,x:e.clientX,y:e.clientY,button:e.button,delta:e.deltaY,pointer:e.pointerId,trusted:e.isTrusted});
    },{passive:false});
  }
  addEventListener('contextmenu',e=>e.preventDefault());
}
