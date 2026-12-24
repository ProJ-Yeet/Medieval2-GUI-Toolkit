/* packfiles.js - the game's .pack archives, listed and unpacked

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* =========================================================================
   Packed files

   The server (unittransfer/packfiles.py) reads the index of every pack the
   mod uses and answers one page at a time: there are tens of thousands of
   files. Ticked rows, or everything the filter shows, go into the mod's
   data/ (one Log entry, with Undo) or into a folder for reading.

   The filter repaints only the list under it, never the box being typed in.
   ========================================================================= */
const pfSize = n => n >= 1073741824 ? (n / 1073741824).toFixed(2) + ' GB'
  : n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.ceil(n / 1024) + ' KB';

async function renderPackFiles(){
  let f = state.pf;
  if(!f || f.mod !== state.src)
    f = state.pf = {mod: state.src, q: '', folder: '', offset: 0, replace: false, picked: new Set(), ask: 0, r: null};
  count.textContent = '';
  main.innerHTML = `<div class="pfwrap">
    <h2>${tt('packfiles.title')}</h2>
    <div class="count">${tt('packfiles.intro')}</div>
    <div class="pfbar">
      <input id="pfQ" placeholder="${ttA('packfiles.search')}" value="${esc(f.q)}" oninput="pfFilter(this.value)">
      <select id="pfFolder" aria-label="${ttA('guided.folder')}" onchange="state.pf.folder=this.value;state.pf.offset=0;pfLoad()"></select>
      <label class="chk"><input type="checkbox" ${f.replace ? 'checked' : ''}
        onchange="state.pf.replace=this.checked"> ${tt('packfiles.replace')}</label>
    </div>
    <div id="pfActs" class="pfbar"></div>
    <div id="pfList"><div class="empty">${tt('packfiles.reading')}</div></div>
  </div>`;
  await pfLoad();
}

async function pfLoad(){
  const f = state.pf, ask = ++f.ask;
  let r;
  try{ r = await api.get(`/api/packfiles/list?mod=${enc(f.mod)}&q=${enc(f.q)}&folder=${enc(f.folder)}&offset=${f.offset}`); }
  catch(e){ r = {error: errText(e)}; }
  if(stale('packfiles', f.mod) || state.pf !== f || f.ask !== ask) return;
  f.r = r;
  pfPaint();
}

function pfPaint(){
  const f = state.pf, r = f.r, el = document.getElementById('pfList');
  if(!el || !r) return;
  if(r.error){ el.innerHTML = `<div class="empty w-bad">✗ ${esc(r.error)}</div>`; return; }
  document.getElementById('pfFolder').innerHTML = `<option value="">${tt('packfiles.all_folders')}</option>`
    + r.folders.map(d => `<option value="${esc(d)}"${d === f.folder ? ' selected' : ''}>${esc(d)}</option>`).join('');
  count.textContent = ttN('packfiles.files', r.total);
  pfActs();
  if(!r.total){ el.innerHTML = `<div class="empty">${tt('packfiles.no_packs')}</div>`; return; }
  const last = r.offset + r.rows.length;
  el.innerHTML = `<table class="pftable"><thead><tr><th></th><th>${tt('packfiles.col_file')}</th>
      <th class="pfnum">${tt('packfiles.col_size')}</th><th>${tt('packfiles.col_in_mod')}</th></tr></thead><tbody>
    ${r.rows.map(x => `<tr><td><input type="checkbox" data-rel="${esc(x.rel)}"${f.picked.has(x.rel) ? ' checked' : ''}
          onchange="pfTick(this)" aria-label="${esc(x.rel)}"></td>
        <td class="pfrel">${esc(x.rel)}</td><td class="pfnum">${pfSize(x.size)}</td>
        <td>${x.have ? tt('packfiles.loose_copy') : ''}</td></tr>`).join('')}
    </tbody></table>
    <div class="pfbar">
      <button ${r.offset ? '' : 'disabled'} onclick="pfPage(-1)">${tt('packfiles.previous')}</button>
      <span class="count">${tt('packfiles.showing', {from: r.count ? r.offset + 1 : 0, to: last, count: r.count})}</span>
      <button ${last < r.count ? '' : 'disabled'} onclick="pfPage(1)">${tt('packfiles.next')}</button>
    </div>`;
}

