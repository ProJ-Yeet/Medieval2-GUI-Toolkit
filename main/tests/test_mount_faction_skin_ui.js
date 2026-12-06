// "Mounts also change their skin by faction" (2026-12-06). A mount's modeldb
// entry lists its sheets by faction, as a man's does, and the game dresses a
// unit's horse in its owner's. The viewer, the Armory and the card maker drew
// the mount in its first sheet whatever faction the rider wore.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const js = f => fs.readFileSync(path.join(__dirname, '..', 'web', 'js', f), 'utf8').replace(/\r\n/g, '\n');
// a top-level function, to the closing brace at the start of a line
const fn = (src, name) => {
  const m = src.match(new RegExp(`^(async )?function ${name}\\(.*?\\n\\}\\n`, 'ms'));
  assert(m, 'not found: ' + name);
  return m[0];
};
const viewer = js('viewer3d.js'), anim = js('v3anim.js'), armory = js('armory.js'), card = js('cardgen.js');

const sk = (rel, factions, exists = true) => ({rel, factions, exists});
const horse = [sk('h_generic', ['slave', 'merc']), sk('h_gone', ['england'], false), sk('h_eng', ['England', 'scotland']), sk('h_fr', ['france'])];
const rider = [sk('r_all', ['slave']), sk('r_eng', ['england']), sk('r_fr', ['france', 'milan'])];

const loads = [];
const c = {
  v3: null, console,
  ARM: {assets: new Map()},
  armAssetKey: a => `${a.mod}|${a.entry}`,
  armLoadSkin: async (a, live) => { loads.push([a.entry, a.skin || 0]); },
  armSave() {}, armPaintAssets() {}, cgDraw() {}, cg: () => c.card,
  v3LoadSkin() {}, v3Facts() {}, v3SwapState() {}, v3Gen: 0,
  v3AnimExtraSkin: (x, skin) => { x.drawn = skin.rel; },
};
vm.createContext(c);
vm.runInContext([fn(viewer, 'v3SkinFor'), fn(viewer, 'v3Skin'), fn(viewer, 'v3SetSkin'),
  fn(anim, 'v3AnimMountSkin'), fn(armory, 'armSetSkin'), fn(armory, 'armMountSkinFollow'),
  fn(card, 'cgSkinsLoad'), fn(card, 'cgTexPick'),
  `const cgSkinOf = ${card.match(/const cgSkinOf = (f => .*?);\n/)[1]};`].join('\n'), c);

let n = 0;
const ok = (cond, what) => { assert(cond, what); n++; };

// v3SkinFor: the first faction asked that a sheet on the disk lists, any case
ok(c.v3SkinFor(horse, ['england']) === 2, 'england finds its sheet, the missing one skipped, case ignored');
ok(c.v3SkinFor(horse, ['milan', 'france']) === 3, 'the first faction with a sheet wins');
ok(c.v3SkinFor(horse, ['venice']) === -1, 'no sheet for the faction: -1');
ok(c.v3SkinFor(horse, []) === -1 && c.v3SkinFor(null, ['france']) === -1, 'nothing asked or no skins: -1');

// the viewer: the mount follows the rider's skin, else the first sheet there is
c.v3 = {info: {skins: rider}, skin: 1, anim: null};
ok(c.v3AnimMountSkin({skins: horse}).rel === 'h_eng', 'an English rider rides an English horse');
c.v3.skin = 0;
ok(c.v3AnimMountSkin({skins: horse}).rel === 'h_generic', 'a rider whose factions the horse lacks: its first sheet');
ok(c.v3AnimMountSkin({skins: [sk('x', ['a'], false), sk('y', ['b'])]}).rel === 'y', 'the first sheet on the disk');
c.v3.anim = {mount: {x: {info: {skins: horse}}}};
c.v3SetSkin(2);
ok(c.v3.anim.mount.x.drawn === 'h_fr', 'picking the French skin redresses the mount loaded under him');

(async () => {
  // the Armory: the horse asset follows the rider's skin pick
  const R = {kind: 'entry', mod: 'M', entry: 'rider'}, H = {kind: 'entry', mod: 'M', entry: 'mount_h'};
  const project = {assets: [R, H]};
  c.armProj = () => project;
  c.armAnimMountOf = async key => key === 'M|rider' ? {row: {}, asset: H} : null;
  c.ARM.assets.set('M|rider', {asset: R, view: {skins: rider}});
  c.ARM.assets.set('M|mount_h', {asset: H, view: {skins: horse}});
  loads.length = 0;
  c.armSetSkin('M|rider', 1);
  await new Promise(r => setTimeout(r, 0));
  ok(H.skin === 2, 'the Armory horse takes the English sheet');
  ok(loads.some(([e, s]) => e === 'mount_h' && s === 2), 'and its sheet is loaded');

  // the card maker: the faction picked dresses the mount as well as the man
  c.CG_UNIT = {mod: 'M', entry: 'rider', skins: rider};
  c.cgAllObjects = () => [{src: [{asset: 'M|rider'}]}, {src: [{asset: 'M|mount_h'}]}];
  c.card = {};
  loads.length = 0;
  await c.cgTexPick('france');
  ok(loads.some(([e, s]) => e === 'rider' && s === 2), 'the card\'s man wears the French sheet');
  ok(loads.some(([e, s]) => e === 'mount_h' && s === 3), 'the card\'s horse wears the French sheet');
  loads.length = 0;
  await c.cgTexPick('venice');
  ok(loads.some(([e, s]) => e === 'mount_h' && s === 0), 'a faction the horse has no sheet for: its first');
  console.log(`test_mount_faction_skin_ui: ${n}/${n} passed`);
})().catch(e => { console.error(e); process.exit(1); });
