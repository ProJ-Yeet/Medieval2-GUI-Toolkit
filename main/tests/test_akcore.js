/* Phase 149a: the keyframe editor's arithmetic (web/js/akcore.js) under node.

   1. The parts, limbs and twins of a man and of a horse, by bone name.
   2. The IK: a limb put where it is does not move, one put elsewhere gets there
      with its bones' lengths and its end's turn kept, too far is reached for.
   3. Filling in: through every key, no overshoot, no stop at a key passed on the
      way, each easing, a loop that closes.
   4. A clip: opened and left alone it is the action; one key over an action
      changes nothing at the ends; planted feet stay under moving hips; key
      poses follow a motion; a length, a loop, a mirror.
   5. Two hands on one weapon; the weapon's own bone; another action joined on;
      a project put on the same skeleton, on another order of bones, refused.
   6. A bone linked to another for a while, by keys; a weapon hidden for a while. */
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const c = {console, performance, document: {}, tt: x => x};
vm.createContext(c);
for(const f of ['v3anim.js', 'akcore.js'])
  vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'web', 'js', f), 'utf8'), c);
const K = vm.runInContext(`({parts:akPartsOf, chains:akChains, twins:akTwins, reach:akReach, value:akValue, open:akOpen, bake:akBake,
  key:akSetKey, drop:akDropKey, move:akMoveKey, at:akPoseAt, src:akSrc, length:akLength, loop:akLoop, blank:akBlank, poses:akKeyPoses, mirror:akMirror,
  frames:akFrames, keeping:akKeeping, fromWorld:akFromWorld, quat:akQuat, mul:akQMul, turn:akTurnQ, turnBone:akTurnBone, angle:akAngle, copy:akCopy,
  closes:akCloses, PARTS:AK_PARTS, world:v3aPoseOf, mat:v3aMat, sample:v3aSampleAt, take:akTake,
  grip:akGrip, rel:akRel, regrip:akRegrip, join:akJoin, framesOf:akFramesOf, squeeze:akSqueeze, project:akProjectOn, ALL:AK_ALL,
  link:akLinkKey, links:akLinksAt, targets:akTargets, linkable:akLinkable, in:akIn, order:akLinkOrder, hidden:akHidden, plain:akUnlinked, rows:akRows, hideBy:akHideBy, ease:akEaseAt, cut:akEaseCut, okEase:akEaseOk, stretches:akStretches, handles:akHandles, LIMIT:3})`, c);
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

