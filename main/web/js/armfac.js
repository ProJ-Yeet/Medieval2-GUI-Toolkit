/* armfac.js - Armory Studio: faction skins (2026-12-08)

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* =====================================================================
   A part whose entry comes in several faction skins (a flag, a shield) keeps
   them all when the model is written into a mod: one mesh, one entry, and a
   sheet for each skin, each faction's texture record pointing at its own
   (armbake.faction_variants, edit.NewModel.faction_textures).

     Per faction   a sheet per skin; the user can move a faction to another
                   skin, or add one the source does not list (the target mod's)
     One skin      the skin the Armory shows, for every faction

   The setting lives on the project, so the bake step and the parts panel
   are one switch: project.factionSkins = {mode, assign: {faction: skin id}}.
   ===================================================================== */
function armFacSkins(){
  const p = armProj();
  if(!p.factionSkins || !['per', 'one'].includes(p.factionSkins.mode))
    p.factionSkins = {mode: 'per', assign: {}};
  if(!p.factionSkins.assign) p.factionSkins.assign = {};
  if(!p.factionSkins.names) p.factionSkins.names = {};
  return p.factionSkins;
}
// the bake's settings carry it, so every request that bakes or previews has it
function armFacSettings(){
  const e = armExp();
  e.settings.faction_skins = armFacSkins();
  return e.settings;
}
/* A change to the setting makes the last bake and preview stale; a new file
   name only the bake (no pixel changes, so the pictures stay). */
function armFacChanged(namesOnly){
  const e = armExp();
  e.done = null; e.facKey = '';
  if(namesOnly !== true) e.peek = null;
  armSave();
  if(document.getElementById('armExpBody')) armExportPaint();
  armPaintAssets();
}
function armFacMode(m){ armFacSkins().mode = m; armFacChanged(); }
/* A sheet's own file name: kept as it is typed, the panel drawn again only
   when the box is left, so the box being typed in is never repainted. */
function armFacName(id, v){
  const n = armFacSkins().names;
  if((v || '').trim()) n[id] = v; else delete n[id];
  armSave();
}
/* One part of one faction put on a skin; the faction's other parts keep theirs. */
function armFacSet(fac, part, skin){
  const fs = armFacSkins();
  fs.assign[fac] = Object.assign({}, fs.assign[fac] || {}, {[part]: +skin});
  armExp().facView = {faction: fac, part};
  armFacChanged();
}
function armFacAdd(){
  const name = (document.getElementById('armFacNew')?.value || '').trim().toLowerCase();
  if(!name) return;
  if(!armFacSkins().assign[name]) armFacSkins().assign[name] = {};
  armExp().facView = Object.assign({}, armExp().facView, {faction: name});
  armFacChanged();
}
function armFacDrop(fac){
  delete armFacSkins().assign[fac];
  armFacChanged();
}
/* The faction's own choices dropped: it wears what the source gives it again. */
function armFacReset(fac){
  if(!armFacSkins().assign[fac]) return;
  armFacSkins().assign[fac] = {};
  armFacChanged();
}

/* The panel's list, from the server, fetched again when the parts, their
   skins or the setting change. */
function armFacKey(){
  const p = armProj();
  return JSON.stringify([p.assets.map(a => [armAssetKey(a), a.skin || 0]), p.objects.length, armFacSkins(), armExp().stem]);
}
async function armFacLoad(){
  const e = armExp(), key = armFacKey();
  if(e.facKey === key || e.facLoading === key) return;
  e.facLoading = key;
  try{
    const r = await api.post('/api/armory/faction_skins', Object.assign(armExpBody(), {settings: armFacSettings(), stem: e.stem}));
    if(r.error) throw new Error(r.error);
    e.facList = r;
  }catch(err){ e.facList = {skins: [], error: errText(err)}; }
  e.facKey = key; e.facLoading = '';
  if(e.step === 'bake') armExportPaint();
}
const armFacLetter = i => String.fromCharCode(65 + i);

/* The bake step's panel: the sheets that will be written and the factions
   wearing each; per faction, the skin each faction-skinned part wears (a
   picker per part); and beside them the part in 3D as the picked faction
   wears it. */
