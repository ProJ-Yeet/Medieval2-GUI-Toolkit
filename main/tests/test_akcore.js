/* Phase 149a: the keyframe editor's arithmetic (web/js/akcore.js) under node.

   1. The parts, limbs and twins of a man and of a horse, by bone name.
   2. The IK: a limb put where it is does not move, one put elsewhere gets there
      with its bones' lengths and its end's turn kept, too far is reached for.
   3. Filling in: through every key, no overshoot, no stop at a key passed on the
      way, each easing, a loop that closes.
   4. A clip: opened and left alone it is the action; one key over an action
      changes nothing at the ends; planted feet stay under moving hips; key
      poses follow a motion; a length, a loop, a mirror. */
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const c = {console, performance, document: {}, tt: x => x};
vm.createContext(c);
for(const f of ['v3anim.js', 'akcore.js'])
  vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'web', 'js', f), 'utf8'), c);
const K = vm.runInContext(`({parts:akPartsOf, chains:akChains, twins:akTwins, reach:akReach, value:akValue, open:akOpen, bake:akBake,
  key:akSetKey, drop:akDropKey, move:akMoveKey, at:akPoseAt, src:akSrc, length:akLength, loop:akLoop, blank:akBlank, poses:akKeyPoses, mirror:akMirror,
  frames:akFrames, keeping:akKeeping, fromWorld:akFromWorld, quat:akQuat, mul:akQMul, turn:akTurnQ, turnBone:akTurnBone, angle:akAngle, copy:akCopy,
  closes:akCloses, PARTS:AK_PARTS, world:v3aPoseOf, mat:v3aMat, sample:v3aSampleAt, take:akTake})`, c);
let n = 0;
const check = (label, ok) => { assert.ok(ok, label); n++; console.log('  [OK ] ' + label); };
const dist = (a, b) => Math.hypot(a[0]-b[0], a[1]-b[1], a[2]-b[2]);

/* a soldier's skeleton, MTW2_Swordsman's own names and places */
const MAN = [['Scene Root',-1,[0,0,0]],['bone_pelvis',0,[0,0,0]],['bone_RThigh',1,[.095,.001,0]],['bone_Rlowerleg',2,[.023,-.464,.014]],['bone_Rfoot',3,[.024,-.4,-.032]],
  ['bone_abs',1,[0,.212,0]],['bone_torso',5,[0,.212,0]],['bone_head',6,[0,.235,0]],['bone_jaw',7,[0,.011,-.003]],['bone_Rclavical',6,[.013,.13,-.027]],
  ['bone_Rupperarm',9,[.165,-.052,.003]],['bone_Relbow',10,[.302,.011,-.014]],['bone_Rhand',11,[.284,-.003,.026]],['bone_Lclavical',6,[-.01,.13,-.027]],
  ['bone_Lupperarm',13,[-.168,-.052,.003]],['bone_Lelbow',14,[-.302,.011,-.014]],['bone_Lhand',15,[-.284,-.003,.027]],['bone_LThigh',1,[-.095,.001,0]],
  ['bone_Llowerleg',17,[-.022,-.464,.023]],['bone_Lfoot',18,[-.025,-.399,-.041]],['bone_weapon01',12,[0,0,.05]]];
