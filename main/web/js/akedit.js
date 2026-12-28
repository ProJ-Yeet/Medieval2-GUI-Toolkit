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
   pack (animslot.py) or as a loose file for a mod that plays loose ones. A
   weapon's bones are saved apart, to the weapon's own skeleton.

   A rider sits on his mount while he is posed (v3anim.js draws it and says where
   it carries him: `a.root`), and the mount can be posed the same way. The two are
   clips of their own: akSide puts one aside and takes up the other.

   A bone linked to another for a while, and a weapon hidden for a while, are rows
   of keys of their own, laid over the pose last (akcore.js, akLinksAt). What is on
   the screen has them in it; what is keyed has not (akUnlinked).

   Every change goes through akChange, which keeps the clip as it was for Undo
   and a draft of it in the browser, so a closed window loses nothing.
   ========================================================================= */

let AK = null;
let AK_BACK = '';             // the action the Animations tab goes back to
let AK_LIB = null;            // the kit's rigs and poses, asked for once
let AK_PROJ = null;           // the projects kept, by name
let AK_COPY = null;           // the pose copied, for this action or another one
let AK_CURVES = false;        // the curves shown under the timeline
let AK_OWN = true;            // the action's own keys shown on the timeline, behind those made here
const AK_OWNS = new WeakMap(); // of an action as it was opened: each part's own keys, worked out once
const AK_HOST = 'akV3';
const AK_COL = {R: '#ff7766', L: '#58aaff', W: '#c99cff', x: '#e8505a', y: '#7cc24a', z: '#4f8fe8'};

const akPartName = p => akTrackOf(p) ? (b => akTrackOf(p).kind === 'link' ? tt('ak.row_link', {bone: b}) : tt('ak.row_hide', {bone: b}))(akBoneName(akTrackOf(p).bone)) : (AK.clip && AK.clip.quad && {armR: tt('ak.part_forer'), armL: tt('ak.part_forel'), legR: tt('ak.part_hindr'), legL: tt('ak.part_hindl')}[p]) || ({all: tt('ak.part_all'), body: tt('ak.part_body'), head: tt('ak.part_head'), armR: tt('ak.part_armr'),
  armL: tt('ak.part_arml'), legR: tt('ak.part_legr'), legL: tt('ak.part_legl'), weapon: tt('ak.part_weapon')})[p];
const akEaseName = e => ({smooth: tt('ak.ease_smooth'), linear: tt('ak.ease_linear'), in: tt('ak.ease_in'), out: tt('ak.ease_out'), hold: tt('ak.ease_hold')})[e];
const akCtlName = id => ({hips: tt('ak.ctl_hips'), chest: tt('ak.ctl_chest'), head: tt('ak.part_head'), shoulderR: tt('ak.ctl_shoulderr'), shoulderL: tt('ak.ctl_shoulderl'),
  handR: tt('ak.ctl_handr'), handL: tt('ak.ctl_handl'), elbowR: tt('ak.ctl_elbowr'), elbowL: tt('ak.ctl_elbowl'),
  footR: tt('ak.ctl_footr'), footL: tt('ak.ctl_footl'), kneeR: tt('ak.ctl_kneer'), kneeL: tt('ak.ctl_kneel')})[id] || '';

/* A bone by the name people know it by, with the skeleton's own; 0 is the ground. */
function akBoneName(i, both){
  const c = AK.clip, raw = c.bones[i].name, part = akLimbOf(c, i);
  if(!i) return tt('ak.ground');
  const known = c.bones[i].weapon ? tt('ak.part_weapon') : c.quad ? '' : i === c.hub ? tt('ak.ctl_hips') : /^bone_head$/i.test(raw) ? tt('ak.part_head') : part ? akCtlName((part.startsWith('arm') ? 'hand' : 'foot') + part[3]) : '';
  return !known ? raw : both || c.bones[i].weapon && c.bones.filter(b => b.weapon).length > 1 ? `${known} · ${raw}` : known;
}

/* --- opening and closing ------------------------------------------------------ */

function akOpenEditor(tab){
  const a = v3 && v3.host === AT_HOST && v3.anim, row = a && v3AnimRow(a.key);
  if(!row) return toast(tt('ak.pick_first'));
  if(!a.edit) return toast(tt('v3anim.played_from_vanillas_pack_this_mod'), 6000);
  AK = Object.assign({mod: v3.mod, entry: v3.entry, home: {skel: a.skel, key: a.key}, side: 'rider', sides: {}, mount: a.mount ? {on: a.mount.on, pick: a.mount.pick} : null, more: {},
        f: 0, mode: 'ik', tab: tab || 'keys', kits: {}, kit: null, find: '', show: 'has', fold: {}, showSlot: true, asked: 0, hover: '', held: null, keep: true, msg: '', bad: false, busy: false, cat: '', scope: 'whole', slots: null, view: null},
    akFresh(a.skel, v3AnimSk(), row, v3AnimPackable(row)));
  const layer = document.createElement('div');
  layer.id = 'akLayer'; layer.className = 'ak' + (AK.tab === 'swap' ? ' swap' : '');
  layer.innerHTML = `<div class="aktop" id="akTop"></div>
    <div class="akmid"><aside class="akslots" id="akSlots">${AK_SLOTS_HTML()}</aside><div class="akstage" id="akStage"><div id="${AK_HOST}" class="akv3"></div><canvas id="akOver"></canvas><div class="akhint" id="akHint"></div></div>
      <aside class="akside" id="akSide"></aside></div>
    <div class="aktime" id="akTime"></div>`;
  document.body.appendChild(layer);
  akWire(layer);
  akTopPaint();
  v3Unmount();                        // the tab's viewer: its canvas has the same id
  v3Mount(AK_HOST, AK.mod, AK.entry);
}

/* What one skeleton's action being posed starts with. akSide keeps these by name. */
function akFresh(skel, sk, row, packable){
  const stem = (packable ? (row.path || 'action').replace(/^.*[\\/]/, '') : row.rel || '').replace(/\.cas$/i, '') + '_edited';
  return {skel, sk, row, key: v3AnimKey(row), rel: row.rel || '', packable, name: packable ? stem : stem + '.cas', into: '', empty: null, clip: null, pose: null, srcs: [], first: '', undo: [], redo: [],
          sel: '', selKey: null, whole: false, posed: '', near: 0, crop: false, goes: false, joins: '', weps: [], reach: {}, hasPos: new Set()};
}
/* The clip of an action as it was read, with last time's keys back on it. */
function akBegin(data){
  AK.weps = (data.weapons || []).filter(w => (w.bones || []).length);
  const arms = akArms(data);
  AK.reach = arms.at;
  AK.hasPos = new Set(data.bones.filter(b => (b.pos || []).length).map(b => b.name));
  AK.clip = akOpen(data, arms.locked, arms.weapon);
  AK.srcs = [AK.clip.src];
  AK.first = akSnap();
  akDefaults();
  AK.first = akSnap();
  akDraftBack();
}
/* The weapons' bones: those the model hangs something on can be posed, in a mod
   that plays its packs, and are taken hold of at the middle of what hangs there. */
function akArms(data){
  const g = v3.geo, names = AK.weps.flatMap(w => w.bones), out = {weapon: [], locked: [], at: {}}, bind = v3aBind(data);
  for(const name of names){
    const low = name.toLowerCase(), j = g && g.weights ? (g.bones || []).findIndex(b => (b || '').toLowerCase() === low) : -1, i = data.bones.findIndex(b => b.name.toLowerCase() === low);
    const sum = [0, 0, 0];
    let n = 0;
    if(j >= 0 && i >= 0) for(let v = 0; v < g.vertices; v++) if(g.joints[v*2] === j && (g.weights[v*2] > 0 || g.weights[v*2+1] <= 0)){ n++; for(let k = 0; k < 3; k++) sum[k] += g.positions[v*3+k]; }
    if(n && AK.packable){ out.weapon.push(name); out.at[low] = akSub(akScl(sum, 1 / n), bind[i]); }
    else out.locked.push(name);
  }
  return out;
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
  akBegin(a.data);
  a.playing = false;
  akBaked();
  akPaint();
  akMountSeen();
  akProjects(); akMenu();
  if(AK.tab === 'swap') akSwapSlot();
}
/* Whether the action is a rider's: his skeleton is in a set for a mount. */
const akRides = () => { const a = v3.anim, s = ((a.list || {}).sets || [])[a.set]; return a.carried || !!s && !/^(none)?$/i.test(s.mount || ''); };
/* A cycle loops, and a man on foot keeps his feet where they are. */
function akDefaults(){
  const c = AK.clip;
  akLoop(c, akCloses(c));
  const walks = AK.side === 'mount' || !akRides();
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
  if(k.wrote) atLoad();
  AK_BACK = k.home.key; a.want = k.home.skel; a.skel = k.home.skel; a.entry = k.entry;
  if(state.mode === 'animtab') renderAnimTab();
}
function akBackKey(){ const k = AK_BACK; AK_BACK = ''; return k; }

/* --- a rider's mount ------------------------------------------------------------------ */

const AK_SIDE = Object.keys(akFresh('', null, {slot: 0}, true));
/* What the viewer plays of the one being posed. */
const akPlayed = () => AK.side === 'mount' ? v3.anim.mount : v3.anim;
/* The viewer's mount part has changed: read, taken off, or its list just come. A
   rider is put on his mount by himself, once. */
