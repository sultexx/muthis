// Bounded recipe primitives from the isolated jet proof. No source evaluation,
// filesystem paths, HTML or arbitrary material fields come from a line.
import {parentPort,workerData} from 'node:worker_threads';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';
import {Assembly, colors, T, tau, pi} from './make.mjs';

const MATERIALS = new Set('chrome steel iron dark brass gold copper enamel black white resin blue sky red orange yellow teal violet carbon mint'.split(' '));
const SCALE = 1000 / 30;                       // one metre becomes 33 mm of the model
const rad = degrees => degrees * pi / 180;

function num(v, low = -200, high = 200) {
  if (typeof v !== 'number' || !Number.isFinite(v) || v < low || v > high) throw Error('number outside range');
  return v;
}
function list(v, least, most = 80) {
  if (!Array.isArray(v) || v.length < least || v.length > most) throw Error('list');
  return v;
}
function mesh(points, index) {
  const g = new T.BufferGeometry();
  g.setAttribute('position', new T.Float32BufferAttribute(points, 3));
  g.setIndex(index);
  g.computeVertexNormals();
  return g;
}

// Ellipses [z, radius x, radius y, centre y, centre x] joined along z. `arc` and `z` take a patch of the same skin, such as a window.
function skin(rings, {n = 48, arc = [0, 360], lift = 0, z}) {
  let rows = list(rings, 2).map(r => r.map(v => num(v)));
  if (z) {
    const at = q => {
      const i = Math.max(1, rows.findIndex(r => r[0] >= q)), a = rows[i - 1], b = rows[i], t = (q - a[0]) / (b[0] - a[0]);
      return [0, 1, 2, 3, 4].map(k => (a[k] ?? 0) + ((b[k] ?? 0) - (a[k] ?? 0)) * t);
    };
    const steps = Math.max(2, Math.ceil((z[1] - z[0]) / .25));
    rows = Array.from({length: steps + 1}, (_, i) => at(z[0] + (z[1] - z[0]) * i / steps));
  }
  const whole = arc[1] - arc[0] >= 360, m = whole ? n : Math.max(3, Math.round(n * (arc[1] - arc[0]) / 360));
  const points = [], index = [];
  for (const [q, rx, ry, cy = 0, cx = 0] of rows) for (let j = 0; j <= m; j++) {
    const a = rad(arc[0] + (arc[1] - arc[0]) * j / m);
    points.push(cx + (rx + lift) * Math.cos(a), cy + (ry + lift) * Math.sin(a), q);
  }
  for (let i = 0; i < rows.length - 1; i++) for (let j = 0; j < m; j++) {
    const k = i * (m + 1) + j;
    index.push(k, k + 1, k + m + 1, k + 1, k + m + 2, k + m + 1);
  }
  if (whole) for (const end of [0, rows.length - 1]) {
    const c = points.length / 3, [q, , , cy = 0, cx = 0] = rows[end];
    points.push(cx, cy, q);
    for (let j = 0; j < m; j++) { const k = end * (m + 1) + j; index.push(c, ...(end ? [k, k + 1] : [k + 1, k])); }
  }
  return mesh(points, index);
}

// Aerofoils [x, y, z of the nose, chord, thickness, twist] joined along the span. `up` stands them upright, like a fin.
function foil(sections, {up = false, n = 16} = {}) {
  const points = [], index = [], m = 2 * n, rows = list(sections, 2, 12);
  const half = (t, x) => 5 * t * (.2969 * Math.sqrt(x) - .126 * x - .3516 * x ** 2 + .2843 * x ** 3 - .1036 * x ** 4);
  for (const row of rows) {
    const [x, y, z, chord, thick, twist = 0] = row.map(v => num(v)), a = rad(twist);
    for (let i = 0; i < m; i++) {
      const u = (1 - Math.cos(pi * (i <= n ? i : m - i) / n)) / 2, back = -u * chord;
      const high = (i <= n ? 1 : -1) * half(thick, u) * chord + (up ? 0 : .018 * chord * Math.sin(pi * u));
      const p = high * Math.cos(a) - back * Math.sin(a), q = high * Math.sin(a) + back * Math.cos(a);
      points.push(up ? x + p : x, up ? y : y + p, z + q);
    }
  }
  for (let s = 0; s < rows.length - 1; s++) for (let i = 0; i < m; i++) {
    const a = s * m + i, b = s * m + (i + 1) % m;
    index.push(a, a + m, b, b, a + m, b + m);
  }
  for (const s of [0, rows.length - 1]) for (let i = 1; i < m - 1; i++) {
    const k = s * m;
    index.push(k, ...(s ? [k + i + 1, k + i] : [k + i, k + i + 1]));
  }
  return mesh(points, index);
}

