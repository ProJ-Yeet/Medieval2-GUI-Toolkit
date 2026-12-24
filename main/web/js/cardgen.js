/* The card maker: unit, info and portrait cards drawn from the posed 3D model. */
const CG_SIZE_KEYS = {card:'cards.gen_size_card',large:'cards.gen_size_large',info:'cards.gen_size_info',custom:'cards.gen_size_custom',modcard:'cards.gen_size_modcard',modinfo:'cards.gen_size_modinfo'};
const CG_POSE_KEYS = {tpose:'cards.gen_pose_tpose',guard:'cards.gen_pose_guard',brace:'cards.gen_pose_brace',draw:'cards.gen_pose_draw',riding:'cards.gen_pose_riding',march:'cards.gen_pose_march',anim:'cards.gen_pose_anim',rig:'cards.gen_pose_rig'};
const CG_PART_KEYS = {whole:'cards.gen_part_whole',arms:'cards.gen_part_arms',legs:'cards.gen_part_legs',head:'cards.gen_part_head',posture:'cards.gen_part_posture'};
const CG_FRAME_KEYS = {whole:'cards.gen_frame_whole',knees:'cards.gen_frame_knees',thighs:'cards.gen_frame_thighs',waist:'cards.gen_frame_waist'};
const CG_GROUND_KEYS = {none:'cards.gen_ground_none',colour:'cards.gen_ground_colour',pic:'cards.gen_ground_pic',scroll:'cards.gen_ground_scroll',strat:'cards.gen_ground_strat',battle:'cards.gen_ground_battle'};
const CG_LIGHT_KEYS = {sun:'cards.gen_light_sun',point:'cards.gen_light_point'};
const CG_FINISH_KEYS = {blur:'cards.gen_blur',exposure:'cards.gen_exposure',brightness:'cards.gen_brightness',contrast:'cards.gen_contrast',gamma:'cards.gen_gamma',saturation:'cards.gen_saturation',hue:'cards.gen_hue',sharpen:'cards.gen_sharpen',outline:'cards.gen_outline'};
/* Armory unit-card and information-picture maker. */

const CG_WORK = {sizes: null, mod: null, library: null, rigs: {}, art: new Map(), serial: 0, draw: 0, handles: [], xfObjs: new WeakMap()};
/* 2026-11-23: two sources, each with its own settings. An existing unit of
   the mod, the default: its soldier model loaded here alone, posed by its own
   animations. Or Armory Studio's model, reached from Armory Studio, whose
   settings travel with the Armory project (armsess.js, state.cg). */
const cgSrc = () => state.cgSrc === 'armory' ? 'armory' : 'unit';
function cg(src){
  // 2026-11-24: the IK rig is the pose a card starts on; gear, the weapon set drawn
  const defaults = {size:'card',mult:1,w:48,h:64,ss:10,oneEach:true,gear:'primary',guide:true,pose:'rig',name:'',unit:'',
    cam:{yaw:20,pitch:4,scale:1.2,height:0,pan:0,persp:false},xf:{t:[0,0,0],r:[0,0,0],s:1},overlay:true,lights:[],
    rig:{type:'auto',basis:{},handles:true,gizmo:false,cat:'',pick:'',part:'whole',camReset:true,autoFor:''},
    light:{type:'sun',azimuth:35,elevation:40,amount:0.95,level:1,ambient:0.38,flat:false},
    post:{blur:0.5,exposure:0,brightness:0,contrast:1,gamma:1,saturation:1,hue:0,sharpen:0.2,outline:0.3},
    fit:{part:'thighs',auto:true},ground:{kind:'none',colour:'#5d4d36',pic:''},gframe:false,paint:{on:false,strength:1}};
  const c = (src || cgSrc()) === 'armory' ? (state.cg = state.cg || {}) : (state.cgUnit = state.cgUnit || {});
  for(const [key,value] of Object.entries(defaults)){
    if(c[key] == null) c[key] = value;
    else if(value && typeof value === 'object' && !Array.isArray(value)) for(const [n,v] of Object.entries(value)) if(c[key][n] == null) c[key][n] = v;
  }
  return c;
}
function cgHere(){ return state.mode === 'cards' && cardsSubNow() === 'generate'; }
/* 2026-11-24: the models, animations and poses this page reads keep off the
   loading bar (core.js): the view says what it is reading itself, and the bar
   only blinked on for an instant when one took a little over 180 ms. */
function cgQuiet(u){ return cgHere() && /^\/api\/(armory\/(asset|poses)|model\/(anims?|engine|mounts))\b/.test(u); }
/* 2026-11-23: every section folds; which are shut is this browser's own. */
const CG_SHUT = (() => { try{ return new Set(JSON.parse(localStorage.getItem('cardgen_shut') || localStorage.getItem(['cardgen', 'shut'].join('.')) || '[]')); }catch(e){ return new Set(); } })();
function cgSec(key, title, body){
  return `<details class="cgsec"${CG_SHUT.has(key) ? '' : ' open'} ontoggle="cgSecToggle(${esc(JSON.stringify(key))},this.open)"><summary>${title}</summary><div class="cgsecbody">${body}</div></details>`;
}
function cgSecToggle(key, open){
  if(open) CG_SHUT.delete(key); else CG_SHUT.add(key);
  try{ localStorage.setItem('cardgen_shut', JSON.stringify([...CG_SHUT])); }catch(e){}
}
/* One part of a model: a horse's Body is not the rider's, nor a copy's its source's. */
const cgPartKey = o => (o.grp ? o.grp + '|' : '') + (((o.src || [])[0] || {}).asset || '') + '|' + String(o.name || '').toLowerCase();
function cgAllObjects(){
  const base = (cgSrc() === 'unit' ? CG_UNIT.objects : armProj().objects).filter(o => !o.hidden && !armCollHidden(o));
  return base.concat(cgCopies(base));
}
/* --- 2026-11-24: the models a card is made of ------------------------------
   Each model (the rider, his mount, an engine; in Armory Studio a collection)
   is a group of its own in the object list, moved and scaled as a whole
   (c.gxf). A model or one object can be copied (c.dups): a mumak carries
   several riders. A copy is the same objects under ids of its own, posed as
   its source is. */
function cgGroupOf(o){
  if(o.grp) return o.grp;
  if(cgSrc() === 'armory' && o.coll != null) return 'coll:' + o.coll;
  return 'asset:' + (((o.src || [])[0] || {}).asset || '');
}
const cgDupId = (k,id) => 1e9 + k*1e6 + id + 500000;
function cgCopies(base){
  const dups = cg().dups || [], out = [];
  CG_WORK.copyMemo = CG_WORK.copyMemo || new WeakMap();
  for(const d of dups){
    const ids = new Set(d.ids);
    for(const o of base) if(ids.has(o.id)){
      // one copy object per source object and copy, so caches keyed by it hold
      let memo = CG_WORK.copyMemo.get(o);
      if(!memo) CG_WORK.copyMemo.set(o, memo = new Map());
      // a copy of an elephant's riders stands on its own spot (cgCrewSpots)
      if(!memo.has(d.k)) memo.set(d.k, {...o, id: cgDupId(d.k, o.id), grp: 'dup:' + d.k, dupOf: o.id, ...(typeof d.spot === 'number' ? {spot: d.spot} : {})});
      out.push(memo.get(d.k));
    }
  }
  return out;
}
function cgGroups(){
  const groups = new Map();
  for(const o of cgAllObjects()){ const k = cgGroupOf(o); if(!groups.has(k)) groups.set(k, []); groups.get(k).push(o); }
  return groups;
}
function cgGroupName(gk, objs){
  const o = objs[0], dup = (cg().dups || []).find(d => 'dup:' + d.k === gk);
  if(dup) return tt('cards.gen_grp_copy', {name: dup.name});
  if(gk.startsWith('coll:')){ const coll = armProj().collections.find(x => x.id === o.coll); return coll ? coll.name : gk; }
  if(gk === 'crew') return tt(cgCrewKey('riders'), {name: (ARM.assets.get(((o.src || [])[0] || {}).asset) || {asset: {}}).asset.entry || o.mesh});
  const live = ARM.assets.get(((o.src || [])[0] || {}).asset), entry = live && live.asset ? live.asset.entry : o.mesh;
  return o.still === 'mount' ? tt('cards.gen_grp_mount', {name: entry}) : o.still === 'engine' ? tt('cards.gen_grp_engine', {name: entry}) : entry;
}
/* The point a model is scaled about: the middle of its objects as they stand. */
function cgGroupPivot(gk){
  const memo = CG_WORK.gpivot = CG_WORK.gpivot || new Map(), objs = cgGroups().get(gk) || [];
  const sig = objs.map(o => o.id).join(','), hit = memo.get(gk);
  if(hit && hit.sig === sig) return hit.p;
  const b = armBounds(objs), p = b ? b[0].map((v,i) => (v+b[1][i])/2) : [0,0,0];
  if(b) memo.set(gk, {sig, p});
  return p;
}
function cgGroupXf(gk){ return ((cg().gxf || {})[gk]) || {t:[0,0,0],s:1}; }
function cgGroupSet(gk, fn){
  const c = cg(); c.gxf = {...(c.gxf || {})};
  const g = c.gxf[gk] = JSON.parse(JSON.stringify(cgGroupXf(gk)));
  fn(g); cgFitChanged(); cgDraw();
}
function cgGroupScale(gk, v){
  if(!isFinite(v) || v <= 0) return;
  cgGroupSet(gk, g => { g.s = v; });
  const out = document.querySelector(`[data-cggs="${CSS.escape(gk)}"]`); if(out) out.textContent = Math.round(v*100)/100;
}
function cgGroupHide(gk){
  const c = cg(), ids = (cgGroups().get(gk) || []).map(o => o.id), off = new Set(c.off || []);
  const all = ids.every(id => off.has(id));
  for(const id of ids) if(all) off.delete(id); else off.add(id);
  c.off = [...off]; cgFitChanged(); cgPaint();
}
/* --- 2026-11-24: an elephant's crew ------------------------------------------
   descr_mount.txt gives an elephant a rider_offset per man it carries, from its
   root bone (a mumak fifteen). The first is the driver's, the others the
   riders'; every man is the unit's model. 2026-11-24, as the game does it
   (unit_cavalry_elephant.cpp): the driver alone plays the rider actions
   (er_stand_a_idle: a Great Beast's crouched on its neck, a mumak's standing
   on top), the riders their skeleton's standing idle, as men on foot. The
   riders are their own model in the object list (grp 'crew'), one copy for
   each further spot (a copy's o.spot), and each can be hidden there or with
   the Crew row.
   2026-11-24: a siege unit's crew the same way (kind 'siege'): a man at each
   station point its engine's crew_animations name, from the engine's
   .modelReferencePoints (engines.crew_scene), standing by crew_stand where
   his skeleton has it. The unit's own man stays where he stands; spot 0 is
   his, as an elephant's driver's. */
async function cgCrewLoad(u, mod, driver){
  if(!u.mount || u.engine) return null;
  let rows = [];
  try{ rows = (await cgGet(`/api/model/mounts?mod=${enc(mod)}&entry=${enc(driver)}&mount=${enc(u.mount)}`)).mounts || []; }catch(e){ return null; }
  const want = u.mount.toLowerCase(), row = rows.find(r => (r.type || '').toLowerCase() === want || (r.entry || '').toLowerCase() === want);
  const spots = (row && row.offsets) || [];
  if(!row || (row['class'] || '').toLowerCase() !== 'elephant' || spots.length < 2) return null;
  const objects = await cgCrewObjects(mod, driver);
  return objects && {objects, spots, kind: 'elephant'};
}
async function cgCrewObjects(mod, driver){
  const a = {kind: 'entry', mod, entry: driver}, live = await armLoadAsset(a);
  if(!live || !live.view || !live.geo) return null;
  const key = armAssetKey(a);
  return live.view.objects.map((ob, i) => ({id: -9000 - i, src: [{asset: key, group: ob.index}], name: ob.name, mesh: ob.mesh,
    flag: ob.flag, crew: true, grp: 'crew', t: [0, 0, 0], r: [0, 0, 0], s: [1, 1, 1]}));
}
/* The engine set beside the unit (cgBeside) first: its station points are
   from its own origin. */
async function cgSiegeCrew(mod, driver, extras){
  const eng = extras.find(o => o.still === 'engine'), live = eng && ARM.assets.get(((eng.src || [])[0] || {}).asset);
  const pts = (live && live.crew) || [];
  if(!pts.length) return null;
  const objects = await cgCrewObjects(mod, driver);
  return objects && {objects, kind: 'siege', spots: [null, ...pts.map(p => [p.pos[0] + eng.t[0], 0, p.pos[2] + eng.t[2]])]};
}
async function cgCrewAnim(mod, list, kind){
  const skels = list.skeletons || {}, set = (list.sets || [])[0] || {};
  const skel = set.primary || Object.keys(skels)[0] || '';
  const acts = ((skels[skel.toLowerCase()] || {}).actions || []).filter(x => x.playable);
  const row = [...(kind === 'siege' ? ['crew_stand'] : []), 'stand_a_idle', 'stand_idle', 'idle'].map(n => acts.find(x => x.action.toLowerCase() === n)).find(Boolean) || acts[0];
  if(!row) return null;
  const w = set.primary_weapons || [], q = row.rel ? `rel=${enc(row.rel)}` : `pack=${enc(row.path)}`;
  let data;
  try{ data = await api.get(`/api/model/anim?mod=${enc(mod)}&${q}&skel=${enc(skel)}` + (row.slot != null ? `&slot=${row.slot}` : '') + (w.length ? `&weapons=${enc(w.join(','))}` : '')); }
  catch(e){ return null; }
  if(!data || data.error || !data.bones) return null;
  return {data, bind: v3aBind(data), action: row.action, skel};
}
/* A copy of the riders for each spot after the first rider's. */
function cgCrewSpots(crew){
  const c = cg(), ids = crew.objects.map(o => o.id), kept = (c.dups || []).filter(d => typeof d.spot !== 'number');
  let k = kept.reduce((m, d) => Math.max(m, d.k), 0);
  c.dups = kept.concat(crew.spots.slice(2).map((p, i) => ({k: ++k, ids, name: tt(cgCrewKey('rider'), {n: i + 2}), spot: i + 2})));
}
/* The Crew row's words: an elephant's driver and riders, a siege engine's crew. */
const cgCrewKey = k => CG_UNIT.crewKind === 'siege' ? {rider: 'cards.gen_crew_man', riders: 'cards.gen_crew_men', title: 'cards.gen_crew_siege_title',
  all: 'cards.gen_crew_all_men', none: 'cards.gen_crew_none_men', driver: 'cards.gen_crew_own'}[k]
  : {rider: 'cards.gen_crew_rider', riders: 'cards.gen_crew_riders', title: 'cards.gen_crew_title',
     all: 'cards.gen_crew_all', none: 'cards.gen_crew_none', driver: 'cards.gen_crew_driver'}[k];
function cgCrewHtml(){
  const groups = cgGroups();
  if(!groups.has('crew')) return '';
  const off = new Set(cg().off || []), driver = [...groups.keys()].find(gk => (groups.get(gk) || []).some(o => !o.still && !o.crew && o.dupOf == null));
  const riders = [...groups.keys()].filter(gk => gk === 'crew' || (groups.get(gk) || []).some(o => o.crew && o.dupOf != null));
  const shown = gk => !(groups.get(gk) || []).every(o => off.has(o.id)), q = v => esc(JSON.stringify(v));
  const a = armAnim(), dups = cg().dups || [];
  const spotOf = gk => gk === 'crew' ? 1 : ((dups.find(d => 'dup:' + d.k === gk) || {}).spot);
  const crouch = k => a.crouch && k != null ? `<button class="mini${cgCrouched(k) ? ' on' : ''}" title="${ttA('cards.gen_crew_crouch_title')}" onclick="cgCrouch(${k})">${tt(cgCrouched(k) ? 'cards.gen_crew_stand' : 'cards.gen_crew_crouch')}</button>` : '';
  const chip = (gk, label) => `<span class="cgcrewman"><button class="mini${shown(gk) ? ' on' : ''}" onclick="cgGroupHide(${q(gk)})">${label}</button>${crouch(gk === driver ? 0 : spotOf(gk))}</span>`;
  return `<div class="armexprow cgcrew" title="${ttA(cgCrewKey('title'))}"><span>${tt('cards.gen_crew')}</span>
    ${driver ? chip(driver, tt(cgCrewKey('driver'))) : ''}
    ${riders.map((gk, i) => chip(gk, tt(cgCrewKey('rider'), {n: i + 1}))).join('')}
    <button class="mini" onclick="cgCrewAll(${riders.some(shown) ? 'false' : 'true'})">${tt(cgCrewKey(riders.some(shown) ? 'none' : 'all'))}</button></div>`;
}
/* 2026-11-24: any man crouched or stood by hand (c.crouch, by spot; the
   driver's is 0). Crouched is the elephant rider's idle, er_stand_a_idle, from
   the first skeleton that has it: the soldier line's, else the model's own
   (cgCrouchAnim). Stood is the crew's standing idle. Left alone, a man is as
   the game has him: the driver by his own skeleton, the rest standing. */
async function cgCrouchAnim(mod, lists){
  for(const list of lists) for(const [k, sk] of Object.entries((list && list.skeletons) || {})){
    const row = (sk.actions || []).find(x => x.playable && x.action.toLowerCase() === 'er_stand_a_idle');
    if(!row) continue;
    try{
      const data = await api.get(`/api/model/anim?mod=${enc(mod)}&${row.rel ? `rel=${enc(row.rel)}` : `pack=${enc(row.path)}`}&skel=${enc(k)}&slot=${row.slot}`);
      if(data && !data.error && data.bones) return {data, bind: v3aBind(data), action: row.action, skel: k};
    }catch(e){}
  }
  return null;
}
function cgDriverAction(){
  const a = armAnim(), sk = ((a.list || {}).skeletons || {})[(a.skel || '').toLowerCase()];
  const row = sk && (sk.actions || []).find(x => String(x.slot != null ? x.slot : 'a:' + x.action) === a.key);
  return row ? row.action.toLowerCase() : '';
}
const cgCrouched = k => { const v = (cg().crouch || {})[k]; return v != null ? !!v : k === 0 && cgDriverAction() === 'er_stand_a_idle'; };
/* Called by armAnimPose for each man: the action that stands in for his own, or null. */
function cgCrouchFor(k){
  const a = armAnim(), v = (cg().crouch || {})[k];
  if(cgSrc() !== 'unit' || v == null) return null;
  if(k === 0 && !!v === (cgDriverAction() === 'er_stand_a_idle')) return null;
  const d = v ? a.crouch : a.crew;
  return d && d.data ? d : null;
}
function cgCrouch(k){
  const c = cg(); c.crouch = {...(c.crouch || {}), [k]: !cgCrouched(k)};
  cgFitChanged(); cgPaint();
}
function cgCrewAll(on){
  const c = cg(), off = new Set(c.off || []);
  for(const o of cgAllObjects()) if(o.crew){ if(on) off.delete(o.id); else off.add(o.id); }
  c.off = [...off]; cgFitChanged(); cgPaint();
}
/* A copy of a model, or of one object, set down beside its source. */
function cgDuplicate(ids, name){
  const c = cg(), k = (c.dups || []).reduce((m,d) => Math.max(m,d.k), 0)+1;
  const base = cgAllObjects().filter(o => ids.includes(o.id));
  const real = base.map(o => o.dupOf != null ? o.dupOf : o.id);
  c.dups = [...(c.dups || []), {k, ids: real, name}];
  const b = armBounds(base), w = b ? Math.max(0.3, b[1][0]-b[0][0]) : 1;
  c.gxf = {...(c.gxf || {}), ['dup:' + k]: {t:[w*1.1,0,0], s:1}};
  cgFitChanged(); cgPaint();
}
function cgDupRemove(k){
  const c = cg(); c.dups = (c.dups || []).filter(d => d.k !== k);
  c.gxf = {...(c.gxf || {})}; delete c.gxf['dup:' + k];
  if(CG_WORK.grpSel === 'dup:' + k) CG_WORK.grpSel = '';
  cgFitChanged(); cgPaint();
}
/* What is drawn: the objects not switched off in the card's object list and,
   with One of each part, one variant of each part (the one picked there, else
   the first). */
function cgObjects(){
  const c = cg(), off = new Set(c.off || []), pick = c.pick || {};
  const list = cgAllObjects().filter(o => !off.has(o.id) && !cgGearOff(o));
  if(!c.oneEach) return list.map(cgXf);
  const chosen = new Map();
  for(const o of list){ const k = cgPartKey(o); if(!chosen.has(k) || pick[k] === o.id) chosen.set(k, o.id); }
  return list.filter(o => chosen.get(cgPartKey(o)) === o.id).map(cgXf);
}
/* 2026-11-24: the weapon set drawn. Primary is the first weapon (its active
   parts, the second one's carried), Secondary the one drawn later; Custom
   leaves every part to the object list. The prefixes are the game's group
   types (armobj.js, armPrefixHelp). */
const CG_GEAR_OFF = {primary: /^(secondaryactive|primarypassive|shieldactive)/i, secondary: /^(primaryactive|secondarypassive|shieldpassive)/i};
function cgGearOff(o){ const re = CG_GEAR_OFF[cg().gear]; return !!(re && re.test(String(o.name || ''))); }
function cgGearHtml(){
  const g = cg().gear, label = {primary: 'cards.gen_gear_primary', secondary: 'cards.gen_gear_secondary', custom: 'cards.gen_gear_custom'};
  // 2026-11-25: a unit with no secondary weapon (no secondary skeleton in its
  // set, no secondary part on the model) has the button greyed
  const a = armAnim(), none = !(a.set && a.set.secondary) && !cgObjects().some(o => /^secondary/i.test(o.name || ''));
  return `<div class="armexprow" title="${ttA('cards.gen_gear_title')}"><span>${tt('cards.gen_gear')}</span>${['primary','secondary','custom'].map(k =>
    `<button class="mini${g === k ? ' on' : ''}" onclick="cgGear('${k}')"${k === 'secondary' && none && g !== k ? ' disabled' : ''} title="${k === 'secondary' && none ? ttA('cards.gen_gear_no_secondary') : ''}">${tt(label[k])}</button>`).join('')}</div>`;
}
/* The set's skeleton for that weapon is played too, when it has one. */
async function cgGear(mode){
  const c = cg(), a = armAnim(), set = a.set;
  c.gear = mode; cgFitChanged();
  const want = (set && mode !== 'custom' ? (mode === 'secondary' ? set.secondary : set.primary) || '' : '').toLowerCase();
  if(want && c.pose !== 'tpose' && ((a.list || {}).skeletons || {})[want] && want !== (a.skel || '').toLowerCase()){
    armAnimSkel(want);
    try{ await cgPreparePose(); }catch(e){ c.err = errText(e); }
  }
  cgPaint();
}
/* An object as the card draws it: moved, turned and scaled by the card's own
   transform for it (c.oxf), never the Armory project's. */
function cgXf(o){
  const x = (cg().oxf || {})[o.id], gk = cgGroupOf(o), g = (cg().gxf || {})[gk];
  if(!x && !g) return o;
  const sig = JSON.stringify([o.t, o.r, o.s, x, g]), hit = CG_WORK.xfObjs.get(o);
  if(hit && hit.sig === sig) return hit.obj;
  // 2026-11-24: a matrix on top of the object as it is drawn (armRender's
  // o.post), after its pose: added to o.t before the skinning, a move was
  // turned with the bones and a rider set on a mumak's spot flew off
  let post = null;
  if(x){ const p = armPivot(o).map((v,i) => v + o.t[i]);
    post = armMul(armTrans(p[0]+x.t[0],p[1]+x.t[1],p[2]+x.t[2]),armMul(armRot(...x.r),armMul(armScale(...x.s),armTrans(-p[0],-p[1],-p[2])))); }
  if(g){ const k = Number(g.s) || 1, P = cgGroupPivot(gk);
    const m = armMul(armTrans(P[0]+g.t[0],P[1]+g.t[1],P[2]+g.t[2]),armMul(armScale(k,k,k),armTrans(-P[0],-P[1],-P[2])));
    post = post ? armMul(m,post) : m; }
  const obj = {...o, post};
  CG_WORK.xfObjs.set(o, {sig, obj});
  return obj;
}
/* A mount stands still beside its rider until it carries him (a.mount), then it
   plays its own action under him; an engine always stands. */
const cgStill = o => !!o.still && !(o.still === 'mount' && armAnim().mount);
const cgMoving = objects => objects.filter(o => !cgStill(o));
function cgDimensions(){
  const c = cg(), s = CG_WORK.sizes || {};
  const pair = {card:[48,64],large:[68,90],info:[180,230],custom:[Math.max(8,Number(c.w)||8),Math.max(8,Number(c.h)||8)],modcard:s.card,modinfo:s.info}[c.size] || [48,64];
  return pair.map(n => Math.max(8,Math.round(n * Math.max(1,Math.min(4,Number(c.mult)||1)))));
}
function cgIsInfo(){ return ['info','modinfo'].includes(cg().size); }
function cgRigType(){
  const r = cg().rig;
  if(r.type !== 'auto') return r.type;
  const name = armAnim().skel || '';
  return /dwarf|hobbit|halfling/i.test(name) ? 'dwarf' : /bow|archer/i.test(name) ? 'archer' : 'infantry';
}
function cgRigActive(){ return !!(cg().pose === 'rig' && CG_WORK.library && CG_WORK.library.rigs && CG_WORK.library.rigs[cgRigType()]); }
function cgRigLayout(){
  const type = cgRigType();
  if(!CG_WORK.rigs[type] && CG_WORK.library && CG_WORK.library.rigs[type]) CG_WORK.rigs[type] = crRig(CG_WORK.library.rigs[type]);
  return CG_WORK.rigs[type];
}
function cgRigPose(anim){
  const rig = cgRigLayout();
  if(!rig || !anim) return null;
  return crPoseOn(rig,crSolve(rig,cg().rig.basis,cgRigType()),anim);
}
/* 2026-12-11: the mount under the rider, posed by a rig of its own built from
   its skeleton (crMountRig), its controllers in the same basis as his. */
