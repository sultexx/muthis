// The core and stage share a single machine. Acquire before spawning a workload.
const {createServer}=require('node:net');
const {setTimeout:pause}=require('node:timers/promises');
async function acquire() {
  for (;;) {
    const server=createServer(c=>c.destroy());
    const taken=await new Promise((resolve,reject)=>{
      server.once('error',e=>e.code==='EADDRINUSE'?resolve(true):reject(e));
      server.listen(47613,'127.0.0.1',()=>resolve(false));
    });
    if (!taken) return ()=>new Promise(resolve=>server.close(resolve));
    console.log('Waiting for the laptop lease');
    await pause(5000);
  }
}
module.exports=acquire;
if(require.main===module) (async()=>{
  const release=await acquire();
  try {
    const [cmd,...args]=process.argv.slice(2);
    const p=require('node:child_process').spawn(cmd,args,{stdio:'inherit',windowsHide:true});
    const timeout=setTimeout(()=>p.kill(),1199000);
    process.exitCode=await new Promise((resolve,reject)=>{
      p.on('error',reject);p.on('exit',c=>resolve(c??1));
    }).finally(()=>clearTimeout(timeout));
  } finally {await release();}
})();
