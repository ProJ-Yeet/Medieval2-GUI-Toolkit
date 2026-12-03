// A file name the user typed in the bake step stays theirs: the folder's only
// earlier export takes the place of the default name, never of a typed one.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const found = {found:true, stem:'black_num_key_c', folder:'F', files:[], vertices:1, triangles:1, groups:1, candidates:['black_num_key_c']};
const c = {state:{src:'fixture'}, ARM:{mods:['fixture']}, ARM_BODY_SCALES:{}, iconUrl:()=>'', armSave(){}, armProj:()=>({collections:[]}),
  document:{getElementById:()=>null}, window:{addEventListener(){},removeEventListener(){}},
  api:{get:async()=>found}, errText:String,
  esc:String, enc:encodeURIComponent, tt:(id,args)=>id+JSON.stringify(args||{}), ttA:String};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(root,'web/js/armexport.js'),'utf8'), c);
c.armExportPaint=()=>{};
(async () => {
  const e = c.armExp();
  e.folder = 'F'; e.stemAuto = 'imported'; e.stem = 'imported';
  // the default name: the export on disk is found and its name restored
  assert.equal(await c.armExpFindExisting(), true);
  assert.equal(e.stem, 'black_num_key_c');
  // a typed name with nothing on disk under it: kept, and nothing counts as baked
  c.armExpOutput('stem', 'black_num_key_c2');
  assert.equal(await c.armExpFindExisting(), false);
  assert.equal(e.stem, 'black_num_key_c2');
  assert.equal(e.done, null);
  console.log('ok');
})().catch(err => { console.error(err); process.exit(1); });