const id = Object.fromEntries(MAN.map((b, i) => [b[0], i]));
const bend = (ax, deg) => K.turn(ax, deg * Math.PI / 180);
/* a made-up action: `frames` long, the arms swinging, the knees bent, the hips going up and down and `ahead` */
function action(frames, ahead = 0, whole = 1){
  const times = Array.from({length: frames}, (_, i) => i / 20);
  return {times, bones: MAN.map(([name, parent, pivot], i) => {
    const rot = [], pos = [];
    for(let f = 0; f < frames; f++){
      const u = f / (frames - 1), s = Math.sin(u * Math.PI * 2 * whole);
      let q = [0,0,0,1], p = [0,0,0];
      if(i === id.bone_RThigh) q = bend([1,0,0], -20 + 25*s);
      if(i === id.bone_LThigh) q = bend([1,0,0], -20 - 25*s);
      if(i === id.bone_Rlowerleg || i === id.bone_Llowerleg) q = bend([1,0,0], 30);
      if(i === id.bone_Rupperarm) q = bend([0,0,1], -70 + 15*s);
      if(i === id.bone_Lupperarm) q = bend([0,0,1], 70 + 15*s);
      if(i === id.bone_Relbow) q = bend([0,1,0], -40);
      if(i === id.bone_Lelbow) q = bend([0,1,0], 40);
      if(i === id.bone_pelvis) p = [0, .95 + .03*s, ahead*u];
      rot.push(q); pos.push(p);
    }
    return {name, parent, pivot, rot, pos};
  })};
}
const open = (frames = 21, ahead, whole) => K.open(action(frames, ahead, whole), ['bone_weapon01']);
const err = (clip, a, b) => Math.max(...K.world(clip.bones, a).map((x, i) => dist(x.p, K.world(clip.bones, b)[i].p)));

console.log('\n1) the parts and limbs');
{
  const clip = open();
  check("a soldier's bones by part", JSON.stringify(clip.parts.slice(1)) === JSON.stringify(['body','legR','legR','legR','body','body','head','head','armR','armR','armR','armR','armL','armL','armL','armL','legL','legL','legL','armR']));
  check('his limbs: upper arm, elbow, hand, the weapon left out', JSON.stringify(clip.chains.armR) === JSON.stringify([10,11,12]) && JSON.stringify(clip.chains.legL) === JSON.stringify([17,18,19]));
  check('left and right are twins, the middle its own', clip.twins[id.bone_Rhand] === id.bone_Lhand && clip.twins[id.bone_LThigh] === id.bone_RThigh && clip.twins[id.bone_torso] === id.bone_torso);
  const horse = ['Scene Root:-1','bone_H_Saddle:0','bone_Spine:1','bone_Neck:2','bone_RightArm:2','bone_RightForeArm:4','bone_RightHand:5','bone_RightFingerBase:6','bone_Tail1:1','bone_LeftUpLeg:1','bone_LeftLeg:9','bone_LeftFoot:10','bone_LeftToeBase:11']
    .map(x => { const [name, p] = x.split(':'); return {name, parent: +p, pivot: [0,0,0]}; });
  const hp = K.parts(horse), hc = K.chains(horse, hp);
  check("a horse's: its legs, neck and tail", hp[3] === 'head' && hp[8] === 'body' && JSON.stringify(hc.armR) === '[5,6,7]' && JSON.stringify(hc.legL) === '[10,11,12]');
}

{
  const bow = ['Scene Root:-1','bone_pelvis:0','bone_lupperarm:1','bone_lelbow:2','bone_lhand:3','bone_bowoffset:4','bone_bowstring:5'].map(x => { const [name, p] = x.split(':'); return {name, parent: +p, pivot: [0,0,0]}; });
  const bp = K.parts(bow);
  check("an archer's bow goes with his hand and is no part of the arm's IK", bp[6] === 'armL' && JSON.stringify(K.chains(bow, bp).armL) === '[2,3,4]');
}

