/* =========================================================================
   Armory Studio's export (Phase 95i): check, UV packing and the bake

   Three steps in one dialog, each answered by the server (armbake.py) on the
   project as the page holds it:

     1. CHECK  - the Blender kit's export checks that still apply (names, opt,
                 weights, the ranged objects), with its rename fix; the UV and
                 texture checks are left out, since the sheets are baked new.
                 What goes: everything visible, or the chosen collections.
     2. UVs    - every object's islands measured in its source's texels and
                 the size of sheet it needs; a list setting which sheet each
                 object goes on; the packing drawn, with what did not fit and
                 the ways out (automatic, move, scale, a smaller margin).
     3. BAKE   - the sheets and the .mesh written to a folder.
   ========================================================================= */

const ARM_SIZES = [512, 1024, 2048, 4096];

function armExp(){
  const p = armProj();
  return state.armExp = state.armExp || {step: 'check', scope: {mode: 'visible',
    collections: p.collections.filter(c => c.export).map(c => c.id)},
    settings: {size: {both: 'auto'}, margin: 0.4, obj_sheet: {}, block_sheet: {}, scale: {}, block_scale: {}, dyes: true, rotate: 'quarter'},
    check: null, plan: null, busy: false, err: '', folder: '', stem: '', done: null};
}
function armExpOutput(key, value){
  const e = armExp(); e[key] = value; e.done = null; armSave();
}
async function armExpFindExisting(){
  const e = armExp(), folder = e.folder, stem = e.stem;
  if(!folder) return false;
  try{
    const r = await api.get('/api/armory/export_exists?folder=' + enc(folder) + '&stem=' + enc(stem));
    if(e.folder !== folder || e.stem !== stem) return false;
    // the folder's only export replaces the default name, never a typed one
    const typed = stem && stem !== e.stemAuto;
    e.done = r.found && !(typed && r.stem !== stem) ? r : null;
    // a bake from before faction skins were asked for is baked again
    if(e.done && typeof armFacSkins === 'function' && armFacSkins().mode === 'per'
       && ((e.facList && e.facList.skins) || []).length > 1 && !r.faction_sheets) e.done = null;
    e.exportCandidates = r.candidates || [];
    if(e.done){ e.stem = r.stem; armSave(); }
    if(e.step === 'bake') armExportPaint();
    return !!e.done;
  }catch(err){ e.err = errText(err); e.done = null; return false; }
}
function armExpHistory(){ return armExp().history || (armExp().history = {past: [], future: [], start: null}); }
function armExpEditBegin(){
  const h = armExpHistory();
  if(h.start === null) h.start = JSON.stringify(armExp().settings);
}
function armExpEditEnd(){
  const h = armExpHistory(), now = JSON.stringify(armExp().settings);
  if(h.start !== null && h.start !== now){ h.past.push(h.start); if(h.past.length > 200) h.past.shift(); h.future = []; }
  h.start = null; armSave();
}
function armExpUndo(redo){
  if(armExp().numericScale) armExpScaleEnd(true);
  armExpEditEnd();
  const e = armExp(), h = armExpHistory(), from = redo ? h.future : h.past;
  if(!from.length) return;
  (redo ? h.past : h.future).push(JSON.stringify(e.settings));
  e.settings = JSON.parse(from.pop());
  armExpReplan(); armExpDrawSheets(); armExpSyncScale(); armSave();
}
function armExpSyncScale(){
  const e = armExp(), own = (e.settings.block_scale[e.sel] || 1) * 100;
  const sl = document.getElementById('armExpScaleSlider'), num = document.getElementById('armExpScaleNumber');
  if(sl){ sl.max = Math.max(100, own); sl.value = own; }
  if(num && document.activeElement !== num) num.value = Math.round(own * 100) / 100;
}
function armExpBody(){ return {project: armProj(), scope: armExp().scope}; }

/* The model the project was made from: the first imported .glb or .mesh
   file's name, or the mod's entry it was read from. */
function armExpImportedName(){
  const p = armProj();
  const a = p.assets.find(a => (p.objects || []).some(o => (o.src || []).some(pc => pc.asset === armAssetKey(a))));
  const imported = a && (a.kind === 'external' ? (a.path || '').split(/[\\/]/).pop().replace(/\.[^.]+$/, '') : a.entry);
  return (imported || p.name || (p.objects[0] && p.objects[0].mesh) || 'armory_model').replace(/[^A-Za-z0-9_\-]/g, '_');
}
async function armExportOpen(){
  const e = armExp();
  e.err = '';
  // the name of what was imported, until the user types another
  const auto = armExpImportedName();
  if(!e.stem || e.stem === e.stemAuto) e.stem = auto;
  e.stemAuto = auto;
  e.step = 'check';
  armExportPaint();
  overlay.classList.add('open');
  armExportCheck();
  armExpFindExisting();
}

function armExportPaint(){
  const e = armExp();
  const focused = document.activeElement && document.activeElement.id;
  document.getElementById('modal').className = 'modal wide';
  const tab = (id, label) => `<button class="mftab${e.step === id ? ' on' : ''}" onclick="armExportStep('${id}')">${label}</button>`;
  const errors = e.check ? e.check.issues.filter(i => i.level === 'error').length : 0;
  modal.innerHTML = `<div class="armexp" onkeydown="if((event.ctrlKey||event.metaKey)&&['z','y'].includes(event.key.toLowerCase()) && !event.target.matches('input,textarea,select'))armExpKey(event)">
    <h3>${tt('armory.exp_title')}</h3>
    <div class="mftabs">${tab('check', tt('armory.exp_step_check'))}${tab('uv', tt('armory.exp_step_uv'))}${tab('bake', tt('armory.exp_step_bake'))}${tab('mod', tt('armory.exp_step_mod'))}</div>
    <div id="armExpBody">${e.step === 'check' ? armExpCheckHtml() : e.step === 'uv' ? armExpUvHtml() : e.step === 'mod' ? armExpModHtml() : armExpBakeHtml()}</div>
    ${e.err ? `<div class="armexperr">${esc(e.err)}</div>` : ''}
    <div class="armimpfoot"><span class="count">${e.busy ? tt('armory.reading') : ''}</span><span style="flex:1"></span>
      <button onclick="armExpScaleEnd(true);closeModal()">${tt('common.close')}</button>
      ${e.step === 'check' ? `<button class="primary" onclick="armExportStep('uv')"${errors || !e.check ? ' disabled' : ''}>${tt('armory.exp_next')}</button>` : ''}
      ${e.step === 'uv' ? `<button class="primary" onclick="armExportStep('bake')"${e.plan && e.plan.fits ? '' : ' disabled'}>${tt('armory.exp_next')}</button>` : ''}
      ${e.step === 'bake' && (e.done || (e.plan && e.plan.fits)) ? `<button class="primary" onclick="armExpContinue()"${e.busy ? ' disabled' : ''} title="${ttA('armory.exp_continue_title')}">${tt(e.done ? 'armory.exp_next' : 'armory.exp_continue')}</button>` : ''}
    </div></div>`;
  if(e.step === 'mod'){
    const side = document.getElementById('armExpSide');
    if(side && ARM.expSideNode && ARM.expSideNode !== side) side.replaceWith(ARM.expSideNode);
    ARM.expSideNode = document.getElementById('armExpSide');
    armExpSide();
  }
  if(e.step === 'bake' && typeof armFacViewKeep === 'function') armFacViewKeep();
  if(e.step === 'uv'){ armExpDrawSheets(); if(focused && focused.startsWith('armExpCv_')){ const cv=document.getElementById(focused); if(cv) cv.focus({preventScroll:true}); } }
}

async function armExportStep(s){
  const e = armExp();
  if(e.numericScale) armExpScaleEnd(true);
  if(s === 'mod'){
    await armExpFindExisting();
    if(e.done){ e.step = 'mod'; e.err = ''; armExportPaint(); armExpModLoad(); return; }
  }
  if(s !== 'check' && (!e.check || e.check.issues.some(i => i.level === 'error'))){ e.step = 'check'; armExportPaint(); return; }
  if(s === 'bake' && !e.done && !(e.plan && e.plan.fits)) s = 'uv';
  // the mod step needs no bake of its own: Write bakes first when nothing is
  // baked yet (armExpEnsureBaked), so only a layout that fits is asked for
  if(s === 'mod' && !e.done && !(e.plan && e.plan.fits)) s = 'uv';
  e.step = s; e.err = '';
  armExportPaint();
  if(s === 'check') armExportCheck();
  if(s === 'uv') armExportPlan();
  if(s === 'mod') armExpModLoad();
}

/* --- 1. check ------------------------------------------------------------ */

async function armExportCheck(){
  const e = armExp();
  e.busy = true; armExportPaint();
  try{
    e.check = await api.post('/api/armory/check', Object.assign(armExpBody(),
      {skeleton: typeof armAnim === 'function' ? armAnim().skel || '' : ''}));
    e.err = '';
  }catch(err){ e.err = errText(err); e.check = null; }
  e.busy = false;
  if(e.step === 'check') armExportPaint();
}

function armExpCheckHtml(){
  const e = armExp(), p = armProj();
  const colls = p.collections.map(c => `<label class="armcheck"><input type="checkbox"${e.scope.collections.includes(c.id) ? ' checked' : ''}
      onchange="armExpColl(${c.id}, this.checked)"> ${esc(c.name)}</label>`).join('');
  const scope = `<div class="armexprow">
    <label class="armcheck"><input type="radio" name="armExpScope"${e.scope.mode !== 'collections' ? ' checked' : ''} onchange="armExpScope('visible')"> ${tt('armory.exp_scope_visible')}</label>
    <label class="armcheck"><input type="radio" name="armExpScope"${e.scope.mode === 'collections' ? ' checked' : ''}${p.collections.length ? '' : ' disabled'} onchange="armExpScope('collections')"> ${tt('armory.exp_scope_collections')}</label>
    ${e.scope.mode === 'collections' ? `<span class="armexpcolls">${colls}</span>` : ''}</div>`;
  if(!e.check) return scope + `<div class="count">${e.busy ? tt('armory.reading') : ''}</div>`;
  const c = e.check;
  const rows = c.issues.map(i => `<div class="armissue ${i.level}"><b>${i.level === 'error' ? tt('armory.exp_error') : tt('armory.exp_warning')}</b>
      ${esc(armChkText(i))}
      ${i.id != null ? `<button class="mini" onclick="armExpShow(${i.id})">${tt('armory.exp_show')}</button>` : ''}</div>`).join('');
  return scope + `<div class="count armnote">${tt('armory.exp_check_summary', {objects: c.objects.length, vertices: (c.vertices || 0).toLocaleString()})}
      ${c.ranged ? `<span>${tt('armory.exp_ranged')}</span>` : ''}</div>
    ${rows || `<div class="armissue ok">${tt('armory.exp_all_clear')}</div>`}
    <div class="armexprow">${c.fixable ? `<button onclick="armExpFixNames()">${tt('armory.exp_fix_names')}</button>` : ''}
      <button class="mini" onclick="armExportCheck()">${tt('armory.exp_recheck')}</button>
      <span class="count">${tt('armory.exp_check_note')}</span></div>`;
}
/* An issue in words, by its code (armbake.check_model). */
function armChkText(i){
  const p = i.params || {};
  switch(i.code){
    case 'empty_name': return tt('armory.chk_empty_name', p);
    case 'name_clash': return tt('armory.chk_name_clash', p);
    case 'name_form': return tt('armory.chk_name_form', p);
    case 'no_texture': return tt('armory.chk_no_texture', p);
    case 'no_weights': return tt('armory.chk_no_weights', p);
    case 'nothing': return tt('armory.chk_nothing', p);
    case 'opt_in_name': return tt('armory.chk_opt_in_name', p);
    case 'ranged_no_primary': return tt('armory.chk_ranged_no_primary', p);
    case 'ranged_no_secondary': return tt('armory.chk_ranged_no_secondary', p);
    case 'too_many_vertices': return tt('armory.chk_too_many_vertices', p);
    case 'unreadable': return tt('armory.chk_unreadable', p);
    default: return i.code;
  }
}
function armExpScope(m){ armExp().scope.mode = m; armExp().plan = null; armExportCheck(); }
function armExpColl(id, on){
  const s = armExp().scope;
  s.collections = s.collections.filter(x => x !== id);
  if(on) s.collections.push(id);
  armExp().plan = null;
  armExportCheck();
}
function armExpShow(id){
  closeModal();
  ARM.sel.clear(); ARM.sel.add(id);
  armRepaint();
}
/* The kit's rename fix on every object that goes, and `_opt` at the end of a
   mesh name made into the optional flag it meant. */
function armExpFixNames(){
  const ids = new Set(armExp().check.objects);
  for(const o of armProj().objects){
    if(!ids.has(o.id)) continue;
    if(/_opt$/i.test(o.mesh || '')){ o.mesh = o.mesh.replace(/_{1,2}opt$/i, ''); o.flag = 1; }
    const [n, m] = armSplitName(armFixName(armFullName(o)));
    o.name = n; o.mesh = m;
  }
  armRepaint();
  armExportCheck();
}

/* --- 2. UVs and packing ------------------------------------------------------- */

