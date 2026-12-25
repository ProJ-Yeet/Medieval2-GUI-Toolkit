/* =========================================================================
   The keyframe editor (Phase 149b): a battle animation posed by hand.

   Opened from the Animations tab on the action playing there, over the whole
   window: the model viewer (viewer3d.js, mounted in #akV3 with its own panel
   hidden), the handles drawn over it, a timeline under it and a panel beside
   it. Pulling a handle poses the man, and letting go is a key at that frame;
   akcore.js fills in the frames between and does the limbs' IK.

   The viewer plays `v3.anim.data`, so the clip is baked into that after every
   change; while a handle is held only the frame on the screen is written. What
   is saved is those same frames (`edits.baked`, animedit.py), into the mod's
   pack (animslot.py) or as a loose file for a mod that plays loose ones.

   Every change goes through akChange, which keeps the clip as it was for Undo
   and a draft of it in the browser, so a closed window loses nothing.
   ========================================================================= */

let AK = null;
let AK_BACK = '';             // the action the Animations tab goes back to
let AK_LIB = null;            // the kit's rigs and poses, asked for once
const AK_HOST = 'akV3';
const AK_COL = {R: '#ff7766', L: '#58aaff', x: '#e8505a', y: '#7cc24a', z: '#4f8fe8'};

const akPartName = p => (AK.clip && AK.clip.quad && {armR: tt('ak.part_forer'), armL: tt('ak.part_forel'), legR: tt('ak.part_hindr'), legL: tt('ak.part_hindl')}[p]) || ({all: tt('ak.part_all'), body: tt('ak.part_body'), head: tt('ak.part_head'), armR: tt('ak.part_armr'),
  armL: tt('ak.part_arml'), legR: tt('ak.part_legr'), legL: tt('ak.part_legl')})[p];
const akEaseName = e => ({smooth: tt('ak.ease_smooth'), linear: tt('ak.ease_linear'), in: tt('ak.ease_in'), out: tt('ak.ease_out'), hold: tt('ak.ease_hold')})[e];
const akCtlName = id => ({hips: tt('ak.ctl_hips'), chest: tt('ak.ctl_chest'), head: tt('ak.part_head'), shoulderR: tt('ak.ctl_shoulderr'), shoulderL: tt('ak.ctl_shoulderl'),
  handR: tt('ak.ctl_handr'), handL: tt('ak.ctl_handl'), elbowR: tt('ak.ctl_elbowr'), elbowL: tt('ak.ctl_elbowl'),
  footR: tt('ak.ctl_footr'), footL: tt('ak.ctl_footl'), kneeR: tt('ak.ctl_kneer'), kneeL: tt('ak.ctl_kneel')})[id] || '';

/* --- opening and closing ------------------------------------------------------ */

function akOpenEditor(){
  const a = v3 && v3.host === AT_HOST && v3.anim, row = a && v3AnimRow(a.key);
  if(!row) return toast(tt('ak.pick_first'));
  if(!a.edit) return toast(tt('v3anim.played_from_vanillas_pack_this_mod'), 6000);
  AK = {mod: v3.mod, entry: v3.entry, skel: a.skel, key: a.key, row, rel: row.rel || '', packable: v3AnimPackable(row),
        clip: null, f: 0, pose: null, mode: 'ik', sel: '', hover: '', whole: false, selKey: null, undo: [], redo: [], held: null, copied: null,
        name: a.edit.packable ? a.edit.packName : a.edit.saveAs, into: '', keep: true, msg: '', bad: false, busy: false, cat: '', scope: 'whole', slots: null, view: null};
  const layer = document.createElement('div');
  layer.id = 'akLayer'; layer.className = 'ak';
  layer.innerHTML = `<div class="aktop" id="akTop"></div>
    <div class="akmid"><div class="akstage" id="akStage"><div id="${AK_HOST}" class="akv3"></div><canvas id="akOver"></canvas><div class="akhint" id="akHint"></div></div>
      <aside class="akside" id="akSide"></aside></div>
    <div class="aktime" id="akTime"></div>`;
  document.body.appendChild(layer);
  akWire(layer);
  akTopPaint();
  v3Unmount();                        // the tab's viewer: its canvas has the same id
  v3Mount(AK_HOST, AK.mod, AK.entry);
}

/* v3AnimInit calls this once the viewer knows the entry's actions. */
async function akReady(){
  if(!AK || AK.clip) return;
  const mine = AK, a = v3.anim;
  v3AnimWantSet(AK.skel);
  a.skel = AK.skel;
  await v3AnimPick(AK.key);
  if(AK !== mine || !v3 || !v3.anim) return;
  if(!a.data){ AK.msg = a.err || tt('ak.not_read'); AK.bad = true; return akSidePaint(); }
  const data = a.data;
  AK.locked = (data.weapons || []).flatMap(w => w.bones || []);
  AK.hasPos = new Set(data.bones.filter(b => (b.pos || []).length).map(b => b.name));
  AK.clip = akOpen(data, AK.locked);
  AK.srcs = [AK.clip.src];
  AK.first = akSnap();
  akDefaults();
  AK.first = akSnap();
  a.playing = false;
  akDraftBack();
  akBaked();
  akPaint();
}
/* A cycle loops, and a man on foot keeps his feet where they are. */
function akDefaults(){
  const c = AK.clip;
  akLoop(c, akCloses(c));
  const walks = !v3.anim.carried;
  c.hold = {legR: walks, legL: walks, armR: walks && c.quad, armL: walks && c.quad};
}

function akClose(){
  const k = AK;
  if(!k) return;
  if(k.unwire) k.unwire();
  if(v3 && v3.host === AK_HOST) v3Unmount();
  const layer = document.getElementById('akLayer');
  if(layer) layer.remove();
  AK = null;
  // back on the tab, on the action it was opened from
  const a = atState();
  AK_BACK = k.key; a.want = k.skel; a.skel = k.skel; a.entry = k.entry;
  if(state.mode === 'animtab') renderAnimTab();
}
function akBackKey(){ const k = AK_BACK; AK_BACK = ''; return k; }

/* --- the clip as it was: undo, and the draft --------------------------------------- */

