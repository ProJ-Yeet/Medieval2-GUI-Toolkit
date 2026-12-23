// 138: the Weapon swap dialog's state (web/js/armswap.js)
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const posts = [];
let answer = {};
const units = {A: [{type: 'Lords', soldier: 'Host_ug0', ug: ['falas_lords', 'falas_lords_ug1'], factions: ['gondor']},
                   {type: 'Guard', soldier: 'Guard', ug: [], factions: ['england']}]};
const c = {state: {src: 'A'}, ARM: {mods: ['A']}, document: {getElementById: () => null}, overlay: {classList: {add(){}}},
  esc: String, enc: encodeURIComponent, tt: (id, a) => id + JSON.stringify(a || {}), errText: e => e.message, toast(){},
  armExpFreeName: (n, taken) => taken.includes(n) ? n + '_2' : n,
  api: {get: async u => u.includes('parts') ? {weapons: [{index: 3, role: 'secondary', name: 'knife'}, {index: 5, role: 'primary', name: 'gun'}], parts: ['body0']} : {},
        post: async (u, b) => { posts.push([u, b]); return answer; }}};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(root, 'web/js/armswap.js'), 'utf8'), c);
(async () => {
  const s = c.aws();
  s.data.A = {units: units.A, entries: ['guard_falas_lords']};
  answer = {folder: 'x', mesh: 'y', sheets: ['attach'], warnings: []};
  await c.awsPick('body', 'Guard');
  assert.equal(posts.length, 0, 'no look with nothing to put in his hands');
  await c.awsPick('gun', 'Lords');
  assert.equal(s.from_entry, 'falas_lords', 'a unit looks like its first armour model');
  assert.equal(s.weapon, 5, 'its first weapon is offered first');
  assert.equal(s.name, 'guard_falas_lords_2', 'the name is one the mod does not have');
  const body = posts.at(-1)[1];
  assert.equal(body.moves, 'host_ug0', 'and moves as its soldier line does');
  assert.equal(body.skin, 'england');
  answer = {error: 'no room'};
  await c.awsLook();
  assert.equal(s.err, 'no room', 'a refusal is said, not taken for a model');
  assert.equal(s.look, null);
  s.plan = {ok: true};
  c.awsSet('new_type', 'Mine', 'typed');
  assert.equal(s.plan, null, 'a change drops the plan');
  await c.awsPick('body', 'Guard');
  assert.equal(s.new_type, 'Mine', 'a typed name is kept');
  console.log('Weapon swap dialog passed');
})();
