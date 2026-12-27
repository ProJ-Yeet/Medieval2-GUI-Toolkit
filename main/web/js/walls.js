/* walls.js - Walls, gates and towers: descr_walls.txt

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* ========================= WALLS, GATES AND TOWERS (68) =========================
   One wall block per wall level the EDB gives (0 to 4): the wall, its
   gateway and the gate types it may carry, its tower with a firing level per
   tower_level, and from level 1 or 2 up its gatehouse. The seven gates sit
   above them. The warning that matters is the EDB giving a wall or tower
   level this file cannot back.

   THE PAGE NEVER PARSES A GAME FILE: /api/walls and its plan|apply. */

async function loadWalls(){
  const mod = state.src;
  main.innerHTML = `<div class="empty">${tt('walls.reading_mod_s_walls',{mod:esc(mod)})}</div>`;
  let r;
  try{ r = await api.get('/api/walls?mod=' + enc(mod)); }
  catch(e){ if(stale('walls', mod)) return;
    main.innerHTML = `<div class="empty">${tt('common.couldnt_read_them')}<br><span class="count">${esc(errText(e))}</span>
      <br><br><button class="primary" onclick="loadWalls()">${tt('common.retry')}</button></div>`; return; }
  if(stale('walls', mod)) return;
  const keep = state.wlx && state.wlx.mod === mod ? state.wlx : null;
  state.wlx = Object.assign({mod, sel: keep ? keep.sel : '', w: wlxBlank(), busy: false}, r);
  const list = r.walls || [];
  if(state.wlx.sel !== 'gates' && !list.some(x => String(x.id) === state.wlx.sel))
    state.wlx.sel = list.length ? String(list[0].id) : 'gates';
  renderWalls();
}
function wlxBlank(){ return {values: {}, add_gate: [], remove: [], copy_firing: []}; }
function wlxChanged(){
  const w = state.wlx.w;
  return Object.keys(w.values).length + w.add_gate.length + w.remove.length + w.copy_firing.length;
}

