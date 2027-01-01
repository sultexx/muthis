const { app } = require('electron');
const { Session, endpoint } = require('./session.cjs');
const { localOnly, overlay, studio } = require('./window.cjs');
const { quiet } = require('./quiet.cjs');
const url = process.env.MUTHIS_STAGE_URL;
delete process.env.MUTHIS_STAGE_URL;
const feed = process.env.MUTHIS_STAGE_FEED;
delete process.env.MUTHIS_STAGE_FEED;
const demo = process.argv.includes('--demo');

app.on('window-all-closed', () => {});
async function run() {
  await app.whenReady();
  localOnly();
  if (process.argv.includes('--studio')) {
    const win = await studio();
    win.once('closed', () => app.quit());
    return;
  }
  if (!endpoint(url) && !endpoint(feed)) throw new Error();
  let link, socket, retry, stopping=false;
  const parts=await require('./window.cjs').catalog();
  const measures=require('./metrics.cjs').metrics(app,(...args)=>link?.send(...args));
  const display = await overlay((...args)=>link?.report(...args),(type,data)=>{
    if(type==='result.close'||type==='build.state')link?.send(type,data);
    else if(type==='saved'){parts.unshift(data);link?.saved(data);}
    else if(type==='anchor')windows.receive({t:'anchor',value:data});
    else measures(type,data);
  });
  display.win.on('closed', () => app.quit());
  const windows=quiet({draw:display.draw,send:(t,fields)=>link?.send(t,fields),demo});
  function offline() {
    measures('reset');
    link=null;
    display.draw({t:'offline'});
    windows.receive({t:'offline'});
  }
  // A server consumes its URL on admission. Retry startup races only. After an
  // open, wait for a fresh URL on the launcher's private loopback connection.
  function connect(address,delay=300) {
    if (stopping || !endpoint(address)) return;
    clearTimeout(retry);
    const old=socket;
    const ws=socket=new WebSocket(address);
    if (old) { old.close(); offline(); }
    let opened=false;
    ws.onopen=()=>{
      if (socket!==ws || stopping) return;
      opened=true;
      link=new Session(raw=>{if (ws.readyState===WebSocket.OPEN) ws.send(raw);},
        m=>{
          if(['health','setting','body'].includes(m.t))windows.receive(m);
          if(!['health','setting'].includes(m.t))display.draw(m);
        },windows.values,parts);
      link.start();
    };
    ws.onmessage=e=>{if (socket===ws && !stopping) link?.read(e.data);};
    ws.onerror=()=>{}; // close owns cleanup, no URL in diagnostics
    ws.onclose=()=>{
      if (socket!==ws || stopping) return;
      socket=null;
      offline();
      if (!input) retry=setTimeout(()=>app.quit(),5000);
      else if (!opened) retry=setTimeout(()=>connect(address,Math.min(15000,delay*2)),delay);
    };
  }
  const input=endpoint(feed) ? new WebSocket(feed) : null;
  if (input) {
    input.onmessage=e=>{ if (typeof e.data==='string' && e.data.length<320) connect(e.data); };
    input.onerror=()=>{};
  }
  app.once('before-quit',()=>{
    stopping=true;
    clearTimeout(retry);
    input?.close();
    socket?.close();
  });
  connect(url);
  if(!process.argv[1]?.endsWith('endure.cjs'))await windows.first();
}
run().catch(()=>{
  console.error('Stage could not start. Check the local launcher.');
  app.exit(1);
});
