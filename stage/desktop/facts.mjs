import { BLOCK } from '../cpu.js';
const circuit={
  Vs:['مصدر الجهد','يعطي الدائرة 12 فولت.'],
  R1:['المقاومة الأولى','تمرر تيار المصدر إلى العقدة A.'],
  R2:['المقاومة الثانية','تربط العقدة A بالأرضي.'],
  R3:['المقاومة الثالثة','تربط العقدة A بالعقدة B.'],
  R4:['المقاومة الرابعة','تربط العقدة B بالأرضي.']
};
export const rc={
  curve:['منحنى الشحن','يبيّن ارتفاع الجهد مع الزمن.'],
  scope:['راسم الإشارة','يعرض فرق الجهد على المكثف.'],
  board:['اللوحة','تربط مكونات الدائرة.'],
  C:['المكثّف','يخزن الشحنة.'],R:['المقاومة','تحد من تيار الشحن.'],
  adjustR:['ضبط المقاومة','يغيّر قيمة المقاومة.'],adjustC:['ضبط السعة','يغيّر سعة المكثف.'],
  terminal:['طرف التوصيل','يوصل الدائرة بالمصدر.'],roll:['لفائف المكثّف','تفصل طبقة عازلة بين لوحين موصلين.']
};
export function factsFor(scene) {
  const lines=[];
  let left=2000;
  function line(text) {
    if (!text || lines.length===20 || text.length>160 || text.length+1>left) return;
    lines.push(text);
    left-=text.length+1;
  }
  const values=scene.describe().facts.split('. Notes:')[0];
  let row='';
  for (const phrase of values.split(/, |\n/)) {
    if (row && row.length+phrase.length+2>160) { line(row);row=''; }
    row+=(row?', ':'')+phrase;
  }
  line(row);
  const parts=scene.name==='circuit'?circuit:scene.name==='cpu'?BLOCK:scene.name==='rc'?rc:scene.parts;
  for (const [id,part] of Object.entries(parts||{})) {
    const {ar,note}=part.info||part;
    const value=scene.name==='circuit' && id!=='Vs' ? scene.s[id]+' Ω · ' : '';
    line(id+' · '+(ar||part[0])+' · '+value+(note||part[1]));
  }
  return lines;
}