function akSnap(){
  const c = AK.clip;
  return JSON.stringify({n: c.n, map: c.map, mode: c.mode, one: c.one, start: c.start, keys: c.keys, loop: c.loop, travel: c.travel, hold: c.hold, hit: c.hit, src: AK.srcs.indexOf(c.src)},
    (k, v) => typeof v === 'number' ? Math.round(v * 1e7) / 1e7 : v);
}
function akRestore(text){
  const s = JSON.parse(text), c = AK.clip;
  c.src = AK.srcs[s.src] || AK.srcs[0]; delete s.src;
  c.hit = c.one = undefined;
  Object.assign(c, s);
  AK.f = Math.min(AK.f, c.n - 1);
  if(AK.selKey && !akKeysAt(AK.selKey).length) AK.selKey = null;
}
/* Do something to the clip, with Undo. */
function akChange(what){
  if(!AK || !AK.clip) return;
  const was = akSnap();
  what(AK.clip);
  const now = akSnap();
  if(now !== was){ AK.undo.push(was); if(AK.undo.length > 200) AK.undo.shift(); AK.redo = []; akDraftKeep(now); }
  akBaked(); akPaint();
}
function akUndo(redo){
  const from = redo ? AK.redo : AK.undo, to = redo ? AK.undo : AK.redo;
  if(!AK.clip || !from.length || AK.held) return;
  to.push(akSnap());
  akRestore(from.pop());
  akDraftKeep(akSnap());
  akBaked(); akPaint();
}
const akDraftKey = () => ['ak', AK.mod, AK.skel, AK.key].join('|');
const akSrcTag = () => [AK.row.path || AK.rel, AK.srcs[0].length].join('|');
function akDraftKeep(now){
  try{
    if(now === AK.first) localStorage.removeItem(akDraftKey());
    else localStorage.setItem(akDraftKey(), JSON.stringify({of: akSrcTag(), name: AK.name, clip: now}));
  }catch(e){}                                   // a full store: there is still Undo
}
/* The keys left in the browser for this action, if it is still the same one. New
   poses do not need it to be: they are whole. */
function akDraftBack(){
  let d = null;
  try{ d = JSON.parse(localStorage.getItem(akDraftKey()) || 'null'); }catch(e){}
  if(!d || !d.clip) return;
  const s = JSON.parse(d.clip), same = d.of === akSrcTag() && !s.src;
  if(!same){
    if(s.mode !== 'free' || !s.start || s.start.length !== AK.clip.bones.length) return;
    const m = AK.srcs[0].length - 1;
    s.src = 0; s.map = Array.from({length: s.n}, (_, i) => i * m / (s.n - 1));
  }
  AK.undo.push(akSnap());
  akRestore(JSON.stringify(s));
  if(d.name) AK.name = d.name;
  AK.msg = tt('ak.draft_back'); AK.bad = false;
}

/* --- into the viewer ------------------------------------------------------------------ */

/* The clip's frames into what the viewer plays. */
function akBaked(){
  const a = v3 && v3.anim, c = AK.clip;
  if(!a || !c) return;
  a.data = akBake(c);
  a.data.weapons = [];
  const p = a.data.bones[c.hub].pos, z = p[c.n - 1];
  a.travel = c.loop ? [z[0] - p[0][0], z[2] - p[0][2]] : [0, 0];
  AK.goes = !c.loop && p.some(x => Math.hypot(x[0] - p[0][0], x[2] - p[0][2]) > .4);
  akSeek(AK.f);
}
/* viewer3d.js draws next: a man who runs through his action is kept in the
   picture, the view going with his hips; not while a handle is held, nor by what
   letting it go changed. */
function akFollow(){
  const at = AK && AK.clip && v3.anim.bonePts[AK.clip.hub], was = AK && AK.eye;
  if(!at) return;
  if(was && AK.goes && !AK.held && !AK.still){ v3.centre[0] -= at[0] - was[0]; v3.centre[2] += at[2] - was[2]; }
  AK.eye = [at[0], at[1], at[2]]; AK.still = false;
}
/* The playhead on a frame, and the pose there in hand. */
function akSeek(f){
  const a = v3 && v3.anim, c = AK.clip;
  if(!a || !c) return;
  AK.f = Math.max(0, Math.min(c.n - 1, Math.round(f)));
  if(!a.playing) a.t = Math.min(AK.f / AK_FPS, (c.n - 1) / AK_FPS - 1e-6);
  AK.pose = a.data.bones.map((b, i) => ({q: b.rot[AK.f].slice(), p: akAdd(b.pos[AK.f], c.bones[i].pivot)}));
  a.dirty = true;
  akHeadPaint();
}
/* The pose in hand drawn, before it is a key. */
function akShow(){
  const a = v3.anim;
  AK.pose.forEach((b, i) => { a.data.bones[i].rot[AK.f] = b.q; a.data.bones[i].pos[AK.f] = akSub(b.p, AK.clip.bones[i].pivot); });
  a.dirty = true;
}
function akPlay(){
  const a = v3 && v3.anim;
  if(!a || !AK.clip) return;
  a.playing = !a.playing; a.last = performance.now();
  if(!a.playing) akSeek(AK.f);
  akTimePaint();
}
function akStep(d){
  const a = v3.anim, n = AK.clip.n;
  if(a.playing) akPlay();
  akSeek((AK.f + d + n) % n); akSidePaint();
}
/* To the next key, or the one before. */
function akHop(d){
  const at = akFrames(AK.clip), f = d > 0 ? at.find(x => x > AK.f) : at.filter(x => x < AK.f).pop();
  if(v3.anim.playing) akPlay();
  akSeek(f !== undefined ? f : d > 0 ? AK.clip.n - 1 : 0); akSidePaint();
}

/* --- keys ----------------------------------------------------------------------------- */

/* The parts of the body the pose in hand moved from `was`. */
function akMoved(was){
  const c = AK.clip, out = new Set();
  AK.pose.forEach((b, i) => {
    if(!i || c.bones[i].locked) return;
    if(1 - Math.abs(b.q.reduce((s, v, k) => s + v * was[i].q[k], 0)) > 1e-9 || i === c.hub && akLen(akSub(b.p, was[i].p)) > 1e-6) out.add(c.parts[i]);
  });
  return [...out];
}
/* The pose in hand kept as a key: of what moved, or the whole body. */
function akKeep(was){
  const parts = was ? akMoved(was) : AK_PARTS, pose = AK.pose;
  if(!parts.length) return;
  akChange(c => akSetKey(c, AK.f, pose, AK.whole ? AK_PARTS : parts));
}
const akKeyParts = k => k.part === 'all' ? AK_PARTS : [k.part];
const akKeysAt = k => akKeyParts(k).map(p => akKeyAt(AK.clip, p, k.f)).filter(Boolean);
function akDelete(){
  const k = AK.selKey && akKeysAt(AK.selKey).length ? AK.selKey : {f: AK.f, part: 'all'};
  if(!akKeysAt(k).length) return;
  AK.selKey = null;
  akChange(c => akDropKey(c, k.f, akKeyParts(k)));
}
function akEase(e){ akChange(() => akKeysAt(AK.selKey).forEach(k => { k.e = e; })); }
/* A pose put on the frame whole: copied, mirrored, the action's own, the kit's. */
function akPut(pose){
  const was = AK.pose;
  AK.pose = pose;
  if(v3.anim.playing) akPlay();
  akKeep(was);
}
function akCopyPose(){ AK.copied = akCopy(AK.pose); akSidePaint(); }
/* A copied pose goes where the man is now, not where he was on the frame it came from. */
function akPastePose(mirror){
  const c = AK.clip, from = mirror ? akMirror(c, AK.copied) : akCopy(AK.copied), hub = c.hub;
  from[hub].p = [AK.pose[hub].p[0], from[hub].p[1], AK.pose[hub].p[2]];
  akPut(akTake(c, AK.pose, from, AK_PARTS));
}
function akSrcPose(){
  const c = AK.clip, sel = akCtls().find(x => x.id === AK.sel);
  akPut(akTake(c, AK.pose, akSrc(c, AK.f), sel ? [c.parts[sel.bone]] : AK_PARTS));
}

