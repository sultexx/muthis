const { app, BaseWindow, BrowserWindow, WebContentsView, ipcMain, protocol, screen, session } = require('electron');
const { readFile } = require('node:fs/promises');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { monitor } = require('./display.cjs');

const root = path.join(__dirname, '..');
const shelf=require('./library.cjs').library(path.join(root,'parts'));
const {collection,builds}=require('./build.cjs');
let privateShelf;
function saved(){
  const test=/[\\/]test[\\/]/.test(path.resolve(process.argv[1]||'.'))||process.argv.includes('--check');
  const folder=test?path.join(root,'test/out/private'):path.join(app.getPath('userData'),'recipes');
  return privateShelf??=collection(folder);
}
async function catalog(){return [...await shelf.list(),...await saved().list()];}
const origin = 'muthis://stage';
const map = '{"imports":{"three":"/node_modules/three/build/three.module.min.js"}}';
const hash = createHash('sha256').update(map).digest('base64');
const policy = "default-src 'none'; script-src 'self' 'sha256-" + hash +
  "'; style-src 'self'; img-src blob:; font-src 'self'; connect-src 'none'; base-uri 'none'; form-action 'none'; frame-src 'self'; frame-ancestors 'self'";
const mime = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.woff2': 'font/woff2', '.html': 'text/html' };
const allowed = [
  /^\/node_modules\/prismjs\/components\/prism-(core|clike|python|c|cpp|javascript|bash|json)\.min\.js$/,
  /^\/tags\.css$/,
  /^\/desktop\/(ink|scene|studio|quiet|surface|results)\.(html|mjs|css)$/,
  /^\/desktop\/((assembly|expressions|cues|hand|awake|surface|warm|lines|pulse|joints|motion|playback|preview|tools|calculation|facts|part)\.mjs|fonts\.css)$/,
  /^\/study\/drop\.js$/,
  /^\/node_modules\/three\/examples\/jsm\/(loaders\/GLTFLoader|utils\/BufferGeometryUtils)\.js$/,
  /^\/(circuit|core|cpu|engine|glyphs|ink|kit|model|roll|scene-(circuit|cpu|engine|gears|rc|search)|sketch|styles|talk|tags)\.js$/,
  /^\/node_modules\/three\/build\/three\.(core|module)\.min\.js$/,
  /^\/node_modules\/@fontsource\/(playpen-sans-arabic|readex-pro)\/((arabic|latin)-(500|700)\.css|files\/[\w-]+\.woff2)$/
];
const webPreferences = {
  partition: 'muthis', backgroundThrottling:false,
  additionalArguments: [process.argv[1]?.endsWith('endure.cjs')?'--endurance':'',process.argv.includes('--first')?'--first':'',/[\\/]test[\\/]/.test(path.resolve(process.argv[1]||'.'))?'--checks':''].filter(Boolean),
  preload: path.join(__dirname, 'preload.cjs'), sandbox: true, contextIsolation: true,
  nodeIntegration: false, webSecurity: true, devTools: false, spellcheck: false
};
protocol.registerSchemesAsPrivileged([{ scheme: 'muthis', privileges: { standard: true, secure: true } }]);

function localOnly() {
  ipcMain.handle('drawing',(event,name,set)=>{
    if(event.senderFrame?.url!==origin+'/desktop/scene.html')throw Error('drawing origin');
    return require('./library.cjs').original(name,set);
  });
  ipcMain.handle('part-asset', async (event,id)=>{
    if (!event.senderFrame?.url.startsWith(origin+'/desktop/')) throw Error('part origin');
    if(/^model_[a-f0-9]{32}$/.test(id))return saved().asset(id);
    return shelf.asset(id).catch(()=>saved().asset(id));
  });
  const local = session.fromPartition(webPreferences.partition);
  local.setPermissionRequestHandler((_wc, _name, respond) => respond(false));
  local.setPermissionCheckHandler(() => false);
  local.webRequest.onBeforeRequest(({ url }, respond) => respond({ cancel: !url.startsWith(origin + '/')&&!url.startsWith('blob:'+origin+'/') }));
  local.protocol.handle('muthis', async request => {
    const { pathname } = new URL(request.url);
    if (!allowed.some(re => re.test(pathname))) return new Response(null, { status: 403 });
    const data = await readFile(path.join(root, pathname)).catch(() => null);
    if (!data) return new Response(null, { status: 404 });
    return new Response(data, { headers: { 'Content-Type': mime[path.extname(pathname)],
      'Content-Security-Policy': policy, 'X-Content-Type-Options': 'nosniff' } });
  });
}