function pfActs(){
  const f = state.pf, r = f.r, el = document.getElementById('pfActs');
  if(!el || !r || r.error) return;
  const n = f.picked.size;
  el.innerHTML = `<button class="primary" ${n ? '' : 'disabled'} onclick="pfUnpack(false,false)">${tt('packfiles.ticked_to_mod', {n})}</button>
    <button ${n ? '' : 'disabled'} onclick="pfUnpack(false,true)">${tt('packfiles.ticked_to_folder', {n})}</button>
    <span class="pfgap"></span>
    <button ${r.count ? '' : 'disabled'} onclick="pfUnpack(true,false)">${tt('packfiles.all_to_mod', {n: r.count, size: pfSize(r.bytes)})}</button>
    <button ${r.count ? '' : 'disabled'} onclick="pfUnpack(true,true)">${tt('packfiles.all_to_folder', {n: r.count})}</button>`;
}

let pfTimer = 0;
function pfFilter(v){
  state.pf.q = v; state.pf.offset = 0;
  clearTimeout(pfTimer);
  pfTimer = setTimeout(pfLoad, 250);
}
function pfPage(step){
  const f = state.pf;
  f.offset = Math.max(0, f.offset + step * 200);
  pfLoad();
}
function pfTick(box){
  const f = state.pf;
  f.picked[box.checked ? 'add' : 'delete'](box.dataset.rel);
  pfActs();
}

async function pfUnpack(all, toFolder){
  const f = state.pf, job = newJob();
  const body = {mod: f.mod, all, q: f.q, folder: f.folder, rels: all ? [] : [...f.picked],
                replace: f.replace, job};
  if(toFolder){
    let got;
    try{ got = await api.post('/api/browse_folder', {title: tt('packfiles.choose_folder')}); }
    catch(e){ toast('✗ ' + errText(e), 6000); return; }
    if(!got.path) return;
    body.dest = got.path;
  }
  let x;
  try{ x = await api.post('/api/packfiles/plan', body); }catch(e){ x = {error: errText(e)}; }
  if(x.error){ toast('✗ ' + x.error, 8000); return; }
  const p = x.plan;
  const ask = [tt(toFolder ? 'packfiles.confirm_folder' : 'packfiles.confirm_mod',
                  {n: p.count, size: pfSize(p.bytes), where: toFolder ? body.dest : f.mod}),
               p.skipped ? tt('packfiles.confirm_skipped', {n: p.skipped}) : '',
               p.replaced ? tt('packfiles.confirm_replaced', {n: p.replaced}) : ''].filter(Boolean).join('\n');
  if(!confirm(ask)) return;
  const modal = document.getElementById('modal');
  modal.className = 'modal'; overlay.classList.add('open');
  let y;
  try{
    y = await runJob(job, tt('packfiles.unpacking'),
      `<button onclick="this.disabled=true;api.post('/api/progress/cancel',{job:'${job}'}).catch(()=>{})">${tt('common.cancel')}</button>`,
      () => api.post('/api/packfiles/apply', body));
  }catch(e){ y = {error: errText(e)}; }
  closeModal();
  if(y.error){ toast('✗ ' + y.error, 8000); return; }
  toast(tt(toFolder ? 'packfiles.done_folder' : 'packfiles.done_mod', {n: y.count, where: y.folder}), 8000);
  f.picked.clear();
  if(!stale('packfiles', f.mod)) pfLoad();
}

//: the faction editor's "Unpack into this mod": one file, and a .cas's textures
async function pfUnpackOne(rel){
  const f = state.fac, d = f && f.d;
  if(!d) return;
  let x;
  try{ x = await api.post('/api/packfiles/file', {mod: f.mod, rel}); }catch(e){ x = {error: errText(e)}; }
  if(x.error){ toast('✗ ' + x.error, 8000); return; }
  toast(tt('packfiles.done_mod', {n: x.count, where: x.folder}), 6000);
  if(state.fac !== f || f.d !== d) return;
  for(const k in d.art_where || {}) if((d.w[k] || '') === rel) d.art_where[k] = 'mod';
  facPaint();
}
