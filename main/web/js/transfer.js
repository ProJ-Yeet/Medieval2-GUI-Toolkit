/* transfer.js - Unit Transfer mode: the composer, base/replace, conflict
   resolution, the asset and icon resolvers, and batch transfers

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* ---------- per-unit config ---------- */
function cfgFor(type){
  if(!state.cfg[type]) state.cfg[type]={include_officers:true,include_mount:true,include_crew:true,include_projectile:true,include_engine:true,engine_conflict:'use_existing',
    // How the unit lands in the destination - see setMode(). 'base_type' is the
    // destination unit the 'base' and 'replace' modes both lean on (the stat
    // donor / the unit being rewritten); '' while the mode is 'new'.
    mode:'new',import_card:false,import_info_card:false,
    // 'models' mode: which of the unit's battle-model entries to import. null =
    // all of them, which is what a freshly-opened list is ticked as.
    models_only:null,
    base_type:'',soldier_from:(state.settings&&state.settings.soldier_from_base)?'base':'source',
    officer_from:'source',mount_from:'source',crew_from:'source',upgrade_from:'source',
    // "Port + base animations" for the mount / officers: bring the source's own
    // models across and take only their animations from the base's (fromBasePanel)
    import_mount_with_base:true,import_officers_with_base:true,
    // 83: "bring its animations" - a skeleton this mod's packs lack comes out of
    // the source's packs with its animations, appended, nothing unpacked
    bring_animations:true,
    // 84: with them, the loose .cas files and descr_skeleton.txt blocks a pack
    // rebuild reads, so the unit survives one
    keep_rebuildable:true,
    field_overrides:{},on_conflict:'rename',new_type:'',new_dictionary:'',
    // null, not '': conflictUI prefills it with the source's own name the first
    // time it draws, and an empty string is a name the user cleared on purpose
    new_name:null,
    make_mercenary:false,merc_icons:false,exclude_models:[],
    asset_conflict:'mod_folder',asset_reroute_dir:'',icon_conflict:'use_existing',
    // voice: 'base' (copy the base unit's barks - the default), 'unit' (copy some
    // other destination unit's), 'none'. snd_accent/snd_class only filter the
    // donor list; the accent/class actually written are always the donor's.
    sound_mode:'base',sound_donor:'',snd_accent:'',snd_class:'',
    // where the unit's block is written: 'auto' mirrors the source unit (an EOP
    // unit stays one), 'eop' forces an M2TWEOP unit file, 'edu' forces the EDU
    eop_target:'auto',
    // 92d: a banner the destination has not got - 'port' it, or 'swap' it
    banner_mode:'port',
    own_skins_only:false,
    set_recruitment:false,
    base_fac:'',_conflict:null,_fields:null,_orig:null,_fieldsKey:null,_inherited:null};
  return state.cfg[type];
}
/* ---- transfer mode ----------------------------------------------------------
   'new'     the unit arrives as its own EDU entry, with its own name and icons.
   'base'    same, but the stats/attributes/ownership/era are inherited from a
             destination unit - a new unit built on an existing one.
   'replace' the picked destination unit IS what gets written: its block is
             rewritten with this unit's models and nothing is added to the mod.
             It keeps its type, name, description, stats and cards; each stat can
             still be switched over one at a time with the B buttons below, and
             the cards have their own tick boxes.
   'models'  no unit at all: only the battle_models.modeldb entries this unit is
             drawn from, and the mesh/texture files they name. It is the mode for
             "I want this mod's ARMOUR, not its roster" - and for getting the
             models into the destination before anything is built on them. The
             dialog shrinks to the list of those entries and the folder question,
             because nothing else applies when no unit is written.
   'mount'   a narrower 'models': only the unit's mount - its descr_mount.txt
             block and the one battle-model entry that block names. For taking
             a mod's horses, camels or elephants without its riders. Everything
             'models' drops is dropped here too (isModels is true for both).
   'base' and 'replace' share one picker (`base_type`) because they ask the same question
   - which destination unit - and both are restricted to the SAME unit kind: a
   cavalry model in an infantry entry has neither the right stats nor the right
   animations. */
const modeOf=c=>c.mode||'new';
const isReplace=c=>modeOf(c)==='replace'&&!!c.base_type;
const isModels=c=>modeOf(c)==='models'||modeOf(c)==='mount';
const isMountOnly=c=>modeOf(c)==='mount';
// what the picked unit is called in prose, per mode
const donorRole=c=>modeOf(c)==='replace'?tt('transfer.replaced_unit'):tt('transfer.base_unit');
// The destination's voice bank, fetched once per destination mod. Needed to know
// whether a base unit HAS barks to copy, and to list the units that do.
async function ensureDestSnd(){
  if(!state.destSnd||state.destSnd.mod!==state.dst){
    try{ state.destSnd=await api.get('/api/sounds?mod='+enc(state.dst)); }
    catch(e){ state.destSnd={mod:state.dst,has_file:false,donors:[],accents:[],classes:[]}; }
  }
  return state.destSnd;
}
/* ---- the unit's own battle-model entries ('models' mode) -------------------
   The EDU names a model on its soldier line, on each officer line and in its
   armour-upgrade list, and the descr_mount.txt block its `mount` names points at
   one more. That set - with the FOLDER each entry's meshes and textures live in
   - is what "battle-model entries only" ticks off, and the folder is half the
   answer: importing an entry is importing the files it names, and the entry name
   never says where those are. Fetched once per (mod, unit) and kept, because the
   composer re-renders on every tick box. */
const CMP_MODEL_SEP=String.fromCharCode(0);   // same pair-key as edrecruit.js
const cmpModels={};   // mod + SEP + unit type -> [{name,slot,folders,…}]
const MODEL_SLOT={soldier:tt('transfer.soldier'),mount:tt('common.mount'),officer:tt('transfer.officer'),armour:tt('transfer.armour_upgrade')};
async function ensureUnitModels(type){
  const key=state.src+CMP_MODEL_SEP+type;
  if(!cmpModels[key]){
    try{
      const r=await api.get('/api/unit_models?mod='+enc(state.src)+'&type='+enc(type));
      cmpModels[key]=r.models||[];
    }catch(e){ cmpModels[key]=null; }   // null = the fetch failed, said so below
  }
  return cmpModels[key];
}
const unitModels=type=>cmpModels[state.src+CMP_MODEL_SEP+type];
/* Which entries are ticked. `models_only` null means "all of them" - the state a
   freshly-opened list is in - so it is only materialised once something is
   unticked, and an empty array really does mean none (which the planner refuses). */
function importedModels(c,list){
  return c.models_only===null||c.models_only===undefined
    ? (list||[]).filter(m=>m.found).map(m=>m.name)
    : c.models_only;
}
function toggleImportModel(name,on){
  const c=cfgFor(state.editing);
  const set=new Set(importedModels(c,unitModels(state.editing)).map(s=>s.toLowerCase()));
  if(on)set.add(name.toLowerCase()); else set.delete(name.toLowerCase());
  c.models_only=[...set];
  // keep the entry list (and the dialog) where it was scrolled to - a tick
  // used to throw both back to the top
  holdScroll(document.getElementById('modal'), renderComposer);
}
function allImportModels(on){
  const c=cfgFor(state.editing);
  c.models_only=on?null:[];
  holdScroll(document.getElementById('modal'), renderComposer);
}
/* Nothing ticked, with the list actually loaded.

   An empty `models_only` means "every entry" on the wire - that is the sensible
   default for a caller that just asks for the mode and names nothing - so the
   one reading it cannot be sent to the planner as-is: it would quietly import
   the lot. The composer is where the difference is known, so it is caught here,
   before the plan, in both the probe and the apply. */
function modelsPickEmpty(type){
  const c=cfgFor(type);
  if(!isModels(c)||isMountOnly(c)) return false;
  const list=unitModels(type);
  return !!list && importedModels(c,list).length===0;
}

/* ======================= THE 3D PREVIEW COLUMN =======================
   The same docked model viewer the unit editor and the BMDB browser carry, over
   the composer this time.

   A transfer is a decision about MODELS - which soldier entry crosses, whether
   the officers come with it, whether the destination unit being replaced is the
   right one to replace - and every one of those was being taken off a name in a
   dropdown. The viewer already paints into any element it is handed (`v3Mount`),
   so the model belongs beside the boxes that decide which model it is.

   What it offers that the editor's column does not is BOTH SIDES: the source
   unit's entries, and, once a base or replaced unit is picked, that unit's own
   entries out of the destination mod. "Is this the horse I meant to overwrite"
   is the question the replace mode exists to get wrong, and it is a question
   about two mods at once - so the picker groups the entries by where they come
   from and `v3Mount` is handed the mod each one belongs to.

   The three careful things are the editor column's three, for the same reasons:
   the canvas is DETACHED across a re-render rather than rebuilt (renderComposer
   runs on every tick box), there is only ever ONE viewer on the page, and
   folding the column pauses the draw loop without giving up the mesh. */

const CMP_PREV_HOST='cmpV3Host';
let cmpPrevNode=null;           // the column itself, kept across re-renders
let cmpPrevFolded=false;        // minimised: paused, still on the GPU
let cmpPrevWant={};             // per unit type, which entry was last picked

// On unless it has been turned off, like the editor's. The composer is where a
// wrong model costs the most, so it is not a panel you have to go and ask for.
const cmpPrevOn=()=>state.settings.transfer_preview!==false;
// A pipe, not the NUL the other pair-keys in this toolkit use: this one is
// written into an <option value> and an HTML parser turns a NUL into U+FFFD.
// Neither a mod folder name nor a battle-model entry name can contain one.
const CMP_PREV_SEP='|';
/* One unit's entries worth drawing.

   A unit that carries `armour_ug_models` is DRAWN from that list, one model per
   armour level, and the model on its `soldier` line is never seen - so it is
   dropped, unless it is also an upgrade model or an officer's. A unit with no
   upgrade list is the other way round: the soldier line IS what gets drawn.
   Same test the unit editor's column makes, off the fields the unit LIST
   carries rather than the editor's own payload. */
function cmpPrevOwn(u){
  const all=(u.models||[]).filter(Boolean);
  const ug=(u.armour_ug_models||[]).map(x=>x.toLowerCase());
  const sol=(u.soldier_model||'').toLowerCase();
  const off=(u.officers||[]).map(x=>x.toLowerCase());
  const drop=(ug.length&&sol&&!ug.includes(sol)&&!off.includes(sol))?sol:'';
  const keep=all.filter(n=>n.toLowerCase()!==drop);
  // …and the MEN before their officers, whatever order the EDU lists them in.
  // `model_names` reads the soldier line first and then the officers, so a unit
  // whose soldier line was dropped opens on its standard bearer - which is not
  // what anyone came to look at.
  const isOff=n=>off.includes(n.toLowerCase());
  return keep.filter(n=>!isOff(n)).concat(keep.filter(isOff));
}
function cmpPrevEntries(){
  const out=[],seen={};
  const push=(mod,role,list)=>(list||[]).forEach(n=>{
    const k=mod+CMP_PREV_SEP+n;
    if(!seen[k]){ seen[k]=1; out.push({mod,entry:n,role,key:k}); }
  });
  let u=state.data&&state.data.units.find(x=>x.type===state.editing);
  // the armour tiers as typed in the field editor, not as the file has them, so
  // a tier added or swapped is drawn straight away
  const fo=(cfgFor(state.editing).field_overrides||{}).armour_ug_models;
  if(u&&fo!==undefined){
    const ug=csv(fo);
    u=Object.assign({},u,{armour_ug_models:ug,
      models:[...new Set(ug.concat((u.models||[]).filter(n=>!(u.armour_ug_models||[]).includes(n))))]});
  }
  if(u)push(state.src,state.src===state.dst?tt('transfer.this_unit'):tt('transfer.role_from_mod',{mod:state.src}),cmpPrevOwn(u));
  const c=cfgFor(state.editing),b=baseUnitOf(c);
  if(b)push(state.dst,tt(isReplace(c)?'transfer.role_replacing_type':'transfer.role_base_type',{type:b.type}),cmpPrevOwn(b));
  return out;
}
function cmpPrevEntry(){
  const list=cmpPrevEntries(),want=cmpPrevWant[state.editing];
  return list.find(e=>e.key===want)||list[0]||null;
}

function cmpPrevDetach(){
  if(cmpPrevNode&&cmpPrevNode.parentNode)cmpPrevNode.parentNode.removeChild(cmpPrevNode);
}
function cmpPrevAttach(){
  const split=document.getElementById('cmpSplit');
  if(!split)return;
  if(!cmpPrevOn())return cmpPrevDrop();
  if(!cmpPrevNode){
    cmpPrevNode=document.createElement('aside');
    cmpPrevNode.className='edprev'+(cmpPrevFolded?' min':'');
    cmpPrevNode.id='cmpPrevCol';
    cmpPrevNode.innerHTML=`<div class="edprevbar" id="cmpPrevBar"></div>
      <div class="edprevbody" id="${CMP_PREV_HOST}"></div>`;
  }
  split.appendChild(cmpPrevNode);
  // folded to its bar it sizes itself, so the width is not ours to write
  if(cmpPrevFolded)cmpPrevNode.style.flex='';
  else splitInstall(split,cmpPrevNode,'v3_dock_px',340);
  cmpPrevBar();
  cmpPrevMount();
}
/* Give the column up entirely - the WebGL context, the draw loop and the node.
   Called when the composer closes and before anything else takes the modal
   over, because a paused canvas parked in a dialog that is gone is a leak. */
function cmpPrevDrop(){
  if(typeof v3!=='undefined'&&v3&&v3.host===CMP_PREV_HOST)v3Unmount();
  cmpPrevDetach();
  cmpPrevNode=null;
}
// The bar only - never the body, which is the canvas.
function cmpPrevBar(){
  const el=document.getElementById('cmpPrevBar');
  if(!el)return;
  const list=cmpPrevEntries(),cur=cmpPrevEntry();
  // grouped by where the entry comes from: with a base picked the list spans two
  // mods, and "which of these is the unit I am overwriting" has to be readable
  const roles=[];
  list.forEach(e=>{ if(!roles.includes(e.role))roles.push(e.role); });
  el.innerHTML=`<b>3D</b>
    ${list.length>1
      ? `<select title="${ttA('transfer.which_battle_model_entry_to_draw')}"
           onchange="cmpPrevPick(this.value)">${roles.map(r=>
           `<optgroup label="${esc(r)}">${list.filter(e=>e.role===r).map(e=>
             `<option value="${esc(e.key)}"${cur&&e.key===cur.key?' selected':''}>${
             esc(e.entry)}</option>`).join('')}</optgroup>`).join('')}</select>`
      : `<span class="count" title="${esc(cur?cur.entry:'')}">${
           esc(cur?cur.entry:tt('transfer.no_entry'))}</span>`}
    <span class="sp"></span>
    <button onclick="cmpPrevFull()" title="${ttA('transfer.full_screen_esc_comes_back')}">&#10530;</button>
    <button onclick="cmpPrevFold()" title="${cmpPrevFolded?tt('transfer.unfold_the_preview'):tt('transfer.fold_the_preview_away')}"
      >${cmpPrevFolded?'&#9656;':'&#9662;'}</button>
    <button onclick="cmpPrevHide()" title="${ttA('transfer.hide_the_preview_the_button_at')}">&#10005;</button>`;
}
async function cmpPrevMount(){
  const host=document.getElementById(CMP_PREV_HOST);
  if(!host)return;
  if(cmpPrevFolded){ v3Pause(true); return; }
  const e=cmpPrevEntry();
  if(!e){
    if(typeof v3!=='undefined'&&v3&&v3.host===CMP_PREV_HOST)v3Unmount();
    host.innerHTML=`<div class="empty">${tt('transfer.this_unit_names_no_battle_model')}</div>`;
    return;
  }
  v3Pause(false);
  await v3Mount(CMP_PREV_HOST,e.mod,e.entry);
}
/* Called when the armour tiers change in the field editor: draw the tier that
   changed, the way the Unit Editor's column does. */
let cmpPrevFollowT=0;
function cmpPrevFollowTiers(before,after){
  const was=csv(before||'').map(x=>x.toLowerCase()),now=csv(after||'').map(x=>x.toLowerCase());
  const fresh=now.find((n,i)=>was[i]!==n);
  if(fresh){ const hit=cmpPrevEntries().find(e=>e.entry.toLowerCase()===fresh&&e.mod===state.src);
    if(hit)cmpPrevWant[state.editing]=hit.key; }
  clearTimeout(cmpPrevFollowT);
  cmpPrevFollowT=setTimeout(()=>{ if(!cmpPrevNode)return; cmpPrevBar(); cmpPrevMount(); },150);
}
function cmpPrevPick(key){
  cmpPrevWant[state.editing]=key;
  cmpPrevBar();
  cmpPrevMount();
}
function cmpPrevFold(){
  cmpPrevFolded=!cmpPrevFolded;
  if(cmpPrevNode)cmpPrevNode.classList.toggle('min',cmpPrevFolded);
  // folded and unfolded in place rather than re-rendered (the canvas is live),
  // so the width and its grab bar are put right here
  const bar=document.querySelector('#cmpSplit > .splitbar');
  if(cmpPrevFolded){
    if(cmpPrevNode)cmpPrevNode.style.flex='';
    if(bar)bar.style.display='none';
  }else{
    if(bar)bar.style.display='';
    cmpPrevAttach();
  }
  cmpPrevBar();
  cmpPrevMount();
}
function cmpPrevHide(){
  cmpPrevDrop();
  state.settings.transfer_preview=false;
  api.post('/api/settings',{transfer_preview:false});
  renderComposer();
}
function cmpPrevShow(){
  state.settings.transfer_preview=true;
  api.post('/api/settings',{transfer_preview:true});
  renderComposer();
}
function cmpPrevFull(){
  const el=cmpPrevNode;
  if(!el)return;
  if(document.fullscreenElement)return document.exitFullscreen();
  if(cmpPrevFolded)cmpPrevFold();          // nothing to look at folded
  const go=el.requestFullscreen||el.webkitRequestFullscreen;
  if(!go){ toast(tt('common.this_browser_will_not_go_full'),3000); return; }
  Promise.resolve(go.call(el)).catch(e=>
    toast(tt('transfer.full_screen_was_refused',{reason:(e&&e.message)||e}),4000));
}

