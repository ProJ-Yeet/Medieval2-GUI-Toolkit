/* =========================================================================
   The keyframe editor's arithmetic (Phase 149a): keys on a skeleton's bones,
   the frames between them filled in, and the limbs' IK.

   No page and no GL in here, so tests/test_akcore.js runs it under node. The
   chaining of bones is v3anim.js's (v3aPoseOf, v3aSlerp), loaded with it.

   A POSE is one {q, p} a bone, local to its parent, as v3aSample gives it: a
   quaternion x y z w, and a place that is the pivot plus the key's offset.
   A CLIP is
     n      how many frames, always odd (the engine drops the last of an even
            count), 20 a second
     bones  [{name, parent, pivot}], parents first; locked marks a weapon's bone,
            which goes with the hand and is not saved
     src    the action it was opened from, a pose a frame
     map    which frame of src each frame of the clip is, fractions allowed
     mode   'over': a key is a difference from src's own frame, laid over it;
            'free': a key is the pose, and src is only looked at for the weapons
     start  the pose of a part with no key in 'free'
     keys   {part: [{f, e, b: {bone index: {q, p?}}}]}, by frame
     loop   the end runs into the start: the last frame is the first
     travel [x, z] a 'free' cycle moves ahead, added after everything else
     hold   {part: true}: the limb's end is kept in place between its keys
   A key's `e` is how the motion goes from it to the next.
   ========================================================================= */

const AK_FPS = 20;
const AK_PARTS = ['body', 'head', 'armR', 'armL', 'legR', 'legL'];
const AK_LIMBS = ['armR', 'armL', 'legR', 'legL'];
const AK_EASES = ['smooth', 'linear', 'in', 'out', 'hold'];

/* --- quaternions ---------------------------------------------------------- */

function akQMul(a, b){
  return [a[3]*b[0] + a[0]*b[3] + a[1]*b[2] - a[2]*b[1],
          a[3]*b[1] - a[0]*b[2] + a[1]*b[3] + a[2]*b[0],
          a[3]*b[2] + a[0]*b[1] - a[1]*b[0] + a[2]*b[3],
          a[3]*b[3] - a[0]*b[0] - a[1]*b[1] - a[2]*b[2]];
}
const akQInv = q => [-q[0], -q[1], -q[2], q[3]];
const akAdd = (a, b) => [a[0]+b[0], a[1]+b[1], a[2]+b[2]];
const akSub = (a, b) => [a[0]-b[0], a[1]-b[1], a[2]-b[2]];
const akScl = (a, k) => [a[0]*k, a[1]*k, a[2]*k];
const akDot = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
const akCross = (a, b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]];
const akLen = a => Math.hypot(a[0], a[1], a[2]);
const akUnit = a => { const l = akLen(a) || 1; return [a[0]/l, a[1]/l, a[2]/l]; };
const akT = m => [m[0], m[3], m[6], m[1], m[4], m[7], m[2], m[5], m[8]];

/* A row-major 3x3 back to a quaternion, by its largest part. */
function akQuat(m){
  const t = m[0] + m[4] + m[8];
  let q;
  if(t > 0){ const s = Math.sqrt(t + 1) * 2; q = [(m[7]-m[5])/s, (m[2]-m[6])/s, (m[3]-m[1])/s, s/4]; }
  else if(m[0] > m[4] && m[0] > m[8]){ const s = Math.sqrt(1 + m[0] - m[4] - m[8]) * 2; q = [s/4, (m[1]+m[3])/s, (m[2]+m[6])/s, (m[7]-m[5])/s]; }
  else if(m[4] > m[8]){ const s = Math.sqrt(1 + m[4] - m[0] - m[8]) * 2; q = [(m[1]+m[3])/s, s/4, (m[5]+m[7])/s, (m[2]-m[6])/s]; }
  else{ const s = Math.sqrt(1 + m[8] - m[0] - m[4]) * 2; q = [(m[2]+m[6])/s, (m[5]+m[7])/s, s/4, (m[3]-m[1])/s]; }
  return v3aQNorm(q);
}
/* A turn of `t` radians about a unit axis. */
const akTurnQ = (ax, t) => { const s = Math.sin(t/2); return [ax[0]*s, ax[1]*s, ax[2]*s, Math.cos(t/2)]; };
/* The shortest turn taking unit a onto unit b. */
function akSwing(a, b){
  const c = akDot(a, b);
  if(c < -0.999999){
    const o = Math.abs(a[0]) < 0.9 ? [1,0,0] : [0,1,0];
    return akTurnQ(akUnit(akCross(a, o)), Math.PI);
  }
  const x = akCross(a, b);
  return v3aQNorm([x[0], x[1], x[2], 1 + c]);
}
/* How far apart two turns are, in radians. */
const akAngle = (a, b) => 2 * Math.acos(Math.min(1, Math.abs(a[0]*b[0] + a[1]*b[1] + a[2]*b[2] + a[3]*b[3])));