/* What the motion is made of: 'over', 'poses' or 'blank'. */
function akStart(how, near){
  if(how === 'over' && AK.clip.mode === 'over') return;
  akChange(c => {
    c.one = how === 'blank' || undefined;
    if(how === 'over'){
      c.mode = 'over'; c.start = null; c.src = AK.srcs[0]; c.travel = [0, 0];
      c.n = akOdd(c.src.length); c.map = Array.from({length: c.n}, (_, i) => Math.min(i, c.src.length - 1));
      for(const p of AK_PARTS) c.keys[p] = [];
      akDefaults();
    }else if(how === 'blank') akBlank(c, AK.pose);
    else{
      // of the motion as it is on the screen, whatever was laid over it
      if(c.mode === 'free' || AK_PARTS.some(p => c.keys[p].length)){
        const H = akHolds(c);
        const from = akFrom(c);
        c.src = Object.assign(Array.from({length: c.n}, (_, f) => akPoseAt(c, f, H)), {from});
        AK.srcs.push(c.src);
        c.map = c.src.map((_, i) => i);
      }
      akKeyPoses(c, AK.near = near || AK.near || .08, 80);
    }
  });
  AK.posed = how === 'poses' ? akSnap() : '';
  AK.whole = how !== 'over';
  AK.selKey = null;
  akSeek(Math.min(AK.f, AK.clip.n - 1)); akPaint();
}

/* The same motion in fewer keys, or more: from before it was made into any. */
function akNear(near){ akUndo(false); AK.near = near; akStart('poses'); }

/* --- the handles ------------------------------------------------------------------------- */

/* What can be taken hold of: {id, bone, at}, `at` its place given the bones' in
   the world. The IK rig's are the card maker's controllers, by the skeleton's
   limbs, so a horse has them too; Bones is every joint. */
function akCtls(){
  const c = AK.clip;
  if(AK.ctls && AK.ctls.mode === AK.mode) return AK.ctls;
  let out = [];
  if(AK.mode === 'bones')
    out = c.bones.map((b, i) => ({id: 'b' + i, bone: i, at: W => W[i].p})).filter(x => x.bone && !c.bones[x.bone].locked);
  else{
    out.push({id: 'hips', bone: c.hub, at: W => W[c.hub].p});
    const head = c.bones.findIndex((b, i) => i && c.parts[i] === 'head' && !b.locked);
    const spine = [];
    if(head > 0) for(let i = c.bones[head].parent; i > 0 && i !== c.hub; i = c.bones[i].parent) spine.unshift(i);
    if(spine.length) out.push({id: 'chest', bone: spine[spine.length - 1], spine, at: W => W[head].p});
    if(head > 0){
      let tip = head;
      c.bones.forEach((b, i) => { if(!b.locked && c.parts[i] === 'head' && b.parent === tip && akLen(b.pivot) > .15) tip = i; });
      out.push({id: 'head', bone: head, at: W => tip !== head ? W[tip].p : akAdd(W[head].p, v3aApply(W[head].m, [0, .2, 0]))});
    }
    for(const s of ['R', 'L']) for(const [part, end, mid] of [['arm' + s, 'hand' + s, 'elbow' + s], ['leg' + s, 'foot' + s, 'knee' + s]]){
      const ch = c.chains[part];
      if(!ch) continue;
      out.push({id: end, bone: ch[2], chain: ch, part, at: W => W[ch[2]].p}, {id: mid, bone: ch[1], chain: ch, part, mid: true, at: W => W[ch[1]].p});
      const up = c.bones[ch[0]].parent;
      if(part.startsWith('arm') && c.parts[up] === part) out.push({id: 'shoulder' + s, bone: up, at: W => W[ch[0]].p});
    }
  }
  out.mode = AK.mode;
  AK.ctls = out;
  return out;
}
const akHeldLimbs = () => AK_LIMBS.filter(p => AK.clip.hold[p] && AK.clip.chains[p]);
/* Turn a few bones in a row by equal shares of the world turn `d`. */
function akBendAll(pose, spine, d){
  const c = AK.clip, share = v3aSlerp([0, 0, 0, 1], d, 1 / spine.length);
  spine.forEach(i => akTurnBone(c.bones, pose, i, share));
}
/* The pose with the handle pulled from where it was to `to`. */
function akPull(ctl, from, to){
  const c = AK.clip, pose = akCopy(from), W = v3aPoseOf(c.bones, from), was = ctl.at(W);
  const swing = i => { const o = W[i].p, a = akSub(was, o), b = akSub(to, o); return akLen(a) > 1e-5 && akLen(b) > 1e-5 ? akSwing(akUnit(a), akUnit(b)) : [0, 0, 0, 1]; };
  if(ctl.chain && !ctl.mid) return akReach(c.bones, pose, ctl.chain, to);
  if(ctl.mid) return akReach(c.bones, pose, ctl.chain, W[ctl.chain[2]].p, null, to);
  return akKeeping(c.bones, pose, c.chains, akHeldLimbs(), p => {
    const par = c.bones[ctl.bone].parent;
    if(ctl.bone === c.hub) p[c.hub].p = akAdd(p[c.hub].p, akSub(to, was));
    else if(ctl.spine) akBendAll(p, ctl.spine, swing(ctl.spine[0]));
    else if(AK.mode === 'ik') akTurnBone(c.bones, p, ctl.bone, swing(ctl.bone));
    // a joint goes round the one above it
    else if(par > 0) akTurnBone(c.bones, p, par, swing(par));
  });
}
/* The pose with the handle's bone turned by the world turn `d`. */
function akSpin(ctl, from, d){
  const c = AK.clip, pose = akCopy(from);
  return akKeeping(c.bones, pose, c.chains, akHeldLimbs().filter(p => !c.chains[p].includes(ctl.bone)), p => {
    if(ctl.spine) akBendAll(p, ctl.spine, d); else akTurnBone(c.bones, p, ctl.bone, d);
  });
}

/* --- the screen and the world ---------------------------------------------------------------- */