async function armExportPlan(auto){
  const e = armExp();
  e.busy = true;
  if(!e.plan && e.step === 'uv') armExportPaint();
  const seq = (e.seq || 0) + 1; e.seq = seq;
  try{
    const r = await api.post('/api/armory/uv', Object.assign(armExpBody(), {settings: Object.assign({}, e.settings, {auto: !!auto})}));
    if(seq !== e.seq) return;
    e.plan = r; e.err = '';
    armExpNormFallback(r);
    if(e.sel && !armExpSelBlock()){ e.sel = null; e.selSrc = null; }
    e.drag = null;
    if(auto){
      // the way out the server found becomes the settings, to be seen and changed
      e.settings.scale = r.settings.scale; e.settings.block_sheet = r.settings.block_sheet;
    }
  }catch(err){ if(seq === e.seq){ e.err = errText(err); e.plan = null; } }
  e.busy = false;
  if(e.step === 'uv') armExportPaint();
  if(e.plan && e.art) armExpFetchArt();
}
// Live off: a change waits for Refresh, which lights up meanwhile; repainting
// the step would take the box being typed in away, so only the button changes
function armExpReplan(){
  const e = armExp();
  e.seq = (e.seq || 0) + 1;
  if(e.live === false){ e.stale = true; armExpStaleMark(); return; }
  clearTimeout(ARM.expTimer); ARM.expTimer = setTimeout(() => armExportPlan(), 250);
}
function armExpStaleMark(){
  const b = document.getElementById('armExpRefresh');
  if(b) b.classList.toggle('primary', !!armExp().stale);
}
async function armExpRefresh(){
  const e = armExp();
  e.stale = false; clearTimeout(ARM.expTimer);
  await armExportPlan();
}
function armExpLive(on){
  const e = armExp();
  e.live = !!on;
  if(on && e.stale){ e.stale = false; armExpReplan(); }
  armExpStaleMark();
}
/* Textures: each sheet drawn with the art the bake would write there (the
   bake's own render, at the canvas's size), in place of the coloured blocks.
   Blocks stand in while it renders, and for a packing it has not caught up with. */
function armExpArt(on){
  const e = armExp();
  e.art = !!on;
  if(on) armExpFetchArt(); else armExpDrawSheets();
}
async function armExpFetchArt(){
  const e = armExp(), seq = (e.artSeq || 0) + 1;
  e.artSeq = seq; e.artPeek = null;
  armExpDrawSheets();
  // it only reads, so a request lost on the way to the server is sent again
  let r = null;
  for(let i = 0; i < 4 && !r && seq === e.artSeq; i++){
    try{ r = await api.post('/api/armory/bake_preview', Object.assign(armExpBody(), {settings: (typeof armFacSettings === 'function' ? armFacSettings() : e.settings), side: 512})); }
    catch(err){ await new Promise(ok => setTimeout(ok, 250 * (i + 1))); }
  }
  if(seq !== e.artSeq) return;
  e.artPeek = r;
  if(e.step === 'uv') armExpDrawSheets();
}
function armExpSet(key, v){
  armExpEditBegin();
  const s = armExp().settings;
  if(key === 'margin') s.margin = Math.max(0, Math.min(5, +v || 0));
  else if(key === 'dyes') s.dyes = !!v;
  else if(key === 'rotate') s.rotate = v ? 'free' : 'quarter';
  else if(key === 'spill') s.spill = !!v;
  else if(key === 'rebake') s.rebake = !!v;
  else if(key === 'size') s.size = {both: v === 'auto' ? 'auto' : +v};
  armExpReplan();
  armExpEditEnd();
}
function armExpObjSheet(id, v){
  armExpEditBegin();
  const s = armExp().settings;
  if(v) s.obj_sheet[id] = v; else delete s.obj_sheet[id];
  // an object's own choice beats what was said for its islands one by one
  if(armExp().plan) for(const sh of Object.values(armExp().plan.sheets))
    for(const b of sh.blocks) if(b.objs.includes(id)) delete s.block_sheet[b.id];
  armExpReplan();
  armExpEditEnd();
}
function armExpScale(id, pct){
  armExpEditBegin();
  const s = armExp().settings;
  const v = Math.max(5, Math.min(100, +pct || 100)) / 100;
  if(v >= 1) delete s.scale[id]; else s.scale[id] = v;
  armExpReplan();
  armExpEditEnd();
}
/* An island picked on a sheet: its object's row and its object's other
   islands light up, its source texture shows beside the sheets with it
   marked, and a slider scales it alone, on top of its object's scale. */
function armExpSelBlock(){
  const e = armExp();
  if(!e.sel || !e.plan) return null;
  for(const sh of ['main', 'attach']){
    const b = e.plan.sheets[sh].blocks.find(x => x.id === e.sel);
    if(b) return b;
  }
  return null;
}
function armExpPick(sh, ev){
  const e = armExp(), S = e.plan && e.plan.sheets[sh], cv = ev.currentTarget;
  if(e.noClick){ e.noClick = false; return; }
  if(!S || !S.size) return;
  const r = cv.getBoundingClientRect();
  const x = (ev.clientX - r.left) * S.size / r.width, y = (ev.clientY - r.top) * S.size / r.height;
  // the smallest box under the click, as boxes of shapes packed by shape nest
  let hit = null, best = Infinity;
  for(const b of S.blocks){
    if(!b.placed) continue;
    const shown = armExpDisplayBlock(b);
    const w = shown.rot ? shown.h : shown.w, h = shown.rot ? shown.w : shown.h;
    if(x >= b.x && x < b.x + w && y >= b.y && y < b.y + h && w * h < best){ hit = b; best = w * h; }
  }
  if(e.numericScale){ armExpScaleEnd(false); return; }
  e.drag = null;
  e.sel = hit ? hit.id : null; e.selSrc = null;
  armExportPaint();
  const focus = document.getElementById('armExpCv_' + sh);
  if(focus) focus.focus({preventScroll: true});
  if(hit) armExpFetchSel();
}
async function armExpFetchSel(){
  const e = armExp(), id = e.sel;
  try{
    const r = await api.post('/api/armory/uv_source', Object.assign(armExpBody(), {settings: (typeof armFacSettings === 'function' ? armFacSettings() : e.settings), block: id}));
    if(e.sel !== id) return;
    e.selSrc = r;
  }catch(err){ if(e.sel === id) e.selSrc = {err: errText(err)}; }
  const box = document.getElementById('armExpSel');
  if(box) box.innerHTML = armExpSelHtml();
}
// an object picked from the list: its largest island, placed or not
function armExpPickObj(id, ev){
  if(ev && ev.target.closest('select,input,option,button')) return;
  const e = armExp();
  if(!e.plan) return;
  const mine = ['main', 'attach'].flatMap(sh => e.plan.sheets[sh].blocks).filter(b => b.objs.includes(id));
  if(!mine.length) return;
  mine.sort((a, b) => (b.placed - a.placed) || (b.w * b.h - a.w * a.h));
  e.sel = mine[0].id; e.selSrc = null;
  armExportPaint();
  armExpFetchSel();
}

/* A corner of the picked island dragged: the island is drawn at the new size
   from the opposite corner while the mouse moves, and the scale is set on
   release. The picture stays until the packing it asks for comes back, so it
   shows with Live off too. */
function armExpCvPoint(cv, ev){
  const r = cv.getBoundingClientRect();
  return {x: (ev.clientX - r.left) * cv.width / r.width, y: (ev.clientY - r.top) * cv.height / r.height,
          tol: 9 * cv.width / r.width};
}
function armExpSelBox(sh){
  const e = armExp(), b = armExpSelBlock();
  const S = e.plan && e.plan.sheets[sh];
  if(!b || !b.placed || !S || !S.blocks.includes(b)) return null;
  const k = 512 / S.size;
  const shown = armExpDisplayBlock(b);
  return {b, x: b.x * k, y: b.y * k, w: (shown.rot ? shown.h : shown.w) * k, h: (shown.rot ? shown.w : shown.h) * k};
}
function armExpCorner(sh, pt){
  const box = armExpSelBox(sh);
  if(!box) return null;
  for(const [cx, cy] of [[0, 0], [1, 0], [0, 1], [1, 1]]){
    if(Math.abs(pt.x - (box.x + cx * box.w)) <= pt.tol && Math.abs(pt.y - (box.y + cy * box.h)) <= pt.tol)
      return {box, cx, cy};
  }
  return null;
}
function armExpHover(sh, ev){
  const point = armExpCvPoint(ev.currentTarget, ev); armExp().pointer = Object.assign({sh}, point);
  if(armExp().numericScale || (armExp().drag && !armExp().drag.done)) return;
  const cv = ev.currentTarget, c = armExpCorner(sh, armExpCvPoint(cv, ev));
  cv.style.cursor = c ? (c.cx === c.cy ? 'nwse-resize' : 'nesw-resize') : '';
}
function armExpDown(sh, ev){
  const e = armExp(), cv = ev.currentTarget, c = armExpCorner(sh, armExpCvPoint(cv, ev));
  if(e.numericScale || !c || ev.button !== 0) return;
  ev.preventDefault();
  const own = e.settings.block_scale[c.box.b.id] || 1, B = c.box;
  e.drag = {sh, id: B.b.id, ox: B.x, oy: B.y, ow: B.w, oh: B.h, W0: B.w / own, H0: B.h / own, s: own,
            ax: B.x + (1 - c.cx) * B.w, ay: B.y + (1 - c.cy) * B.h, dx: c.cx ? 1 : -1, dy: c.cy ? 1 : -1};
  const move = mv => {
    const d = e.drag, pt = armExpCvPoint(cv, mv);
    d.s = Math.max(0.05, Math.min(10, Math.max((pt.x - d.ax) * d.dx / d.W0, (pt.y - d.ay) * d.dy / d.H0)));
    const sl = document.querySelector('#armExpSel input[type=range]');
    if(sl){ sl.value = Math.round(d.s * 100); const num = document.getElementById('armExpScaleNumber'); if(num) num.value = sl.value; }
    armExpPaintCv(sh);
  };
  const up = () => {
    window.removeEventListener('mousemove', move); window.removeEventListener('mouseup', up);
    const d = e.drag;
    if(!d) return;
    e.drag = null; e.noClick = true;
    setTimeout(() => { e.noClick = false; }, 0);
    armExpBlockScale(Math.round(d.s * 100));
    armExpDrawSheets();
  };
  window.addEventListener('mousemove', move); window.addEventListener('mouseup', up);
}
function armExpDrawDrag(ctx, cv){
  const d = armExp().drag;
  if(!d) return;
  const w = d.W0 * d.s, h = d.H0 * d.s;
  const x = d.dx > 0 ? d.ax : d.ax - w, y = d.dy > 0 ? d.ay : d.ay - h;
  ctx.fillStyle = 'rgba(0,0,0,0.6)'; ctx.fillRect(d.ox, d.oy, d.ow, d.oh);
  if(cv._img){
    const r = cv._img.naturalWidth / cv.width;
    ctx.drawImage(cv._img, d.ox * r, d.oy * r, d.ow * r, d.oh * r, x, y, w, h);
  }
  ctx.setLineDash([5, 3]); ctx.lineWidth = 2; ctx.strokeStyle = '#ffd640';
  ctx.strokeRect(x + 1, y + 1, w - 2, h - 2);
  ctx.setLineDash([]); ctx.lineWidth = 1;
  armExpHandles(ctx, x, y, w, h);
  ctx.font = 'bold 13px sans-serif'; ctx.fillStyle = '#ffd640';
  ctx.fillText(Math.round(d.s * 100) + '%', x + 4, y + 15);
}
function armExpHandles(ctx, x, y, w, h){
  ctx.fillStyle = '#ffd640'; ctx.strokeStyle = '#000';
  for(const [cx, cy] of [[x, y], [x + w, y], [x, y + h], [x + w, y + h]]){
    ctx.fillRect(cx - 4, cy - 4, 8, 8); ctx.strokeRect(cx - 4.5, cy - 4.5, 9, 9);
  }
}
function armExpBlockScale(pct, live=false){
  const e = armExp(), n = Number(pct);
  if(!e.sel || !Number.isFinite(n) || pct === '') return;
  armExpEditBegin();
  clearTimeout(ARM.expTimer); e.seq = (e.seq || 0) + 1;
  const v = Math.max(5, Math.min(1000, n)) / 100;
  if(v === 1) delete e.settings.block_scale[e.sel]; else e.settings.block_scale[e.sel] = v;
  armExpSyncScale();
  for(const sh of ['main','attach']) armExpPaintCv(sh);
  if(!live){ armExpEditEnd(); armExpReplan(); }
}
// Keep every pending island visible when Live is off or a replan is in flight.
function armExpDisplayBlock(b){
  const ratio = (armExp().settings.block_scale[b.id] || 1) / (b.own || 1);
  return Object.assign({}, b, {w: b.w * ratio, h: b.h * ratio});
}
function armExpDrawPending(ctx, cv, S, k){
  for(const b of S.blocks){
    const shown = armExpDisplayBlock(b);
    if(!b.placed || shown.w === b.w) continue;
    const x = b.x * k, y = b.y * k, w = (b.rot ? b.h : b.w) * k, h = (b.rot ? b.w : b.h) * k;
    ctx.fillStyle = '#1d2128'; ctx.fillRect(x, y, w, h);
    const nw = (b.rot ? shown.h : shown.w) * k, nh = (b.rot ? shown.w : shown.h) * k;
    if(cv._img){
      const r = cv._img.naturalWidth / cv.width;
      ctx.drawImage(cv._img, x*r, y*r, w*r, h*r, x, y, nw, nh);
    }else{ ctx.fillStyle = armExpColour(b.objs[0]); ctx.fillRect(x, y, nw, nh); }
  }
}
function armExpScaleEnd(cancel){
  const e = armExp(), f = e.numericScale;
  if(!f) return;
  window.removeEventListener('mousemove', f.track);
  window.removeEventListener('contextmenu', f.context);
  e.numericScale = null;
  if(cancel){ e.settings.block_scale[f.id] = f.own; armExpHistory().start = null; }
  else armExpEditEnd();
  armExpSyncScale(); armExpDrawSheets(); armExpReplan();
}
function armExpKey(ev){
  const e = armExp(), key = ev.key.toLowerCase();
  ev.stopPropagation();
  if((ev.ctrlKey || ev.metaKey) && (key === 'z' || key === 'y')){
    ev.preventDefault(); armExpUndo(key === 'y' || !!ev.shiftKey); return;
  }
  if(!e.numericScale){
    if(key !== 's' || !e.sel) return;
    armExpEditBegin(); clearTimeout(ARM.expTimer); e.seq = (e.seq || 0) + 1;
    const sh = ['main','attach'].find(sh => armExpSelBox(sh));
    const box = sh && armExpSelBox(sh), pt = e.pointer;
    const cx = box ? box.x + box.w/2 : 0, cy = box ? box.y + box.h/2 : 0;
    const f = e.numericScale = {id:e.sel, value:'', own:e.settings.block_scale[e.sel] || 1,
      sh, cx, cy, radius: pt && pt.sh === sh ? Math.max(10, Math.hypot(pt.x-cx,pt.y-cy)) : 50};
    f.track = mv => {
      if(e.numericScale !== f || f.value) return;
      const cv = document.getElementById('armExpCv_' + sh);
      if(!cv){ armExpScaleEnd(true); return; }
      const p = armExpCvPoint(cv, mv);
      e.settings.block_scale[f.id] = Math.max(.05, Math.min(10, f.own * Math.hypot(p.x-cx,p.y-cy)/f.radius));
      armExpSyncScale(); for(const sheet of ['main','attach']) armExpPaintCv(sheet);
    };
    f.context = ev => { ev.preventDefault(); armExpScaleEnd(true); };
    window.addEventListener('mousemove', f.track); window.addEventListener('contextmenu', f.context);
  }else if(key === 'escape') armExpScaleEnd(true);
  else if(key === 'enter') armExpScaleEnd(false);
  else if(/^[0-9.]$/.test(key) || key === 'backspace'){
    const f=e.numericScale;
    f.value = key === 'backspace' ? f.value.slice(0,-1) : f.value+key;
    const factor=Number(f.value);
    e.settings.block_scale[f.id] = f.value && Number.isFinite(factor) ? Math.max(.05,Math.min(10,f.own*factor)) : f.own;
    armExpSyncScale(); armExpDrawSheets();
  }else return;
  ev.preventDefault();
}
function armExpList(show){ armExp().listHidden = !show; armExportPaint(); }
function armExpSelHtml(){
  const e = armExp(), b = armExpSelBlock();
  if(!b) return `<b>${tt('armory.exp_sel_title')}</b><div class="count">${tt('armory.exp_sel_none')}</div>`;
  const names = new Map(e.plan.objects.map(o => [o.id, o.name]));
  const own = Math.round((e.settings.block_scale[b.id] || 1) * 100), src = e.selSrc;
  return `<b>${tt('armory.exp_sel_title')}</b>
    <div class="count">${esc(tt('armory.exp_sel_of', {names: b.objs.map(id => names.get(id) || id).join(', ')}))}</div>
    ${!src ? `<div class="count">${tt('armory.reading')}</div>`
      : src.err ? `<div class="armexperr">${esc(src.err)}</div>`
      : `<div class="count">${esc(tt('armory.exp_sel_from', {name: src.name || '-'}))}</div><img src="${src.picture}" alt="">`}
    <label title="${ttA('armory.exp_sel_scale_title')}">${tt('armory.exp_sel_scale')}</label>
    <div class="armexprow"><input id="armExpScaleSlider" onkeydown="if(event.ctrlKey||event.metaKey)armExpKey(event)" type="range" min="5" max="${Math.max(100, own)}" step="1" value="${own}"
        oninput="armExpBlockScale(this.value, true)" onchange="armExpBlockScale(this.value)">
      <input id="armExpScaleNumber" onkeydown="if(event.ctrlKey||event.metaKey)armExpKey(event)" type="number" class="armnum" min="5" max="1000" step="1" value="${own}" oninput="armExpBlockScale(this.value,true)" onchange="armExpBlockScale(this.value)">%
      ${own !== 100 ? `<button class="mini" onclick="armExpBlockScale(100)">${tt('armory.exp_sel_reset')}</button>` : ''}</div>
    ${Math.round(b.scale * 100) !== own ? `<div class="count">${tt('armory.exp_sel_overall', {pct: Math.round(b.scale * 100)})}</div>` : ''}
    ${b.placed ? `<div class="count">${tt('armory.exp_corner_hint')}</div>` : `<div class="armexpleftnote">${tt('armory.exp_sel_left')}</div>`}`;
}
function armExpMoveBlock(sh, i, to){
  armExpEditBegin();
  const b = armExp().plan.sheets[sh].blocks[i];
  if(b){ armExp().settings.block_sheet[b.id] = to; armExpReplan(); }
  armExpEditEnd();
}
function armExpScaleSheet(sheet, pct){
  armExpEditBegin();
  const e = armExp();
  if(!e.plan) return;
  const ids = new Set(e.plan.sheets[sheet].blocks.flatMap(b => b.objs));
  for(const id of ids) armExpScale(id, pct);
  armExpEditEnd();
}