/* ---------- composer (single or batch) ---------- */
let composerList=[];
async function openComposer(types){
  composerList=types.slice(); state.editing=types[0];
  state.ed=null;                // the composer, not a unit editor, owns this dialog
  const m=document.getElementById('modal');
  // whatever the last composer left docked goes now: the modal is about to be
  // rewritten under it, and a paused canvas with no parent is a leaked context
  cmpPrevDrop();
  m.className='modal';
  m.innerHTML=`<h2>${tt('transfer.opening')}</h2><div class="mbody"><div class="count">${tt('common.reading')} `+
    esc(state.dst)+'…</div></div>';
  overlay.classList.add('open');
  // The overlay goes up first, so anything that throws between here and the
  // finished dialog used to leave a dimmed screen with nothing on it and no way
  // to tell whether the tool was working or dead. It says which, now.
  try{
    await ensureDest();         // needed for the unit-limit projection + base picker
    await ensureDestSnd();      // …and to know which destination units have barks
  }catch(e){
    if(isAborted(e)){closeModal();return;}
    m.innerHTML=`<h2>${tt('transfer.couldnt_open_the_transfer')}</h2>
      <div class="mbody"><div class="trnote w-warn">${docPoints(
        tt('transfer.reading_failed_so_there_is_nothing',{dst:esc(state.dst)}),
        [`<code>${esc(''+(e&&e.message||e))}</code>`,
         tt('transfer.nothing_has_been_written_yet_this'),
         tt('transfer.if_the_tool_is_no_longer')])}</div></div>
      <div class="foot"><button onclick="closeModal()">${tt('common.close')}</button>
        <button class="primary" onclick="openComposer(${JSON.stringify(types)})">${tt('common.retry')}</button></div>`;
    return;
  }
  undoReset();
  resetPlace();
  renderComposer();
}
async function renderComposer(){
  const batch=composerList.length>1;
  const type=state.editing; const u=state.data.units.find(x=>x.type===type);
  const c=cfgFor(type);
  const m=document.getElementById('modal');
  const strip = batch ? `<div class="batchstrip">${composerList.map(t=>{const cc=cfgFor(t);
      const bimg=cc.base_type?`<img onerror="iconRetry(this)" src="${iconUrl(state.dst,cc.base_type)}">`:'';
      return `<div class="bchip ${t===type?'sel':''}" onclick="switchUnit('${q1(esc(t))}')">
        <img onerror="iconRetry(this)" src="${iconUrl(state.src,t)}"><div class="t">${esc(t)}</div>
        <div class="base">${isMountOnly(cc)?tt('transfer.mount_only')
          :isModels(cc)?tt('transfer.models_only')
          :!cc.base_type?tt('transfer.new_unit')
          :(isReplace(cc)?tt('transfer.replaces'):tt('transfer.base'))+esc(cc.base_type)}</div></div>`;}).join('')}</div>` : '';
  // a Rome unit rides and shoots what romeUI below picks out of this mod
  const rome=romePort(), noRome=rome?'display:none;':'';
  const hasOff=u.officers.length>0, hasMount=!!u.mount&&!rome, hasCrew=!!(u.crew&&u.crew.length);
  const proj=rome?[]:u.projectiles||[]; const hasProj=proj.length>0;
  // siege engine: descr_engines.txt entry + its skeletons/meshes/baked textures
  const eng=u.engine||u.mounted_engine||''; const hasEng=!!eng;
  const engMounted=!u.engine&&!!u.mounted_engine;
  const engGroups=u.engine_groups||[];
  // a mounted engine has no model groups - its `class` names the descr_engine_skeleton entry
  const engClass=engMounted?(u.engine_class||''):'';
  // a group supplied by the base - or kept by the unit being replaced - makes its
  // "include the source's" box moot
  const rep=isReplace(c);
  // "battle-model entries only": no unit is written, so every panel that
  // describes one goes - the include boxes, the engine, the voice, the mercenary
  // flags and the field editor all answer questions about a unit that will not
  // exist. What is left is the entry list and the folder the files land in.
  const mo=isModels(c);
  // fetched once per unit, and the composer redrawn when it lands - the dialog is
  // never held up for it, and modelsFieldset says "Reading…" until then
  if(mo&&unitModels(type)===undefined) ensureUnitModels(type).then(()=>{
    if(state.editing===type&&isModels(cfgFor(type))) renderComposer();});
  const kw=rep?'(kept)':tt('transfer.from_base');           // why a group's box is greyed out
  const insteadMsg=n=>rep?tt('transfer.keeping_s_own',{x:esc(n)}):tt('transfer.using_s_instead',{x:esc(n)});
  const crwBase=c.crew_from==='base'&&!!c.base_type;
  /* "Port + base animations" is `<group>_from = base` plus the import flag: the
     source's own models come across (own modeldb entry, own descr_mount.txt
     block) and only their animation records are the base's, which is the one
     part of them the destination can be missing. So that case is NOT a group
     taken from the base, and its include box stays live. */
  const bU=baseUnitOf(c);
  const mntChoice=c.mount_from==='base'&&!!c.base_type&&hasMount&&!!(bU&&bU.mount);
  const mntImport=mntChoice&&c.import_mount_with_base!==false;
  const mntBase=c.mount_from==='base'&&!!c.base_type&&!mntImport;
  const offChoice=c.officer_from==='base'&&!!c.base_type&&hasOff&&!!(bU&&bU.officers.length);
  const offImport=offChoice&&c.import_officers_with_base!==false;
  const offBase=c.officer_from==='base'&&!!c.base_type&&!offImport;
  // projectile physics live in stat_pri/stat_sec, which the base supplies wholesale,
  // so with a base the projectile is the base's (already in dest) and porting is moot
  const projBase=!!c.base_type;
  const offOn=hasOff&&!offBase, mntOn=hasMount&&!mntBase, crwOn=hasCrew&&!crwBase;
  const projOn=hasProj&&!projBase;
  // the engine is named by the `engine` field, which the base supplies when the
  // crew group is taken from it
  const engBase=crwBase; const engOn=hasEng&&!engBase;
  const sameMod=state.src===state.dst;      // edit mode's "new unit from this one"
  // the guided field editor lays its boxes out in rows - give it the same room
  // the unit editor gets, instead of the default 640px dialog. So does the 3D
  // column: a model squeezed beside a 640px dialog is not a model you can read.
  m.className=(cmpPrevOn()||gfMode()==='guided')?'modal wide':'modal';
  // The preview is a live WebGL canvas holding a mesh that took a moment to
  // fetch, so it is DETACHED here and appended again below (see cmpPrevAttach).
  // renderComposer runs on every tick box; rewriting the modal around it would
  // take the context with it and refetch the model each time.
  cmpPrevDetach();
  m.innerHTML=`<h2>${batch?tt('transfer.batch_transfer_units',{composerList_n:composerList.length})
      :sameMod?tt('transfer.new_unit_from',{name:esc(u.name)})
      :rep?tt('transfer.replace_with',{base_type:esc(c.base_type),name:esc(u.name)})
      :isMountOnly(c)?tt('transfer.import_s_mount',{name:esc(u.name)})
      :mo?tt('transfer.import_s_battle_models',{name:esc(u.name)})
      :tt('transfer.transfer',{name:esc(u.name)})} <span class="pill">${
      sameMod?'in '+esc(state.src):esc(state.src)+' → '+esc(state.dst)}</span>
     ${cmpPrevOn()?'':`<button class="edprevon" onclick="cmpPrevShow()"
       title="${ttA('transfer.draw_this_units_battle_model_beside')}">${tt('transfer.3d_preview')}</button>`}</h2>
   <div class="edsplit" id="cmpSplit">
    <div class="edmain">
     <div class="mbody">
     ${unitLimitBanner()}
     ${strip}
     <div style="display:flex;gap:12px;align-items:center;margin-bottom:10px">
       <img class="baseimg" src="${iconUrl(state.src,type)}">
       <div><b>${esc(u.name)}</b><div class="count">${esc(type)} · ${esc(u.kind||u.category||'?')}/${esc(u.class||'?')}</div>
         ${hasProj?`<div class="projline">${tt('transfer.projectile',{proj:proj.map(p=>`<span class="chip">${esc(p)}</span>`).join('')})}</div>`:''}
         ${hasEng?`<div class="projline">${tt('transfer.siege_engine',{eng:esc(eng),engMounted:engMounted?`<span class="count"> ${tt('common.mounted')}</span>`:'',engGroups:engGroups.length?`<span class="count"> · ${engGroups.map(esc).join(' / ')}</span>`:'',engClass:engClass?`<span class="count"> ${tt('transfer.class',{engClass:esc(engClass)})}</span>`:''})}</div>`:''}</div>
     </div>
     ${sameMod?'':`${projOn&&!mo?(modIsM2ex(state.dst)?`<div class="count">${tt('transfer.projectile_effects_m2ex',{dst:esc(state.dst)})}</div>`
       :`<div class="warnbox">${tt('transfer.projectile_effects_arent_imported_the_definition',{dst:esc(state.dst)})}
         <label class="chk" style="display:block;margin-top:6px"><input type="checkbox" id="optFx" ${c.import_effects?'checked':''}> ${tt('transfer.projectile_effects_bring_anyway',{dst:esc(state.dst)})}</label></div>`):''}
     ${mo?'':`<fieldset><legend>${tt('transfer.include_secondary_models')}</legend>
       <label class="chk${offOn?'':' off'}"><input type="checkbox" id="optOff" ${offOn&&c.include_officers?'checked':''} ${offOn?'':'disabled'}> ${tt('transfer.officers',{x:!hasOff?`(${tt('common.none')})`:offBase?kw:`(${u.officers.length})`})}</label>
       <label class="chk${mntOn?'':' off'}" style="${noRome}margin-left:12px"><input type="checkbox" id="optMount" ${mntOn&&c.include_mount?'checked':''} ${mntOn?'':'disabled'}> ${tt('transfer.mount',{x:!hasMount?` (${tt('common.none')})`:mntBase?' '+kw:` (${esc(u.mount)})`})}</label>
       <label class="chk${crwOn?'':' off'}" style="margin-left:12px"><input type="checkbox" id="optCrew" ${crwOn&&c.include_crew?'checked':''} ${crwOn?'':'disabled'}> ${tt('transfer.crew',{x:!hasCrew?` (${tt('common.none')})`:crwBase?' '+kw:` (${u.crew.length})`})}</label>
       <label class="chk${projOn?'':' off'}" style="${noRome}margin-left:12px"><input type="checkbox" id="optProj" ${projOn&&c.include_projectile?'checked':''} ${projOn?'':'disabled'}> ${tt('transfer.projectile_2',{x:!hasProj?` (${tt('common.none')})`:projBase?' '+kw:` (${proj.map(esc).join(', ')})`})}</label>
       <label class="chk${engOn?'':' off'}" style="${noRome}margin-left:12px"><input type="checkbox" id="optEngine" ${engOn&&c.include_engine!==false?'checked':''} ${engOn?'':'disabled'}> ${tt('transfer.siege_engine_2',{x:!hasEng?` (${tt('common.none')})`:engBase?' '+kw:` (${esc(eng)})`})}</label>
       ${hasOff?`<div class="optnames">${tt('transfer.officers_2',{x:offBase?`<span class="frombase">${insteadMsg(c.base_type)}</span>`:modelChecks(u.officers,offOn,c),x2:offImport?`<span class="frombase">${tt('transfer.brought_across_animated_like_where_lacks',{x:esc(bU.officers[0]),dst:esc(state.dst)})}</span>`:''})}</div>`:''}
       ${hasMount?`<div class="optnames">${tt('transfer.mount_2',{mount:esc(u.mount),x:mntBase?`<span class="frombase">${insteadMsg(c.base_type)}</span>`
         :mntImport?`<span class="frombase">${tt('transfer.brought_across_animated_like_where_lacks_2',{mount:esc(bU.mount),dst:esc(state.dst)})}</span>`:''})}</div>`:''}
       ${mntImport?`<div class="count" style="margin-left:22px">
           <code>${esc(u.mount)}</code> ${tt('transfer.is_added_to_s_descr_mount',{dst:esc(state.dst),mount:esc(bU.mount)})}</div>`:''}
       ${hasCrew?`<div class="optnames">${tt('transfer.crew_2',{x:crwBase?`<span class="frombase">${insteadMsg(c.base_type)}</span>`:modelChecks(u.crew,crwOn,c)})}</div>`:''}
       ${hasProj?`<div class="optnames">${tt('transfer.projectile_3',{proj:proj.map(o=>`<span class="chip">${esc(o)}</span>`).join(''),x:projBase?`<span class="frombase">${tt('transfer.stats_its_projectile',{x:insteadMsg(c.base_type)})}</span>`:projEffects()})}</div>`:''}
       ${hasEng?`<div class="optnames">${tt('transfer.siege_engine_3',{eng:esc(eng),x:engBase?`<span class="frombase">${insteadMsg(c.base_type)}</span>`:engMounted?tt('transfer.added_to_descr_mounted_engines_txt',{engClass:engClass?tt('transfer.its_class_descr_engine_skeleton_txt',{engClass:esc(engClass),dst:esc(state.dst)}):''}):tt('transfer.added_to_descr_engines_txt_descr')})}</div>`:''}
       <div class="count" style="margin-top:5px">${tt('transfer.an_unticked_group_keeps_its_source',{dst:esc(state.dst),rep:rep?`“${esc(c.base_type)}”`:tt('transfer.the_base')})}</div>
     </fieldset>`}
     ${engOn&&c.include_engine!==false&&!mo?`<fieldset><legend>${tt('transfer.siege_engine_4')} <code>${esc(eng)}</code></legend>
       <div class="count">${tt(engMounted?'transfer.copied_block_mounted':engGroups.length?'transfer.copied_block_with_groups':'transfer.copied_block_plain',{file:engMounted?'descr_mounted_engines.txt':'descr_engines.txt',groups:engGroups.length?ttN('transfer.model_group_list',engGroups.length,{groups:engGroups.map(esc).join(', ')}):''})}</div>
       ${engMounted?`<div class="count" style="margin-top:5px">${docPoints(`<b>${tt('transfer.mounted_engine')}</b>`,[
         tt('transfer.the_gun_is_part_of_the'),
         engClass?tt('transfer.its_animation_set_is_added_only',{engClass:esc(engClass),dst:esc(state.dst)})
         :tt('transfer.it_has_no_class_line_so')
         ])}</div>`:''}
       ${engMounted?'':`<div class="count" style="margin-top:5px">${docPoints(
         tt('transfer.engine_files_cant_be_relocated_because'),[
         tt('transfer.overwriting_a_shared_one_also_re',{dst:esc(state.dst)}),
         tt('transfer.so_the_default_keeps_the_destinations'),
         tt('transfer.probe_lists_them_and_lets_you')])}</div>`}
       <div class="count" style="margin-top:5px">${tt('transfer.vanilla_files_the_engine_uses_arent',{dst:esc(state.dst)})}</div>
       <div class="count" style="margin-top:5px">${tt('transfer.not_ported_effect_particle_sound_references',{dst:esc(state.dst)})}</div>
     </fieldset>`:''}
     <fieldset><legend>${tt('transfer.what_this_transfer_creates_in',{dst:esc(state.dst)})}</legend>
       <div class="radio-row">
         <label><input type="radio" name="tmode" value="new" ${modeOf(c)==='new'?'checked':''}>
           ${tt('transfer.a_new_unit_its_own_entry')}</label>
         <label><input type="radio" name="tmode" value="base" ${modeOf(c)==='base'?'checked':''}>
           ${tt('transfer.a_new_unit_based_on_an')}</label>
         <label><input type="radio" name="tmode" value="replace" ${modeOf(c)==='replace'?'checked':''}>
           ${tt('transfer.replace_an_existing_unit_no_new',{name:esc(u.name)})}</label>
         <label><input type="radio" name="tmode" value="models" ${modeOf(c)==='models'?'checked':''}>
           ${tt('transfer.battle_model_entries_only_no_unit',{name:esc(u.name)})}</label>
         <label class="${hasMount?'':'off'}" style="${noRome}"><input type="radio" name="tmode" value="mount" ${isMountOnly(c)?'checked':''} ${hasMount?'':'disabled'}>
           ${tt('transfer.mount_only_no_unit',{name:esc(u.name),mount:esc(u.mount||tt('common.none'))})}</label>
       </div>
       <div id="baseArea" style="margin-top:8px;${modeOf(c)==='new'||mo?'display:none':''}">
         <div class="count" style="margin-bottom:6px">${modeOf(c)==='replace'
           ? docPoints(tt('transfer.pick_the_unit_to_rewrite',{dst:esc(state.dst)}),[
               tt('transfer.it_keeps_everything_except_its_models'),
               `${tt('transfer.change_what_comes_across_with_the')} `
                 +`<span class="ibadge">B</span> ${tt('transfer.buttons_and_the_card_boxes_below')}`,
               tt('transfer.only_units_are_listed_it_has',{x:esc(u.kind||u.category||'')})])
           : docPoints(tt('transfer.pick_the_unit_to_inherit_the',{dst:esc(state.dst)}),[
               `Only ${esc(u.kind||u.category||'')} units are listed: it has to be the same unit type.`])
         }</div>
         <div class="basepick">
           <img class="baseimg" id="baseImg" src="${c.base_type?iconUrl(state.dst,c.base_type):''}" style="${c.base_type?'':'visibility:hidden'}">
           <div style="flex:1">
             <div class="basebar">
               <input id="baseSearch" value="${esc(c.base_q||'')}" placeholder="${ttA('transfer.filter_units_in',{x:esc(u.kind||u.category||''),dst:esc(state.dst)})}" oninput="renderBaseList()">
               <select id="baseFac" onchange="renderBaseList()"><option value="">${tt('common.all_factions')}</option></select>
             </div>
             <div class="baselist" id="baseList"></div>
           </div>
         </div>
         ${modeOf(c)==='replace'&&!c.base_type?`<div class="count w-warn" style="margin-top:6px">
           ${tt('transfer.pick_a_unit_to_replace_before')}</div>`:''}
       </div>
     </fieldset>
     ${rep?`<fieldset><legend>${tt('transfer.import_from',{name:esc(u.name)})}</legend>
       <div class="count">${tt('transfer.keeps_its_own_cards_unless_you',{base_type:esc(c.base_type)})}</div>
       <label class="chk" style="margin-top:6px"><input type="checkbox" id="optImpCard" ${c.import_card?'checked':''}>
         ${tt('transfer.unit_card',{has_card:u.has_card?'':`<span class="count">${tt('transfer.the_source_has_none')}</span>`})}</label>
       <label class="chk" style="margin-left:12px"><input type="checkbox" id="optImpInfo" ${c.import_info_card?'checked':''}>
         ${tt('transfer.unit_info_card',{has_info:u.has_info?'':`<span class="count">${tt('transfer.the_source_has_none')}</span>`})}</label>
       <div class="count" style="margin-top:6px">${tt('transfer.stats_are_imported_one_at_a')}</div>
     </fieldset>`:''}`}
     ${mo?modelsFieldset(type):`${soundFieldset(c,u)}
     <fieldset><legend>${tt('transfer.mercenary_attribute')}</legend>
       <label class="chk"><input type="checkbox" id="optMerc" ${c.make_mercenary?'checked':''}> ${tt('transfer.make_this_a_mercenary_unit')}</label>
       <div class="count" style="margin-top:5px">${tt('transfer.adds_the_mercenary_unit_attribute_and',{mercenary:u.mercenary?`<b class="w-good">${tt('transfer.already_a_mercenary_in_the_source')}</b>`:''})}</div>
     </fieldset>
     <fieldset><legend>${tt('transfer.mercenary_icons')}</legend>
       <label class="chk"><input type="checkbox" id="optMercIcons" ${c.merc_icons?'checked':''}> ${tt('transfer.put_the_unit_card_and_info')}</label>
       <div class="count" style="margin-top:5px">${docPoints(tt('transfer.what_the_tick_box_changes'),[
         tt('transfer.merc_icons_on'),
         tt('transfer.merc_icons_off')])}</div>
     </fieldset>
     <fieldset><legend>${tt('transfer.edit_fields_every_edu_field_edited')}</legend>
       ${sameMod?'':fromBasePanel(c,u)}
       <div class="fieldbar">
         <input id="fieldFilter" placeholder="${ttA('transfer.filter_fields')}" oninput="filterFields()">
         ${gfToggleHtml()}
         <span class="count" id="fieldChanged"></span>
       </div>
       <div class="allfields" id="allFields"><div class="count" style="padding:6px">${tt('transfer.loading_fields')}</div></div>
       ${sameMod?'':rep?`<div class="count" style="margin-top:6px">${docPoints(
         `<span class="ibadge">B</span> ${tt('transfer.marks_a_field_keeps',{base_type:esc(c.base_type)})}`,[
         tt('transfer.click_one_to_import_that_field',{type:esc(u.type)}),
         tt('transfer.greyed_out_b_imported'),
         tt('transfer.type_and_dictionary_locked')])}</div>`
        :`<div class="count" style="margin-top:6px"><span class="ibadge">B</span>
         ${tt('transfer.marks_a_field_taken_from_the',{base_type:c.base_type?` <b>${esc(c.base_type)}</b>`:'',type:esc(u.type)})}</div>`}
     </fieldset>`}
     <div id="previewBox"></div>
     </div>
    </div>
   </div>
   <div class="foot">
     ${cleanerBoxHtml()}
     <button onclick="closeModal()">${tt('common.cancel')}</button>
     <button onclick="doPreview()">${batch?tt('transfer.probe_this_unit'):tt('transfer.probe_plain')}</button>
     <button class="primary" onclick="doApply()">${batch?tt('transfer.apply_all'):tt('common.apply')}</button>
   </div>`;
  cmpPrevAttach();                 // the live column, back where it belongs
  // wire per-unit option persistence (disabled inputs - absent models - never fire)
  // with a base, toggling an include box changes which unit supplies that group
  // group toggles re-render so the per-model checkboxes enable/disable in step
  // the secondary-model / base fieldsets are absent when creating a new unit
  // inside one mod (nothing to bring across, and the base IS the source unit)
  if(window.optOff)optOff.onchange=()=>{c.include_officers=optOff.checked; renderComposer();};
  if(window.optMount)optMount.onchange=()=>{c.include_mount=optMount.checked; doPreview();};
  // this one changes which models are copied at all, so the whole composer is redrawn
  if(window.optCrew)optCrew.onchange=()=>{c.include_crew=optCrew.checked; renderComposer();};
  if(window.optProj)optProj.onchange=()=>{c.include_projectile=optProj.checked; doPreview();};
  if(window.optFx)optFx.onchange=()=>{c.import_effects=optFx.checked; doPreview();};
  // re-render: the engine fieldset appears/disappears with the checkbox
  if(window.optEngine)optEngine.onchange=()=>{c.include_engine=optEngine.checked; renderComposer();};
  // re-render: the whole voice panel (locks, donor list, notes) changes with the mode
  document.querySelectorAll('input[name=sndmode]').forEach(r=>r.onchange=()=>{
    c.sound_mode=r.value; renderComposer();});
  // absent in 'models' mode - a mercenary flag is a unit's, and no unit is written
  if(window.optMerc)optMerc.onchange=()=>{c.make_mercenary=optMerc.checked; doPreview();};
  if(window.optMercIcons)optMercIcons.onchange=()=>{c.merc_icons=optMercIcons.checked; doPreview();};
  // new unit / based on one / replace one - a whole different composer each time
  document.querySelectorAll('input[name=tmode]').forEach(r=>r.onchange=()=>setMode(r.value));
  if(window.optImpCard)optImpCard.onchange=()=>{c.import_card=optImpCard.checked; importedIcons(c); doPreview();};
  if(window.optImpInfo)optImpInfo.onchange=()=>{c.import_info_card=optImpInfo.checked; importedIcons(c); doPreview();};
  // per-group source/base toggles - re-render so the include boxes grey out.
  // officer_from / mount_from are the three-way rows and wire themselves through
  // grp3Set, because each of their values sets TWO options.
  ['soldier_from','crew_from','upgrade_from'].forEach(k=>
    document.querySelectorAll(`input[name=${k}]`).forEach(r=>r.onchange=()=>{
      c[k]=r.value; renderComposer();}));
  // no EDU block is written in 'models' mode, so there are no fields to edit and
  // no base to pick - both panels are absent from the dialog
  if(!mo){ loadFields(type); if(modeOf(c)!=='new')renderBaseList(); }
  doPreview();   // auto-plan so limit / asset-conflict warnings surface immediately
}
/* Switching mode rebuilds the composer: the picker, the per-group rows, the field
   editor's baseline and the voice panel all mean something different in each one.
   Going back to a plain new unit drops the pick - nothing else uses it - but the
   pick SURVIVES a base<->replace switch, since it answers the same question. */