function load(wc, page) {
  wc.setWindowOpenHandler(() => ({ action: 'deny' }));
  wc.on('will-navigate', event => event.preventDefault());
  wc.on('will-attach-webview', event => event.preventDefault());
  if (page!=='scene') wc.on('render-process-gone', () => app.exit(1));
  return wc.loadURL(origin + '/desktop/' + page + '.html');
}

function protect(win) {
  win.setContentProtection(true);
  win.setMenu?.(null);
  win.setAlwaysOnTop(true, 'screen-saver');
}

const frameless = { show: false, frame: false, transparent: true, backgroundColor: '#00000000',
  hasShadow: false, resizable: false, movable: false, skipTaskbar: true };

// One protected native window. The upper ink view relays captured gestures
// locally so the character and marks never own a click.
async function overlay(report, events=()=>{},pointer=()=>screen.getCursorScreenPoint()) {
  let point;
  const display = () => monitor(screen,point).bounds;
  const win = new BaseWindow({ ...frameless, ...display(), focusable: false, fullscreenable: false });
  protect(win);
  win.setIgnoreMouseEvents(true);
  const makeLayer = (page, index) => {
    const view = new WebContentsView({ webPreferences });
    view.setBackgroundColor('#00000000');
    win.contentView.addChildView(view, index);
    view.setBounds({ ...display(), x: 0, y: 0 });
    const wc = view.webContents;
    const ready = load(wc, page);
    function send(m) {
      ready.then(() => { if (!wc.isDestroyed()) wc.send('message', m); }, () => {
        if (page!=='scene'&&!wc.isDestroyed()) app.exit(1);
      });
    }
    return { view, wc, ready, send };
  };
  let scene=null,surface,lastFailure=-Infinity,watchdog,timer,previous,drag=false,hits=[],ignoring=true;
  const pen=makeLayer('ink',0);
  let bounds=win.getBounds();
  const changes=['display-metrics-changed','display-added','display-removed'];
  function resize(){
    const b=display();
    win.setBounds(b);
    bounds=win.getBounds();
    for(const v of win.contentView.children)v.setBounds({...b,x:0,y:0});
    previous=null;
  }
  for(const name of changes)screen.on(name,resize);
  const inside=(x,y)=>hits.some(([l,t,r,b])=>x>=l&&x<r&&y>=t&&y<b);
  function gate(){
    const pass=!(drag||previous&&inside(previous.x,previous.y));
    if(ignoring!==pass){ignoring=pass;win.setIgnoreMouseEvents(pass);}
  }
  function cursor(){
    const started=performance.now();
    const p=pointer();
    const x=p.x-bounds.x,y=p.y-bounds.y;
    const moved=x!==previous?.x||y!==previous?.y;
    if(moved){
      previous={x,y};gate();
      const m={t:'cursor',x,y};
      pen.send(m);surface.send(m);
    }
    const elapsed=performance.now()-started;
    timer=setTimeout(cursor,Math.max(1,(moved?16:40)-elapsed));
  }
  let serial=0,turn=0;
  const papers=new Map();let copyUntil=0;
  const builder=builds(saved(),m=>surface?.send(m),events,id=>{
    draw({t:'scene.open',turn,scene:'part',set:{id,style:'real'}});
  });
  function closeScene(local=false,m={t:'scene.close'}){
    clearTimeout(watchdog);
    const old=scene;
    scene=null;
    surface?.send(m);
    pen.send({t:'loading',on:false});
    if(old)report(null,null,local?old.name:null);
  }
  function layer(){
    const item=makeLayer('scene',0);
    item.wc.once('render-process-gone',()=>recover(item));
    item.ready.catch(()=>recover(item));
    return item;
  }
  function recover(item){
    if(win.isDestroyed()||surface!==item)return;
    builder.stop();
    hits=[];drag=false;gate();
    win.contentView.removeChildView(item.view);
    if(!item.wc.isDestroyed())item.wc.close();
    const now=performance.now(),again=now-lastFailure<60000;
    lastFailure=now;
    clearTimeout(watchdog);
    surface=layer();
    if(again)closeScene(true);
    else if(scene){
      scene.wc=surface.wc;scene.ready=surface.ready;
      scene.serial=++serial;
      scene.opened=false;
      surface.send({t:'scene.open',serial,scene:scene.name,turn,set:scene.set,restore:scene.pose});
      watchdog=setTimeout(()=>{if(!scene?.opened)closeScene(true);},2000);
    }
    for(const m of papers.values())if(m.present)surface.send({...m,restored:true});
    if(previous)surface.send({t:'cursor',...previous});
  }
  const state=(event,at,fields,id)=>{
    if(!scene||event.sender!==surface.wc||fields.scene!==scene.name||id!==scene.serial)return;
    if(!scene.opened){
      clearTimeout(watchdog);scene.opened=true;
      pen.send({t:'loading',on:false});
    }
    scene.set=fields.state;
    report(at,fields);
  };
  function action(e,type,data){
    if(e.sender!==pen.wc&&e.sender!==surface.wc)return;
    if(['samples','visible','late','stall'].includes(type)){events(type,data);return;}
    if(e.sender===pen.wc){
      if(type==='input'){
        if(data.kind==='pointerdown'){
          if(!inside(data.x,data.y))return;
          drag=true;
        }
        if(drag&&data.kind==='pointerup'&&data.trusted)copyUntil=performance.now()+350;
        if(['pointerup','pointercancel'].includes(data.kind))drag=false;
        gate();surface.send({t:'input',...data});
      }
      if(type==='obstacles'||type==='origin')surface.send({t:type,...data});
      if(type==='anchor'){events(type,data);surface.send({t:'anchor',...data});}
      return;
    }
    if(type==='thumbnail')builder.picture(data);
    else if(type==='writing')pen.send({t:'writing',...data});
    else if(type==='paperStep'){const item=papers.get(data.id);if(item)item.n=data.n;}
    else if(type==='paperOpen'){const item=papers.get(data.id);if(item)item.present=true;}
    else if(type==='pictures')pen.send({t:'pictures',items:data});
    else if(type==='hits'){
      hits=data;gate();
      pen.send({t:'occupied',boxes:hits});
    }else if(type==='pose'&&scene)scene.pose=data;
    else if(type==='close')closeScene(true);
    else if(type==='broken')recover(surface);
    else if(type==='copy'&&performance.now()<=copyUntil){
      copyUntil=0;
      const m=papers.get(data.id);
      if(m?.kind==='code'&&m.body.text!==undefined)require('electron').clipboard.writeText(m.body.text);
    }else if(type==='paperClosed'){
      pen.send({t:'writing',id:data.id,closed:true});
      papers.delete(data.id);
      if(data.local)events('result.close',{id:data.id});
    }
  }
  ipcMain.on('scene-state',state);
  ipcMain.on('panel-action',action);
  win.once('closed',()=>{
    builder.dispose();
    clearTimeout(timer);clearTimeout(watchdog);
    for(const name of changes)screen.off(name,resize);
    ipcMain.off('scene-state',state);ipcMain.off('panel-action',action);
    for(const item of [pen,surface])if(!item.wc.isDestroyed())item.wc.close();
  });
  surface=layer();
  // The transparent ink view must be composited while WebGL starts up.
  // A hidden BaseWindow cannot deliver its first vsync until both loads finish.
  win.showInactive();
  await Promise.all([pen.ready,surface.ready]);
  resize();cursor();
  const draw=m=>{
    if(m.seq)m={...m,received:m.received??performance.timeOrigin+performance.now()};
    if(m.turn!=null)turn=m.turn;
    if(builder.receive(m))return;
    if(m.span){
      const probe={t:'probe',seq:m.seq,received:m.received,span:m.span,close:m.t==='scene.close'};
      surface.send(probe);pen.send(probe);
    }
    if(['turn.start','turn.cancel'].includes(m.t))for(const [id,paper] of papers)if(paper.open||paper.say!=null&&!paper.present)papers.delete(id);
    if(m.t==='turn.start'){
      const before=monitor(screen,point).id;
      point=m.monitor;
      if(monitor(screen,point).id!==before)resize();
    }
    if(['cursor','input'].includes(m.t)){surface.send(m);return;}
    if(m.t==='scene.close'){closeScene(false,m);return;}
    if(m.t==='offline'){closeScene();papers.clear();}
    if(m.t==='scene.open'){
      clearTimeout(watchdog);
      if(scene)report(null,null);
      scene={name:m.scene,serial:++serial,set:m.set||{},wc:surface.wc,ready:surface.ready,opened:false};
      pen.send({t:'locate'});pen.send({t:'loading',on:true});
      surface.send({...m,serial});
      watchdog=setTimeout(()=>closeScene(true),15000);
      return;
    }
    if(m.t==='scene.set'){
      if(scene?.name===m.scene){
        if(!m.set.step)scene.set={...scene.set,...m.set};
        surface.send(m);
      }
      return;
    }
    if(m.t==='undo'||m.t==='redo'){if(scene)surface.send(m);return;}
    if(m.t==='result'){
      papers.set(m.id,{...m,body:{...m.body}});
      surface.send(m);return;
    }
    if(m.t==='result.more'){
      const p=papers.get(m.id);
      if(!p?.open||p.kind!=='code'||p.origin!=='generated')return;
      p.body.text=((p.body.text??'')+(m.text??'')).slice(0,20000);
      if(m.end)p.open=false;
      surface.send(m);return;
    }
    if(m.t==='result.step'||m.t==='guide'){surface.send(m);return;}
    if(m.t==='result.close'){
      if(m.all)papers.clear();else for(const id of m.ids||[])papers.delete(id);
      surface.send(m);return;
    }
    if(['turn.start','turn.cancel','state','offline','body','say'].includes(m.t))surface.send(m);
    pen.send(m);
  };
  return {win,pen,draw,get scene(){return scene;},get surface(){return surface;},get hits(){return hits;}};
}
async function ordinary(page) {
  const win=new BrowserWindow({...frameless,skipTaskbar:false,movable:true,width:455,height:528,webPreferences});
  win.setContentProtection(true);
  win.setMenu(null);
  await load(win.webContents,page);
  return win;
}
async function studio(compare=process.argv.includes('--motor')) {
  const win = new BrowserWindow({ width: 1260, height: 780, minWidth: 820, minHeight: 570,
    show: false, backgroundColor: '#0d2226', webPreferences });
  win.setMenu(null);
  win.setContentProtection(true);
  const examples = ['01-course','02-editor','03-route','04-interrupt','05-engine'];
  const turns = await Promise.all(examples.map(async name => {
    const raw = await readFile(path.join(root, '../examples/v6_messages', name+'.jsonl'),'utf8');
    return raw.trim().split(/\r?\n/).map(line => JSON.parse(line));
  }));
  await load(win.webContents, 'studio');
  const checks=require('../dev/status.json').map(row=>({...row,checked_ms:Date.now()}));
  // Read the small name index only. A mesh travels on explicit request.
  const catalog=await shelf.list();
  const library=process.argv.includes('--library');
  win.webContents.send('message', { t:'recordings', compare, library, catalog, turns, checks, values:require('./preferences.cjs').settings() });
  win.show();
  return win;
}
module.exports = { localOnly, overlay, studio, ordinary, catalog };