function blades({n, r: [inner, outer], chord: [c0, c1], twist: [t0, t1]}) {
  const one = foil([[inner, 0, c0 / 2, c0, .07, t0], [(inner + outer) / 2, 0, (c0 + c1) / 4, (c0 + c1) / 2, .06, (t0 + t1) / 2],
    [outer, 0, c1 / 2, c1, .05, t1]], {n: 5}).toNonIndexed(), points = [];
  for (let i = 0; i < num(n, 2, 60); i++) points.push(...one.clone().rotateZ(i * tau / n).attributes.position.array);
  return mesh(points, points.flatMap((_, i) => i % 3 ? [] : [i / 3]));
}

const SHAPES = {
  skin: (s, known) => {
    const rings = typeof s.skin === 'string' ? known[s.skin] : s.skin;
    if (s.name) known[s.name] = rings;
    if(!Array.isArray(rings))throw Error('unknown skin');
    if(s.z&&(s.z[0]<rings[0][0]||s.z[1]>rings.at(-1)[0]))throw Error('patch outside skin');
    return skin(rings,s);
  },
  foil: s => foil(s.foil, s),
  blades: s => blades(s.blades),
  lathe: s => new T.LatheGeometry(list(s.lathe, 2).map(([r, z]) => new T.Vector2(num(r, 0), num(z))), 40).rotateX(pi / 2),
  box: s => new T.BoxGeometry(...list(s.box, 3, 3).map(v => num(v, .005))),
  ball: s => new T.SphereGeometry(num(s.ball, .01), 24, 16),
  tube: s => new T.TubeGeometry(new T.CatmullRomCurve3(list(s.tube, 2).map(p => new T.Vector3(...p.map(v => num(v))))), 20, num(s.r, .005), 10)
};

function turnOver(g) {                          // every triangle the other way round
  const index = g.index, points = g.attributes.position.array;
  if (index) for (let i = 0; i < index.count; i += 3) { const k = index.getX(i); index.setX(i, index.getX(i + 1)); index.setX(i + 1, k); }
  else for (let i = 0; i < points.length; i += 9) for (let k = 0; k < 3; k++) [points[i + k], points[i + 3 + k]] = [points[i + 3 + k], points[i + k]];
  g.deleteAttribute('normal');
  g.computeVertexNormals();
  return g;
}
const mirror = g => turnOver(g.scale(-1, 1, 1));
function volume(g) {                            // negative when a closed shape is inside out
  const p = g.attributes.position, at = i => new T.Vector3().fromBufferAttribute(p, g.index ? g.index.getX(i) : i);
  let sum = 0;
  for (let i = 0; i < (g.index ?? p).count; i += 3) sum += at(i).dot(at(i + 1).cross(at(i + 2))) / 6;
  return sum;
}