/* Importing a card over a unit that already has one only does something if the
   existing file is replaced: the replaced unit's card sits at the very path the
   import writes to (ui/units/<faction>/#<its dict>.tga), and the default "use
   existing" would keep it - the tick box would appear to do nothing. So asking
   for a card sets the icon rule to overwrite; clearing both puts it back. The
   radios in the preview still win if you change them afterwards. */
function importedIcons(c){
  c.icon_conflict=(c.import_card||c.import_info_card)?'overwrite':'use_existing';
}
function setMode(v){
  const c=cfgFor(state.editing);
  const prev=modeOf(c);
  c.mode=v;
  // 'models' has no destination unit either, but the pick is kept: it is the one
  // mode you flip through on the way to (or back from) replacing something, and
  // losing the unit you had picked each time is its own annoyance.
  if(v==='new')c.base_type='';
  // "Soldier from the base" (⚙ setting) is the default for BOTH modes that have a
  // base unit: "base" means the same thing in each - the destination unit supplies
  // the soldier line - so a user who set that default meant it when replacing too.
  // Entering base/replace re-applies it; a per-unit pick still wins afterwards.
  if(v!==prev&&v!=='new')
    c.soldier_from=(state.settings&&state.settings.soldier_from_base)?'base':'source';
  // the composed baseline (and which fields are inherited) changes with the mode
  c._fields=null; c._fieldsKey=null;
  renderComposer();
}
// The destination unit currently chosen as base (has its officers/mount/crew).
function baseUnitOf(c){
  return (c.base_type&&state.destData)
    ? state.destData.units.find(x=>x.type===c.base_type) : null;}
// "Take from base" toggles - one row per group, shown only when the BASE has it.
// Replacing reads the same rows the other way round: "Source" ports the
// transferred unit's models over the replaced unit's, "Base" leaves that group
// exactly as the replaced unit has it. Both send the same `<group>_from=base`,
// because in both modes "base" means "the destination unit supplies this group"
// - which is why the label is "Base" either way.
/* The three-way rows (Officers, Mount) encode two server options at once. Their
   models are entries of their own and carry their own animation set, so there
   are three different answers and not two:
     port      = the source's entry, its own skeletons. Crashes if this mod
                 has not got them.
     portanim  = the source's entry with the base unit's animation records
                 written over its skeleton lines. Safe to load, may move oddly.
     base      = the base unit's own model. Nothing copied at all. */
const GRP3=[['port',tt('transfer.port_as_is')],['portanim',tt('transfer.port_base_animations')],['base',tt('transfer.use_bases')]];
function grp3Value(c,key){
  if(c[key]!=='base')return 'port';
  return c[key==='mount_from'?'import_mount_with_base':'import_officers_with_base']===false
    ? 'base' : 'portanim';
}
function grp3Set(key,v){
  const c=cfgFor(state.editing);
  const imp=key==='mount_from'?'import_mount_with_base':'import_officers_with_base';
  c[key]=v==='port'?'source':'base';
  c[imp]=(v==='portanim');
  renderComposer();
}
function fromBasePanel(c,u){
  const b=baseUnitOf(c), on=!!c.base_type, rep=isReplace(c);
  const row=(key,label,detail,tip)=>`<div class="sbrow"><span class="k">${
      tip?qm(tip,label):''}${label}</span>
    <label><input type="radio" name="${key}" value="source" ${c[key]!=='base'?'checked':''} ${on?'':'disabled'}> ${tt('transfer.source')}</label>
    <label><input type="radio" name="${key}" value="base" ${c[key]==='base'?'checked':''} ${on?'':'disabled'}> ${tt('transfer.base_2')}</label>
    <span class="count">${detail}</span></div>`;
  const row3=(key,label,detail,tip)=>{const cur=grp3Value(c,key);
    return `<div class="sbrow"><span class="k">${tip?qm(tip,label):''}${label}</span>
      ${GRP3.map(([v,t])=>`<label><input type="radio" name="${key}" value="${v}"
        ${cur===v?'checked':''} ${on?'':'disabled'}
        onchange="grp3Set('${key}','${v}')"> ${t}</label>`).join('')}
      <span class="count">${detail}</span></div>`;};
  const has=n=>rep?tt('transfer.type_has',{type:esc(c.base_type),x:n}):tt('transfer.base_has',{x:n});
  // The soldier line is not just "the body model": its modeldb entry carries the
  // skeletons, so whichever unit supplies it decides how the unit animates. That
  // is the one thing about this row nobody guesses, hence the ?.
  let rows=row('soldier_from',tt('transfer.animations_soldier_entry'), on?tt('transfer.the_soldier_line_only'):'',
    tt('transfer.soldier_line_help',{unit:rep?tt('transfer.the_replaced_unit'):tt('transfer.the_base_unit')}));
  // Filled in by paintSoldierAnim() from the plan - a missing-animation warning
  // only belongs here when the SOLDIER model is the one asking for it, since
  // flipping this row is the fix. See TransferPlan.soldier_skeletons_missing.
  rows+=`<div class="sbanim" id="soldierAnim" hidden></div>`;
  if(b&&b.officers.length) rows+=row3('officer_from',tt('transfer.officers_3'),
    has(`${b.officers.length}: ${esc(b.officers.join(', '))}`),
    tt('transfer.officer_help',{which:rep?tt('transfer.word_replaced'):tt('transfer.word_base')}));
  if(b&&b.mount)           rows+=row3('mount_from',tt('common.mount'),
    has(esc(b.mount)),
    tt('transfer.mount_help',{which:rep?tt('transfer.word_replaced'):tt('transfer.word_base')}));
  if(b&&b.crew&&b.crew.length) rows+=row('crew_from',tt('transfer.crew_3'),has(`${b.crew.length}: ${esc(b.crew.join(', '))}`));
  // The armour-upgrade models are only a choice when replacing: a base template
  // leaves them with the transferred unit, since the new unit IS that unit.
  if(rep) rows+=row('upgrade_from',tt('transfer.armour_upgrades'),
    tt('transfer.armour_ug_models_the_models_it'),
    tt('transfer.upgrade_help'));
  return `<div class="basefrom${on?'':' off'}">
    <div class="bftitle">${tt('transfer.take_from',{x:on?`<b>${esc(c.base_type)}</b>`
      :(rep?tt('transfer.the_replaced_unit_pick_one_first'):tt('transfer.the_base_unit_pick_one_first'))})}</div>
    ${rows}</div>`;
}
/* ---------- voice / sound ----------
   A unit's barks are not in its EDU block: they are a `unit <type>` entry inside one
   accent/class block of the destination's voice bank, and the EDU's `accent` +
   `voice_type` are what point the game at that block. Copying a voice therefore
   pins those two fields to the donor's - an entry the EDU doesn't point at is never
   read - which is exactly why the accent and class controls here lock as soon as a
   donor is in play, rather than letting you set a combination that can't work. */
// The donor a config resolves to, plus why it can or can't be used.
function soundDonor(c){
  const ds=state.destSnd;
  if(!ds||!ds.has_file)return {mode:c.sound_mode,blocked:'nobank'};
  if(c.sound_mode==='none')return {mode:'none'};
  // 96f: its own voice comes from the source mod's bank; the plan finds it
  if(c.sound_mode==='own')return {mode:'own'};
  // Replacing: "the base's voice" would be the replaced unit's own entry, copied
  // onto itself. It already has it, and its accent/voice_type come across with
  // its stats - so the default means "leave the voice alone", and nothing is
  // locked. Picking another unit still copies that unit's barks as usual.
  if(c.sound_mode==='base'&&isReplace(c))return {mode:'keep',name:c.base_type};
  const name=c.sound_mode==='base'?(c.base_type||''):(c.sound_donor||'');
  if(!name)return {mode:c.sound_mode,blocked:c.sound_mode==='base'?'nobase':'nopick'};
  const d=(ds.donors||[]).find(x=>x.name===name);
  return d?{mode:c.sound_mode,name,accent:d.accent,cls:d['class']}
          :{mode:c.sound_mode,name,blocked:'silent'};
}
function soundFieldset(c,u){
  const ds=state.destSnd||{},d=soundDonor(c);
  const locked=!!d.accent;
  const radio=(v,label,note,off)=>`<label class="chk${off?' off':''}">
    <input type="radio" name="sndmode" value="${v}" ${c.sound_mode===v?'checked':''} ${off?'disabled':''}>
    ${label}${note?` <span class="count">${note}</span>`:''}</label>`;
  if(!ds.has_file)return `<fieldset><legend>${tt('transfer.voice_sound')}</legend>
    <div class="count">${tt('transfer.has_no_voice_bank_export_descr',{dst:esc(state.dst)})}</div></fieldset>`;
  // why the accent/class pair is not yours to choose while a donor is set
  const why=locked
    ? tt(c.sound_mode==='base'?'transfer.voice_locked_switch':'transfer.voice_locked_clear',{accent:d.accent,cls:d.cls,name:d.name})
    : '';
  const donors=(ds.donors||[]).filter(x=>(!c.snd_accent||x.accent===c.snd_accent)
                                       &&(!c.snd_class||x['class']===c.snd_class));
  const acc=locked?d.accent:c.snd_accent, cls=locked?d.cls:c.snd_class;
  const pick=(key,cur,vals,blank)=>`<select ${locked?ttCode('transfer.disabled_title',{why:esc(why)})
      :ttCode('transfer.onchange_cmpsndpick_this_value',{key})}>
    <option value="">${blank}</option>
    ${vals.map(v=>`<option value="${esc(v)}" ${v===cur?'selected':''}>${esc(v)}</option>`).join('')}
    ${locked&&!vals.includes(cur)?`<option value="${esc(cur)}" selected>${esc(cur)}</option>`:''}</select>`;
  let body='';
  if(d.mode==='keep')
    body=`<div class="count" style="margin-top:6px">${tt('transfer.keeps_the_barks_it_already_has',{name:esc(d.name)})}</div>`;
  else if(c.sound_mode==='none')
    body=`<div class="count" style="margin-top:6px">${tt('transfer.no_entry_is_written_and_accent')}</div>`;
  else if(c.sound_mode==='own')
    body=`<div class="count" style="margin-top:6px">${tt('transfer.own_voice_note',{src:esc(state.src),dst:esc(state.dst)})}</div>`;
  else if(d.blocked==='nobase')
    body=`<div class="count w-warn" style="margin-top:6px">${tt('transfer.no_base_unit_picked_yet_so')}</div>`;
  else if(d.blocked==='silent')
    body=`<div class="count w-warn" style="margin-top:6px">${tt(c.sound_mode==='base'?'transfer.no_barks_pick_for_the_voice':'transfer.no_barks_pick_another',{name:esc(d.name),dst:esc(state.dst)})}</div>`;
  else body=`<div class="sndpick">
      ${tt('transfer.accent_class',{x:pick('snd_accent',acc,ds.accents||[],tt('transfer.any')),x2:pick('snd_class',cls,ds.classes||[],tt('transfer.any')),locked:locked?`<span class="lockicon" title="${esc(why)}">${tt('transfer.locked')}</span>`:
        `<span class="count">${tt('transfer.these_two_just_filter_the_list')}</span>`})}
    </div>
    ${c.sound_mode==='unit'?`<div class="sndpick">
      <span class="count">${tt('transfer.sound_from')}</span>
      <select onchange="cmpSndPick('sound_donor',this.value)" style="flex:1;max-width:340px">
        <option value="">${tt('transfer.pick_a_unit_with_their_own',{donors_n:donors.length})}</option>
        ${donors.map(x=>`<option value="${esc(x.name)}" ${x.name===c.sound_donor?'selected':''}>${esc(x.name)} (${esc(x.accent)}/${esc(x['class'])})</option>`).join('')}
      </select>
      ${c.sound_donor?`<button onclick="cmpSndPick('sound_donor','')" title="${ttA('transfer.unlock_the_accent_and_class_filters')}">✕</button>`:''}
    </div>`:''}
    ${locked?`<div class="sndlocked count">${tt('transfer.s_sounds_are_copied_to_in',{name:esc(d.name),x:esc(c.new_type||u.type),accent:esc(d.accent),cls:esc(d.cls),why:esc(why)})}</div>`:''}`;
  if(romeMod(state.dst)) return '';            // Rome plays its voices from a file its own tools build
  return `<fieldset><legend>${tt('transfer.voice_sound')}</legend>
    <div class="sndopt">
      ${isReplace(c)
        ? radio('base',tt('transfer.keep_s_own_voice',{base_type:esc(c.base_type)}),tt('transfer.the_voice_bank_isnt_touched'))
        : radio('base',tt('transfer.use_the_base_units_sound'),
              c.base_type?tt('transfer.copies_s_barks',{base_type:esc(c.base_type)}):tt('transfer.no_base_unit_picked_yet'))}
      ${radio('unit',tt('transfer.use_another_units_sound'),
              isReplace(c)?tt('transfer.copy_another_units_barks_over_it')
                          :tt('transfer.take_the_voice_from_a_different'))}
      ${romePort()?'':radio('own',tt('transfer.use_its_own_voice'),tt('transfer.its_name_call_and_barks'))}
      ${radio('none',tt('transfer.dont_import_sound'),isReplace(c)
              ?tt('transfer.same_as_keeping_it')
              :tt('transfer.use_the_classs_generic_barks'))}
    </div>${body}</fieldset>`;
}
function cmpSndPick(key,value){
  const c=cfgFor(state.editing);
  c[key]=value;
  // a donor from another block would drag that block's sounds along, so a changed
  // filter drops a pick it no longer matches
  if(key!=='sound_donor'&&c.sound_donor){
    const d=(state.destSnd.donors||[]).find(x=>x.name===c.sound_donor);
    if(!d||(c.snd_accent&&d.accent!==c.snd_accent)||(c.snd_class&&d['class']!==c.snd_class))
      c.sound_donor='';
  }
  renderComposer();
}
function switchUnit(t){state.editing=t;renderComposer();}
// faction label using the DESTINATION mod's names (base units live in the dest)
const destFacLabel=f=>facTwoNames(f,(state.destData?.faction_names||{})[f]);
function renderBaseList(){
  const u=state.data.units.find(x=>x.type===state.editing); const c=cfgFor(state.editing);
  const dd=state.destData; if(!dd){baseList.innerHTML=`<div class="count" style="padding:8px">${tt('transfer.loading_destination')}</div>`;return;}
  const rawQ=document.getElementById('baseSearch')?.value||'';
  c.base_q=rawQ;                       // survive composer re-renders
  const qq=rawQ.toLowerCase();
  const facSel=document.getElementById('baseFac');
  // same *kind*: cavalry only bases on cavalry of the same weapon layout
  // (Cavalry / Cavalry_Lance / Cavalry_Archer)
  const sameCat=dd.units.filter(x=>x.kind===u.kind);
  // populate the faction filter with the factions that actually own a candidate
  if(facSel&&facSel.options.length<=1){
    const facs=[...new Set(sameCat.flatMap(x=>x.ownership))].sort((a,b)=>destFacLabel(a).localeCompare(destFacLabel(b)));
    facSel.innerHTML=`<option value="">${tt('common.all_factions')}</option>`+
      facs.map(f=>`<option value="${esc(f)}">${esc(destFacLabel(f))}</option>`).join('');
    if(c.base_fac)facSel.value=c.base_fac;
  }
  const fac=facSel?facSel.value:''; c.base_fac=fac;
  const cands=sameCat.filter(x=>(!fac||x.ownership.includes(fac))
    && (!qq||x.name.toLowerCase().includes(qq)||x.type.toLowerCase().includes(qq))).slice(0,120);
  baseList.innerHTML=cands.map(x=>`<div class="baserow ${x.type===c.base_type?'sel':''}" onclick="pickBase('${q1(esc(x.type))}')">
    <img loading="lazy" onerror="iconRetry(this)" src="${iconUrl(state.dst,x.type)}"><div><div class="bn">${esc(x.name)}</div><div class="bs">${esc(x.type)}</div></div></div>`).join('')
    ||`<div class="count" style="padding:8px">${tt('transfer.no_units_in_destination_match_the',{x:esc(u.kind||u.category||''),donorRole:esc(donorRole(c))})}</div>`;
}
function pickBase(t){const c=cfgFor(state.editing);c.base_type=t;
  // full re-render: the soldier toggle and the "using base's" hints only become
  // live once a base exists (search text + faction filter are kept in cfg)
  renderComposer();}
