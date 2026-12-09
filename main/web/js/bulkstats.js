/* =========================================================================
   The Unit Editor's bulk stats (2026-12-09, beside Unit Sheets' mass edit).

   The units ticked in the editor's grid: one or more numeric stats each set
   to, raised by, multiplied by or moved by a percent of a value, previewed
   unit by unit, then written straight into the unit files as one Log entry
   with Undo (bulkstats.py). The stats are Unit Sheets' columns, by the same
   names and rules.
   ========================================================================= */

let BS_STATS = null;           // the numeric stats, from the server, once

function bsState(){
  return state.bulkStats = state.bulkStats || {ops: [{stat: 'attack', op: 'add', value: '1'}], plan: null, err: '', busy: false};
}
function bsOpLabel(op){
  return {set: tt('bs.op_set'), add: tt('bs.op_add'), multiply: tt('bs.op_multiply'), percent: tt('bs.op_percent')}[op] || op;
}

async function bsOpen(){
  const types = [...state.selected];
  if(!types.length){ toast(tt('packs.select_at_least_one_unit')); return; }
  const b = bsState();
  b.plan = null; b.err = ''; b.busy = false;
  if(!BS_STATS){
    try{ BS_STATS = await api.post('/api/units/bulk_stats/stats', {}); }
    catch(e){ toast(errText(e)); return; }
  }
  overlay.classList.add('open');
  bsPaint();
}

function bsPaint(){
  const b = bsState(), n = state.selected.size;
  const stats = (BS_STATS && BS_STATS.stats) || [], ops = (BS_STATS && BS_STATS.ops) || [];
  const rows = b.ops.map((o, i) => `<div class="barrow">
      <select onchange="bsSet(${i},'stat',this.value)">${stats.map(s => `<option${s === o.stat ? ' selected' : ''}>${esc(s)}</option>`).join('')}</select>
      <select onchange="bsSet(${i},'op',this.value)">${ops.map(x => `<option value="${x}"${x === o.op ? ' selected' : ''}>${esc(bsOpLabel(x))}</option>`).join('')}</select>
      <input type="number" step="any" style="width:8em" value="${esc(o.value)}" oninput="bsSet(${i},'value',this.value,true)">
      <button class="mini" onclick="bsDrop(${i})" title="${ttA('bs.remove')}" ${b.ops.length > 1 ? '' : 'disabled'}>✕</button></div>`).join('');
  document.getElementById('modal').innerHTML = `<h2>${ttN('bs.title', n)}</h2>
    <div class="mbody"><p class="count">${tt('bs.intro')}</p>
      ${rows}
      <div class="barrow"><button onclick="bsAdd()">${tt('bs.add_change')}</button>
        <span class="grow"></span><button onclick="bsPreview()" ${b.busy ? 'disabled' : ''}>${tt('bs.preview')}</button></div>
      <div id="bsOut">${bsOutHtml()}</div></div>
    <div class="foot"><button onclick="closeModal()">${tt('packs.cancel')}</button>
      <button class="primary" id="bsWrite" onclick="bsWrite()" ${b.plan && b.plan.units && !b.busy ? '' : 'disabled'}>${
        ttN('bs.write', (b.plan && b.plan.units) || 0)}</button></div>`;
}

function bsOutHtml(){
  const b = bsState();
  if(b.err) return `<p class="w-bad">${esc(b.err)}</p>`;
  if(b.busy) return `<p class="count">${tt('bs.reading')}</p>`;
  const p = b.plan;
  if(!p) return '';
  const skipped = p.skipped || [];
  const note = skipped.length ? `<p class="w-warn">${ttN('bs.skipped', skipped.length,
      {list: esc(skipped.slice(0, 12).map(s => `${s.unit} (${s.stat})`).join(', ') + (skipped.length > 12 ? '…' : ''))})}</p>` : '';
  if(!(p.rows || []).length) return note + `<p class="count">${tt('bs.none')}</p>`;
  return note + `<table class="tbl"><tr><th>${tt('bs.col_unit')}</th><th>${tt('bs.col_stat')}</th><th>${tt('bs.col_change')}</th></tr>${
    p.rows.slice(0, 500).map(r => `<tr><td>${esc(r.unit)}</td><td><code>${esc(r.stat)}</code></td><td>${esc(String(r.before))} → <b>${esc(String(r.after))}</b></td></tr>`).join('')}</table>`;
}
// a change to the list invalidates the preview; only the preview and the
// Write button repaint, never the box being typed in
function bsStale(){
  const b = bsState();
  b.plan = null; b.err = '';
  const out = document.getElementById('bsOut'), w = document.getElementById('bsWrite');
  if(out) out.innerHTML = '';
  if(w){ w.disabled = true; w.textContent = ttN('bs.write', 0); }
}
function bsSet(i, key, value, typing){
  const o = bsState().ops[i];
  if(!o) return;
  o[key] = value;
  if(typing) return bsStale();
  bsStale(); bsPaint();
}
function bsAdd(){ bsState().ops.push({stat: 'attack', op: 'add', value: '1'}); bsStale(); bsPaint(); }
function bsDrop(i){ const b = bsState(); if(b.ops.length > 1) b.ops.splice(i, 1); bsStale(); bsPaint(); }

function bsBody(){
  return {mod: state.src, types: [...state.selected], ops: bsState().ops.map(o => ({stat: o.stat, op: o.op, value: o.value}))};
}
async function bsPreview(){
  const b = bsState();
  b.busy = true; b.err = ''; bsPaint();
  try{
    const r = await api.post('/api/units/bulk_stats/plan', bsBody());
    if(r.error) throw new Error(r.error);
    b.plan = r;
  }catch(e){ b.plan = null; b.err = errText(e); }
  b.busy = false; bsPaint();
}
async function bsWrite(){
  const b = bsState();
  if(!b.plan) return;
  b.busy = true; bsPaint();
  try{
    const r = await api.post('/api/units/bulk_stats/apply', Object.assign(bsBody(), {token: b.plan.plan_token}));
    if(r.error) throw new Error(r.error);
    const n = b.plan.units;
    b.plan = null; b.busy = false;
    closeModal(); clearSelection();
    toast(ttN('bs.written', n), 5200);
    state.destData = null; await loadSource();
  }catch(e){ b.busy = false; b.err = errText(e); bsPaint(); }
}