function shapesOf(line, known, budget, deadline) {
  const out = [];
  for (const s of list(line.make, 1, 24)) {
    validate(s);
    const keys=Object.keys(SHAPES).filter(k=>Object.hasOwn(s,k));
    if(keys.length!==1)throw Error('expected one shape');
    const [kind]=keys;
    if (!kind || !MATERIALS.has(s.mat)) throw Error('shape or material');
    let shape = SHAPES[kind](s, known);
    const repeats=(s.row?.n??1)*(s.both?2:1);
    budget.shapes+=repeats;
    budget.triangles+=repeats*(shape.index?.count??shape.attributes.position.count)/3;
    if(budget.shapes>1024)throw Error('shape limit');
    if(budget.triangles>150000)throw Error('triangle limit');
    if(performance.now()>deadline)throw Error('line time limit');
    if (!s.arc && volume(shape) < 0) shape = turnOver(shape);
    if (s.turn) { const [x, y, z] = s.turn.map(rad); shape.rotateX(x).rotateY(y).rotateZ(z); }
    const row = s.row || {n: 1, from: s.at || [0, 0, 0], to: s.at || [0, 0, 0]};
    for (let i = 0; i < num(row.n, 1, 200); i++) {
      const spot = row.from.map((v, k) => num(v) + (num(row.to[k]) - v) * (row.n > 1 ? i / (row.n - 1) : 0));
      const placed = shape.clone().translate(...spot);
      out.push([s.mat, placed], ...(s.both ? [[s.mat, mirror(placed.clone())]] : []));
    }
  }
  return out;
}