console.log('\n5) both hands, the weapon, a join, a project');
{
  const W = (cl, f) => K.world(cl.bones, K.at(cl, f)), R = id.bone_Rhand, L = id.bone_Lhand;
  const rel = (cl, f) => K.rel(cl, W(cl, f)), srcRel = (cl, f) => K.rel(cl, K.world(cl.bones, K.src(cl, f)));
  const off = (a, b) => Math.max(dist(a.p, b.p), K.angle(a.q, b.q) / 5);
  // hands near each other in front of him, moving
  const two = () => { const d = action(21), cl = K.open(d, ['bone_weapon01']); cl.src = cl.src.map((p, f) => { K.reach(cl.bones, p, cl.chains.armR, [.05, 1.15 + .01*f, .35]); K.reach(cl.bones, p, cl.chains.armL, [-.05, 1.3 + .01*f, .35]); return p; }); return cl; };
  const g = two(); K.grip(g, true);
  check('both hands on, nothing keyed: the action', Array.from({length: 21}, (_, f) => err(g, K.at(g, f), K.src(g, f))).every(x => x < 1e-6));
  const p = K.at(g, 10), was = K.rel(g, K.world(g.bones, p));
  K.reach(g.bones, p, g.chains.armR, [.15, 1.4, .3]); K.regrip(g, p, was); K.key(g, 10, p, ['armR', 'armL']);
  let worst = Math.max(...Array.from({length: 21}, (_, f) => off(rel(g, f), srcRel(g, f))));
  check(`the right hand moved, the left keeps its hold on every frame (${(worst*1000).toFixed(2)} mm)`, worst < 1e-3 && dist(W(g, 10)[R].p, [.15, 1.4, .3]) < 1e-4);
  K.key(g, 5, (q => { K.reach(g.bones, q, g.chains.armR, [.2, 1.0, .3]); return q; })(K.at(g, 5)), ['armR']);
  worst = Math.max(...Array.from({length: 21}, (_, f) => off(rel(g, f), srcRel(g, f))));
  check('a key of the right hand alone: the left goes with it, on its own keys too', worst < 1e-3 && dist(W(g, 5)[R].p, [.2, 1, .3]) < 1e-4);
  const seen = Array.from({length: 21}, (_, f) => W(g, f)[L].p);
  K.grip(g, false);
  check('taken off again, the keys look as they did', g.keys.armL.every(k => !k.g && dist(W(g, k.f)[L].p, seen[k.f]) < 1e-4));
  K.grip(g, true);
  check('and on again', g.keys.armL.every(k => k.g && dist(W(g, k.f)[L].p, seen[k.f]) < 1e-4));
  const fr = two(); fr.loop = false; K.poses(fr, .02, 40); K.grip(fr, true);
  const h = K.at(fr, 12), hold = K.rel(fr, K.world(fr.bones, h)); K.reach(fr.bones, h, fr.chains.armR, [.1, 1.25, .4]); K.regrip(fr, h, hold); K.key(fr, 12, h, K.PARTS);
  check('with only keys making the motion as well', Array.from({length: 21}, (_, f) => dist(rel(fr, f).p, srcRel(fr, f).p)).every(x => x < .03) && dist(W(fr, 12)[R].p, [.1, 1.25, .4]) < 1e-4);

  const w = K.open(action(21), [], ['bone_weapon01']), wi = id.bone_weapon01;
  check('a weapon has a part of its own', w.parts[wi] === 'weapon' && w.keys.weapon.length === 0);
  const wp = K.at(w, 10); wp[wi].q = bend([1,0,0], 90); wp[wi].p = [0, 0, .25]; K.key(w, 10, wp, ['weapon']);
  check('turned and slid at one key, as it was at both ends, the man untouched', K.angle(K.at(w, 10)[wi].q, bend([1,0,0], 90)) < 1e-6 && dist(K.at(w, 10)[wi].p, [0,0,.25]) < 1e-9 && K.angle(K.at(w, 0)[wi].q, [0,0,0,1]) < 1e-6 && dist(K.at(w, 20)[wi].p, [0,0,.05]) < 1e-9 && dist(W(w, 10)[R].p, K.world(w.bones, K.src(w, 10))[R].p) < 1e-9);
  const gw = K.open(action(21), [], ['bone_weapon01']); K.grip(gw, true);
  const gp = K.at(gw, 10), gh = K.rel(gw, K.world(gw.bones, gp)), lw = K.world(gw.bones, gp)[L].p; gp[wi].q = bend([0,1,0], 12); K.regrip(gw, gp, gh); K.key(gw, 10, gp, ['weapon', 'armL']);
  check('the weapon turned in the right hand takes the left one with it', gw.lead === wi && dist(W(gw, 10)[L].p, lw) > .005 && Math.max(...Array.from({length: 21}, (_, f) => off(rel(gw, f), srcRel(gw, f)))) < 1e-3);
  const wb = K.open(action(21), [], ['bone_weapon01']); K.blank(wb, K.src(wb, 3)); K.key(wb, 10, wp, ['weapon']);
  check('laid over its own motion in a new animation too', K.angle(K.at(wb, 10)[wi].q, bend([1,0,0], 90)) < 1e-6 && K.angle(K.at(wb, 0)[wi].q, [0,0,0,1]) < 1e-6);

  const a = open(21, .5), more = K.framesOf(action(31, .8)), first = K.src(a, 5), end = K.at(a, 16);
  const start = K.join(a, more, 4);
  check('joined on: as long as both but for the blend, odd', start === 16 && a.n === 47 && a.mode === 'over' && !a.keys.body.length);
  check('the first plays as it did, the second as it does, from where he got to', err(a, K.at(a, 5), first) < 1e-6 && err(a, K.at(a, 30), more[14].map((b, i) => i === a.hub ? {q: b.q, p: [b.p[0], b.p[1], b.p[2] + end[a.hub].p[2] - more[0][a.hub].p[2]]} : b)) < 1e-6);
  const step = Math.max(...Array.from({length: 46}, (_, f) => dist(W(a, f)[1].p, W(a, f + 1)[1].p)));
  check(`no jump of the hips (${(step*100).toFixed(1)} cm a frame at most)`, step < .06);
  const cut = open(21, .5); check('end to end when asked', K.join(cut, more, 0) === 20 && cut.n === 51);

  const pr = open(41, 1.2); pr.hold = {legR: true, legL: true}; K.poses(pr, .02, 40);
  const file = cl => JSON.parse(JSON.stringify({bones: cl.bones.map(b => b.name), src: K.squeeze(cl.src), clip: {n: cl.n, map: cl.map, mode: cl.mode, start: cl.start, keys: cl.keys, loop: cl.loop, travel: cl.travel, hold: cl.hold, grip: cl.grip, hit: 7}}));
  const back = (to, f, same) => { const got = K.project(to, f, same); if(!got) return null; to.src = got.src; Object.assign(to, got.state); return to; };
  const same = back(open(11), file(pr), true);
  check('a project comes back as it was', same && same.hit === 7 && Array.from({length: 41}, (_, f) => err(pr, K.at(same, f), K.at(pr, f))).every(x => x < 1e-3));
  const over = open(21); const op = K.at(over, 10); K.reach(over.bones, op, over.chains.armR, [.3, 1.6, .3]); K.key(over, 10, op, ['armR']);
  const other = K.open((d => { const o = d.bones.pop(), at = 8; d.bones.splice(at, 0, {...o, name: 'bone_extra', parent: 7}); d.bones.forEach((b, i) => { if(i !== at && b.parent >= at) b.parent++; }); return d; })(action(21)), []);
  const moved = back(other, file(over));
  check('on a skeleton with its bones in another order, by name', moved && dist(K.world(moved.bones, K.at(moved, 10))[moved.bones.findIndex(b => b.name === 'bone_Rhand')].p, W(over, 10)[R].p) < 1e-3);
  const horse = K.open({times: [0, .05, .1], bones: [['Scene Root',-1],['bone_H_Saddle',0],['bone_RightArm',1],['bone_RightForeArm',2],['bone_RightHand',3]].map(([name, parent]) => ({name, parent, pivot: [0,.1,0], rot: [], pos: []}))}, []);
  check("not on a horse, nor a horse's on a man", K.project(horse, file(over)) === null && K.project(open(), file(horse)) === null);
  const bad = (what) => { const f = file(over); what(f); return K.project(open(), f) === null; };
  check('refused: nothing, no frames, a number that is none, a frame outside, a map past the end', K.project(open(), null) === null && K.project(open(), {}) === null && bad(f => { f.src = []; }) && bad(f => { f.src[3][5] = 'x'; }) && bad(f => { f.clip.keys.armR[0].f = 99; }) && bad(f => { f.clip.map[2] = 400; }) && bad(f => { f.clip.keys.armR[1].b[10].q = [1, null, 0, 0]; }) && bad(f => { f.clip.n = 1e9; }));
}

