/* v3anim.js - a battle model that moves (Phase 55b)

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Loaded
   after viewer3d.js, whose `v3` state, tick loop and side panel this
   hooks into; viewer3d.js calls in here only through `typeof` guards. */
/* =========================================================================
   PLAYING A MODEL'S ANIMATIONS - the chain, then the skin.

   The chain is the server's (animview.entry_view, Phase 80): a modeldb entry
   names its skeleton sets, one per mount type, and every filled slot of each
   skeleton in the mod's skeletons.dat is an action, named by Phase 78's slot
   table and read straight out of pack.dat with the packed skeleton's bones -
   which is why every request for keys carries the skeleton's name. A loose
   file at the same path is preferred; a skeleton the pack has not got falls
   back to Phase 55's chain, descr_skeleton.txt and loose files only.

   The skin is done HERE, on the CPU, into the same position and normal buffers
   the static model draws from. A soldier is 30 000 vertices over two bones
   each, which is a millisecond a frame; skinning in the shader would mean a
   second program, a bone-count ceiling WebGL 1 sets low, and the wireframe and
   UV tools taught about it - for no frame a person could see.

   Four facts about the files drive it (casanim.py and mesh.py have the
   measurements):

     * a rotation key is a quaternion x y z w, and a position key is an OFFSET
       from the bone's pivot - a soldier's pelvis keys its height, every other
       bone keys zero and sits at its pivot;
     * the model's bind pose is the skeleton with every rotation identity and
       the pelvis at the origin: vertices sit around their bones' pivots,
       chained from zero, arms out in a T;
     * a vertex has two weights, and its two bones are named by index into the
       model's own bone table - which is tied to the skeleton by NAME, because
       the model carries weapon and shield bones the skeleton does not;
     * the animation stands the man on the ground, pelvis at about 0.97, while
       the model is framed around its pelvis at 0 - so the pose is lowered by
       the model's own lowest point, and the ground stays where the still model
       had its feet.

   A strat .cas adds a fifth: it is full size, while its packed skeleton and
   actions are already scaled (0.7 on every human one) and the game scales the
   model by its entry instead. v3aGrow brings the action to the model's size.

   80b assembles the unit as the game does. The server hangs each WEAPON
   skeleton's bones (bone_weapon01, bone_shield) under the body's hand for the
   action's slot, so a mesh weighted to them - 1 066 of ROCSS's 1 800 soldier
   meshes - moves its weapon with the arm; a rider can be drawn ON HIS MOUNT,
   the mount playing the same slot and the rider's pose carried by its root
   bone at descr_mount.txt's rider_offset; a strat .cas plays by the skeleton
   its descr_model_strat.txt entry names; and the same action out of another
   mod can stand beside it, which is how a port is checked.

   And one about the actions: a CYCLE travels. MTW2_Mace's walk carries the
   pelvis 1.62 forward over its 0.9 s and its charge 2.58, so looped as written
   the man strides out of the frame and snaps back. A cycle is known by its
   last key being its first for every bone's rotation (exactly, on those two),
   and is played in place by taking its travel out evenly over the loop - see
   v3aTravel. A death or a turn does not close, and keeps its motion.
   ========================================================================= */

/* --- the arithmetic (pure: tests/test_v3anim.py runs these under node) ---- */

/* Each track's LOCAL rotation and position at `t` seconds, looping - the
   mirror of casanim.sample(), which is the reference it is tested against. */
function v3aSample(anim, t){
  const times = anim.times || [];
  const end = times.length ? times[times.length-1] : 0;
  if(times.length > 1 && end > 0) t = ((t % end) + end) % end;
  let i = 0, f = 0;
  if(times.length > 1){
    i = times.length - 2; f = 1;
    for(let k = 0; k < times.length - 1; k++){
      if(times[k+1] >= t){
        const span = times[k+1] - times[k];
        i = k; f = span <= 0 ? 0 : (t - times[k]) / span;
        break;
      }
    }
  }
  const grow = anim.grow || 1;
  return anim.bones.map(b => {
    const rk = b.rot.length, pk = b.pos.length;
    const at = (arr, k) => arr[Math.max(0, Math.min(k, arr.length-1))];
    let q;
    if(rk > 1) q = v3aSlerp(at(b.rot, i), at(b.rot, i+1), f);
    else q = rk ? v3aQNorm(b.rot[0]) : [0,0,0,1];
    let off = [0,0,0];
    if(pk > 1){
      const a = at(b.pos, i), c = at(b.pos, i+1);
      off = [0,1,2].map(k => a[k] + (c[k]-a[k]) * f);
    }else if(pk) off = b.pos[0];
    return {q, p: [0,1,2].map(k => (b.pivot[k] + off[k]) * grow)};
  });
}

function v3aQNorm(q){
  const n = Math.hypot(q[0], q[1], q[2], q[3]) || 1;
  return [q[0]/n, q[1]/n, q[2]/n, q[3]/n];
}

function v3aSlerp(a, b, f){
  let dot = a[0]*b[0] + a[1]*b[1] + a[2]*b[2] + a[3]*b[3];
  if(dot < 0){ b = [-b[0], -b[1], -b[2], -b[3]]; dot = -dot; }   // the short way
  let q;
  if(dot > 0.9995) q = [0,1,2,3].map(k => a[k] + (b[k]-a[k]) * f);
  else{
    const th = Math.acos(Math.max(-1, Math.min(1, dot))), s = Math.sin(th);
    const wa = Math.sin((1-f)*th) / s, wb = Math.sin(f*th) / s;
    q = [0,1,2,3].map(k => wa*a[k] + wb*b[k]);
  }
  return v3aQNorm(q);
}

/* A unit quaternion as a row-major 3x3. */
function v3aMat(q){
  const [x,y,z,w] = q;
  return [1-2*(y*y+z*z), 2*(x*y-z*w),   2*(x*z+y*w),
          2*(x*y+z*w),   1-2*(x*x+z*z), 2*(y*z-x*w),
          2*(x*z-y*w),   2*(y*z+x*w),   1-2*(x*x+y*y)];
}
function v3aMul(a, b){
  const o = new Array(9);
  for(let r = 0; r < 3; r++) for(let c = 0; c < 3; c++)
    o[r*3+c] = a[r*3]*b[c] + a[r*3+1]*b[3+c] + a[r*3+2]*b[6+c];
  return o;
}
function v3aApply(m, v){
  return [m[0]*v[0]+m[1]*v[1]+m[2]*v[2],
          m[3]*v[0]+m[4]*v[1]+m[5]*v[2],
          m[6]*v[0]+m[7]*v[1]+m[8]*v[2]];
}

/* Every track's WORLD rotation and position at `t`. A parent always comes
   before its children in these files, which casanim's parent check holds. */
function v3aPose(anim, t){
  const local = v3aSample(anim, t);
  const out = [];
  anim.bones.forEach((b, i) => {
    const m = v3aMat(local[i].q);
    const par = b.parent >= 0 && b.parent < i ? out[b.parent] : null;
    if(!par){ out.push({m, p: local[i].p}); return; }
    const d = v3aApply(par.m, local[i].p);
    out.push({m: v3aMul(par.m, m),
              p: [par.p[0]+d[0], par.p[1]+d[1], par.p[2]+d[2]]});
  });
  return out;
}

/* The bind pose: identity rotations, pivots chained from the root. */
function v3aBind(anim){
  const out = [], grow = anim.grow || 1;
  anim.bones.forEach((b, i) => {
    const par = b.parent >= 0 && b.parent < i ? out[b.parent] : [0,0,0];
    out.push([par[0]+b.pivot[0]*grow, par[1]+b.pivot[1]*grow, par[2]+b.pivot[2]*grow]);
  });
  return out;
}

/* What an action's lengths are multiplied by to fit a strat model drawn at
   its file's size. The game draws the model at its entry's scale (`set`) on
   the skeleton at the skeleton's (`sk`): a packed action has the skeleton's in
   it already, a loose one is given it by the game. 1 for a battle model, whose
   set names no scale. */
function v3aGrow(set, sk, loose){
  if(!set || !set.scale) return 1;
  return (loose ? (sk && sk.scale) || 1 : 1) / set.scale;
}

/* The bind pose the model was made on: its own bones where it says where they
   stand (a strat .cas, which need not be its skeleton's), else the skeleton's. */
function v3aSkinBind(geo, anim){
  const out = v3aBind(anim);
  if(!geo.bind) return out;
  const at = new Map(anim.bones.map((b, i) => [b.name.toLowerCase(), i]));
  geo.bones.forEach((n, i) => {
    const k = at.get((n || '').toLowerCase());
    if(k !== undefined && geo.bind[i]) out[k] = geo.bind[i];
  });
  return out;
}

/* How far a CYCLE carries the pelvis across the ground in one loop, as
   [x, z], or null for an action that is not a cycle. A cycle closes: every
   bone's last rotation key is its first (q or -q, which are one rotation).
   The hub is the root's first child, the pelvis on every soldier. */
function v3aTravel(anim){
  const hub = anim.bones.findIndex(b => b.parent === 0);
  if(hub < 0) return null;
  for(const b of anim.bones){
    if(b.rot.length < 2) continue;
    const a = b.rot[0], z = b.rot[b.rot.length-1];
    const same = Math.max(...[0,1,2,3].map(k => Math.abs(a[k] - z[k])));
    const flip = Math.max(...[0,1,2,3].map(k => Math.abs(a[k] + z[k])));
    if(Math.min(same, flip) > 0.01) return null;
  }
  const p = anim.bones[hub].pos;
  if(p.length < 2) return [0, 0];
  const a = p[0], z = p[p.length-1], grow = anim.grow || 1;
  return [(z[0] - a[0]) * grow, (z[2] - a[2]) * grow];
}

/* A rider's action: its pelvis never leaves the origin, because a rider (the
   HR_* and CR_* folders) keeps its pelvis as the control bone and is carried
   by its mount. Such a pose is drawn where the model sits, not lowered onto
   the ground as a man on foot is. */
function v3aCarried(anim){
  const hub = anim.bones.findIndex(b => b.parent === 0);
  if(hub < 0) return false;
  const b = anim.bones[hub];
  if(Math.abs(b.pivot[1]) > 0.05) return false;
  return (b.pos || []).every(p => Math.abs(p[1]) < 0.05);
}

/* The model's bones -> the animation's tracks, by name. A bone the skeleton
   does not have goes to the limb that holds what hangs off it: a shield to
   the left elbow, a bow and its string to the left hand (one hand, so the
   bow keeps its shape), a weapon to the right hand. Left on the pelvis, a
   shield or a bow floated beside a man whose arms moved. Any other goes with
   the pelvis, so it at least travels with the man. Returns the map and the
   names it put on the pelvis. */
const V3A_HOLDERS = [[/shield/, ['bone_lelbow', 'bone_lhand']],
  [/bow|string/, ['bone_lhand', 'bone_lelbow']], [/weapon|sling/, ['bone_rhand', 'bone_relbow']]];
function v3aBoneMap(meshBones, anim){
  const byName = new Map(anim.bones.map((b, i) => [b.name.toLowerCase(), i]));
  // the pelvis is the root's first child: the Scene Root itself never moves
  let hub = anim.bones.findIndex(b => b.parent === 0);
  if(hub < 0) hub = 0;
  const missing = [];
  const map = (meshBones || []).map(n => {
    const low = (n || '').toLowerCase(), i = byName.get(low);
    if(i !== undefined) return i;
    const held = V3A_HOLDERS.find(([re]) => re.test(low));
    const by = held && held[1].map(h => byName.get(h)).find(x => x !== undefined);
    if(by !== undefined) return by;
    missing.push(n); return hub;
  });
  return {map, missing};
}

/* Skin the model into `outPos` / `outNrm` for one pose. `shift` is added to
   every vertex: the lift that stands the pose where the model stood (the
   fourth fact at the top of this file), and a cycle's travel taken out. */
function v3aSkin(geo, pose, bind, map, outPos, outNrm, shift){
  const P = geo.positions, N = geo.normals, W = geo.weights, J = geo.joints;
  const nb = map.length;
  // per model bone: the matrix and the translation that take a bind-pose
  // vertex to its posed place, v' = M (v - bind) + p = M v + (p - M bind)
  const M = new Float32Array(nb * 9), T = new Float32Array(nb * 3);
  for(let b = 0; b < nb; b++){
    const k = map[b], m = pose[k].m, j = bind[k];
    const mj = v3aApply(m, j);
    for(let e = 0; e < 9; e++) M[b*9+e] = m[e];
    T[b*3]   = pose[k].p[0] - mj[0] + shift[0];
    T[b*3+1] = pose[k].p[1] - mj[1] + shift[1];
    T[b*3+2] = pose[k].p[2] - mj[2] + shift[2];
  }
  const n = geo.vertices;
  for(let v = 0; v < n; v++){
    const x = P[v*3], y = P[v*3+1], z = P[v*3+2];
    let ox = 0, oy = 0, oz = 0, nx = 0, ny = 0, nz = 0;
    // weight 0 on both: a rigid part (a shield, a helmet), held wholly by
    // its first bone, as the game holds it
    const rigid = W[v*2] <= 0 && W[v*2+1] <= 0;
    for(let s = 0; s < 2; s++){
      const w = rigid ? (s ? 0 : 1) : W[v*2+s];
      if(w <= 0) continue;
      let b = J[v*2+s];
      if(b >= nb) b = 0;
      const o = b*9, t = b*3;
      ox += w * (M[o]*x   + M[o+1]*y + M[o+2]*z + T[t]);
      oy += w * (M[o+3]*x + M[o+4]*y + M[o+5]*z + T[t+1]);
      oz += w * (M[o+6]*x + M[o+7]*y + M[o+8]*z + T[t+2]);
      if(N){
        const a = N[v*3], c = N[v*3+1], d = N[v*3+2];
        nx += w * (M[o]*a   + M[o+1]*c + M[o+2]*d);
        ny += w * (M[o+3]*a + M[o+4]*c + M[o+5]*d);
        nz += w * (M[o+6]*a + M[o+7]*c + M[o+8]*d);
      }
    }
    outPos[v*3] = ox; outPos[v*3+1] = oy; outPos[v*3+2] = oz;
    if(N && outNrm){ outNrm[v*3] = nx; outNrm[v*3+1] = ny; outNrm[v*3+2] = nz; }
  }
}

/* --- a sequence (80) ------------------------------------------------------
   Several actions of one skeleton back to back, as one timeline. With OVERLAP
   the next starts `blend` seconds before the last ends and the two are
   crossfaded across that window (Makanyane's "overlap": smooth playback);
   without it each plays exactly as stored, end to end, for inspecting. Pure,
   so tests/test_v3anim.py runs these under node. */

/* Where each action starts on the shared timeline, and how long the whole is. */
function v3aSeqPlan(anims, blend){
  let at = 0;
  const segs = [];
  anims.forEach((a, i) => {
    const t = (a && a.times) || [];
    const len = t.length ? t[t.length-1] : 0;
    const b = i && blend > 0 ? Math.min(blend, len / 2, segs[i-1].len / 2) : 0;
    at -= b;
    segs.push({start: at, len, blend: b});
    at += len;
  });
  return {segs, total: Math.max(0, at)};
}

/* One action's local pose at `t`, held at its last key rather than looping. */
function v3aSampleAt(anim, t){
  const times = anim.times || [];
  const end = times.length ? times[times.length-1] : 0;
  return v3aSample(anim, Math.max(0, Math.min(t, end > 0 ? end - 1e-6 : 0)));
}

/* The sequence's local pose at `t` (looping over the whole). The pelvis is
   pinned over the ground: each action's root motion starts from its own
   origin, so played end to end the man would snap back at every join. */
function v3aSeqSample(anims, t, blend){
  const {segs, total} = v3aSeqPlan(anims, blend);
  if(!segs.length) return [];
  if(total > 0) t = ((t % total) + total) % total;
  let i = segs.length - 1;
  for(let k = 0; k < segs.length; k++) if(t < segs[k].start + segs[k].len){ i = k; break; }
  const at = (k) => t - segs[k].start;
  let out = v3aSampleAt(anims[i], at(i));
  const nx = segs[i+1];
  if(nx && nx.blend > 0 && t >= nx.start){
    const f = Math.min(1, (t - nx.start) / nx.blend);
    const nxt = v3aSampleAt(anims[i+1], at(i+1));
    out = out.map((c, b) => nxt[b] ? {q: v3aSlerp(c.q, nxt[b].q, f),
                                       p: [0,1,2].map(k => c.p[k] + (nxt[b].p[k] - c.p[k]) * f)} : c);
  }
  const hub = anims[i].bones.findIndex(b => b.parent === 0);
  if(hub >= 0 && out[hub]) out[hub] = {q: out[hub].q, p: [0, out[hub].p[1], 0]};
  return out;
}

/* World pose from a local one: v3aPose's chaining, for a pose not sampled
   from one animation. */
function v3aPoseOf(bones, local){
  const out = [];
  bones.forEach((b, i) => {
    const m = v3aMat(local[i].q);
    const par = b.parent >= 0 && b.parent < i ? out[b.parent] : null;
    if(!par){ out.push({m, p: local[i].p}); return; }
    const d = v3aApply(par.m, local[i].p);
    out.push({m: v3aMul(par.m, m), p: [par.p[0]+d[0], par.p[1]+d[1], par.p[2]+d[2]]});
  });
  return out;
}

/* --- a rider on his mount (80b) -------------------------------------------
   The mount's root bone (bone_H_Saddle on a horse) carries the rider: every
   world bone of the rider's pose is taken into the root's frame, offset by
   descr_mount.txt's rider_offset, "(x, y, z) for the rider relative to horse
   or camel root node". `root` is the root's world {m, p}, `lift` what the
   mount itself was shifted by. Pure, so tests/test_v3anim.py runs it. */
function v3aCarry(pose, root, off, lift){
  const o = off || [0, 0, 0], l = lift || [0, 0, 0];
  return pose.map(b => {
    const d = v3aApply(root.m, [b.p[0] + o[0], b.p[1] + o[1], b.p[2] + o[2]]);
    return {m: v3aMul(root.m, b.m),
            p: [root.p[0] + l[0] + d[0], root.p[1] + l[1] + d[1], root.p[2] + l[2] + d[2]]};
  });
}