function idOf(s){
  if(typeof s!=='string'||!/^[a-zA-Z][a-zA-Z0-9_]{0,39}$/.test(s)||s in Object.prototype)throw Error('invalid part name');
  return s;
}
function word(v,n=120){
  if(typeof v!=='string'||!v.trim()||v.length>n||/[<>&\x00-\x1f]/.test(v))throw Error('invalid text');
  return v;
}
function vector(a,n=3,limit=200){return list(a,n,n).map(x=>num(x,-limit,limit));}
function count(n,max,min=1){if(!Number.isInteger(n))throw Error('expected integer');return num(n,min,max);}
function validate(s){
  if(!s||typeof s!=='object')throw Error('invalid shape');
  if(s.n!=null)count(s.n,96,3);
  if(s.at)vector(s.at);
  if(s.turn)vector(s.turn,3,360);
  if(s.row){
    count(s.row.n,200);vector(s.row.from);vector(s.row.to);
  }
  if(s.name)idOf(s.name);
  if(s.lift!==undefined)num(s.lift,-2,2);
  if(s.arc){
    const [a,b]=vector(s.arc,2,360);
    if(b<=a||b-a>360)throw Error('invalid arc');
  }
  if(s.z){
    const [a,b]=vector(s.z,2);
    if(b<=a||b-a>80)throw Error('invalid skin interval');
  }
  if(s.skin!==undefined&&typeof s.skin!=='string'){
    let last=-Infinity;
    for(const r of list(s.skin,2)){
      list(r,3,5).forEach(v=>num(v));
      if(r[0]<=last||r[1]<0||r[2]<0)throw Error('invalid skin rings');
      last=r[0];
    }
  }
  if(s.foil)for(const row of list(s.foil,2,12)){
    list(row,5,6).forEach(x=>num(x));num(row[3],.001);num(row[4],.001,1);
  }
  if(s.blades){
    count(s.blades.n,60,2);
    for(const key of ['r','chord','twist'])vector(s.blades[key],2);
  }
  if(s.tube)for(const p of list(s.tube,2))vector(p);
  if(s.lathe)for(const p of list(s.lathe,2))vector(p,2);
}
const big=a=>a.map(x=>x*SCALE);
function header(h){
  const views={auto:[.72,.3],side:[pi/2,0],front:[0,0],apart:[.8,.42]};
  for(const k of Object.keys(views))if(h.views?.[k])views[k]=vector(h.views[k],2,7);
  return {ar:word(h.ar,80),aliases:list(h.aliases??[],0,12).map(v=>word(v,40)),views,
    projection:big(vector(h.projection,4)),section:list(h.section??[],0,64).map(idOf),
    headline:word(h.headline||h.ar),detail:word(h.detail||'شكل تعليمي'),
    labels:list(h.labels??[],0,16).map(l=>({id:idOf(l.id),text:word(l.text,60),anchor:big(vector(l.anchor)),
      place:l.place==='left'?'left':'right',tone:typeof l.tone==='string'&&/^#[a-f0-9]{6}$/i.test(l.tone)?l.tone:'#097e75'})),
    ...(h.demo?{demo:{period:num(h.demo.period,.1,300),text:word(h.demo.text)}}:{}),
    facts:[],source:'recipe.jsonl',drawing:'Illustrative model made from a private recipe.'};
}
export class Recipe {
  known=Object.create(null);
  lines=[];
  shapes=0;
  triangles=0;
  spent=0;
  constructor(id){this.id=idOf(id);}
  get count(){return this.assembly?.bodies.length??0;}
  add(raw){
    if(typeof raw!=='string'||[...raw].length>8000)throw Error('line length');
    let line;
    try{line=JSON.parse(raw);}catch{throw Error('invalid JSON');}
    if(!line||typeof line!=='object')throw Error('expected object');
    if(!this.assembly){
      this.assembly=new Assembly(new URL('file:///models/'+this.id+'/recipe.jsonl'),header(line));
      this.lines.push(JSON.stringify(line));return {meshes:[]};
    }
    if(this.lines.length>60)throw Error('line limit');
    const start=performance.now();
    const a=this.assembly,known=Object.assign(Object.create(null),this.known);
    const sides=[[idOf(line.part),word(line.ar),1]];
    if(line.twin)sides.push([idOf(line.twin.part),word(line.twin.ar),-1]);
    const ids=[...a.meta.parts,...sides.map(([id])=>({id}))].map(p=>p.id);
    if(ids.length>64)throw Error('part limit');
    if(new Set(ids).size!==ids.length)throw Error('duplicate part');
    const [x,y,z]=big(vector(line.away)),note=word(line.note,200);
    const pivot=line.pivot&&big(vector(line.pivot)),density=num(line.see??.2,0,1);
    const ratio=num(line.ratio??0),material=line.stuff?word(line.stuff):'';
    const budget={shapes:0,triangles:0};
    const made=shapesOf(line,known,budget,start+250);
    const shapes=this.shapes+budget.shapes*sides.length,triangles=this.triangles+budget.triangles*sides.length;
    if(shapes>1024||triangles>150000)throw Error('assembly budget');
    const before=this.count,meshes=[];
    try{
      for(const [id,name,side] of sides){
        const body=a.part(id,name,note,material,[side*x,y,z],{density,ratio,
          ...(pivot&&{pivot:[side*pivot[0],pivot[1],pivot[2]]})});
        for(const [mat,shape] of made)body.add(mat,(side<0?mirror(shape.clone()):shape.clone()).scale(SCALE,SCALE,SCALE));
        for(const [mat,list] of body.batches){
          const g=mergeGeometries(list);
          const {position,normal}=g.attributes;
          if(!position.array.every(v=>Number.isFinite(v)&&Math.abs(v)<1e5)||!normal.array.every(Number.isFinite))
            throw Error('invalid geometry');
          meshes.push({position:position.array,normal:normal.array,color:colors[mat][0]});
        }
      }
      if(performance.now()-start>250||this.spent>4000)throw Error('line time limit');
    }catch(e){
      a.bodies.length=a.meta.parts.length=before;throw e;
    }finally{this.spent+=performance.now()-start;}
    this.known=known;this.triangles=triangles;this.shapes=shapes;
    this.lines.push(JSON.stringify(line));
    return {meshes};
  }
  async finish(){
    if(!this.count)throw Error('no accepted parts');
    const m=this.assembly.meta;
    m.labels=m.labels.filter(l=>m.parts.some(p=>p.id===l.id));
    return {...await this.assembly.compile(),recipe:this.lines.join('\n')};
  }
}
if(parentPort&&workerData?.recipe){
  const recipe=new Recipe(workerData.recipe);
  parentPort.on('message',async m=>{
    try{
      if(m.end){
        const asset=await recipe.finish();
        parentPort.postMessage({asset},[asset.bytes.buffer]);return;
      }
      const {meshes}=recipe.add(m.line);
      parentPort.postMessage({count:recipe.count,meshes,ref:m.seq,received:m.received},
        meshes.flatMap(p=>[p.position.buffer,p.normal.buffer]));
    }catch(e){
      const problem=e instanceof TypeError?'invalid shape fields':e.message.slice(0,100);
      parentPort.postMessage({problem,failed:!!m.end,count:recipe.count});
    }
  });
}
