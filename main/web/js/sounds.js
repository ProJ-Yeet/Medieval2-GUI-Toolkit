/* sounds.js - Unit Sounds mode: which voice-bank entry a unit speaks with

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* ======================= SOUNDS MODE =======================
   The unit VOICE BANK (data/export_descr_sounds_units_voice.txt): which .wav files
   a unit's soldiers shout when you select them.

   A unit's voice needs two things that have to agree: a `unit <type>` entry inside
   one accent/class block of the bank, and the EDU's `accent` + `voice_type` fields
   pointing at that same block. Get one without the other and the unit is silent -
   which is why every row here writes both, and why the accent/class of a row snap
   to whatever donor you pick instead of being editable independently.

   Everything is staged in memory and written in one apply, straight into the mod,
   through the same backups + 🕑 Log undo as a transfer. (The prototype this grew
   out of needed a .bat to generate reference files, a hand-run editor, exported
   patch CSVs, and a second .bat to fold them back in - none of that exists here.) */
async function loadSounds(){
  const mod=state.src;
  main.innerHTML=`<div class="empty">${tt('common.reading')} `+esc(mod)+`${tt('sounds.s_voice_bank')}</div>`;
  let r;
  try{ r=await api.get('/api/sounds?mod='+enc(mod)); }
  catch(e){ if(stale('sounds',mod))return;
    main.innerHTML=`<div class="empty">${tt('sounds.couldnt_read_the_voice_bank')}<br>
    <span class="count">${esc(errText(e))}</span><br><br>
    <button class="primary" onclick="loadSounds()">${tt('common.retry')}</button></div>`; return; }
  if(stale('sounds',mod))return;        // moved on while this was in flight
  // `ops` is the staging area: unit type -> {accent, class, donor, remove}
  state.snd=Object.assign({tab:'missing',ops:{},fAccent:'',fClass:'',onlyBad:false,
                           bulkDonor:'',view:[],
                           // the read-only voice-bank pane, and which unit it shows
                           cv:null,cvUnit:''},r);
  undoReset();
  renderSounds();
}
// Donors that live in one accent/class block. A donor from another block is no use:
// copying its entry into this block would give the unit that block's neighbours,
// not the sounds you picked.
function sndDonors(accent,cls){
  if(!accent||!cls)return [];
  return state.snd.donors.filter(d=>d.accent===accent&&d['class']===cls);
}
function sndOp(type){const s=state.snd; return s.ops[type]||(s.ops[type]={});}
// The value a row currently shows: what's staged, else the bank's (existing units)
// or the EDU's if the bank has a block for it (missing units - a unit whose EDU
// already names a real accent is nearly always meant to stay there).
function sndVal(u,key){
  const op=state.snd.ops[u.type]||{};
  if(op[key]!==undefined)return op[key];
  if(key==='donor')return '';
  if(key==='accent')return u.accent!==undefined?u.accent:(u.accent_valid?u.edu_accent:'');
  return u['class']!==undefined?u['class']:(u.class_valid?u.edu_class:'');
}
// A row is only sent when it would actually do something. A new entry needs a donor
// to copy (there is nothing else to build one from); an existing one can also just
// move block, or be dropped.
function sndReady(u){
  const op=state.snd.ops[u.type]||{};
  if(op.remove)return true;
  const a=sndVal(u,'accent'),c=sndVal(u,'class');
  if(!a||!c)return false;
  if(u.accent===undefined)return !!op.donor;          // missing -> needs a donor
  return !!op.donor||a!==u.accent||c!==u['class'];
}
function sndOps(){
  const s=state.snd,out=[];
  for(const u of s.missing.concat(s.existing)){
    if(!sndReady(u))continue;
    const op=s.ops[u.type]||{};
    out.push({unit:u.type,accent:sndVal(u,'accent'),class:sndVal(u,'class'),
              donor:op.donor||'',remove:!!op.remove});
  }
  for(const o of s.orphans){const op=s.ops[o.type];
    if(op&&op.remove)out.push({unit:o.type,remove:true});}
  return out;
}
/* One place where every staged change is made, and the ONLY place the row is
   repainted from - state first, paint second. Doing it the other way round is what
   made the prototype need two clicks to take a unit: picking a donor rebuilt the
   dropdown from a `copyFrom` that had not been written yet, so the first pick was
   thrown away and only the second one stuck. */
