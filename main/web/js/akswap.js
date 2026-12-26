/* =========================================================================
   The kitbasher in the keyframe editor (Phase 149i): the skeleton's slots on
   the left, and another skeleton's animation put in one of them.

   Every slot of the skeleton in hand is listed; one picked is the action being
   posed. In the Swap tab another skeleton's actions are listed as well, of this
   mod or another: one picked plays beside the man, as the game would play it
   from his slot (kit_preview gives the bytes a write would put there), on the
   same model, on a second mount for a rider. It can go into the slot, or be
   taken into the keyframes and changed first.

   Each of the two has a timeline of its own under him, and they play together or
   apart (akClocks): `v3.anim.t` and `playing` are the man's, `AK.beside.t` and
   `playing` the other's, `AK.both` the time they share.

   The swaps are the Animation panel's kit (v3anim.js, v3AnimKit*; animkit.py):
   one a skeleton, a list of changes written as one job with one Undo, into this
   skeleton itself, a new one or an earlier kit.
   ========================================================================= */

const AK_DEFAULT = 686;       // the man at rest: each skeleton's own
let AK_MENU = null;

const akList = () => AK.side === 'mount' ? v3.anim.mount.x.list : v3.anim.list;
const akCanSwap = () => { const L = akList(); return !!(AK.sk && AK.sk.packed && L.packs && L.packs !== 'vanilla' && !L.no_animdb && !romeMod(AK.mod)); };
/* The slot in hand: the action's, or the empty one being filled. */
const akSlot = () => AK.empty != null ? AK.empty : AK.row.slot;
const akSlotName = s => { const r = ((AK.sk || {}).actions || []).find(x => x.slot === s), n = (AK.slots || (AK.kit || {}).slotNames || []).find(x => x.slot === s); return r ? r.action : n ? n.label : String(s); };
const akHere = () => AK.empty != null ? akSlotName(AK.empty) : AK.row.action;

/* The swaps of the skeleton in hand, asked for once. */
async function akKit(){
  if(!akCanSwap()) return null;
  const mine = AK, skel = AK.skel;
  if(!AK.kits[skel]){
    const read = v3AnimKitOpen(), k = v3.anim.kit;
    k.pointIt = true; k.entry = AK.side === 'mount' ? v3.anim.mount.x.entry : v3.entry;
    AK.kits[skel] = read.then(() => { k.target = skel; return k; });
  }
  const k = await AK.kits[skel];
  if(AK !== mine || AK.skel !== skel) return null;
  AK.kit = v3.anim.kit = k;
  return k;
}

/* --- the slots ------------------------------------------------------------------------- */

const AK_SLOTS_HTML = () => `<input type="search" placeholder="${ttA('ak.slots_find')}" aria-label="${ttA('ak.slots_find')}" oninput="AK.find = this.value; akSlotsPaint()">
  <select onchange="akShowSlots(this.value)" aria-label="${ttA('ak.show_has')}"><option value="has">${tt('ak.show_has')}</option><option value="all">${tt('ak.show_all')}</option><option value="missing">${tt('ak.show_missing')}</option></select>
  <div id="akNeeds"></div><div class="aklist" id="akSlotList"></div><div id="akKitBox"></div>`;

const akRowHtml = (r, on, call, mark, off, cls) => `<button class="akslot${on ? ' on' : ''}${cls ? ' ' + cls : ''}" onclick="${call}" ${off ? 'disabled' : ''} title="${esc([r.action, r.path || r.rel].filter(Boolean).join('\n'))}"><span>${esc(r.action)}</span>${mark || ''}<i>${r.frames ? ((r.frames - 1) / AK_FPS).toFixed(1) + ' s' : ''}</i></button>`;
/* Rows under the names of their families. */
function akFamilies(rows, L, html){
  return (L.families || [{id: 'other', label: tt('v3anim.actions')}]).map(f => {
    const mine = rows.filter(r => (r.family || 'other') === f.id);
    return mine.length ? `<h5>${esc(f.label)}</h5>${mine.map(html).join('')}` : '';
  }).join('');
}
const akFinds = q => { const w = (q || '').trim().toLowerCase(); return r => !w || r.action.toLowerCase().includes(w) || (r.path || r.rel || '').toLowerCase().includes(w); };
/* Every slot there is, named and sorted into the families, asked for once. */
async function akMenu(){
  if(!AK_MENU) try{ AK_MENU = (await api.get('/api/model/slot_names')).slots || []; }catch(e){ return; }
  if(AK && !AK.slots){ AK.slots = AK_MENU; akSlotsPaint(); if(AK.tab === 'keys') akSidePaint(); }
}
/* What the game cannot do without (slotneeds.py): what this skeleton lacks of it, less
   what a swap in the list puts there, and why each it has must stay. */
function akNeeds(){
  const n = (AK.sk || {}).needs || {}, put = new Set(((AK.kit || {}).changes || []).filter(c => !c.clear).map(c => c.slot));
  return {lack: (n.missing || []).filter(m => !put.has(m.slot)), must: n.required || {}};
}
function akShowSlots(v){ AK.show = v; akMenu(); akSlotsPaint(); }
function akFold(id){ AK.fold = AK.fold || {}; AK.fold[id] = !AK.fold[id]; akSlotsPaint(); }
/* The slots by family: the ones filled, those missing that the game needs, and the
   rest of the empty ones when they are asked for. */
