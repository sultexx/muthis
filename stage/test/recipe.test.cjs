const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {Session}=require('../desktop/session.cjs');
const rows=fs.readFileSync(path.join(__dirname,'../../examples/walk/walk.jsonl'),'utf8').trim().split(/\r?\n/).map(JSON.parse);
const lines=rows.filter(m=>m.t==='build.line').map(m=>m.line);
test('all walk messages reach draw in file order with monotonically numbered turns',()=>{
  const drawn=[],s=new Session(()=>{},m=>drawn.push(m.seq));
  let turn=0;
  for(const m of rows){
    if(m.t==='turn.start')turn++;
    s.read(JSON.stringify({...m,turn}));
  }
  assert.deepEqual(drawn,rows.map(m=>m.seq));
});
test('build the jet, reject unsafe or costly lines without changing the named skins or losing the next part',async()=>{
  const {Recipe}=await import('../parts/recipe.mjs');
  const recipe=new Recipe('model_test');
  recipe.add(lines[0]);
  const first=JSON.parse(lines[1]);
  for(const bad of ['not JSON',...[
    {...first,part:'../bad'},{...first,ar:'<a onclick>'},{...first,part:'constructor'},
    {...first,make:[{skin:'body',mat:'dark'}]},
    {...first,make:[{...first.make[0],n:1e8}]},
    {...first,make:[{ball:1,mat:'white',row:{n:200,from:[0,0,0],to:[0,0,1]},both:true}]},
    {...first,make:[{box:[1,2,3],mat:'unknown'}]}
  ].map(m=>JSON.stringify(m))])assert.throws(()=>recipe.add(bad));
  assert.equal(recipe.count,0);
  const t=performance.now();let firstMs;
  for(const line of lines.slice(1)){
    const part=recipe.add(line);assert.ok(part.meshes.length>0);
    firstMs??=performance.now()-t;
  }
  assert.throws(()=>recipe.add(lines[1]));
  const asset=await recipe.finish();
  assert.equal(recipe.count,27);
  assert.equal(asset.meta.parts.length,27);
  assert.equal(asset.recipe.split('\n').length,19);
  assert.ok(asset.bytes.byteLength<=3000000&&recipe.triangles<=150000&&asset.lines.byteLength>0);
  console.log('Worker geometry',recipe.triangles,'triangles, first/all ms',firstMs,performance.now()-t);
});
