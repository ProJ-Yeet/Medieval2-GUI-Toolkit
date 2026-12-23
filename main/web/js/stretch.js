/* stretch.js - battle settlements made wider (141)

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it.

   Opened from Home's mod card (a beta feature). The mod's own layouts and the
   base game's, ticked; how wide; whether the settings that go with it change
   too. The server builds them all before it touches the mod, so Stop leaves
   nothing behind; what it writes is one job in the Log, with one Undo. */
let SS = null;      // {mod, r, pick:Set(names), find, scale, settings, job, st, busy}

async function ssOpen(mod){
  // a job still running for this mod is shown again, not started over
  if(!(SS && SS.mod === mod && SS.job)) SS = {mod, r: null, pick: new Set(), find: '', scale: 1.6, settings: true, job: '', st: null};
  const modal = document.getElementById('modal');
  modal.className = 'modal wide';
  document.getElementById('overlay').classList.add('open');
  ssRender();
  if(!SS.r) await ssLoad();
}
async function ssLoad(){
  const mine = SS;
  let r;
  try{ r = await api.post('/api/stretch/plan', {mod: mine.mod}); }
  catch(e){ r = {error: '' + e}; }
  if(SS !== mine) return;
  SS.r = r;
  SS.pick = new Set([...SS.pick].filter(n => (r.rows || []).some(x => x.name === n && !x.scale)));
  ssRender();
}
const ssOn = () => !!SS && !!document.getElementById('ssBody');

