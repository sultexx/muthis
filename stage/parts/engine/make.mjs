// Use the actual section profiles and the linkage dimensions of the original
// scene. Reduce circumferential tessellation for the portable indexed asset.
import {Assembly,fact,T,pi} from '../make.mjs';
import {buildEngine,CRANK,ROD,MM} from '../../engine.js';
const model=buildEngine({...T,
  LatheGeometry:class extends T.LatheGeometry {
    constructor(p,n,...rest){super(p,rest.length?18:24,...rest);}
  },
  ExtrudeGeometry:class extends T.ExtrudeGeometry {
    constructor(shape,opts){super(shape,{...opts,bevelSegments:1,curveSegments:9});}
  },
  CylinderGeometry:class extends T.CylinderGeometry {
    constructor(r,s,h,n,...rest){super(r,s,h,Math.min(n,24),...rest);}
  },
  TubeGeometry:class extends T.TubeGeometry {
    constructor(c,n,r,k,closed){super(c,n>120?88:Math.min(n,26),r,Math.min(10,k),closed);}
  }
},{cornerSteps:1});
model.pose(0,0);
model.root.updateMatrixWorld(true);
const a=new Assembly(import.meta.url,{
  ar:'محرك رباعي الأشواط',aliases:['محرك احتراق','مكبس','محرك بنزين','Otto','engine','four stroke'],
  projection:[-40,MM*(ROD-CRANK),40,MM*(ROD+CRANK)],section:['cover','web'],
  drawing:'Portable edition of the original stage/engine.js teaching section, using its specified 80 mm bore and 68 mm stroke. Separate front barrel and crank web. Gaps widened at the section for axial withdrawal. No manufacturer CAD.',
  headline:'Ø 80 mm    ·    68 mm    ·    342 cm³',detail:'دورة واحدة لأربعة أشواط مقابل دورتين لعمود المرفق',
  views:{auto:[.21,.14],front:[0,0],side:[pi/2,0],apart:[.62,.41]},
  demo:{period:3.9,text:'سحب ثم ضغط ثم احتراق وتمدد ثم عادم',cycle:['سحب','ضغط','احتراق وتمدد','عادم']},
  labels:[{id:'valveIn',text:'صمام الدخول',anchor:[-18.4,227,0],place:'left',tone:'#0f9c92'},
    {id:'plug',text:'شمعة الاحتراق',anchor:[0,245,4],place:'right',tone:'#f2380a'}],
  facts:[fact('https://github.com/sultexx/muthis/blob/stage-3/stage/engine.js#L5','CRANK, ROD, MM','Original 40 mm radius, 34 mm crank throw, 126.4 mm rod. Displacement = pi × 40² × 68 / 1000 cm³.'),
    fact('https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/internal-combustion-engine-otto-cycle/','Mechanical operation','Intake, compression, power and exhaust over two revolutions.')],
  joints:[{from:'crank',to:'web',ratio:1},{from:'crank',to:'flywheel',ratio:1},
    {from:'crank',to:'camIn',ratio:.5},{from:'camIn',to:'camOut',ratio:-1}]
});
const keys={paint:'teal',alu:'chrome',cast:'steel',steel:'chrome',brass:'brass',dark:'iron',cut:'red',
  liner:'iron',turned:'steel',forged:'iron',copper:'copper',white:'white',stone:'white',oil:'orange',inPort:'sky',outPort:'enamel'};
