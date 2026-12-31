// The core supplies all evidence. Never infer a provider, domain, filename, success or duration.
const kinds = new Map([
  ['search',['search','يبحث','ما قدرت أبحث']],
  ['open_page',['open','يفتح الصفحة','ما قدرت أفتح الصفحة']],
  ['run_code',['run','يشغّل الكود','ما قدرت أشغّل الكود']],
  ['read_file',['read','يقرأ الملف','ما قدرت أقرأ الملف']],
  ['ask_document',['read','يراجع المستند','ما قدرت أراجع المستند']],
  ['look',['look','يلتقط صورة للشاشة','ما قدرت أصوّر الشاشة']],
  ['build',['build','يحمّل المجسّم','ما قدرت أحمّل المجسّم']]
]);
export const form = name => kinds.get(name)?.[0] || 'idle';
const reasons = new Map([
  ['not running','Docker مو شغّال'],['missing','الملف غير موجود'],['refused','انرفض الطلب'],
  ['timeout','انتهت مهلة الانتظار'],['too_big','الملف كبير جدًا'],['unsupported','النوع غير مدعوم'],
  ['no_text','ما فيه نص مقروء'],['no_credit','الرصيد غير كافٍ'],['HTTP 403','الموقع منع الوصول']
]);
export function failure(reason){
  if (/^HTTP \d{3}$/.test(reason))return reasons.get(reason)||'ردّ الخدمة '+reason;
  return reasons.get(reason)||'تعذّر التنفيذ';
}
function proof({name,state,detail,ms}) {
  const kind=kinds.get(name);
  if (state==='failed') {
    for (const [suffix,line] of reasons)
      if (detail===suffix || detail?.endsWith(' '+suffix)) return line;
    return kind?.[2] || 'ما اشتغلت أداة '+name;
  }
  if (!kind) return name;
  const time = state==='finished' && Number.isFinite(ms) && ms>=0 ? ms/1000+' ث' : '';
  const text = state==='finished' && name==='run_code'
    ? detail?.replace(/\bexit (-?\d+)\s*$/,(_,code)=>Number(code)?'اشتغل ووقف بخطأ':'اشتغل بدون أخطاء') : detail;
  const fallback = state==='started' ? kind[1] : name==='look'?'صورة جديدة للشاشة':'انتهت الأداة';
  return [text || fallback,time].filter(Boolean).join(' · ');
}
export class Tools {
  items=new Map();
  ended=new Set();
  clear() { this.items.clear(); this.ended.clear(); }
  receive(m,now) {
    const old=this.items.get(m.id);
    if (this.ended.has(m.id) || (old && old.name!==m.name)) return;
    const until=old?.until ?? now+600;
    const done=m.state!=='started';
    if (done) this.ended.add(m.id);
    const error=m.state==='finished' && m.name==='run_code' && Number(/\bexit (-?\d+)\s*$/.exec(m.detail)?.[1]);
    this.items.set(m.id,{id:m.id,name:m.name,state:error?'error':m.state,line:proof(m),until,
      back:done?Math.max(until,now):Infinity, end:done?Math.max(until,now)+1900:Infinity});
  }
  at(now) {
    const result=[];
    for (const [id,m] of this.items) {
      if (now>=m.end) { this.items.delete(id); continue; }
      const shape = now<m.back ? form(m.name) : m.state==='failed' && now<m.back+1450 ? 'trouble' : 'idle';
      result.push({...m,shape});
    }
    return result;
  }
}
