/* =========================================================================
   The Animations tab of the Models editor (2026-12-09, on the user's word:
   "turn our animation editor into a new submenu inside models editor").

   A mod's skeletons, most model entries first. Picking one docks the model
   viewer on the entry that most units wear among those it plays, with its
   Animations panel on that skeleton (v3anim.js): the same panel the viewer
   shows everywhere else, so editing, scaling, .ms3d loading and kits are one
   piece of code in both places. The viewer's own panel stays as it was.
   ========================================================================= */

const AT_HOST = 'atV3';
let atPrevNode = null;          // the docked viewer's column, kept across repaints

function atState(){
  return state.animTab = state.animTab || {mod: '', list: null, err: '', find: '', skel: '', entry: '', want: ''};
}

/* The skeleton v3AnimInit opens the panel on, once, for this tab's viewer. */
function atWant(){
  const a = atState(), w = a.want;
  a.want = '';
  return w;
}

function renderAnimTab(){
  const a = atState();
  if(a.mod !== state.src){
    Object.assign(a, {mod: state.src, list: null, err: '', skel: '', entry: '', want: ''});
    // the viewer still shows the last mod's model: let it go with the mod
    if(v3 && v3.host === AT_HOST) v3Unmount();
    atLoad();
  }
  if(!atPrevNode){
    atPrevNode = document.createElement('aside');
    atPrevNode.className = 'bmprev';
    atPrevNode.innerHTML = `<div class="edprevbody" id="${AT_HOST}"></div>`;
  }
  if(atPrevNode.parentNode) atPrevNode.parentNode.removeChild(atPrevNode);
  count.textContent = a.list ? ttN('animtab.n_skeletons', (a.list.skeletons || []).length) : '';
  main.innerHTML = bmdbTabsHtml('') + `<div class="bmsplit" id="atSplit">
    <div class="bmmain">
      <div class="dbhead"><h2>${tt('animtab.title')}</h2>${atModSelHtml()}
        ${betaOn() ? `<button class="primary" onclick="akOpenEditor()" title="${ttA('ak.open_title')}">${tt('ak.open')}</button>
        <button onclick="akOpenEditor('swap')" title="${ttA('ak.tab_swap_title')}">${tt('ak.open_swap')}</button>` : ''}</div>
      ${atModNote()}
      <div class="count">${tt('animtab.intro')}</div>
      <input type="search" class="atfind" value="${esc(a.find)}" placeholder="${ttA('animtab.find')}"
        oninput="atFind(this.value)">
      <div class="atlist" id="atList">${atListHtml()}</div>
    </div></div>`;
  const split = document.getElementById('atSplit');
  split.appendChild(atPrevNode);
  splitInstall(split, atPrevNode, 'animtab_prev_px', avail => Math.round(avail * 0.65));
  const host = document.getElementById(AT_HOST);
  if(!a.entry){
    if(!(v3 && v3.host === AT_HOST)) host.innerHTML = `<div class="empty">${tt('animtab.pick')}</div>`;
  }else if(!(v3 && v3.host === AT_HOST && v3.entry === a.entry && v3.mod === a.mod)){
    v3Mount(AT_HOST, a.mod, a.entry);
  }
}

/* 2026-12-10, a user: the tab showed only the From mod, so the base game's
   animations looked gone. The mod is picked here too, the base game with it;
   a pick is the From picker's, so the rest of the app follows. */
function atModSelHtml(){
  const opt = m => `<option value="${esc(m.name)}" ${m.name === state.src ? 'selected' : ''}>${
    esc(modLabel(m))}</option>`;
  return `<select class="atmod" onchange="atMod(this.value)">${(state.mods || []).map(opt).join('')}</select>`;
}
function atModNote(){
  const m = (state.mods || []).find(x => x.name === state.src);
  if(!m || !m.base) return '';
  // locked: where the switch is, since the hint speaks of a box ticked
  return m.pack ? `<div class="count"><b>${tt('app.settings')} › ${tt('settings.base_edit_opt_in')}</b>: ${tt('settings.base_edit_hint')}</div>`
    : `<div class="count">${tt('home.base_game_editable_note')}</div>`;
}
function atMod(v){
  if(v === state.src) return;
  srcSel.value = v;
  srcSel.onchange({target: srcSel});
}

