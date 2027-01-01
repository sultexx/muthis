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
  const state=(value,level)=>({t:'state',value,level});
  const tool={t:'tool',name:'run_code',id:1,state:'started'};
  const sets={
    listening:Array.from({length:24},(_,i)=>[125*i,state('listening',.1+.9*Math.sin(i*.72)**2)]),
    thinking:[[0,state('thinking')]],pacing:[[0,state('thinking')],[0,{advance:1700}]],
    tool:[[0,tool]],waitingTool:[[0,tool],[0,{advance:3100}]],
    waiting:[[0,{t:'say',id:0,text:'؟',dur_ms:1}],[0,state('idle')]],
    cut:[[0,state('thinking')],[700,{t:'turn.cancel'}]],sleep:[[0,{advance:59600}]],
    ...Object.fromEntries(['greet','puzzled','proud','sorry'].map(value=>[value,[[450,{t:'feel',value}]]]))
  };
  const order=Object.keys(sets).sort(()=>Math.random()-.5);
  fs.writeFileSync(path.join(out,'order.json'),JSON.stringify(order));
  const clips=process.argv.includes('--feel')?order.map((name,i)=>[String(i),sets[name]]):[['hand',hand,4]];
  for(const [id,rows,slow=1] of clips){
    await js(`w.previewMessage({t:'turn.start'});w.previewMessage({t:'preferences',values:{size:.9,anchor:{to:'here',x:${slow===4?.72:.5},y:.5}}});for(let i=0;i<80;i++)w.previewClock.tick(16);true`);
    await js("w.document.querySelector('#chip').style.visibility='hidden';true");
    for(let i=0;i<60;i++){
      const t=i*50/slow;
      while(rows.length&&rows[0][0]<=t){
        let m=rows.shift()[1];
        if(m.advance){await js('for(let i=0;i<'+m.advance/20+';i++)w.previewClock.tick(20);true');continue;}
        if(m.box)m.box=m.box.map(x=>x*awaitDpr);
        await js('w.previewMessage('+JSON.stringify(m)+');true');
      }
      await js('for(let i=0;i<5;i++)w.previewClock.tick('+(10/slow)+');new Promise(ok=>requestAnimationFrame(()=>ok(true)))');
      const image=await wc.capturePage({x:slow===4?130:order[id]==='sleep'?260:200,
        y:order[id]==='sleep'?150:75,width:440,height:320});
      fs.writeFileSync(path.join(out,'frame'+String(i).padStart(2,'0')+'.png'),image.resize({width:440,height:320}).toPNG());
    }
    const ff=args=>{
      const p=spawnSync('ffmpeg',['-loglevel','error','-y',...args],{cwd:out,windowsHide:true});
      if(p.status!==0)throw Error(String(p.stderr||p.error));
    };
    ff(['-framerate','20','-i','frame%02d.png','-an','-pix_fmt','yuv420p',id+'.mp4']);
    ff(['-i',id+'.mp4','-vf',slow===4?'select=not(mod(n\\,5)),scale=320:-1,tile=4x3':
      'select=not(mod(n\\,5)),scale=192:-1,tile=6x2','-frames:v','1',id+'.png']);
    console.log('Rendered',id);
  }
}
run().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
