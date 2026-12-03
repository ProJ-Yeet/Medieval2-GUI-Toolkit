/* Phase 129: the card maker's presets, cards for many units at once, and the
   gallery of them (cardpreset.py on the server).

   A preset is the card's settings a unit does not own (CG_COPY_SKIP leaves the
   unit's own out), for one or more skeletons (none: any) and, if wanted, a
   culture or a faction. A skeleton may have several presets; a run takes the
   first saved, or one at random with Random. A run
   loads each unit of its target in turn, gives it its preset, draws it, saves
   its card as Save does and keeps it as the unit's session. The gallery shows
   every unit with a session; a click opens it here for edits by hand. */
const CG_PRE = {mod: '', list: [], skels: [], form: null, run: {kind: 'faction', value: '', units: [], preset: '', same: true, keep: true, random: false},
  job: null, gallery: false, q: '', fac: ''};

const CG_PRE_TARGET = {faction: 'cards.pre_target_faction', culture: 'cards.pre_target_culture', all: 'cards.pre_target_all', units: 'cards.pre_target_units'};
const CG_PRE_WHY = {session: 'cards.pre_why_session', skeleton: 'cards.pre_why_skeleton', none: 'cards.pre_why_none'};
async function cgPreLoad(mod){
  try{
    const r = await api.get('/api/armory/card_presets?mod=' + enc(mod));
    CG_PRE.list = r.presets || []; CG_PRE.skels = r.skeletons || [];
  }catch(e){ CG_PRE.list = []; CG_PRE.skels = []; }
  CG_PRE.mod = mod; CG_PRE.inst = null;
}
const cgPreUnits = () => ((CG_UNIT.units || {}).list || []);
const cgPreUnit = type => cgPreUnits().find(u => u.type === type);
function cgPreFactions(){ return [...new Set(cgPreUnits().flatMap(u => (u.factions || []).map(f => f.toLowerCase())))].sort((x, y) => cgFac(x).localeCompare(cgFac(y))); }
function cgPreCultures(){ return [...new Set(cgPreUnits().flatMap(u => u.cultures || []))].sort(); }
const cgPreClone = v => JSON.parse(JSON.stringify(v));

/* The card's settings as a preset keeps them; with the action and its time
   when the card is posed by one of the unit's animations. */
function cgPreSettings(){
  const c = cg(), keep = {};
  for(const [k, v] of Object.entries(c)) if(!CG_COPY_SKIP.has(k)) keep[k] = cgPreClone(v);
  let act = null;
  const a = armAnim();
  if(c.pose === 'anim' && a.list && a.key){
    const acts = (((a.list.skeletons || {})[a.skel] || {}).actions || []);
    const x = acts.find(x => String(x.slot != null ? x.slot : 'a:' + x.action) === a.key);
    if(x) act = {action: x.action, t: armAnimLength() ? a.t / armAnimLength() : 0};
  }
  return {c: keep, act};
}
function cgPreForm(){
  if(!CG_PRE.form){
    const u = cgPreUnit(CG_UNIT.unit);
    CG_PRE.form = {name: '', skeletons: u && u.skeleton ? [u.skeleton] : [], culture: '', faction: '', more: false};
  }
  return CG_PRE.form;
}
function cgPreOpts(list, current, any){
  return `<option value="">${esc(any)}</option>` + list.map(([v, label]) => `<option value="${esc(v)}"${v === current ? ' selected' : ''}>${esc(label)}</option>`).join('');
}
/* the skeletons a preset is for, ticked: the mod's, most units first, the
   ticked ones on top; the first eight shown until More */