function cgMountRig(){
  const m = armAnim().mount;
  if(!m || !m.data || !cgRigActive()) return null;
  if(!CG_WORK.mountRig || CG_WORK.mountRig.data !== m.data) CG_WORK.mountRig = {data:m.data,rig:crMountRig(m.data)};
  return CG_WORK.mountRig.rig;
}
function cgMountPose(m){
  const rig = cgMountRig();
  return rig && m && m.data === CG_WORK.mountRig.data ? crPoseOn(rig,crSolveMount(rig,cg().rig.basis),m.data) : null;
}
/* Every controller the bone list offers: the rider's, then the mount's. */
function cgBoneNames(){
  const mr = cgMountRig();
  return [...CG_BONES,...(mr ? mr.bones.filter(b => b.c === 'c').map(b => b.n) : [])];
}
const cgMountFk = name => { const mr = crIsMount(name) && cgMountRig(), i = mr ? mr.byName.get(name) : undefined; return i !== undefined && !!mr.bones[i].fk; };
const CG_MOUNT_POSE_KEYS = {standing:'cards.gen_mount_standing',rearing:'cards.gen_mount_rearing',galloping:'cards.gen_mount_galloping',charging:'cards.gen_mount_charging',trumpeting:'cards.gen_mount_trumpeting'};
/* A starter pose on the mount, the rider left as he is. */
function cgMountPoseApply(n){
  const mr = cgMountRig(), p = mr && crMountPoses(mr).find(x => x.n === n);
  if(!p) return;
  const r = cg().rig;
  r.basis = Object.assign(Object.fromEntries(Object.entries(r.basis).filter(([k]) => !crIsMount(k))),JSON.parse(JSON.stringify(p.b)));
  r.mountPick = n;
  cgFitChanged(); cgPaint();
}
/* The unit source's own model and animation state. ARM.anim is Armory's; while
   a unit is shown here it is held aside (CG_UNIT.held) and given back when
   Armory Studio, or its model here, is shown again. */
const CG_UNIT = {objects: [], unit: '', entry: '', mod: '', held: null, anim: null, units: null, q: ''};
function cgUnitAnimIn(){
  if(CG_UNIT.held) return;
  CG_UNIT.held = {anim: ARM.anim};
  ARM.anim = CG_UNIT.anim;
  armAnim();
  CG_UNIT.anim = ARM.anim;
}
function cgUnitAnimOut(){
  if(!CG_UNIT.held) return;
  CG_UNIT.anim = ARM.anim;
  ARM.anim = CG_UNIT.held.anim; CG_UNIT.held = null;
}
function cgSource(src){
  state.cgSrc = src; CG_WORK.view = null;
  if(src === 'armory') cgUnitAnimOut();
  CG_WORK.fit = null;
  renderCardGen();
}
/* model: one of the unit's armour_ug_models, its soldier model when none is given */
/* --- 2026-11-24: a card's session, kept per unit -----------------------------
   Everything the card maker holds for a unit's card (its model, pose, camera,
   lights, objects, copies, textures) is kept in this browser under the mod and
   the unit, saved as the card is drawn. Picking a unit that has one asks:
   Continue the earlier card, or Start anew (which forgets it). */
const CG_SESS_SKIP = new Set(['saved','give','err','poseNote','poseNote2']);
const cgSessKey = (mod, type) => 'cardgen_sess|' + mod + '|' + type;
function cgSessGet(mod, type){ try{ return JSON.parse(localStorage.getItem(cgSessKey(mod, type)) || 'null'); }catch(e){ return null; } }
function cgSessSave(){
  if(cgSrc() !== 'unit' || !CG_UNIT.unit || !CG_UNIT.objects.length) return;
  const c = cg(), keep = {};
  for(const [k, v] of Object.entries(c)) if(!CG_SESS_SKIP.has(k)) keep[k] = v;
  const rec = JSON.stringify({entry: CG_UNIT.entry, when: Date.now(), c: keep});
  try{ localStorage.setItem(cgSessKey(CG_UNIT.mod, CG_UNIT.unit), rec); }
  catch(e){
    // a picture for the ground can be too big for the browser's store: kept without it
    try{ keep.ground = {...keep.ground, pic: ''}; localStorage.setItem(cgSessKey(CG_UNIT.mod, CG_UNIT.unit), JSON.stringify({entry: CG_UNIT.entry, when: Date.now(), c: keep})); }catch(e2){}
  }
}
/* 2026-11-25: a new card can start from another unit's settings (camera,
   lights, pose, finish, size), not its model's own parts, copies or texture. */
const CG_COPY_SKIP = new Set([...CG_SESS_SKIP, 'unit', 'name', 'off', 'pick', 'oxf', 'gxf', 'dups', 'texFaction', 'crouch', 'mountAct', 'preset', 'animAct']);
function cgSessOthers(mod){
  const pre = cgSessKey(mod, ''), out = [];
  for(let i = 0; i < localStorage.length; i++){
    const k = localStorage.key(i);
    if(k && k.startsWith(pre)){ const s = cgSessGet(mod, k.slice(pre.length)); if(s) out.push({type: k.slice(pre.length), when: s.when || 0}); }
  }
  return out.sort((x, y) => y.when - x.when);
}
function cgSessCopyHtml(type){
  const rows = cgSessOthers(state.src).filter(r => r.type !== type);
  if(!rows.length) return '';
  return `<select class="mini" title="${ttA('cards.gen_sess_copy_title')}" onchange="CG_UNIT.copyFrom=this.value">
    <option value="">${tt('cards.gen_sess_copy_none')}</option>${rows.map(r => `<option value="${esc(r.type)}"${CG_UNIT.copyFrom === r.type ? ' selected' : ''}>${esc(tt('cards.gen_sess_copy_from', {unit: r.type}))}</option>`).join('')}</select>`;
}
function cgSessDrop(mod, type){ try{ localStorage.removeItem(cgSessKey(mod, type)); }catch(e){} }
/* how: 'continue' or 'new' from the picker's buttons; 'level' for another
   armour upgrade of the unit already shown. Left out (a double click), a unit
   with a session is shown in the picker to ask. */
async function cgUnitLoad(type, model, how){
  const mod = state.src, units = (CG_UNIT.units || {}).list || [];
  const u = units.find(x => x.type === type);
  if(!u) return;
  const sess = how === 'level' ? null : cgSessGet(mod, type);
  if(sess && !how){ CG_UNIT.picking = true; cgPaint(); cgUnitPeek(type, model); return; }
  // Start anew on a unit with a session: the defaults, not the last unit's settings
  if(how === 'new' && sess){ cgSessDrop(mod, type); state.cgUnit = {}; }
  const resume = how === 'continue' && sess;
  if(resume && !model) model = sess.entry;
  const entry = (model || cgUnitModel(u)).toLowerCase(), c = cg();
  CG_UNIT.unit = type; CG_UNIT.entry = entry; CG_UNIT.mod = mod; CG_UNIT.objects = []; CG_UNIT.picking = false; CG_WORK.view = null;
  c.unit = type; c.name = type.replace(/[^A-Za-z0-9_\-]/g, '_'); c.saved = null; c.give = null; c.err = ''; c.off = []; c.pick = {}; c.oxf = {};
  c.gxf = {}; c.dups = []; c.texFaction = ''; c.crouch = {};
  c.rig.autoFor = '';
  if(resume){ for(const [k, v] of Object.entries(sess.c || {})) if(!CG_SESS_SKIP.has(k)) c[k] = JSON.parse(JSON.stringify(v)); cg(); CG_WORK.fit = null; }
  const copy = !resume && CG_UNIT.copyFrom && CG_UNIT.copyFrom !== type ? cgSessGet(mod, CG_UNIT.copyFrom) : null;
  if(copy){
    for(const [k, v] of Object.entries(copy.c || {})) if(!CG_COPY_SKIP.has(k)) c[k] = JSON.parse(JSON.stringify(v));
    c.rig.autoFor = ''; cg(); CG_WORK.fit = null;
  }
  // 129: a run of cards gives each unit its preset (cgpreset.js)
  if(!resume && CG_UNIT.preset){ cgPreOnto(c, CG_UNIT.preset); CG_WORK.fit = null; }
  CG_UNIT.copyFrom = '';
  CG_WORK.boneSel = ''; CG_WORK.objSel = 0;
  cgPaint();
  const a = {kind: 'entry', mod, entry}, key = armAssetKey(a);
  const live = await armLoadAsset(a);
  if(CG_UNIT.unit !== type) return;
  if(!live || !live.view){ c.err = (live && live.err) || tt('cards.gen_unit_unreadable', {entry}); cgPaint(); return; }
  CG_UNIT.skins = live.view.skins || [];
  // 2026-11-24: the unit's owner wears his own sheet: a model's first one may be
  // another faction's (Mumakil's Elephant_Crew2 lists a generic sheet before Harad's)
  // 129: a run for a faction draws its units in that faction's sheet, where they have one
  if(!c.texFaction) c.texFaction = cgOwnerSkin(CG_UNIT.texFor ? {...u, factions: [CG_UNIT.texFor, ...(u.factions || [])]} : u);
  const objects = live.view.objects.map((ob, i) => ({id: -1 - i, src: [{asset: key, group: ob.index}], name: ob.name, mesh: ob.mesh,
    flag: ob.flag, t: [0, 0, 0], r: [0, 0, 0], s: [1, 1, 1]}));
  const extras = await cgExtras(u, mod, -5000);
  let crew = await cgCrewLoad(u, mod, entry);
  if(CG_UNIT.unit !== type) return;
  // the mount under the rider, the engine beside the crew
  cgBeside(objects, extras.filter(o => o.still !== 'mount'));
  if(!crew && u.engine) crew = await cgSiegeCrew(mod, entry, extras);
  if(CG_UNIT.unit !== type) return;
  CG_UNIT.crewKind = crew ? crew.kind : '';
  CG_UNIT.objects = objects.concat(extras, crew ? crew.objects : []);
  // its own animations, in the held-aside state
  cgUnitAnimIn();
  ARM.anim = null; const an = armAnim(); CG_UNIT.anim = an; an.fromMod = mod; an.mountAct = c.mountAct || '';
  // played by the soldier line's skeletons, as the game does (cgRideEntry)
  const from = await cgRideEntry(u, entry);
  try{ an.list = await cgGet(`/api/model/anims?mod=${enc(mod)}&entry=${enc(from || entry)}`); }catch(e){ an.list = {error: errText(e)}; }
  if(ARM.anim !== an) return;
  an.from = from;
  if(crew){
    an.elephant = crew.kind === 'elephant';
    // the pose library has no driver's crouch or stance: a new elephant card
    // opens on Riding, the driver's own rider idle (cgPoseAnim)
    if(an.elephant && !resume && c.pose === 'rig') c.pose = 'riding';
    an.crew = await cgCrewAnim(mod, an.list, crew.kind);
    if(ARM.anim !== an) return;
    if(an.crew) an.crew.spots = crew.spots;
    an.crouch = await cgCrouchAnim(mod, [an.list, from ? await cgGet(`/api/model/anims?mod=${enc(mod)}&entry=${enc(entry)}`).catch(() => null) : null]);
    if(ARM.anim !== an) return;
    if(!resume || !(c.dups || []).some(d => typeof d.spot === 'number')) cgCrewSpots(crew);
  }
  const set = (an.list.sets || [])[0];
  an.skel = set ? ((c.gear === 'secondary' && set.secondary) || set.primary || set.secondary || '') : Object.keys(an.list.skeletons || {})[0] || '';
  an.set = set || null;
  an.mountFor = u.mount ? cgMountFor(mod, from || entry, u.mount.toLowerCase()) : null;
  CG_WORK.fit = null;
  await cgPreparePose();
  if(c.texFaction) await cgTexPick(c.texFaction);
  cgPaint();
}
/* 2026-11-24: a cavalry unit's mount and a siege unit's engine (2026-12-04: and
   a handler unit's animal, its descr_animals.txt model), standing still
   beside it (o.still: never posed by the soldier's animation). The mount is its
   descr_mount.txt model, the engine its descr_engines.txt mesh as the unit
   editor's preview draws it (editor.js, edPrevEngineLoad). */
async function cgExtras(u, mod, base){
  const out = [], add = (live, key, kind, from) => live.view.objects.forEach((ob, i) => out.push({id: base - from - i, src: [{asset: key, group: ob.index}],
    name: ob.name, mesh: ob.mesh, flag: ob.flag, still: kind, t: [0, 0, 0], r: [0, 0, 0], s: [1, 1, 1]}));
  if(u.mount){
    const a = {kind: 'entry', mod, entry: u.mount.toLowerCase()}, live = await armLoadAsset(a);
    if(live && live.view && live.geo) add(live, armAssetKey(a), 'mount', 0);
  }
  if(u.engine){
    const live = await cgEngineLoad(mod, u.engine);
    if(live) add(live, live.key, 'engine', 500);
  }
  // 2026-12-04: a handler unit's animals (war dogs, pigs), beside their handlers
  if(u.animal){
    const a = {kind: 'entry', mod, entry: u.animal}, live = await armLoadAsset(a);
    if(live && live.view && live.geo) add(live, armAssetKey(a), 'animal', 1000);
  }
  return out;
}
async function cgEngineLoad(mod, name){
  const key = 'engine|' + mod + '|' + name.toLowerCase();
  CG_WORK.engines = CG_WORK.engines || new Map();
  if(!CG_WORK.engines.has(key)) CG_WORK.engines.set(key, (async () => {
    const sc = await cgGet(`/api/model/engine?mod=${enc(mod)}&engine=${enc(name)}`);
    if(!sc.mesh || !sc.mesh_exists) return null;
    const r = await fetch(`/api/model/engine_geometry?mod=${enc(mod)}&rel=${enc(sc.mesh)}`);
    if(!r.ok) return null;
    const geo = v3Parse(await r.arrayBuffer()), stem = sc.mesh.split('/').pop().replace(/\.mesh$/i, '');
    const live = {asset: {kind: 'engine', mod, entry: name}, key, geo, uScale: 1,
      view: {objects: geo.groups.map((g, i) => ({index: i, name: 'engine', mesh: stem + (geo.groups.length > 1 ? ' ' + (i + 1) : '')}))}};
    ARM.assets.set(key, live); armUpload(live);
    live.crew = sc.crew || [];
    if(sc.main){ try{ live.tex = armTexture(await armImage(`/model_texture?mod=${enc(mod)}&rel=${enc(sc.main)}`), 1); }catch(e){} }
    return live;
  })().catch(() => null));
  return CG_WORK.engines.get(key);
}
/* 2026-11-24: the unit's mount playing under its rider: its descr_mount.txt
   row (skeleton, rider_offset) and the action for the rider's slot, as
   armAnimMountLoad does for an Armory project. */
function cgMountFor(mod, rider, mount){
  let rows = null, list = null;
  return async slot => {
    if(!rows){ try{ rows = (await cgGet(`/api/model/mounts?mod=${enc(mod)}&entry=${enc(rider)}&mount=${enc(mount)}`)).mounts || []; }catch(e){ rows = []; } }
    const row = rows.find(r => (r.entry || '').toLowerCase() === mount);
    if(!row) return null;
    if(!list){ try{ list = await cgGet(`/api/model/anims?mod=${enc(mod)}&entry=${enc(mount)}`); }catch(e){ return null; } }
    const sk = ((list && list.skeletons) || {})[(row.skeleton || '').toLowerCase()];
    const r = sk && armAnimMountRow(sk.actions, slot);
    if(!r) return null;
    let data;
    try{ data = await api.get(`/api/model/anim?mod=${enc(mod)}&${r.rel ? `rel=${enc(r.rel)}` : `pack=${enc(r.path)}`}&skel=${enc(row.skeleton)}` + (r.slot != null ? `&slot=${r.slot}` : '')); }
    catch(e){ return null; }
    if(!data || data.error || !data.bones) return null;
    return {key: armAssetKey({kind: 'entry', mod, entry: mount}), data, bind: v3aBind(data), travel: v3aTravel(data),
            hub: data.bones.findIndex(b => b.parent === 0), offset: row.offset || [0, 0, 0]};
  };
}
/* 2026-11-24: a model that did not come ("Failed to fetch") asked for again:
   armLoadAsset tries four times itself, this is the button after that. */
function cgRetry(type, entry, peek){
  for(const [key, live] of ARM.assets) if(!live.loading && !live.geo) ARM.assets.delete(key);
  if(CG_WORK.engines) for(const [key] of CG_WORK.engines) CG_WORK.engines.delete(key);
  if(peek) cgUnitPeek(type, entry); else cgUnitLoad(type, entry, 'level');
}
/* An API read tried again a few times before it counts as failed. */
async function cgGet(url){
  for(let i = 0; ; i++){
    try{ return await api.get(url); }
    catch(e){ if(i >= 3 || e && (e.deliberate || e.retried)) throw e; await new Promise(ok => setTimeout(ok, 500 * (i + 1))); }
  }
}
/* Beside the unit, on the same ground, clear of it. */
function cgBeside(objects, extras){
  const a = armBounds(objects), b = armBounds(extras);
  if(!a || !b) return;
  const t = [a[1][0] - b[0][0] + 0.3, a[0][1] - b[0][1], (a[0][2] + a[1][2] - b[0][2] - b[1][2]) / 2];
  for(const o of extras) o.t = t.slice();
}
/* The unit picker: the shared one (unitpick.js), as the unit editor's cards;
   a click shows the unit, a double click takes it. */
function cgUnitPickHtml(){
  return upkHtml('cgUnit', (CG_UNIT.units || {}).list || [], {tiles: true, model: cgUnitModel, facName: cgFac, current: (CG_UNIT.peek || {}).type,
    onPeek: type => cgUnitPeek(type), onPick: type => cgUnitLoad(type)});
}
function cgUnitRows(){ const st = UPK.get('cgUnit'); if(st) st.opts.current = (CG_UNIT.peek || {}).type; upkRows('cgUnit'); }
const cgPicking = () => cgSrc() === 'unit' && (CG_UNIT.picking || !CG_UNIT.unit);
/* 2026-11-23: a unit picked from the list is shown first, turning in 3D where
   the HD view stands, and taken with Use this unit (or a double click). */
async function cgUnitPeek(type, model){
  const u = ((CG_UNIT.units || {}).list || []).find(x => x.type === type);
  if(!u) return;
  const mod = state.src, entry = (model || cgUnitModel(u)).toLowerCase(), a = {kind: 'entry', mod, entry}, key = armAssetKey(a);
  const old = CG_UNIT.peek || {};
  const pk = CG_UNIT.peek = {type, entry, info: u, objects: [], yaw: old.yaw != null ? old.yaw : 0.5, pitch: old.pitch != null ? old.pitch : 0.12, loading: true, err: '',
    zoom: old.type === type ? old.zoom : 1, pan: old.type === type ? old.pan : null};
  // the docked viewer reads the model itself
  if(cgPeekDocked(pk)) pk.loading = false;
  cgUnitRows(); cgPeekPaint();
  if(cgPeekDocked(pk)) return;
  const live = await armLoadAsset(a);
  if(CG_UNIT.peek !== pk) return;
  pk.loading = false;
  if(!live || !live.view){ pk.err = (live && live.err) || tt('cards.gen_unit_unreadable', {entry}); cgPeekPaint(); return; }
  const seen = new Set();
  const one = list => list.filter(o => { const k = cgPartKey(o); if(seen.has(k)) return false; seen.add(k); return true; });
  pk.objects = one(live.view.objects.map((ob, i) => ({id: -100000 - i, src: [{asset: key, group: ob.index}], name: ob.name, mesh: ob.mesh, t: [0, 0, 0], r: [0, 0, 0], s: [1, 1, 1]})));
  cgPeekPaint();
  // its mount or engine beside it, once they come
  const extras = one(await cgExtras(u, mod, -200000));
  if(CG_UNIT.peek !== pk || !extras.length) return;
  cgBeside(pk.objects, extras); pk.objects = pk.objects.concat(extras);
  cgPeekPaint();
}
function cgPeekHtml(){
  return `<div class="cgpeek"><div class="armexprow" id="cgPeekHead"></div><canvas id="cgPeek" hidden></canvas><div id="cgPeekV3" class="cgpeekv3" hidden></div>
    <p class="count cgpeekhint">${tt('cards.gen_peek_hint')}</p></div>`;
}
/* 2026-11-24: one viewer. The unit is shown in the Models viewer (viewer3d.js)
   docked here, Mounted or not: Mounted only sets him on his mount in the
   viewer already open, the mount read in the background beforehand, so it is
   there at once. A siege unit keeps the plain turning view, which sets its
   engine beside the crew. */
const cgPeekDocked = pk => !!(pk && pk.info && !pk.info.engine && typeof v3Mount === 'function');
const cgPeekLive = () => typeof v3 !== 'undefined' && v3 && v3.host === 'cgPeekV3' ? v3 : null;
const cgSleep = ms => new Promise(ok => setTimeout(ok, ms));
/* 2026-11-24: whose skeletons play the unit. In the game every soldier is
   played by the first skeleton row of the EDU soldier line's model
   (unit_cavalry.cpp link_skeletons, m_soldier_data.m_ModelBattle);
   armour_ug_models only picks the mesh he wears. So Mumakil (soldier line
   Turkish_Archers, a longbowman's skeleton) stand on the mumak, its driver
   too, while Great Beasts (gorgoroth_beast_riders, a rider's skeleton with
   er_stand_a_idle) have the driver crouched on its neck; and Territorial
   Cavalry's upgrade models, with a foot skeleton row only, ride by
   pinnath_cavalry's. The soldier line's model when it is another entry and
   modeldb has it, else '' (the model's own). */
function cgRideEntry(u, entry){
  entry = (entry || '').toLowerCase();
  const soldier = ((u && u.soldier) || '').toLowerCase();
  if(!soldier || soldier === entry) return Promise.resolve('');
  const memo = CG_WORK.rideMemo = CG_WORK.rideMemo || new Map(), key = state.src + '|' + soldier;
  if(!memo.has(key)) memo.set(key, cgGet(`/api/model/anims?mod=${enc(state.src)}&entry=${enc(soldier)}`)
    .then(l => (l.sets || []).length ? soldier : '', () => ''));
  return memo.get(key);
}
async function cgPeekV3(pk){
  const from = await cgRideEntry(pk.info, pk.entry);
  if(CG_UNIT.peek !== pk) return;
  pk.from = from; cgPeekHead();
  await v3Mount('cgPeekV3', state.src, pk.entry, from, cgOwnersOf(pk.info));
  if(CG_UNIT.peek !== pk || !cgPeekLive()) return;
  // the owner's own sheet, as the card (cgOwnerSkin)
  const v = cgPeekLive(), skins = (v.info && v.info.skins) || [], f = cgOwnerSkin(pk.info, skins);
  const at = f ? skins.findIndex(k => (k.factions || []).map(x => x.toLowerCase()).includes(f)) : -1;
  if(at > 0 && v.skin !== at) v3SetSkin(at);
  cgPeekHead();
  if(CG_UNIT.mounted) await cgPeekRide(pk); else cgPeekPreload(pk);
}
/* The viewer's actions list, or its mounts list, once it has come. */
async function cgPeekWait(pk, ready){
  for(let i = 0; i < 100; i++){
    const v = cgPeekLive();
    if(CG_UNIT.peek !== pk || !v) return null;
    if(ready(v)) return v;
    await cgSleep(150);
  }
  return null;
}
/* The unit's mount read while he stands, so Mounted has it at once; the view
   kept where it was. */
async function cgPeekPreload(pk){
  let v = await cgPeekWait(pk, v => v.anim && v.anim.list);
  if(v) cgPeekMountEnsure(pk, v);
  v = v && await cgPeekWait(pk, v => !v.anim.mount || v.anim.mount.list || v.anim.mount.err);
  const m = v && v.anim.mount;
  if(!m || !m.list || m.x || m.on || CG_UNIT.mounted) return;
  cgPeekMountPick(pk, m);
  const keep = [v.centre.slice(), v.dist];
  pk.preload = v3AnimMountLoad();
  await pk.preload;
  if(cgPeekLive() === v && !m.on){ v.centre = keep[0]; v.dist = keep[1]; m.framed = false; }
}
/* 2026-11-24: a man whose skeleton set rides nothing (Mumakil's soldier line,
   a longbowman's) is seated all the same on his unit's mount, as the game
   seats him: the viewer offers mounts only to a riding set, so the unit's own
   is read here (descr_mount.txt by its type). */