function akSlotsPaint(){
  const el = document.getElementById('akSlotList');
  if(!el || !AK || !AK.sk) return;
  const at = el.scrollTop, all = AK.sk.actions || [], hit = akFinds(AK.find), show = AK.show || 'has', full = new Set(all.map(r => r.slot)), {lack, must} = akNeeds(), lacks = new Map(lack.map(m => [m.slot, m]));
  const swaps = new Map(((AK.kit || {}).changes || []).map(c => [c.slot, c])), can = akCanSwap();
  const marks = (slot, key) => (swaps.has(slot) ? `<b title="${ttA('ak.slot_swapped')}">⇄</b>` : '') + (keptGet(akDraftKey(key)) ? `<b title="${ttA('ak.slot_keys')}">◆</b>` : '') + (must[slot] && full.has(slot) ? `<b class="must" title="${ttA('ak.slot_must', {why: must[slot]})}">•</b>` : '');
  const none = can ? (AK.slots || []).filter(s => !full.has(s.slot) && !/^slot \d+$/.test(s.label)).map(s => ({slot: s.slot, action: s.label, family: s.family})) : [];
  const empty = none.concat(lack.filter(m => !none.some(s => s.slot === m.slot))).filter(s => show === 'all' || lacks.has(s.slot) || AK.empty === s.slot);
  const html = (akList().families || [{id: 'other', label: tt('v3anim.actions')}]).map(f => {
    const of = r => (r.family || 'other') === f.id, has = all.filter(of), gone = empty.filter(of), rows = (show === 'missing' ? [] : has).concat(gone).filter(hit), many = none.filter(of).length;
    if(!rows.length) return '';
    const bad = gone.some(r => (lacks.get(r.slot) || {}).level === 'crash'), shut = (AK.fold || {})[f.id] && !AK.find;
    // what is missing first, then as the game counts them
    rows.sort((x, y) => (lacks.has(y.slot) - lacks.has(x.slot)) || (x.slot == null ? 0 : x.slot - y.slot));
    return `<h5><button onclick="akFold('${f.id}')" aria-expanded="${!shut}">${shut ? '▸' : '▾'} ${esc(f.label)}</button><i class="${bad ? 'bad' : ''}">${bad ? '⚠ ' : ''}${has.length}${many ? ` / ${has.length + many}` : ''}</i></h5>${shut ? '' : rows.map(r => {
      const miss = lacks.get(r.slot);
      if(full.has(r.slot) || r.slot == null) return akRowHtml(r, AK.empty == null && v3AnimKey(r) === AK.key, `akGo('${esc(v3AnimKey(r))}')`, marks(r.slot, v3AnimKey(r)), !r.playable);
      return akRowHtml({...r, path: miss ? miss.why : ''}, AK.empty === r.slot, `akGo('', ${r.slot})`, marks(r.slot, 'e' + r.slot) + (miss ? `<b class="${miss.level}">⚠</b>` : ''), !can, miss ? 'lack ' + miss.level : 'none');
    }).join('')}`;
  }).join('');
  el.innerHTML = html || `<div class="count">${show === 'missing' && !AK.find ? tt('ak.needs_none') : tt('v3anim.nothing_matches', {find: esc(AK.find)})}</div>`;
  el.scrollTop = at;
  const say = document.getElementById('akNeeds'), worst = lack.filter(m => m.level === 'crash').length;
  if(say) say.innerHTML = !(AK.sk || {}).needs ? '' : worst ? `<div class="w-bad">⚠ ${ttN('ak.needs_crash', worst)}</div>` : lack.length ? `<div class="w-warn">${ttN('ak.needs_need', lack.length)}</div>` : `<div class="count">✓ ${tt('ak.needs_ok')}</div>`;
  if(AK.showSlot){ AK.showSlot = false; akShowOn(el); }
}
/* A list scrolled to the row picked in it, and nothing round it. */
function akShowOn(el){ const on = el.querySelector('.on'); if(on) el.scrollTop = on.offsetTop - el.clientHeight / 2; }

/* Another slot taken in hand, its keys from last time back on it. An empty one opens
   on the man standing, which is all the game does there, to be saved into the slot. */
async function akGo(key, empty, again){
  if(!AK || !AK.clip && !AK.bad || AK.busy || AK.held) return;      // one that could not be read can be left
  const rows = AK.sk.actions || [], fill = empty != null, row = fill ? rows.find(r => r.slot === 0 && r.playable) || rows.find(r => r.playable) : rows.find(r => v3AnimKey(r) === key);
  if(!row || !row.playable || !again && AK.clip && (fill ? AK.empty === empty : AK.empty == null && key === AK.key)) return;
  const mine = AK, a = v3.anim, plays = a.playing, fresh = {...akFresh(AK.skel, AK.sk, row, AK.packable), empty: fill ? empty : null, into: fill ? String(empty) : ''};
  // the view back where it was before it went along with the last action
  if(AK.slid){ v3.centre[0] -= AK.slid[0]; v3.centre[2] -= AK.slid[1]; AK.slid = null; }
  const clean = () => Object.assign(AK, fresh, {f: 0, ctls: null, marks: [], rings: [], hover: '', msg: '', bad: false, eye: null});
  if(AK.side === 'mount'){
    const d = await v3AnimFetch(row, AK.mod, AK.skel, []);
    if(AK !== mine || AK.side !== 'mount') return;
    if(d.error){ AK.msg = d.error; AK.bad = true; return akSidePaint(); }
    v3AnimMountTake(a.mount, row, d);
    clean(); akBegin(d); akBaked();
  }else{
    clean(); AK.sides = {}; AK.home.key = v3AnimKey(row);
    const asked = AK.going = (AK.going || 0) + 1;
    akSlotsPaint();
    await akReady();
    if(AK !== mine || AK.going !== asked || !AK.clip) return;
  }
  if(plays && !a.playing) akPlay();
  akPaint();
  if(AK.tab === 'swap') akSwapSlot();
}
/* The skeleton's actions read again after a write; `skel` when the model plays another
   one now. */
async function akRelist(skel){
  const mine = AK, a = v3.anim, m = a.mount, mount = AK.side === 'mount', entry = mount ? m.x.entry : v3.animEntry || v3.entry;
  let L;
  try{ L = await api.get(`/api/model/anims?mod=${enc(AK.mod)}&entry=${enc(entry)}`); }catch(e){ return; }
  if(AK !== mine || L.error || !L.skeletons || AK.side !== (mount ? 'mount' : 'rider')) return;
  if(mount) m.x.list = L; else a.list = L;
  if(skel && L.skeletons[skel.toLowerCase()]){
    AK.skel = skel;
    if(mount) m.skel = skel; else a.skel = AK.home.skel = skel;
  }
  AK.sk = L.skeletons[AK.skel.toLowerCase()] || AK.sk;
  AK.wrote = true;
  akSlotsPaint();
}