function armExpFacHtml(){
  const e = armExp();
  if(e.facKey !== armFacKey()) armFacLoad();
  const L = e.facList;
  if(!L || !(L.skins || []).length) return '';
  const fs = armFacSkins(), per = fs.mode === 'per';
  const pics = {};
  for(const r of (e.peek && e.peek.faction_skins) || []) pics[r.id] = r.art || {};
  const facName = f => esc(typeof facLabel === 'function' ? facLabel(f) : f);
  const view = armFacViewTarget();
  const sheets = L.skins.map((s, i) => {
    const art = pics[s.id] || {};
    const imgs = Object.entries(art).map(([sh, url]) => `<a href="${url}" target="_blank" rel="noopener" title="${ttA('armory.exp_preview_open')}">
        <img class="armfacpic" src="${url}" alt="" title="${esc(armExpLabel(sh))}"></a>`).join('');
    const chips = s.factions.map(f => `<button class="armchip armfacchip${(L.added || []).includes(f) ? ' added' : ''}${view && view.faction === f ? ' on' : ''}"
        onclick="armFacLook('${esc(q1(f))}')" title="${ttA('armory.fac_look_title')}">${facName(f)}</button>`).join('');
    return `<div class="armfacrow${s.default ? ' shown' : ''}">
      <div class="armfacpics">${imgs || `<span class="count">${tt('armory.fac_no_pic')}</span>`}</div>
      <div class="armfacbody"><b>${armFacLetter(i)}</b> <span class="armfacname">${esc(s.name)}</span>
        ${s.default ? `<span class="pill">${tt('armory.fac_shown')}</span>` : ''}
        <span class="count">${ttN('armory.fac_count', s.factions.length)}${!s.default && !s.factions.length ? ` · ${tt('armory.fac_unused')}` : ''}</span>
        ${s.default ? `<div class="count armfacfile">${tt('armory.fac_file_shown', {file: esc(s.file || '')})}</div>`
          : s.factions.length ? `<label class="count armfacfile">${tt('armory.fac_file')}
            <input value="${esc(s.own_name || '')}" placeholder="${esc(s.file || '')}" title="${ttA('armory.fac_file_title')}"
              oninput="armFacName('${esc(q1(s.id))}', this.value)" onchange="armFacChanged(true)">
            <span class="armfacext">.texture</span></label>` : ''}
        <div class="armchips">${chips}</div></div></div>`;
  }).join('');
  const parts = L.parts || [];
  const table = `<table class="armfactable"><thead><tr><th>${tt('armory.fac_faction')}</th>${parts.map(p =>
      `<th title="${esc(p.key)}">${esc(p.label)}</th>`).join('')}<th></th></tr></thead><tbody>${Object.entries(L.wears || {}).map(([f, w]) =>
      `<tr class="${view && view.faction === f ? 'on' : ''}"><td><button class="mini armfaclook" onclick="armFacLook('${esc(q1(f))}')" title="${ttA('armory.fac_look_title')}">${facName(f)}</button></td>
        ${parts.map(p => `<td><select onchange="armFacSet('${esc(q1(f))}', '${esc(q1(p.key))}', this.value)">${p.skins.map((sk, i) =>
          `<option value="${i}"${w[p.key] === i ? ' selected' : ''}>${esc(sk.name)}${sk.factions.includes(f) ? ' ✓' : ''}</option>`).join('')}</select></td>`).join('')}
        <td>${(L.added || []).includes(f) ? `<button class="mini" title="${ttA('armory.fac_drop_title')}" onclick="armFacDrop('${esc(q1(f))}')">✕</button>`
          : fs.assign[f] && Object.keys(fs.assign[f]).length ? `<button class="mini" title="${ttA('armory.fac_reset_title')}" onclick="armFacReset('${esc(q1(f))}')">↺</button>` : ''}</td></tr>`).join('')}</tbody></table>`;
  const side = `<div class="armfacside">
      ${parts.length > 1 ? `<label class="count">${tt('armory.fac_part')}<select onchange="armFacLookPart(this.value)">${parts.map(p =>
        `<option value="${esc(p.key)}"${view && view.part === p.key ? ' selected' : ''}>${esc(p.label)}</option>`).join('')}</select></label>` : ''}
      <div class="count armfacviewcap">${view ? tt('armory.fac_view_cap', {faction: facName(view.faction), skin: esc(view.name || '')}) : ''}</div>
      <div id="armFacView" class="armfacview"></div></div>`;
  return `<fieldset class="armfac"><legend>${tt('armory.fac_title')}</legend>
    <div class="count">${ttN('armory.fac_intro', L.skins.length)}</div>
    <div class="armexpchoices">
      <label class="armcheck armexpchoice"><input type="radio" name="armFacMode"${per ? ' checked' : ''} onchange="armFacMode('per')">
        <b>${tt('armory.fac_per')}</b> <span class="count">${tt('armory.fac_per_note')}</span></label>
      <label class="armcheck armexpchoice"><input type="radio" name="armFacMode"${per ? '' : ' checked'} onchange="armFacMode('one')">
        <b>${tt('armory.fac_one')}</b> <span class="count">${tt('armory.fac_one_note')}</span></label>
    </div>
    ${per ? `<div class="armfacgrid"><div class="armfacmain">${sheets}
      ${Object.keys(pics).length ? '' : `<div class="count">${tt('armory.fac_preview_hint')}</div>`}
      <details class="armfacdetails" open><summary>${tt('armory.fac_choose')}</summary>
        <div class="count">${tt('armory.fac_choose_note')}</div>${table}
        <div class="armexprow"><label>${tt('armory.fac_add')}<input id="armFacNew" placeholder="${ttA('armory.fac_add_placeholder')}"></label>
          <button onclick="armFacAdd()">${tt('armory.fac_add_button')}</button></div>
        <div class="count">${tt('armory.fac_match_note')}</div></details></div>${side}</div>`
    : `<div class="armexprow"><label>${tt('armory.fac_one_pick')}<select onchange="armFacPickOne(this.value)">${L.skins.map((s, i) =>
        `<option value="${esc(s.id)}"${s.default ? ' selected' : ''}>${armFacLetter(i)} · ${esc(s.name)}</option>`).join('')}</select></label></div>`}
    ${L.error ? `<div class="armexperr">${esc(L.error)}</div>` : ''}</fieldset>`;
}