function cgPeekMountEnsure(pk, v){
  const a = v.anim, want = pk.info.mount;
  if(a.mount || !want || pk.info.engine) return;
  const m = a.mount = {on: false, list: null, pick: 0, x: null, data: null, err: ''};
  cgGet(`/api/model/mounts?mod=${enc(state.src)}&entry=${enc(pk.from || pk.entry)}&mount=${enc(want)}`)
    .then(r => { if(a.mount === m){ m.list = r; v3AnimPanel(); } })
    .catch(e => { if(a.mount === m){ m.err = errText(e); v3AnimPanel(); } });
}
function cgPeekMountPick(pk, m){
  const want = (pk.info.mount || '').toLowerCase(), rows = (m.list || {}).mounts || [];
  const at = rows.findIndex(r => (r.type || '').toLowerCase() === want || (r.entry || '').toLowerCase() === want);
  if(at >= 0 && at !== m.pick){ m.pick = at; m.x = null; m.data = null; }
}
/* Mounted on or off, in the viewer already open. */
async function cgPeekRide(pk){
  const v = await cgPeekWait(pk, v => v.anim && v.anim.list);
  if(!v) return;
  const a = v.anim;
  if(!CG_UNIT.mounted){
    if(a.mount && a.mount.on) v3AnimMountOn(false);
    // 2026-11-25: off the horse he plays his foot set again, not the rider's actions
    let foot = (a.list.sets || []).findIndex(x => (x.mount || 'none').toLowerCase() === 'none');
    // a rider with no foot set (most cavalry): the foot skeleton that carries
    // his weapon, added to the list as a set of its own
    const rider = ((a.list.sets || [])[a.set] || {}).primary;
    if(foot < 0 && rider){
      const r = await cgGet(`/api/model/foot_set?mod=${enc(state.src)}&skel=${enc(rider)}`).catch(() => null);
      if(cgPeekLive() !== v || CG_UNIT.mounted || !r || !r.set) return;
      Object.assign(a.list.skeletons, r.skeletons);
      foot = a.list.sets.push(r.set) - 1;
    }
    if(foot >= 0 && foot !== a.set){
      v3AnimSet(foot);
      const acts = ((v3AnimSk() || {}).actions || []).filter(x => x.playable);
      const row = ['stand_a_idle', 'stand_idle', 'idle'].map(n => acts.find(x => x.action.toLowerCase() === n)).find(Boolean) || acts[0];
      if(row && cgPeekLive() === v) await v3AnimPick(v3AnimKey(row));
    }
    return;
  }
  cgPeekMountEnsure(pk, v);
  // its actions read, none a rider's, and no mount of its unit's: nothing to carry him
  if(!a.mount){ pk.noRide = true; cgPeekHead(); return; }
  if(pk.preload) await pk.preload;
  if(!await cgPeekWait(pk, () => a.mount.list || a.mount.err) || !a.mount.list) return;
  const m = a.mount;
  cgPeekMountPick(pk, m);
  // the viewer carries him only while a riding action plays: his mounted
  // skeleton set and its standing idle
  const si = (a.list.sets || []).findIndex(x => (x.mount || 'none').toLowerCase() !== 'none');
  if(si >= 0 && si !== a.set) v3AnimSet(si);
  const acts = ((v3AnimSk() || {}).actions || []).filter(x => x.playable);
  // an elephant's driver: his rider idle (cgCrewLoad)
  const beast = (((m.list.mounts || [])[m.pick] || {})['class'] || '').toLowerCase() === 'elephant';
  const row = [...(beast ? ['er_stand_a_idle'] : []), 'stand_a_idle', 'stand_idle', 'idle'].map(n => acts.find(x => x.action.toLowerCase() === n)).find(Boolean) || acts[0];
  if(row && (!a.data || beast && a.key !== v3AnimKey(row))) await v3AnimPick(v3AnimKey(row));
  if(cgPeekLive() !== v || !CG_UNIT.mounted || m.on) return;
  if(!m.x){ v3AnimMountOn(true); return; }
  m.on = true; m.framed = false;
  await v3AnimMountAction();
  if(cgPeekLive() !== v) return;
  v3AnimFrameMounted(); a.dirty = true; v3AnimPanel();
}
function cgPeekMount(on){
  CG_UNIT.mounted = !!on; cgPeekHead();
  const pk = CG_UNIT.peek;
  if(cgPeekDocked(pk) && cgPeekLive()) cgPeekRide(pk); else cgPeekPaint();
}
function cgPeekHead(){
  const head = document.getElementById('cgPeekHead');
  if(!head) return;
  const pk = CG_UNIT.peek, u = pk && pk.info;
  const t = pk && esc(JSON.stringify(pk.type));
  head.innerHTML = pk ? `<b>${esc(pk.type)}</b><span class="count">${esc(u.category)} · ${esc(u['class'])} · ${esc(pk.entry)}</span>
      ${cgUgSelect(u, pk.entry, `cgUnitPeek(${t},this.value)`)}<span style="flex:1"></span>
      ${pk.err ? `<button class="mini" onclick="cgRetry(${t},${esc(JSON.stringify(pk.entry))},true)">${tt('cards.gen_retry')}</button>` : ''}
      ${pk.from ? `<span class="count" title="${ttA('cards.gen_peek_borrow_title')}">${tt('cards.gen_peek_borrow', {entry: esc(pk.from)})}</span>` : ''}
      ${pk.noRide && CG_UNIT.mounted ? `<span class="count">${tt('cards.gen_peek_no_ride')}</span>` : ''}
      ${cgPeekDocked(pk) ? cgPeekTexHtml() + `<button class="mini" title="${ttA('cards.gen_tex_reload_title')}" onclick="cgPeekTexReload()">${tt('cards.gen_tex_reload')}</button>` : ''}
      ${u.mount ? `<button class="mini${CG_UNIT.mounted ? ' on' : ''}" title="${ttA('cards.gen_peek_mounted_title')}" onclick="cgPeekMount(${!CG_UNIT.mounted})">${tt('cards.gen_peek_mounted')}</button>` : ''}
      ${CG_UNIT.unit ? `<button class="mini" onclick="CG_UNIT.picking=false;cgPaint()">${tt('cards.gen_peek_cancel')}</button>` : ''}
      ${cgSessGet(state.src, pk.type) ? `<span class="count">${tt('cards.gen_sess_found')}</span>
        <button class="primary" title="${ttA('cards.gen_sess_continue_title')}" onclick="cgUnitLoad(${t},null,'continue')">${tt('cards.gen_sess_continue')}</button>
        ${cgSessCopyHtml(pk.type)}<button title="${ttA('cards.gen_sess_new_title')}" onclick="cgUnitLoad(${t},${esc(JSON.stringify(pk.entry))},'new')">${tt('cards.gen_sess_new')}</button>`
      : `${cgSessCopyHtml(pk.type)}<button class="primary" onclick="cgUnitLoad(${t},${esc(JSON.stringify(pk.entry))},'new')">${tt('cards.gen_peek_use')}</button>`}`
    : `<span class="count">${tt('cards.gen_peek_none')}</span>`;
}
function cgPeekPaint(){
  const canvas = document.getElementById('cgPeek'), dock = document.getElementById('cgPeekV3');
  if(!canvas || !dock) return;
  cgPeekHead();
  const pk = CG_UNIT.peek, docked = cgPeekDocked(pk);
  canvas.hidden = docked; dock.hidden = !docked;
  if(docked){
    // a repaint of the page leaves the viewer an empty host: mounted again
    if(cgPeekLive() && !dock.firstChild){ v3Stop(); v3 = null; }
    if(dock.dataset.entry !== pk.type + '|' + pk.entry || !cgPeekLive()){ dock.dataset.entry = pk.type + '|' + pk.entry; cgPeekV3(pk); }
    return;
  }
  if(dock.dataset.entry){ dock.dataset.entry = ''; if(cgPeekLive()){ v3Stop(); v3 = null; } dock.innerHTML = ''; }
  const box = canvas.getBoundingClientRect(), ratio = Math.min(2, devicePixelRatio || 1);
  const w = Math.max(64, Math.round(box.width * ratio)), h = Math.max(64, Math.round(box.height * ratio));
  if(canvas.width !== w || canvas.height !== h){ canvas.width = w; canvas.height = h; }
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#353d47'; ctx.fillRect(0, 0, w, h);
  cgPeekWire(canvas);
  const say = text => { ctx.fillStyle = '#c9d1d9'; ctx.font = `${14 * ratio}px sans-serif`; ctx.textAlign = 'center'; ctx.fillText(text, w / 2, h / 2); };
  if(!pk) return;
  if(pk.loading) return say(tt('armory.reading'));
  if(pk.err) return say(pk.err);
  const b = armBounds(pk.objects);
  if(!b) return;
  const [lo, hi] = b, pan = pk.pan || [0, 0, 0], target = [-(lo[0] + hi[0]) / 2 + pan[0], (lo[1] + hi[1]) / 2 + pan[1], (lo[2] + hi[2]) / 2 + pan[2]];
  // across the ground its diagonal, so a mount or engine beside it fits at any turn
  const size = Math.max(hi[1] - lo[1], Math.hypot(hi[0] - lo[0], hi[2] - lo[2]) * h / w) * 0.62 / 0.42;
  const dist = Math.max(0.05, size * 1.1 / (pk.zoom || 1));
  pk.span = 2 * dist * Math.tan(0.375) / h * ratio;      // the world across one CSS pixel, for a pan
  const eye = [target[0] + dist * Math.cos(pk.pitch) * Math.sin(pk.yaw), target[1] + dist * Math.sin(pk.pitch), target[2] + dist * Math.cos(pk.pitch) * Math.cos(pk.yaw)];
  const cam = {proj: v3Perspective(0.75, w / h, dist / 100, dist * 10), view: v3LookAt(eye, target, [0, 1, 0])};
  if(!armRender(pk.objects, w, h, cam, {plain: true, bg: [0.21, 0.24, 0.28]})) return;
  ctx.drawImage(ARM.glCanvas, 0, 0, w, h, 0, 0, w, h);
}
function cgTexturesIn(){
  if(!cgHere() || CG_WORK.texTimer) return;
  CG_WORK.texTimer = setTimeout(() => { CG_WORK.texTimer = 0; if(!cgHere()) return; if(cgPicking()) cgPeekPaint(); else cgDraw(); }, 120);
}
function cgPeekWire(canvas){
  if(canvas.dataset.wired) return;
  canvas.dataset.wired = '1';
  let last = null, pan = false;
  // 2026-11-24: a left drag turns it, a right (or middle) drag moves it
  canvas.addEventListener('pointerdown', e => { last = [e.clientX, e.clientY]; pan = e.button !== 0; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener('pointermove', e => {
    const pk = CG_UNIT.peek;
    if(!last || !pk) return;
    const dx = e.clientX - last[0], dy = e.clientY - last[1];
    if(pan){
      const s = pk.span || 0.005, right = [Math.cos(pk.yaw), 0, -Math.sin(pk.yaw)];
      const up = [-Math.sin(pk.pitch) * Math.sin(pk.yaw), Math.cos(pk.pitch), -Math.sin(pk.pitch) * Math.cos(pk.yaw)];
      pk.pan = (pk.pan || [0, 0, 0]).map((v, k) => v - right[k] * dx * s + up[k] * dy * s);
    }else{
      // Armory Studio's turn: a drag right swings the eye left round the model
      pk.yaw -= dx * 0.0035;
      pk.pitch = Math.max(-1.4, Math.min(1.4, pk.pitch + dy * 0.0035));
    }
    last = [e.clientX, e.clientY]; cgPeekPaint();
  });
  canvas.addEventListener('dblclick', () => { const pk = CG_UNIT.peek; if(pk){ pk.pan = null; pk.zoom = 1; cgPeekPaint(); } });
  canvas.addEventListener('pointerup', () => { last = null; });
  canvas.addEventListener('contextmenu', e => e.preventDefault());
  canvas.addEventListener('wheel', e => { const pk = CG_UNIT.peek; if(!pk) return; e.preventDefault(); pk.zoom = Math.max(0.3, Math.min(8, (pk.zoom || 1) * Math.exp(-e.deltaY * 0.0015))); cgPeekPaint(); }, {passive: false});
}
function cgSourceHtml(){
  const src = cgSrc();
  let html = `<div class="armexprow">
      <button class="mini${src === 'unit' ? ' on' : ''}" onclick="cgSource('unit')">${tt('cards.gen_src_unit')}</button>
      <button class="mini${src === 'armory' ? ' on' : ''}" onclick="cgSource('armory')">${tt('cards.gen_src_armory')}</button>
      ${src === 'armory' ? `<span style="flex:1"></span><button class="mini" onclick="setAppMode('armory')">${tt('cards.gen_back_armory')}</button>` : ''}</div>`;
  if(src === 'unit'){
    html += `<div class="armexprow"><b>${CG_UNIT.unit ? esc(CG_UNIT.unit) : `<span class="count">${tt('armory.exp_unit_none')}</span>`}</b>
        ${CG_UNIT.entry ? `<span class="count">${esc(CG_UNIT.entry)}</span>` : ''}
        ${CG_UNIT.unit ? `<button class="mini${CG_UNIT.picking ? ' on' : ''}" onclick="cgUnitChange()">${tt('armory.exp_unit_change')}</button>` : ''}</div>
      ${cgUgHtml()}`;
    if(cgPicking()) html += cgUnitPickHtml();
  }else html += `<div class="count">${tt('cards.gen_src_armory_note')}</div>`;
  return cgSec('source', tt('cards.gen_source_legend'), html) + (src === 'unit' ? cgSessHtml() : '');
}
/* 2026-11-24: the sessions, in sight: Save session for the unit shown (it is
   saved as the card is drawn too), and this mod's recent ones, newest first,
   each continued with a click or forgotten. */
function cgSessList(){
  const pre = cgSessKey(state.src, ''), out = [];
  try{
    for(let i = 0; i < localStorage.length; i++){
      const k = localStorage.key(i);
      if(!k || !k.startsWith(pre)) continue;
      const v = JSON.parse(localStorage.getItem(k) || 'null');
      if(v) out.push({type: k.slice(pre.length), entry: v.entry || '', when: v.when || 0});
    }
  }catch(e){}
  return out.sort((a, b) => b.when - a.when);
}
function cgSessHtml(){
  const list = cgSessList(), q = v => esc(JSON.stringify(v));
  const ago = t => { const m = Math.round((Date.now() - t) / 60000); return m < 60 ? tt('cards.gen_sess_min', {n: Math.max(1, m)}) : m < 1440 ? tt('cards.gen_sess_hours', {n: Math.round(m / 60)}) : tt('cards.gen_sess_days', {n: Math.round(m / 1440)}); };
  const rows = list.slice(0, 12).map(x => `<div class="cgsessrow${x.type === CG_UNIT.unit ? ' on' : ''}">
      <img loading="lazy" onerror="iconRetry(this)" src="${iconUrl(state.src, x.type, 'card')}" alt="">
      <span class="cgsessname"><b>${esc(x.type)}</b><span class="count">${esc(x.entry)} · ${ago(x.when)}</span></span>
      <button class="mini" onclick="cgUnitLoad(${q(x.type)},null,'continue')">${tt('cards.gen_sess_continue')}</button>
      <button class="mini" title="${ttA('cards.gen_sess_forget')}" onclick="cgSessForget(${q(x.type)})">✕</button></div>`).join('');
  return cgSec('sessions', tt('cards.gen_sess_head'), `${CG_UNIT.unit && CG_UNIT.objects.length ? `<div class="armexprow"><button class="mini" onclick="cgSessSaveNow()">${tt('cards.gen_sess_save')}</button>
      <span class="count">${tt('cards.gen_sess_auto')}</span></div>` : ''}
    ${rows || `<p class="count">${tt('cards.gen_sess_none')}</p>`}`);
}
function cgSessSaveNow(){ cgSessSave(); toast(tt('cards.gen_sess_saved', {unit: CG_UNIT.unit})); cgPaint(); }
function cgSessForget(type){ cgSessDrop(state.src, type); cgPaint(); }
/* 2026-11-24: which of the unit's armour upgrade models the card is of. */
function cgUgHtml(){
  const u = ((CG_UNIT.units || {}).list || []).find(x => x.type === CG_UNIT.unit);
  if(!u || CG_UNIT.picking) return '';
  return cgUgSelect(u, CG_UNIT.entry, `cgUnitLoad(${esc(JSON.stringify(u.type))},this.value,'level')`) + cgTexHtml()
    + `<div class="armexprow"><button class="mini" title="${ttA('cards.gen_tex_reload_title')}" onclick="cgTexReload()">${tt('cards.gen_tex_reload')}</button></div>`;
}
/* 2026-11-24: every model's sheets read again, by hand (each is asked for a
   few times by itself first, armLoadSkin). */
async function cgTexReload(){
  toast(tt('cards.gen_tex_reloading'));
  await cgSkinsLoad(cg().texFaction);
  cgDraw();
}
/* Every loaded model of the card in the faction's sheets: the unit's own by
   its skins (cgSkinOf), and 2026-12-06 its mount, animals and crew too, each
   by its own entry's skin for that faction (v3SkinFor), else its first. */
function cgSkinsLoad(f){
  const own = armAssetKey({kind: 'entry', mod: CG_UNIT.mod, entry: CG_UNIT.entry});
  const keys = new Set([own, ...cgAllObjects().map(o => ((o.src || [])[0] || {}).asset).filter(Boolean)]);
  return Promise.all([...keys].map(k => {
    const live = ARM.assets.get(k);
    if(!live || !live.asset || live.asset.kind !== 'entry' || !live.view) return null;
    const skin = k === own ? cgSkinOf(f) : Math.max(0, v3SkinFor(live.view.skins, f ? [f] : []));
    return armLoadSkin({...live.asset, skin}, live);
  }));
}
function cgPeekTexReload(){
  const v = cgPeekLive();
  if(!v) return;
  v3LoadSkin(v3Gen);
  const m = v.anim && v.anim.mount, skin = m && m.x && v3AnimMountSkin(m.x.info);
  if(skin) v3AnimExtraSkin(m.x, skin, v);
}
/* 2026-11-24: whose textures the model wears. A model lists a texture per
   group of factions (its modeldb skins); the faction picked here wears its
   own, and comes first when the card is saved. */
function cgTexHtml(){
  const skins = (CG_UNIT.skins || []).filter(k => k.exists !== false);
  if(skins.length < 2) return '';
  const c = cg();
  // 2026-11-25: one choice a texture, its factions said beside it, not every faction a choice
  const at = c.texFaction ? cgSkinOf(c.texFaction) : -1;
  // 2026-12-21: a choice stands for the unit's owner wearing that sheet, else its first
  // faction: the mount follows it, and SSHIM's kievan_rus horse is not hungary's (D44E19)
  const owners = cgOwnersOf(((CG_UNIT.units || {}).list || []).find(x => x.type === CG_UNIT.unit) || {});
  const rep = k => owners.find(f => k.factions.some(x => x.toLowerCase() === f)) || k.factions[0];
  return cgField(tt('cards.gen_tex'), `<select onchange="cgTexPick(this.value)"><option value="">${tt('cards.gen_tex_default')}</option>
    ${(CG_UNIT.skins || []).map((k,i) => k.exists === false || !(k.factions || []).length ? '' : `<option value="${esc(rep(k))}"${at === i ? ' selected' : ''}>${esc(cgTexLabel(k, i))}</option>`).join('')}</select>`, tt('cards.gen_tex_title'));
}
/* "Texture 2: england, france, ..." */
function cgTexLabel(k, i){
  const f = k.factions || [];
  return `${tt('cards.gen_tex_n',{n:i+1})}: ${f.slice(0, 6).join(', ')}${f.length > 6 ? ` +${f.length - 6}` : ''}`;
}
/* The preview's texture, in the unit picker: the viewer's skins, one a texture. */
function cgPeekTexHtml(){
  const v = cgPeekLive(), skins = (v && v.info && v.info.skins) || [];
  if(skins.filter(k => k.exists).length < 2) return '';
  return `<select class="mini" aria-label="${ttA('cards.gen_tex')}" title="${ttA('cards.gen_tex_title')}" onchange="v3SetSkin(this.value)">${skins.map((k,i) => k.exists
    ? `<option value="${i}"${v.skin === i ? ' selected' : ''}>${esc(cgTexLabel(k, i))}</option>` : '').join('')}</select>`;
}
const cgSkinOf = f => f ? Math.max(0, (CG_UNIT.skins || []).findIndex(k => (k.factions || []).includes(f))) : 0;
/* The first of the unit's owners (rebels and mercenaries last) that a sheet of
   the model lists, '' when only one sheet is drawn. */
const cgOwnersOf = u => ((u && u.factions) || []).map(f => f.toLowerCase()).sort((x, y) => Number(['slave','merc'].includes(x)) - Number(['slave','merc'].includes(y)));
function cgOwnerSkin(u, skins){
  skins = (skins || CG_UNIT.skins || []).filter(k => k.exists !== false);
  if(skins.length < 2) return '';
  const owners = cgOwnersOf(u);
  return owners.find(f => skins.some(k => (k.factions || []).map(x => x.toLowerCase()).includes(f))) || '';
}
async function cgTexPick(f){
  const c = cg(); c.texFaction = f; c.give = null;
  await cgSkinsLoad(f);
  cgDraw();
}
/* armour_ug_models lists a model per upgrade level from 0. 2026-11-24: only
   those are offered and loaded; the soldier line's model only for a unit with
   no such list. One model at every level: the list greyed out, and said so.
   Also in the unit picker's 3D view. */
const cgUnitModel = u => ((u.ug || [])[0] || u.soldier || '');
function cgUgSelect(u, current, onchange){
  const ug = (u.ug || []).map(m => m.toLowerCase()), soldier = (u.soldier || '').toLowerCase();
  const models = ug.length ? ug.map((m,i) => [m, tt('cards.gen_ug_level',{level:i})]) : soldier ? [[soldier, tt('cards.gen_ug_base')]] : [];
  if(!models.length) return '';
  const same = new Set(models.map(m => m[0])).size < 2, at = models.findIndex(m => m[0] === current);
  return cgField(tt('cards.gen_ug'), `<select${same ? ' disabled' : ''} onchange="${onchange}">${models.map(([m,label],i) =>
    `<option value="${esc(m)}"${i === at ? ' selected' : ''}>${esc(label)} · ${esc(m)}</option>`).join('')}</select>${same ? `<span class="count">${tt('cards.gen_ug_same')}</span>` : ''}`);
}
/* 2026-11-24: a label beside its drop-down, not round it: a <label> round a
   <select> opened it from a click anywhere along the row. */
function cgField(label, inner, title){
  return `<div class="cgfield"${title ? ` title="${esc(title)}"` : ''}><span>${label}</span>${inner}</div>`;
}
function cgUnitChange(){
  CG_UNIT.picking = !CG_UNIT.picking;
  if(CG_UNIT.picking && CG_UNIT.unit && (!CG_UNIT.peek || CG_UNIT.peek.type !== CG_UNIT.unit)) cgUnitPeek(CG_UNIT.unit);
  cgPaint();
}
async function renderCardGen(){
  const serial = ++CG_WORK.serial, mod = state.src;
  if(cgSrc() === 'unit'){
    if(CG_UNIT.mod && CG_UNIT.mod !== mod){ CG_UNIT.objects = []; CG_UNIT.unit = ''; CG_UNIT.entry = ''; CG_UNIT.anim = null; }
    if(!CG_UNIT.units || CG_UNIT.units.mod !== mod){
      try{ CG_UNIT.units = {mod, list: (await api.get('/api/armory/templates?mod=' + enc(mod))).units || []}; }
      catch(e){ CG_UNIT.units = {mod, list: []}; }
    }
    if(CG_UNIT.unit) cgUnitAnimIn();
  }else cgUnitAnimOut();
  if(cgHere()) main.innerHTML = bmdbTabsHtml(tt('cards.data_ui_units_data_ui_unit')) + cardsSubTabsHtml() + `<div class="armempty">${tt('armory.reading')}</div>`;
  try{
    await armEnsureLoaded(); await ARM.loading;
    const reads = [];
    if(CG_WORK.mod !== mod){
      CG_WORK.mod = mod; CG_WORK.sizes = null;
      reads.push(api.get('/api/armory/card_sizes?mod=' + enc(mod)).then(r => { if(CG_WORK.mod === mod) CG_WORK.sizes = r; }).catch(() => {}));
    }
    if(!CG_WORK.library) reads.push(api.get('/api/armory/poses').then(r => { CG_WORK.library = r; }).catch(() => {}));
    if(CG_PRE.mod !== mod) reads.push(cgPreLoad(mod));
    if(!CG_WORK.saved) reads.push(api.get('/api/armory/poses/saved').then(r => { CG_WORK.saved = r.poses || []; }).catch(() => {}));
    await Promise.all(reads);
    if(serial !== CG_WORK.serial || !cgHere() || state.src !== mod) return;
    if(cg().fit.auto) CG_WORK.fit = null;
    if(cgObjects().length && (cgSrc() === 'armory' || ARM.anim && ARM.anim.list)) await cgPreparePose();
    if(serial !== CG_WORK.serial || !cgHere() || state.src !== mod) return;
    cgPaint();
  }catch(e){ if(cgHere() && serial === CG_WORK.serial){ cg().err = errText(e); cgPaint(); } }
}
function cgSelectHtml(group, key, choices){
  const value = group ? cg()[group][key] : cg()[key];
  // a choice of null is a bar between groups of them
  return `<select onchange="cgSet('${group}','${key}',this.value,true)">${choices.map(([v,l]) => v == null ? '<option disabled>──────────</option>'
    : `<option value="${esc(v)}"${String(value) === String(v) ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select>`;
}
function cgCheckHtml(group,key,label){
  const value = group ? cg()[group][key] : cg()[key];
  return `<label class="armcheck"><input type="checkbox" ${value ? 'checked' : ''} onchange="cgSet('${group}','${key}',this.checked,true)">${tt(label)}</label>`;
}
function cgRange(group,key,label,min,max,step){
  const value = cg()[group][key];
  return `<label class="cgrange"><span>${tt(label)}</span><input type="range" min="${min}" max="${max}" step="${step}" value="${value}" data-cg-group="${group}" data-cg-key="${key}" oninput="cgSet('${group}','${key}',+this.value,false)"><span id="cgv_${group}_${key}">${Math.round(value*100)/100}</span></label>`;
}
function cgSizeHtml(){
  const c = cg(), sizes = CG_WORK.sizes || {};
  // 2026-11-23: a drop-down, not six radio buttons
  return cgSec('size', tt('cards.gen_size'), `<select title="${ttA('cards.gen_size_mod_title')}" onchange="cgSet('','size',this.value,true)">${['card','large','info','custom','modcard','modinfo'].map(k => {
    const unavailable = k === 'modcard' && !sizes.card || k === 'modinfo' && !sizes.info;
    return `<option value="${k}"${c.size === k ? ' selected' : ''}${unavailable ? ' disabled' : ''}>${unavailable ? tt('cards.gen_size_mod_none',{size:tt(CG_SIZE_KEYS[k])}) : tt(CG_SIZE_KEYS[k])}</option>`;
  }).join('')}</select>
    ${c.size === 'custom' ? `<div class="armexprow"><input class="armnum" type="number" min="8" value="${c.w}" onchange="cgSet('','w',Math.max(8,+this.value),true)"> × <input class="armnum" type="number" min="8" value="${c.h}" onchange="cgSet('','h',Math.max(8,+this.value),true)"></div>` : ''}
    ${cgField(tt('cards.gen_mult'), cgSelectHtml('','mult',[1,2,3,4].map(n => [n,String(n)])), tt('cards.gen_mult_title'))}
    ${cgField(tt('cards.gen_render_at'), cgSelectHtml('','ss',[10,15,20,25,30,35,40].map(n => [n,String(n) + '×'])))}`);
}
function cgPoseHtml(){
  const c = cg(), a = armAnim(), entries = cgSrc() === 'unit' ? [] : armAnimEntries(), skels = a.list && a.list.skeletons || {};
  const actions = (skels[a.skel.toLowerCase()] || {}).actions || [];
  return cgSec('pose', tt('cards.gen_pose'), `${cgSelectHtml('','pose',['rig','anim','tpose',null,'guard','brace','draw','riding','march'].map(x => x ? [x,tt(CG_POSE_KEYS[x])] : [null,'']))}
    ${cgSrc() === 'unit' ? '' : `<select onchange="cgEntry(this.value)"><option value="">${tt('cards.gen_pick_entry')}</option>`}${entries.map(e => `<option value="${esc(armAssetKey(e))}"${(armProj().anim || {}).asset === armAssetKey(e) ? ' selected' : ''}>${esc(armAssetLabel(e))}</option>`).join('')}${cgSrc() === 'unit' ? '' : '</select>'}
    ${Object.keys(skels).length ? `<select onchange="cgSkeleton(this.value)">${Object.keys(skels).map(s => `<option value="${esc(s)}"${s === a.skel.toLowerCase() ? ' selected' : ''}>${esc(s)}</option>`).join('')}</select>` : ''}
    ${c.pose === 'anim' ? `<select onchange="cgAction(this.value)">${actions.filter(x => x.playable).map(x => { const key = x.slot != null ? String(x.slot) : 'a:' + x.action; return `<option value="${esc(key)}"${a.key === key ? ' selected' : ''}>${esc(x.action)}</option>`; }).join('')}</select><input type="range" min="0" max="1000" value="${armAnimFrac()}" oninput="cgScrub(+this.value)">` : ''}
    ${c.pose === 'anim' && a.mount && (a.mountActs || []).length ? `<label class="cgmountact">${tt('cards.gen_mount_action')}<select onchange="cgMountAction(this.value)">
      <option value="">${tt('cards.gen_mount_action_match')}</option>${a.mountActs.map(x => `<option value="${esc(x)}"${a.mountAct === x ? ' selected' : ''}>${esc(x)}</option>`).join('')}</select></label>` : ''}
    <div class="count">${esc(c.poseNote || '')}</div><div class="count">${esc(c.poseNote2 || '')}</div>
    ${c.pose === 'rig' ? cgRigHtml() : ''}`) + (c.pose === 'rig' ? cgLibraryHtml() : '');
}
function cgRigHtml(){
  const r = cg().rig;
  return `<div class="cgrig">${cgField(tt('cards.gen_rig'), cgSelectHtml('rig','type',[['auto',tt('cards.gen_rig_auto',{rig:cgRigType()})],...['infantry','archer','dwarf'].map(t => [t,t])]))}
    <label class="armcheck" title="${ttA('cards.gen_two_hands_title')}"><input type="checkbox" ${((r.basis.Switch || {}).l || [0,0])[1] > 0 ? 'checked' : ''} onchange="cgTwoHands(this.checked)">${tt('cards.gen_two_hands')}</label>
    <button class="mini" onclick="cg().rig.basis={};cgFitChanged();cgPaint()">${tt('cards.gen_rig_reset')}</button>
    ${cgMountRig() ? cgField(tt('cards.gen_mount_pose'), `<select onchange="cgMountPoseApply(this.value)">${crMountPoses(cgMountRig()).map(p => `<option value="${esc(p.n)}"${r.mountPick === p.n ? ' selected' : ''}>${tt(CG_MOUNT_POSE_KEYS[p.n])}</option>`).join('')}</select>`) : ''}
    <div id="cgBone">${cgBoneHtml()}</div></div>`;
}
/* 2026-11-23: the pose library as pictures, each pose drawn on this model
   (cgPoseThumbs), as the Blender kit's asset browser shows them. */
/* 2026-11-24: a folder shows the poses in the folders under it too, IK Full
   the first shown; the head, legs, posture and Med2 skeleton folders are left
   out. Poses saved here (config/armory/poses.json) are in Saved. */
const CG_POSE_HIDE = /^(Med2 Skeletons|IK Bodyparts\/IK (Head|Legs|Posture))(\/|$)/;
/* 2026-11-24: the kit's Mounted folder is one long list (archers, crossbows,
   spears and the rest); it is split here by each pose's name, so a spear rider
   is not offered the bowmen's. */
const CG_MOUNT_SUB = [[/crossbow/i,'crossbow'],[/archer|bow/i,'archer'],[/javelin/i,'javelin'],[/spear|lance/i,'spears'],[/2h/i,'2h'],[/1h/i,'1h']];
function cgPoseSub(p){
  if(!/(^|\/)mounted$/i.test(p.c)) return p;
  const hit = CG_MOUNT_SUB.find(([re]) => re.test(p.n));
  return hit ? {...p, c: p.c + '/' + hit[1]} : p;
}
function cgLibPoses(){
  const lib = (CG_WORK.library || {}).poses || [], saved = CG_WORK.saved || [], m = CG_WORK.libMemo;
  if(m && m.lib === lib && m.saved === saved) return m.out;
  const out = [...lib.map(cgPoseSub),...saved];
  CG_WORK.libMemo = {lib, saved, out};
  return out;
}
/* The folders in the kit's order: IK Full, the dwarves', the orcs', then the
   body parts, the saved poses last. */
function cgFolderRank(c){
  const top = c.split('/')[0];
  return cgSavedFolder(top) ? 9 : /^IK Full$/i.test(top) ? 0 : /dwar/i.test(top) ? 1 : /orc/i.test(top) ? 2 : /body/i.test(top) ? 8 : 5;
}
/* The folder armory.save_pose puts a saved pose in, whatever its case. */
const cgSavedFolder = c => String(c || '').toLowerCase() === 'saved';
const cgInFolder = (p,cat) => p.c === cat || p.c.startsWith(cat + '/');
function cgLibraryHtml(){
  const r = cg().rig, poses = cgLibPoses(), folders = new Set();
  for(const p of poses){
    if(CG_POSE_HIDE.test(p.c)) continue;
    const parts = p.c.split('/');
    for(let i=1;i<=parts.length;i++) folders.add(parts.slice(0,i).join('/'));
  }
  const cats = [...folders].sort((x,y) => cgFolderRank(x)-cgFolderRank(y) || x.localeCompare(y));
  if(!cats.includes(r.cat)) r.cat = cats.includes('IK Full') ? 'IK Full' : cats[0] || '';
  // the split Mounted folder's names are lower case (cgPoseSub): shown as the kit's are
  const name = x => { const n = x.split('/').pop(); return /^\dh$/.test(n) ? n.toUpperCase() : n.charAt(0).toUpperCase() + n.slice(1); };
  const label = x => cgSavedFolder(x) ? tt('cards.gen_pose_folder_saved') : '  '.repeat(x.split('/').length-1) + name(x);
  return cgSec('library', tt('cards.gen_library'), `${cgSelectHtml('rig','cat',cats.map(x => [x,label(x)]))}${cgField(tt('cards.gen_apply_to'), cgSelectHtml('rig','part',['whole','arms','legs','head','posture'].map(x => [x,tt(CG_PART_KEYS[x])])))}
    <div title="${ttA('cards.gen_pose_cam_reset_title')}">${cgCheckHtml('rig','camReset','cards.gen_pose_cam_reset')}</div>
    <div class="armexprow"><input id="cgPoseName" placeholder="${ttA('cards.gen_pose_name')}" style="flex:1;min-width:0"><button class="mini" onclick="cgPoseSave()">${tt('cards.gen_pose_save')}</button></div>
    <div class="cgposes">${poses.map((p,i) => cgInFolder(p,r.cat) && !CG_POSE_HIDE.test(p.c) ? `<button class="cgpose${r.pick === p.n ? ' on' : ''}" onclick="cgLibraryPose(${i})" title="${esc(p.n)}"><img data-cgpose="${i}" alt=""><span>${esc(p.n)}</span>${cgSavedFolder(p.c) ? `<i class="cgposex" title="${ttA('cards.gen_pose_delete')}" onclick="event.stopPropagation();cgPoseDelete(${esc(JSON.stringify(p.n))})">✕</i>` : ''}</button>` : '').join('')}</div>`);
}
async function cgPoseSave(){
  const input = document.getElementById('cgPoseName'), r = cg().rig;
  const name = (input && input.value.trim()) || tt('cards.gen_pose_default',{n:(CG_WORK.saved || []).length+1});
  try{
    const res = await api.post('/api/armory/poses/save',{name,b:r.basis});
    CG_WORK.saved = res.poses || []; r.cat = (CG_WORK.saved[0] || {}).c || r.cat; r.pick = name;
    if(CG_WORK.poseThumbs) CG_WORK.poseThumbs.delete('Saved|' + name);
    toast(tt('cards.gen_pose_saved',{name})); cgPaint();
  }catch(e){ toast(errText(e)); }
}
async function cgPoseDelete(name){
  try{ const res = await api.post('/api/armory/poses/delete',{name}); CG_WORK.saved = res.poses || []; cgPaint(); }catch(e){ toast(errText(e)); }
}
function cgCameraHtml(){
  return cgSec('camera', tt('cards.gen_camera'), `${[['yaw','cards.gen_turn',-180,180,1],['pitch','cards.gen_tilt',-30,45,1],['scale','cards.gen_ortho_scale',0.4,3,0.05],['height','cards.gen_height',-1.5,1.5,0.02]].map(x => cgRange('cam',...x)).join('')}
    ${cgField(tt('cards.gen_framing'), cgSelectHtml('fit','part',['whole','knees','thighs','waist'].map(x => [x,tt(CG_FRAME_KEYS[x])])), tt('cards.gen_framing_hint'))}
    ${cgCheckHtml('fit','auto','cards.gen_fit_auto')}
    ${cgIsInfo() ? '' : `<div title="${ttA('cards.gen_guide_title')}">${cgCheckHtml('','guide','cards.gen_guide')}</div>`}
    <button class="mini" id="cgReset" ${cgPlacementReset() ? 'disabled' : ''} onclick="cgCamDefault();cgPaint()">${tt('cards.gen_place_reset')}</button>
    <span class="armnav" title="${esc(tt('armory.nav_title'))}">${tt('armory.nav')}
      <button class="mini${armNav() === 'simple' ? ' on' : ''}" onclick="armNavSet('simple');cgPaint()">${tt('armory.nav_simple')}</button>
      <button class="mini${armNav() === 'blender' ? ' on' : ''}" onclick="armNavSet('blender');cgPaint()">${tt('armory.nav_blender')}</button></span>
    <p class="count">${tt(armNav() === 'simple' ? 'cards.gen_view_hint_simple' : 'cards.gen_view_hint')}</p>`);
}
function cgGroundHtml(){
  const c = cg();
  const choices = ['none','colour','pic',...(cgIsInfo() ? ['scroll'] : ['strat','battle'])];
  return cgSec('ground', tt('cards.gen_ground'), `${cgSelectHtml('ground','kind',choices.map(x => [x,tt(CG_GROUND_KEYS[x])]))}
    ${c.ground.kind === 'colour' ? `<input type="color" value="${esc(c.ground.colour)}" oninput="cgSet('ground','colour',this.value,false)">` : ''}
    ${c.ground.kind === 'pic' ? `<label class="btn">${tt('cards.gen_ground_pick')}<input type="file" accept="image/*" style="display:none" onchange="cgPickGround(this.files[0])"></label>` : ''}
    <p class="count">${tt('cards.gen_ground_none_note')}</p>${cgIsInfo() ? cgCheckHtml('','gframe','cards.gen_game_frame') : ''}`);
}
function cgLightHtml(){
  const c = cg(), flat = !!c.light.flat, extra = c.lights || [];
  const lamp = ['azimuth','cards.gen_azimuth',-180,180,1], tilt = ['elevation','cards.gen_elevation',-60,89,1], amount = ['amount','cards.gen_amount',0,2,0.01];
  const more = extra.map((x,i) => `<div class="cglamp"><div class="armexprow"><b>${tt('cards.gen_light_n',{n:i+2})}</b>
      <select onchange="cgLamp(${i},'type',this.value)">${['sun','point'].map(k => `<option value="${k}"${x.type === k ? ' selected' : ''}>${tt(CG_LIGHT_KEYS[k])}</option>`).join('')}</select>
      <span style="flex:1"></span><button class="mini" title="${ttA('cards.gen_light_remove')}" onclick="cgLampRemove(${i})">✕</button></div>
    ${[lamp,tilt,amount].map(([k,label,min,max,step]) => `<label class="cgrange"><span>${tt(label)}</span><input type="range" min="${min}" max="${max}" step="${step}" value="${x[k]}" oninput="cgLamp(${i},'${k}',+this.value);this.nextElementSibling.textContent=Math.round(this.value*100)/100"><span>${Math.round(x[k]*100)/100}</span></label>`).join('')}</div>`).join('');
  return cgSec('light', tt('cards.gen_light'), `<div class="armexprow" title="${ttA('cards.gen_light_flat_title')}">
      <button class="mini${flat ? '' : ' on'}" onclick="cgSet('light','flat',false,true)">${tt('cards.gen_light_lit')}</button>
      <button class="mini${flat ? ' on' : ''}" onclick="cgSet('light','flat',true,true)">${tt('cards.gen_light_flat')}</button></div>
    ${flat ? '' : `<div>${['sun','point'].map(x => `<label><input type="radio" name="cgLight" ${c.light.type === x ? 'checked' : ''} onchange="cgSet('light','type','${x}',false)">${tt(CG_LIGHT_KEYS[x])}</label>`).join('')}</div>
    ${[lamp,tilt,amount,['level','cards.gen_level',0.2,2.5,0.01],['ambient','cards.gen_ambient',0,1,0.01]].map(x => cgRange('light',...x)).join('')}
    ${more}${extra.length < CG_LIGHTS_MAX-1 ? `<button class="mini" onclick="cgLampAdd()">${tt('cards.gen_light_add')}</button>` : ''}`}`);
}
function cgLampAdd(){ const c = cg(); c.lights = [...(c.lights || []),{type:'sun',azimuth:-120,elevation:25,amount:0.5}].slice(0,CG_LIGHTS_MAX-1); cgPaint(); }
function cgLampRemove(i){ const c = cg(); c.lights = (c.lights || []).filter((x,k) => k !== i); cgPaint(); }
function cgLamp(i,key,value){ const c = cg(); c.lights = (c.lights || []).map((x,k) => k === i ? {...x,[key]:value} : x); cgDraw(); }
function cgFinishHtml(){
  return cgSec('painted', tt('cards.gen_painted'), `${cgCheckHtml('paint','on','cards.gen_painted_on')}
    <div title="${ttA('cards.gen_painted_title')}">${cgRange('paint','strength','cards.gen_painted_strength',0.3,2,0.05)}</div>`)
    + cgSec('finish', tt('cards.gen_finish'), `${[['blur',0,2,0.05],['exposure',-2,2,0.05],['brightness',-0.5,0.5,0.01],['contrast',0.3,2,0.01],['gamma',0.3,3,0.01],['saturation',0,2,0.01],['hue',-180,180,1],['sharpen',0,1,0.01],['outline',0,1.5,0.05]].map(([k,...range]) => cgRange('post',k,CG_FINISH_KEYS[k],...range)).join('')}`);
}
function cgPaint(){
  if(!cgHere()) return;
  const c = cg(), objects = cgObjects(), picking = cgPicking(), keep = cgScrollKeep();
  const nav = bmdbTabsHtml(tt('cards.data_ui_units_data_ui_unit')) + cardsSubTabsHtml();
  if(!picking && !cgAllObjects().length){
    const pre = cgSrc() === 'unit' ? cgPreHtml() : '';
    main.innerHTML = nav + armNoGlHtml() + `<div class="cggrid"><div class="cgctl">${cgSourceHtml()}${pre}<div class="armexperr" id="cgError">${esc(c.err || '')}</div></div>
      ${pre && CG_PRE.gallery ? cgGalleryHtml() : `<div class="armempty">${cgSrc() === 'unit' ? (CG_UNIT.unit ? (c.err ? `<button class="btn" onclick="cgRetry(${esc(JSON.stringify(CG_UNIT.unit))},${esc(JSON.stringify(CG_UNIT.entry))})">${tt('cards.gen_retry')}</button>` : tt('armory.reading')) : tt('cards.gen_pick_unit_first'))
        : `${tt('cards.gen_no_model')}<br><button class="btn" onclick="setAppMode('armory')">${tt('core.armory_studio')}</button>`}</div>`}</div>`;
    cgLayout(); keep();
    return;
  }
  const [w,h] = cgDimensions(), ss = Math.min(Number(c.ss),4096/Math.max(w,h)), hw = Math.min(4096,Math.round(w*ss)), hh = Math.min(4096,Math.round(h*ss));
  CG_WORK.hdSize = [hw,hh];
  const controls = picking ? '' : `<div class="count">${cgSrc() === 'unit' ? ttN('cards.gen_source_unit',objects.length,{entry:esc(CG_UNIT.entry)}) : ttN('cards.gen_source',objects.length)}</div>
    <div class="armexprow">${cgCheckHtml('','oneEach','cards.gen_one_each')}<button class="mini" title="${ttA('cards.gen_random_title')}" onclick="cgRandom()">${tt('cards.gen_random')}</button></div>
    ${cgGearHtml()}
    ${cgSrc() === 'unit' ? cgPreHtml() : ''}
    ${cgSizeHtml()}${cgPoseHtml()}${cgCameraHtml()}${cgGroundHtml()}${cgLightHtml()}${cgFinishHtml()}
    ${cgSec('save', tt('cards.gen_save_legend'), `${cgSrc() === 'unit' ? '' : `<input value="${esc(c.name)}" placeholder="${ttA('cards.gen_name_hint')}" oninput="cg().name=this.value">`}
    <div class="armexprow"><button class="primary" onclick="cgSave(false)">${tt('cards.gen_save')}</button><button onclick="cgSave(true)">${tt('cards.gen_save_hd')}</button></div>
    <div id="cgSaveResult">${cgSavedHtml()}</div>`)}`;
  const gallery = !picking && CG_PRE.gallery && cgSrc() === 'unit';
  const right = picking ? cgPeekHtml() : gallery ? cgGalleryHtml() : `<div class="cgout"><div class="cghd"><div class="armexprow cgviewbar" id="cgViewBar">${cgViewBarHtml(hw,hh)}</div><div class="cghdview" id="cgHdView"><canvas id="cgHd" tabindex="0" width="${hw}" height="${hh}"></canvas><canvas id="cgHdUi"></canvas>${cgKeysHtml()}</div></div>
    <div class="cgcard"><span class="count">${tt('cards.gen_card',{w,h})}</span><canvas id="cgCard" width="${w}" height="${h}" title="${ttA('core.img_zoom')}" onclick="imgZoom(this,event)" style="image-rendering:pixelated;width:${w*3}px;max-width:100%;height:auto;cursor:zoom-in"></canvas>
    <div id="cgObjs">${cgObjListHtml()}</div></div></div>`;
  main.innerHTML = nav + armNoGlHtml() + `<div class="cggrid"><div class="cgctl">${cgSourceHtml()}${controls}<div class="armexperr" id="cgError">${esc(c.err || '')}</div></div>${right}</div>`;
  cgLayout(); keep();
  if(picking){ cgPeekPaint(); return; }
  if(gallery){ if(cgPeekLive()){ v3Stop(); v3 = null; } return; }
  // the picker's docked viewer gone with it: stopped
  if(cgPeekLive()){ v3Stop(); v3 = null; }
  cgWire(); cgDraw(); cgPoseThumbs();
  if(armObjGallery()) armThumbsPaint();
}
/* 2026-11-23: a repaint leaves each column scrolled where it was. */
function cgScrollKeep(){
  const parts = ['.cgctl','.cgcard','.cgout'], tops = parts.map(k => { const el = main.querySelector(k); return el ? el.scrollTop : 0; });
  return () => parts.forEach((k,i) => { const el = main.querySelector(k); if(el) el.scrollTop = tops[i]; });
}
/* The page fits the window: each column scrolls on its own, the page never. */
function cgLayout(){
  const grid = main.querySelector('.cggrid');
  if(!grid) return;
  const pad = parseFloat(getComputedStyle(main).paddingBottom) || 0;
  const bottom = Math.min(innerHeight, main.getBoundingClientRect().bottom) - pad;
  const h = Math.max(320, Math.floor(bottom - grid.getBoundingClientRect().top - 2));
  // one column (a narrow window): the page scrolls as any other
  const one = getComputedStyle(grid).gridTemplateColumns.trim().split(/\s+/).length < 2;
  grid.style.height = one ? '' : h + 'px'; grid.style.setProperty('--cgh', h + 'px');
  // 2026-11-24: what the page still runs over by (margins, a border) taken
  // off, so it never gets a second scroll bar that moves a few pixels
  const over = one ? 0 : Math.max(main.scrollHeight - main.clientHeight, document.documentElement.scrollHeight - innerHeight);
  if(over > 0){ const fit = Math.max(320, h - over - 1); grid.style.height = fit + 'px'; grid.style.setProperty('--cgh', fit + 'px'); }
  if(!CG_WORK.layoutWired){
    CG_WORK.layoutWired = true;
    addEventListener('resize', () => { if(cgHere()){ cgLayout(); if(cgPicking()) cgPeekPaint(); } });
  }
}
/* The card's object list, under the card: Armory Studio's, by part. A click
   picks the variant of its part drawn with One of each part; the eye leaves
   an object out of the card. */
function cgObjListHtml(){
  const c = cg(), all = cgAllObjects(), off = new Set(c.off || []), drawn = new Set(cgObjects().map(o => o.id)), gal = armObjGallery();
  const groups = new Map();
  for(const o of all){ const k = cgPartKey(o); if(!groups.has(k)) groups.set(k, []); groups.get(k).push(o); }
  const row = o => {
    const cls = `${drawn.has(o.id) ? ' sel' : ''}${off.has(o.id) ? ' off' : ''}${CG_WORK.objSel === o.id ? ' cur' : ''}`, eye = `<button class="mini armeye" onclick="event.stopPropagation();cgObjOff(${o.id})" title="${ttA('armory.hide_show')}">${off.has(o.id) ? '◌' : '●'}</button>`;
    const pc = (o.src || [])[0];
    return gal ? `<div class="armotile${cls}" onclick="cgObjPick(${o.id})" title="${esc(o.name + '__' + o.mesh)}"><img class="armthumb" data-thumb="${pc ? esc(pc.asset + '|' + pc.group) : ''}" alt="">
        <span class="armotilename">${esc(o.mesh)}</span>${eye}</div>`
      : `<div class="armrow${cls}" onclick="cgObjPick(${o.id})">${eye}<span class="armrowname">${esc(o.mesh)}${o.flag ? ` <i class="count">${tt('armory.opt')}</i>` : ''}</span></div>`;
  };
  const part = ([k, objs]) => `<div class="armfoldbox"><div class="armfoldhead"><b class="armfoldname">${esc(objs[0].name)}</b><span class="count">${objs.length}</span>
      <span style="flex:1"></span><button class="mini" title="${ttA('cards.gen_dup_part')}" onclick="cgDuplicate(${esc(JSON.stringify(objs.map(o => o.id)))},${esc(JSON.stringify(objs[0].name))})">⧉</button></div>
      ${gal ? `<div class="armotiles">${objs.map(row).join('')}</div>` : `<div class="armrows">${objs.map(row).join('')}</div>`}</div>`;
  // 2026-11-24: a fold per model, its parts' folds inside
  const body = [...cgGroups()].map(([gk, objs]) => {
    const name = cgGroupName(gk, objs), g = cgGroupXf(gk), dup = gk.startsWith('dup:') ? +gk.slice(4) : 0, q = esc(JSON.stringify(gk));
    const shown = objs.filter(o => drawn.has(o.id)).length, parts = new Map();
    for(const o of objs){ const k = cgPartKey(o); if(!parts.has(k)) parts.set(k, []); parts.get(k).push(o); }
    return `<details class="cggroup"${CG_SHUT.has('grp:' + gk) ? '' : ' open'} ontoggle="cgSecToggle(${esc(JSON.stringify('grp:' + gk))},this.open)">
      <summary><b>${esc(name)}</b> <span class="count">${shown} / ${objs.length}</span></summary>
      <div class="armexprow"><button class="mini${CG_WORK.grpSel === gk ? ' on' : ''}" title="${ttA('cards.gen_grp_pick_title')}" onclick="cgGroupPick(${q})">${tt('cards.gen_grp_pick')}</button>
        <button class="mini" title="${ttA('armory.hide_show')}" onclick="cgGroupHide(${q})">${objs.every(o => off.has(o.id)) ? '◌' : '●'}</button>
        <button class="mini" title="${ttA('cards.gen_dup_model_title')}" onclick="cgDuplicate(${esc(JSON.stringify(objs.map(o => o.id)))},${esc(JSON.stringify(name))})">${tt('cards.gen_dup_model')}</button>
        ${dup ? `<button class="mini" title="${ttA('cards.gen_dup_remove')}" onclick="cgDupRemove(${dup})">✕</button>` : ''}</div>
      <label class="cgrange"><span>${tt('cards.gen_grp_scale')}</span><input type="range" min="0.2" max="3" step="0.01" value="${Number(g.s) || 1}" oninput="cgGroupScale(${q},+this.value)"><span data-cggs="${esc(gk)}">${Math.round((Number(g.s) || 1)*100)/100}</span></label>
      ${[...parts].map(part).join('')}</details>`;
  }).join('');
  return cgSec('objects', `${tt('armory.objects')} <span class="count">${drawn.size} / ${all.length}</span>`, `<div class="armexprow"><span style="flex:1"></span>
      <button class="mini${gal ? '' : ' on'}" onclick="cgObjView('list')">${tt('armory.as_list')}</button>
      <button class="mini${gal ? ' on' : ''}" onclick="cgObjView('gallery')">${tt('armory.as_gallery')}</button></div>
    ${cgCrewHtml()}${cgObjXfHtml()}<div class="armobjlist cgobjlist">${body}</div>`);
}
/* 2026-11-24: the object picked in the list moved, turned and scaled on the
   card alone (c.oxf, see cgXf). */
function cgObjXfHtml(){
  const id = CG_WORK.objSel, o = id && cgAllObjects().find(x => x.id === id);
  if(!o) return `<p class="count">${tt('cards.gen_obj_pick')}</p>`;
  const x = (cg().oxf || {})[id] || {t:[0,0,0],r:[0,0,0],s:[1,1,1]};
  const num = (k,i,v,step) => `<input class="armnum" type="number" step="${step}" value="${Math.round(v*1000)/1000}" data-cgxf="${k}${i}" onchange="cgObjXf('${k}',${i},+this.value)">`;
  return `<div class="cgobjxf"><div class="armexprow"><b>${esc(o.mesh)}</b><span class="count">${esc(o.name)}</span><span style="flex:1"></span>
      <button class="mini" onclick="cgObjXfReset()">${tt('cards.gen_obj_reset')}</button><button class="mini" title="${ttA('common.close')}" onclick="CG_WORK.objSel=0;cgPaint()">✕</button></div>
    <div class="cgbonegrid"><span>${tt('cards.gen_bone_loc')}</span>${x.t.map((v,i) => num('t',i,v,0.01)).join('')}
      <span>${tt('cards.gen_bone_rot')}</span>${x.r.map((v,i) => num('r',i,v,1)).join('')}
      <span>${tt('cards.gen_obj_scale')}</span>${x.s.map((v,i) => num('s',i,v,0.05)).join('')}</div>
    <label class="cgrange"><span>${tt('cards.gen_obj_size')}</span><input type="range" min="0.2" max="3" step="0.01" value="${x.s[0]}" oninput="cgObjXfAll(+this.value)"><span id="cgObjSize">${Math.round(x.s[0]*100)/100}</span></label></div>`;
}
function cgObjXfOf(){
  const c = cg(), id = CG_WORK.objSel;
  c.oxf = {...(c.oxf || {})};
  const x = c.oxf[id] = JSON.parse(JSON.stringify(c.oxf[id] || {t:[0,0,0],r:[0,0,0],s:[1,1,1]}));
  return x;
}
function cgObjXf(k,i,v){
  if(!CG_WORK.objSel || !isFinite(v)) return;
  const x = cgObjXfOf(); x[k][i] = k === 's' ? Math.max(0.01,v) : v;
  cgDraw();
}
function cgObjXfAll(v){
  if(!CG_WORK.objSel || !isFinite(v)) return;
  const x = cgObjXfOf(); x.s = [v,v,v];
  for(let i=0;i<3;i++){ const el = document.querySelector(`[data-cgxf="s${i}"]`); if(el) el.value = v; }
  const out = document.getElementById('cgObjSize'); if(out) out.textContent = Math.round(v*100)/100;
  cgDraw();
}
function cgObjXfReset(){
  const c = cg(); if(!c.oxf) return;
  c.oxf = {...c.oxf}; delete c.oxf[CG_WORK.objSel];
  cgPaint();
}
function cgObjView(v){
  state.settings.armory_obj_view = v;
  api.post('/api/settings', {armory_obj_view: v}).catch(() => {});
  cgPaint();
}
function cgObjPick(id){
  const c = cg(), o = cgAllObjects().find(x => x.id === id);
  if(!o) return;
  if(cgGearOff(o)) c.gear = 'custom';
  CG_WORK.objSel = id; CG_WORK.mode = 'object'; CG_WORK.selAll = false; CG_WORK.grpSel = '';
  c.pick = {...c.pick, [cgPartKey(o)]: id}; c.off = (c.off || []).filter(x => x !== id);
  cgFitChanged(); cgPaint();
}
function cgObjOff(id){
  const c = cg(), off = new Set(c.off || []);
  if(off.has(id)) off.delete(id); else off.add(id);
  c.off = [...off]; cgFitChanged(); cgPaint();
}
/* 2026-11-23: another of each part's variants, picked at random. */
function cgRandom(){
  const c = cg(), off = new Set(c.off || []), drawn = new Set(cgObjects().map(o => o.id)), groups = new Map();
  for(const o of cgAllObjects()) if(!off.has(o.id)){ const k = cgPartKey(o); if(!groups.has(k)) groups.set(k, []); groups.get(k).push(o); }
  const pick = {...c.pick};
  for(const [k, objs] of groups){
    if(objs.length < 2) continue;
    const others = objs.filter(o => !drawn.has(o.id));
    pick[k] = others[Math.floor(Math.random() * others.length)].id;
  }
  c.pick = pick; c.oneEach = true; cgFitChanged(); cgPaint();
}
// 2026-11-25: Reset pose and frame puts the whole camera back (cgCamDefault), its zoom and turn too
function cgPlacementReset(){
  const c = cg(), m = c.cam;
  return !m.pan && !m.height && m.yaw === 20 && m.pitch === 4 && m.scale === 1.2 && (c.xf.s || 1) === 1 && [...c.xf.t,...c.xf.r].every(v => !v);
}
function cgSet(group,key,value,redraw){
  const c = cg(); (group ? c[group] : c)[key] = value;
  const out = document.getElementById('cgv_' + group + '_' + key); if(out) out.textContent = typeof value === 'number' ? Math.round(value*100)/100 : value;
  if(!group && ['size','w','h','mult','oneEach'].includes(key) || group === 'fit') cgFitChanged();
  if(group === 'fit' && key === 'part') CG_WORK.fit = null;
  if(group === 'rig' && key === 'type') cgFitChanged();
  if(!group && key === 'size' && (cgIsInfo() ? ['strat','battle'].includes(c.ground.kind) : c.ground.kind === 'scroll')) c.ground.kind = 'none';
  if(key === 'pose') cgPreparePose().then(() => { cgFitChanged(); cgPaint(); }).catch(e => { c.err = errText(e); cgPaint(); });
  else if(redraw) cgPaint(); else cgDraw();
}
function cgFitChanged(){ if(cg().fit.auto) CG_WORK.fit = null; }
async function cgEntry(key){ await armAnimFrom(key); await cgPreparePose(); cgFitChanged(); cgPaint(); }
async function cgSkeleton(name){ armAnimSkel(name); await cgPreparePose(); cgFitChanged(); cgPaint(); }
/* The mount's action on its own list: "" plays the one that matches the rider's. */
async function cgMountAction(v){ const a = armAnim(); cg().mountAct = a.mountAct = v || ''; if(a.key) await cgAction(a.key); }
async function cgAction(key){ await armAnimPick(key); armAnim().playing = false; cgFitChanged(); cgPaint(); }
function cgScrub(value){ const a = armAnim(); a.playing = false; a.t = armAnimLength()*value/1000; cgFitChanged(); cgDraw(); }
async function cgPreparePose(){ await cgPoseAnim(); cgPoseAuto(); }
async function cgPoseAnim(){
  const c = cg(), a = armAnim(); c.poseNote = ''; c.poseNote2 = '';
  if(c.pose === 'tpose'){ armAnimRest(); a.playing = false; return; }
  // a rider and his horse both loaded: Riding is the rider's action, on the horse
  if(cgSrc() === 'armory' && c.pose === 'riding'){ const rider = await armAnimRider(); if(rider && (armProj().anim || {}).asset !== armAssetKey(rider)) await armAnimFrom(armAssetKey(rider)); }
  if(cgSrc() === 'armory' && !a.list){ const entry = armAnimEntries()[0]; if(entry) await armAnimFrom(armAssetKey(entry)); }
  if(!a.list){ c.poseNote = tt('cards.gen_no_entry'); return; }
  const skels = a.list.skeletons || {};
  // an elephant's driver plays his rider idle (cgCrewLoad), where his skeleton has one
  const er = a.elephant ? ['er_stand_a_idle'] : [];
  const presets = {guard:[[...er,'stand_a_idle','stand_idle','idle'],0.3],brace:[['ready','ready_hf_idle_1'],0.3],draw:[['attack_missile_hold','attack_missile_ready'],0.5],riding:[[...er,'stand_a_idle','ready'],0.3],march:[['walk','march'],0.25]};
  let selected = null, skeleton = a.skel;
  if(c.pose === 'anim' && a.data){ a.playing = false; return; }
  const names = Object.keys(skels).sort((x,y) => {
    if(c.pose === 'riding') return Number(/mount|cavalry|horse/i.test(y))-Number(/mount|cavalry|horse/i.test(x));
    return Number(y === a.skel.toLowerCase())-Number(x === a.skel.toLowerCase());
  });
  for(const sk of names){
    const actions = (skels[sk].actions || []).filter(x => x.playable);
    if(presets[c.pose]) for(const name of presets[c.pose][0]){ selected = actions.find(x => x.action.toLowerCase() === name); if(selected) break; }
    // 129: a preset's action, by its name, on a unit whose list is its own
    else selected = actions.find(x => String(x.slot != null ? x.slot : 'a:' + x.action) === a.key)
      || (c.animAct && actions.find(x => x.action.toLowerCase() === String(c.animAct.action).toLowerCase())) || actions[0];
    if(selected){ skeleton = sk; break; }
  }
  if(!selected){ armAnimRest(); c.poseNote = tt('cards.gen_pose_missing',{pose:tt(CG_POSE_KEYS[c.pose])}); return; }
  if(skeleton !== a.skel) armAnimSkel(skeleton);
  const key = selected.slot != null ? String(selected.slot) : 'a:' + selected.action;
  if(a.key !== key || !a.data) await armAnimPick(key);
  a.playing = false; a.tpose = false;
  if(presets[c.pose]) a.t = armAnimLength()*presets[c.pose][1];
  else if(c.animAct && selected.action.toLowerCase() === String(c.animAct.action).toLowerCase()){ a.t = armAnimLength()*(c.animAct.t || 0); c.animAct = null; }
  c.poseNote = tt('cards.gen_pose_from',{action:selected.action,skeleton});
  await cgSeat();
  // seated on the unit's mount all the same (cgSeat): nothing to say
  if(c.pose === 'riding' && !a.carried && !a.mount && !/mount|cavalry|horse/i.test(skeleton)) c.poseNote2 = tt('cards.gen_pose_no_mount');
}
/* 2026-11-24: a cavalry unit whose model has foot skeletons only (its actions
   are not a rider's, so nothing carried him): the unit's mount is set under
   him all the same, at its rider_offset, playing its standing action. */
async function cgSeat(){
  const a = armAnim();
  if(cgSrc() !== 'unit' || a.mount || !a.mountFor || !a.data || !cgSeated()) return;
  const slot = /^\d+$/.test(a.key || '') ? +a.key : null;
  const m = await a.mountFor(slot);
  if(m && armAnim() === a && a.data && !a.mount){ a.mount = m; CG_WORK.fit = null; }
}
/* A horse carries its man; 2026-11-24: an elephant its driver, at its first
   rider_offset, and its riders at the others (cgCrewLoad). */
function cgSeated(){
  const u = ((CG_UNIT.units || {}).list || []).find(x => x.type === CG_UNIT.unit);
  return !!(u && u.mount && !u.engine);
}
function cgTwoHands(on){
  const basis = cg().rig.basis; basis.Switch = {...basis.Switch,l:[0,on ? 0.05 : 0,0]}; cgFitChanged(); cgDraw();
}
function cgLibraryPose(index,auto){
  const p = cgLibPoses()[index], r = cg().rig;
  r.basis = crApply(auto ? {} : r.basis,p,auto ? 'whole' : r.part); r.pick = p.n;
  if(r.camReset) cgCamDefault();
  cgFitChanged();
  if(!auto) cgPaint();
}
/* 2026-11-24: the camera the pose library's poses are made for: the card's
   default turn, tilt and size, nothing moved. */
function cgCamDefault(){
  const c = cg();
  c.cam = {yaw:20,pitch:4,scale:1.2,height:0,pan:0,persp:!!c.cam.persp}; c.xf = {t:[0,0,0],r:[0,0,0],s:1};
  CG_WORK.view = null; CG_WORK.fit = null;
}
/* 2026-11-24: the library opens on the folder for the skeleton played (a spear
   skeleton on Spears, a bow on Archer, orcs and dwarves on their own folders)
   with its first pose on the rig; once per skeleton, so a folder picked by
   hand stays. */
function cgPoseFolder(){
  const a = armAnim(), skel = (a.skel || '').toLowerCase(), cats = new Set(cgLibPoses().map(p => p.c));
  // a rider's set names his mount (modeldb's mount line), whatever its skeletons are called
  // 2026-11-24: an elephant's crew stand in a howdah: posed as men on foot
  const beast = /elephant|mumak|oliphaunt|howdah|crew/;
  // 2026-11-24: or the unit's own mount (EDU mount line): a cavalry model may
  // carry foot skeletons only, and was posed from Spears
  const u = cgSrc() === 'unit' ? ((CG_UNIT.units || {}).list || []).find(x => x.type === CG_UNIT.unit) : null;
  const rides = (a.set && a.set.mount && a.set.mount.toLowerCase() !== 'none') ? a.set.mount : u && u.mount && !u.engine ? u.mount : '';
  const riding = !!rides && !beast.test(rides.toLowerCase() + ' ' + skel);
  const base = cgRigType() === 'dwarf' ? 'IK Dwarves Full' : /orc|goblin|uruk|snaga/.test(skel) ? 'IK Orcs Full' : 'IK Full';
  // the subfolder by its name in the kit's library, any case
  const sub = /crossbow/.test(skel) ? 'crossbow' : /bow|archer|sling/.test(skel) ? 'archer' : /javelin/.test(skel) ? 'javelin'
    : riding || !beast.test(skel) && /cavalry|mounted|horse|lance|camel|_cav|rider/.test(skel) ? 'mounted'
    : /pike|halberd|polearm|poleaxe|glaive|bill|partisan|voulge/.test(skel) ? 'polearm' : /spear/.test(skel) ? 'spears'
    : /2h|two_?hand|2handed|great|maul|zweihand/.test(skel) ? '2h' : '1h';
  // a rider: Mounted, in the subfolder of his weapon (cgPoseSub), the 1H when it has none
  const weapon = /crossbow/.test(skel) ? 'crossbow' : /bow|archer/.test(skel) ? 'archer' : /javelin/.test(skel) ? 'javelin'
    : /spear|lance|pike/.test(skel) ? 'spears' : /2h|two_?hand|great|maul/.test(skel) ? '2h' : '1h';
  const want = riding ? ['mounted/' + weapon, 'mounted/1h', 'mounted'] : [sub];
  const under = top => { for(const w of want){ const f = [...cats].find(x => x.toLowerCase() === (top + '/' + w).toLowerCase()); if(f) return f; } return ''; };
  return under(base) || under('IK Full') || [base, 'IK Full'].find(x => cats.has(x)) || '';
}
function cgPoseAuto(){
  const c = cg(), r = c.rig, skel = (armAnim().skel || '').toLowerCase();
  if(c.pose !== 'rig' || !skel || r.autoFor === skel || !CG_WORK.library) return;
  // 129: a preset's own bones, not the folder's first pose
  if(r.autoFor === '~keep'){ r.autoFor = skel; return; }
  const folder = cgPoseFolder();
  if(!folder) return;
  r.autoFor = skel; r.cat = folder;
  const i = cgLibPoses().findIndex(p => p.c === folder);
  if(i >= 0) cgLibraryPose(i,true);
}
function cgCanvas(w,h){ const canvas = document.createElement('canvas'); canvas.width = w; canvas.height = h; return canvas; }
function cgBounds(objects){
  let b = armBounds(objects);
  const a = armAnim();
  if(a.data){
    const lo = [Infinity,Infinity,Infinity], hi = [-Infinity,-Infinity,-Infinity];
    for(const o of objects){ const g = a.geos.get(o.id); if(cgStill(o) || !g || !g.posed) continue; const p = g.outPos, m = o.post;
      for(let i=0;i<p.length;i+=3){ const q = m ? cgMatrixPoint(m,[p[i],p[i+1],p[i+2]]) : [p[i],p[i+1],p[i+2]];
        for(let k=0;k<3;k++){ lo[k]=Math.min(lo[k],q[k]); hi[k]=Math.max(hi[k],q[k]); } }
    }
    // a mount or engine beside the unit stands as it is
    const still = objects.some(cgStill) && armBounds(objects.filter(cgStill));
    if(still && isFinite(lo[0])) for(let k=0;k<3;k++){ lo[k] = Math.min(lo[k],still[0][k]); hi[k] = Math.max(hi[k],still[1][k]); }
    if(isFinite(lo[0])) b = [lo,hi];
  }
  return b || [[-0.5,0,-0.5],[0.5,2,0.5]];
}
function cgMatrixPoint(m,p){ return [0,1,2].map(k => m[k]*p[0]+m[k+4]*p[1]+m[k+8]*p[2]+m[k+12]); }
/* Through a projection: divided by w, so a perspective camera's points land too. */
function cgProject(m,p){ const q = cgMatrixPoint(m,p), w = m[3]*p[0]+m[7]*p[1]+m[11]*p[2]+m[15] || 1; return q.map(v => v/w); }
/* 2026-11-24: Orthographic (the game's cards) or Perspective, for the view and
   the card alike. A perspective eye stands where the same height fills the
   frame at the model's middle. */
const CG_FOV = 0.6;
function cgLens(target,yaw,pitch,height,width){
  const persp = !!cg().cam.persp, dist = persp ? height/2/Math.tan(CG_FOV/2) : 10;
  const eye = [target[0]+dist*Math.cos(pitch)*Math.sin(yaw),target[1]+dist*Math.sin(pitch),target[2]+dist*Math.cos(pitch)*Math.cos(yaw)];
  const proj = persp ? v3Perspective(CG_FOV,width/height,dist/50,dist*20) : [2/width,0,0,0,0,2/height,0,0,0,0,-0.01,0,0,0,0,1];
  return {eye,proj,view:v3LookAt(eye,target,[0,1,0])};
}
/* 2026-11-24: framed on the men and the mount, not on what they carry: a
   lance held up made the frame twice as tall and the rider small in it. */
const cgCarried = o => /^(primary|secondary|weapon|ramrod)/i.test(o.name || '');
function cgBody(objects){ const body = objects.filter(o => !cgCarried(o)); return body.length ? body : objects; }
function cgCamera(objects,w,h){
  const c = cg(), [lo,hi] = cgBounds(cgBody(objects)), center = lo.map((v,i) => (v+hi[i])/2);
  const r = c.xf.r, t = c.xf.t;
  const k = Number(c.xf.s) || 1;
  const pre = armMul(armTrans(center[0]+t[0],center[1]+t[1],center[2]+t[2]),armMul(armRot(...r),armMul(armScale(k,k,k),armTrans(-center[0],-center[1],-center[2]))));
  // full: the view (cgViewCamera) turns about the body's middle and shows
  // everything drawn round it, a sword held up included
  if(!CG_WORK.fit){
    const fraction = {whole:1,knees:0.78,thighs:0.64,waist:0.5}[c.fit.part] || 1;
    const height = Math.max(0.1,hi[1]-lo[1]);
    CG_WORK.fit = {height:Math.max(height*fraction*1.12,(hi[0]-lo[0])*h/w*1.12),target:[-center[0],hi[1]-height*fraction/2,center[2]],
      center:[-center[0],center[1],center[2]],full:(([l,u]) => Math.max(2*Math.max(u[1]-center[1],center[1]-l[1]),u[0]-l[0],u[2]-l[2]))(cgBounds(objects))};
  }
  const fit = CG_WORK.fit, height = fit.height * c.cam.scale, width = height*w/h;
  const target = [...fit.target]; target[0] += c.cam.pan; target[1] += c.cam.height;
  const {eye,proj,view} = cgLens(target,c.cam.yaw*Math.PI/180,c.cam.pitch*Math.PI/180,height,width);
  return {proj,view,eye,pre,height,width,target};
}
/* 2026-11-24: the main lamp and up to three more (c.lights), each a sun or a
   point turning with the camera; Flat is no lamp and a full ambient, Blender's
   Flat lighting with the texture's own colour. */
const CG_LIGHTS_MAX = 4;
function cgLight(camera,yaw){
  const c = cg(), l = c.light;
  if(l.flat) return {ambient:1,level:1,list:[]};
  const lamp = x => {
    const az = (Number(x.azimuth)+Number(yaw != null ? yaw : c.cam.yaw))*Math.PI/180, el = Number(x.elevation)*Math.PI/180;
    const dir = [Math.sin(az)*Math.cos(el),Math.sin(el),Math.cos(az)*Math.cos(el)];
    return {point:x.type === 'point',amount:Number(x.amount),dir,pos:camera.target.map((v,i) => v+dir[i]*4)};
  };
  return {ambient:l.ambient,level:l.level,list:[l,...(c.lights || [])].slice(0,CG_LIGHTS_MAX).map(lamp)};
}
/* 2026-11-23: the HD view is a viewport of its own, as Armory Studio's is: it
   turns about a fixed point (the model's middle, set when the model is
   shown), the wheel zooms it, a pan moves it, and the card's frame is drawn
   where the card's camera sees. It is drawn plain, at the screen's own size,
   every frame; the card (the HD render, its outline and finish) is made a
   moment after the last change (cgCardDraw), so a drag stays smooth. */
function cgViewState(){ return CG_WORK.view = CG_WORK.view || {zoom:1,pivot:null,full:0}; }
function cgViewReset(){ CG_WORK.view = null; cgViewAsk(); }
function cgViewCamera(card,w,h){
  const c = cg(), v = cgViewState(), fit = CG_WORK.fit;
  // first shown: the whole model and the card's frame in view
  if(!v.pivot){ v.pivot = fit.center.slice(); v.full = Math.max(fit.full,2*(Math.abs(card.target[1]-fit.center[1])+card.height/2),card.width*h/w); }
  const yaw = c.cam.yaw*Math.PI/180, pitch = c.cam.pitch*Math.PI/180;
  const height = v.full*1.25/v.zoom, width = height*w/h;
  const target = v.pivot.slice(), {eye,proj,view} = cgLens(target,yaw,pitch,height,width);
  // the card's frame: its camera looks the same way, so its corners, upright
  // across the line of sight at its middle, are enough
  const right = [Math.cos(yaw),0,-Math.sin(yaw)], up = [-Math.sin(pitch)*Math.sin(yaw),Math.cos(pitch),-Math.sin(pitch)*Math.cos(yaw)], m = armMul(proj,view);
  const corner = (a,b) => { const q = cgProject(m,card.target.map((x,k) => x+right[k]*a*card.width/2+up[k]*b*card.height/2)); return [(q[0]+1)*w/2,(1-q[1])*h/2]; };
  const p0 = corner(-1,1), p1 = corner(1,-1);
  return {camera:{proj,view,eye,pre:card.pre,height,width,target},cut:{x:Math.min(p0[0],p1[0]),y:Math.min(p0[1],p1[1]),w:Math.abs(p1[0]-p0[0]),h:Math.abs(p1[1]-p0[1])}};
}
/* A pan moves the point the view turns about (Blender's Shift + middle drag). */
function cgViewPan(dx,dy){
  const v = cgViewState(), cam = CG_WORK.camera, hd = document.getElementById('cgHd');
  if(!v.pivot || !cam || !hd) return;
  const yaw = cg().cam.yaw*Math.PI/180, pitch = cg().cam.pitch*Math.PI/180;
  const right = [Math.cos(yaw),0,-Math.sin(yaw)], up = [-Math.sin(pitch)*Math.sin(yaw),Math.cos(pitch),-Math.sin(pitch)*Math.cos(yaw)];
  const sx = -dx*cam.width/hd.width, sy = dy*cam.height/hd.height;
  v.pivot = v.pivot.map((x,k) => x+right[k]*sx+up[k]*sy);
  cgViewAsk();
}
function cgViewAsk(){
  if(CG_WORK.viewAsked) return;
  CG_WORK.viewAsked = true;
  const go = () => { CG_WORK.viewAsked = false; cgView(); };
  // requestAnimationFrame never fires in a hidden tab
  if(document.hidden) setTimeout(go,0); else requestAnimationFrame(go);
}
function cgView(){
  const hd = document.getElementById('cgHd');
  if(!hd || !cgHere()) return;
  const box = hd.getBoundingClientRect(), ratio = Math.min(2,devicePixelRatio || 1);
  const w = Math.max(64,Math.round(box.width*ratio)), h = Math.max(64,Math.round(box.height*ratio));
  if(hd.width !== w || hd.height !== h){ hd.width = w; hd.height = h; }
  const c = cg(), objects = cgObjects(), [cw,ch] = CG_WORK.hdSize || [480,640];
  try{
    if(CG_WORK.posed !== CG_WORK.poseGen){ cgPose(cgMoving(objects)); CG_WORK.posed = CG_WORK.poseGen; }
    const card = cgCamera(objects,cw,ch), seen = cgViewCamera(card,w,h);
    CG_WORK.camera = seen.camera; CG_WORK.cut = seen.cut; CG_WORK.cardCam = card;
    // the objects picked in Object mode lit up, as Armory Studio's hover is
    const hi = cgMode() === 'object' ? new Set(cgSelected()) : null;
    if(!armRender(objects,w,h,seen.camera,{plain:true,card:true,pre:card.pre,light:cgLight(card),bg:[0.2,0.22,0.26],hi})) return;
    const ctx = hd.getContext('2d'); ctx.drawImage(ARM.glCanvas,0,0,w,h,0,0,w,h);
    cgOverlay();
  }catch(e){ c.err = errText(e); const error = document.getElementById('cgError'); if(error) error.textContent = c.err; }
}
/* --- 2026-11-24: the HD view's own bar, as Blender's header is -------------
   Object mode picks the model's objects (a click, A for all) and G, R and S
   move, turn and scale them; Pose mode the rig's controllers; Rest shows the
   rig at rest. On the right: the card's frame and guide (Overlay), the rig's
   handles (Bones) and the lens. */
function cgMode(){ const m = CG_WORK.mode || 'pose'; return m === 'pose' && !cgRigActive() ? 'object' : m; }
function cgViewBarHtml(hw,hh){
  const c = cg(), mode = cgMode(), rig = cgRigActive(), b = (on,label,title,click,off) =>
    `<button class="mini${on ? ' on' : ''}" title="${ttA(title)}" onclick="${click}"${off ? ' disabled' : ''}>${tt(label)}</button>`;
  return `${b(mode === 'object','cards.gen_mode_object','cards.gen_mode_object_title',"cgModeSet('object')")}
    ${b(mode === 'pose','cards.gen_mode_pose','cards.gen_mode_pose_title',"cgModeSet('pose')",!rig)}
    ${b(CG_WORK.rest && rig,'cards.gen_mode_rest','cards.gen_mode_rest_title','cgRestToggle()',!rig)}
    <span class="count">${tt('cards.gen_hd',{w:hw,h:hh})}</span><span style="flex:1"></span>
    ${b(c.overlay,'cards.gen_overlay','cards.gen_overlay_title',"cgToggle('overlay')")}
    ${cgIsInfo() ? '' : b(c.guide,'cards.gen_overlay_xp','cards.gen_guide_title',"cgToggle('guide')")}
    ${b(rig && c.rig.handles,'cards.gen_bones','cards.gen_bones_title',"cgToggle('handles')",!rig)}
    ${b(false,c.cam.persp ? 'cards.gen_lens_persp' : 'cards.gen_lens_ortho','cards.gen_lens_title',"cgToggle('persp')")}`;
}
function cgViewBarPaint(){ const el = document.getElementById('cgViewBar'); if(el) el.innerHTML = cgViewBarHtml(...(CG_WORK.hdSize || [480,640])); }
function cgKeysHtml(){
  return `<details class="cgkeys"${CG_SHUT.has('keys') ? ' open' : ''} ontoggle="cgSecToggle('keys',!this.open)"><summary>${tt('cards.gen_keys')}</summary>
    <div>${['cards.gen_keys_turn','cards.gen_keys_select','cards.gen_keys_all','cards.gen_keys_gsr','cards.gen_keys_axis','cards.gen_keys_keep'].map(k => `<div>${tt(k)}</div>`).join('')}</div></details>`;
}
function cgModeSet(mode){
  CG_WORK.mode = mode; CG_WORK.selAll = false; CG_WORK.op = null;
  if(mode === 'object') CG_WORK.boneSel = ''; else CG_WORK.objSel = 0;
  cgViewBarPaint(); cgBoneRefresh(); cgObjsRefresh(); cgViewAsk();
}
function cgRestToggle(){ CG_WORK.rest = !CG_WORK.rest; cgViewBarPaint(); cgDraw(); }
function cgToggle(what){
  const c = cg();
  if(what === 'overlay') c.overlay = !c.overlay;
  else if(what === 'guide'){ c.guide = !c.guide; cgCardDraw(); }
  else if(what === 'handles') c.rig.handles = !c.rig.handles;
  else if(what === 'persp'){ c.cam.persp = !c.cam.persp; CG_WORK.view = null; }
  cgViewBarPaint();
  if(what === 'persp') cgMoved(); else cgViewAsk();
}
/* Rest: the rig's controllers all at rest, for the view and the card alike. */
function cgPose(objects){
  if(!CG_WORK.rest || !cgRigActive()){ armAnimPose(objects); return; }
  const r = cg().rig, keep = r.basis;
  r.basis = {};
  try{ armAnimPose(objects); }finally{ r.basis = keep; }
}
function cgObjsRefresh(){ const el = document.getElementById('cgObjs'); if(el){ el.innerHTML = cgObjListHtml(); if(armObjGallery()) armThumbsPaint(); } }
/* The objects G, R and S act on: every one (A), the one picked, or none, when
   they act on the whole model. */
function cgSelected(){
  if(CG_WORK.selAll) return cgObjects().map(o => o.id);
  if(CG_WORK.grpSel) return (cgGroups().get(CG_WORK.grpSel) || []).map(o => o.id);
  return CG_WORK.objSel ? [CG_WORK.objSel] : [];
}
function cgSelectAll(){
  CG_WORK.selAll = !CG_WORK.selAll; CG_WORK.objSel = 0; CG_WORK.boneSel = ''; CG_WORK.grpSel = '';
  cgBoneRefresh(); cgObjsRefresh(); cgViewAsk();
}
/* The object under a point of the view: each drawn in a colour of its own
   and the pixel there read back. */
function cgPickObject(point){
  const cam = CG_WORK.camera, hd = document.getElementById('cgHd'), gl = armGl();
  if(!cam || !hd || !gl) return 0;
  const objects = cgObjects(), w = hd.width, h = hd.height;
  objects.forEach((o,i) => armRender([o],w,h,cam,{plain:true,card:true,pre:cam.pre,mask:true,noClear:i > 0,bg:[0,0,0],
    maskCol:[((i+1)&255)/255,((i+1)>>8&255)/255,0]}));
  const px = new Uint8Array(4), x = Math.round(point[0]), y = Math.round(point[1]);
  if(x < 0 || y < 0 || x >= w || y >= h) return 0;
  gl.readPixels(x,ARM.glCanvas.height-1-y,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);
  cgViewAsk();
  const i = px[0]+px[1]*256-1;
  return i >= 0 && objects[i] ? objects[i].id : 0;
}
/* Every object drawn under a point of the view, each tried alone. */
function cgObjectsAt(point){
  const cam = CG_WORK.camera, hd = document.getElementById('cgHd'), gl = armGl();
  if(!cam || !hd || !gl) return [];
  const w = hd.width, h = hd.height, x = Math.round(point[0]), y = Math.round(point[1]), px = new Uint8Array(4), out = [];
  if(x < 0 || y < 0 || x >= w || y >= h) return [];
  for(const o of cgObjects()){
    armRender([o],w,h,cam,{plain:true,card:true,pre:cam.pre,mask:true,bg:[0,0,0],maskCol:[1,0,0]});
    gl.readPixels(x,ARM.glCanvas.height-1-y,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);
    if(px[0] > 127) out.push(o.id);
  }
  cgViewAsk();
  return out;
}
function cgGroupPick(gk){
  CG_WORK.grpSel = CG_WORK.grpSel === gk ? '' : gk; CG_WORK.objSel = 0; CG_WORK.selAll = false;
  CG_WORK.mode = 'object'; cgViewBarPaint(); cgObjsRefresh(); cgViewAsk();
}
function cgObjClick(point){
  let id = cgPickObject(point);
  // 2026-11-24: the picked object clicked again: the next one under the pointer
  if(id && id === CG_WORK.objSel){ const under = cgObjectsAt(point); if(under.length > 1) id = under[(under.indexOf(id)+1) % under.length]; }
  CG_WORK.objSel = id; CG_WORK.selAll = false; CG_WORK.grpSel = '';
  cgObjsRefresh(); cgViewAsk();
}
/* The picked object's numbers kept up with a G, R or S under way. */
function cgObjXfSync(){
  const x = (cg().oxf || {})[CG_WORK.objSel];
  if(!x) return;
  for(const k of 'trs') for(let i=0;i<3;i++){ const el = document.querySelector(`[data-cgxf="${k}${i}"]`); if(el) el.value = Math.round(x[k][i]*1000)/1000; }
}
/* Something changed: the view now, the card once the changes stop. */
function cgDraw(){
  if(!cgHere()) return;
  CG_WORK.poseGen = (CG_WORK.poseGen || 0)+1;
  cgMoved();
}
/* Only the camera moved: nothing to pose again. */
function cgMoved(){
  cgViewAsk();
  clearTimeout(CG_WORK.cardTimer);
  CG_WORK.cardTimer = setTimeout(() => { cgCardDraw(); },180);
}
async function cgCardDraw(){
  if(!cgHere()) return;
  cgSessSave();
  const token = ++CG_WORK.draw, card = document.getElementById('cgCard');
  if(!card) return;
  const c = cg(), objects = cgObjects(), [w,h] = CG_WORK.hdSize || [480,640];
  const hd = CG_WORK.hdCanvas && CG_WORK.hdCanvas.width === w && CG_WORK.hdCanvas.height === h ? CG_WORK.hdCanvas : (CG_WORK.hdCanvas = cgCanvas(w,h));
  try{
    cgPose(cgMoving(objects)); CG_WORK.posed = CG_WORK.poseGen;
    const camera = cgCamera(objects,w,h);
    const options = {plain:true,card:true,pre:camera.pre,light:cgLight(camera),bg:[0,0,0]};
    if(!armRender(objects,w,h,camera,options)) return;
    const ctx = hd.getContext('2d',{willReadFrequently:true}); ctx.clearRect(0,0,w,h); ctx.drawImage(ARM.glCanvas,0,0,w,h,0,0,w,h);
    const image = ctx.getImageData(0,0,w,h);
    armRender(objects,w,h,camera,{...options,mask:true});
    const maskCanvas = cgCanvas(w,h), maskCtx = maskCanvas.getContext('2d',{willReadFrequently:true});
    maskCtx.drawImage(ARM.glCanvas,0,0,w,h,0,0,w,h);
    const mask = maskCtx.getImageData(0,0,w,h).data;
    let alpha = new Uint8Array(w*h);
    for(let i=0;i<alpha.length;i++) alpha[i] = mask[i*4] > 0 ? 1 : 0;
    // smaller than a card pixel's worth of the HD render is a speck, not the model
    alpha = cgDespeck(alpha,w,h,Math.max(4,Math.round((w/card.width)*(h/card.height))));
    for(let i=0;i<alpha.length;i++) image.data[i*4+3] = alpha[i] ? mask[i*4] : 0;
    if(c.paint.on) cgPaintPixels(image.data,w,h,c.paint.strength);
    ctx.putImageData(image,0,0);
    if(c.post.outline > 0){
      const grown = cgDilate(alpha,w,h,c.post.outline*w/card.width), outline = ctx.createImageData(w,h);
      for(let i=0;i<grown.length;i++) outline.data[i*4+3] = grown[i] ? 255 : 0;
      maskCtx.putImageData(outline,0,0); maskCtx.drawImage(hd,0,0); ctx.clearRect(0,0,w,h); ctx.drawImage(maskCanvas,0,0);
    }
    const reduced = cgCanvas(card.width,card.height), small = reduced.getContext('2d',{willReadFrequently:true});
    small.filter = c.post.blur ? ['blur(',c.post.blur,'px)'].join('') : 'none'; small.drawImage(hd,0,0,card.width,card.height); small.filter = 'none';
    const pixels = small.getImageData(0,0,card.width,card.height); cgFinish(pixels.data,card.width,card.height,c.post); small.putImageData(pixels,0,0);
    const ground = await cgGroundImage(c.ground.kind), frame = cgIsInfo() && c.gframe ? await cgArt('PORTRAIT_FRAME') : null;
    if(token !== CG_WORK.draw || !cgHere() || document.getElementById('cgCard') !== card) return;
    const dst = card.getContext('2d'); dst.clearRect(0,0,card.width,card.height);
    if(c.ground.kind === 'colour'){ dst.fillStyle = c.ground.colour; dst.fillRect(0,0,card.width,card.height); }
    if(ground){
      if(c.ground.kind === 'scroll'){ dst.fillStyle = dst.createPattern(ground,'repeat'); dst.fillRect(0,0,card.width,card.height); }
      else cgCover(dst,ground,card.width,card.height);
    }
    dst.drawImage(reduced,0,0);
    if(frame) cgFrame(dst,frame,card.width,card.height);
    const error = document.getElementById('cgError'); if(error) error.textContent = c.err || (CG_WORK.artMissing ? tt('cards.gen_art_missing') : '');
  }catch(e){ c.err = errText(e); const error = document.getElementById('cgError'); if(error) error.textContent = c.err; }
}
/* 2026-11-23: the silhouette less any patch of it smaller than minArea pixels.
   A stray triangle a few pixels across (a vertex the pose flings away) was
   grown by the outline into the black dots seen across a card. */
function cgDespeck(mask,w,h,minArea){
  const out = new Uint8Array(mask), seen = new Uint8Array(w*h), stack = [], patch = [];
  for(let s=0;s<w*h;s++){
    if(!out[s] || seen[s]) continue;
    stack.length = 0; patch.length = 0; stack.push(s); seen[s] = 1;
    while(stack.length){
      const i = stack.pop(); patch.push(i);
      const x = i % w, y = (i - x) / w;
      if(x > 0 && out[i-1] && !seen[i-1]){ seen[i-1] = 1; stack.push(i-1); }
      if(x < w-1 && out[i+1] && !seen[i+1]){ seen[i+1] = 1; stack.push(i+1); }
      if(y > 0 && out[i-w] && !seen[i-w]){ seen[i-w] = 1; stack.push(i-w); }
      if(y < h-1 && out[i+w] && !seen[i+w]){ seen[i+w] = 1; stack.push(i+w); }
    }
    if(patch.length < minArea) for(const i of patch) out[i] = 0;
  }
  return out;
}
// A square maximum filter with two sliding windows, so large HD outlines stay linear.
function cgDilate(mask,w,h,radius){
  const r = Math.max(0,Math.ceil(radius)), temp = new Uint8Array(w*h), out = new Uint8Array(w*h);
  for(let y=0;y<h;y++){
    let sum=0; for(let x=0;x<=Math.min(r,w-1);x++) sum += !!mask[y*w+x];
    for(let x=0;x<w;x++){ temp[y*w+x]=sum>0; if(x-r>=0) sum-=!!mask[y*w+x-r]; if(x+r+1<w) sum+=!!mask[y*w+x+r+1]; }
  }
  for(let x=0;x<w;x++){
    let sum=0; for(let y=0;y<=Math.min(r,h-1);y++) sum+=temp[y*w+x];
    for(let y=0;y<h;y++){ out[y*w+x]=sum>0; if(y-r>=0) sum-=temp[(y-r)*w+x]; if(y+r+1<h) sum+=temp[(y+r+1)*w+x]; }
  }
  return out;
}
function cgFinish(data,w,h,post){
  const p = {exposure:0,brightness:0,contrast:1,gamma:1,saturation:1,hue:0,sharpen:0,...post};
  const angle = p.hue*Math.PI/180, co = Math.cos(angle), si = Math.sin(angle), gain = Math.pow(2,p.exposure);
  for(let i=0;i<data.length;i+=4){
    if(!data[i+3]) continue;
    let rgb = [data[i],data[i+1],data[i+2]].map(v => Math.pow(Math.max(0,((v/255*gain+p.brightness)-0.5)*p.contrast+0.5),1/p.gamma));
    const grey = rgb[0]*0.2126+rgb[1]*0.7152+rgb[2]*0.0722;
    rgb = rgb.map(v => grey+(v-grey)*p.saturation);
    if(p.hue){
      const [r,g,b] = rgb, y=0.299*r+0.587*g+0.114*b, u=0.596*r-0.274*g-0.322*b, v=0.211*r-0.523*g+0.312*b;
      const U=u*co-v*si,V=u*si+v*co; rgb=[y+0.956*U+0.621*V,y-0.272*U-0.647*V,y-1.106*U+1.703*V];
    }
    for(let k=0;k<3;k++) data[i+k]=Math.max(0,Math.min(255,Math.round(rgb[k]*255)));
  }
  if(p.sharpen){
    const src = new Uint8ClampedArray(data);
    for(let y=1;y<h-1;y++) for(let x=1;x<w-1;x++){
      const i=(y*w+x)*4; if(!src[i+3]) continue;
      const neighbors=[i-4,i+4,i-w*4,i+w*4].filter(j => src[j+3]);
      for(let k=0;k<3;k++){ const mean=neighbors.reduce((sum,j) => sum+src[j+k],0)/(neighbors.length || 1); if(neighbors.length) data[i+k]=src[i+k]+p.sharpen*(src[i+k]-mean); }
    }
  }
}
function cgPaintPixels(data,w,h,strength){
  const src = new Uint8ClampedArray(data), s = Number(strength), quantum = 12+s*14;
  for(let y=0;y<h;y++) for(let x=0;x<w;x++){
    const i=(y*w+x)*4; if(!src[i+3]) continue;
    const grain = (Math.sin(x*12.9898+y*78.233)*43758.5453)%1;
    for(let k=0;k<3;k++){
      let total=src[i+k]*2, count=2;
      for(const [dx,dy] of [[-2,0],[2,0],[0,-2],[0,2]]){
        const xx=x+dx,yy=y+dy; if(xx<0||xx>=w||yy<0||yy>=h) continue;
        const j=(yy*w+xx)*4; if(src[j+3] && Math.abs(src[j+k]-src[i+k])<35){ total+=src[j+k];count++; }
      }
      const value=total/count, flat=Math.round(value/quantum)*quantum;
      data[i+k]=value+(flat-value)*Math.min(0.8,s*0.4)+(k===0 ? 4 : k===2 ? -3 : 1)*s+grain*s*2;
    }
  }
}
function cgLoadImage(url){ return new Promise((resolve,reject) => { const image = new Image(); image.onload = () => resolve(image); image.onerror = reject; image.src = url; }); }
async function cgArt(name){
  const key = state.src + '|' + name;
  if(!CG_WORK.art.has(key)) CG_WORK.art.set(key,cgLoadImage(`/api/armory/card_art?mod=${enc(state.src)}&name=${enc(name)}`).catch(() => { CG_WORK.artMissing = true; return null; }));
  const result = await CG_WORK.art.get(key); if(!result) CG_WORK.artMissing = true; return result;
}
async function cgGroundImage(kind){
  CG_WORK.artMissing = false;
  if(kind === 'pic' && cg().ground.pic){ try{ return await cgLoadImage(cg().ground.pic); }catch(e){ return null; } }
  const art = {strat:'STRAT_CARD_BACKGROUND',battle:'BATTLE_CARD_BACKGROUND',scroll:'SCROLL_MID'}[kind];
  return art ? cgArt(art) : null;
}
function cgCover(ctx,image,w,h){ const scale = Math.max(w/image.width,h/image.height); ctx.drawImage(image,(w-image.width*scale)/2,(h-image.height*scale)/2,image.width*scale,image.height*scale); }
function cgFrame(ctx,image,w,h){
  // Nine slices keep the original corners and repeatable border recognisable.
  const sx=Math.max(1,Math.floor(image.width/4)),sy=Math.max(1,Math.floor(image.height/4));
  const dx=Math.min(sx,w/3),dy=Math.min(sy,h/3),xs=[0,sx,image.width-sx,image.width],ys=[0,sy,image.height-sy,image.height],xd=[0,dx,w-dx,w],yd=[0,dy,h-dy,h];
  for(let y=0;y<3;y++) for(let x=0;x<3;x++) if(x!==1 || y!==1) ctx.drawImage(image,xs[x],ys[y],xs[x+1]-xs[x],ys[y+1]-ys[y],xd[x],yd[y],xd[x+1]-xd[x],yd[y+1]-yd[y]);
}
function cgPickGround(file){
  if(!file) return; const c = cg(), r = new FileReader();
  r.onload = () => { if(cg() === c){ c.ground.pic = String(r.result); cgDraw(); } }; r.onerror = () => toast(errText(r.error)); r.readAsDataURL(file);
}
/* --- 2026-11-24: the Save menu --------------------------------------------
   A card is for its unit: the menu opens on that unit alone, each faction that
   owns it shown with the card it has now (its own picture, or what it falls
   back to). A click on one marks it to be replaced by this card; the + tile
   adds a faction as a new owner (one the model has textures for first), with
   this card. More units come from the shared unit picker. Replace all marks
   every owner; One mercenary card puts it in the mercenary folder, and with
   Remove the factions' own takes it out of every faction folder, so every
   faction shows that one card. Preview plans each unit's edit
   (/api/edit/plan), Apply writes them, Undo as usual. */
const cgGiveMerc = kind => kind === 'info' ? 'merc' : 'mercs';
function cgGiveUnits(){ return ((CG_UNIT.units || {}).list || []); }
/* The factions the model has textures for, and those of the texture drawn. */
function cgSkinFactions(){
  const skins = cgSrc() === 'unit' ? CG_UNIT.skins || [] : [], k = skins[cgSkinOf(cg().texFaction)];
  const low = l => (l || []).map(f => f.toLowerCase());
  return {all: [...new Set(skins.flatMap(x => low(x.factions)))], drawn: low(k && k.factions)};
}
function cgGiveOpen(){
  const c = cg(), type = cgSrc() === 'unit' ? CG_UNIT.unit : '';
  const g = c.give = {rows: {}, order: type ? [type] : [], mercs: false, only: false, plans: null, adding: false};
  if(type) g.rows[type] = cgGiveRow(type);
}
function cgGiveRow(type){
  const u = cgGiveUnits().find(x => x.type === type) || {factions: []}, owned = (u.factions || []).map(f => f.toLowerCase());
  const tf = cg().texFaction, drawn = new Set(cgSkinFactions().drawn);
  // what the card shows: the picked texture's faction, else the owners wearing that texture
  let ticked = tf && owned.includes(tf) ? [tf] : owned.filter(f => !drawn.size || drawn.has(f));
  if(!ticked.length) ticked = owned.slice();
  // slave beside real owners: the game never looks in its folder (edit.py)
  if(ticked.some(f => f !== 'slave')) ticked = ticked.filter(f => f !== 'slave');
  const r = {on: true, owned, added: [], picked: new Set(ticked), pics: null, plus: false};
  cgGivePics(type, r);
  return r;
}
/* Which faction folders hold a card of their own (the unit editor's
   icon_variants), so a tile can say whether its picture is its own. */
async function cgGivePics(type, r){
  try{
    const d = await cgGet(`/api/edit/unit?mod=${enc(state.src)}&type=${enc(type)}`), kind = cg().saved && cg().saved.kind === 'info' ? 'info' : 'card';
    CG_WORK.facNames = {...(CG_WORK.facNames || {}), ...(d.faction_names || {})};
    if(d.all_factions) CG_WORK.facAll = d.all_factions;
    r.pics = {};
    for(const row of (d.icon_variants || {})[kind] || []) for(const f of row.factions || []) r.pics[f.toLowerCase()] = row.rel;
  }catch(e){ r.pics = {}; }
  cgGiveRepaint(true);
}
/* 2026-11-24: a faction by its name in the game with its code in brackets,
   as the unit editor shows it (facTwoNames). */
const cgFac = f => facTwoNames(f, (CG_WORK.facNames || {})[f] || (state.factionNames || {})[f]);
function cgGiveTile(type, f, r, kind){
  const own = r.pics && r.pics[f], on = r.picked.has(f), q = v => esc(JSON.stringify(v)), isNew = r.added.includes(f), g = cg().give;
  const src = own ? `/icon?mod=${enc(state.src)}&kind=modfile&rel=${enc(own)}${iconBust()}` : kind === 'info' ? iconUrl(state.src, type, 'info') : iconUrl(state.src, type, 'card', f);
  return `<button class="cggivetile${on ? ' on' : ''}${f === cg().texFaction ? ' cgtexf' : ''}${g.mercs ? ' off' : ''}" ${g.mercs ? 'disabled' : ''}
      title="${esc(cgFac(f) + ' · ' + (isNew ? tt('cards.gen_give_new_owner') : own ? own : tt('cards.gen_give_fallback')))}" onclick="cgGiveTick(${q(type)},${q(f)})">
    <img loading="lazy" onerror="iconRetry(this)" src="${src}" alt=""><span>${esc(cgFac(f))}${isNew ? ' +' : ''}</span>
    ${on ? `<i>${tt('cards.gen_give_replace')}</i>` : own ? '' : `<i class="count">${tt('cards.gen_give_none')}</i>`}</button>`;
}
/* 2026-11-24: the mercenary folder's card, shown beside the factions' own. */
function cgGiveMercTile(type, r, kind){
  const g = cg().give, f = cgGiveMerc(kind), own = r.pics && (r.pics[f] || r.pics.merc || r.pics.mercs);
  const src = own ? `/icon?mod=${enc(state.src)}&kind=modfile&rel=${enc(own)}${iconBust()}` : iconUrl(state.src, type, kind, f);
  return `<button class="cggivetile cggivemerc${g.mercs ? ' on' : ''}" title="${ttA('cards.gen_give_mercs_title')}" onclick="cgGiveSet('mercs',!cg().give.mercs)">
    <img loading="lazy" onerror="iconRetry(this)" src="${src}" alt=""><span>${tt('cards.gen_give_merc_tile')}</span>
    ${g.mercs ? `<i>${tt('cards.gen_give_replace')}</i>` : own ? '' : `<i class="count">${tt('cards.gen_give_none')}</i>`}</button>`;
}
/* + : the factions that do not own the unit, as the unit editor's checklist,
   found by either name; the find box filters the rows in place. */
function cgGiveOwnersHtml(type, r, rest, sk){
  const q = v => esc(JSON.stringify(v));
  const rows = rest.map(f => `<div class="cgfacrow" data-f="${esc((f + ' ' + cgFac(f)).toLowerCase())}">${facCheckRow(f, (CG_WORK.facNames || {})[f],
    `cgGiveOwnerSet(${q(type)},${q(f)},this.checked)`, r.added.includes(f), sk.all.includes(f) ? tt('cards.gen_give_has_tex') : '')}</div>`).join('');
  return `<div class="cggiveowners"><input placeholder="${ttA('armory.find')}" oninput="cgGiveOwnersFind(this)"><div class="faclist">${rows}</div></div>`;
}
function cgGiveOwnersFind(input){
  const q = input.value.trim().toLowerCase();
  input.parentNode.querySelectorAll('.cgfacrow').forEach(el => { el.hidden = !!q && !el.dataset.f.includes(q); });
}
function cgGiveOwnerSet(type, f, on){
  const r = cg().give.rows[type];
  if(on){ if(!r.added.includes(f)) r.added.push(f); r.picked.add(f); }
  else{ r.added = r.added.filter(x => x !== f); r.picked.delete(f); }
  // the checklist stays open and where it was scrolled: only the tiles above it change
  const el = document.querySelector(`[data-cgtiles="${CSS.escape(type)}"]`);
  if(el) el.innerHTML = cgGiveTilesHtml(type);
  cg().give.plans = null;
}
function cgGiveTilesHtml(type){
  const g = cg().give, r = g.rows[type], kind = cg().saved && cg().saved.kind === 'info' ? 'info' : 'card', q = v => esc(JSON.stringify(v));
  return [...r.owned, ...r.added].map(f => cgGiveTile(type, f, r, kind)).join('') + cgGiveMercTile(type, r, kind)
    + `<button class="cggivetile cggiveplus${r.plus ? ' on' : ''}" title="${ttA('cards.gen_give_adds_owner')}" onclick="cgGivePlus(${q(type)})"${g.mercs ? ' disabled' : ''}><b>+</b><span>${tt('cards.gen_give_add_owner')}</span></button>`;
}
function cgSavedHtml(){
  const c = cg(), s = c.saved; if(!s) return '';
  if(!c.give) cgGiveOpen();
  const g = c.give, q = v => esc(JSON.stringify(v)), kind = s.kind === 'info' ? 'info' : 'card', sk = cgSkinFactions();
  const rows = g.order.map(type => {
    const r = g.rows[type];
    // + : a faction that does not own it yet, the model's textured ones first
    const rest = [...new Set([...sk.all, ...cgGiveUnits().flatMap(u => u.factions || []).map(f => f.toLowerCase())])]
      .concat(CG_WORK.facAll || []).filter((f, i, l) => l.indexOf(f) === i)
      .filter(f => f !== 'merc' && f !== 'mercs' && !r.owned.includes(f))
      .sort((x,y) => Number(sk.all.includes(y)) - Number(sk.all.includes(x)) || cgFac(x).localeCompare(cgFac(y)));
    return `<div class="cggive"><div class="armexprow"><b>${esc(type)}</b>${type !== CG_UNIT.unit ? `<button class="mini" title="${ttA('cards.gen_give_drop')}" onclick="cgGiveDrop(${q(type)})">✕</button>` : ''}</div>
      <div class="cggivetiles" data-cgtiles="${esc(type)}">${cgGiveTilesHtml(type)}</div>
      ${r.plus ? cgGiveOwnersHtml(type, r, rest, sk) : ''}</div>`;
  }).join('');
  const plans = g.plans ? g.plans.map(p => `<div class="cggiveplan"><b>${esc(p.unit)}</b>${p.error ? `<div class="armissue">${esc(p.error)}</div>`
      : (p.errors || []).map(e => `<div class="armissue">${esc(e)}</div>`).join('') + (p.changes || []).map(e => `<div>${esc(e)}</div>`).join('') + (p.warnings || []).map(e => `<div class="w-warn">${esc(e)}</div>`).join('')}</div>`).join('') : '';
  const ok = g.plans && g.plans.length && g.plans.every(p => !p.error && !(p.errors || []).length);
  return `<p class="ok">${tt('cards.gen_saved',{path:esc(s.path)})} <button class="mini" onclick="cgReveal(${q(s.path)})">${tt('editor.open_file_location')}</button></p>
    <div class="cggivemenu"><b>${tt(kind === 'info' ? 'cards.gen_give_info_head' : 'cards.gen_give_head')}</b>
    <p class="count">${tt('cards.gen_give_note')}</p>${rows}
    ${cgGiveSuggestHtml()}
    <div class="armexprow"><button class="mini${g.adding ? ' on' : ''}" onclick="cgGiveSet('adding',!cg().give.adding)">${tt('cards.gen_give_add')}</button>
      <button class="mini" title="${ttA('cards.gen_give_all_title')}" onclick="cgGiveAll()">${tt('cards.gen_give_all')}</button></div>
    ${g.adding ? upkHtml('cgGive', cgGiveUnits(), {tiles: true, skip: g.order, model: cgUnitModel, facName: cgFac, onPick: cgGiveAdd}) : ''}
    <label class="armcheck" title="${ttA('cards.gen_give_mercs_title')}"><input type="checkbox"${g.mercs ? ' checked' : ''} onchange="cgGiveSet('mercs',this.checked)">${tt('cards.gen_give_mercs')}</label>
    ${g.mercs ? `<label class="armcheck cggivesub"><input type="checkbox"${g.only ? ' checked' : ''} onchange="cgGiveSet('only',this.checked)">${tt('cards.gen_give_mercs_only')}</label>` : ''}
    <div class="armexprow"><button onclick="cgGive(false)">${tt('cards.gen_give')}</button>
      <button class="primary" title="${ttA('cards.gen_give_now_title')}" onclick="cgGive(true,${ok ? 'false' : 'true'})">${tt(ok ? 'cards.gen_give_apply' : 'cards.gen_give_now')}</button></div>
    ${plans}${(g.done || []).length ? `<div class="cggivedone"><span class="ok">${tt('cards.gen_given_n', {n: g.done.length})}</span>${g.done.map(t =>
      `<button class="mini" title="${ttA('cards.gen_give_open_title')}" onclick="cgOpenUnit(${q(t)})">${tt('cards.gen_give_open', {unit: esc(t)})}</button>`).join('')}</div>` : ''}</div>`;
}
/* quiet: a picture list come in, the plans shown kept */
function cgGiveRepaint(quiet){ const c = cg(); if(c.give && !quiet) c.give.plans = null; const el = document.getElementById('cgSaveResult'); if(el && c.give) el.innerHTML = cgSavedHtml(); }
function cgGiveTick(type, f){ const r = cg().give.rows[type]; if(r.picked.has(f)) r.picked.delete(f); else r.picked.add(f); cgGiveRepaint(); }
function cgGivePlus(type){ const r = cg().give.rows[type]; r.plus = !r.plus; cgGiveRepaint(true); }
/* 2026-11-24: the other units with the same model (its soldier or armour
   upgrade line), suggested: a click adds one, with its own owners' cards. */
function cgGiveSuggest(){
  const g = cg().give, entry = cgSrc() === 'unit' ? (CG_UNIT.entry || '').toLowerCase() : '';
  if(!entry || !g) return [];
  return cgGiveUnits().filter(u => !g.order.includes(u.type) && [u.soldier, ...(u.ug || [])].some(m => (m || '').toLowerCase() === entry));
}
function cgGiveSuggestHtml(){
  const list = cgGiveSuggest();
  if(!list.length) return '';
  return `<div class="cggivesuggest"><span class="count">${tt('cards.gen_give_suggest')}</span><div class="cggivetiles">${list.slice(0, 24).map(u =>
    `<button class="cggivetile" title="${ttA('cards.gen_give_suggest_title')}" onclick="cgGiveAdd(${esc(JSON.stringify(u.type))})">
      <img loading="lazy" onerror="iconRetry(this)" src="${iconUrl(state.src, u.type, 'card')}" alt=""><span>${esc(u.type)}</span><i>+</i></button>`).join('')}</div></div>`;
}
function cgGiveAdd(type){ const g = cg().give; if(g.order.includes(type)) return; g.order.push(type); g.rows[type] = cgGiveRow(type); g.adding = false; cgGiveRepaint(); }
function cgGiveDrop(type){ const g = cg().give; g.order = g.order.filter(t => t !== type); delete g.rows[type]; cgGiveRepaint(); }
function cgGiveAll(){ for(const r of Object.values(cg().give.rows)) r.picked = new Set([...r.owned, ...r.added]); cgGiveRepaint(); }
function cgGiveSet(k, v){ const g = cg().give; g[k] = v; if(k === 'mercs' && !v) g.only = false; cgGiveRepaint(k === 'adding'); }
/* One unit's edit request from the menu. */
function cgGiveBody(type){
  const c = cg(), g = c.give, r = g.rows[type], kind = c.saved.kind === 'info' ? 'info' : 'card';
  const body = {mod: state.src, unit: type, [kind + '_src']: c.saved.path};
  if(g.mercs){ body[kind + '_folders'] = [cgGiveMerc(kind)]; if(g.only) body[kind + '_only'] = true; return body; }
  body[kind + '_folders'] = [...r.picked];
  // a faction added with +, and still marked, given ownership of the unit
  const adds = [...r.picked].filter(f => !r.owned.includes(f));
  if(adds.length) body.field_overrides = {ownership: [...r.owned, ...adds].join(', ')};
  return body;
}
/* now: Apply now, with no Preview first (the server checks the edit as it applies it) */
async function cgGive(apply, now){
  const c = cg(), g = c.give;
  if(!c.saved || !g) return;
  const types = g.order.filter(t => g.rows[t].on && (g.mercs || g.rows[t].picked.size));
  if(!types.length){ toast(tt('cards.gen_unit_first')); return; }
  if(apply && !now && !(g.plans && g.plans.length)) return;
  g.done = [];
  const out = [];
  for(const type of types){
    try{
      const r = await api.post('/api/edit/' + (apply ? 'apply' : 'plan'), cgGiveBody(type));
      out.push(r.error ? {unit: type, error: r.error} : {unit: type, ...r});
    }catch(e){ out.push({unit: type, error: errText(e)}); }
  }
  if(cg() !== c || c.give !== g) return;
  if(apply){
    const bad = out.filter(p => p.error || (p.errors || []).length);
    toast(bad.length ? bad.map(p => p.unit + ': ' + (p.error || p.errors.join(', '))).join('; ') : tt('cards.gen_given_n', {n: out.length}));
    g.plans = bad.length ? bad : null;
    g.done = out.filter(p => !bad.includes(p)).map(p => p.unit);
    // the pictures now in the mod: fetched afresh
    if(g.done.length) state.iconV = Date.now();
  }else g.plans = out;
  const el = document.getElementById('cgSaveResult'); if(el) el.innerHTML = cgSavedHtml();
}
/* 2026-11-24: a unit the card was given to, opened in the unit editor in a new tab */
function cgOpenUnit(type){ window.open(`/?mod=${enc(state.src)}&edit=${enc(type)}`, '_blank'); }
/* 2026-11-24: Open file location for a card just saved, in its message too */
function cgReveal(path){ api.post('/api/armory/cards/reveal',{path}).then(r => { if(!r.ok) toast(tt('cards.gen_reveal_failed')); }).catch(e => toast(errText(e))); }
function cgToastReveal(path){
  const t = document.getElementById('toast'); if(!t) return;
  const b = document.createElement('button'); b.className = 'mini'; b.textContent = tt('editor.open_file_location');
  b.onclick = () => cgReveal(path); t.insertBefore(b,t.querySelector('.toastx'));
}
async function cgSave(hd){
  const c = cg(), name = c.name.trim(), mod = state.src;
  if(!name){ toast(tt('cards.gen_name_first')); return; }
  if(!document.getElementById('cgCard')) return;
  try{
    // the card made now, and its HD render (not the view) saved for Save HD
    clearTimeout(CG_WORK.cardTimer); await cgCardDraw();
    const canvas = hd ? CG_WORK.hdCanvas : document.getElementById('cgCard');
    if(!canvas) return;
    const kind = hd ? 'hd' : cgIsInfo() ? 'info' : c.size === 'custom' ? 'custom' : 'card';
    const r = await api.post('/api/armory/cards/save',{name,kind,size:[canvas.width,canvas.height],png:canvas.toDataURL('image/png')});
    if(r.error) throw new Error(r.error);
    if(hd){ toast(tt('cards.gen_saved',{path:r.path})); cgToastReveal(r.path); return; }
    if(cg() !== c) return;
    c.saved = r; c.give = null;
    // the units the menu offers: the unit picker's list, read here for Armory Studio's model
    if(!CG_UNIT.units || CG_UNIT.units.mod !== mod){
      try{ CG_UNIT.units = {mod, list: (await cgGet('/api/armory/templates?mod=' + enc(mod))).units || []}; }catch(e){ CG_UNIT.units = {mod, list: []}; }
    }
    if(cgHere() && state.src === mod && cg() === c) cgPaint();
  }catch(e){ c.err = errText(e); const el = document.getElementById('cgError'); if(el) el.textContent = c.err; }
}
function cgScreenPoint(p){
  const camera = CG_WORK.camera, hd = document.getElementById('cgHd');
  const world = cgMatrixPoint(camera.pre,p); world[0] = -world[0];
  const clip = cgProject(armMul(camera.proj,camera.view),world);
  return [(clip[0]+1)*hd.width/2,(1-clip[1])*hd.height/2];
}
function cgOverlay(){
  const overlay = document.getElementById('cgHdUi'), hd = document.getElementById('cgHd');
  if(!overlay || !hd) return;
  const box = hd.getBoundingClientRect(), host = document.getElementById('cgHdView').getBoundingClientRect();
  const scale = Math.min(box.width/hd.width,box.height/hd.height);
  const width = hd.width*scale,height = hd.height*scale;
  Object.assign(overlay.style,{left:(box.left-host.left+(box.width-width)/2)+'px',top:(box.top-host.top+(box.height-height)/2)+'px',width:width+'px',height:height+'px'});
  overlay.width = hd.width; overlay.height = hd.height;
  const ctx = overlay.getContext('2d'), pref = typeof look === 'function' ? look() : {}, cut = CG_WORK.cut;
  // what lies outside the card dimmed, and the card's edge drawn plain
  // (2026-11-24: the view's Overlay toggle)
  if(cut && cg().overlay){
    const lw = Math.max(2,hd.width/200);
    ctx.fillStyle = 'rgba(8,10,14,0.5)'; ctx.beginPath(); ctx.rect(0,0,hd.width,hd.height); ctx.rect(cut.x,cut.y,cut.w,cut.h); ctx.fill('evenodd');
    ctx.lineWidth = lw*3; ctx.strokeStyle = 'rgba(0,0,0,0.85)'; ctx.strokeRect(cut.x-lw,cut.y-lw,cut.w+lw*2,cut.h+lw*2);
    ctx.lineWidth = lw; ctx.strokeStyle = (pref.colours || {}).accent || '#f4ce61'; ctx.strokeRect(cut.x-lw,cut.y-lw,cut.w+lw*2,cut.h+lw*2);
  }
  // 2026-11-24: the experience overlay has a button of its own (cgViewBarHtml)
  if(cut && cg().guide && !cgIsInfo()) cgGuideDraw(ctx,cut);
  CG_WORK.handles = [];
  // 2026-11-24: drawn before the view's first draw (a picture landing, a hover)
  // there is no camera yet to put the handles through
  if(!CG_WORK.camera || CG_WORK.rest || cgMode() !== 'pose' || !cgRigActive() || !cg().rig.handles || !armAnim().data) return;
  const rig = cgRigLayout(), W = crSolve(rig,cg().rig.basis,cgRigType()), anim = armAnim().data;
  const pelvis = rig.bones.findIndex(b => b.c === 'm' && /pelvis/i.test(b.n));
  const ai = anim.bones.findIndex(b => /pelvis/i.test(b.name));
  const bind = armAnim().bind, origin = ai >= 0 && bind ? bind[ai] : [0,0,0];
  const rest = pelvis >= 0 ? crPos(rig.bones[pelvis].m) : [0,0,0];
  // the controllers a pose is made with (CG_BONES)
  for(const name of CG_BONES){
    const i = rig.byName.get(name); if(i === undefined) continue;
    const p = crPos(W[i]), delta = [p[0]-rest[0],p[2]-rest[2],p[1]-rest[1]];
    let game = delta.map((v,k) => v+origin[k]);
    // on a horse: carried as the man's bones are (v3aCarry)
    const k = armAnim().carry;
    if(k){ const d = v3aApply(k.root.m,game.map((v,j) => v+k.off[j])); game = d.map((v,j) => k.root.p[j]+k.lift[j]+v); }
    const point = cgScreenPoint(game);
    CG_WORK.handles.push({name,i,point,W,game});
  }
  // 2026-12-11: the mount's controllers, where its rig puts them, lifted as it is
  const mr = cgMountRig(), carry = armAnim().carry;
  if(mr && carry){
    const MW = crSolveMount(mr,cg().rig.basis);
    mr.bones.forEach((b,i) => {
      if(b.c !== 'c') return;
      const game = crToGame(crPos(MW[i])).map((v,j) => v+carry.lift[j]);
      CG_WORK.handles.push({name:b.n,i,point:cgScreenPoint(game),W:MW,game});
    });
  }
  const radius = Math.max(6,hd.width/90);
  ctx.lineWidth = Math.max(1,hd.width/400); ctx.globalAlpha = 0.85;
  for(const side of ['left','right']) for(const pair of [['elbow','frist'],['knee','angle']]){
    const a = CG_WORK.handles.find(x => !crIsMount(x.name) && x.name.includes(pair[0]) && x.name.includes(side)), b = CG_WORK.handles.find(x => !crIsMount(x.name) && x.name.includes(pair[1]) && x.name.includes(side));
    if(a && b){ ctx.strokeStyle = side === 'left' ? '#58aaff' : '#ff7766'; ctx.beginPath(); ctx.moveTo(...a.point); ctx.lineTo(...b.point); ctx.stroke(); }
  }
  for(const a of CG_WORK.handles){
    const b = crIsMount(a.name) && a.name.startsWith(CR_MOUNT + 'knee ') && CG_WORK.handles.find(x => x.name === CR_MOUNT + 'foot ' + a.name.slice(CR_MOUNT.length + 5));
    if(b){ ctx.strokeStyle = /left/.test(a.name) ? '#58aaff' : '#ff7766'; ctx.beginPath(); ctx.moveTo(...a.point); ctx.lineTo(...b.point); ctx.stroke(); }
  }
  for(const h of CG_WORK.handles){
    const [x,y] = h.point, picked = h.name === CG_WORK.boneSel, active = picked || h.name === CG_WORK.hover;
    const r = radius*(active ? 1.3 : 1);
    if(picked){ ctx.save(); ctx.lineWidth *= 2.5; ctx.strokeStyle = '#ffffff'; ctx.beginPath(); ctx.arc(x,y,r*1.9,0,Math.PI*2); ctx.stroke(); ctx.restore(); }
    ctx.fillStyle = /left/.test(h.name) ? '#58aaff' : /right/.test(h.name) ? '#ff7766' : (pref.colours || {}).accent || '#f4ce61';
    ctx.strokeStyle = active ? '#fff' : '#181818'; ctx.beginPath();
    if(/elbow|knee/.test(h.name)){ ctx.moveTo(x,y-r); ctx.lineTo(x+r,y); ctx.lineTo(x,y+r); ctx.lineTo(x-r,y); ctx.closePath(); }
    else if(/angle|Mount foot/.test(h.name)) ctx.rect(x-r,y-r*0.6,r*2,r*1.2);
    else ctx.arc(x,y,r,0,Math.PI*2);
    ctx.fill(); ctx.stroke();
  }
  cgGizmoDraw(ctx);
}
/* 130j: Blender's rotation rings on the selected controller, one per axis
   (X red, Y green, Z blue, Blender's axes: Z up), with the rig's Rings toggle
   on. A drag along a ring turns the bone about that axis (the R op with the
   axis set: cgOpBone), let go to keep it, a right click puts it back. */
const CG_GIZMO = [['x','#e8505a'],['y','#7cc24a'],['z','#4f8fe8']];
function cgGizmoDraw(ctx){
  CG_WORK.gizmo = [];
  const h = cg().rig.gizmo && CG_WORK.handles.find(x => x.name === CG_WORK.boneSel), hd = document.getElementById('cgHd');
  if(!h || !hd) return;
  // a ring about a twelfth of the view across, whatever the zoom
  const up = cgScreenPoint(h.game.map((v,j) => v+(j === 1 ? 0.1 : 0))), per = Math.hypot(up[0]-h.point[0],up[1]-h.point[1]) || 1;
  const R = 0.1*(hd.width/12)/per, active = CG_WORK.op && CG_WORK.op.gizmo ? CG_WORK.op.axis : '';
  ctx.save(); ctx.globalAlpha = 0.95;
  CG_GIZMO.forEach(([axis,colour],k) => {
    const u = cgBlenderAxis((k+1)%3), v = cgBlenderAxis((k+2)%3), pts = [];
    for(let i = 0; i <= 64; i++){ const t = i/64*Math.PI*2; pts.push(cgScreenPoint(h.game.map((g,j) => g+R*(Math.cos(t)*u[j]+Math.sin(t)*v[j])))); }
    ctx.lineWidth = Math.max(1.5,hd.width/(axis === active ? 260 : 420)); ctx.strokeStyle = colour;
    ctx.beginPath(); pts.forEach((q,i) => i ? ctx.lineTo(...q) : ctx.moveTo(...q)); ctx.stroke();
    CG_WORK.gizmo.push({axis,pts});
  });
  ctx.restore();
}
/* the ring under the pointer, if any: its axis */
function cgGizmoHit(event){
  const p = cgPointerPoint(event), hd = document.getElementById('cgHd'), tol = Math.max(6,hd.width/150);
  let best = null, bd = tol;
  for(const g of CG_WORK.gizmo || []) for(let i = 1; i < g.pts.length; i++){
    const a = g.pts[i-1], b = g.pts[i], dx = b[0]-a[0], dy = b[1]-a[1], L = dx*dx+dy*dy || 1;
    const t = Math.max(0,Math.min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/L)), d = Math.hypot(a[0]+t*dx-p[0],a[1]+t*dy-p[1]);
    if(d < bd){ bd = d; best = g.axis; }
  }
  return best;
}
function cgGizmoToggle(){ const r = cg().rig; r.gizmo = !r.gizmo; cgBoneRefresh(); cgOverlay(); }
/* 2026-11-24: the Blender kit's camera preview (Medieval-2-Toolkit,
   assets/Camera Preview.png): the game's experience chevrons, soldier count and
   weapon and shield icons, 48x66 at 10x for a 48x64 card, its top on the card's
   top and its two spare rows below, cut off as the kit's guideOffset does. */
function cgGuideDraw(ctx,cut){
  // a picture that failed to come is asked for again on the next draw
  const img = CG_WORK.guide || (CG_WORK.guide = Object.assign(new Image(),{onload:() => { if(cgHere()) cgOverlay(); },
    onerror:() => { CG_WORK.guide = null; }, src:'/img/card_guide.png'}));
  if(!img.complete || !img.naturalWidth) return;
  ctx.save(); ctx.beginPath(); ctx.rect(cut.x,cut.y,cut.w,cut.h); ctx.clip();
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(img,cut.x,cut.y,cut.w,cut.w*img.naturalHeight/img.naturalWidth);
  ctx.restore();
}
function cgPointerPoint(event){
  const hd = document.getElementById('cgHd'), box = hd.getBoundingClientRect();
  const s = Math.min(box.width/hd.width,box.height/hd.height);
  return [(event.clientX-box.left-(box.width-hd.width*s)/2)/s,(event.clientY-box.top-(box.height-hd.height*s)/2)/s];
}
function cgHit(event){ return cgHits(event)[0]; }
/* 2026-11-24: every handle under the pointer, nearest first: a click on the
   picked one again picks the next (as Blender's does). */
function cgHits(event){
  const p = cgPointerPoint(event), hd = document.getElementById('cgHd');
  const radius = Math.max(10,hd.width/60), d = h => Math.hypot(h.point[0]-p[0],h.point[1]-p[1]);
  return CG_WORK.handles.filter(h => d(h) < radius).sort((a,b) => d(a)-d(b));
}
function cgSyncCamera(){
  const c = cg();
  for(const key of ['yaw','pitch','scale','height']){
    const input = document.querySelector(`[data-cg-group="cam"][data-cg-key="${key}"]`), label = document.getElementById('cgv_cam_' + key);
    if(input){ input.min = Math.min(Number(input.min),c.cam[key]); input.max = Math.max(Number(input.max),c.cam[key]); input.value = c.cam[key]; }
    if(label) label.textContent = Math.round(c.cam[key]*100)/100;
  }
  const reset = document.getElementById('cgReset'); if(reset) reset.disabled = cgPlacementReset();
}
function cgMoveWorld(dx,dy){
  const c = cg(), camera = CG_WORK.camera, hd = document.getElementById('cgHd');
  const yaw = c.cam.yaw*Math.PI/180,pitch = c.cam.pitch*Math.PI/180;
  const right = [Math.cos(yaw),0,-Math.sin(yaw)], up = [-Math.sin(pitch)*Math.sin(yaw),Math.cos(pitch),-Math.sin(pitch)*Math.cos(yaw)];
  const v = right.map((x,k) => x*dx*camera.width/hd.width-up[k]*dy*camera.height/hd.height); v[0] = -v[0]; return v;
}
function cgWire(){
  const hd = document.getElementById('cgHd'); if(!hd) return;
  if(CG_WORK.resize) CG_WORK.resize.disconnect();
  if(typeof ResizeObserver === 'function'){
    CG_WORK.resize = new ResizeObserver(() => { if(cgHere() && document.getElementById('cgHd') === hd) cgViewAsk(); });
    CG_WORK.resize.observe(hd);
  }
  let drag = null, last = [0,0];
  CG_WORK.op = null;
  hd.addEventListener('contextmenu',e => { e.preventDefault(); });
  hd.addEventListener('auxclick',e => { if(e.button === 1) e.preventDefault(); });
  // Shift + click is a view control, never a text selection
  hd.addEventListener('mousedown',e => { if(e.shiftKey) e.preventDefault(); });
  hd.addEventListener('wheel',e => {
    e.preventDefault();
    // the wheel zooms the view; with Ctrl it zooms the card's own camera
    if(e.ctrlKey){ cg().cam.scale = Math.max(0.2,Math.min(6,cg().cam.scale*Math.exp(e.deltaY*0.001))); cgSyncCamera(); cgMoved(); return; }
    const v = cgViewState(); v.zoom = Math.max(0.3,Math.min(12,v.zoom*Math.exp(-e.deltaY*0.0015))); cgViewAsk();
  },{passive:false});
  hd.addEventListener('pointerdown',e => {
    hd.focus(); last = cgPointerPoint(e);
    // a G or R under way: a left click keeps it, a right click puts it back
    if(CG_WORK.op){ e.preventDefault(); if(e.button === 2) cgOpCancel(); else if(e.button === 0) cgOpAccept(); return; }
    // 2026-11-23: Simple (Armory's setting): a left drag off the rig's handles
    // turns the view, a right drag moves it; Blender's middle button as before.
    // A click on a handle selects that bone, a click off them lets it go.
    const simple = armNav() === 'simple';
    if(e.button === 1 || e.altKey && e.button === 0){ e.preventDefault(); drag = {kind:'camera'}; }
    else if(simple && e.button === 2){ e.preventDefault(); drag = {kind:'camera',pan:true}; }
    else if(e.button === 0 && cgGizmoHit(e)){
      // 130j: a drag on a ring turns the selected bone about its axis
      e.preventDefault();
      const h = CG_WORK.handles.find(x => x.name === CG_WORK.boneSel);
      CG_WORK.op = {kind:'r',bone:CG_WORK.boneSel,axis:cgGizmoHit(e),start:JSON.parse(JSON.stringify(cg().rig.basis)),pivot:h ? h.point : null,gizmo:true};
      drag = {kind:'gizmo'};
    }
    else if(e.button === 0){
      const hits = cgHits(e), hit = hits.find(h => h.name === CG_WORK.boneSel) || hits[0];
      if(hit){ drag = {kind:'rig',handle:hit,click:[e.clientX,e.clientY],cycle:hits.length > 1 && hit.name === CG_WORK.boneSel ? hits : null}; cgBoneSelect(hit.name); }
      else drag = {kind:simple ? 'camera' : 'none',click:[e.clientX,e.clientY]};
    }
    if(drag) hd.setPointerCapture(e.pointerId);
  });
  hd.addEventListener('pointermove',e => {
    const p = cgPointerPoint(e), dx=p[0]-last[0],dy=p[1]-last[1]; last=p;
    const c = cg(), op = CG_WORK.op;
    if(op){
      // the first move after a G or R from a button only finds the mouse
      if(op.fresh){ op.fresh = false; return; }
      if(op.bone) cgOpBone(op,p,dx,dy);
      else if(op.grp){
        // a whole model: moved, or scaled about its middle (cgXf)
        const f = Math.exp((dx-dy)*0.006), movement = cgMoveWorld(dx,dy), i = op.axis ? 'xyz'.indexOf(op.axis) : -1;
        c.gxf = {...(c.gxf || {})};
        const g = c.gxf[op.grp] = JSON.parse(JSON.stringify(cgGroupXf(op.grp)));
        if(op.kind === 's') g.s = Math.max(0.05,Math.min(20,(Number(g.s) || 1)*f));
        else if(i >= 0) g.t[i] += (dx-dy)*CG_WORK.camera.height/hd.height;
        else g.t = g.t.map((v,k) => v+movement[k]);
        const out = document.querySelector(`[data-cggs="${CSS.escape(op.grp)}"]`); if(out) out.textContent = Math.round(g.s*100)/100;
      }else if(op.objs){
        // each picked object by the card's own transform for it (c.oxf)
        c.oxf = {...(c.oxf || {})};
        const f = Math.exp((dx-dy)*0.006), movement = cgMoveWorld(dx,dy), i = op.axis ? 'xyz'.indexOf(op.axis) : -1;
        for(const id of op.objs){
          const x = c.oxf[id] = JSON.parse(JSON.stringify(c.oxf[id] || {t:[0,0,0],r:[0,0,0],s:[1,1,1]}));
          if(op.kind === 's'){ if(i >= 0) x.s[i] = Math.max(0.01,x.s[i]*f); else x.s = x.s.map(v => Math.max(0.01,v*f)); }
          else if(op.kind === 'r'){ if(i >= 0) x.r[i] += dx*0.3; else{ x.r[1] += dx*0.3; x.r[0] += dy*0.3; } }
          else if(i >= 0) x.t[i] += (dx-dy)*CG_WORK.camera.height/hd.height;
          else x.t = x.t.map((v,k) => v+movement[k]);
        }
        cgObjXfSync();
      }else{
        if(op.kind === 's') c.xf.s = Math.max(0.05,Math.min(20,(Number(c.xf.s) || 1)*Math.exp((dx-dy)*0.006)));
        else if(op.kind === 'r'){
          if(op.axis) c.xf.r['xyz'.indexOf(op.axis)] += dx*0.3;
          else{ c.xf.r[1] += dx*0.3; c.xf.r[0] += dy*0.3; }
        }else{
          const movement = cgMoveWorld(dx,dy);
          if(op.axis){ const i='xyz'.indexOf(op.axis); c.xf.t[i] += (dx-dy)*CG_WORK.camera.height/hd.height; }
          else c.xf.t = c.xf.t.map((v,i) => v+movement[i]);
        }
        cgSyncCamera();
      }
      cgDraw(); return;
    }
    if(!drag){ const hit = cgHit(e), name = hit ? hit.name : ''; if(CG_WORK.hover !== name){ CG_WORK.hover=name; cgOverlay(); } return; }
    if(drag.click && Math.hypot(e.clientX-drag.click[0],e.clientY-drag.click[1]) > 3) drag.moved = true;
    if(drag.kind === 'camera'){
      if(e.ctrlKey) c.cam.scale = Math.max(0.2,Math.min(6,c.cam.scale*Math.exp(dy*0.005)));
      // a pan moves the view, not the card; the card's frame goes with the model
      else if(e.shiftKey || drag.pan){ cgViewPan(dx,dy); return; }
      // Armory Studio's turn: a drag right swings the eye left round the model
      else{ c.cam.yaw -= dx*0.2; c.cam.pitch = Math.max(-60,Math.min(80,c.cam.pitch+dy*0.2)); }
      cgSyncCamera(); cgMoved();
    }else if(drag.kind === 'rig'){
      const name = drag.handle.name;
      if(name === 'IK Head' || cgMountFk(name)){
        const ch = c.rig.basis[name] = {...c.rig.basis[name]}, angles = ch.e ? [...ch.e] : ch.q ? crToEuler(crQuat(ch.q)) : [0,0,0];
        angles[0] += dy*0.003; angles[2] += dx*0.003; ch.e = angles; delete ch.q;
      }else cgBoneMove(name,dx,dy,'');
      cgBoneRefresh(); cgDraw();
    }
  });
  hd.addEventListener('dblclick',e => { if(e.button === 0 && !cgHit(e)) cgViewReset(); });
  hd.addEventListener('pointerup',e => {
    const d = drag; drag = null;
    if(hd.hasPointerCapture(e.pointerId)) hd.releasePointerCapture(e.pointerId);
    if(d && d.kind === 'gizmo'){ cgOpAccept(); cgOverlay(); return; }
    if(d && d.kind === 'rig'){ if(d.cycle && !d.moved){ const i = d.cycle.findIndex(h => h.name === CG_WORK.boneSel); cgBoneSelect(d.cycle[(i+1) % d.cycle.length].name); cgOverlay(); } return; }
    if(d && d.click && !d.moved){ if(cgMode() === 'object') cgObjClick(cgPointerPoint(e)); else cgBoneSelect(''); }
  });
  hd.addEventListener('keydown',e => cgViewKey(e,false));
  // 2026-11-24: the keys work after a Pick in the object list too, not only
  // once the view itself has been clicked
  if(!CG_WORK.keysWired){
    CG_WORK.keysWired = true;
    document.addEventListener('keydown',e => {
      const t = e.target, hd = document.getElementById('cgHd');
      if(!cgHere() || cgPicking() || !hd || t === hd || e.ctrlKey || e.metaKey || e.altKey) return;
      if(t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
      cgViewKey(e,true);
    });
  }
}
function cgViewKey(e,outside){
  const key = e.key.toLowerCase(), op = CG_WORK.op;
  if(key === 'escape'){ if(!op && outside) return; e.preventDefault(); if(op) cgOpCancel(); else cgBoneSelect(''); return; }
  if(key === 'enter'){ if(!op) return; e.preventDefault(); cgOpAccept(); return; }
  if(op && ['x','y','z'].includes(key)){ e.preventDefault(); op.axis = op.axis === key ? '' : key; return; }
  // from outside the view, the first move only finds the mouse (op.fresh)
  if(!op && ['g','r','s'].includes(key)){ e.preventDefault(); cgOpStart(key,outside); }
  else if(!op && key === 'a' && !e.ctrlKey && !e.metaKey){ e.preventDefault(); cgSelectAll(); }
}
/* --- 2026-11-23: the rig's bones picked and moved as in Blender ----------------
   A click on a handle selects that controller; G moves it, R turns it (about
   the line of sight, or with X, Y or Z about Blender's axis: Z up), a click or
   Enter keeps it, Esc or a right click puts it back. With no bone selected G
   and R move and turn the whole model, as before. */
const CG_BONES = ['IK Pelvis','IK Torso Controller','IK Head','IK shoulder right','IK shoulder left','IK frist right','IK frist  left','IK angle right','IK angle left','IK elbow right','IK elbow left','IK knee right','IK knee left'];
function cgBoneSelect(name){
  if(CG_WORK.boneSel === name) return;
  CG_WORK.boneSel = name; cgBoneRefresh(); cgOverlay();
}
function cgBoneRefresh(){ const el = document.getElementById('cgBone'); if(el) el.innerHTML = cgBoneHtml(); }
function cgBoneHtml(){
  const name = CG_WORK.boneSel || '', ch = name ? cg().rig.basis[name] || {} : {};
  const l = ch.l || [0,0,0], e = ch.e || (ch.q ? crToEuler(crQuat(ch.q)) : [0,0,0]), op = CG_WORK.op;
  const num = (k,i,v,step) => `<input class="armnum" type="number" step="${step}" value="${Math.round(v*1000)/1000}" onchange="cgBoneSet('${k}',${i},+this.value)">`;
  return `${cgField(tt('cards.gen_bone'), `<select onchange="cgBoneSelect(this.value)"><option value="">${tt('cards.gen_bone_none')}</option>${cgBoneNames().map(n => `<option value="${esc(n)}"${n === name ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select>`)}
    ${name ? `<div class="cgbonegrid"><span>${tt('cards.gen_bone_loc')}</span>${l.map((v,i) => num('l',i,v,0.01)).join('')}<span>${tt('cards.gen_bone_rot')}</span>${e.map((v,i) => num('e',i,v*180/Math.PI,1)).join('')}</div>
    <div class="armexprow"><button class="mini${op && op.bone && op.kind === 'g' ? ' on' : ''}" title="${ttA('cards.gen_bone_move_title')}" onclick="cgOpStart('g',true)">${tt('cards.gen_bone_move')}</button>
      <button class="mini${op && op.bone && op.kind === 'r' ? ' on' : ''}" title="${ttA('cards.gen_bone_turn_title')}" onclick="cgOpStart('r',true)">${tt('cards.gen_bone_turn')}</button>
      <button class="mini" onclick="cgBoneClear()">${tt('cards.gen_bone_reset')}</button>
      <button class="mini${cg().rig.gizmo ? ' on' : ''}" title="${ttA('cards.gen_bone_rings_title')}" onclick="cgGizmoToggle()">${tt('cards.gen_bone_rings')}</button></div>` : ''}`;
}
function cgBoneSet(k,i,v){
  const name = CG_WORK.boneSel; if(!name || !isFinite(v)) return;
  const basis = cg().rig.basis, ch = basis[name] = {...basis[name]};
  if(k === 'l'){ ch.l = [...(ch.l || [0,0,0])]; ch.l[i] = v; }
  else{ const e = ch.e ? [...ch.e] : ch.q ? crToEuler(crQuat(ch.q)) : [0,0,0]; e[i] = v*Math.PI/180; ch.e = e; delete ch.q; }
  cgDraw();
}
function cgBoneClear(){ const name = CG_WORK.boneSel; if(!name) return; delete cg().rig.basis[name]; cgBoneRefresh(); cgDraw(); }
function cgOpStart(kind,fromButton){
  // a controller is moved and turned, never scaled: S scales the model
  const c = cg(), name = kind !== 's' && cgMode() === 'pose' && cgRigActive() && CG_WORK.boneSel;
  const objs = cgMode() === 'object' && !CG_WORK.selAll && cgSelected(), grp = cgMode() === 'object' && !CG_WORK.selAll && CG_WORK.grpSel;
  if(!CG_WORK.camera) return;
  CG_WORK.op = name ? {kind,bone:name,axis:'',start:JSON.parse(JSON.stringify(c.rig.basis)),fresh:!!fromButton}
    : grp && kind !== 'r' ? {kind,grp,axis:'',start:JSON.parse(JSON.stringify(c.gxf || {})),fresh:!!fromButton}
    : objs && objs.length ? {kind,objs,axis:'',start:JSON.parse(JSON.stringify(c.oxf || {})),fresh:!!fromButton}
    : {kind,axis:kind === 'r' ? 'y' : '',start:JSON.parse(JSON.stringify(c.xf)),fresh:!!fromButton};
  if(name){ const h = CG_WORK.handles.find(x => x.name === name); CG_WORK.op.pivot = h ? h.point : null; cgBoneRefresh(); }
  const hd = document.getElementById('cgHd'); if(hd) hd.focus();
}
function cgOpCancel(){
  const op = CG_WORK.op; if(!op) return;
  CG_WORK.op = null;
  if(op.bone) cg().rig.basis = op.start; else if(op.grp) cg().gxf = op.start; else if(op.objs){ cg().oxf = op.start; cgObjXfSync(); } else cg().xf = op.start;
  cgSyncCamera(); cgBoneRefresh(); cgDraw();
}
function cgOpAccept(){ if(!CG_WORK.op) return; CG_WORK.op = null; cgSyncCamera(); cgBoneRefresh(); }
function cgOpBone(op,p,dx,dy){
  if(op.kind === 'g') cgBoneMove(op.bone,dx,dy,op.axis);
  else if(op.pivot){
    const angle = Math.atan2(p[1]-op.pivot[1],p[0]-op.pivot[0]);
    if(op.angle != null){ const d = angle-op.angle; cgBoneTurn(op.bone,Math.atan2(Math.sin(d),Math.cos(d)),op.axis); }
    op.angle = angle;
  }
  cgBoneRefresh();
}
/* Blender's axis k (Z up) in the game's space (y up), and back. */
const cgBlenderAxis = k => { const b = [0,0,0]; b[k] = 1; return [b[0],b[2],b[1]]; };
function cgBoneBase(name){
  const c = cg(), mount = crIsMount(name), rig = mount ? cgMountRig() : cgRigLayout(), i = rig ? rig.byName.get(name) : undefined;
  if(i === undefined) return null;
  const W = mount ? crSolveMount(rig,c.rig.basis) : crSolve(rig,c.rig.basis,cgRigType()), bone = rig.bones[i];
  return bone.p < 0 ? bone.m : crMul(W[bone.p],rig.rel[i]);
}
function cgBoneMove(name,dx,dy,axis){
  const base = cgBoneBase(name); if(!base) return;
  let game = cgMoveWorld(dx,dy);
  if(axis){
    // along the axis as it is drawn: how far the mouse went down its line on screen
    const h = CG_WORK.handles.find(x => x.name === name), o = h ? h.game : [0,0,0], g = cgBlenderAxis('xyz'.indexOf(axis));
    const s0 = cgScreenPoint(o), s1 = cgScreenPoint(o.map((v,j) => v+g[j]*0.1)), sv = [s1[0]-s0[0],s1[1]-s0[1]];
    const amount = (dx*sv[0]+dy*sv[1])/(sv[0]*sv[0]+sv[1]*sv[1] || 1)*0.1;
    game = g.map(v => v*amount);
  }
  const ch = cg().rig.basis[name] = {...cg().rig.basis[name]}, local = crR3(crT3(crRot(base)),[game[0],game[2],game[1]]);
  ch.l = (ch.l || [0,0,0]).map((v,j) => v+local[j]);
}
function cgBoneTurn(name,angle,axis){
  const base = cgBoneBase(name); if(!base) return;
  let ax;
  if(axis){ ax = [0,0,0]; ax['xyz'.indexOf(axis)] = 1; }
  else{
    // the line of sight, from the page's space (x mirrored) into the rig's
    const cam = CG_WORK.camera, v = crNorm(crSub(cam.eye,cam.target));
    ax = [-v[0],v[2],v[1]];
  }
  const ch = cg().rig.basis[name] = {...cg().rig.basis[name]}, cur = ch.q ? crQuat(ch.q) : ch.e ? crEuler(ch.e) : [1,0,0, 0,1,0, 0,0,1];
  const local = crNorm(crR3(crT3(crPure(crRot(base))),ax));
  ch.e = crToEuler(crR3Mul(crAxisAngle(local,CG_TURN*angle),cur)); delete ch.q;
}
const CG_TURN = -1;
/* --- 2026-11-23: the pose library's pictures, drawn on this model a few at a
   time and kept until the model, its parts or the rig change. */
function cgPoseThumbs(){
  const imgs = [...document.querySelectorAll('img[data-cgpose]')];
  if(!imgs.length || !cgRigActive() || !armAnim().data) return;
  // the man alone: a horse under him is not in the picture
  // 2026-11-24: the man and, when he rides it, his mount
  const objects = cgObjects().filter(o => !cgStill(o)), sig = [cgRigType(),armAnim().skel,objects.map(o => o.id + ':' + cgPartKey(o)).join(',')].join('|');
  if(CG_WORK.thumbSig !== sig || !CG_WORK.poseThumbs){ CG_WORK.thumbSig = sig; CG_WORK.poseThumbs = new Map(); }
  const poses = cgLibPoses(), keyOf = img => { const p = poses[+img.dataset.cgpose] || {}; return p.c + '|' + p.n; };
  const todo = imgs.filter(img => { const url = CG_WORK.poseThumbs.get(keyOf(img)); if(url){ img.src = url; return false; } return true; });
  if(!todo.length) return;
  const run = CG_WORK.thumbRun = (CG_WORK.thumbRun || 0) + 1;
  const step = () => {
    if(run !== CG_WORK.thumbRun || !cgHere() || CG_WORK.thumbSig !== sig || !cgRigActive()) return;
    const t0 = performance.now();
    while(todo.length && performance.now()-t0 < 40){
      const img = todo.shift();
      if(!img.isConnected) continue;
      const url = cgPoseThumb(+img.dataset.cgpose,objects);
      if(url){ CG_WORK.poseThumbs.set(keyOf(img),url); img.src = url; }
    }
    armAnimPose(objects);
    if(todo.length) setTimeout(step,0);
  };
  setTimeout(step,0);
}
/* 2026-11-24: every picture through one camera, as the Blender kit's pose
   library is: framed once on the rig's own rest pose, the card's default turn,
   so a pose that raises an arm or crouches shows it rather than being
   re-framed to fill the picture. */
function cgThumbFrame(objects){
  const f = CG_WORK.thumbFrame;
  if(f && f.sig === CG_WORK.thumbSig) return f;
  const r = cg().rig, keep = r.basis;
  r.basis = {};
  try{
    armAnimPose(objects);
    // the body, not what it carries: a spear held up made every man small.
    // As tight as the Blender kit's: head to shins, the feet just cut off.
    const body = objects.filter(o => !/^(primary|secondary|shield|weapon|equipment|ramrod)/i.test(o.name || ''));
    const [lo,hi] = cgBounds(body.length ? body : objects), tall = Math.max(0.1,hi[1]-lo[1]);
    // a rider and his mount: the whole of the two, the horse's hooves too
    const mounted = objects.some(o => o.still === 'mount'), wide = Math.max(hi[0]-lo[0],hi[2]-lo[2])*112/96;
    if(mounted) return CG_WORK.thumbFrame = {sig:CG_WORK.thumbSig,height:Math.max(tall,wide*0.8)*1.05,target:[-(lo[0]+hi[0])/2,(lo[1]+hi[1])/2,(lo[2]+hi[2])/2]};
    return CG_WORK.thumbFrame = {sig:CG_WORK.thumbSig,height:tall*0.9,target:[-(lo[0]+hi[0])/2,lo[1]+tall*0.56,(lo[2]+hi[2])/2]};
  }finally{ r.basis = keep; }
}
function cgPoseThumb(index,objects){
  const r = cg().rig, keep = r.basis, W = 96, H = 112, frame = cgThumbFrame(objects);
  r.basis = crApply({},cgLibPoses()[index],'whole');
  try{
    armAnimPose(objects);
    const height = frame.height, width = height*W/H, target = frame.target;
    const yaw = 20*Math.PI/180, pitch = 4*Math.PI/180;
    const eye = [target[0]+10*Math.cos(pitch)*Math.sin(yaw),target[1]+10*Math.sin(pitch),target[2]+10*Math.cos(pitch)*Math.cos(yaw)];
    const camera = {proj:[2/width,0,0,0,0,2/height,0,0,0,0,-0.01,0,0,0,0,1],view:v3LookAt(eye,target,[0,1,0]),eye,target};
    if(!armRender(objects,W,H,camera,{plain:true,card:true,light:cgLight(camera,20),bg:[0.3,0.33,0.38]})) return '';
    const canvas = cgCanvas(W,H); canvas.getContext('2d').drawImage(ARM.glCanvas,0,0,W,H,0,0,W,H);
    return canvas.toDataURL('image/jpeg',0.85);
  }finally{ r.basis = keep; }
}