/* --- the other skeleton's animation, beside -------------------------------------------------- */

function akTab(t){
  AK.tab = t; AK.sel = ''; AK.hover = '';
  document.getElementById('akLayer').classList.toggle('swap', t === 'swap');
  akSidePaint(); akTimePaint();
  if(t === 'swap') akSwapSlot(); else{ AK.asked++; AK.reading = false; AK.beside = null; akBesideFrame(0); v3.anim.dirty = true; }
}
/* The slot in hand is what is swapped: what was picked for it before, else the other
   skeleton's own action of that name. */
async function akSwapSlot(){
  const k = await akKit();
  if(!k) return akSidePaint();
  const d = k.add, slot = akSlot(), had = k.changes.find(c => c.slot === slot && !c.clear);
  d.slot = slot == null ? '' : String(slot); d.clear = false; d.impact = d.turnLo = d.turnHi = ''; d.src = '';
  if(!d.names) await akSwapMod(d.mod || AK.mod);
  if(had){
    const from = had.source || AK.mod;
    if(from !== d.mod) await akSwapMod(from);
    if(had.skeleton !== d.skel) await v3AnimKitAdd('skel', had.skeleton);
    const n = v => v == null ? '' : v;
    Object.assign(d, {src: String(had.source_slot), pairs: {...had.bone_map}, still: (had.still || []).slice(), impact: n(had.impact_frame), turnLo: n((had.turn || [])[0]), turnHi: n((had.turn || [])[1])});
  }else if((d.slots || []).some(r => r.slot === slot)){ d.src = String(slot); akSwapHit(); }
  akBesideLoad();
}
async function akSwapMod(mod){
  const k = AK.kit, d = k.add;
  Object.assign(d, {mod, skel: '', names: null, slots: null, src: '', pairs: {}, still: [], fromBones: []});
  AK.srcFind = ''; k.msg = ''; k.bad = false;
  akSidePaint();
  try{ d.names = (await api.get(`/api/model/skeleton_names?mod=${enc(mod)}`)).names || []; }
  catch(e){ k.msg = errText(e); k.bad = true; d.names = []; }
  if(AK && AK.kit === k){ akSidePaint(); akKitPaint(); }
}
async function akSwapSkel(name){
  const mine = AK, k = AK.kit;
  AK.srcFind = '';
  k.msg = ''; k.bad = false;
  await v3AnimKitAdd('skel', name);
  if(AK !== mine || AK.kit !== k) return;
  if(k.add.src !== '') akSwapHit();
  akBesideLoad();
}
function akSwapPick(slot){ AK.kit.add.src = String(slot); akSwapHit(); akBesideLoad(); }
function akSwapSet(key, v){ v3AnimKitAdd(key, v); if(key === 'impact') akSidePaint(); }
const akSwapRow = () => { const d = (AK.kit || {}).add; return d && (d.slots || []).find(r => String(r.slot) === d.src); };
/* Where the new animation strikes: the blow has to land there and not where the old one
   did. Left out when neither says anything (akStrikes). */
function akHitFor(r, own){ return r && r.impact_frame > 0 && own && own.impact_frame !== r.impact_frame && (akStrikes(r) || akStrikes(own)) ? r.impact_frame : ''; }
function akSwapHit(){ AK.kit.add.impact = akHitFor(akSwapRow(), AK.empty == null && AK.row); }
/* What a write would put in the slot, played beside the man. */
async function akBesideLoad(){
  const mine = AK, k = AK.kit, r = akSwapRow(), asked = AK.asked = (AK.asked || 0) + 1, side = AK.side;
  if(!r || k.add.slot === ''){ AK.beside = null; akBesideFrame(0); v3.anim.dirty = true; akTimePaint(); return akSidePaint(); }
  AK.reading = true; akSidePaint();
  let data;
  try{ data = await api.post('/api/model/skeleton/kit_preview', {mod: AK.mod, base: AK.skel, change: v3AnimKitChange(), weapons: side === 'mount' ? [] : v3AnimWeapons()}); }
  catch(e){ data = {error: errText(e)}; }
  if(AK !== mine || AK.asked !== asked || AK.tab !== 'swap') return;
  AK.reading = false;
  k.msg = data.error || ''; k.bad = !!data.error;
  const hub = data.error ? 0 : Math.max(0, data.bones.findIndex(b => b.parent === 0)), at = data.error ? [] : data.bones[hub].pos || [], travel = data.error ? null : v3aTravel(data);
  // `goes`: it runs through the action, and is not a walk on the spot
  AK.beside = data.error ? null : {side, data, row: r, bind: v3aBind(data), travel, carried: v3aCarried(data), hub, xs: null,
    goes: !travel && at.some(p => Math.hypot(p[0] - at[0][0], p[2] - at[0][2]) > .4)};
  if(!AK.beside) akBesideFrame(0);
  else{
    // together they start as one; apart, only the new one does
    Object.assign(AK.beside, {t: 0, playing: true});
    AK.both = 0;
    if(!AK.apart){ v3.anim.t = 0; v3.anim.playing = true; v3.anim.last = performance.now(); }
  }
  akTimePaint();
  v3.anim.dirty = true;
  akSidePaint(); akKitPaint();
}
/* The second man to the right of the first as the view stands, `wide` and `deep` metres
   clear of him, and the view moved back to look between the two; 0, and it is as it was. */
