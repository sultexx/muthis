// The old search lesson has simulated results. It belongs exclusively to the studio.
import { Search } from '../scene-search.js';
import { STYLES, PAPER } from '../styles.js';
import { T, metal } from '../kit.js';

export class Calculation extends Search {
  constructor(app) {
    super(app);
    this.store.schema.style={one:STYLES};
    this.store.first.style='ink';
  }
  get s() { return this.store.s; }
  enter() {
    super.enter();
    const plate=this.root.children[0];
    this.faces={
      ink:plate.material,
      plan:[new T.MeshBasicMaterial({color:0x114a83,map:plate.material[0].map,toneMapped:false}),plate.material[1]],
      real:[metal(0xe4ecea,.48),metal(0x719295,.24)],
      xray:[new T.MeshBasicMaterial({color:0x5fd0c4,transparent:true,opacity:.16,depthWrite:false}),
        new T.MeshBasicMaterial({color:0x9de9ec,wireframe:true,transparent:true,opacity:.35})]
    };
    plate.info={ar:'لوحة الحساب'};
    plate.name='sum';
    this.parts={sum:plate};
    this.sync();
  }
  aim(time=.45,jump=false) {
    const { R,space }=this.app;
    const flat=PAPER[this.s.style];
    const g={x:0,y:0,z:0,yaw:flat?0:-.16,pitch:flat?Math.PI/2:1.15,fov:flat?8:23,
      scale:Math.min(R.w/11.4,R.h/5.7),cx:R.x+R.w/2,cy:R.y+R.h/2+28};
    if (jump) space.rig.jump(g);
    else space.rig.to(g,time);
  }
  sync() {
    const {ink}=this.app;
    const style=this.s.style;
    this.root.children[0].material=this.faces[style];
    this.write(this.s.ms);
    for (const item of ink.of('s')) {
      if (style==='plan' || style==='xray') item.color=item.color==='#f2380a'?'#82efde':'#ffffff';
    }
    this.aim();
  }
  hit(x,y) { return this.app.space.hit(x,y,this.root)?.part.name; }
}
