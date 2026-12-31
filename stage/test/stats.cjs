const round=x=>Math.round(x*10)/10;
function stats(xs) {
  const a=xs.filter(Number.isFinite).sort((a,b)=>a-b);
  const at=p=>a.length?round(a[Math.ceil(a.length*p)-1]):null;
  return {n:a.length,median:at(.5),p95:at(.95),p99:at(.99),max:at(1),late:a.filter(t=>t>33).length};
}
function sample({times,programs,bytes,maxBatch}) {
  const gaps=times.map((t,i)=>t-(times[i-1]||0));
  return {first:round(times[0]),...stats(gaps),programs,bytes,maxBatch,gaps:gaps.map(round)};
}
function memory(app) {
  const processes=app.getAppMetrics();
  return {mb:round(processes.reduce((n,p)=>n+p.memory.workingSetSize,0)/1024),processes:processes.length};
}
module.exports={stats,sample,memory};
