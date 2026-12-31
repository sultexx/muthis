const { app, BaseWindow, BrowserWindow, WebContentsView, ipcMain, protocol, screen, session } = require('electron');
const { readFile } = require('node:fs/promises');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { monitor } = require('./display.cjs');

const root = path.join(__dirname, '..');
const shelf=require('./library.cjs').library(path.join(root,'parts'));
const origin = 'muthis://stage';
const map = '{"imports":{"three":"/node_modules/three/build/three.module.min.js"}}';
const hash = createHash('sha256').update(map).digest('base64');
const policy = "default-src 'none'; script-src 'self' 'sha256-" + hash +
  "'; style-src 'self'; font-src 'self'; connect-src 'none'; base-uri 'none'; form-action 'none'; frame-src 'self'; frame-ancestors 'self'";
const mime = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.woff2': 'font/woff2', '.html': 'text/html' };
const allowed = [
  /^\/tags\.css$/,
  /^\/desktop\/(ink|scene|studio|quiet)\.(html|mjs|css)$/,
  /^\/desktop\/((pulse|joints|motion|playback|preview|tools|calculation|facts|part)\.mjs|fonts\.css)$/,
  /^\/study\/drop\.js$/,
  /^\/node_modules\/three\/examples\/jsm\/(loaders\/GLTFLoader|utils\/BufferGeometryUtils)\.js$/,
  /^\/(circuit|core|cpu|engine|glyphs|ink|kit|model|roll|scene-(circuit|cpu|engine|gears|rc|search)|sketch|styles|talk|tags)\.js$/,
  /^\/node_modules\/three\/build\/three\.(core|module)\.min\.js$/,
  /^\/node_modules\/@fontsource\/(playpen-sans-arabic|readex-pro)\/((arabic|latin)-(500|700)\.css|files\/[\w-]+\.woff2)$/
];
const webPreferences = {
  partition: 'muthis', additionalArguments: process.argv.includes('--first')?['--first']:[],
  preload: path.join(__dirname, 'preload.cjs'), sandbox: true, contextIsolation: true,
  nodeIntegration: false, webSecurity: true, devTools: false, spellcheck: false
};
protocol.registerSchemesAsPrivileged([{ scheme: 'muthis', privileges: { standard: true, secure: true } }]);