function cgPreSkelList(){
  const f = cgPreForm(), on = new Set(f.skeletons), q = v => esc(JSON.stringify(v));
  const rows = CG_PRE.skels.map(s => s.skeleton);
  for(const k of f.skeletons) if(!rows.includes(k)) rows.unshift(k);
  rows.sort((x, y) => Number(on.has(y)) - Number(on.has(x)));
  const n = Object.fromEntries(CG_PRE.skels.map(s => [s.skeleton, s.units]));
  const shown = f.more ? rows : rows.slice(0, Math.max(8, on.size));
  return `<div class="cgpreskels">${shown.map(k => `<label class="armcheck"><input type="checkbox"${on.has(k) ? ' checked' : ''} onchange="cgPreSkel(${q(k)},this.checked)">${esc(n[k] ? tt('cards.pre_skel_n', {skeleton: k, n: n[k]}) : k)}</label>`).join('')}
    ${rows.length > shown.length ? `<button class="mini" onclick="cgPreForm().more=true;cgPreRepaint()">${tt('cards.pre_skel_more', {n: rows.length - shown.length})}</button>` : ''}
    <span class="count">${f.skeletons.length ? '' : tt('cards.pre_any_skeleton')}</span></div>`;
}
function cgPreSkel(k, on){ const f = cgPreForm(); f.skeletons = on ? [...new Set([...f.skeletons, k])] : f.skeletons.filter(x => x !== k); cgPreRepaint(); }
function cgPreTag(p){
  return [(p.skeletons || []).join(', ') || tt('cards.pre_any_skeleton'), p.culture, p.faction && cgFac(p.faction)].filter(Boolean).join(' · ');
}
function cgPreBody(){
  const f = cgPreForm(), r = CG_PRE.run, job = CG_PRE.job, q = v => esc(JSON.stringify(v)), unit = !!(CG_UNIT.unit && CG_UNIT.objects.length);
  const facs = cgPreFactions().map(x => [x, cgFac(x)]), cults = cgPreCultures().map(x => [x, x]);
  const save = unit ? `<div class="armexprow"><input id="cgPreName" value="${esc(f.name)}" placeholder="${ttA('cards.pre_name_hint')}" oninput="cgPreForm().name=this.value"></div>
    <span>${tt('cards.pre_for_skeleton')}</span>${cgPreSkelList()}
    ${cgField(tt('cards.pre_for_culture'), `<select class="mini" onchange="cgPreForm().culture=this.value">${cgPreOpts(cults, f.culture, tt('cards.pre_any_culture'))}</select>`)}
    ${cgField(tt('cards.pre_for_faction'), `<select class="mini" onchange="cgPreForm().faction=this.value">${cgPreOpts(facs, f.faction, tt('cards.pre_any_faction'))}</select>`)}
    <div class="armexprow"><button class="mini" title="${ttA('cards.pre_save_title')}" onclick="cgPreSave()">${tt('cards.pre_save')}</button></div>` : `<p class="count">${tt('cards.pre_pick_unit')}</p>`;
  const list = CG_PRE.list.length ? CG_PRE.list.map(p => `<div class="cgprerow${cg().preset === p.name ? ' on' : ''}"><span class="cgsessname"><b>${esc(p.name)}</b><span class="count">${esc(cgPreTag(p))}</span></span>
      ${unit ? `<button class="mini" title="${ttA('cards.pre_apply_title')}" onclick="cgPreApply(${q(p.name)})">${tt('cards.pre_apply')}</button>` : ''}
      <button class="mini" title="${ttA('cards.pre_delete')}" onclick="cgPreDelete(${q(p.name)})">✕</button></div>`).join('')
    : `<p class="count">${tt('cards.pre_none')}</p>`;
  const value = r.kind === 'faction' ? `<select class="mini" onchange="CG_PRE.run.value=this.value">${cgPreOpts(facs, r.value, tt('cards.pre_choose'))}</select>`
    : r.kind === 'culture' ? `<select class="mini" onchange="CG_PRE.run.value=this.value">${cgPreOpts(cults, r.value, tt('cards.pre_choose'))}</select>` : '';
  const picked = r.kind === 'units' ? `<div class="armexprow">${r.units.map(t => `<span class="chip">${esc(t)} <button class="mini" onclick="cgPreUnitDrop(${q(t)})">✕</button></span>`).join('')}
      <button class="mini${r.adding ? ' on' : ''}" onclick="CG_PRE.run.adding=!CG_PRE.run.adding;cgPreRepaint()">${tt('cards.pre_add_units')}</button></div>
    ${r.adding ? upkHtml('cgPreUnits', cgPreUnits(), {tiles: true, skip: r.units, model: cgUnitModel, facName: cgFac, onPick: cgPreUnitAdd}) : ''}` : '';
  const presets = cgPreOpts(CG_PRE.list.map(p => [p.name, p.name]), r.preset, tt('cards.pre_auto'));
  const running = job && job.now !== undefined && !job.over;
  const progress = job ? `<div class="cgprejob">${running ? `<span>${tt('cards.pre_making', {n: job.done, total: job.total, unit: esc(job.now || '')})}</span>
        <progress max="${job.total}" value="${job.done}"></progress><button class="mini" onclick="CG_PRE.job.stop=true">${tt('cards.pre_stop')}</button>`
      : `<span class="ok">${tt('cards.pre_made', {n: job.made.length, total: job.total})}</span>`}
      ${job.failed.map(x => `<div class="armissue">${esc(x.type)}: ${esc(x.error)}</div>`).join('')}
      ${!running && job.left.length ? `<details><summary class="count">${tt('cards.pre_left_n', {n: job.left.length})}</summary>${job.left.map(x =>
        `<div class="count">${esc(x.type)}: ${tt(CG_PRE_WHY[x.why] || 'cards.pre_why_none')}</div>`).join('')}</details>` : ''}</div>` : '';
  return `<b>${tt('cards.pre_list_head')}</b>${list}
    <details class="cgpresave"${CG_PRE.list.length ? '' : ' open'}><summary>${tt('cards.pre_save_head')}</summary>${save}</details>
    <b>${tt('cards.pre_run_head')}</b>
    ${cgField(tt('cards.pre_run_for'), `<select class="mini" onchange="CG_PRE.run.kind=this.value;CG_PRE.run.value='';cgPreRepaint()">${['faction', 'culture', 'all', 'units'].map(k =>
      `<option value="${k}"${r.kind === k ? ' selected' : ''}>${tt(CG_PRE_TARGET[k])}</option>`).join('')}</select>${value}`)}
    ${picked}
    ${cgField(tt('cards.pre_run_preset'), `<select class="mini" onchange="CG_PRE.run.preset=this.value;cgPreRepaint()">${presets}</select>`)}
    ${r.preset ? `<label class="armcheck"><input type="checkbox"${r.same ? ' checked' : ''} onchange="CG_PRE.run.same=this.checked">${tt('cards.pre_same_skeleton')}</label>`
      : `<label class="armcheck" title="${ttA('cards.pre_random_title')}"><input type="checkbox"${r.random ? ' checked' : ''} onchange="CG_PRE.run.random=this.checked">${tt('cards.pre_random')}</label>`}
    <label class="armcheck" title="${ttA('cards.pre_keep_title')}"><input type="checkbox"${r.keep ? ' checked' : ''} onchange="CG_PRE.run.keep=this.checked">${tt('cards.pre_keep')}</label>
    <div class="armexprow"><button class="primary"${running ? ' disabled' : ''} onclick="cgPreRun()">${tt('cards.pre_run')}</button>
      <button class="mini${CG_PRE.gallery ? ' on' : ''}" onclick="cgGalleryToggle()">${tt('cards.pre_gallery_n', {n: cgSessList().length})}</button></div>
    ${progress}`;
}
function cgPreHtml(){ return cgSec('presets', tt('cards.pre_head'), `<div id="cgPre" class="cgsecbody">${cgPreBody()}</div>`); }
function cgPreRepaint(){ const el = document.getElementById('cgPre'); if(el) el.innerHTML = cgPreBody(); }
function cgPreUnitAdd(type){ const r = CG_PRE.run; if(!r.units.includes(type)) r.units.push(type); cgPreRepaint(); }
function cgPreUnitDrop(type){ const r = CG_PRE.run; r.units = r.units.filter(t => t !== type); cgPreRepaint(); }