/* --- a skeleton's parts and limbs ------------------------------------------ */

/* The part of the body a bone's name puts it in, '' for one no rule names. */
function akPartNamed(name){
  const n = (name || '').toLowerCase();
  const side = /^bone_?(right|r(?=thigh|lower|calf|foot|toe|clav|upper|fore|elbow|arm|hand|finger))/.test(n) ? 'R'
             : /^bone_?(left|l(?=thigh|lower|calf|foot|toe|clav|upper|fore|elbow|arm|hand|finger))/.test(n) ? 'L' : '';
  if(side) return (/thigh|lowerleg|calf|upleg|leg$|foot|toe/.test(n) ? 'leg' : 'arm') + side;
  return /head|jaw|eyebrow|neck/.test(n) ? 'head' : '';
}
/* Which part each bone is in; one no rule names goes with its parent (a bow with
   the hand, a tail with the body). */
function akPartsOf(bones){
  const out = [];
  bones.forEach(b => out.push(akPartNamed(b.name) || (b.parent > 0 ? out[b.parent] : 'body')));
  return out;
}

/* Each limb's two bones and its end, [a, b, end]: the last bone of the limb and
   the two above it (upper arm, elbow, hand; on a horse the last three). An
   archer's own skeleton has a bow and a sling under his hands: not the limb's. */
function akChains(bones, parts){
  const out = {};
  for(const part of AK_LIMBS){
    let end = -1, deep = -1;
    bones.forEach((b, i) => {
      if(akPartNamed(b.name) !== part || b.locked) return;
      let d = 0; for(let k = i; k > 0; k = bones[k].parent) d++;
      if(d > deep){ deep = d; end = i; }
    });
    const b = end >= 0 ? bones[end].parent : -1, a = b > 0 ? bones[b].parent : -1;
    if(a > 0 && parts[b] === part && parts[a] === part) out[part] = [a, b, end];
  }
  return out;
}

/* The bone on the other side of each bone, itself for the ones in the middle. */
function akTwins(bones){
  const at = new Map(bones.map((b, i) => [(b.name || '').toLowerCase(), i]));
  return bones.map((b, i) => {
    const n = (b.name || '').toLowerCase();
    for(const [x, y] of [['right', 'left'], ['left', 'right'], ['r', 'l'], ['l', 'r']]){
      const m = n.replace(new RegExp('^(bone_?)' + x), '$1' + y);
      if(m !== n && at.has(m)) return at.get(m);
    }
    return i;
  });
}

/* --- the IK ----------------------------------------------------------------- */

const akCopy = pose => pose.map(b => ({q: b.q.slice(), p: b.p.slice()}));
const akHub = bones => Math.max(0, bones.findIndex(b => b.parent === 0));

/* Turn bone i, and all it carries, by the world turn `d`. */
function akTurnBone(bones, pose, i, d, world){
  const W = world || v3aPoseOf(bones, pose), par = bones[i].parent;
  const P = par >= 0 ? akQuat(W[par].m) : [0,0,0,1];
  pose[i].q = v3aQNorm(akQMul(akQMul(akQMul(akQInv(P), d), P), pose[i].q));
}

/* The limb [a, b, end] reaching for `target`, the elbow or knee toward `pole`
   (a place) or where it was, the end keeping `endM`, its turn in the world, or
   the one it had. Too far a target is reached for with the limb straight. */