function akBesideFrame(wide, deep){
  const V = AK.view && AK.view.view, was = AK.gap;
  if(!wide){
    if(was){ v3.centre[0] -= was[0] / 2; v3.centre[2] -= was[2] / 2; v3.dist = AK.far; }
    return AK.gap = null;
  }
  if(!V || was && was.of === wide + deep) return was;
  if(was) akBesideFrame(0);
  const l = Math.hypot(V[0], V[8]) || 1, r = [V[0] / l, 0, V[8] / l], d = Math.abs(r[0]) * wide + Math.abs(r[2]) * deep;
  AK.gap = Object.assign([r[0] * d, 0, r[2] * d], {of: wide + deep});
  AK.far = v3.dist; v3.dist = Math.max(v3.dist, d * 1.6);
  v3.centre[0] += AK.gap[0] / 2; v3.centre[2] += AK.gap[2] / 2;
  return AK.gap;
}
const akBesideXs = () => AK && AK.beside && AK.beside.side === AK.side && AK.beside.xs || [];
/* v3anim.js, at every step: the second man, on a second mount where the first rides. */
function akBesideStep(g, root){
  const b = AK && AK.beside, a = v3.anim, m = a.mount;
  if(!b || b.side !== AK.side || b.side === 'mount' && !root) return;
  const skin = geo => ({geo, pos: new Float32Array(geo.vertices * 3), nrm: geo.normals ? new Float32Array(geo.vertices * 3) : null}), M = root && m.x;
  if(!b.xs || b.geo !== g || b.horse !== M){
    b.geo = g; b.horse = M;
    b.map = v3aBoneMap((b.side === 'mount' ? M.geo : g).bones, b.data).map;
    b.xs = [{...skin(g), shared: true}];
    if(M) b.xs.push(skin(M.geo));
  }
  const [man, horse] = b.xs, size = i => Math.max(...[g, M && M.geo].filter(Boolean).map(x => x.max[i] - x.min[i])), gap = akBesideFrame(Math.max(1.6, size(0)) + .3, Math.max(1.6, size(2)) + .5);
  if(!gap) return;
  if(M) for(const k of ['groups', 'img', 'imgAtt', 'uScale']) horse[k] = M[k];
  b.xs.forEach(x => { x.world = gap; });
  // the new one is the man or his mount; the other of the two does what he does now, by this one's clock
  const mounts = b.side === 'mount' ? b : m, man_ = b.side === 'mount' ? a : b;
  const ahead = x => { const len = (x.data.times || []).slice(-1)[0] || 0, f = len > 0 ? ((b.t % len) + len) % len / len : 0, tr = x.travel || [0, 0]; return [-tr[0] * f, 0, -tr[1] * f]; };
  let pose = v3aPose(man_.data, b.t), shift;
  if(root){
    const at = v3aPose(mounts.data, b.t), lift = akAdd(ahead(mounts), [0, g.min[1], 0]);
    v3aSkin(M.geo, at, mounts.bind, mounts.map, horse.pos, horse.nrm, lift);
    pose = v3aCarry(pose, at[m.hub], root.off, lift); shift = [0, 0, 0];
  }else shift = akAdd(ahead(b), [0, b.carried ? 0 : g.min[1], 0]);
  v3aSkin(g, pose, man_.bind, man_.map, man.pos, man.nrm, shift);
  // the model is drawn with its left and right turned round, `world` is not
  b.at = akAdd(akAdd(pose[b.side === 'mount' ? a.data.bones.findIndex(x => x.parent === 0) : b.hub].p, shift), [-gap[0], 0, gap[2]]);
  b.xs.forEach(v3ExtraUpload);
}
/* --- the two clocks ------------------------------------------------------------------ */

const akDuo = () => AK && AK.tab === 'swap' && AK.beside && AK.beside.side === AK.side ? AK.beside : null;
/* How long each is, and whether it goes round: a walk does, a blow does not. */
const akSpan = side => side === 'a' ? {len: (AK.clip.n - 1) / AK_FPS, loops: !!AK.clip.loop} : {len: (AK.beside.data.times.length - 1) / AK_FPS, loops: !!AK.beside.travel};
const akAtTime = (t, {len, loops}) => loops ? t % len : Math.min(t, len - 1e-6);
/* Where the two are at the time they share. A blow that is over waits for the longer
   one, and both begin again at once; two walks just go on. */