console.log('\n6) a bone linked, a weapon hidden');
{
  const wi = id.bone_weapon01, R = id.bone_Rhand, L = id.bone_Lhand, hub = id.bone_pelvis, thigh = id.bone_LThigh;
  const all = [...Array(21).keys()], armed = () => K.open(action(21, .4), [], ['bone_weapon01']);
  const W = (cl, f, own) => K.world(cl.bones, K.at(cl, f, null, own)), off = (a, b) => Math.max(dist(a.p, b.p), K.angle(a.q, b.q) / 5);
  const far = (cl, f, bone, to, want) => off(K.in(cl, K.at(cl, f), bone, to), want);

  const s = armed(), first = K.in(s, K.at(s, 0), wi, thigh);
  K.link(s, wi, 0, thigh, K.at(s, 0)); K.link(s, wi, 5, -1, K.at(s, 5), 4);
  check('a sword linked to the thigh stays on it to the frame it lets go', all.slice(0, 6).every(f => far(s, f, wi, thigh, first) < 1e-6));
  check('and is in the hand again so many frames on', all.slice(9).every(f => dist(W(s, f)[wi].p, W(s, f, true)[wi].p) < 1e-9));
  check('the man is as he was', all.every(f => s.bones.every((b, i) => i === wi || dist(W(s, f)[i].p, W(s, f, true)[i].p) < 1e-9)));
  const out = all.map(f => dist(W(s, f)[wi].p, W(s, f, true)[wi].p) / dist(W(s, 5)[wi].p, W(s, 5, true)[wi].p));
  check(`it goes back over those frames, not at once (${out.slice(5, 10).map(x => x.toFixed(2)).join(' ')})`, out[6] < 1 && out[6] > .6 && out[7] < out[6] && out[8] < out[7] && out[8] > .05 && out[9] < 1e-9);
  const snap = armed(); K.link(snap, wi, 0, thigh, K.at(snap, 0)); K.link(snap, wi, 10, -1, null, 0);
  check('over no frames: at once', far(snap, 9, wi, thigh, first) < 1e-6 && dist(W(snap, 10)[wi].p, W(snap, 10, true)[wi].p) < 1e-9 && far(snap, 12, wi, thigh, first) > .01);
  const g = armed(), stuck = W(g, 5)[wi].p; K.link(g, wi, 5, 0, K.at(g, 5));
  check('linked to the ground it stays where it was, while he goes on', all.slice(5).every(f => dist(W(g, f)[wi].p, stuck) < 1e-6) && dist(W(g, 20)[hub].p, W(g, 5)[hub].p) > .2);
  check('and is his own before', dist(W(g, 4)[wi].p, W(g, 4, true)[wi].p) < 1e-9);

  const h = armed(), lp = K.at(h, 6), at = K.in(h, lp, L, thigh); K.link(h, L, 6, thigh, lp);
  check('a hand linked: the arm goes along, as long as it was', all.slice(6).every(f => { const w = W(h, f), o = W(h, f, true), A = h.chains.armL; return (far(h, f, L, thigh, at) < 1e-3 || dist(w[A[0]].p, w[A[2]].p) > .58) && Math.abs(dist(w[A[0]].p, w[A[1]].p) - dist(o[A[0]].p, o[A[1]].p)) < 1e-6 && dist(w[A[0]].p, o[A[0]].p) < 1e-9; }));
  const m = armed(), a0 = K.at(m, 0); K.link(m, wi, 0, thigh, a0);
  const pushed = K.at(m, 10); pushed[wi].p = pushed[wi].p.map((v, k) => v + [.1, 0, 0][k]); const to = K.in(m, pushed, wi, thigh); K.link(m, wi, 10, thigh, pushed);
  check('a second key on the same bone slides it there, filled in between', far(m, 10, wi, thigh, to) < 1e-6 && far(m, 20, wi, thigh, to) < 1e-6 && far(m, 5, wi, thigh, to) > .02 && far(m, 5, wi, thigh, first) > .02);
  const sw = armed(); K.link(sw, wi, 0, thigh, K.at(sw, 0)); const seen = K.at(sw, 8); K.link(sw, wi, 8, L, seen);
  check('handed to another bone without a jump', dist(W(sw, 8)[wi].p, K.world(sw.bones, seen)[wi].p) < 1e-9 && all.slice(8).every(f => far(sw, f, wi, L, K.in(sw, seen, wi, L)) < 1e-6) && far(sw, 7, wi, thigh, first) < 1e-6);

  const two = armed(); K.link(two, L, 0, wi, K.at(two, 0)); const held = K.in(two, K.at(two, 0), L, wi); K.link(two, wi, 0, thigh, K.at(two, 0));
  check('one link on another, whichever was made first', all.every(f => far(two, f, wi, thigh, first) < 1e-6 && (far(two, f, L, wi, held) < 1e-3 || dist(W(two, f)[two.chains.armL[0]].p, W(two, f)[L].p) > .58)));
  const T = K.targets(two, wi, 5);
  check('nothing goes round in a circle: not to itself, not to a hand that hangs on it', !T.includes(wi) && !T.includes(L) && T.includes(0) && T.includes(thigh) && T.includes(R) && !K.targets(armed(), L, 5).includes(id.bone_Lupperarm));
  check('a hand or the head can be linked, not the hips or an elbow', K.linkable(s, L) && K.linkable(s, id.bone_head) && !K.linkable(s, hub) && !K.linkable(s, id.bone_Lelbow) && !K.linkable(s, 0));

  const gr = armed(); gr.src = gr.src.map(p => { K.reach(gr.bones, p, gr.chains.armR, [.05, 1.15, .35]); K.reach(gr.bones, p, gr.chains.armL, [-.05, 1.25, .35]); return p; }); K.grip(gr, true);
  const hold = K.rel(gr, K.world(gr.bones, K.src(gr, 12))); K.link(gr, wi, 5, id.bone_torso, K.at(gr, 5)); const body = K.at(gr, 5); K.reach(gr.bones, body, gr.chains.armR, [.3, 1, .2]);
  K.key(gr, 12, K.plain(gr, 12, body), ['armR']);
  check('both hands on a weapon that is linked: the left stays on it, the right goes', off(K.rel(gr, W(gr, 12)), hold) < 1e-3 && dist(W(gr, 12)[R].p, W(gr, 5)[R].p) > .1 && far(gr, 12, wi, id.bone_torso, K.in(gr, K.at(gr, 5), wi, id.bone_torso)) < 1e-6);

  const k = armed(); K.link(k, wi, 0, thigh, K.at(k, 0)); const p = K.at(k, 10), un = K.plain(k, 10, p);
  check('a key is of him without the link', dist(un[wi].p, K.src(k, 10)[wi].p) < 1e-9 && K.angle(un[wi].q, K.src(k, 10)[wi].q) < 1e-6);

  const hid = armed(), hide = (f, on) => { (hid.keys['hide:' + wi] = hid.keys['hide:' + wi] || []).push({f, e: 'hold', on}); };
  hide(5, true); hide(12, false);
  check('hidden from one key to the next, 100 m straight down whichever way the hand is turned', all.every(f => { const d = W(hid, f)[wi].p.map((v, i) => v - W(hid, f, true)[wi].p[i]); return f >= 5 && f < 12 ? Math.abs(d[0]) < 1e-9 && Math.abs(d[1] + 100) < 1e-9 && Math.abs(d[2]) < 1e-9 : dist(d, [0,0,0]) < 1e-12; }));
  check('and a key made meanwhile has it in the hand', dist(K.plain(hid, 8, K.at(hid, 8))[wi].p, K.src(hid, 8)[wi].p) < 1e-9);
  K.link(hid, wi, 0, thigh, K.at(hid, 0)); const same0 = armed(); K.link(same0, wi, 0, thigh, K.at(same0, 0));
  check('hidden while it is linked too', Math.abs(W(hid, 8)[wi].p[1] + 100 - K.world(hid.bones, K.at(same0, 8))[wi].p[1]) < 1e-6 && dist(K.plain(hid, 8, K.at(hid, 8))[wi].p, K.src(hid, 8)[wi].p) < 1e-9);

  const file = cl => JSON.parse(JSON.stringify({bones: cl.bones.map(b => b.name), src: K.squeeze(cl.src), clip: {n: cl.n, map: cl.map, mode: cl.mode, start: cl.start, keys: cl.keys, loop: cl.loop, travel: cl.travel, hold: cl.hold}}));
  const back = (to, f, same) => { const got = K.project(to, f, same); if(!got) return null; to.src = got.src; Object.assign(to, got.state); return to; };
  const same = back(armed(), file(hid), true);
  check('a project keeps both', same && all.every(f => dist(W(same, f)[wi].p, W(hid, f)[wi].p) < 1e-3));
  const none = back(open(21, .4), file(hid));
  check('on a man whose weapon has no bone to take hold of they are left out', none && K.rows(none).join() === K.ALL.join());
  const bad = what => { const f = file(s); what(f.clip.keys['link:' + wi]); return K.project(armed(), f) === null; };
  check('and refused with a number that is none', bad(x => { x[0].p[1] = null; }) && bad(x => { x[0].f = 40; }) && bad(x => { x[1].over = -1; }) && bad(x => { x[0].to = 'x'; }));
  K.length(s, 41, true);
  check('a new length takes them along', s.keys['link:' + wi].map(x => x.f).join() === '0,10');
  K.length(s, 9, false); K.move(s, 0, 3, ['link:' + wi]);
  check('cut short, moved and taken off like any key', s.keys['link:' + wi].map(x => x.f).join() === '3' && (K.drop(s, 3, ['link:' + wi]), K.rows(s).join() === K.ALL.join()));
  const pp = armed(); pp.loop = false; K.link(pp, wi, 0, thigh, K.at(pp, 0)); K.poses(pp, .02, 40);
  check("made into key poses, the link is still there and is no pose's key", pp.keys['link:' + wi].length === 1 && all.every(f => far(pp, f, wi, thigh, first) < .03));
  const j = armed(); K.link(j, wi, 0, thigh, K.at(j, 0)); const was = W(j, 8)[wi].p; K.join(j, K.framesOf(action(31)), 4);
  check('joined to another action, it is part of the motion', K.rows(j).join() === K.ALL.join() && dist(W(j, 8)[wi].p, was) < 1e-6);
}

