// The PBR tick of Armory Studio's bake step (armpbr.js).
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const js = f => fs.readFileSync(path.join(__dirname, '..', 'web', 'js', f), 'utf8').replace(/\r\n/g, '\n');
const project = {objects: [{id: 1, material: 'metal'}, {id: 2, material: 'fabric'}, {id: 3}]}, exp = {plan: null, peek: {old: 1}, peekView: 'pbr'};
let plans = 0, paints = 0;
const c = {armProj: () => project, armExp: () => exp, armSave(){}, armExportPaint(){ paints++; }, esc: String, armMatLabel: m => m,
  tt: k => k, ttA: k => k, ttN: (k, n) => k + ':' + n,
  armExportPlan: async () => { plans++; exp.plan = {objects: [{id: 1, source_pbr: true}, {id: 2, source_pbr: false}, {id: 3, source_pbr: false}]}; }};
vm.createContext(c);
vm.runInContext(js('armpbr.js').replace(/^const /gm, 'var '), c);
(async () => {
  assert(!/type="range"/.test(c.armPbrHtml()), 'off: the tick alone');
  await c.armPbrOn(true);
  assert(project.pbr.on && plans === 1 && exp.peek === null, 'on: planned again, an old preview dropped');
  const html = c.armPbrHtml();
  assert(html.includes('armory.pbr_own:1') && !html.includes('<b>metal</b>') && html.includes('<b>fabric</b>') && html.includes('<b>other</b>'),
    'numbers only for the materials of parts without maps');
  c.armPbrMat('fabric', 'rough', 0.4);
  assert.deepEqual(JSON.parse(JSON.stringify(project.pbr)), {on: true, materials: {fabric: {rough: 0.4}}});
  assert(c.armPbrHtml().includes('0.40'));
  await c.armPbrOn(false);
  assert(exp.peekView === 'art' && plans === 1, 'off again: the preview goes back to the textures');
  // the numbers here are the server's
  const py = fs.readFileSync(path.join(__dirname, '..', 'unittransfer', 'armpbr.py'), 'utf8');
  for(const [m, [metal, rough]] of Object.entries(c.ARM_PBR_MATERIALS))
    assert(new RegExp(`"${m}": \\(${metal.toFixed(1)}, ${rough}\\)`).test(py), m);
  console.log('PBR tick passed');
})().catch(e => { console.error(e); process.exit(1); });
