/* unitlib.js - Phase 136: the unit library, from Home

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* Keeps a mod's units without the mod (unittransfer/unitlib.py). A copy is
   listed like a mod: a source in Unit Transfer, and its models to look through.
   Nothing here deletes a mod; that stays with whoever owns it. */
const GB = n => (n / 1e9).toLocaleString(undefined, {maximumFractionDigits: n < 1e9 ? 2 : 1});

async function ulOpen(mod){
  state.ul = {mod, full: false, r: null};
  overlay.classList.add('open');
  document.getElementById('modal').className = 'modal';
  await ulPlan();
}
async function ulPlan(){
  const s = state.ul, job = newJob();
  let r;
  try{ r = await runJob(job, tt('unitlib.title'), tt('unitlib.sizing', {mod: esc(s.mod)}), () => api.post('/api/library/plan', {mod: s.mod, job})); }
  catch(e){ r = {error: errText(e)}; }
  if(state.ul !== s) return;
  if(r.error){ toast('✗ ' + r.error, 7000); closeModal(); return; }
  s.r = r; ulPaint();
}
function ulPaint(){
  const s = state.ul, r = s.r, need = r.links && !s.full ? r.bytes_copied : r.bytes, fits = need + 1e9 < r.free;
  const row = (k, v) => `<div class="mkrow"><span style="flex:0 0 190px" class="count">${tt(k)}</span><span>${v}</span></div>`;
  document.getElementById('modal').innerHTML = `<h2>${tt('unitlib.title')} <span class="pill">${esc(s.mod)}</span></h2><div class="mbody">
    <p>${tt('unitlib.intro')}</p>
    ${r.already ? `<p class="w-warn">${tt('unitlib.replaces', {when: esc(r.already.gathered)})}</p>` : ''}
    ${row('unitlib.row_units', fmtNum(r.units))}
    ${row('unitlib.row_files', tt('unitlib.files_size', {n: fmtNum(r.files), gb: GB(r.bytes)}))}
    ${row('unitlib.row_disk', `<b class="${fits ? '' : 'w-bad'}">${tt('unitlib.disk', {need: GB(need), free: GB(r.free)})}</b>`)}
    <div class="mkrow"><span style="flex:0 0 190px" class="count">${tt('unitlib.row_folder')}</span>
      <input style="flex:1" value="${esc(r.folder)}" onchange="ulFolder(this.value)"></div>
    ${r.links ? `<label class="chk" style="margin-top:8px"><input type="checkbox" ${s.full ? 'checked' : ''} onchange="state.ul.full=this.checked;ulPaint()"> ${tt('unitlib.full')}</label>
      <p class="count">${tt(s.full ? 'unitlib.full_why' : 'unitlib.links_why')}</p>` : `<p class="count">${tt('unitlib.no_links')}</p>`}
    ${r.lost ? `<p class="count">${ttN('unitlib.lost', r.lost)}</p>` : ''}</div>
    <div class="foot"><button onclick="closeModal()">${tt('common.cancel')}</button>
      <button class="primary" ${fits ? '' : 'disabled'} onclick="ulGather()">${tt('unitlib.keep')}</button></div>`;
}
async function ulFolder(path){
  await api.post('/api/settings', {library_dir: path.trim()});
  state.settings.library_dir = path.trim();
  ulPlan();
}
async function ulGather(){
  const s = state.ul, job = newJob();
  let r;
  try{ r = await runJob(job, tt('unitlib.title'), tt('unitlib.keeping', {mod: esc(s.mod)}), () => api.post('/api/library/gather', {mod: s.mod, full: s.full, job})); }
  catch(e){ r = {error: errText(e)}; }
  closeModal();
  if(r.error){ toast('✗ ' + r.error, 9000); return; }
  toast(ttN('unitlib.kept', r.units, {name: r.name}), 9000);
  await refreshMods(state.src, state.dst);
  renderHome();
}

/* A copy's card on Home. */
function ulCardHtml(m){
  const i = m.library, there = (state.mods || []).some(x => x.name === i.source), name = q1(esc(m.name));
  return `<div class="count" style="margin:6px 0">${ttN('unitlib.card', i.units, {source: esc(i.source), when: esc(i.gathered), gb: GB(i.bytes)})}
      ${there ? '' : `<br>${tt('unitlib.source_gone')}`}</div>
    <div class="hcfork"><button onclick="ulCheck('${name}')" title="${ttA('unitlib.check_title')}">${tt('unitlib.check')}</button>
      ${there ? `<button onclick="ulOpen('${q1(esc(i.source))}')" title="${ttA('unitlib.again_title')}">${tt('unitlib.again')}</button>` : ''}
      <button class="danger" onclick="ulRemove('${name}')">${tt('unitlib.remove')}</button></div>`;
}
async function ulCheck(name){
  const r = await api.post('/api/library/check', {name});
  if(r.error){ toast('✗ ' + r.error, 7000); return; }
  toast(r.changed.length ? ttN('unitlib.check_bad', r.changed.length, {names: r.changed.slice(0, 4).join(', ')})
    : tt('unitlib.check_ok', {n: fmtNum(r.files)}), 9000);
}
async function ulRemove(name){
  const i = ((state.mods || []).find(m => m.name === name) || {}).library || {};
  const there = (state.mods || []).some(x => x.name === i.source);
  if(!confirm(tt(there ? 'unitlib.remove_ask' : 'unitlib.remove_ask_last', {name, source: i.source}))) return;
  const r = await api.post('/api/library/remove', {name});
  if(r.error){ toast('✗ ' + r.error, 7000); return; }
  toast(tt('unitlib.removed', {name}), 6000);
  await refreshMods(state.src, state.dst);
  renderHome();
}
