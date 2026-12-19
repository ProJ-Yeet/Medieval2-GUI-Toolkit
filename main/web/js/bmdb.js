/* bmdb.js - BMDB + Sprites Editor mode: the whole battle_models.modeldb as a list

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* =====================================================================
   BMDB MODE - the whole battle_models.modeldb, not one unit's slice of it.

   The list is every entry in the mod; opening one loads it in the SAME model
   card the unit editor uses (server-side it is literally the same payload and
   the same plan engine), so an entry can be edited without going through a unit
   that happens to reference it. Entries nothing references are flagged, and
   "Clean up" moves them - and the files under unit_models nothing mentions -
   out of the mod entirely. */
async function loadBmdb(){
  const mod=state.src;
  // A real mod's modeldb is 30 MB and several seconds to read, parse and
  // cross-reference. The bar is the server's own progress, not a guess - see
  // bmdb.overview's `progress` sink.
  const job=newJob();
  main.innerHTML=`<div class="empty" style="max-width:420px;margin:60px auto">
      <div class="progress-track"><div class="progress-fill" id="jobFill" style="width:0%"></div></div>
      <div class="count" style="margin-top:8px"><b id="jobPct">0%</b>
        <span id="jobStep">${tt('bmdb.reading_s_battle_models_modeldb',{mod:esc(mod)})}</span></div>
    </div>`;
  state.bmdbJob=job;
  (async()=>{ while(state.bmdbJob===job){
    await new Promise(r=>setTimeout(r,300));
    if(state.bmdbJob!==job)break;
    // one try, no retries: a dropped poll just means the next one paints instead
    let p=null; try{p=await api.get('/api/progress?job='+enc(job),1);}catch(e){}
    if(state.bmdbJob===job&&p&&typeof p.pct==='number')jobPaint(p.pct,p.label||'');
  }})();
  try{ state.bmdb=await api.get(`/api/bmdb/entries?mod=${enc(mod)}&job=${enc(job)}`); }
  catch(e){ state.bmdbJob=null; if(stale('bmdb',mod))return;
    main.innerHTML=`<div class="empty">${tt('bmdb.couldnt_read_the_modeldb')}<br>
    <span class="count">${esc(errText(e))}</span><br><br>
    <button class="primary" onclick="loadBmdb()">${tt('common.retry')}</button></div>`; return; }
  finally{ state.bmdbJob=null; }
  if(stale('bmdb',mod))return;          // moved on while this was in flight
  renderBmdb();
}
function renderBmdb(){
  if(bmFolderOn)return renderBmdbFolder();
  if(!state.bmdb||state.bmdb.mod!==state.src)return loadBmdb();
  const qq=search.value.trim().toLowerCase();
  const f=state.bmdbF||{};
  const rows=state.bmdb.entries.filter(e=>
    (!qq||e.name.includes(qq)||(e.folder||'').toLowerCase().includes(qq)
      ||e.used_by.some(u=>u.toLowerCase().includes(qq)))
    &&(!unusedOnly.checked||e.unused)
    &&(!f.nounit||!e.use_count)
    &&BM_FILTERS.every(([k])=>!f[k]||(e[k]||[]).includes(f[k])));
  // Open by default, seeded with the first row that survived the search box -
  // done here rather than on entering the mode because this is the first point
  // at which there IS a row to show.
  if(!bmPrevNode && bmPrevOn() && rows.length) bmPrevMake(rows[0].name);
  const nUnused=state.bmdb.entries.filter(e=>e.unused).length;
  const dupBlocks=state.bmdb.count-state.bmdb.names;
  count.textContent=`${rows.length}/${state.bmdb.names}`;
  // the 3D panel is a live canvas: detached, not rewritten (see bmPrevAttach)
  bmPrevDetach();
  // 2000+ rows of HTML in one go is fine; it's the icons that are expensive and
  // there are none here.
  main.innerHTML=bmdbTabsHtml('data/unit_models/battle_models.modeldb')+`<div class="bmsplit" id="bmSplit">
    <div class="bmmain">
    <div class="dbhead">
      <h2>${tt('bmdb.battle_model_entries',{src:esc(state.src),names:state.bmdb.names})}</h2>
      ${tt('bmdb.referenced_by_nothing',{nUnused,nUnused2:nUnused?tt('bmdb.clean_up_bmdb_moves_them_out'):'',x:dupBlocks?ttN('bmdb.entry_blocks_share_a_name',dupBlocks):'',x2:dupBlocks?`<button onclick="openDupes()"
        title="${ttA('bmdb.m2tw_reads_the_first_entry_with')}">${tt('bmdb.duplicates',{dupBlocks})}</button>`:''})}
      <button onclick="bmFolderJump()"
        title="${ttA('bmdb.folder_button_title')}">${tt('bmdb.folder_button')}</button>
      <button class="${bmPrevNode?'on':''}" onclick="bmPrevToggle()"
        title="${ttA('bmdb.draw_a_battle_model_beside_the')}">${tt('bmdb.view_in_3d')}</button>
      ${galBarHtml()}
    </div>
    ${bmFilterHtml()}
    ${galUnits()?bmUnitsHtml(rows,qq)
      :!rows.length?`<div class="empty">${tt('bmdb.no_entries_match')}</div>`
      :galOn()?galTilesHtml(rows.map(r=>r.name),bmPrevEntry)
      :`<div class="dblist">${rows.map(bmdbRow).join('')}</div>`}
    </div>
  </div>`;
  main.querySelectorAll('.dbrow').forEach(r=>r.onclick=()=>openBmdbEntry(r.dataset.name));
  if(galOn())galMount(main,bmPrevOpen,'',galFac);
  bmPrevAttach();
}
/* 95a: what Model entries filters on beyond the search box, each a list per
   entry from bmdb.overview: the factions it has a skin for, the EDU category
   and class of the units using it, its mount types (the animation lines'
   first word) and its skeletons. */
const BM_FILTERS=[['factions','bmdb.filter_faction'],['categories','bmdb.filter_category'],
  ['classes','bmdb.filter_class'],['mounts','bmdb.filter_mount'],['skeletons','bmdb.filter_skeleton']];
function bmFilterHtml(){
  const all=state.bmdb.entries,f=state.bmdbF||{};
  const box=([k,label])=>{
    const vals=[...new Set(all.flatMap(e=>e[k]||[]))].sort();
    if(!vals.length)return '';
    return `<label class="bmf${f[k]?' on':''}"><span>${tt(label)}</span>
      <select onchange="bmFilterSet('${k}',this.value)"><option value="">${tt('bmdb.filter_any')}</option>
      ${vals.map(v=>`<option value="${esc(v)}"${f[k]===v?' selected':''}>${esc(v)}</option>`).join('')}</select></label>`;
  };
  return `<div class="bmfilters">${BM_FILTERS.map(box).join('')}
    <label class="chk"><input type="checkbox" ${f.nounit?'checked':''}
      onchange="bmFilterSet('nounit',this.checked)"> ${tt('bmdb.filter_no_unit')}</label></div>`;
}
/* 95b: the units whose soldier entry survived the filters (or whose type the
   search box names), each with its models. */
function bmUnitsHtml(rows,qq){
  const pass=new Set(rows.map(r=>r.name));
  const known=new Set(state.bmdb.entries.map(e=>e.name));
  const plain=!Object.keys(state.bmdbF||{}).length&&!unusedOnly.checked;
  const units=(state.bmdb.units||[]).filter(u=>pass.has(u.soldier)
    ||(qq&&plain&&u.type.toLowerCase().includes(qq)));
  return units.length?galUnitsHtml(units,bmPrevEntry,known)
    :`<div class="empty">${tt('bmdb.no_entries_match')}</div>`;
}
function bmFilterSet(k,v){
  const f=state.bmdbF||(state.bmdbF={});
  if(v)f[k]=v; else delete f[k];
  renderBmdb();
}
// folder mode (bmFolderJump): the folder's picker and list where the entry
// list was, the 3D panel beside it holding the model alone
function renderBmdbFolder(){
  bmPrevMake('');
  bmPrevDetach();
  main.innerHTML=bmdbTabsHtml('data/unit_models/battle_models.modeldb')+`<div class="bmsplit" id="bmSplit">
    <div class="bmmain bmfoldercol">${bmFolderColHtml()}</div>
  </div>`;
  bmPrevAttach();
  // a folder model plays the top mod's animations, so a new mod reloads them
  if(v3 && v3IsFolder() && v3.anim && v3.anim.from !== v3AnimMod()) v3AnimInit();
}
function bmdbRow(e){
  const use=e.unused?`<span class="w-warn">${tt('common.nothing_references_it')}</span>`
    :e.mentioned_in?`<span class="count">${tt('bmdb.no_unit_uses_it',{mentioned_in_lua:e.mentioned_in_lua
        ?tt('bmdb.named_by_a_lua_script'):tt('bmdb.only_named_in')})} <code>${esc(e.mentioned_in)}</code></span>`
    :`${esc(e.used_by.slice(0,4).join(', '))}${e.use_count>4?tt('bmdb.more',{use_count:e.use_count-4}):''}`;
  return `<div class="dbrow ${e.unused?'unused':''}${
      bmPrevEntry===e.name?' showing':''}" data-name="${esc(e.name)}">
    <span class="en">${esc(e.name)}${e.copies>1?`<span class="badge w-warn" style="margin-left:5px"
      title="${ttA('bmdb.the_modeldb_holds_this_name_times',{copies:e.copies})}">×${e.copies}</span>`:''}</span>
    <span class="use">${use}</span>
    <span class="nums">${tt('bmdb.lods_skins',{lods:ttN('bmdb.lod_count',e.lods),skins:ttN('bmdb.skin_count',e.skins)})}</span>
    <button class="db3d" title="${ttA('bmdb.draw_this_model_in_the_panel')}"
      onclick="event.stopPropagation();bmPrevOpen('${q1(esc(e.name))}')">🧊</button>
  </div>`;
}