async function loadFields(type){
  const c=cfgFor(type);
  // The baseline depends on whether a base unit is inherited from: with a base,
  // show the fields the unit will ACTUALLY have after inheriting its stats.
  // the composed result depends on the base AND on which groups come from it
  const froms=['soldier_from','officer_from','mount_from','crew_from','upgrade_from'];
  // whether the source's mount is imported changes whose `mount` line the composed
  // block ends up with, so it is part of both the URL and the cache key
  const impMount=c.import_mount_with_base!==false;
  const impOff=c.import_officers_with_base!==false;
  // a Rome unit's lines are the ones it arrives with, so they follow the picks made for it
  const rome=romePort()?`&rome=${enc(JSON.stringify(c.rome||{}))}`:'';
  const key=c.base_type
    ?[modeOf(c),c.base_type,...froms.map(k=>c[k]||'source'),impMount,impOff].join('|')+rome:rome;
  if(!c._fields || c._fieldsKey!==key){
    const url=c.base_type
      ? `/api/base_fields?source=${encodeURIComponent(state.src)}&unit=${encodeURIComponent(type)}`
        +`&dest=${encodeURIComponent(state.dst)}&base=${encodeURIComponent(c.base_type)}`
        +`&mode=${encodeURIComponent(modeOf(c))}`
        +froms.map(k=>`&${k}=${encodeURIComponent(c[k]||'source')}`).join('')
        +`&import_mount_with_base=${impMount?1:0}`
        +`&import_officers_with_base=${impOff?1:0}`+rome
      : `/api/unit_fields?mod=${encodeURIComponent(state.src)}&type=${encodeURIComponent(type)}`+(rome&&`&dest=${enc(state.dst)}${rome}`);
    let r;
    try{ r=await api.get(url); }catch(e){ r={error:''+e}; }
    if(r.error){ if(state.editing===type){const b=document.getElementById('allFields');
        if(b)b.innerHTML=`<div class="count w-bad" style="padding:6px">${esc(r.error)}</div>`;} return; }
    c._fields=r.fields||[]; c._inherited=r.inherited||[];
    c._orig={}; for(const [label,val] of c._fields) c._orig[label]=val;   // baseline for diffing
    c._fieldsKey=key;
    // With a base, the SOURCE unit's own values are what a B can be switched back
    // to, so they are fetched alongside (once per unit - they never change).
    if(c.base_type&&!c._srcFields){
      try{
        const s=await api.get(`/api/unit_fields?mod=${encodeURIComponent(state.src)}`
                              +`&type=${encodeURIComponent(type)}`+(rome&&`&dest=${enc(state.dst)}${rome}`));
        c._srcFields=Object.fromEntries(s.fields||[]);
      }catch(e){ c._srcFields={}; }
    }
    // an override that now matches the new baseline is no longer an override
    for(const k of Object.keys(c.field_overrides))
      if(c.field_overrides[k]===c._orig[k]) delete c.field_overrides[k];
  }
  if(state.editing!==type)return;
  renderAllFields(type);
}
// Show EVERY EDU field of the unit at once (like ModdingTool's unit edit screen).
// Any value changed from its original becomes a field override.
function renderAllFields(type){
  const c=cfgFor(type); const box=document.getElementById('allFields'); if(!box)return;
  if(!c._fields.length){box.innerHTML=`<div class="count" style="padding:6px">${tt('transfer.no_editable_fields')}</div>`;updateFieldChanged();return;}
  if(gfMode()==='guided'){
    const host=gfHostComposer();
    box.classList.add('guided'); box.innerHTML=gfRender(host); gfWire(host);
    updateFieldChanged(); return;
  }
  box.classList.remove('guided');
  const inh=new Set(c.base_type?(c._inherited||[]):[]);
  // A copied voice OWNS accent + voice_type: the entry is written into the donor's
  // block, and these two are what send the game there. Editing one here would
  // silently point the unit at a block its entry is not in, so they are shown as
  // the donor's and locked, with the same explanation as the voice panel's 🔒.
  const snd=soundDonor(c), sndLock=snd.accent
    ? {vals:{accent:snd.accent,voice_type:snd.cls},
       why:tt('transfer.locked_by_the_voice_panel',{name:snd.name,accent:snd.accent,cls:snd.cls})}
    : null;
  // A unit that has no `accent` line at all still GETS one when a voice is copied
  // (the game can't find the block without it), so show that row rather than
  // writing a field the panel never mentioned. It goes where the EDU keeps it -
  // right after voice_type / class.
  // Replacing a unit does not rename it: `type` and `dictionary` ARE the unit
  // being rewritten. They stay the destination's and are shown as such - editing
  // one here would rename the unit and orphan its localisation entry and icons,
  // which is the one thing this mode exists to avoid.
  const rb=baseUnitOf(c);
  const idLock=(isReplace(c)&&rb)
    ? {vals:{type:rb.type,dictionary:rb.dictionary},
       why:tt('transfer.locked_this_transfer_rewrites',{type:rb.type})}
    : null;
  // both locks in one lookup, most specific first
  const lockFor=key=>(idLock&&(key in idLock.vals))?{val:idLock.vals[key],why:idLock.why}
                    :(sndLock&&(key in sndLock.vals))?{val:sndLock.vals[key],why:sndLock.why}
                    :null;
  let fields=c._fields;
  if(sndLock){
    fields=c._fields.slice();
    for(const k of ['voice_type','accent']){
      if(fields.some(([l])=>l===k))continue;
      const after=fields.findIndex(([l])=>l==='voice_type'||l==='class');
      fields.splice(after<0?0:after+1,0,[k,sndLock.vals[k]]);
    }
  }
  box.innerHTML=fields.map(([label,val])=>{
    const dup=/#\d+$/.test(label);
    const key=label.replace(/#\d+$/,'');
    const lk=dup?null:lockFor(key);
    const cur=lk?lk.val
      :(label in c.field_overrides)?c.field_overrides[label]:val;
    const changed=!lk&&(label in c.field_overrides)&&c.field_overrides[label]!==c._orig[label];
    const isInh=inh.has(key);
    const why=lk?lk.why
      :isInh?tt(isReplace(c)?'transfer.kept_from_type':'transfer.inherited_from_type',{type:c.base_type})
      :dup?tt('transfer.this_field_appears_more_than_once')
      :(GF_FIELDS[key]&&GF_FIELDS[key].t?GF_FIELDS[key].t+'. '+gfPlainDoc(key):'');
    return `<div class="afrow${dup?' dup':''}" data-label="${esc(label)}">
      <label>${qm(why,label)}${esc(label)}${
        lk?'<span class="ibadge">🔒</span>':isInh?baseBadge(c,label,cur):''}</label>
      <input data-k="${esc(label)}" value="${esc(cur)}" class="${changed?'changed':''}"
        ${lk||dup?'disabled':''}></div>`;
  }).join('');
  box.querySelectorAll('input[data-k]').forEach(inp=>{
    inp.oninput=()=>{const k=inp.dataset.k, v=inp.value;
      const was=(k in c.field_overrides)?c.field_overrides[k]:c._orig[k];
      if(v!==c._orig[k]) c.field_overrides[k]=v; else delete c.field_overrides[k];
      if(k==='armour_ug_models')cmpPrevFollowTiers(was,v);
      inp.classList.toggle('changed', v!==c._orig[k]);
      // a typed value is no longer the base's, so the B has to stop claiming it is
      const b=box.querySelector(`button[data-b="${cssq(k)}"]`);
      if(b)b.outerHTML=baseBadge(c,k,v);
      updateFieldChanged();};
  });
  updateFieldChanged(); filterFields();
}
/* The B beside an inherited field is a switch, not a label: ON the field carries
   the base unit's value, OFF it carries the source unit's own. Nothing new is
   stored for it - "off" is just a field override holding the source's value, which
   is what the transfer engine already knows how to write. It follows that typing
   your own value turns the B off too: the field is no longer the base's. */
const baseSrcVal=(c,label)=>(c._srcFields||{})[label];
function baseBadge(c,label,cur){
  const src=baseSrcVal(c,label);
  const rep=isReplace(c);
  const same=src===undefined||src===c._orig[label];
  if(same){
    // Nothing to switch TO, so this is a marker rather than a button. It looks
    // different (hollow, dashed) and says why on the line: a B that simply does
    // nothing when clicked reads as a broken button.
    const why=src===undefined
      ? tt('transfer.only_has_this_line',{base_type:esc(c.base_type)})
      : tt('transfer.both_units_have_the_same_value');
    return `<span class="ibadge fixed" title="${ttA('transfer.not_switchable',{rep:rep?tt('transfer.kept_from'):tt('common.from'),base_type:esc(c.base_type),why})}">B</span><span class="bwhy">${why}</span>`;
  }
  const on=cur===c._orig[label];
  return `<button type="button" class="ibadge${on?'':' off'}" data-b="${esc(label)}"
    onclick="toggleBaseField('${q1(esc(label))}')"
    title="${on?tt(rep?'transfer.s_value_click_to_s_own_keeping':'transfer.s_value_click_to_s_own_using',{base_type:esc(c.base_type),editing:esc(state.editing),src:esc(src)})
              :tt('transfer.click_to_go_back_to_s',{rep:rep?tt('transfer.imported_from'):tt('transfer.using'),editing:esc(state.editing),rep2:rep?'':tt('transfer.s_own_value'),base_type:esc(c.base_type),x:esc(c._orig[label])})}">B</button>`;
}
function toggleBaseField(label){
  const c=cfgFor(state.editing);
  const src=baseSrcVal(c,label); if(src===undefined)return;
  // guided mode has no single box holding the line - the value lives in the
  // override map and the boxes are drawn from it, so flip it there and redraw
  if(document.querySelector('#allFields .gfwrap')){
    const cur=(label in c.field_overrides)?c.field_overrides[label]:c._orig[label];
    const next=(cur===c._orig[label])?src:c._orig[label];
    if(next!==c._orig[label]) c.field_overrides[label]=next; else delete c.field_overrides[label];
    gfRerenderBody(); updateFieldChanged(); return;
  }
  const inp=document.querySelector(`#allFields input[data-k="${cssq(label)}"]`); if(!inp)return;
  const usingBase=inp.value===c._orig[label];
  const next=usingBase?src:c._orig[label];
  if(next!==c._orig[label]) c.field_overrides[label]=next; else delete c.field_overrides[label];
  inp.value=next;
  inp.classList.toggle('changed', next!==c._orig[label]);
  const b=document.querySelector(`#allFields button[data-b="${cssq(label)}"]`);
  if(b)b.outerHTML=baseBadge(c,label,next);
  updateFieldChanged();
}
function updateFieldChanged(){const c=cfgFor(state.editing);const n=Object.keys(c.field_overrides).length;
  const el=document.getElementById('fieldChanged'); if(el)el.textContent=n?`${n} changed`:'';}
function filterFields(){const qq=(document.getElementById('fieldFilter')?.value||'').toLowerCase();
  // the guided view searches across every section (a field's friendly name and
  // its explanation count too), so it redraws rather than hiding rows
  if(document.querySelector('#allFields .gfwrap')){
    const gf=state.gf; if(!gf)return;
    if((gf.q||'')===qq)return;
    gf.q=qq; gfRerenderBody(); return;
  }
  document.querySelectorAll('#allFields .afrow').forEach(r=>{
    const l=(r.dataset.label||'').toLowerCase(); r.style.display=(!qq||l.includes(qq))?'':'none';});}
/* ---- clearing data/text/export_units.txt.strings.bin ----------------------
   The game reads that compiled cache, not export_units.txt, and only rebuilds
   it when it is missing - so until it is deleted a transferred or renamed unit
   keeps showing the OLD name and description. Deleting it costs nothing: the
   next launch writes a fresh one.

   Unlike the Full Cleaner.bat this replaced, it removes exactly that one file
   and nothing the mod ships, so it is a setting rather than a per-job risk to
   weigh up: `clear_strings_bin` in settings.json, on by default, applying to
   every transfer / save / voice change / cleanup. The box under each Apply is
   the same setting, put where you would look for it. */
const clearBinOn=()=>(state.settings||{}).clear_strings_bin!==false;
// `what` names the text file whose cache this job would clear - export_units.txt
// for anything unit-shaped, export_buildings.txt for a building rename.
function cleanerBoxHtml(what){
  const kind=what||'unit';
  const label=kind==='building'?tt('transfer.cache_building_text'):tt('transfer.cache_unit_text');
  return `<label class="chk cleanerbox" style="margin-right:auto" title="${ttA('transfer.deletes_data_text_export_s_txt',{kind,kind2:kind,kind3:label})}">
    <input type="checkbox" ${clearBinOn()?'checked':''} onchange="setClearBin(this.checked)">
    <span>${tt('transfer.clear_the_text_cache_afterwards_a',{kind:label})}</span></label>`;
}
async function setClearBin(on){
  state.settings=await api.post('/api/settings',{clear_strings_bin:on});
  toast(on?tt('transfer.unit_text_cache_will_be_cleared')
          :tt('transfer.unit_text_cache_left_alone_so'));
}
// what a job's response says about the clear, appended to its toast
function binMsg(r){
  const b=r&&r.strings_bin; if(!b)return '';
  if(b.deleted)return tt('transfer.unit_text_cache_cleared');
  if(b.missing)return '';           // nothing was there, so not worth a mention
  return tt('transfer.cache_not_cleared',{error:b.error||'?'});
}

// per-model checkboxes for a secondary group (officers / crew), so models can be
// picked individually rather than all-or-none. Disabled when the group is off.
/* 'models' mode: the whole body of the dialog.

   One row per battle-model entry the unit is drawn from, ticked by default,
   each showing the FOLDER its meshes and textures sit in - because that is what
   is actually being imported, and the entry name never says where its files are.
   The row also carries the animation set, since an entry whose skeleton the
   destination hasn't got is fine sitting in the modeldb and crashes the moment a
   unit is pointed at it. Where the files LAND is the "Textures / meshes" panel
   below the summary, which every mode shares. */
function modelsFieldset(type){
  const c=cfgFor(type);
  const all=unitModels(type);
  // 'mount': the one row the mount fills, shown, not ticked - it is the import
  const mto=isMountOnly(c);
  const list=mto&&all?all.filter(m=>m.slot==='mount'):all;
  if(list===undefined) return `<fieldset><legend>${tt('transfer.battle_model_entries')}</legend>
    <div class="count">${tt('transfer.reading_s_models',{type:esc(type)})}</div></fieldset>`;
  if(list===null) return `<fieldset style="border-color:var(--warn)">
    <legend class="w-warn">${tt('transfer.battle_model_entries')}</legend>
    <div class="count">${tt('transfer.couldnt_read_this_units_battle_models')}</div></fieldset>`;
  const on=new Set(importedModels(c,list).map(s=>s.toLowerCase()));
  const usable=list.filter(m=>m.found);
  const picked=usable.filter(m=>on.has(m.name.toLowerCase())).length;
  const rows=list.map(m=>{
    const lit=on.has(m.name.toLowerCase())&&m.found;
    return `<div class="mdlrow${m.found?'':' off'}">
      ${mto?`<b>${esc(m.name)}</b>`:`<label class="chk"><input type="checkbox" ${lit?'checked':''} ${m.found?'':'disabled'}
        onchange="toggleImportModel('${q1(esc(m.name))}',this.checked)"> <b>${esc(m.name)}</b></label>`}
      <span class="pill">${esc(MODEL_SLOT[m.slot]||m.slot)}</span>
      ${m.found?`<div class="count">${tt('transfer.mesh_texture_summary',{meshes:ttN('transfer.mesh_count',m.meshes),textures:ttN('transfer.texture_count',m.textures),missing:m.missing?` ${tt('transfer.file_s_not_on_disk',{missing:m.missing})}`:'',x:m.skeletons.length?tt('transfer.animates_as',{skeletons:m.skeletons.map(s=>`<code>${esc(s)}</code>`).join(', ')}):''})}</div>
        <div class="mdlfolders">${m.folders.map(f=>`<span class="path">${esc(f)}/</span>`).join('')}</div>`
        :`<div class="count w-warn">${tt('transfer.named_by_the_unit_but_s',{src:esc(state.src)})}</div>`}
    </div>`;}).join('');
  if(mto) return `<fieldset><legend>${tt('transfer.mount_to_import')}</legend>
    <div class="count">${docPoints(
      tt('transfer.mount_import_what',{mount:esc(cfgUnitMount(type))}),[
      tt('transfer.no_unit_is_created_gets_mount',{dst:esc(state.dst)}),
      tt('transfer.where_the_files_land_is_textures')])}</div>
    <div class="mdllist">${rows}</div></fieldset>`;
  return `<fieldset><legend>${tt('transfer.battle_model_entries_to_import')}</legend>
    <div class="count">${docPoints(
      tt('transfer.every_entry_is_drawn_from_and',{type:esc(type)}),[
      tt('transfer.each_one_brings_its_battle_models'),
      tt('transfer.no_unit_is_created_gets_the',{dst:esc(state.dst)}),
      tt('transfer.where_the_files_land_is_textures')])}</div>
    <div class="mdlbar">
      <button onclick="allImportModels(true)">${tt('transfer.tick_all')}</button>
      <button onclick="allImportModels(false)">${tt('transfer.untick_all')}</button>
      <span class="count">${ttN('transfer.picked_of_entries',usable.length,{picked})}</span>
    </div>
    <div class="mdllist">${rows}</div>
    ${picked?'':`<div class="count w-warn" style="margin-top:6px">${tt('transfer.tick_at_least_one_entry_before')}</div>`}</fieldset>`;
}
function cfgUnitMount(type){
  const u=state.data.units.find(x=>x.type===type);
  return (u&&u.mount)||'';
}
function modelChecks(models,groupOn,c){
  const ex=new Set((c.exclude_models||[]).map(s=>s.toLowerCase()));
  return models.map(m=>{
    const on=groupOn&&!ex.has(m.toLowerCase());
    return `<label class="chk mini${groupOn?'':' off'}"><input type="checkbox" ${on?'checked':''} ${groupOn?'':'disabled'} onchange="toggleModel('${q1(esc(m))}',this.checked)"> ${esc(m)}</label>`;
  }).join('');
}
function toggleModel(name,on){
  const c=cfgFor(state.editing);
  const ex=new Set((c.exclude_models||[]).map(s=>s.toLowerCase()));
  if(on)ex.delete(name.toLowerCase()); else ex.add(name.toLowerCase());
  c.exclude_models=[...ex]; doPreview();
}
function optsPayload(type){const c=cfgFor(type);
  // The engine applies field overrides AFTER pinning accent/voice_type to the voice
  // donor's block, so an override left over from before the lock would quietly undo
  // it - drop those two while a donor is in play.
  let fo=c.field_overrides;
  if(soundDonor(c).accent&&('accent' in fo||'voice_type' in fo)){
    fo=Object.assign({},fo); delete fo.accent; delete fo.voice_type;
  }
  const rep=isReplace(c);
  const mdl=isModels(c);
  // the replaced unit's identity is not editable - the engine ignores these two
  // when replacing, and sending them would only make the preview lie
  if(rep&&('type' in fo||'dictionary' in fo)){
    fo=Object.assign({},fo); delete fo.type; delete fo.dictionary;
  }
  return {include_officers:c.include_officers,include_mount:c.include_mount,include_crew:c.include_crew,
    include_projectile:c.include_projectile!==false,include_engine:c.include_engine!==false,
    exclude_models:c.exclude_models||[],
    // one picker, two meanings: a stat template, or the unit being rewritten.
    // 'models' uses neither - it writes no unit, so it names no destination one.
    mode:isMountOnly(c)?'mount':mdl?'models':rep?'replace':'new',
    base_type:(mdl||rep)?null:(c.base_type||null),
    replace_type:rep?c.base_type:null,
    // null (= every entry) is sent as [], which the planner reads as "all of them"
    models_only:mdl&&!isMountOnly(c)?importedModels(c,unitModels(type)):[],
    import_card:!!c.import_card,import_info_card:!!c.import_info_card,
    field_overrides:fo,
    soldier_from:c.soldier_from||'source',officer_from:c.officer_from||'source',
    mount_from:c.mount_from||'source',crew_from:c.crew_from||'source',
    upgrade_from:c.upgrade_from||'source',
    import_mount_with_base:c.import_mount_with_base!==false,
    import_officers_with_base:c.import_officers_with_base!==false,
    bring_animations:c.bring_animations!==false,
    keep_rebuildable:c.keep_rebuildable!==false,
    on_conflict:c.on_conflict,new_type:c.new_type||null,new_dictionary:c.new_dictionary||null,
    // null = keep the source unit's own name, which is what a cross-mod transfer
    // of the SAME unit wants; the box only exists where a new record is written
    new_name:(c.new_name||'').trim()||null,
    eop_target:c.eop_target||'auto',
    banner_mode:c.banner_mode==='swap'?'swap':'port',
    own_skins_only:!!c.own_skins_only,
    // the picks saved for this pair of mods first, then this unit's own
    faction_map:Object.assign({},trFacSaved(),c.faction_map||{}),
    rome:c.rome||{},
    mount_skins:Object.assign({},c.mount_skins||{}),
    import_effects:!!c.import_effects,
    set_recruitment:!!c.set_recruitment,
    asset_conflict:c.asset_conflict||'mod_folder',
    asset_reroute_dir:c.asset_reroute_dir||null,
    icon_conflict:c.icon_conflict||'use_existing',
    engine_conflict:c.engine_conflict||'use_existing',
    make_mercenary:!!c.make_mercenary,merc_icons:!!c.merc_icons,
    sound_mode:c.sound_mode||'base',sound_donor:c.sound_donor||null};}
// Render the plan summary as indented rows. Each row's text sits in its own
// column, so a long path wraps under itself and the structure stays readable.
/* The preview in plain words: what Apply will do, in at most five short lines,
   with a green or red line saying whether it is ready. Everything the planner
   reports is still there, folded under "Show full detail" (remembered). */
const trSumOpen=()=>!!(state.settings||{}).transfer_detail_open;
function trSumKeep(on){
  if(!state.settings)state.settings={};
  if(!!state.settings.transfer_detail_open===!!on)return;
  state.settings.transfer_detail_open=!!on;
  api.post('/api/settings',{transfer_detail_open:!!on}).catch(()=>{});
}
function planGlanceHtml(type,r,sumText){
  const lines=[];
  const same=state.src===state.dst;
  const name=r.resolved_name||'';
  const acts=r.model_actions||[];
  const n=k=>acts.filter(a=>a.action===k).length;
  if(r.mode==='mount')
    lines.push(tt('transfer.glance_mount_only',{mount:esc(r.mount_name||''),dst:esc(state.dst)}));
  else if(r.models_mode)
    lines.push(ttN('transfer.glance_models_only',n('add')+n('rename'),{dst:esc(state.dst)}));
  else if(r.replace_type)
    lines.push(tt('transfer.glance_replace',{type:esc(type),old:esc(r.replace_type),dst:esc(state.dst)}));
  else if(r.skipped)
    lines.push(tt('transfer.glance_skipped',{type:esc(type),dst:esc(state.dst)}));
  else if(same)
    lines.push(tt('transfer.glance_new_unit',{type:esc(r.resolved_type||type),name:esc(name||type)}));
  else
    lines.push(tt('transfer.glance_copy',{type:esc(r.resolved_type||type),dst:esc(state.dst)}));
  if(!r.models_mode&&r.unit_conflict&&!r.skipped&&r.on_conflict==='rename'&&r.resolved_type&&r.resolved_type!==type)
    lines.push(tt('transfer.glance_renamed',{type:esc(r.resolved_type)}));
  const add=n('add'),reuse=n('reuse_identical'),ren=n('rename');
  if(add||reuse||ren)
    lines.push(tt('transfer.glance_models',{add,reuse,ren}));
  const files=(r.asset_count||0)+(r.icon_count||0);
  if(files) lines.push(ttN('transfer.glance_files',files));
  const t=(sumText||'').split('\n');
  const bad=t.filter(l=>/ERROR/.test(l)).length;
  const warn=t.filter(l=>!/ERROR/.test(l)&&(/^\s*!/.test(l)||/WARNING|NOT found|differ\b/.test(l))).length;
  const ok=!bad&&!r.base_error&&!r.option_error;
  const verdict=ok
    ? `<div class="glance-ok">✓ ${warn?ttN('transfer.glance_ready_warn',warn):tt('transfer.glance_ready')}</div>`
    : `<div class="glance-bad">✗ ${esc(r.base_error||r.option_error||'')||ttN('transfer.glance_problems',bad)}</div>`;
  return `<div class="glance">${verdict}<ul>${lines.map(l=>`<li>${l}</li>`).join('')}</ul></div>`;
}
function renderSummary(t){
  const rows=(t||'').split('\n').map((raw,i)=>{
    const m=raw.match(/^(\s*)(.*?)\s*$/); const indent=m[1].length; let body=m[2];
    if(!body)return '';
    const lvl=indent>=6?3:(indent>=2?2:1);
    let sev='';
    if(/ERROR/.test(body))sev='bad';
    else if(/^!/.test(body)||/WARNING|EXCLUDED|NOT found|SKIPPED|differ\b/.test(body))sev='warn';
    else if(/RELOCATED|OVERWRITE|RENAMED|REPLACING|renamed bmdb|reuse existing|base template|byte-identical|supplies them/.test(body))sev='good';
    let icon='';
    if(/^!/.test(body))icon='⚠';
    else if(/^-/.test(body))icon='·';
    body=body.replace(/^[!\-]\s*/,'');
    // highlight counts and file paths inside the line
    let html=esc(body)
      .replace(/(^|\s)(\d+)(?=\s|$|\))/g,'$1<span class="num">$2</span>')
      .replace(/([\w./\\-]+\.(?:mesh|texture|tga|dds|spr|txt|modeldb))/g,'<span class="path">$1</span>');
    return `<div class="srow lvl${lvl}${sev?' '+sev:''}${i===0?' shead':''}">`
      +`<span class="sicon">${icon}</span><span class="stext">${html}</span></div>`;
  }).join('');
  return `<div class="sum">${rows}</div>`;
}

