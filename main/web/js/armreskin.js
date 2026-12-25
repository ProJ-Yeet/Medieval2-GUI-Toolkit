/* =========================================================================
   Armory Reskin mode (2026-12-05): a faction's own colours for a model the
   mod already has. The mesh is read only here: parts can be moved, hidden
   and dyed to see the work, but leaving the mode puts the project back as it
   was, and only the recoloured texture is saved (armreskin.py), as the
   chosen factions' skin of the entry. Saving the project is off while it is
   on, and so is Export.
   ========================================================================= */

/* The model entries in the project, the ones a reskin can be saved to. */
function armReskinEntries(){
  return armProj().assets.filter(a => a.kind !== 'external' && a.mod && a.entry);
}
function armReskinToggle(){
  if(ARM.reskin) return armReskinLeave();
  const entries = armReskinEntries();
  if(!entries.length) return toast(tt('armory.reskin_needs_entry'), 5000);
  const sel = armSelected()[0], selObj = sel && armObj(sel);
  const fromSel = selObj && (selObj.src || [])[0];
  const key = fromSel && entries.some(a => armAssetKey(a) === fromSel.asset) ? fromSel.asset : armAssetKey(entries[0]);
  ARM.reskin = {snap: JSON.stringify(armProj()), key, factions: [], name: '', plan: null, done: '', busy: false, facs: null};
  armReskinFactions();
  renderArmory();
}
/* Leaving puts every object back where it was: moves, hides and dyes made
   here were only for seeing. */
function armReskinLeave(){
  const r = ARM.reskin;
  if(!r) return;
  ARM.reskin = null;
  state.armProj = JSON.parse(r.snap);
  armSave();
  renderArmory();
}
function armReskinAsset(){
  const r = ARM.reskin;
  return r && armProj().assets.find(a => armAssetKey(a) === r.key);
}
/* The skin the reskin starts from: the one the asset shows. */
function armReskinSource(){
  const a = armReskinAsset(), live = a && ARM.assets.get(armAssetKey(a));
  const skins = (live && live.view && live.view.skins) || [];
  const s = skins[(a && a.skin) || 0] || skins[0];
  return s && s.factions && s.factions.length ? s.factions[0] : '';
}
/* {group: dye} from the objects made of the entry's parts */
function armReskinDyes(){
  const r = ARM.reskin, out = {};
  for(const o of armProj().objects){
    if(!o.dye) continue;
    for(const pc of o.src || []) if(pc.asset === r.key) out[pc.group] = o.dye;
  }
  return out;
}
async function armReskinFactions(){
  const r = ARM.reskin, a = armReskinAsset();
  if(!r || !a) return;
  try{ r.facs = (await api.get('/api/armory/templates?mod=' + enc(a.mod))).factions || []; }
  catch(e){ r.facs = []; }
  armReskinPaint();
}
function armReskinBody(){
  const r = ARM.reskin, a = armReskinAsset();
  return {mod: a.mod, entry: a.entry, source: armReskinSource(), factions: r.factions,
          dyes: armReskinDyes(), name: r.name.trim()};
}
async function armReskinGo(write){
  const r = ARM.reskin;
  if(!r || r.busy) return;
  r.busy = true; r.err = ''; armReskinPaint();
  try{
    if(!write || !r.plan) r.plan = await api.post('/api/armory/reskin/plan', armReskinBody());
    if(write && r.plan && !(r.plan.errors || []).length){
      const out = await api.post('/api/armory/reskin/apply', armReskinBody());
      r.done = (out.reskin.files || []).join(', ');
      r.plan = null;
      toast(tt('armory.reskin_saved', {entry: out.reskin.entry, factions: out.reskin.factions.join(', ')}), 5000);
    }
  }catch(e){ r.err = errText(e); }
  r.busy = false; armReskinPaint();
}
function armReskinSet(k, v){ const r = ARM.reskin; r[k] = v; r.plan = null; r.done = ''; armReskinPaint(); }
function armReskinFac(f, on){
  const r = ARM.reskin;
  r.factions = on ? [...new Set([...r.factions, f])] : r.factions.filter(x => x !== f);
  r.plan = null;
}
function armReskinHtml(){
  const r = ARM.reskin;
  if(!r) return '';
  const fl = f => typeof facLabel === 'function' ? facLabel(f) : f;
  const entries = armReskinEntries(), dyed = Object.keys(armReskinDyes()).length;
  const p = r.plan;
  return `<div class="armreskin" id="armReskin">
    <div class="armexpwarn" title="${ttA('armory.reskin_banner')} ${ttA('armory.reskin_locked')}"><b>${tt('armory.reskin_title')}</b> ${tt('armory.reskin_banner')} ${tt('armory.reskin_locked')}</div>
    <div class="armexprow"><label>${tt('armory.reskin_entry')}<select onchange="armReskinSet('key',this.value);armReskinFactions()">${entries.map(a =>
      `<option value="${esc(armAssetKey(a))}"${armAssetKey(a) === r.key ? ' selected' : ''}>${esc(a.entry)} (${esc(a.mod)})</option>`).join('')}</select></label>
      <span class="count">${tt('armory.reskin_from', {faction: fl(armReskinSource()) || '-'})} · ${ttN('armory.reskin_dyed', dyed)}</span>
      <label>${tt('armory.reskin_name')}<input value="${esc(r.name)}" placeholder="${esc((armReskinAsset() || {}).entry || '')}_..." onchange="armReskinSet('name',this.value)"></label></div>
    <div class="armexprow" style="align-items:flex-start"><span class="count" style="padding-top:4px">${tt('armory.reskin_factions')}</span>${r.facs == null ? tt('armory.reading') : armReskinFacDrop()}</div>
    <div class="armexprow"><button onclick="armReskinGo(false)"${r.busy ? ' disabled' : ''}>${tt('armory.exp_plan')}</button>
      <button class="primary" onclick="armReskinGo(true)"${r.busy ? ' disabled' : ''}>${tt('armory.reskin_save')}</button>
      <button onclick="armReskinLeave()">${tt('armory.reskin_leave')}</button></div>
    ${r.err ? `<div class="armexperr">${esc(r.err)}</div>` : ''}
    ${p ? `<div class="armissue ${(p.errors || []).length ? 'error' : 'ok'}">
      ${(p.changes || []).map(l => `<div class="count">${esc(l)}</div>`).join('')}
      ${(p.warnings || []).map(w => `<div class="armexpwarn">${esc(w)}</div>`).join('')}
      ${(p.errors || []).map(w => `<div class="armexperr">${esc(w)}</div>`).join('')}</div>` : ''}
    ${r.done ? `<div class="armissue ok">${esc(tt('armory.reskin_done', {files: r.done}))}</div>` : ''}
  </div>`;
}
/* The factions as the Unit Editor picks them: one dropdown, All and None,
   a row a faction; it stays open while you tick, and the picks show beside it. */
