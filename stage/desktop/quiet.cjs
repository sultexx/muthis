const { app, ipcMain, Tray, nativeImage, Menu } = require('electron');
const { readFileSync, mkdirSync, writeFileSync } = require('node:fs');
const path = require('node:path');
const { settings, health, setting } = require('./preferences.cjs');
const { ordinary, studio } = require('./window.cjs');

function icon() {
  const n=32, pixels=Buffer.alloc(n*n*4);
  for (let y=0;y<n;y++) for (let x=0;x<n;x++) {
    const dx=Math.abs(x-15.5), r=Math.hypot(dx,y-19);
    const edge=y<14 ? dx-y*.71 : r-11;
    if (edge>1.4) continue;
    const eye=Math.abs(dx-3)<1.6 && Math.abs(y-19)<3;
    const color=edge>0 || eye ? 0xffffffff : y<10 ? 0xff12272b : 0xfff2380a;
    pixels.writeUInt32LE(color,4*(y*n+x));
  }
  return nativeImage.createFromBitmap(pixels,{width:n,height:n});
}
function quiet({draw,send,demo=false,save=true}) {
  const file=path.join(__dirname,'../.local/preferences.json');
  let stored={};
  if (save) {
    try { stored=JSON.parse(readFileSync(file,'utf8')); } catch { /* First run or invalid preferences. */ }
  }
  let welcome=stored?.welcome===true, panel, page, preview, checks={}, extensions=false;
  const values=settings(stored);
  const persist=()=>{
    if (!save) return;
    try {
      mkdirSync(path.dirname(file),{recursive:true});
      writeFileSync(file,JSON.stringify({...values,welcome}));
    } catch { console.warn('Could not save stage preferences.'); }
  };
  function publish() {
    draw({t:'preferences',values});
    if (panel && !panel.isDestroyed()) panel.webContents.send('message',{t:'window',page,values,checks,demo});
  }
  async function open(next) {
    if (next==='studio') {
      if (preview && !preview.isDestroyed()) preview.focus();
      else preview=await studio();
      return;
    }
    page=next;
    if (!panel || panel.isDestroyed()) {
      panel=await ordinary('quiet');
      panel.once('closed',()=>{panel=null;});
    }
    publish();
    panel.show();
  }
  function receive(m) {
    if (m.t==='health' && health(m)) {
      if (checks[m.service]?.checked_ms>m.checked_ms) return;
      checks[m.service]=m;
    } else if (m.t==='setting' && setting(m)) {
      extensions=true;
      if (demo && Object.hasOwn(stored??{},m.key)) send('setting',{key:m.key,value:values[m.key]});
      else values[m.key]=m.value;
    } else if (m.t==='offline') { checks={}; extensions=false; }
    else return;
    publish();
  }
  function action(event,type,data) {
    if (!panel || event.senderFrame!==panel.webContents.mainFrame) return;
    if (type==='close' || type==='done') {
      if (type==='done' && page==='welcome') { welcome=true; persist(); }
      panel.close();
    } else if (page==='settings' && type==='setting' && data && setting(data)) {
      const {key,value}=data;
      values[key]=value;
      stored={...values};
      persist();
      publish();
      if (key==='pace') send('pace',{value});
      if (extensions) send('setting',{key,value});
    }
  }
  ipcMain.on('panel-action',action);
  const tray=new Tray(icon());
  tray.setToolTip('مطحس');
  tray.setContextMenu(Menu.buildFromTemplate([
    ...[['الإعدادات','settings'],['حالة الخدمات','status'],['دليل F9','welcome'],['الاستوديو','studio']]
      .map(([label,key])=>({label,click:()=>open(key)})),
    {type:'separator'},{label:'خروج',click:()=>app.quit()}
  ]));
  tray.on('click',()=>open('settings'));
  publish();
  const dispose=()=>{ tray.destroy(); ipcMain.off('panel-action',action); };
  app.once('will-quit',dispose);
  return { receive,open,first:()=>welcome?null:open('welcome'),get panel(){return panel;},values };
}
module.exports={quiet};