function renderWalls(){
  const c = state.wlx;
  if(!c){ loadWalls(); return; }
  const strip = minorTabsHtml('', 'data/descr_walls.txt');
  const find = (c.findings || []).map(f => Object.assign({}, f, {name: f.key}));
  const n = wlxChanged();
  const left = c.error ? `<div class="count" style="padding:8px">${esc(c.error)}.</div>`
    : `<button class="trrow${c.sel === 'gates' ? ' on' : ''}" onclick="wlxPick('gates')">
        <div class="nm">${tt('walls.gates')}</div><div class="sub">${tt('walls.gate_types',{n:(c.gates || []).length})}</div></button>`
      + (c.walls || []).map(x => `<button class="trrow${c.sel === String(x.id) ? ' on' : ''}" onclick="wlxPick('${x.id}')">
        <div class="nm">${tt('walls.wall_level',{level:x.level ?? '?'})}</div>
        <div class="sub">${x.parts.map(p => p.kind).join(', ')}${x.edb.length ? tt('walls.building_s_give_it',{edb_n:x.edb.length}) : ''}</div></button>`).join('');
  main.innerHTML = strip + `<div class="trwrap">
    <div class="trlist">
      ${findingsHtml('walls', find, 'wlxOpen')}
      <div class="trrows">${left}</div>
    </div>
    <div class="trmain">
      <div class="cdbhead"><div>${tt('walls.descr_walls_txt_walls_gates_and')}</div>
        <span style="flex:1"></span>
        <button onclick="oilOpen()" ${n ? 'disabled' : ''} title="${n ? ttA('walls.oil_save_first') : ''}">${tt('walls.oil_button')}</button>
        <button onclick="wlxRevert()" ${n ? '' : 'disabled'}>${tt('common.revert')}</button>
        <button class="primary" onclick="wlxSave()" ${n ? '' : 'disabled'}>${ttN('walls.save_changes',n)}</button>
      </div>
      ${c.error ? '' : c.sel === 'gates' ? wlxGatesHtml() : wlxWallHtml()}
    </div>
  </div>`;
}
function wlxPick(s){ state.wlx.sel = String(s); renderWalls(); }
function wlxOpen(key){
  const [kind, rest] = String(key).split(/\/(.*)/);
  if(kind === 'wall' && rest) state.wlx.sel = rest;
  else if(kind === 'level'){
    const x = (state.wlx.walls || []).find(w => String(w.level) === rest);
    if(x) state.wlx.sel = String(x.id);
  }
  renderWalls();
}
function wlxRevert(){ state.wlx.w = wlxBlank(); renderWalls(); }
function wlxVal(line, v){ const w = state.wlx.w.values; return w[line] !== undefined ? w[line] : v; }
function wlxSet(line, v, was){
  const w = state.wlx.w.values;
  if(v.trim() === was) delete w[line]; else w[line] = v.trim();
  renderWalls();
}
function wlxRows(rows){
  return rows.map(r => {
    const v = wlxVal(r.line, r.value), wide = r.key === 'stat' ? 520 : r.key === 'fire_rate' ? 160 : r.key === 'battle_stats' ? 300 : 110;
    return `<tr><td><code>${esc(r.key)}</code></td>
      <td><input style="width:${wide}px" value="${esc(v)}" onchange="wlxSet(${r.line}, this.value, '${q1(esc(r.value))}')"></td></tr>`;
  }).join('');
}
function wlxGatesHtml(){
  const c = state.wlx;
  return (c.gates || []).map(g => `<div class="cdbsec"><h3>${tt('walls.line',{name:esc(g.name),line:g.line})}</h3>
    <table class="smxtab">${wlxRows(g.rows)}</table></div>`).join('')
    + `<div class="count">${tt('walls.a_gateway_carries_the_gate_types')}</div>`;
}
function wlxToggle(list, v){
  const i = list.indexOf(v);
  if(i >= 0) list.splice(i, 1); else list.push(v);
  renderWalls();
}
function wlxWallHtml(){
  const c = state.wlx, x = (c.walls || []).find(w => String(w.id) === c.sel);
  if(!x) return `<div class="count" style="padding:8px">${tt('walls.pick_a_wall_level')}</div>`;
  const w = c.w, gates = (c.gates || []).map(g => g.name);
  const parts = x.parts.map(p => {
    const gateRow = p.kind === 'gateway' ? `<div class="trnote">${tt('walls.gate_types_2',{x:p.gates.map(g => `<code${w.remove.includes(g.line) ? ' style="opacity:.45"' : ''}>${esc(g.gate)}</code>
        <button onclick="wlxToggle(state.wlx.w.remove, ${g.line})">${w.remove.includes(g.line) ? 'keep' : '✕'}</button>`).join(' '),x2:w.add_gate.filter(a => a.gateway === p.line).map(a => `<code>+ ${esc(a.gate)}</code>`).join(' '),x3:(() => { const free = gates.filter(g => !p.gates.some(x2 => x2.gate === g) && !w.add_gate.some(a => a.gateway === p.line && a.gate === g));
          return free.length ? `<select id="wlxGate${p.line}">${free.map(g => `<option>${esc(g)}</option>`).join('')}</select>
            <button onclick="wlxAddGate(${p.line})">${tt('common.add')}</button>` : ''; })()})}</div>` : '';
    const firing = p.firing.map((f, k) => {
      const gone = w.remove.includes(f.line);
      return `<div class="cdbsec"${gone ? ' style="opacity:.45"' : ''}><h3>${tt('walls.firing_level_line',{kind:esc(p.kind),x:k + 1,kind2:esc(f.kind),line:f.line})}
          <button onclick="wlxToggle(state.wlx.w.copy_firing, ${f.line})">${w.copy_firing.includes(f.line) ? tt('walls.no_copy') : tt('walls.copy')}</button>
          ${p.firing.length > 1 ? `<button onclick="wlxToggle(state.wlx.w.remove, ${f.line})">${gone ? tt('common.keep_it') : tt('common.remove')}</button>` : ''}</h3>
        <table class="smxtab">${wlxRows(f.rows)}</table></div>`;
    }).join('');
    return `<div class="cdbsec"><h3>${tt('walls.line_2',{kind:esc(p.kind),line:p.line})}</h3>
      <table class="smxtab">${wlxRows(p.rows)}</table>${gateRow}</div>${firing}`;
  }).join('');
  return `<div class="cdbsec"><h3>${tt('walls.wall_level_line',{level:x.level ?? '?',line:x.line})}</h3>
      <table class="smxtab">${wlxRows(x.rows)}</table>
      <div class="count">${tt('walls.a_stat_line_is_the_eleven',{x:x.edb.length ? tt('walls.given_by_wall_level',{edb:esc(x.edb.slice(0, 6).join(', ')),edb2:x.edb.length > 6 ? '…' : '',level:x.level,tower_levels:x.tower_levels.length ? tt('walls.with_tower_level_its_tower_needs',{tower_levels:x.tower_levels.join(', ')}) : ''})
        : tt('walls.no_edb_building_gives_this_wall')})}</div></div>
    ${parts}`;
}
function wlxAddGate(line){
  const gate = document.getElementById('wlxGate' + line).value;
  state.wlx.w.add_gate.push({gateway: line, gate});
  renderWalls();
}