/* ======================= THE 3D PANEL BESIDE THE LIST =======================
   "View in 3D" opens the model viewer to the side of the browser instead of over
   it. The dialog viewer (`v3Open`) is still there and still the right thing when
   looking at ONE model is the errand; this is for the other errand - going down
   a list of two thousand entries deciding which of them is the horse.

   Same node-detach trick as the unit editor's preview column, for the same
   reason: `renderBmdb` rewrites the whole page on every keystroke in the search
   box, and the canvas must not be rebuilt (and the mesh refetched) each time. */
let bmPrevNode = null;          // the panel, or null when it is closed
let bmPrevEntry = '';           // which entry it is showing
let bmPrevLoose = '';           // or which loose .mesh, relative to data/
let bmPrevExt = null;           // or {mod, entry, rel, name} out of a folder (bmFolder*)
const BM_PREV_HOST = 'bmV3Host';

function bmPrevDetach(){
  if(bmPrevNode && bmPrevNode.parentNode) bmPrevNode.parentNode.removeChild(bmPrevNode);
}
function bmPrevAttach(){
  const split = document.getElementById('bmSplit');
  if(!split || !bmPrevNode) return;
  split.appendChild(bmPrevNode);
  // the panel's own folded lists are the entry list's companions, and in
  // folder mode the folder's list is the left column instead
  bmPrevNode.classList.toggle('folder', bmFolderOn);
  // Half the split by default - this mode's errand is looking AT models, not
  // reading a list with a thumbnail beside it - and draggable from there. In
  // folder mode the list is short and the model is the point, so it takes
  // more, and remembers its own width.
  if(bmFolderOn) splitInstall(split, bmPrevNode, 'bmdb_folder_prev_px', avail => Math.round(avail * 0.62));
  else splitInstall(split, bmPrevNode, 'bmdb_prev_px', avail => Math.round(avail / 2));
  bmPrevBar();
  bmPrevMount();
}
/* On unless it has been turned off, the way the unit editor's preview column
   already is. Going down a list of two thousand entries deciding which of them
   is the horse is what this mode is FOR, and a panel you have to go and ask for
   every time you open the mode is one that mostly does not get opened. */
const bmPrevOn = () => state.settings.bmdb_preview !== false;
function bmPrevClose(){
  // in folder mode the panel is the folder's viewer, and closing it goes back
  if(bmFolderOn) return bmFolderLeave();
  if(v3 && v3.host === BM_PREV_HOST) v3Unmount();
  bmPrevDetach();
  bmPrevNode = null; bmPrevEntry = ''; bmPrevLoose = ''; bmPrevExt = null;
  state.settings.bmdb_preview = false;
  api.post('/api/settings', {bmdb_preview: false});
  renderBmdb();
}
function bmPrevToggle(){
  if(bmPrevNode) return bmPrevClose();
  state.settings.bmdb_preview = true;
  api.post('/api/settings', {bmdb_preview: true});
  // seeded with the first row on screen, so the panel opens showing something
  const first = main.querySelector('.dbrow');
  bmPrevOpen(first ? first.dataset.name : '');
}
/* Build the panel without painting. Separate from `bmPrevOpen` because
   `renderBmdb` opens it too, and calling something that re-renders from inside
   the render is how you get a loop. */
function bmPrevMake(name){
  if(!bmPrevNode){
    bmPrevNode = document.createElement('aside');
    bmPrevNode.className = 'bmprev';
    bmPrevNode.id = 'bmPrevCol';
    bmPrevNode.innerHTML = `<div class="edprevbar" id="bmPrevBar"></div>
      <details class="bmloose" ontoggle="if(this.open)bmLooseLoad()">
        <summary>${tt('bmdb.loose_meshes')}</summary>
        <div class="stmbrowse" id="bmLooseBrowse"></div>
      </details>
      <div class="edprevbody" id="${BM_PREV_HOST}"></div>`;
  }
  bmPrevEntry = name || bmPrevEntry;
}
function bmPrevOpen(name){
  bmPrevLoose = ''; bmPrevExt = null;
  bmLooseMark();
  bmPrevMake(name);
  renderBmdb();               // re-marks the row that is showing, then re-attaches
}
function bmPrevBar(){
  const el = document.getElementById('bmPrevBar');
  if(!el) return;
  const x = bmPrevExt;
  const what = x ? x.name : bmPrevLoose ? bmPrevLoose.split('/').pop() : bmPrevEntry;
  const full = x ? `${x.mod.slice(7)} › ${x.rel || x.entry}` : bmPrevLoose || bmPrevEntry;
  el.innerHTML = `<b>3D</b>
    <span class="count" title="${esc(full)}">${x ? '📁 ' : ''}${esc(what || tt('bmdb.pick_an_entry'))}</span>
    <span class="sp"></span>
    ${bmPrevEntry && !bmPrevLoose && !x?`<button onclick="openBmdbEntry('${q1(esc(bmPrevEntry))}')"
      title="${ttA('bmdb.open_this_entrys_editor')}">✎</button>`:''}
    ${what?`<button onclick="bmPrevFull()" title="${ttA('bmdb.full_screen_esc_comes_back')}">⤢</button>`:''}
    <button onclick="bmPrevClose()" title="${ttA(bmFolderOn ? 'bmdb.folder_leave_title' : 'bmdb.close_the_panel')}">✕</button>`;
}
async function bmPrevMount(){
  const host = document.getElementById(BM_PREV_HOST);
  if(!host) return;
  const x = bmPrevExt;
  if(x) return x.entry ? v3Mount(BM_PREV_HOST, x.mod, x.entry)
                       : v3MountLoose(BM_PREV_HOST, x.mod, x.rel);
  if(bmFolderOn){
    if(v3 && v3.host === BM_PREV_HOST) v3Unmount();
    host.innerHTML = `<div class="empty">${tt('bmdb.folder_pick_a_model')}</div>`;
    return;
  }
  if(bmPrevLoose) return v3MountLoose(BM_PREV_HOST, state.src, bmPrevLoose);
  if(!bmPrevEntry){
    host.innerHTML = `<div class="empty">${tt('bmdb.press_on_any_row')}</div>`;
    return;
  }
  await v3Mount(BM_PREV_HOST, state.src, bmPrevEntry);
}

/* A list with a Find box over it is painted in two parts, and typing repaints
   only the second. Rewriting the box itself on every letter puts the caret back
   at the start of it (and drops the list's scroll), which is what both lists
   below used to do. Picking a row only moves the highlight, for the same
   reason: a repaint there would throw away where the list was scrolled to. */
function bmMarkRows(id, on){
  const el = document.getElementById(id);
  if(el) el.querySelectorAll('.cmodrow').forEach(b => b.classList.toggle('on', on(b)));
}

/* ---- the meshes no entry names ------------------------------------------
   A mod ships more .mesh files under unit_models than its modeldb names - 268
   in Divide and Conquer. They have no row in the list above, so they get a
   folded list of their own inside the panel, walked the first time it is
   opened. A click draws one; the file names no texture, so the viewer offers
   the server's guesses and a sheet picked by hand (v3MountLoose). A mesh whose
   name already matches a sheet is marked, because those are the ones that
   open looking like something. */
function bmLooseNew(mod){ return {mod, loading: false, err: '', meshes: null, filter: ''}; }

async function bmLooseLoad(){
  const mod = state.src;
  const was = state.bmloose;
  if(was && was.mod === mod && (was.meshes || was.loading)) return bmLoosePaint();
  const k = state.bmloose = bmLooseNew(mod);
  k.loading = true;
  bmLoosePaint();
  let d;
  try{ d = await api.get(`/api/model/loose?mod=${enc(mod)}`); }
  catch(e){ d = {error: errText(e)}; }
  if(state.bmloose !== k) return;
  k.loading = false;
  if(d.error) k.err = d.error; else k.meshes = d.meshes || [];
  bmLoosePaint();
}

function bmLooseFilter(text){
  const k = state.bmloose;
  if(!k) return;
  k.filter = text;
  const rows = document.getElementById('bmLooseRows');
  if(rows) rows.innerHTML = bmLooseRowsHtml(k);
}

function bmLooseMark(){ bmMarkRows('bmLooseRows', b => b.dataset.rel === bmPrevLoose); }

function bmLooseShow(rel){
  bmPrevLoose = rel;
  bmPrevEntry = ''; bmPrevExt = null;
  bmLooseMark();
  bmPrevBar();
  bmPrevMount();
  // the list is not re-rendered, so the row that was showing is let go here
  main.querySelectorAll('.dbrow.showing').forEach(r => r.classList.remove('showing'));
}

