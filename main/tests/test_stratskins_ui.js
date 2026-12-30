/* A strat model is painted with descr_model_strat.txt's sheet for the faction
   picked, not with the one its .cas names (dale_general in England's, seen
   2026-12-30). A picker is there only when its factions differ. */
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const c = {console, Promise, setTimeout, clearTimeout, cancelAnimationFrame(){}, state: {settings: {}},
  document: {getElementById: () => null}, tt: (k, v) => v && v.leaf ? `${k}:${v.leaf}` : v && v.paint !== undefined ? v.paint : k,
  ttA: k => k, ttN: k => k, esc: s => s, enc: s => s, q1: s => s, facLabel: f => f.toUpperCase()};
vm.createContext(c);
vm.runInContext(fs.readFileSync('web/js/viewer3d.js', 'utf8'), c);
const run = s => vm.runInContext(s, c);
const skins = [
  {entry: 'gen', rel: 'gone.tga', factions: ['denmark'], exists: false},
  {entry: 'gen', rel: 'dir/red.dds', factions: ['england', 'scotland'], exists: true},
  {entry: 'gen', rel: 'dir/blue.dds', factions: ['france'], exists: true},
  {entry: 'old', rel: 'dir/old.dds', factions: ['france'], exists: true}];
c.S = skins;
run(`v3 = {mod: 'm', cas: 'gen.cas', host: '', hidden: {}, skin: 0, info: {skins: S, materials: [{texture: 'eng.tga', rel: 'dir/eng.dds'}]},
  casRel: new Map([['eng.tga', 'dir/eng.dds'], ['lost.tga', '']]),
  geo: {groups: [{name: 'body', texture: 'eng.tga', count: 3}, {name: 'hood', texture: '', count: 3}]}}`);

assert.equal(run('v3CasSkinAt(S, "")'), 1, 'opens on the first sheet that is there');
assert.equal(run('v3CasSkinAt(S, "OLD")'), 3, 'or on the entry it was opened from');
assert.equal(run('v3CasSkinAt(S, "no_such")'), 1);
assert.equal(run('v3CasSkinAt([], "gen")'), 0);

run('v3.skin = 1');
assert.equal(run('v3CasSheet("eng.tga")'), 'dir/red.dds', "the entry's sheet, not the .cas's");
assert.equal(run('v3CasSheet("")'), 'dir/red.dds', 'a mesh with no material wears it too');
const loaded = [];
c.Image = function(){ loaded.push(this); };
run('v3Apply = () => {}; v3LoadCasSkins(v3Gen)');
assert.equal(loaded.length, 2);
assert.ok(loaded.every(i => i.src.includes('rel=dir/red.dds')), loaded.map(i => i.src).join());
const host = {}; c.H = host; run('v3CasParts(H)');
assert.ok(host.innerHTML.includes('red.dds') && !host.innerHTML.includes('eng.tga') && !host.innerHTML.includes('no_material'),
  'the list of meshes names what is drawn');
run('v3.skin = 0');
assert.equal(run('v3CasSheet("eng.tga")'), 'dir/eng.dds', "a sheet that is nowhere leaves the .cas's own");
run('v3.info.skins = []');
assert.equal(run('v3CasSheet("eng.tga")'), 'dir/eng.dds', 'a settlement is painted as before');
assert.equal(run('v3CasSheet("lost.tga")'), '');

assert.equal(run('v3CasSkinHtml()'), '', 'no picker for a settlement');
run('v3.info.skins = [S[1]]'); assert.equal(run('v3CasSkinHtml()'), '', 'nor when every faction wears the same');
run('v3.info.skins = S; v3.skin = 1');
const html = run('v3CasSkinHtml()');
assert.ok(/<select id="v3skinsel" onchange="v3SetSkin\(this.value\)"/.test(html));
assert.equal((html.match(/<option/g) || []).length, 4);
assert.ok(html.includes('FRANCE · gen') && html.includes('FRANCE · old'), 'two entries sharing a model are told apart');
run('v3.info.skins = S.slice(1, 3)');
assert.ok(!run('v3CasSkinHtml()').includes('· gen'), 'one entry needs no name');
console.log('PASS: a strat model wears its entry\'s sheet, and the picker picks the faction');
