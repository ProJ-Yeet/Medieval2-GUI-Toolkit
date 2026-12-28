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
     bones  [{name, parent, pivot}], parents first; `weapon` marks a weapon's own
            bone, which goes with the hand and is saved to the weapon's skeleton;
            `locked` one that is only shown
     src    the action it was opened from, a pose a frame
     map    which frame of src each frame of the clip is, fractions allowed
     mode   'over': a key is a difference from src's own frame, laid over it;
            'free': a key is the pose, and src is only looked at for the weapons
     start  the pose of a part with no key in 'free'
     keys   {part: [{f, e, b: {bone index: {q, p?}}, g?}]}, by frame. The part
            'weapon' is always laid over the action's own, in 'free' too.
            'link:7' and 'hide:7' are bone 7's own rows, by frame as well: what it
            is linked to from there, and whether it is hidden (see akLinksAt)
     loop   the end runs into the start: the last frame is the first
     travel [x, z] a 'free' cycle moves ahead, added after everything else
     hold   {part: true}: the limb's end is kept in place between its keys
     grip   both hands on the weapon: the left one's keys hold its place on it as
            well (`g`, in the axes of `lead`: the weapon's bone where the right hand
            has one, else that hand), and that is what is filled in
   A key's `e` is how the motion goes from it to the next: one of AK_EASES, or a
   curve of its own, [x1, y1, x2, y2] (see akEaseAt).
   ========================================================================= */

const AK_FPS = 20;
const AK_PARTS = ['body', 'head', 'armR', 'armL', 'legR', 'legL'];
const AK_ALL = [...AK_PARTS, 'weapon'];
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
  bones.forEach(b => out.push(b.weapon ? 'weapon' : akPartNamed(b.name) || (b.parent > 0 ? out[b.parent] : 'body')));
  return out;
}

/* A bone no pose of the body has: a weapon's. */
const akFixed = b => !!(b.locked || b.weapon);

/* Each limb's two bones and its end, [a, b, end]: the last bone of the limb and
   the two above it (upper arm, elbow, hand; on a horse the last three). An
   archer's own skeleton has a bow and a sling under his hands: not the limb's. */
