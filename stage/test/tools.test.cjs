const { test } = require('node:test');
const assert = require('node:assert/strict');
const { Tools, form } = require('../desktop/tools.mjs');
test('all core tools, a model load and unknown names have their own forms',()=>{
  const names = ['search','open_page','run_code','read_file','ask_document','look','build','unknown','constructor'];
  assert.deepEqual(names.map(form),['search','open','run','read','read','look','build','idle','idle']);
});
test('short calls, two slots, and no premature or invented evidence',()=>{
  const tools=new Tools();
  const m={id:2,name:'search',state:'started'};
  tools.receive(m,0);
  tools.receive({...m,id:3,name:'open_page'},20);
  assert.equal(tools.at(25).length,2);
  assert.doesNotMatch(tools.at(25)[0].line,/Tavily|\d/);
  tools.receive({...m,state:'finished',detail:'Tavily · example.org',ms:80},80);
  assert.equal(tools.at(599)[0].shape,'search');
  assert.match(tools.at(600)[0].line,/example.org.*0\.08/);
  assert.equal(tools.at(610)[0].shape,'idle');
  assert.deepEqual(tools.at(4000).map(x=>x.shape),['open']);
  tools.clear();
  assert.deepEqual(tools.at(5000),[]);
});
test('a failed tool never renders results, even on a stray finish or a snapshot',()=>{
  for (const name of ['run_code','search','open_page','read_file','ask_document','look','other']) {
    const tools=new Tools();
    const msg={id:1,name,state:'failed',detail:'result.example.org · exit 0',ms:15};
    tools.receive(msg,0);
    tools.receive({...msg,state:'finished'},1);
    for (const t of [1,601,1200]) {
      const [tool]=tools.at(t);
      assert.equal(tool.state,'failed');
      assert.doesNotMatch(tool.line,/result|exit|0\.015/);
      assert.match(tool.line,/[\u0600-\u06ff]/);
      if (t===601) assert.equal(tool.shape,'trouble');
    }
  }
});