/* ---------- 500 vanilla unit-limit warning ---------- */
function projectedDestCount(){
  const dd=state.destData; if(!dd) return null;
  const have=new Set(dd.units.map(u=>u.type));
  // The cap is a property of export_descr_unit.txt, so M2TWEOP units are not
  // counted - being outside that file is exactly what they are for.
  const current=(dd.edu_count!=null)?dd.edu_count:dd.units.length;
  let add=0, eopAdd=0;
  for(const t of composerList){ const c=cfgFor(t);
    const toEop=eopBound(t);
    if(isReplace(c)) continue;               // rewrites a unit that already exists
    if(isModels(c)) continue;                // writes no unit type at all
    if(have.has(t) && c.on_conflict!=='rename') continue;  // overwrite/skip: no net type
    if(toEop) eopAdd++; else add++;
  }
  return {current, add, eopAdd, projected:current+add, eop:dd.eop_count||0};
}
/* Will this unit's block be written to an M2TWEOP unit file rather than the EDU?
   Mirrors transfer._resolve_eop_target so the banner agrees with what apply does. */
function eopBound(type){
  const dd=state.destData, sd=state.srcData; if(!dd) return false;
  const want=(cfgFor(type).eop_target)||'auto';
  if(!(dd.eop_dirs||[]).length) return false;   // nowhere to write one
  if(want==='eop') return true;
  if(want==='edu') return false;
  const u=(sd&&sd.units||[]).find(x=>x.type===type);
  return !!(u&&u.eop);
}
// A mod marked M2EX has no 500-unit ceiling at all, so the warning is off for it
// without anyone having to dismiss it - the same answer the per-mod override
// gives, reached from the fact rather than from the dismissal.
const modIsM2ex=mod=>!!((state.mods||[]).find(m=>m.name===mod)||{}).m2ex;
/* What happens to the projectile's effect lines, which depends on the same mark.
   A projectile names effect-SETS, and those live in files shared by every
   projectile in the mod. Writing into them on a vanilla engine risks going past
   the fixed size of its effect table, which fails silently, so the sets are
   normally replaced by a placeholder. An M2EX destination has no such table, so
   the ones the source actually defines are carried across instead. */
const projEffects=()=>modIsM2ex(state.dst)
  ? tt('transfer.added_to_descr_projectile_txt_its',{src:esc(state.src),dst:esc(state.dst)})
  : tt('transfer.added_to_descr_projectile_txt_effects');
const limitIgnored=mod=>modIsM2ex(mod)
  ||(state.settings.unit_limit_ignored||[]).includes(mod);
function unitLimitBanner(){
  const p=projectedDestCount(); if(!p) return '';
  if(Math.max(p.current,p.projected)<=VANILLA_UNIT_LIMIT || limitIgnored(state.dst)) return '';
  const now=p.current>VANILLA_UNIT_LIMIT;
  const dd=state.destData||{};
  const hasEop=((dd.eop_dirs||[]).length>0);
  return `<div class="limitwarn">
    ${tt(now?(p.add?'transfer.limit_already_adds':'transfer.limit_already'):(p.add?'transfer.limit_will_adds':'transfer.limit_will'),{dst:esc(state.dst),current:p.current,projected:p.projected,VANILLA_UNIT_LIMIT,add:p.add,x:p.eop?`<div class="sub">${ttN('transfer.eop_units_dont_count',p.eop,{eopAdd:p.eopAdd?tt('transfer.this_transfer_adds_more',{eopAdd:p.eopAdd}):''})}</div>`:''})}
    <div class="sub">${tt('transfer.past_unmodified_m2tw_crashes_with_m2tweop',{VANILLA_UNIT_LIMIT})}</div>
    <div class="acts">
      ${hasEop?`<button onclick="allToEop()">${tt('transfer.write_these_as_m2tweop_units_instead')}</button>`:''}
      <button onclick="ignoreLimit()">${tt('transfer.ignore_for_using_m2ex_eop',{dst:esc(state.dst)})}</button>
      <span class="count">${tt('transfer.re_enable_in_settings',{hasEop:hasEop?'':tt('transfer.set_the_mods_eop_folder_in')})}</span>
    </div></div>`;
}
/* Flip every unit in the composer to "write as an M2TWEOP unit" - the one-click
   answer to the limit banner, which is the moment the user is actually thinking
   about where these units land. */
function allToEop(){
  for(const t of composerList) cfgFor(t).eop_target='eop';
  renderComposer();
  toast(tt('transfer.unit_s_will_be_written_as',{composerList_n:composerList.length}));
}
async function ignoreLimit(){
  const cur=(state.settings.unit_limit_ignored||[]).slice();
  if(!cur.includes(state.dst)) cur.push(state.dst);
  state.settings=await api.post('/api/settings',{unit_limit_ignored:cur});
  renderComposer();
  toast(tt('transfer.unit_limit_warning_ignored_for',{dst:state.dst}));
}
async function saveConsole(){
  const on=document.getElementById('consoleChk').checked;
  state.settings=await api.post('/api/settings',{show_console:on});
  toast(on?tt('transfer.console_will_show_on_the_next'):tt('transfer.console_hidden_from_the_next_launch'));}
async function saveBrowserLaunch(){
  const on=document.getElementById('browserChk').checked;
  state.settings=await api.post('/api/settings',{open_browser:on});
  toast(on?tt('transfer.browser_will_open_automatically_on_the'):tt('transfer.the_launcher_will_print_the_address'));}
async function quitServer(){
  if(!confirm(tt('transfer.stop_the_medieval_2_gui_toolkit')))return;
  try{await api.post('/api/quit',{});}catch(e){}
  document.body.innerHTML=`<div class="empty" style="padding:60px">${tt('transfer.medieval_2_gui_toolkit_server_stopped')}<br>`
    +`<span class="count">${tt('transfer.run_launch_medieval2_gui_toolkit_bat')}</span></div>`;}
