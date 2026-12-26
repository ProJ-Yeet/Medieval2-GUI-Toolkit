// A model made a flagbearer (2026-12-06): the action rigs it and marks the
// project, and Into a mod then puts it in the unit's flag officer slot.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const proj = {collections: [], assets: [{kind: 'entry', mod: 'dac', entry: 'gondor'}], anim: {asset: 'dac|gondor'},
  objects: [{id: 1, name: 'flag', src: [{asset: 'dac|gondor', group: 0}]},
            {id: 2, name: 'body', src: [{asset: 'dac|gondor', group: 1}, {asset: 'dac|gondor', group: 2, nrm: {'7': [0, 1, 0]}}]},
            {id: 3, name: 'legs', src: [{asset: 'dac|gondor', group: 3}]}]};
const posted = [], toasts = [];
const c = {keptGet: () => null, keptSet(){}, state: {src: 'fixture', settings: {}}, ARM: {mods: ['fixture'], sel: new Set([1]), active: 1}, ARM_BODY_SCALES: {},
  iconUrl: () => '', armSave(){}, armProj: () => proj, armRepaint(){}, armObj: id => proj.objects.find(o => o.id === id),
  toast: t => toasts.push(t), errText: e => String(e), ttN: (id, n, args) => id + n + JSON.stringify(args || {}),
  armAnim: () => ({skel: 'MTW2_Spear_new'}), armAssetKey: a => `${a.mod}|${a.entry}`,
  api: {post: async (url, body) => { posted.push([url, body]); return {objects: {
    '1': {weights: {n: 3, mode: 'rig', bones: ['bone_lupperarm']}, bent: true},
    '2': {weights: {n: 9, mode: 'rig', bones: ['bone_lupperarm', 'bone_torso']}, bent: true,
          pos: {'1': {'4': [0.1, 0.5, 0.2]}}, nrm: {'1': {'4': [0, 0, 1]}}}}}; }},
  document: {getElementById: () => null}, window: {addEventListener(){}, removeEventListener(){}},
  esc: String, enc: encodeURIComponent, tt: (id, args) => id + JSON.stringify(args || {}), ttA: String};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(root, 'web/js/armexport.js'), 'utf8'), c);
vm.runInContext(fs.readFileSync(path.join(root, 'web/js/armobj.js'), 'utf8'), c);
c.armExportPaint = () => {}; c.armRepaint = () => {};  // armobj.js brings its own
vm.runInContext(fs.readFileSync(path.join(root, 'web/js/armopt.js'), 'utf8'), c);

// a piece's moved vertices, as every reader on the page takes them (armopt.js)
const live = {geo: {positions: new Float32Array([0, 0, 0, 1, 1, 1, 2, 2, 2]), normals: new Float32Array([1, 0, 0, 1, 0, 0, 1, 0, 0])}, buf: {pos: 'asset'}};
assert.equal(c.armPieceP(live, {}), live.geo.positions);
assert.equal(c.armPosBuffer(live, {}), 'asset');
const bentPc = {pos: {'1': [5, 6, 7]}, nrm: {'2': [0, 0, 1]}};
assert.deepEqual(Array.from(c.armPieceP(live, bentPc)), [0, 0, 0, 5, 6, 7, 2, 2, 2]);
assert.equal(c.armPieceP(live, bentPc), c.armPieceP(live, bentPc));             // kept, not rebuilt
assert.deepEqual(Array.from(live.geo.positions), [0, 0, 0, 1, 1, 1, 2, 2, 2]);    // the asset untouched
assert.deepEqual(Array.from(c.armPieceN(live, bentPc)), [1, 0, 0, 1, 0, 0, 0, 0, 1]);

(async () => {
  // the action: the selection is the flag, the elbow is the played skeleton's,
  // the answer is worn (weights, the bent vertices, their normals), the project marked
  await c.armMakeFlagbearer();
  assert.equal(posted[0][0], '/api/armory/flagbearer');
  assert.deepEqual(Array.from(posted[0][1].flag_ids), [1]);
  assert.deepEqual({...posted[0][1].skeleton}, {mod: 'dac', name: 'MTW2_Spear_new'});
  assert.equal(proj.objects[0].weights.bones[0], 'bone_lupperarm');
  assert.equal(proj.objects[0].flagbent, true);                // rigged where it stands, never bent later
  assert.equal(proj.objects[1].weights.n, 9);
  assert.equal(proj.objects[1].flagbent, true);
  assert.equal(proj.objects[1].src[0].pos, undefined);
  assert.deepEqual(Array.from(proj.objects[1].src[1].pos['4']), [0.1, 0.5, 0.2]);
  assert.deepEqual(Object.keys(proj.objects[1].src[1].nrm).sort(), ['4', '7']);   // Optimize's normals kept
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