const akMulV = (M, v) => [0, 1, 2, 3].map(i => M[i]*v[0] + M[4+i]*v[1] + M[8+i]*v[2] + M[12+i]*v[3]);
/* A place in the pose on the overlay, in its own pixels, with its depth. */
function akScreen(p){
  const V = AK.view, s = v3.anim.shift || [0, 0, 0];
  const e = akMulV(V.view, [-(p[0] + s[0]), p[1] + s[1], p[2] + s[2], 1]), c = akMulV(V.proj, e);
  return [(c[0]/c[3] + 1)/2 * V.w, (1 - c[1]/c[3])/2 * V.h, -e[2]];
}
/* `dx, dy` pixels across the screen at a depth, in the pose's axes (the viewer
   draws x turned round). */
function akAcross(dx, dy, depth){
  const V = AK.view, M = V.view, k = 2 * depth / V.proj[5] / V.h;
  return [-(M[0]*dx - M[1]*dy) * k, (M[4]*dx - M[5]*dy) * k, (M[8]*dx - M[9]*dy) * k];
}
const akRing = (ax, i, n) => { const t = i / n * Math.PI * 2, v = [0, 0, 0]; v[(ax+1)%3] = Math.cos(t); v[(ax+2)%3] = Math.sin(t); return v; };

/* viewer3d.js calls this after every frame it draws. */
function akDraw(proj, view){
  if(!AK) return;
  const cv = document.getElementById('akOver'), a = v3.anim;
  if(!cv) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2), w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr);
  if(cv.width !== w || cv.height !== h){ cv.width = w; cv.height = h; }
  AK.view = {proj, view, w, h, dpr};
  const ctx = cv.getContext('2d');
  ctx.clearRect(0, 0, w, h);
  if(!AK.clip || !a || !a.data) return;
  if(a.playing){
    const len = (AK.clip.n - 1) / AK_FPS, f = Math.floor((a.t % len) * AK_FPS + 1e-6);
    if(f !== AK.f) akSeek(f);
    return;                                    // no handles on a moving man
  }
  const W = v3aPoseOf(AK.clip.bones, AK.pose), ctls = akCtls();
  AK.marks = ctls.map(x => ({ctl: x, w: x.at(W), p: akScreen(x.at(W))}));
  const line = (p, q, col, wd) => { ctx.strokeStyle = col; ctx.lineWidth = wd * dpr; ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]); ctx.stroke(); };
  ctx.globalAlpha = .7;
  if(AK.mode === 'bones') AK.clip.bones.forEach((b, i) => { if(b.parent > 0 && !b.locked) line(akScreen(W[b.parent].p), akScreen(W[i].p), '#f2c26b', 1.2); });
  else for(const p of AK_LIMBS){
    const ch = AK.clip.chains[p];
    if(ch) for(const [i, j] of [[0, 1], [1, 2]]) line(akScreen(W[ch[i]].p), akScreen(W[ch[j]].p), AK_COL[p[3]], 1.2);
  }
  ctx.globalAlpha = 1;
  for(const m of AK.marks){
    const on = m.ctl.id === AK.sel, hot = on || m.ctl.id === AK.hover, side = /^(arm|leg)/.test(AK.clip.parts[m.ctl.bone]) ? AK.clip.parts[m.ctl.bone][3] : '', r = (AK.mode === 'bones' ? 4 : m.ctl.mid ? 5 : 7) * dpr * (hot ? 1.3 : 1);
    ctx.fillStyle = on ? '#fff' : AK_COL[side] || '#f4ce61'; ctx.strokeStyle = hot ? '#fff' : '#14171c'; ctx.lineWidth = 1.5 * dpr;
    const [x, y] = m.p;
    ctx.beginPath();
    if(m.ctl.mid){ ctx.moveTo(x, y - r); ctx.lineTo(x + r, y); ctx.lineTo(x, y + r); ctx.lineTo(x - r, y); ctx.closePath(); }
    else if(/^foot/.test(m.ctl.id) || AK.clip.quad && m.ctl.chain) ctx.rect(x - r, y - r * .7, r * 2, r * 1.4);
    else ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill(); ctx.stroke();
  }
  // the picked one's rings, one an axis, the same size whatever the zoom
  const m = AK.marks.find(x => x.ctl.id === AK.sel);
  AK.rings = [];
  if(!m || m.ctl.mid || AK.held && !AK.held.ring) return;
  const c = m.ctl.bone === AK.clip.hub || m.ctl.spine || AK.mode === 'bones' || m.ctl.chain ? W[m.ctl.bone].p : m.w;
  const R = 62 * dpr * 2 * akScreen(c)[2] / AK.view.proj[5] / h;
  [0, 1, 2].forEach(ax => {
    const pts = Array.from({length: 73}, (_, i) => akScreen(akAdd(c, akScl(akRing(ax, i, 72), R)))), lit = AK.held ? AK.held.ring.ax === ax : AK.hover === 'ring' + ax;
    ctx.strokeStyle = AK_COL['xyz'[ax]]; ctx.lineWidth = (lit ? 4 : 2) * dpr;
    ctx.beginPath(); pts.forEach((p, i) => i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])); ctx.stroke();
    AK.rings.push({ax, pts, c, R});
  });
}

function akMouse(e){
  const r = document.getElementById('akOver').getBoundingClientRect();
  return [(e.clientX - r.left) / r.width * AK.view.w, (e.clientY - r.top) / r.height * AK.view.h];
}
function akHit(p){
  const near = (AK.marks || []).map(m => [Math.hypot(m.p[0] - p[0], m.p[1] - p[1]), m]).filter(x => x[0] < 13 * AK.view.dpr).sort((a, b) => a[0] - b[0])[0];
  if(near) return {mark: near[1]};
  let best = null, d = 7 * AK.view.dpr;
  for(const r of AK.rings || []) r.pts.forEach((q, i) => { const x = Math.hypot(q[0] - p[0], q[1] - p[1]); if(x < d){ d = x; best = {ring: r, i}; } });
  return best;
}

/* The mouse on the model, before the viewer's own turning of it; the keys; the
   timeline. Taken off again by akClose. */