async function cgPreSave(){
  const f = cgPreForm(), name = (f.name || '').trim();
  if(!name){ toast(tt('cards.pre_name_first')); return; }
  const {c, act} = cgPreSettings();
  try{
    const r = await api.post('/api/armory/card_presets/save', {preset: {name, skeletons: f.skeletons, culture: f.culture, faction: f.faction, c, act}});
    if(r.error) throw new Error(r.error);
    CG_PRE.list = r.presets || []; cg().preset = name; f.name = '';
    toast(tt('cards.pre_saved', {name}));
  }catch(e){ toast(errText(e)); }
  cgPreRepaint();
}
async function cgPreDelete(name){
  try{ const r = await api.post('/api/armory/card_presets/delete', {name}); CG_PRE.list = r.presets || []; }catch(e){ toast(errText(e)); }
  if(CG_PRE.run.preset === name) CG_PRE.run.preset = '';
  cgPreRepaint();
}
/* A preset onto a card's settings: what cgUnitLoad does with CG_UNIT.preset,
   and Apply on the card shown. The rig's bones are the preset's, not the
   library pose the skeleton would open on (cgPoseAuto, '~keep'). */
function cgPreOnto(c, p){
  for(const [k, v] of Object.entries(p.c || {})) if(!CG_COPY_SKIP.has(k)) c[k] = cgPreClone(v);
  cg();
  c.preset = p.name; c.animAct = p.act || null;
  c.rig.autoFor = c.pose === 'rig' ? '~keep' : '';
}
async function cgPreApply(name){
  const p = CG_PRE.list.find(x => x.name === name);
  if(!p || !CG_UNIT.unit) return;
  const c = cg(), gear = c.gear;
  cgPreOnto(c, p);
  CG_WORK.fit = null; CG_WORK.view = null;
  // posed afresh by the preset's action
  const a = armAnim(); if(c.pose === 'anim' && c.animAct){ a.data = null; a.key = ''; }
  try{ await cgPreparePose(); }catch(e){ c.err = errText(e); }
  if(c.gear !== gear) await cgGear(c.gear); else cgPaint();
}