function bmLoosePaint(){
  const el = document.getElementById('bmLooseBrowse');
  if(!el) return;
  const k = state.bmloose;
  if(!k || k.mod !== state.src){ el.innerHTML = ''; return; }
  if(k.loading){ el.innerHTML = `<div class="count">${tt('bmdb.finding_loose_meshes')}</div>`; return; }
  if(k.err){ el.innerHTML = `<div class="w-warn">${esc(k.err)}</div>`; return; }
  const all = k.meshes || [];
  if(!all.length){ el.innerHTML = `<div class="count">${tt('bmdb.no_loose_meshes')}</div>`; return; }
  el.innerHTML = `<div class="count">${tt('bmdb.loose_meshes_intro',{n:all.length,hinted:all.filter(m=>m.hint).length})}</div>
    <label class="v3f"><span>${tt('common.find')}</span>
      <input id="bmLooseFilter" type="text" value="${esc(k.filter)}"
        oninput="bmLooseFilter(this.value)"></label>
    <div id="bmLooseRows">${bmLooseRowsHtml(k)}</div>`;
}

function bmLooseRowsHtml(k){
  const all = k.meshes || [];
  const want = (k.filter || '').trim().toLowerCase();
  const shown = want ? all.filter(m => m.rel.toLowerCase().includes(want)) : all;
  const groups = new Map();
  for(const m of shown){
    if(!groups.has(m.group)) groups.set(m.group, []);
    groups.get(m.group).push(m);
  }
  const rows = [...groups.entries()].map(([group, list]) => `
    <div class="k">${esc(group)} <span class="count">${list.length}</span></div>
    ${list.map(m => `<button class="cmodrow${bmPrevLoose === m.rel ? ' on' : ''}" data-rel="${esc(m.rel)}"
        onclick="bmLooseShow('${q1(esc(m.rel))}')" title="${esc(m.rel)}"
        >${tt('bmdb.loose_row',{name:esc(m.name),hint:m.hint?'🎨 ':'',bytes:Math.round(m.bytes/1024)})}</button>`
      ).join('')}`).join('');
  return `${want ? `<div class="count">${tt('stratview.shown_of_total',{shown:shown.length,total:all.length})}</div>` : ''}
    <div class="cmodlist">${rows || `<div class="count">${tt('stratview.nothing_by_that_name')}</div>`}</div>`;
}

/* ---- folder mode: models in a folder that is not a mod --------------------
   A Blender export (a folder per model: the .mesh, its textures/ and maybe a
   <name>_bmdb.txt) or a data folder made to be pasted into a mod, looked at
   without installing either. The server reads the folder as a stand-in for a
   mod (meshfolder.py), so the viewer draws it through the same routes.

   The header's 📁 button turns the page over to it for a while: the folder's
   picker and list take the left column in place of the entry list, and the
   3D panel beside it is the model and nothing else, so it is not squeezed
   under a list. ← Model entries (or the panel's ✕) puts the page back as it
   was. The folder is not the mod's, so it outlives switching mods, and the
   last few opened are kept in the settings to come back to. */
const BM_FOLDER_KEEP = 6;
let bmFolderOn = false;         // the page is in folder mode
let bmFolderWas = null;         // the panel as folder mode found it, to put back

function bmFolderJump(){
  if(bmFolderOn) return;
  bmFolderOn = true;
  bmFolderWas = {node: !!bmPrevNode, entry: bmPrevEntry, loose: bmPrevLoose};
  bmPrevLoose = ''; bmPrevEntry = '';
  bmPrevMake('');
  renderBmdb();
  window.scrollTo(0, 0);
  const k = bmFolderState();
  // the folder last looked at comes back with the mode, already open
  if(k.data) bmFolderShow(Math.max(0, k.items.findIndex(it => bmFolderIsOn(it))));
  else if(k.path && !k.loading) bmFolderOpen(k.path);
  const input = document.getElementById('bmFolderPath');
  if(input && !k.path) input.focus();
}

function bmFolderLeave(){
  if(!bmFolderOn) return;
  bmFolderOn = false;
  bmPrevExt = null;
  const was = bmFolderWas || {};
  bmFolderWas = null;
  if(v3 && v3.host === BM_PREV_HOST) v3Unmount();
  if(was.node){
    bmPrevEntry = was.entry || ''; bmPrevLoose = was.loose || '';
  }else{
    bmPrevDetach();
    bmPrevNode = null; bmPrevEntry = ''; bmPrevLoose = '';
  }
  renderBmdb();
}

function bmFolderState(){
  if(!state.bmfolder){
    const recent = state.settings.model_folders || [];
    state.bmfolder = {path: recent[0] || '', loading: false, err: '', data: null,
                      items: [], filter: ''};
  }
  return state.bmfolder;
}

/* The left column in folder mode. renderBmdb writes it; the parts that change
   after that are painted into their own boxes (bmFolderPaint, bmFolderRows). */
function bmFolderColHtml(){
  const k = bmFolderState();
  return `<div class="dbhead">
      <h2>📁 ${tt('bmdb.folder_models')}</h2>
      <span class="sp" style="flex:1"></span>
      <button onclick="bmFolderLeave()" title="${ttA('bmdb.folder_leave_title')}">${tt('bmdb.folder_leave')}</button>
    </div>
    <div class="count">${tt('bmdb.folder_intro')}</div>
    <div class="bmfolderpick">
      <input id="bmFolderPath" type="text" value="${esc(k.path)}"
        placeholder="${ttA('bmdb.folder_path_placeholder')}"
        onkeydown="if(event.key==='Enter')bmFolderOpen(this.value)">
      <button onclick="bmFolderBrowse()" title="${ttA('bmdb.folder_browse_title')}">📁</button>
      <button class="primary" onclick="bmFolderOpen(document.getElementById('bmFolderPath').value)"
        >${tt('bmdb.folder_open')}</button>
      <button onclick="bmFolderOpen(document.getElementById('bmFolderPath').value, true)"
        title="${ttA('bmdb.folder_reread_title')}">↻</button>
    </div>
    <div id="bmFolderRecent">${bmFolderRecentHtml()}</div>
    <div id="bmFolderBrowse">${bmFolderBodyHtml()}</div>`;
}

function bmFolderRecentHtml(){
  const recent = state.settings.model_folders || [];
  return recent.length > 1 ? `<label class="v3f"><span>${tt('bmdb.folder_recent')}</span>
      <select onchange="if(this.value)bmFolderOpen(this.value)">
        <option value="">-</option>
        ${recent.map(f => `<option value="${esc(f)}">${esc(f)}</option>`).join('')}
      </select></label>` : '';
}

async function bmFolderBrowse(){
  let r;
  try{ r = await api.post('/api/browse_folder', {title: tt('bmdb.folder_pick_title')}); }
  catch(e){ return toast(errText(e), 4000); }
  if(r && r.path) bmFolderOpen(r.path);
}

async function bmFolderOpen(path, fresh){
  const k = bmFolderState();
  path = (path || '').trim().replace(/^"|"$/g, '');
  if(!path) return toast(tt('bmdb.folder_name_one_first'), 3000);
  Object.assign(k, {path, loading: true, err: '', data: null, items: [], filter: ''});
  bmFolderPaint();
  let d;
  try{ d = await api.get(`/api/model/folder?path=${enc(path)}${fresh ? '&fresh=1' : ''}`); }
  catch(e){ d = {error: errText(e)}; }
  if(state.bmfolder !== k || k.path !== path) return;
  k.loading = false;
  if(d.error){ k.err = d.error; return bmFolderPaint(); }
  k.data = d;
  // one list to click through: the entries a modeldb names first, then the
  // meshes no entry does, each under the folder it is in
  k.items = [...(d.entries || []).map(e => ({kind: 'entry', name: e.name, entry: e.name, rel: '',
                                             group: e.group, note: ttN('bmdb.skin_count', e.skins)})),
             ...(d.meshes || []).map(m => ({kind: 'mesh', name: m.name, entry: '', rel: m.rel,
                                            group: m.group, hint: m.hint,
                                            note: `${Math.round(m.bytes / 1024)} KB`}))];
  const low = d.root.toLowerCase();
  const recent = [d.root, ...(state.settings.model_folders || []).filter(f => f.toLowerCase() !== low)]
    .slice(0, BM_FOLDER_KEEP);
  state.settings.model_folders = recent;
  api.post('/api/settings', {model_folders: recent});
  k.path = d.root;
  const input = document.getElementById('bmFolderPath');
  if(input && document.activeElement !== input) input.value = d.root;
  const rec = document.getElementById('bmFolderRecent');
  if(rec) rec.innerHTML = bmFolderRecentHtml();
  bmFolderPaint();
  // the first model is drawn straight away, so opening a folder shows something
  if(!bmFolderOn) return;
  const at = k.items.findIndex(it => bmFolderIsOn(it));
  if(k.items.length) bmFolderShow(at >= 0 ? at : 0);
  else{ bmPrevExt = null; bmPrevBar(); bmPrevMount(); }
}

function bmFolderIsOn(it){
  const x = bmPrevExt, k = state.bmfolder;
  return !!(x && k && k.data && x.mod === k.data.mod && x.entry === it.entry && x.rel === it.rel);
}

function bmFolderFilter(text){
  const k = bmFolderState();
  k.filter = text;
  const rows = document.getElementById('bmFolderRows');
  if(rows) rows.innerHTML = bmFolderRowsHtml(k);
}

function bmFolderShow(n){
  const k = state.bmfolder, it = k && k.items[n];
  if(!it || !k.data) return;
  bmPrevExt = {mod: k.data.mod, entry: it.entry, rel: it.rel, name: it.name};
  bmPrevLoose = ''; bmPrevEntry = '';
  bmMarkRows('bmFolderRows', b => +b.dataset.n === n);
  bmPrevBar();
  bmPrevMount();
}

/* Everything under the path box: what the folder is, its Find box and the
   rows. Painted when a folder is read, never while typing into Find. */