/* Restart the tool in place, so a setting the server only reads at startup
   ("Keep the console window open") can be applied without going back to the
   launcher. The server answers, lets go of the port, starts a replacement on the
   same address and ends itself; this page waits for the new one and reloads. */
async function restartServer(){
  const want=!!(document.getElementById('consoleChk')||{}).checked;
  if(!confirm(tt(want?'transfer.restart_with_console':'transfer.restart_without_console')))return;
  const m=document.getElementById('modal');
  m.className='modal';
  m.innerHTML=`<h2>${tt('transfer.restarting')}</h2><div class="mbody"><div class="count">
    ${tt('transfer.waiting_for_the_toolkit_to_come')}</div></div>`;
  overlay.classList.add('open');
  let r=null;
  try{r=await api.post('/api/restart',{console:want});}catch(e){}
  // 93a: no console interpreter to restart on - the setting waits for a launch
  if(r&&r.console_later){
    m.innerHTML=`<h2>${tt('transfer.console_at_next_launch')}</h2><div class="mbody"><div class="trnote">
      ${tt('transfer.console_at_next_launch_why')}</div></div>
      <div class="foot"><button class="primary" onclick="closeModal()">${tt('common.close')}</button></div>`;
    return;
  }
  // The old server stops answering the moment it hands the port over, so this
  // polls rather than waiting on the response.
  const t0=Date.now();
  const tick=async()=>{
    try{
      const p=await fetch('/api/ping',{cache:'no-store'});
      if(p.ok){location.reload();return;}
    }catch(e){}
    if(Date.now()-t0>45000){
      m.innerHTML=`<h2>${tt('transfer.it_has_not_come_back')}</h2><div class="mbody"><div class="trnote w-warn">${docPoints(
        tt('transfer.the_replacement_server_has_not_answered'),
        [tt('transfer.if_a_console_window_opened_the'),
         tt('transfer.otherwise_start_the_tool_again_with'),
         tt('transfer.nothing_was_written_to_your_mods')])}</div></div>
        <div class="foot"><button class="primary" onclick="location.reload()">${tt('transfer.try_this_page_again')}</button></div>`;
      return;
    }
    setTimeout(tick,700);
  };
  setTimeout(tick,1200);
}
/* Hand the user the diagnostic log as a file. A link rather than fetch+Blob so
   the browser's own download UI names it and drops it in Downloads - the point
   is that they can attach it to a message without ever finding config/. */
function downloadDiag(){
  const a=document.createElement('a');
  a.href='/api/diag'; a.download='';
  document.body.appendChild(a); a.click(); a.remove();
  toast(tt('transfer.diagnostic_log_saved_to_your_downloads'));}
async function saveClearBin(){
  await setClearBin(document.getElementById('clearBinChk').checked);}
async function saveSoldierBase(){
  const on=document.getElementById('soldierBaseChk').checked;
  state.settings=await api.post('/api/settings',{soldier_from_base:on});
  toast(on?tt('transfer.new_base_picks_will_default_the'):tt('transfer.soldier_defaults_to_the_source_unit'));}
async function reenableLimit(mod){
  const cur=(state.settings.unit_limit_ignored||[]).filter(m=>m!==mod);
  state.settings=await api.post('/api/settings',{unit_limit_ignored:cur});
  toast(tt('transfer.unit_limit_warning_re_enabled_for',{mod})); openSettings();
}

