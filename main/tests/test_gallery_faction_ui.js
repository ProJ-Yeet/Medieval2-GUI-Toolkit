// "I'm only provided the English mount despite requesting the Lithuanian one":
// a gallery tile wore the model's first skin whatever faction was wanted. The
// galleries now take a faction; a model with no skin for it says so.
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
const gallery = js('gallery.js'), transfer = js('transfer.js');
const skins = [{rel: 'eng', factions: ['england'], exists: true}, {rel: 'lit', factions: ['lithuania'], exists: true}];
const asked = [];
const c = {
  console, performance, GAL_EXT: '?', enc: encodeURIComponent, esc: s => String(s), state: {src: 'M', factionNames: {england: 'England', lithuania: 'Lithuania'}},
  gal: {models: new Map(), queue: [], seq: 0},
  api: {get: async () => ({lods: [{index: 0, exists: true}], skins})},
  fetch: async () => ({ok: true, arrayBuffer: async () => null}),
  v3Parse: () => ({min: [0, 0, 0], max: [1, 1, 1], groups: []}),
  galImage: async u => { asked.push(new URLSearchParams(u.split('?')[1]).get('rel')); return {}; },
  galParts: () => new Map(), galVaryOn: () => false, galRetry: (m) => { m.status = 'retry'; },
  tt: (k, p) => k + (p ? JSON.stringify(p) : ''), ttA: k => k, facLabel: f => c.state.factionNames[f] || f,
  foldCls: () => '',
};
vm.createContext(c);
vm.runInContext([fn(js('viewer3d.js'), 'v3SkinFor'), fn(gallery, 'galWant'), fn(gallery, 'galLoad'),
  fn(gallery, 'galFac'), fn(gallery, 'galFacHtml'), fn(transfer, 'mountSkinsUI')].join('\n'), c);
let n = 0;
const ok = (cond, what) => { assert(cond, what); n++; };

(async () => {
  const load = async fac => { const m = c.gal.models.get(c.galWant('M', 'horse', fac)); await c.galLoad(m, 0); return m; };
  asked.length = 0;
  let m = await load('');
  ok(m.status === 'ready' && asked[0] === 'eng' && !m.noSkin, 'no faction: the first skin, as before');
  m = await load('lithuania');
  ok(asked[1] === 'lit' && !m.noSkin, 'Lithuania wanted: Lithuania drawn');
  m = await load('venice');
  ok(asked[2] === 'eng' && m.noSkin, 'a faction with no skin: the first, and marked');
  ok(c.gal.models.size === 3, 'each is held on its own');

  ok(c.galFac() === '', 'nothing picked');
  c.state.galFac = 'lithuania';
  ok(c.galFac() === 'lithuania' && /value="lithuania" selected/.test(c.galFacHtml()), 'the pick is kept in the list');
  c.state.factionNames = {england: 'England'};
  ok(c.galFac() === '', 'a pick another mod has not got is dropped');

  const row = (skin, keys) => ({owner: 'lithuania', entry: 'h', reused: false, skin,
    choices: keys.map(k => ({key: k, entry: k.split('|')[0], faction: k.split('|')[1], texture: 'x/' + k + '.texture'}))});
  const html = c.mountSkinsUI({mount_skin_rows: [row('b|lithuania', ['b|lithuania', 'h|england'])]});
  ok(/data-fac="lithuania"/.test(html) && /value="b\|lithuania" selected/.test(html), 'the dialog offers each skin, the one used selected');
  ok(c.mountSkinsUI({mount_skin_rows: [row('h|merc', ['h|merc'])]}) === '', 'one skin: nothing to ask');
  ok(c.mountSkinsUI({mount_skin_rows: [{owner: 'a', reused: true, skin: '', choices: []}]}) === '' && c.mountSkinsUI({}) === '', 'a mount reused, or no row: nothing');
  console.log(`test_gallery_faction_ui: ${n}/${n} passed`);
})().catch(e => { console.error(e); process.exit(1); });