function akShare(){
  const A = akSpan('a'), B = akSpan('b'), both = Math.max(A.len, B.len);
  if(!(A.loops && B.loops) && AK.both >= both) AK.both %= both;
  v3.anim.t = akAtTime(AK.both, A); AK.beside.t = akAtTime(AK.both, B);
}
/* v3AnimStep, `went` seconds on from the last one. */
function akClocks(went){
  const b = akDuo(), a = v3.anim;
  if(!b) return;
  if(AK.apart){ if(b.playing){ b.t += went; a.dirty = true; } }
  else if(a.playing){ AK.both += went; akShare(); }
}
/* One of the two put on a frame by hand: the other goes along when they are together. */
function akTogether(side){
  const b = akDuo();
  if(!b || AK.apart) return;
  AK.both = side === 'a' ? v3.anim.t : b.t;
  if(side === 'a') b.t = akAtTime(AK.both, akSpan('b'));
  else{
    v3.anim.t = akAtTime(AK.both, akSpan('a'));
    AK.f = Math.min(AK.clip.n - 1, Math.floor(v3.anim.t * AK_FPS + 1e-3)); AK.pose = akBakedAt(AK.f);
  }
}
const akDuoFrame = () => { const b = AK.beside, n = b.data.times.length - 1; return Math.min(n, Math.floor(((b.t || 0) % (n / AK_FPS)) * AK_FPS + 1e-3)); };
function akDuoPlay(side){
  const a = v3.anim, b = akDuo(), one = b && AK.apart ? (side === 'a' ? a : b) : a;
  one.playing = !one.playing;
  if(b && !AK.apart) b.playing = a.playing;
  a.last = performance.now(); a.dirty = true;
  if(!a.playing) AK.pose = akBakedAt(AK.f);
  akTimePaint();
}
/* To a frame of the other one's; `step` counts from where he is. */
function akDuoSeek(f, step){
  const b = akDuo(), a = v3.anim;
  if(!b) return;
  const n = b.data.times.length - 1;
  b.playing = false; if(!AK.apart) a.playing = false;
  f = step ? (akDuoFrame() + f + n + 1) % (n + 1) : f;
  b.t = Math.min(Math.max(0, Math.min(n, f)) / AK_FPS, n / AK_FPS - 1e-6);
  akTogether('b');
  a.dirty = true;
  akTimePaint();
}
function akDuoLink(){
  const b = akDuo(), a = v3.anim;
  AK.apart = !AK.apart;
  if(b && !AK.apart){ a.playing = b.playing = a.playing || b.playing; AK.both = a.t % akSpan('a').len; akShare(); a.dirty = true; a.last = performance.now(); }
  akTimePaint();
}
/* The two timelines, each under its own man, and what binds them. */
function akDuoPaint(el){
  const b = akDuo(), r = AK.row, own = AK.empty == null;
  const lane = (side, last, marks) => {
    const step = [1, 2, 5, 10, 20, 50, 100].find(x => last / x <= 11) || 200, pct = f => (f / last * 100).toFixed(3) + '%';
    return `<div class="akrows"><div class="akrow ruler"><div class="aklane" data-duo="${side}">${Array.from({length: Math.floor(last / step) + 1}, (_, i) => `<span style="left:${pct(i * step)}">${i * step}</span>`).join('')}</div></div>
      <div class="akrow"><div class="aklane" data-duo="${side}">${marks.map(([f, icon, what]) => `<i class="akcue${icon === '✹' ? ' hit' : ''}" style="left:${pct(Math.min(last, f))}" title="${esc(what)}">${icon}</i>`).join('')}</div></div>
      <div class="akheadbox"><div class="akhead" id="akHead_${side}"></div></div></div>`;
  };
  const bar = (side, name, cls, on) => `<div class="akbar"><button onclick="${side === 'a' ? 'akStep(-1)' : 'akDuoSeek(-1, true)'}" title="${ttA('ak.step_back')}" aria-label="${ttA('ak.step_back')}">‹</button><button class="akplay" onclick="akDuoPlay('${side}')">${on ? tt('v3anim.pause') : tt('v3anim.play')}</button><button onclick="${side === 'a' ? 'akStep(1)' : 'akDuoSeek(1, true)'}" title="${ttA('ak.step_on')}" aria-label="${ttA('ak.step_on')}">›</button><b class="${cls}">${esc(name)}</b><span class="count" id="akClock_${side}"></span></div>`;
  const hits = x => x.impact_frame > 0 && (akStrikes(x) || /attack|fire|throw|shoot/i.test(x.action)), cue = e => [e.start, '♪', `${e.type} ${e.name}`];
  const mine = AK.packable && own ? akCues().map(x => { const e = akCueOf(x); return e && [x.at, '♪', `${e.type} ${e.name}`]; }).filter(Boolean).concat(akHitShown() ? [[akHitAt(), '✹', tt('ak.hit')]] : []) : [];
  const typed = b && AK.kit.add.impact, theirs = b ? (b.row.events || []).map(cue).concat(hits(b.row) || typed !== '' ? [[typed !== '' ? +typed : b.row.impact_frame, '✹', tt('ak.hit')]] : []) : [];
  el.innerHTML = `<div class="akduo${b ? '' : ' one'}"><div>${bar('a', tt('ak.beside_now', {action: own ? r.action : tt('ak.swap_empty')}), '', v3.anim.playing)}${lane('a', AK.clip.n - 1, mine)}</div>${b ? `
    <div class="akbind"><button class="${AK.apart ? '' : 'on'}" aria-pressed="${!AK.apart}" onclick="akDuoLink()" title="${ttA('ak.link_title')}">${AK.apart ? tt('ak.link_apart') : tt('ak.link_both')}</button>
      <select onchange="v3AnimSpeed(this.value)" title="${ttA('v3anim.playback_speed')}">${[0.25, 0.5, 1, 2].map(x => `<option value="${x}" ${x === v3.anim.speed ? 'selected' : ''}>${x}×</option>`).join('')}</select></div>
    <div>${bar('b', `${AK.kit.add.skel} · ${b.row.action}`, 'new', b.playing)}${lane('b', b.data.times.length - 1, theirs)}</div>` : ''}</div>`;
  akDuoHeads();
}
/* Both playheads and clocks where the two are now; akNames calls it with every frame. */
function akDuoHeads(){
  const put = (side, f, last) => {
    const h = document.getElementById('akHead_' + side), t = document.getElementById('akClock_' + side);
    if(h) h.style.left = (f / last * 100).toFixed(3) + '%';
    if(t) t.textContent = tt('ak.clock', {f, last, s: (f / AK_FPS).toFixed(2)});
  };
  put('a', AK.f, AK.clip.n - 1);
  if(akDuo()) put('b', akDuoFrame(), AK.beside.data.times.length - 1);
}
/* The playhead taken hold of on either. */
function akDuoDown(e, lane){
  e.preventDefault();
  const side = lane.dataset.duo, box = lane.getBoundingClientRect(), last = side === 'a' ? AK.clip.n - 1 : AK.beside.data.times.length - 1;
  const go = x => {
    const f = Math.max(0, Math.min(last, Math.round((x.clientX - box.left) / box.width * last)));
    if(side === 'b') return akDuoSeek(f);
    const b = akDuo();
    if(v3.anim.playing){ v3.anim.playing = false; if(b && !AK.apart) b.playing = false; akTimePaint(); }
    akSeek(f); akDuoHeads();
  };
  const up = () => { window.removeEventListener('pointermove', go); window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', up); };
  go(e);
  window.addEventListener('pointermove', go); window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up);
}

