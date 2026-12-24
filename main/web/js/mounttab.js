/* =========================================================================
   mounttab.js - the Mounts tab of the Models editor (Phase 143c)

   descr_mount.txt: what a horse, a camel, an elephant or a cart is to the
   game - its size, its weight, the entry it is drawn with and where the men
   sit. One mount at a time, its lines in the order the game reads them, and
   the mount in the 3D viewer beside them with a dot on every seat: a dot
   dragged is that seat's three numbers changed.

   The rules are the server's (mountedit.py). This page only holds the form.

   GET  /api/mounts?mod=
   POST /api/mounts/plan, /api/mounts/apply
   ========================================================================= */

const MT_HOST = 'mtV3';
let mtPrevNode = null;          // the docked viewer's column, kept across repaints

function mtState(){
  return state.mountTab = state.mountTab || {mod: '', d: null, err: '', find: '', sel: '', w: null, was: '', found: null, busy: false};
}
const mtRowData = () => { const m = mtState(); return ((m.d || {}).mounts || []).find(x => x.type === m.sel) || null; };
const mtDirty = () => { const m = mtState(); return !!m.w && JSON.stringify(m.w) !== m.was; };

function renderMountTab(){
  const m = mtState();
  if(m.mod !== state.src){
    Object.assign(m, {mod: state.src, d: null, err: '', sel: '', w: null, was: '', found: null});
    if(v3 && v3.host === MT_HOST) v3Unmount();
    mtLoad();
  }
  if(!mtPrevNode){
    mtPrevNode = document.createElement('aside');
    mtPrevNode.className = 'bmprev';
    mtPrevNode.innerHTML = `<div class="edprevbody" id="${MT_HOST}"></div>`;
  }
  if(mtPrevNode.parentNode) mtPrevNode.parentNode.removeChild(mtPrevNode);
  count.textContent = m.d ? ttN('mounttab.n_mounts', m.d.mounts.length) : '';
  main.innerHTML = bmdbTabsHtml('data/descr_mount.txt') + `<div class="bmsplit" id="mtSplit">
    <div class="bmmain mtmain">
      <div class="mtlist">
        <input type="search" class="atfind" value="${esc(m.find)}" placeholder="${ttA('mounttab.find')}" oninput="mtFind(this.value)">
        <div class="atlist" id="mtList">${mtListHtml()}</div>
      </div>
      <div class="mtform" id="mtForm">${mtFormHtml()}</div>
    </div></div>`;
  const split = document.getElementById('mtSplit');
  split.appendChild(mtPrevNode);
  splitInstall(split, mtPrevNode, 'mounttab_prev_px', avail => Math.round(avail * 0.42));
  mtWire();
  mtShow();
}

async function mtLoad(keep){
  const m = mtState(), mod = m.mod;
  let d;
  try{ d = await api.get('/api/mounts?mod=' + enc(mod)); }
  catch(e){ d = {error: errText(e)}; }
  if(m.mod !== mod) return;
  m.err = d.error || ''; m.d = d.error ? null : d;
  if(keep !== undefined) m.sel = keep;
  mtTake();
  if(state.mode === 'mounttab') renderMountTab();
}

/* The form's own copy of the mount picked. */
function mtTake(){
  const m = mtState(), r = mtRowData();
  m.found = null;
  m.w = r ? JSON.parse(JSON.stringify({name: r.type, class: r['class'], fields: r.fields, rows: r.rows, pool: r.pool})) : null;
  m.was = JSON.stringify(m.w);
}

