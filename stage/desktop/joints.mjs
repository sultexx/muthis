// All dimensions and pivots are in mm. Positive angular motion is CCW in XY.
export const tau=2*Math.PI;
// A blueprint has a measured viewing plane while an assembly is intact.
export function viewFor(meta,s) {
  if(s.cam!=='auto') return meta.views[s.cam];
  if(s.explode && meta.views.apart && (meta.projection || s.style!=='plan')) return meta.views.apart;
  if(s.style==='plan')return meta.projection?meta.views.front:meta.views.side;
  return meta.views.auto;
}
export function progress(p,t) {
  const [a,b]=p.interval||[0,1];
  return Math.min(1,Math.max(0,(t-a)/(b-a)));
}
// The verified extraction path starts at the indexed pose. Return to it
// while still assembled, including when the user interrupts a partial glide.
export function transition(start,target,angle,t) {
  const home=start===0 && target>0 && angle!==0;
  if (home && t<.26) return {angle:angle*(1-t/.26),e:0};
  const u=home?(t-.26)/.74:t;
  return {angle:0,e:start+(target-start)*u};
}
export function pose(p,angle) {
  const {ratio=0,orbit,link,pulse}=p;
  const theta=angle*ratio;
  let x=0,y=0,rotation=theta,light=0;
  if (orbit) {
    const a=angle*orbit.rate,c=Math.cos(a),s=Math.sin(a);
    const [u,v]=p.pivot;
    x=u*(c-1)-v*s;y=u*s+v*(c-1);
  }
  if (link) {
    const [r,l]=link.lengths;
    const offset=-(link.direction??1)*r*Math.sin(angle),dy=r*(Math.cos(angle)-1);
    if (link.end==='pin') {
      x=offset;y=dy;rotation=Math.asin(offset/l);
    } else y=dy+Math.sqrt(l*l-offset*offset)-l;
  }
  if (p.lift) {
    const [peak,height]=p.lift;
    const phase=angle/2-peak;
    if (Math.cos(phase)>Math.SQRT1_2) y=-height*Math.cos(2*phase)**2;
  }
  if (pulse) {
    const t=(angle/tau%1+1)%1;
    if (t>=pulse[0] && t<pulse[1]) light=Math.sin(Math.PI*(t-pulse[0])/(pulse[1]-pulse[0]));
  }
  return {x,y,rotation,light};
}