/* ---------- asset (texture/mesh) conflict resolver ---------- */
const modelsDir=()=>romeMod(state.dst)?'models_unit':'unit_models';
const modFolderName=()=>modelsDir()+'/'+(state.src||'').replace(/[^A-Za-z0-9._-]+/g,'_').replace(/^_+|_+$/g,'');
function assetConflictUI(type,r){
  const c=cfgFor(type);
  const list=r.asset_conflicts||[];
  // three buckets, each with its own resolution mode: battle-model assets (which
  // can be relocated), icons (located by name, can't be) and siege-engine files
  // (can't be either - their textures are baked into the mesh binaries).
  const aConf=list.filter(x=>x.kind!=='icon'&&x.kind!=='engine');
  const iConf=list.filter(x=>x.kind==='icon');
  const eConf=list.filter(x=>x.kind==='engine');
  const aDiff=aConf.filter(x=>!x.identical), aIdent=aConf.filter(x=>x.identical);
  const iDiff=iConf.filter(x=>!x.identical);
  const eDiff=eConf.filter(x=>!x.identical);
  const reloc=(c.asset_conflict==='reroute'||c.asset_conflict==='mod_folder');
  let html='';
  // --- meshes / textures: keep, overwrite, or relocate (which avoids conflicts entirely)
  if(aConf.length||reloc){
    const warn=aDiff.length&&!reloc;
    html+=`<fieldset class="assetconf" ${warn?'':'style="border-color:var(--edge)"'}>
      <legend class="${warn?'w-warn':''}">${tt('transfer.textures_meshes')}</legend>
      <div class="count">${docPoints(
        tt('transfer.file_s_already_exist_at_the',{aConf_n:aConf.length}),[
        `<b class="w-good">${aIdent.length}</b> ${tt('transfer.identical_so_they_are_reused')}`,
        `<b class="${aDiff.length?'w-warn':''}">${aDiff.length}</b> ${tt('transfer.differ')}`,
        r.reroute_dir?`<span class="w-good">${tt('transfer.relocating_file_s_so_those_have',{relocated_count:r.relocated_count,reroute_dir:esc(r.reroute_dir)})}</span>`:''])}</div>
      <div class="radio-row" style="margin-top:6px">
        <label><input type="radio" name="ac" value="mod_folder" ${c.asset_conflict==='mod_folder'?'checked':''}> ${tt('transfer.own_folder_default',{modFolderName:esc(modFolderName())})}</label>
        <label><input type="radio" name="ac" value="reroute" ${c.asset_conflict==='reroute'?'checked':''}> ${tt('transfer.reroute_choose_a_folder_under_unit')}</label>
        <label><input type="radio" name="ac" value="use_existing" ${c.asset_conflict==='use_existing'?'checked':''}> ${tt('transfer.keep_the_destinations_files')}</label>
        <label><input type="radio" name="ac" value="overwrite" ${c.asset_conflict==='overwrite'?'checked':''}> ${tt('transfer.overwrite_with_the_sources_backed_up')}</label>
      </div>
      <div id="rerouteBox" style="${c.asset_conflict==='reroute'?'':'display:none'};margin-top:8px">
        <div class="brbar">
          <input id="rrPath" value="${esc(c.asset_reroute_dir||'')}" placeholder="${modelsDir()}/MyFolder">
          <button onclick="brToggle()">${tt('common.browse')}</button>
        </div>
        <div id="brBox" style="${state.brOpen?'':'display:none'}">
          <div class="brbar" style="margin-top:6px">
            <button onclick="brUp()">${tt('transfer.up')}</button><span class="count" id="brNow"></span>
          </div>
          <div class="brlist" id="brList"></div>
          <div class="brbar" style="margin-top:6px">
            <input id="brNew" placeholder="${ttA('transfer.new_sub_folder_name')}">
            <button onclick="brMakeSub()">${tt('transfer.use_new_sub_folder')}</button>
          </div>
        </div>
      </div>
      ${reloc?`<div class="count" style="margin-top:6px">${tt(c.asset_conflict==='reroute'?'transfer.files_land_in_the_picked_folder':'transfer.files_keep_their_folder_structure_and')}</div>`:''}
      ${aDiff.length&&!reloc?`<div class="flist">${aDiff.map(x=>`<div class="frow"><span class="fp">${esc(x.rel)}</span><span class="fs">${tt('transfer.src_b_vs_dest_b',{src_size:x.src_size,dst_size:x.dst_size,x:x.src_size===x.dst_size?tt('transfer.same_size_different_bytes'):''})}</span></div>`).join('')}</div>`:''}
    </fieldset>`;
  }
  // --- icons: located by faction folder + dictionary, so they can't be relocated
  if(iConf.length){
    html+=`<fieldset class="assetconf" ${iDiff.length?'':'style="border-color:var(--edge)"'}>
      <legend class="${iDiff.length?'w-warn':''}">${tt('transfer.unit_card_info_icons')}</legend>
      <div class="count">${docPoints(tt('transfer.icon_s_already_exist',{iConf_n:iConf.length}),[
        `<b class="w-good">${iConf.length-iDiff.length}</b> ${tt('transfer.identical_differ',{iDiff:iDiff.length?'w-warn':'',iDiff_n:iDiff.length})}`,
        tt('transfer.icons_are_found_by_faction_folder'),
        r.replace_type?tt('transfer.to_import_a_card_over_s',{replace_type:esc(r.replace_type)}):''
        ])}</div>
      ${iDiff.length?`<div class="radio-row" style="margin-top:6px">
        <label><input type="radio" name="ic" value="use_existing" ${c.icon_conflict!=='overwrite'?'checked':''}> ${tt('transfer.keep_the_existing_icon')}</label>
        <label><input type="radio" name="ic" value="overwrite" ${c.icon_conflict==='overwrite'?'checked':''}> ${tt('transfer.overwrite_with_the_sources')}</label>
      </div>
      <div class="count" style="margin-top:6px">${c.icon_conflict==='overwrite'
        ?tt('transfer.icons_overwrite_every_folder',{n:iDiff.length})
        :tt('transfer.icons_keep_fills_only_empty_folders',{n:iDiff.length})}</div>
      <div class="flist">${iDiff.map(x=>`<div class="frow"><span class="fp">${esc(x.rel)}</span><span class="fs">${tt('transfer.src_b_vs_dest_b_2',{src_size:x.src_size,dst_size:x.dst_size})}</span></div>`).join('')}</div>`:''}
    </fieldset>`;
  }
  // --- siege-engine files: texture paths are baked into each mesh, so no relocation
  if(eConf.length){
    html+=`<fieldset class="assetconf" ${eDiff.length?'':'style="border-color:var(--edge)"'}>
      <legend class="${eDiff.length?'w-warn':''}">${tt('transfer.siege_engine_files')}</legend>
      <div class="count">${docPoints(tt('transfer.engine_file_s_already_exist',{eConf_n:eConf.length}),[
        `<b class="w-good">${eConf.length-eDiff.length}</b> ${tt('transfer.identical_differ_2',{eDiff:eDiff.length?'w-warn':'',eDiff_n:eDiff.length})}`,
        tt('transfer.each_mesh_has_its_texture_paths')])}</div>
      ${eDiff.length?`<div class="radio-row" style="margin-top:6px">
        <label><input type="radio" name="ec" value="use_existing" ${c.engine_conflict!=='overwrite'?'checked':''}> ${tt('transfer.keep_the_destinations_default_the_imported')}</label>
        <label><input type="radio" name="ec" value="overwrite" ${c.engine_conflict==='overwrite'?'checked':''}> ${tt('transfer.overwrite_which_also_re_skins_s',{dst:esc(state.dst)})}</label>
      </div>
      <div class="flist">${eDiff.map(x=>`<div class="frow"><span class="fp">${esc(x.rel)}</span><span class="fs">${tt('transfer.src_b_vs_dest_b_2',{src_size:x.src_size,dst_size:x.dst_size})}</span></div>`).join('')}</div>`:''}
    </fieldset>`;
  }
  // --- vanilla files the engine needs that the DESTINATION overrides
  const ovr=r.engine_dest_overrides||[];
  if(ovr.length){
    html+=`<fieldset class="assetconf"><legend class="w-warn">${tt('transfer.engine_override_warning')}</legend>
      <div class="count">${docPoints(tt('transfer.vanilla_file_s_the_engine_uses',{ovr_n:ovr.length,dst:esc(state.dst),src:esc(state.src)}),[
        tt('transfer.nothing_is_copied_s_version_wins',{dst:esc(state.dst)}),
        tt('transfer.check_these_by_hand')])}</div>
      <div class="flist">${ovr.map(p=>`<div class="frow"><span class="fp">${esc(p)}</span></div>`).join('')}</div>
    </fieldset>`;
  }
  // --- descr_engine_skeleton.txt entries (a mounted engine's `class` lands here)
  const skel=r.engine_skeleton_actions||[];
  if(skel.length){
    const kept=skel.filter(x=>x.action==='reuse');
    html+=`<fieldset class="assetconf" ${kept.length?'':'style="border-color:var(--edge)"'}>
      <legend class="${skel.some(x=>x.action==='vanilla')?'w-warn':''}">${tt('transfer.engine_skeletons_descr_engine_skeleton_txt')}</legend>
      <div class="count">${tt('transfer.an_entry_already_has_is_reused',{dst:esc(state.dst)})}</div>
      <div class="flist">${skel.map(x=>`<div class="frow"><span class="fp">${esc(x.name)}</span><span class="fs ${
        x.action==='vanilla'?'w-warn':x.action==='add'?'w-good':''}">${esc(x.action)}: ${esc(x.detail)}</span></div>`).join('')}</div>
    </fieldset>`;
  }
  return html;
}
function wireAssetConflict(type){const c=cfgFor(type);
  document.querySelectorAll('input[name=ac]').forEach(r=>r.onchange=()=>{c.asset_conflict=r.value;doPreview();});
  document.querySelectorAll('input[name=ic]').forEach(r=>r.onchange=()=>{c.icon_conflict=r.value;doPreview();});
  document.querySelectorAll('input[name=ec]').forEach(r=>r.onchange=()=>{c.engine_conflict=r.value;doPreview();});
  const rr=document.getElementById('rrPath');
  if(rr){rr.oninput=()=>{c.asset_reroute_dir=rr.value;};
         rr.onchange=()=>{c.asset_reroute_dir=rr.value;doPreview();};}
  if(state.brOpen&&c.asset_conflict==='reroute')brLoad(state.brPath||modelsDir());}

/* ---------- destination folder browser (for Reroute) ---------- */
function brToggle(){state.brOpen=!state.brOpen;
  const b=document.getElementById('brBox'); if(b)b.style.display=state.brOpen?'':'none';
  if(state.brOpen)brLoad(state.brPath||modelsDir());}
async function brLoad(path){
  let r; try{r=await api.get(`/api/dirs?mod=${encodeURIComponent(state.dst)}&path=${encodeURIComponent(path)}`);}
  catch(e){return;}
  if(r.error)return;
  state.brPath=r.path;
  const now=document.getElementById('brNow'); if(now)now.textContent=r.path+'/';
  const list=document.getElementById('brList'); if(!list)return;
  list.innerHTML=(r.dirs||[]).map(d=>`<div class="brrow" onclick="brEnter('${q1(esc(d))}')">📁 ${esc(d)}</div>`).join('')
    ||`<div class="count" style="padding:6px">${tt('transfer.no_sub_folders_here')}</div>`;
  brSetPath(r.path);
}
function brSetPath(p){const rr=document.getElementById('rrPath');
  cfgFor(state.editing).asset_reroute_dir=p; if(rr)rr.value=p;}
function brEnter(name){brLoad((state.brPath||modelsDir())+'/'+name);}
function brUp(){const p=(state.brPath||modelsDir()).split('/'); if(p.length>1){p.pop();brLoad(p.join('/'));}}
function brMakeSub(){const n=(document.getElementById('brNew')?.value||'').trim();
  if(!n){toast(tt('transfer.type_a_folder_name_first'));return;}
  brSetPath((state.brPath||modelsDir())+'/'+n.replace(/[\\/]+/g,'_'));
  doPreview();}

async function doPreview(){
  const type=state.editing; const box=document.getElementById('previewBox'); if(!box)return null;
  if(modelsPickEmpty(type)){
    box.innerHTML=`<div class="preview w-warn">${tt('transfer.no_battle_model_entries_are_ticked')}</div>`;
    return null;
  }
  box.innerHTML=`<div class="preview">${tt('common.planning')}</div>`;
  const r=await api.post('/api/plan',{source:state.src,dest:state.dst,unit:type,options:optsPayload(type)});
  if(state.editing!==type) return r;          // user switched units mid-plan
  if(r.error){box.innerHTML=`<div class="preview w-bad">${esc(r.error)}</div>`;
              paintSoldierAnim(null);return null;}
  paintSoldierAnim(r);
  // the "(soldier line)" animation line is shown beside the Soldier row instead
  const sumText=(r.summary||'').split('\n')
    .filter(l=>!/ANIMATION WARNING \(soldier line\)/.test(l)).join('\n');
  // a few plain sentences first; the engine's full report folds under them
  let html=planGlanceHtml(type,r,sumText)
    +`<details class="sumfold"${trSumOpen()?' open':''} ontoggle="trSumKeep(this.open)">
      <summary>${tt('transfer.glance_full_detail')}</summary>${renderSummary(sumText)}</details>`;
  cfgFor(type)._conflict=r.unit_conflict;
  cfgFor(type)._dictOwner=(r.unit_conflict&&!r.type_conflict)?(r.dict_conflict||''):'';
  // Having rendered the conflict fieldset (with its pre-filled rename defaults, editable
  // right here) IS the review step - don't also force a redundant "Apply again" pause in
  // doApply() for a unit whose resolution the user already saw and could adjust.
  if(r.unit_conflict) cfgFor(type)._resolved=true;
  if(r.unit_conflict) html+=conflictUI(type);
  html+=eopUI(type,r);
  html+=bannerUI(type,r);
  html=romeUI(r)+html+factionsUI(type,r);
  html+=mountSkinsUI(r);
  html+=skinsUI(type,r);
  html+=recruitUI(type,r);
  html+=assetConflictUI(type,r);
  box.innerHTML=html; wireConflict(type); wireEop(type); wireBanner(type); wireSkins(type); wireFactions(type); wireRome(type); wireMountSkins(type); wireRecruit(type); wireAssetConflict(type);
  return r;
}
/* Missing animations, shown against the row that can fix them.
   A skeleton is an animation pack the destination either has or hasn't - copying a
   battle model does not bring one along, and M2TW does not shrug it off: a model
   asking for an animation set the mod doesn't have takes the game down on load.
   The plan reports every missing skeleton in the summary, but this warning belongs
   beside the SOLDIER row and only when the soldier line's own model is the one
   asking, because switching that row to the base / replaced unit is the fix. An
   officer's or a mount's missing skeleton is not this row's to answer for.
   Filled in from the plan rather than at render time: renderComposer() is what
   builds the row, and it is renderComposer() that kicks off the plan. */
function paintSoldierAnim(r){
  const el=document.getElementById('soldierAnim'); if(!el)return;
  const c=cfgFor(state.editing), rep=isReplace(c);
  const who=rep?`“${esc(c.base_type||tt('transfer.the_replaced_unit'))}”`:tt('transfer.the_base_unit');
  const list=a=>(a||[]).map(s=>`<code>${esc(s)}</code>`).join(', ');
  const out=[];
  const miss=(r&&r.soldier_skeletons_missing)||[];
  if(miss.length){
    const mdl=(r.soldier_model_name||'').trim();
    out.push(`<b>${ttN('transfer.missing_animation_head',miss.length)}</b>
      <ul>
        <li>${mdl?tt('transfer.has_no_skeleton_asked',{dst:esc(state.dst),x:list(miss),mdl:esc(mdl)}):tt('transfer.has_no_skeleton',{dst:esc(state.dst),x:list(miss)})}</li>
        <li>${tt('transfer.a_soldier_entry_whose_animation_set')}</li>
        <li>${tt('transfer.fix_set_this_row_to_base',{who})}</li>
        <li>${tt('transfer.or_tick_bring_its_animations_below',{src:esc(state.src)})}</li>
      </ul>`);
  }
  out.push(animPortHtml(r));
  // Taking the base's soldier entry always loads, but it also swaps the animation
  // set - a pikeman animated as a swordsman fights wrong and nothing says why.
  const chg=(r&&r.soldier_anim_changed)||[];
  if(chg[0]&&chg[1]&&chg[0]!==chg[1]){
    out.push(`<b>${tt('transfer.different_animation_set')}</b>
      <ul>
        <li>${tt('transfer.this_unit_was_animated_as',{x:list(chg[0].split(', '))})}</li>
        <li>${tt('transfer.taking_the_soldier_line_from_animates',{who,x:list(chg[1].split(', '))})}</li>
        <li>${tt('transfer.it_will_load_but_attack_timing')}</li>
      </ul>`);
  }
  // An armour-upgrade entry is a visual swap; the engine never plays its skeleton.
  const cos=(r&&r.cosmetic_skeletons_missing)||[];
  if(cos.length){
    out.push(`<b>${tt('transfer.armour_upgrade_animations')}</b>
      <ul>
        <li>${tt('transfer.has_no_named_by_an_armour',{dst:esc(state.dst),x:list(cos)})}</li>
        <li>${tt('transfer.not_a_crash_the_engine_animates')}</li>
      </ul>`);
  }
  el.innerHTML=out.join('');
  el.hidden=!out.filter(Boolean).length;
}

/* 83: what "bring its animations" will do - per skeleton added, reused or
   renamed, its slots and the megabytes appended - and the switch for it. Shown
   whenever a copied model names a skeleton this mod's pack lacks, or once the
   switch has been turned off, so it can be turned back on. */
function animPortHtml(r){
  if(!r) return '';
  const c=cfgFor(state.editing), on=c.bring_animations!==false;
  const p=r.anim_port, err=r.anim_port_error;
  const missing=[...(r.missing_skeletons||[]),...(r.missing_weapon_skeletons||[])];
  if(!p && !err && on) return '';
  if(!on && !missing.length) return '';
  const box=`<label class="count"><input type="checkbox" ${on?'checked':''}
    onchange="animBringSet(this.checked)"> ${tt('transfer.bring_its_animations_from_s_packs',{src:esc(state.src)})}</label>`;
  if(!on) return `<b>${tt('transfer.animations')}</b><div>${box}</div>`;
  if(err) return `<b>${tt('transfer.animations_not_brought')}</b><div>${box}</div><div class="count">${esc(err)}</div>`;
  const t=p.totals, mb=((t['anim bytes appended']+t['skeleton bytes appended'])/1e6).toFixed(2);
  const say={add:tt('transfer.added'),rename:tt('transfer.added_as'),reuse:tt('transfer.already_there'),reuse_as:tt('transfer.already_there_as')};
  const rows=p.skeletons.map(k=>{
    const a=k.animations||{}, app=(a.append||0)+(a.append_renamed||0), re=(a.reuse||0)+(a.reuse_content||0);
    return `<li><code>${esc(k.name)}</code>${tt('transfer.slots_from_animations_appended',{weapon:k.weapon?` <span class="v3tag">${tt('transfer.weapon')}</span>`:'',x:say[k.action],x2:k.dest_name!==k.name?` <code>${esc(k.dest_name)}</code>`:'',slots:k.slots,app,re:re?tt('transfer.from_ones_already_has',{re,dst:esc(state.dst)}):''})}</li>`;}).join('');
  const keep=c.keep_rebuildable!==false, lo=r.anim_loose;
  const kbox=`<label class="count"><input type="checkbox" ${keep?'checked':''}
    onchange="animKeepSet(this.checked)"> ${tt('transfer.keep_it_rebuildable_loose_cas_files')}</label>`;
  let kept='';
  if(keep && lo && (lo.files || lo.skeletons.length)){
    kept=`<div class="count">${tt('transfer.loose_cas_file_s_mb_and',{cas:lo.cas,x:lo.evt?` ${tt('transfer.and_evt',{evt:lo.evt})}`:'',x2:(lo.bytes/1e6).toFixed(2),skeletons_n:lo.skeletons.length,x3:lo.present?tt('transfer.file_s_already_there_are_left',{present:lo.present}):''})}</div>`
      +(lo.notes.length?`<ul>${lo.notes.map(n=>`<li>${esc(n)}</li>`).join('')}</ul>`:'');
  } else if(!keep){
    kept=`<div class="count">${tt('transfer.only_the_packs_are_written_a')}</div>`;
  }
  return `<b>${tt('transfer.animations_brought')}</b><div>${box}</div>
    <ul>${rows}</ul>
    <div class="count">${tt('transfer.animation_s_mb_appended_to_s',{x:t['animations append']+t['animations append_renamed'],mb,dst:esc(state.dst)})}</div>
    <div>${kbox}</div>${kept}`;
}
function animKeepSet(on){
  const c=cfgFor(state.editing);
  c.keep_rebuildable=!!on;
  renderComposer();
}
function animBringSet(on){
  const c=cfgFor(state.editing);
  c.bring_animations=!!on;
  renderComposer();
}
/* Where the unit's EDU block gets written. Shown whenever the destination has an
   M2TWEOP folder OR the source unit is an EOP unit - the second case matters even
   with no folder, because that is the transfer that silently demotes a unit into
   the EDU and pushes the mod towards the 500 cap. */
function eopUI(type,r){
  const c=cfgFor(type);
  // no unit is written in 'models' mode, so there is no file for one to go in
  if(r.models_mode) return '';
  // Replacing has nothing to choose: the rewritten block stays in whichever file
  // the replaced unit already lives in, EDU or M2TWEOP.
  if(r.replace_type) return `<fieldset class="assetconf" style="margin-top:10px;border-color:var(--edge)">
    <legend>${tt('transfer.which_file_this_unit_is_written')}</legend>
    <div class="count">${tt('transfer.it_replaces_where_it_already_is',{replace_type:esc(r.replace_type),eop_file:r.eop_file?` ${tt('transfer.in')} <span class="path">${esc(r.eop_file)}</span>`:` ${tt('transfer.in_export_descr_unit_txt')}`,VANILLA_UNIT_LIMIT})}</div></fieldset>`;
  if(!r.dest_has_eop && !r.source_is_eop) return '';
  const auto=r.source_is_eop?tt('transfer.m2tweop_unit_file_the_source_unit'):'export_descr_unit.txt';
  return `<fieldset class="assetconf" style="margin-top:10px${r.source_is_eop&&!r.dest_has_eop?';border-color:var(--warn)':''}">
    <legend${r.source_is_eop?' class="w-warn"':''}>${tt('transfer.which_file_this_unit_is_written')}</legend>
    <div class="count">${docPoints(
      r.source_is_eop?tt('transfer.is_an_m2tweop_unit_in_the',{type:esc(type)})
                     :tt('transfer.where_this_unit_lands_in',{dst:esc(state.dst)}),[
      r.dest_has_eop?tt('transfer.has_an_eop_folder_so_it',{dst:esc(state.dst)})
                    :tt('transfer.has_no_eop_folder_set_so',{dst:esc(state.dst)}),
      r.dest_has_eop?tt('transfer.m2tweop_units_dont_count_against_the',{VANILLA_UNIT_LIMIT})
                    :tt('transfer.it_therefore_does_count_against_the',{VANILLA_UNIT_LIMIT})])}
    </div>
    ${r.dest_has_eop?`<div class="radio-row" style="margin-top:6px">
      <label><input type="radio" name="eopt" value="auto" ${(c.eop_target||'auto')==='auto'?'checked':''}> ${tt('transfer.same_as_the_source',{auto:esc(auto)})}</label>
      <label><input type="radio" name="eopt" value="eop" ${c.eop_target==='eop'?'checked':''}> ${tt('transfer.m2tweop_unit_file')}</label>
      <label><input type="radio" name="eopt" value="edu" ${c.eop_target==='edu'?'checked':''}> export_descr_unit.txt</label>
    </div>`:''}
    ${r.eop_file?`<div class="count" style="margin-top:6px">${tt('transfer.will_be_written_to',{eop_file:esc(r.eop_file)})}</div>`:''}
  </fieldset>`;
}
/* 92d: a banner the unit carries that the destination has not got. It used to
   be copied as it was, for Health to find afterwards; the plan names it, and
   the choice is here: bring the banner across, or use one the destination has. */
function bannerUI(type,r){
  const acts=r.banner_actions||[];
  if(!acts.length) return '';
  const c=cfgFor(type);
  const rows=acts.map(a=>`<li><code>banner ${esc(a.kind)} ${esc(a.name)}</code>: ${
    a.action==='port'?tt('transfer.banner_row_port',{detail:esc(a.detail)})
    :a.action==='swap'?tt('transfer.banner_row_swap',{to:esc(a.detail)})
    :tt('transfer.banner_row_drop',{detail:esc(a.detail||'')})}</li>`).join('');
  return `<fieldset class="assetconf" style="margin-top:10px">
    <legend>${tt('transfer.banner_legend',{dst:esc(state.dst)})}</legend>
    <ul class="count" style="margin:4px 0 6px 18px;padding:0">${rows}</ul>
    <div class="radio-row">
      <label><input type="radio" name="banm" value="port" ${c.banner_mode!=='swap'?'checked':''}> ${tt('transfer.banner_port')}</label>
      <label><input type="radio" name="banm" value="swap" ${c.banner_mode==='swap'?'checked':''}> ${tt('transfer.banner_swap')}</label>
    </div></fieldset>`;
}
/* Which destination faction each source faction is written under: the EDU's
   ownership and era lines, the modeldb's skin records and the card folders all
   follow it. Both names on both sides, since one code can be two different
   factions (the game's england is England, DaC's is Mordor) and one faction two
   codes (jerusalem, orderjeru); a row the plan is unsure of is flagged. */
function factionsUI(type,r){
  const rows=r.faction_rows||[]; if(!rows.length) return '';
  const dests=r.dest_factions||[];
  const say={missing:'transfer.fac_flag_missing',dropped:'transfer.fac_flag_dropped',
    name_differs:'transfer.fac_flag_name_differs',shared:'transfer.fac_flag_shared'};
  const body=rows.map(x=>`<tr${x.flags.length?' class="w-warn"':''}>
    <td><img class="trfaccard" src="${iconUrl(state.src,type,'card',x.src)}" alt="" loading="lazy"
      onerror="this.style.visibility='hidden'"></td>
    <td>${esc(facTwoNames(x.src,x.src_name))}</td><td>&rarr;</td>
    <td><select class="trFacPick" data-fac="${esc(x.src)}" title="${ttA('transfer.fac_pick_title',{dst:state.dst})}">
      <option value=""${x.dest?'':' selected'}>${tt('transfer.fac_left_out')}</option>${dests.map(d=>
      `<option value="${esc(d.code)}"${d.code===x.dest?' selected':''}>${esc(facTwoNames(d.code,d.name))}</option>`).join('')}</select></td>
    <td><button class="trFacView" data-fac="${esc(x.src)}" title="${ttA('transfer.fac_view_title')}">3D</button></td>
    <td class="count">${x.flags.map(f=>tt(say[f],{src:esc(facTwoNames(x.src,x.src_name)),
      dest:esc(x.dest?facTwoNames(x.dest,x.dest_name):'')})).join(' ')}</td></tr>`).join('');
  // folds like the editors' sections (user request 2026-12-02); the heading
  // counts the rows that want a look, so a folded one still says so
  const warn=rows.filter(x=>x.flags.length).length,saved=Object.keys(trFacSaved()).length;
  return `<fieldset class="assetconf ${foldCls('tr.factions')}" data-fold="tr.factions" style="margin-top:10px">
    <h4>${tt('transfer.fac_legend',{src:esc(state.src),dst:esc(state.dst)})}
      ${warn?`<span class="w-warn">${ttN('transfer.fac_need_a_look',warn)}</span>`:''}</h4>
    <div class="count">${tt('transfer.fac_lead')}</div>
    <table class="trfactable">${body}</table>
    <div class="count">${saved?`${ttN('transfer.fac_saved',saved,{src:esc(state.src),dst:esc(state.dst)})}
      <button class="mini" onclick="trFacForget()">${tt('transfer.fac_forget')}</button>`
      :tt('transfer.fac_saved_none',{src:esc(state.src),dst:esc(state.dst)})}</div></fieldset>`;
}
/* A Rome: Total War unit (romeport.py): it moves, rides and shoots as this mod's own
   units do, the likest one chosen by its weapons, and each choice can be changed. */
function romeUI(r){
  const x=r.rome; if(!x) return '';
  const pick=(kind,key,row)=>`<select class="romePick" data-kind="${kind}" data-key="${esc(key)}">${row.choices.map(o=>
    `<option value="${esc(o.id)}"${o.id===row.pick?' selected':''}>${esc(o.label)} (${ttN('transfer.rome_units',o.units)})</option>`).join('')}</select>`;
  const line=(what,theirs,html)=>`<tr><td>${what}</td><td class="count">${esc(theirs)}</td><td>&rarr;</td><td>${html}</td></tr>`;
  const back=x.to==='rome';
  return `<fieldset class="assetconf" style="margin-top:10px"><h4>${tt(back?'transfer.rome_legend_back':'transfer.rome_legend')}</h4>
    <div class="count">${tt(back?'transfer.rome_lead_back':'transfer.rome_lead',{dst:esc(state.dst)})}</div>
    <table class="trfactable">${x.moves.map(m=>line(tt('transfer.rome_moves',{model:esc(m.entry)}),m.rome,pick('moves',m.entry,m))).join('')}${
      x.mount?line(tt('transfer.rome_rides'),x.mount.rome,pick('mount','',x.mount)):''}${
      x.engine?line(tt('transfer.rome_serves'),x.engine.rome,pick('engine','',x.engine)):''}${
      x.looks?line(tt('transfer.rome_look'),'',`<select class="romePick" data-kind="look" data-key="">${Array.from({length:x.looks.of},(_,i)=>
        `<option value="${i}"${i===x.looks.pick?' selected':''}>${tt('transfer.rome_look_n',{n:i+1,of:x.looks.of})}</option>`).join('')}</select>`):''}${
      x.missiles.map(m=>line(tt('transfer.rome_shoots'),m.rome,pick('missiles',m.rome,m))).join('')}</table>
    <div class="count">${tt('transfer.rome_left')}<ul>${x.left.map(s=>`<li>${esc(s)}</li>`).join('')}</ul></div></fieldset>`;
}
function wireRome(type){const c=cfgFor(type);
  document.querySelectorAll('.romePick').forEach(s=>s.onchange=()=>{
    const r=c.rome=Object.assign({},c.rome);
    if(['mount','engine','look'].includes(s.dataset.kind))r[s.dataset.kind]=s.value;
    else r[s.dataset.kind]=Object.assign({},r[s.dataset.kind],{[s.dataset.key]:s.value});
    doPreview();loadFields(type);});
}
/* The picks are remembered per source and destination pair (user request
   2026-12-02: "setup default configuration for xy mod link ... remember what we
   do once"): a faction mapped once is mapped the same way for every later unit
   from that mod into that one, until picked again or forgotten. */
const trFacKey=()=>`${state.src}>${state.dst}`;
function trFacSaved(){
  return Object.assign({},((state.settings||{}).faction_maps||{})[trFacKey()]||{});
}
function trFacRemember(fac,to){
  const all=Object.assign({},(state.settings||{}).faction_maps||{});
  all[trFacKey()]=Object.assign({},all[trFacKey()]||{},{[fac]:to});
  state.settings.faction_maps=all;
  api.post('/api/settings',{faction_maps:all});
}
function trFacForget(){
  const all=Object.assign({},(state.settings||{}).faction_maps||{});
  delete all[trFacKey()];
  state.settings.faction_maps=all;
  api.post('/api/settings',{faction_maps:all});
  // this session's picks were the saved ones too: drop them so the plan
  // proposes afresh
  Object.values(state.cfg||{}).forEach(c=>{c.faction_map={};});
  doPreview();
}
function wireFactions(type){const c=cfgFor(type);
  document.querySelectorAll('.trFacPick').forEach(s=>s.onchange=()=>{
    c.faction_map=Object.assign({},c.faction_map,{[s.dataset.fac]:s.value});
    trFacRemember(s.dataset.fac,s.value);doPreview();});
  document.querySelectorAll('.trFacView').forEach(b=>b.onclick=()=>trFacView(b.dataset.fac));
}
/* The docked 3D column, opened on the source unit's model wearing that
   faction's skin. */
async function trFacView(fac){
  if(!cmpPrevOn()) cmpPrevShow();
  else if(cmpPrevFolded) cmpPrevFold();
  const e=cmpPrevEntries().find(x=>x.mod===state.src);
  if(!e) return;
  cmpPrevWant[state.editing]=e.key; cmpPrevBar(); await cmpPrevMount();
  for(let i=0;i<40&&!(typeof v3!=='undefined'&&v3&&v3.info&&v3.info.skins);i++)
    await new Promise(ok=>setTimeout(ok,100));
  if(typeof v3==='undefined'||!v3||!v3.info) return;
  const k=(v3.info.skins||[]).findIndex(s=>(s.factions||[]).includes(fac));
  if(k>=0&&v3.skin!==k) v3SetSkin(k);
}
/* 2026-12-19: the owners the unit's mount has no skin for, and the one each is
   given (transfer._mount_owner_skins). Nothing to show where there is only the
   one to give, or the destination's own entry is kept: the plan's text says it. */
function mountSkinsUI(r){
  const rows=(r.mount_skin_rows||[]).filter(x=>x.choices.length>1); if(!rows.length) return '';
  const body=rows.map(x=>`<tr><td>${esc(facLabel(x.owner))}</td><td>&rarr;</td>
    <td><select class="trMountSkin" data-fac="${esc(x.owner)}" aria-label="${ttA('transfer.mount_skin_legend')}">${x.choices.map(k=>
      `<option value="${esc(k.key)}"${k.key===x.skin?' selected':''}>${esc(facLabel(k.faction))} · ${esc(k.texture.split('/').pop())}</option>`).join('')}</select></td>
    <td>${x.choices.filter(k=>k.key===x.skin).map(k=>
      `<img class="trmountskin" src="/model_texture?mod=${enc(state.src)}&rel=${enc(k.texture)}&small=1" alt="">`).join('')}</td></tr>`).join('');
  return `<fieldset class="assetconf" style="margin-top:10px">
    <legend>${tt('transfer.mount_skin_legend')}</legend>
    <div class="count w-warn">${tt('transfer.mount_skin_lead',{mount:esc(rows[0].entry)})}</div>
    <table class="trfactable">${body}</table></fieldset>`;
}
function wireMountSkins(type){const c=cfgFor(type);
  document.querySelectorAll('.trMountSkin').forEach(s=>s.onchange=()=>{
    c.mount_skins=Object.assign({},c.mount_skins,{[s.dataset.fac]:s.value});doPreview();});
}
/* 92c: only the skins the new owners wear. Off by default; the plan states
   what it saved. */
function skinsUI(type,r){
  if(r.models_mode) return '';
  const c=cfgFor(type);
  const saved=r.skins_dropped?`<div class="count">${tt('transfer.own_skins_saved',{
    dropped:r.skins_dropped,files:r.skins_saved_files,mb:(r.skins_saved_bytes/1e6).toFixed(1),
    kept:esc((r.skins_kept||[]).join(', '))})}</div>`:'';
  return `<fieldset class="assetconf" style="margin-top:10px">
    <legend>${tt('transfer.own_skins_legend')}</legend>
    <label class="chk"><input type="checkbox" id="ownSkins" ${c.own_skins_only?'checked':''}>
      ${tt('transfer.own_skins_label')}</label>${saved}</fieldset>`;
}
/* 92b: "Let the faction recruit them" - the pools the transfer adds with the
   unit, each listed, or why there are none. */
function recruitUI(type,r){
  if(r.models_mode||r.replace_type) return '';
  const c=cfgFor(type), pools=r.recruit_pools||[];
  const list=pools.length?`<ul class="count" style="margin:4px 0 0 18px;padding:0">${pools.slice(0,12).map(p=>
    `<li>${esc(p.line)} · ${esc(p.level)} <code>${esc(p.requires)}</code></li>`).join('')}${
    pools.length>12?`<li>${tt('transfer.recruit_more',{n:pools.length-12})}</li>`:''}</ul>`
    :(c.set_recruitment&&r.recruit_none?`<div class="count w-warn">${esc(r.recruit_none)}</div>`:'');
  // 96f: the source's buildings that train it and the destination lacks whole
  const miss=c._missLines=r.recruit_missing_lines||[];
  const bring=miss.length?`<div class="count" style="margin-top:6px">${tt('transfer.recruit_missing_lines',{src:esc(state.src),dst:esc(state.dst),lines:esc(miss.join(', '))})}
    <button onclick="transferBringLines()">${tt('transfer.bring_the_building')}</button></div>`:'';
  return `<fieldset class="assetconf" style="margin-top:10px">
    <legend>${tt('transfer.recruit_legend')}</legend>
    <label class="chk"><input type="checkbox" id="setRecruit" ${c.set_recruitment?'checked':''}>
      ${tt('transfer.recruit_label')}</label>${list}${bring}</fieldset>`;
}
/* Opens Phase 76's building import on the destination with those lines picked.
   It takes this dialog's place, so the transfer is applied first: a pool comes
   across only for a unit the destination already has. */
function transferBringLines(){
  const lines=(cfgFor(state.editing)||{})._missLines||[];
  if(!lines.length||typeof bimOpen!=='function')return;
  if(!confirm(tt('transfer.bring_the_building_confirm',{dst:state.dst,lines:lines.join(', ')})))return;
  bimOpen({into:state.dst,from:state.src,lines});
}
function wireRecruit(type){const c=cfgFor(type), b=document.getElementById('setRecruit');
  if(b)b.onchange=()=>{c.set_recruitment=b.checked;doPreview();};
}
function wireSkins(type){const c=cfgFor(type), b=document.getElementById('ownSkins');
  if(b)b.onchange=()=>{c.own_skins_only=b.checked;doPreview();};
}
function wireBanner(type){const c=cfgFor(type);
  document.querySelectorAll('input[name=banm]').forEach(x=>x.onchange=()=>{c.banner_mode=x.value;doPreview();});
}
function wireEop(type){const c=cfgFor(type);
  document.querySelectorAll('input[name=eopt]').forEach(x=>x.onchange=()=>{c.eop_target=x.value;doPreview();});
}
/* Naming the unit that is about to be written.

   THREE names, not two, and the third is the one anyone actually meant. `type`
   is the engine's internal key and `dictionary` is the localisation key; neither
   is seen in game. What the player reads is the `name` half of the
   text/export_units.txt record, and a new dictionary key gets a brand-new
   record - which used to be copied wholesale from the source unit. So "New
   unit" would take every field you filled in, write the unit under its new type
   and its new dictionary, and still call it what the original was called, with
   no box anywhere that said otherwise.

   It is prefilled with the source's name because that is what the record would
   have said, so the box shows the truth before it is touched. */
function conflictUI(type){const c=cfgFor(type);const u=state.data.units.find(x=>x.type===type);
  // Only the dictionary clashes: the type is free, so it keeps its own, and there
  // is nothing of this type to overwrite.
  const dictOnly=!!c._dictOwner;
  if(dictOnly&&c.on_conflict==='overwrite')c.on_conflict='rename';
  if(!c.new_type)c.new_type=dictOnly?type:type+' (copy)'; if(!c.new_dictionary)c.new_dictionary=u.dictionary+'_copy';
  if(c.new_name==null)c.new_name=u.name||'';
  const nameRow=`<label>${tt('transfer.displayed_name_what_the_player_reads')}
      <span class="nmcopy"><input id="nn" value="${esc(c.new_name)}">
      <button type="button" onclick="trNameFromType()" title="${ttA('common.name_from_type_title')}">${tt('common.name_from_type')}</button></span></label>`;
  // Same mod = the "new unit" flow: the clash with the original is the whole point,
  // so ask for the new unit's names instead of warning about a conflict.
  const sameMod=state.src===state.dst;
  if(sameMod) return `<fieldset style="margin-top:10px"><legend>${tt('transfer.name_for_the_new_unit')}</legend>
    <div class="rename-fields" id="rf" style="padding-left:0">
      <label>${tt('transfer.new_type')}<input id="nt" value="${esc(c.new_type)}"></label>
      <label>${tt('transfer.new_dictionary')}<input id="nd" value="${esc(c.new_dictionary)}"></label>
      ${nameRow}
    </div>
    <div class="count">${docPoints(tt('transfer.the_original_stays_as_it_is',{type:esc(type)}),[
      tt('transfer.type_and_dictionary_are_internal_keys'),
      tt('transfer.displayed_name_is_the_one_on'),
      tt('transfer.the_descriptions_are_copied_from_the')])}</div></fieldset>`;
  return `<fieldset style="margin-top:10px;border-color:var(--warn)"><legend class="w-warn">${dictOnly?tt('transfer.dictionary_already_used_in_destination'):tt('transfer.unit_already_exists_in_destination')}</legend>
    ${dictOnly?`<div class="count">${docPoints(tt('transfer.dictionary_is_used_by',{dict:esc(u.dictionary),owner:esc(c._dictOwner)}),[
      tt('transfer.two_units_on_one_dictionary_share')])}</div>`:''}
    <div class="radio-row">
      <label><input type="radio" name="cf" value="rename" ${c.on_conflict==='rename'?'checked':''}> ${tt('transfer.rename')}</label>
      ${dictOnly?'':`<label><input type="radio" name="cf" value="overwrite" ${c.on_conflict==='overwrite'?'checked':''}> ${tt('transfer.overwrite_existing')}</label>`}
      <label><input type="radio" name="cf" value="skip" ${c.on_conflict==='skip'?'checked':''}> ${tt('transfer.skip')}</label>
    </div>
    <div class="rename-fields" id="rf">
      <label>${tt('transfer.new_type')}<input id="nt" value="${esc(c.new_type)}"></label>
      <label>${tt('transfer.new_dictionary')}<input id="nd" value="${esc(c.new_dictionary)}"></label>
      ${nameRow}
    </div></fieldset>`;
}
// "Copy from type": the displayed name becomes what the New type box says
function trNameFromType(){
  const c=cfgFor(state.editing),nt=document.getElementById('nt'),nn=document.getElementById('nn');
  const v=((nt&&nt.value)||c.new_type||'').trim(); if(!v)return;
  c.new_name=v; if(nn)nn.value=v;
}
function wireConflict(type){const c=cfgFor(type);
  document.querySelectorAll('input[name=cf]').forEach(r=>r.onchange=()=>{c.on_conflict=r.value;document.getElementById('rf').style.display=r.value==='rename'?'':'none';});
  const nt=document.getElementById('nt'),nd=document.getElementById('nd');
  const nn=document.getElementById('nn');
  if(nt)nt.oninput=()=>c.new_type=nt.value; if(nd)nd.oninput=()=>c.new_dictionary=nd.value;
  if(nn)nn.oninput=()=>c.new_name=nn.value;
  const rf=document.getElementById('rf');
  if(rf&&state.src!==state.dst)rf.style.display=c.on_conflict==='rename'?'':'none';
}

const PROG_ICON={pending:'·',current:'⟳',done:'✓',error:'✗',skipped:'~'};
const PROG_CLS={current:'w-warn',done:'w-good',error:'w-bad',skipped:''};
// `fail` ({unit, error}) ends a run that stopped: the reason in words, and
// a way out of the box, which used to hold only the ✗
function renderProgress(types,status,fail){
  const done=status.filter(s=>s==='done'||s==='error'||s==='skipped').length;
  const curIdx=status.indexOf('current');
  const pct=types.length?Math.round((done/types.length)*100):0;
  const rows=types.map((t,i)=>{
    const st=status[i];
    return `<div class="proglist-row ${PROG_CLS[st]||''}"><span class="pi">${PROG_ICON[st]}</span> ${esc(t)}</div>`;
  }).join('');
  document.getElementById('modal').innerHTML=`<h2>${tt('transfer.transferring')}</h2>
    <div class="mbody">
      <div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div>
      <div class="count" style="margin:8px 0 12px">${tt('transfer.of_done',{done,types_n:types.length,curIdx:curIdx>=0?`: <b>${esc(types[curIdx])}</b>`:''})}</div>
      <div class="proglist">${rows}</div>
      ${fail?`<div class="w-bad" style="margin-top:10px;white-space:pre-wrap">${esc(fail.unit)}: ${esc(fail.error)}</div>`:''}
    </div>${fail?`<div class="foot"><button onclick="closeModal()">${tt('common.close')}</button>
      <button class="primary" onclick="reportOpen('transfer',${esc(JSON.stringify(`${state.src} -> ${state.dst}, ${fail.unit}: ${fail.error}`))})">${tt('report.report_this')}</button></div>`:''}`;
}

/* Real progress for the long BMDB jobs (the scan and the cleanup). Each is ONE
   request that runs for seconds, so the server reports where it is under a job id
   and this polls that id alongside the request - a bar parked at a made-up width
   is exactly what this replaces. Polling stops the moment the request settles. */
const newJob=()=>'j'+Date.now().toString(36)+Math.random().toString(36).slice(2,7);
function jobBox(title,note){
  document.getElementById('modal').innerHTML=`<h2>${esc(title)}</h2>
    <div class="mbody">
      <div class="progress-track"><div class="progress-fill" id="jobFill" style="width:0%"></div></div>
      <div class="count" style="margin-top:8px"><b id="jobPct">0%</b>
        <span id="jobStep">${tt('transfer.starting')}</span></div>
      <div class="count" style="margin-top:10px">${note}</div>
    </div>`;
}
// Only touches the bar if it is still on screen - the job's own result replaces
// the modal, and a late poll must not paint over it.
function jobPaint(pct,label){
  const f=document.getElementById('jobFill'); if(!f)return;
  f.style.width=Math.max(0,Math.min(100,pct))+'%';
  document.getElementById('jobPct').textContent=pct+'%';
  document.getElementById('jobStep').textContent=label||'';
}
// The server's progress for `job`, into jobPaint's bar every 300 ms for as
// long as live() says the job is still the one on screen.
async function jobWatch(job,live){
  while(live()){
    await new Promise(r=>setTimeout(r,300));
    if(!live())break;
    // one try, no retries: a dropped poll just means the next one paints instead
    let p=null; try{p=await api.get('/api/progress?job='+enc(job),1);}catch(e){}
    if(live()&&p&&typeof p.pct==='number')jobPaint(p.pct,p.label||'');
  }
}
async function runJob(job,title,note,run){
  let done=false;
  jobBox(title,note);
  jobWatch(job,()=>!done);
  try{ return await run(); } finally{ done=true; }
}
async function doApply(){
  const types=composerList.length?composerList:[state.editing];
  // renderProgress rewrites the modal, and the run ends in closeModal either
  // way - the column has nothing left to be docked to from here on
  cmpPrevDrop();
  // ensure conflicts are resolved: preview each; if conflict and not yet resolved, focus it
  for(const t of types){
    if(modelsPickEmpty(t)){
      state.editing=t; renderComposer();
      toast(tt('transfer.tick_at_least_one_battle_model',{x:t})); return;
    }
    const r=await api.post('/api/plan',{source:state.src,dest:state.dst,unit:t,options:optsPayload(t)});
    if(r.error){toast(`${t}: ${r.error}`);state.editing=t;renderComposer();await doPreview();return;}
    if((r.errors||[]).length){toast(`${t}: ${r.errors[0]}`);state.editing=t;renderComposer();return;}
    if(r.base_error){toast(`${t}: ${r.base_error}`);state.editing=t;renderComposer();return;}
    if(r.option_error){toast(`${t}: ${r.option_error}`);state.editing=t;renderComposer();return;}
    // A unit that already exists no longer stops the first Apply to show a
    // probe: the conflict is settled the way the dialog already says (rename,
    // with its pre-filled names, unless another choice was made), and the
    // toast at the end names what was written.
    if(r.unit_conflict) cfgFor(t)._resolved=true;
    // a faction matched by code alone whose names differ, two landing on one,
    // or one left out: said once more before anything is written
    const unsure=(r.faction_rows||[]).filter(x=>x.flags.length&&x.how!=='picked');
    if(unsure.length&&!confirm(tt('transfer.fac_confirm',{unit:t,list:unsure.map(x=>
        `${facTwoNames(x.src,x.src_name)} -> ${x.dest?facTwoNames(x.dest,x.dest_name):tt('transfer.fac_left_out')}`).join('\n')}))){
      state.editing=t;renderComposer();return;
    }
  }
  let ok=0,skip=0,last=null;
  const made=[];                 // the unit types this run wrote, in order
  const status=types.map(()=>'pending');
  for(let i=0;i<types.length;i++){
    const t=types[i];
    status[i]='current'; renderProgress(types,status);
    const res=await api.post('/api/apply',{source:state.src,dest:state.dst,unit:t,
      options:optsPayload(t),
      // once per batch, after the last unit - clearing it earlier just lets the
      // game recompile the cache before the batch has finished writing
      clear_strings_bin:clearBinOn()&&i===types.length-1});
    if(res.error){status[i]='error';renderProgress(types,status,{unit:t,error:res.error});return;}
    if(res.strings_bin)last=res;
    if(res.plan&&res.plan.skipped){skip++;status[i]='skipped';} else {ok++;status[i]='done';
      if(res.plan&&res.plan.resolved_type&&!isModels(cfgFor(t)))made.push(res.plan.resolved_type);}
    renderProgress(types,status);
  }
  closeModal();
  const repl=types.filter(t=>isReplace(cfgFor(t))).length;
  const mdl=types.filter(t=>isModels(cfgFor(t))).length;
  // a models-only run wrote no unit, so counting units is the one thing not to say
  toast(mdl===ok
    ? tt('transfer.imported_the_battle_models_of_unit',{ok,dst:state.dst})
    : tt('transfer.unit_s_undo_in_log',{x:state.src===state.dst?tt('transfer.created'):repl===ok?tt('transfer.replaced'):tt('transfer.transferred'),ok,x2:repl&&repl!==ok?tt('transfer.replaced_2',{repl}):'',mdl:mdl?tt('transfer.models_only_2',{mdl}):'',skip:skip?tt('transfer.skipped',{skip}):'',x3:binMsg(last)}),4200);
  // the Unit Creator's "new entry from a tier", remembered until the unit exists
  const ugLater=types.map(t=>cfgFor(t)._ugNewFrom).filter(Boolean);
  // these ones are done - leaving them ticked invites transferring them twice
  clearSelection();
  state.cfg={};
  if(state.dst===state.src){
    // The Unit Creator: the unit just made opens in the Unit Editor, so the
    // next thing done to it does not start with finding it in the list.
    const fresh=state.mode==='edit'&&made.length===1?made[0]:'';
    try{ await loadSource(); }catch(e){}
    if(fresh&&state.mode==='edit'&&typeof openEditor==='function'){
      await openEditor(fresh);
      if(ugLater.length&&state.ed&&state.ed.unit===fresh)edAddArmourTier(ugLater[0]);
    }else if(ugLater.length)toast(tt('modelpicker.ug_new_not_set_up'),5200);
  }
}

/* ---------- batch open ---------- */
function openBatch(){ if(!state.selected.size)return; openComposer([...state.selected]); }