const armExpLabel = s => s === 'attach' ? tt('armory.exp_sheet_attach') : tt('armory.exp_sheet_main');

function armExpUvHtml(){
  const e = armExp(), P = e.plan, s = e.settings;
  if(!P) return `<div class="count">${e.busy ? tt('armory.reading') : ''}</div>`;
  // both sheets are one size, as the game's skins are
  const both = (s.size && s.size.both) || 'auto';
  const sizeSel = `<label title="${esc(tt('armory.exp_sheets_title'))}">${tt('armory.exp_sheets')}<select onchange="armExpSet('size', this.value)">
      <option value="auto"${both === 'auto' ? ' selected' : ''}>${tt('armory.exp_size_auto')}</option>
      ${ARM_SIZES.map(z => `<option value="${z}"${both === z ? ' selected' : ''}>${z}</option>`).join('')}</select></label>`;
  const selB = armExpSelBlock(), selObjs = new Set(selB ? selB.objs : []);
  const leftObjs = new Set(['main', 'attach'].flatMap(sh => P.sheets[sh].blocks.filter(b => P.sheets[sh].left.includes(b.id)).flatMap(b => b.objs)));
  const rows = P.objects.map(o => `<tr class="${selObjs.has(o.id) ? 'armexpsel' : ''}${leftObjs.has(o.id) ? ' armexpleft' : ''}"
        onclick="armExpPickObj(${o.id}, event)" title="${ttA('armory.exp_pick_row_title')}">
      <td>${leftObjs.has(o.id) ? `<span class="armleftmark" title="${ttA('armory.exp_left_mark_title')}">!</span>` : ''}<span class="armswatch" style="background:${armExpColour(o.id)}"></span> ${esc(o.name)}</td>
      <td class="num">${o.islands}</td>
      <td class="num">${Math.round(Math.sqrt(o.area)).toLocaleString()}²</td>
      <td class="num">${o.needs || '-'}</td>
      <td>${o.origin === 'any' ? tt('armory.exp_origin_file') : o.origin === 'both' ? tt('armory.exp_origin_both') : armExpLabel(o.origin)}</td>
      <td><select onchange="armExpObjSheet(${o.id}, this.value)">
        <option value="">${tt('armory.exp_sheet_default')}</option>
        ${['main', 'attach'].map(x => `<option value="${x}"${s.obj_sheet[o.id] === x ? ' selected' : ''}>${armExpLabel(x)}</option>`).join('')}</select>
        <span class="count">${o.sheets.map(armExpLabel).join(' + ')}</span></td>
      <td><input type="number" class="armnum" min="5" max="100" step="5" value="${Math.round(o.scale * 100)}"
        onchange="armExpScale(${o.id}, this.value)" title="${esc(tt('armory.exp_scale_title'))}">%</td></tr>`).join('');
  const sheet = sh => {
    const S = P.sheets[sh];
    if(!S.size) return `<div class="armexpsheet"><b>${armExpLabel(sh)}</b><div class="count">${tt('armory.exp_sheet_unused')}</div></div>`;
    return `<div class="armexpsheet"><b>${armExpLabel(sh)} · ${S.size}²</b>
      <span class="count">${tt('armory.exp_sheet_facts', {fill: Math.round(S.fill * 100), needs: S.needs, margin: S.margin_px})}</span>
      ${S.left.length ? `<span class="armexpleftnote">${tt('armory.exp_sheet_left', {n: S.left.length})}</span>` : ''}
      <canvas id="armExpCv_${sh}" width="512" height="512" tabindex="0" onkeydown="armExpKey(event)" onclick="armExpPick('${sh}', event)" onmousedown="armExpDown('${sh}', event)"
        onmousemove="armExpHover('${sh}', event)" title="${ttA('armory.exp_pick_title')}"></canvas></div>`;
  };
  return `<div class="armexprow">
      <label class="armcheck" title="${ttA('armory.exp_live_title')}"><input type="checkbox"${e.live !== false ? ' checked' : ''}
        onchange="armExpLive(this.checked)"> ${tt('armory.exp_live')}</label>
      <button id="armExpRefresh" class="mini${e.stale ? ' primary' : ''}" onclick="armExpRefresh()" title="${ttA('armory.exp_refresh_title')}">${tt('armory.exp_refresh')}</button>
      <label class="armcheck" title="${ttA('armory.exp_textures_title')}"><input type="checkbox"${e.art ? ' checked' : ''}
        onchange="armExpArt(this.checked)"> ${tt('armory.exp_textures')}</label>
      <button class="mini" onclick="armExpList(${e.listHidden ? 'true' : 'false'})" title="${ttA('armory.exp_hide_list_title')}">${tt(e.listHidden ? 'armory.exp_show_list' : 'armory.exp_hide_list')}</button></div>
    <div class="armexprow">${sizeSel}
      <label>${tt('armory.exp_margin')}<input type="number" class="armnum" min="0" max="5" step="0.1" value="${s.margin}"
        onchange="armExpSet('margin', this.value)" title="${esc(tt('armory.exp_margin_title'))}">%</label>
      <label class="armcheck"><input type="checkbox"${s.dyes ? ' checked' : ''} onchange="armExpSet('dyes', this.checked)"> ${tt('armory.exp_apply_dyes')}</label>
      <label class="armcheck" title="${esc(tt('armory.exp_free_turn_title'))}"><input type="checkbox"${s.rotate === 'free' ? ' checked' : ''}
        onchange="armExpSet('rotate', this.checked)"> ${tt('armory.exp_free_turn')}</label>
      <label class="armcheck" title="${esc(tt('armory.exp_spill_title'))}"><input type="checkbox"${s.spill ? ' checked' : ''}
        onchange="armExpSet('spill', this.checked)"> ${tt('armory.exp_spill')}</label></div>
    ${P.reusable ? `<div class="armissue${P.reuse ? '' : ' warning'}">${tt(P.reuse ? 'armory.exp_kept' : 'armory.exp_kept_off')}
      <label class="armcheck" title="${ttA('armory.exp_rebake_title')}"><input type="checkbox"${s.rebake ? ' checked' : ''}
        onchange="armExpSet('rebake', this.checked)"> ${tt('armory.exp_rebake')}</label></div>` : ''}
    <div class="count armnote">${tt('armory.exp_uv_summary', {islands: P.islands, blocks: P.blocks, folded: P.folded})}</div>
    ${P.turned ? `<div class="count armnote">${tt('armory.exp_turned', {n: P.turned})}</div>` : ''}
    ${P.auto ? `<div class="armissue warning">${P.auto.sheet ? tt('armory.exp_auto_done', {sheet: armExpLabel(P.auto.sheet), pct: Math.round(P.auto.scale * 100)})
                                                       : tt('armory.exp_auto_moved', {n: P.auto.moved})}</div>` : ''}
    <div class="armexpuv${e.listHidden ? ' nolist' : ''}">
      <div class="armexplist"${e.listHidden ? ' hidden' : ''}><table class="armexptable"><thead><tr><th>${tt('armory.exp_col_object')}</th><th>${tt('armory.exp_col_islands')}</th>
        <th>${tt('armory.exp_col_area')}</th><th>${tt('armory.exp_col_needs')}</th><th>${tt('armory.exp_col_from')}</th>
        <th>${tt('armory.exp_col_sheet')}</th><th>${tt('armory.exp_col_scale')}</th></tr></thead><tbody>${rows}</tbody></table></div>
      <div class="armexpsheets">${sheet('main')}${sheet('attach')}</div>
      <div id="armExpSel" class="armexpselbox">${armExpSelHtml()}</div>
    </div>
    ${P.fits ? '' : armExpOverflowHtml()}`;
}

/* A sheet ran out of room: say which islands did not fit and what each
   would take, and the four ways out. Under the sheets, folded until opened
   (each sheet's head already counts what is left off it); open stays open
   through the repaints a change brings. */
