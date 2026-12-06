// A model made a flagbearer (2026-12-06): the action rigs it and marks the
// project, and Into a mod then puts it in the unit's flag officer slot.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const proj = {collections: [], objects: [{id: 1, name: 'flag'}, {id: 2, name: 'body'}, {id: 3, name: 'legs'}]};
const posted = [], toasts = [];
const c = {state: {src: 'fixture', settings: {}}, ARM: {mods: ['fixture'], sel: new Set([1]), active: 1}, ARM_BODY_SCALES: {},
  iconUrl: () => '', armSave(){}, armProj: () => proj, armRepaint(){}, armObj: id => proj.objects.find(o => o.id === id),
  toast: t => toasts.push(t), errText: e => String(e), ttN: (id, n, args) => id + n + JSON.stringify(args || {}),
  api: {post: async (url, body) => { posted.push([url, body]); return {'1': {n: 3, mode: 'rig', bones: ['bone_lupperarm']}, '2': {n: 9, mode: 'rig', bones: ['bone_torso', 'bone_lupperarm']}}; }},
  document: {getElementById: () => null}, window: {addEventListener(){}, removeEventListener(){}},
  esc: String, enc: encodeURIComponent, tt: (id, args) => id + JSON.stringify(args || {}), ttA: String};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(root, 'web/js/armexport.js'), 'utf8'), c);
vm.runInContext(fs.readFileSync(path.join(root, 'web/js/armobj.js'), 'utf8'), c);
c.armExportPaint = () => {}; c.armRepaint = () => {};  // armobj.js brings its own

(async () => {
  // the action: the selection is the flag, the answer is worn, the project marked
  await c.armMakeFlagbearer();
  assert.equal(posted[0][0], '/api/armory/flagbearer');
  assert.deepEqual(Array.from(posted[0][1].flag_ids), [1]);
  assert.equal(proj.objects[0].weights.bones[0], 'bone_lupperarm');
  assert.equal(proj.objects[1].weights.n, 9);
  assert.equal(proj.objects[2].weights, undefined);
  assert.equal(proj.flagbearer, true);
  assert.match(c.armFlagRowHtml(), /armMakeFlagbearer\(\)/);

  // Into a mod: the flag officer's slot by default, and the request says so
  const m = c.armExpMod();
  m.choice = 'add'; m.unit = 'Guard';
  m.unitData = {fields: [['soldier', 'old, 40, 0, 1'], ['officer', 'captain'], ['officer#2', 'gondor_captain_flag'], ['armour_ug_models', 'old, old_t1']]};
  assert.equal(c.armExpModBody().assign_to, 'officer#2');
  assert.equal(c.armExpModBody().flagbearer, true);
  m.unitData = {fields: [['soldier', 'old, 40, 0, 1'], ['officer', 'captain']]};
  assert.equal(c.armExpModBody().assign_to, 'officer#2');      // a new officer when it has no flag
  m.assign_to = 'soldier';
  assert.equal(c.armExpModBody().assign_to, 'soldier');        // a slot chosen stays chosen
  m.assign_to = '';
  m.data = {units: [], entries: [], templates: {}};
  assert.match(c.armExpModHtml(), /armExpFlagToggle\(this\.checked\)/);
  c.armExpFlagToggle(false);
  assert.equal(proj.flagbearer, false);
  assert.equal(c.armExpModBody().flagbearer, false);
  assert.equal(c.armExpModBody().assign_to, 'soldier');         // no longer a flagbearer: the usual default
  console.log('Armory flagbearer action and install passed');
})().catch(e => { console.error(e); process.exit(1); });