function akWire(layer){
  const stage = layer.querySelector('#akStage');
  const down = e => {
    if(e.button || !AK.view || !AK.clip || v3.anim.playing || e.target.closest('button')) return;
    const p = akMouse(e), hit = akHit(p);
    if(!hit){ AK.press = p; return; }
    e.stopPropagation(); e.preventDefault();
    stage.setPointerCapture(e.pointerId);
    if(hit.mark && AK.sel !== hit.mark.ctl.id){ AK.sel = hit.mark.ctl.id; akSidePaint(); }
    AK.held = {from: akCopy(AK.pose), ctl: hit.mark ? hit.mark.ctl : akCtls().find(x => x.id === AK.sel), at: p, last: p, sum: [0, 0], moved: false,
               w: hit.mark && hit.mark.w, depth: hit.mark && hit.mark.p[2], ring: hit.ring, i: hit.i, turn: 0};
  };
  const move = e => {
    if(!AK || !AK.view || !AK.clip) return;
    const p = akMouse(e), h = AK.held;
    if(!h){
      const hit = v3.anim.playing || v3.drag ? null : akHit(p), name = !hit ? '' : hit.mark ? hit.mark.ctl.id : 'ring' + hit.ring.ax;
      if(name !== AK.hover){ AK.hover = name; stage.classList.toggle('grab', !!name); akHintPaint(); }
      return;
    }
    e.stopPropagation();
    const slow = e.shiftKey ? .2 : 1;
    if(!h.moved && Math.hypot(p[0] - h.at[0], p[1] - h.at[1]) < 3 * AK.view.dpr) return;
    h.moved = true;
    if(h.ring){
      // how far round the ring the mouse has gone: its nearest point, near the last
      const N = 72;
      let best = h.i, d = 1e9;
      for(let k = -14; k <= 14; k++){ const i = ((h.i + k) % N + N) % N, q = h.ring.pts[i], x = Math.hypot(q[0] - p[0], q[1] - p[1]) + Math.abs(k) * .01; if(x < d){ d = x; best = h.i + k; } }
      h.turn += (best - h.i) / N * Math.PI * 2 * slow;
      h.i = ((best % N) + N) % N;
      const ax = [0, 0, 0]; ax[h.ring.ax] = 1;
      AK.pose = akSpin(h.ctl, h.from, akTurnQ(ax, h.turn));
    }else{
      h.sum = [h.sum[0] + (p[0] - h.last[0]) * slow, h.sum[1] + (p[1] - h.last[1]) * slow];
      AK.pose = akPull(h.ctl, h.from, akAdd(h.w, akAcross(h.sum[0], h.sum[1], h.depth)));
    }
    h.last = p;
    akShow();
  };
  const up = e => {
    if(!AK) return;
    const h = AK.held;
    if(h){
      e.stopPropagation();
      AK.held = null; AK.still = true;
      if(h.moved) akKeep(h.from); else akSidePaint();
    }else if(AK.press){
      const p = AK.view && akMouse(e);
      if(p && Math.hypot(p[0] - AK.press[0], p[1] - AK.press[1]) < 4 * AK.view.dpr && AK.sel){ AK.sel = ''; akSidePaint(); }
      AK.press = null;
    }
  };
  stage.addEventListener('pointerdown', down, true);
  stage.addEventListener('pointermove', move, true);
  stage.addEventListener('pointerup', up, true);
  stage.addEventListener('pointercancel', () => akLetGo(), true);
  window.addEventListener('keydown', akKeyDown, true);
  layer.querySelector('#akTime').addEventListener('pointerdown', akTimeDown);
  AK.unwire = () => window.removeEventListener('keydown', akKeyDown, true);
}
/* A handle let go with nothing kept. */
function akLetGo(){
  if(!AK || !AK.held) return;
  AK.pose = AK.held.from; AK.held = null;
  akShow();
}
function akKeyDown(e){
  if(!AK || !AK.clip || document.getElementById('overlay').classList.contains('open')) return;
  const t = e.target, k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey;
  if(t && (t.isContentEditable || /^(TEXTAREA|SELECT)$/.test(t.tagName) || t.tagName === 'INPUT' && !/^(checkbox|range)$/.test(t.type))) return;
  const act = ctrl ? {z: () => akUndo(e.shiftKey), y: () => akUndo(true), c: akCopyPose, v: () => AK.copied && akPastePose(e.shiftKey)}[k]
    : {' ': akPlay, arrowleft: () => akStep(-1), arrowright: () => akStep(1), home: () => akStep(-AK.f), end: () => akStep(AK.clip.n - 1 - AK.f),
       ',': () => akHop(-1), '.': () => akHop(1), k: () => akKeep(), delete: akDelete, b: () => akMode(AK.mode === 'ik' ? 'bones' : 'ik'), escape: () => { if(AK.held) akLetGo(); else{ AK.sel = ''; akSidePaint(); } }}[k];
  if(!act || AK.held && k !== 'escape') return;
  e.preventDefault(); e.stopImmediatePropagation();
  act();
}

/* --- painting --------------------------------------------------------------------------------- */

function akPaint(){ akTopPaint(); akSidePaint(); akTimePaint(); }
function akTopPaint(){
  const el = document.getElementById('akTop');
  if(!el) return;
  const c = AK.clip, dis = x => x ? '' : 'disabled';
  el.innerHTML = `<b>${tt('ak.title')}</b><span class="count">${esc(AK.mod)} · ${esc(AK.skel)} · ${esc(AK.row.action)}</span><span class="akgap"></span>
    <button onclick="akUndo(false)" ${dis(AK.undo.length)} title="Ctrl+Z">${tt('ak.undo')}</button><button onclick="akUndo(true)" ${dis(AK.redo.length)} title="Ctrl+Y">${tt('ak.redo')}</button>
    <button onclick="akClose()">${tt('common.close')}</button>`;
}
/* A handle by name: a horse's by the leg it is on. */
const akName = ctl => AK.mode === 'bones' ? AK.clip.bones[ctl.bone].name : AK.clip.quad && ctl.part ? akPartName(ctl.part) : akCtlName(ctl.id);
function akHintPaint(){
  const el = document.getElementById('akHint');
  if(!el || !AK.clip) return;
  const ctl = akCtls().find(x => x.id === (AK.hover || AK.sel));
  const name = ctl && akName(ctl);
  el.textContent = /^ring/.test(AK.hover) ? tt('ak.hint_ring') : name ? tt('ak.hint_handle', {name}) : tt('ak.hint');
}
function akSet(what, v){ AK[what] = v; if(what !== 'name') akSidePaint(); }
function akMode(m){ AK.mode = m; AK.sel = ''; AK.hover = ''; akSidePaint(); }