function bmFolderPaint(){
  const el = document.getElementById('bmFolderBrowse');
  if(el) el.innerHTML = bmFolderBodyHtml();
}

function bmFolderBodyHtml(){
  const k = bmFolderState();
  if(k.loading) return `<div class="count">${tt('bmdb.folder_reading')}</div>`;
  if(k.err) return `<div class="w-warn">${esc(k.err)}</div>`;
  const d = k.data;
  if(!d) return '';
  const all = k.items;
  const summary = d.kind === 'data'
    ? tt('bmdb.folder_data_summary', {entries: (d.entries || []).length, elsewhere: d.elsewhere || 0,
                                      meshes: (d.meshes || []).length})
    : tt('bmdb.folder_export_summary', {n: all.length});
  const warn = [...(d.notes || []).map(esc),
                d.truncated ? tt('bmdb.folder_truncated') : ''].filter(Boolean)
    .map(t => `<div class="w-warn">${t}</div>`).join('');
  if(!all.length) return warn + `<div class="count">${tt('bmdb.folder_no_models')}</div>`;
  const imp = d.kind === 'export' && state.src
    ? `<div class="bmfolderpick"><button class="primary" onclick="bmImpOpen()"
        title="${ttA('bmdb.imp_button_title', {mod: state.src})}">${tt('bmdb.imp_button', {mod: esc(state.src)})}</button></div>` : '';
  return `<div class="count">${summary}</div>${warn}${imp}
    ${all.length > 8 ? `<label class="v3f"><span>${tt('common.find')}</span>
      <input id="bmFolderFilter" type="text" value="${esc(k.filter)}"
        oninput="bmFolderFilter(this.value)"></label>` : ''}
    <div id="bmFolderRows">${bmFolderRowsHtml(k)}</div>`;
}

function bmFolderRowsHtml(k){
  const all = k.items;
  const want = (k.filter || '').trim().toLowerCase();
  const groups = new Map();
  all.forEach((it, n) => {
    if(want && !`${it.group}/${it.name}`.toLowerCase().includes(want)) return;
    if(!groups.has(it.group)) groups.set(it.group, []);
    groups.get(it.group).push(n);
  });
  const shown = [...groups.values()].reduce((a, l) => a + l.length, 0);
  // an export is a folder to a model, and a heading over every row says nothing
  const heads = shown > groups.size;
  const rows = [...groups.entries()].map(([group, list]) => `
    ${heads ? `<div class="k">${esc(group)} <span class="count">${list.length}</span></div>` : ''}
    ${list.map(n => { const it = all[n]; return `<button class="cmodrow${bmFolderIsOn(it) ? ' on' : ''}" data-n="${n}"
        onclick="bmFolderShow(${n})" title="${esc(it.rel || it.entry)}"
        >${it.kind === 'entry' ? '▣ ' : it.hint ? '🎨 ' : ''}${esc(it.name)}<span class="count">${esc(it.note)}</span></button>`; }).join('')}`).join('');
  return `${want ? `<div class="count">${tt('stratview.shown_of_total',{shown,total:all.length})}</div>` : ''}
    <div class="cmodlist">${rows || `<div class="count">${tt('stratview.nothing_by_that_name')}</div>`}</div>`;
}
/* ---- the folder's models into the mod (folderimport.py) ------------------
   Two steps in one dialog. First the models: each with its _bmdb.txt goes in
   as written, its files copied where it names them; one without needs an
   entry of the mod to clone, for its skeletons and factions. A name the mod
   has, or that two exports share, is offered a free one. The import is one
   edit, one Undo. Then each entry written can be made a unit's soldier or a
   new unit's, with a card and an info card: pictures in the folder named
   nearest the model or the unit first, or any file, copied in under the
   unit's own name. */
function bmImp(){ return state.bmImp; }

async function bmImpOpen(){
  const k = bmFolderState();
  if(!k.data || !state.src) return;
  state.bmImp = {mod: state.src, path: k.data.root, step: 'models', busy: true, err: '',
                 data: null, rows: {}, clone_all: '', plan: null, units: null, done: [],
                 pics: [], at: {}};
  bmImpPaint();
  overlay.classList.add('open');
  const m = bmImp();
  try{
    const [scan, units] = await Promise.all([
      api.post('/api/model/folder/import/scan', {mod: m.mod, path: m.path}),
      api.get('/api/armory/templates?mod=' + enc(m.mod))]);
    if(bmImp() !== m) return;
    m.data = scan; m.units = units;
    for(const r of scan.models)
      m.rows[r.id] = {on: !!r.bmdb, action: r.suggest ? 'rename' : 'new',
                      name: r.suggest || r.name, clone_from: ''};
  }catch(e){ m.err = errText(e); }
  m.busy = false;
  bmImpPaint();
}

function bmImpPaint(){
  const m = bmImp();
  if(!m) return;
  document.getElementById('modal').className = 'modal wide';
  modal.innerHTML = `<div class="bmimp">
    <h3>${tt('bmdb.imp_title', {mod: esc(m.mod)})}</h3>
    <div class="count">${esc(m.path)}</div>
    ${m.data && m.step === 'models' ? `<div class="armexprow" style="justify-content:flex-end">
      <button class="mini${bmImpGallery() ? '' : ' on'}" onclick="bmImpView('list')">${tt('armory.as_list')}</button>
      <button class="mini${bmImpGallery() ? ' on' : ''}" onclick="bmImpView('gallery')">${tt('armory.as_gallery')}</button></div>` : ''}
    ${m.err ? `<div class="armexperr">${esc(m.err)}</div>` : ''}
    ${m.busy ? `<div class="count">${tt('bmdb.imp_working')}</div>` : ''}
    <div id="bmImpBody">${m.data ? (m.step === 'models' ? bmImpModelsHtml() : bmImpUnitsHtml()) : ''}</div>
    <div style="text-align:right;margin-top:10px"><button onclick="bmImpClose()">${tt('common.close')}</button></div>
  </div>`;
  bmImpMount();
}
/* Each model as a turning tile over its options (the Armory's From disk
   tiles, gallery.js GAL_EXT: the folder's own .mesh with its main and
   attachment sheets), or as rows. Gallery unless List was picked. */
const bmImpGallery = () => (state.settings || {}).bmdb_import_view !== 'list';
function bmImpView(v){
  state.settings.bmdb_import_view = v;
  api.post('/api/settings', {bmdb_import_view: v}).catch(() => {});
  bmImpPaint();
}
const bmImpMeshPath = r => bmImp().data.root.replace(/[\\/]+$/, '') + '/' + r.id;
function bmImpMount(){
  const el = document.querySelector('.bmimplist.bmimpgal');
  if(!el || typeof galMount !== 'function') return;
  galMount(el, (name, t) => { const id = t.dataset.id; bmImpSet(id, 'on', !bmImp().rows[id].on); });
}
// the dialog took the one gallery over: Model entries' own tiles are watched again
function bmImpClose(){
  closeModal();
  if(state.mode === 'bmdb' && typeof galOn === 'function' && galOn() && !galUnits()) galMount(main, bmPrevOpen, '', galFac);
}

const bmImpFileNote = f => ({new: tt('bmdb.imp_file_new'), same: tt('bmdb.imp_file_same'),
  differs: tt('bmdb.imp_file_differs'), in_mod: tt('bmdb.imp_file_in_mod'),
  missing: tt('bmdb.imp_file_missing')})[f.state] || f.state;

