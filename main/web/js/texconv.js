/* 130k: the Texture converter, a tab of the Models editor. A folder of
   pictures (PNG, TGA, JPG, BMP, DDS) to the game's .texture, or a folder of
   .texture back to PNG, TGA or DDS. The list of what it would write is shown
   first; Convert writes it (unittransfer/texconv.py). Needs no mod. */
const TC_TO = () => ({texture: tt('texconv.to_texture'), png: tt('texconv.to_png'), tga: tt('texconv.to_tga'), dds: tt('texconv.to_dds')});
function tcState(){ return state.tc || (state.tc = {folder: '', to: 'texture', sub: false, out: '', overwrite: false, plan: null, result: null, err: '', busy: false}); }
function renderTexConv(){
  const t = tcState(), files = (t.plan && t.plan.files) || [], over = files.filter(f => f.exists).length;
  count.textContent = t.plan ? ttN('texconv.n_files', files.length) : '';
  main.innerHTML = bmdbTabsHtml('') + `<div class="tcwrap">
    <h2>${tt('texconv.title')}</h2>
    <p class="count">${tt('texconv.note')}</p>
    <div class="barrow"><span class="lbl">${tt('texconv.folder')}</span>
      <code class="grow">${esc(t.folder || tt('texconv.no_folder_yet'))}</code>
      <button onclick="tcBrowse('folder')">${tt('armory.browse_folder')}</button></div>
    <div class="barrow"><span class="lbl">${tt('texconv.to')}</span>
      ${Object.entries(TC_TO()).map(([x, label]) => `<label class="chk"><input type="radio" name="tcTo" ${t.to === x ? 'checked' : ''} onchange="tcSet('to','${x}')"> ${label}</label>`).join('')}</div>
    <div class="barrow"><label class="chk"><input type="checkbox" ${t.sub ? 'checked' : ''} onchange="tcSet('sub',this.checked)"> ${tt('texconv.sub')}</label>
      <label class="chk"><input type="checkbox" ${t.overwrite ? 'checked' : ''} onchange="tcSet('overwrite',this.checked,true)"> ${tt('texconv.overwrite')}</label></div>
    <div class="barrow"><span class="lbl">${tt('texconv.out')}</span>
      <code class="grow">${esc(t.out || tt('texconv.out_beside'))}</code>
      <button onclick="tcBrowse('out')">${tt('armory.browse_folder')}</button>
      ${t.out ? `<button onclick="tcSet('out','')">✕</button>` : ''}</div>
    ${t.err ? `<p class="w-bad">${esc(t.err)}</p>` : ''}
    ${t.result ? tcResultHtml(t.result) : ''}
    ${t.plan ? `<div class="barrow"><b>${ttN('texconv.n_files', files.length)}</b>
        ${over ? `<span class="count">${t.overwrite ? ttN('texconv.n_overwritten', over) : ttN('texconv.n_kept', over)}</span>` : ''}
        <span class="grow"></span>
        <button class="primary" ${!files.length || t.busy ? 'disabled' : ''} onclick="tcApply()">${t.busy ? tt('texconv.busy') : tt('texconv.go')}</button></div>
      <div class="tclist">${files.slice(0, 500).map(f => `<div class="${f.exists && !t.overwrite ? 'count' : ''}">${esc(f.src)} → ${esc(f.to.split(/[\\/]/).pop())}${f.exists ? ` <span class="badge">${tt('texconv.exists')}</span>` : ''}</div>`).join('')}</div>` : ''}
  </div>`;
}
function tcResultHtml(r){
  return `<div class="bsec"><p class="w-good">${ttN('texconv.n_done', r.done.length)}</p>
    ${r.skipped.length ? `<p class="count">${ttN('texconv.n_skipped', r.skipped.length)}</p>` : ''}
    ${r.errors.map(e => `<div class="w-bad">${esc(e.src.split(/[\\/]/).pop())}: ${esc(e.error)}</div>`).join('')}</div>`;
}
function tcSet(key, value, keepPlan){
  const t = tcState(); t[key] = value; t.result = null;
  if(keepPlan) return renderTexConv();
  tcPlan();
}
async function tcBrowse(key){
  const t = tcState();
  let r;
  try{ r = await api.post('/api/browse_folder', {title: key === 'out' ? tt('texconv.out') : tt('texconv.folder'), dir: t[key] || t.folder}); }
  catch(e){ return toast(errText(e)); }
  if(r && r.path) tcSet(key, r.path);
}
function tcBody(){ const t = tcState(); return {folder: t.folder, to: t.to, sub: t.sub, out: t.out, overwrite: t.overwrite}; }
async function tcPlan(){
  const t = tcState();
  t.plan = null; t.err = '';
  if(!t.folder) return renderTexConv();
  try{ t.plan = await api.post('/api/texconv/plan', tcBody()); }catch(e){ t.err = errText(e); }
  if(state.mode === 'texconv') renderTexConv();
}
async function tcApply(){
  const t = tcState();
  t.busy = true; t.err = ''; renderTexConv();
  try{ t.result = await api.post('/api/texconv/apply', tcBody()); }catch(e){ t.err = errText(e); }
  t.busy = false;
  await tcPlan();
}