function armReskinFacDrop(){
  const r = ARM.reskin, names = state.factionNames || {};
  const rows = r.facs.map(f => facCheckRow(f, names[f], `armReskinFac('${q1(esc(f))}',this.checked);armReskinPaint()`,
    r.factions.includes(f), '', false)).join('');
  const picked = r.factions.map(f => facLead(f, names[f])).join(', ');
  return `<details class="drop"${r.facOpen ? ' open' : ''} ontoggle="ARM.reskin&&(ARM.reskin.facOpen=this.open)">
      <summary>${tt('editor.choose_factions_selected', {list_n: r.factions.length})}</summary>
      <div class="dropbody"><div class="barrow" style="margin:0 0 6px">
        <button onclick="ARM.reskin.factions=[...ARM.reskin.facs];ARM.reskin.plan=null;armReskinPaint()">${tt('editor.all')}</button>
        <button onclick="ARM.reskin.factions=[];ARM.reskin.plan=null;armReskinPaint()">${tt('common.none_2')}</button>
      </div><div class="faclist" style="border:none;padding:0;max-height:none">${rows}</div></div>
    </details>${picked ? ` <span class="count">${esc(picked)}</span>` : ''}`;
}
function armReskinPaint(){
  const el = document.getElementById('armReskin');
  if(el) el.outerHTML = armReskinHtml();
}

/* Reskin mode is for looking and recolouring: the view, the camera, moving,
   hiding and dyeing parts all work as in the Armory, but nothing new comes in
   and the mesh is not edited. Each way in to that says so instead of running.
   Wrapped once every Armory script has loaded (some load after this one). */
const ARM_RESKIN_LOCKED = ['armImportOpen', 'armImportGo', 'armImportRun', 'armLibOpen', 'armPull', 'armPullAll',
  'armRemoveAsset', 'armDetailToggle', 'armUvToggle', 'armTexOpen', 'armDuplicate', 'armMerge', 'armSplit',
  'armDeleteObject', 'armOptOpen', 'armOptRun', 'armTransferWeights', 'armSessOpen', 'armSessSaveCurrent'];
window.addEventListener('load', () => {
  for(const name of ARM_RESKIN_LOCKED){
    const real = window[name];
    if(typeof real !== 'function') continue;
    window[name] = function(...args){
      if(ARM.reskin){ toast(tt('armory.reskin_locked'), 5000); return; }
      return real.apply(this, args);
    };
  }
});
