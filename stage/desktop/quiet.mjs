import { stage, preview } from './preview.mjs';
import { Drop } from '../study/drop.js';
const $ = id => document.getElementById(id);
if (preview) document.querySelector('header').style.webkitAppRegion='no-drag';
const logo = new Drop($('logo')).set('listening');
for (let i=0;i<25;i++) logo.step(.03);
const services={mic:'الميكروفون',voice:'الصوت',model:'النموذج',search:'البحث',docker:'Docker',documents:'المستندات'};
const titles={welcome:'تعرّف على مطحس',settings:'الإعدادات',status:'حالة الخدمات'};
const steps=[
  ['اضغط واستمر','خلّ سؤالك قدامك واضغط باستمرار على F9.'],
  ['اسأل بصوتك','وأنت ضاغط، قل سؤالك. ارفع إصبعك إذا خلصت.'],
  ['قاطع الشرح متى ما بغيت','اضغط F9 مرة ثانية عشان توقف الشرح وتبدأ سؤال جديد.']
];
let page,step=0;
function lesson() {
  $('count').textContent=(step+1)+' من 3';
  document.querySelector('h2').textContent=steps[step][0];
  document.querySelector('#welcome p').textContent=steps[step][1];
  $('next').textContent=step===2?'تم':'التالي';
}
$('next').onclick=()=>{
  if (step===2) stage.action('done');
  else { step++; lesson(); }
};
$('close').onclick=()=>stage.action('close');
addEventListener('keydown',e=>{ if(e.key==='Escape') stage.action('close'); });
function readValue(field) { return field.type==='range'?Number(field.value):field.value; }
function update(field) {
  const output=document.querySelector('output[for="'+field.id+'"]');
  if (output) output.textContent=field.id==='size'?Math.round(100*field.value/.72)+'%':Number(field.value).toFixed(2)+'×';
}
for (const field of document.querySelectorAll('input,select')) {
  field.oninput=()=>update(field);
  field.onchange=()=>stage.action('setting',{key:field.id,value:readValue(field)});
}
function status(checks) {
  $('services').replaceChildren();
  for (const [key,label] of Object.entries(services)) {
    const check=checks[key];
    const row=document.createElement('article'), block=document.createElement('div');
    const name=document.createElement('b'), when=document.createElement('time'), hint=document.createElement('small');
    name.textContent=label;
    if (check) {
      row.dataset.ok=check.ok;
      when.textContent=(check.ok?'جاهز · ':'تعذّر · ')+new Date(check.checked_ms).toLocaleString('ar-SA',
        {month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'});
      hint.textContent=check.hint;
      hint.title=check.hint;
    } else {
      when.textContent='ما انفحص';
      hint.textContent='انتظر الفحص من النواة.';
    }
    block.append(name,when,hint);
    row.append(document.createElement('i'),block);
    $('services').append(row);
  }
}
stage.receive(m=>{
  if (m.t!=='window') return;
  if (page!==m.page) {
    page=m.page;
    for (const id of Object.keys(titles)) $(id).hidden=id!==page;
    document.querySelector('h1').textContent=document.title=titles[page];
    step=0;
    lesson();
  }
  if (page==='settings') {
    for (const field of document.querySelectorAll('input,select')) {
      field.value=m.values[field.id];
      update(field);
    }
    $('pending').textContent=preview?'تجربة داخل الاستوديو فقط.':'سرعة الرسم للريشة فقط. تفضيل طول الرد محفوظ على جهازك.';
  }
  if (page==='status') { $('demo').hidden=!m.demo; status(m.checks); }
});