/* The textures of what the card shows, in (armLoadAsset starts them, skinP),
   up to 20 s. */
async function cgPreTextures(){
  const waits = [...new Set(cgAllObjects().map(o => ((o.src || [])[0] || {}).asset).filter(Boolean))]
    .map(k => (ARM.assets.get(k) || {}).skinP).filter(Boolean);
  await Promise.race([Promise.all(waits).catch(() => null), new Promise(ok => setTimeout(ok, 20000))]);
}
/* The card drawn now, saved as Save saves it, and kept as the unit's session */
async function cgPreSaveCard(){
  const c = cg();
  clearTimeout(CG_WORK.cardTimer); await cgCardDraw();
  const canvas = document.getElementById('cgCard');
  if(!canvas) throw new Error(tt('cards.pre_no_card'));
  const kind = cgIsInfo() ? 'info' : c.size === 'custom' ? 'custom' : 'card';
  const r = await api.post('/api/armory/cards/save', {name: c.name, kind, size: [canvas.width, canvas.height], png: canvas.toDataURL('image/png')});
  if(r.error) throw new Error(r.error);
  cgSessSave();
  CG_PRE.v = Date.now();
  return r;
}
async function cgPreRun(){
  const r = CG_PRE.run, mod = state.src;
  if((r.kind === 'faction' || r.kind === 'culture') && !r.value){ toast(tt('cards.pre_choose_first')); return; }
  if(r.kind === 'units' && !r.units.length){ toast(tt('cards.pre_units_first')); return; }
  let plan;
  try{
    plan = await api.post('/api/armory/card_presets/plan', {mod, target: {kind: r.kind, value: r.value, units: r.units}, preset: r.preset,
      same_skeleton: r.same, random: !r.preset && r.random, skip: r.keep ? cgSessList().map(x => x.type) : []});
    if(plan.error) throw new Error(plan.error);
  }catch(e){ toast(errText(e)); return; }
  const todo = plan.rows.filter(x => !x.why);
  const job = CG_PRE.job = {total: todo.length, done: 0, now: '', made: [], failed: [], left: plan.rows.filter(x => x.why), stop: false, over: false};
  CG_PRE.gallery = false; CG_PRE.back = false;
  for(const row of todo){
    if(job.stop || !cgHere() || state.src !== mod || cgSrc() !== 'unit') break;
    job.now = row.type; cgPreRepaint();
    const p = CG_PRE.list.find(x => x.name === row.preset);
    try{
      // each card from the defaults and its preset, never the last unit's settings
      state.cgUnit = {}; CG_UNIT.preset = p; CG_UNIT.texFor = row.faction; CG_UNIT.copyFrom = '';
      await cgUnitLoad(row.type, null, 'new');
      if(CG_UNIT.unit !== row.type) throw new Error(tt('cards.pre_no_card'));
      await cgPreTextures();
      if(cg().err) throw new Error(cg().err);
      await cgPreSaveCard();
      job.made.push(row.type);
    }catch(e){ job.failed.push({type: row.type, error: errText(e)}); }
    finally{ CG_UNIT.preset = null; CG_UNIT.texFor = ''; }
    job.done++;
  }
  job.over = true;
  if(cgHere() && state.src === mod){ CG_PRE.gallery = true; cgPaint(); }
}

