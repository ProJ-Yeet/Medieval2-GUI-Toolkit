/* ownarmies.js - a faction's starting armies, changed to units of its own

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system.

   The faction audit's "Starting armies" line opens it, and Add a faction does when
   the campaign already has armies for the new faction. The server
   (unittransfer/ownarmies.py) finds the regiments of units the faction does not own
   and names its own unit for each; every row can be changed or left as it is. */

async function oaOpen(slot, mod, campaign, quiet){
  let d;
  try{ d = await api.get(`/api/factions/armies?mod=${enc(mod)}&faction=${enc(slot)}&campaign=${enc(campaign || '')}`); }
  catch(e){ if(!quiet) toast('✗ ' + errText(e), 6000); return; }
  if(!d.count){ if(!quiet) toast(tt('ownarmies.none')); return; }
  state.oa = {mod, slot, d, to: Object.fromEntries(d.rows.map(r => [r.unit, r.to])), open: '', err: '', busy: false};
  overlay.classList.add('open');
  oaPaint();
}

const oaCount = () => state.oa.d.rows.reduce((n, r) => n + (state.oa.to[r.unit] ? r.n : 0), 0);

function oaPaint(){
  const o = state.oa, d = o.d, n = oaCount();
  const row = (r, i) => {
    const to = o.to[r.unit], own = d.own.filter(u => u.role === r.role);
    return `<tr><td>${esc(r.unit)}</td><td class="oanum">${r.n}</td>
      <td>${to ? `<b>${esc(to)}</b>` : `<span class="count">${tt(own.length ? 'ownarmies.stays' : 'ownarmies.none_of_its_own')}</span>`}</td>
      <td>${own.length ? `<button class="mini" aria-expanded="${o.open === r.unit}" onclick="oaPick(${i})">${tt('ownarmies.change')}</button>` : ''}
        ${to ? `<button class="mini" onclick="oaSet(${i},'')">${tt('ownarmies.leave')}</button>` : ''}</td></tr>
      ${o.open === r.unit ? `<tr><td colspan="4">${upkHtml('oaOwn', own, {current: to, mod: o.mod, onPick: t => oaSet(i, t)})}</td></tr>` : ''}`;
  };
  document.getElementById('modal').innerHTML = `<h2>${tt('ownarmies.title', {faction: esc(facLabel(o.slot))})}</h2>
    <div class="mbody"><p class="count">${tt('ownarmies.intro', {n: d.count, total: d.total, campaign: esc(d.campaign)})}</p>
      <table class="tbl oatable"><tr><th>${tt('ownarmies.col_now')}</th><th class="oanum">${tt('ownarmies.col_regiments')}</th>
        <th>${tt('ownarmies.col_becomes')}</th><th></th></tr>${d.rows.map(row).join('')}</table>
      ${o.err ? `<p class="w-bad">${esc(o.err)}</p>` : ''}</div>
    <div class="foot"><button onclick="closeModal()">${tt('packs.cancel')}</button>
      <button class="primary" onclick="oaWrite()" ${n && !o.busy ? '' : 'disabled'}>${ttN('ownarmies.write', n)}</button></div>`;
}
function oaPick(i){
  const o = state.oa, unit = o.d.rows[i].unit;
  o.open = o.open === unit ? '' : unit;
  oaPaint();
}
function oaSet(i, type){
  const o = state.oa;
  o.to[o.d.rows[i].unit] = type;
  o.open = '';
  oaPaint();
}

async function oaWrite(){
  const o = state.oa;
  if(o.busy) return;
  o.busy = true; o.err = ''; oaPaint();
  let r;
  try{ r = await api.post('/api/factions/armies/apply', {mod: o.mod, faction: o.slot, campaign: o.d.campaign,
    swaps: Object.fromEntries(Object.entries(o.to).filter(([, to]) => to))}); }
  catch(e){ r = {error: errText(e)}; }
  o.busy = false;
  if(r.error){ o.err = r.error; oaPaint(); return; }
  closeModal();
  toast(ttN('ownarmies.done', r.count), 6000);
  fauStale();
  fauLoad(true);
}
