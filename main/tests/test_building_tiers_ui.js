// The capability rows of the building editor keep the lines the game prints for
// construction bonuses in step (Discord, 2026-12-27), and touch no other row. ⇅ puts a
// capability on the tiers above and links it (bldreach.js; Discord, 2026-12-30).
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const js = fs.readFileSync(path.join(__dirname, '..', 'web', 'js', 'buildings.js'), 'utf8').replace(/\r\n/g, '\n');
const from = js.indexOf('const bldShownPairs='), to = js.indexOf('/* ---- order (Phase 51) ----');
assert(from > 0 && to > from);
const reach = fs.readFileSync(path.join(__dirname, '..', 'web', 'js', 'bldreach.js'), 'utf8').replace(/\r\n/g, '\n');
const tie = reach.slice(reach.indexOf('const bldTies='), reach.indexOf('/* ---- a price after a discount'));
assert(tie.length > 1000);
const clause = js.match(/^function bldCondText\([\s\S]*?^\}\nfunction bldClauseText\([\s\S]*?^\}\n/m)[0];
const pair = (keyword, prefix, per, used) => ({keyword, prefix, per, used, label: keyword + ':', tag: 'T', own: false});
const capabilities = [{keyword: 'construction_cost_bonus_military', no_effect: true}];
const kept = {};
const c = {document: {getElementById: () => null, querySelector: () => null, querySelectorAll: () => []}, ttN: (k, n) => k + n, toast(t) { c.said = t; },
  keptGet: k => kept[k] || null, bldCapList: () => [], bldTouched() {},
  tt: k => k, ttA: k => k, esc: s => s, qm: () => '', docPoints: (h, l) => h + l.join(), Event: class {}, state: {}};
vm.createContext(c);
vm.runInContext((clause + js.slice(from, to) + tie).replace(/^const /gm, 'var '), c);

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

// ---- ⇅: a capability on the higher tiers too ----
const gondor = [{kind: 'factions', values: ['gondor'], join: 'and'}];
const tiers = (...levels) => {
  open([]);
  c.state.bld.work.levels = levels.map(caps => ({caps, fcaps: []}));
  c.bldCapList = () => c.state.bld.work.levels[c.state.bld.lvl].caps;
  return levels;
};
const says = lv => lv.filter(r => !r.del).map(r => `${r.keyword}=${r.value}${r.conds.length ? '@' + r.conds[0].values[0] : ''}`);
const add = lv => { const r = row('law_bonus', 1, [], null); lv.push(r); c.bldTieAdded(r); return r; };

let [t1, t2, t3, t4] = tiers([row('income_bonus', 5)], [row('income_bonus', 10, gondor)], [row('income_bonus', 20, gondor, 7)], [row('law_bonus', 1)]);
c.state.bld.lvl = 1;
c.bldTieToggle(0);
eq([says(t1), says(t3), says(t4)], [['income_bonus=5'], ['income_bonus=20@gondor'], ['law_bonus=1', 'income_bonus=10@gondor']],
  'added where it was missing, not doubled where it was, and never below');
eq([c.said, t4[1].line, c.bldTieOn(t2[0]), /aria-pressed="true"/.test(c.bldTieBtn(t2[0], 0))], ['bldreach.tie_added1', null, true, true], 'said, new to the file, and lit');
c.bldCapEdit(() => { t2[0].conds = []; t2[0].condEdited = true; t2[0].requires = ''; });
eq([says(t3), says(t4), t3[0].condEdited, t3[0].line], [['income_bonus=20'], ['law_bonus=1', 'income_bonus=10'], true, 7], 'a restriction taken off goes everywhere above');
c.bldCapEdit(() => { t2[0].value = '12'; }, true);
eq([says(t3)[0], says(t4)[1]], ['income_bonus=20', 'income_bonus=10'], 'each tier keeps its figure');
c.bldCapEdit(() => { t2[0].del = true; });
eq([says(t3), says(t4), says(t1)], [[], ['law_bonus=1'], ['income_bonus=5']], 'removed above as well');
c.bldCapEdit(() => { t2[0].del = false; });
eq([says(t3), says(t4)], [['income_bonus=20'], ['law_bonus=1', 'income_bonus=10']], 'and brought back');
c.state.bld.lvl = 2;
c.bldCapEdit(() => { t3[0].conds = gondor; });
eq([says(t2), says(t4)[1]], [['income_bonus=12'], 'income_bonus=10@gondor'], 'a change on a tier goes up from there, not down');
c.state.bld.lvl = 1; c.bldTieToggle(0);
c.bldCapEdit(() => { t2[0].keyword = 'law_bonus'; });
eq([says(t3), c.bldTieOn(t2[0])], [['income_bonus=20@gondor'], false], 'unlinked, nothing follows');
c.state.bld.lvl = 3;
eq(c.bldTieBtn(t4[0], 0) + c.bldTieNewHtml(), '', 'the last tier has nothing above it');

[t1, t2, t3] = tiers([], [row('law_bonus', 3, [], 4), row('happiness_bonus', 2, gondor, 5)], []);
add(t1);
eq([says(t2).length, says(t3)], [2, []], 'without the tick a new one stays on its tier');
t1.pop(); kept.bld_tie_new = '1';
let r = add(t1);
eq([says(t2), says(t3)], [['law_bonus=3', 'happiness_bonus=2@gondor'], ['law_bonus=1']], 'with it, it goes up, not doubling what is there');
c.bldCapEdit(() => { r.keyword = 'income_bonus'; });
eq([says(t2), says(t3)], [['law_bonus=3', 'happiness_bonus=2@gondor', 'income_bonus=1'], ['income_bonus=1']],
  "picking the capability leaves the file's own law_bonus alone");
c.bldCapEdit(() => { r.value = '10'; }, true); c.bldCapEdit(() => { r.value = '100'; }, true);
eq([says(t2)[2], says(t3)[0]], ['income_bonus=100', 'income_bonus=100'], 'the figure typed goes along');
t3[0].value = '300';
c.bldCapEdit(() => { r.value = '150'; }, true);
c.bldCapEdit(() => { r.conds = gondor; r.condEdited = true; });
eq([says(t2)[2], says(t3)[0]], ['income_bonus=150@gondor', 'income_bonus=300@gondor'], 'until a tier has its own, which a new requirement keeps');
c.bldCapEdit(() => { r.keyword = 'happiness_bonus'; });
eq([says(t2), says(t3)], [['law_bonus=3', 'happiness_bonus=2@gondor'], ['happiness_bonus=300@gondor']], 'what a tier has already is not there twice');
c.bldCapEdit(() => { t1.splice(t1.indexOf(r), 1); });
eq([says(t2), says(t3), t2.some(x => x.del)], [['law_bonus=3', 'happiness_bonus=2@gondor'], [], false], "taken back, its copies go and the file's lines stay");

[t1, t2] = tiers([], []);
r = add(t1);
c.bldCapEdit(() => { r.keyword = 'construction_cost_bonus_stone'; }); c.bldCapEdit(() => { r.value = '35'; }, true);
eq(said(t2), ['cost_bonus_stone=35', 'income_bonus=35'], 'a construction bonus brings the line the game prints on each tier');

console.log(`${n} checks passed`);