function bmImpModelsHtml(){
  const m = bmImp(), d = m.data;
  const entries = `<datalist id="bmImpEntries">${(m.units.entries || []).map(n => `<option value="${esc(n)}">`).join('')}</datalist>`;
  const on = d.models.filter(r => m.rows[r.id].on).length;
  const noBmdb = d.models.filter(r => !r.bmdb).length;
  const rows = d.models.map(r => {
    const s = m.rows[r.id], id = esc(q1(r.id));
    const tags = [r.bmdb ? `<span class="bmimptag ok">_bmdb.txt</span>` : `<span class="bmimptag">${tt('bmdb.imp_no_bmdb')}</span>`,
                  r.clash ? `<span class="bmimptag warn">${tt('bmdb.imp_clash')}</span>` : '',
                  r.dup ? `<span class="bmimptag warn">${tt('bmdb.imp_dup')}</span>` : ''].join(' ');
    const counts = {};
    r.files.forEach(f => { counts[f.state] = (counts[f.state] || 0) + 1; });
    const files = Object.entries(counts).map(([st, n]) => `${n} ${bmImpFileNote({state: st})}`).join(', ');
    const fileTitle = r.files.map(f => `${f.rel} (${bmImpFileNote(f)})`).join('\n');
    const acts = ['new', ...(r.bmdb && r.clash ? ['replace'] : []), 'rename', 'skip'];
    const actText = {new: tt('bmdb.imp_act_new'), replace: tt('bmdb.imp_act_replace'),
                     rename: tt('bmdb.imp_act_rename'), skip: tt('bmdb.imp_act_skip')};
    const act = `<select onchange="bmImpSet('${id}','action',this.value)">${acts.map(a =>
      `<option value="${a}"${s.action === a ? ' selected' : ''}>${actText[a]}</option>`).join('')}</select>`;
    const extra = [
      s.action === 'rename' ? `<input value="${esc(s.name)}" oninput="bmImpSet('${id}','name',this.value,true)" title="${ttA('bmdb.imp_new_name')}">` : '',
      r.bmdb ? '' : `<input list="bmImpEntries" value="${esc(s.clone_from)}" placeholder="${ttA('bmdb.imp_clone_from')}"
          title="${ttA('bmdb.imp_clone_title')}" onchange="bmImpSet('${id}','clone_from',this.value)">`].join(' ');
    const notes = [(r.missing_skeletons || []).length ? tt('bmdb.imp_missing_skeletons', {names: esc(r.missing_skeletons.join(', '))}) : '',
                   (r.unknown_factions || []).length ? ttN('bmdb.imp_unknown_factions', r.unknown_factions.length, {names: esc(r.unknown_factions.join(', '))}) : '']
      .filter(Boolean).map(t => `<div class="armexpwarn">${t}</div>`).join('');
    const tile = bmImpGallery() ? `<div class="gtile armimptile${s.on ? ' picked' : ''}" data-mod="${GAL_EXT}"
        data-name="${esc(bmImpMeshPath(r))}" data-id="${esc(r.id)}" title="${esc(r.id)}"><canvas></canvas>
        <span class="gname">${esc(r.name)}</span><span class="armimptick">✓</span></div>` : '';
    return `<div class="bmimprow${s.on ? '' : ' off'}">${tile}
      <label class="armcheck"><input type="checkbox"${s.on ? ' checked' : ''} onchange="bmImpSet('${id}','on',this.checked)">
        <b>${esc(r.name)}</b></label> ${tags}
      <span class="count" title="${esc(r.id)}">${esc(r.folder)}</span>
      <div class="armexprow">${act} ${extra} <span class="count" title="${esc(fileTitle)}">${files}</span></div>${notes}</div>`;
  }).join('');
  const plan = m.plan ? `<div class="armissue ${m.plan.ok ? 'ok' : 'error'}">
      ${m.plan.lines.filter(l => !l.startsWith('!')).slice(1).map(l => `<div class="count">${esc(l)}</div>`).join('')}
      ${m.plan.warnings.map(w => `<div class="armexpwarn">${esc(w)}</div>`).join('')}
      ${m.plan.errors.map(w => `<div class="armexperr">${esc(w)}</div>`).join('')}</div>` : '';
  return `<div class="count">${tt('bmdb.imp_intro')}</div>
    <div class="armexprow">
      <button class="mini" onclick="bmImpTick(true)">${tt('bmdb.imp_tick_all')}</button>
      <button class="mini" onclick="bmImpTick(false)">${tt('bmdb.imp_tick_none')}</button>
      ${noBmdb ? `<label>${tt('bmdb.imp_clone_all')}<input list="bmImpEntries" value="${esc(m.clone_all)}"
          onchange="bmImpCloneAll(this.value)"></label>` : ''}
      <span class="count">${tt('bmdb.imp_ticked', {n: on, total: d.models.length})}</span></div>
    ${entries}<div class="bmimplist${bmImpGallery() ? ' bmimpgal' : ''}">${rows}</div>
    <div class="armexprow"><button onclick="bmImpPlan()"${on && !m.busy ? '' : ' disabled'}>${tt('bmdb.imp_plan')}</button>
      <button class="primary" onclick="bmImpApply()"${m.plan && m.plan.ok && !m.busy ? '' : ' disabled'}>${tt('bmdb.imp_apply', {n: on})}</button></div>
    ${plan}`;
}

function bmImpSet(id, k, v, live){
  const m = bmImp();
  const s = m.rows[id];
  s[k] = v;
  // a clone picked for a model is a model meant to go in
  if(k === 'clone_from' && v) s.on = true;
  if(k === 'action' && v === 'rename' && !s.name){
    const r = m.data.models.find(x => x.id === id);
    s.name = r.suggest || r.name;
  }
  m.plan = null;
  if(!live) bmImpPaint();
}
function bmImpTick(on){
  const m = bmImp();
  for(const r of m.data.models) m.rows[r.id].on = on && (!!r.bmdb || !!m.rows[r.id].clone_from);
  m.plan = null; bmImpPaint();
}
function bmImpCloneAll(v){
  const m = bmImp();
  m.clone_all = v;
  for(const r of m.data.models)
    if(!r.bmdb){ m.rows[r.id].clone_from = v; if(v) m.rows[r.id].on = true; }
  m.plan = null; bmImpPaint();
}
function bmImpBody(){
  const m = bmImp();
  return {mod: m.mod, path: m.path, models: m.data.models.filter(r => m.rows[r.id].on).map(r => {
    const s = m.rows[r.id];
    return {id: r.id, action: s.action, name: s.name.trim(), clone_from: s.clone_from.trim()};
  })};
}
async function bmImpPlan(){
  const m = bmImp();
  m.busy = true; m.err = ''; bmImpPaint();
  try{ m.plan = await api.post('/api/model/folder/import/plan', bmImpBody()); }
  catch(e){ m.plan = null; m.err = errText(e); }
  m.busy = false; bmImpPaint();
}
async function bmImpApply(){
  const m = bmImp();
  if(!m.plan || !m.plan.ok) return;
  m.busy = true; m.err = ''; bmImpPaint();
  try{
    const out = await api.post('/api/model/folder/import/apply', bmImpBody());
    state.bmdb = null;
    toast(ttN('bmdb.imp_written', out.names.length, {mod: m.mod}));
    m.done = out.names.map(name => ({entry: name, choice: 'none', unit: '', new_type: '', new_name: '',
                                     card: '', info: '', plan: null, written: ''}));
    m.step = 'units'; m.plan = null;
    m.units = await api.get('/api/armory/templates?mod=' + enc(m.mod));
  }catch(e){ m.err = errText(e); }
  m.busy = false; bmImpPaint();
  m.done.forEach((_x, i) => bmImpPictures(i));
}

/* step two: each entry written, onto a unit, with its cards */
function bmImpUnitsHtml(){
  const m = bmImp();
  const units = `<datalist id="bmImpUnits">${m.units.units.map(u => `<option value="${esc(u.type)}">${esc(u.category)} · ${esc(u['class'])}</option>`).join('')}</datalist>`;
  return `<div class="armissue ok">${ttN('bmdb.imp_written', m.done.length, {mod: esc(m.mod)})}</div>
    <div class="count">${tt('bmdb.imp_units_intro')}</div>${units}
    <div class="bmimplist">${m.done.map((x, i) => bmImpUnitHtml(x, i)).join('')}</div>`;
}

function bmImpUnitHtml(x, i){
  const radio = (v, label) => `<label class="armcheck"><input type="radio" name="bmImpChoice${i}"${x.choice === v ? ' checked' : ''}
      onchange="bmImpUnitSet(${i},'choice','${v}')"> ${label}</label>`;
  let html = `<div class="bmimprow"><b>${esc(x.entry)}</b>
    ${x.written ? `<span class="bmimptag ok">${tt('bmdb.imp_unit_written', {unit: esc(x.written)})}</span>` : ''}
    <div class="armexprow">${radio('none', tt('bmdb.imp_unit_none'))}${radio('add', tt('bmdb.imp_unit_add'))}${radio('new', tt('bmdb.imp_unit_new'))}</div>`;
  if(x.choice === 'none') return html + '</div>';
  html += `<div class="armexprow"><label>${x.choice === 'new' ? tt('armory.exp_unit_from') : tt('armory.exp_unit')}<input list="bmImpUnits" value="${esc(x.unit)}"
      placeholder="${ttA('armory.find')}" onchange="bmImpUnitSet(${i},'unit',this.value)"></label>
    ${x.choice === 'new' ? `<label>${tt('armory.exp_new_type')}<input value="${esc(x.new_type)}" onchange="bmImpUnitSet(${i},'new_type',this.value)"></label>
      <label>${tt('armory.exp_new_name')}<input value="${esc(x.new_name)}" onchange="bmImpUnitSet(${i},'new_name',this.value)"></label>` : ''}</div>`;
  html += ['card', 'info'].map(kind => bmImpPicHtml(x, i, kind)).join('');
  html += `<div class="armexprow"><button onclick="bmImpUnitPlan(${i})">${tt('bmdb.imp_plan')}</button>
    <button class="primary" onclick="bmImpUnitApply(${i})"${x.plan && x.plan.ok ? '' : ' disabled'}>${tt('armory.exp_write')}</button></div>`;
  if(x.plan) html += x.plan.steps.map(st => `<div class="armissue ${st.errors.length ? 'error' : 'ok'}">
      <b>${st.kind === 'transfer' ? tt('armory.exp_step_duplicate')
           : x.choice === 'new' ? tt('armory.exp_step_new_unit_edit', {unit: esc(st.on)}) : tt('armory.exp_step_unit_edit')}</b>
      ${st.lines.slice(1).map(l => `<div class="count">${esc(l)}</div>`).join('')}
      ${st.warnings.map(w => `<div class="armexpwarn">${esc(w)}</div>`).join('')}
      ${st.errors.map(w => `<div class="armexperr">${esc(w)}</div>`).join('')}</div>`).join('');
  return html + '</div>';
}

/* The pictures offered for one kind of card: the nearest names in the folder,
   any file picked by hand, or none (the unit keeps what it has). */