function localOnly() {
  ipcMain.handle('part-asset', async (event,id)=>{
    if (!event.senderFrame?.url.startsWith(origin+'/desktop/')) throw Error('part origin');
    return shelf.asset(id);
  });
  const local = session.fromPartition(webPreferences.partition);
  local.setPermissionRequestHandler((_wc, _name, respond) => respond(false));
  local.setPermissionCheckHandler(() => false);
  local.webRequest.onBeforeRequest(({ url }, respond) => respond({ cancel: !url.startsWith(origin + '/') }));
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

// Only the panel has a native hit rectangle. The full-screen window never takes input.
async function overlay(report, events=()=>{}) {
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
        if (!wc.isDestroyed()) app.exit(1);
      });
    }
    return { view, wc, ready, send };
  };
  let scene=null, browsing=false, retire;
  const standby=[];
  const pen = makeLayer('ink', 0);
  const resize = () => {
    const b=display();
    win.setBounds(b);
    for (const v of win.contentView.children) v.setBounds({ ...b, x: 0, y: 0 });
    for(const panel of standby) {
      const width=Math.round(Math.min(b.width*.8,b.height*1.07)),height=Math.round(b.height*.74);
      panel.bounds={width,height,x:b.x+Math.round((b.width-width)/2),y:b.y+Math.round(b.height*.055)};
      panel.win.setBounds(panel.bounds);
    }
    if (scene) {
      const r=scene.win.getBounds(), width=Math.min(r.width,b.width), height=Math.min(r.height,b.height);
      scene.win.setBounds({width,height,x:b.x+Math.round((b.width-width)/2),y:b.y+Math.round((b.height-height)/2)});
    }
  };
  screen.on('display-metrics-changed', resize);
  screen.on('display-added', resize);
  screen.on('display-removed', resize);
  function makePanel() {
    const b=display(), width=Math.round(Math.min(b.width*.8,b.height*1.07)), height=Math.round(b.height*.74);
    const bounds={x:b.x+Math.round((b.width-width)/2),y:b.y+Math.round(b.height*.055),width,height};
    const panel=new BrowserWindow({ ...frameless, ...bounds, webPreferences, movable:true, focusable:false, title:'مطحس' });
    protect(panel);
    const wc=panel.webContents, ready=load(wc,'scene');
    const item={win:panel,wc,ready,bounds,
      send(m) { ready.then(()=>{if (scene===item) wc.send('message',m);},()=>{if(scene===item) closeScene(true);}); }};
    const broken=()=>{
      if (scene===item) closeScene(true);
      const i=standby.indexOf(item);
      if(i>=0) { standby.splice(i,1); if(!panel.isDestroyed())panel.destroy(); }
    };
    ready.catch(broken);
    wc.once('render-process-gone',broken);
    panel.once('closed',broken);
    return item;
  }
  // Creating a renderer contends with a model's first draw. Replenish the
  // empty documents in sequence only after reveal. While browsing the library
  // keep a second one for close/reopen bursts. Neither requests any mesh.
  async function replenish() {
    while(!win.isDestroyed() && standby.length<(browsing?2:1)){
      const panel=makePanel();
      standby.push(panel);
      try {await panel.ready;} catch {return;}
    }
  }
  function openPanel(name) {
    clearTimeout(retire);
    if(name==='part')browsing=true;
    const item=standby.shift()||makePanel();
    item.name=name;
    item.timeout=setTimeout(()=>{if(scene===item) closeScene(true);},15000);
    pen.send({t:'locate'});
    return item;
  }
  function reveal(item) {
    const p=item.origin, to=item.bounds, b=display(), start=performance.now();
    item.opened=true;
    item.refill=setTimeout(replenish,300);
    clearTimeout(item.timeout);
    const step=()=>{
      if (scene!==item) return;
      const u=Math.min(1,(performance.now()-start)/260), k=1-(1-u)**3;
      if (u===1) { clearInterval(item.grow); item.grow=null; }
      const mix=(a,z)=>Math.round(a+(z-a)*k);
      item.win.setBounds({ x:mix(b.x+p.x-24,to.x), y:mix(b.y+p.y-24,to.y),
        width:mix(48,to.width), height:mix(48,to.height) });
    };
    if (p && !p.calm) { item.grow=setInterval(step,16); step(); }
    item.win.showInactive();
    win.moveTop();
  }
  const state = (event, turn, fields) => {
    if (!scene || event.senderFrame!==scene.wc.mainFrame || fields.scene!==scene.name) return;
    if (!scene.opened) reveal(scene);
    report(turn,fields);
  };
  ipcMain.on('scene-state', state);
  const action = (e,type,data) => {
    if (['samples','visible','late','stall'].includes(type) && [pen.wc,scene?.wc].includes(e.sender)) {events(type,data); return;}
    if (!scene) return;
    if (e.senderFrame===pen.wc.mainFrame && type==='origin') { scene.origin=data; return; }
    if (e.senderFrame!==scene.wc.mainFrame) return;
    if (type==='close' || type==='broken') closeScene(true);
    else if (type==='bounds' && !scene.grow && [data?.x,data?.y,data?.width,data?.height].every(Number.isFinite)) {
      const b=display();
      const width=Math.round(Math.max(380,Math.min(data.width,b.width)));
      const height=Math.round(Math.max(300,Math.min(data.height,b.height)));
      scene.win.setBounds({width,height,x:Math.round(Math.max(b.x,Math.min(data.x,b.x+b.width-width))),
        y:Math.round(Math.max(b.y,Math.min(data.y,b.y+b.height-height)))});
    }
  };
  ipcMain.on('panel-action', action);
  function closeScene(local=false) {
    if (!scene) return;
    const old = scene;
    scene = null;
    clearInterval(old.grow);
    clearTimeout(old.timeout);
    clearTimeout(old.refill);
    if(!win.isDestroyed()){
      retire=setTimeout(()=>{
        browsing=false;
        while(standby.length>1)standby.pop().win.destroy();
        if(!scene)replenish();
      },3000);
    }
    if (!old.win.isDestroyed()) old.win.destroy();
    report(null,null,local?old.name:null);
  }
  win.once('closed', () => {
    for (const e of ['display-metrics-changed', 'display-added', 'display-removed']) screen.off(e, resize);
    ipcMain.off('scene-state', state);
    ipcMain.off('panel-action', action);
    closeScene();
    clearTimeout(retire);
    for(const item of standby.splice(0))item.win.destroy();
    pen.wc.close();
  });
  // Prepare the first view and one replacement alongside the pen. Creating
  // a WebGL context during the first explanation competes with ink readback.
  // No mesh is requested here. A GPU failure still leaves the pen up.
  standby.push(makePanel(),makePanel());
  await Promise.all([pen.ready,...standby.map(item=>item.ready.catch(()=>{}))]);
  // The surface is click-through. Read the cursor in monitor-local DIPs without hooking input.
  let previous;
  const cursor = setInterval(() => {
    const p = screen.getCursorScreenPoint(), b = win.getBounds();
    if (previous?.x === p.x - b.x && previous?.y === p.y - b.y) return;
    previous = { x: p.x - b.x, y: p.y - b.y };
    pen.send({ t: 'cursor', ...previous });
  }, 40);
  win.once('closed', () => clearInterval(cursor));
  win.showInactive();
  // Windows fits a newly created window to the work area. Include the taskbar too.
  resize();
  const draw = m => {
    if (m.seq) m={...m,received:m.received??performance.timeOrigin+performance.now()};
    if (['offline','scene.close','scene.open'].includes(m.t)) closeScene();
    if (m.t==='turn.cancel' && scene) {
      scene.origin=null;
      if (scene.grow) {
        clearInterval(scene.grow);
        scene.grow=null;
        scene.win.setBounds(scene.bounds);
      }
    }
    if (m.t==='turn.start') {
      const before=monitor(screen,point).id;
      point=m.monitor;
      if (monitor(screen,point).id!==before) resize();
    }
    if (m.t === 'scene.open') {
      scene = openPanel(m.scene);
    }
    if(m.span){
      const probe={t:'probe',seq:m.seq,received:m.received,span:m.span,close:m.t==='scene.close'};
      scene?.send(probe); pen.send(probe);
    }
    if (m.t === 'turn.cancel' || m.t === 'turn.start' || m.t === 'scene.open' || m.t === 'undo' || m.t === 'redo' ||
        (m.t === 'scene.set' && scene?.name === m.scene)) scene?.send(m);
    if (!m.t.startsWith('scene.') && m.t !== 'undo' && m.t !== 'redo') pen.send(m);
  };
  return { win, pen, draw, get scene() { return scene; } };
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
module.exports = { localOnly, overlay, studio, ordinary };