const akNum = (v, on, step) => `<input type="number" step="${step}" value="${Math.round(v * 1000) / 1000}" onchange="${on}">`;
function akSidePaint(){
  const el = document.getElementById('akSide');
  if(!el || !AK) return;
  const at = el.scrollTop, msg = AK.msg ? `<div class="${AK.bad ? 'w-bad' : 'count'}">${esc(AK.msg)}</div>` : '';
  if(!AK.clip){ el.innerHTML = msg; return; }
  akHintPaint();
  const c = AK.clip, seg = (on, call, label, title) => `<button class="${on ? 'on' : ''}" onclick="${call}" title="${title}">${label}</button>`;
  const tick = (on, call, label, title) => `<label title="${title || ''}"><input type="checkbox" ${on ? 'checked' : ''} onchange="${call}"> ${label}</label>`;
  const ctl = akCtls().find(x => x.id === AK.sel), bone = ctl && ctl.bone;
  const key = AK.selKey && akKeysAt(AK.selKey);
  const deg = ctl && crToEuler(v3aMat(AK.pose[bone].q)).map(x => x * 180 / Math.PI);
  el.innerHTML = `${msg}
    <section><h4>${tt('ak.start')}</h4><div class="akseg">${seg(c.mode === 'over', "akStart('over')", tt('ak.start_over'), ttA('ak.start_over_title'))}${
      seg(c.mode === 'free' && !c.one, "akStart('poses')", tt('ak.start_poses'), ttA('ak.start_poses_title'))}${seg(!!c.one, "akStart('blank')", tt('ak.start_blank'), ttA('ak.start_blank_title'))}</div>
      <div class="count">${c.mode === 'over' ? tt('ak.now_over') : tt('ak.now_free')}</div>
      ${AK.posed && AK.posed === akSnap() ? `<div class="akseg">${[[.18, tt('ak.keys_few')], [.08, tt('ak.keys_some')], [.03, tt('ak.keys_many')]].map(([d, l]) => seg(AK.near === d, `akNear(${d})`, l, ttA('ak.keys_title'))).join('')}</div>` : ''}</section>
    <section><h4>${tt('ak.handles')}</h4><div class="akseg">${seg(AK.mode === 'ik', "akMode('ik')", tt('ak.handles_ik'), ttA('ak.handles_ik_title'))}${seg(AK.mode === 'bones', "akMode('bones')", tt('ak.handles_bones'), ttA('ak.handles_bones_title'))}</div>
      ${AK_LIMBS.some(p => c.chains[p]) ? `<div class="akticks">${tick(c.hold.legR, "akHold('leg', this.checked)", tt('ak.hold_feet'), ttA('ak.hold_title'))}${c.quad ? '' : tick(c.hold.armR, "akHold('arm', this.checked)", tt('ak.hold_hands'), ttA('ak.hold_title'))}</div>` : ''}
      <div class="akticks">${tick(AK.whole, "akSet('whole', this.checked)", tt('ak.whole'), ttA('ak.whole_title'))}</div>
      ${ctl ? `<div class="akbone"><b>${esc(akName(ctl))}</b>
        ${ctl.mid ? '' : `<div class="aknums"><span>${tt('ak.turned')}</span>${deg.map((v, i) => akNum(v, `akTurnTo(${i}, +this.value)`, 1)).join('')}</div>`}
        ${bone === c.hub ? `<div class="aknums"><span>${tt('ak.place')}</span>${AK.pose[bone].p.map((v, i) => akNum(v, `akPlaceTo(${i}, +this.value)`, .01)).join('')}</div>` : ''}</div>` : ''}</section>
    <section><h4>${tt('ak.pose')}</h4><div class="v3btns"><button onclick="akCopyPose()" title="Ctrl+C">${tt('ak.copy')}</button><button onclick="akPastePose(false)" ${AK.copied ? '' : 'disabled'} title="Ctrl+V">${tt('ak.paste')}</button>
      <button onclick="akPastePose(true)" ${AK.copied ? '' : 'disabled'} title="Ctrl+Shift+V">${tt('ak.paste_mirror')}</button><button onclick="akPut(akMirror(AK.clip, AK.pose))" title="${ttA('ak.mirror_title')}">${tt('ak.mirror')}</button>
      <button onclick="akSrcPose()" title="${ttA('ak.src_pose_title')}">${tt('ak.src_pose')}</button></div>${akLibHtml()}</section>
    ${key && key.length ? `<section><h4>${tt('ak.key_at', {part: akPartName(AK.selKey.part), f: AK.selKey.f})}</h4>
      <label class="v3f"><span>${tt('ak.ease')}</span><select onchange="akEase(this.value)">${AK_EASES.map(e => `<option value="${e}" ${key[0].e === e ? 'selected' : ''}>${akEaseName(e)}</option>`).join('')}</select></label>
      <div class="v3btns"><button onclick="akDelete()">${tt('ak.key_delete')}</button></div></section>` : ''}
    ${akSaveHtml()}`;
  el.scrollTop = at;
}
function akHold(which, on){ akChange(c => { for(const p of c.quad ? AK_LIMBS : [which + 'R', which + 'L']) c.hold[p] = !!on; }); }
/* The picked bone's own angles, typed. */
function akTurnTo(i, v){
  const c = AK.clip, ctl = akCtls().find(x => x.id === AK.sel), was = AK.pose;
  if(!ctl || !isFinite(v)) return;
  const e = crToEuler(v3aMat(was[ctl.bone].q));
  e[i] = v * Math.PI / 180;
  AK.pose = akKeeping(c.bones, akCopy(was), c.chains, akHeldLimbs().filter(p => !c.chains[p].includes(ctl.bone)), p => { p[ctl.bone].q = akQuat(crEuler(e)); });
  akKeep(was);
}
function akPlaceTo(i, v){
  const c = AK.clip, was = AK.pose;
  if(!isFinite(v)) return;
  AK.pose = akKeeping(c.bones, akCopy(was), c.chains, akHeldLimbs(), p => { p[c.hub].p[i] = v; });
  akKeep(was);
}

/* --- the kit's poses ---------------------------------------------------------------------------- */