function armExpOverflowHtml(){
  const e = armExp(), P = e.plan;
  const names = new Map(P.objects.map(o => [o.id, o.name]));
  let out = `<details class="armexpfull"${e.fullOpen ? ' open' : ''} ontoggle="armExp().fullOpen = this.open"><summary><b>${tt('armory.exp_full')}</b></summary><div class="armexpfullbody">
    <div class="armexprow"><button onclick="armExportPlan(true)">${tt('armory.exp_auto')}</button><span class="count">${tt('armory.exp_auto_note')}</span></div>`;
  for(const sh of ['main', 'attach']){
    const S = P.sheets[sh];
    if(!S.left.length) continue;
    const other = sh === 'main' ? 'attach' : 'main';
    const left = S.blocks.filter(b => S.left.includes(b.id));
    out += `<div class="armsect">${tt('armory.exp_left_on', {sheet: armExpLabel(sh), n: left.length})}</div>`;
    out += left.map(b => `<div class="armexprow"><span>${esc(b.objs.map(id => names.get(id) || id).join(', '))}</span>
        <span class="count">${tt('armory.exp_share', {pct: (b.share * 100).toFixed(1)})}</span>
        <button class="mini" onclick="armExpMoveBlock('${sh}', ${S.blocks.indexOf(b)}, '${other}')">${tt('armory.exp_move_to', {sheet: armExpLabel(other)})}</button></div>`).join('');
    out += `<div class="armexprow"><label>${tt('armory.exp_scale_sheet')}<input type="number" class="armnum" min="5" max="100" step="5" value="90"
        onchange="armExpScaleSheet('${sh}', this.value)">%</label>
      <span class="count">${tt('armory.exp_scale_margin', {pct: S.recommended_margin})}</span>
      <span class="count">${tt('armory.exp_lower_margin')}</span></div>`;
  }
  return out + '</div></details>';
}

function armExpColour(id){
  const h = (id * 137.508) % 360;
  return `hsl(${h.toFixed(0)},62%,58%)`;
}
function armExpDrawSheets(){
  const e = armExp(), P = e.plan;
  if(!P) return;
  for(const sh of ['main', 'attach']){
    const cv = document.getElementById('armExpCv_' + sh), S = P.sheets[sh];
    if(!cv || !S.size) continue;
    const art = e.art && e.artPeek && e.artPeek.sheets && e.artPeek.sheets[sh];
    // 99l: else the server draws each block's shape, the texels it takes
    const pic = art && art.art ? art.art : S.picture;
    cv._img = null; cv._pic = !!pic;
    armExpPaintCv(sh);
    if(pic){
      const img = new Image();
      img.onload = () => { if(cv.isConnected){ cv._img = img; armExpPaintCv(sh); } };
      img.src = pic;
    }
  }
}
function armExpPaintCv(sh){
  const e = armExp(), P = e.plan, cv = document.getElementById('armExpCv_' + sh);
  const S = P && P.sheets[sh];
  if(!cv || !S || !S.size) return;
  const ctx = cv.getContext('2d'), k = cv.width / S.size;
  ctx.fillStyle = '#1d2128'; ctx.fillRect(0, 0, cv.width, cv.height);
  if(cv._img) ctx.drawImage(cv._img, 0, 0, cv.width, cv.height);
  else if(!cv._pic) for(const b of S.blocks){
      if(!b.placed) continue;
      const w = (b.rot ? b.h : b.w) * k, h = (b.rot ? b.w : b.h) * k;
      ctx.fillStyle = armExpColour(b.objs[0]);
      ctx.globalAlpha = 0.75; ctx.fillRect(b.x * k, b.y * k, w, h);
      ctx.globalAlpha = 1; ctx.strokeStyle = '#000'; ctx.strokeRect(b.x * k + 0.5, b.y * k + 0.5, w - 1, h - 1);
    }
  if(cv._pic && !cv._img) return;
  armExpDrawPending(ctx, cv, S, k);
  armExpDrawSel(ctx, S, k, !(e.drag && e.drag.sh === sh));
  if(e.drag && e.drag.sh === sh) armExpDrawDrag(ctx, cv);
  if(e.numericScale){ ctx.fillStyle = '#ffd640'; ctx.font = 'bold 14px sans-serif'; ctx.fillText('S ' + (e.numericScale.value || '1'), 8, 20); }
}
// the picked island boxed bright, its object's other islands fainter
function armExpDrawSel(ctx, S, k, handles){
  const sel = armExpSelBlock();
  if(!sel) return;
  const mine = new Set(sel.objs);
  for(const raw of S.blocks){
    const b = armExpDisplayBlock(raw);
    if(!b.placed) continue;
    const on = b.id === sel.id;
    if(!on && !b.objs.some(o => mine.has(o))) continue;
    const w = (b.rot ? b.h : b.w) * k, h = (b.rot ? b.w : b.h) * k;
    ctx.fillStyle = on ? 'rgba(255,214,64,0.35)' : 'rgba(255,214,64,0.14)';
    ctx.fillRect(b.x * k, b.y * k, w, h);
    ctx.lineWidth = on ? 2 : 1;
    ctx.strokeStyle = on ? '#ffd640' : 'rgba(255,214,64,0.6)';
    ctx.strokeRect(b.x * k + 1, b.y * k + 1, w - 2, h - 2);
    if(on && handles) armExpHandles(ctx, b.x * k, b.y * k, w, h);
  }
  ctx.lineWidth = 1;
}

/* --- 3. bake --------------------------------------------------------------- */

function armExpBakeHtml(){
  const e = armExp(), P = e.plan;
  const sizes = P ? ['main', 'attach'].filter(s => P.sheets[s].size).map(s => `${armExpLabel(s)} ${P.sheets[s].size}²`).join(', ') : '';
  const done = e.done ? `<div class="armissue ok">${tt('armory.exp_written', {folder: e.done.folder})}
      <div class="count">${e.done.files.map(esc).join(', ')}</div>
      <div class="count">${tt('armory.exp_written_facts', {vertices: e.done.vertices.toLocaleString(), triangles: e.done.triangles.toLocaleString(), groups: e.done.groups})}</div></div>` : '';
  return `<div class="count armnote">${tt('armory.exp_bake_intro', {sheets: sizes})}</div>
    <div class="armpathrow"><input id="armExpFolder" value="${esc(e.folder)}" placeholder="${esc(tt('armory.exp_folder'))}" oninput="armExpOutput('folder',this.value)" onchange="armExpFindExisting()">
      <button onclick="armExpBrowse()">${tt('armory.browse')}</button></div>
    <div class="armexprow"><label>${tt('armory.exp_stem')}<input value="${esc(e.stem)}" list="armExportStems" oninput="armExpOutput('stem',this.value)" onchange="armExpFindExisting()"></label>
      <datalist id="armExportStems">${(e.exportCandidates || []).map(n => `<option value="${esc(n)}">`).join('')}</datalist>
      <button onclick="armExpFindExisting()">${tt('armory.check_existing_export')}</button>
      <button class="primary" onclick="armExpBake()"${e.busy ? ' disabled' : ''}>${tt('armory.exp_bake')}</button></div>
    <div class="count">${tt('armory.exp_bake_note')}</div>
    <div class="armexprow"><label>${tt('armory.exp_normals_pick')}
      <select onchange="armExpNormMode(this.value)">${ARM_NORM_MODES.map(m =>
        `<option value="${m}"${armNormals().mode === m ? ' selected' : ''}>${esc(armNormModeLabel(m))}</option>`).join('')}</select></label>
      <button onclick="armExpPreview()"${e.peeking ? ' disabled' : ''} title="${ttA('armory.exp_preview_title')}">${tt('armory.exp_preview')}</button></div>
    <div class="count">${tt('armory.exp_normals_note')}</div>${armExpNormWarnHtml()}
    ${typeof armNormalsBodyHtml === 'function' ? armNormalsBodyHtml() : ''}
    ${armNormals().mode !== 'skip' && armNormals().mode !== 'source' ? `<label class="armcheck"><input type="checkbox"${armNormals().preview !== false ? ' checked' : ''} onchange="armNormPreview(this.checked)"> ${tt('armory.norm_preview')}</label>` : ''}
    ${typeof armPbrHtml === 'function' ? armPbrHtml() : ''}
    <div id="armBakeProgress" role="status">${e.baking ? `${e.bakePct || 0}% <progress max="100" value="${e.bakePct || 0}"></progress>` : ''}</div>
    ${typeof armExpFacHtml === 'function' ? armExpFacHtml() : ''}
    ${armExpPreviewHtml()}${done}`;
}
/* The bake's normal maps chosen here as well as in the objects panel: the
   same project setting, so the two never disagree. A preview already shown
   is dropped, since it no longer says what will be written. */
function armExpNormMode(m){
  armNormals().mode = m; armNormals().picked = true; armExp().normFell = false;
  if(typeof armNormChanged === 'function') armNormChanged();
  armExp().peek = null;
  armExportPaint();
}
/* From the source models is the default. When no part's model has a normal
   map of its own there is nothing to copy, so a choice the user never made
   becomes Specialized, and the bake step and the objects panel say so. */
function armExpNormFallback(P){
  if(typeof armNormals !== 'function') return;
  const nm = armNormals(), objs = P.objects || [];
  if(nm.mode !== 'source' || nm.picked || !objs.length || objs.some(o => o.source_normal)) return;
  nm.mode = 'specialized'; armExp().normFell = true;
  if(typeof armNormChanged === 'function') armNormChanged();
}
function armExpNormWarnHtml(){
  if(typeof armNormals !== 'function') return '';
  const e = armExp(), nm = armNormals(), objs = (e.plan && e.plan.objects) || [];
  if(nm.mode === 'specialized' && e.normFell) return `<div class="armissue warning">${tt('armory.norm_source_none')}</div>`;
  const lack = objs.filter(o => o.source_normal === false);
  if(nm.mode !== 'source' || !lack.length) return '';
  const names = lack.slice(0, 8).map(o => o.name).join(', ') + (lack.length > 8 ? ', …' : '');
  return `<div class="armissue warning">${tt('armory.norm_source_some', {names: esc(names)})}</div>`;
}
/* The actual images the bake would write, art and normal map for each sheet,
   rendered by the bake's own code on the server and nothing written. */
async function armExpPreview(){
  const e = armExp();
  e.peeking = true; e.err = ''; armExportPaint();
  try{
    e.peek = await api.post('/api/armory/bake_preview', Object.assign(armExpBody(), {settings: (typeof armFacSettings === 'function' ? armFacSettings() : e.settings), side: 1024, skins: true}));
  }catch(err){ e.err = errText(err); e.peek = null; }
  e.peeking = false;
  armExportPaint();
}
function armExpPreviewHtml(){
  const e = armExp(), pk = e.peek;
  if(e.peeking) return `<div class="count armnote">${tt('armory.exp_preview_busy')}</div>`;
  if(!pk) return '';
  const view = e.peekView || 'art';
  const tile = sh => {
    const S = pk.sheets[sh];
    if(!S) return '';
    const src = view === 'normal' ? S.normal : view === 'pbr' && S.pbr ? S.pbr : S.art;
    return `<figure class="armpeek"><a href="${src}" target="_blank" rel="noopener" title="${ttA('armory.exp_preview_open')}">
        <img src="${src}" alt=""></a>
      <figcaption>${esc(armExpLabel(sh))} · ${S.size}² · ${view === 'normal' ? tt('armory.exp_preview_normal') : view === 'pbr' ? tt('armory.exp_preview_pbr') : tt('armory.exp_preview_art')}</figcaption></figure>`;
  };
  return `<div class="armexprow">
      <button class="mini${view === 'art' ? ' on' : ''}" onclick="armExp().peekView='art';armExportPaint()">${tt('armory.exp_preview_art')}</button>
      <button class="mini${view === 'normal' ? ' on' : ''}" onclick="armExp().peekView='normal';armExportPaint()">${tt('armory.exp_preview_normal')}</button>
      ${Object.values(pk.sheets).some(S => S.pbr) ? `<button class="mini${view === 'pbr' ? ' on' : ''}" title="${ttA('armory.exp_preview_pbr_title')}" onclick="armExp().peekView='pbr';armExportPaint()">${tt('armory.exp_preview_pbr')}</button>` : ''}
      <span class="count">${tt('armory.exp_preview_mode', {mode: esc(armNormModeLabel(pk.normals))})}</span></div>
    <div class="armpeeks">${tile('main')}${tile('attach')}</div>`;
}
async function armExpBrowse(){
  let r;
  try{ r = await api.post('/api/browse_folder', {title: tt('armory.exp_folder'), dir: armExp().folder}); }catch(err){ toast(errText(err)); return; }
  if(r && r.path){ armExpOutput('folder',r.path); await armExpFindExisting(); armExportPaint(); }
}
async function armExpBake(){
  const e = armExp();
  if(!e.folder.trim()){ toast(tt('armory.exp_folder')); return; }
  if(e.baking) return;
  e.busy = true; e.baking = true; e.bakePct = 0; e.done = null; armExportPaint();
  const job = 'armbake-' + Date.now() + '-' + Math.random().toString(36).slice(2);
  const poll = async () => {
    try{
      const r = await api.get('/api/progress?job=' + enc(job));
      if(!e.baking) return;
      e.bakePct = r.pct || 0;
      const el = document.getElementById('armBakeProgress');
      if(el){ el.textContent = e.bakePct + '% '; const bar = document.createElement('progress'); bar.max=100; bar.value=e.bakePct; el.appendChild(bar); }
    }catch(err){}
  };
  const timer = setInterval(poll, 500);
  try{
    e.done = await api.post('/api/armory/bake', Object.assign(armExpBody(), {settings: (typeof armFacSettings === 'function' ? armFacSettings() : e.settings), folder: e.folder, stem: e.stem, job}));
    e.err = ''; armSave();
  }catch(err){ e.err = errText(err); }
  clearInterval(timer); e.baking = false;
  e.busy = false;
  armExportPaint();
}

