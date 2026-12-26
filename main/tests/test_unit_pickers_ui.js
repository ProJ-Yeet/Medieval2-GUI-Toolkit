// A list to pick a unit from shows every unit that passes its filters. Each one
// used to stop at 120 to 400 rows without saying so, and what a mod adds last
// was what went missing: 140 of Divide and Conquer's 176 no_custom units.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const js = f => fs.readFileSync(path.join(__dirname, '..', 'web', 'js', f), 'utf8').replace(/\r\n/g, '\n');
const fn = (file, name) => {
  const m = js(file).match(new RegExp(`^function ${name}\\(.*?\\n\\}\\n`, 'ms'));
  assert(m, 'not found: ' + name);
  return m[0];
};
const N = 1200, LAST = `unit ${N - 1} no_custom`;
const units = Array.from({length: N}, (_, i) => ({
  type: i === N - 1 ? LAST : `unit ${i}`, name: `Unit ${i}`, dictionary: `unit_${i}`, category: 'infantry', class: 'heavy',
  kind: 'infantry', soldier: `model_${i}`, factions: ['slave'], ownership: ['slave'], attributes: i === N - 1 ? ['no_custom'] : []}));
const els = {};
const el = id => els[id] || (els[id] = {id, value: '', innerHTML: '', textContent: '', options: [1, 2]});
const c = {
  console, setTimeout: f => f(), document: {getElementById: el},
  esc: s => String(s ?? ''), q1: s => s, tt: k => k, ttA: k => k, ttN: k => k, iconUrl: (m, t) => `/icon/${t}`, enc: s => s,
  state: {src: 'mod', dst: 'mod', data: {units}, editing: 'x', mp: {uq: ''}, bld: {pick: {q: '', faction: '', picked: new Set(), already: new Set()}},
    ed: {unit: 'other', mod: 'mod', cmpQ: '', d: {type: 'other'}, loc: {name: 'Other'}}},
  armExpMod: () => ({template: 'infantry', data: {templates: {infantry: {example: 'a', clone_from: 'b', members: units}}}}),
  ugSt: () => ({f: {}}), ugSelf: () => 'other', ugHost: () => ({mod: 'mod'}), edCmpUnits: () => units,
};
vm.createContext(c);
vm.runInContext(js('unitpick.js').replace(/^const /gm, 'var ') + fn('armexport.js', 'armExpRoleRowsHtml')
  + fn('settings.js', 'renderNewUnitList') + fn('modelpicker.js', 'mpUnitBody') + fn('modelpicker.js', 'ugUnitRows')
  + fn('buildings.js', 'bldPickShown') + fn('compare.js', 'edCmpPicker'), c);

let n = 0;
const whole = (html, what) => {
  assert(html.includes(LAST), `${what}: the mod's last unit is listed`);
  assert(!/<img(?![^>]*loading="lazy")/.test(html), `${what}: pictures wait until they are scrolled to`);
  n += 2;
};
for(const tiles of [true, false]){
  c.upkHtml('p', units, {tiles});
  whole(el('upk_p').innerHTML, `the shared picker, ${tiles ? 'cards' : 'rows'}`);
  c.upkSet('p', 'faction', 'slave');
  whole(el('upk_p').innerHTML, 'the shared picker by faction');
  c.upkSet('p', 'faction', '');
}
whole(c.armExpRoleRowsHtml(), 'Armory Studio, the units of a role');
c.renderNewUnitList();
whole(el('nuList').innerHTML, 'New unit');
whole(c.mpUnitBody(), "another unit's soldier");
whole(c.ugUnitRows(), 'upgrades from another unit');
assert.equal(c.bldPickShown().length, N, 'add units to a building'); n++;
whole(c.edCmpPicker(), 'compare with another unit');
assert(!/cands=[^;]*\.slice\(/s.test(js('transfer.js')), "the transfer's base unit"); n++;

console.log(`${n} checks passed`);