/* --- the gallery ------------------------------------------------------------- */
function cgGalleryRows(){
  const order = new Map(cgPreUnits().map((u, i) => [u.type, i])), q = CG_PRE.q.trim().toLowerCase(), fac = CG_PRE.fac;
  return cgSessList().filter(x => {
    const u = cgPreUnit(x.type);
    if(q && !x.type.toLowerCase().includes(q)) return false;
    return !fac || !!(u && (u.factions || []).some(f => f.toLowerCase() === fac));
  }).sort((a, b) => (order.get(a.type) ?? 1e9) - (order.get(b.type) ?? 1e9));
}
function cgGalleryTiles(){
  const q = v => esc(JSON.stringify(v));
  const rows = cgGalleryRows();
  if(!rows.length) return `<p class="count">${tt('cards.gal_none')}</p>`;
  return rows.map(x => {
    const s = cgSessGet(state.src, x.type) || {}, c = s.c || {}, u = cgPreUnit(x.type) || {};
    const kind = ['info', 'modinfo'].includes(c.size) ? 'info' : 'card';
    const src = `/api/armory/cards/png?name=${enc(c.name || x.type)}&kind=${kind}&v=${s.when || 0}`;
    return `<button class="cggaltile${x.type === CG_UNIT.unit ? ' on' : ''}" title="${ttA('cards.gal_open_title')}" onclick="cgGalleryOpen(${q(x.type)})">
      <img loading="lazy" src="${src}" onerror="this.onerror=null;this.src=${esc(JSON.stringify(iconUrl(state.src, x.type, 'card')))};this.classList.add('cggalold')" alt="">
      <b>${esc(x.type)}</b><span class="count">${esc(u.skeleton || '')}${c.preset ? ' · ' + esc(c.preset) : ''}</span></button>`;
  }).join('');
}
function cgGalleryHtml(){
  const facs = cgPreFactions().map(x => [x, cgFac(x)]);
  return `<div class="cggallery"><div class="armexprow"><b>${tt('cards.gal_head')}</b><span class="count" id="cgGalCount">${tt('cards.gal_n', {n: cgGalleryRows().length})}</span>
      <input class="mini" value="${esc(CG_PRE.q)}" placeholder="${ttA('cards.gal_filter')}" oninput="CG_PRE.q=this.value;cgGalleryRepaint()">
      <select class="mini" onchange="CG_PRE.fac=this.value;cgGalleryRepaint()">${cgPreOpts(facs, CG_PRE.fac, tt('cards.pre_any_faction'))}</select>
      <span style="flex:1"></span>${CG_UNIT.unit && CG_UNIT.objects.length ? `<button class="mini" onclick="cgGalleryToggle()">${tt('cards.gal_back', {unit: esc(CG_UNIT.unit)})}</button>` : ''}</div>
    <p class="count">${tt('cards.gal_note')}</p>
    <div id="cgGalInst">${cgGalInstHtml()}</div>
    <div class="cggalgrid" id="cgGalGrid">${cgGalleryTiles()}</div></div>`;
}
/* 129d: the cards the gallery shows put into the mod, each into every
   faction folder of its unit's owners and the mercenaries' (the Save menu's
   default), one edit and so one Undo per unit. Checked first, then written. */