const vec=p=>p.map(n=>n*MM);
const first=[0,.38],second=[.38,.7],last=[.7,1];
function part(id,source,material,offset,opts={},filter=()=>true,scale=[1,1,1],shift=[0,0,0]){
  const group=model.parts[source],{ar,note}=group.info;
  const b=a.part(id,ar,note,material,vec(offset),{interval:first,...opts});
  for (const [i,root] of group.children.entries()){
    if(root.name==='nameplate')continue;
    root.traverse(o=>{
      if(!o.isMesh||!filter(i,o))return;
      let g=new T.BufferGeometry().copy(o.geometry).applyMatrix4(o.matrixWorld);
      if(g.index)g=g.toNonIndexed();
      g.scale(...vec(scale));g.translate(...vec(shift));
      const push=(m,surf)=>b.add(keys[m.name.split('_')[0]]||'black',surf);
      if(!Array.isArray(o.material))push(o.material,g);
      else for(const {start,count,materialIndex} of g.groups){
        const h=new T.BufferGeometry();
        for(const attr of ['position','normal'])h.setAttribute(attr,
          new T.Float32BufferAttribute(g.attributes[attr].array.slice(3*start,3*(start+count)),3));
        push(o.material[materialIndex],h);
      }
    });
  }
  return b;
}
const all=()=>true,one=[1,1,1],link={direction:-1,lengths:vec([CRANK,ROD])};
part('stand','stand','Stone and brass',[0,-1.4,0],{},all,one,[0,-.07,0]);
part('case','case','Painted aluminium and brass',[0,0,-2.7],{density:.12},all,[1,.998,1]);
const crank=part('crank','crank','Forged steel',[0,0,0],{ratio:-1},i=>i===1);
crank.tube('steel',0,CRANK*MM,-13.2,10.28,25.7,0,.4);
crank.tube('steel',0,0,-34,11.5,14,0,.3);
part('web','crank','Forged steel',[0,0,5.1],{ratio:-1,ar:'خدّ المرفق الأمامي',note:'يوازن دوران عمود المرفق ويحمل عنق التوصيل.'},i=>[0,2,3,5,6].includes(i));
part('flywheel','crank','Steel',[0,0,-5.65],{ratio:-1,ar:'الحدّافة',note:'تخزّن طاقة دورانية بين أشواط القدرة.'},i=>i>=8);
const rod=part('rod','rod','Forged steel, bronze',[0,0,2.58],{interval:last,pivot:vec([0,CRANK,0]),link:{...link,end:'pin'}},all,[1,.996,1],[0,.004*CRANK,0]);
rod.tube('chrome',0,(CRANK+ROD)*MM,-14,6.71,28,0,.36);
part('piston','piston','Aluminium and steel rings',[0,3.8,0],{interval:second,link:{...link,end:'slider'}},i=>i<4,[.984,1,.984]);
part('cylinder','cylinder','Cast aluminium, honed steel',[0,0,-3.28],{density:.12},all,[1.016,.98,1.016],[0,.046,-.012]);
part('cover','cylinder','Cast aluminium, honed steel',[0,0,5.1],{ar:'نصف الأسطوانة الأمامي',note:'يكشف رفعه المكبس ومجرى حركته.',density:.1},all,[1.016,.98,-1.016],[0,.046,.012]);
part('head','head','Cast aluminium',[0,0,-3.35],{},all,one,[0,.03,-.46]);
for(const [s,id] of [[-1,'intake'],[1,'exhaust']]){
  const b=part(id,id,s<0?'Painted aluminium':'Copper alloy',[s*1.7,0,0],{},all,one,[s*.34,0,-.46]);
  b.add((s<0?'teal':'copper'),
    new T.CylinderGeometry(7.2,7.2,14.98,24).rotateZ(pi/2),s*67.7,208,-18.4);
}
for(const [s,id,peak] of [[-1,'valveIn',pi/4],[1,'valveOut',7*pi/4]]){
  part(id,id,'Steel valve, bronze spring',[0,0,2.38],{lift:[peak,.26*MM]},all,[.81,.994,.81],[s*.46*.19,0,0]);
}
for(const [s,id] of [[-1,'camIn'],[1,'camOut']]){
  part(id,id,'Steel and brass',[s*1.24,1.6,0],{ratio:s*.5,ar:s<0?'كامة الدخول':'كامة العادم',
    pivot:vec([s*.46,7.035,0]),interval:second},all,[.897,1,1],[s*.46*.103,.115,0]);
}
part('plug','plug','Ceramic and plated steel',[0,0,3.68],{pulse:[0,.05]},all,one,[0,.09,0]);
part('belt','belt','Reinforced rubber',[0,0,-8.26],{},all,[1.23,1.055,1],[.05,-.095,-.81]);
await a.save();
