// Phase 133: which models stand in the Unit Editor's line-up, and where.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const js = f => fs.readFileSync(path.join(__dirname, '..', 'web', 'js', f), 'utf8').replace(/\r\n/g, '\n');
const fn = (src, name) => {
  const m = src.match(new RegExp(`^(async )?function ${name}\\(.*?\\n\\}\\n`, 'ms'));
  assert(m, 'not found: ' + name);
  return m[0];
};
const ed = js('editor.js'), line = js('v3line.js');
const c = {state: {ed: null}, console,
  csv: s => (s || '').split(',').map(x => x.trim()).filter(Boolean),
  tt: (k, o) => `${k.split('_').pop()} ${o ? o.n : ''}`,
  v3SlotHidden: k => k.startsWith('shieldpassive')};
vm.createContext(c);
vm.runInContext(['edPrevLine', 'edPrevLineOn', 'edPrevSoldier'].map(n => fn(ed, n)).join('\n')
  + ['v3LineGaps', 'v3LineParts', 'v3LineGroups'].map(n => fn(line, n)).join('\n')
  + '\nfunction edFieldVal(l){ const f = state.ed.d.fields.find(x => x[0] === l); return f ? f[1] : ""; }'
  + '\nfunction edPrevEntries(){ return state.ed.d.models.filter(m => !m.missing).map(m => m.name); }', c);

let n = 0;
const same = (a, b, what) => { assert.deepEqual(JSON.parse(JSON.stringify(a)), b, what); n++; };
const unit = (fields, models, slots) => { c.state.ed = {prevLine: '', d: {fields, soldier_slots: slots || [],
  models: models.map(m => ({name: m}))}}; };

unit([['soldier', 'a, 60, 0, 1'], ['officer', 'Cap'], ['officer#2', 'Flag'], ['armour_ug_levels', '0, 1, 2, 3'],
  ['armour_ug_models', 'a, B, b, lost']], ['a', 'b', 'cap', 'flag']);
same(c.edPrevLine('levels'), [{entry: 'a', label: 'level 0'}, {entry: 'b', label: 'level 1, 2'}],
  'neighbours in one model are one, an entry the mod has not got is left out');
same(c.edPrevLine('officers').map(w => w.entry), ['cap', 'flag'], 'every officer');
same(c.edPrevLineOn(), null, 'off until asked for');
c.state.ed.prevLine = 'levels';
same(c.edPrevLineOn().length, 2, 'then on');
same(c.edPrevSoldier(), 'a', 'played by the soldier line');

unit([['soldiers', '60, 0, 1']], ['x', 'y', 'z'], [{slot: 'soldiers#1', level: null, model: 'X'},
  {slot: 'soldiers#2', level: 0, model: 'X'}, {slot: 'soldiers#3', level: 0, model: 'y'}, {slot: 'soldiers#4', level: 2, model: 'Z'}]);
same(c.edPrevLine('levels').map(w => [w.entry, w.label]), [['x', 'level 0'], ['y', 'level 0'], ['z', 'level 2']],
  'a mixed unit: its pools, without the skeleton line');
same(c.edPrevSoldier(), 'x', 'played by its skeleton model');

same(c.v3LineGaps([0.5, 0.5, 6]), [0, 1, 2.7], 'at least a pace apart, and a spear does not push the next man away');
c.v3 = {hidden: {cape: true}};
const x = {variant: {head: 3}, geo: {groups: ['Body', 'Cape', 'Head', 'head', 'shieldpassive0'].map(name => ({name}))}};
same(c.v3LineGroups(x), [0, 3], 'one variant a part, the parts switched off left out');
console.log(`test_v3line_ui: ${n}/${n} passed`);