function cgGalInstHtml(){
  const j = CG_PRE.inst, n = cgGalleryRows().length;
  if(!j) return n && betaOn() ? `<div class="armexprow"><button class="mini" title="${ttA('cards.gal_install_title')}" onclick="cgGalInstPlan()">${tt('cards.gal_install', {n})}</button></div>` : '';
  if(j.busy) return `<div class="cgprejob"><span class="count">${tt(j.writing ? 'cards.gal_install_writing' : 'cards.gal_install_checking', {i: j.i, n: j.rows.length})}</span>
    <button class="mini" onclick="CG_PRE.inst.stop=true">${tt('cards.pre_stop')}</button></div>`;
  const ok = j.rows.filter(r => r.ok && !r.done), bad = j.rows.filter(r => !r.ok), done = j.rows.filter(r => r.done);
  const q = v => esc(JSON.stringify(v));
  return `<div class="cgprejob">
    ${done.length ? `<p class="ok">${tt('cards.gal_install_done', {n: done.length})}</p>` : ''}
    ${ok.length ? `<p>${tt('cards.gal_install_ready', {n: ok.length})}</p>` : ''}
    ${bad.map(r => `<div class="cggiveplan"><b>${esc(r.type)}</b>${(r.errors || []).map(e => `<div class="armissue">${esc(e)}</div>`).join('')}</div>`).join('')}
    ${j.rows.filter(r => r.ok && (r.warnings || []).length).map(r => `<div class="cggiveplan"><b>${esc(r.type)}</b>${r.warnings.map(e => `<div class="w-warn">${esc(e)}</div>`).join('')}</div>`).join('')}
    <div class="armexprow">${ok.length ? `<button class="primary" onclick="cgGalInstApply()">${tt('cards.gal_install_write', {n: ok.length})}</button>` : ''}
      ${done.map(r => `<button class="mini" title="${ttA('cards.gen_give_open_title')}" onclick="cgOpenUnit(${q(r.type)})">${tt('cards.gen_give_open', {unit: esc(r.type)})}</button>`).join('')}
      <button class="mini" onclick="CG_PRE.inst=null;cgGalInstRepaint()">${tt('cards.gal_install_close')}</button></div></div>`;
}
function cgGalInstRepaint(){ const el = document.getElementById('cgGalInst'); if(el) el.innerHTML = cgGalInstHtml(); }
function cgGalInstBody(r){ return {mod: state.src, unit: r.type, [r.kind + '_src']: r.path}; }
async function cgGalInstPlan(){
  const mod = state.src;
  const rows = cgGalleryRows().map(x => {
    const c = (cgSessGet(mod, x.type) || {}).c || {};
    return {type: x.type, name: c.name || x.type, kind: ['info', 'modinfo'].includes(c.size) ? 'info' : 'card'};
  });
  const j = CG_PRE.inst = {rows, i: 0, busy: true, stop: false};
  cgGalInstRepaint();
  try{
    const r = await api.post('/api/armory/cards/paths', {cards: rows.map(x => ({name: x.name, kind: x.kind}))});
    rows.forEach((x, i) => { x.path = (r.paths || [])[i] || ''; });
  }catch(e){ rows.forEach(x => { x.path = ''; }); }
  for(const x of rows){
    if(j.stop || state.src !== mod) break;
    j.i++; cgGalInstRepaint();
    if(!x.path){ x.ok = false; x.errors = [tt('cards.gal_install_unsaved')]; continue; }
    try{
      const p = await api.post('/api/edit/plan', cgGalInstBody(x));
      x.errors = p.error ? [p.error] : p.errors || []; x.warnings = p.warnings || [];
    }catch(e){ x.errors = [errText(e)]; }
    x.ok = !x.errors.length;
  }
  j.rows = rows.filter(x => x.ok !== undefined);
  j.busy = false;
  if(CG_PRE.inst === j) cgGalInstRepaint();
}
async function cgGalInstApply(){
  const j = CG_PRE.inst, mod = state.src;
  if(!j || j.busy) return;
  const todo = j.rows.filter(r => r.ok && !r.done);
  j.busy = true; j.writing = true; j.i = 0; j.stop = false;
  const rows = j.rows; j.rows = todo; cgGalInstRepaint();
  for(const x of todo){
    if(j.stop || state.src !== mod) break;
    j.i++; cgGalInstRepaint();
    try{
      const r = await api.post('/api/edit/apply', cgGalInstBody(x));
      const errs = r.error ? [r.error] : r.errors || [];
      if(errs.length){ x.ok = false; x.errors = errs; } else x.done = true;
    }catch(e){ x.ok = false; x.errors = [errText(e)]; }
  }
  j.rows = rows; j.busy = false; j.writing = false;
  // the pictures now in the mod: fetched afresh
  if(todo.some(x => x.done)) state.iconV = Date.now();
  if(CG_PRE.inst === j) cgGalInstRepaint();
  const n = todo.filter(x => x.done).length;
  toast(tt('cards.gal_install_done', {n}));
}
/* the filter box is never repainted while it is typed in: only the tiles */
function cgGalleryRepaint(){
  if(CG_PRE.inst && !CG_PRE.inst.busy && !CG_PRE.inst.rows.some(r => r.done)){ CG_PRE.inst = null; cgGalInstRepaint(); }
  const g = document.getElementById('cgGalGrid'); if(g) g.innerHTML = cgGalleryTiles();
  const n = document.getElementById('cgGalCount'); if(n) n.textContent = tt('cards.gal_n', {n: cgGalleryRows().length});
}
/* Into the gallery, the card shown saved first: an edit by hand is in its tile */
async function cgGalleryToggle(){
  if(!CG_PRE.gallery && CG_UNIT.unit && CG_UNIT.objects.length && document.getElementById('cgCard')){
    try{ await cgPreSaveCard(); }catch(e){ toast(errText(e)); }
  }
  CG_PRE.gallery = !CG_PRE.gallery;
  cgPaint();
}
async function cgGalleryOpen(type){
  CG_PRE.gallery = false;
  if(type === CG_UNIT.unit && CG_UNIT.objects.length){ cgPaint(); return; }
  await cgUnitLoad(type, null, 'continue');
}