function sndPick(i,key,value){
  const u=state.snd.view[i]; if(!u)return;
  const op=sndOp(u.type);
  op[key]=value;
  if(key==='donor'&&value){
    const d=state.snd.donors.find(x=>x.name===value);
    if(d){op.accent=d.accent; op['class']=d['class'];}   // the entry has to land in ITS block
  }
  // moving the row to another block orphans a donor from the old one
  if((key==='accent'||key==='class')&&op.donor){
    const d=state.snd.donors.find(x=>x.name===op.donor);
    if(!d||d.accent!==sndVal(u,'accent')||d['class']!==sndVal(u,'class'))op.donor='';
  }
  renderSounds();
}
function sndToggleRemove(i,on){
  const u=state.snd.view[i]; if(!u)return;
  sndOp(u.type).remove=on; renderSounds();
}
function sndTab(t){state.snd.tab=t; renderSounds();}
function sndFilter(key,v){state.snd[key]=v; renderSounds();}
function sndReset(){state.snd.ops={}; renderSounds(); toast(tt('sounds.staged_voice_changes_cleared'));}
// Give every visible row the same donor in one go - the usual job here is "these
// forty new units should all sound like that one", and doing it row by row is the
// step this replaces.
function sndBulk(){
  const name=state.snd.bulkDonor; if(!name){toast(tt('sounds.pick_a_unit_to_copy_from'));return;}
  const d=state.snd.donors.find(x=>x.name===name); if(!d)return;
  let n=0;
  for(const u of state.snd.view){
    if(u.type===name)continue;                       // never make a unit copy itself
    const op=sndOp(u.type); op.donor=name; op.accent=d.accent; op['class']=d['class']; n++;
  }
  renderSounds();
  toast(tt('sounds.row_s_set_to_copy',{x:n,name,accent:d.accent,x2:d['class']}));
}
const SND_CAP=150;   // selects are expensive; the filters above are how you reach the rest
function renderSounds(){
  if(!state.snd||state.snd.mod!==state.src)return loadSounds();
  const s=state.snd;
  if(!s.has_file){
    main.innerHTML=soundTabsHtml()+`<div class="empty">${tt('sprites.has_no_data_export_descr_sounds',{src:esc(state.src)})}</div>`;
    sndBtn.textContent=tt('sprites.apply_voice_edits_0'); sndBtn.disabled=true; return;
  }
  const qq=search.value.trim().toLowerCase();
  const list=s.tab==='missing'?s.missing:s.tab==='existing'?s.existing:s.orphans;
  const all=list.filter(u=>{
    if(qq&&!(u.type.toLowerCase().includes(qq)||(u.name||'').toLowerCase().includes(qq)))return false;
    const a=sndVal(u,'accent'),c=sndVal(u,'class');
    if(s.fAccent&&a!==s.fAccent)return false;
    if(s.fClass&&c!==s.fClass)return false;
    if(s.onlyBad&&s.tab==='existing'&&!(u.accent_conflict||u.class_conflict))return false;
    if(s.onlyBad&&s.tab==='missing'&&u.accent_valid)return false;
    return true;
  });
  s.view=all.slice(0,SND_CAP);
  const staged=sndOps().length;
  sndBtn.textContent=tt('sprites.apply_voice_edits',{staged}); sndBtn.disabled=!staged;
  count.textContent=`${all.length}/${list.length}`;
  const nConf=s.existing.filter(u=>u.accent_conflict||u.class_conflict).length;
  const tab=(k,label,n)=>`<button class="${s.tab===k?'on':''}" onclick="sndTab('${k}')">${label} <span class="badge">${n}</span></button>`;
  const opt=(v,cur)=>`<option value="${esc(v)}" ${v===cur?'selected':''}>${esc(v)}</option>`;
  main.innerHTML=soundTabsHtml('data/export_descr_sounds_units_voice.txt')+`<div class="sndhead">
      <h2>${tt('sprites.unit_voices',{src:esc(state.src)})}</h2>
      <div class="count">${docPoints(tt('sprites.units_have_their_own_selection_barks',{donors_n:s.donors.length,pairs_n:s.pairs.length}),[
        nConf?tt('sprites.n_unit_s_sit_in_a_block_their_edu_doesnt_point_at',{n:nConf}):'',
        s.ships_skipped?tt('sprites.ship_s_are_left_out_a',{ships_skipped:s.ships_skipped}):''])}</div>
      <div class="sndtabs">
        ${tab('missing',tt('sprites.no_voice_entry'),s.missing.length)}
        ${tab('existing',tt('sprites.has_a_voice_entry'),s.existing.length)}
        ${tab('orphans',tt('sprites.entries_with_no_unit'),s.orphans.length)}
      </div>
    </div>
    ${s.tab==='orphans'?`<div class="count" style="margin-top:10px">${docPoints(
       tt('sprites.these_entries_name_units_that_no'),[
       tt('sprites.they_do_nothing_on_their_own'),
       tt('sprites.the_name_stays_taken_a_new'),
       tt('sprites.tick_one_to_delete_it')])}</div>`:''}
    <div class="sndbar">
      <span class="count">${tt('sprites.filter')}</span>
      <select aria-label="${ttA('guided.accent')}" onchange="sndFilter('fAccent',this.value)">
        <option value="">${tt('sprites.all_accents')}</option>${s.accents.map(a=>opt(a,s.fAccent)).join('')}</select>
      <select aria-label="${ttA('guided.class')}" onchange="sndFilter('fClass',this.value)">
        <option value="">${tt('sprites.all_classes')}</option>${s.classes.map(c=>opt(c,s.fClass)).join('')}</select>
      ${s.tab==='orphans'?'':`<label class="chk"><input type="checkbox" ${s.onlyBad?'checked':''}
        onchange="sndFilter('onlyBad',this.checked)"> ${s.tab==='existing'?tt('sprites.only_ones_the_edu_disagrees_with'):tt('sprites.only_ones_with_no_usable_accent')}</label>`}
      <span class="grow"></span>
      ${s.tab==='orphans'?'':`<span class="count">${tt('sprites.set_all_shown_to_copy',{view_n:s.view.length})}</span>
      <select aria-label="${ttA('sprites.apply_to_shown')}" onchange="sndFilter('bulkDonor',this.value);vxSample(this.value)" style="max-width:230px">
        <option value="">${tt('sprites.pick_a_unit')}</option>
        ${s.donors.map(d=>`<option value="${esc(d.name)}" ${d.name===s.bulkDonor?'selected':''}>${esc(d.name)} (${esc(d.accent)}/${esc(d['class'])})</option>`).join('')}
      </select>
      <button class="mini" ${s.bulkDonor?'':'disabled'} title="${ttA('voices.sample_title')}"
        onclick="vxSample(state.snd.bulkDonor,true)">🔊</button>
      <button onclick="sndBulk()">${tt('sprites.apply_to_shown')}</button>`}
      ${staged?`<button class="danger" onclick="sndReset()">${tt('sprites.clear_staged',{staged})}</button>`:''}
      <button class="${s.cv?'on':''}" title="${ttA('sprites.show_a_units_block_exactly_as')}"
        onclick="sndCvToggle()">${tt('common.code_view')}</button>
    </div>
    ${vxPanelHtml()}
    <div class="cvsplit${s.cv?'':' off'}">
    <div id="sndGui">
    ${all.length?`<div class="sndlist">
      <div class="sndrow hrow">${tt('sprites.unit_in_game_now_accent_class')}</div>
      <!-- the unit card sits beside the name, the same picture the unit editor and the recruitment lists show: a voice bank is 900 rows of type names, and a type name is the one thing about a unit nobody recognises --> ${s.view.map(sndRowHtml).join('')}</div>`
     :`<div class="empty">${tt('common.no_units_match')}</div>`}
    </div>
    ${s.cv?`<div id="sndCodeCol">${cvHtml(s.cv)}</div>`:''}
    </div>
    ${all.length>SND_CAP?`<div class="count" style="margin:10px 0">${tt('sprites.showing_the_first_of_narrow_it',{SND_CAP,all_n:all.length})}</div>`:''}`;
  if(s.cv&&s.cv.loaded)cvWire(s.cv);
}
function sndRowHtml(u,i){
  const s=state.snd,op=s.ops[u.type]||{};
  const a=sndVal(u,'accent'),c=sndVal(u,'class');
  const isOrphan=s.tab==='orphans', has=u.accent!==undefined;
  const ready=sndReady(u), dropping=!!op.remove;
  // what the game does with this unit right now, before anything staged
  let now;
  if(isOrphan) now=`<span class="w-warn">${tt('sprites.no_such_unit')}</span>`;
  else if(!has) now=u.edu_accent
    ? (u.accent_valid?`<span class="count">${tt('sprites.generic',{edu_accent:esc(u.edu_accent)})}</span>`
                     :`<span class="w-bad" title="${ttA('sprites.the_edu_names_an_accent_this')}">${esc(u.edu_accent)} ✗</span>`)
    : `<span class="w-warn" title="${ttA('sprites.no_accent_line_in_the_edu')}">${tt('sprites.no_accent')}</span>`;
  else now=(u.accent_conflict||u.class_conflict)
    ? `<span class="w-bad" title="${ttA('sprites.edu_says_the_bank_has_it',{edu_accent:esc(u.edu_accent||'none'),edu_class:esc(u.edu_class||'none'),accent:esc(u.accent),x:esc(u['class'])})}">${esc(u.accent)}/${esc(u['class'])} ✗</span>`
    : `<span class="count">${esc(u.accent)}/${esc(u['class'])}</span>`;
  if(isOrphan) return `<div class="sndrow ${dropping?'dropping':''}">
    <div class="un"><span class="uc empty" title="${ttA('sprites.no_unit_by_this_name_exists')}"></span>
      <span class="un2"><span class="nm">${esc(u.name)}</span>
        <span class="ty">${tt('sprites.voice_entry_only')}</span></span></div>
    <span class="now">${now}</span>
    <span class="count">${esc(u.accent)}</span><span class="count">${esc(u['class'])}</span>
    ${tt('sprites.none')}<input type="checkbox" ${dropping?'checked':''} title="${ttA('sprites.delete_this_entry_from_the_voice')}"
      onchange="sndToggleRemove(${i},this.checked)"></span></div>`;
  const donors=sndDonors(a,c);
  const sel=(cur,vals,key,blank)=>`<select aria-label="${esc(u.type)}, ${ttA(key==='accent'?'guided.accent':'guided.class')}" onchange="sndPick(${i},'${key}',this.value)" ${dropping?'disabled':''}>
    <option value="">${blank}</option>
    ${vals.map(v=>`<option value="${esc(v)}" ${v===cur?'selected':''}>${esc(v)}</option>`).join('')}</select>`;
  return `<div class="sndrow ${dropping?'dropping':ready?'staged':''}"
    data-label="unit" data-snd="${esc(u.type)}">
    <div class="un" role="button" tabindex="0" onclick="sndCvShow('${q1(esc(u.type))}')"
      title="${ttA('sprites.show_this_units_block_in_the')}">
      <img class="uc" loading="lazy" onerror="iconRetry(this)"
        src="${iconUrl(state.src,u.type)}" alt="">
      <span class="un2"><span class="nm">${esc(u.name||u.type)}</span>
        <span class="ty">${esc(u.type)}</span></span>
      <button class="mini vxbtn" title="${ttA('voices.hear_title')}"
        onclick="event.stopPropagation();vxOpen('${q1(esc(u.type))}')">🔊</button></div>
    <span class="now">${now}</span>
    ${sel(a,s.accents,'accent',tt('sprites.pick_an_accent'))}
    ${sel(c,s.classes,'class',tt('sprites.pick_a_class'))}
    <span class="sndonor"><select aria-label="${esc(u.type)}, ${ttA('sounds.pick_a_unit_to_copy_from')}" onchange="sndPick(${i},'donor',this.value);vxSample(this.value)" ${dropping?'disabled':''}
      title="${a&&c?tt('sprites.units_with_their_own_barks_in',{x:esc(a),x2:esc(c)}):tt('sprites.pick_an_accent_and_a_class')}">
      <option value="">${a&&c?(has?tt('sprites.keep_its_own_sounds'):tt('sprites.pick_a_unit_2',{donors_n:donors.length})):tt('sprites.pick_an_accent_and_a_class_2')}</option>
      ${donors.map(d=>`<option value="${esc(d.name)}" ${d.name===(op.donor||'')?'selected':''}>${esc(d.name)}</option>`).join('')}
    </select>${op.donor?`<button class="mini" title="${ttA('voices.sample_title')}"
      onclick="vxSample('${q1(esc(op.donor))}',true)">🔊</button>`:''}</span>
    <span class="rm">${has?`<input type="checkbox" ${dropping?'checked':''}
      title="${ttA('sprites.remove_this_units_voice_entry_from')}" onchange="sndToggleRemove(${i},this.checked)">`:''}</span>
  </div>`;
}
/* ---- code view on the sounds screen ----
   READ-ONLY (see codeview.sounds_document): a voice entry only means anything
   under the accent/class headers above it, and moving it between those is the
   staged edits' whole job. The pane answers "what does the file actually say
   about this unit", which is what the screen had no way to show. */
