/* sheettags.js - Phase 137: stats from tags, a tab of Unit Sheets

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* Tag units with what they are, give each tag a worth, and see every number the
   tables would give beside the one the unit has (unittransfer/sheet_tags.py).
   Staging puts them in the sheet's own drafts: the sheet reviews and writes. */
const TG_PAGE = 60;
let TG = null;
const TG_ONLY = {all: 'sheettags.only_all', untagged: 'sheettags.only_untagged', tagged: 'sheettags.only_tagged', differs: 'sheettags.only_differs'};
const TG_SORT = {off: 'sheettags.sort_off', name: 'sheettags.sort_name'};

async function sheetTagsOpen(){
  const u = USHEET;
  if(!u) return;
  await unitSheetsFlush();
  TG = {mod: u.mod, find: '', sort: 'off', only: 'all', at: 0, ticked: new Set(), prices: true, group: '', value: '', table: '', d: null, busy: false, err: ''};
  usHost().innerHTML = `<div class="count">${tt('sheets.loading')}</div>`;
  await tgSend('load');
}
async function sheetTagsClose(){ TG = null; await unitSheetsRequest('load'); }

async function tgSend(action, body){
  const t = TG;
  if(!t || t.busy) return;
  t.busy = true;
  let r;
  try{ r = await unitSheetsPost('/api/unit_sheets/tags_' + action, Object.assign({mod: t.mod, revision: t.d && t.d.revision, prices: t.prices}, body)); t.err = ''; }
  catch(e){ t.err = errText(e); }
  t.busy = false;
  if(TG !== t) return;
  if(r){ t.d = r; if(!t.group) t.group = r.groups[0][0]; if(!t.table) t.table = r.groups[0][0]; }
  tgPaint();
  return r;
}

const tgStat = s => unitSheetsColumnLabel(s);
function tgPaint(){
  const t = TG, d = t.d;
  if(!d){ usHost().innerHTML = `<div class="w-bad">${esc(t.err)}</div>`; return; }
  const btn = (id, title, go, cls) => `<button class="mini ${cls || ''}" onclick="${go}" title="${ttA(title)}">${tt(id)}</button>`;
  const values = (d.groups.find(g => g[0] === t.group) || ['', []])[1];
  usHost().innerHTML = `<div class="unit-sheets"><h3>${tt('sheettags.title')} · ${esc(t.mod)}</h3>
    <p class="count">${tt('sheettags.intro')}</p>
    <div class="barrow"><button class="mini" onclick="sheetTagsClose()">← ${tt('sheets.title')}</button>
      ${btn('sheettags.guess', 'sheettags.guess_title', 'tgGuess()')}${btn('sheettags.fit', 'sheettags.fit_title', 'tgFit()')}
      <label class="chk"><input type="checkbox" ${t.prices ? 'checked' : ''} onchange="TG.prices=this.checked;tgSend('load')"> ${tt('sheettags.prices')}</label></div>
    ${t.err ? `<div class="w-bad">${esc(t.err)}</div>` : ''}
    <details ${Object.keys(d.base).length ? 'open' : ''}><summary>${tt('sheettags.tables')}</summary>${tgTableHtml()}</details>
    <div class="barrow"><input type="search" value="${esc(t.find)}" placeholder="${ttA('sheettags.find')}" oninput="TG.find=this.value;TG.at=0;tgRows()">
      <select onchange="TG.only=this.value;TG.at=0;tgRows()">${Object.keys(TG_ONLY).map(k => `<option value="${k}" ${t.only === k ? 'selected' : ''}>${tt(TG_ONLY[k])}</option>`).join('')}</select>
      <select onchange="TG.sort=this.value;TG.at=0;tgRows()">${Object.keys(TG_SORT).map(k => `<option value="${k}" ${t.sort === k ? 'selected' : ''}>${tt(TG_SORT[k])}</option>`).join('')}</select></div>
    <div class="barrow"><span id="tgCount"></span>
      <button class="mini" onclick="tgTickAll()">${tt('sheets.select_matches')}</button><button class="mini" onclick="TG.ticked.clear();tgRows()">${tt('sheets.select_none')}</button>
      <span class="count">${tt('sheettags.tag_as')}</span>
      <select onchange="TG.group=this.value;TG.value='';tgPaint()">${d.groups.map(g => `<option ${g[0] === t.group ? 'selected' : ''}>${esc(g[0])}</option>`).join('')}</select>
      <input list="tgValues" value="${esc(t.value)}" placeholder="${ttA('sheettags.value')}" onchange="TG.value=this.value"><datalist id="tgValues">${values.map(v => `<option value="${esc(v)}">`).join('')}</datalist>
      <button class="mini primary" onclick="tgTag(TG.value)">${tt('sheettags.set')}</button><button class="mini" onclick="tgTag('')">${tt('sheettags.clear')}</button>
      <button class="mini" onclick="tgGroupNew()">${tt('sheettags.group_new')}</button></div>
    <div class="us-grid" style="max-height:52vh;overflow:auto" id="tgRows"></div>
    <div class="foot">${btn('sheettags.first', 'sheettags.first_title', "tgStage('first')")}<span style="flex:1"></span>${btn('sheettags.stage', 'sheettags.stage_title', "tgStage('stage')", 'primary')}</div></div>`;
  tgRows();
}

