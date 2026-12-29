// Coordinates are CSS pixels. The centre travels at most SPEED * dt, including pen-down frames.
export const SPEED = 4200;
const bound = (x, min, max) => Math.max(min, Math.min(max, x));

export function home(w, h, corner, scale) {
  const margin = 62 * scale + 18;
  return [corner.endsWith('left') ? margin : w - margin,
    corner.startsWith('top') ? margin : h - margin - 40];
}

export function beside(box, w, h, scale, cursor, avoid = []) {
  const [l,t,r,b] = box, cx = (l+r)/2, cy = (t+b)/2, pad = 62 * scale + 10;
  const choices = [[r+pad,cy],[l-pad,cy],[cx,t-pad],[cx,b+pad],
    [r+pad,t-pad],[l-pad,t-pad],[r+pad,b+pad],[l-pad,b+pad]];
  const safe = choices.find(([x,y]) => x >= pad && x <= w-pad && y >= pad && y <= h-pad &&
    (!cursor || Math.hypot(x-cursor.x,y-cursor.y)>pad+36) &&
    avoid.every(([a,c,d,f])=>x<=a-pad || x>=d+pad || y<=c-pad || y>=f+pad));
  return safe || [bound(r+pad,pad,w-pad),bound(t-pad,pad,h-pad)];
}

// The outline starts at (0,-54). Choose the outward side of the stroke, then
// solve for the centre. Never chase the contact point with a second spring.
export function contact([tx,ty], [l,t,r,b], scale, radial = false) {
  const dx = (tx - (l+r)/2) / Math.max(10,(r-l)/2);
  const dy = (ty - (t+b)/2) / Math.max(10,(b-t)/2);
  const turn = radial ? Math.atan2(-dx,dy) : (ty < t ? -2.52 : -.62);
  return { x: tx-54*scale*Math.sin(turn), y: ty+54*scale*Math.cos(turn), turn };
}

export class Motion {
  constructor(x,y) {
    Object.assign(this, { x,y,turn:0,vx:0,vy:0,alpha:1 });
  }
  move(goal, dt, calm, contact = false) {
    const dx = goal.x-this.x, dy = goal.y-this.y, d = Math.hypot(dx,dy);
    const angle = (goal.turn || 0)-this.turn;
    if (calm) {
      this.vx = this.vy = 0;
      this.alpha = bound(this.alpha + (d > .01 ? -1 : 1)*dt*12,0,1);
      if (!this.alpha) Object.assign(this, goal);
      this.turn = goal.turn || 0;
      return d < .01 && this.alpha === 1;
    }
    this.alpha = 1;
    const k = contact ? 28 : 17;
    const limit = SPEED*dt;
    if (d <= limit && (contact || (d < .5 && Math.hypot(this.vx,this.vy)<12))) {
      this.x = goal.x; this.y = goal.y;
      this.vx = this.vy = 0;
      this.turn = goal.turn || 0;
      return true;
    }
    // Exact integration of a damped spring in each axis, limited as a vector.
    const sin = Math.sin(k*dt), cos = Math.cos(k*dt), damping = Math.exp(-k*dt);
    const step = (delta, v) => delta - damping*(delta*cos + (delta-v/k)*sin);
    let sx = step(dx,this.vx), sy = step(dy,this.vy);
    const f = Math.min(1,limit/(Math.hypot(sx,sy)||1));
    const velocity = (delta,v) => damping*(v*cos + (2*k*delta-v)*sin);
    const vx = velocity(dx,this.vx), vy = velocity(dy,this.vy);
    const vf = Math.min(1,SPEED/(Math.hypot(vx,vy)||1));
    sx *= f; sy *= f;
    this.vx = vx*vf; this.vy = vy*vf;
    this.x += sx; this.y += sy;
    this.turn += Math.atan2(Math.sin(angle),Math.cos(angle))*(1-damping);
    return false;
  }
}