/* Which of the mount's actions plays under the rider's `slot`: the same slot
   when the mount fills it, else its standing idle, else its default. Returns
   the row and whether it is the same slot. */
function v3aMountRow(actions, slot){
  const rows = (actions || []).filter(r => r.playable);
  const at = n => rows.find(r => r.slot === n);
  const same = slot != null ? at(slot) : null;
  if(same) return {row: same, same: true};
  return {row: at(0) || at(686) || rows[0] || null, same: false};
}

/* --- the picker ------------------------------------------------------------
   The list is the server's (animview.entry_view): the entry's skeleton sets,
   one per mount type, and every filled slot of each skeleton in the mod's
   skeletons.dat, named, grouped by family and played straight out of
   pack.dat. A mod with no pack of its own plays vanilla's, and says so. */

/* Called by v3Load once a model's geometry is in: a skinned .mesh asks which
   actions its skeletons have. A .cas and a static model have none to ask for. */
async function v3AnimInit(){
  // a mod's loose mesh has no entry, so no skeleton is named for it. A folder
  // model borrows the packs of the mod picked at the top, and its skeleton is
  // named by its entry, guessed from its folder, or picked by hand.
  if(!v3 || !v3.geo || !v3.geo.skinned || (v3.loose && !v3IsFolder())) return v3AnimPanel();
  if(!v3.anim) v3.anim = {list: null, set: 0, skel: '', find: '', key: '', data: null,
                          playing: true, t: 0, speed: 1, err: '',
                          seq: [], seqData: null, seqOn: false, overlap: true,
                          weapons: true, mount: null, twin: null};
  // a folder model's animations are the top mod's, so a new mod is a new list
  if(v3.anim.list && v3.anim.from === v3AnimMod()) return v3AnimPanel();
  if(v3.anim.list) Object.assign(v3.anim, {list: null, set: 0, skel: '', key: '', data: null, mount: null});
  v3.anim.from = v3AnimMod();
  const mine = v3;
  let list;
  // a strat .cas is played by the skeleton its descr_model_strat.txt entry names
  const url = v3.cas ? `/api/map/model/anims?mod=${enc(v3AnimMod())}&rel=${enc(v3.cas)}`
            : v3IsFolder() ? `/api/model/anims?mod=${enc(v3AnimMod())}&folder=${enc(v3.mod)}`
                + (v3.loose ? `&loose=${enc(v3.loose)}` : `&entry=${enc(v3.entry)}`)
                + (v3.anim.handSkel ? `&skel=${enc(v3.anim.handSkel)}` : '')
                     : `/api/model/anims?mod=${enc(v3AnimMod())}&entry=${enc(v3.animEntry || v3.entry)}`;
  try{ list = await api.get(url); }
  catch(e){ list = {error: ''+e}; }
  if(v3 !== mine) return;
  v3.anim.list = list;
  // a rider's entry: the mounts its units ride, to show it on one
  if(!v3.cas && (list.sets || []).some(x => (x.mount || 'none').toLowerCase() !== 'none')){
    v3.anim.mount = {on: false, list: null, pick: 0, x: null, data: null, err: ''};
    api.get(`/api/model/mounts?mod=${enc(v3AnimMod())}&entry=${enc(v3.animEntry || v3.entry)}${v3IsFolder() ? `&folder=${enc(v3.mod)}` : ''}`)
      .then(r => { if(v3 === mine && v3.anim.mount){ v3.anim.mount.list = r; v3AnimPanel(); } })
      .catch(e => { if(v3 === mine && v3.anim.mount){ v3.anim.mount.err = '' + e; v3AnimPanel(); } });
  }
  const want = v3.host === 'atV3' && typeof atWant === 'function' ? atWant() : '';
  v3AnimWantSet(want);
  const set = (list.sets || [])[v3.anim.set] || (list.sets || [])[0];
  if(set && !v3.anim.skel) v3.anim.skel = set.primary || set.secondary || '';
  v3AnimPanel();
  v3ExportPanel();
  if(want) v3AnimWantPlay();
  if(v3.host === 'awsView' && typeof awsIdle === 'function') awsIdle();
  if(v3.host === 'mtV3' && typeof mtIdle === 'function') mtIdle();
  if(v3.line) v3LineIdle();
  if(v3.host === 'akV3') akReady();                    // 149: the keyframe editor
}

/* 2026-12-09, the Models editor's Animations tab (animtab.js): the set that
   plays skeleton `want`, and that skeleton, then its first action playing. */
function v3AnimWantSet(want){
  const a = v3 && v3.anim, sets = (a && a.list && a.list.sets) || [], w = (want || '').toLowerCase();
  if(!w) return false;
  for(let n = 0; n < sets.length; n++){
    const hit = [sets[n].primary, sets[n].secondary].find(s => (s || '').toLowerCase() === w);
    if(hit){ a.set = n; a.skel = hit; return true; }
  }
  return false;
}
function v3AnimWantPlay(){
  const sk = v3AnimSk(), row = v3AnimRow(akBackKey()) || sk && (sk.actions || []).find(r => r.playable);
  if(row) v3AnimPick(v3AnimKey(row));
}
/* The tab's entry is open already: only the skeleton changes. */
function v3AnimInitWant(){
  if(!v3 || !v3.anim || typeof atWant !== 'function') return;
  if(!v3AnimWantSet(atWant())) return;
  v3AnimSeqClear(true);
  v3.anim.key = '';
  v3AnimPanel();
  v3AnimWantPlay();
}

/* The skeleton being played, from the list. */
function v3AnimSk(){
  const a = v3 && v3.anim, L = a && a.list;
  return L && L.skeletons ? L.skeletons[(a.skel || '').toLowerCase()] || null : null;
}
function v3AnimKey(row){ return row.slot != null ? String(row.slot) : 'a:' + row.action; }
function v3AnimRow(key){
  const sk = v3AnimSk();
  return sk && (sk.actions || []).find(r => v3AnimKey(r) === key) || null;
}

function v3AnimStats(r){
  const bits = [];
  if(r.frames) bits.push(tt('v3anim.stat_frames',{frames:r.frames}));
  if(r.duration != null) bits.push(tt('v3anim.stat_seconds',{seconds:(+r.duration).toFixed(2)}));
  if(r.distance > 0.01) bits.push(tt('v3anim.stat_metres',{metres:(+r.distance).toFixed(2)}));
  return bits.join(' · ');
}

/* The option list, by family, filtered by the find box. */
function v3AnimListHtml(){
  const a = v3.anim, sk = v3AnimSk(), L = a.list;
  const q = (a.find || '').trim().toLowerCase();
  const rows = (sk.actions || []).filter(r => !q || r.action.toLowerCase().includes(q)
                                         || (r.file || '').toLowerCase().includes(q));
  if(!rows.length) return `<option disabled>${tt('v3anim.nothing_matches',{find:esc(a.find)})}</option>`;
  return (L.families || [{id: 'other', label: tt('v3anim.actions')}]).map(f => {
    const mine = rows.filter(r => (r.family || 'other') === f.id);
    if(!mine.length) return '';
    return `<optgroup label="${esc(f.label)} (${mine.length})">${mine.map(r => {
      const k = v3AnimKey(r);
      return `<option value="${esc(k)}" ${k === a.key ? 'selected' : ''} ${r.playable ? '' : 'disabled'}
        title="${esc(r.path || r.file || '')}">${esc(r.action)}${r.playable ? '' : ' - not in the pack'}${
        v3AnimStats(r) ? ' · ' + v3AnimStats(r) : ''}</option>`;
    }).join('')}</optgroup>`;
  }).join('');
}

function v3AnimPanel(){
  v3AnimPanelBody();
  if(v3 && v3.host === 'akV3'){ akMountSeen(); akSwapPaint(); }          // 149f, 149i: the keyframe editor shows the mount's part and the kit's itself
  const host = document.getElementById('v3anim');
  if(host && v3IsFolder() && v3.anim) host.insertAdjacentHTML('afterbegin', v3AnimFolderBar());
}

/* A folder model's line above its animations: whose packs they come from, how
   its skeleton was found, and any skeleton in those packs to use instead. */
function v3AnimFolderBar(){
  const a = v3.anim, L = a.list || {}, f = L.found || {};
  const known = L.known || [];
  const how = a.handSkel ? tt('v3anim.folder_skel_hand')
    : f.why === 'bmdb' ? tt('v3anim.folder_skel_bmdb',{file:esc(f.from)})
    : f.why === 'entry' ? tt('v3anim.folder_skel_entry')
    : f.why === 'cas' ? tt('v3anim.folder_skel_cas',{file:esc(f.from)})
    : L.sets && !L.sets.length ? tt('v3anim.folder_skel_none') : '';
  const set = (L.sets || [])[a.set] || (L.sets || [])[0] || {};
  const cur = (a.handSkel || set.primary || '').toLowerCase();
  return `<div class="count">${tt('v3anim.folder_anims_from',{mod:esc(v3AnimMod() || '-')})} ${how}</div>
    ${known.length ? `<label class="v3f"><span>${tt('v3anim.folder_pick_skeleton')}</span>
      <select onchange="v3AnimHandSkel(this.value)">
        <option value="">${tt('v3anim.folder_skel_as_found')}</option>
        ${known.map(n => `<option value="${esc(n)}" ${a.handSkel && n.toLowerCase() === cur ? 'selected' : ''}>${esc(n)}</option>`).join('')}
      </select></label>` : ''}`;
}

function v3AnimHandSkel(name){
  if(!v3 || !v3.anim) return;
  Object.assign(v3.anim, {handSkel: name, list: null, set: 0, skel: '', key: '', data: null, mount: null});
  v3AnimInit();
}

function v3AnimPanelBody(){
  const host = document.getElementById('v3anim');
  if(!host) return;
  if(!v3 || !v3.geo || !v3.geo.skinned || !v3.anim){
    host.innerHTML = '';
    return;
  }
  const a = v3.anim, L = a.list;
  if(!L){ host.innerHTML = `<div class="k">${tt('v3anim.animation_reading_the_packs')}</div>`; return; }
  if(L.error){ host.innerHTML = `<div class="k">${tt('v3anim.animation')}</div><div class="w-bad">${esc(L.error)}</div>`; return; }
  const sets = L.sets || [];
  if(!sets.length){
    host.innerHTML = `<div class="k">${tt('v3anim.animation')}</div><div class="count">${tt(v3IsFolder() ? 'v3anim.folder_no_skeleton' : 'v3anim.this_entry_names_no_skeleton')}</div>`;
    return;
  }
  const set = sets[a.set] || sets[0];
  const setSel = sets.length > 1 && v3.cas
    ? `<label class="v3f"><span>${tt('v3anim.skeleton')}</span><select onchange="v3AnimSet(this.value)">${
        sets.map((x, n) => `<option value="${n}" ${n === a.set ? 'selected' : ''}>${esc(x.primary)}${
          x.entry ? ' · ' + esc(x.entry) : ''}</option>`).join('')}</select></label>`
    : sets.length > 1
    ? `<label class="v3f"><span>${tt('v3anim.skeleton_set')}</span><select onchange="v3AnimSet(this.value)">${
        sets.map((x, n) => `<option value="${n}" ${n === a.set ? 'selected' : ''}>${esc(x.mount)} · ${
          esc([x.primary, x.secondary].filter(Boolean).join(' / '))}</option>`).join('')}</select></label>` : '';
  const bodies = [set.primary, set.secondary].filter(Boolean);
  const skSel = v3.cas ? '' : `<label class="v3f"><span>${tt('v3anim.skeleton')}</span><select onchange="v3AnimSkel(this.value)">${
    bodies.map((n, i) => {
      const s = L.skeletons[n.toLowerCase()] || {};
      return `<option value="${esc(n)}" ${n.toLowerCase() === (a.skel || '').toLowerCase() ? 'selected' : ''}>${
        i ? 'secondary' : 'primary'}: ${esc(n)} · ${s.packed ? `${(s.actions || []).length} actions`
          : s.found ? tt('v3anim.in_descr_skeleton_txt',{n:(s.actions || []).length}) : tt('v3anim.not_in_the_pack')}</option>`;
    }).join('')}</select></label>`;
  const sk = v3AnimSk();
  let body;
  if(!sk || (!sk.packed && !sk.found)){
    body = `<div class="w-warn">${tt('v3anim.neither_the_skeleton_pack_nor_descr',{skel:esc(a.skel)})} `
         + `${tt('v3anim.so_the_game_cannot_animate_this')}</div>`;
  }else{
    body = `<label class="v3f"><span>${tt('common.find')}</span><input type="search" value="${esc(a.find)}"
        placeholder="${ttA('v3anim.walk_charge_die_a_file_name')}" oninput="v3AnimFind(this.value)"></label>
      <select id="v3alist" class="v3alist" size="11" onchange="v3AnimPick(this.value)"
        ondragover="v3AnimMs3dOver(event)" ondrop="v3AnimMs3dDrop(event)">${v3AnimListHtml()}</select>
      <div class="v3btns"><button onclick="v3AnimPick('')" ${a.key || a.seqOn ? '' : 'disabled'}>${tt('v3anim.still')}</button>
        <button onclick="v3AnimSeqAdd()" ${a.key ? '' : 'disabled'} title="${ttA('v3anim.add_this_action_to_the_end')}">${tt('v3anim.sequence')}</button>
        <button onclick="document.getElementById('v3ams3d').click()" ${v3AnimPackable(v3AnimRow(a.key)) ? '' : 'disabled'}
          title="${ttA('v3ms3d.load_title')}">${tt('v3ms3d.load')}</button>
        <input type="file" id="v3ams3d" accept="${betaOn() ? '.glb,.dae,.ms3d' : '.ms3d'}" style="display:none" onchange="v3AnimMs3dFile(this.files[0]); this.value=''"></div>`
      + v3AnimSeqHtml()
      + (a.data ? v3AnimPlayHtml() : '')
      + `<div class="count">${sk.packed
          ? tt('v3anim.actions_filled_slots_played_from_pack',{actions_n:sk.actions.length,skeleton:esc(sk.skeleton),
              pack:L.packs === 'vanilla' ? tt('v3anim.vanillas_skeleton_pack_this_mod_ships')
                                         : tt('v3anim.this_mods_skeleton_pack')})
          : tt('v3anim.not_in_the_skeleton_pack_only_loose')}</div>`;
  }
  const wnote = v3AnimWeaponsHtml(set);
  const casNote = v3.cas ? (L.guessed
      ? `<div class="w-warn">${tt('v3anim.no_entry_in_descr_model_strat')}</div>`
      : `<div class="count">${tt('v3anim.played_by_the_skeleton_its_descr',{x:esc(set.entry || '')})}</div>`) : '';
  const notes = [];
  if(a.err) notes.push(`<div class="w-bad">${esc(a.err)}</div>`);
  if(a.data && a.missing && a.missing.length)
    notes.push(`<div class="count">${tt('v3anim.not_in_the_skeleton_so_carried',{missing:a.missing.map(n => `<code>${esc(n)}</code>`).join(', ')})}</div>`);
  if(a.data && !a.seqOn && a.travel && Math.hypot(a.travel[0], a.travel[1]) > 0.05)
    notes.push(`<div class="count">${tt('v3anim.a_cycle_it_carries_the_model',{x:Math.hypot(a.travel[0], a.travel[1]).toFixed(2)})} `
      + `${tt('v3anim.which_is_taken_out_here_so')}</div>`);
  if(a.data && a.carried)
    notes.push(`<div class="count">${tt('v3anim.a_riders_action_its_pelvis_rides')}</div>`);
  if(a.data && (a.data.notes || []).length)
    notes.push(a.data.notes.map(n => `<div class="w-warn">${esc(n)}</div>`).join(''));
  const toTab = typeof atOffered === 'function' && atOffered()
    ? `<button class="mini" onclick="atOpenFrom()" title="${ttA('animtab.open_title')}">${tt('animtab.open')}</button>` : '';
  host.innerHTML = `<div class="k">${tt('v3anim.animation')} ${toTab}</div>${setSel}${skSel}${casNote}${body}${wnote}`
    + `${v3AnimMountHtml(set)}${v3AnimTwinHtml()}${notes.join('')}${v3AnimPortHtml()}${v3AnimKitHtml()}`;
}

/* The weapon skeletons of the body being played: a switch, and what each one
   did with this action. */
function v3AnimWeapons(){
  const a = v3 && v3.anim, L = a && a.list;
  if(!L || !a.weapons) return [];
  const set = (L.sets || [])[a.set] || (L.sets || [])[0];
  if(!set) return [];
  const sk = (a.skel || '').toLowerCase();
  if(sk && sk === (set.secondary || '').toLowerCase() && sk !== (set.primary || '').toLowerCase())
    return set.secondary_weapons || [];
  return set.primary_weapons || [];
}
function v3AnimWeaponsHtml(set){
  const a = v3.anim, L = a.list;
  const sk = (a.skel || '').toLowerCase();
  const mine = sk && sk === (set.secondary || '').toLowerCase() && sk !== (set.primary || '').toLowerCase()
    ? set.secondary_weapons || [] : set.primary_weapons || [];
  if(!mine.length) return '';
  const got = (a.data && !a.seqOn && a.data.weapons) || [];
  const said = mine.map(n => {
    const s = L.skeletons[n.toLowerCase()] || {};
    const r = got.find(g => (g.skeleton || '').toLowerCase() === n.toLowerCase());
    let what = s.packed ? '' : tt('v3anim.not_in_the_pack_2');
    if(r && r.error) what = ` - ${esc(r.error)}`;
    else if(r) what = tt('v3anim.bones_on_hangs_off_its_action',{bones:r.bones.length ? r.bones.map(esc).join(', ') : tt('v3anim.no_new_bone'),
      hangs_off:esc(r.hangs_off),action:r.slot === 686 ? tt('v3anim.slot_default') : esc(r.action)});
    // 128f: hide a weapon bone in the action the weapon plays, or drop an .ms3d on it
    const own = r && !r.error && s.packed && L.packs && L.packs !== 'vanilla';
    const act = r ? (r.slot === 686 ? tt('v3anim.slot_default') : r.action) : '';
    const hide = own ? r.bones.map(b => ` <button class="v3ahide" onclick="v3AnimHideBone(${esc(JSON.stringify(n))}, ${r.slot}, ${esc(JSON.stringify(b))}, ${esc(JSON.stringify((r.path || '').replace(/^.*[\\/]/, '').replace(/\.cas$/i, '')))})"
      title="${ttA('v3ms3d.hide_title',{skeleton:n,action:act})}">${tt('v3ms3d.hide',{bone:esc(b)})}</button>`).join('') : '';
    // 128h: the weapon hidden at rest, shown in the fight
    const rest = own && (v3.animEntry || v3.entry) ? ` <button class="v3ahide${a.rest && a.rest.skeleton === n ? ' on' : ''}" onclick="v3RestOpen(${esc(JSON.stringify(n))})"
      title="${ttA('v3rest.open_title')}">${tt('v3rest.open')}</button>` : '';
    const open = own ? `<span ondragover="v3AnimMs3dOver(event)" ondrop="v3AnimMs3dDrop(event, ${esc(JSON.stringify(n))}, ${r.slot})"
      title="${ttA('v3ms3d.weapon_drop_title',{skeleton:n,action:act})}">` : '<span>';
    return `${open}<code>${esc(n)}</code>${what}${hide}${rest}</span>`;
  }).join('; ');
  return `<label class="count" title="${ttA('v3anim.the_weapon_skeletons_move_the_weapon')}"><input type="checkbox" ${
      a.weapons ? 'checked' : ''} onchange="v3AnimWeaponsOn(this.checked)"> ${tt('v3anim.weapon_skeletons')}</label>
    <div class="count">${said}.</div>${a.rest ? v3RestHtml() : ''}`;
}
/* 128h: a weapon hidden at rest (weaponrest.py). The parts picked are put on
   bone_weapon01 and moved far off with that bone's rest place, in copies of
   the model and of the weapon skeleton; the actions ticked bring it back.
   Check plans, Write is one job in the Log with one Undo. */