function akChains(bones, parts){
  const out = {};
  for(const part of AK_LIMBS){
    let end = -1, deep = -1;
    bones.forEach((b, i) => {
      if(akPartNamed(b.name) !== part || akFixed(b)) return;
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

/* A curve of a key's own: how much of the way is done (y) after how much of the
   time (x), from 0, 0 to 1, 1 with a handle at each end, as in CSS. The handles'
   x stay within the time; their y may go past either end, and the motion does too. */
const akEaseOk = e => AK_EASES.includes(e) || Array.isArray(e) && e.length === 4 && e.every(Number.isFinite) && e[0] >= 0 && e[0] <= 1 && e[2] >= 0 && e[2] <= 1 && Math.abs(e[1]) <= 3 && Math.abs(e[3]) <= 3;
const akBez = (a, b, t) => 3*(1-t)*(1-t)*t*a + 3*(1-t)*t*t*b + t*t*t;
function akBezAt(e, u){                    // the curve's own t where its x is u
  let lo = 0, hi = 1;
  for(let i = 0; i < 40; i++){ const t = (lo + hi) / 2; if(akBez(e[0], e[2], t) < u) lo = t; else hi = t; }
  return (lo + hi) / 2;
}
/* How much of the way is done `u` of the way through the time; not for 'smooth',
   which goes by the keys on either side. */
const akEaseAt = (e, u) => u <= 0 ? 0 : u >= 1 ? 1 : Array.isArray(e) ? akBez(e[1], e[3], akBezAt(e, u)) : e === 'hold' ? 0 : e === 'in' ? u*u : e === 'out' ? 1 - (1-u)*(1-u) : u;
/* A curve cut in two at `u` of its time, each part a curve of its own. */
function akEaseCut(e, u){
  const t = akBezAt(e, u), mix = (a, b) => [a[0] + (b[0]-a[0])*t, a[1] + (b[1]-a[1])*t], P = [[0, 0], [e[0], e[1]], [e[2], e[3]], [1, 1]];
  const a = mix(P[0], P[1]), m = mix(P[1], P[2]), d = mix(P[2], P[3]), b = mix(a, m), c = mix(m, d), at = mix(b, c);
  const in01 = v => Math.max(0, Math.min(1, v)), y = v => Math.max(-3, Math.min(3, v));
  // a part that ends as high as it starts has no way to go: even
  const fit = (p, q, r, s) => Math.abs(s[1] - p[1]) < 1e-3 || s[0] - p[0] < 1e-6 ? 'linear' : [in01((q[0]-p[0]) / (s[0]-p[0])), y((q[1]-p[1]) / (s[1]-p[1])), in01((r[0]-p[0]) / (s[0]-p[0])), y((r[1]-p[1]) / (s[1]-p[1]))];
  return [fit(P[0], a, b, at), fit(at, c, d, P[3])];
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
    const w = akEaseAt(e, u);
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

/* What the viewer plays as a pose a frame. */
function akFramesOf(data){
  const T = data.times || [], end = T.length ? T[T.length-1] : 0, m = Math.max(1, Math.round(end * AK_FPS) + 1);
  return Array.from({length: m}, (_, i) => v3aSampleAt(data, i / AK_FPS));
}
/* The clip an action opens as: `data` is what the viewer plays, `locked` the
   names of the bones in it that are only shown, `weapon` of the weapons' own. */
function akOpen(data, locked, weapon){
  const set = l => new Set((l || []).map(n => n.toLowerCase())), lock = set(locked), arm = set(weapon), low = b => (b.name || '').toLowerCase();
  const bones = data.bones.map(b => ({name: b.name, parent: b.parent, pivot: b.pivot.slice(), locked: lock.has(low(b)), weapon: arm.has(low(b))}));
  const src = akFramesOf(data), m = src.length;
  const clip = {n: akOdd(m), bones, src, map: [], mode: 'over', start: null, keys: {}, loop: false, travel: [0, 0], hold: {}};
  for(let i = 0; i < clip.n; i++) clip.map.push(Math.min(i, m - 1));
  for(const p of AK_ALL) clip.keys[p] = [];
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
  // the weapon in the right hand; not one an action takes far off to hide it
  clip.lead = clip.chains.armR ? clip.chains.armR[2] : 0;
  const held = clip.bones.findIndex((b, i) => b.weapon && b.parent === clip.lead && clip.src.every(p => akLen(p[i].p) < .5));
  if(held > 0) clip.lead = held;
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
  return clip.mode === 'over' || !clip.start ? s : s.map((b, i) => akFixed(clip.bones[i]) ? b : {q: clip.start[i].q.slice(), p: clip.start[i].p.slice()});
}
/* Every bone at a frame, the keys filled in between, before keeping in place. */
function akPlain(clip, f, under){
  const out = akCopy(under || akUnder(clip, f));
  if(clip.loop && f === clip.n - 1) f = 0;
  clip.bones.forEach((b, i) => {
    if(b.locked || i === 0) return;
    const keys = clip.keys[clip.parts[i]], over = clip.mode === 'over' || b.weapon;
    if(!keys.length) return;
    const q = akValue(clip, keys.filter(k => k.b[i]), k => k.b[i].q, f, true);
    if(q) out[i].q = over ? v3aQNorm(akQMul(out[i].q, q)) : q;
    if(i !== clip.hub && !b.weapon) return;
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
    if(!clip.hold[part] || !clip.chains[part] || part === 'armL' && akGrips(clip)) continue;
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

/* Whether the left hand goes with the weapon in the right. */
const akGrips = clip => !!(clip.grip && clip.chains.armR && clip.chains.armL);
/* Where the left hand is and how it is turned in the weapon's own axes. */
function akRel(clip, W){
  const R = W[clip.lead], L = W[clip.chains.armL[2]], M = akT(R.m);
  return {p: v3aApply(M, akSub(L.p, R.p)), q: akQuat(v3aMul(M, L.m))};
}
/* The left hand put there again, the weapon where it is now. */
function akRegrip(clip, pose, rel){
  const R = v3aPoseOf(clip.bones, pose)[clip.lead];
  return akReach(clip.bones, pose, clip.chains.armL, akAdd(R.p, v3aApply(R.m, rel.p)), v3aMul(R.m, v3aMat(v3aQNorm(rel.q))));
}
/* A left arm key's hold on the weapon: in 'over' how far from the action's own. */
function akGripOf(clip, f, pose){
  const g = akRel(clip, v3aPoseOf(clip.bones, pose));
  if(clip.mode !== 'over') return g;
  const s = akRel(clip, v3aPoseOf(clip.bones, akSrc(clip, f)));
  return {p: akSub(g.p, s.p), q: akQMul(g.q, akQInv(s.q))};
}
/* Two hands on one weapon, on or off, the keys there are staying as they look. */
function akGrip(clip, on){
  const at = clip.keys.armL.map(k => akPoseAt(clip, k.f, null, true));
  clip.grip = !!on;
  clip.keys.armL.forEach((k, j) => {
    if(akGrips(clip)) k.g = akGripOf(clip, k.f, at[j]);
    else{ delete k.g; akSetKey(clip, k.f, at[j], ['armL']); }
  });
  return clip;
}

/* The clip's pose at one frame. `holds`: akHolds, when many frames are asked for.
   `own`: as it is without any link or hiding. */
function akPoseAt(clip, f, holds, own){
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
  if(akGrips(clip) && ['body', 'armR', 'armL', 'weapon'].some(p => clip.keys[p].length)){
    const K = clip.keys.armL.filter(k => k.g);
    let p = akValue(clip, K, k => k.g.p, f), q = akValue(clip, K, k => k.g.q, f, true);
    if(clip.mode === 'over' || !p){
      const s = akRel(clip, W0 || v3aPoseOf(clip.bones, akUnder(clip, f)));
      p = p ? akAdd(s.p, p) : s.p;
      q = q ? akQMul(q, s.q) : s.q;
    }
    akRegrip(clip, pose, {p, q});
  }
  if(clip.mode === 'free' && clip.n > 1){
    const u = f / (clip.n - 1);
    pose[clip.hub].p[0] += clip.travel[0] * u; pose[clip.hub].p[2] += clip.travel[1] * u;
  }
  return own ? pose : akHidePose(clip, f, akLinkPose(clip, f, pose));
}

/* --- a bone linked to another for a while, a weapon hidden for a while ---------------- */

const AK_DEEP = 100;               // how far under the ground, in metres
const akTrackOf = part => { const m = /^(link|hide):(\d+)$/.exec(part); return m && {kind: m[1], bone: +m[2]}; };
const akTracks = (clip, kind) => Object.keys(clip.keys).filter(p => akTrackOf(p) && (!kind || akTrackOf(p).kind === kind));
/* Every row of keys there is: the parts of the body, then the links and the hiding. */
const akRows = clip => [...AK_ALL, ...akTracks(clip)];

/* The stretches between the keys of a row, for its curve: {f, to, e, at}, `at` how
   much of the way is done on each frame from f to `to`. For a key that goes
   smoothly on that is measured: how far the row's bones are from it, of how far
   they go. `parts` is one row, or all of them, whose keys' frames count together. */
function akStretches(clip, parts){
  const rows = parts.filter(p => (clip.keys[p] || []).length && !/^hide/.test(p)), out = [];
  const at = [...new Set(rows.flatMap(p => clip.keys[p].map(k => k.f)))].sort((a, b) => a - b);
  if(clip.loop && at.length > 1) at.push(clip.n - 1 + at[0]);
  const once = {n: clip.n}, gets = rows.flatMap(p => {
    const K = clip.keys[p], link = /^link/.test(p), on = link ? K.filter(k => k.to >= 0) : K, c = link ? once : clip;
    if(link) return [[f => akValue(c, on, k => k.q, f, true), true], [f => akValue(c, on, k => k.p, f), false]];
    return [...new Set(on.flatMap(k => Object.keys(k.b)))].flatMap(i => {
      const have = on.filter(k => k.b[i]), place = have.filter(k => k.b[i].p);
      return [[f => akValue(c, have, k => k.b[i].q, f, true), true], ...(place.length ? [[f => akValue(c, place, k => k.b[i].p, f), false]] : [])];
    });
  });
  for(let j = 0; j + 1 < at.length; j++){
    const f = at[j], to = at[j + 1], n = to - f, keys = rows.map(p => clip.keys[p].find(k => k.f === f)).filter(Boolean), key = keys[0];
    // unlinked, or linked to another bone next: nothing is filled in
    if(rows.length === 1 && /^link/.test(rows[0])){ const next = clip.keys[rows[0]].find(k => k.f === to); if(key.to < 0 || !next || next.to !== key.to) continue; }
    let done = Array.from({length: n + 1}, (_, i) => akEaseAt(key.e, i / n));
    if(key.e === 'smooth' || !key.e){
      const wrap = x => clip.loop && x > clip.n - 1 ? x - (clip.n - 1) : x, far = (g, turn, a, b) => turn ? akAngle(a, b) : Math.hypot(...a.map((v, k) => v - b[k]));
      const all = gets.map(([g, turn]) => { const A = g(f), B = g(wrap(to)); return A && B ? [g, turn, A, far(g, turn, A, B)] : null; }).filter(x => x && x[3] > 1e-4), way = all.reduce((s, x) => s + x[3], 0);
      done = done.map((v, i) => i === 0 ? 0 : i === n ? 1 : way ? all.reduce((s, [g, turn, A]) => s + far(g, turn, A, g(wrap(f + i))), 0) / way : v*v*(3 - 2*v));
    }
    out.push({f, to, e: key.e || 'smooth', at: done});
  }
  return out;
}
/* A stretch's two handles, for one that has none yet those of the curve it goes by. */
function akHandles(s){
  if(Array.isArray(s.e)) return s.e;
  const n = s.at.length - 1, y = v => Math.max(-.5, Math.min(1.5, v));
  if(s.e === 'hold') return [1/3, 0, 1, 0];
  if(s.e === 'in') return [1/3, 0, 2/3, 1/3];
  if(s.e === 'out') return [1/3, 2/3, 2/3, 1];
  if(s.e === 'linear' || n < 2) return [1/3, 1/3, 2/3, 2/3];
  // the slope at an end, out of the first two frames, as if it bent evenly
  const slope = (a, b) => (4 * a - b) / 2 * n;
  return [1/3, y(slope(s.at[1], s.at[2]) / 3), 2/3, y(1 - slope(1 - s.at[n-1], 1 - s.at[n-2]) / 3)];
}

/* The limb a bone is the end of: linked, it takes the whole limb along by IK. */
const akLimbOf = (clip, i) => AK_LIMBS.find(p => clip.chains[p] && clip.chains[p][2] === i);
/* Any bone but the hips, which carry all the others, and the inside of a limb,
   which would come apart: its end is what is linked. */
const akLinkable = (clip, i) => i > 0 && i !== clip.hub && !clip.bones[i].locked && !AK_LIMBS.some(p => clip.chains[p] && clip.chains[p].indexOf(i) >= 0 && clip.chains[p][2] !== i);
/* A bone and all that hangs on it. */
function akUnderBone(clip, root){
  const out = new Set([root]);
  clip.bones.forEach((b, i) => { if(out.has(b.parent)) out.add(i); });
  return out;
}
/* The links in an order that has each done after those that move what it hangs on
   or is linked to; null when they go round in a circle. */
function akLinkOrder(clip, links){
  const left = links.map(l => { const p = akLimbOf(clip, l.bone), root = p ? clip.chains[p][0] : l.bone; return {l, moves: akUnderBone(clip, root), needs: [l.to, clip.bones[root].parent]}; }), out = [];
  if(left.some(x => x.moves.has(x.l.to))) return null;
  while(left.length){
    const i = left.findIndex(x => !left.some(y => y !== x && x.needs.some(b => y.moves.has(b))));
    if(i < 0) return null;
    out.push(left.splice(i, 1)[0].l);
  }
  return out;
}

/* The links there are at a frame. A key of a row 'link:<bone>' is
     {f, e, to, p, q}  from there on the bone keeps the place p and the turn q in the
                       axes of bone `to` (0: the ground), as if it hung there; the next
                       key on the same bone moves it along, filled in like any other
     {f, to: -1, over} there it lets go, and is back in its own motion `over` frames on
   Gives {bone, part, to, p, q, w, key}, w from 1, linked, down to 0, on its own. */
function akLinksAt(clip, f){
  if(clip.loop && f === clip.n - 1) f = 0;
  return akTracks(clip, 'link').map(part => {
    const K = clip.keys[part], i = K.filter(k => k.f <= f).length - 1;
    let on = i, w = 1;
    if(i < 0) return null;
    if(K[i].to < 0){
      const t = K[i].over > 0 ? (f - K[i].f) / K[i].over : 1;
      if(!i || t >= 1 || K[i - 1].to < 0) return null;
      on = i - 1; w = 1 - t * t * (3 - 2 * t);
    }
    let a = on, b = on;
    while(a > 0 && K[a - 1].to === K[on].to) a--;
    while(b + 1 < K.length && K[b + 1].to === K[on].to) b++;
    const run = K.slice(a, b + 1), once = {n: clip.n};
    return {bone: akTrackOf(part).bone, part, to: K[on].to, p: akValue(once, run, k => k.p, f), q: akValue(once, run, k => k.q, f, true), w, key: K[i]};
  }).filter(Boolean);
}
/* Where a bone is and how it is turned in another one's axes. */
function akIn(clip, pose, bone, to){
  const W = v3aPoseOf(clip.bones, pose), M = akT(W[to].m);
  return {p: v3aApply(M, akSub(W[bone].p, W[to].p)), q: akQuat(v3aMul(M, W[bone].m))};
}
/* The pose with the links of frame f put on it, but for the bone `skip`. */
function akLinkPose(clip, f, pose, skip){
  const on = akLinksAt(clip, f).filter(x => x.bone !== skip);
  if(!on.length) return pose;
  // both hands on the weapon: the left one goes where the weapon is taken
  const left = akGrips(clip) && akUnderBone(clip, clip.chains.armL[0]);
  const rel = left && !left.has(skip) && !on.some(x => left.has(x.bone) || left.has(x.to)) ? akRel(clip, v3aPoseOf(clip.bones, pose)) : null;
  for(const x of akLinkOrder(clip, on) || on){
    const W = v3aPoseOf(clip.bones, pose), T = W[x.to], own = W[x.bone], part = akLimbOf(clip, x.bone);
    let p = akAdd(T.p, v3aApply(T.m, x.p)), q = v3aQNorm(akQMul(akQuat(T.m), x.q));
    if(x.w < 1){ p = own.p.map((v, k) => v + (p[k] - v) * x.w); q = v3aSlerp(akQuat(own.m), q, x.w); }
    if(part){ akReach(clip.bones, pose, clip.chains[part], p, v3aMat(q)); continue; }
    const P = W[clip.bones[x.bone].parent], M = akT(P.m);
    pose[x.bone] = {q: akQuat(v3aMul(M, v3aMat(q))), p: v3aApply(M, akSub(p, P.p))};
  }
  return rel ? akRegrip(clip, pose, rel) : pose;
}
/* A bone linked at frame f, to a bone or let go (to: -1), as `pose` has it. */
function akLinkKey(clip, bone, f, to, pose, over){
  if(clip.loop && f === clip.n - 1) f = 0;
  const part = 'link:' + bone, keys = (clip.keys[part] || []).filter(k => k.f !== f);
  keys.push(to < 0 ? {f, e: 'smooth', to: -1, over} : {f, e: 'smooth', to, ...akIn(clip, pose, bone, to)});
  clip.keys[part] = keys.sort((x, y) => x.f - y.f);
  return clip;
}
/* What a bone can be linked to at frame f: 0 is the ground. */
const akTargets = (clip, bone, f) => { if(!akLinkable(clip, bone)) return []; const on = akLinksAt(clip, f).filter(x => x.bone !== bone); return clip.bones.map((b, i) => i).filter(i => !clip.bones[i].locked && akLinkOrder(clip, [...on, {bone, to: i}])); };

/* Whether a weapon's bone is hidden at a frame. */
const akHidden = (clip, bone, f) => { const k = (clip.keys['hide:' + bone] || []).filter(k => k.f <= (clip.loop && f === clip.n - 1 ? 0 : f)).pop(); return !!(k && k.on); };
/* How far each hidden weapon is taken off in a pose, in its hand's axes: straight
   down in the world, whichever way the hand is turned. */
function akHideBy(clip, f, pose){
  const out = [];
  for(const part of akTracks(clip, 'hide')){
    const i = akTrackOf(part).bone;
    if(akHidden(clip, i, f)) out.push([i, v3aApply(akT(v3aPoseOf(clip.bones, pose)[clip.bones[i].parent].m), [0, -AK_DEEP, 0])]);
  }
  return out;
}
const akShift = (pose, by, k) => { for(const [i, v] of by) pose[i].p = akAdd(pose[i].p, akScl(v, k)); return pose; };
const akHidePose = (clip, f, pose) => akShift(pose, akHideBy(clip, f, pose), 1);

/* A pose of frame f as a key has it: nothing hidden, and the bones the links move
   where they would be without; `skip`, a linked bone, left as it is. */
function akUnlinked(clip, f, pose, skip){
  const out = akShift(akCopy(pose), akHideBy(clip, f, pose), -1), on = akLinksAt(clip, f).filter(x => x.bone !== skip);
  if(!on.length) return out;
  const own = akPoseAt(clip, f, null, true), rel = akGrips(clip) ? akRel(clip, v3aPoseOf(clip.bones, out)) : null, armL = akGrips(clip) && akUnderBone(clip, clip.chains.armL[0]);
  for(const x of on) for(const i of clip.chains[akLimbOf(clip, x.bone)] || [x.bone]) out[i] = {q: own[i].q.slice(), p: own[i].p.slice()};
  return rel && !on.some(x => armL.has(x.bone) || armL.has(x.to)) ? akRegrip(clip, out, rel) : out;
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

const akKeyAt = (clip, part, f) => (clip.keys[part] || []).find(k => k.f === f);
const akFrames = (clip, parts) => [...new Set((parts || akRows(clip)).flatMap(p => clip.keys[p].map(k => k.f)))].sort((a, b) => a - b);

/* Key `pose` at frame f for `parts`. In 'over' a part's first key gets a key of
   no change at each end, so the change comes in and goes out again. */
function akSetKey(clip, f, pose, parts){
  if(clip.loop && f === clip.n - 1) f = 0;
  const own = clip.mode === 'over' || parts.includes('weapon') ? akSrc(clip, f) : null, u = clip.n > 1 ? f / (clip.n - 1) : 0;
  for(const part of parts){
    const b = {}, none = {}, under = clip.mode === 'over' || part === 'weapon' ? own : null;
    const g = part === 'armL' && akGrips(clip) ? akGripOf(clip, f, pose) : undefined;
    clip.bones.forEach((bone, i) => {
      if(i === 0 || bone.locked || clip.parts[i] !== part) return;
      b[i] = {q: under ? v3aQNorm(akQMul(akQInv(under[i].q), pose[i].q)) : pose[i].q.slice()};
      none[i] = {q: [0,0,0,1]};
      if(i === clip.hub || bone.weapon){
        b[i].p = under ? akSub(pose[i].p, under[i].p) : [pose[i].p[0] - clip.travel[0]*u, pose[i].p[1], pose[i].p[2] - clip.travel[1]*u];
        none[i].p = [0,0,0];
      }
    });
    if(!Object.keys(b).length) continue;
    const keys = clip.keys[part], old = akKeyAt(clip, part, f);
    if(old){ old.b = b; if(g) old.g = g; else delete old.g; }
    else{
      if(under && !keys.length)
        for(const at of clip.loop ? [0] : [0, clip.n - 1]) if(at !== f) keys.push({f: at, e: 'smooth', b: JSON.parse(JSON.stringify(none)), ...(g && {g: {p: [0,0,0], q: [0,0,0,1]}})});
      const before = keys.filter(k => k.f < f).sort((x, y) => y.f - x.f)[0], next = keys.filter(k => k.f > f).sort((x, y) => x.f - y.f)[0];
      let e = before && before.e !== 'hold' ? before.e : 'smooth';
      if(Array.isArray(e)){                      // a key on a curve: the curve goes on through it
        const to = next ? next.f : clip.loop ? clip.n - 1 + keys.reduce((m, k) => Math.min(m, k.f), clip.n) : 0;
        if(to) [before.e, e] = akEaseCut(e, (f - before.f) / (to - before.f)); else e = 'smooth';
      }
      keys.push({f, e, b, ...(g && {g})});
    }
    keys.sort((x, y) => x.f - y.f);
  }
  return clip;
}
function akDropKey(clip, f, parts){
  for(const p of parts){
    clip.keys[p] = clip.keys[p].filter(k => k.f !== f);
    if(akTrackOf(p) && !clip.keys[p].length) delete clip.keys[p];
  }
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
  for(const p of akRows(clip)){
    const by = new Map(), end = !akTrackOf(p) && (clip.mode === 'over' || p === 'weapon');
    for(const key of clip.keys[p]){
      const f = stretch || key.f === was - 1 && n > was && end ? Math.round(key.f * k) : key.f;
      if(f < n && !by.has(f)) by.set(f, {...key, f});
    }
    clip.keys[p] = [...by.values()].sort((a, b) => a.f - b.f);
    if(akTrackOf(p) && !by.size) delete clip.keys[p];
  }
  clip.n = n;
  return clip;
}
/* Loop on or off: a loop has one key where it closes, at the start. */
function akLoop(clip, on){
  clip.loop = !!on;
  if(on) for(const p of AK_ALL){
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
  return clip.src.length > 2 && a.every((b, i) => akFixed(clip.bones[i]) || akAngle(b.q, z[i].q) < 0.03);
}

/* --- started from nothing, or from a motion's key poses ------------------------------- */

function akNoKeys(clip){ clip.keys = {}; for(const p of AK_ALL) clip.keys[p] = []; }

function akBlank(clip, pose, n){
  clip.mode = 'free'; clip.start = akCopy(pose); clip.travel = [0, 0];
  akNoKeys(clip);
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
  for(const p of AK_ALL) clip.keys[p] = [];
  const put = f => akSetKey(clip, f, F[f], AK_PARTS);
  put(0);
  put(clip.loop ? Math.round(last / 2) : last);
  /* how far out frame f is */
  const out = (f, H) => {
    const P = v3aPoseOf(clip.bones, akPoseAt(clip, f, H, true));
    return P.reduce((d, b, i) => i && !akFixed(clip.bones[i]) ? Math.max(d, akLen(akSub(b.p, W[f][i].p))) : d, 0);
  };
  for(;;){
    const have = new Set(akFrames(clip, AK_PARTS));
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
  for(const f of akFrames(clip, AK_PARTS).slice(1, clip.loop ? undefined : -1)){
    const at = akFrames(clip, AK_PARTS), k = at.indexOf(f);
    if(at.length < 3) break;
    akDropKey(clip, f, AK_PARTS);
    // a key bends the motion as far as the second key either way
    const H = akHolds(clip), to = k + 2 < at.length ? at[k + 2] : last;
    for(let g = k > 1 ? at[k - 2] : 0; g < to; g++) if(out(g, H) > near){ put(f); break; }
  }
  return clip;
}

/* The frames a part's own motion changes at: a file has a pose on every frame, so its
   keys are the fewest frames with the rest in a straight line between them, but for
   .35 radians of a turn or 10 cm. The ends always are. 'all' is every part of the body. */
function akOwnFrames(clip, src, part){
  const bones = clip.bones.map((b, i) => i).filter(i => i && !clip.bones[i].locked && (part === 'all' ? !clip.bones[i].weapon : clip.parts[i] === part));
  const out = new Set(), todo = [[0, src.length - 1]];
  if(!bones.length || src.length < 2) return [];
  while(todo.length){
    const [a, b] = todo.pop();
    let far = 1, at = 0;
    out.add(a); out.add(b);
    for(let f = a + 1; f < b; f++) for(const i of bones){
      const A = src[a][i], B = src[b][i], x = src[f][i], u = (f - a) / (b - a);
      const d = Math.max(akAngle(v3aSlerp(A.q, B.q, u), x.q) / .35, akLen(akSub(x.p, A.p.map((v, c) => v + (B.p[c] - v) * u))) / .1);
      if(d > far){ far = d; at = f; }
    }
    if(at) todo.push([a, at], [at, b]);
  }
  return [...out].sort((x, y) => x - y);
}

/* --- whole poses ------------------------------------------------------------------------ */

/* Left for right, across the middle. */
function akMirror(clip, pose){
  return pose.map((b, i) => {
    if(akFixed(clip.bones[i])) return {q: b.q.slice(), p: b.p.slice()};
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
    if(akFixed(clip.bones[i]) || i === 0 || !W[i] || par < 0) return {q: b.q.slice(), p: b.p.slice()};
    return {q: akQuat(v3aMul(akT(W[par].m), W[i].m)), p: b.p.slice()};
  });
  const feet = ['legR', 'legL'].map(p => clip.chains[p]).filter(Boolean).map(c => c[2]);
  if(feet.length){
    const low = q => { const w = v3aPoseOf(clip.bones, q); return Math.min(...feet.map(i => w[i].p[1])); };
    out[clip.hub].p[1] += low(pose) - low(out);
  }
  return out;
}

/* --- another action after this one, and keys taken elsewhere ------------------------------ */

/* The clip as it is on the screen with `more` (a pose a frame, on the same bones)
   after it, the last `blend` frames of the one running into the first of the
   other. The man goes on from where he is; the keys become part of the motion.
   Gives the frame the second one starts at. */
function akJoin(clip, more, blend){
  const H = akHolds(clip), hub = clip.hub, last = clip.n - 1, b = Math.max(0, Math.min(Math.round(blend), last, more.length - 1)), start = last - b;
  const A = clip.map.map((_, f) => akPoseAt(clip, f, H)), n = akOdd(start + more.length);
  const by = [A[start][hub].p[0] - more[0][hub].p[0], 0, A[start][hub].p[2] - more[0][hub].p[2]];
  clip.src = Array.from({length: n}, (_, f) => {
    if(f <= start || !b && f === last) return A[f];
    const t = b ? Math.min(1, (f - start) / b) : 1, w = t * t * (3 - 2 * t), m = A[Math.min(f, last)], o = more[Math.min(f - start, more.length - 1)];
    return m.map((x, i) => {
      const to = i === hub ? akAdd(o[i].p, by) : o[i].p;
      return {q: v3aSlerp(x.q, o[i].q, w), p: x.p.map((v, k) => v + (to[k] - v) * w)};
    });
  });
  clip.n = n; clip.map = clip.src.map((_, i) => i); clip.mode = 'over'; clip.start = null; clip.travel = [0, 0]; clip.loop = false; clip.one = undefined;
  akNoKeys(clip);
  return start;
}

/* A pose a frame as short lists of numbers, a bone's turn and place in one, and back. */
const akSqueeze = src => src.map(p => p.flatMap(b => [...b.q, ...b.p].map(x => Math.round(x * 1e5) / 1e5)));
const akUnsqueeze = rows => rows.map(r => Array.from({length: r.length / 7}, (_, i) => ({q: v3aQNorm(r.slice(i * 7, i * 7 + 4)), p: r.slice(i * 7 + 4, i * 7 + 7)})));

/* A saved project ({bones, src, clip}) as a clip's state on this skeleton: its bones
   found here by name, a bone it has not got left as this action has it. null
   when it is no project, or was made on another kind of body. `same`: made on
   this very action, so the bones' own places in it are these ones too. */
function akProjectOn(clip, file, same){
  const s = file && file.clip, names = file && file.bones, low = n => String(n || '').toLowerCase();
  if(!s || !Array.isArray(names) || !Array.isArray(file.src) || !file.src.length || !(s.n > 2 && s.n < 1202 && s.n % 2) || !/^(over|free)$/.test(s.mode)) return null;
  const num = (v, k) => Array.isArray(v) && v.length === k && v.every(Number.isFinite), at = names.map(n => clip.bones.findIndex(b => low(b.name) === low(n)));
  if(!file.src.every(r => num(r, names.length * 7)) || !Array.isArray(s.map) || s.map.length !== s.n || !s.map.every(x => x >= 0 && x <= file.src.length - 1)) return null;
  // the body it was made on: every limb, the hips and the head
  if(clip.bones.some((b, i) => i && !akFixed(b) && !at.includes(i) && (i === clip.hub || Object.values(clip.chains).some(c => c.includes(i))))) return null;
  if(names.some((n, i) => i && at[i] < 0 && /^(arm|leg)/.test(akPartNamed(n)))) return null;
  const onto = (from, under) => { const out = akCopy(under); at.forEach((i, j) => { if(i > 0 && !clip.bones[i].locked) out[i] = {q: from[j].q, p: same || i === clip.hub ? from[j].p : out[i].p}; }); return out; };
  const src = akUnsqueeze(file.src).map(p => onto(p, clip.src[0])), keys = {};
  for(const p of AK_ALL){
    keys[p] = [];
    for(const k of (s.keys || {})[p] || []){
      if(!(Number.isInteger(k.f) && k.f >= 0 && k.f < s.n) || !k.b) return null;
      const b = {};
      for(const j of Object.keys(k.b)){
        const i = at[j], v = k.b[j];
        if(!v || !num(v.q, 4) || v.p && !num(v.p, 3)) return null;
        if(i > 0 && clip.parts[i] === p && !clip.bones[i].locked) b[i] = v.p ? {q: v.q, p: v.p} : {q: v.q};
      }
      if(k.g && !(num(k.g.p, 3) && num(k.g.q, 4))) return null;
      if(Object.keys(b).length) keys[p].push({f: k.f, e: akEaseOk(k.e) ? k.e : 'smooth', b, ...(k.g && {g: k.g})});
    }
    keys[p].sort((x, y) => x.f - y.f);
  }
  for(const p of Object.keys(s.keys || {})){
    const T = akTrackOf(p), i = T ? at[T.bone] : -1, rows = [];
    if(!T) continue;
    if(!Array.isArray(s.keys[p])) return null;
    for(const k of s.keys[p]){
      if(!(k && Number.isInteger(k.f) && k.f >= 0 && k.f < s.n)) return null;
      if(T.kind === 'hide'){ rows.push({f: k.f, e: 'hold', on: !!k.on}); continue; }
      if(!Number.isInteger(k.to) || (k.to < 0 ? !(k.over >= 0 && k.over < 1202) : !num(k.p, 3) || !num(k.q, 4))) return null;
      // linked to a bone that is not here: on its own from there
      const to = k.to > 0 ? at[k.to] : k.to, e = akEaseOk(k.e) ? k.e : 'smooth';
      rows.push(to === undefined || to < 0 || !akLinkOrder(clip, [{bone: Math.max(1, i), to}]) ? {f: k.f, e, to: -1, over: k.to < 0 ? k.over : 0} : {f: k.f, e, to, p: k.p, q: k.q});
    }
    if(rows.length && (T.kind === 'hide' ? i > 0 && clip.bones[i].weapon : i > 0 && akLinkable(clip, i))) keys[T.kind + ':' + i] = rows.sort((x, y) => x.f - y.f);
  }
  let start = null;
  if(s.mode === 'free'){
    if(!Array.isArray(s.start) || s.start.length !== names.length || !s.start.every(b => b && num(b.q, 4) && num(b.p, 3))) return null;
    start = onto(s.start, clip.src[0]);
  }
  const hold = {};
  for(const p of AK_LIMBS) hold[p] = !!(s.hold || {})[p];
  return {src, state: {n: s.n, map: s.map, mode: s.mode, one: s.one ? true : undefined, start, keys, loop: !!s.loop, travel: num(s.travel, 2) ? s.travel : [0, 0], hold, grip: !!s.grip,
    hit: Number.isInteger(s.hit) ? Math.max(0, Math.min(s.n - 1, s.hit)) : undefined}};
}