function mtListHtml(){
  const m = mtState();
  if(m.err) return `<div class="w-bad">${esc(m.err)}</div>`;
  if(!m.d) return `<div class="empty">${tt('mounttab.reading')}</div>`;
  const q = m.find.trim().toLowerCase();
  const rows = m.d.mounts.filter(r => !q || r.type.toLowerCase().includes(q) || (r.entry || '').toLowerCase().includes(q)
                                         || r.units.some(u => u.toLowerCase().includes(q)));
  if(!rows.length) return `<div class="empty">${tt('mounttab.none_match', {find: esc(m.find)})}</div>`;
  return rows.map(r => {
    const bad = r.findings.filter(f => f.fatal).length;
    return `<button class="atrow${r.type === m.sel ? ' on' : ''}" data-mt="${esc(r.type)}" onclick="mtPick(this.dataset.mt)">
      <span class="atname">${esc(r.type)}</span>
      <span class="count">${esc(r['class'])}${r.pool ? ` · ${ttN('mounttab.n_in_pool', r.pool.ids.length)}` : ''} · ${
        r.units.length ? ttN('mounttab.n_units', r.units.length) : tt('mounttab.nobody')}${
        r.findings.length ? ` <span class="${bad ? 'w-bad' : 'w-warn'}">⚠</span>` : ''}</span></button>`;
  }).join('');
}
// the filter repaints only the rows under it, never the box being typed in
function mtFind(v){ mtState().find = v; mtListPaint(); }
function mtListPaint(){ const el = document.getElementById('mtList'); if(el) el.innerHTML = mtListHtml(); }

function mtPick(type){
  const m = mtState();
  if(type === m.sel) return;
  if(mtDirty() && !confirm(tt('mounttab.leave_changes', {mount: m.sel}))) return;
  m.sel = type;
  mtTake();
  mtListPaint();
  mtFormPaint();
  mtShow();
}

/* ---------- the form ---------- */

//: What a line does, where its name does not say it.
const mtHelp = key => ({
  radius: tt('mounttab.h_radius'), x_radius: tt('mounttab.h_x_radius'), y_offset: tt('mounttab.h_y_offset'),
  root_node_height: tt('mounttab.h_root'), clamp_riders: tt('mounttab.h_clamp'), attack_delay: tt('mounttab.h_delay'),
  dead_radius: tt('mounttab.h_dead'), tusk_z: tt('mounttab.h_tusk'), driver_offset: tt('mounttab.h_driver'),
  general_offset: tt('mounttab.h_general'), bouyancy_offset: tt('mounttab.h_float')})[key] || '';
//: A word of the file itself, never translated.
const mtCode = k => `<code>${k}</code>`;
const MT_COUNTS = {riders: 'rider_offset', horses: 'horse_offset', lods: 'lod'};

