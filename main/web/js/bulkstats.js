/* =========================================================================
   The Unit Editor's bulk stats (2026-12-09, beside Unit Sheets' mass edit).

   The units ticked in the editor's grid: one or more changes made to each -
   a numeric stat set to, raised by, multiplied by or moved by a percent of a
   value, an attribute added or removed, discipline, training or a formation
   word set - previewed unit by unit, then written straight into the unit
   files as one Log entry with Undo (bulkstats.py). The stats are Unit
   Sheets' columns, by the same names and rules.
   ========================================================================= */

let BS_STATS = null;           // what can be changed and its known values, for this mod

function bsState(){
  return state.bulkStats = state.bulkStats || {ops: [{stat: 'attack', op: 'add', value: '1'}], plan: null, err: '', busy: false};
}
// 'list' (add or remove a value), 'word' (set to a value) or 'number'
function bsKind(stat){
  const s = BS_STATS || {};
  return (s.lists || {})[stat] ? 'list' : (s.words || {})[stat] ? 'word' : 'number';
}
function bsOpLabel(op, kind){
  if(kind === 'list' && op === 'add') return tt('bs.op_add_value');
  return {set: tt('bs.op_set'), add: tt('bs.op_add'), multiply: tt('bs.op_multiply'), percent: tt('bs.op_percent'),
    remove: tt('bs.op_remove_value')}[op] || op;
}
// the operation and value a stat starts with
function bsDefaults(stat){
  const kind = bsKind(stat);
  if(kind === 'list') return {stat, op: 'add', value: BS_STATS.lists[stat][0] || ''};
  if(kind === 'word') return {stat, op: 'set', value: BS_STATS.words[stat][0] || ''};
  return {stat, op: 'add', value: '1'};
}
function bsValueHtml(o, i){
  const kind = bsKind(o.stat);
  if(kind === 'number') return `<input type="number" step="any" style="width:8em" value="${esc(o.value)}" oninput="bsSet(${i},'value',this.value,true)">`;
  const values = (kind === 'list' ? BS_STATS.lists : BS_STATS.words)[o.stat];
  return `<select onchange="bsSet(${i},'value',this.value)">${values.map(v =>
    `<option value="${esc(v)}"${v === o.value ? ' selected' : ''}>${esc(v || tt('common.none'))}</option>`).join('')}</select>`;
}

async function bsOpen(){
  const types = [...state.selected];
  if(!types.length){ toast(tt('packs.select_at_least_one_unit')); return; }
  const b = bsState();
  b.plan = null; b.err = ''; b.busy = false;
  try{ BS_STATS = await api.post('/api/units/bulk_stats/stats', {mod: state.src}); }
  catch(e){ toast(errText(e)); return; }
  overlay.classList.add('open');
  bsPaint();
}

function bsPaint(){
  const b = bsState(), n = state.selected.size;
  const stats = (BS_STATS && BS_STATS.stats) || [];
  const opsFor = kind => kind === 'list' ? BS_STATS.list_ops : kind === 'word' ? ['set'] : BS_STATS.ops;
  const rows = b.ops.map((o, i) => `<div class="barrow">
      <select onchange="bsSet(${i},'stat',this.value)">${stats.map(s => `<option${s === o.stat ? ' selected' : ''}>${esc(s)}</option>`).join('')}</select>
      <select onchange="bsSet(${i},'op',this.value)">${opsFor(bsKind(o.stat)).map(x => `<option value="${x}"${x === o.op ? ' selected' : ''}>${esc(bsOpLabel(x, bsKind(o.stat)))}</option>`).join('')}</select>
      ${bsValueHtml(o, i)}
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
      {list: esc(skipped.slice(0, 12).map(s => `${s.unit} (${s.stat}: ${s.reason})`).join(', ') + (skipped.length > 12 ? '…' : ''))})}</p>` : '';
  if(!(p.rows || []).length) return note + `<p class="count">${tt('bs.none')}</p>`;
  return note + `<table class="tbl"><tr><th>${tt('bs.col_unit')}</th><th>${tt('bs.col_stat')}</th><th>${tt('bs.col_change')}</th></tr>${
    p.rows.slice(0, 500).map(r => `<tr><td>${esc(r.unit)}</td><td><code>${esc(r.stat)}</code></td><td>${esc(bsShow(r.before))} → <b>${esc(bsShow(r.after))}</b></td></tr>`).join('')}</table>`;
}
// a list as the unit file writes it, and nothing as a word
function bsShow(v){
  if(Array.isArray(v)) return v.join(', ') || 'no';
  return v === null || v === '' ? tt('common.none') : String(v);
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
  if(key === 'stat') Object.assign(o, bsDefaults(value));
  if(typing) return bsStale();
  bsStale(); bsPaint();
}
function bsAdd(){ bsState().ops.push(bsDefaults('attack')); bsStale(); bsPaint(); }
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