const akRigType = () => /dwarf|hobbit|halfling/i.test(AK.skel) ? 'dwarf' : /bow|archer/i.test(AK.skel) ? 'archer' : 'infantry';
async function akLibOpen(){
  const mine = AK;
  try{
    const [lib, saved] = await Promise.all([api.get('/api/armory/poses'), api.get('/api/armory/poses/saved')]);
    AK_LIB = {rigs: {}, data: lib.rigs, poses: [...lib.poses.map(cgPoseSub), ...(saved.poses || [])].filter(p => !CG_POSE_HIDE.test(p.c))};
  }catch(e){ if(AK === mine){ AK.msg = errText(e); AK.bad = true; } }
  if(AK === mine) akSidePaint();
}
function akLibHtml(){
  const c = AK.clip;
  if(!c.bones.some(b => /^bone_pelvis$/i.test(b.name))) return '';           // the kit's rigs are a man's
  if(!AK_LIB) return `<div class="v3btns"><button onclick="akLibOpen()" title="${ttA('ak.library_title')}">${tt('ak.library')}</button></div>`;
  const cats = [...new Set(AK_LIB.poses.map(p => p.c))].sort((a, b) => cgFolderRank(a) - cgFolderRank(b) || a.localeCompare(b));
  if(!cats.includes(AK.cat)) AK.cat = cats[0] || '';
  return `<div class="aklib"><select onchange="akSet('cat', this.value)">${cats.map(x => `<option ${x === AK.cat ? 'selected' : ''}>${esc(x)}</option>`).join('')}</select>
    <select onchange="akSet('scope', this.value)" title="${ttA('ak.library_scope')}"><option value="whole">${tt('ak.part_all')}</option>${
      [['arms', tt('ak.scope_arms')], ['legs', tt('ak.scope_legs')], ['head', tt('ak.part_head')], ['body', tt('ak.part_body')]].map(([v, l]) => `<option value="${v}" ${v === AK.scope ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
    <div class="akposes">${AK_LIB.poses.map((p, i) => p.c === AK.cat ? `<button onclick="akLibPut(${i})">${esc(p.n)}</button>` : '').join('')}</div>`;
}
/* One of the kit's poses, solved on the kit's rig and put on this skeleton. */
function akLibPut(i){
  const c = AK.clip, type = akRigType(), rig = AK_LIB.rigs[type] = AK_LIB.rigs[type] || crRig(AK_LIB.data[type]);
  const W = crPoseOn(rig, crSolve(rig, crApply({}, AK_LIB.poses[i], 'whole'), type), v3.anim.data);
  const parts = {whole: AK_PARTS, arms: ['armR', 'armL'], legs: ['legR', 'legL'], head: ['head'], body: ['body']}[AK.scope];
  const pose = akTake(c, AK.pose, akFromWorld(c, W, AK.pose), parts);
  if(!parts.includes('body') || !parts.includes('legR')) pose[c.hub].p = AK.pose[c.hub].p.slice();
  akPut(pose);
}

/* --- the timeline ---------------------------------------------------------------------------------- */

const akPct = f => (f / (AK.clip.n - 1) * 100).toFixed(3) + '%';
/* Which frame of the action as it was opened each frame of the clip is made from. */
const akFrom = c => { const o = c.src.from; return c.map.map(x => { if(!o) return x; const i = Math.floor(x), j = Math.min(i + 1, o.length - 1); return o[i] + (o[j] - o[i]) * (x - i); }); };
/* Where the slot's hit and sounds fall on the clip: on the frames made from theirs. */
/* Whether the slot's hit says anything: the engine puts one in the middle of every
   action that is given none (animloose), an idle too. */
const akHits = () => AK.clip.hit != null || AK.row.impact_frame > 0 && AK.row.impact_frame !== AK.row.frames >> 1;
const akScaled = f => { const i = akFrom(AK.clip).findIndex(x => x >= f - 1e-3); return i < 0 ? AK.clip.n - 1 : i; };
function akTimePaint(){
  const el = document.getElementById('akTime'), c = AK.clip;
  if(!el || !c) return;
  const n = c.n, step = [1, 2, 5, 10, 20, 50, 100].find(s => (n - 1) / s <= 24) || 200, r = AK.row;
  const ticks = Array.from({length: Math.floor((n - 1) / step) + 1}, (_, i) => `<span style="left:${akPct(i * step)}">${i * step}</span>`).join('');
  const marks = (akHits() ? `<i class="v3aimp" style="left:${akPct(c.hit != null ? c.hit : akScaled(r.impact_frame))}" title="${ttA('ak.hit')}"></i>` : '')
    + (r.events || []).map(e => `<i class="v3aev" style="left:${akPct(Math.min(n - 1, akScaled(e.start)))}" title="${esc(e.type)} ${esc(e.name)}"></i>`).join('');
  const parts = ['all', ...AK_PARTS.filter(p => c.parts.some((x, i) => i && x === p && !c.bones[i].locked))];
  const row = p => {
    const at = p === 'all' ? akFrames(c) : c.keys[p].map(k => k.f), on = f => AK.selKey && AK.selKey.f === f && (AK.selKey.part === p || AK.selKey.part === 'all');
    return `<div class="akrow${p === 'all' ? ' all' : ''}"><span class="aklab">${akPartName(p)}</span><div class="aklane" data-part="${p}">${
      at.map(f => `<i class="akkey${on(f) ? ' on' : ''}" data-f="${f}" data-part="${p}" style="left:${akPct(f)}" title="${ttA('ak.key_title', {f})}"></i>`).join('')}${
      c.loop && at.includes(0) ? `<i class="akkey ghost" style="left:100%"></i>` : ''}</div></div>`;
  };
  el.innerHTML = `<div class="akbar">
      <button onclick="akHop(-1)" title="${ttA('ak.prev_key')}">⏮</button><button class="akplay" onclick="akPlay()">${v3.anim.playing ? tt('v3anim.pause') : tt('v3anim.play')}</button><button onclick="akHop(1)" title="${ttA('ak.next_key')}">⏭</button>
      <button class="primary" onclick="akKeep()" title="${ttA('ak.key_now_title')}">◆ ${tt('ak.key_now')}</button>
      <span class="count" id="akClock"></span><span class="akgap"></span>
      <label title="${ttA('ak.loop_title')}"><input type="checkbox" ${c.loop ? 'checked' : ''} onchange="akChange(c => akLoop(c, this.checked))"> ${tt('ak.loop')}</label>
      ${c.mode === 'free' && c.loop ? `<label title="${ttA('ak.ahead_title')}">${tt('ak.ahead')} ${akNum(c.travel[1], 'akChange(c => { c.travel = [c.travel[0], +this.value || 0]; })', .1)}</label>` : ''}
      ${AK.packable && (akHits() || /attack|fire|throw|shoot/i.test(r.action)) ? `<label title="${ttA('ak.hit_title')}">${tt('ak.hit')} ${akNum(c.hit != null ? c.hit : akScaled(r.impact_frame), 'akChange(c => { c.hit = Math.max(0, Math.min(c.n - 1, +this.value | 0)); })', 1)}</label>` : ''}
      <label>${tt('ak.length')} ${akNum(n - 1, 'akLengthTo(+this.value)', 2)}</label>
      <select id="akFit" title="${ttA('ak.length_title')}" onchange="AK.crop = this.value === 'crop'"><option value="fit">${tt('ak.length_fit')}</option><option value="crop" ${AK.crop ? 'selected' : ''}>${tt('ak.length_crop')}</option></select>
      <select onchange="v3AnimSpeed(this.value)" title="${ttA('v3anim.playback_speed')}">${[0.25, 0.5, 1, 2].map(s => `<option value="${s}" ${s === v3.anim.speed ? 'selected' : ''}>${s}×</option>`).join('')}</select>
    </div>
    <div class="akrows"><div class="akrow ruler"><span class="aklab">${tt('ak.frame')}</span><div class="aklane">${ticks}${marks}</div></div>${parts.map(row).join('')}
      <div class="akheadbox"><div class="akhead" id="akHead"></div></div></div>`;
  akHeadPaint();
}
function akHeadPaint(){
  const h = document.getElementById('akHead'), t = document.getElementById('akClock');
  if(h) h.style.left = akPct(AK.f);
  if(t) t.textContent = tt('ak.clock', {f: AK.f, last: AK.clip.n - 1, s: (AK.f / AK_FPS).toFixed(2)});
}
function akLengthTo(last){
  if(!isFinite(last) || last < 2) return akTimePaint();
  const stretch = !AK.crop;
  akChange(c => {
    const k = (akOdd(Math.min(1200, last) + 1) - 1) / (c.n - 1);
    if(c.hit != null) c.hit = Math.round(stretch ? c.hit * k : c.hit);
    akLength(c, Math.min(1200, last) + 1, stretch);
    if(c.hit != null) c.hit = Math.min(c.hit, c.n - 1);
  });
}
/* The timeline: a key dragged goes to another frame; anywhere else is the playhead. */
function akTimeDown(e){
  const lane = e.target.closest('.aklane');
  if(!lane || e.button || !AK.clip) return;
  e.preventDefault();
  const box = lane.getBoundingClientRect(), frame = x => Math.max(0, Math.min(AK.clip.n - 1, Math.round((x.clientX - box.left) / box.width * (AK.clip.n - 1))));
  const dot = e.target.closest('.akkey:not(.ghost)'), sel = dot ? {f: +dot.dataset.f, part: dot.dataset.part} : null;
  if(v3.anim.playing) akPlay();
  if(sel) AK.selKey = sel;
  akSeek(sel ? sel.f : frame(e));
  let to = sel && sel.f;
  const move = x => {
    if(!sel) return akSeek(frame(x));
    to = frame(x); dot.style.left = akPct(to); akHeadPaint();
  };
  const up = () => {
    window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', up);
    if(!AK) return;
    if(sel && to !== sel.f) akChange(c => { AK.selKey = {part: sel.part, f: akMoveKey(c, sel.f, to, akKeyParts(sel))}; AK.f = AK.selKey.f; });
    akPaint();
  };
  window.addEventListener('pointermove', move); window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up);
}

/* --- saving ------------------------------------------------------------------------------------------- */

/* Every frame as animedit._baked takes it. A bone that was never moved from its
   place in the action is not given places now either. */
function akEdits(){
  const c = AK.clip, B = akBake(c), bones = {}, r = v => v.map(x => Math.round(x * 1e6) / 1e6);
  B.bones.forEach((b, i) => {
    if(!i || c.bones[i].locked) return;
    bones[b.name] = {rot: b.rot.map(r)};
    if(i === c.hub || AK.hasPos.has(b.name)) bones[b.name].pos = b.pos.map(r);
  });
  const baked = {frames: c.n, bones, map: akFrom(c).map(x => Math.round(x * 1e3) / 1e3)};
  if(c.hit != null) baked.impact = c.hit;
  return {baked};
}
function akSaveHtml(){
  const ready = AK_PARTS.some(p => AK.clip.keys[p].length) || AK.clip.n !== akOdd(AK.srcs[0].length) || AK.clip.hit != null;
  if(AK.packable && !AK.slots){
    AK.slots = [];
    api.get('/api/model/slot_names').then(r => { if(AK){ AK.slots = r.slots || []; akSidePaint(); } }).catch(() => {});
  }
  const full = new Map(((v3AnimSk() || {}).actions || []).map(a => [a.slot, a.action])), opt = s => `<option value="${s.slot}" ${String(s.slot) === AK.into ? 'selected' : ''}>${esc(s.label)}</option>`;
  const others = (AK.slots || []).filter(s => s.slot !== AK.row.slot);
  return `<section><h4>${tt('common.save')}</h4>
    ${AK.packable ? `<label class="v3f"><span>${tt('ak.save_to')}</span><select onchange="akSet('into', this.value)"><option value="">${tt('ak.save_here', {action: esc(AK.row.action)})}</option>
      <optgroup label="${ttA('ak.save_empty')}">${others.filter(s => !full.has(s.slot)).map(opt).join('')}</optgroup><optgroup label="${ttA('ak.save_other')}">${others.filter(s => full.has(s.slot)).map(opt).join('')}</optgroup></select></label>` : ''}
    <label class="v3f"><span>${tt('ak.save_name')}</span><input type="text" value="${esc(AK.name)}" spellcheck="false" onchange="akSet('name', this.value)"></label>
    ${AK.packable ? `<div class="akticks"><label title="${ttA('v3anim.the_new_animation_also_written_loose')}"><input type="checkbox" ${AK.keep ? 'checked' : ''} onchange="akSet('keep', this.checked)"> ${tt('v3anim.keep_the_mod_rebuildable')}</label></div>` : ''}
    <button class="primary" onclick="akSave()" ${AK.busy || !ready ? 'disabled' : ''}>${tt('ak.save')}</button>
    ${ready ? '' : `<div class="count">${tt('ak.nothing_yet')}</div>`}</section>`;
}
async function akSave(){
  const mine = AK, pack = AK.packable;
  const body = Object.assign({mod: AK.mod, skeleton: AK.skel, rel: AK.rel, edits: akEdits()},
    pack ? {slot: AK.row.slot, name: AK.name, keep_rebuildable: AK.keep, into: AK.into === '' ? null : +AK.into} : {save_as: AK.name, assign: {skeleton: AK.skel, action: AK.row.action, scope: 'skeleton'}});
  const url = x => `/api/model/anim/${pack ? 'pack' : 'save'}_${x}`, say = (msg, bad) => { if(AK === mine){ AK.msg = msg; AK.bad = !!bad; AK.busy = false; akSidePaint(); const el = document.getElementById('akSide'); if(el) el.scrollTop = 0; } };
  AK.busy = true; akSidePaint();
  try{
    const r = await api.post(url('plan'), body), p = r.plan;
    if(AK !== mine) return;
    if(r.error || !p || !p.ok) return say(r.error || tt('v3anim.nothing_to_save'), true);
    if(!confirm(pack ? tt('v3anim.save_this_edit_into_s_pack', {mod: AK.mod, v3AnimPackMsg: v3AnimPackMsg(p)})
      : tt('v3anim.save_confirm', {target: p.target, state: p.overwrites ? tt('v3anim.it_replaces_the_file_of_that') : tt('v3anim.a_new_file'), notes: (p.notes || []).map(n => '  ' + n).join('\n\n')}))) return say('');
    const w = await api.post(url('apply'), body);
    if(w.error) return say(w.error, true);
    activity(tt('v3anim.saved_animation'), w.summary || tt('v3anim.target_in_mod', {target: w.target, mod: mine.mod}));
    say(pack ? tt('v3anim.saved_as_log_can_undo_it', {new_path: w.new_path}) : tt('v3anim.saved_log_can_undo_it', {target: w.target}));
  }catch(e){ say(errText(e), true); }
}
