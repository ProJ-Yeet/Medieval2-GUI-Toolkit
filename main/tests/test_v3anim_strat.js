// "Strat models 3d viewer: hands stretched" (2026-12-30). How the game draws a
// skinned campaign map model (MODEL_FLEXI::open):
//   drawn = pose(bone) * (stored vertex * the entry's `scale`)
// with the vertex stored relative to its bone, the bone the node's NUMBER less
// one (out of range: the first), and the pose's places the skeleton's, already
// at the skeleton's own scale (0.7 on nearly every strat_ skeleton). The viewer
// took the vertices off the skeleton's bind instead of the model's, so a full
// size man was hung on a 0.7 skeleton, his hands 27 cm off their joints.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const c = {Math, Float32Array, Uint8Array, Map, Set};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'web', 'js', 'v3anim.js'), 'utf8'), c);
const near = (got, want, why) => [...got].forEach((v, i) =>
  assert.ok(Math.abs(v - want[i]) < 1e-5, `${why}: ${[...got].map(x => x.toFixed(4))} is not ${want}`));

const S = 0.7, H = Math.SQRT1_2;
const bone = (name, parent, pivot, rot) => ({name, parent, pivot: pivot.map(v => v * S), pos: [], rot: rot ? [rot] : []});
// the elbow bent a quarter turn about z
const anim = {times: [0], bones: [bone('Scene Root', -1, [0, 0, 0]), bone('bone_pelvis', 0, [0, 0, 0]),
  bone('bone_Relbow', 1, [0.5, 0.5, 0], [0, 0, H, H]), bone('bone_Rhand', 2, [0.3, 0, 0])]};
// the model at full size; one bone's name is cut short, as Tsardoms' princess has it
const bind = [[0, 0, 0], [0, 0, 0], [0.5, 0.5, 0], [0.8, 0.5, 0]];
const local = [[0.1, 0, 0], [0.1, 0, 0], [0.1, 0, 0], [0.1, 0, 0]];
const geo = {vertices: 4, bones: ['Scene Root', 'bone_pelvis', 'bone_Relbo', 'bone_Rhand'], bind, normals: null,
  positions: Float32Array.from(local.flatMap((v, i) => v.map((x, k) => x + bind[i][k]))),
  weights: Float32Array.from([1, 0, 1, 0, 1, 0, 1, 0]), joints: Uint8Array.from([0, 0, 1, 0, 2, 0, 3, 0])};

const bm = c.v3aBoneMap(geo.bones, anim, geo.bind);
assert.deepEqual([...bm.map], [1, 1, 2, 3], 'bones go by number, and the Scene Root with the first of them');
assert.equal(bm.missing.length, 0);

// drawn at the model's own size: the game's figure over the entry's scale
const draw = (scale, row) => {
  const out = new Float32Array(12), k = c.v3aFit({scale, skel_scale: S}, row);
  c.v3aSkin(geo, c.v3aScaled(c.v3aPose(anim, 0), k), c.v3aBind(anim), bm.map, out, null, [0, 0, 0]);
  return out;
};
// entry and skeleton at one scale: the hand is 0.3 from the elbow, turned up
near(draw(S, {path: 'a'}), [0.1, 0, 0, 0.1, 0, 0, 0.5, 0.6, 0, 0.5, 0.9, 0], 'same scale');
// a bishop: scale 1.2 on a 0.7 skeleton is what the game shows, joints nearer than his body asks
const j = S / 1.2;
near(draw(1.2, {path: 'a'}), [0.1, 0, 0, 0.1, 0, 0, 0.5 * j, 0.5 * j + 0.1, 0, 0.5 * j, 0.8 * j + 0.1, 0], 'an entry at another scale');
// a loose .cas keeps its full size, and the game scales it to the skeleton as it loads
assert.ok(Math.abs(c.v3aFit({scale: S, skel_scale: S}, {rel: 'animations/a.cas'}) - 1) < 1e-9, 'a loose action');
assert.equal(c.v3aFit(null, null), 1, 'a battle model is left as it was');
console.log('PASS: a strat model is skinned as the game skins it');
