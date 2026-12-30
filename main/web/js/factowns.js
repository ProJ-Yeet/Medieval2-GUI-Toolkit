/* factowns.js - the settlements a faction fights in on the battle map

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it.

   Opened from the Factions screen. A row per faction: its culture, whose
   towns and castles it fights in now, and a list of the sets this mod has to
   give it instead. What a choice would do is worked out by the server
   (settlefaction.py) and shown under the row before anything is written. */
let FT = null;      // {mod, r, want: {faction: 'culture|faction'}, looks: wall textures and map models too, plan, find, busy}

async function ftOpen(){
  const mod = state.src;
  FT = {mod, r: null, want: {}, looks: true, plan: null, find: '', busy: false};
  const modal = document.getElementById('modal');
  modal.className = 'modal wide';
  document.getElementById('overlay').classList.add('open');
  ftRender();
  await ftLoad();
}
async function ftLoad(){
  const mine = FT;
  let r;
  try{ r = await api.post('/api/battle_settlements/view', {mod: mine.mod}); }
  catch(e){ r = {error: errText(e)}; }
  if(FT !== mine) return;
  mine.r = r;
  ftRender();
}
const ftCulture = c => c.replace(/_/g, ' ');
// a set by name: one culture's shared towns, or those made for a faction
const ftSetName = (culture, faction) => faction ? tt('factowns.set_of', {faction: facLabel(faction), culture: ftCulture(culture)})
  : tt('factowns.set_shared', {culture: ftCulture(culture)});
