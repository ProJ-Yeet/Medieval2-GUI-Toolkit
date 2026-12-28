// The building editor's helpers (web/js/bldreach.js) and the turns box: a rate typed as turns,
// a cost worked back from what is paid after a discount, the building beside this one.
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const js = f => fs.readFileSync(path.join(__dirname, '..', 'web', 'js', f), 'utf8').replace(/\r\n/g, '\n');
const src = js('buildings.js'), from = src.indexOf('const numFmt='), to = src.indexOf('/* `anyCulture` is for screens');
assert(from > 0 && to > from);
let active = null;
const c = {document: {getElementById: () => null, get activeElement(){ return active; }}, Event: class { constructor(type){ this.type = type; } }, state: {},
  tt: (k, p) => k + (p ? ' ' + Object.values(p).join(' ') : ''), ttA: k => k, ttN: (k, n) => n + ' ' + k, esc: String, qm: () => '', enc: String, iconUrl: () => '', bldCapMeta: k => ({no_effect: /military/.test(k)}),
  POOL_LABEL: {}, POOL_SHORT: {}};
vm.createContext(c);
vm.runInContext((src.slice(from, to) + js('bldreach.js')).replace(/^const /gm, 'var '), c);
let n = 0;
const check = (what, ok) => { assert.ok(ok, what); n++; console.log('  [OK ] ' + what); };

// a box: what wireNumBoxes asks of an element
const box = value => { const on = {}; return {value, dataset: {step: 'turns'}, on, addEventListener: (t, f) => { on[t] = f; }, dispatchEvent(e){ if(on[e.type])on[e.type](e); }}; };
const rate = box('0.1'), turns = box('10');
c.wireNumBoxes({querySelectorAll: () => [{querySelector: s => s === 'input' ? rate : turns, querySelectorAll: () => []}]});
active = turns; turns.value = '15'; turns.oninput();
check('15 turns typed is a rate of 0.066667', rate.value === '0.066667');
check('and the box typed in is left as it is', turns.value === '15');
turns.value = ''; turns.oninput(); turns.value = '0'; turns.oninput();
check('an empty box or 0 changes nothing', rate.value === '0.066667');
turns.value = '1'; turns.oninput(); check('every turn is 1', rate.value === '1');
active = rate; rate.value = '0.07'; rate.on.input();
check('the rate typed shows its turns', turns.value === '14.3');
check('a rate of 0 has none', c.turnsOf('0') === '' && c.turnsOf('') === '');

check('10000 and 10 turns at 50% are 20000 and 20', c.bldOffCost(10000, 50) === 20000 && c.bldOffTime(10, 50) === 20);
let whole = true;
for(let pct = 0; pct < 100; pct += 1) for(const v of [1, 2, 3, 7, 10, 99, 100, 1234, 10000])
  whole = whole && c.bldOffPay(c.bldOffCost(v, pct), pct) === v && c.bldOffWait(c.bldOffTime(v, pct), pct) === v;
check('back and forth it is always the figure that was typed', whole);
check('20% off 4 turns is still 4, 25% off is 3', c.bldOffWait(4, 20) === 4 && c.bldOffWait(4, 25) === 3);

const lodge = {line: 'masons', level: 'lodge', label: 'Lodge', cost: {stone: 15, military: 9, other: 5}, time: {other: 50}};
const at = (material, cls) => { c.state.bld = {lvl: 0, off: {pick: 'masons|lodge', cost: 0, time: 0}, disc: {class: cls, levels: [lodge]}, ov: {lines: []}, work: {levels: [{scalars: {material, cost: '1000', construction: '4'}}]}}; const o = c.bldOffNow(); return [o.cost, o.time]; };
check('what it is made of and its class are added up', String(at('stone', 'other')) === '20,50');
check('of wood only the class counts', String(at('wooden', 'other')) === '5,50');
check('a bonus that does nothing in the game is left out', String(at('stone', 'military')) === '15,0');
at('stone', 'other'); check('the row offers it with both percentages', /Lodge · 20% \/ 50%/.test(c.bldOffHtml(c.state.bld.work.levels[0])));

const pool = (unit, per_turn) => ({pool: {unit, per_turn, initial: '1', maximum: '2', experience: '0'}});
c.state.bld = {lvl: 0, line: 'a', ov: {lines: [{name: 'a', label: 'A'}, {name: 'b', label: 'B'}]}, work: {levels: [{scalars: {cost: '600', construction: '2'}, caps: [pool('Spearmen', '0.1')], fcaps: []}]},
  side: {line: 'b', lvl: 0, err: '', d: {units: {spearmen: {name: 'Spears', cost: 575}}, levels: [{name: 'b1', label: 'B1', requires: '', scalars: {cost: '900', construction: '2'}, capabilities: [pool('spearmen', '0.2'), pool('Archers', '0.2')], faction_capabilities: []}]}}};
const side = c.bldSideInner();
check('the building beside shows its cost, and this one\'s where it differs', /<b>900<\/b> <span class="badge">bldreach.side_here 600/.test(side) && !/side_here 2</.test(side));
check('and the turns of a unit both train', /<b>5 buildings.turns_count<\/b> <span class="badge">bldreach.side_here 10 /.test(side));
check('a unit only it trains has nothing to compare', side.split('Archers')[1].indexOf('side_here') < 0);
check('the open building is not offered beside itself', !/value="a"/.test(side) && /value="b" selected/.test(side));
console.log(`${n} checks passed`);