function akReach(bones, pose, chain, target, endM, pole){
  const [a, b, e] = chain, W = v3aPoseOf(bones, pose);
  const S = W[a].p, E = W[b].p, H = W[e].p, keep = endM || W[e].m;
  const up = akSub(E, S), low = akSub(H, E), LA = akLen(up), LB = akLen(low);
  if(LA < 1e-6 || LB < 1e-6) return pose;
  const to = akSub(target, S), D = Math.max(Math.abs(LA-LB) + 1e-5, Math.min(LA+LB - 1e-5, akLen(to)));
  const was = akUnit(akSub(H, S)), dir = akLen(to) > 1e-6 ? akUnit(to) : was;
  const off = (v, d) => { const r = akSub(v, akScl(d, akDot(v, d))); return akLen(r) > 1e-4 ? akUnit(r) : null; };
  // the way it bends: toward the pole; else as it did, taken round with the limb
  let bent = off(up, was);
  if(!bent){                       // straight: a knee goes forward, an elbow back
    const hub = W[akHub(bones)].m, leg = /thigh|leg|foot/i.test(bones[a].name + bones[b].name);
    bent = off(v3aApply(hub, [0, 0, leg ? 1 : -1]), was) || off(v3aApply(hub, [0, 1, 0]), was) || off([1, 0, 0], was);
  }
  const side = (pole && off(akSub(pole, S), dir)) || akUnit(v3aApply(v3aMat(akSwing(was, dir)), bent));
  const along = (LA*LA - LB*LB + D*D) / (2*D), out = Math.sqrt(Math.max(0, LA*LA - along*along));
  const knee = akAdd(S, akAdd(akScl(dir, along), akScl(side, out)));
  // the upper bone: its line and the hinge it bends on, old onto new, so the
  // lower one only ever turns about that hinge
  const frame = (x, z) => { const h = akUnit(akCross(x, z)), y = akCross(h, x); return [x[0],y[0],h[0], x[1],y[1],h[1], x[2],y[2],h[2]]; };
  const uu = akUnit(up), nu = akUnit(akSub(knee, S));
  const flat = off(low, uu) ? frame(uu, low) : frame(uu, akScl(bent, -1));
  const Q = v3aMul(out > 1e-4 * LA ? frame(nu, akSub(akAdd(S, akScl(dir, D)), knee)) : v3aMul(v3aMat(akSwing(uu, nu)), flat), akT(flat));
  const A = v3aMul(Q, W[a].m), l1 = akUnit(v3aApply(Q, low));
  const B = v3aMul(v3aMat(akSwing(l1, akUnit(akSub(akAdd(S, akScl(dir, D)), knee)))), v3aMul(Q, W[b].m));
  const pa = bones[a].parent;
  pose[a].q = akQuat(v3aMul(akT(W[pa].m), A));
  pose[b].q = akQuat(v3aMul(akT(A), B));
  pose[e].q = akQuat(v3aMul(akT(B), keep));
  return pose;
}

/* Do `change` to the pose with the ends of the limbs in `held` put back where
   they were: hips lowered onto planted feet. */
function akKeeping(bones, pose, chains, held, change){
  const W = v3aPoseOf(bones, pose), was = held.filter(p => chains[p]).map(p => [chains[p], W[chains[p][2]]]);
  change(pose);
  for(const [ch, at] of was) akReach(bones, pose, ch, at.p, at.m);
  return pose;
}

/* --- filling in ----------------------------------------------------------------- */

/* The slope at a key between its neighbours, one number at a time: none at a
   turning point, else the mean that never passes either (Fritsch and Carlson),
   so a motion runs through its keys without stopping and never overshoots. */
function akSlope(v0, v1, v2, h0, h1){
  const d0 = (v1 - v0) / h0, d1 = (v2 - v1) / h1;
  if(d0 * d1 <= 0) return 0;
  const w0 = 2*h1 + h0, w1 = h1 + 2*h0;
  return (w0 + w1) / (w0/d0 + w1/d1);
}

/* The keys' value at frame f. `get(key)` gives a list of numbers, a turn when
   `quat`. Before the first key and after the last the value holds, or runs
   round when the clip loops. null: no key has it. */
