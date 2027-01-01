import {clamp,mix} from '../core.js';

const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
const sideOf=(x,cx)=>x<cx?-1:1;
const smooth=t=>t*t*(3-2*t);
export function overlaps([l,t,r,b],[x,y,u,v],pad=0){
  return l<u+pad&&r>x-pad&&t<v+pad&&b>y-pad;
}
// Try the intended baseline, then adjacent lanes, then a free interval on the screen.
export function freeRect(target,w,h,W,H,avoid,prefer){
  const [l,t,r,b]=target,x=(l+r)/2,y=(t+b)/2;
  const candidates=[prefer,[x,t-14-h/2],[x,b+14+h/2],[r+16+w/2,y],[l-16-w/2,y]];
  const boxes=[target,...avoid];
  function at(cx,cy){
    const a=clamp(cx-w/2,5,W-w-5),c=clamp(cy-h/2,5,H-h-5);
    const rect=[a,c,a+w,c+h];
    if(!boxes.some(other=>overlaps(rect,other,4)))return rect;
  }
  for(const pt of candidates)if(pt){
    const rect=at(...pt);
    if(rect)return rect;
  }
  const rows=[h/2+5,...boxes.flatMap(p=>[p[1]-h/2-5,p[3]+h/2+5])];
  for(const cy of rows.sort((a,b)=>Math.abs(a-y)-Math.abs(b-y))){
    const rect=at(x,cy);
    if(rect)return rect;
    for(const p of boxes){
      const free=at(p[2]+5+w/2,cy)||at(p[0]-5-w/2,cy);
      if(free)return free;
    }
  }
  return [5,5,w+5,h+5];
}

// A T junction need not have an explicit vertex on the longer wire.
export function route(paths,from){
  const ends=paths.flatMap(p=>[p[0],p.at(-1)]);
  const left=paths.map(path=>{
    const pts=[path[0]];
    for(const b of path.slice(1)){
      const a=pts.at(-1),d=distance(a,b);
      if(d<.001)continue;
      const joints=ends.filter(p=>distance(a,p)>.01&&distance(b,p)>.01&&
        distance(a,p)+distance(p,b)-d<.001).sort((p,q)=>distance(a,p)-distance(a,q));
      for(const p of joints)if(distance(pts.at(-1),p)>.01)pts.push(p);
      pts.push(b);
    }
    if(pts.length===1)pts.push(pts[0]);
    return pts;
  });
  const result=[];
  while(left.length){
    let best=Infinity,index,reverse;
    left.forEach((p,i)=>{
      for(const end of [false,true]){
        const d=distance(from,end?p.at(-1):p[0]);
        if(d<best){best=d;index=i;reverse=end;}
      }
    });
    const [p]=left.splice(index,1);
    if(reverse)p.reverse();
    result.push(p);from=p.at(-1);
  }
  return result;
}

export function strokes(ink,{kind,box,note,order,paths,step},innerWidth,innerHeight,from,avoid=[]) {
  const [x, y, r, b] = box, cx = (x + r) / 2, cy = (y + b) / 2;
  const style = { w: 4, halo: '#ffffffef', taper: 0.35 };
  let parts, labelX = cx, labelY = y > 74 ? y - 30 : b + 47;
  if (kind==='trace') {
    const list=route(paths,from);
    const color=['#f2380a','#097e75','#6352ae','#b94910'][((step||1)-1)%4];
    parts=list.map(pts=>ink.stroke(pts,{...style,raw:true,color,joints:true}));
  } else if (kind === 'circle') {
    const rx = Math.max(10, (r - x) * 0.55 + 6), ry = Math.max(9, (b - y) * 0.65 + 5);
    const points = Array.from({ length: 55 }, (_, i) => {
      const angle = i * Math.PI / 26 - 2.1, k = 1 + 0.017 * Math.sin(4 * angle);
      return [cx + rx * k * Math.cos(angle), cy + ry * k * Math.sin(angle)];
    });
    parts = [ink.stroke(points, style)];
  } else if (kind === 'box') {
    const l=x-8, t=y-7, right=r+8, bottom=b+7;
    parts=[ink.stroke([[cx,t],[right,t,1],[right,bottom,1],[l,bottom,1],[l,t,1],[cx+5,t-1]],style)];
  } else if (kind === 'bracket') {
    const side = innerWidth-r>165 || x<165 ? 1 : -1;
    const edge=side>0?r+5:x-5, spine=edge+side*12;
    parts=[ink.stroke([[edge,y-4],[spine,y-4,1],[spine,cy-6],[spine+side*7,cy,1],
      [spine,cy+6],[spine,b+4,1],[edge,b+4]],style)];
    labelX=spine+side*88; labelY=cy+7;
  } else if (kind === 'correct') {
    parts=[ink.stroke([[x-4,y],[r+4,b]],style),ink.stroke([[r+4,y],[x-4,b]],style)];
    labelY=y-11;
  } else if (kind === 'number') {
    const spot=freeRect(box,38,38,innerWidth,innerHeight,avoid,[x>54?x-27:r+27,cy]);
    labelX=spot[0]+19; labelY=spot[1]+27;
    note=String(step??order);
    parts=[ink.stroke(Array.from({length:33},(_,i)=>[labelX+17*Math.cos(i*.2),labelY-8+17*Math.sin(i*.2)]),style)];
  } else if (kind === 'underline') {
    parts = [ink.stroke([[x,b+1],[cx,b+1.5],[r,b+1]], style)];
  } else if (kind === 'point') {
    parts=[ink.stroke([[cx,cy],[cx+.001,cy]],{...style,raw:true,w:9})];
  } else {
    const dir = innerHeight - b > y ? 1 : -1, side = cx > innerWidth / 2 ? -1 : 1;
    const end = dir > 0 ? b : y;
    const distance = Math.min(105, Math.max(30, (dir > 0 ? innerHeight - b : y) - 62));
    labelX = cx + side * 96;
    const start = end + dir * distance;
    parts = ink.arrow([[labelX, start], [cx + side * 34, start - dir * distance * 0.31], [cx, end]], { ...style, head: 17 });
    labelY = start + (dir > 0 ? 33 : -15);
  }
  if (note) {
    const it = ink.text(note, labelX, clamp(labelY, 34, innerHeight - 20),
      { size: kind==='number'?19:23, align: 'mid', color: kind==='correct'?'#097e75':'#12272b' });
    it.size *= Math.min(1, (innerWidth - 36) / Math.max(1, ink.measure(it)));
    const half = ink.measure(it) / 2 + 14;
    if (kind==='bracket') labelX = labelX>r ? r+34+half : x-34-half;
    it.x = clamp(labelX, half, innerWidth - half);
    it.len=ink.measure(it)||1;
    if(kind!=='number'){
      const rect=freeRect([x,y,r,b],2*half,44,innerWidth,innerHeight,avoid,[it.x,it.y-7]);
      it.x=rect[0]+half; it.y=rect[1]+29; it.rect=rect;
      if(kind==='arrow'){
        const sy=clamp(cy,rect[1],rect[3]),sx=clamp(cx,rect[0],rect[2]);
        const ex=clamp(sx,x,r),ey=clamp(sy,y,b);
        parts=ink.arrow([[sx,sy],[(sx+ex)/2+sideOf(sx,ex)*8,(sy+ey)/2-9],[ex,ey]],{...style,head:17});
      }
    }else{
      it.x=labelX;it.y=labelY;
      it.rect=[labelX-19,labelY-27,labelX+19,labelY+11];
    }
    parts.push(it);
  }
  ink.items = []; // marks owns the strokes, keyed by contract id
  for(const p of parts)prepare(p,kind);
  return parts;
}