async function sndCvToggle(){
  const s=state.snd;
  if(s.cv){cvDrop(s.cv); s.cv=null; renderSounds(); return;}
  s.cv=cvCreate({kind:'sounds', mod:state.src, id:s.cvUnit||'', readonly:true,
    where:'data/export_descr_sounds_units_voice.txt'});
  renderSounds();
  if(s.cvUnit)await sndCvShow(s.cvUnit); else {s.cv.loaded=true; renderSounds();}
}
async function sndCvShow(type){
  const s=state.snd; if(!s.cv)return;
  s.cvUnit=type;
  const cv=s.cv; cv.id=type;
  // A unit on the "no voice entry" tab has no block to show, and asking the
  // server for one comes back as a bare 404. Say what is actually true instead.
  const row=(s.existing||[]).concat(s.missing||[],s.orphans||[])
    .find(u=>u.type===type||u.name===type);
  if(row&&row.accent===undefined){
    cv.loaded=true; cv.text=''; cv.spans={}; cv.partSpans={}; cv.err=null;
    cv.base=''; cv.pristine=''; cv.hidden=[]; cv.comments=0; cv.auto=null;
    cv.note=tt('sprites.has_no_entry_in_the_voice_bank_stage_one',{type});
    renderSounds(); return;
  }
  cv.loaded=false;
  renderSounds();
  await cvLoad(cv);
  if(state.snd===s&&s.cv===cv)renderSounds();
}
async function sndApply(){
  const ops=sndOps(); if(!ops.length)return;
  const modal=document.getElementById('modal');
  modal.className='modal'; modal.innerHTML=`<h2>${tt('sprites.planning_voice_edits')}</h2>`;
  overlay.classList.add('open');
  let r;
  try{ r=await api.post('/api/sounds/plan',{mod:state.src,ops}); }
  catch(e){ r={error:''+e}; }
  if(r.error&&!r.errors){ modal.innerHTML=`<h2>${tt('sprites.voice_edits')}</h2><div class="mbody w-bad">${esc(r.error)}</div>
    <div class="foot"><button onclick="closeModal()">${tt('common.close')}</button></div>`; return; }
  const bad=(r.errors||[]).length;
  modal.innerHTML=`<h2>${tt('sprites.voice_edits')} <span class="pill">${esc(state.src)}</span></h2>
    <div class="mbody">
      ${bad?`<div class="warnbox">${tt('sprites.row_s_cant_be_written_nothing',{bad,errors:r.errors.map(e=>esc(e)).join('<br>')})}</div>`:''}
      <div class="count" style="margin-bottom:8px">${docPoints(
        r.edu_rewritten?tt('sprites.writes_the_voice_bank_and_the_edu'):tt('sprites.writes_the_voice_bank_only'),[
        tt('sprites.backed_up_first_log_undo_restores_them_exactly')])}</div>
      ${renderSummary(r.summary)}
    </div>
    <div class="foot">${cleanerBoxHtml()}<button onclick="closeModal()">${tt('common.cancel')}</button>
      <button class="primary" ${bad?'disabled':''} onclick="sndDoApply()">${tt('sprites.apply_change_s',{ops_n:ops.length})}</button></div>`;
}
async function sndDoApply(){
  const ops=sndOps();
  document.getElementById('modal').innerHTML=`<h2>${tt('sprites.writing_voice_edits')}</h2>
    <div class="mbody"><div class="progress-track"><div class="progress-fill" style="width:60%"></div></div>
      <div class="count" style="margin-top:8px">${tt('sprites.n_units',{n:ops.length})}</div></div>`;
  let r;
  try{ r=await api.post('/api/sounds/apply',{mod:state.src,ops,clear_strings_bin:clearBinOn()}); }
  catch(e){ r={error:''+e}; }
  if(r.error){ toast(tt('sprites.voice_edits_failed_error',{error:r.error}),4500); closeModal(); return; }
  closeModal();
  toast(tt('sprites.voice_change_s_written_undo_in',{ops_n:ops.length,binMsg:binMsg(r)}),4200);
  state.snd=null; state.destSnd=null; loadSounds();
}