function akValue(clip, keys, get, f, quat){
  const K = keys.length, span = clip.n - 1;
  if(!K) return null;
  const at = k => { const r = ((k % K) + K) % K; return {f: keys[r].f + Math.floor(k / K) * span, v: get(keys[r]), e: keys[r].e}; };
  let i = -1;
  while(i + 1 < K && keys[i+1].f <= f) i++;
  if(!clip.loop || K === 1){
    if(i < 0) return get(keys[0]).slice();
    if(i === K - 1) return get(keys[K-1]).slice();
  }
  const A = at(i), B = at(i + 1), h = B.f - A.f;
  if(h <= 0 || f === A.f) return A.v.slice();
  const u = (f - A.f) / h, e = A.e || 'smooth';
  if(e === 'hold') return A.v.slice();
  const near = (v, to) => quat && v.reduce((s, x, k) => s + x * to[k], 0) < 0 ? v.map(x => -x) : v;
  const b = near(B.v, A.v);
  let out;
  if(e !== 'smooth'){
    const w = e === 'in' ? u*u : e === 'out' ? 1 - (1-u)*(1-u) : u;
    out = quat ? v3aSlerp(A.v, b, w) : A.v.map((x, k) => x + (b[k] - x) * w);
  }else{
    const P = clip.loop || i > 0 ? at(i - 1) : null, N = clip.loop || i + 2 < K ? at(i + 2) : null;
    const pv = P && near(P.v, A.v), nv = N && near(N.v, b);
    const u2 = u*u, u3 = u2*u;
    out = A.v.map((x, k) => {
      const ma = P ? akSlope(pv[k], x, b[k], A.f - P.f, h) : 0, mb = N ? akSlope(x, b[k], nv[k], h, N.f - B.f) : 0;
      return (2*u3 - 3*u2 + 1)*x + (u3 - 2*u2 + u)*h*ma + (3*u2 - 2*u3)*b[k] + (u3 - u2)*h*mb;
    });
  }
  return quat ? v3aQNorm(out) : out;
}

/* --- a clip ------------------------------------------------------------------------ */

const akOdd = n => Math.max(3, Math.round(n) + (Math.round(n) % 2 ? 0 : 1));

/* The clip an action opens as: `data` is what the viewer plays, `locked` the
   names of the weapons' bones in it. */
function akOpen(data, locked){
  const lock = new Set((locked || []).map(n => n.toLowerCase()));
  const bones = data.bones.map(b => ({name: b.name, parent: b.parent, pivot: b.pivot.slice(), locked: lock.has((b.name || '').toLowerCase())}));
  const T = data.times || [], end = T.length ? T[T.length-1] : 0, m = Math.max(1, Math.round(end * AK_FPS) + 1);
  const src = [];
  for(let i = 0; i < m; i++) src.push(v3aSampleAt(data, i / AK_FPS));
  const clip = {n: akOdd(m), bones, src, map: [], mode: 'over', start: null, keys: {}, loop: false, travel: [0, 0], hold: {}};
  for(let i = 0; i < clip.n; i++) clip.map.push(Math.min(i, m - 1));
  for(const p of AK_PARTS) clip.keys[p] = [];
  return akRig(clip);
}
/* What is worked out from the bones and never saved. */
function akRig(clip){
  clip.parts = akPartsOf(clip.bones);
  clip.chains = akChains(clip.bones, clip.parts);
  clip.twins = akTwins(clip.bones);
  clip.hub = akHub(clip.bones);
  // four legs: the front ones hang under the hips too, where a man's arms reach out
  const at = v3aBind({bones: clip.bones}), low = p => clip.chains[p] && at[clip.chains[p][2]][1] < at[clip.hub][1] - .3;
  clip.quad = !!(low('armR') && low('legR'));
  return clip;
}

/* The opened action's own pose at a frame of the clip. */
function akSrc(clip, f){
  const x = clip.map[Math.max(0, Math.min(clip.n - 1, f))], i = Math.floor(x), u = x - i;
  const a = clip.src[i], b = clip.src[Math.min(i + 1, clip.src.length - 1)];
  return u < 1e-6 ? akCopy(a) : a.map((k, j) => ({q: v3aSlerp(k.q, b[j].q, u), p: k.p.map((v, c) => v + (b[j].p[c] - v) * u)}));
}
/* What a part looks like at a frame before any key: the action, or in 'free'
   the pose it was started from (the weapons are the action's either way). */