// Pen distance and time are separate. Integrate a curvature cost over the
// polyline once. Reach zero speed on either side of each sharp vertex.
function prepare(p,kind){
  const len=p.len;
  p.ms=p.kind==='text'?clamp(180+len*2.5,240,1100):
    kind==='circle'?clamp(420+len*.55,450,900):
    kind==='underline'?clamp(244+len*.64,250,400):
    kind==='point'?145:kind==='correct'?clamp(118+len*.38,140,245):
    kind==='trace'?0:clamp(160+len*1.15,190,900);
  if(p.kind==='text')return;
  let t=0;
  const times=p.times=[0], stops=p.stops=[0];
  for(let i=1;i<p.pts.length;i++){
    const [x,y]=p.pts[i],a=p.pts[i-1],b=p.pts[i+1];
    const d=distance([x,y],a);
    const angle=b?Math.abs(Math.atan2((x-a[0])*(b[1]-y)-(y-a[1])*(b[0]-x),
      (x-a[0])*(b[0]-x)+(y-a[1])*(b[1]-y))):0;
    t+=p.joints?Math.max(108,75+d*1.45):d*(1+Math.min(1.8,angle*12/Math.max(.05,d)));
    times.push(t);
    if(p.joints||!b||angle>.58)stops.push(i);
  }
  if(p.joints)p.ms=t;
}
export function progress(p,u){
  if(u>=1)return 1;
  if(u<=0)return 0;
  if(!p.times)return smooth(u);
  const {times,stops,at}=p, t=times.at(-1)*u;
  let j=1;
  while(j<stops.length-1&&times[stops[j]]<t)j++;
  const a=stops[j-1],b=stops[j], span=times[b]-times[a];
  if(!span)return smooth(u);
  const v=times[a]+span*smooth((t-times[a])/span);
  let i=a+1;
  while(i<b&&times[i]<v)i++;
  return mix(at[i-1],at[i],(v-times[i-1])/(times[i]-times[i-1]||1))/p.len;
}
export function lean([x,y],box,u,ms){
  const side=sideOf((box[0]+box[2])/2,x);
  const lift=Math.sin(Math.PI*u)**2;
  return {x:x+side*3*lift,y:y+2*lift,turn:side*Math.min(.18,ms*.0012)*lift};
}
export const flightTime=(a,b)=>clamp(250+distance(a,b)*.18,250,450);
export function arc(a,b,t){
  // Short sine ramps with a cruise in between keep long slides light.
  const k=.2,ramp=x=>(x-k/Math.PI*Math.sin(Math.PI*x/k))/(2*(1-k));
  const v=t<k?ramp(t):t>1-k?1-ramp(1-t):(t-k/2)/(1-k);
  return [mix(a[0],b[0],v),mix(a[1],b[1],v)-Math.min(40,8+distance(a,b)*.075)*Math.sin(v*Math.PI)];
}