/* Which is which, over their heads. */
function akNames(ctx, dpr){
  akDuoHeads();
  const b = AK.beside, a = v3.anim, own = a.bonePts && a.data && a.bonePts[a.data.bones.findIndex(x => x.parent === 0)];
  if(!akBesideXs().length || !b.at || !own) return;
  ctx.font = `600 ${13 * dpr}px system-ui, sans-serif`; ctx.textAlign = 'center';
  for(const [at, text, col] of [[own, tt('ak.beside_now', {action: AK.empty != null ? tt('ak.swap_empty') : akHere()}), '#dfe5ee'], [b.at, `${AK.kit.add.skel} · ${b.row.action}`, '#f4ce61']]){
    const [x, y] = akScreenAt([at[0], at[1] + 1.15, at[2]]), w = ctx.measureText(text).width / 2 + 8 * dpr;
    ctx.fillStyle = 'rgba(16,19,24,.78)'; ctx.fillRect(x - w, y - 15 * dpr, w * 2, 21 * dpr);
    ctx.fillStyle = col; ctx.fillText(text, x, y);
  }
}
/* The new animation as the motion under the keys, to be changed before it is saved. */
function akBesideTake(){
  const b = AK.beside, c = AK.clip, S = AK.srcs[0], last = S.length - 1, end = b.data.times.length - 1, low = x => (x.name || '').toLowerCase();
  const at = c.bones.map(x => akFixed(x) ? -1 : b.data.bones.findIndex(y => low(y) === low(x)));
  // a weapon does what it does now: its own skeleton is not swapped
  const src = akFramesOf(b.data).map((p, f) => at.map((j, i) => j >= 0 ? p[j] : S[f <= last || !last ? Math.min(f, last) : f % last][i]));
  src.from = src.map((_, i) => i * last / Math.max(1, end));
  b.data.bones.forEach(x => { if((x.pos || []).length) AK.hasPos.add(x.name); });
  AK.srcs.push(src);
  const hit = AK.kit.add.impact;
  akTab('keys');
  akChange(() => {
    Object.assign(c, {src, mode: 'over', one: undefined, start: null, travel: [0, 0], n: akOdd(src.length), cues: undefined, hit: hit === '' ? undefined : Math.min(+hit, src.length - 1)});
    c.map = Array.from({length: c.n}, (_, i) => Math.min(i, src.length - 1));
    for(const p of AK_ALL) c.keys[p] = [];
    akDefaults();
  });
  AK.selKey = null; AK.posed = ''; AK.whole = false; AK.msg = tt('ak.taken'); AK.bad = false;
  akSeek(0); akPaint();
}

/* --- the swaps: put in the list, and written ---------------------------------------------- */

function akSwapPut(clear){
  const k = AK.kit, slot = akSlot(), c = clear ? {slot, clear: true, label: akHere(), bone_map: {}} : v3AnimKitChange();
  k.changes = k.changes.filter(x => x.slot !== slot).concat([c]);
  k.plan = null; k.msg = ''; k.bad = false;
  akSwapPaint();
}
/* Every action of the other skeleton that is listed, each into the slot of its own name;
   the man at rest stays his own. */
