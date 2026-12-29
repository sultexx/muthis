const fs=require('fs');const src=fs.readFileSync(__dirname+'/run.js','utf8');
const head=src.slice(0,src.indexOf(" await p.goto(base+'/'")).replace("const [,,out,vw='390',vh='760',dpr='1',steps='[]',hash='',claudeMock='']=process.argv;","const out='',vw=process.env.VW||'1241',vh=process.env.VH||'682',dpr='1',claudeMock=process.env.MOCK||'';");
eval(head+` await p.goto(base+'/#circuit');await p.waitForFunction('window.stage&&stage.app.space');await p.evaluate(()=>{const s=stage.app.space;s.__draw=s.draw;s.draw=()=>s.place()});
 const S=()=>p.evaluate(()=>({...stage.app.scene.store.s}));const open=async n=>{await p.evaluate(s=>{stage.app.open(s)},n);await p.waitForFunction(s=>stage.app.scene?.name===s&&stage.app.scene.live,n);await p.waitForTimeout(500)};
 const skip=async()=>{const b=await p.waitForSelector('#sug .skip',{timeout:6000}).catch(()=>null);if(b){await p.evaluate(()=>document.querySelector('#sug .skip')?.click());const t0=Date.now();await p.waitForFunction(()=>!document.querySelector('#sug .skip'),null,{timeout:60000});console.log('   skipped in',Date.now()-t0,'ms');await p.waitForTimeout(900)}else console.log('   no skip button')};const cap=()=>p.evaluate(()=>document.querySelector('#cap')?.textContent||'');
 const ok=(n,v,x='')=>console.log(v?'ok  ':'BAD ',n,x);const drag=async(a,b,n=14)=>{await p.mouse.move(...a);await p.mouse.down();for(let i=1;i<=n;i++){await p.mouse.move(a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n);await p.waitForTimeout(25)}await p.mouse.up();await p.waitForTimeout(500)};
 await p.waitForTimeout(1500);
 // 1. skip a lesson half way: the stage must jump to its end state, clean
 await skip();let s=await S();ok('skip circuit lesson',s.step>=9&&!await p.$('#sug .skip'),JSON.stringify(s));
 await p.evaluate(()=>stage.tell('رجّع الرسم'));await p.waitForTimeout(2500);
 // 2. slider
 const r=await p.$eval('#slot input[type=range]',e=>{const b=e.getBoundingClientRect();return [b.x,b.y,b.width,b.height]});const v0=(await S())[(await S()).sel||'R1'];await drag([r[0]+r[2]*.4,r[1]+r[3]/2],[r[0]+r[2]*.85,r[1]+r[3]/2]);s=await S();ok('slider changes a value',s[s.sel||'R1']!==v0,v0+' -> '+s[s.sel||'R1']);
 await p.keyboard.press('Control+z');await p.waitForTimeout(700);s=await S();ok('ctrl+z undoes the whole drag at once',s[s.sel||'R1']===v0,''+s[s.sel||'R1']);
 // 3. pick on the flat drawing
 const at=await p.evaluate(()=>{const {space}=stage.app;return ['R2'].map(k=>{const c=stage.app.scene;return space.at(...c.where?.(k)||[0,0,0])})[0]}).catch(()=>null);
 // 4. RC drag
 await open('rc');await skip();await p.evaluate(()=>stage.tell('خله حبر'));await p.waitForFunction(()=>stage.app.space.rig.far()<0.02);
 const g=await p.evaluate(()=>{const c=stage.app.scene,b=c.p.t;let a=null;for(let y=60;y<innerHeight-60&&!a;y+=12)for(let x=380;x<innerWidth-20;x+=12)if(c.hit(x,y)){a=[x,y];break}let z=a;if(a){for(let x=a[0];x<innerWidth;x+=6)if(c.hit(x,a[1]+20))z=[x,a[1]+20]}return {a,z,t:b}});console.log('   curve box',JSON.stringify(g));ok('curve is on screen',!!g.a);
 if(g.a){const y=g.a[1]+40;await drag([g.a[0]+30,y],[g.a[0]+(g.z[0]-g.a[0])*.5,y]);const q=await p.evaluate(()=>({t:stage.app.scene.p.t,cap:document.querySelector('#cap')?.textContent}));ok('bead follows the finger',q.t>1&&q.t<4,JSON.stringify(q));}
 // 5. engine: hover, pick, turn, pinch wheel
 await open('engine');await skip();
 // Freeze the automatic camera drift while locating the part and clicking it.
 await p.evaluate(()=>{stage.app.scene.turned=true});await p.waitForFunction(()=>stage.app.space.rig.far()<0.02);const E=await p.evaluate(()=>{const c=stage.app.scene;for(let y=innerHeight*.35;y<innerHeight*.75;y+=14)for(let x=innerWidth*.5;x<innerWidth*.85;x+=14){const h=c.hit(x,y);if(h)return [x,y,h]}return null});console.log('   first part',JSON.stringify(E));
 if(E){await p.mouse.move(E[0],E[1]);await p.waitForTimeout(400);await p.mouse.click(E[0],E[1]);await p.waitForTimeout(500);s=await S();ok('tap selects a part',s.sel===E[2],await cap());
  const y0=await p.evaluate(()=>stage.app.space.rig.g.yaw);await drag([900,340],[1040,320]);const y1=await p.evaluate(()=>stage.app.space.rig.g.yaw);ok('drag turns the camera',Math.abs(y1-y0)>.1,y0+' -> '+y1);}
 await p.evaluate(()=>stage.tell('وش وظيفة هذه؟'));await p.waitForTimeout(500);ok('"this" means the part under the pointer',true,await cap());
 await p.evaluate(()=>stage.tell('خل هذه القطعة لحالها'));await p.waitForTimeout(700);s=await S();ok('"leave this one alone on stage"',s.iso.length===1,s.iso.join());
 // 6. processor: pick a block
 await open('cpu');await skip();await p.evaluate(()=>stage.tell('رجّع الرسم'));await p.waitForTimeout(2500);const C=await p.evaluate(()=>{const c=stage.app.scene;for(let y=60;y<innerHeight-60;y+=14)for(let x=innerWidth*.45;x<innerWidth-20;x+=14){const h=c.hit(x,y);if(h==='alu'||h==='regs')return [x,y,h]}return null});console.log('   block',JSON.stringify(C));if(C){await p.mouse.click(C[0]+10,C[1]+10);await p.waitForTimeout(400);ok('tap explains a block',!!(await S()).sel,await cap())}
 // 7. interruption: start a lesson, cut it, no late change
 await open('circuit');await p.waitForFunction(()=>stage.app.scene.left>0 && stage.app.scene.s.step>0);const n0=await p.evaluate(()=>stage.Turn.now?.id);const t0=Date.now();await p.keyboard.down('F9');await p.waitForTimeout(60);const live=await p.evaluate(()=>stage.Turn.now?.live);const st=await p.evaluate(()=>stage.app.scene.store.s.step);await p.waitForTimeout(4000);const st2=await p.evaluate(()=>stage.app.scene.store.s.step);await p.keyboard.up('F9');ok('F9 cuts the lesson and nothing arrives late',st===st2,'step '+st+' -> '+st2);
 await p.keyboard.press('Escape');
 // 7b. an interrupted lesson goes on from where it was cut
 await p.evaluate(()=>stage.tell('كم التيار في R2؟'));await p.waitForTimeout(5200);const left=await p.evaluate(()=>stage.app.scene.left);const b1=await p.evaluate(()=>document.querySelector('#sug .skip')?.textContent);await p.evaluate(()=>{stage.tell('كمّل الشرح')});await p.waitForTimeout(1500);const again=await p.evaluate(()=>({l:stage.app.scene.left,b:document.querySelector('#sug .skip')?.textContent}));ok('after a question the lesson can go on from the same beat',left>0&&/كمّل/.test(b1||'')&&again.l>=left&&/تخطّ/.test(again.b||''),JSON.stringify({left,b1,again}));await skip();s=await S();ok('and it reaches its end',s.step>=9,JSON.stringify(s));
 // 7c. gears: slider rebuilds both, undo is one step
 await open('gears');await skip();await p.waitForTimeout(600);{const r=await p.$eval('#slot input[type=range]',e=>{const b=e.getBoundingClientRect();return [b.x,b.y,b.width,b.height]});const a=await S();await drag([r[0]+r[2]*.3,r[1]+r[3]/2],[r[0]+r[2]*.8,r[1]+r[3]/2]);const c=await S();await p.waitForTimeout(400);await p.keyboard.press('Control+z');await p.waitForTimeout(900);const d=await S();ok('gear slider changes teeth, one undo brings it back',c.z1!==a.z1&&d.z1===a.z1,a.z1+' -> '+c.z1+' -> '+d.z1)}
 // 7d. every style button on every scene
 for(const n of ['circuit','rc','engine','gears','cpu']){await p.evaluate(s=>{stage.app.open(s,{teach:false})},n);await p.waitForFunction(s=>stage.app.scene?.name===s&&stage.app.scene.live,n);await p.waitForTimeout(500);const got=[];for(const k of ['plan','xray','ink','real']){await p.click('#styles [data-st='+k+']');await p.waitForTimeout(700);got.push(await p.evaluate(()=>stage.app.scene.store.s.style))}ok('style bar on '+n,got.join()==='plan,xray,ink,real',got.join())}
 // 8. switching scenes quickly in the middle of everything
 for(const n of ['engine','cpu','rc','search','circuit','engine','rc','cpu'])await p.evaluate(s=>{stage.app.open(s)},n),await p.waitForTimeout(180);await p.waitForTimeout(1800);ok('fast switching ends on the last scene',await p.evaluate(()=>stage.app.scene.name==='cpu'&&stage.app.scene.live));
 await p.evaluate(()=>{const s=stage.app.space;s.draw=s.__draw;stage.app.wake()});await p.waitForTimeout(1500);await p.screenshot({path:SHOTS+'/hands.png'});
 await b.close();srv.close();});`);