const V3REST_FAMS = ['attack', 'defend', 'charge', 'brace'];
const V3REST_FAM_IDS = {attack: 'v3anim.rest_fam_attack', defend: 'v3anim.rest_fam_defend', charge: 'v3anim.rest_fam_charge', brace: 'v3anim.rest_fam_brace'};
async function v3RestOpen(skeleton){
  const a = v3.anim;
  if(a.rest && a.rest.skeleton === skeleton){ a.rest = null; return v3AnimPanel(); }
  const entry = v3.animEntry || v3.entry;
  a.rest = {skeleton, entry, info: null, picked: new Set(), fams: new Set(V3REST_FAMS), engaged: true,
            d: [0, -50, -50], name: '', plan: null, busy: true, err: '', done: null};
  v3AnimPanel();
  const r = a.rest;
  try{ r.info = await api.get(`/api/model/weapon_rest/parts?mod=${enc(v3AnimMod())}&entry=${enc(entry)}`); }
  catch(err){ r.info = {error: '' + err}; }
  if(r.info && r.info.parts) for(const p of r.info.parts) if(/(primary|secondary)active/i.test(p.name)) r.picked.add(p.name);
  r.busy = false;
  if(v3.anim === a && a.rest === r) v3AnimPanel();
}
function v3RestBody(){
  const r = v3.anim.rest;
  return {mod: v3AnimMod(), entry: r.entry, weapon_skeleton: r.skeleton, parts: [...r.picked],
          families: [...r.fams], engaged: r.engaged, offset: r.d.map(Number), name: r.name.trim()};
}
function v3RestSet(k, v){
  const r = v3.anim.rest;
  if(k === 'part' || k === 'fam'){ const set = k === 'part' ? r.picked : r.fams; if(set.has(v)) set.delete(v); else set.add(v); }
  else if(k === 'd'){ const [i, n] = v; r.d[i] = Number(n) || 0; }
  else r[k] = v;
  r.plan = null; r.done = null; r.err = '';
  v3AnimPanel();
}
async function v3RestGo(write){
  const a = v3.anim, r = a.rest;
  if(!r || r.busy) return;
  if(write && !(r.plan && r.plan.ok)) return;
  if(write && !confirm(tt('v3rest.confirm', {entry: r.entry, skeleton: r.skeleton}))) return;
  r.busy = true; r.err = ''; v3AnimPanel();
  let w;
  try{ w = await api.post('/api/model/weapon_rest/' + (write ? 'apply' : 'plan'), v3RestBody()); }
  catch(err){ w = {error: '' + err}; }
  if(v3.anim !== a || a.rest !== r) return;
  r.busy = false;
  r.plan = w.plan || null; r.shown = w.shown;
  if(w.error) r.err = w.error;
  else if(write){ r.done = w.summary; r.plan = null; if(typeof activity === 'function') activity(tt('v3rest.done_head'), w.summary); }
  v3AnimPanel();
}
function v3RestHtml(){
  const r = v3.anim.rest, q = v => esc(JSON.stringify(v));
  if(!r.info) return `<div class="v3rest count">${tt('armory.reading')}</div>`;
  if(r.info.error) return `<div class="v3rest"><div class="armissue">${esc(r.info.error)}</div></div>`;
  const parts = r.info.parts.map(p => `<label class="armcheck"><input type="checkbox"${r.picked.has(p.name) ? ' checked' : ''}
      onchange="v3RestSet('part', ${q(p.name)})"> ${esc(p.name)} <span class="count">${tt('v3rest.part_follows', {n: p.vertices, bone: esc(p.bone || '-')})}</span></label>`).join('');
  const fams = V3REST_FAMS.map(f => `<label class="armcheck"><input type="checkbox"${r.fams.has(f) ? ' checked' : ''}
      onchange="v3RestSet('fam', ${q(f)})"> ${tt(V3REST_FAM_IDS[f])}</label>`).join('');
  const p = r.plan;
  return `<div class="v3rest"><div class="armexprow"><b>${tt('v3rest.head', {skeleton: esc(r.skeleton)})}</b><span style="flex:1"></span>
      <button class="mini" onclick="v3RestOpen(${q(r.skeleton)})">✕</button></div>
    <p class="count">${tt('v3rest.note')}</p>
    <div><b class="count">${tt('v3rest.parts')}</b>${parts}</div>
    <div><b class="count">${tt('v3rest.shown_in')}</b>${fams}
      <label class="armcheck" title="${ttA('v3rest.engaged_title')}"><input type="checkbox"${r.engaged ? ' checked' : ''}
        onchange="v3RestSet('engaged', this.checked)"> ${tt('v3rest.engaged')}</label></div>
    <div class="armexprow"><span class="count" title="${ttA('v3rest.distance_title')}">${tt('v3rest.distance')}</span>
      ${['X', 'Y', 'Z'].map((ax, i) => `<label>${ax}<input type="number" class="armnum" step="1" value="${esc(r.d[i])}" onchange="v3RestSet('d', [${i}, this.value])"></label>`).join('')}</div>
    <label>${tt('v3rest.name')}<input value="${esc(r.name)}" placeholder="${ttA('v3rest.name_auto')}" onchange="v3RestSet('name', this.value)"></label>
    <div class="armexprow"><button onclick="v3RestGo(false)"${r.busy || !r.picked.size ? ' disabled' : ''}>${tt('v3rest.check')}</button>
      <button class="primary" onclick="v3RestGo(true)"${r.busy || !(p && p.ok) ? ' disabled' : ''}>${tt('v3rest.write')}</button>
      ${r.busy ? `<span class="count">${tt('armory.reading')}</span>` : ''}</div>
    ${r.err ? `<div class="armissue">${esc(r.err)}</div>` : ''}
    ${p && p.ok ? `<div class="count">${tt('v3rest.planned', {n: r.shown || 0, files: p.rows ? p.appends : 0})}</div>${(p.notes || []).map(n => `<div class="count">${esc(n)}</div>`).join('')}` : ''}
    ${r.done ? `<p class="ok">${esc(r.done)}</p><p class="count">${tt('v3rest.done_note')}</p>` : ''}</div>`;
}
/* 128d: a .glb, or a .dae or .ms3d from older tools (animimport.py), takes
   the same road. 128f: a MilkShape .ms3d animation put into a slot, converted to .cas with
   its weapon and shield bones kept (GOAT 1.1 drops them). Dropped on the slot
   list it plays in the slot picked and opens in the editor, and Save puts it
   into the pack; dropped on a weapon skeleton it is saved into the action that
   weapon plays, after a confirm. */
function v3AnimMs3dBody(){
  const m = v3 && v3.anim && v3.anim.ms3d;
  return m ? {ms3d: m.b64, ms3d_name: m.name} : {};
}
function v3AnimMs3dOver(ev){
  const dt = ev.dataTransfer;
  if(dt && [...(dt.types || [])].includes('Files')){ ev.preventDefault(); dt.dropEffect = 'copy'; }
}
function v3AnimMs3dRead(file){
  return new Promise((ok, bad) => {
    const r = new FileReader();
    r.onload = () => { const u = new Uint8Array(r.result); let s = '';
      for(let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000));
      ok(btoa(s)); };
    r.onerror = () => bad(r.error);
    r.readAsArrayBuffer(file);
  });
}
function v3AnimMs3dDrop(ev, skeleton, slot){
  const f = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0];
  if(!f) return;
  ev.preventDefault(); ev.stopPropagation();
  if(skeleton) return v3AnimWeaponMs3d(f, skeleton, slot);
  return v3AnimMs3dFile(f);
}
async function v3AnimMs3dFile(f){
  const a = v3 && v3.anim;
  if(!a || !f) return;
  if(!(betaOn() ? /\.(glb|dae|ms3d)$/i : /\.ms3d$/i).test(f.name)){ a.err = betaOn() ? tt('v3ms3d.not_ms3d',{name:f.name}) : tt('v3ms3d.not_ms3d_beta',{name:f.name}); return v3AnimPanel(); }
  const row = v3AnimRow(a.key);
  if(!v3AnimPackable(row)){ a.err = tt('v3ms3d.pick_slot'); return v3AnimPanel(); }
  const mine = v3, key = a.key;
  const ms3d = {name: f.name, b64: await v3AnimMs3dRead(f)};
  let data;
  try{ data = await api.post('/api/model/anim/pack_preview', {mod: v3AnimMod(), skeleton: a.skel, slot: a.slot, edits: {},
                                                             weapons: v3AnimWeapons(), ms3d: ms3d.b64, ms3d_name: ms3d.name}); }
  catch(err){ data = {error: '' + err}; }
  if(v3 !== mine || v3.anim !== a || a.key !== key) return;
  if(data.error){ a.err = data.error; return v3AnimPanel(); }
  a.err = '';
  a.ms3d = ms3d;
  a.data = a.orig = v3AnimSized(data);
  a.edit = v3AnimEditNew(data, row);
  a.edit.packName = f.name.replace(/\.(glb|dae|ms3d)$/i, '');
  a.edit.open = true;
  a.bind = v3aBind(data);
  a.travel = v3aTravel(data);
  a.carried = v3aCarried(data);
  a.geo = null;
  a.t = 0; a.playing = true; a.dirty = true;
  v3AnimPanel();
}
async function v3AnimWeaponMs3d(f, skeleton, slot){
  const a = v3 && v3.anim;
  if(!a) return;
  if(!(betaOn() ? /\.(glb|dae|ms3d)$/i : /\.ms3d$/i).test(f.name)){ a.err = betaOn() ? tt('v3ms3d.not_ms3d',{name:f.name}) : tt('v3ms3d.not_ms3d_beta',{name:f.name}); return v3AnimPanel(); }
  const body = {mod: v3AnimMod(), skeleton, slot, edits: {}, keep_rebuildable: true,
                ms3d: await v3AnimMs3dRead(f), ms3d_name: f.name};
  await v3AnimPackDirect(body, p => tt('v3ms3d.weapon_confirm',{name:f.name,skeleton,action:p.action,mod:v3AnimMod(),
                                                                 v3AnimPackMsg:v3AnimPackMsg(p)}), tt('v3ms3d.put_into_pack'));
}
async function v3AnimHideBone(skeleton, slot, bone, stem){
  const body = {mod: v3AnimMod(), skeleton, slot, edits: {hide: [bone]}, keep_rebuildable: true,
                name: stem ? `${stem}_hidden` : ''};
  await v3AnimPackDirect(body, p => tt('v3ms3d.hide_confirm',{bone,skeleton,action:p.action,v3AnimPackMsg:v3AnimPackMsg(p)}),
                         tt('v3ms3d.hid_a_bone'));
}
/* Plan, confirm, write: a save into the pack with no editor in between. */
async function v3AnimPackDirect(body, ask, what){
  const a = v3.anim;
  let r;
  try{ r = await api.post('/api/model/anim/pack_plan', body); }
  catch(err){ r = {error: '' + err}; }
  const p = r.plan;
  if(r.error || !p || !p.ok){ a.err = r.error || tt('v3anim.nothing_to_save'); return v3AnimPanel(); }
  if(!confirm(ask(p))) return;
  let w;
  try{ w = await api.post('/api/model/anim/pack_apply', body); }
  catch(err){ w = {error: '' + err}; }
  if(w.error){ a.err = w.error; return v3AnimPanel(); }
  await v3AnimPackAfter(w, what);
}

function v3AnimWeaponsOn(on){
  const a = v3 && v3.anim;
  if(!a) return;
  a.weapons = !!on;
  if(a.seqOn) return v3AnimSeqPlay(true);
  return v3AnimPick(a.key);
}

/* Play, pause, scrub and speed, the clock, what the slot says about the
   action on a strip under the scrubber, and the editor for a loose file. */
function v3AnimPlayHtml(){
  const a = v3.anim;
  return `${v3.host === 'atV3' && betaOn() && a.edit && !a.seqOn && !a.ms3d ? `<button class="primary" onclick="akOpenEditor()" title="${ttA('ak.open_title')}">${tt('ak.open')}</button>` : ''}
    <div class="v3btns v3play">
      <button onclick="v3AnimPlay()" class="${a.playing?'on':''}">${a.playing?tt('v3anim.pause'):tt('v3anim.play')}</button>
      <input type="range" id="v3atime" min="0" max="1000" value="${v3AnimFrac()}"
        oninput="v3AnimScrub(this.value)" title="${ttA('v3anim.scrub_through_the_action')}">
      <select onchange="v3AnimSpeed(this.value)" title="${ttA('v3anim.playback_speed')}">${
        [0.25, 0.5, 1, 2].map(s => `<option value="${s}" ${s===a.speed?'selected':''}>${s}×</option>`).join('')
      }</select></div>
    ${v3AnimMarksHtml()}
    <div class="count" id="v3aclock">${v3AnimClock()}</div>
    ${a.seqOn ? '' : a.edit ? v3AnimEditHtml()
      : `<div class="count">${tt('v3anim.played_from_vanillas_pack_this_mod')}</div>${v3AnimOwnPacksHtml()}`}`;
}

/* The slot's impact frame and events at their frames, and its turn limits. */
function v3AnimMarksHtml(){
  const a = v3.anim;
  if(a.seqOn) return '';
  const r = v3AnimRow(a.key);
  if(!r || !r.frames) return '';
  const span = Math.max(1, r.frames - 1);
  const at = f => `${Math.max(0, Math.min(100, f / span * 100)).toFixed(2)}%`;
  const ticks = [];
  if(r.impact_frame > 0)
    ticks.push(`<i class="v3aimp" style="left:${at(r.impact_frame)}" title="${ttA('v3anim.impact_at_frame',{impact_frame:r.impact_frame})}"></i>`);
  (r.events || []).forEach(e => ticks.push(`<i class="v3aev" style="left:${at(e.start)};width:${
    e.end > e.start ? ((Math.min(e.end, span) - e.start) / span * 100).toFixed(2) : 0}%" title="${e.end > e.start ? ttA('v3anim.event_frames_to',{type:esc(e.type),name:esc(e.name),start:e.start,end:e.end}) : ttA('v3anim.event_frame',{type:esc(e.type),name:esc(e.name),start:e.start})}"></i>`));
  const turn = r.turn && (r.turn[0] || r.turn[1]) ? tt('v3anim.turns_to',{turn:r.turn[0],turn2:r.turn[1]}) : '';
  const said = [r.impact_frame > 0 ? tt('v3anim.impact_at_frame',{impact_frame:r.impact_frame}) : '',
                (r.events || []).map(e => tt('v3anim.event_at',{type:e.type,name:e.name,start:e.start})).join(', ')].filter(Boolean);
  return `<div class="v3amarks">${ticks.join('')}</div>
    ${said.length || turn ? `<div class="count">${esc(said.join('; '))}${turn}</div>` : ''}`;
}

function v3AnimSeqHtml(){
  const a = v3.anim;
  if(!a.seq.length) return '';
  const chips = a.seq.map((r, i) => `<span class="v3achip">${i + 1}. ${esc(r.action)}
    <button onclick="v3AnimSeqDrop(${i})" title="${ttA('v3anim.take_it_out')}">×</button></span>`).join('');
  return `<div class="v3aseq">${chips}</div>
    <div class="v3btns"><button onclick="v3AnimSeqPlay()" class="${a.seqOn ? 'on' : ''}" ${a.seq.length > 1 ? '' : 'disabled'}>${
      a.seqOn ? tt('v3anim.stop_the_sequence') : tt('v3anim.play_the_sequence')}</button>
      <label class="count" title="${ttA('v3anim.on_each_action_starts_0_2')}"><input type="checkbox" ${
        a.overlap ? 'checked' : ''} onchange="v3AnimOverlap(this.checked)"> ${tt('v3anim.overlap')}</label>
      <button onclick="v3AnimSeqClear()">${tt('common.clear')}</button></div>`;
}

function v3AnimFind(v){
  if(!v3 || !v3.anim) return;
  v3.anim.find = v;
  const el = document.getElementById('v3alist');
  if(el) el.innerHTML = v3AnimListHtml();
}

function v3AnimSet(v){
  if(!v3 || !v3.anim) return;
  const a = v3.anim, set = (a.list.sets || [])[+v];
  a.set = +v;
  a.skel = set ? set.primary || set.secondary || '' : '';
  v3AnimSeqClear(true);
  v3AnimPick('');
}

function v3AnimSkel(v){
  if(!v3 || !v3.anim) return;
  v3.anim.skel = v;
  v3AnimSeqClear(true);
  v3AnimPick('');
}

