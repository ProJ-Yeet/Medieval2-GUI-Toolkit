// Report R-20261220-D44E19 (2026-12-20, SSHIM): "Certain Horse Armors do not
// match the ones shown in game." SSHIM's heavy_boyars wears one sheet for
// hungary, poland and kievan_rus; its horse mount_russian_barded_horse dresses
// kievan_rus in blue and hungary in the brown rebel sheet. The unit is russia's
// and kievan_rus's. The card maker's texture choice stood for the sheet's FIRST
// faction (hungary), so the horse under a kievan_rus boyar came out brown; the
// viewer did the same from the rider's sheet. The game dresses the horse for
// the unit's owner, so the owner wearing the sheet decides.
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
const viewer = js('viewer3d.js'), anim = js('v3anim.js'), card = js('cardgen.js');

const sk = (rel, factions, exists = true) => ({rel, factions, exists});
// SSHIM's own rows, in the file's order
const rider = [sk('kiy', ['hungary', 'poland', 'kievan_rus']), sk('suz', ['england', 'venice']),
  sk('reb', ['merc', 'slave']), sk('nov', ['russia'])];
const horse = [sk('h_reb', ['england', 'serbia', 'hungary', 'poland', 'slave', 'merc']),
  sk('h_kie', ['russia']), sk('h_nov', ['kievan_rus'])];
const unit = {type: 'Heavy Boyars', factions: ['russia', 'kievan_rus']};

const c = {
  v3: null, console,
  ARM: {assets: new Map()},
  armAssetKey: a => `${a.mod}|${a.entry}`,
  tt: (k, o) => k + (o ? JSON.stringify(o) : ''), esc: s => String(s),
  cgField: (label, html) => html,
};
vm.createContext(c);
vm.runInContext([fn(viewer, 'v3SkinFor'), fn(viewer, 'v3Skin'), fn(anim, 'v3AnimMountSkin'),
  fn(card, 'cgOwnerSkin'), fn(card, 'cgTexHtml'), fn(card, 'cgTexLabel'),
  `const cgSkinOf = ${card.match(/const cgSkinOf = (f => .*?);\n/)[1]};`,
  `const cgOwnersOf = ${(card.match(/const cgOwnersOf = (u => .*?);\n/) || [, 'u => []'])[1]};`].join('\n'), c);

let n = 0;
const ok = (cond, what) => { assert(cond, what); n++; };

// the card maker: the texture choice for the shared sheet stands for the owner wearing it
c.CG_UNIT = {unit: unit.type, units: {list: [unit]}, skins: rider};
c.cg = () => ({texFaction: 'kievan_rus'});
const html = c.cgTexHtml();
ok(/<option value="kievan_rus"/.test(html), 'the shared sheet\'s choice is kievan_rus, the owner wearing it');
ok(!/<option value="hungary"/.test(html), 'not hungary, who does not own the unit');
ok(/<option value="kievan_rus" selected/.test(html), 'and it is the one shown picked for a kievan_rus card');
ok(/<option value="england"/.test(html), 'a sheet no owner wears keeps its first faction');

// the viewer: a rider looked at from his owners rides the owner's horse
c.v3 = {info: {skins: rider}, skin: 0, factions: ['russia', 'kievan_rus'], anim: null};
ok(c.v3AnimMountSkin({skins: horse}).rel === 'h_nov', 'the kievan_rus sheet rides the blue kievan_rus horse');
c.v3.skin = 3;
ok(c.v3AnimMountSkin({skins: horse}).rel === 'h_kie', 'the russia sheet rides the russia horse');
c.v3 = {info: {skins: rider}, skin: 0, anim: null};
ok(c.v3AnimMountSkin({skins: horse}).rel === 'h_reb', 'no owners known: the sheet\'s first faction, as before');

console.log(`test_mount_owner_skin_ui: ${n}/${n} passed`);