/* --- the 3D view beside the panel ---------------------------------------
   The docked viewer (viewer3d.js) on the part's own entry, wearing the skin
   the picked faction wears. Its host is kept across the dialog's repaints,
   as the Into a mod step keeps its side, so the model is not read again on
   every change; it is let go once the dialog has closed. */
function armFacViewTarget(){
  const e = armExp(), L = e.facList;
  if(!L || !(L.parts || []).length) return null;
  const v = e.facView || {};
  const wears = L.wears || {};
  const faction = wears[v.faction] ? v.faction : (L.skins.find(s => s.default) || {factions: []}).factions[0] || Object.keys(wears)[0];
  const part = (L.parts.find(p => p.key === v.part) || L.parts[0]).key;
  const skin = ((wears[faction] || {})[part]);
  const p = L.parts.find(x => x.key === part);
  return faction ? {faction, part, skin: skin || 0, name: p && p.skins[skin || 0] ? p.skins[skin || 0].name : ''} : null;
}
function armFacLook(fac){ armExp().facView = Object.assign({}, armExp().facView, {faction: fac}); armExportPaint(); }
function armFacLookPart(part){ armExp().facView = Object.assign({}, armExp().facView, {part}); armExportPaint(); }
function armFacViewKeep(){
  const ph = document.getElementById('armFacView');
  if(!ph) return;
  if(ARM.facViewNode && ARM.facViewNode !== ph) ph.replaceWith(ARM.facViewNode);
  ARM.facViewNode = document.getElementById('armFacView');
  armFacViewShow();
}
async function armFacViewShow(){
  const t = armFacViewTarget(), a = t && armProj().assets.find(x => armAssetKey(x) === t.part);
  if(!t || !a || typeof v3Mount !== 'function') return;
  if(!(v3 && v3.host === 'armFacView' && v3.mod === a.mod && v3.entry === a.entry && v3.gl))
    await v3Mount('armFacView', a.mod, a.entry);
  if(v3 && v3.host === 'armFacView' && v3.skin !== t.skin) v3SetSkin(t.skin);
  clearInterval(ARM.facViewWatch);
  ARM.facViewWatch = setInterval(() => {
    if(ARM.facViewNode && document.body.contains(ARM.facViewNode)) return;
    clearInterval(ARM.facViewWatch);
    if(v3 && v3.host === 'armFacView'){ v3Stop(); v3 = null; }
    ARM.facViewNode = null;
  }, 1000);
}

/* One skin: the parts put on that skin, as the Armory's own skin pickers would. */
function armFacPickOne(id){
  for(const part of id.split(';')){
    const at = part.lastIndexOf('=');
    if(at > 0) armSetSkin(part.slice(0, at), +part.slice(at + 1));
  }
  armFacChanged();
}

/* --- the parts panel: the same switch, and the model seen as a faction --- */
function armFacParts(){
  const p = armProj(), out = [];
  for(const a of p.assets){
    const key = armAssetKey(a), live = ARM.assets.get(key);
    const skins = live && live.view && live.view.skins;
    if(a.kind === 'external' || !skins || skins.length < 2) continue;
    if(!p.objects.some(o => armUses(o, key))) continue;
    out.push({key, skins});
  }
  return out;
}
function armFacBarHtml(){
  const parts = armFacParts();
  if(!parts.length) return '';
  const fs = armFacSkins();
  const facs = [...new Set(parts.flatMap(x => x.skins.flatMap(s => s.factions || [])))].sort();
  return `<div class="armfacbar" title="${ttA('armory.fac_bar_title')}">
    <span class="count">${tt('armory.fac_title')}</span>
    <button class="mini${fs.mode === 'per' ? ' on' : ''}" onclick="armFacMode('per')">${tt('armory.fac_per_short')}</button>
    <button class="mini${fs.mode === 'one' ? ' on' : ''}" onclick="armFacMode('one')">${tt('armory.fac_one_short')}</button>
    <label class="count">${tt('armory.fac_view_as')}<select onchange="armFacViewAs(this.value)">
      <option value="">${tt('armory.fac_view_pick')}</option>${facs.map(f =>
        `<option value="${esc(f)}"${ARM.facView === f ? ' selected' : ''}>${esc(typeof facLabel === 'function' ? facLabel(f) : f)}</option>`).join('')}</select></label></div>`;
}
/* Every faction-skinned part put on the skin this faction wears. */
function armFacViewAs(fac){
  if(!fac) return;
  ARM.facView = fac;
  for(const x of armFacParts()){
    const at = v3SkinFor(x.skins, [fac]);
    if(at >= 0) armSetSkin(x.key, at);
  }
  armFacChanged();
}
