// The Recruitment tab's Remove all / Keep all (a Discord suggestion, 2026-12-03).
const assert=require('assert'),fs=require('fs'),vm=require('vm'),path=require('path');
const root=path.join(__dirname,'..');
const en=JSON.parse(fs.readFileSync(path.join(root,'web/i18n/en.json'),'utf8'));
let asked=[],answer=true,renders=0;
const c={state:{ed:{}},confirm:m=>{asked.push(m);return answer;},
  tt:(id,p={})=>String(en[id]||id).replace(/\{(\w+)\}/g,(_,k)=>p[k]??k)};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(root,'web/js/edrecruit.js'),'utf8'),c);
c.edRenderTab=()=>{renders++;};
const rows=[{cap_line:10},{cap_line:20},{cap_line:30}];
const r={r:{instances:rows},dels:[20],adds:[],edits:{}};
c.state.ed.rec=r;

// one already ticked for removal: Remove all takes the rest, no question asked
assert.equal(c.edRecAllGone(),false);
c.edRecRemoveAll();
assert.deepEqual([...r.dels].sort(),[10,20,30]);
assert.equal(asked.length,0);
assert.equal(c.edRecAllGone(),true);
// pressed again it is Keep all: every row back
c.edRecRemoveAll();
assert.deepEqual(r.dels,[]);
assert.equal(renders,2);

// staged new pools are dropped too, but only on a yes: they cannot come back
r.adds=[{line:'barracks'},{line:'stables'}];
answer=false;
c.edRecRemoveAll();
assert.equal(asked.length,1);
assert(asked[0].includes('2'));
assert.deepEqual(r.dels,[]);
assert.equal(r.adds.length,2);
answer=true;
c.edRecRemoveAll();
assert.deepEqual([...r.dels].sort(),[10,20,30]);
assert.equal(r.adds.length,0);

// the tab offers it only when there are two pools or more
const src=fs.readFileSync(path.join(root,'web/js/edrecruit.js'),'utf8');
assert(src.includes("onclick=\"edRecRemoveAll()\""));
for(const id of ['edrecruit.remove_all','edrecruit.keep_all','edrecruit.remove_all_title',
                 'edrecruit.keep_all_title','edrecruit.remove_all_drops_new'])
  assert(en[id],id);
console.log('Recruitment remove all UI: all assertions passed');