function mtFormPaint(){
  const el = document.getElementById('mtForm');
  if(!el) return;
  el.innerHTML = mtFormHtml();
  mtWire();
}
function mtFormHtml(){
  const m = mtState(), r = mtRowData(), w = m.w;
  if(!m.d) return '';
  if(!r || !w) return `<div class="empty">${tt('mounttab.pick')}</div>`;
  const order = m.d.order[w['class']] || [], own = m.d.m2ex;
  const line = o => {
    if(o.key === 'model' || MT_COUNTS[o.key]) return '';
    if(o.rows) return '';
    const v = w.fields[o.key] || '';
    if(o.m2ex && !own && !v) return '';
    const help = mtHelp(o.key);
    const box = o.kind === 'flag'
      ? `<input type="checkbox" ${/^(true|1)$/i.test(v) ? 'checked' : ''} onchange="mtSet('${o.key}', this.checked ? 'true' : '')">`
      : `<input value="${esc(v)}" ${o.key === 'water_trail_effect' ? 'data-mtac="trail"' : ''}
           ${o.key === 'horse_type' ? 'data-mtac="mount"' : ''} style="width:${o.kind === 'number' || o.kind === 'int' ? 90 : 210}px"
           oninput="mtSet('${o.key}', this.value)">`;
    return `<tr><td><code>${o.key}</code>${o.m2ex ? ` <span class="count">M2EX</span>` : ''}${help ? ' ' + qm(help, o.key) : ''}</td><td>${box}</td></tr>`;
  };
  const rowsOf = key => order.some(o => o.key === key) ? mtRowsHtml(key) : '';
  const dirty = mtDirty();
  return `<div class="dbhead"><h2>${esc(r.type)}</h2>
      <span class="count">${tt('mounttab.line', {line: r.line})} · ${r.units.length
        ? tt('mounttab.ridden_by', {names: esc(r.units.slice(0, 5).join(', ')) + (r.units.length > 5 ? '…' : '')}) : tt('mounttab.nobody')}</span></div>
    <div class="mtbar">
      <button class="primary" id="mtSaveBtn" onclick="mtSave('edit')" ${dirty ? '' : 'disabled'}>${tt('common.save')}</button>
      <button id="mtRevertBtn" onclick="mtTake();mtFormPaint()" ${dirty ? '' : 'disabled'}>${tt('common.revert')}</button>
      <button onclick="mtSave('new')">${tt('mounttab.copy_as_new')}</button>
      <button class="danger" onclick="mtSave('delete')">${tt('common.delete')}</button>
    </div>
    <div id="mtFound">${mtFoundHtml()}</div>
    <table class="smxtab">
      <tr><td>${tt('common.name')}</td><td><input style="width:210px" value="${esc(w.name)}" oninput="mtName(this.value)"></td></tr>
      <tr><td>${mtCode('class')}</td><td><select onchange="mtClass(this.value)">${m.d.classes.map(c =>
        `<option ${c === w['class'] ? 'selected' : ''}>${c}</option>`).join('')}</select></td></tr>
      ${order.some(o => o.key === 'model') ? mtModelHtml() : ''}
      ${order.map(line).join('')}
    </table>
    ${rowsOf('rider_offset')}${rowsOf('horse_offset')}${rowsOf('lod')}${rowsOf('texture')}`;
}

/* The model line, or M2EX's pool in its place. */
function mtModelHtml(){
  const m = mtState(), w = m.w, p = w.pool;
  const entry = (v, on) => `<input value="${esc(v)}" data-mtac="entry" style="width:210px" oninput="${on}">`;
  const swap = m.d.m2ex || p ? `<button class="mini" onclick="mtPool(${p ? 'false' : 'true'})">${
    p ? tt('mounttab.one_model') : tt('mounttab.several_models')}</button>` : '';
  if(!p) return `<tr><td>${mtCode('model')}</td><td>${entry(w.fields.model || '', "mtSet('model', this.value)")} ${swap}</td></tr>`;
  return `<tr><td>${mtCode('models')} <span class="count">M2EX</span> ${qm(tt('mounttab.h_pool'), 'models')}</td><td>
      <div>${tt('mounttab.moves_by')} ${entry(p.skeleton, 'mtPoolSet(-1, this.value)')} ${swap}</div>
      ${p.ids.map((id, i) => `<div>${entry(id, `mtPoolSet(${i}, this.value)`)}
        <button class="x danger" onclick="mtPoolDel(${i})" title="${ttA('common.remove')}">🗑</button></div>`).join('')}
      <button class="mini" onclick="mtPoolAdd()">${tt('mounttab.add_a_model')}</button></td></tr>`;
}
function mtRowsHtml(key){
  const w = mtState().w, rows = w.rows[key] || [];
  const one = key === 'rider_offset' && ['horse', 'camel'].includes(w['class']);
  const title = {rider_offset: tt('mounttab.seats'), horse_offset: tt('mounttab.horses'), lod: tt('mounttab.lods'), texture: tt('mounttab.textures')}[key];
  const nums = key === 'rider_offset' ? 3 : key === 'horse_offset' ? 2 : 0;
  const cell = (v, i) => {
    if(!nums) return `<input value="${esc(v)}" style="width:300px" oninput="mtRowSet('${key}', ${i}, this.value)">`;
    const p = v.split(/[\s,]+/);
    return Array.from({length: nums}, (_, k) => `<input value="${esc(p[k] || '')}" inputmode="decimal" style="width:76px"
      data-mtrow="${key}:${i}:${k}" oninput="mtNum('${key}', ${i}, ${k}, this.value)">`).join(' ');
  };
  return `<div class="cdbsec"><h3>${title} (${rows.length})</h3>
    ${key === 'rider_offset' ? `<div class="count">${tt('mounttab.seat_note')}</div>` : ''}
    <table class="smxtab">${rows.map((v, i) => `<tr><td>${i + 1}</td><td>${cell(v, i)}</td><td>${one ? ''
      : `<button class="x danger" onclick="mtRowDel('${key}', ${i})" title="${ttA('common.remove')}">🗑</button>`}</td></tr>`).join('')}</table>
    ${one ? '' : `<button class="mini" onclick="mtRowAdd('${key}')">${tt('common.add')}</button>`}</div>`;
}
function mtFoundHtml(){
  const m = mtState(), r = mtRowData();
  const list = m.found ? (m.found.errors || []).filter(e => e !== 'nothing to change').map(e => ['w-bad', e]).concat((m.found.warnings || []).map(e => ['w-warn', e]))
    : (r.findings || []).map(f => [f.fatal ? 'w-bad' : 'w-warn', f.message]);
  return list.map(([c, t]) => `<div class="${c}">${esc(t)}</div>`).join('');
}