async function atLoad(){
  const a = atState(), mod = a.mod;
  try{
    const r = await api.get('/api/bmdb/skeletons?mod=' + enc(mod));
    if(a.mod !== mod) return;
    if(r.error) throw new Error(r.error);
    a.list = r; a.err = '';
  }catch(e){
    if(a.mod !== mod) return;
    a.list = null; a.err = errText(e);
  }
  if(state.mode === 'animtab'){
    count.textContent = a.list ? ttN('animtab.n_skeletons', (a.list.skeletons || []).length) : '';
    atListPaint();
  }
}

function atListHtml(){
  const a = atState();
  if(a.err) return `<div class="w-bad">${esc(a.err)}</div>`;
  if(!a.list) return `<div class="empty">${tt('animtab.reading')}</div>`;
  const q = (a.find || '').trim().toLowerCase();
  const rows = (a.list.skeletons || []).filter(s => !q || s.name.toLowerCase().includes(q));
  if(!rows.length) return `<div class="empty">${tt('animtab.none_match', {find: esc(a.find)})}</div>`;
  return rows.map(s => `<button class="atrow${s.name.toLowerCase() === (a.skel || '').toLowerCase() ? ' on' : ''}"
      onclick="atPick(this.dataset.skel)" data-skel="${esc(s.name)}">
      <span class="atname">${esc(s.name)}</span>
      <span class="count">${ttN('animtab.n_entries', s.entries)}</span></button>`).join('');
}
function atListPaint(){
  const el = document.getElementById('atList');
  if(el) el.innerHTML = atListHtml();
}
// the filter repaints only the rows under it, never the box being typed in
function atFind(v){ atState().find = v; atListPaint(); }

/* The entry to play a skeleton on: the one the most units wear of those it
   plays, so the model is one people know. */
function atEntryFor(skel){
  const s = (skel || '').toLowerCase();
  const rows = ((atState().list || {}).entries || [])
    .filter(e => (e.skeletons || []).some(x => x.toLowerCase() === s));
  rows.sort((x, y) => (y.used_by || 0) - (x.used_by || 0));
  return rows.length ? rows[0].name : '';
}

function atPick(skel){
  const a = atState(), entry = atEntryFor(skel);
  a.skel = skel;
  atListPaint();
  const host = document.getElementById(AT_HOST);
  if(!entry){
    a.entry = '';
    if(v3 && v3.host === AT_HOST) v3Unmount();
    if(host) host.innerHTML = `<div class="empty">${tt('animtab.no_entry', {skel: esc(skel)})}</div>`;
    return;
  }
  a.want = skel;
  // the same entry already open: only the skeleton changes
  if(v3 && v3.host === AT_HOST && v3.entry === entry && v3.mod === a.mod && v3.anim && v3.anim.list){
    a.entry = entry;
    return v3AnimInitWant();
  }
  a.entry = entry;
  v3Mount(AT_HOST, a.mod, entry);
}

/* From the viewer's own Animations panel: this skeleton in the tab. Offered
   only for a model of the mod picked at the top (atOffered), the tab's mod. */
function atOffered(){
  return !!(v3 && v3.anim && v3.anim.skel && v3.host !== AT_HOST && !v3.cas && !v3.loose
            && !v3IsFolder() && v3.mod === state.src && state.mode !== 'animtab');
}
function atOpenFrom(){
  if(!atOffered()) return;
  const a = atState(), skel = v3.anim.skel, entry = v3.animEntry || v3.entry;
  v3Close();
  if(a.mod !== state.src) Object.assign(a, {mod: state.src, list: null, err: ''});
  Object.assign(a, {skel, entry, want: skel, find: ''});
  if(!a.list) atLoad();
  setAppMode('animtab');
}