function akMountSeen(){
  const m = AK && AK.clip && v3.anim && v3.anim.mount;
  if(!m) return;
  if(!AK.seated && m.list && (m.list.mounts || []).length){
    AK.seated = true;
    if(AK.mount){ m.pick = AK.mount.pick; if(AK.mount.on || akRides()) return v3AnimMountOn(true); }
  }
  akSidePaint();
}
function akMountOn(on){ if(!on) akSide('rider'); akBesideFrame(0); v3AnimMountOn(on); if(!on) akSeek(AK.f); }
function akMountPick(n){ akSide('rider'); delete AK.sides.mount; v3AnimMountPick(n); }
/* The rider or his mount taken in hand, the other kept as it is. */
function akSide(to){
  const m = v3.anim.mount;
  if(to === AK.side || AK.held || to === 'mount' && !(m && m.data && m.row)) return;
  AK.sides[AK.side] = Object.fromEntries(AK_SIDE.map(k => [k, AK[k]]));
  AK.side = to; AK.ctls = null; AK.marks = []; AK.rings = []; AK.hover = ''; AK.msg = '';
  if(AK.sides[to]) Object.assign(AK, AK.sides[to]);
  else{
    const L = m.x.list, sk = L.skeletons[m.skel.toLowerCase()];
    Object.assign(AK, akFresh(m.skel, sk, m.row, !!(m.row.slot != null && sk.packed && L.packs && L.packs !== 'vanilla' && !L.no_animdb)));
    akBegin(m.data);
  }
  akBaked(); AK.showSlot = true; akPaint();
  AK.beside = null; akBesideFrame(0);
  if(AK.kits[AK.skel]) akKit().then(akSwapPaint); else{ AK.kit = null; akKitPaint(); }
  if(AK.tab === 'swap') akSwapSlot();
}
function akMountHtml(){
  const m = v3.anim.mount, rows = (m && m.list && m.list.mounts) || [];
  if(!rows.length) return '';
  const said = m.err || m.note || (m.state === 'loading' ? tt('v3anim.reading_the_mount') : m.on && m.data && !m.same ? tt('ak.mount_other', {action: m.row.action}) : '');
  const seg = (side, label, off) => `<button class="${AK.side === side ? 'on' : ''}" onclick="akSide('${side}')" ${off ? 'disabled' : ''} title="${ttA('ak.side_title')}">${label}</button>`;
  return `<section><h4>${tt('common.mount')}</h4><div class="akticks"><label><input type="checkbox" ${m.on ? 'checked' : ''} onchange="akMountOn(this.checked)"> ${tt('v3anim.on_his_mount')}</label></div>
    ${m.on ? `<select onchange="akMountPick(this.value)">${rows.map((r, n) => `<option value="${n}" ${n === m.pick ? 'selected' : ''}>${esc(r.type)} · ${esc(r.entry)}</option>`).join('')}</select>
      <div class="akseg">${seg('rider', tt('ak.side_rider'))}${seg('mount', tt('ak.side_mount'), !m.data)}</div>` : ''}${said ? `<div class="count">${esc(said)}</div>` : ''}</section>`;
}

/* --- the clip as it was: undo, and the draft --------------------------------------- */