/* The suggestion lists: the mod's entries, its mounts, the water trails. */
function mtWire(){
  const m = mtState();
  if(!m.d) return;
  const of = {entry: () => m.d.entries, mount: () => m.d.mounts.map(x => x.type), trail: () => m.d.trails};
  document.querySelectorAll('[data-mtac]').forEach(el =>
    acAttach(el, () => of[el.dataset.mtac]().map(x => ({value: x, label: ''}))));
}

/* A change: the save buttons and the findings follow, the boxes are left alone. */
let mtPlanTimer = 0;
function mtTouched(repaint){
  const m = mtState();
  if(repaint) mtFormPaint();
  for(const id of ['mtSaveBtn', 'mtRevertBtn']){ const b = document.getElementById(id); if(b) b.disabled = !mtDirty(); }
  clearTimeout(mtPlanTimer);
  mtPlanTimer = setTimeout(async () => {
    const w = m.w;
    if(!mtDirty()){ m.found = null; }
    else{
      let r;
      try{ r = await api.post('/api/mounts/plan', mtBody('edit')); }
      catch(e){ r = {plan: {errors: [errText(e)]}}; }
      if(m.w !== w) return;
      m.found = r.plan || {errors: [r.error || '?']};
    }
    const el = document.getElementById('mtFound');
    if(el && mtRowData()) el.innerHTML = mtFoundHtml();
  }, 350);
}
function mtSet(k, v){ mtState().w.fields[k] = v; mtTouched(); if(k === 'model') mtShowSoon(); }
function mtName(v){ mtState().w.name = v; mtTouched(); }
function mtClass(v){ mtState().w['class'] = v; mtTouched(true); }
function mtRowSet(key, i, v){ mtState().w.rows[key][i] = v; mtTouched(); }
function mtNum(key, i, k, v){
  const rows = mtState().w.rows[key], p = rows[i].split(/[\s,]+/);
  p[k] = v.trim(); rows[i] = p.join(', ');
  mtTouched();
}
function mtCount(key){
  const w = mtState().w, c = Object.keys(MT_COUNTS).find(k => MT_COUNTS[k] === key);
  const has = (mtState().d.order[w['class']] || []).some(o => o.key === c);
  if(c && has) w.fields[c] = String((w.rows[key] || []).length);
}
function mtRowAdd(key){
  const w = mtState().w, rows = w.rows[key] = w.rows[key] || [];
  rows.push(rows.length ? rows[rows.length - 1] : key === 'rider_offset' ? '0, 1, 0' : key === 'horse_offset' ? '0, 1' : '');
  mtCount(key); mtTouched(true);
}
function mtRowDel(key, i){ mtState().w.rows[key].splice(i, 1); mtCount(key); mtTouched(true); }
function mtPool(on){
  const w = mtState().w;
  if(on) w.pool = {skeleton: w.fields.model || '', ids: [w.fields.model || '']};
  else{ w.fields.model = w.pool.ids[0] || w.pool.skeleton; w.pool = null; }
  mtTouched(true);
}
function mtPoolSet(i, v){ const p = mtState().w.pool; if(i < 0) p.skeleton = v; else p.ids[i] = v; mtTouched(); if(i <= 0) mtShowSoon(); }
function mtPoolAdd(){ mtState().w.pool.ids.push(''); mtTouched(true); }
function mtPoolDel(i){ mtState().w.pool.ids.splice(i, 1); mtTouched(true); }