// "north_european/settlements/large_town/north_european_large_town_a": the place, then the file
function ssRowHtml(x, i){
  const at = x.name.replace(/^settlements\//i, '').split('/'), leaf = at.pop();
  return `<label class="chk ssrow"><input type="checkbox" ${SS.pick.has(x.name) ? 'checked' : ''} ${x.scale || SS.job ? 'disabled' : ''}
      onchange="ssPick(${i},this.checked)"> <span>${esc(leaf)}</span> <span class="count">${esc(at.join(' / '))}</span>
    <span class="count">${homeSize(x.bytes)}</span>
    ${x.scale ? `<span class="pill">${tt('stretch.already', {scale: x.scale})}</span>` : ''}</label>`;
}
function ssShown(){
  const q = SS.find.trim().toLowerCase();
  return (SS.r.rows || []).map((x, i) => [x, i]).filter(([x]) => !q || x.name.toLowerCase().includes(q));
}
function ssListHtml(){
  const rows = ssShown(), part = (from, head) => {
    const mine = rows.filter(([x]) => x.from === from);
    return mine.length ? `<h3>${head}</h3>${mine.map(([x, i]) => ssRowHtml(x, i)).join('')}` : '';
  };
  return part('mod', tt('stretch.from_mod')) + part('game', tt('stretch.from_game'))
    || `<div class="count">${tt('stretch.none')}</div>`;
}
function ssFootHtml(){
  if(SS.job) return `<span class="count" style="flex:1" id="ssProg">${ssProgText()}</span>
      <button onclick="ssStop()" ${SS.st && SS.st.writing ? 'disabled' : ''}>${tt('stretch.stop')}</button>`;
  const picked = (SS.r && SS.r.rows || []).filter(x => SS.pick.has(x.name));
  return `<span class="count" style="flex:1">${picked.length ? ttN('stretch.picked', picked.length,
        {size: homeSize(picked.reduce((a, x) => a + x.bytes, 0))}) : ''}</span>
      <button onclick="closeModal()">${tt('common.close')}</button>
      <button class="primary" ${picked.length ? '' : 'disabled'} onclick="ssStart()">${tt('stretch.write')}</button>`;
}
function ssProgText(){
  const s = SS.st;
  return !s ? tt('stretch.starting') : s.writing ? tt('stretch.writing') : tt('stretch.progress', {built: s.built, total: s.total});
}
function ssDoneHtml(){
  const d = SS.last;
  if(!d) return '';
  const names = list => list.map(x => `<li>${x}</li>`).join('');
  return `<div class="${d.error ? 'w-bad' : 'w-good'}">${esc(d.error || d.summary)}</div>
    ${(d.failed || []).length ? `<div class="w-warn">${tt('stretch.failed')}</div><ul class="count">${names(d.failed.map(x => `${esc(x.name)}: ${esc(x.why)}`))}</ul>` : ''}
    ${(d.full || []).length ? `<div class="w-warn">${tt('stretch.full')}</div><ul class="count">${names(d.full.map(esc))}</ul>` : ''}
    ${(d.warnings || []).length ? `<ul class="count">${names(d.warnings.map(esc))}</ul>` : ''}`;
}
function ssRender(){
  if(!SS) return;
  const r = SS.r, dis = SS.job ? 'disabled' : '';
  const body = !r ? `<div class="count">${tt('stretch.reading')}</div>`
    : r.error ? `<div class="w-bad">${esc(r.error)}</div>`
    : `${ssDoneHtml()}
      <div class="count">${tt('stretch.intro')}</div>
      <div class="w-warn">${tt('stretch.untried')}</div>
      <div class="barrow" style="margin:8px 0">
        <label style="display:inline-flex;align-items:center;gap:6px" title="${ttA('stretch.scale_title')}">${tt('stretch.scale')} <input type="range" min="${r.low}" max="${r.high}" step="0.05"
          value="${SS.scale}" ${dis} oninput="SS.scale=+this.value;document.getElementById('ssScale').textContent=this.value">
          <b id="ssScale">${SS.scale}</b></label>
        <label class="chk" title="${ttA('stretch.settings_title')}"><input type="checkbox" ${SS.settings ? 'checked' : ''} ${dis}
          onchange="SS.settings=this.checked"> ${tt('stretch.settings')}</label></div>
      <div class="barrow"><input type="search" placeholder="${ttA('stretch.find')}" value="${esc(SS.find)}" ${dis}
          oninput="SS.find=this.value;document.getElementById('ssList').innerHTML=ssListHtml()">
        <button onclick="ssAll(true)" ${dis}>${tt('stretch.all')}</button>
        <button onclick="ssAll(false)" ${dis}>${tt('stretch.clear')}</button></div>
      <div id="ssList" class="pdlist">${ssListHtml()}</div>`;
  document.getElementById('modal').innerHTML = `<h2>${tt('stretch.title', {mod: esc(SS.mod)})}</h2>
    <div class="mbody" id="ssBody">${body}</div><div class="foot" id="ssFoot">${ssFootHtml()}</div>`;
}
function ssPick(i, on){
  const n = SS.r.rows[i].name;
  if(on) SS.pick.add(n); else SS.pick.delete(n);
  document.getElementById('ssFoot').innerHTML = ssFootHtml();
}
// the rows the search shows, ticked or cleared
function ssAll(on){
  for(const [x] of ssShown()) if(!x.scale){ if(on) SS.pick.add(x.name); else SS.pick.delete(x.name); }
  document.getElementById('ssList').innerHTML = ssListHtml();
  document.getElementById('ssFoot').innerHTML = ssFootHtml();
}

async function ssStart(){
  const names = [...SS.pick], mine = SS;
  if(!confirm(ttN('stretch.confirm', names.length, {mod: SS.mod, scale: SS.scale}))) return;
  let r;
  try{ r = await api.post('/api/stretch/start', {mod: SS.mod, names, scale: SS.scale, settings: SS.settings}); }
  catch(e){ r = {error: errText(e)}; }
  if(r.error){ toast(r.error, 7000); return; }
  Object.assign(mine, {job: r.job, st: null, last: null});
  if(SS === mine && ssOn()) ssRender();
  for(;;){
    await new Promise(res => setTimeout(res, 1000));
    try{ r = await api.post('/api/stretch/status', {job: mine.job}); }
    catch(e){ r = {done: true, error: errText(e)}; }
    if(r.done) break;
    mine.st = r;
    const p = SS === mine && document.getElementById('ssProg');
    if(p) document.getElementById('ssFoot').innerHTML = ssFootHtml();
  }
  mine.job = ''; mine.st = null;
  mine.last = r.stopped ? null : r;
  if(r.ok){ mine.pick = new Set(); activity(tt('stretch.activity'), r.summary); }
  toast(r.stopped ? tt('stretch.stopped') : r.error || r.summary, 6000);
  if(SS === mine){ const on = ssOn(); mine.r = null; if(on){ ssRender(); await ssLoad(); } }
}
async function ssStop(){
  if(!SS || !SS.job) return;
  try{ await api.post('/api/stretch/stop', {job: SS.job}); }catch(e){ toast(errText(e), 5000); }
}
