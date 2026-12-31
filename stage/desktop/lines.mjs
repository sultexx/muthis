import {T} from '../kit.js';
// Views into one transferred array, in authoring order. No tracing, copying
// or welding of vertices on the rendering thread.
export function installLines(parts,bytes) {
  const {buffer,byteOffset}=bytes;
  let cursor=new DataView(buffer,byteOffset).getUint32(0,true);
  const table=JSON.parse(new TextDecoder().decode(bytes.subarray(4,cursor)));
  const take=(length,Type=Float32Array)=>{
    const view=new Type(buffer,byteOffset+cursor,length);
    cursor+=Math.ceil(view.byteLength/4)*4;
    return view;
  };
  for(const [key,{len,meshes}] of Object.entries(table)){
    const group=parts[key];let index=0;
    delete group.extent;
    group.strokeLength=len;
    group.traverse(o=>{
      if(!o.isMesh||o.userData.skip)return;
      const [vertices,edges,n,size,width]=meshes[index++];
      const g=o.geometry;
      if(vertices!==g.attributes.position.count)throw Error('Rebuild line data for '+key);
      const line=new T.BufferGeometry().setAttribute('position',new T.BufferAttribute(take(edges),3));
      const a=take(3*n),b=take(3*n),e=take(4*n);
      let hull=g;
      if(size){
        hull=new T.BufferGeometry();
        for(const name of ['position','normal'])hull.setAttribute(name,g.attributes[name]);
        hull.setIndex(new T.BufferAttribute(take(size,width===4?Uint32Array:Uint16Array),1));
      }
      o.strokes={a,b,e,line,hull};
    });
    if(index!==meshes.length)throw Error('Line count for '+key);
  }
  if(cursor!==bytes.byteLength)throw Error('Invalid line data');
}