/* One action's keys: the loose file when there is one, else out of pack.dat. */
async function v3AnimFetch(row, mod, skel, weapons){
  const q = row.rel ? `rel=${enc(row.rel)}` : `pack=${enc(row.path)}`;
  const w = weapons !== undefined ? weapons : v3AnimWeapons();
  const extra = (row.slot != null ? `&slot=${row.slot}` : '') + (w.length ? `&weapons=${enc(w.join(','))}` : '');
  try{ return v3AnimSized(await api.get(`/api/model/anim?mod=${enc(mod || v3AnimMod())}&${q}&skel=${enc(skel || v3.anim.skel)}${extra}`), row.rel); }
  catch(e){ return {error: '' + e}; }
}

/* The action, told what fits it to a strat model on screen (v3aGrow); its keys
   stay as the file has them, so an edit saves what it says. */
function v3AnimSized(data, loose){
  const a = v3 && v3.anim, L = a && a.list;
  if(v3 && v3.cas && L && data) data.grow = v3aGrow((L.sets || [])[a.set], v3AnimSk(), !!loose);
  return data;
}

async function v3AnimPick(key){
  if(!v3 || !v3.anim) return;
  const a = v3.anim;
  a.key = key; a.err = ''; a.t = 0; a.seqOn = false; a.ms3d = null;
  const row = key ? v3AnimRow(key) : null;
  if(!row || !row.playable){
    a.data = null; a.rel = '';
    if(a.twin) a.twin.data = null;
    v3AnimRest();
    return v3AnimPanel();
  }
  const mine = v3;
  const data = await v3AnimFetch(row);
  if(v3 !== mine || a.key !== key) return;
  if(data.error){ a.data = null; a.err = data.error; v3AnimRest(); return v3AnimPanel(); }
  a.data = data;
  a.orig = data;              // what the editor's Reset goes back to
  a.rel = row.rel || '';
  a.slot = row.slot != null ? row.slot : null;
  a.edit = a.rel || v3AnimPackable(row) ? v3AnimEditNew(data, row) : null;
  a.bind = v3aBind(data);
  a.travel = v3aTravel(data);
  a.carried = v3aCarried(data);
  a.geo = null;               // the bone map is built against the model on the next frame
  a.last = performance.now();
  a.playing = true;
  v3AnimPanel();
  v3AnimMountAction();
  v3AnimTwinAction();
}

function v3AnimSeqAdd(){
  const a = v3 && v3.anim, row = a && v3AnimRow(a.key);
  if(!row) return;
  a.seq.push(row);
  a.seqData = null;
  v3AnimPanel();
}
function v3AnimSeqDrop(i){
  const a = v3.anim;
  a.seq.splice(i, 1);
  a.seqData = null;
  if(a.seq.length < 2 && a.seqOn){ a.seqOn = false; return v3AnimPick(a.key); }
  if(a.seqOn) return v3AnimSeqPlay(true);
  v3AnimPanel();
}
function v3AnimSeqClear(quiet){
  const a = v3 && v3.anim;
  if(!a) return;
  a.seq = []; a.seqData = null;
  if(a.seqOn){ a.seqOn = false; if(!quiet) return v3AnimPick(a.key); }
  if(!quiet) v3AnimPanel();
}
function v3AnimOverlap(on){
  const a = v3.anim;
  a.overlap = !!on; a.dirty = true;
  const c = document.getElementById('v3aclock');
  if(c) c.textContent = v3AnimClock();
}

/* Load every action of the sequence, then play them as one. */
async function v3AnimSeqPlay(restart){
  const a = v3.anim;
  if(a.seqOn && !restart){ a.seqOn = false; return v3AnimPick(a.key); }
  if(a.seq.length < 2) return;
  const mine = v3, want = a.seq.slice();
  const got = [];
  for(const r of want){
    const d = await v3AnimFetch(r);
    if(v3 !== mine) return;
    if(d.error){ a.err = `${r.action}: ${d.error}`; return v3AnimPanel(); }
    got.push(d);
  }
  a.seqData = got;
  a.seqOn = true;
  a.data = got[0];
  a.bind = v3aBind(got[0]);
  a.travel = null;
  a.carried = got.every(v3aCarried);
  a.geo = null; a.t = 0; a.playing = true; a.last = performance.now();
  v3AnimPanel();
  v3AnimMountAction();
}

const V3A_BLEND = 0.2;

function v3AnimPlay(){
  if(!v3 || !v3.anim) return;
  v3.anim.playing = !v3.anim.playing;
  v3.anim.last = performance.now();
  v3AnimPanel();
}
function v3AnimSpeed(v){ if(v3 && v3.anim) v3.anim.speed = +v || 1; }
function v3AnimLength(){
  const a = v3 && v3.anim;
  if(a && a.seqOn && a.seqData) return v3aSeqPlan(a.seqData, a.overlap ? V3A_BLEND : 0).total;
  const d = a && a.data;
  const t = d && d.times;
  return t && t.length ? t[t.length-1] : 0;
}
function v3AnimFrac(){
  const len = v3AnimLength();
  return len > 0 ? Math.round((((v3.anim.t % len) + len) % len) / len * 1000) : 0;
}
function v3AnimClock(){
  const a = v3 && v3.anim, len = v3AnimLength();
  if(!a || !a.data) return '';
  const now = len > 0 ? (((a.t % len) + len) % len) : 0;
  if(a.seqOn && a.seqData){
    const {segs} = v3aSeqPlan(a.seqData, a.overlap ? V3A_BLEND : 0);
    let i = segs.length - 1;
    for(let k = 0; k < segs.length; k++) if(now < segs[k].start + segs[k].len){ i = k; break; }
    return tt('v3anim.s_of_s_of_in_place',{now:now.toFixed(2),len:len.toFixed(2),x:i + 1,segs_n:segs.length,x2:a.seq[i] ? a.seq[i].action : '',overlap:a.overlap ? tt('v3anim.overlapped') : tt('v3anim.end_to_end')});
  }
  const frame = Math.round(now * 20);
  return tt('v3anim.clock_frame_of_bones',{now:now.toFixed(2),len:len.toFixed(2),frame,frames:a.data.times.length - 1,bones:a.data.bones.length - 1});
}
function v3AnimScrub(v){
  if(!v3 || !v3.anim || !v3.anim.data) return;
  v3.anim.t = (+v / 1000) * v3AnimLength();
  v3.anim.playing = false;
  v3.anim.dirty = true;
  const b = document.querySelector('#v3anim .v3play button');
  if(b){ b.textContent = tt('v3anim.play'); b.classList.remove('on'); }
  const c = document.getElementById('v3aclock');
  if(c) c.textContent = v3AnimClock();
}

/* --- every frame ---------------------------------------------------------- */

/* Called from the viewer's tick before it draws. Advances the clock, poses the
   skeleton and skins the model into the buffers the draw is about to read. */
function v3AnimStep(){
  const a = v3 && v3.anim;
  if(!a || !a.data || !v3.gl || !v3.geo || !v3.geo.skinned) return;
  const now = performance.now();
  const went = (now - (a.last || now)) / 1000 * a.speed;
  if(a.playing){
    a.t += went;
    a.dirty = true;
  }
  a.last = now;
  if(v3.host === 'akV3') akClocks(went);               // 149l: the two beside each other
  const g = v3.geo;
  // a repaint of the viewer builds a new canvas and new buffers holding the
  // bind pose, so a paused pose has to be written into them again
  if(a.buf !== v3.bPos){ a.buf = v3.bPos; a.dirty = true; }
  if(a.geo !== g){
    // a new LOD is a new bone table and new buffers to write into
    const bm = v3aBoneMap(g.bones, a.data);
    // only a missing bone something hangs off is worth saying: every soldier
    // carries weapon and shield bones that no vertex is weighted to
    const used = new Set();
    for(let v = 0; v < g.vertices * 2; v++) if(g.weights[v] > 0) used.add(g.joints[v]);
    a.map = bm.map;
    a.missing = bm.missing.filter(n => used.has(g.bones.indexOf(n)));
    a.bind = v3aSkinBind(g, a.data);
    a.pos = new Float32Array(g.vertices * 3);
    a.nrm = g.normals ? new Float32Array(g.vertices * 3) : null;
    a.geo = g; a.dirty = true;
    v3AnimPanel();
  }
  if(!a.dirty) return;
  a.dirty = false;
  let pose, shift;
  if(a.seqOn && a.seqData){
    pose = v3aPoseOf(a.data.bones, v3aSeqSample(a.seqData, a.t, a.overlap ? V3A_BLEND : 0));
    shift = [0, a.carried ? 0 : g.min[1], 0];
  }else{
    // a cycle walks in place: its travel so far this loop is taken back out
    const len = v3AnimLength(), f = len > 0 ? ((a.t % len) + len) % len / len : 0;
    const tr = a.travel || [0, 0];
    pose = v3aPose(a.data, a.t);
    shift = [-tr[0] * f, a.carried ? 0 : g.min[1], -tr[1] * f];
  }
  // on his mount: the mount is posed and skinned first, and carries the rider
  const root = a.root = v3AnimMountStep(g.min[1]);
  if(root){
    pose = v3aCarry(pose, root.at, root.off, root.lift);
    shift = [0, 0, 0];
    v3AnimCrewStep(g, root);
  }
  v3aSkin(g, pose, a.bind, a.map, a.pos, a.nrm, shift);
  a.shift = shift;
  a.bonePts = pose.map(b => b.p.map((v, k) => v + shift[k]));
  a.boneRot = pose.map(b => b.m);
  if(v3.host === 'akV3') akFollow();
  if(v3.host === 'akV3') akBesideStep(g, root);
  if(v3.line) v3LineStep(pose, shift, !!root);
  v3AnimTwinStep(g);
  const gl = v3.gl;
  gl.bindBuffer(gl.ARRAY_BUFFER, v3.bPos);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, a.pos);
  if(a.nrm){
    gl.bindBuffer(gl.ARRAY_BUFFER, v3.bNormal);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, a.nrm);
  }
  // the scrubber follows the clock, a few times a second rather than every frame
  if(a.playing && (!a.painted || now - a.painted > 200)){
    a.painted = now;
    const r = document.getElementById('v3atime');
    if(r) r.value = v3AnimFrac();
    const c = document.getElementById('v3aclock');
    if(c) c.textContent = v3AnimClock();
  }
}

/* 2026-12-23: the bones over the model while Bones is on, each a line to its
   parent, the one picked in the editor in blue. Drawn with the backdrop's kind
   of small program of its own, over everything. */
const V3A_BONE_VERT = `attribute vec3 aPos; uniform mat4 uProj, uView; uniform float uSize;
void main(){ gl_Position = uProj * uView * vec4(-aPos.x, aPos.y, aPos.z, 1.0); gl_PointSize = uSize; }`;
const V3A_BONE_FRAG = `precision mediump float; uniform vec3 uCol; void main(){ gl_FragColor = vec4(uCol, 1.0); }`;
function v3AnimBonesDraw(proj, view){
  const a = v3.anim, P = a && a.data && a.bonePts;
  if(!v3.bones || !P || P.length !== a.data.bones.length) return;
  const gl = v3.gl;
  if(v3.boneGl !== gl){
    v3.boneProg = v3Program(gl, V3A_BONE_VERT, V3A_BONE_FRAG); v3.boneBuf = gl.createBuffer(); v3.boneGl = gl;
  }
  const pr = v3.boneProg;
  if(!pr) return;
  const lines = [], dots = [], hotL = [], hotD = [];
  const pick = a.edit && a.edit.open ? a.edit.bone || (a.orig.bones.map(b => b.name).find(x => !/^scene root$/i.test(x)) || '') : '';
  a.data.bones.forEach((b, i) => {
    if(!i) return;                       // the scene root stands at the origin
    const hot = b.name === pick;
    (hot ? hotD : dots).push(...P[i]);
    if(b.parent > 0 && b.parent < i) (hot ? hotL : lines).push(...P[b.parent], ...P[i]);
  });
  gl.useProgram(pr);
  gl.uniformMatrix4fv(gl.getUniformLocation(pr, 'uProj'), false, proj);
  gl.uniformMatrix4fv(gl.getUniformLocation(pr, 'uView'), false, view);
  const loc = gl.getAttribLocation(pr, 'aPos'), dpr = Math.min(window.devicePixelRatio || 1, 2);
  gl.disable(gl.DEPTH_TEST);
  gl.bindBuffer(gl.ARRAY_BUFFER, v3.boneBuf);
  gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, 3, gl.FLOAT, false, 0, 0);
  const draw = (mode, pts, col, size) => {
    if(!pts.length) return;
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(pts), gl.DYNAMIC_DRAW);
    gl.uniform3fv(gl.getUniformLocation(pr, 'uCol'), col);
    gl.uniform1f(gl.getUniformLocation(pr, 'uSize'), size * dpr);
    gl.drawArrays(mode, 0, pts.length / 3);
  };
  const gold = [0.95, 0.76, 0.42], blue = [0.31, 0.82, 1];
  draw(gl.LINES, lines, gold, 1); draw(gl.POINTS, dots, gold, 5);
  draw(gl.LINES, hotL, blue, 1); draw(gl.POINTS, hotD, blue, 9);
  gl.enable(gl.DEPTH_TEST);
}

/* --- the mount and the twin (80b) -----------------------------------------
   Both are drawn by viewer3d.js's v3DrawExtra; this keeps them. The mount is
   its own model with its own skin and skeleton, playing the rider's slot. The
   twin is this model posed by another mod's action for the same skeleton and
   slot, standing to its right. */

function v3AnimExtras(){
  const a = v3 && v3.anim;
  if(!a || !a.data) return [];
  const out = [];
  const m = a.mount;
  if(m && m.on && m.x && m.x.pos && m.data) out.push(m.x);
  const c = a.crewMen;
  if(c && m && m.on && m.data && c.xs) out.push(...c.xs);
  const t = a.twin;
  if(t && t.x && t.x.pos && t.data && !a.seqOn && !(m && m.on) && !v3.line) out.push(t.x);
  if(v3.host === 'akV3') out.push(...akBesideXs());
  return out;
}

function v3AnimMountHtml(set){
  const a = v3.anim, m = a.mount;
  if(!m || v3.cas) return '';
  if(m.err) return `<div class="w-bad">${tt('v3anim.the_mounts',{err:esc(m.err)})}</div>`;
  if(!m.list) return `<div class="count">${tt('v3anim.finding_its_mounts')}</div>`;
  const rows = m.list.mounts || [];
  if(!rows.length) return `<div class="count">${tt('v3anim.no_mount_in_descr_mount_txt',{x:esc((m.list.classes || []).join(` ${tt('v3anim.or')} `))})}</div>`;
  const opts = rows.map((r, n) => `<option value="${n}" ${n === m.pick ? 'selected' : ''}>${esc(r.type)} · ${
    esc(r.entry)}${r.units.length ? ttN('v3anim.ridden_by_units',r.units.length) : ''}</option>`).join('');
  const r = rows[m.pick] || rows[0];
  const said = [];
  if(m.on && m.state === 'loading') said.push(tt('v3anim.reading_the_mount'));
  if(m.on && m.data && m.row) said.push(m.same ? tt('v3anim.the_mount_plays_its_own',{action:esc(m.row.action)})
    : tt('v3anim.the_mount_has_no_so_it',{x:esc((v3AnimRow(a.key) || {}).action || tt('v3anim.such_action')),action:esc(m.row.action)}));
  if(m.on && m.note) said.push(esc(m.note));
  if(m.on && r && !r.offset_given) said.push(tt('v3anim.its_descr_mount_txt_block_gives'));
  return `<label class="count" title="${ttA('v3anim.the_mount_plays_the_same_slot')}"><input type="checkbox" ${
      m.on ? 'checked' : ''} onchange="v3AnimMountOn(this.checked)"> ${tt('v3anim.on_his_mount')}</label>
    ${m.on ? `<label class="v3f"><span>${tt('common.mount')}</span><select onchange="v3AnimMountPick(this.value)">${opts}</select></label>
      <div class="count">${tt('v3anim.rider_at_from_its_root_bone',{offset:(r.offset || [0, 0, 0]).map(v => (+v).toFixed(2)).join(', '),x:said.length ? ' · ' + said.join(' · ') : ''})}</div>` : ''}`;
}

function v3AnimMountOn(on){
  const a = v3 && v3.anim, m = a && a.mount;
  if(!m) return;
  m.on = !!on;
  if(m.on && !m.x) return v3AnimMountLoad();
  a.dirty = true;
  if(!m.on) v3AnimFrameBack();
  v3AnimPanel();
}
function v3AnimMountPick(v){
  const m = v3 && v3.anim && v3.anim.mount;
  if(!m) return;
  m.pick = +v || 0;
  m.x = null; m.data = null;
  v3AnimMountLoad();
}

/* The mount's model, first LOD on disk, first skin the mod ships, and its
   skeleton's actions. */
async function v3AnimMountLoad(){
  const a = v3.anim, m = a.mount, mine = v3;
  const r = ((m.list || {}).mounts || [])[m.pick];
  if(!r) return;
  m.state = 'loading'; m.note = ''; m.err = ''; v3AnimPanel();
  let info, geo, list;
  try{
    info = await api.get(`/api/model?mod=${enc(v3AnimMod())}&entry=${enc(r.entry)}`);
    if(info.error) throw new Error(info.error);
    const lod = (info.lods.find(l => l.exists) || {index: 0}).index;
    const res = await v3FetchGeo(`/api/model/geometry?mod=${enc(v3AnimMod())}&entry=${enc(r.entry)}&lod=${lod}`);
    if(!res.ok){ let msg = tt('v3anim.the_server_answered',{status:res.status}); try{ msg = (await res.json()).error || msg; }catch(e){} throw new Error(msg); }
    geo = v3Parse(await res.arrayBuffer());
    list = await api.get(`/api/model/anims?mod=${enc(v3AnimMod())}&entry=${enc(r.entry)}`);
  }catch(e){
    if(v3 !== mine) return;
    m.state = ''; m.err = `${r.entry}: ${e.message || e}`; return v3AnimPanel();
  }
  if(v3 !== mine || a.mount !== m) return;
  if(!geo.skinned){ m.state = ''; m.note = tt('v3anim.is_not_a_skinned_model',{entry:r.entry}); return v3AnimPanel(); }
  // one variant a part, the stances a model does not wear at once left off
  const parts = new Map();
  geo.groups.forEach((g, idx) => { const k = (g.name || '').toLowerCase(); if(!parts.has(k)) parts.set(k, idx); });
  const groups = [...parts.entries()].filter(([k]) => !v3SlotHidden(k)).map(([, idx]) => idx);
  const skin = v3AnimMountSkin(info);
  m.x = {geo, info, list, groups, entry: r.entry, uScale: skin && skin.attach ? 1.0 : 0.5,
         pos: new Float32Array(geo.vertices * 3), nrm: geo.normals ? new Float32Array(geo.vertices * 3) : null};
  m.skel = r.skeleton || (((list.sets || [])[0] || {}).primary || '');
  if(skin) v3AnimExtraSkin(m.x, skin, mine);
  m.state = '';
  await v3AnimMountAction();
  v3AnimFrameMounted();
  v3AnimCrewLoad();
}