function bmImpPicHtml(x, i, kind){
  const m = bmImp();
  const pics = (m.at[i] || []).filter(p => p.kind === kind).slice(0, 8);
  const src = `/icon?kind=folder&root=${enc(m.path)}&rel=`;
  const cur = x[kind];
  const tiles = pics.map(p => `<button class="bmimppic${cur === p.path ? ' on' : ''}" title="${esc(p.rel)}"
      onclick="bmImpUnitSet(${i},'${kind}','${esc(q1(p.path))}')"><img loading="lazy" src="${src}${enc(p.rel)}">
      <span class="count">${p.score >= 0.75 ? '★ ' : ''}${esc(p.rel.split('/').pop())}</span></button>`).join('');
  const picked = cur && !pics.some(p => p.path === cur) ? `<span class="count">${esc(cur)}</span>` : '';
  return `<div class="armsect">${tt(kind === 'card' ? 'bmdb.imp_card' : 'bmdb.imp_info')}</div>
    <div class="bmimppics">${tiles || `<span class="count">${tt('bmdb.imp_no_pictures')}</span>`}</div>
    <div class="armexprow"><button class="mini" onclick="bmImpPick(${i},'${kind}')">${tt('bmdb.imp_pick_file')}</button>
      ${cur ? `<button class="mini" onclick="bmImpUnitSet(${i},'${kind}','')">${tt('bmdb.imp_no_card')}</button>` : ''}
      ${picked}<span class="count">${tt('bmdb.imp_card_named')}</span></div>`;
}

async function bmImpPictures(i){
  const m = bmImp(), x = m.done[i];
  if(!x) return;
  try{
    const r = await api.post('/api/model/folder/cards', {path: m.path, names: [x.entry, x.unit, x.new_type, x.new_name]});
    if(bmImp() !== m) return;
    m.at[i] = r.pictures;
  }catch(e){ m.at[i] = []; }
  bmImpPaint();
}
async function bmImpPick(i, kind){
  let r;
  try{ r = await api.post('/api/browse_file', {title: tt(kind === 'card' ? 'bmdb.imp_card' : 'bmdb.imp_info'),
                                              filter: 'Images|*.tga;*.png;*.dds;*.jpg;*.jpeg;*.bmp', dir: bmImp().path}); }
  catch(e){ return toast(errText(e), 4000); }
  if(r && r.path) bmImpUnitSet(i, kind, r.path);
}
function bmImpUnitSet(i, k, v){
  const m = bmImp(), x = m.done[i];
  x[k] = v; x.plan = null;
  bmImpPaint();
  // a unit's name is a name its card may carry
  if(['unit', 'new_type', 'new_name'].includes(k)) bmImpPictures(i);
}
function bmImpUnitBody(x){
  return {mod: bmImp().mod, choice: x.choice, entry: x.entry, unit: x.unit.trim(),
          new_type: x.new_type.trim(), new_name: x.new_name.trim(),
          card_src: x.card, info_src: x.info};
}
async function bmImpUnitPlan(i){
  const m = bmImp(), x = m.done[i];
  m.busy = true; m.err = ''; bmImpPaint();
  try{ x.plan = await api.post('/api/armory/install/plan', bmImpUnitBody(x)); }
  catch(e){ x.plan = null; m.err = errText(e); }
  m.busy = false; bmImpPaint();
}
async function bmImpUnitApply(i){
  const m = bmImp(), x = m.done[i];
  if(!x.plan || !x.plan.ok) return;
  m.busy = true; m.err = ''; bmImpPaint();
  try{
    await api.post('/api/armory/install/apply', bmImpUnitBody(x));
    x.written = x.choice === 'new' ? x.new_type.trim() : x.unit.trim();
    x.plan = null; state.bmdb = null; state.destData = null;
    toast(tt('bmdb.imp_unit_written', {unit: x.written}));
  }catch(e){ m.err = errText(e); }
  m.busy = false; bmImpPaint();
}

function bmPrevFull(){
  const el = bmPrevNode;
  if(!el) return;
  if(document.fullscreenElement) return document.exitFullscreen();
  const go = el.requestFullscreen || el.webkitRequestFullscreen;
  if(!go){ toast(tt('common.this_browser_will_not_go_full'), 3000); return; }
  Promise.resolve(go.call(el)).catch(e =>
    toast(tt('bmdb.full_screen_refused_because',{why:(e && e.message) || e}), 4000));
}
// Opening an entry builds exactly the state the unit editor's model tab runs on,
// with a one-entry `models` list and no unit - so edModels(), the faction
// checklist, the folder box and "＋ New entry from this" all work unchanged.
async function openBmdbEntry(name){
  const modal=document.getElementById('modal');
  modal.className='modal wide'; modal.innerHTML=`<h2>${tt('bmdb.loading_entry')}</h2>`;
  overlay.classList.add('open');
  let r;
  try{ r=await api.get(`/api/bmdb/entry?mod=${enc(state.src)}&name=${enc(name)}`); }
  catch(e){ r={error:''+e}; }
  if(r.error){ modal.innerHTML=`<h2>${tt('bmdb.battle_model')}</h2><div class="mbody w-bad">${esc(r.error)}</div>
    <div class="foot"><button onclick="closeModal()">${tt('common.close')}</button></div>`; return; }
  state.ed={bmdb:true,mod:state.src,unit:'',tab:'models',ov:{},rm:new Set(),added:new Set(),
    loc:{},newType:'',newDict:'',mEdits:{},newModels:[],open:{[r.model.name]:true},form:null,
    facOpen:{},folder:{},
    d:{type:'',dictionary:'',fields:[],loc:{},models:[r.model],model_names:r.model_names,skeleton_names:r.skeleton_names||[],
       all_factions:r.all_factions,faction_names:r.faction_names,
       unknown_factions:r.unknown_factions},characters:r.characters||[],characterHorse:r.character_horse};
  undoReset();
  resetPlace();
  renderBmdbEditor();
  if(state.settings.code_view){
    const e=state.ed;
    e.cv=cvCreate(bmCvHost());
    cvLoad(e.cv).then(()=>{if(state.ed===e&&e.cv)renderBmdbEditor();});
  }
}

/* ======================= CODE VIEW on the bmdb editor =====================
   The same widget again (web/js/codeview.js), pointed at the `bmdb` kind.

   This is the one record whose text carries bookkeeping nobody should be asked
   to type: a modeldb string is stored as `<length> <that many characters>`, so
   retyping a path leaves the number beside it wrong and desyncs the reader for
   everything after. The pane therefore refuses such text - naming the line and
   the number it should be - and offers ⟲ Fix lengths, which is the only kind
   with a repair. */
const bmCvEdited=()=>{const cv=state.ed&&state.ed.cv;
  return !!(cv&&cv.kind==='bmdb'&&cv.loaded&&cv.owns);};
function bmCvToggleHtml(){
  return `<button class="${state.ed.cv?'on':''}" title="${ttA('bmdb.show_this_entry_exactly_as_battle')}"
    onclick="bmCvToggle()">${tt('common.code_view')}</button>`;
}
async function bmCvToggle(){
  const e=state.ed;
  if(e.cv){cvDrop(e.cv); e.cv=null; state.settings.code_view=false;
    api.post('/api/settings',{code_view:false}); renderBmdbEditor(); return;}
  state.settings.code_view=true; api.post('/api/settings',{code_view:true});
  e.cv=cvCreate(bmCvHost());
  renderBmdbEditor();
  await cvLoad(e.cv);
  if(state.ed===e&&e.cv)renderBmdbEditor();
}
/* `name` picks which of the open editor's models the pane shows. The BMDB mode
   has exactly one and leaves it out; the unit editor has several, and its Models
   tab points a pane at whichever card is open. Everything else is the same, and
   there is only one implementation of it. */
const bmModel=name=>(state.ed.d.models||[]).find(m=>m.name===name)||state.ed.d.models[0];
function bmCvHost(name,gui,redraw){
  const e=state.ed,m=bmModel(name);
  const guiId=gui||'bmGui', paint=redraw||renderBmdbEditor;
  return {kind:'bmdb', mod:e.mod, id:m.name,
    where:'data/unit_models/battle_models.modeldb',
    // the same ModelEdit the save sends, minus the parts that are not text in
    // this entry (imported files, folder moves) - the pane can only show text
    edits:()=>{const me=(state.ed.mEdits[m.name])||{};
      return {paths:me.paths||{}, new_name:me.new_name||''};},
    adopt:cv=>{
      // The whole card is rebuilt from the re-read text - typing can add or drop
      // a faction record, which patching slot by slot would not survive. What
      // the card knows and the entry does not (who else uses it, which EDU slot
      // points here) is carried across.
      if(!cv.detail)return;
      const s=state.ed,i=(s.d.models||[]).findIndex(x=>x.name===m.name);
      if(i<0)return;
      const was=s.d.models[i];
      s.d.models[i]=Object.assign(cv.detail,
        {slots:was.slots, used_by:was.used_by, shared:was.shared});
      // box edits are now folded into the text and must not be applied twice
      const me=s.mEdits[was.name];
      if(me){me.paths={}; me.defaults={}; me.faction_paths={}; me.factions=null;}},
    refreshGui:()=>{paint(); cvBindHover(bmCvOf(m.name),document.getElementById(guiId));},
    label:el=>bmCvLabel(el,m.name), find:l=>bmCvFind(l,guiId)};
}
// whichever live view is pointed at this entry - the BMDB dialog's or the unit
// editor's Models tab
const bmCvOf=name=>{const e=state.ed;
  return (e.mcv&&e.mcvName===name)?e.mcv:e.cv;};
