// The unit sidebar's attribute and formation groups (unitfilters.js): counts,
// any / all within a group, AND between groups, and "Select all shown".
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const js = f => fs.readFileSync(path.join(__dirname, '..', 'web', 'js', f), 'utf8').replace(/\r\n/g, '\n');
const fn = (src, name) => {
  const m = src.match(new RegExp(`^function ${name}\\(.*?\\n\\}\\n`, 'ms'));
  assert(m, 'not found: ' + name);
  return m[0];
};
const units = [
  {type: 'jav', name: 'Javelins', dictionary: 'jav', attributes: ['sea_faring', 'hardy'], pri_attr: ['prec', 'thrown'],
   sec_attr: [], formations: ['square'], ownership: ['england'], eras: {}},
  {type: 'pike', name: 'Pikes', dictionary: 'pike', attributes: ['hardy', 'hardy'], pri_attr: ['ap'],
   sec_attr: ['ap'], formations: ['phalanx', 'square'], ownership: ['france'], eras: {}},
  {type: 'bow', name: 'Bows', dictionary: 'bow', attributes: [], pri_attr: ['prec'],
   sec_attr: ['bp'], formations: ['square', 'wedge'], ownership: ['england'], eras: {}},
];
const c = {
  console, state: {data: {units}, selAll: new Set(), selected: new Set(['gone']),
    sel: {faction: new Set(), category: new Set(), class: new Set(), era: new Set()}},
  search: {value: ''}, mercOnly: {checked: false}, sharedCards: {checked: false}, groupBy: {value: 'none'},
  paintSelection: () => {}, updateBatchBtn: () => {}, cardBorrowed: () => false,
};
vm.createContext(c);
const code = js('unitfilters.js').replace(/^const /gm, 'var ');
vm.runInContext(code + fn(js('core.js'), 'unitMatches'), c);
let n = 0;
const ok = (cond, what) => { assert(cond, what); n++; };
const shown = () => units.filter(c.unitMatches).map(u => u.type).join(',');

c.ufRestore({});
ok(shown() === 'jav,pike,bow', 'nothing ticked: every unit');
ok(JSON.stringify(c.ufCounts(units, 'attributes')) === '[["hardy",2],["sea_faring",1]]',
   'each value once per unit, by name');
ok(JSON.stringify(c.ufCounts(units, 'formations')) === '[["phalanx",1],["square",3],["wedge",1]]',
   'both formation words count');

c.ufRestore({pri_attr: ['prec']});
ok(shown() === 'jav,bow', 'prec on the primary weapon');
c.ufRestore({pri_attr: ['prec', 'ap']});
ok(shown() === 'jav,pike,bow', 'any of the ticked, the default');
c.ufRestore({pri_attr: ['prec', 'thrown'], all_of: ['pri_attr']});
ok(shown() === 'jav', 'all of the ticked');
c.ufRestore({pri_attr: ['prec'], sec_attr: ['bp', 'ap']});
ok(shown() === 'bow', 'groups narrow each other');
c.state.sel.faction.add('france');
ok(shown() === '', 'and narrow the older groups');
c.state.sel.faction.clear();
c.ufRestore({formation: ['phalanx', 'wedge']});
ok(shown() === 'pike,bow', 'a formation word in either place');

const saved = c.ufSaved();
ok(saved.formation.join() === 'phalanx,wedge' && saved.all_of.length === 0, 'what is saved is restored');

c.ufSelectShown();
ok([...c.state.selected].join() === 'gone,pike,bow', 'select all shown adds to the ticks already there');

console.log(`${n} checks passed`);