async function wlxSave(){
  const c = state.wlx;
  if(c.busy) return;
  const body = Object.assign({mod: state.src, sig: c.sig || ''}, c.w);
  c.busy = true;
  let plan;
  try{ plan = await api.post('/api/walls/plan', body); }
  catch(e){ plan = {error: errText(e)}; }
  finally{ c.busy = false; }
  if(plan.error){ toast('✗ ' + plan.error, 8000); return; }
  const p = plan.plan || {};
  if(!confirm(tt('walls.write_changes_confirm',{n:(p.changes || []).length,
    changes:(p.changes || []).slice(0, 16).join('\n'),
    warnings:(p.warnings || []).length ? '\n\n⚠ ' + p.warnings.slice(0, 5).join('\n⚠ ') : ''}))) return;
  let res;
  try{ res = await api.post('/api/walls/apply', body); }
  catch(e){ res = {error: errText(e)}; }
  if(res.error){ toast('✗ ' + res.error, 8000); return; }
  toast(tt('common.saved_log_can_undo_it'));
  await loadWalls();
}

/* Boiling oil over the gates (boilingoil.py): what the mod lacks for it is
   worked out by the server, listed here, and written as one job. */
let OIL = null;      // {mod, auto, plan, busy}
async function oilOpen(){
  OIL = {mod: state.src, auto: true, plan: null, busy: false};
  document.getElementById('modal').className = 'modal';
  document.getElementById('overlay').classList.add('open');
  await oilPlan();
}
async function oilPlan(auto){
  const mine = OIL;
  if(auto !== undefined) mine.auto = auto;
  mine.plan = null;
  oilRender();
  let p;
  try{ p = await api.post('/api/boiling_oil/plan', {mod: mine.mod, auto: mine.auto}); }
  catch(e){ p = {error: errText(e)}; }
  if(OIL !== mine) return;
  mine.plan = p;
  oilRender();
}
function oilRender(){
  const p = OIL.plan, can = p && !p.error && p.files.length && !OIL.busy;
  const what = !p ? `<div class="count">${tt('walls.oil_looking')}</div>`
    : p.error ? `<div class="w-bad">${esc(p.error)}</div>`
    : !p.files.length ? `<p>${tt('walls.oil_has', {mod: esc(OIL.mod)})}</p>`
    : `<p><b>${tt('walls.oil_adds', {mod: esc(OIL.mod)})}</b></p><ul>${p.changes.map(c => `<li>${esc(c)}</li>`).join('')}</ul>`;
  document.getElementById('modal').innerHTML = `<h2>${tt('walls.oil_title')}</h2>
    <div class="mbody"><p>${tt('walls.oil_intro')}</p>
      <label><input type="checkbox" ${OIL.auto ? 'checked' : ''} ${p && !OIL.busy ? '' : 'disabled'} onchange="oilPlan(this.checked)"> ${tt('walls.oil_auto')}</label>
      ${what}${p && p.warnings ? p.warnings.map(w => `<div class="w-warn">${esc(w)}</div>`).join('') : ''}
      <p class="count">${tt('walls.oil_models')}</p></div>
    <div class="foot"><span style="flex:1" class="count">${can ? esc(p.files.join(', ')) : ''}</span><button onclick="closeModal()">${tt('common.close')}</button>
      <button class="primary" ${can ? '' : 'disabled'} onclick="oilWrite()">${tt('walls.oil_write')}</button></div>`;
}
async function oilWrite(){
  const mine = OIL;
  mine.busy = true;
  oilRender();
  let r;
  try{ r = await api.post('/api/boiling_oil/apply', {mod: mine.mod, auto: mine.auto}); }
  catch(e){ r = {error: errText(e)}; }
  mine.busy = false;
  if(r.error){ if(OIL === mine) oilRender(); toast('✗ ' + r.error, 8000); return; }
  if(OIL === mine) closeModal();
  toast(tt('common.saved_log_can_undo_it'));
  if(state.src === mine.mod) await loadWalls();
}
