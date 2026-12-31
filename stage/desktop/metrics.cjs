// Send late frame counts once both pages have drained the turn, or on timeout
// if one renderer crashed. The renderer never sets the outgoing turn or type.
function metrics(app,send) {
  const counts=new Map();
  let ended=-1;
  function flush(turn) {
    const row=counts.get(turn);
    if(!row)return;
    clearTimeout(row.timer);
    counts.delete(turn);
    send('measure',{name:'late_frames',value:(row.pen||0)+(row.model||0)},turn);
    const value=app.getAppMetrics().reduce((sum,m)=>sum+m.memory.workingSetSize,0)/1024;
    send('measure',{name:'memory_mb',value:Math.round(value*10)/10},turn);
  }
  return (name,data)=>{
    if(name==='reset'){
      for(const row of counts.values())clearTimeout(row.timer);
      counts.clear();ended=-1;return;
    }
    const {value,ref,about,turn,layer}=data;
    if(!Number.isFinite(value)||value<0)return;
    if(name==='late'){
      if(turn<=ended&&!counts.has(turn))return;
      ended=Math.max(ended,turn);
      if(!counts.has(turn))counts.set(turn,{timer:setTimeout(()=>flush(turn),500)});
      const row=counts.get(turn);
      row[layer]=value;
      if(row.pen!==undefined&&row.model!==undefined)flush(turn);
    } else if(name==='visible'||(name==='stall'&&value>100)) {
      send('measure',{name,value:Math.round(value*10)/10,about:String(about).slice(0,80),
        ...(Number.isSafeInteger(ref)?{ref}:{})},turn);
    }
  };
}
module.exports={metrics};
