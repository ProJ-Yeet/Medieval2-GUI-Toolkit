// The page finds a piece's group again by the same rule as armory.refind_group
// (test_armory_piece_refind.py), and re-points the project's pieces when a
// model is read whose groups moved (user report 2026-12-07, lindon_bladesmen:
// swords that were a pauldron, a helmet and a crest).
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const src = fs.readFileSync(path.join(root, 'web/js/armory.js'), 'utf8').replace(/\r\n/g, '\n');
const take = re => { const m = src.match(re); assert.ok(m, 'missing ' + re); return m[0]; };
const code = [
  take(/const armPieceWas = [^\n]+\n/),
  take(/function armRefindGroup\([\s\S]*?\n}\n/),
  take(/function armRefindPieces\([\s\S]*?\n}\n/),
].join('\n');
const proj = {objects: []};
const toasts = [];
let saved = 0;
const c = {armProj: () => proj, toast: m => toasts.push(m), armSave: () => saved++, tt: (id, a) => id + JSON.stringify(a || {})};
vm.createContext(c);
vm.runInContext(code + '\nthis.armPieceWas = armPieceWas;', c);

const ob = (index, name, mesh, triangles, fingerprint) => ({index, name, mesh, triangles, fingerprint});
const before = [ob(0, 'body', 'body_1', 3, 'B'), ob(1, 'primaryactive0', 'sword_01', 2, 'S'), ob(2, 'Legs', 'legs1', 4, 'L')];
const sword = c.armPieceWas(before[1]);
assert.equal(c.armRefindGroup(before, sword, 1), 1, 'an unchanged model keeps the place');

const after = [ob(0, 'horn', 'horn1', 5, 'H'), ob(1, 'Legs', 'legs1', 4, 'L'), ob(2, 'primaryactive0', 'sword_01', 2, 'S'), ob(3, 'body', 'body_1', 3, 'B')];
assert.equal(c.armRefindGroup(after, sword, 1), 2, 'the sword where it went, not the legs at its old place');
assert.equal(c.armRefindGroup([ob(0, 'Legs', 'legs1', 4, 'L'), ob(1, 'weapon', 'blade', 2, 'S')], sword, 0), 1, 'renamed in its file: by triangles');
assert.equal(c.armRefindGroup([ob(0, 'body', 'body_1', 3, 'B'), ob(1, 'primaryactive0', 'sword_01', 2, 'X')], sword, 0), 1, 'moved in its file: by names');
assert.equal(c.armRefindGroup([ob(0, 'body', 'body_1', 3, 'B')], sword, 1), -1, 'gone: left out');
const f2 = c.armPieceWas(ob(1, 'face', 'face2', 3, 'F'));
assert.equal(c.armRefindGroup([ob(0, 'face', 'face2', 3, 'F'), ob(1, 'face', 'face1', 3, 'F')], f2, 1), 0, 'identical twins: by name');

// the project: a recorded piece moves, a lost one goes to -1, an old one is stamped
proj.objects = [
  {id: 1, src: [{asset: 'K', group: 1, was: sword}]},
  {id: 2, src: [{asset: 'K', group: 2, was: c.armPieceWas(ob(2, 'shield0', 'shield_9', 7, 'Q'))}]},
  {id: 3, src: [{asset: 'K', group: 3}]},
  {id: 4, src: [{asset: 'OTHER', group: 1, was: sword}]},
];
c.armRefindPieces('K', {entry: 'lindon', objects: after});
assert.equal(proj.objects[0].src[0].group, 2);
assert.equal(proj.objects[1].src[0].group, -1);
assert.equal(proj.objects[2].src[0].was.mesh, 'body_1', 'an old piece is stamped with what it reads now');
assert.equal(proj.objects[3].src[0].group, 1, 'another model\'s pieces are not touched');
assert.equal(toasts.length, 1);
assert.ok(toasts[0].includes('"moved":1') && toasts[0].includes('"lost":1'));
assert.equal(saved, 1);

// read again unchanged: nothing said, nothing saved
c.armRefindPieces('K', {entry: 'lindon', objects: after});
assert.equal(toasts.length, 1);
assert.equal(saved, 1);
console.log('ok');