/* One table at a time: the base man, a group of tags, or a fact. */
function tgTableHtml(){
  const t = TG, d = t.d, all = ['', ...d.groups.map(g => g[0]), ...d.facts];
  if(!Object.keys(d.base).length) return `<p class="count">${tt('sheettags.no_tables')}</p>`;
  const have = d.tables[t.table] || {}, group = d.groups.find(g => g[0] === t.table);
  const rows = t.table ? [...new Set([...(group ? group[1] : []), ...Object.keys(have)])] : [''];
  return `<div class="hxtabs">${all.map(g => `<button class="${t.table === g ? 'on' : ''}" onclick="TG.table='${q1(esc(g))}';tgPaint()">${g ? esc(g) : tt('sheettags.base')}</button>`).join('')}</div>
    <table class="tgtable"><thead><tr><th></th>${d.stats.map(s => `<th>${esc(tgStat(s))}</th>`).join('')}</tr></thead><tbody>${rows.map(v => `<tr><td>${v ? esc(v) : tt('sheettags.base')}</td>${d.stats.map(s =>
      `<td><input type="number" value="${(t.table ? (have[v] || {})[s] : d.base[s]) || 0}" onchange="tgTable('${q1(esc(v))}','${s}',this.value)"></td>`).join('')}</tr>`).join('')}</tbody></table>`;
}
function tgTable(value, stat, number){ return tgSend('table', {group: TG.table, value, stat, number}); }

function tgShown(){
  const t = TG, q = t.find.trim().toLowerCase();
  const differs = r => Object.keys(r.want).some(s => r.now[s] !== null && +r.now[s] !== r.want[s]);
  const rows = t.d.rows.filter(r => (!q || r.id.toLowerCase().includes(q) || Object.values(r.tags).some(v => v[0].toLowerCase().includes(q)))
    && (t.only === 'all' || (t.only === 'differs' ? differs(r) : (Object.keys(r.tags).length > 0) === (t.only === 'tagged'))));
  return rows.sort((a, b) => (t.sort === 'off' ? b.off - a.off : 0) || a.id.localeCompare(b.id));
}
/* The rows alone, so the search box above keeps its place. */
function tgRows(){
  const t = TG, d = t.d, all = tgShown(), rows = all.slice(t.at, t.at + TG_PAGE), cols = [...d.stats, ...(t.prices ? d.prices : [])];
  document.getElementById('tgCount').textContent = tt('sheets.rows_count', {matches: all.length, selected: t.ticked.size});
  const cell = (r, s) => {
    const now = r.now[s], want = r.want[s];
    if(want === undefined || now === null || +now === want) return `<td>${now === null || now === undefined ? '' : esc(now)}</td>`;
    const why = (r.why[s] || []).map(p => `${p[0] || tt('sheettags.base')} ${p[1] > 0 ? '+' : ''}${p[1]}`).join('\n') || tt('sheettags.by_scale');
    return `<td class="${want > +now ? 'tgup' : 'tgdown'}" title="${esc(why)}">${esc(now)} → <b>${want}</b></td>`;
  };
  document.getElementById('tgRows').innerHTML = `<table><thead><tr><th>✓</th><th>${tt('sheettags.unit')}</th>${d.groups.map(g => `<th>${esc(g[0])}</th>`).join('')}${cols.map(s => `<th>${esc(tgStat(s))}</th>`).join('')}</tr></thead><tbody>${rows.map(r =>
    `<tr class="${r.changed ? 'us-changed' : ''}"><td><input type="checkbox" ${t.ticked.has(r.id) ? 'checked' : ''} onchange="tgTick('${q1(esc(r.id))}',this.checked)"></td>
      <td title="${esc(d.facts.map(f => `${f}: ${r.facts[f]}`).join('\n'))}">${esc(r.id)}</td>
      ${d.groups.map(g => { const v = r.tags[g[0]]; return v ? `<td class="${v[1] ? 'tgguess' : ''}" ${v[1] ? `title="${ttA('sheettags.guess_from', {from: v[1]})}"` : ''}>${esc(v[0])}</td>` : '<td></td>'; }).join('')}
      ${cols.map(s => cell(r, s)).join('')}</tr>`).join('')}</tbody></table>
    ${all.length > TG_PAGE ? `<div class="barrow"><button onclick="TG.at-=TG_PAGE;tgRows()" ${t.at ? '' : 'disabled'}>◀</button><span>${t.at + 1}-${Math.min(t.at + TG_PAGE, all.length)}</span><button onclick="TG.at+=TG_PAGE;tgRows()" ${t.at + TG_PAGE < all.length ? '' : 'disabled'}>▶</button></div>` : ''}`;
}
function tgTick(id, on){
  if(on) TG.ticked.add(id); else TG.ticked.delete(id);
  document.getElementById('tgCount').textContent = tt('sheets.rows_count', {matches: tgShown().length, selected: TG.ticked.size});
}
function tgTickAll(){ tgShown().forEach(r => TG.ticked.add(r.id)); tgRows(); }
function tgTag(value){
  const t = TG;
  if(!t.ticked.size) return toast(tt('sheettags.tick_first'));
  t.value = value;
  return tgSend('set', {ids: [...t.ticked], group: t.group, value});
}
async function tgGroupNew(){
  const name = (prompt(tt('sheettags.group_ask')) || '').trim();
  if(!name) return;
  if(await tgSend('group', {group: name})){ TG.group = name; TG.value = ''; tgPaint(); }
}
async function tgGuess(){
  toast(tt('sheettags.guessing'), 30000);
  const r = await tgSend('guess');
  if(r) toast(ttN('sheettags.guessed', r.guessed), 6000);
}
async function tgFit(){
  if(Object.keys(TG.d.base).length && !confirm(tt('sheettags.fit_again'))) return;
  if(await tgSend('fit')) toast(tt('sheettags.fitted'), 6000);
}
async function tgStage(action){
  const t = TG;
  if(!t.ticked.size) return toast(tt('sheettags.tick_first'));
  const r = await tgSend(action, {ids: [...t.ticked]});
  if(r) toast(ttN('sheettags.staged', r.staged.units), 7000);
}