// whose towns a faction has now: its own files, its culture's, or another faction's
function ftNowHtml(f){
  const from = f.towns.filter(t => t.world).map(t => t.from), other = [...new Set(from.filter(x => x !== 'any' && x !== f.faction))];
  const text = !from.length ? tt('factowns.now_none')
    : f.own ? tt('factowns.now_own', {n: f.own, of: from.length})
    : other.length ? tt('factowns.now_other', {factions: other.map(x => facLabel(x)).join(', ')})
    : tt('factowns.now_shared', {culture: ftCulture(f.asked)});
  const list = f.towns.map(t => `${ftCulture(t.kind)}: ${t.world || '-'}`).join('\n');
  return `<span title="${esc(list)}">${esc(text)}</span>`;
}
function ftRowHtml(f){
  const sets = FT.r.sets.filter(s => s.faction !== f.faction), want = FT.want[f.faction] || '';
  const opt = s => { const v = s.culture + '|' + s.faction;
    return `<option value="${esc(v)}"${v === want ? ' selected' : ''}>${esc(ftSetName(s.culture, s.faction))}</option>`; };
  const p = FT.plan && (FT.plan.rows || []).find(x => x.faction === f.faction);
  return `<tr><td><b>${esc(facLabel(f.faction))}</b></td><td>${esc(ftCulture(f.culture))}</td><td>${ftNowHtml(f)}</td>
    <td><select aria-label="${ttA('factowns.give')}" ${FT.busy ? 'disabled' : ''} onchange="ftWant('${q1(esc(f.faction))}',this.value)">
      <option value="">${tt('factowns.keep')}</option>${sets.filter(s => !s.faction).map(opt).join('')}${sets.filter(s => s.faction).map(opt).join('')}</select>
      ${p ? `<div class="count">${p.given.length ? tt('factowns.gets', {kinds: p.given.map(ftCulture).join(', ')}) : tt('factowns.gets_none')}${
        p.missing.length ? ` ${tt('factowns.missing', {kinds: p.missing.map(ftCulture).join(', ')})}` : ''}${
        p.walls || p.map ? ` ${tt('factowns.gets_looks', {walls: p.walls, map: p.map})}` : ''}</div>` : ''}</td></tr>`;
}
function ftRowsHtml(){
  const q = FT.find.trim().toLowerCase();
  const rows = FT.r.factions.filter(f => !q || (f.faction + ' ' + facLabel(f.faction) + ' ' + ftCulture(f.culture)).toLowerCase().includes(q));
  return rows.map(ftRowHtml).join('') || `<tr><td colspan="4" class="count">${tt('factions.no_faction_matches')}</td></tr>`;
}
const ftSome = p => !!((p.files || []).length || p.looks || p.dropped);
function ftPlanHtml(){
  const p = FT.plan;
  if(!p) return '';
  if(p.error) return `<div class="w-bad">${esc(p.error)}</div>`;
  return `${p.files.length ? `<div class="count">${ttN('factowns.files', p.files.length)}</div>` : ''}
    ${p.looks ? `<div class="count">${ttN('factowns.looks_files', p.looks)}</div>` : ''}
    ${p.dropped ? `<div class="count">${ttN('factowns.looks_dropped', p.dropped)}</div>` : ''}
    ${ftSome(p) ? '' : `<div class="count">${tt('factowns.nothing')}</div>`}
    ${p.kept.length ? `<div class="count">${tt('factowns.kept', {factions: esc(p.kept.map(x => facLabel(x)).join(', '))})}</div>` : ''}
    ${p.warnings.map(w => `<div class="w-warn">${esc(w)}</div>`).join('')}`;
}
function ftFootHtml(){
  const can = FT.plan && ftSome(FT.plan) && !FT.busy;
  return `<div id="ftPlan" style="flex:1">${ftPlanHtml()}</div><button onclick="closeModal()">${tt('common.close')}</button>
    <button class="primary" ${can ? '' : 'disabled'} onclick="ftWrite()">${tt('factowns.write')}</button>`;
}
function ftRender(){
  const r = FT.r;
  const body = !r ? `<div class="count">${tt('factowns.reading')}</div>`
    : r.error ? `<div class="w-bad">${esc(r.error)}</div>`
    : `<p class="count">${tt('factowns.intro')}</p><p class="count">${tt('factowns.builder')}</p>
      <p><label class="chk" title="${ttA('factowns.looks_title')}"><input type="checkbox" ${FT.looks ? 'checked' : ''} onchange="FT.looks=this.checked;ftReplan()"> ${tt('factowns.looks')}</label></p>
      <input type="search" style="width:min(320px,100%)" placeholder="${ttA('factowns.find')}" value="${esc(FT.find)}"
        oninput="FT.find=this.value;document.getElementById('ftRows').innerHTML=ftRowsHtml()">
      <table class="nutab fttab"><thead><tr><th>${tt('factowns.faction')}</th><th>${tt('factowns.culture')}</th><th>${tt('factowns.now')}</th>
        <th>${tt('factowns.give')}</th></tr></thead><tbody id="ftRows">${ftRowsHtml()}</tbody></table>`;
  document.getElementById('modal').innerHTML = `<h2>${tt('factowns.title', {mod: esc(FT.mod)})}</h2>
    <div class="mbody" id="ftBody">${body}</div><div class="foot" id="ftFoot">${ftFootHtml()}</div>`;
}
function ftPaint(){
  if(!document.getElementById('ftRows')) return;
  document.getElementById('ftRows').innerHTML = ftRowsHtml();
  document.getElementById('ftFoot').innerHTML = ftFootHtml();
}
const ftBody = () => ({mod: FT.mod, looks: FT.looks, changes: Object.fromEntries(Object.entries(FT.want).map(([f, v]) => {
  const [culture, faction] = v.split('|'); return [f, {culture, faction}]; }))});
async function ftWant(faction, value){
  const mine = FT;
  if(value) mine.want[faction] = value; else delete mine.want[faction];
  await ftReplan();
}
async function ftReplan(){
  const mine = FT;
  mine.plan = null;
  const turn = mine.turn = (mine.turn || 0) + 1;
  if(!Object.keys(mine.want).length){ ftPaint(); return; }
  document.getElementById('ftFoot').innerHTML = ftFootHtml();
  let p;
  try{ p = await api.post('/api/battle_settlements/plan', ftBody()); }
  catch(e){ p = {error: errText(e)}; }
  if(FT !== mine || mine.turn !== turn) return;      // another choice since
  mine.plan = p;
  ftPaint();
}
async function ftWrite(){
  const mine = FT;
  mine.busy = true; ftPaint();
  let r;
  try{ r = await api.post('/api/battle_settlements/apply', ftBody()); }
  catch(e){ r = {error: errText(e)}; }
  mine.busy = false;
  if(r.error){ if(FT === mine) ftPaint(); toast('✗ ' + r.error, 8000); return; }
  activity(tt('factowns.title', {mod: mine.mod}), r.summary);
  toast(tt('factowns.done'), 6000);
  if(FT !== mine) return;
  mine.want = {}; mine.plan = null;
  await ftLoad();
}