console.log('\n2) the IK');
{
  const clip = open(), pose = K.src(clip, 5), W = K.world(clip.bones, pose);
  for(const part of ['armR','armL','legR','legL']){
    const p = K.copy(pose), ch = clip.chains[part];
    K.reach(clip.bones, p, ch, W[ch[2]].p);
    assert.ok(err(clip, p, pose) < 1e-6 && Math.max(...p.map((b, i) => K.angle(b.q, pose[i].q))) < 2e-3, part);
  }
  check('a limb put where it is stays as it is, every bone', true);
  let worst = 0, len = 0, turned = 0;
  for(let k = 0; k < 400; k++){
    const part = ['armR','armL','legR','legL'][k % 4], ch = clip.chains[part], p = K.copy(pose);
    const r = i => Math.sin(k * 12.9898 + i * 78.233) , S = W[ch[0]].p;
    const target = [S[0] + r(1)*.3, S[1] + r(2)*.3, S[2] + r(3)*.3];
    if(dist(target, S) < .08) continue;
    K.reach(clip.bones, p, ch, target, null, k % 3 ? null : [r(4), r(5), r(6)]);
    const V = K.world(clip.bones, p);
    worst = Math.max(worst, dist(V[ch[2]].p, target));
    len = Math.max(len, Math.abs(dist(V[ch[0]].p, V[ch[1]].p) - dist(W[ch[0]].p, W[ch[1]].p)), ...p.map((b, i) => dist(b.p, pose[i].p)));
    turned = Math.max(turned, K.angle(K.quat(V[ch[2]].m), K.quat(W[ch[2]].m)));
  }
  check(`anywhere in reach is reached (${worst.toExponential(1)} m off at worst)`, worst < 1e-4);
  check("its bones keep their lengths and its end its turn", len < 1e-6 && turned < 1e-3);
  const far = K.copy(pose), ch = clip.chains.armR, S = W[ch[0]].p;
  K.reach(clip.bones, far, ch, [S[0] + 3, S[1], S[2]]);
  const V = K.world(clip.bones, far);
  check('out of reach, the arm is held straight at it', Math.abs(V[ch[2]].p[1] - S[1]) < .01 && V[ch[2]].p[0] - S[0] > .58);
  const pol = K.copy(pose); K.reach(clip.bones, pol, clip.chains.legR, W[id.bone_Rfoot].p, null, [2, .5, 0]);
  const kn = K.world(clip.bones, pol)[id.bone_Rlowerleg].p;
  check('a knee pulled out to the side goes there, the foot stays', kn[0] > W[id.bone_Rlowerleg].p[0] + .1 && dist(K.world(clip.bones, pol)[id.bone_Rfoot].p, W[id.bone_Rfoot].p) < 1e-4);
  const low = K.copy(pose);
  K.keeping(clip.bones, low, clip.chains, ['legR','legL'], p => { p[clip.hub].p[1] -= .15; });
  const L = K.world(clip.bones, low);
  check('hips lowered onto planted feet', Math.abs(L[clip.hub].p[1] - W[clip.hub].p[1] + .15) < 1e-6 && dist(L[id.bone_Lfoot].p, W[id.bone_Lfoot].p) < 1e-4);
  const straight = K.copy(pose); straight[id.bone_Rlowerleg].q = [0,0,0,1]; straight[id.bone_RThigh].q = [0,0,0,1];
  const SW = K.world(clip.bones, straight);
  K.reach(clip.bones, straight, clip.chains.legR, [SW[4].p[0], SW[4].p[1] + .2, SW[4].p[2]]);
  check('a straight leg bends its knee forward', K.world(clip.bones, straight)[3].p[2] > SW[3].p[2] + .1);
}