/* --- 4. into a mod (95k) ----------------------------------------------------------

   Three ways in, each through the toolkit's own doors (armunit.py), so My
   Changes shows what was written and the Log's Undo takes it back out:
   SKIP a new modeldb entry only; ADD it to a unit as its soldier model; or a
   NEW UNIT duplicated from a chosen one, wearing it, with a role template's
   class, formation, attributes and mount on top. An entry is a clone of one
   the mod has, for its skeletons and weapons: the unit's own soldier, a role
   template's most typical entry, or one named here. */

function armExpMod(){
  const e = armExp();
  // a state saved before a field existed gets it (2026-11-23: folder was missing)
  const blank = {target: state.src || (ARM.mods || [])[0] || '', choice: 'skip', name: '', folder: '',
                 template: '', clone_from: '', unit: '', new_type: '', new_name: '', data: null, plan: null};
  e.mod = e.mod || {};
  for(const k in blank) if(e.mod[k] === undefined) e.mod[k] = blank[k];
  return e.mod;
}
async function armExpModLoad(){
  const m = armExpMod(), e = armExp();
  if(!ARM.mods){ try{ ARM.mods = (await api.get('/api/mods')).map(x => x.name); }catch(err){ ARM.mods = []; } }
  if(!m.target) m.target = state.src || ARM.mods[0] || '';
  // the entry takes the imported model's name, not the bake's file name,
  // until the user types another
  const auto = armExpImportedName().toLowerCase().replace(/[^a-z0-9_]/g, '_');
  const follow = !m.name || m.name === m.nameAuto;
  if(follow) m.name = auto;
  m.nameAuto = auto;
  m.plan = null;
  if(!m.target){ armExportPaint(); return; }
  e.busy = true; armExportPaint();
  try{ m.data = await api.get('/api/armory/templates?mod=' + enc(m.target)); e.err = ''; }
  catch(err){ m.data = null; e.err = errText(err); }
  // a model opened from one of the mod's entries is named after it, and
  // Overwrite then changed every unit sharing that entry: the default is a
  // name the mod does not have yet (2026-12-06)
  if(m.data){
    const free = armExpFreeName(auto, m.data.entries || []);
    if(follow) m.name = free;
    m.nameAuto = free;
  }
  // a new entry with nothing chosen clones the entry the project was opened
  // from, when this mod has it: a horse made from a horse keeps its skeletons
  // (R-20261206-E60EAF)
  const [bmod, bentry] = (armProj().base || '').split('|');
  if(m.data && m.choice === 'skip' && !m.src && !m.template && !m.clone_from
     && bmod === m.target && (m.data.entries || []).includes(bentry)) m.clone_from = bentry;
  e.busy = false;
  armExportPaint();
  armExpUnitFolders();
}
function armExpFreeName(n, taken){
  if(!taken.includes(n)) return n;
  for(let i = 2;; i++) if(!taken.includes(`${n}_${i}`)) return `${n}_${i}`;
}
function armExpRecentFolders(){
  return JSON.parse(keptGet('armory.folders.' + armExpMod().target) || '[]');
}
function armExpRememberFolder(){
  const m = armExpMod(), path = m.folder.trim().replace(/\\/g,'/');
  if(!path) return;
  const memento = [path,...armExpRecentFolders().filter(p => p !== path)].slice(0,12);
  keptSet('armory.folders.' + m.target, JSON.stringify(memento));
  armSave();
  const select = document.getElementById('armExpFolderChoices');
  if(select) select.innerHTML = `<option value="">${tt('armory.folder_choices')}</option>` + armExpFolderChoices();
}
function armExpFolderChoices(){
  const m = armExpMod(), rows = new Map();
  // a mesh goes in a model folder, never its textures or the unit's sprites
  const meshFolder = f => !/(^|\/)(textures|unit_sprites)(\/|$)/i.test(String(f).replace(/\\/g, '/'));
  if(m.choice !== 'skip') for(const row of m.folders || []) for(const folder of row.folders || []){
    if(meshFolder(folder) && !rows.has(folder)) rows.set(folder, row.name + ' · ' + folder);
  }
  for(const folder of armExpRecentFolders()) if(meshFolder(folder) && !rows.has(folder)) rows.set(folder, tt('armory.recent_folder', {folder}));
  return [...rows].map(([folder,label]) => `<option value="${esc(folder)}"${m.folder === folder ? ' selected' : ''}>${esc(label)}</option>`).join('');
}
async function armExpUnitFolders(){
  const m=armExpMod(), target=m.target, unit=m.unit;
  m.folders=[]; m.unitData=null;
  if(m.choice === 'skip' || !unit) return;
  try{
    const [r, detail]=await Promise.all([
      api.get('/api/unit_models?mod='+enc(target)+'&type='+enc(unit)),
      api.get('/api/edit/unit?mod='+enc(target)+'&type='+enc(unit))]);
    if(m.target !== target || m.unit !== unit) return;
    m.folders=r.models || [];
    m.unitData=detail;
  }catch(err){ if(m.target === target && m.unit === unit) m.folders=[]; }
  if(armExp().step === 'mod') armExportPaint();
}
async function armExpModBrowse(key){
  try{
    const r=await api.post('/api/armory/install/folder',{mod:armExpMod().target});
    if(key){ if(r.path != null) armExpModSet(key,r.path); return; }
    if(r.path != null){ armExpModSet('folder',r.path); armExpRememberFolder(); armExportPaint(); }
  }catch(err){ toast(errText(err),6000); }
}
function armExpChooseFolder(path){
  if(!path) return;
  armExpModSet('folder',path); armExpRememberFolder();
}
const armRoleLabel = r => ({heavy_infantry: tt('armory.role_heavy_infantry'), spear: tt('armory.role_spear'),
  pike: tt('armory.role_pike'), archer: tt('armory.role_archer'), crossbow: tt('armory.role_crossbow'),
  javelin: tt('armory.role_javelin'), cavalry: tt('armory.role_cavalry')})[r] || r;

function armExpModStepTitle(st, m){
  if(st.kind === 'character') return tt('armory.exp_step_character');
  if(st.kind === 'faction_character') return tt('armory.exp_step_faction_character');
  if(st.kind === 'mount') return tt('armory.exp_step_mount');
  if(st.kind === 'transfer') return tt('armory.exp_step_duplicate');
  if(st.kind === 'bmdb') return tt('armory.exp_step_entry');
  if(st.kind === 'skeleton') return tt('armory.exp_step_skeleton');
  if(m.choice === 'new') return tt('armory.exp_step_new_unit_edit', {unit: st.on});
  return tt('armory.exp_step_unit_edit');
}

