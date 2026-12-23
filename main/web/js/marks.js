/* marks.js - Phase 135: marks on units, applied together later

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* A mark is a decision made while looking at a unit: it is to go, this armour
   level looks like the last one, or a comment. It is kept outside the mod and
   writes nothing there (unittransfer/marks.py). The Marks list shows what they
   all would do and does it as one job, with one Undo in the Log. */

/* Under the unit's name, on every tab of the editor. */
function mkBarHtml(){
  const d = state.ed.d, m = d.mark || {}, lv = csv(edFieldVal('armour_ug_levels'));
  const name = i => tt('editor.line_level', {n: lv[i] === undefined ? i : lv[i]});
  const levels = d.mark_levels || [];
  return `<span class="count" title="${ttA('marks.bar_title')}">${tt('marks.later')}</span>
    <button class="${m.delete ? 'on danger' : ''}" onclick="mkSet({delete:${!m.delete}})">${tt('marks.delete')}</button>
    ${levels.map((r, n) => {
      const on = !!(m.levels || {})[r.index], other = n ? levels[n - 1] : levels[1];
      return `<button class="${on ? 'on' : ''}" title="${ttA('marks.level_title', {model: r.model, other: r.other})}"
        onclick="mkSet({level:${r.index},on:${!on}})">${tt('marks.level', {level: name(r.index), other: name(other.index)})}</button>`;
    }).join('')}
    <input value="${esc(m.note || '')}" maxlength="500" placeholder="${ttA('marks.note')}" aria-label="${ttA('marks.note')}" onchange="mkSet({note:this.value})">`;
}
async function mkSet(what){
  const e = state.ed, r = await api.post('/api/marks/set', Object.assign({mod: e.mod, unit: e.unit}, what));
  if(r.error){ toast(esc(r.error)); return; }
  mkKeep(e.mod, e.unit, r.mark);
  if(state.ed !== e) return;
  e.d.mark = r.mark;
  // a comment is typed here: only the buttons are ever repainted under it
  const el = document.getElementById('edMarks');
  if(el && what.note === undefined) el.innerHTML = mkBarHtml();
}
/* The list behind the editor: its count, and the flag on the unit's tiles. */
function mkKeep(mod, unit, mark){
  if(!state.data || state.data.mod !== mod) return;
  const all = state.data.marks = state.data.marks || {};
  if(mark && Object.keys(mark).length) all[unit] = mark; else delete all[unit];
  mkButton();
  main.querySelectorAll(`.card[data-type="${cssq(unit)}"] .badge.mk`).forEach(b => { b.style.display = all[unit] ? '' : 'none'; });
}
const mkBadge = u => `<span class="badge mk" title="${ttA('marks.badge_title')}"${((state.data || {}).marks || {})[u.type] ? '' : ' style="display:none"'}>⚑</span>`;
function mkButton(){
  const b = document.getElementById('marksBtn'), n = Object.keys((state.data || {}).marks || {}).length;
  if(!b) return;
  b.style.display = state.mode === 'edit' && n ? 'inline-block' : 'none';
  b.textContent = tt('marks.button', {n});
}

/* ---- the list, and applying it ---- */
function openMarks(){
  state.mk = {mod: state.src, opts: {remove_models: true, remove_assets: false, remove_icons: false}, r: null, busy: false};
  overlay.classList.add('open');
  document.getElementById('modal').className = 'modal wide';
  document.getElementById('modal').innerHTML = `<h2>${tt('marks.title')}</h2><div class="mbody"><div class="count">${tt('marks.checking')}</div></div>`;
  mkPlan();
}
async function mkPlan(){
  const s = state.mk;
  let r;
  try{ r = await api.post('/api/marks/plan', {mod: s.mod, options: s.opts}); }catch(e){ r = {error: errText(e)}; }
  if(state.mk !== s) return;
  if(r.error){ toast(esc(r.error)); closeModal(); return; }
  s.r = r; s.busy = false;
  mkPaint();
}
function mkPaint(){
  const s = state.mk, r = s.r;
  const opt = (k, id) => `<label class="chk"><input type="checkbox" ${s.opts[k] ? 'checked' : ''} onchange="state.mk.opts['${k}']=this.checked;mkPlan()"> ${tt(id)}</label>`;
  const what = x => x.gone ? tt('marks.is_gone') : x.delete ? tt('marks.is_delete') : x.levels ? ttN('marks.is_levels', x.levels) : tt('marks.is_note');
  document.getElementById('modal').innerHTML = `<h2>${tt('marks.title')} <span class="pill">${esc(s.mod)}</span></h2><div class="mbody">
    <p class="count">${tt('marks.intro')}</p>
    <div class="lkmods">${opt('remove_models', 'marks.opt_models')}${opt('remove_assets', 'marks.opt_assets')}${opt('remove_icons', 'marks.opt_icons')}</div>
    ${r.rows.length ? r.rows.map((x, i) => `<div class="mkrow">
      <img loading="lazy" alt="" src="${iconUrl(s.mod, x.unit, 'card')}" onerror="this.style.visibility='hidden'">
      <div class="mkmain"><b>${esc(x.name)}</b> <span class="count">${esc(x.unit)}</span> <span class="badge${x.delete ? ' merc' : ''}">${what(x)}</span>
        ${x.note ? `<div class="mknote">${esc(x.note)}</div>` : ''}
        ${x.changes.length ? `<ul>${x.changes.map(c => `<li>${esc(c)}</li>`).join('')}</ul>` : ''}
        ${x.warnings.map(w => `<div class="w-warn">${esc(w)}</div>`).join('')}</div>
      <div class="mkbtns">${x.gone ? '' : `<button onclick="closeModal();openEditor('${q1(esc(x.unit))}')">${tt('marks.open')}</button>`}
        <button onclick="mkDrop(${i})">${tt('marks.unmark')}</button></div></div>`).join('') : `<div class="empty">${tt('packs.nothing_to_show')}</div>`}
    ${r.entries.length ? `<p class="count">${ttN('marks.entries_go', r.entries.length, {names: esc(r.entries.slice(0, 8).join(', '))})}</p>` : ''}</div>
    <div class="foot"><span class="count">${tt('marks.one_undo')}</span><span style="flex:1"></span>
      <button onclick="closeModal()">${tt('common.close')}</button>
      <button class="primary" ${r.jobs && !s.busy ? '' : 'disabled'} onclick="mkApply()">${ttN('marks.apply', r.jobs)}</button></div>`;
}
async function mkDrop(i){
  const s = state.mk, x = s.r.rows[i];
  const r = await api.post('/api/marks/set', {mod: s.mod, unit: x.unit, clear: true});
  if(r.error){ toast(esc(r.error)); return; }
  mkKeep(s.mod, x.unit, null);
  if(state.mk === s) mkPlan();
}
async function mkApply(){
  const s = state.mk;
  if(s.busy) return;
  s.busy = true; mkPaint();
  let r;
  try{ r = await api.post('/api/marks/apply', {mod: s.mod, options: s.opts, token: s.r.token}); }catch(e){ r = {error: errText(e)}; }
  if(r.error){ toast(esc(r.error), 6000); if(state.mk === s) mkPlan(); return; }
  closeModal();
  toast(ttN('marks.applied', r.units.length), 6000);
  state.destData = null;
  await loadSource();
}
