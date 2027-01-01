// Deterministic replay of the real ink renderer, on a synthetic white page.
const {app,BrowserWindow}=require('electron');
const {localOnly}=require('../desktop/window.cjs');
const fs=require('node:fs'),path=require('node:path'),{spawnSync}=require('node:child_process');
const out=path.join(__dirname,'out','clips');
fs.mkdirSync(out,{recursive:true});
async function run(){
  await app.whenReady();localOnly();
  const win=new BrowserWindow({show:false,width:700,height:470,frame:false,
    webPreferences:{partition:'muthis',backgroundThrottling:false}});
  const wc=win.webContents,js=s=>wc.executeJavaScript(s);
  await win.loadURL('muthis://stage/desktop/ink.html');
  await js(`new Promise(resolve=>{
    const f=document.createElement('iframe');
    document.body.replaceChildren(f);
    Object.assign(f.style,{position:'fixed',inset:0,border:'0',background:'white',width:'700px',height:'470px'});
    f.onload=async()=>{window.w=f.contentWindow;await w.document.fonts.ready;resolve(true)};
    f.src=location.href;document.body.append(f);
  })`);
  const awaitDpr=await js('devicePixelRatio');
  const hand=[[0,{t:'mark',id:1,kind:'circle',box:[310,220,390,252]}]];
  const clips=[['hand',hand,4]];
  for(const [id,rows,slow=1] of clips){
    await js(`w.previewMessage({t:'turn.start'});w.previewMessage({t:'preferences',values:{size:.9,anchor:{to:'here',x:${slow===4?.72:.5},y:.5}}});for(let i=0;i<80;i++)w.previewClock.tick(16);true`);
    for(let i=0;i<60;i++){
      const t=i*50/slow;
      while(rows.length&&rows[0][0]<=t){
        let m=rows.shift()[1];
        if(m.box)m.box=m.box.map(x=>x*awaitDpr);
        await js('w.previewMessage('+JSON.stringify(m)+');true');
      }
      await js('for(let i=0;i<5;i++)w.previewClock.tick('+(10/slow)+');new Promise(ok=>requestAnimationFrame(()=>ok(true)))');
      const image=await wc.capturePage({x:130,y:75,width:440,height:320});
      fs.writeFileSync(path.join(out,'frame'+String(i).padStart(2,'0')+'.png'),image.resize({width:440,height:320}).toPNG());
    }
    const ff=args=>{
      const p=spawnSync('ffmpeg',['-loglevel','error','-y',...args],{cwd:out,windowsHide:true});
      if(p.status!==0)throw Error(String(p.stderr||p.error));
    };
    ff(['-framerate','20','-i','frame%02d.png','-an','-pix_fmt','yuv420p',id+'.mp4']);
    ff(['-i',id+'.mp4','-vf','select=not(mod(n\\,5)),scale=320:-1,tile=4x3','-frames:v','1',id+'.png']);
    console.log('Rendered',id);
  }
}
run().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
