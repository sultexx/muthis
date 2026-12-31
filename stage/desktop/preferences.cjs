const defaults = { mood:'natural',corner:'bottom-right',size:.72,pace:1,voice:1,answers:'short' };
const services = ['mic','voice','model','search','docker','documents'];
function setting({key,value}) {
  if(key==='anchor')return value&&['left','right','top','bottom','home','away','here'].includes(value.to)&&
    [value.x,value.y].every(n=>Number.isFinite(n)&&n>=0&&n<=1);
  if(key==='mood')return ['natural','quiet','playful'].includes(value);
  if (key==='corner') return ['top-left','top-right','bottom-left','bottom-right'].includes(value);
  if (key==='answers') return ['short','full'].includes(value);
  if (!Number.isFinite(value)) return false;
  return key==='size' ? value>=.5 && value<=1.2 : key==='voice' ? value>=.7 && value<=1.2 : key==='pace' && value>=.5 && value<=2;
}
function health(m) {
  return services.includes(m.service) && typeof m.ok==='boolean' && Number.isSafeInteger(m.checked_ms)
    && m.checked_ms>0 && m.checked_ms<=Date.now()+60000 && typeof m.hint==='string'
    && [...m.hint].length<=120 && !/[\r\n]/.test(m.hint);
}
function settings(stored={}) {
  const values={...defaults};
  for (const [key,value] of Object.entries(stored || {})) if (setting({key,value})) values[key]=value;
  return values;
}
module.exports={settings,setting,health,services};
