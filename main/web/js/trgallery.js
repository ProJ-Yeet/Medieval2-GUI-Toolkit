/* trgallery.js - Unit Transfer's Model entries and Mounts views

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* =====================================================================
   Beside the source mod's units, its battle-model entries and its mounts as
   3D tiles (gallery.js draws them, as in the Models editor and the Armory's
   import dialog). A click picks a tile; Import brings what is picked into the
   destination with no unit in between (transfer.plan_picked):

     Model entries   the picked modeldb entries and the files they name
     Mounts          each picked mount's descr_mount.txt block and its entry,
                     one plan per mount, since a plan holds one mount block

   The list is Armory Studio's catalogue of the mod (/api/armory/catalogue),
   fetched once per mod. The header's search box filters it.
   ===================================================================== */
const trGal = {cat: {}, loading: '', picked: {entries: new Set(), mounts: new Set()}};
const TR_GAL_CAP = 400;     // tiles on the page at once; the search narrows the rest

const trView = () => ['entries', 'mounts'].includes(state.settings.transfer_view) ? state.settings.transfer_view : 'units';
// the Unit Creator (one mod both sides) has nothing to import from
const trViewOffered = () => state.mode === 'transfer' && state.src !== state.dst;
const trGalOn = () => trViewOffered() && trView() !== 'units';

function trViewSet(v){
  galSet('transfer_view', v);
  render();
}
/* The Units / Model entries / Mounts switch in the header. render() calls it
   first, after applyMode's own show/hide pass, so what it hides stays hidden. */
function trViewBarPaint(){
  const el = document.getElementById('trViewBar');
  if(!el) return;
  el.style.display = trViewOffered() ? 'inline-flex' : 'none';
  const v = trView(), b = (id, key) => `<button class="${v === id ? 'on' : ''}" onclick="trViewSet('${id}')">${tt(key)}</button>`;
  el.innerHTML = b('units', 'transfer.view_units') + b('entries', 'transfer.view_entries') + b('mounts', 'transfer.view_mounts');
  if(state.mode !== 'transfer') return;
  // a unit's faction, era, class and the two unit ticks say nothing about a
  // model; back in Units they come back as applyMode shows them for Transfer
  const g = trGalOn();
  document.getElementById('unitFilters').style.display = g ? 'none' : '';
  mercOnly.parentElement.style.display = sharedCards.parentElement.style.display = g ? 'none' : 'inline-flex';
  selBtn.style.display = g ? 'none' : 'inline-block';
  if(g) selShownBtn.style.display = 'none';
  if(g && state.selMode) toggleSelMode();
}

const trPicked = () => trGal.picked[trView()];
function trGalRows(cat){
  if(trView() === 'mounts')
    return (cat.mounts || []).map(r => ({k: r.mount, name: r.entry, missing: r.missing,
      label: `<b>${esc(r.mount)}</b>${r.class ? ' · ' + esc(r.class) : ''}`, hay: `${r.mount} ${r.entry} ${r.class || ''}`.toLowerCase()}));
  return (cat.entries || []).map(e => ({k: e.name.toLowerCase(), name: e.name, missing: false,
    label: esc(e.name), hay: `${e.name} ${e.mesh}`.toLowerCase()}));
}
async function trGalRender(){
  const mod = state.src;
  if(!trGal.cat[mod]){
    main.innerHTML = `<div class="empty">${tt('core.loading_2')} ${esc(mod)}…</div>`;
    if(trGal.loading === mod) return;
    trGal.loading = mod;
    try{ trGal.cat[mod] = await api.get('/api/armory/catalogue?mod=' + enc(mod)); }
    catch(e){
      trGal.loading = '';
      if(trGalOn() && state.src === mod) main.innerHTML = `<div class="empty w-bad">${esc(errText(e))}</div>`;
      return;
    }
    trGal.loading = '';
    if(!trGalOn() || state.src !== mod) return;
  }
  const all = trGalRows(trGal.cat[mod]), q = search.value.trim().toLowerCase();
  const rows = q ? all.filter(r => r.hay.includes(q)) : all;
  const picked = trPicked();
  count.textContent = `${rows.length}/${all.length}`;
  const tile = r => r.missing
    ? `<div class="gtile gmissing" title="${ttA('armory.model_missing')}"><canvas></canvas><span class="gname">${r.label}</span></div>`
    : `<div class="gtile armimptile${picked.has(r.k) ? ' picked' : ''}" data-name="${esc(r.name)}" data-k="${esc(r.k)}" title="${esc(r.name)}">
        <canvas></canvas><span class="gname">${r.label}</span><span class="armimptick">✓</span></div>`;
  main.innerHTML = `<div class="trgalbar" id="trGalBar">${trGalBarInner()}</div>
    <div class="count" style="margin:6px 2px">${tt(trView() === 'mounts' ? 'transfer.gal_mounts_note' : 'transfer.gal_entries_note', {dst: esc(state.dst)})}</div>
    ${rows.length ? `<div class="galgrid trgal">${rows.slice(0, TR_GAL_CAP).map(tile).join('')}</div>`
      : `<div class="empty">${tt('armory.nothing_matches')}</div>`}
    ${rows.length > TR_GAL_CAP ? `<div class="count">${ttN('armory.more_rows', rows.length - TR_GAL_CAP)}</div>` : ''}`;
  const grid = main.querySelector('.trgal');
  if(grid) galMount(grid, (name, t) => trGalPick(t), mod, galFac);
}
function trGalBarInner(){
  const n = trPicked().size;
  return `<span class="count">${ttN(trView() === 'mounts' ? 'transfer.gal_mounts_picked' : 'transfer.gal_entries_picked', n)}</span>
    <button onclick="trGalClear()"${n ? '' : ' disabled'}>${tt('app.clear')}</button>
    <button class="primary" onclick="trGalImport()"${n ? '' : ' disabled'}>${tt('transfer.gal_import', {dst: esc(state.dst)})}</button>
    <span style="flex:1"></span>${galFacHtml()}${galBarSwitchesHtml()}`;
}
// the gallery's spin and variation switches, without its list/gallery toggle
function galBarSwitchesHtml(){
  return `<button class="${galSpinOn() ? 'on' : ''}" onclick="galToggle('gallery_spin');trGalBarPaint()"
      title="${ttA('bmdb.gallery_spin_title')}">${tt('bmdb.gallery_spin')}</button>
    <button class="${galVaryOn() ? 'on' : ''}" onclick="galToggle('gallery_vary');trGalBarPaint()"
      title="${ttA('bmdb.gallery_vary_title')}">${tt('bmdb.gallery_vary')}</button>`;
}
function trGalBarPaint(){ const el = document.getElementById('trGalBar'); if(el) el.innerHTML = trGalBarInner(); }
// a pick only moves the highlight and the count: the grid is not redrawn
function trGalPick(t){
  const s = trPicked(), k = t.dataset.k;
  if(s.has(k)) s.delete(k); else s.add(k);
  t.classList.toggle('picked', s.has(k));
  trGalBarPaint();
}
function trGalClear(){
  trPicked().clear();
  main.querySelectorAll('.trgal .armimptile.picked').forEach(t => t.classList.remove('picked'));
  trGalBarPaint();
}