console.log('\n3) filling in');
{
  const cl = {n: 41, loop: false}, get = k => [k.v], val = (keys, f, clip = cl) => K.value(clip, keys, get, f)[0];
  const keys = [{f: 0, v: 0}, {f: 10, v: 1}, {f: 20, v: 2}, {f: 30, v: 2.1}, {f: 40, v: 0}];
  check('through every key', keys.every(k => Math.abs(val(keys, k.f) - k.v) < 1e-12));
  const all = Array.from({length: 41}, (_, f) => val(keys, f));
  check('no overshoot between keys', all.every((v, f) => { const a = keys[Math.min(3, Math.floor(f/10))].v, b = keys[Math.min(4, Math.floor(f/10)+1)].v; return v >= Math.min(a,b) - 1e-9 && v <= Math.max(a,b) + 1e-9; }));
  check('a key passed on the way is not stopped at', all[11] - all[10] > .06 && all[10] - all[9] > .06);
  check('it starts and ends softly', all[1] - all[0] < .05 && all[39] - all[40] < .1);
  const e = (ease, f) => val([{f: 0, v: 0, e: ease}, {f: 10, v: 1}], f);
  check('linear, slow start, slow end, hold', Math.abs(e('linear', 5) - .5) < 1e-9 && Math.abs(e('in', 5) - .25) < 1e-9 && Math.abs(e('out', 5) - .75) < 1e-9 && e('hold', 9) === 0 && e('hold', 10) === 1);
  check('before the first key and after the last it holds', val([{f: 10, v: 3}, {f: 20, v: 4}], 0) === 3 && val([{f: 10, v: 3}, {f: 20, v: 4}], 40) === 4);
  const ring = {n: 41, loop: true}, rk = [{f: 0, v: 0}, {f: 10, v: 1}, {f: 30, v: -1}], r = f => val(rk, f, ring);
  check('a loop closes, and runs on through its join', Math.abs(r(40) - r(0)) < 1e-9 && Math.abs((r(1) - r(0)) - (r(40) - r(39))) < .01 && r(1) - r(0) > .05);
  const qk = [{f: 0, v: bend([0,1,0], 0)}, {f: 10, v: bend([0,1,0], 80).map(x => -x)}], q = K.value(cl, qk, k => k.v, 5, true);
  check('turns go the short way and stay turns', Math.abs(Math.hypot(...q) - 1) < 1e-9 && Math.abs(K.angle(q, bend([0,1,0], 40))) < .02);
}