/* 2026-11-24: an elephant's crew. descr_mount.txt gives it a rider_offset per
   man; the model played is the driver, at the first, and a copy of it stands
   at each of the others, by the first skeleton set's standing idle, as the
   game's riders stand once the unit idles (unit_cavalry_elephant.cpp). The
   copies share the model's buffers and sheet, as the twin does. */
async function v3AnimCrewLoad(){
  const a = v3 && v3.anim, m = a && a.mount, mine = v3;
  const r = m && ((m.list || {}).mounts || [])[m.pick];
  const offs = (r && r.offsets) || [];
  if(!r || (r['class'] || '').toLowerCase() !== 'elephant' || offs.length < 2){ if(a) a.crewMen = null; return; }
  if(a.crewMen && a.crewMen.mount === r.entry) return;
  const set = (a.list.sets || [])[0] || {}, skel = set.primary || '';
  const acts = (((a.list.skeletons || {})[skel.toLowerCase()] || {}).actions || []).filter(x => x.playable);
  const row = ['stand_a_idle', 'stand_idle', 'idle'].map(n => acts.find(x => x.action.toLowerCase() === n)).find(Boolean);
  if(!row) return;
  const d = await v3AnimFetch(row, v3AnimMod(), skel, set.primary_weapons || []);
  if(v3 !== mine || a.mount !== m || !d || d.error || !d.bones) return;
  a.crewMen = {mount: r.entry, offs, data: d, bind: v3aBind(d), geo: null, xs: null};
  a.dirty = true;
}
function v3AnimCrewStep(g, root){
  const c = v3.anim.crewMen;
  if(!c) return;
  if(c.geo !== g){
    c.map = v3aBoneMap(g.bones, c.data).map; c.geo = g;
    c.xs = c.offs.slice(1).map(() => ({geo: g, shared: true, pos: new Float32Array(g.vertices * 3), nrm: g.normals ? new Float32Array(g.vertices * 3) : null}));
  }
  const pose = v3aPose(c.data, v3.anim.t);
  c.xs.forEach((x, i) => {
    v3aSkin(g, v3aCarry(pose, root.at, c.offs[i + 1], root.lift), c.bind, c.map, x.pos, x.nrm, [0, 0, 0]);
    v3ExtraUpload(x);
  });
}

/* 2026-12-06: the mount's sheet for its rider's: the first of the rider's
   skin's factions the mount has a sheet for (v3SkinFor), else the first the
   mod ships. */
function v3AnimMountSkin(info){
  // 2026-12-21: a sheet several factions share rides the horse of the one the
  // model is looked at from (v3.factions), before the sheet's first (D44E19)
  const mine = ((v3 && v3Skin()) || {}).factions || [], low = mine.map(f => (f || '').toLowerCase());
  const own = ((v3 && v3.factions) || []).filter(f => low.includes((f || '').toLowerCase()));
  const skins = (info && info.skins) || [], at = v3SkinFor(skins, own.concat(mine));
  return at >= 0 ? skins[at] : skins.find(s => s.exists) || null;
}

/* A mount's sheets, glued as the model's are (v3Apply's rule for u). */
function v3AnimExtraSkin(x, skin, mine){
  // 2026-11-24: asked for again before it counts as missing (V3_TEX_WAIT)
  const load = (rel, n = 0) => new Promise(res => {
    if(!rel) return res(null);
    const img = new Image();
    img.onload = () => res(v3Degenerate(img) ? null : img);
    img.onerror = () => n < V3_TEX_WAIT.length ? setTimeout(() => load(rel, n + 1).then(res), V3_TEX_WAIT[n]) : res(null);
    img.src = v3TexUrl(rel) + (n ? (v3TexUrl(rel).includes('?') ? '&' : '?') + 'try=' + n : '');
  });
  const same = skin.attach && skin.rel && skin.attach.toLowerCase() === skin.rel.toLowerCase();
  Promise.all([load(skin.rel), load(skin.attach_exists && !same ? skin.attach : '')]).then(([main, att]) => {
    if(v3 !== mine || !main) return;
    x.img = main; x.imgAtt = att;
    // glued, or one sheet over the two units: halved; named and not glued: full
    x.uScale = att ? 0.5 : (skin.attach ? 1.0 : 0.5);
    if(v3.anim) v3.anim.dirty = true;
  });
}

/* The mount's action for the rider's (or, in a sequence, one for each). */
async function v3AnimMountAction(){
  const a = v3 && v3.anim, m = a && a.mount;
  if(!m || !m.on || !m.x || !a.data) return;
  const mine = v3;
  const sk = (m.x.list.skeletons || {})[(m.skel || '').toLowerCase()];
  if(!sk || !sk.actions){ m.data = null; m.note = tt('v3anim.is_not_in_the_skeleton_pack',{skel:m.skel || tt('v3anim.its_skeleton')}); return v3AnimPanel(); }
  const rows = a.seqOn ? a.seq : [v3AnimRow(a.key)];
  const picks = rows.map(r => v3aMountRow(sk.actions, r ? r.slot : null));
  if(picks.some(p => !p.row)){ m.data = null; m.note = tt('v3anim.the_mount_has_no_action_to'); return v3AnimPanel(); }
  const got = [];
  for(const p of picks){
    const d = await v3AnimFetch(p.row, v3AnimMod(), m.skel, []);
    if(v3 !== mine) return;
    if(d.error){ m.data = null; m.note = d.error; return v3AnimPanel(); }
    got.push(d);
  }
  v3AnimMountTake(m, picks[0].row, got[0], a.seqOn ? got : null);
  m.same = picks.every(p => p.same);
  v3AnimPanel();
}
function v3AnimMountTake(m, row, data, seq){
  m.row = row; m.same = true;
  m.data = data; m.seqData = seq || null;
  m.bind = v3aBind(data);
  m.travel = seq ? null : v3aTravel(data);
  m.map = v3aBoneMap(m.x.geo.bones, data).map;
  m.hub = data.bones.findIndex(b => b.parent === 0);
  v3.anim.dirty = true;
}

/* Pose and skin the mount at the rider's clock, and hand back its root bone's
   world place for the rider to be carried by. */
function v3AnimMountStep(ground){
  const a = v3.anim, m = a.mount;
  if(!m || !m.on || !m.x || !m.data || m.hub < 0) return null;
  let pose, lift;
  if(a.seqOn && m.seqData){
    pose = v3aPoseOf(m.data.bones, v3aSeqSample(m.seqData, a.t, a.overlap ? V3A_BLEND : 0));
    lift = [0, ground, 0];
  }else{
    const t = m.data.times || [], len = t.length ? t[t.length - 1] : 0;
    const f = len > 0 ? ((a.t % len) + len) % len / len : 0;
    const tr = m.travel || [0, 0];
    pose = v3aPose(m.data, a.t);
    lift = [-tr[0] * f, ground, -tr[1] * f];
  }
  v3aSkin(m.x.geo, pose, m.bind, m.map, m.x.pos, m.x.nrm, lift);
  v3ExtraUpload(m.x);
  const r = ((m.list || {}).mounts || [])[m.pick] || {};
  return {at: pose[m.hub], off: r.offset || [0, 0, 0], lift};
}

/* Mounted, the scene is a horse and a man on it: frame the two. */
function v3AnimFrameMounted(){
  const m = v3.anim.mount;
  if(!m || !m.x || m.framed) return;
  const g = v3.geo, h = m.x.geo;
  const tall = (h.max[1] - h.min[1]) + (g.max[1] - g.min[1]) * 0.6;
  const long = h.max[2] - h.min[2];
  v3.centre = [0, g.min[1] + tall / 2, (h.max[2] + h.min[2]) / 2];
  v3.dist = Math.max(tall, long / 2) * 1.2;
  if(v3.line) v3LineFrame();
  m.framed = true;
}
function v3AnimFrameBack(){
  const m = v3.anim.mount;
  if(m) m.framed = false;
  const t = v3.anim.twin;
  if(t) t.framed = 0;
  v3Frame();
}

/* Side by side: the mods to set against this one. */
function v3AnimTwinHtml(){
  const a = v3.anim;
  const mods = (state.mods || []).filter(x => !x.pack && x.name !== v3AnimMod());
  if(!mods.length) return '';
  const t = a.twin || {};
  const opts = `<option value="">${tt('v3anim.nothing_beside_it')}</option>` + mods.map(x =>
    `<option value="${esc(x.name)}" ${x.name === t.mod ? 'selected' : ''}>${esc(x.name)}</option>`).join('');
  let said = '';
  if(t.mod){
    const c = t.cmp;
    if(a.mount && a.mount.on) said = tt('v3anim.taken_off_while_the_rider_is');
    else if(a.seqOn) said = tt('v3anim.not_shown_while_a_sequence_plays');
    else if(!a.key) said = tt('v3anim.pick_an_action_to_see_it');
    else if(t.err) said = esc(t.err);
    else if(!c) said = tt('common.reading_2');
    else if(!c.has_skeleton) said = tt('v3anim.s_skeleton_pack_has_no_a',{mod:esc(t.mod),skeleton:esc(c.skeleton)});
    else if(!c.has_slot) said = tt('v3anim.s_leaves_empty',{mod:esc(t.mod),skeleton:esc(c.skeleton),action:esc(c.action)});
    else said = tt('v3anim.twin_on_the_right',{mod:esc(t.mod),packs:c.packs === 'vanilla' ? tt('v3anim.vanillas_packs') : '',
        what:c.same_bytes ? (c.same_path ? tt('v3anim.the_same_animation_byte_for_byte') : tt('v3anim.same_animation_under_path',{path:esc(c.path)}))
          : tt('v3anim.different_animation_path',{path:esc(c.path)}),
        timing:c.frames ? tt('v3anim.twin_frames_seconds',{frames:c.frames,seconds:(+c.duration).toFixed(2)}) : '',
        bones:c.same_bones ? '' : tt('v3anim.its_skeletons_bones_differ_from_this'),
        use:!c.same_bytes && c.playable && a.slot != null && v3AnimPackable(v3AnimRow(a.key))
          ? ` <button onclick="v3AnimTwinTake()" title="${ttA('v3anim.put_s_animation_in_this_slot',{mod:esc(t.mod)})}">${tt('v3anim.use_it_here')}</button>` : ''});
  }
  return `<label class="v3f" title="${ttA('v3anim.the_same_skeleton_and_slot_out')}"><span>${tt('v3anim.beside_it')}</span>
    <select onchange="v3AnimTwinMod(this.value)">${opts}</select></label>${said ? `<div class="count">${said}</div>` : ''}`;
}

function v3AnimTwinMod(mod){
  const a = v3 && v3.anim;
  if(!a) return;
  a.twin = mod ? {mod, cmp: null, data: null, x: null, err: '', framed: 0} : null;
  if(!mod){ v3AnimFrameBack(); return v3AnimPanel(); }
  v3AnimTwinAction();
}

/* The other mod's take on the action being played. */
async function v3AnimTwinAction(){
  const a = v3 && v3.anim, t = a && a.twin;
  if(!t) return;
  t.cmp = null; t.data = null; t.err = '';
  const row = v3AnimRow(a.key);
  if(!row || row.slot == null || a.seqOn){ v3AnimPanel(); return; }
  const mine = v3, key = a.key;
  let c;
  try{ c = await api.get(`/api/model/compare?mod=${enc(v3AnimMod())}&other=${enc(t.mod)}&skel=${enc(a.skel)}&slot=${row.slot}`); }
  catch(e){ c = {error: '' + e}; }
  if(v3 !== mine || a.twin !== t || a.key !== key) return;
  if(c.error){ t.err = c.error; return v3AnimPanel(); }
  t.cmp = c;
  if(c.has_slot && c.playable){
    const d = await v3AnimFetch({path: c.path, slot: row.slot}, t.mod, a.skel);
    if(v3 !== mine || a.twin !== t || a.key !== key) return;
    if(d.error) t.err = d.error;
    else{
      t.data = d;
      t.bind = v3aBind(d);
      t.travel = v3aTravel(d);
      t.carried = v3aCarried(d);
      t.geo = null;
      v3AnimTwinPlace();
    }
  }
  a.dirty = true;
  v3AnimPanel();
}

/* To the right of the model, clear of its widest reach, and the camera moved
   to look between the two. */
function v3AnimTwinPlace(){
  const t = v3.anim.twin, g = v3.geo;
  const gap = Math.max(1.0, (g.max[0] - g.min[0]) + 0.3);
  if(!t.x) t.x = {geo: g, shared: true, pos: null, nrm: null};
  t.x.world = [gap, 0, 0];
  if(t.framed !== gap){
    v3.centre[0] += (gap - (t.framed || 0)) / 2;
    v3.dist = Math.max(v3.dist, gap * 1.3);
    t.framed = gap;
  }
}

function v3AnimTwinStep(g){
  const a = v3.anim, t = a.twin;
  if(!t || !t.data || a.seqOn || (a.mount && a.mount.on)) return;
  if(t.geo !== g){
    t.map = v3aBoneMap(g.bones, t.data).map;
    t.bind = v3aSkinBind(g, t.data);
    t.x = {geo: g, shared: true, world: t.x ? t.x.world : [0, 0, 0],
           pos: new Float32Array(g.vertices * 3), nrm: g.normals ? new Float32Array(g.vertices * 3) : null};
    t.geo = g;
    v3AnimTwinPlace();
  }
  const d = t.data.times || [], len = d.length ? d[d.length - 1] : 0;
  const f = len > 0 ? ((a.t % len) + len) % len / len : 0;
  const tr = t.travel || [0, 0];
  v3aSkin(g, v3aPose(t.data, a.t), t.bind, t.map, t.x.pos, t.x.nrm,
          [-tr[0] * f, t.carried ? 0 : g.min[1], -tr[1] * f]);
  v3ExtraUpload(t.x);
}

/* Back to the model as modelled: the bind pose, straight from the file. */
function v3AnimRest(){
  if(!v3 || !v3.gl || !v3.geo) return;
  const gl = v3.gl, g = v3.geo;
  gl.bindBuffer(gl.ARRAY_BUFFER, v3.bPos);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, g.positions);
  if(g.normals){
    gl.bindBuffer(gl.ARRAY_BUFFER, v3.bNormal);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, g.normals);
  }
  if(v3.line) v3LineRest();
  if(v3.anim) v3.anim.geo = null;
}


/* --- the editor (57a) ------------------------------------------------------
   M16's editor half. Every edit is sent to the server, which applies it to the
   file's own keys (animedit.apply_edits) and hands back keys to play - so what
   plays here is what Save writes, and there is one implementation of each edit.
   The bind stays the unedited file's: the model was built on that skeleton. */

/* 86: whether an edit to this action can be saved into the mod's own pack -
   a slot of a packed skeleton, in a mod that ships packs of its own. */
/* 2026-12-14: a mod playing the base game's packs has none of its own to
   save an edit into, so it had no editor. This gives it its own: the base
   game's four pack files copied in (animpack.apply_own_copy), one Undo. */
function v3AnimOwnPacksHtml(){
  const L = v3 && v3.anim && v3.anim.list;
  if(!L || L.packs !== 'vanilla' || v3.loose) return '';
  return `<button class="mini" onclick="v3AnimOwnPacks()" title="${ttA('v3anim.own_packs_title')}">${tt('v3anim.own_packs')}</button>`;
}
async function v3AnimOwnPacks(){
  const mod = v3AnimMod(), key = v3.anim.key, mine = v3;
  let r;
  try{ r = await api.post('/api/model/anim/own_packs_plan', {mod}); }catch(e){ return toast(errText(e), 6000); }
  if(!r.ok) return toast((r.errors || []).join('; ') || r.error || '', 6000);
  if(!confirm(tt('v3anim.own_packs_confirm', {mod, mb: Math.round(r.bytes / 1e6)}))) return;
  try{ r = await api.post('/api/model/anim/own_packs_apply', {mod}); }catch(e){ return toast(errText(e), 6000); }
  if(r.error) return toast(r.error, 6000);
  if(typeof activity === 'function') activity(tt('v3anim.own_packs'), r.summary);
  if(v3 !== mine) return;
  v3.anim.list = null;
  await v3AnimInit();
  if(key && v3 === mine) await v3AnimPick(key);
}

function v3AnimPackable(row){
  const L = v3 && v3.anim && v3.anim.list, sk = v3AnimSk();
  // [util] no_animdb: the game skips the packs and reads the loose files
  // and Rome: Total War is only looked at
  return !!(row && row.slot != null && sk && sk.packed && L && L.packs && L.packs !== 'vanilla' && !L.no_animdb && !romeMod(v3AnimMod()));
}

function v3AnimEditNew(data, row){
  const keys = (data.times || []).length;
  const name = (row.rel || '').replace(/\.cas$/i, '');
  const packable = v3AnimPackable(row);
  const base = (row.path || row.rel || 'action').replace(/^.*[\\/]/, '').replace(/\.cas$/i, '');
  return {open: false, speed: 1, trim: [0, Math.max(0, keys - 1)], in_place: false,
          cutOn: false, cut: [Math.min(1, keys - 1), Math.min(2, keys - 1)],
          partOn: false, part: [0, Math.max(1, Math.floor((keys - 1) / 2))], partSpeed: 0.5,
          join: '', blend: 0.2,
          scale: [1, 1, 1], offsets: {}, keys: [], bone: '', turn: [0, 0, 0],
          saveAs: name + '_edited.cas', packName: base + '_edited', packable,
          target: packable ? 'pack' : 'loose', keep: true,
          // 2026-12-07: one action pointed at the edit left every other line
          // that plays the file on the old one, so the change went unseen
          assign: false, scope: 'skeleton', busy: false, msg: '', bad: false};
}

