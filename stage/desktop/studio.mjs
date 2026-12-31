import { Drop, el } from '../study/drop.js';
import { Player, timeline } from './playback.mjs';
const $ = id => document.getElementById(id);
const catalog = {
  states: ['الحالات','حركة مطحس',{idle:'هادي',listening:'يسمع',thinking:'يفكّر',speaking:'يتكلّم',pointing:'يأشّر',cut:'قاطعته بـ F9'}],
  tools: ['الأدوات','أمثلة محاكية',{search:'يبحث',open_page:'يفتح صفحة',run_code:'يشغّل كود',read_file:'يقرأ ملف',ask_document:'يسأل مستند',look:'يشوف الشاشة',build:'يبني مجسم',pair:'أداتان معًا',failed:'تعذّر التشغيل',unknown:'أداة جديدة'}],
  marks: ['العلامات','رسم بالريشة',{circle:'دائرة',underline:'خط تحت الكلمة',arrow:'سهم',point:'نقطة',
    box:'إطار',bracket:'قوس وملاحظة',correct:'تصحيح',number:'ترتيب الخطوات'}],
  scenes: ['المشاهد','المجسّمات',{engine:'محرك رباعي الأشواط',part:'محرك تيار مستمر',compare:'المحركان جنبًا لجنب',gears:'ترسان',circuit:'دائرة كهربائية',rc:'شحن المكثّف',cpu:'معالج',search:'بحث وحساب تجريبي'}],
  turns: ['الأدوار','تسجيلات تجريبية',{course:'موعد التسليم',editor:'المحرر',route:'خريطة المعرض',interrupt:'مقاطعة الشرح',engine:'شرح المحرك'}],
  windows: ['النوافذ','معاينة محلية',{welcome:'دليل F9',settings:'الإعدادات',status:'قبل الفحص',demo:'فحص تجريبي'}]
};
const styles = {ink:'حبر',plan:'مخطط',real:'واقعي',xray:'أشعة'};
const tools = {
  search:['Tavily','docs.python.org'], open_page:['docs.python.org','docs.python.org'],
  run_code:['Docker','Docker · exit 0'], read_file:['circle.py','circle.py · 9 أسطر'],
  ask_document:['lab.pdf','lab.pdf · صفحة 3'], look:['','لقطة جديدة للشاشة'],
  build:['محرك','محرك'], unknown:['','']
};
const icons = {cut:'listening',search:'search',open_page:'open',run_code:'run',read_file:'read',ask_document:'read',
  look:'look',build:'build',failed:'trouble',pair:'search',unknown:'idle'};