console.log('\n7) curves of a key\'s own');
{
  const all = [...Array(21).keys()], near = (a, b, d = 1e-4) => Math.abs(a - b) < d, us = Array.from({length: 41}, (_, i) => i / 40);
  check('two handles on the line are even, and the others are what their presets are', us.every(u => near(K.ease([1/3, 1/3, 2/3, 2/3], u), u) && near(K.ease([1/3, 0, 2/3, 1/3], u), K.ease('in', u)) && near(K.ease([1/3, 2/3, 2/3, 1], u), K.ease('out', u))));
  check('from the one key to the other whatever the handles, and past it when they are', K.ease([.2, 1.3, .4, 1.3], 0) === 0 && K.ease([.2, 1.3, .4, 1.3], 1) === 1 && Math.max(...us.map(u => K.ease([.2, 1.3, .4, 1.3], u))) > 1.02);
  const e = [.7, .05, .9, .4], [a, b] = K.cut(e, .6), y = K.ease(e, .6);
  check('cut in two it is the same curve', us.every(u => near(u <= .6 ? K.ease(a, u / .6) * y : y + K.ease(b, (u - .6) / .4) * (1 - y), K.ease(e, u), 1e-3)));
  const turned = deg => { const p = K.at(open(), 0); p[id.bone_head].q = bend([1,0,0], deg); return p; }, cl = open(); K.blank(cl, turned(0)); K.key(cl, 20, turned(80), ['head']);
  const deg = f => K.angle(K.at(cl, f)[id.bone_head].q, bend([1,0,0], 0)) * 180 / Math.PI;
  cl.keys.head[0].e = e;
  check('the motion goes by it', all.every(f => near(deg(f), 80 * K.ease(e, f / 20), .02)) && deg(10) < 20);
  const was = all.map(deg); K.key(cl, 12, K.at(cl, 12), ['head']);
  check('a key put on it changes nothing, and each part can be changed by itself', cl.keys.head.length === 3 && all.every(f => near(deg(f), was[f], .15)) && Array.isArray(cl.keys.head[0].e) && Array.isArray(cl.keys.head[1].e));
  let S = K.stretches(cl, ['head']);
  check('its stretches, frame by frame', S.length === 2 && S[0].f === 0 && S[0].to === 12 && S[1].to === 20 && S[0].at.length === 13 && S.every(s => s.at[0] === 0 && s.at[s.at.length - 1] === 1) && near(S[0].at[6], deg(6) / deg(12), 1e-2));
  cl.keys.head.forEach(k => { k.e = 'smooth'; }); S = K.stretches(cl, ['head']);
  check('of a smooth one the way it really goes is measured, and its handles begin there', near(S[0].at[6], (deg(6) - deg(0)) / (deg(12) - deg(0)), 1e-3) && us.every(u => Math.abs(K.ease(K.handles(S[0]), u) - S[0].at[Math.round(u * 12)]) < .12));
  const loop = open(); loop.loop = true; K.key(loop, 5, turned(30), ['head']); K.key(loop, 15, turned(10), ['head']);
  S = K.stretches(loop, ['head']); check('in a loop the last one runs on into the first', S[S.length - 1].to === 20 + S[0].f);
  const wi = id.bone_weapon01, lk = K.open(action(21, .4), [], ['bone_weapon01']), p2 = K.at(lk, 10); K.link(lk, wi, 0, id.bone_LThigh, K.at(lk, 0)); p2[wi].p = [.2, 0, 0]; K.link(lk, wi, 10, id.bone_LThigh, p2); K.link(lk, wi, 15, -1, null, 4);
  S = K.stretches(lk, ['link:' + wi]); check('a link has one where it moves along on the same bone', S.length === 1 && S[0].f === 0 && S[0].to === 10);
  check('refused in a project: a handle outside its time, one that is no number', K.okEase(e) && K.okEase('in') && !K.okEase([1.2, 0, 1, 1]) && !K.okEase([0, null, 1, 1]) && !K.okEase([0, 0, 1]) && !K.okEase('x'));
}
console.log(`\n${n} checks passed`);