/* The edits as animedit takes them, leaving out whatever is at its default. */
function v3AnimEdits(){
  const e = v3.anim.edit, keys = (v3.anim.orig.times || []).length, out = {};
  if(e.trim[0] > 0 || e.trim[1] < keys - 1) out.trim = e.trim.slice();
  if(e.cutOn) out.cut = e.cut.slice();
  if(e.partOn) out.part = {from: e.part[0], to: e.part[1], speed: +e.partSpeed};
  if(e.join !== '' && v3AnimCanJoin()) out.join = {slot: +e.join, blend: +e.blend};
  if(+e.speed !== 1) out.speed = +e.speed;
  if(e.in_place) out.in_place = true;
  if(e.scale.some(v => +v !== 1)) out.scale = e.scale.map(Number);
  const offs = Object.entries(e.offsets).filter(([, d]) => d.some(v => +v));
  if(offs.length) out.offsets = offs.map(([bone, euler]) => ({bone, euler: euler.map(Number)}));
  if(e.keys.length) out.keys = e.keys.slice();
  return out;
}

function v3AnimEditCount(){
  const o = v3AnimEdits();
  return Object.values(o).reduce((n, v) => n + (Array.isArray(v) && typeof v[0] === 'object' ? v.length : 1), 0);
}

/* Another action can follow one the pack plays, not a file being looked at. */
function v3AnimCanJoin(){
  const a = v3.anim;
  return !!(a.edit && a.edit.packable && !a.rel && !a.ms3d);
}

function v3AnimJoinHtml(num){
  const e = v3.anim.edit, sk = v3AnimSk(), L = v3.anim.list || {};
  const rows = ((sk && sk.actions) || []).filter(r => r.playable && r.slot != null);
  return `<div class="v3aedrow" title="${ttA('v3anim.join_title')}"><span>${tt('v3anim.join')}</span>
    <select style="flex:1;min-width:0" onchange="v3AnimEditSet('join', this.value)"><option value="">${tt('v3anim.join_none')}</option>${
      (L.families || [{id: 'other', label: tt('v3anim.actions')}]).map(f => {
        const mine = rows.filter(r => (r.family || 'other') === f.id);
        return mine.length ? `<optgroup label="${esc(f.label)}">${mine.map(r =>
          `<option value="${r.slot}" ${String(r.slot) === e.join ? 'selected' : ''}>${esc(r.action)}</option>`).join('')}</optgroup>` : '';
      }).join('')}</select>${
    e.join === '' ? '' : `<span>${tt('v3anim.join_blend',{x:num(e.blend, 'v3AnimEditSet(\'blend\', this.value)', 0.05, 52)})}</span>`}</div>`;
}

/* The key under the scrubber, in the file's own numbering. */
function v3AnimKeyNow(){
  const a = v3.anim, t = a.data.times, len = v3AnimLength();
  if(!t || t.length < 2 || len <= 0) return 0;
  const now = ((a.t % len) + len) % len;
  let k = 0;
  for(let i = 0; i < t.length; i++) if(Math.abs(t[i] - now) < Math.abs(t[k] - now)) k = i;
  return k;
}

function v3AnimEditHtml(){
  const a = v3.anim, e = a.edit;
  if(!e) return '';
  const n = v3AnimEditCount(), keys = (a.orig.times || []).length;
  const head = `<button class="v3aedbtn ${e.open ? 'on' : ''}" onclick="v3AnimEditFold()">${tt('v3anim.edit_this_action_edits',{edits:n ? ttN('v3anim.edit_count',n) : ''})}</button>
    <button id="v3bones" class="${v3.bones ? 'on' : ''}" onclick="v3Toggle('bones')" title="${ttA('v3anim.bones_title')}">${tt('armory.bones')}</button>`;
  if(!e.open) return `<div class="v3btns">${head}</div>`;
  const bones = a.orig.bones.map(b => b.name).filter(x => !/^scene root$/i.test(x));
  const bone = e.bone || bones[0] || '';
  const bi = a.data.bones.findIndex(b => b.name === bone);
  const k = v3AnimKeyNow();
  const eul = bi >= 0 ? ((a.data.bones[bi].euler || [])[Math.min(k, (a.data.bones[bi].euler || []).length - 1)]
                         || [0, 0, 0]) : [0, 0, 0];
  const num = (val, on, step, w) => `<input type="number" step="${step}" value="${val}"
    style="width:${w || 58}px" onchange="${on}">`;
  const turn = e.offsets[bone] || [0, 0, 0];
  return `<div class="v3btns">${head}</div>
  ${a.ms3d ? `<div class="count">${tt('v3ms3d.playing',{name:esc(a.ms3d.name)})}
    <button onclick="v3AnimPick(v3.anim.key)">${tt('v3ms3d.discard')}</button></div>` : ''}
  <div class="v3aed">
    <div class="v3aedrow">${tt('v3anim.keep_keys_to_of_0_to',{num:num(e.trim[0], 'v3AnimEditSet(\'trim0\', this.value)', 1),num2:num(e.trim[1], 'v3AnimEditSet(\'trim1\', this.value)', 1),x:keys - 1})}</div>
    <div class="v3aedrow" title="${ttA('v3anim.cut_title')}"><label><input type="checkbox" ${e.cutOn ? 'checked' : ''}
        onchange="v3AnimEditSet('cutOn', this.checked)">${tt('v3anim.cut_out_keys')}</label>${
        tt('v3anim.cut_keys_to',{num:num(e.cut[0], 'v3AnimEditSet(\'cut0\', this.value)', 1),num2:num(e.cut[1], 'v3AnimEditSet(\'cut1\', this.value)', 1)})}</div>
    <div class="v3aedrow" title="${ttA('v3anim.part_title')}"><label><input type="checkbox" ${e.partOn ? 'checked' : ''}
        onchange="v3AnimEditSet('partOn', this.checked)">${tt('v3anim.part')}</label>${
        tt('v3anim.part_keys',{num:num(e.part[0], 'v3AnimEditSet(\'part0\', this.value)', 1),num2:num(e.part[1], 'v3AnimEditSet(\'part1\', this.value)', 1),x:num(e.partSpeed, 'v3AnimEditSet(\'partSpeed\', this.value)', 0.05)})}</div>
    <div class="v3aedrow">${tt('v3anim.speed',{x:num(e.speed, 'v3AnimEditSet(\'speed\', this.value)', 0.05)})}
      <label><input type="checkbox" ${e.in_place ? 'checked' : ''} onchange="v3AnimEditSet('in_place', this.checked)">
        ${tt('v3anim.in_place')}</label></div>
    ${v3AnimCanJoin() ? v3AnimJoinHtml(num) : ''}
    <div class="v3aedrow" title="${ttA('v3anim.every_pivot_and_position_key_per')}">${tt('v3anim.scale',{x:[0, 1, 2].map(i => num(e.scale[i], `v3AnimEditSet('scale${i}', this.value)`, 0.01, 52)).join('')})}</div>
    <div class="v3aedrow"><span>${tt('v3anim.bone')}</span><select onchange="v3AnimEditSet('bone', this.value)">${
      bones.map(b => `<option ${b === bone ? 'selected' : ''}>${esc(b)}</option>`).join('')}</select></div>
    <div class="v3aedrow" title="${ttA('v3anim.degrees_about_the_bones_own_x')}">${tt('v3anim.turn_every_key',{x:[0, 1, 2].map(i => num(turn[i], `v3AnimEditTurn(${i}, this.value)`, 1, 52)).join('')})}</div>
    <div class="v3aedrow" title="${ttA('v3anim.scrub_to_a_key_then_set')}">${tt('v3anim.at_key',{x:k,x2:[0, 1, 2].map(i => `<input type="number" step="1" id="v3aek${i}" value="${(+eul[i]).toFixed(1)}" style="width:52px">`).join('')})}
      <button ${e.join === '' ? '' : 'disabled'} onclick="v3AnimEditKey()">${tt('v3anim.set')}</button></div>
    ${e.packable && a.rel ? `<div class="v3aedrow"><span>${tt('common.save')}</span><select onchange="v3AnimEditSet('target', this.value)">
      <option value="pack" ${e.target === 'pack' ? 'selected' : ''}>${tt('v3anim.into_the_pack')}</option>
      <option value="loose" ${e.target === 'loose' ? 'selected' : ''}>${tt('v3anim.as_a_loose_file')}</option></select></div>` : ''}
    ${e.target === 'pack' ? `<div class="v3aedrow"><span>${tt('common.name')}</span><input type="text" value="${esc(e.packName)}" style="flex:1;min-width:0"
      onchange="v3AnimEditSet('packName', this.value)" spellcheck="false"><span class="count">.cas</span></div>
    <label class="count" title="${ttA('v3anim.the_new_animation_also_written_loose')}">
      <input type="checkbox" ${e.keep ? 'checked' : ''} onchange="v3AnimEditSet('keep', this.checked)"> ${tt('v3anim.keep_the_mod_rebuildable')}</label>`
    : `<div class="v3aedrow"><span>${tt('v3anim.save_as')}</span><input type="text" value="${esc(e.saveAs)}" style="flex:1;min-width:0"
      onchange="v3AnimEditSet('saveAs', this.value)" spellcheck="false"></div>
    <label class="count"><input type="checkbox" ${e.assign ? 'checked' : ''} onchange="v3AnimEditSet('assign', this.checked)">
      ${tt('v3anim.make_it_this_skeletons_in_descr',{x:esc((v3AnimRow(a.key) || {}).action || '')})}</label>
    ${e.assign ? `<div class="v3aedrow" title="${ttA('v3anim.assign_scope_title')}"><span>${tt('v3anim.assign_scope')}</span><select onchange="v3AnimEditSet('scope', this.value)">
      <option value="action" ${e.scope === 'action' ? 'selected' : ''}>${tt('v3anim.assign_scope_action')}</option>
      <option value="skeleton" ${e.scope === 'skeleton' ? 'selected' : ''}>${tt('v3anim.assign_scope_skeleton')}</option>
      <option value="all" ${e.scope === 'all' ? 'selected' : ''}>${tt('v3anim.assign_scope_all')}</option></select></div>` : ''}`}
    <div class="v3btns"><button onclick="v3AnimEditReset()" ${n || a.data !== a.orig ? '' : 'disabled'}>${tt('v3anim.reset')}</button>
      <button class="primary" onclick="v3AnimEditSave()" ${e.busy ? 'disabled' : ''}>${tt('v3anim.save')}</button></div>
    ${e.msg ? `<div class="${e.bad ? 'w-bad' : 'count'}">${esc(e.msg)}</div>` : ''}
    <div class="count">${e.target === 'pack'
      ? tt('v3anim.saved_into_animations_pack_dat_under',{skel:esc(a.skel)})
      : e.packable
      ? tt('v3anim.the_game_plays_this_action_from')
      : (v3.anim.list || {}).no_animdb
      ? tt('v3anim.no_animdb_loose_plays')
      : tt('v3anim.this_mod_plays_vanillas_packs_so')}</div>
  </div>`;
}

function v3AnimEditFold(){
  const e = v3 && v3.anim && v3.anim.edit;
  if(!e) return;
  e.open = !e.open;
  if(e.open) v3.anim.playing = false;       // editing is done on a still frame
  v3AnimPanel();
}

function v3AnimEditSet(key, value){
  const e = v3.anim.edit;
  const keys = (v3.anim.orig.times || []).length;
  if(key === 'trim0') e.trim[0] = Math.max(0, Math.min(+value | 0, e.trim[1] - 1));
  else if(key === 'trim1') e.trim[1] = Math.max(e.trim[0] + 1, Math.min(+value | 0, keys - 1));
  else if(key === 'cut0'){ e.cut[0] = Math.max(0, Math.min(+value | 0, keys - 1)); e.cut[1] = Math.max(e.cut[0], e.cut[1]); e.cutOn = true; }
  else if(key === 'cut1'){ e.cut[1] = Math.max(0, Math.min(+value | 0, keys - 1)); e.cut[0] = Math.min(e.cut[0], e.cut[1]); e.cutOn = true; }
  else if(key === 'part0'){ e.part[0] = Math.max(0, Math.min(+value | 0, keys - 2)); e.part[1] = Math.max(e.part[0] + 1, e.part[1]); e.partOn = true; }
  else if(key === 'part1'){ e.part[1] = Math.max(1, Math.min(+value | 0, keys - 1)); e.part[0] = Math.min(e.part[0], e.part[1] - 1); e.partOn = true; }
  else if(key === 'partSpeed'){ e.partSpeed = Math.max(0.05, Math.min(20, +value || 1)); e.partOn = true; }
  else if(key === 'blend') e.blend = Math.max(0, Math.min(5, +value || 0));
  else if(key.startsWith('scale')) e.scale[+key.slice(5)] = +value || 1;
  else if(key === 'speed') e.speed = Math.max(0.05, Math.min(20, +value || 1));
  else e[key] = value;
  if(['bone', 'saveAs', 'assign', 'scope', 'target', 'packName', 'keep'].includes(key)) return v3AnimPanel();
  v3AnimEditPreview();
}

function v3AnimEditTurn(i, value){
  const e = v3.anim.edit;
  const bone = e.bone || v3.anim.orig.bones.map(b => b.name).find(x => !/^scene root$/i.test(x));
  const d = (e.offsets[bone] || [0, 0, 0]).slice();
  d[i] = +value || 0;
  e.offsets[bone] = d;
  v3AnimEditPreview();
}

/* Set the chosen bone's rotation at the key under the scrubber. The key is the
   EDITED animation's key once a trim has run, so a key set is always stated in
   the numbering the file had when it was opened, which is what the server
   applies it to - trims come first there. */
function v3AnimEditKey(){
  const a = v3.anim, e = a.edit;
  const bone = e.bone || a.orig.bones.map(b => b.name).find(x => !/^scene root$/i.test(x));
  const k = v3AnimFileKey(v3AnimKeyNow());
  const euler = [0, 1, 2].map(i => +(document.getElementById('v3aek' + i) || {}).value || 0);
  e.keys = e.keys.filter(x => !(x.bone === bone && x.key === k)).concat([{bone, key: k, euler}]);
  v3AnimEditPreview();
}

/* The file's own number for a key of the edited animation: the trim takes
   the start off, a cut takes a stretch out of the middle. */
function v3AnimFileKey(k){
  const e = v3.anim.edit, keep = [];
  for(let i = e.trim[0]; i <= e.trim[1]; i++)
    if(!(e.cutOn && i >= e.cut[0] && i <= e.cut[1])) keep.push(i);
  return keep[Math.max(0, Math.min(k, keep.length - 1))];
}

async function v3AnimEditPreview(){
  const a = v3.anim, e = a.edit, mine = v3;
  e.busy = true; e.msg = ''; e.bad = false;
  let data;
  try{
    data = a.rel ? await api.post('/api/model/anim/preview', {mod: v3AnimMod(), rel: a.rel, edits: v3AnimEdits(),
                                                              skeleton: a.skel || '', slot: a.slot, weapons: v3AnimWeapons()})
      // 86: the bytes a save into the pack would write, read back
      : await api.post('/api/model/anim/pack_preview', Object.assign({mod: v3AnimMod(), skeleton: a.skel, slot: a.slot,
                                                        edits: v3AnimEdits(), weapons: v3AnimWeapons()}, v3AnimMs3dBody()));
  }
  catch(err){ data = {error: '' + err}; }
  if(v3 !== mine || v3.anim !== a) return;
  e.busy = false;
  if(data.error){ e.msg = data.error; e.bad = true; return v3AnimPanel(); }
  a.data = v3AnimSized(data, a.rel);
  a.travel = v3aTravel(data);
  a.dirty = true;
  v3AnimPanel();
}

function v3AnimEditReset(){
  const a = v3.anim;
  const open = a.edit.open;
  a.edit = v3AnimEditNew(a.orig, {rel: a.rel});
  a.edit.open = open;
  a.data = a.orig;
  a.travel = v3aTravel(a.orig);
  a.dirty = true;
  v3AnimPanel();
}

async function v3AnimEditSave(){
  const a = v3.anim, e = a.edit;
  if(e.target === 'pack') return v3AnimPackSave();
  const act = (v3AnimRow(a.key) || {}).action || '';
  const body = {mod: v3AnimMod(), rel: a.rel, edits: v3AnimEdits(), save_as: e.saveAs,
                skeleton: a.skel || '',
                assign: !e.assign || !a.skel ? null
                  : (e.scope || 'action') !== 'action' ? {skeleton: a.skel, action: act, scope: e.scope}
                  : !act.includes(' / ') ? {skeleton: a.skel, action: act} : null};
  let r;
  try{ r = await api.post('/api/model/anim/save_plan', body); }
  catch(err){ r = {error: '' + err}; }
  const p = r.plan;
  if(r.error || !p || !p.ok){ e.msg = r.error || tt('v3anim.nothing_to_save'); e.bad = true; return v3AnimPanel(); }
  if(!confirm(tt('v3anim.save_confirm',{target:p.target,
    state:p.overwrites ? tt('v3anim.it_replaces_the_file_of_that') : tt('v3anim.a_new_file'),
    notes:(p.notes || []).map(n => '  ' + n).join('\n\n')}))) return;
  e.busy = true; v3AnimPanel();
  let w;
  try{ w = await api.post('/api/model/anim/save_apply', body); }
  catch(err){ w = {error: '' + err}; }
  e.busy = false;
  if(w.error){ e.msg = w.error; e.bad = true; return v3AnimPanel(); }
  e.msg = tt('v3anim.saved_log_can_undo_it',{target:w.target});
  if(typeof activity === 'function') activity(tt('v3anim.saved_animation'), tt('v3anim.target_in_mod',{target:w.target,mod:v3AnimMod()}));
  // the saved file is loose now, and it may be this action's: ask again
  a.list = null;
  const keep = a;
  await v3AnimInit();
  if(v3 && v3.anim === keep) v3AnimPanel();
}


/* --- saving into the pack (86) ----------------------------------------------
   An edit, or another mod's take on the slot, appended to this mod's pack.dat
   under a new name and the skeleton's slot pointed there: the game plays the
   first of two entries with one name, so neither can go under the old one. */