let group='states', pick='pointing', style='ink', recordings, scene, queue, last;
let reference, preferences, checks, sceneTime=0, frameId;
let libraryIndex=[], alongside=false;
const searchable=text=>text.normalize('NFKC').toLowerCase().replace(/[\u064b-\u065f\s_-]/g,'');
const surface = $('surface'), desk = $('desk');
function icon(node, name) {
  const svg = node.id==='logo' ? node : el('svg',{viewBox:'-62 -62 124 124'},node);
  const drop = new Drop(svg).set(icons[name]||name);
  drop.jump();
  for (let i=0;i<23;i++) drop.step(.033);
}
icon($('logo'),'speaking');
function buttons(id, items, active, select) {
  const parent = $(id);
  parent.replaceChildren();
  for (const [i,[key,text]] of Object.entries(items).entries()) {
    const btn = document.createElement('button');
    btn.dataset.key = key;
    btn.setAttribute('aria-pressed',active===key);
    if (id==='items') {
      if (['states','tools'].includes(group)) icon(btn,key);
      else {
        const n = document.createElement('b');
        n.textContent = String(i+1).padStart(2,'0');
        btn.append(n);
      }
    }
    btn.append(text);
    btn.onclick=()=>select(key);
    parent.append(btn);
  }
}
function menu() {
  buttons('tabs',Object.fromEntries(Object.entries(catalog).map(([k,v])=>[k,v[0]])),group,key=>{
    group=key; pick=Object.keys(catalog[group][2])[0]; menu(); start();
  });
  $('section').textContent=catalog[group][1];
  $('libraryBar').hidden=group!=='library';
  $('filter').value='';
  $('empty').hidden=true;
  $('items').scrollTop=0;
  buttons('items',catalog[group][2],pick,key=>{pick=key; select(); start();});
  $('styles').hidden=!['scenes','library'].includes(group);
  $('items').classList.toggle('library',group==='library');
  $('items').parentElement.scrollTop=0;
  buttons('styles',styles,style,key=>{
    style=key; select();
    if (scene) {
      player.playing=true;
      send({t:'scene.set',scene:group==='library'||pick==='compare'?'part':pick,set:{style}});
      reference?.contentWindow.previewMessage?.({t:'scene.set',scene:'engine',set:{style}});
      status();
    } else start();
  });
}
function select() {
  for (const id of ['items','styles']) for (const b of $(id).children)
    b.setAttribute('aria-pressed',b.dataset.key===(id==='items'?pick:style));
}
function closeReference() {
  reference?.remove(); reference=null; desk.classList.remove('compare');
}
function close() { closeReference(); scene?.remove(); scene=null; queue=[]; sceneTime=0; }
function compare() {
  if (!scene || reference) return;
  desk.classList.add('compare');
  const engine=reference=document.createElement('iframe');
  engine.id='reference';
  engine.title=catalog.scenes[2].engine;
  engine.onload=()=>{
    if(reference!==engine) return;
    engine.contentWindow.previewMessage({t:'scene.open',scene:'engine',set:{style,speed:.48}});
    renderScene();
  };
  engine.src='scene.html';
  desk.insertBefore(engine,surface);
}
$('filter').oninput=()=>{
  const query=searchable($('filter').value);
  const matches=new Set(libraryIndex.filter(r=>[r.id,r.name,...r.aliases].some(s=>searchable(s).includes(query))).map(r=>r.id));
  for(const button of $('items').children) button.hidden=!matches.has(button.dataset.key);
  $('empty').hidden=matches.size!==0;
};
$('versus').onclick=()=>{
  alongside=!alongside;
  $('versus').setAttribute('aria-pressed',alongside);
  if(!alongside) closeReference();
  else if (scene) compare();
  else start();
};
const ink = m => surface.contentWindow.previewMessage(m);
function reserveEditor() {
  // The preview knows its own sample text. Never inspect another application's contents.
  const range=document.createRange(), deskLeft=desk.getBoundingClientRect().left;
  const edges=[...document.querySelectorAll('#editor li')].map(line=>{
    range.selectNodeContents(line);
    return range.getBoundingClientRect().right-deskLeft;
  });
  ink({t:'layout',textRight:$('editor').hidden?0:Math.max(0,...edges)});
}
window.previewReport = (_turn, fields, frame) => {
  if (!frame) return;
  frame.dataset.name=fields.scene;
  frame.dataset.style=fields.state.style;
  frame.dataset.id=fields.state.id||'';
  if (group==='library' && frame===scene && fields.state.style!==style) {
    style=fields.state.style; select();
    reference?.contentWindow.previewMessage?.({t:'scene.set',scene:'engine',set:{style}});
  }
};
window.previewAction = (type,b,frame) => {
  if (reference && frame===reference) {
    if (type==='close'||type==='broken') {
      closeReference();
      alongside=false;
      $('versus').setAttribute('aria-pressed','false');
    }
    return;
  }
  if ($('quiet')) {
    if (type==='setting') { preferences[b.key]=b.value; ink({t:'preferences',values:preferences}); }
    if (type==='close' || type==='done') $('quiet').remove();
    return;
  }
  if (!scene) return;
  if (type==='close' || type==='broken') close();
  if (type==='broken') ink({t:'say',id:0,text:'تعذّر عرض المجسّم. جرّب فتحه من جديد.',dur_ms:3000});
  if (type==='bounds' && !reference) {
    const w=Math.min(desk.clientWidth,Math.max(380,b.width)), h=Math.min(desk.clientHeight,Math.max(300,b.height));
    Object.assign(scene.style,{left:Math.max(0,Math.min(desk.clientWidth-w,b.x))+'px',
      top:Math.max(0,Math.min(desk.clientHeight-h,b.y))+'px',width:w+'px',height:h+'px'});
  }
  if (type==='origin' && !b.calm && !reference) {
    const x=b.x-scene.offsetLeft-scene.offsetWidth/2,y=b.y-scene.offsetTop-scene.offsetHeight/2;
    scene.animate([{transform:'translate('+x+'px,'+y+'px) scale(.06)',opacity:.1},{transform:'none',opacity:1}],
      {duration:330,easing:'ease-out'});
  }
};
function send(m) {
  if (m.t==='scene.close' || m.t==='offline') close();
  if (scene && ['turn.start','turn.cancel'].includes(m.t)) {
    reference?.contentWindow.previewMessage?.(m);
    if (m.t==='turn.cancel') scene.getAnimations().forEach(a=>a.finish());
    if (scene.contentWindow.previewMessage) scene.contentWindow.previewMessage(m);
    else queue.push(m);
  }
  if (m.t==='scene.open') {
    close();
    const frame = scene = document.createElement('iframe');
    frame.id='model';
    frame.title=group==='library'?catalog.library[2][pick]:catalog.scenes[2][m.scene];
    frame.onload=()=>{
      if (scene!==frame) return;
      for (const op of queue.splice(0)) frame.contentWindow.previewMessage(op);
      ink({t:'locate'});
      renderScene();
    };
    frame.src='scene.html';
    desk.insertBefore(frame,surface);
    if (pick==='compare' || (group==='library' && alongside)) compare();
  }
  if (/^scene\.|^undo$|^redo$/.test(m.t)) {
    if (scene?.contentWindow?.previewMessage) scene.contentWindow.previewMessage(m);
    else if (scene) queue.push(m);
  } else {
    if (m.t==='mark') {
      const box=m.box.map((p,i)=>p*devicePixelRatio*(i%2?desk.clientHeight/1080:desk.clientWidth/1920));
      m={...m,box};
    }
    ink(m);
  }
}
function tick(dt) {
  surface.contentWindow.previewClock.tick(dt);
  if (scene?.contentWindow?.previewClock) sceneTime+=dt;
}
// A manual step can span several seconds of ink. Submit only one GPU frame.
function renderScene() {
  scene?.contentWindow?.previewClock?.tick(sceneTime);
  reference?.contentWindow?.previewClock?.tick(sceneTime);
  sceneTime=0;
}
const player = new Player(send,tick);
function box(id) {
  const r=$(id).getBoundingClientRect(), b=desk.getBoundingClientRect();
  return [(r.left-b.left)*1920/b.width,(r.top-b.top)*1080/b.height,
    (r.right-b.left)*1920/b.width,(r.bottom-b.top)*1080/b.height];
}
function sample(rows) {
  const host=$('sample');
  host.replaceChildren();
  const h=document.createElement('h3'); h.textContent=catalog.turns[2][pick]; host.append(h);
  const labels={course:['موعد التسليم','الساعة ١٢ مساءً'],editor:['Run','F5'],route:['المدخل','التسجيل'],interrupt:['نوع الملف']};
  for (const m of rows.filter(m=>m.t==='mark')) {
    const [x,y,r,b]=m.box, label=document.createElement('span');
    label.textContent=labels[pick][m.id-1];
    Object.assign(label.style,{left:(x/19.2-5)/.9+'%',top:(y/10.8-5)/.9+'%',width:(r-x)/17.28+'%',height:(b-y)/9.72+'%'});
    if (r-x<30) label.style.transform='translateY(-20px)';
    host.append(label);
  }
}
function start() {
  close();
  $('quiet')?.remove();
  const turn=group==='turns';
  $('editor').hidden=turn || group==='scenes' || group==='library' || group==='windows' || (group==='tools' && pick==='pair');
  $('sample').hidden=!turn || pick==='engine';
  ink({t:'turn.start'});
  reserveEditor();
  if (turn) {
    const rows=recordings[Object.keys(catalog.turns[2]).indexOf(pick)];
    sample(rows);
    player.load(timeline(rows));
  } else {
    const rows=[], add=(at,t,m={})=>rows.push({at,m:{t,...m}});
    if (group==='windows') {
      const frame=document.createElement('iframe');
      frame.id='quiet'; frame.title=catalog.windows[2][pick];
      frame.onload=()=>frame.contentWindow.previewMessage({t:'window',page:pick==='demo'?'status':pick,
        values:preferences,checks:pick==='demo'?checks:{},demo:pick==='demo'});
      frame.src='quiet.html';
      desk.append(frame);
    }
    const mark=(kind,at=0)=>add(at,'mark',{id:1,kind,box:box('typo')});
    if (group==='library') add(0,'scene.open',{scene:'part',set:{id:pick,style}});
    if (group==='scenes') {
      const set={style};
      if (pick==='engine' || pick==='gears') set.speed=.55;
      if (pick==='rc') set.run=true;
      const motor=pick==='compare'||pick==='part';
      if (motor) Object.assign(set,{id:'dc_motor',speed:1,cut:true});
      add(0,'scene.open',{scene:motor?'part':pick,set});
      if (pick==='search') {
        add(0,'tool',{id:1,name:'search',state:'started',detail:'Tavily'});
        add(900,'tool',{id:1,name:'search',state:'finished',detail:'espressif.com',ms:900});
        add(1250,'tool',{id:2,name:'run_code',state:'started',detail:'Docker'});
        add(2050,'tool',{id:2,name:'run_code',state:'finished',detail:'240,000',ms:800});
      }
    }
    if (group==='marks') {
      const a=box('head'), b=box('formula'), block=[a[0],a[1],b[2],b[3]];
      if (pick==='number') ['head','formula','radius'].forEach((id,i)=>
        add(i*480,'mark',{id:i+1,kind:pick,order:i+1,box:box(id)}));
      else if (pick==='box') add(0,'mark',{id:1,kind:pick,box:block});
      else if (pick==='bracket') add(0,'mark',{id:1,kind:pick,box:block,note:'حساب المساحة'});
      else if (pick==='correct') add(0,'mark',{id:1,kind:pick,box:box('typo'),note:'print'});
      else mark(pick);
    }
    if (group==='states') {
      if (pick==='pointing' || pick==='cut') mark('circle');
      else add(0,'state',{value:pick});
      if (pick==='cut') { add(625,'turn.cancel'); add(640,'turn.start'); add(650,'state',{value:'listening'}); }
      if (pick==='speaking') add(0,'say',{id:0,text:'المشكلة في السطر السابع، اسم الأمر مكتوب غلط.',dur_ms:4500});
    }
    if (group==='tools') {
      const names=pick==='pair'?['search','run_code']:[pick==='failed'?'run_code':pick];
      names.forEach((name,id)=>{
        const [start,end]=tools[name];
        add(0,'tool',{name,id,state:'started',detail:start});
        add(2200+id*600,'tool',{name,id,state:pick==='failed'?'failed':'finished',detail:pick==='failed'?'failed':end,ms:2200+id*600});
      });
    }
    player.load(rows.sort((a,b)=>a.at-b.at),Infinity);
  }
  last=performance.now(); status();
}
function status() {
  const playing=player.playing;
  cancelAnimationFrame(frameId);
  if (playing) { last=performance.now(); frameId=requestAnimationFrame(frame); }
  $('playIcon').setAttribute('d',playing?'M5 4h5v16H5zM14 4h5v16h-5z':'M6 3l15 9-15 9Z');
  $('play').querySelector('span').textContent=playing?'إيقاف مؤقت':'تشغيل';
  $('step').disabled=group!=='turns';
  $('step').hidden=group!=='turns';
  $('redraw').hidden=group!=='marks';
  $('rail').style.visibility=group==='turns'?'visible':'hidden';
  progress();
}
function progress() {
  if (group!=='turns') return;
  $('rail').firstElementChild.value=Number.isFinite(player.end)?player.time/player.end:0;
  $('rail').lastElementChild.textContent=Number.isFinite(player.end)?
    (player.time/1000).toFixed(1)+' / '+(player.end/1000).toFixed(1):'F9';
}
function frame(now) {
  player.advance(Math.min(75,Math.max(0,now-last)));
  renderScene();
  progress();
  last=now;
  if (player.playing) frameId=requestAnimationFrame(frame);
  else status();
}
$('play').onclick=()=>{
  if (player.time===player.end) start();
  else player.playing=!player.playing;
  status();
};
$('step').onclick=()=>{player.advance(0,true);renderScene();status();};
$('repeat').onclick=start;
$('redraw').onclick=()=>{player.playing=true; send({t:'mark.replay'}); status();};
$('slow').onclick=()=>{
  player.rate=player.rate===1?.5:1;
  $('slow').setAttribute('aria-pressed',player.rate<1);
};
$('theme').onclick=()=>{
  const dark=desk.classList.toggle('dark');
  $('theme').setAttribute('aria-pressed',dark);
  $('theme').querySelector('span').textContent=dark?'شاشة فاتحة':'شاشة غامقة';
};
desk.addEventListener('pointermove',e=>{
  const r=desk.getBoundingClientRect();
  surface.contentWindow.previewMessage?.({t:'cursor',x:e.clientX-r.left,y:e.clientY-r.top});
});
desk.addEventListener('pointerleave',()=>surface.contentWindow.previewMessage?.({t:'cursor',x:-500,y:-500}));
addEventListener('keydown',e=>{
  if (e.key==='F9' && !e.repeat) { player.playing=true; player.end=Infinity; player.rows=[]; send({t:'turn.cancel'}); status(); }
});
window.stage.receive(async m=>{
  if (m.t!=='recordings') return;
  recordings=m.turns;
  libraryIndex=m.catalog;
  const items=Object.fromEntries(m.catalog.map(p=>[p.id,p.name]));
  catalog.library=['المكتبة','المجسّمات · '+m.catalog.length,items];
  if(m.library) {group='library';pick=items.drone?'drone':Object.keys(items)[0];style='real';}
  if (m.compare) {group='scenes';pick='compare';style='real';}
  preferences=m.values;
  checks=Object.fromEntries(m.checks.map(item=>[item.service,item]));
  menu();
  await document.fonts.ready;
  // Hold the first completed example for inspection until the next interaction.
  surface.onload=()=>{
    start();
    if (!m.compare && !m.library) player.end=1600;
    new ResizeObserver(reserveEditor).observe(desk);
  };
  surface.src='ink.html';
});