console.log('\n4) a clip');
{
  const data = action(21, .5), clip = K.open(data, ['bone_weapon01']), B = K.bake(clip);
  const same = (A, D) => A.bones.every((b, i) => b.rot.every((q, f) => K.angle(q, D.bones[i].rot[f]) < 1e-3) && b.pos.every((p, f) => dist(p, D.bones[i].pos[f]) < 1e-6));
  check('opened and left alone it is the action', B.times.length === 21 && same(B, data));
  clip.hold = {legR: true, legL: true};
  check('and with its feet kept in place', same(K.bake(clip), data));
  check('an even count of frames gets one more', K.open(action(20)).n === 21);

  const p = K.at(clip, 10); K.reach(clip.bones, p, clip.chains.armR, [.3, 1.6, .3 + p[clip.hub].p[2]]);
  K.key(clip, 10, p, ['armR']);
  check('the first key over an action gets one of no change at each end', JSON.stringify(clip.keys.armR.map(k => k.f)) === '[0,10,20]' && !clip.keys.body.length);
  check('the key is the pose', err(clip, K.at(clip, 10), p) < 1e-5);
  check('the ends are the action, the other limbs too', err(clip, K.at(clip, 0), K.src(clip, 0)) < 1e-6 && err(clip, K.at(clip, 20), K.src(clip, 20)) < 1e-6 && K.angle(K.at(clip, 10)[id.bone_Lupperarm].q, K.src(clip, 10)[id.bone_Lupperarm].q) < 1e-6);
  const h = f => K.world(clip.bones, K.at(clip, f))[id.bone_Rhand].p, s = f => K.world(clip.bones, K.src(clip, f))[id.bone_Rhand].p;
  check('in between it comes in and goes out', dist(h(5), s(5)) > .1 && dist(h(5), s(5)) < dist(h(10), s(10)) && dist(h(15), s(15)) < dist(h(10), s(10)));
  check("the weapon's bone is not keyed", clip.keys.armR.every(k => !k.b[id.bone_weapon01]));

  const sq = open(41, 0, 0); sq.hold = {legR: true, legL: true};
  const down = K.at(sq, 20); K.keeping(sq.bones, down, sq.chains, ['legR','legL'], q => { q[sq.hub].p[1] -= .25; });
  K.key(sq, 20, down, ['body','legR','legL']);
  const foot = f => K.world(sq.bones, K.at(sq, f)), f0 = foot(0);
  const slide = Math.max(...Array.from({length: 41}, (_, f) => dist(foot(f)[id.bone_Rfoot].p, f0[id.bone_Rfoot].p)));
  check(`a squat: the hips go down a quarter metre, the feet move ${(slide*1000).toFixed(2)} mm`, slide < 1e-3 && f0[1].p[1] - foot(20)[1].p[1] > .24);
  sq.hold = {};
  const loose = Math.max(...Array.from({length: 41}, (_, f) => dist(foot(f)[id.bone_Rfoot].p, f0[id.bone_Rfoot].p)));
  check(`filled in by angles alone they would slide ${(loose*1000).toFixed(0)} mm`, loose > 2 * slide && loose > .005);

  const walk = open(41, 1.2); walk.hold = {legR: true, legL: true};
  check('a cycle is known', K.closes(walk));
  K.loop(walk, true); K.poses(walk, .02, 40);
  const off = Math.max(...Array.from({length: 41}, (_, f) => err(walk, K.at(walk, f), K.src(walk, f))));
  check(`its key poses, ${K.frames(walk).length} of 41 frames, follow it within ${(off*1000).toFixed(0)} mm, and go ahead`, off < .021 && K.frames(walk).length <= 12 && Math.abs(walk.travel[1] - 1.2) < 1e-6);
  check('the loop closes', err(walk, K.at(walk, 0), K.at(walk, 40).map((b, i) => i === walk.hub ? {q: b.q, p: [b.p[0], b.p[1], b.p[2] - 1.2]} : b)) < 1e-5);

  const bl = open(21); K.blank(bl, K.src(bl, 0), 31);
  check('blank: one key, the same pose throughout', bl.n === 31 && JSON.stringify(K.frames(bl)) === '[0]' && err(bl, K.at(bl, 30), K.src(bl, 0)) < 1e-6);
  const up = K.at(bl, 10); up[id.bone_head].q = bend([1,0,0], 30); K.key(bl, 10, up, K.PARTS); K.key(bl, 30, K.at(bl, 0), K.PARTS);
  check('keyed at 10 and 30 it nods and comes back', K.angle(K.at(bl, 10)[7].q, bend([1,0,0], 30)) < 1e-6 && K.angle(K.at(bl, 30)[7].q, [0,0,0,1]) < 1e-6 && K.angle(K.at(bl, 20)[7].q, [0,0,0,1]) > .1);
  check('a key moved, and not past the end', K.move(bl, 10, 14, K.PARTS) === 14 && JSON.stringify(K.frames(bl)) === '[0,14,30]' && K.move(bl, 14, 99, ['head']) === 30);
  K.drop(bl, 30, K.PARTS);
  check('a key taken out', JSON.stringify(K.frames(bl)) === '[0,14]');
  K.length(bl, 61, true);
  check('twice as long, its keys stretched with it', bl.n === 61 && JSON.stringify(K.frames(bl)) === '[0,28]');
  K.length(bl, 20, false);
  check('cut to 20 it is 21, the keys past the end gone', bl.n === 21 && JSON.stringify(K.frames(bl)) === '[0]');
  const st = open(21, .5); K.length(st, 41, true);
  check('an action stretched keeps its poses', err(st, K.at(st, 20), K.src(open(21, .5), 10)) < 1e-6);

  const m = K.mirror(clip, p), mm = K.mirror(clip, m), wm = K.world(clip.bones, m), wp = K.world(clip.bones, p);
  check('mirrored, the left hand is where the right was; twice is once more itself', dist(wm[id.bone_Lhand].p, [-wp[id.bone_Rhand].p[0], wp[id.bone_Rhand].p[1], wp[id.bone_Rhand].p[2]]) < .02 && err(clip, mm, p) < 1e-6);
  const fw = K.fromWorld(clip, K.world(clip.bones, p), K.src(clip, 10));
  check('a pose given in the world comes back as itself', err(clip, fw, p) < 1e-5);
  const copy = JSON.parse(JSON.stringify(clip.keys)); clip.keys = copy;
  check('keys written out and read back are the same', err(clip, K.at(clip, 10), p) < 1e-5);
}
console.log(`\n${n} checks passed`);