function akUnder(clip, f){
  const s = akSrc(clip, f);
  return clip.mode === 'over' || !clip.start ? s : s.map((b, i) => clip.bones[i].locked ? b : {q: clip.start[i].q.slice(), p: clip.start[i].p.slice()});
}
/* Every bone at a frame, the keys filled in between, before keeping in place. */
function akPlain(clip, f, under){
  const out = akCopy(under || akUnder(clip, f)), over = clip.mode === 'over';
  if(clip.loop && f === clip.n - 1) f = 0;
  clip.bones.forEach((b, i) => {
    if(b.locked || i === 0) return;
    const keys = clip.keys[clip.parts[i]];
    if(!keys.length) return;
    const q = akValue(clip, keys.filter(k => k.b[i]), k => k.b[i].q, f, true);
    if(q) out[i].q = over ? v3aQNorm(akQMul(out[i].q, q)) : q;
    if(i !== clip.hub) return;
    const p = akValue(clip, keys.filter(k => k.b[i] && k.b[i].p), k => k.b[i].p, f);
    if(p) out[i].p = over ? akAdd(out[i].p, p) : p;
  });
  return out;
}

/* Where each kept limb's end is at its own keys, in the world: in 'over' how far
   from the action's own. Filled in between, it is what the limb is solved to. */
function akHolds(clip){
  const out = {};
  for(const part of AK_LIMBS){
    if(!clip.hold[part] || !clip.chains[part]) continue;
    const e = clip.chains[part][2];
    out[part] = clip.keys[part].map(k => {
      const W = v3aPoseOf(clip.bones, akPlain(clip, k.f))[e];
      if(clip.mode !== 'over') return {f: k.f, e: k.e, p: W.p, q: akQuat(W.m)};
      const S = v3aPoseOf(clip.bones, akSrc(clip, k.f))[e];
      return {f: k.f, e: k.e, p: akSub(W.p, S.p), q: akQuat(v3aMul(W.m, akT(S.m)))};
    });
  }
  return out;
}

/* The clip's pose at one frame. `holds`: akHolds, when many frames are asked for. */
function akPoseAt(clip, f, holds){
  const pose = akPlain(clip, f), H = holds || akHolds(clip), g = clip.loop && f === clip.n - 1 ? 0 : f;
  let W0 = null;
  for(const part of Object.keys(H)){
    if(!H[part].length && !clip.keys.body.length) continue;          // nothing moves it
    if(H[part].some(k => k.f === g)) continue;                       // a key is as it was posed
    const ch = clip.chains[part], e = ch[2];
    let p = akValue(clip, H[part], k => k.p, f), q = akValue(clip, H[part], k => k.q, f, true);
    if(clip.mode === 'over' || !p){
      W0 = W0 || v3aPoseOf(clip.bones, akUnder(clip, f));
      p = p ? akAdd(W0[e].p, p) : W0[e].p;
      q = q ? akQMul(q, akQuat(W0[e].m)) : akQuat(W0[e].m);
    }
    akReach(clip.bones, pose, ch, p, v3aMat(v3aQNorm(q)));
  }
  if(clip.mode === 'free' && clip.n > 1){
    const u = f / (clip.n - 1);
    pose[clip.hub].p[0] += clip.travel[0] * u; pose[clip.hub].p[2] += clip.travel[1] * u;
  }
  return pose;
}

/* Every frame, in the form the viewer plays. */
function akBake(clip){
  const H = akHolds(clip), rot = clip.bones.map(() => []), pos = clip.bones.map(() => []), times = [];
  for(let f = 0; f < clip.n; f++){
    times.push(f / AK_FPS);
    akPoseAt(clip, f, H).forEach((b, i) => { rot[i].push(b.q); pos[i].push(akSub(b.p, clip.bones[i].pivot)); });
  }
  return {times, length: (clip.n - 1) / AK_FPS, bones: clip.bones.map((b, i) => ({name: b.name, parent: b.parent, pivot: b.pivot, rot: rot[i], pos: pos[i]}))};
}

/* --- keys --------------------------------------------------------------------------- */

const akKeyAt = (clip, part, f) => clip.keys[part].find(k => k.f === f);
const akFrames = clip => [...new Set(AK_PARTS.flatMap(p => clip.keys[p].map(k => k.f)))].sort((a, b) => a - b);

