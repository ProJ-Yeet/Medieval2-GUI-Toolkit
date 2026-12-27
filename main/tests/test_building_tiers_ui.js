// The capability rows of the building editor keep the lines the game prints for
// construction bonuses in step (Discord, 2026-12-27), and touch no other row.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const js = fs.readFileSync(path.join(__dirname, '..', 'web', 'js', 'buildings.js'), 'utf8').replace(/\r\n/g, '\n');
const from = js.indexOf('const bldShownPairs='), to = js.indexOf('/* ---- order (Phase 51) ----');
assert(from > 0 && to > from);
const clause = js.match(/^function bldCondText\([\s\S]*?^\}\nfunction bldClauseText\([\s\S]*?^\}\n/m)[0];
const pair = (keyword, prefix, per, used) => ({keyword, prefix, per, used, label: keyword + ':', tag: 'T', own: false});
const capabilities = [{keyword: 'construction_cost_bonus_military', no_effect: true}];
const c = {document: {getElementById: () => null, querySelector: () => null}, bldCapList: () => [], bldTouched() {},
  tt: k => k, ttA: k => k, esc: s => s, qm: () => '', docPoints: (h, l) => h + l.join(), Event: class {}, state: {}};
vm.createContext(c);
vm.runInContext((clause + js.slice(from, to)).replace(/^const /gm, 'var '), c);

const eng = [{kind: 'factions', values: ['england'], join: 'and'}];
const row = (keyword, value, conds = [], line = 1) => ({keyword, value: String(value), conds, requires: '', line, bonus: true, pool: null, del: false});
const open = (caps, used = true) => {
  c.state.bld = {lvl: 0, ov: {capabilities, shown_caps: [pair('taxable_income_bonus', 'construction_cost_bonus_', 1, used),
    pair('population_loyalty_bonus', 'construction_time_bonus_', 5, false)]}, work: {levels: [{caps, fcaps: []}]}};
  return caps;
};
const said = caps => caps.filter(r => !r.del).map(r => r.keyword.replace(/(construction|taxable|population)_/, '') + '=' + r.value);
let n = 0;
const eq = (a, b, what) => { assert.deepEqual(a, b, what); n++; };

let caps = open([row('law_bonus', 1)]);
c.bldCapEdit(() => { caps[0].keyword = 'construction_time_bonus_other'; caps[0].value = '50'; });
eq(said(caps), ['time_bonus_other=50', 'loyalty_bonus=10'], 'a time bonus brings its line, 5% a point');
c.bldCapEdit(() => { caps[0].value = '20'; }, true);
eq(said(caps), ['time_bonus_other=20', 'loyalty_bonus=4'], 'typing changes the figure');
c.bldCapEdit(() => { caps[0].value = ''; }, true);
eq(caps.length, 2, 'an emptied box drops no row under the caret');
c.bldCapEdit(() => { caps[0].value = '30'; }, true);
eq(said(caps), ['time_bonus_other=30', 'loyalty_bonus=6'], 'and the next figure is followed');
c.bldCapEdit(() => { caps[0].del = true; });
eq(said(caps), [], 'the line goes with its bonus');

caps = open([row('construction_cost_bonus_stone', 10), row('construction_cost_bonus_wooden', 15), row('taxable_income_bonus', 15),
  row('construction_cost_bonus_stone', 5, eng), row('taxable_income_bonus', 5, eng)]);
c.bldCapEdit(() => { caps[0].value = '35'; }, true);
eq(said(caps), ['cost_bonus_stone=35', 'cost_bonus_wooden=15', 'income_bonus=35', 'cost_bonus_stone=5', 'income_bonus=5'],
  'the largest is shown, and another condition is left alone');
c.bldCapEdit(() => { caps[3].conds = []; });
eq(caps.map(r => r.del), [false, false, false, false, true], 'a changed condition takes its line along');

caps = open([row('construction_cost_bonus_stone', 15), row('law_bonus', 1)]);
c.bldCapEdit(() => { caps[1].value = '2'; });
eq(caps.length, 2, 'a row nobody edited brings no line by itself');
eq(c.bldShownStale(c.state.bld.work.levels[0]).length, 1, 'but it is pointed out');
c.bldShownFill();
eq(said(caps), ['cost_bonus_stone=15', 'income_bonus=15', 'law_bonus=2'], 'and one click adds it, under its bonus');

caps = open([row('construction_cost_bonus_military', 15)]);
c.bldCapEdit(() => { caps[0].value = '20'; });
eq(caps.length, 1, 'a bonus that does nothing gets no line');
caps = open([row('construction_cost_bonus_stone', 15)], false);
c.bldCapEdit(() => { caps[0].value = '20'; });
eq(caps.length, 1, 'a mod that does not reword the lines gets none');
c.state.bld.ov.shown_caps.forEach(p => { p.own = true; }); c.state.bld.capSync = true;
c.bldCapEdit(() => { caps[0].value = '25'; });
eq([caps.length, c.bldCapMark('taxable_income_bonus'), c.bldCapMark('construction_cost_bonus_stone')], [1, null, null],
  'nor does M2EX, where taxable_income_bonus raises tax');

console.log(`${n} checks passed`);