// The boxes already carry what they edit: a LOD mesh its span index, a texture
// its faction and kind. Both are exactly how entry_spans labels its lines.
function bmCvLabel(el,name){
  if(!el||!el.closest)return '';
  const idx=el.closest('[data-i]');
  if(idx&&idx.dataset.entry)return 'path#'+idx.dataset.i;
  const fac=el.closest('[data-fac]');
  if(fac)return tt('bmdb.fac_label',{f:fac.dataset.f,kind:fac.dataset.kind});
  // a default box stands for that kind in EVERY faction record
  const def=el.closest('[data-def]');
  if(def){
    const m=bmModel(name),k=def.dataset.kind;
    return (m.factions||[]).map(f=>tt('bmdb.fac_label',{f,kind:k}));
  }
  const nm=el.closest('[data-rename]');
  return nm?'name':'';
}
function bmCvFind(label,guiId){
  const root='#'+(guiId||'bmGui');
  const m=/^path#(\d+)$/.exec(label);
  if(m)return [...document.querySelectorAll(`${root} [data-i="${m[1]}"]`)];
  const f=/^fac:([^:]*):(.+)$/.exec(label);
  if(f)return [...document.querySelectorAll(
    `${root} [data-f="${cssq(f[1])}"][data-kind="${cssq(f[2])}"]`)];
  if(label==='name')return [...document.querySelectorAll(`${root} [data-rename]`)];
  return [];
}

function renderBmdbEditor(){
  const e=state.ed,m=e.d.models[0];
  document.getElementById('modal').innerHTML=`
    <h2>${tt('bmdb.battle_model')} <span class="pill">${esc(e.mod)}</span></h2>
    <div class="ehead">
      <button onclick="openFactionModels()">${tt('charmodels.title')}</button>
      <div><div class="nm" style="font-family:ui-monospace,Consolas,monospace">${esc(m.name)}</div>
        <div class="count">${tt('bmdb.lods_faction_skins_used_by',{lods:ttN('bmdb.lod_count',m.lods.length),skins:ttN('bmdb.faction_skin_count',m.factions.length),used_by:m.used_by.length?tt('bmdb.used_by',{used_by_n:m.used_by.length}):`<span class="w-warn">${tt('bmdb.referenced_by_nothing_2')}</span>`})}</div></div>
    </div>
    <div class="cvsplit${e.cv?'':' off'}" style="padding:0 14px">
      <div id="bmGui">${cmUsersHtml(e.characters,e.characterHorse)}<div class="mbody" id="edBody" style="padding:0"></div></div>
      ${e.cv?`<div id="bmCodeCol" style="padding-top:12px">${cvHtml(e.cv)}</div>`:''}
    </div>
    <div class="foot">
      <span id="edDirtyNote"></span>
      ${tt('bmdb.ctrl_z_undo_ctrl_y_redo',{bmCvToggleHtml:bmCvToggleHtml(),cleanerBoxHtml:cleanerBoxHtml()})}
      <button onclick="closeModal()">${tt('common.close')}</button>
      <button onclick="edPreview()">${tt('common.probe')}</button>
      <button class="primary" onclick="edSave()">${tt('common.save_changes')}</button>
    </div>`;
  edRenderTab();
  if(e.cv){cvWire(e.cv); cvBindHover(e.cv,document.getElementById('bmGui'));}
}

/* ---- who uses this entry ----
   Closed by default and only counted in the header: an entry a hundred units
   share would otherwise push the thing you came to edit off the screen. Opened,
   every user is a card with its own icon, and clicking one opens that unit in a
   new browser tab - so following "this model is also used by X" never costs you
   the edits in the tab you are in. */
function edUsersOpen(){ return !!(state.ed&&state.ed.usersOpen); }
function edToggleUsers(){ state.ed.usersOpen=!edUsersOpen(); edRenderTab(); }
function edUsersFilter(v){ state.ed.usersQ=v; edRenderTab(); }
function edEntryUsers(m){
  if(!m)return '';
  const all=m.used_by||[];
  const q=((state.ed.usersQ)||'').trim().toLowerCase();
  const index=Object.fromEntries(((state.data&&state.data.units)||[]).map(u=>[u.type.toLowerCase(),u]));
  const rows=all.filter(w=>!q||w.toLowerCase().includes(q));
  return `<div class="bsec edusers"><h4>
      <button class="usertog" onclick="edToggleUsers()">${tt('bmdb.used_by_2',{edUsersOpen:edUsersOpen()?'▾':'▸'})} <span class="n">${all.length}</span></button>
      ${all.length?`<span class="count">${tt('bmdb.every_unit_mount_and_file_that')}</span>`
                  :`<span class="count w-warn">${tt('bmdb.nothing_in_the_mod_references_it')}</span>`}
      ${edUsersOpen()&&all.length>8?`<input class="mini" style="margin-left:auto;max-width:200px"
        placeholder="${ttA('bmdb.filter')}" value="${esc(state.ed.usersQ||'')}"
        oninput="edUsersFilter(this.value)">`:''}</h4>
    ${edUsersOpen()&&all.length?`<div class="usergrid">${rows.map(w=>{
      const other=/^(mount|file):/.test(w);
      const u=index[w.toLowerCase()];
      return `<div class="ucell ${other?'plain':''}"
        ${other?'':ttTitle('bmdb.onclick_openunittab_title_open_in_a',{x:q1(esc(w)),x2:esc(w)})}>
        ${other?`<div class="ic none">${tt('common.none')}</div>`
               :`<img loading="lazy" onerror="iconRetry(this)" src="${iconUrl(state.ed.mod,w)}" alt="">`}
        <div class="un">${esc(u?u.name:short(w))}</div>
        <div class="ut">${esc(other?w.split(':')[0]:(u?(u.kind||u.category||w):w))}</div>
      </div>`;}).join('')||`<span class="count">${tt('common.nothing_matches')}</span>`}</div>`:''}
  </div>`;
}
const short=w=>w.replace(/^(mount|file):/,'');

/* ======================= 🛡 FACTION OWNERSHIP =======================
   A modeldb entry carries one texture record per faction, and the game reads
   the record for the faction whose army is on the field. An entry with no
   record for a faction that fields a unit drawn with it is a unit that does not
   show up right for that faction - and it is invisible in every file, because
   nothing in the EDU or the modeldb says the two lists have to agree.

   So this is that comparison, mod-wide, in two flavours a modder actually
   wants. Both are the same dialog and the same write; they differ in one
   question - which factions an entry SHOULD have a record for:

     * **Fix ownership** takes the answer from the units: every faction that
       owns a unit whose `soldier`, `officer` or `armour_ug_models` names this
       entry. Small, targeted and the honest reading of "this is missing".
     * **All factions** takes it from the roster: every faction the mod has.
       The blunt one, for a model meant to be usable by anybody. It is a much
       bigger write and the dialog says so in megabytes before you press it,
       because M2TW loads the whole modeldb into memory and that ceiling is the
       reason 🧹 Clean up BMDB exists.

   Nothing is ever REMOVED from a faction list here: the value handed to the
   planner is `current + missing`, so the write can only append. It goes through
   `edit.plan_bmdb` - the same engine as the model card's own faction checklist
   - so the backup, the undo record and the guards are the ones that already
   exist rather than new ones. */
const OWN_MODES={
  units:{icon:'🛡', title:tt('bmdb.fix_faction_ownership'),
         short:tt('bmdb.the_factions_their_units_are_owned')},
  all:  {icon:'🌐', title:tt('bmdb.give_every_model_every_faction'),
         short:tt('bmdb.every_faction_in_the_mod')}};

async function openOwnership(mode){
  const modal=document.getElementById('modal');
  modal.className='modal wide';
  overlay.classList.add('open');
  const job=newJob();
  let a;
  try{ a=await runJob(job,`${OWN_MODES[mode].icon} ${OWN_MODES[mode].title}`,
        tt('bmdb.reading_battle_models_modeldb_the_faction'),
        ()=>api.get(`/api/bmdb/ownership?mod=${enc(state.src)}&mode=${enc(mode)}&job=${enc(job)}`)); }
  catch(e){ a={error:''+e}; }
  if(a.error){ modal.innerHTML=`<h2>${esc(OWN_MODES[mode].title)}</h2>
    <div class="mbody w-bad">${esc(a.error)}</div>
    <div class="foot"><button onclick="closeModal()">${tt('common.close')}</button></div>`; return; }
  state.own={a,mode,
    // Ticked by default: every row is a record the entry is missing, which is a
    // fact about the file rather than a judgement - the same reason the BMDB
    // cleanup pre-ticks the entries nothing references.
    picked:new Set(a.rows.map(r=>r.entry)),
    plan:null};
  resetPlace();
  renderOwnership();
}

/* Switching mode re-runs the scan rather than filtering the one already here:
   the two ask different questions of the mod, and half an answer to the other
   one is worse than making you wait three seconds. */
function ownMode(mode){ if(state.own&&state.own.mode!==mode) openOwnership(mode); }