function akSnap(){
  const c = AK.clip;
  return JSON.stringify({n: c.n, map: c.map, mode: c.mode, one: c.one, start: c.start, keys: c.keys, loop: c.loop, travel: c.travel, hold: c.hold, grip: c.grip, hit: c.hit, cues: c.cues, src: AK.srcs.indexOf(c.src)},
    (k, v) => typeof v === 'number' ? Math.round(v * 1e7) / 1e7 : v);
}
function akRestore(text){
  const s = JSON.parse(text), c = AK.clip;
  c.src = AK.srcs[s.src] || AK.srcs[0]; delete s.src;
  c.hit = c.one = c.cues = c.grip = undefined;
  Object.assign(c, s);
  c.keys.weapon = c.keys.weapon || [];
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
const akDraftKey = key => ['ak', AK.mod, AK.skel, key || (AK.empty != null ? 'e' + AK.empty : AK.key)].join('|');
const akSrcTag = () => [AK.row.path || AK.rel, AK.srcs[0].length].join('|');
function akDraftKeep(now){
  // keys over a motion made here need it as well: the whole project
  keptSet(akDraftKey(), now === AK.first ? null
    : JSON.stringify(Object.assign({of: akSrcTag(), name: AK.name}, AK.srcs.indexOf(AK.clip.src) ? {file: akProject()} : {clip: now})));
}
/* The keys left unsaved for this action, if it is still the same one. New
   poses do not need it to be: they are whole. */
function akDraftBack(){
  const d = JSON.parse(keptGet(akDraftKey()) || 'null');
  if(d && d.file){
    if(akTakeProject(d.file)){ AK.msg = tt('ak.draft_back'); AK.bad = false; if(d.name) AK.name = d.name; }
    return;
  }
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

/* --- projects: the keys kept as a file ------------------------------------------------- */

/* Everything the clip is made of, for this action or another one. */
function akProject(){
  const c = AK.clip, clip = JSON.parse(akSnap());
  delete clip.src;
  return {kind: 'm2-keyframes', v: 1, name: AK.name, mod: AK.mod, skeleton: AK.skel, action: AK.row.action, of: akSrcTag(), bones: c.bones.map(b => b.name), src: akSqueeze(c.src), from: c.src.from || null, clip};
}
/* A project's keys put on the clip here; false when they do not fit its bones. */
function akTakeProject(file){
  const c = AK.clip, mine = !!file && file.of === akSrcTag() && file.skeleton === AK.skel && file.action === AK.row.action, got = akProjectOn(c, file, mine), last = AK.srcs[0].length - 1;
  if(!got) return false;
  // which frame of this action each is made from, for its hit and sounds: known, or as far through
  if(!mine) got.src.from = got.src.map((_, i) => i * last / Math.max(1, got.src.length - 1));
  else if(Array.isArray(file.from) && file.from.length === got.src.length && file.from.every(Number.isFinite)) got.src.from = file.from;
  const cues = file.clip.cues;
  got.state.cues = mine && Array.isArray(cues) && cues.every(x => x && akCueOf(x) && Number.isInteger(x.at)) ? cues : undefined;
  AK.srcs.push(got.src);
  AK.undo.push(akSnap()); AK.redo = [];
  c.src = got.src;
  Object.assign(c, got.state);
  AK.f = Math.min(AK.f, c.n - 1); AK.selKey = null; AK.posed = ''; AK.whole = c.mode === 'free';
  return true;
}
function akProjectOpen(file){
  if(v3.anim.playing) akPlay();
  if(akTakeProject(file)){
    if(typeof file.name === 'string' && AK.packable && /^[\w.\- ]{1,80}$/.test(file.name)) AK.name = file.name;
    AK.msg = file.skeleton === AK.skel ? '' : tt('ak.project_moved', {skeleton: String(file.skeleton || '')}); AK.bad = false;
    akDraftKeep(akSnap());
    akBaked();
  }else{ AK.msg = tt('ak.project_unfit'); AK.bad = true; }
  akPaint();
}
async function akProjects(){
  const mine = AK;
  try{ AK_PROJ = (await api.get('/api/anim/projects')).projects || []; }catch(e){ AK_PROJ = AK_PROJ || []; }
  if(AK === mine) akSidePaint();
}
/* One of the project buttons: what the server says, and the list it gives back. */
async function akProjectAsk(what, body){
  const mine = AK;
  let r;
  try{ r = what ? await api.post(`/api/anim/project/${what}`, body) : await api.get(`/api/anim/project?name=${enc(body.name)}`); }
  catch(e){ r = {error: errText(e)}; }
  if(AK !== mine) return null;
  if(r.projects) AK_PROJ = r.projects;
  AK.msg = r.error || ''; AK.bad = !!r.error;
  if(r.error) akSidePaint();
  return r.error ? null : r;
}
async function akProjectKeep(){
  const name = (AK.proj || AK.name).trim();
  if(AK_PROJ && AK_PROJ.some(p => p.name.toLowerCase() === name.toLowerCase()) && !confirm(tt('ak.project_over', {name}))) return;
  const r = await akProjectAsk('save', {name, project: akProject()});
  if(r){ AK.proj = r.name; AK.msg = tt('ak.project_kept', {name: r.name}); akSidePaint(); }
}
async function akProjectLoad(name){ const r = await akProjectAsk('', {name}); if(r){ AK.proj = name; akProjectOpen(r.project); } }
async function akProjectDrop(name){ if(confirm(tt('ak.project_drop', {name})) && await akProjectAsk('delete', {name})) akSidePaint(); }
function akProjectOut(){
  const url = URL.createObjectURL(new Blob([JSON.stringify(akProject())], {type: 'application/json'})), a = document.createElement('a');
  a.href = url; a.download = (AK.proj || AK.name).replace(/^.*[\\/]/, '').replace(/\.cas$/i, '') + '.anim.json'; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function akProjectIn(input){
  const mine = AK, f = input.files[0];
  let file = null;
  try{ file = JSON.parse(await f.text()); }catch(e){}
  if(AK === mine) akProjectOpen(file);
}
/* A part of the panel that opens and stays open over its repaints. */
const akMore = (id, title, body) => `<section><details ${AK.more[id] ? 'open' : ''} ontoggle="AK.more['${id}'] = this.open"><summary>${title}</summary><div class="akmore">${body}</div></details></section>`;
function akProjectsHtml(){
  return akMore('projects', tt('ak.projects'), `<div class="count">${tt('ak.projects_note')}</div>
    <div class="akline"><input type="text" value="${esc(AK.proj || AK.name)}" spellcheck="false" aria-label="${ttA('ak.project_name')}" onchange="AK.proj = this.value"><button onclick="akProjectKeep()">${tt('ak.project_keep')}</button></div>
    ${(AK_PROJ || []).map((p, i) => `<div class="akproj"><button onclick="akProjectLoad(AK_PROJ[${i}].name)" title="${ttA('ak.project_open_title')}"><b>${esc(p.name)}</b><span>${esc(p.skeleton)} · ${esc(p.action)} · ${esc(p.when)}</span></button><button onclick="akProjectDrop(AK_PROJ[${i}].name)" title="${ttA('ak.project_drop_title')}">✕</button></div>`).join('')}
    <div class="v3btns"><button onclick="akProjectOut()" title="${ttA('ak.project_out_title')}">${tt('ak.project_out')}</button><label class="akfile">${tt('ak.project_in')}<input type="file" accept=".json" style="display:none" onchange="akProjectIn(this)"></label></div>`);
}

/* --- another action after this one ----------------------------------------------------- */

function akJoinHtml(){
  const rows = ((AK.sk || {}).actions || []).filter(r => r.playable);
  return akMore('join', tt('ak.join'), `<div class="count">${tt('ak.join_note')}</div>
    <select onchange="AK.joins = this.value">${rows.map(r => `<option value="${esc(v3AnimKey(r))}" ${v3AnimKey(r) === (AK.joins || AK.key) ? 'selected' : ''}>${esc(r.action)}${r.frames ? ' · ' + r.frames : ''}</option>`).join('')}</select>
    <div class="akline"><label>${tt('ak.join_blend')} ${akNum(AK.blend != null ? AK.blend : V3A_BLEND, 'AK.blend = Math.max(0, Math.min(5, +this.value || 0))', .05)}</label><button onclick="akJoinNow()">${tt('ak.join_add')}</button></div>`);
}
async function akJoinNow(){
  const mine = AK, side = AK.side, row = ((AK.sk || {}).actions || []).find(r => v3AnimKey(r) === (AK.joins || AK.key));
  if(!row) return;
  const d = await v3AnimFetch(row, AK.mod, AK.skel, side === 'mount' ? [] : undefined);
  if(AK !== mine || AK.side !== side) return;
  if(d.error){ AK.msg = d.error; AK.bad = true; return akSidePaint(); }
  if(v3.anim.playing) akPlay();
  const c = AK.clip, low = b => (b.name || '').toLowerCase(), at = c.bones.map(b => d.bones.findIndex(x => low(x) === low(b)));
  const more = akFramesOf(d).map(p => at.map((j, i) => j >= 0 ? p[j] : c.src[0][i]));
  d.bones.forEach(b => { if((b.pos || []).length) AK.hasPos.add(b.name); });
  let start = 0;
  akChange(() => {
    const had = akHits(), cues = akCues(), from = akFrom(c), last = c.n - 1;
    start = akJoin(c, more, (AK.blend != null ? AK.blend : V3A_BLEND) * AK_FPS);
    c.src.from = c.src.map((_, f) => f <= last ? from[f] : from[last] + f - last);
    AK.srcs.push(c.src);
    if(!AK.packable) return;
    c.cues = [...cues, ...(row.events || []).map((e, i) => ({slot: row.slot, i, at: Math.min(c.n - 1, start + e.start)}))];
    if(!had && akStrikes(row)) c.hit = Math.min(c.n - 1, start + row.impact_frame);
  });
  AK.selKey = null; AK.posed = ''; AK.whole = false;
  akSeek(start); akPaint();
}

/* --- into the viewer ------------------------------------------------------------------ */

/* The clip's frames into what the viewer plays. */
function akBaked(){
  const a = v3 && v3.anim && akPlayed(), c = AK.clip;
  if(!a || !c) return;
  a.data = akBake(c);
  a.data.weapons = [];
  const p = a.data.bones[c.hub].pos, z = p[c.n - 1];
  a.travel = c.loop ? [z[0] - p[0][0], z[2] - p[0][2]] : [0, 0];
  AK.goes = !c.loop && p.some(x => Math.hypot(x[0] - p[0][0], x[2] - p[0][2]) > .4);
  akSeek(AK.f);
}
const akGoing = () => AK.goes || !!v3.anim.root && Object.entries(AK.sides).some(([k, s]) => k !== AK.side && s.goes);
/* viewer3d.js draws next: a man who runs through his action is kept in the
   picture, the view going with his hips; not while a handle is held, nor by what
   letting it go changed. */
function akFollow(){
  let at = AK && AK.clip && v3.anim.bonePts[v3.anim.data.bones.findIndex(b => b.parent === 0)];
  const was = AK && AK.eye;
  if(!at) return;
  if(akBesideXs().length && AK.beside.at) at = akScl(akAdd(at, akAdd(AK.beside.at, [AK.gap[0], 0, -AK.gap[2]])), .5);
  if(was && (akGoing() || akBesideXs().length && AK.beside.goes) && !AK.held && !AK.still){
    const by = [was[0] - at[0], at[2] - was[2]], had = AK.slid || [0, 0];
    v3.centre[0] += by[0]; v3.centre[2] += by[1]; AK.slid = [had[0] + by[0], had[1] + by[1]];
  }
  AK.eye = [at[0], at[1], at[2]]; AK.still = false;
}
const akBakedAt = f => akPlayed().data.bones.map((b, i) => ({q: b.rot[f].slice(), p: akAdd(b.pos[f], AK.clip.bones[i].pivot)}));
/* The playhead on a frame, and the pose there in hand. */
function akSeek(f){
  const a = v3 && v3.anim, c = AK.clip;
  if(!a || !c) return;
  AK.f = Math.max(0, Math.min(c.n - 1, Math.round(f)));
  if(!a.playing){ a.t = Math.min(AK.f / AK_FPS, (c.n - 1) / AK_FPS - 1e-6); akTogether('a'); }
  AK.pose = akBakedAt(AK.f);
  a.dirty = true;
  akHeadPaint();
}
/* The pose in hand drawn, before it is a key. */
function akShow(){
  const bones = akPlayed().data.bones;
  AK.pose.forEach((b, i) => { bones[i].rot[AK.f] = b.q; bones[i].pos[AK.f] = akSub(b.p, AK.clip.bones[i].pivot); });
  v3.anim.dirty = true;
}
function akPlay(){
  const a = v3 && v3.anim;
  if(!a || !AK.clip) return;
  if(AK.tab === 'swap') return akDuoPlay('a');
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

/* The parts of the body `pose` moved from `was`. */
function akMoved(was, pose = AK.pose){
  const c = AK.clip, out = new Set();
  pose.forEach((b, i) => {
    if(!i || c.bones[i].locked) return;
    if(1 - Math.abs(b.q.reduce((s, v, k) => s + v * was[i].q[k], 0)) > 1e-9 || (i === c.hub || c.bones[i].weapon) && akLen(akSub(b.p, was[i].p)) > 1e-6) out.add(c.parts[i]);
  });
  return [...out];
}
/* The pose in hand kept as a key: of what moved, or the whole body. `ctl`, the
   handle it was done with: a linked bone's own is a key of the link. */
function akKeep(was, ctl){
  const c = AK.clip, f = AK.f, on = ctl && akLinkOn(ctl);
  if(on && on.w === 1 && on.bone === ctl.bone){
    const pose = akShift(akCopy(AK.pose), akHideBy(c, f, AK.pose), -1);
    return akChange(() => akLinkKey(c, on.bone, f, on.to, pose));
  }
  const plain = p => akUnlinked(c, f, p, on ? on.bone : undefined), pose = plain(AK.pose);
  const parts = was ? akMoved(plain(was), pose) : c.keys.weapon.length ? AK_ALL : AK_PARTS;
  if(!parts.length) return akBaked();
  akChange(() => {
    // on its way back it is where it was put from here on
    if(on && on.w < 1 && on.bone === ctl.bone) on.key.over = f - on.key.f;
    akSetKey(c, f, pose, AK.whole ? [...new Set([...AK_PARTS, ...parts])] : parts);
  });
}
/* The link that moves a handle's bone at this frame: its own, or its limb's. */
const akLinkOn = ctl => akLinksAt(AK.clip, AK.f).find(x => x.bone === ctl.bone || (AK.clip.chains[akLimbOf(AK.clip, x.bone)] || []).includes(ctl.bone));

/* --- linked to another bone, and hidden ------------------------------------------------- */

const akPlainPose = () => akShift(akCopy(AK.pose), akHideBy(AK.clip, AK.f, AK.pose), -1);
/* The picked bone linked from this frame on, as it is now; or let go after it. */
function akLinkNow(to){
  const ctl = akCtls().find(x => x.id === AK.sel), pose = akPlainPose();
  if(!ctl || !akTargets(AK.clip, ctl.bone, AK.f).includes(to)) return;
  if(v3.anim.playing) akPlay();
  akChange(c => akLinkKey(c, ctl.bone, AK.f, to, pose));
  akPickRow('link:' + ctl.bone);
}
function akLetNow(){
  const ctl = akCtls().find(x => x.id === AK.sel);
  if(!ctl) return;
  if(v3.anim.playing) akPlay();
  akChange(c => akLinkKey(c, ctl.bone, AK.f, -1, null, 4));
  akPickRow('link:' + ctl.bone);
}
const akSpot = () => AK.clip.loop && AK.f === AK.clip.n - 1 ? 0 : AK.f;
function akPickRow(part){ if(akKeyAt(AK.clip, part, akSpot())){ AK.selKey = {f: akSpot(), part}; akPaint(); } }
/* A weapon hidden from this frame on, or shown again. */
function akHideNow(bone){
  if(v3.anim.playing) akPlay();
  const part = 'hide:' + bone, on = !akHidden(AK.clip, bone, AK.f), f = akSpot();
  akChange(c => {
    const keys = (c.keys[part] || []).filter(k => k.f !== f);
    // showing it on the key that hid it takes that back
    if(on || keys.some(k => k.f < f && k.on)) keys.push({f, e: 'hold', on});
    c.keys[part] = keys.sort((a, b) => a.f - b.f);
    if(!keys.length) delete c.keys[part];
  });
  akPickRow(part);
}
function akLinkHtml(ctl){
  const c = AK.clip;
  if(ctl.mid || !akLinkable(c, ctl.bone)) return AK.mode === 'bones' && AK_LIMBS.some(p => c.chains[p] && c.chains[p].includes(ctl.bone)) ? `<div class="count">${tt('ak.link_end')}</div>` : '';
  const on = akLinksAt(c, AK.f).find(x => x.bone === ctl.bone && x.w === 1), at = akTargets(c, ctl.bone, AK.f).filter(i => !on || i !== on.to);
  if(AK.linkOf !== ctl.bone || !at.includes(AK.linkTo)) AK.linkTo = at.includes(c.hub) ? c.hub : at[0];
  AK.linkOf = ctl.bone;
  return `${on ? `<div class="akline"><span class="aklinked">🔗 ${tt('ak.link_on', {bone: esc(akBoneName(on.to))})}</span><button onclick="akLetNow()" title="${ttA('ak.unlink_title')}">${tt('ak.unlink')}</button></div>` : ''}
    <div class="akline"><select onchange="AK.linkTo = +this.value" aria-label="${ttA('ak.link_to')}">${at.map(i => `<option value="${i}" ${i === AK.linkTo ? 'selected' : ''}>${esc(akBoneName(i, true))}</option>`).join('')}</select>
      <button onclick="akLinkNow(AK.linkTo)" title="${ttA('ak.link_title')}">🔗 ${tt('ak.link')}</button></div>`;
}
const akHideHtml = () => AK.clip.bones.map((b, i, all) => !b.weapon ? '' : `<button onclick="akHideNow(${i})" title="${ttA('ak.hide_title')}">${akHidden(AK.clip, i, AK.f) ? tt('ak.show') : tt('ak.hide')}${all.filter(x => x.weapon).length > 1 ? ' · ' + esc(b.name) : ''}</button>`).join('');

const akKeyParts = k => k.part === 'all' ? akRows(AK.clip) : [k.part];
const akKeysAt = k => akKeyParts(k).map(p => akKeyAt(AK.clip, p, k.f)).filter(Boolean);
function akDelete(){
  const k = AK.selKey && akKeysAt(AK.selKey).length ? AK.selKey : {f: AK.f, part: 'all'};
  if(!akKeysAt(k).length) return;
  AK.selKey = null;
  akChange(c => akDropKey(c, k.f, akKeyParts(k)));
}
function akEase(e){
  if(e === 'own'){
    const part = AK.selKey.part, s = akStretches(AK.clip, part === 'all' ? AK_ALL : [part]).find(s => s.f === AK.selKey.f);
    AK_CURVES = true;
    if(!s) return akPaint();
    e = akHandles(s);
  }
  akChange(() => akKeysAt(AK.selKey).forEach(k => { k.e = Array.isArray(e) ? e.slice() : e; }));
}
/* A pose put on the frame whole: copied, mirrored, the action's own, the kit's. */
function akPut(pose){
  const was = AK.pose;
  AK.pose = pose;
  if(v3.anim.playing) akPlay();
  akKeep(was);
}
const akLegs = c => c.chains.legR ? c.chains.legR.slice(1).reduce((s, i) => s + akLen(c.bones[i].pivot), 0) : 1;
function akCopyPose(){
  const c = AK.clip;
  AK_COPY = {skel: AK.skel, names: c.bones.map(b => b.name.toLowerCase()), quad: !!c.quad, legs: akLegs(c), pose: akCopy(AK.pose)};
  akSidePaint();
}
/* The copied pose on the bones here, found by name; null when there is none, or
   it is of another kind of body. On another skeleton the bones stay as long as
   they are, and the hips go as low as its legs are to these. */
function akCopied(){
  const c = AK.clip, k = AK_COPY, same = k && k.skel === AK.skel;
  if(!k || k.quad !== !!c.quad) return null;
  const at = c.bones.map(b => k.names.indexOf(b.name.toLowerCase()));
  if([c.hub, ...Object.values(c.chains).flat()].some(i => at[i] < 0)) return null;
  const out = AK.pose.map((b, i) => at[i] < 0 ? {q: b.q.slice(), p: b.p.slice()} : {q: k.pose[at[i]].q.slice(), p: (same ? k.pose[at[i]] : b).p.slice()});
  if(!same) out[c.hub].p = akScl(k.pose[at[c.hub]].p, akLegs(c) / k.legs);
  return out;
}
/* A copied pose goes where the man is now, not where he was on the frame it came
   from. `only`: just the part picked, or with Bones on the one bone. */
function akPastePose(mirror, only){
  const c = AK.clip, got = akCopied(), ctl = only && akCtls().find(x => x.id === AK.sel), hub = c.hub;
  if(!got || only && !ctl) return;
  const from = mirror ? akMirror(c, got) : got;
  from[hub].p = [AK.pose[hub].p[0], from[hub].p[1], AK.pose[hub].p[2]];
  akPut(ctl && AK.mode === 'bones' ? AK.pose.map((b, i) => i === ctl.bone ? from[i] : b) : akTake(c, AK.pose, from, ctl ? [c.parts[ctl.bone]] : AK_PARTS));
}
function akSrcPose(){
  const c = AK.clip, sel = akCtls().find(x => x.id === AK.sel);
  akPut(akTake(c, AK.pose, akSrc(c, AK.f), sel ? [c.parts[sel.bone]] : AK_ALL));
}

/* What the motion is made of: 'over', 'poses' or 'blank'. */
function akStart(how, near){
  if(how === 'over' && AK.clip.mode === 'over') return;
  akChange(c => {
    c.one = how === 'blank' || undefined;
    if(how === 'over'){
      c.mode = 'over'; c.start = null; c.src = AK.srcs[0]; c.travel = [0, 0];
      c.n = akOdd(c.src.length); c.map = Array.from({length: c.n}, (_, i) => Math.min(i, c.src.length - 1));
      akNoKeys(c);
      c.hit = c.cues = undefined;
      akDefaults();
    }else if(how === 'blank'){
      // a weapon that is linked or hidden here stays as it is seen
      const off = [...akLinksAt(c, AK.f).map(x => x.bone), ...akHideBy(c, AK.f, AK.pose).map(x => x[0])].some(i => c.bones[i].weapon);
      akBlank(c, AK.pose);
      if(off){ akSetKey(c, 0, AK.pose, ['weapon']); c.keys.weapon = c.keys.weapon.filter(k => !k.f); }
    }
    else{
      // of the motion as it is on the screen, whatever was laid over it
      if(c.mode === 'free' || AK_ALL.some(p => c.keys[p].length)){
        const H = akHolds(c);
        const from = akFrom(c);
        c.src = Object.assign(Array.from({length: c.n}, (_, f) => akPoseAt(c, f, H, true)), {from});      // the links stay links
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
   limbs, so a horse has them too; Bones is every joint. A weapon is in both. */
function akCtls(){
  const c = AK.clip;
  if(AK.ctls && AK.ctls.mode === AK.mode) return AK.ctls;
  let out = [];
  if(AK.mode === 'bones')
    out = c.bones.map((b, i) => ({id: 'b' + i, bone: i, at: W => W[i].p})).filter(x => x.bone && !c.bones[x.bone].locked);
  else{
    c.bones.forEach((b, i) => { if(b.weapon) out.push({id: 'w' + i, bone: i, at: W => akAdd(W[i].p, v3aApply(W[i].m, AK.reach[b.name.toLowerCase()] || [0, 0, 0]))}); });
    out.push({id: 'hips', bone: c.hub, at: W => W[c.hub].p});
    const head = c.bones.findIndex((b, i) => i && c.parts[i] === 'head' && !akFixed(b));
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
const akHeldLimbs = () => AK_LIMBS.filter(p => AK.clip.hold[p] && AK.clip.chains[p] && !(p === 'armL' && akGrips(AK.clip)));
/* With both hands on the weapon the left goes where the weapon went, unless it is
   the left one that was taken hold of; and what is linked goes with its bone. */
function akWith(ctl, from, pose){
  const c = AK.clip, off = akHideBy(c, AK.f, from);
  if(off.length){ from = akShift(akCopy(from), off, -1); akShift(pose, off, -1); }
  if(akGrips(c) && ctl.id !== 'handL' && !(AK.mode === 'bones' && c.parts[ctl.bone] === 'armL')) akRegrip(c, pose, akRel(c, v3aPoseOf(c.bones, from)));
  return akHidePose(c, AK.f, akLinkPose(c, AK.f, pose, ctl.bone));
}
/* Turn a few bones in a row by equal shares of the world turn `d`. */
function akBendAll(pose, spine, d){
  const c = AK.clip, share = v3aSlerp([0, 0, 0, 1], d, 1 / spine.length);
  spine.forEach(i => akTurnBone(c.bones, pose, i, share));
}
/* The pose with the handle pulled from where it was to `to`. */
function akPull(ctl, from, to){
  const c = AK.clip, pose = akCopy(from), W = v3aPoseOf(c.bones, from), was = ctl.at(W);
  const swing = i => { const o = W[i].p, a = akSub(was, o), b = akSub(to, o); return akLen(a) > 1e-5 && akLen(b) > 1e-5 ? akSwing(akUnit(a), akUnit(b)) : [0, 0, 0, 1]; };
  if(c.bones[ctl.bone].weapon){        // it slides in the hand
    pose[ctl.bone].p = akAdd(pose[ctl.bone].p, v3aApply(akT(W[c.bones[ctl.bone].parent].m), akSub(to, was)));
    return akWith(ctl, from, pose);
  }
  if(ctl.chain && !ctl.mid) return akWith(ctl, from, akReach(c.bones, pose, ctl.chain, to));
  if(ctl.mid) return akWith(ctl, from, akReach(c.bones, pose, ctl.chain, W[ctl.chain[2]].p, null, to));
  return akWith(ctl, from, akKeeping(c.bones, pose, c.chains, akHeldLimbs(), p => {
    const par = c.bones[ctl.bone].parent;
    if(ctl.bone === c.hub) p[c.hub].p = akAdd(p[c.hub].p, akSub(to, was));
    else if(ctl.spine) akBendAll(p, ctl.spine, swing(ctl.spine[0]));
    else if(AK.mode === 'ik') akTurnBone(c.bones, p, ctl.bone, swing(ctl.bone));
    // a joint goes round the one above it
    else if(par > 0) akTurnBone(c.bones, p, par, swing(par));
  }));
}
/* The pose with the handle's bone turned by the world turn `d`. */
function akSpin(ctl, from, d){
  const c = AK.clip, pose = akCopy(from);
  return akWith(ctl, from, akKeeping(c.bones, pose, c.chains, akHeldLimbs().filter(p => !c.chains[p].includes(ctl.bone)), p => {
    if(ctl.spine) akBendAll(p, ctl.spine, d); else akTurnBone(c.bones, p, ctl.bone, d);
  }));
}

/* --- the screen and the world ---------------------------------------------------------------- */

const akMulV = (M, v) => [0, 1, 2, 3].map(i => M[i]*v[0] + M[4+i]*v[1] + M[8+i]*v[2] + M[12+i]*v[3]);
/* Where the viewer draws a place in the pose: the man stood on the ground, a rider
   carried by his mount. */
function akDrawn(p){
  const a = v3.anim, R = a.root;
  if(!R) return akAdd(p, a.shift || [0, 0, 0]);
  return AK.side === 'mount' ? akAdd(p, R.lift) : akAdd(akAdd(R.at.p, R.lift), v3aApply(R.at.m, akAdd(p, R.off)));
}
/* A place in the pose on the overlay, in its own pixels, with its depth. */
const akScreen = p => akScreenAt(akDrawn(p));
function akScreenAt(s){
  const V = AK.view;
  const e = akMulV(V.view, [-s[0], s[1], s[2], 1]), c = akMulV(V.proj, e);
  return [(c[0]/c[3] + 1)/2 * V.w, (1 - c[1]/c[3])/2 * V.h, -e[2]];
}
/* `dx, dy` pixels across the screen at a depth, in the pose's axes (the viewer
   draws x turned round). */
function akAcross(dx, dy, depth){
  const V = AK.view, M = V.view, k = 2 * depth / V.proj[5] / V.h, R = AK.side === 'rider' && v3.anim.root;
  const d = [-(M[0]*dx - M[1]*dy) * k, (M[4]*dx - M[5]*dy) * k, (M[8]*dx - M[9]*dy) * k];
  return R ? v3aApply(akT(R.at.m), d) : d;
}
const akRing = (ax, i, n) => { const t = i / n * Math.PI * 2, v = [0, 0, 0]; v[(ax+1)%3] = Math.cos(t); v[(ax+2)%3] = Math.sin(t); return v; };

/* The frames shown faint about this one: the keys beside it, or a few frames off. */
function akGhosts(){
  const c = AK.clip, at = akFrames(c), last = c.n - 1, wrap = c.loop && at.length > 1;
  const was = at.filter(f => f < AK.f).pop(), next = at.find(f => f > AK.f);
  return [was != null ? was : wrap ? at[at.length - 1] : AK.f - 3, next != null ? next : wrap ? at[0] : AK.f + 3]
    .map((f, i) => ({f, col: i ? '#7ee0c0' : '#ff9d7a'})).filter(g => g.f >= 0 && g.f <= last && g.f !== AK.f);
}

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
  if(AK.tab === 'swap'){ akNames(ctx, dpr); AK.marks = []; AK.rings = []; }
  if(a.playing){
    const len = (AK.clip.n - 1) / AK_FPS, f = Math.floor((a.t % len) * AK_FPS + 1e-6);
    if(f !== AK.f) akSeek(f);
    return;                                    // no handles on a moving man
  }
  if(AK.tab === 'swap') return;
  const W = v3aPoseOf(AK.clip.bones, AK.pose), ctls = akCtls();
  AK.marks = ctls.filter(x => !akHidden(AK.clip, x.bone, AK.f)).map(x => ({ctl: x, w: x.at(W), p: akScreen(x.at(W))}));
  const line = (p, q, col, wd) => { ctx.strokeStyle = col; ctx.lineWidth = wd * dpr; ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]); ctx.stroke(); };
  if(AK.ghost) for(const g of akGhosts()){
    // a cycle is shown on the spot: its travel up to that frame is taken out
    const V = v3aPoseOf(AK.clip.bones, akBakedAt(g.f)), tr = akPlayed().travel || [0, 0], k = (AK.f - g.f) / (AK.clip.n - 1), at = i => akScreen([V[i].p[0] + tr[0] * k, V[i].p[1], V[i].p[2] + tr[1] * k]);
    ctx.globalAlpha = .5;
    AK.clip.bones.forEach((b, i) => { if(b.parent > 0 && !akFixed(b)) line(at(b.parent), at(i), g.col, 3); });
  }
  ctx.globalAlpha = .7;
  if(AK.mode === 'bones') AK.clip.bones.forEach((b, i) => { if(b.parent > 0 && !b.locked) line(akScreen(W[b.parent].p), akScreen(W[i].p), '#f2c26b', 1.2); });
  else for(const p of AK_LIMBS){
    const ch = AK.clip.chains[p];
    if(ch) for(const [i, j] of [[0, 1], [1, 2]]) line(akScreen(W[ch[i]].p), akScreen(W[ch[j]].p), AK_COL[p[3]], 1.2);
  }
  ctx.globalAlpha = 1;
  for(const m of AK.marks){
    const on = m.ctl.id === AK.sel, hot = on || m.ctl.id === AK.hover, part = AK.clip.parts[m.ctl.bone], side = part === 'weapon' ? 'W' : /^(arm|leg)/.test(part) ? part[3] : '', r = (AK.mode === 'bones' ? 4 : m.ctl.mid ? 5 : 7) * dpr * (hot ? 1.3 : 1);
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
  const c = m.ctl.bone === AK.clip.hub || m.ctl.spine || AK.mode === 'bones' || m.ctl.chain || AK.clip.bones[m.ctl.bone].weapon ? W[m.ctl.bone].p : m.w;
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
      if(h.moved) akKeep(h.from, h.ctl); else akSidePaint();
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
  const act = ctrl ? {z: () => akUndo(e.shiftKey), y: () => akUndo(true), c: akCopyPose, v: () => akPastePose(e.shiftKey)}[k]
    : {' ': akPlay, arrowleft: () => akStep(-1), arrowright: () => akStep(1), home: () => akStep(-AK.f), end: () => akStep(AK.clip.n - 1 - AK.f),
       ',': () => akHop(-1), '.': () => akHop(1), k: () => akKeep(), delete: akDelete, b: () => akMode(AK.mode === 'ik' ? 'bones' : 'ik'), escape: () => { if(AK.held) akLetGo(); else{ AK.sel = ''; akSidePaint(); } }}[k];
  if(!act || AK.held && k !== 'escape' || AK.tab === 'swap' && (ctrl || /^[kb]$|^delete$/.test(k))) return;
  e.preventDefault(); e.stopImmediatePropagation();
  act();
}

/* --- painting --------------------------------------------------------------------------------- */

function akPaint(){ akTopPaint(); akSidePaint(); akTimePaint(); akSlotsPaint(); akKitPaint(); }
function akTopPaint(){
  const el = document.getElementById('akTop');
  if(!el) return;
  const c = AK.clip, dis = x => x ? '' : 'disabled';
  el.innerHTML = `<b>${tt('ak.title')}</b><span class="count">${esc(AK.mod)} · ${esc(AK.skel)} · ${esc(akHere())}</span><span class="akgap"></span>
    <button onclick="akUndo(false)" ${dis(AK.undo.length)} title="Ctrl+Z">${tt('ak.undo')}</button><button onclick="akUndo(true)" ${dis(AK.redo.length)} title="Ctrl+Y">${tt('ak.redo')}</button>
    <button onclick="akClose()">${tt('common.close')}</button>`;
}
/* A handle by name: a horse's by the leg it is on. */
const akName = ctl => AK.clip.bones[ctl.bone].weapon ? `${tt('ak.part_weapon')} · ${AK.clip.bones[ctl.bone].name}` : AK.mode === 'bones' ? AK.clip.bones[ctl.bone].name : AK.clip.quad && ctl.part ? akPartName(ctl.part) : akCtlName(ctl.id);
function akHintPaint(){
  const el = document.getElementById('akHint');
  if(!el || !AK.clip) return;
  if(AK.tab === 'swap'){ el.textContent = tt('ak.hint_look'); return; }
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
  const tabs = `<div class="akseg aktabs">${seg(AK.tab === 'keys', "akTab('keys')", tt('ak.tab_keys'), ttA('ak.open_title'))}${seg(AK.tab === 'swap', "akTab('swap')", tt('ak.tab_swap'), ttA('ak.tab_swap_title'))}</div>`;
  if(AK.tab === 'swap'){
    const was = document.activeElement, typing = was && was.id === 'akSrcFind' && [was.selectionStart, was.selectionEnd], list = document.getElementById('akSource'), top = list && list.scrollTop;
    el.innerHTML = tabs + msg + akMountHtml() + akSwapHtml();
    akSourcePaint(top);
    const box = typing && document.getElementById('akSrcFind');
    if(box){ box.focus(); box.setSelectionRange(...typing); }
    el.scrollTop = at;
    return;
  }
  const tick = (on, call, label, title) => `<label title="${title || ''}"><input type="checkbox" ${on ? 'checked' : ''} onchange="${call}"> ${label}</label>`;
  const ctl = akCtls().find(x => x.id === AK.sel), bone = ctl && ctl.bone;
  const key = AK.selKey && akKeysAt(AK.selKey), row = AK.selKey && akTrackOf(AK.selKey.part), gone = ctl && akHidden(c, bone, AK.f);
  const copied = akCopied();
  const deg = ctl && crToEuler(v3aMat(AK.pose[bone].q)).map(x => x * 180 / Math.PI);
  el.innerHTML = `${tabs}${msg}${akMountHtml()}
    <section><h4>${tt('ak.start')}</h4><div class="akseg">${seg(c.mode === 'over', "akStart('over')", tt('ak.start_over'), ttA('ak.start_over_title'))}${
      seg(c.mode === 'free' && !c.one, "akStart('poses')", tt('ak.start_poses'), ttA('ak.start_poses_title'))}${seg(!!c.one, "akStart('blank')", tt('ak.start_blank'), ttA('ak.start_blank_title'))}</div>
      <div class="count">${c.mode === 'over' ? tt('ak.now_over') : tt('ak.now_free')}</div>
      ${AK.posed && AK.posed === akSnap() ? `<div class="akseg">${[[.18, tt('ak.keys_few')], [.08, tt('ak.keys_some')], [.03, tt('ak.keys_many')]].map(([d, l]) => seg(AK.near === d, `akNear(${d})`, l, ttA('ak.keys_title'))).join('')}</div>` : ''}</section>
    <section><h4>${tt('ak.handles')}</h4><div class="akseg">${seg(AK.mode === 'ik', "akMode('ik')", tt('ak.handles_ik'), ttA('ak.handles_ik_title'))}${seg(AK.mode === 'bones', "akMode('bones')", tt('ak.handles_bones'), ttA('ak.handles_bones_title'))}</div>
      ${AK_LIMBS.some(p => c.chains[p]) ? `<div class="akticks">${tick(c.hold.legR, "akHold('leg', this.checked)", tt('ak.hold_feet'), ttA('ak.hold_title'))}${c.quad ? '' : tick(c.hold.armR, "akHold('arm', this.checked)", tt('ak.hold_hands'), ttA('ak.hold_title'))}${
        !c.quad && c.chains.armR && c.chains.armL ? tick(c.grip, 'akChange(c => akGrip(c, this.checked))', tt('ak.grip'), ttA('ak.grip_title')) : ''}</div>` : ''}
      <div class="akticks">${tick(AK.whole, "akSet('whole', this.checked)", tt('ak.whole'), ttA('ak.whole_title'))}${tick(AK.ghost, "akSet('ghost', this.checked)", tt('ak.ghost'), ttA('ak.ghost_title'))}</div>
      ${AK.packable && AK.weps.length && !c.bones.some(b => b.weapon) ? `<div class="count">${tt('ak.weapon_fixed')}</div>` : ''}
      ${c.bones.some(b => b.weapon) ? `<div class="v3btns">${akHideHtml()}</div>` : ''}
      ${ctl ? `<div class="akbone"><b>${esc(akName(ctl))}</b>
        ${ctl.mid || gone ? '' : `<div class="aknums"><span>${tt('ak.turned')}</span>${deg.map((v, i) => akNum(v, `akTurnTo(${i}, +this.value)`, 1)).join('')}</div>`}
        ${bone === c.hub || c.bones[bone].weapon && !gone ? `<div class="aknums"><span>${tt('ak.place')}</span>${AK.pose[bone].p.map((v, i) => akNum(v, `akPlaceTo(${i}, +this.value)`, .01)).join('')}</div>` : ''}
        ${akLinkHtml(ctl)}</div>` : ''}</section>
    <section><h4>${tt('ak.pose')}</h4><div class="v3btns"><button onclick="akCopyPose()" title="Ctrl+C">${tt('ak.copy')}</button><button onclick="akPastePose(false)" ${copied ? '' : 'disabled'} title="Ctrl+V">${tt('ak.paste')}</button>
      <button onclick="akPastePose(true)" ${copied ? '' : 'disabled'} title="Ctrl+Shift+V">${tt('ak.paste_mirror')}</button><button onclick="akPut(akMirror(AK.clip, AK.pose))" title="${ttA('ak.mirror_title')}">${tt('ak.mirror')}</button>
      <button onclick="akSrcPose()" title="${ttA('ak.src_pose_title')}">${tt('ak.src_pose')}</button></div>
      ${!copied ? '' : ctl && !c.bones[bone].weapon ? `<div class="v3btns"><button onclick="akPastePose(false, true)" title="${ttA('ak.paste_only_title')}">${tt('ak.paste_only', {part: AK.mode === 'bones' ? esc(c.bones[bone].name) : akPartName(c.parts[bone])})}</button></div>`
        : `<div class="count">${tt('ak.paste_pick')}</div>`}${akLibHtml()}</section>
    ${key && key.length ? `<section><h4>${tt('ak.key_at', {part: akPartName(AK.selKey.part), f: AK.selKey.f})}</h4>
      ${row ? `<div class="count">${esc(akRowSays(key[0]))}</div>` : ''}
      ${row && key[0].to < 0 ? `<div class="akline"><label title="${ttA('ak.link_back_title')}">${tt('ak.link_back')} ${akNum(key[0].over, 'akOver(+this.value)', 1)}</label></div>` : row && row.kind === 'hide' ? '' : `<label class="v3f"><span>${tt('ak.ease')}</span><select onchange="akEase(this.value)">${AK_EASES.map(e => `<option value="${e}" ${key[0].e === e ? 'selected' : ''}>${akEaseName(e)}</option>`).join('')}<option value="own" ${Array.isArray(key[0].e) ? 'selected' : ''}>${tt('ak.ease_own')}</option></select></label>`}
      <div class="v3btns"><button onclick="akDelete()">${tt('ak.key_delete')}</button></div></section>` : ''}
    ${akJoinHtml()}${akProjectsHtml()}${akSaveHtml()}`;
  el.scrollTop = at;
}
/* What a key of a link or of hiding does from its frame on. */
const akRowSays = k => 'on' in k ? (k.on ? tt('ak.hidden_from') : tt('ak.shown_from')) : k.to < 0 ? tt('ak.let_go') : tt('ak.link_on', {bone: akBoneName(k.to)});
function akOver(v){ if(isFinite(v)) akChange(() => akKeysAt(AK.selKey).forEach(k => { k.over = Math.max(0, Math.min(200, Math.round(v))); })); }
function akHold(which, on){ akChange(c => { for(const p of c.quad ? AK_LIMBS : [which + 'R', which + 'L']) c.hold[p] = !!on; }); }
/* The picked bone's own angles, typed. */
function akTurnTo(i, v){
  const c = AK.clip, ctl = akCtls().find(x => x.id === AK.sel), was = AK.pose;
  if(!ctl || !isFinite(v)) return;
  const e = crToEuler(v3aMat(was[ctl.bone].q));
  e[i] = v * Math.PI / 180;
  AK.pose = akWith(ctl, was, akKeeping(c.bones, akCopy(was), c.chains, akHeldLimbs().filter(p => !c.chains[p].includes(ctl.bone)), p => { p[ctl.bone].q = akQuat(crEuler(e)); }));
  akKeep(was, ctl);
}
function akPlaceTo(i, v){
  const c = AK.clip, was = AK.pose, ctl = akCtls().find(x => x.id === AK.sel);
  if(!ctl || !isFinite(v)) return;
  AK.pose = akWith(ctl, was, akKeeping(c.bones, akCopy(was), c.chains, akHeldLimbs(), p => { p[ctl.bone].p[i] = v; }));
  akKeep(was, ctl);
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
const akStrikes = r => r.impact_frame > 0 && r.impact_frame !== r.frames >> 1;
const akHits = () => AK.clip.hit != null || akStrikes(AK.row);
const akScaled = f => { const i = akFrom(AK.clip).findIndex(x => x >= f - 1e-3); return i < 0 ? AK.clip.n - 1 : i; };
/* An attack has one even where it was never moved from the middle. */
const akHitShown = () => akHits() || /attack|fire|throw|shoot/i.test(AK.row.action);
const akHitAt = () => AK.clip.hit != null ? AK.clip.hit : akScaled(AK.row.impact_frame);
/* The sounds and effects, each {slot, i, at}: the skeleton's cue i of that slot, at a
   frame. The action's own go with its frames until one is moved by hand. */
const akCues = () => AK.clip.cues || (AK.row.events || []).map((e, i) => ({slot: AK.row.slot, i, at: Math.min(AK.clip.n - 1, akScaled(e.start))}));
const akCueOf = x => (((AK.sk || {}).actions || []).find(r => r.slot === x.slot) || {events: []}).events[x.i];
/* The opened action's own keys in a row, on the frames of the clip made from theirs;
   those cut off with the rest of it are left out. */
function akOwnKeys(part){
  const src = AK.srcs[0], from = akFrom(AK.clip);
  if(!AK_OWNS.has(src)) AK_OWNS.set(src, {});
  const at = AK_OWNS.get(src);
  at[part] = at[part] || akOwnFrames(AK.clip, src, part);
  return [...new Set(at[part].map(f => from.findIndex(x => x >= f - 1e-3)).filter(f => f >= 0))];
}
function akTimePaint(){
  const el = document.getElementById('akTime'), c = AK.clip;
  if(!el || !c) return;
  if(AK.tab === 'swap') return akDuoPaint(el);
  const n = c.n, step = [1, 2, 5, 10, 20, 50, 100].find(s => (n - 1) / s <= 24) || 200, r = AK.row;
  const ticks = Array.from({length: Math.floor((n - 1) / step) + 1}, (_, i) => `<span style="left:${akPct(i * step)}">${i * step}</span>`).join('');
  // a loose file has neither: the game reads them with the pack's slot
  const marks = !AK.packable ? '' : akCues().map((x, i) => { const e = akCueOf(x); return e ? `<i class="akcue" data-mark="${i}" style="left:${akPct(x.at)}" title="${esc(tt('ak.mark_title', {what: `${e.type} ${e.name}`, f: x.at}))}">♪</i>` : ''; }).join('')
    + (akHitShown() ? `<i class="akcue hit" data-mark="hit" style="left:${akPct(akHitAt())}" title="${esc(tt('ak.mark_title', {what: tt('ak.hit'), f: akHitAt()}))}">✹</i>` : '');
  const parts = ['all', ...AK_ALL.filter(p => c.parts.some((x, i) => i && x === p && !c.bones[i].locked))];
  const row = p => {
    const T = akTrackOf(p), K = T ? c.keys[p] : [], at = p === 'all' ? akFrames(c) : c.keys[p].map(k => k.f), on = f => AK.selKey && AK.selKey.f === f && (AK.selKey.part === p || AK.selKey.part === 'all');
    return `<div class="akrow part${p === 'all' ? ' all' : ''}"><span class="aklab${AK_CURVES && akCurvePart() === p ? ' on' : ''}" onclick="akCurveRow('${p}')" title="${T ? esc(akPartName(p)) + ': ' : ''}${ttA('ak.curve_row')}">${esc(akPartName(p))}</span><div class="aklane" data-part="${p}">${
      K.map((k, i) => k.to < 0 || k.on === false ? '' : `<b class="akspan ${T.kind}" style="left:${akPct(k.f)};width:${akPct((i + 1 < K.length ? K[i + 1].f : n - 1) - k.f)}"></b>`).join('')}${
      !AK_OWN || T ? '' : akOwnKeys(p).filter(f => !at.includes(f)).map(f => `<i class="akown" data-own="${f}" style="left:${akPct(f)}" title="${ttA('ak.own_key', {f})}"></i>`).join('')}${
      at.map((f, i) => `<i class="akkey${on(f) ? ' on' : ''}${T && (K[i].to < 0 || K[i].on === false) ? ' off' : ''}" data-f="${f}" data-part="${p}" style="left:${akPct(f)}" title="${T ? esc(tt('ak.row_key', {what: akRowSays(K[i]), f})) : ttA('ak.key_title', {f})}"></i>`).join('')}${
      c.loop && at.includes(0) ? `<i class="akkey ghost" style="left:100%"></i>` : ''}</div></div>`;
  };
  el.innerHTML = `<div class="akbar">
      <button onclick="akHop(-1)" title="${ttA('ak.prev_key')}">⏮</button><button class="akplay" onclick="akPlay()">${v3.anim.playing ? tt('v3anim.pause') : tt('v3anim.play')}</button><button onclick="akHop(1)" title="${ttA('ak.next_key')}">⏭</button>
      <button class="primary" onclick="akKeep()" title="${ttA('ak.key_now_title')}">◆ ${tt('ak.key_now')}</button>
      <button class="${AK_CURVES ? 'on' : ''}" onclick="akCurves()" title="${ttA('ak.curves_title')}">∿ ${tt('ak.curves')}</button>
      <button class="${AK_OWN ? 'on' : ''}" onclick="AK_OWN = !AK_OWN; akTimePaint()" title="${ttA('ak.own_keys_title')}">◇ ${tt('ak.own_keys')}</button>
      <span class="count" id="akClock"></span><span class="akgap"></span>
      <label title="${ttA('ak.loop_title')}"><input type="checkbox" ${c.loop ? 'checked' : ''} onchange="akChange(c => akLoop(c, this.checked))"> ${tt('ak.loop')}</label>
      ${c.mode === 'free' && c.loop ? `<label title="${ttA('ak.ahead_title')}">${tt('ak.ahead')} ${akNum(c.travel[1], 'akChange(c => { c.travel = [c.travel[0], +this.value || 0]; })', .1)}</label>` : ''}
      ${AK.packable && akHitShown() ? `<label title="${ttA('ak.hit_title')}">${tt('ak.hit')} ${akNum(akHitAt(), 'akChange(c => { c.hit = Math.max(0, Math.min(c.n - 1, +this.value | 0)); })', 1)}</label>` : ''}
      <label>${tt('ak.length')} ${akNum(n - 1, 'akLengthTo(+this.value)', 2)}</label>
      <select id="akFit" title="${ttA('ak.length_title')}" onchange="AK.crop = this.value === 'crop'"><option value="fit">${tt('ak.length_fit')}</option><option value="crop" ${AK.crop ? 'selected' : ''}>${tt('ak.length_crop')}</option></select>
      <select onchange="v3AnimSpeed(this.value)" title="${ttA('v3anim.playback_speed')}">${[0.25, 0.5, 1, 2].map(s => `<option value="${s}" ${s === v3.anim.speed ? 'selected' : ''}>${s}×</option>`).join('')}</select>
    </div>
    <div class="akrows"><div class="akrow ruler"><span class="aklab">${tt('ak.frame')}</span><div class="aklane">${ticks}</div></div>${marks ? `<div class="akrow"><span class="aklab">${tt('ak.marks')}</span><div class="aklane">${marks}</div></div>` : ''}${[...parts, ...akTracks(c)].map(row).join('')}${
      AK_CURVES ? `<div class="akrow akcurverow"><span class="aklab">∿ ${esc(akPartName(akCurvePart()))}</span><div class="aklane akcurve" id="akCurve" data-curve="1">${akCurveHtml()}</div></div>` : ''}
      <div class="akheadbox"><div class="akhead" id="akHead"></div></div></div>`;
  akHeadPaint();
}
/* --- the curves: how fast it goes from each key to the next ------------------------------------------- */

/* Under the timeline, on its frames: the picked row's stretches, each from the
   bottom line (its key) to the top one (the next). A dot is a frame, so dots far
   apart are a fast part. The stretch picked, or the one the playhead is in, has a
   handle at each end; pulled, the stretch has a curve of its own. */
const AK_TOP = 1.35, AK_TALL = 1.7;               // what is shown: from .35 under the one line to .35 over the other
const akCurvePart = () => { const p = AK.selKey ? AK.selKey.part : AK.curvePart || 'all'; return p !== 'all' && !/^hide/.test(p) && AK.clip.keys[p] ? p : 'all'; };
const akCurveKeys = (part, f) => (part === 'all' ? AK_ALL : [part]).map(p => akKeyAt(AK.clip, p, f)).filter(Boolean);
function akCurves(){ AK_CURVES = !AK_CURVES; akPaint(); }
function akCurveRow(p){ AK.curvePart = p; AK.selKey = null; AK_CURVES = true; akPaint(); }
function akCurveHtml(){
  const c = AK.clip, part = akCurvePart(), S = akStretches(c, part === 'all' ? AK_ALL : [part]);
  if(!S.length) return `<div class="count akcurvenone">${tt('ak.curve_none')}</div>`;
  const X = f => f / (c.n - 1) * 1000, Y = v => (AK_TOP - v) / AK_TALL * 100, r = v => v.toFixed(2);
  const on = S.find(s => AK.selKey ? s.f === AK.selKey.f : AK.f >= s.f && AK.f < s.to);
  let line = '', dots = '', hot = '', arms = '', grabs = '';
  for(const s of S){
    const w = s.to - s.f, own = s.e !== 'smooth' && s.e !== 'hold', N = own ? Math.max(24, w) : w;
    const at = i => own ? akEaseAt(s.e, i / N) : s.at[i];
    const d = Array.from({length: N + 1}, (_, i) => s.e === 'hold' && i === N ? `L${r(X(s.to))} ${r(Y(0))}L${r(X(s.to))} ${r(Y(1))}` : `${i ? 'L' : 'M'}${r(X(s.f + i / N * w))} ${r(Y(at(i)))}`).join('');
    if(s === on) hot = d; else line += d;
    dots += s.at.map((v, i) => `M${r(X(s.f + i))} ${r(Y(v))}h.01`).join('');
  }
  if(on){
    const H = akHandles(on), x = v => X(on.f + v * (on.to - on.f));
    arms = `M${r(x(0))} ${r(Y(0))}L${r(x(H[0]))} ${r(Y(H[1]))}M${r(x(1))} ${r(Y(1))}L${r(x(H[2]))} ${r(Y(H[3]))}`;
    grabs = [0, 1].map(i => `<i class="akgrab" data-h="${i}" data-f="${on.f}" style="left:${r(x(H[i*2]) / 10)}%;top:${r(Y(H[i*2 + 1]))}%" title="${i ? ttA('ak.curve_in') : ttA('ak.curve_out')}"></i>`).join('');
  }
  return `<svg viewBox="0 0 1000 100" preserveAspectRatio="none"><path class="base" d="M0 ${r(Y(0))}H1000M0 ${r(Y(1))}H1000"/><path d="${line}"/><path class="hot" d="${hot}"/><path class="arm" d="${arms}"/><path class="dots" d="${dots}"/></svg>${grabs}`;
}
function akCurvePaint(){ const el = document.getElementById('akCurve'); if(el) el.innerHTML = akCurveHtml(); }
/* A handle pulled; anywhere else picks the stretch there. It can be playing meanwhile. */
function akCurveDown(e, lane){
  const c = AK.clip, part = akCurvePart(), box = lane.getBoundingClientRect(), at = x => (x.clientX - box.left) / box.width * (c.n - 1), h = e.target.closest('.akgrab');
  e.preventDefault();
  const s = akStretches(c, part === 'all' ? AK_ALL : [part]).find(s => h ? s.f === +h.dataset.f : at(e) >= s.f && at(e) <= s.to);
  if(!s) return;
  AK.selKey = {f: s.f, part};
  if(!h){ if(!v3.anim.playing) akSeek(at(e)); return akPaint(); }
  const i = +h.dataset.h, keys = akCurveKeys(part, s.f), was = keys.map(k => k.e), H = akHandles(s).slice();
  let moved = false;
  const move = x => {
    moved = true;
    H[i*2] = Math.max(0, Math.min(1, (at(x) - s.f) / (s.to - s.f)));
    H[i*2 + 1] = Math.max(AK_TOP - AK_TALL, Math.min(AK_TOP, AK_TOP - (x.clientY - box.top) / box.height * AK_TALL));
    keys.forEach(k => { k.e = H.slice(); });
    if(c.n <= 240) akBaked();
    akCurvePaint();
  };
  const up = () => {
    window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', up);
    if(!AK) return;
    keys.forEach((k, j) => { k.e = was[j]; });
    if(moved) akChange(() => keys.forEach(k => { k.e = H.slice(); })); else akPaint();
  };
  window.addEventListener('pointermove', move); window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up);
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
    if(c.cues) c.cues = c.cues.map(x => ({...x, at: Math.min(c.n - 1, Math.round(stretch ? x.at * k : x.at))}));
  });
}
/* The timeline: a key, the hit or a sound dragged goes to another frame; anywhere else
   is the playhead. The man is shown at the frame the hit or the sound is over. */
function akTimeDown(e){
  const lane = e.target.closest('.aklane');
  if(!lane || e.button || !AK.clip) return;
  if(lane.dataset.duo) return akDuoDown(e, lane);
  if(lane.dataset.curve) return akCurveDown(e, lane);
  e.preventDefault();
  const box = lane.getBoundingClientRect(), frame = x => Math.max(0, Math.min(AK.clip.n - 1, Math.round((x.clientX - box.left) / box.width * (AK.clip.n - 1))));
  const mark = e.target.closest('.akcue'), dot = e.target.closest('.akkey:not(.ghost)'), own = e.target.closest('.akown'), sel = dot ? {f: +dot.dataset.f, part: dot.dataset.part} : null;
  if(v3.anim.playing) akPlay();
  if(sel) AK.selKey = sel;
  akSeek(sel ? sel.f : own ? +own.dataset.own : frame(e));
  let to = sel && sel.f, put = null;
  const move = x => {
    if(mark){ put = frame(x); mark.style.left = akPct(put); return akSeek(put); }
    if(!sel) return akSeek(frame(x));
    to = frame(x); dot.style.left = akPct(to); akHeadPaint();
  };
  const up = () => {
    window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', up);
    if(!AK) return;
    if(put !== null) akChange(c => {
      if(mark.dataset.mark === 'hit') c.hit = put;
      else c.cues = akCues().map((x, i) => i === +mark.dataset.mark ? {...x, at: put} : x);
    });
    if(sel && to !== sel.f) akChange(c => { AK.selKey = {part: sel.part, f: akMoveKey(c, sel.f, to, akKeyParts(sel))}; AK.f = AK.selKey.f; });
    akPaint();
  };
  window.addEventListener('pointermove', move); window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up);
}

/* --- saving ------------------------------------------------------------------------------------------- */

/* Every frame as animedit._baked takes it. A bone that was never moved from its
   place in the action is not given places now either. */
function akEdits(B = akBake(AK.clip)){
  const c = AK.clip, bones = {}, r = v => v.map(x => Math.round(x * 1e6) / 1e6);
  B.bones.forEach((b, i) => {
    if(!i || akFixed(c.bones[i])) return;
    bones[b.name] = {rot: b.rot.map(r)};
    if(i === c.hub || AK.hasPos.has(b.name) || b.pos.some(p => akLen(p) > 1e-4)) bones[b.name].pos = b.pos.map(r);
  });
  const baked = {frames: c.n, bones, map: akFrom(c).map(x => Math.round(x * 1e3) / 1e3)};
  if(c.hit != null) baked.impact = c.hit;
  if(c.cues) baked.cues = c.cues;
  return {baked};
}
const akMine = () => { const c = AK.clip; return AK_PARTS.some(p => c.keys[p].length) || akTracks(c, 'link').some(p => !c.bones[akTrackOf(p).bone].weapon) || c.n !== akOdd(AK.srcs[0].length) || c.hit != null || !!c.cues || c.src !== AK.srcs[0]; };
/* The weapons' actions to be saved beside the man's, a {skeleton, slot, edits} each:
   those that would not play here what the screen shows. A weapon that has no action
   of its own for the slot plays its default, which is left alone: it gets one. */
function akWeaponEdits(B){
  const c = AK.clip, S = AK.srcs[0], last = S.length - 1, r = v => v.map(x => Math.round(x * 1e6) / 1e6), map = akFrom(c).map(x => Math.round(x * 1e3) / 1e3);
  return AK.weps.map(w => {
    const at = c.bones.map((b, i) => i).filter(i => c.bones[i].weapon && w.bones.some(n => n.toLowerCase() === c.bones[i].name.toLowerCase()));
    const plays = (f, i) => S[f <= last || !last ? Math.min(f, last) : f % last][i];
    const moved = at.some(i => B.bones[i].rot.some((q, f) => akAngle(q, plays(f, i).q) > 2e-3 || akLen(akSub(akAdd(B.bones[i].pos[f], c.bones[i].pivot), plays(f, i).p)) > 2e-4));
    if(!at.length || !moved && !(AK.into !== '' && w.slot === AK.row.slot)) return null;
    return {skeleton: w.skeleton, slot: w.slot, edits: {baked: {frames: c.n, keep: true, map, bones: Object.fromEntries(at.map(i => [c.bones[i].name, {rot: B.bones[i].rot.map(r), pos: B.bones[i].pos.map(r)}]))}}};
  }).filter(Boolean);
}
function akSaveHtml(){
  const ready = akMine() || AK.clip.keys.weapon.length > 0 || akTracks(AK.clip).length > 0;
  const full = new Map(((AK.sk || {}).actions || []).map(a => [a.slot, a.action])), opt = s => `<option value="${s.slot}" ${String(s.slot) === AK.into ? 'selected' : ''}>${esc(s.label)}</option>`;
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
  const mine = AK, pack = AK.packable, B = akBake(AK.clip), into = AK.into === '' ? null : +AK.into, to = into === null ? AK.row.slot : into, jobs = [];
  if(!pack) jobs.push({mod: AK.mod, skeleton: AK.skel, rel: AK.rel, edits: akEdits(B), save_as: AK.name, assign: {skeleton: AK.skel, action: AK.row.action, scope: 'skeleton'}});
  else{
    if(into !== null || akMine()) jobs.push({mod: AK.mod, skeleton: AK.skel, rel: AK.rel, edits: akEdits(B), slot: AK.row.slot, name: AK.name, keep_rebuildable: AK.keep, into});
    for(const w of akWeaponEdits(B)) jobs.push({mod: AK.mod, skeleton: w.skeleton, rel: '', edits: w.edits, slot: w.slot, name: AK.name, keep_rebuildable: AK.keep, into: w.slot === to ? null : to});
  }
  const url = x => `/api/model/anim/${pack ? 'pack' : 'save'}_${x}`, say = (msg, bad) => { if(AK === mine){ AK.msg = msg; AK.bad = !!bad; AK.busy = false; akSidePaint(); const el = document.getElementById('akSide'); if(el) el.scrollTop = 0; } };
  AK.busy = true; AK.msg = tt('common.working'); AK.bad = false; akSidePaint();
  try{
    const plans = [];
    for(const body of jobs){
      const r = await api.post(url('plan'), body);
      if(AK !== mine) return;
      if(r.error || !r.plan || !r.plan.ok) return say(r.error || tt('v3anim.nothing_to_save'), true);
      plans.push(r.plan);
    }
    const p = plans[0];
    if(!p) return say(tt('v3anim.nothing_to_save'), true);
    if(!confirm(pack ? tt('v3anim.save_this_edit_into_s_pack', {mod: AK.mod, v3AnimPackMsg: plans.map(v3AnimPackMsg).join('\n\n')})
      : tt('v3anim.save_confirm', {target: p.target, state: p.overwrites ? tt('v3anim.it_replaces_the_file_of_that') : tt('v3anim.a_new_file'), notes: (p.notes || []).map(n => '  ' + n).join('\n\n')}))) return say('');
    const said = [];
    for(const body of jobs){
      const w = await api.post(url('apply'), body);
      if(w.error) return say([...said, w.error].join(' '), true);
      activity(tt('v3anim.saved_animation'), w.summary || tt('v3anim.target_in_mod', {target: w.target, mod: mine.mod}));
      said.push(pack ? tt('v3anim.saved_as_log_can_undo_it', {new_path: w.new_path}) : tt('v3anim.saved_log_can_undo_it', {target: w.target}));
    }
    say(said.join(' '));
    if(AK === mine && pack) akRelist();
  }catch(e){ say(errText(e), true); }
}