function armExpAssignSlots(){
  const m=armExpMod(), fields=(m.unitData || {}).fields || [];
  const mixed=(m.unitData || {}).soldier_slots || [];
  if(mixed.length) return soldiersSlots(mixed);
  const out=[{v:'soldier',t:tt('editor.soldier_replace')}];
  let officers=0;
  fields.forEach(([label])=>{
    if(label.replace(/#\d+$/,'') !== 'officer') return;
    const v=label === 'officer' ? 'officer#1' : label;
    officers++;
    out.push({v,t:tt('armory.slot_replace',{slot:v})});
  });
  out.push({v:`officer#${officers+1}`,t:tt('armory.slot_add_officer',{slot:officers+1})});
  const tiers=((fields.find(([key])=>key === 'armour_ug_models') || [])[1] || '').split(',').map(x=>x.trim()).filter(Boolean);
  tiers.forEach((name,i)=>out.push({v:`armour_ug_models#${i+1}`,t:tt('editor.armour_ug_models_replace',{x:i+1,x2:name})}));
  out.push({v:`armour_ug_models#${tiers.length+1}`,t:tt('editor.armour_ug_models_add_as_a',{tiers:tiers.length+1})});
  return out;
}
/* Add to a unit: a new armour tier at the end of its armour_ug_models when it
   has that line, else its soldier model; the slot list can choose another. */
function armExpAssignDefault(){
  const fields = (armExpMod().unitData || {}).fields || [];
  const mixed = (armExpMod().unitData || {}).soldier_slots || [];
  if(mixed.length) return (mixed.find(s => s.level !== null) || mixed[0]).slot;
  // a flagbearer (2026-12-06): the unit's flag officer, else a new officer
  if(armProj().flagbearer){
    const officers = fields.filter(([key]) => key.replace(/#\d+$/, '') === 'officer');
    const i = officers.findIndex(([, v]) => /flag|banner|standard|bearer/i.test(v || ''));
    return `officer#${i >= 0 ? i + 1 : officers.length + 1}`;
  }
  const tiers = ((fields.find(([key]) => key === 'armour_ug_models') || [])[1] || '').split(',').map(x => x.trim()).filter(Boolean);
  return tiers.length ? `armour_ug_models#${tiers.length + 1}` : 'soldier';
}

/* 2026-12-04: a faction's generals or captains (descr_character.txt) - every
   general without a model of his own, not one named character */
function armExpFactionCharHtml(){
  const m=armExpMod(), t=m.factionCharTarget || {}, rows=(m.data || {}).faction_characters || [];
  const kinds={general:tt('armory.kind_general'),captain:tt('armory.kind_captain')};
  const facs=rows.filter(r=>r.kind === t.kind);
  const fac=facs.find(r=>r.faction === t.faction);
  return `<div class="armexprow"><label>${tt('armory.faction_character_target')}<select onchange="armExpModSet('factionCharTarget',this.value ? {kind:this.value,faction:''} : null)">
      <option value="">${tt('armory.character_none')}</option>${['general','captain'].map(k=>
        `<option value="${k}"${k === t.kind ? ' selected' : ''}>${kinds[k]}</option>`).join('')}</select></label>
    ${t.kind ? `<label>${tt('armory.target_faction')}<select onchange="armExpModSet('factionCharTarget',{kind:'${t.kind}',faction:this.value})">
      <option value="">${tt('armory.choose_target')}</option>${facs.map(r=>
        `<option value="${esc(r.faction)}"${r.faction === t.faction ? ' selected' : ''}>${esc(typeof facLabel === 'function' ? facLabel(r.faction) : r.faction)} (${esc(r.entry)})</option>`).join('')}</select></label>` : ''}</div>
    ${fac && fac.shared.length ? `<div class="armexpwarn">${tt('armory.faction_character_shared',{factions:fac.shared.join(', ')})}</div>` : ''}
    <div class="count">${tt('armory.faction_character_note')}</div>`;
}
/* 2026-12-04: the same model as a campaign map model (stratbuild.py, the
   Blender kit's strat pipeline): a .cas on the strat skeleton, its texture
   and a descr_model_strat entry copied from one the mod has, and optionally
   worn by a faction's generals or captains. Uses the bake, like Write. */
function armExpStrat(){ const m=armExpMod(); return m.strat || (m.strat={name:'',template:'',factions:[],assign:null,plan:null,written:''}); }
function armExpStratSet(k,v){ const s=armExpStrat(); s[k]=v; s.plan=null; s.written=''; armSave(); armExportPaint(); }
function armExpStratFac(f,on){ const s=armExpStrat(); s.factions=on?[...new Set([...s.factions,f])]:s.factions.filter(x=>x!==f); s.plan=null; armSave(); }
function armExpStratHtml(){
  const m=armExpMod(), s=armExpStrat(), d=m.data || {}, temps=d.strat_templates || [], facs=d.factions || [];
  if(!s.template && temps.length) s.template=(temps.find(t=>t.skeleton==='strat_named_with_army') || temps[0]).name;
  if(!s.name && armExp().stem) s.name=(armExp().stem + '_strat').replace(/[^A-Za-z0-9_\-]/g,'_');
  const fl=f=>typeof facLabel==='function'?facLabel(f):f;
  const a=s.assign || {};
  let h=`<div class="armexprow"><label>${tt('armory.strat_name')}<input value="${esc(s.name)}" onchange="armExpStratSet('name',this.value.trim())"></label>
    <label>${tt('armory.strat_template')}<select onchange="armExpStratSet('template',this.value)">${temps.map(t=>
      `<option value="${esc(t.name)}"${t.name===s.template?' selected':''}>${esc(t.name)} (${esc(t.skeleton)})</option>`).join('')}</select></label></div>
    <div class="armexprow armchips"><span class="count">${tt('armory.strat_factions')}</span>${facs.map(f=>
      `<label class="armchip${s.factions.includes(f)?' on':''}"><input type="checkbox"${s.factions.includes(f)?' checked':''}
        onchange="armExpStratFac('${q1(esc(f))}',this.checked);this.parentElement.classList.toggle('on',this.checked)"> ${esc(fl(f))}</label>`).join('')}</div>
    <div class="armexprow"><label>${tt('armory.strat_assign')}<select onchange="armExpStratSet('assign',this.value?{kind:this.value,faction:''}:null)">
      <option value="">${tt('armory.character_none')}</option>
      <option value="general"${a.kind==='general'?' selected':''}>${tt('armory.kind_general')}</option>
      <option value="captain"${a.kind==='captain'?' selected':''}>${tt('armory.kind_captain')}</option></select></label>
      ${a.kind?`<label>${tt('armory.target_faction')}<select onchange="armExpStratSet('assign',{kind:'${a.kind}',faction:this.value})">
        <option value="">${tt('armory.choose_target')}</option>${facs.map(f=>`<option value="${esc(f)}"${f===a.faction?' selected':''}>${esc(fl(f))}</option>`).join('')}</select></label>`:''}</div>
    <div class="count">${tt('armory.strat_note')}</div>
    <div class="armexprow"><button onclick="armExpStratGo(false)">${tt('armory.exp_plan')}</button>
      <button class="primary" onclick="armExpStratGo(true)"${armExp().busy?' disabled':''}>${tt('armory.strat_write')}</button></div>`;
  const p=s.plan;
  if(p){
    const st=p.strat, as=p.assign;
    h+=`<div class="armissue ${st.ok?'ok':'error'}"><b>${esc(st.name)}.cas</b>
      ${st.changes.map(l=>`<div class="count">${esc(l)}</div>`).join('')}
      ${st.warnings.map(w=>`<div class="armexpwarn">${esc(w)}</div>`).join('')}
      ${st.errors.map(w=>`<div class="armexperr">${esc(w)}</div>`).join('')}</div>`;
    if(as) h+=as.error?`<div class="armissue error"><div class="armexperr">${esc(as.error)}</div></div>`
      :`<div class="armissue ok">${esc(tt('armory.strat_assign_line',{faction:fl(as.faction),now:as.now,name:st.name}))}
        ${as.shared&&as.shared.length?`<div class="armexpwarn">${esc(tt('armory.faction_character_shared',{factions:as.shared.join(', ')}))}</div>`:''}</div>`;
  }
  if(s.written) h+=`<div class="armissue ok">${esc(tt('armory.strat_written',{name:s.written,mod:m.target}))}</div>`;
  return h;
}
async function armExpStratGo(write){
  const m=armExpMod(), e=armExp(), s=armExpStrat();
  if(!await armExpEnsureBaked()) return;
  const body={mod:m.target, bake_folder:e.done?e.done.folder:e.folder, stem:e.stem, name:s.name, template:s.template,
              factions:s.factions, assign:s.assign&&s.assign.faction?s.assign:null};
  e.busy=true; armExportPaint();
  try{
    if(!write || !s.plan) s.plan=await api.post('/api/armory/strat/plan',body);
    if(write && s.plan.strat.ok && !(s.plan.assign&&s.plan.assign.error)){
      const r=await api.post('/api/armory/strat/apply',body);
      s.written=r.name; s.plan=null;
      if(r.assign_error) toast(r.assign_error,6000);
      toast(tt('armory.strat_written',{name:r.name,mod:m.target}));
    }
    e.err='';
  }catch(err){ e.err=errText(err); }
  e.busy=false; armSave(); armExportPaint();
}
/* 2026-12-05: the same model as a siege engine (armengine.py): the engine's
   normal model replaced, or a new engine copied from it; the dying and dead
   models stay. Uses the bake, like Write. */
function armExpEngine(){ const m=armExpMod(); return m.engine || (m.engine={engine:'',action:'repoint',new_name:'',name:'',plan:null,written:''}); }
function armExpEngineSet(k,v){ const s=armExpEngine(); s[k]=v; s.plan=null; s.written=''; armSave(); armExportPaint(); }
function armExpEngineHtml(){
  const m=armExpMod(), s=armExpEngine(), rows=(m.data || {}).engines || [];
  if(!s.name && armExp().stem) s.name=armExp().stem.replace(/[^A-Za-z0-9_\-]/g,'_');
  let h=`<div class="armexprow"><label>${tt('armory.engine_target')}<select onchange="armExpEngineSet('engine',this.value)">
      <option value="">${tt('armory.engine_none')}</option>${rows.map(r=>
      `<option value="${esc(r.engine)}"${r.engine===s.engine?' selected':''}>${esc(r.engine)}${r.culture&&r.culture!=='all'?' ('+esc(r.culture)+')':''}</option>`).join('')}</select></label>
    ${s.engine?`<label><select onchange="armExpEngineSet('action',this.value)">
      <option value="repoint"${s.action==='repoint'?' selected':''}>${tt('armory.engine_repoint')}</option>
      <option value="new"${s.action==='new'?' selected':''}>${tt('armory.engine_new')}</option></select></label>
      ${s.action==='new'?`<label>${tt('armory.engine_new_name')}<input value="${esc(s.new_name)}" onchange="armExpEngineSet('new_name',this.value.trim())"></label>`:''}
      <label>${tt('armory.engine_file')}<input value="${esc(s.name)}" onchange="armExpEngineSet('name',this.value.trim())"></label>`:''}</div>
    <div class="count">${tt('armory.engine_note')}</div>`;
  if(s.engine) h+=`<div class="armexprow"><button onclick="armExpEngineGo(false)">${tt('armory.exp_plan')}</button>
      <button class="primary" onclick="armExpEngineGo(true)"${armExp().busy?' disabled':''}>${tt('armory.engine_write')}</button></div>`;
  const p=s.plan;
  if(p) h+=`<div class="armissue ${p.ok?'ok':'error'}">${p.changes.map(l=>`<div class="count">${esc(l)}</div>`).join('')}
      ${p.warnings.map(w=>`<div class="armexpwarn">${esc(w)}</div>`).join('')}${p.errors.map(w=>`<div class="armexperr">${esc(w)}</div>`).join('')}</div>`;
  if(s.written) h+=`<div class="armissue ok">${esc(tt('armory.engine_written',{name:s.written,mod:m.target}))}</div>`;
  return h;
}
async function armExpEngineGo(write){
  const m=armExpMod(), e=armExp(), s=armExpEngine();
  if(!await armExpEnsureBaked()) return;
  const body={mod:m.target, bake_folder:e.done?e.done.folder:e.folder, stem:e.stem, engine:s.engine,
              action:s.action, new_name:s.new_name, name:s.name};
  e.busy=true; armExportPaint();
  try{
    if(!write || !s.plan) s.plan=await api.post('/api/armory/engine/plan',body);
    if(write && s.plan.ok){
      const r=await api.post('/api/armory/engine/apply',body);
      s.written=r.name; s.plan=null;
      toast(tt('armory.engine_written',{name:r.name,mod:m.target}));
    }
    e.err='';
  }catch(err){ e.err=errText(err); }
  e.busy=false; armSave(); armExportPaint();
}
/* 2026-12-04: a mount rides the model - an existing one repointed, or a copy */
function armExpMountHtml(){
  const m=armExpMod(), t=m.mountTarget || {}, rows=(m.data || {}).mounts || [];
  const pick=`<select onchange="armExpModSet('mountTarget',Object.assign({},armExpMod().mountTarget,{mount:this.value}))">
      <option value="">${tt('armory.choose_target')}</option>${rows.map(r=>
        `<option value="${esc(r.mount)}"${r.mount === t.mount ? ' selected' : ''}>${esc(r.mount)} (${esc(r.entry)})</option>`).join('')}</select>`;
  return `<div class="armexprow"><label>${tt('armory.mount_target')}<select onchange="armExpModSet('mountTarget',this.value ? {action:this.value,mount:'',new_name:''} : null)">
      <option value="">${tt('armory.mount_none')}</option>
      <option value="repoint"${t.action === 'repoint' ? ' selected' : ''}>${tt('armory.mount_repoint')}</option>
      <option value="new"${t.action === 'new' ? ' selected' : ''}>${tt('armory.mount_new')}</option></select></label>
    ${t.action ? `<label>${tt(t.action === 'new' ? 'armory.mount_copy_of' : 'armory.mount_which')}${pick}</label>` : ''}
    ${t.action === 'new' ? `<label>${tt('armory.mount_new_name')}<input value="${esc(t.new_name || '')}" onchange="armExpModSet('mountTarget',Object.assign({},armExpMod().mountTarget,{new_name:this.value}))"></label>` : ''}</div>
    <div class="count">${tt('armory.mount_note')}</div>`;
}
function armExpCharacterHtml(){
  const m=armExpMod(), target=m.characterTarget || {}, rows=(m.data || {}).characters || [];
  const kinds={general:tt('armory.character_general'),leader:tt('armory.character_leader'),heir:tt('armory.character_heir')};
  const campaign=rows.find(r=>r.campaign === target.campaign);
  const factions=campaign ? campaign.factions : [];
  const faction=factions.find(f=>f.name === target.faction);
  const people=(faction ? faction.characters : []).filter(c=>target.kind === 'general' || c.rank === target.kind);
  const options=(rows,value,label,picked)=>`<option value="">${tt('armory.choose_target')}</option>` + rows.map(r=>
    `<option value="${esc(value(r))}"${String(value(r)) === String(picked || '') ? ' selected' : ''}>${esc(label(r))}</option>`).join('');
  return `<div class="armexprow"><label>${tt('armory.character_target')}<select onchange="armExpCharacterKind(this.value)">
      <option value="">${tt('armory.character_none')}</option>${['general','leader','heir'].map(kind=>
        `<option value="${kind}"${kind === target.kind ? ' selected' : ''}>${kinds[kind]}</option>`).join('')}</select></label>
    ${target.kind ? `<label>${tt('armory.target_campaign')}<select onchange="armExpCharacterSet('campaign',this.value)">${options(rows,r=>r.campaign,r=>r.campaign,target.campaign)}</select></label>
      <label>${tt('armory.target_faction')}<select onchange="armExpCharacterSet('faction',this.value)">${options(factions,f=>f.name,f=>f.name,target.faction)}</select></label>
      <label>${tt('armory.target_character')}<select onchange="armExpCharacterSet('line',this.value)">${options(people,c=>c.line,c=>c.name,target.line)}</select></label>` : ''}</div>
    <div class="count">${tt('armory.character_note')}</div>`;
}
function armExpCharacterKind(kind){
  armExpModSet('characterTarget',kind ? {kind,campaign:'',faction:'',character:'',line:0} : null);
}
function armExpCharacterSet(key,value){
  const m=armExpMod(), target=Object.assign({},m.characterTarget);
  target[key]=key === 'line' ? +value : value;
  if(key === 'campaign') target.faction='';
  if(key !== 'line'){ target.line=0; target.character=''; }
  else{
    const campaign=((m.data || {}).characters || []).find(c=>c.campaign === target.campaign);
    const faction=campaign && campaign.factions.find(f=>f.name === target.faction);
    const person=faction && faction.characters.find(c=>c.line === target.line);
    target.character=person ? person.name : '';
  }
  armExpModSet('characterTarget',target);
}

/* 2026-11-23: Into a mod in parts that fold (armExpSec): where it goes, the
   entry, the unit, the skeletons and weapons, a character, and writing it.
   Beside them, the source model (the unit's soldier or the entry cloned) and
   this model playing the source's animations, each folding too. */
function armExpSec(key, title, body){
  const shut = (ARM.expShut || []).includes(key);
  return `<details class="armexpsec"${shut ? '' : ' open'} ontoggle="armExpSecToggle('${key}', this.open)"><summary>${title}</summary>
    <div class="armexpsecbody">${body}</div></details>`;
}
function armExpSecToggle(key, open){
  ARM.expShut = (ARM.expShut || []).filter(k => k !== key);
  if(!open) ARM.expShut.push(key);
  if(key.startsWith('side')) armExpSide();
}
/* Where the skeletons and weapons come from: the unit's own soldier, an
   entry named here, or a role (then one of its units, or its most typical). */
function armExpSrc(){
  const m = armExpMod();
  if(m.src === 'unit' && m.choice === 'skip') return m.template ? 'role' : 'entry';
  return m.src || (m.template ? 'role' : m.clone_from ? 'entry' : m.choice === 'skip' ? 'role' : 'unit');
}
/* The entry whose skeletons and weapons are cloned, as the plan will take it. */
function armExpSrcEntry(){
  const m = armExpMod(), d = m.data || {}, src = armExpSrc();
  if(src === 'entry') return (m.clone_from || '').trim().toLowerCase();
  if(src === 'role'){ const t = (d.templates || {})[m.template]; return m.clone_from ? m.clone_from.toLowerCase() : t ? t.clone_from : ''; }
  const u = (d.units || []).find(x => x.type === m.unit);
  return u ? (u.soldier || '').toLowerCase() : '';
}
function armExpModHtml(){
  const m = armExpMod(), d = m.data;
  const radio = (v, label, note) => `<label class="armcheck armexpchoice"><input type="radio" name="armExpChoice"${m.choice === v ? ' checked' : ''}
      onchange="armExpModSet('choice','${v}')"> <b>${label}</b> <span class="count">${note}</span></label>`;
  const mods = (ARM.mods || []).map(x => `<option${x === m.target ? ' selected' : ''}>${esc(x)}</option>`).join('');
  const unbaked = armExp().done ? '' : `<div class="count armnote">${tt('armory.exp_bakes_on_write', {folder: esc(armExp().folder || '?')})}</div>`;
  let main = armExpSec('where', tt('armory.exp_sec_where'), `${unbaked}<div class="armexprow"><label>${tt('armory.exp_target_mod')}<select onchange="armExpModTarget(this.value)">${mods}</select></label></div>
    <div class="armexpchoices">${radio('skip', tt('armory.exp_choice_skip'), tt('armory.exp_choice_skip_note'))}
      ${radio('add', tt('armory.exp_choice_add'), tt('armory.exp_choice_add_note'))}
      ${radio('new', tt('armory.exp_choice_new'), tt('armory.exp_choice_new_note'))}</div>`);
  if(!d) return `<div class="armexpmod"><div class="armexpmodmain">${main}</div></div>`;
  const entries = `<datalist id="armExpEntries">${d.entries.map(n => `<option value="${esc(n)}">`).join('')}</datalist>`;
  main += armExpSec('entry', tt('armory.exp_sec_entry'), `<div class="armexprow">
      <label>${tt('armory.exp_entry_name')}<input value="${esc(m.name)}" oninput="armExpModSet('name', this.value, true)"></label>
      <label>${tt('armory.exp_entry_folder')}<input class="armwide" value="${esc(m.folder)}" placeholder="unit_models/_units/armory/${esc(m.name)}" oninput="armExpModSet('folder', this.value, true)" onchange="armExpRememberFolder()"></label>
      <button onclick="armExpModBrowse()">${tt('armory.browse')}</button>
      <select id="armExpFolderChoices" aria-label="${ttA('armory.folder_choices')}" onchange="armExpChooseFolder(this.value)"><option value="">${tt('armory.folder_choices')}</option>${armExpFolderChoices()}</select></div>
    <div class="armexprow"><label class="armcheck" title="${ttA('armory.exp_replace_entry_title')}"><input type="checkbox"${m.replace ? ' checked' : ''}
        onchange="armExpModSet('replace', this.checked)"> ${tt('armory.exp_replace_entry')}</label>
      ${d.entries.includes(m.name.trim().toLowerCase()) && !m.replace ? `<span class="armexpwarn">${tt('armory.exp_entry_taken', {name: esc(m.name.trim().toLowerCase())})}</span>` : ''}
      ${armExpSharedHtml()}</div>
    ${armExpSheetsHtml()}
    <div class="armexprow"><label class="armcheck" title="${ttA('armory.exp_flagbearer_title')}"><input type="checkbox"${armProj().flagbearer ? ' checked' : ''}
        onchange="armExpFlagToggle(this.checked)"> ${tt('armory.exp_flagbearer')}</label></div>`);
  if(m.choice !== 'skip'){
    let unit = `<div class="armexprow"><b>${m.choice === 'new' ? tt('armory.exp_unit_from') : tt('armory.exp_unit')}</b>
        ${m.unit ? `<img class="armexpunitcard" onerror="iconRetry(this)" src="${iconUrl(m.target, m.unit, 'card')}" alt="">` : ''}
        <span class="armexpunit">${m.unit ? esc(m.unit) : `<span class="count">${tt('armory.exp_unit_none')}</span>`}</span>
        <button class="mini${m.picking ? ' on' : ''}" onclick="armExpModSet('picking', !armExpMod().picking)">${tt(m.unit ? 'armory.exp_unit_change' : 'armory.exp_unit_choose')}</button>
      <label>${tt('armory.assign_slot')}<select onchange="armExpModSet('assign_to',this.value)"${m.unitData ? '' : ' disabled'}>${armExpAssignSlots().map(s=>
        `<option value="${esc(s.v)}"${s.v === (m.assign_to || armExpAssignDefault()) ? ' selected' : ''}>${esc(s.t)}</option>`).join('')}</select></label></div>`;
    if(m.picking || !m.unit) unit += armExpPickerHtml();
    if(m.choice === 'new')
      unit += `<div class="armexprow"><label>${tt('armory.exp_new_type')}<input value="${esc(m.new_type)}" oninput="armExpModSet('new_type', this.value, true)"></label>
        <label>${tt('armory.exp_new_name')}<input value="${esc(m.new_name)}" oninput="armExpModSet('new_name', this.value, true)"></label></div>`;
    main += armExpSec('unit', tt('armory.exp_sec_unit'), unit);
  }
  const src = armExpSrc(), roles = Object.values(d.templates);
  const opt = (v, label, note) => `<label class="armcheck armexpchoice"><input type="radio" name="armExpSrc"${src === v ? ' checked' : ''}
      onchange="armExpSrcSet('${v}')"> <b>${label}</b> <span class="count">${note}</span></label>`;
  let sk = `<div class="armexpchoices">
      ${m.choice === 'skip' ? '' : opt('unit', tt('armory.exp_src_unit'), m.unit ? esc(armExpSrcEntryOf('unit')) : tt('armory.exp_src_unit_note'))}
      ${opt('entry', tt('armory.exp_src_entry'), tt('armory.exp_src_entry_note'))}
      ${opt('role', tt('armory.exp_src_role'), tt('armory.exp_src_role_note'))}</div>`;
  if(src === 'entry')
    sk += `<div class="armexprow"><label>${tt('armory.exp_clone_from')}<input list="armExpEntries" value="${esc(m.clone_from)}" onchange="armExpModSet('clone_from', this.value)"></label>${entries}</div>`;
  if(src === 'role'){
    const t = d.templates[m.template];
    sk += `<div class="armexprow"><select onchange="armExpModSet('template', this.value);armExpModSet('clone_from', '')">
        <option value="">${tt('armory.exp_pick_role')}</option>
        ${roles.map(r => `<option value="${r.role}"${m.template === r.role ? ' selected' : ''}>${esc(tt('armory.exp_template_option', {role: armRoleLabel(r.role), n: r.units}))}</option>`).join('')}</select></div>`;
    if(t){
      sk += `<div class="armexprow"><input id="armExpRoleQ" placeholder="${esc(tt('armory.find'))}" value="${esc(m.roleQ || '')}" oninput="armExpMod().roleQ=this.value;armExpRoleRows()"></div>
        <div class="armexplist" id="armExpRoleRows">${armExpRoleRowsHtml()}</div>`;
      const fields = Object.entries(t.fields).map(([k, v]) => `${k} ${v}`).join(' · ');
      sk += `<div class="count armnote">${tt('armory.exp_template_facts', {example: t.example, skeletons: t.skeletons.join(', '), fields})}</div>`;
      if(m.choice !== 'new') sk += `<div class="count armnote">${tt('armory.exp_template_fields_new_only')}</div>`;
    }
  }
  main += armExpSec('skel', tt('armory.exp_skeletons_from'), sk + armExpBodyScaleHtml());
  main += armExpSec('character', tt('armory.exp_sec_character'), armExpCharacterHtml() + armExpFactionCharHtml());
  main += armExpSec('mount', tt('armory.exp_sec_mount'), armExpMountHtml());
  main += armExpSec('strat', tt('armory.exp_sec_strat'), armExpStratHtml());
  main += armExpSec('engine', tt('armory.exp_sec_engine'), armExpEngineHtml());
  let write = `<div class="armexprow"><button onclick="armExpModPlan()">${tt('armory.exp_plan')}</button>
      <button class="primary" onclick="armExpModApply()"${armExp().busy ? ' disabled' : ''}>${tt('armory.exp_write')}</button>
      <button class="mini" onclick="armExpCards()" title="${esc(tt('armory.exp_cards_later'))}">${tt('armory.exp_cards')}</button></div>`;
  if(m.plan) write += m.plan.steps.map((st, i) => `<div class="armissue ${st.errors.length ? 'error' : 'ok'}">
      <b>${m.plan.steps.length > 1 ? `${i + 1}. ` : ''}${armExpModStepTitle(st, m)}</b>
      ${st.lines.slice(1).map(l => `<div class="count">${esc(l)}</div>`).join('')}
      ${st.warnings.map(w => `<div class="armexpwarn">${esc(w)}</div>`).join('')}
      ${st.errors.map(w => `<div class="armexperr">${esc(w)}</div>`).join('')}</div>`).join('');
  if(m.written) write += `<div class="armissue ok">${tt('armory.exp_written_mod', {mod: m.written.mod, name: m.written.name})}</div>`;
  main += armExpSec('write', tt('armory.exp_sec_write'), write);
  return `<div class="armexpmod"><div class="armexpmodmain">${main}</div><div class="armexpside" id="armExpSide"></div></div>`;
}
/* 2026-12-23: the main and the attachment textures named and filed apart, for
   a mod with a naming convention or a folder for each. Blank keeps the bake's
   name and the entry folder's textures/, shown greyed in the box. */
function armExpSheetsHtml(){
  const m = armExpMod(), e = armExp(), stem = e.stem || m.name;
  const folder = m.folder.trim().replace(/\\/g, '/').replace(/\/+$/, '') || `unit_models/_units/armory/${m.name}`;
  const dir = /(^|\/)textures$/i.test(folder) ? folder : folder + '/textures';
  const box = (key, ph, cls) => `<input class="${cls || ''}" value="${esc(m[key] || '')}" placeholder="${esc(ph)}" spellcheck="false"
      oninput="armExpModSet('${key}', this.value, true)" onchange="armExportPaint()">`;
  const row = (label, dirKey, dirPh, name, namePh, normal, normalPh) => `<div class="armexprow armexptex"><b>${label}</b>
      <label>${tt('armory.exp_sheet_name')}${box(name, namePh)}</label>
      <label>${tt('armory.exp_sheet_normal')}${box(normal, normalPh)}</label>
      <label>${tt('armory.exp_entry_folder')}${box(dirKey, dirPh, 'armwide')}</label>
      <button onclick="armExpModBrowse('${dirKey}')">${tt('armory.browse')}</button></div>`;
  return row(tt('armory.exp_tex_main'), 'texture_folder', dir, 'texture_name', stem, 'normal_name', ((m.texture_name || '').trim() || stem) + '_normal')
    + row(tt('armory.exp_tex_attach'), 'attach_folder', m.texture_folder || dir, 'attach_name', stem + '_attach', 'attach_normal_name', ((m.attach_name || '').trim() || stem + '_attach') + '_normal');
}
/* Overwrite on an entry other units wear: who else gets the new model. */
function armExpSharedHtml(){
  const m = armExpMod(), d = m.data || {}, nm = m.name.trim().toLowerCase();
  if(!m.replace || !(d.entries || []).includes(nm)) return '';
  const others = (d.units || []).filter(u => (u.soldier || '').toLowerCase() === nm && u.type !== m.unit).map(u => u.type);
  if(!others.length) return '';
  const shown = others.slice(0, 8).join(', ') + (others.length > 8 ? ', …' : '');
  return `<span class="armexpwarn">${esc(ttN('armory.exp_replace_shared', others.length, {name: nm, units: shown}))}</span>`;
}
function armExpSrcEntryOf(src){
  const m = armExpMod(), was = m.src; m.src = src;
  const e = armExpSrcEntry(); m.src = was; return e;
}
function armExpSrcSet(v){
  const m = armExpMod();
  m.src = v;
  if(v !== 'role') m.template = '';
  if(v !== 'entry') m.clone_from = '';
  armExpModSet('src', v);
}

/* The unit, picked with the shared unit picker (unitpick.js), as the card
   maker's cards: the target mod's units with their own pictures. */
function armExpPickerHtml(){
  const m = armExpMod();
  return `<div class="armexppick">${upkHtml('armExp', (m.data || {}).units || [], {tiles: true, mod: m.target, current: m.unit, onPick: armExpPickUnit})}</div>`;
}
function armExpPickUnit(type){ const m = armExpMod(); m.picking = false; armExpModSet('unit', type); }
function armExpRoleRowsHtml(){
  const m = armExpMod(), t = ((m.data || {}).templates || {})[m.template];
  if(!t) return '';
  const q = (m.roleQ || '').trim().toLowerCase();
  const pick = (m.clone_from || '').toLowerCase();
  return `<button class="armexprowbtn${pick ? '' : ' on'}" onclick="armExpModSet('clone_from','')"><b>${tt('armory.exp_role_typical')}</b>
      <span class="count">${esc(t.example)} · ${esc(t.clone_from)}</span></button>`
    + (t.members || []).filter(u => !q || u.type.toLowerCase().includes(q) || u.soldier.includes(q)).map(u =>
      `<button class="armexprowbtn${pick === u.soldier ? ' on' : ''}" onclick="armExpModSet('clone_from', ${esc(JSON.stringify(u.soldier))})">
        <b>${esc(u.type)}</b> <span class="count">${esc(u.soldier)}</span></button>`).join('');
}
function armExpRoleRows(){ const el = document.getElementById('armExpRoleRows'); if(el) el.innerHTML = armExpRoleRowsHtml(); }

/* --- the side: the source model, and this one playing its animations ------- */

/* What the source viewer shows (2026-11-26): with the unit's own soldier
   chosen, the unit as the game shows it, its first armour_ug_models entry
   (Falas Lords is falas_lords; its soldier line orc_key_host_upg0 only
   lends the skeletons), played by the soldier line's skeletons. */
function armExpViewEntry(){
  const m = armExpMod(), entry = armExpSrcEntry();
  if(armExpSrc() !== 'unit') return entry;
  const u = ((m.data || {}).units || []).find(x => x.type === m.unit);
  return (u && (u.ug || [])[0] || entry).toLowerCase();
}
function armExpSide(){
  const el = document.getElementById('armExpSide');
  if(!el) return;
  const m = armExpMod(), entry = armExpSrcEntry(), view = armExpViewEntry(), a = ARM.expAnim || {};
  const shut = k => (ARM.expShut || []).includes(k);
  if(el.dataset.entry !== entry + '|' + view || el.dataset.shut !== String(shut('side_src')) || !el.childElementCount){
    el.dataset.entry = entry + '|' + view; el.dataset.shut = String(shut('side_src'));
    el.innerHTML = armExpSec('side_src', view ? tt('armory.exp_side_source', {entry: esc(view)}) : tt('armory.exp_side_source_none'),
        `<div class="armexpv3" id="armExpV3"></div>`)
      + armExpSec('side_mine', tt('armory.exp_side_mine'), `<canvas class="armexpmine" id="armExpMine" width="320" height="300"></canvas>
        <div class="count">${tt('viewer3d.drag_to_turn_wheel_to_zoom')}</div>
        <div class="armexprow"><select id="armExpAct" onchange="armExpAnimPick(this.value)"></select>
          <button class="mini" id="armExpPlay" onclick="armExpAnimPlay()">▶</button></div>
        <div class="count" id="armExpAnimNote"></div>`);
    if(view && !shut('side_src') && typeof v3Mount === 'function'){
      if(typeof v3 !== 'undefined' && v3 && v3.host === 'armExpV3') v3 = null;
      v3Mount('armExpV3', m.target, view, view !== entry ? entry : undefined);
    }
    ARM.expAnimFor = null; ARM.expCam = null;
    armExpMineControls(document.getElementById('armExpMine'));
  }
  if(!shut('side_mine')) armExpAnimLoad(entry);
}
/* This model, posed by the source entry's animations: a borrowed animation
   state (ARM.anim swapped out while the dialog is open, put back after), so
   the project's own Animations choice is never touched. */
async function armExpAnimLoad(entry){
  const m = armExpMod();
  if(!entry || ARM.expAnimFor === m.target + '|' + entry) return armExpAnimUi();
  ARM.expAnimFor = m.target + '|' + entry;
  if(!ARM.expAnimHeld){ ARM.expAnimHeld = {anim: ARM.anim}; ARM.anim = null; }
  ARM.anim = null;
  const a = armAnim();
  a.fromMod = m.target;
  armExpAnimUi(tt('armory.reading'));
  try{ a.list = await api.get(`/api/model/anims?mod=${enc(m.target)}&entry=${enc(entry)}`); }
  catch(e){ a.list = {error: errText(e)}; }
  if(ARM.anim !== a) return;
  const set = (a.list.sets || [])[0];
  a.skel = set ? (set.primary || set.secondary || '') : Object.keys(a.list.skeletons || {})[0] || '';
  a.set = set || null;
  // a standing action to start on, the first that plays failing one
  const sk = a.list.skeletons && a.list.skeletons[(a.skel || '').toLowerCase()];
  const rows = ((sk || {}).actions || []).filter(r => r.playable);
  const first = rows.find(r => /stand.*idle|idle/i.test(r.action)) || rows[0];
  armExpAnimUi();
  if(first) await armExpAnimPick(first.slot != null ? String(first.slot) : 'a:' + first.action);
  armExpAnimRun();
}
function armExpAnimUi(note){
  const sel = document.getElementById('armExpAct'), a = ARM.anim;
  const n = document.getElementById('armExpAnimNote');
  if(n) n.textContent = note || (a && a.list && a.list.error) || (a && a.skel ? tt('armory.exp_side_skeleton', {skeleton: a.skel}) : '');
  if(!sel || !a || !a.list || !a.list.skeletons) return;
  const sk = a.list.skeletons[(a.skel || '').toLowerCase()];
  sel.innerHTML = sk ? armAnimListHtml(sk) : '';
  const play = document.getElementById('armExpPlay');
  if(play) play.textContent = a.playing ? '⏸' : '▶';
}
async function armExpAnimPick(key){ await armAnimPick(key); armExpAnimUi(); armExpAnimRun(); }
function armExpAnimPlay(){ if(ARM.anim && ARM.anim.data) armAnimPlay(); armExpAnimUi(); }
/* Drawn every frame while the dialog shows it; when the dialog has gone,
   the project's animation state is put back and the viewer let go. */
function armExpAnimRun(){
  if(ARM.expAnimLoop) return;
  ARM.expAnimLoop = true;
  const id = ARM.expLoopId = (ARM.expLoopId || 0) + 1;
  const step = () => {
    if(id !== ARM.expLoopId) return;
    const cv = document.getElementById('armExpMine');
    if(!cv || !ARM.expAnimLoop){ armExpSideDrop(); return; }
    if(!document.hidden) armExpMineDraw(cv);
    requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
function armExpSideDrop(){
  ARM.expAnimLoop = false; ARM.expAnimFor = null; ARM.expSideNode = null;
  if(ARM.expAnimHeld){ ARM.anim = ARM.expAnimHeld.anim; ARM.expAnimHeld = null; armFrame(); }
  if(typeof v3 !== 'undefined' && v3 && v3.host === 'armExpV3' && typeof v3Unmount === 'function') v3Unmount();
}
/* 2026-11-26: this model is turned as the source viewer turns its own
   (viewer3d.js): the same orbit, framing and perspective, drag to turn,
   wheel to zoom, right-drag to pan. */
function armExpMineControls(cv){
  if(!cv) return;
  let last = null, pan = false;
  cv.addEventListener('contextmenu', e => e.preventDefault());
  cv.addEventListener('pointerdown', e => { last = [e.clientX, e.clientY]; pan = e.button === 2 || e.shiftKey; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener('pointerup', e => { last = null; try{ cv.releasePointerCapture(e.pointerId); }catch(err){} });
  cv.addEventListener('pointermove', e => {
    const c = ARM.expCam;
    if(!last || !c) return;
    const dx = e.clientX - last[0], dy = e.clientY - last[1];
    last = [e.clientX, e.clientY];
    if(pan){
      const k = c.dist / 500;
      c.centre[0] -= dx * k * Math.cos(c.yaw); c.centre[2] += dx * k * Math.sin(c.yaw); c.centre[1] += dy * k;
    }else{
      c.yaw -= dx * 0.01;
      c.pitch = Math.max(-1.5, Math.min(1.5, c.pitch + dy * 0.01));
    }
  });
  cv.addEventListener('wheel', e => {
    if(!ARM.expCam) return;
    e.preventDefault();
    ARM.expCam.dist = Math.max(0.05, ARM.expCam.dist * (e.deltaY > 0 ? 1.12 : 0.89));
  }, {passive: false});
}
function armExpMineDraw(cv){
  const objs = armVisibleObjects();
  if(!objs.length) return;
  const w = cv.width, h = cv.height;
  armAnimPose(objs);
  let c = ARM.expCam;
  if(!c){
    // framed once, as the viewer frames a soldier, so a playing action
    // does not move the camera
    const [lo, hi] = cgBounds(objs), center = lo.map((v, i) => (v + hi[i]) / 2);
    const tall = hi[1] - lo[1], wide = Math.max(hi[0] - lo[0], hi[2] - lo[2]);
    c = ARM.expCam = {yaw: 0.6, pitch: 0.25, dist: (Math.max(tall, wide / 2) || 1) * 1.12, centre: [-center[0], center[1], center[2]]};
  }
  const cp = Math.cos(c.pitch), sp = Math.sin(c.pitch);
  const eye = [c.centre[0] + c.dist * cp * Math.sin(c.yaw), c.centre[1] + c.dist * sp, c.centre[2] + c.dist * cp * Math.cos(c.yaw)];
  const cam = {proj: v3Perspective(0.9, w / h, Math.max(0.01, c.dist / 100), c.dist * 10), view: v3LookAt(eye, c.centre, [0, 1, 0]), eye};
  const light = {amount: 1, ambient: 0.35, level: 1, point: false, dir: [0.45, 0.75, 0.5]};
  if(!armRender(objs, w, h, cam, {plain: true, card: true, light, bg: [0.13, 0.15, 0.18]})) return;
  cv.getContext('2d').drawImage(ARM.glCanvas, 0, 0, w, h, 0, 0, w, h);
}
function armExpModBody(){
  const m = armExpMod(), e = armExp(), src = armExpSrc();
  return {mod: m.target, choice: m.choice, name: m.name.trim().toLowerCase(), folder: m.folder.trim(),
          ...Object.fromEntries(['texture_folder', 'texture_name', 'normal_name', 'attach_folder', 'attach_name', 'attach_normal_name'].map(k => [k, (m[k] || '').trim()])),
          // the unit's own soldier is the plan's default: neither a role nor an entry
          template: src === 'role' ? m.template : '', clone_from: src === 'unit' ? '' : (m.clone_from || '').trim().toLowerCase(),
          unit: m.unit, assign_to: m.assign_to || armExpAssignDefault(), replace: !!m.replace, character_target: m.characterTarget || null,
          faction_character_target: m.factionCharTarget && m.factionCharTarget.faction ? m.factionCharTarget : null,
          mount_target: m.mountTarget && m.mountTarget.mount ? m.mountTarget : null,
          new_type: m.new_type.trim(), new_name: m.new_name.trim(), flagbearer: !!armProj().flagbearer,
          bake_folder: e.done ? e.done.folder : e.folder, stem: e.stem, ...armExpBodyScale()};
}
/* The body scale: the entry plays each of its skeletons scaled whole, a kit
   per skeleton made on write unless the mod has it already (armunit
   _scale_steps), so a troll exported from a man's mesh moves as a troll.
   "anim" is the scale set in the animation panel's Scale. */
function armExpBodyScale(){
  const k = armExpMod().bodyScale || '';
  // 2026-12-12: a body preset is EUR's own shape for that body (armunit _scale_steps)
  if(ARM_BODY_SCALES[k]) return {shape: k, scale_tag: k};
  const a = ARM.anim;
  if(k === 'anim' && a && ARM_BODY_SCALES[a.scalePreset]) return {shape: a.scalePreset, scale_tag: a.scalePreset};
  if(k === 'anim' && a && a.scale && a.scale.some(v => +v !== 1)) return {scale: a.scale.map(Number), scale_tag: a.scalePreset || ''};
  const xyz = armExpMod().bodyXYZ;
  if(k === 'custom' && Array.isArray(xyz) && xyz.every(v => +v > 0) && xyz.some(v => +v !== 1)) return {scale: xyz.map(Number), scale_tag: ''};
  return {};
}
function armExpBodyScaleHtml(){
  const m = armExpMod(), a = ARM.anim, own = a && a.scale && a.scale.some(v => +v !== 1) && !ARM_BODY_SCALES[a.scalePreset];
  const opt = (v, label) => `<option value="${v}"${(m.bodyScale || '') === v ? ' selected' : ''}>${esc(label)}</option>`;
  return `<div class="armexprow"><label title="${ttA('armory.exp_body_scale_title')}">${tt('armory.exp_body_scale')}<select onchange="armExpModSet('bodyScale', this.value)">
    ${opt('', tt('armory.exp_body_scale_none'))}
    ${Object.keys(ARM_BODY_SCALES).map(k => opt(k, `${armBodyLabel(k)} (${tt('armory.anim_body_eur')})`)).join('')}
    ${own ? opt('anim', tt('armory.exp_body_scale_anim', {scale: a.scale.join(' / ')})) : ''}
    ${opt('custom', tt('armory.exp_body_scale_custom'))}</select></label>
    ${m.bodyScale === 'custom' ? ['X', 'Y', 'Z'].map((axis, i) => `<label>${axis}<input type="number" class="armnum" min="0.01" step="0.01" value="${esc((m.bodyXYZ || [1, 1, 1])[i])}"
      onchange="armExpBodyAxis(${i}, this.value)"></label>`).join('') : ''}</div>`;
}
function armExpBodyAxis(i, value){
  const m = armExpMod(), n = Number(value), xyz = (m.bodyXYZ || [1, 1, 1]).slice();
  if(!Number.isFinite(n) || n <= 0){ toast(tt('armory.anim_scale_invalid')); armExportPaint(); return; }
  xyz[i] = n;
  armExpModSet('bodyXYZ', xyz);
}
/* the model's Make flagbearer mark, untickable here: its slot and skeletons */
function armExpFlagToggle(on){
  armProj().flagbearer = !!on;
  armExpModSet('assign_to', '');
}
function armExpModSet(k, v, live){
  const m = armExpMod();
  m[k] = v; m.plan = null; m.written = null; armSave();
  if(k === 'unit' || k === 'choice'){ m.assign_to=''; m.folders=[]; armExpUnitFolders(); }
  if(!live) armExportPaint();
}
function armExpModTarget(v){ const m=armExpMod(); m.target=v; m.folders=[]; m.unitData=null; m.assign_to=''; m.characterTarget=null; m.factionCharTarget=null; m.mountTarget=null; m.engine=null; m.characters=null; m.plan=null; m.written=null; armSave(); armExpModLoad(); }
/* 2026-11-23: the bake step's Continue. An export already on disk under this
   folder and name is taken as it is; otherwise the bake runs first. */
async function armExpContinue(){
  const e = armExp();
  await armExpFindExisting();
  if(!e.done) await armExpBake();
  if(e.done) armExportStep('mod');
}
/* Nothing baked yet: bake now, into the folder and name the bake step holds,
   so "Into a mod" works without a trip back to step 3. */
async function armExpEnsureBaked(){
  const e = armExp();
  if(e.done) return true;
  await armExpBake();
  return !!e.done;
}
async function armExpModPlan(){
  const m = armExpMod(), e = armExp();
  if(!await armExpEnsureBaked()) return;
  e.busy = true; armExportPaint();
  // api.post hands back a refusal's {error} rather than throwing it
  try{ const r = await api.post('/api/armory/install/plan', armExpModBody());
    if(r.error) throw new Error(r.error);
    m.plan = r; e.err = ''; }
  catch(err){ m.plan = null; e.err = errText(err); }
  e.busy = false; armExportPaint();
}
// Write plans first when nothing is shown yet; a plan with an error stops
// there, shown, and nothing is written.
async function armExpModApply(){
  const m = armExpMod(), e = armExp();
  if(!m.plan) await armExpModPlan();
  if(!m.plan || !m.plan.ok) return;
  e.busy = true; armExportPaint();
  try{
    const r = await api.post('/api/armory/install/apply', armExpModBody());
    if(r.error) throw new Error(r.error);
    m.written = {mod: m.target, name: m.choice === 'new' ? m.new_type : m.name};
    m.plan = null; e.err = ''; armExpRememberFolder(); armSave();
    toast(tt('armory.exp_written_mod', m.written));
  }catch(err){ e.err = errText(err); }
  e.busy = false; armExportPaint();
}

/* The unit card maker (95m) on this model, for the unit it went into. */
function armExpCards(){
  state.cgSrc = 'armory';            // the card maker on this model, not a unit of the mod
  const m = armExpMod(), c = cg();
  const unit = m.written && m.choice !== 'skip' ? m.written.name : m.unit;
  if(unit) c.unit = unit;
  if(!c.name) c.name = (m.choice === 'new' ? m.new_type : m.name || armExp().stem || '').replace(/[^A-Za-z0-9_\-]/g, '_');
  closeModal();
  state.cardsSub = 'generate';
  setAppMode('cards');
}