function v3AnimPackMsg(p){
  return tt('v3anim.pack_message',{
    stored:p.reuse ? tt('v3anim.the_pack_holds_these_bytes_already',{new_path:p.new_path})
                   : tt('v3anim.appended_to_pack_dat_as_kb',{new_path:p.new_path,bytes:(p.bytes / 1024).toFixed(0),frames:p.frames}),
    skeleton:p.skeleton,action:p.action,
    kept:p.loose ? tt('v3anim.kept_rebuildable',{loose:p.loose,descr_skeleton:p.descr_skeleton ? tt('v3anim.and_descr_skeleton_txts_line') : ''}) : '',
    notes:(p.notes || []).map(n => '  ' + n).join('\n')});
}

async function v3AnimPackAfter(w, what){
  if(typeof activity === 'function') activity(what, w.summary);
  const a = v3.anim, key = a.key;
  a.list = null;
  await v3AnimInit();
  if(v3 && v3.anim === a && key) await v3AnimPick(key);
}

async function v3AnimPackSave(){
  const a = v3.anim, e = a.edit;
  const body = Object.assign({mod: v3AnimMod(), skeleton: a.skel, slot: a.slot, edits: v3AnimEdits(), name: e.packName,
                rel: a.rel || '', keep_rebuildable: e.keep}, v3AnimMs3dBody());
  let r;
  try{ r = await api.post('/api/model/anim/pack_plan', body); }
  catch(err){ r = {error: '' + err}; }
  const p = r.plan;
  if(r.error || !p || !p.ok){ e.msg = r.error || tt('v3anim.nothing_to_save'); e.bad = true; return v3AnimPanel(); }
  if(!confirm(tt('v3anim.save_this_edit_into_s_pack',{mod:v3AnimMod(),v3AnimPackMsg:v3AnimPackMsg(p)}))) return;
  e.busy = true; v3AnimPanel();
  let w;
  try{ w = await api.post('/api/model/anim/pack_apply', body); }
  catch(err){ w = {error: '' + err}; }
  e.busy = false;
  if(w.error){ e.msg = w.error; e.bad = true; return v3AnimPanel(); }
  await v3AnimPackAfter(w, tt('v3anim.saved_an_animation_into_the_pack'));
  if(v3 && v3.anim && v3.anim.edit){ v3.anim.edit.msg = tt('v3anim.saved_as_log_can_undo_it',{new_path:w.new_path}); v3AnimPanel(); }
}

/* The other mod's take on this slot, played here from now on. */
async function v3AnimTwinTake(){
  const a = v3 && v3.anim, t = a && a.twin;
  if(!t || a.slot == null) return;
  const body = {mod: v3AnimMod(), skeleton: a.skel, slot: a.slot, source: t.mod, source_skeleton: a.skel,
                keep_rebuildable: true};
  let r;
  try{ r = await api.post('/api/model/anim/bring_plan', body); }
  catch(err){ r = {error: '' + err}; }
  const p = r.plan;
  if(r.error || !p || !p.ok){ t.err = r.error || tt('v3anim.nothing_to_bring'); return v3AnimPanel(); }
  if(!confirm(tt('v3anim.play_s_in_from_close_the',{mod:t.mod,action:p.action,mod2:v3AnimMod(),source:p.source,v3AnimPackMsg:v3AnimPackMsg(p)}))) return;
  let w;
  try{ w = await api.post('/api/model/anim/bring_apply', body); }
  catch(err){ w = {error: '' + err}; }
  if(w.error){ t.err = w.error; return v3AnimPanel(); }
  await v3AnimPackAfter(w, tt('v3anim.brought_an_animation'));
}