/* ---------- the save ---------- */

function mtBody(action, name){
  const m = mtState();
  return Object.assign({}, m.w, {mod: m.mod, action, mount: m.sel, name: name || m.w.name, sig: m.d.sig});
}
async function mtSave(action){
  const m = mtState();
  if(m.busy || !m.w) return;
  let name = m.w.name;
  if(action === 'new'){
    name = (prompt(tt('mounttab.new_name'), m.sel + '_2') || '').trim();
    if(!name) return;
  }
  const body = mtBody(action, name);
  m.busy = true;
  try{
    const plan = await api.post('/api/mounts/plan', body), p = plan.plan || {};
    if(plan.error){ toast('✗ ' + plan.error, 9000); return; }
    if(!confirm(tt('mounttab.write_confirm', {changes: (p.changes || []).slice(0, 16).join('\n'),
      warnings: (p.warnings || []).length ? '\n\n⚠ ' + p.warnings.slice(0, 5).join('\n⚠ ') : ''}))) return;
    const res = await api.post('/api/mounts/apply', body);
    if(res.error){ toast('✗ ' + res.error, 9000); return; }
    toast(tt('common.saved_log_can_undo_it'));
    await mtLoad(action === 'delete' ? '' : name);
  }catch(e){ toast('✗ ' + errText(e), 9000); }
  finally{ m.busy = false; }
}

/* ---------- the viewer ---------- */

//: The entry on show: what the form names, when the mod has it.
function mtEntry(){
  const m = mtState(), w = m.w, r = mtRowData();
  if(!w || !r) return '';
  const want = (w.pool ? w.pool.ids[0] || w.pool.skeleton : w.fields.model || '').toLowerCase();
  return (m.d.entries || []).find(e => e.toLowerCase() === want) || '';
}
let mtShowTimer = 0;
function mtShowSoon(){ clearTimeout(mtShowTimer); mtShowTimer = setTimeout(mtShow, 500); }
function mtShow(){
  const host = document.getElementById(MT_HOST), m = mtState();
  if(!host || state.mode !== 'mounttab') return;
  const entry = mtEntry();
  if(!entry){
    if(v3 && v3.host === MT_HOST) v3Unmount();
    host.innerHTML = `<div class="empty">${m.w ? tt('mounttab.no_model') : tt('mounttab.pick')}</div>`;
  }else v3Mount(MT_HOST, m.mod, entry);
}
/* Called by v3AnimInit: the mount stands as it does in play, and still, so a
   seat can be taken hold of. */
async function mtIdle(){
  const a = v3 && v3.anim;
  if(!a || !a.list || a.key) return;
  const acts = (((a.list.skeletons || {})[(a.skel || '').toLowerCase()] || {}).actions || []).filter(x => x.playable);
  const row = ['stand_a_idle', 'stand_idle', 'idle', 'default'].map(n => acts.find(x => x.action.toLowerCase() === n)).find(Boolean) || acts[0];
  if(!row) return;
  await v3AnimPick(v3AnimKey(row));
  if(v3 && v3.anim === a){ a.playing = false; v3AnimPanel(); }
}

/* The bone the seats are measured from, as the model is drawn now: where it is
   and how it is turned. At rest it is where the skeleton puts it. */
