/* lookalike.js - Phase 134: units that look the same

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* The Unit Editor's "Same look": units drawn with the same first model, in this
   mod and any others ticked, and units in the same body with other weapons
   (unittransfer/lookalike.py). It reads and never writes. */
const LK_SHOWN = 200;           // groups drawn at once; the search box finds the rest
const LK_TABS = [['same', 'lookalike.tab_same'], ['bodies', 'lookalike.tab_bodies'], ['standins', 'lookalike.tab_standins']];
const LK_ABOUT = {same: 'lookalike.about_same', bodies: 'lookalike.about_bodies', standins: 'lookalike.about_standins'};

function openLookalike(){
  state.lk = {mod: state.src, also: [], tab: 'same', find: '', r: null};
  overlay.classList.add('open');
  document.getElementById('modal').className = 'modal wide';
  lkScan();
}
async function lkScan(){
  const s = state.lk, job = newJob();
  let r;
  try{
    r = await runJob(job, tt('lookalike.title'), tt('lookalike.reading'), () => api.get(
      `/api/units/lookalike?mod=${enc(s.mod)}&also=${enc(s.also.join('|'))}&job=${enc(job)}`));
  }catch(e){ r = {error: errText(e)}; }
  if(state.lk !== s) return;
  if(r.error){ toast(tt('packs.scan_failed', {error: r.error})); closeModal(); return; }
  s.r = r;
  lkPaint();
}
function lkPaint(){
  const s = state.lk, r = s.r;
  const others = (state.mods || []).filter(m => m.name !== s.mod);
  document.getElementById('modal').innerHTML = `<h2>${tt('lookalike.title')} <span class="pill">${esc(s.mod)}</span></h2><div class="mbody">
    <p class="count">${tt('lookalike.intro')}</p>
    ${others.length ? `<div class="lkmods">${tt('lookalike.also_in')} ${others.map(m => `<label class="chk"><input type="checkbox" ${
      s.also.includes(m.name) ? 'checked' : ''} onchange="lkAlso('${q1(esc(m.name))}',this.checked)"> ${esc(m.name)}</label>`).join(' ')}</div>` : ''}
    <div class="hxtabs">${LK_TABS.map(([k, id]) => `<button class="${s.tab === k ? 'on' : ''}" onclick="lkTab('${k}')">${
      tt(id)} <span class="count">${fmtNum(r[k].length)}</span></button>`).join('')}
      <input type="search" value="${esc(s.find)}" placeholder="${ttA('lookalike.find')}" oninput="state.lk.find=this.value;lkRows()"></div>
    <p class="count">${tt(LK_ABOUT[s.tab])}</p>
    <div id="lkRows"></div></div>
    <div class="foot"><span class="count">${ttN('lookalike.checked', r.units)}</span>
      ${r.unread ? `<span class="count">${ttN('lookalike.unread', r.unread)}</span>` : ''}
      <span style="flex:1"></span><button onclick="closeModal()">${tt('common.close')}</button></div>`;
  lkRows();
}
function lkAlso(name, on){
  const s = state.lk;
  s.also = s.also.filter(x => x !== name).concat(on ? [name] : []);
  lkScan();
}
function lkTab(k){ state.lk.tab = k; lkPaint(); }
function lkUnitHtml(u){
  const here = u.mod === state.lk.mod;
  return `<button class="lkunit" ${here ? '' : 'disabled'} onclick="lkOpen('${q1(esc(u.unit))}')" title="${esc(u.unit)}">
    <img loading="lazy" alt="" src="${iconUrl(u.mod, u.unit, 'card')}" onerror="this.style.visibility='hidden'">
    <span><b>${esc(u.name)}</b><small>${esc(u.model)}</small>${state.lk.also.length ? `<small class="lkmod">${esc(u.mod)}</small>` : ''}</span></button>`;
}
/* Only the rows under the search box, which is being typed in. */
function lkRows(){
  const s = state.lk, el = document.getElementById('lkRows');
  if(!el) return;
  const q = s.find.trim().toLowerCase();
  const hit = u => !q || [u.unit, u.name, u.model, u.own].some(v => (v || '').toLowerCase().includes(q));
  const all = s.r[s.tab].map(g => Array.isArray(g) ? g : [g]).filter(g => g.some(hit));
  el.innerHTML = all.slice(0, LK_SHOWN).map(g => `<div class="lkgroup">${g.map(lkUnitHtml).join('')}${
    s.tab === 'standins' ? `<span class="count">${tt('lookalike.wears', {model: esc(g[0].model), n: g[0].shared, own: esc(g[0].own)})}</span>` : ''}</div>`).join('')
    + (all.length > LK_SHOWN ? `<p class="count">${ttN('lookalike.more', all.length - LK_SHOWN)}</p>` : '')
    || `<div class="empty">${tt('packs.nothing_to_show')}</div>`;
}
function lkOpen(unit){ state.lk = null; openEditor(unit); }