/* A skeleton from another mod's pack, with every animation it plays. */
function v3AnimPortHtml(){
  const a = v3.anim, L = a.list;
  if(!L || !L.packs || L.packs === 'vanilla') return '';
  const f = a.port;
  if(romeMod(v3AnimMod())) return '';
  if(!f) return `<div class="v3btns"><button onclick="v3AnimPortOpen()" title="${ttA('v3anim.a_skeleton_and_every_animation_it')}">${tt('v3anim.bring_a_skeleton_from_another_mod')}</button></div>`;
  const mods = (state.mods || []).filter(x => !x.pack && x.name !== v3AnimMod());
  const p = f.plan;
  const bodies = v3.cas ? [] : [...new Set(((L.sets || []).flatMap(x => [x.primary, x.secondary])).filter(Boolean))];
  const t = p && p.port ? p.port.totals : null;
  return `<div class="v3aed">
    <div class="v3aedrow"><span>${tt('common.from')}</span><select onchange="v3AnimPortSet('mod', this.value)">
      <option value="">${tt('v3anim.pick_a_mod')}</option>${mods.map(x => `<option ${x.name === f.mod ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</select></div>
    <div class="v3aedrow"><span>${tt('v3anim.skeleton')}</span><input type="text" list="v3aportnames" value="${esc(f.name)}" style="flex:1;min-width:0"
      onchange="v3AnimPortSet('name', this.value)" spellcheck="false" placeholder="${f.names ? ttA('v3anim.names_in_its_pack',{n:f.names.length}) : ''}">
      <datalist id="v3aportnames">${(f.names || []).map(n => `<option value="${esc(n)}">`).join('')}</datalist></div>
    ${bodies.length ? `<div class="v3aedrow"><span>${tt('v3anim.then')}</span><select onchange="v3AnimPortSet('point', this.value)">
      <option value="">${tt('v3anim.leave_as_it_is',{entry:esc(v3.entry)})}</option>${bodies.map(n =>
        `<option value="${esc(n)}" ${n === f.point ? 'selected' : ''}>${tt('v3anim.point_s_at_it',{entry:esc(v3.entry),x:esc(n)})}</option>`).join('')}</select></div>` : ''}
    <div class="v3btns"><button onclick="v3.anim.port = null; v3AnimPanel()">${tt('common.cancel')}</button>
      <button onclick="v3AnimPortPlan()" ${f.mod && f.name && !f.busy ? '' : 'disabled'}>${tt('v3anim.check')}</button>
      <button class="primary" onclick="v3AnimPortApply()" ${p && p.ok && !f.busy ? '' : 'disabled'}>${tt('v3anim.bring_it')}</button></div>
    ${f.msg ? `<div class="${f.bad ? 'w-bad' : 'count'}">${esc(f.msg)}</div>` : ''}
    ${t ? `<div class="count">${tt('v3anim.port_totals',{skeletons:esc(p.port.skeletons.map(s => s.action === 'rename' ? tt('v3anim.skeleton_comes_in_as',{name:s.name,dest:s.dest_name})
        : s.action === 'add' ? tt('v3anim.skeleton_is_added',{name:s.name}) : s.action === 'reuse' ? tt('v3anim.skeleton_is_here_already',{name:s.name}) : tt('v3anim.skeleton_is_here_as',{name:s.name,dest:s.dest_name})).join('; ')),appended:t['animations append'] + t['animations append_renamed'],animations:t.animations,mb:((t['anim bytes appended'] + t['skeleton bytes appended']) / 1e6).toFixed(1),loose:p.loose && p.loose.files ? tt('v3anim.loose_file_s_kept_for_a',{files:p.loose.files}) : ''})}</div>
      ${(p.notes || []).map(n => `<div class="count">${esc(n)}</div>`).join('')}` : ''}
  </div>`;
}

function v3AnimPortOpen(){
  v3.anim.port = {mod: '', name: '', point: '', names: null, plan: null, msg: '', bad: false, busy: false};
  v3AnimPanel();
}

async function v3AnimPortSet(k, v){
  const f = v3.anim.port;
  f[k] = v; f.plan = null; f.msg = ''; f.bad = false;
  if(k === 'mod'){
    f.names = null;
    if(v){
      try{ f.names = (await api.get(`/api/model/skeleton_names?mod=${enc(v)}`)).names || []; }
      catch(e){ f.msg = '' + e; f.bad = true; }
    }
  }
  v3AnimPanel();
}

function v3AnimPortBody(){
  const f = v3.anim.port;
  return {mod: v3AnimMod(), source: f.mod, skeleton: f.name, entry: f.point ? v3.entry : '',
          entry_skeleton: f.point, keep_rebuildable: true};
}

async function v3AnimPortPlan(){
  const f = v3.anim.port;
  f.busy = true; f.msg = tt('v3anim.reading_both_packs'); f.bad = false; v3AnimPanel();
  let r;
  try{ r = await api.post('/api/model/skeleton/port_plan', v3AnimPortBody()); }
  catch(e){ r = {error: '' + e}; }
  f.busy = false; f.msg = r.error || ''; f.bad = !!r.error; f.plan = r.plan || null;
  v3AnimPanel();
}

async function v3AnimPortApply(){
  const f = v3.anim.port;
  if(!confirm(tt('v3anim.bring_from_into_s_packs_close',{name:f.name,mod:f.mod,mod2:v3AnimMod()}))) return;
  f.busy = true; f.msg = tt('common.writing'); v3AnimPanel();
  let w;
  try{ w = await api.post('/api/model/skeleton/port_apply', v3AnimPortBody()); }
  catch(e){ w = {error: '' + e}; }
  f.busy = false;
  if(w.error){ f.msg = w.error; f.bad = true; return v3AnimPanel(); }
  if(typeof activity === 'function') activity(tt('v3anim.ported_a_skeleton'), w.summary);
  v3.anim.port = null;
  v3.anim.list = null;
  await v3AnimInit();
  if(v3 && v3.anim){ v3.anim.err = ''; }
}


/* --- kitbash a skeleton (unittransfer/animkit.py) ----------------------------
   A NEW skeleton in this mod's pack: a copy of the one being played, with
   slots taken from any skeleton (this mod's or another's, any of its slots)
   and slots cleared, or (128g) a kit made earlier added to in place. A bone
   map, picked from the two skeletons' bone lists, forces an animation made
   for other bone names onto this skeleton; a change can set the slot's impact
   frame and turn limits; the model entry being viewed can be pointed at the
   kit. Each change previews on the model as the game would get it; the whole
   kit is one job and one Undo. */
function v3AnimKitHtml(){
  const a = v3.anim, L = a.list, sk = v3AnimSk();
  if(v3.host === 'akV3') return '';                    // akswap.js shows it
  // 149i: the Animations tab has the whole screen for it, with the beta features on
  if(v3.host === AT_HOST && betaOn() && v3AnimPackable(v3AnimRow(a.key)))
    return `<div class="v3btns"><button onclick="akOpenEditor('swap')" title="${ttA('ak.tab_swap_title')}">${tt('ak.open_swap')}</button></div>`;
  if(!L || !L.packs || L.packs === 'vanilla' || v3.cas || !sk || !sk.packed) return '';
  const k = a.kit;
  if(!k || k.base !== a.skel)
    return romeMod(v3AnimMod()) ? '' : `<div class="v3btns"><button onclick="v3AnimKitOpen()" title="${ttA('v3kit.open_title')}">${tt('v3kit.open',{skeleton:esc(a.skel)})}</button></div>`;
  const d = k.add, here = v3AnimMod();
  const mods = [here, ...(state.mods || []).filter(x => !x.pack && x.name !== here).map(x => x.name)];
  const filled = new Set((sk.actions || []).filter(r => r.slot != null).map(r => r.slot));
  const slotOpts = (k.slotNames || []).map(s => `<option value="${s.slot}" ${String(s.slot) === String(d.slot) ? 'selected' : ''}>${
    filled.has(s.slot) ? '' : '○ '}${esc(s.label)}</option>`).join('');
  const srcOpts = (d.slots || []).map(r => `<option value="${r.slot}" ${String(r.slot) === String(d.src) ? 'selected' : ''}>${
    esc(r.action)}${v3AnimStats(r) ? ' · ' + v3AnimStats(r) : ''}</option>`).join('');
  const rows = k.changes.map((c, i) => `<div class="v3aedrow"><span style="flex:1;min-width:0">${esc(c.label)} ${c.clear
      ? tt('v3kit.cleared') : `&larr; ${esc(c.source || here)} / ${esc(c.skeleton)} / ${esc(c.source_label)}${
        Object.keys(c.bone_map).length ? ` · ${tt('v3kit.mapped',{n:Object.keys(c.bone_map).length})}` : ''}`}${
        v3AnimKitTiming(c)}</span>
      ${c.clear ? '' : `<button onclick="v3AnimKitPreview(${i})" ${k.busy ? 'disabled' : ''}>${tt('v3kit.preview')}</button>`}
      <button onclick="v3AnimKitDrop(${i})" title="${ttA('v3kit.drop_title')}">✕</button></div>`).join('');
  const p = k.plan;
  const ready = d.slot !== '' && (d.clear || (d.mod && d.skel && d.src !== ''));
  const bodies = [...new Set(((L.sets || []).flatMap(x => [x.primary, x.secondary])).filter(Boolean))];
  const pairs = Object.entries(d.pairs || {});
  const num = (key, val, w, ph) => `<input type="number" step="1" value="${esc(val)}" placeholder="${ph || ''}"
    style="width:${w}px" onchange="v3AnimKitAdd('${key}', this.value)">`;
  return `<div class="v3aed"><div class="k">${tt('v3kit.heading',{skeleton:esc(k.base)})}</div>
    ${(k.kitNames || []).length ? `<div class="v3aedrow" title="${ttA('v3kit.target_title')}"><span>${tt('v3kit.target')}</span>
      <select style="flex:1;min-width:0" onchange="v3AnimKitSet('target', this.value)">
      <option value="">${tt('v3kit.target_new')}</option>${k.kitNames.map(n =>
        `<option value="${esc(n)}" ${n === k.target ? 'selected' : ''}>${tt('v3kit.target_add',{name:esc(n)})}</option>`).join('')}</select></div>` : ''}
    ${k.target ? '' : `<div class="v3aedrow"><span>${tt('v3kit.new_name')}</span><input type="text" value="${esc(k.name)}" style="flex:1;min-width:0"
      spellcheck="false" onchange="v3AnimKitSet('name', this.value)"></div>`}
    ${bodies.length && v3.entry ? `<div class="v3aedrow"><span>${tt('v3anim.then')}</span><select style="flex:1;min-width:0" onchange="v3AnimKitSet('point', this.value)">
      <option value="">${tt('v3anim.leave_as_it_is',{entry:esc(v3.entry)})}</option>${bodies.map(n =>
        `<option value="${esc(n)}" ${n === k.point ? 'selected' : ''}>${tt('v3anim.point_s_at_it',{entry:esc(v3.entry),x:esc(n)})}</option>`).join('')}</select></div>` : ''}
    ${rows || `<div class="count">${tt('v3kit.no_changes')}</div>`}
    ${(k.presets || []).length ? `<div class="v3aedrow" title="${ttA('v3kit.preset_title')}"><span>${tt('v3kit.preset')}</span>
      <select style="flex:1;min-width:0" onchange="v3AnimKitPreset(this.value)"><option value="">${tt('v3kit.pick_preset')}</option>${
        k.presets.map(p => { const n = p.slots.filter(s => filled.has(s)).length;
          return `<option value="${esc(p.id)}">${p.id === 'relentless' ? tt('v3kit.preset_relentless',{n})
            : tt('v3kit.preset_relentless_no_defend',{n})}</option>`; }).join('')}</select></div>` : ''}
    <div class="v3aedrow" title="${ttA('v3kit.group_title')}"><span>${tt('v3kit.group')}</span>
      <input type="text" value="${esc(k.group || '')}" placeholder="${ttA('v3kit.group_hint')}" style="flex:1;min-width:0"
        spellcheck="false" oninput="v3AnimKitGroup(this.value)">
      <button id="v3akitgroup" onclick="v3AnimKitClearGroup()" ${v3AnimKitGroupSlots().length ? '' : 'disabled'}>${
        tt('v3kit.group_clear',{n:v3AnimKitGroupSlots().length})}</button></div>
    <div class="v3aedrow"><span>${tt('v3kit.slot')}</span><select style="flex:1;min-width:0" onchange="v3AnimKitAdd('slot', this.value)">
      <option value="">${tt('v3kit.pick_slot')}</option>${slotOpts}</select></div>
    <div class="v3aedrow"><span>${tt('v3kit.take')}</span><select style="flex:1;min-width:0" onchange="v3AnimKitAdd('mod', this.value)">
      <option value="">${tt('v3anim.pick_a_mod')}</option>
      <option value="\u0000clear" ${d.clear ? 'selected' : ''}>${tt('v3kit.clear_it')}</option>
      ${mods.map(m => `<option value="${esc(m)}" ${!d.clear && m === d.mod ? 'selected' : ''}>${esc(m)}</option>`).join('')}</select></div>
    ${!d.clear && d.mod ? `<div class="v3aedrow"><span>${tt('v3anim.skeleton')}</span><input type="text" list="v3akitnames" value="${esc(d.skel)}"
      style="flex:1;min-width:0" spellcheck="false" onchange="v3AnimKitAdd('skel', this.value)">
      <datalist id="v3akitnames">${(d.names || []).map(n => `<option value="${esc(n)}">`).join('')}</datalist></div>` : ''}
    ${!d.clear && d.slots ? `<div class="v3aedrow"><span>${tt('v3kit.its_slot')}</span><select style="flex:1;min-width:0" onchange="v3AnimKitAdd('src', this.value)">
      <option value="">${tt('v3kit.pick_slot')}</option>${srcOpts}</select></div>
      <div class="v3aedrow" title="${ttA('v3kit.map_title')}"><span>${tt('v3kit.bone_map')}</span>
      <select style="flex:1;min-width:0" onchange="v3AnimKitAdd('mapFrom', this.value)"><option value="">${tt('v3kit.map_from',{skeleton:esc(d.skel)})}</option>${
        (d.fromBones || []).map(b => `<option ${b === d.mapFrom ? 'selected' : ''}>${esc(b)}</option>`).join('')}</select>
      <select style="flex:1;min-width:0" onchange="v3AnimKitAdd('mapTo', this.value)"><option value="">${tt('v3kit.map_to',{skeleton:esc(k.target || k.base)})}</option>${
        (k.baseBones || []).map(b => `<option ${b === d.mapTo ? 'selected' : ''}>${esc(b)}</option>`).join('')}</select>
      <button onclick="v3AnimKitMapAdd()" ${d.mapFrom && d.mapTo ? '' : 'disabled'}>${tt('v3kit.map_add')}</button></div>
      ${pairs.length ? `<div class="count">${pairs.map(([f, t]) => `<code>${esc(f)}</code> &rarr; <code>${esc(t)}</code>
        <button onclick="v3AnimKitMapDrop(${esc(JSON.stringify(f))})" title="${ttA('v3kit.map_drop_title')}">✕</button>`).join(' ')}</div>` : ''}
      <div class="v3aedrow" title="${ttA('v3kit.impact_title')}"><span>${tt('v3kit.impact')}</span>${num('impact', d.impact, 64, tt('v3kit.keep'))}</div>
      <div class="v3aedrow" title="${ttA('v3kit.turn_title')}"><span>${tt('v3kit.turn')}</span>${num('turnLo', d.turnLo, 64, tt('v3kit.keep'))}${
        num('turnHi', d.turnHi, 64, tt('v3kit.keep'))}</div>` : ''}
    <div class="v3btns">${d.clear ? '' : `<button onclick="v3AnimKitPreview(-1)" ${ready && !k.busy ? '' : 'disabled'}>${tt('v3kit.preview')}</button>`}
      <button onclick="v3AnimKitPush()" ${ready ? '' : 'disabled'}>${tt('v3kit.add')}</button></div>
    <div class="v3btns"><button onclick="v3.anim.kit = null; v3AnimPanel()">${tt('common.cancel')}</button>
      <button onclick="v3AnimKitPlan()" ${k.changes.length && !k.busy ? '' : 'disabled'}>${tt('v3anim.check')}</button>
      <button class="primary" onclick="v3AnimKitApply()" ${p && p.ok && !k.busy ? '' : 'disabled'}>${k.target ? tt('v3kit.write_add') : tt('v3kit.write')}</button></div>
    ${k.msg ? `<div class="${k.bad ? 'w-bad' : 'count'}">${esc(k.msg)}</div>` : ''}
    ${p ? `<div class="count">${tt('v3kit.plan_totals',{n:p.rows.length,appends:p.appends,kb:(p.bytes / 1024).toFixed(0)})}</div>
      ${p.rows.map(r => (r.notes || []).map(n => `<div class="count">${esc(r.action)}: ${esc(n)}</div>`).join('')).join('')}
      ${(p.notes || []).map(n => `<div class="count">${esc(n)}</div>`).join('')}` : ''}
  </div>`;
}

/* The skeleton a kit is made from: the one shown, in the keyframe editor the one in hand. */
const v3AnimKitSk = () => v3.host === 'akV3' ? AK.sk : v3AnimSk();
async function v3AnimKitOpen(){
  const a = v3.anim, skel = v3.host === 'akV3' ? AK.skel : a.skel;
  a.kit = {base: skel, name: skel + '_kit', changes: [], slotNames: null, plan: null, msg: '', bad: false, busy: false,
           target: '', kitNames: [], point: '', baseBones: [],
           add: v3AnimKitAddNew()};
  const k = a.kit, mod = v3AnimMod();
  v3AnimPanel();
  try{
    const menu = await api.get('/api/model/slot_names');
    k.slotNames = menu.slots || [];
    k.presets = menu.presets || [];
    k.kitNames = (await api.get(`/api/model/kit_names?mod=${enc(mod)}`)).names || [];
    k.baseBones = (await api.get(`/api/model/skeleton_bones?mod=${enc(mod)}&skeleton=${enc(k.base)}`)).bones || [];
    // a kit being played is the one to add to
    const mine = k.kitNames.find(n => n.toLowerCase() === (k.base || '').toLowerCase());
    if(mine) k.target = mine;
  }catch(e){ k.msg = '' + e; k.bad = true; }
  v3AnimPanel();
}

function v3AnimKitAddNew(keep){
  const d = keep || {};
  return {slot: '', mod: d.mod || '', clear: false, skel: d.skel || '', names: d.names || null, slots: d.slots || null,
          src: '', pairs: {}, fromBones: d.fromBones || [], mapFrom: '', mapTo: '', impact: '', turnLo: '', turnHi: ''};
}

function v3AnimKitSet(key, v){
  const k = v3.anim.kit;
  k[key] = v; k.plan = null; k.msg = ''; k.bad = false;
  v3AnimPanel();
}

/* 128g: the bone map, one pair at a time from the two bone lists. */
function v3AnimKitMapAdd(){
  const d = v3.anim.kit.add;
  if(!d.mapFrom || !d.mapTo) return;
  d.pairs[d.mapFrom] = d.mapTo;
  d.mapFrom = ''; d.mapTo = '';
  v3AnimPanel();
}
function v3AnimKitMapDrop(from){
  delete v3.anim.kit.add.pairs[from];
  v3AnimPanel();
}

/* The impact frame and turn limits a change sets, said in its row. */
function v3AnimKitTiming(c){
  const bits = [];
  if(c.impact_frame != null) bits.push(tt('v3kit.timing_impact',{n:c.impact_frame}));
  if(c.turn) bits.push(tt('v3kit.timing_turn',{lo:c.turn[0],hi:c.turn[1]}));
  return bits.length ? ' · ' + bits.join(', ') : '';
}

async function v3AnimKitAdd(key, v){
  const k = v3.anim.kit, d = k.add;
  if(key === 'mod'){
    d.clear = v === '\u0000clear';
    d.mod = d.clear ? '' : v; d.skel = ''; d.names = null; d.slots = null; d.src = '';
    if(d.mod){
      v3AnimPanel();
      try{ d.names = (await api.get(`/api/model/skeleton_names?mod=${enc(d.mod)}`)).names || []; }
      catch(e){ k.msg = '' + e; k.bad = true; }
      // this mod's own skeleton is the likeliest pick
      if(d.mod === v3AnimMod() && d.names && d.names.includes(k.base)) return v3AnimKitAdd('skel', k.base);
    }
  }else if(key === 'skel'){
    d.skel = v; d.slots = null; d.src = ''; d.fromBones = []; d.pairs = {}; d.still = [];
    if(v){
      v3AnimPanel();
      try{
        const r = await api.get(`/api/armory/skeleton?mod=${enc(d.mod)}&skel=${enc(v)}`);
        const s = (r.skeletons || {})[v.toLowerCase()] || {};
        d.slots = (s.actions || []).filter(x => x.slot != null && x.playable);
        if(!d.slots.length){ k.msg = tt('v3kit.no_slots',{skeleton:v,mod:d.mod}); k.bad = true; }
        else if(d.slots.some(x => String(x.slot) === String(d.slot))) d.src = String(d.slot);
        d.fromBones = (await api.get(`/api/model/skeleton_bones?mod=${enc(d.mod)}&skeleton=${enc(v)}`)).bones || [];
      }catch(e){ k.msg = '' + e; k.bad = true; }
    }
  }else{
    d[key] = v;
    if(key === 'slot' && d.slots && d.slots.some(x => String(x.slot) === String(v))) d.src = String(v);
  }
  v3AnimPanel();
}

/* The change the add row describes, as the server takes it. */
function v3AnimKitChange(){
  const k = v3.anim.kit, d = k.add;
  const label = ((k.slotNames || []).find(s => String(s.slot) === String(d.slot)) || {}).label || String(d.slot);
  if(d.clear) return {slot: +d.slot, clear: true, label, bone_map: {}};
  const src = (d.slots || []).find(x => String(x.slot) === String(d.src)) || {};
  const n = v => v === '' || v == null || isNaN(+v) ? null : +v;
  const lo = n(d.turnLo), hi = n(d.turnHi);
  return {slot: +d.slot, clear: false, label, source: d.mod === v3AnimMod() ? '' : d.mod, skeleton: d.skel,
          source_slot: +d.src, source_label: src.action || String(d.src), bone_map: Object.assign({}, d.pairs), still: (d.still || []).slice(),
          impact_frame: n(d.impact), turn: lo != null || hi != null ? [lo != null ? lo : -180, hi != null ? hi : 180] : null};
}

function v3AnimKitPush(){
  const k = v3.anim.kit, c = v3AnimKitChange();
  k.changes = k.changes.filter(x => x.slot !== c.slot).concat([c]);
  k.add = v3AnimKitAddNew(k.add);
  k.plan = null; k.msg = ''; k.bad = false;
  v3AnimPanel();
}

/* Clear many slots at once: each one the base fills, default never, added as
   a "cleared" row (replacing a change to the same slot), so any can still be
   taken out before writing. */
function v3AnimKitClearMany(slots){
  const k = v3.anim.kit, sk = v3AnimKitSk();
  const filled = new Set(((sk && sk.actions) || []).filter(r => r.slot != null).map(r => r.slot));
  const label = s => ((k.slotNames || []).find(x => x.slot === s) || {}).label || String(s);
  // what the game cannot do without stays (slotneeds.py)
  const must = ((sk && sk.needs) || {}).required || {};
  const add = slots.filter(s => filled.has(s) && label(s) !== 'default' && !must[s]);
  if(!add.length){ k.msg = tt('v3kit.clear_none',{skeleton:k.target || k.base}); k.bad = true; return v3AnimPanel(); }
  k.changes = k.changes.filter(c => !add.includes(c.slot))
    .concat(add.map(s => ({slot: s, clear: true, label: label(s), bone_map: {}})));
  k.plan = null; k.msg = tt('v3kit.cleared_n',{n:add.length}); k.bad = false;
  v3AnimPanel();
}

/* A preset (animkit.PRESETS): relentless is the TWCenter guide's, the eight
   knockback actions; the second adds the twelve blocking reactions. A new
   kit still under its first name takes the guide's _relentless. */
function v3AnimKitPreset(id){
  const k = v3.anim.kit, p = (k.presets || []).find(x => x.id === id);
  if(!p) return;
  if(!k.target && k.name === k.base + '_kit') k.name = k.base + '_relentless';
  v3AnimKitClearMany(p.slots);
}

/* Every slot the base fills whose name holds the group text. Typing only
   updates the button under it, never the box being typed in. */
function v3AnimKitGroupSlots(){
  const k = v3.anim.kit, sk = v3AnimKitSk(), q = (k.group || '').trim().toLowerCase();
  if(!q) return [];
  const filled = new Set(((sk && sk.actions) || []).filter(r => r.slot != null).map(r => r.slot));
  return (k.slotNames || []).filter(s => filled.has(s.slot) && s.label !== 'default'
                                         && s.label.toLowerCase().includes(q)).map(s => s.slot);
}
function v3AnimKitGroup(v){
  v3.anim.kit.group = v;
  const b = document.getElementById('v3akitgroup'), n = v3AnimKitGroupSlots().length;
  if(b){ b.disabled = !n; b.textContent = tt('v3kit.group_clear',{n}); }
}
function v3AnimKitClearGroup(){
  const slots = v3AnimKitGroupSlots();
  v3.anim.kit.group = '';
  v3AnimKitClearMany(slots);
}

function v3AnimKitDrop(i){
  const k = v3.anim.kit;
  k.changes.splice(i, 1); k.plan = null; k.msg = '';
  v3AnimPanel();
}

/* One change played on the model, the bytes the kit would write for it. */
async function v3AnimKitPreview(i){
  const a = v3.anim, k = a.kit, mine = v3;
  const c = i >= 0 ? k.changes[i] : v3AnimKitChange();
  k.busy = true; k.msg = tt('common.reading_2'); k.bad = false; v3AnimPanel();
  let data;
  try{ data = await api.post('/api/model/skeleton/kit_preview', {mod: v3AnimMod(), base: k.target || k.base, change: c,
                                                                  weapons: v3AnimWeapons()}); }
  catch(e){ data = {error: '' + e}; }
  if(v3 !== mine || v3.anim !== a || a.kit !== k) return;
  k.busy = false;
  if(data.error){ k.msg = data.error; k.bad = true; return v3AnimPanel(); }
  k.msg = tt('v3kit.previewing',{action:c.label});
  a.seqOn = false; a.key = ''; a.err = '';
  a.data = data;
  a.bind = v3aBind(data);
  a.travel = v3aTravel(data);
  a.carried = v3aCarried(data);
  a.geo = null; a.t = 0; a.playing = true; a.last = performance.now();
  a.dirty = true;
  v3AnimPanel();
}

function v3AnimKitBody(){
  const k = v3.anim.kit;
  return {mod: v3AnimMod(), base: k.target || k.base, name: k.target || k.name, keep_rebuildable: true,
          extend: !!k.target, entry: k.point ? k.entry || v3.entry : '', entry_skeleton: k.point || '',
          changes: k.changes.map(c => ({slot: c.slot, clear: c.clear, source: c.source || '', skeleton: c.skeleton || '',
                                        source_slot: c.source_slot, bone_map: c.bone_map, still: c.still || [],
                                        impact_frame: c.impact_frame, turn: c.turn}))};
}

async function v3AnimKitPlan(){
  const k = v3.anim.kit;
  k.busy = true; k.msg = tt('v3anim.reading_both_packs'); k.bad = false; v3AnimPanel();
  let r;
  try{ r = await api.post('/api/model/skeleton/kit_plan', v3AnimKitBody()); }
  catch(e){ r = {error: '' + e}; }
  k.busy = false; k.msg = r.error || ''; k.bad = !!r.error; k.plan = r.plan || null;
  v3AnimPanel();
}

async function v3AnimKitApply(more){
  const k = v3.anim.kit;
  if(!confirm((k.target ? tt('v3kit.confirm_add',{name:k.target,mod:v3AnimMod(),n:k.changes.length})
                        : tt('v3kit.confirm',{name:k.name,base:k.base,mod:v3AnimMod(),n:k.changes.length})) + (more || ''))) return;
  k.busy = true; k.msg = tt('common.writing'); v3AnimPanel();
  let w;
  try{ w = await api.post('/api/model/skeleton/kit_apply', v3AnimKitBody()); }
  catch(e){ w = {error: '' + e}; }
  k.busy = false;
  if(w.error){ k.msg = w.error; k.bad = true; return v3AnimPanel(); }
  if(typeof activity === 'function') activity(tt('v3kit.made'), w.summary);
  k.plan = null; k.msg = tt('v3kit.written',{name:w.name}); k.bad = false;
  if(!k.target && w.name && !k.kitNames.includes(w.name)) k.kitNames.push(w.name);
  v3AnimPanel();
  return w;
}


/* --- export and convert (57b) ----------------------------------------------
   The model out of the game's formats: a .glb that Blender opens with its
   skeleton, skin, texture and actions, or an .obj zipped with its texture -
   both of exactly what is on screen, the parts shown and the skin chosen. And
   a converter for a .texture or .dds file from disk, which touches no mod. */

function v3ExportPanel(){
  const host = document.getElementById('v3export');
  if(!host) return;
  // the export is built from an entry and its mod, and a loose mesh or a
  // folder outside a mod has not got both
  if(!v3 || v3.cas || v3.loose || v3IsFolder() || !v3.geo){ host.innerHTML = ''; return; }
  const a = v3.anim, sk = a && a.list ? v3AnimSk() : null;
  const loose = sk ? (sk.actions || []).filter(r => r.rel).length : 0;
  const all = v3.exportAll !== false;
  host.innerHTML = `<div class="k">${tt('common.export')}</div>
    <div class="v3btns">
      <button onclick="v3Export('glb')" title="${ttA('v3anim.gltf_binary_blender_imports_it_with',{loose:loose ? tt('v3anim.the_actions') : tt('v3anim.no_actions_none_are_loose')})}">${tt('v3anim.glb_for_blender')}</button>
      <button onclick="v3Export('obj')" title="${ttA('v3anim.geometry_uvs_and_the_texture_zipped')}">${tt('v3anim.obj_texture')}</button>
      <button onclick="v3ConvertPick()" title="${ttA('v3anim.a_texture_from_disk_to_dds')}">${tt('v3anim.convert_a_file')}</button>
    </div>
    ${v3.geo.skinned ? `<label class="count"><input type="checkbox" ${all ? 'checked' : ''}
      onchange="v3.exportAll = this.checked; v3ExportPanel()"> ${loose
        ? ttN('v3anim.with_all_loose_actions_of',loose,{skeleton:esc(sk.skeleton)})
        : tt('v3anim.with_its_actions_none_are_loose')}</label>` : ''}
    <input type="file" id="v3conv" accept=".texture,.dds" style="display:none" onchange="v3Convert(this)">`;
}

function v3Export(fmt){
  if(!v3 || !v3.geo) return;
  const q = new URLSearchParams({mod: v3.mod, entry: v3.entry, lod: v3.lod, skin: v3.skin, fmt,
                                 groups: v3Visible().join(','), hd: v3HdOn() ? '1' : '0'});
  const a = v3.anim;
  if(fmt === 'glb' && a){
    // the export's own list: the entry's body skeletons, once each, in order
    const bodies = [];
    ((a.list && a.list.sets) || []).forEach(x => [x.primary, x.secondary].forEach(n => {
      if(n && !bodies.includes(n)) bodies.push(n);
    }));
    q.set('skel', Math.max(0, bodies.indexOf(a.skel)));
    q.set('actions', v3.exportAll !== false ? '*' : ((v3AnimRow(a.key) || {}).action || ''));
  }
  const link = document.createElement('a');
  link.href = '/api/model/export?' + q.toString();
  link.download = '';
  document.body.appendChild(link); link.click(); link.remove();
  toast(fmt === 'glb' ? tt('v3anim.building_the_glb') : tt('v3anim.building_the_obj_zip'), 2500);
}

function v3ConvertPick(){ const i = document.getElementById('v3conv'); if(i){ i.value = ''; i.click(); } }

async function v3Convert(input){
  const f = input.files && input.files[0];
  if(!f) return;
  const to = /\.dds$/i.test(f.name) ? 'texture' : 'dds';
  const buf = new Uint8Array(await f.arrayBuffer());
  let bin = '';
  for(let i = 0; i < buf.length; i += 32768) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 32768));
  let r;
  try{ r = await api.post('/api/convert/texture', {to, data: btoa(bin)}); }
  catch(e){ r = {error: '' + e}; }
  if(r.error){ toast('✗ ' + r.error, 6000); return; }
  const raw = atob(r.data), out = new Uint8Array(raw.length);
  for(let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([out]));
  link.download = f.name.replace(/\.(texture|dds)$/i, '') + '.' + to;
  document.body.appendChild(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  toast(tt('v3anim.mb',{name:f.name,download:link.download,bytes:(r.bytes / 1048576).toFixed(1)}), 4000);
}