const akListed = () => { const d = AK.kit.add; return (d.slots || []).filter(akFinds(AK.srcFind)).filter(r => r.slot !== AK_DEFAULT); };
function akSwapAll(){
  const k = AK.kit, d = k.add, own = new Map((AK.sk.actions || []).map(r => [r.slot, r])), rows = akListed(), taken = new Set(rows.map(r => r.slot));
  k.changes = k.changes.filter(c => !taken.has(c.slot)).concat(rows.map(r => { const hit = akHitFor(r, own.get(r.slot)); return {slot: r.slot, clear: false, label: r.action, source: d.mod === AK.mod ? '' : d.mod, skeleton: d.skel, source_slot: r.slot, source_label: r.action,
    bone_map: {...d.pairs}, still: (d.still || []).slice(), impact_frame: hit === '' ? null : hit, turn: null}; }));
  k.plan = null; k.msg = ''; k.bad = false;
  akSwapPaint();
}
/* A bone of this skeleton given another one of the other's to go by, or none. */
function akSwapBone(mine, theirs){
  const d = AK.kit.add;
  d.pairs = Object.fromEntries(Object.entries(d.pairs || {}).filter(([, m]) => m !== mine));
  d.still = (d.still || []).filter(m => m !== mine);
  if(theirs) d.pairs[theirs] = mine; else d.still.push(mine);
  akBesideLoad();
}
function akSwapDrop(i){ v3AnimKitDrop(i); akSwapSlot(); }
/* v3AnimPanel, which the kit calls after everything it does. */
function akSwapPaint(){ if(AK && AK.clip){ akSlotsPaint(); akKitPaint(); if(AK.tab === 'swap') akSidePaint(); } }
async function akSwapWrite(){
  const mine = AK, k = AK.kit;
  if(!k || k.busy || !k.changes.length) return;
  k.point = !k.target && k.pointIt ? AK.skel : '';
  await v3AnimKitPlan();
  if(AK !== mine || !k.plan || !k.plan.ok) return;
  const notes = [...(k.point ? [tt('ak.into_point', {entry: k.entry})] : []), ...k.plan.rows.flatMap(r => r.notes.map(n => `${r.action}: ${n}`)), ...k.plan.notes];
  const w = await v3AnimKitApply(notes.length ? '\n\n' + notes.join('\n') : '');
  if(AK !== mine || !w) return;
  const own = k.target === AK.skel, to = own ? '' : k.point ? w.name : '', slots = new Set(k.changes.map(c => c.slot)), slot = akSlot();
  // keys left on an action that is another one now would hide it
  if(own) for(const c of k.changes){ keptSet(akDraftKey(String(c.slot)), null); keptSet(akDraftKey('e' + c.slot), null); }
  k.changes = []; delete AK.kits[AK.skel];
  await akRelist(to);
  if(AK !== mine) return;
  const now = await akKit();
  if(AK !== mine || !now) return;
  Object.assign(now, {msg: tt('ak.swap_written', {name: w.name}), bad: false}); Object.assign(now.add, {mod: k.add.mod, skel: k.add.skel, names: k.add.names, slots: k.add.slots, fromBones: k.add.fromBones, pairs: k.add.pairs, still: k.add.still});
  if(own && slots.has(slot) || to){
    const row = (AK.sk.actions || []).find(r => r.slot === slot && r.playable);
    AK.beside = null;
    await akGo(row ? v3AnimKey(row) : '', row ? undefined : slot, true);
  }
  akSwapPaint();
}
/* Under the slots: the swaps not written yet, and where they go. */
function akKitPaint(){
  const el = document.getElementById('akKitBox'), k = AK && AK.kit;
  if(!el) return;
  if(!k || !k.changes.length && !k.msg || !akCanSwap()){ el.innerHTML = ''; return; }
  const users = (((atState().list || {}).skeletons || []).find(s => s.name.toLowerCase() === AK.skel.toLowerCase()) || {}).entries;
  const others = (k.kitNames || []).filter(n => n.toLowerCase() !== AK.skel.toLowerCase()), into = k.target === AK.skel ? 'own' : k.target || 'new';
  const rows = k.changes.map((c, i) => `<div class="akswapped"><button onclick="akGoSlot(${c.slot})"><b>${esc(c.label)}</b><span>${c.clear ? tt('v3kit.cleared') : `← ${esc(c.skeleton)} · ${esc(c.source_label)}${c.source ? ` · ${esc(c.source)}` : ''}`}</span></button><button onclick="akSwapDrop(${i})" title="${ttA('ak.swap_drop')}">✕</button></div>`).join('');
  el.innerHTML = `<h4>${k.changes.length ? ttN('ak.swaps', k.changes.length) : ''}</h4><div class="akswaps">${rows}</div>
    ${k.changes.length ? `<label class="v3f"><span>${tt('ak.swap_into')}</span><select onchange="akSwapInto(this.value)"><option value="own" ${into === 'own' ? 'selected' : ''}>${tt('ak.into_own', {skeleton: esc(AK.skel)})}</option>
        <option value="new" ${into === 'new' ? 'selected' : ''}>${tt('v3kit.target_new')}</option>${others.map(n => `<option value="=${esc(n)}" ${n === k.target ? 'selected' : ''}>${tt('v3kit.target_add', {name: esc(n)})}</option>`).join('')}</select></label>
      ${into === 'own' ? (users > 1 ? `<div class="count">${ttN('ak.into_own_note', users)}</div>` : '')
        : into === 'new' ? `<label class="v3f"><span>${tt('v3kit.new_name')}</span><input type="text" value="${esc(k.name)}" spellcheck="false" onchange="AK.kit.name = this.value"></label>
          <label class="count"><input type="checkbox" ${k.pointIt ? 'checked' : ''} onchange="AK.kit.pointIt = this.checked"> ${tt('ak.into_point', {entry: esc(k.entry)})}</label>` : ''}
      <button class="primary" onclick="akSwapWrite()" ${k.busy ? 'disabled' : ''}>${ttN('ak.swap_write', k.changes.length)}</button>` : ''}
    ${k.msg ? `<div class="${k.bad ? 'w-bad' : 'count'}">${esc(k.msg)}</div>` : ''}`;
}
function akSwapInto(v){ const k = AK.kit; k.target = v === 'own' ? AK.skel : v === 'new' ? '' : v.slice(1); k.plan = null; akKitPaint(); }
function akGoSlot(slot){
  const row = (AK.sk.actions || []).find(r => r.slot === slot);
  AK.showSlot = true;
  if(AK.tab !== 'swap') akTab('swap');
  if(slot === akSlot()) return akSlotsPaint();
  if(row) akGo(v3AnimKey(row)); else akGo('', slot);
}

/* --- the Swap tab ------------------------------------------------------------------------------- */