/* Key `pose` at frame f for `parts`. In 'over' a part's first key gets a key of
   no change at each end, so the change comes in and goes out again. */
function akSetKey(clip, f, pose, parts){
  if(clip.loop && f === clip.n - 1) f = 0;
  const under = clip.mode === 'over' ? akSrc(clip, f) : null, u = clip.n > 1 ? f / (clip.n - 1) : 0;
  for(const part of parts){
    const b = {}, none = {};
    clip.bones.forEach((bone, i) => {
      if(i === 0 || bone.locked || clip.parts[i] !== part) return;
      b[i] = {q: under ? v3aQNorm(akQMul(akQInv(under[i].q), pose[i].q)) : pose[i].q.slice()};
      none[i] = {q: [0,0,0,1]};
      if(i === clip.hub){
        b[i].p = under ? akSub(pose[i].p, under[i].p) : [pose[i].p[0] - clip.travel[0]*u, pose[i].p[1], pose[i].p[2] - clip.travel[1]*u];
        none[i].p = [0,0,0];
      }
    });
    if(!Object.keys(b).length) continue;
    const keys = clip.keys[part], old = akKeyAt(clip, part, f);
    if(old) old.b = b;
    else{
      if(under && !keys.length)
        for(const g of clip.loop ? [0] : [0, clip.n - 1]) if(g !== f) keys.push({f: g, e: 'smooth', b: JSON.parse(JSON.stringify(none))});
      const before = keys.filter(k => k.f < f).sort((x, y) => y.f - x.f)[0];
      keys.push({f, e: before && before.e !== 'hold' ? before.e : 'smooth', b});
    }
    keys.sort((x, y) => x.f - y.f);
  }
  return clip;
}
function akDropKey(clip, f, parts){
  for(const p of parts) clip.keys[p] = clip.keys[p].filter(k => k.f !== f);
}
/* The keys of `parts` at one frame moved to another, over any there. */
function akMoveKey(clip, from, to, parts){
  to = Math.max(0, Math.min(clip.n - 1 - (clip.loop ? 1 : 0), Math.round(to)));
  if(to === from) return from;
  for(const p of parts){
    if(!akKeyAt(clip, p, from)) continue;
    clip.keys[p] = clip.keys[p].filter(k => k.f !== to);
    akKeyAt(clip, p, from).f = to;
    clip.keys[p].sort((a, b) => a.f - b.f);
  }
  return to;
}
/* A new length in frames: the motion and its keys stretched with it, or the end
   cut off or held. */
function akLength(clip, n, stretch){
  n = akOdd(n);
  const was = clip.n, k = (n - 1) / (was - 1), map = clip.map;
  if(n === was) return clip;
  const at = x => { const i = Math.floor(x), j = Math.min(i + 1, was - 1); return map[i] + (map[j] - map[i]) * (x - i); };
  clip.map = Array.from({length: n}, (_, i) => at(Math.min(was - 1, stretch ? i / k : i)));
  for(const p of AK_PARTS){
    const by = new Map();
    for(const key of clip.keys[p]){
      const f = stretch || key.f === was - 1 && n > was && clip.mode === 'over' ? Math.round(key.f * k) : key.f;
      if(f < n && !by.has(f)) by.set(f, {...key, f});
    }
    clip.keys[p] = [...by.values()].sort((a, b) => a.f - b.f);
  }
  clip.n = n;
  return clip;
}
/* Loop on or off: a loop has one key where it closes, at the start. */
function akLoop(clip, on){
  clip.loop = !!on;
  if(on) for(const p of AK_PARTS){
    const last = clip.keys[p].find(k => k.f === clip.n - 1);
    if(!last) continue;
    clip.keys[p] = clip.keys[p].filter(k => k !== last);
    if(!clip.keys[p].some(k => k.f === 0)) clip.keys[p].unshift({...last, f: 0});
  }
  return clip;
}

/* A cycle: every bone ends turned as it started. */
function akCloses(clip){
  const a = clip.src[0], z = clip.src[clip.src.length - 1];
  return clip.src.length > 2 && a.every((b, i) => clip.bones[i].locked || akAngle(b.q, z[i].q) < 0.03);
}

/* --- started from nothing, or from a motion's key poses ------------------------------- */