/* Import: every plan first, shown, then written on the second press. Mounts
   are one plan each; entries are one plan for all of them. */
function trGalBodies(){
  const base = {source: state.src, dest: state.dst};
  const picked = [...trPicked()];
  return trView() === 'mounts' ? picked.map(m => Object.assign({mount: m}, base))
    : [Object.assign({entries: picked}, base)];
}
async function trGalImport(){
  const bodies = trGalBodies();
  if(!bodies.length) return;
  document.getElementById('modal').className = 'modal wide';
  modal.innerHTML = `<h2>${tt('transfer.gal_import', {dst: esc(state.dst)})}</h2><div class="mbody">${tt('transfer.gal_planning')}</div>`;
  overlay.classList.add('open');
  const plans = [];
  for(const b of bodies){
    try{ plans.push(await api.post('/api/plan', b)); }
    catch(e){ plans.push({option_error: errText(e), summary: ''}); }
  }
  const ok = plans.every(r => !r.option_error && !r.base_error && !(r.errors || []).length);
  modal.innerHTML = `<h2>${tt('transfer.gal_import', {dst: esc(state.dst)})}</h2>
    <div class="mbody">${plans.map(r => `${planGlanceHtml(r.unit_type || '', r, r.summary)}
      <details><summary>${tt('transfer.gal_detail')}</summary><div class="summary">${renderSummary(r.summary)}</div></details>`).join('')}</div>
    <div class="foot"><button onclick="closeModal()">${tt('common.cancel')}</button>
      <button class="primary" onclick="trGalApply()"${ok ? '' : ' disabled'}>${tt('transfer.gal_apply')}</button></div>`;
}
async function trGalApply(){
  const bodies = trGalBodies();
  let done = 0, fail = '';
  modal.innerHTML = `<h2>${tt('transfer.gal_import', {dst: esc(state.dst)})}</h2><div class="mbody" id="trGalProg">${tt('transfer.gal_writing', {i: 1, n: bodies.length})}</div>`;
  for(const [i, b] of bodies.entries()){
    const el = document.getElementById('trGalProg');
    if(el) el.textContent = tt('transfer.gal_writing', {i: i + 1, n: bodies.length});
    // the unit-text cache is about unit names: nothing here writes one
    const r = await api.post('/api/apply', Object.assign({clear_strings_bin: false}, b)).catch(e => ({error: errText(e)}));
    if(r.error){ fail = r.error; break; }
    done++;
  }
  closeModal();
  if(fail) toast(tt('transfer.gal_failed', {done, n: bodies.length, error: fail}), 6000);
  else{
    toast(ttN(trView() === 'mounts' ? 'transfer.gal_mounts_done' : 'transfer.gal_entries_done', trView() === 'mounts' ? done : trPicked().size, {dst: state.dst}), 4200);
    trPicked().clear();
  }
  if(typeof refreshDest === 'function') refreshDest();
  render();
}