function akSourcePaint(top){
  const el = document.getElementById('akSource'), d = ((AK && AK.kit) || {}).add;
  if(!el || !d) return;
  const at = top || el.scrollTop, q = (AK.srcFind || '').trim().toLowerCase();
  if(!d.skel){
    const names = (d.names || []).filter(n => !q || n.toLowerCase().includes(q));
    el.innerHTML = !d.names ? `<div class="count">${tt('common.reading_2')}</div>` : names.map(n => `<button class="akslot" data-n="${esc(n)}" onclick="akSwapSkel(this.dataset.n)"><span>${esc(n)}</span></button>`).join('') || `<div class="count">${tt('animtab.none_match', {find: esc(AK.srcFind)})}</div>`;
  }else el.innerHTML = !d.slots ? `<div class="count">${tt('common.reading_2')}</div>`
    : akFamilies(d.slots.filter(akFinds(AK.srcFind)), akList(), r => akRowHtml(r, String(r.slot) === d.src, `akSwapPick(${r.slot})`)) || `<div class="count">${tt('v3anim.nothing_matches', {find: esc(AK.srcFind)})}</div>`;
  el.scrollTop = at;
  const many = document.getElementById('akAll');
  if(many) many.textContent = ttN('ak.swap_all', akListed().length);
  const on = d.slots && d.src && [d.mod, d.skel, d.src].join('|');
  if(on && on !== AK.shownSrc){ AK.shownSrc = on; akShowOn(el); }
}
function akSwapHtml(){
  if(!akCanSwap()) return `<section><div class="count">${romeMod(AK.mod) ? tt('ak.swap_rome') : tt('ak.swap_no_packs')}</div></section>`;
  const k = AK.kit;
  if(!k || !k.slotNames) return `<section><div class="count">${tt('common.reading_2')}</div></section>`;
  const d = k.add, r = akSwapRow(), b = AK.beside, slot = akSlot(), had = k.changes.find(c => c.slot === slot), mods = [AK.mod, ...(state.mods || []).map(m => m.name).filter(n => n !== AK.mod && !romeMod(n))];
  const lands = x => x.impact_frame > 0 && (akStrikes(x) || /attack|fire|throw|shoot/i.test(x.action)) && x.impact_frame;
  const said = x => [tt('v3anim.stat_frames', {frames: x.frames}), ((x.frames - 1) / AK_FPS).toFixed(2) + ' s', lands(x) ? tt('v3kit.timing_impact', {n: lands(x)}) : ''].filter(Boolean).join(' · '), own = AK.empty == null && AK.row;
  // which of the other's bones turns each of this one's: as the server paired them, else by name
  const low = x => (x || '').toLowerCase(), told = b && b.data.pairs || [], pairs = told.length ? told : (k.baseBones || []).map(m => [m, (d.fromBones || []).find(x => low(x) === low(m)) || '']), rest = pairs.filter(([, t]) => !t).length, other = pairs.filter(([m, t]) => t && low(t) !== low(m)).length;
  const bones = pairs.map(([m, t]) => `<label class="akpair${!t ? ' rest' : low(t) !== low(m) ? ' other' : ''}"><span>${esc(m)}</span><select data-m="${esc(m)}" onchange="akSwapBone(this.dataset.m, this.value)"><option value="">${tt('ak.bone_rests')}</option>${(d.fromBones || []).map(x => `<option ${low(x) === low(t) ? 'selected' : ''}>${esc(x)}</option>`).join('')}</select></label>`).join('');
  const num = (key, v) => `<input type="number" step="1" value="${esc(v)}" placeholder="${ttA('v3kit.keep')}" onchange="akSwapSet('${key}', this.value)">`;
  return `<section class="akfrom"><h4>${tt('ak.swap_with', {action: esc(akHere())})}</h4>
      <select onchange="akSwapMod(this.value)" aria-label="${ttA('v3kit.take')}">${mods.map(m => `<option value="${esc(m)}" ${m === d.mod ? 'selected' : ''}>${esc(m)}</option>`).join('')}</select>
      ${d.skel ? `<div class="akline"><button onclick="akSwapSkel('')" title="${ttA('ak.swap_other_skel')}">‹</button><b class="akskel">${esc(d.skel)}</b></div>` : `<div class="count">${tt('ak.swap_pick_skel')}</div>`}
      <input type="search" id="akSrcFind" value="${esc(AK.srcFind || '')}" placeholder="${d.skel ? ttA('ak.slots_find') : ttA('animtab.find')}" oninput="AK.srcFind = this.value; akSourcePaint()">
      <div class="aklist aksource" id="akSource"></div>${d.slots && d.slots.length ? `<button id="akAll" onclick="akSwapAll()" title="${ttA('ak.swap_all_title')}">${ttN('ak.swap_all', akListed().length)}</button>` : ''}</section>
    ${r ? `<section><div class="akversus"><span>${tt('ak.swap_now')}</span><span>${own ? said(own) : tt('ak.swap_empty')}</span><span>${tt('ak.swap_new')}</span><span>${said(r)}</span></div>
      ${AK.reading ? `<div class="count">${tt('common.reading_2')}</div>` : ''}${b ? (b.data.notes || []).map(n => `<div class="count">${esc(n)}</div>`).join('') : ''}
      <label class="akhitat" title="${ttA('v3kit.impact_title')}">${tt('v3kit.impact')} ${num('impact', d.impact)}</label>
      <button class="primary" onclick="akSwapPut()" ${b && !AK.reading ? '' : 'disabled'}>⇄ ${tt('ak.swap_put', {action: esc(akHere())})}</button>
      <button onclick="akBesideTake()" ${b && !AK.reading ? '' : 'disabled'} title="${ttA('ak.swap_take_title')}">${tt('ak.swap_take')}</button></section>
      ${akMore('bones', `${tt('ak.swap_bones')} <i>${other ? tt('ak.bones_paired', {n: other}) : ''} ${rest ? tt('ak.bones_rest', {n: rest}) : ''}</i>`, `<div class="count">${tt('ak.bones_note', {mine: esc(AK.skel), other: esc(d.skel)})}</div><div class="akpairs">${bones}</div>
        <div class="akhitat" title="${ttA('v3kit.turn_title')}">${tt('v3kit.turn')} ${num('turnLo', d.turnLo)}${num('turnHi', d.turnHi)}</div>`)}` : ''}
    ${akMore('clear', tt('ak.clear'), `<div class="count">${tt('ak.clear_note')}</div>
      <button onclick="akSwapPut(true)" ${own && !akNeeds().must[slot] && !(had && had.clear) ? '' : 'disabled'} title="${esc(akNeeds().must[slot] ? tt('ak.slot_must', {why: akNeeds().must[slot]}) : '')}">${tt('ak.clear_this', {action: esc(akHere())})}</button>
      <select title="${ttA('v3kit.preset_title')}" onchange="v3AnimKitPreset(this.value)"><option value="">${tt('v3kit.pick_preset')}</option>${(k.presets || []).map(p => { const n = p.slots.filter(s => (AK.sk.actions || []).some(x => x.slot === s)).length;
        return `<option value="${esc(p.id)}">${p.id === 'relentless' ? tt('v3kit.preset_relentless', {n}) : tt('v3kit.preset_relentless_no_defend', {n})}</option>`; }).join('')}</select>
      <div class="akline" title="${ttA('v3kit.group_title')}"><input type="text" value="${esc(k.group || '')}" placeholder="${ttA('v3kit.group_hint')}" spellcheck="false" oninput="v3AnimKitGroup(this.value)"><button id="v3akitgroup" onclick="v3AnimKitClearGroup()" ${v3AnimKitGroupSlots().length ? '' : 'disabled'}>${tt('v3kit.group_clear', {n: v3AnimKitGroupSlots().length})}</button></div>`)}`;
}