function akBlank(clip, pose, n){
  clip.mode = 'free'; clip.start = akCopy(pose); clip.travel = [0, 0];
  for(const p of AK_PARTS) clip.keys[p] = [];
  if(n) akLength(clip, n, false);
  return akSetKey(clip, 0, pose, AK_PARTS);
}

/* The action as few whole poses that follow it: the ends, then again and again
   the frame a joint is furthest out at between each two keys, until none is more
   than `near` metres out or there are `most`; then the keys it follows as well
   without are taken back. */
function akKeyPoses(clip, near, most){
  const F = Array.from({length: clip.n}, (_, f) => akSrc(clip, f)), hub = clip.hub;
  const W = F.map(p => v3aPoseOf(clip.bones, p)), last = clip.n - 1;
  clip.mode = 'free'; clip.start = akCopy(F[0]);
  clip.travel = clip.loop ? [F[last][hub].p[0] - F[0][hub].p[0], F[last][hub].p[2] - F[0][hub].p[2]] : [0, 0];
  for(const p of AK_PARTS) clip.keys[p] = [];
  const put = f => akSetKey(clip, f, F[f], AK_PARTS);
  put(0);
  put(clip.loop ? Math.round(last / 2) : last);
  /* how far out frame f is */
  const out = (f, H) => {
    const P = v3aPoseOf(clip.bones, akPoseAt(clip, f, H));
    return P.reduce((d, b, i) => i && !clip.bones[i].locked ? Math.max(d, akLen(akSub(b.p, W[f][i].p))) : d, 0);
  };
  for(;;){
    const have = new Set(akFrames(clip));
    if(have.size >= most) break;
    const H = akHolds(clip);
    const worst = new Map();                  // the first key of a gap: [how far, which frame]
    let gap = 0;
    for(let f = 0; f < last; f++){
      if(have.has(f)){ gap = f; continue; }
      const d = out(f, H);
      if(d > (worst.get(gap) || [near])[0]) worst.set(gap, [d, f]);
    }
    if(!worst.size) break;
    [...worst.values()].sort((a, b) => b[0] - a[0]).slice(0, most - have.size).forEach(x => put(x[1]));
  }
  for(const f of akFrames(clip).slice(1, clip.loop ? undefined : -1)){
    const at = akFrames(clip), k = at.indexOf(f);
    if(at.length < 3) break;
    akDropKey(clip, f, AK_PARTS);
    // a key bends the motion as far as the second key either way
    const H = akHolds(clip), to = k + 2 < at.length ? at[k + 2] : last;
    for(let g = k > 1 ? at[k - 2] : 0; g < to; g++) if(out(g, H) > near){ put(f); break; }
  }
  return clip;
}

/* --- whole poses ------------------------------------------------------------------------ */

/* Left for right, across the middle. */
function akMirror(clip, pose){
  return pose.map((b, i) => {
    if(clip.bones[i].locked) return {q: b.q.slice(), p: b.p.slice()};
    const o = pose[clip.twins[i]];
    return {q: [o.q[0], -o.q[1], -o.q[2], o.q[3]], p: i === clip.hub ? [-b.p[0], b.p[1], b.p[2]] : b.p.slice()};
  });
}
/* The bones of `parts` from another pose. */
function akTake(clip, pose, from, parts){
  return pose.map((b, i) => !clip.bones[i].locked && parts.includes(clip.parts[i]) ? {q: from[i].q.slice(), p: from[i].p.slice()} : b);
}
/* A pose given in the world (crPoseOn's {m, p}) as this skeleton's own, the hips
   at the height that puts the lower foot where `pose` has its lower one. */
function akFromWorld(clip, W, pose){
  const out = pose.map((b, i) => {
    const par = clip.bones[i].parent;
    if(clip.bones[i].locked || i === 0 || !W[i] || par < 0) return {q: b.q.slice(), p: b.p.slice()};
    return {q: akQuat(v3aMul(akT(W[par].m), W[i].m)), p: b.p.slice()};
  });
  const feet = ['legR', 'legL'].map(p => clip.chains[p]).filter(Boolean).map(c => c[2]);
  if(feet.length){
    const low = q => { const w = v3aPoseOf(clip.bones, q); return Math.min(...feet.map(i => w[i].p[1])); };
    out[clip.hub].p[1] += low(pose) - low(out);
  }
  return out;
}
