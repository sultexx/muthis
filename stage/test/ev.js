// evaluate a snippet inside the stage: node ev.js scene 'js returning a value' [w h]
const fs=require('fs');const src=fs.readFileSync(__dirname+'/run.js','utf8');const [,,scene,js,W='1241',H='682']=process.argv;
const head=src.slice(0,src.indexOf(" await p.goto(base+'/'")).replace("const [,,out,vw='390',vh='760',dpr='1',steps='[]',hash='',claudeMock='']=process.argv;",`const out='',vw='${W}',vh='${H}',dpr='1',claudeMock='';`);
eval(head+` await p.goto(base+'/#'+scene);await p.waitForFunction('window.stage&&stage.app.scene?.live');await p.waitForTimeout(600);console.log(JSON.stringify(await p.evaluate(js),null,0));await b.close();srv.close();});`);
