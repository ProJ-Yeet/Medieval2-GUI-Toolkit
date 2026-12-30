// The Battle settlements dialog (factowns.js): what each faction has now, a
// choice planned before it can be written, and a late answer that is dropped.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const js = f => fs.readFileSync(path.join(__dirname, '..', 'web', 'js', f), 'utf8').replace(/\r\n/g, '\n');
const els = {};
const el = id => els[id] || (els[id] = {id, innerHTML: '', className: '', classList: {add(){}, remove(){}}});
const town = (kind, world, from) => ({kind, world, from});
const view = {factions: [
  {faction: 'russia', culture: 'eastern_european', asked: 'northern_european', own: 1, towns: [town('city', 'rus_city', 'russia')]},
  {faction: 'tver', culture: 'eastern_european', asked: 'northern_european', own: 0, towns: [town('city', 'ne_city', 'any')]},
  {faction: 'moria', culture: 'orcs', asked: 'orcs', own: 0, towns: [town('city', 'orc_city', 'gundabad')]}],
  sets: [{culture: 'northern_european', faction: '', kinds: ['city']}, {culture: 'northern_european', faction: 'russia', kinds: ['city']}]};
const calls = [];
let answer = () => ({});
const c = {
  console, document: {getElementById: el}, state: {src: 'M'}, api: {post: async (u, b) => { calls.push([u, JSON.parse(JSON.stringify(b))]); return answer(u, b); }},
  esc: s => String(s ?? '').replace(/</g, '&lt;'), q1: s => s, facLabel: f => f.toUpperCase(), errText: e => String(e), toast(){}, activity(){},
  tt: (k, v) => k + (v ? JSON.stringify(v) : ''), ttA: k => k, ttN: (k, n) => k + n,
};
vm.createContext(c);
vm.runInContext(js('factowns.js').replace(/^(const|let) /gm, 'var '), c);
let n = 0;
const ok = (cond, what) => { assert(cond, what); n++; };

(async () => {
  answer = () => view;
  await c.ftOpen();
  const html = el('modal').innerHTML;
  ok(/RUSSIA.*factowns\.now_own/s.test(html), "Russia fights in its own");
  ok(html.includes('factowns.now_shared{"culture":"northern european"}'), 'tver in the shared northern European ones');
  ok(html.includes('factowns.now_other{"factions":"GUNDABAD"}'), "moria in Gundabad's");
  ok(!/<option value="northern_european\|russia"/.test(html.split('RUSSIA</b>')[1].split('</tr>')[0]), 'a faction is not offered its own set');
  ok(/disabled[^>]*onclick="ftWrite/.test(el('ftFoot').innerHTML || html), 'nothing to write yet');

  const plan = {rows: [{faction: 'tver', given: ['city'], missing: ['small_town']}], files: ['a', 'b'], kept: ['moria'], warnings: []};
  answer = () => plan;
  await c.ftWant('tver', 'northern_european|russia');
  ok(JSON.stringify(calls.at(-1)) === JSON.stringify(['/api/battle_settlements/plan',
    {mod: 'M', looks: true, changes: {tver: {culture: 'northern_european', faction: 'russia'}}}]), 'the choice is planned');
  ok(el('ftRows').innerHTML.includes('small town') && el('ftFoot').innerHTML.includes('MORIA'), 'what it lacks, and who is kept as is');
  ok(!/disabled/.test(el('ftFoot').innerHTML), 'now it can be written');

  answer = () => ({rows: [{faction: 'tver', given: ['city'], missing: [], walls: 8, map: 4}], files: [], looks: 14, dropped: 0, kept: [], warnings: []});
  await c.ftWant('tver', 'northern_european|russia');
  ok(el('ftRows').innerHTML.includes('factowns.gets_looks{"walls":8,"map":4}') && el('ftFoot').innerHTML.includes('factowns.looks_files14')
    && !el('ftFoot').innerHTML.includes('factowns.nothing') && !/disabled/.test(el('ftFoot').innerHTML), 'textures and map models alone are worth writing');
  c.FT.looks = false; await c.ftReplan();
  ok(calls.at(-1)[1].looks === false, 'unticked, they are not asked for');
  c.FT.looks = true;

  // two choices, the first one's answer coming last
  let late;
  answer = () => new Promise(r => { late = r; });
  const first = c.ftWant('tver', 'northern_european|');
  answer = () => plan;
  await c.ftWant('tver', 'northern_european|russia');
  late({rows: [], files: [], kept: [], warnings: ['old']});
  await first;
  ok(!el('ftFoot').innerHTML.includes('old'), 'an answer to an earlier choice is dropped');

  answer = u => u.endsWith('/apply') ? {ok: true, summary: 'x'} : view;
  await c.ftWrite();
  ok(calls.at(-2)[0].endsWith('/apply') && calls.at(-1)[0].endsWith('/view'), 'written, then read again');
  ok(/disabled/.test(el('modal').innerHTML.split('ftFoot')[1]), 'and nothing is left to write');
  console.log(`${n} checks passed`);
})().catch(e => { console.error(e); process.exit(1); });