function mtRoot(){
  const a = v3 && v3.anim, r = mtRowData();
  if(a && a.data && a.bonePts && a.boneRot){
    const hub = a.data.bones.findIndex(b => b.parent === 0);
    if(hub >= 0) return {p: a.bonePts[hub], m: a.boneRot[hub]};
  }
  return {p: (r && r.root) || [0, 0, 0], m: [1, 0, 0, 0, 1, 0, 0, 0, 1]};
}
/* Drawn after every frame: a dot a seat, over the canvas. Model x is mirrored
   on screen (v3Draw's uModel), so it is here. */
function mtSeatsDraw(proj, view){
  const m = mtState(), cv = v3.gl && v3.gl.canvas, box = cv && cv.parentNode;
  if(!box || !m.w) return;
  const rows = m.w.rows.rider_offset || [];
  let layer = box.querySelector('.mtseats');
  if(!layer){ layer = document.createElement('div'); layer.className = 'mtseats'; box.appendChild(layer); }
  while(layer.children.length > rows.length) layer.lastChild.remove();
  while(layer.children.length < rows.length){
    const d = document.createElement('div');
    d.className = 'mtdot'; d.textContent = layer.children.length + 1; d.title = tt('mounttab.drag_seat');
    d.addEventListener('pointerdown', mtGrab);
    layer.appendChild(d);
  }
  const root = mtRoot(), w = cv.clientWidth, h = cv.clientHeight;
  const mul = (M, v) => [0, 1, 2, 3].map(i => M[i] * v[0] + M[4 + i] * v[1] + M[8 + i] * v[2] + M[12 + i] * v[3]);
  rows.forEach((v, i) => {
    const o = v.split(/[\s,]+/).map(Number), d = layer.children[i];
    if(o.length < 3 || o.some(isNaN)){ d.hidden = true; return; }
    const t = v3aApply(root.m, o), c = mul(proj, mul(view, [-(root.p[0] + t[0]), root.p[1] + t[1], root.p[2] + t[2], 1]));
    d.hidden = c[3] <= 0;
    d.style.left = ((c[0] / c[3] + 1) / 2 * w) + 'px'; d.style.top = ((1 - c[1] / c[3]) / 2 * h) + 'px';
    d._depth = c[3];
  });
  layer._view = view; layer._up = proj[5]; layer._h = h;
}
/* A seat dragged moves across the screen's own plane, at its own depth. */
function mtGrab(e){
  e.preventDefault(); e.stopPropagation();
  const d = e.currentTarget, layer = d.parentNode, i = [...layer.children].indexOf(d);
  let last = [e.clientX, e.clientY];
  const at = mtState().w.rows.rider_offset[i].split(/[\s,]+/).map(Number);
  const move = ev => {
    const k = 2 * d._depth / (layer._up * layer._h), V = layer._view;
    const dx = (ev.clientX - last[0]) * k, dy = -(ev.clientY - last[1]) * k;
    last = [ev.clientX, ev.clientY];
    const step = [-(V[0] * dx + V[1] * dy), V[4] * dx + V[5] * dy, V[8] * dx + V[9] * dy];
    const M = mtRoot().m, back = [0, 1, 2].map(c => M[c] * step[0] + M[3 + c] * step[1] + M[6 + c] * step[2]);
    back.forEach((v, c) => { at[c] += v; });
    const said = at.map(v => String(+v.toFixed(3)));
    mtState().w.rows.rider_offset[i] = said.join(', ');
    said.forEach((v, c) => { const b = document.querySelector(`[data-mtrow="rider_offset:${i}:${c}"]`); if(b) b.value = v; });
  };
  const up = () => { d.removeEventListener('pointermove', move); d.removeEventListener('pointerup', up); mtTouched(); };
  d.setPointerCapture(e.pointerId);
  d.addEventListener('pointermove', move); d.addEventListener('pointerup', up);
}
