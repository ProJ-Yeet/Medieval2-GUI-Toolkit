// Set, Trim and Speed on a loose animation with its weapon skeleton on stopped
// the 3D view (Divide and Conquer, 2026-12-25). The model's bone map was built
// with the weapon skeleton's bones; the preview asked for the edited keys
// without them, so the sword was drawn from a bone past the end of the pose.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const bone = name => ({name, parent: name === 'Scene Root' ? -1 : 0, pivot: [0, 0, 0], pos: [], rot: []});
const sent = [];
const c = {Math, Float32Array, Uint8Array, Map, Set, console,
  api: {post: async (url, body) => { sent.push([url, body]); return {times: [0], bones: ['Scene Root', 'bone_rhand', 'bone_weapon01'].map(bone)}; }}};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'web', 'js', 'v3anim.js'), 'utf8')
  + `;v3AnimPanel = () => {}; v3AnimMod = () => 'M'; v3AnimEdits = () => ({speed: 2}); v3AnimMs3dBody = () => ({}); v3aTravel = () => null;
  globalThis.open = o => { v3 = {anim: Object.assign({edit: {}, set: 0, skel: 'Body', slot: 7, weapons: true,
    list: {sets: [{primary: 'Body', secondary: '', primary_weapons: ['Body_Sword'], secondary_weapons: []}]}}, o)}; };`,
  Object.assign(c, {v3: null}));

(async () => {
  c.open({rel: 'animations/a.cas'});
  await c.v3AnimEditPreview();
  assert.equal(sent[0][0], '/api/model/anim/preview');
  assert.equal(sent[0][1].slot, 7, 'a loose file says which action it is, which picks the weapon skeleton\'s own');
  assert.deepEqual([...sent[0][1].weapons], ['Body_Sword'], 'and which weapon skeletons are on');
  c.open({rel: ''});
  await c.v3AnimEditPreview();
  assert.equal(sent[1][0], '/api/model/anim/pack_preview');
  assert.deepEqual([...sent[1][1].weapons], ['Body_Sword'], 'as an action out of the pack does');
  console.log('PASS: an edited loose animation keeps its weapon skeletons');
})().catch(e => { console.error(e); process.exit(1); });
