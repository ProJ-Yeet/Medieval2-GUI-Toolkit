// R-20261206-E60EAF: a horse into a mod. The plan answered 400 with
// {error}, api.post returns that body rather than throwing, and the screen
// took it for a plan and died on plan.steps.map; the reason never showed.
// A mount opened from one of the mod's own entries now clones that entry.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
let answer = {error: 'choose an entry to take the skeletons from, or a role template'};
const posted = [], toasts = [];
const c = {state:{src:'fixture'}, ARM:{mods:['fixture']}, ARM_BODY_SCALES:{}, iconUrl:()=>'', armSave(){},
  armProj:()=>({collections:[], base:'fixture|northern_heavy_horse'}),
  document:{getElementById:()=>null}, window:{addEventListener(){},removeEventListener(){}},
  esc:String, enc:encodeURIComponent, tt:(id,args)=>id+JSON.stringify(args||{}), ttA:String,
  errText:e=>String(e && e.message || e), toast:t=>toasts.push(t), localStorage:{getItem:()=>null, setItem(){}},
  api:{post:async(u,b)=>{ posted.push(u); return answer; },
       get:async u=>u.startsWith('/api/armory/templates') ? {units:[], entries:['northern_heavy_horse'], templates:{}} : []}};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(root,'web/js/armexport.js'),'utf8'), c);
c.armExportPaint=()=>{}; c.armExpUnitFolders=()=>{}; c.armExpImportedName=()=>'oathbreaker_horse';
(async () => {
  const e = c.armExp(); e.done = {folder:'x', stem:'oathbreaker_horse'};
  const m = c.armExpMod();
  m.choice = 'skip';
  await c.armExpModLoad();
  // the entry the project was opened from is the default for the skeletons
  assert.equal(c.armExpModBody().clone_from, 'northern_heavy_horse');
  // an error answer is shown, not drawn as a plan
  await c.armExpModPlan();
  assert.equal(m.plan, null);
  assert.match(e.err, /choose an entry/);
  c.armExpModHtml();
  // and apply stops there, writing nothing
  await c.armExpModApply();
  assert.deepEqual(posted.filter(u => u.endsWith('/apply')), []);
  // a plan that passes, then an apply the server refuses: not "written"
  answer = {ok:true, steps:[]};
  await c.armExpModPlan();
  answer = {error:'disk full'};
  await c.armExpModApply();
  assert.ok(!m.written);
  assert.match(e.err, /disk full/);
  assert.deepEqual(toasts, []);
  console.log('Armory install error answers passed');
})().catch(err => { console.error(err); process.exit(1); });