function renderOwnership(){
  const o=state.own,a=o.a,def=OWN_MODES[o.mode];
  const grow=a.modeldb_bytes?a.bytes/a.modeldb_bytes:0;
  const heavy=grow>=0.25;                 // a quarter bigger is worth stopping for
  document.getElementById('modal').innerHTML=`
    <h2>${def.icon} ${esc(def.title)} <span class="pill">${esc(a.mod)}</span></h2>
    <div class="mbody">
      <div class="ownmodes">
        ${Object.entries(OWN_MODES).map(([k,d])=>`<button class="${k===o.mode?'on':''}"
          onclick="ownMode('${k}')">${d.icon} ${esc(d.title)}</button>`).join('')}
      </div>
      <div class="count" style="margin:8px 0 10px">${tt('bmdb.every_entry_gets_a_texture_record',{short:esc(def.short)})}</div>

      ${!a.has_roster?`<div class="warnbox">${tt('bmdb.this_mod_has_no_readable_descr')}</div>`:''}

      <div class="sum">
        <div class="srow shead"><span class="sicon">${def.icon}</span><span class="stext">
          ${tt('bmdb.of_entries_are_short_of_a',{row_count:a.row_count,entry_count:a.entry_count})}</span></div>
        <div class="srow"><span class="sicon">+</span><span class="stext">
          ${tt('bmdb.records_to_add_across_slots',{records:ttN('bmdb.record_count',a.added_records),slots:ttN('bmdb.faction_slot_count',a.slot_count)})}</span></div>
        <div class="srow ${heavy?'warn':''}"><span class="sicon">${heavy?'!':'📦'}</span>
          <span class="stext">${tt('bmdb.battle_models_modeldb_grows_by_about',{x:MB(a.bytes),x2:a.modeldb_bytes?tt('bmdb.from_to_its_size',{x:MB(a.modeldb_bytes),x2:MB(a.modeldb_bytes+a.bytes),grow:(1+grow).toFixed(1)}):'',x3:heavy?tt('bmdb.m2tw_loads_the_whole_file_into'):'.'})}</span></div>
        ${a.covered?`<div class="srow"><span class="sicon">✓</span><span class="stext">
          ${ttN('bmdb.entries_already_have_every_record',a.covered,{mode:o.mode==='all'?tt('bmdb.the_roster_asks_for'):tt('bmdb.their_units_need')})}</span></div>`:''}
        ${a.no_unit?`<div class="srow"><span class="sicon">·</span><span class="stext">
          ${ttN(o.mode==='units'?'bmdb.entries_drawn_for_no_unit_units_mode':'bmdb.entries_drawn_for_no_unit',a.no_unit)}</span></div>`:''}
        ${a.no_records?`<div class="srow warn"><span class="sicon">!</span><span class="stext">
          ${ttN('bmdb.entries_no_texture_record',a.no_records)}</span></div>`:''}
      </div>

      ${a.unknown_ownership.length?`<fieldset class="assetconf" style="margin-top:10px">
        <legend class="w-warn">${tt('bmdb.ownership_tokens_that_are_not_faction')}</legend>
        <div class="count">${tt('bmdb.these_appear_on_a_units_ownership')}</div>
        <div class="flist" style="margin-top:6px">${a.unknown_ownership.map(x=>`<div class="frow">
          <span class="fp">${esc(x.faction)}</span>
          <span class="fs">${ttN('bmdb.units_list',x.count,{units:esc(x.units.join(', ')),x:x.count>x.units.length?' …':''})}</span></div>`).join('')}</div>
      </fieldset>`:''}

      ${a.row_count?`<div class="clbar" style="margin-top:12px">
          <button onclick="ownAll(true)">${tt('common.select_all')}</button>
          <button onclick="ownAll(false)">${tt('common.none_2')}</button>
          <span class="count" id="ownCount">${ownCountText()}</span></div>
        <div class="cllist">${a.rows.map(ownRowHtml).join('')}</div>
        ${a.row_count>a.rows.length?`<div class="count">${tt('bmdb.and_more_not_listed_select_all',{n:a.row_count-a.rows.length})}</div>`:''}`
       :`<div class="count" style="margin-top:10px">${tt('bmdb.nothing_to_add_every_entry_already')} `
        +esc(def.short)+'. 🎉</div>'}
      <div id="ownPreview"></div>
    </div>
    <div class="foot">
      <button onclick="closeModal()">${tt('common.close')}</button>
      <button onclick="ownPreview()" ${a.row_count?'':'disabled'}>${tt('common.probe')}</button>
      <button class="primary" onclick="ownApply()" ${a.row_count&&a.has_roster?'':'disabled'}>
        ${tt('bmdb.add_the_missing_records')}</button>
    </div>`;
}
function ownRowHtml(r){
  const o=state.own;
  return `<div class="clrow">
    <input type="checkbox" ${o.picked.has(r.entry)?'checked':''}
      onchange="ownPick('${q1(esc(r.entry))}',this.checked)">
    <div class="grow"><span class="nm">${esc(r.entry)}</span>
      <span class="badge">${tt('bmdb.has',{have:r.have})}</span>
      <div class="sub">+ ${r.missing.map(f=>`<code>${esc(f)}</code>`).join(' ')}</div>
      ${r.used_by.length?`<div class="sub">${tt('bmdb.drawn_for',{used_by:esc(r.used_by.slice(0,4).join(', ')),used_by2:r.used_by.length>4?tt('bmdb.more_2',{used_by:r.used_by.length-4}):''})}</div>`
       :`<div class="sub count">${tt('bmdb.no_unit_is_drawn_with_it')}</div>`}
    </div>
    <span class="count">+${MB(r.bytes)}</span></div>`;
}
function ownCountText(){
  const o=state.own;
  const bytes=o.a.rows.reduce((n,r)=>n+(o.picked.has(r.entry)?r.bytes:0),0);
  return tt('bmdb.ticked_about',{picked_n:o.picked.size,row_count:o.a.row_count,x:MB(bytes)});
}
// Only the header count is repainted on a tick - the checkbox already shows its
// own new state, and a mod can have 1500 rows here.
function ownPick(name,on){
  on?state.own.picked.add(name):state.own.picked.delete(name);
  ownStale();
  const el=document.getElementById('ownCount'); if(el)el.textContent=ownCountText();
}
function ownAll(on){
  const o=state.own;
  // `null` means "every entry the server finds", which is not the same as the
  // rows on screen when the list was capped - that is the whole reason the
  // payload can say "all" rather than naming them.
  o.picked=new Set(on?o.a.rows.map(r=>r.entry):[]);
  o.allRows=on;
  document.querySelectorAll('.cllist input[type=checkbox]').forEach(cb=>{cb.checked=on;});
  ownStale();
  const el=document.getElementById('ownCount'); if(el)el.textContent=ownCountText();
}
function ownStale(){const b=document.getElementById('ownPreview');
  if(b&&state.own.plan){state.own.plan=null;b.innerHTML='';}}
function ownPayload(){
  const o=state.own;
  const all=o.allRows!==false&&o.picked.size===o.a.rows.length;
  return {mod:o.a.mod, mode:o.mode,
    // Everything ticked and the list was not narrowed: send no `entries` at all,
    // so the server works on every entry it finds rather than on the capped page.
    ...(all?{}:{entries:[...o.picked]})};
}
async function ownPreview(){
  const box=document.getElementById('ownPreview'); if(!box)return null;
  box.innerHTML=`<div class="preview">${tt('common.planning')}</div>`;
  const r=await api.post('/api/bmdb/ownership_plan',ownPayload());
  if(r.error){box.innerHTML=`<div class="preview w-bad">${esc(r.error)}</div>`;return null;}
  state.own.plan=r;
  box.innerHTML=ownPlanHtml(r); return r;
}
/* The edit planner reports one line per entry, and this is a job that touches a
   thousand of them - so the plan box shows the shape and a sample rather than
   every line. The full list is in `config/server.log`, which is where a job this
   size belongs anyway. */
function ownPlanHtml(r){
  const p=r.plan||{},ch=p.changes||[];
  const li=(cls,items)=>(items||[]).slice(0,12).map(x=>`<div class="srow ${cls}"><span class="sicon">${
      cls==='bad'?'✗':'!'}</span><span class="stext">${esc(x)}</span></div>`).join('');
  return `<div class="sum" style="margin-top:10px">
    <div class="srow shead"><span class="sicon">✎</span><span class="stext">${tt('common.what_this_writes')}</span></div>
    <div class="srow"><span class="sicon">·</span><span class="stext">
      ${ttN('bmdb.entries_in_modeldb',r.entries||0)}</span></div>
    ${ch.slice(0,8).map(x=>`<div class="srow"><span class="sicon">·</span>
      <span class="stext">${esc(x)}</span></div>`).join('')}
    ${ch.length>8?`<div class="srow"><span class="sicon">·</span><span class="stext">
      <i>${tt('bmdb.and_more_listed_in_full_in',{ch:ch.length-8})}</i>
      </span></div>`:''}
    ${li('warn',p.warnings)}${li('bad',p.errors)}</div>`;
}
async function ownApply(){
  const o=state.own,a=o.a;
  const r=o.plan||await ownPreview();
  if(!r)return;
  const p=r.plan||{};
  if((p.errors||[]).length){toast(p.errors[0]);return;}
  if(!r.entries){toast(tt('bmdb.nothing_to_add'));return;}
  const bytes=a.rows.reduce((n,x)=>n+(o.picked.has(x.entry)?x.bytes:0),0);
  if(!confirm(ttN('bmdb.add_missing_records_confirm',r.entries,{mod:a.mod,size:MB(bytes)})))return;
  const job=newJob();
  const res=await runJob(job,`${OWN_MODES[o.mode].icon} ${esc(OWN_MODES[o.mode].title)}`,
    ttN('bmdb.adding_missing_records',r.entries,{mod:esc(a.mod)}),
    ()=>api.post('/api/bmdb/ownership_apply',{...ownPayload(),job}));
  if(res.error){toast(tt('bmdb.could_not_add_records_reason',{error:res.error}));renderOwnership();return;}
  toast(ttN('bmdb.entries_given_missing_records',res.entries),5200);
  // The list was built from a scan taken BEFORE the write, so it now describes a
  // file that has changed - re-run rather than leave rows up inviting a second go.
  state.bmdb=null;
  loadBmdb();
  await openOwnership(o.mode);
}
