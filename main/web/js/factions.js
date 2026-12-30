/* factions.js - Factions mode: descr_sm_factions.txt, the faction roster

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* ======================= FACTIONS MODE =======================
   What a faction IS: its culture and religion, the two colours it paints the
   campaign map with, the strat models it puts on it, what it may and may not do,
   and - for the few that have one - its horde.

   Four things about this screen that the file decided:

     * THE LOCALISED NAME MATTERS MORE HERE THAN ANYWHERE. Mods reuse vanilla
       slots wholesale, so DaC's `sicily` is the Kingdom of Gondor and its
       `turks` are somebody else again. A list of slots would be a list of the
       wrong countries; every row leads with the real name.
     * THE SLOT CANNOT BE RENAMED. descr_strat, every unit's ownership line,
       every `requires factions { … }` clause, descr_names and its own
       expanded.txt entry all point at it. The head line's modifier after the
       comma (`faction egypt, spawned_on_event`) is shown but not edited here.
     * ADD BY CLONING, NEVER DELETE. A faction lives in thirteen files at once,
       so one that exists only in this file is a mod that will not load - which
       is an argument for writing all thirteen, not for refusing. ＋ Add a faction
       copies a working faction into every one of them (factionclone.py).
       Deleting stays out: a clone copies the donor's answer, and a delete would
       have to invent one for every line that names the slot.
     * A MISSING PICTURE IS NOT A FAULT. `symbol` and `rebel_symbol` are .CAS 3D
       models, and not one of the 90 real factions measured ships its
       `loading_logo` unpacked - they are all inside the game's .pack archives.
       So the paths are shown and a found one is marked; an unfound one is not
       called missing.

   The colours ARE ours to show, and they are the only genuinely visual thing in
   the file: `primary_colour red 55, green 75, blue 48` gets a swatch and a picker.

   THE PAGE NEVER PARSES A GAME FILE: /api/factions, /api/faction,
   /api/factions/plan|apply and /api/factions/clone_plan|clone_apply do all of
   it - including working out which thirteen files a new faction would change. */

/* The roster, into `state.fac`, without drawing anything.

   17f put this form on two screens: its own mode, and the campaign map's
   faction screen, where the same faction's `descr_strat.txt` half is edited
   beside it. Only the mode owns `main`, so the read and the drawing are two
   things now - the panel calls this and paints itself. */
async function facFetch(mod){
  const r = await api.get('/api/factions?mod=' + enc(mod));
  const keep = (state.fac && state.fac.mod === mod) ? state.fac.sel : '';
  state.fac = Object.assign({sel: keep, d: null, busy: false}, r);
  return state.fac;
}

async function loadFactions(){
  const mod = state.src;
  main.innerHTML = `<div class="empty">${tt('common.reading')} ` + esc(mod) + `${tt('factions.s_factions')}</div>`;
  try{ await facFetch(mod); }
  catch(e){ if(stale('factions', mod)) return;
    main.innerHTML = `<div class="empty">${tt('factions.couldnt_read_the_faction_roster')}<br>
      <span class="count">${esc(errText(e))}</span><br><br>
      <button class="primary" onclick="loadFactions()">${tt('common.retry')}</button></div>`; return; }
  if(stale('factions', mod)) return;
  state.fac.sel = '';
  undoReset();
  renderFactions();
}

function renderFactions(){
  const f = state.fac;
  if(!f){ loadFactions(); return; }
  const strip = minorTabsHtml('', 'data/descr_sm_factions.txt');
  if(f.error || !f.exists){
    main.innerHTML = strip + `<div class="empty">${tt('factions.it_lives_in_data_descr_sm',{x:esc(f.error || tt('factions.no_faction_roster'))})}</div>`;
    return;
  }
  const rows = facRows();
  count.textContent = `${rows.length}/${f.count}`;
  main.innerHTML = strip + `<div class="trwrap">
    <div class="trlist">
      ${findingsHtml('factions', f.finding_list, 'facOpen')}
      <div class="trnote med2">${tt('factions.faction_files',{x:f.limit ? tt('factions.faction_slots_used',{count:f.count,limit:f.limit})
        : tt('factions.faction_slots_this_mod_is_marked',{count:f.count,VANILLA_FACTION_LIMIT}),x2:(f.can_clone ? `<button class="fcadd" onclick="facCloneOpen()"
          ${facFull() ? 'disabled' : ''} title="${facFull()
            ? tt('factions.every_faction_slot_the_engine_has')
            : tt('factions.add_a_faction_by_copying_one')}"
          >${tt('factions.add_a_faction')}</button>` : '') + (romeMod(f.mod) ? '' : ` <button class="fcadd" onclick="ftOpen()"
          title="${ttA('factowns.open_title')}">${tt('factowns.open')}</button>`),x3:enc(state.src),x4:f.sel ? '&art=' + enc(fcSlotOf(f.sel)) : '',x5:f.sel ? tt('factions.with_the_art_of_the_faction') : ''})}</div>
      <div class="trrows">${rows.map(facRowHtml).join('')
        || `<div class="count" style="padding:8px">${tt('factions.no_faction_matches')}</div>`}</div>
    </div>
    <div class="trmain">${f.sel && typeof fauHost === 'function' ? fauHost() : ''}
      <div id="facMain">${facDetailHtml()}</div></div>
  </div>`;
}

function facRows(){
  const q = search.value.trim().toLowerCase();
  const rows = state.fac.factions || [];
  if(!q) return rows;
  return rows.filter(r => r.slot.toLowerCase().includes(q)
    || (r.label||'').toLowerCase().includes(q)
    || (r.culture||'').toLowerCase().includes(q)
    || (r.religion||'').toLowerCase().includes(q));
}

function facRowHtml(r){
  const on = state.fac.sel === r.name;
  return `<button class="trrow facrow2${on?' on':''}"
      onclick="facOpen('${q1(esc(r.name))}')">
    <span class="facswatch"><i style="background:${esc(r.primary||'#333')}"></i
      ><i style="background:${esc(r.secondary||'#333')}"></i></span>
    <span class="antxt">
      <span class="nm">${esc(r.label)}</span>
      <span class="sub">${esc(r.culture||tt('factions.no_culture'))}${romeMod(state.fac.mod) ? '' : ' · ' + esc(r.religion||tt('factions.no_religion'))}${
        r.horde?tt('factions.horde_of',{horde:r.horde}):''}${
        r.special?` · ${esc(r.special)}`:''}${
        r.modifier?` · ${esc(r.modifier)}`:''}${
        r.findings?` <span class="w-warn">· ${r.findings}⚠</span>`:''}</span>
    </span>
  </button>`;
}

//: The two screens this form is drawn on (17f), and which of them is up. The
//: mode owns the whole page; the campaign map's faction screen owns one div in
//: the middle of a panel, so the paint target is asked for rather than assumed.
function facHosted(){ return state.mode === 'factions' || state.mode === 'campmap'; }

async function facOpen(name){
  activity(tt('factions.opened_faction'), `${name} in ${state.src}`);
  const f = state.fac;
  if(!f) return;
  f.sel = name; f.d = null;
  if(state.mode === 'factions') renderFactions(); else facPaint();
  let d;
  try{ d = await api.get(`/api/faction?mod=${enc(f.mod)}&name=${enc(name)}`); }
  catch(e){ d = {error:''+e}; }
  if(!facHosted() || state.fac !== f || f.sel !== name) return;
  f.d = d.error ? d : facWorking(d);
  undoReset();          // the working copy exists now: this is Ctrl+Z's baseline
  facPaint();
  if(!d.error && state.settings.code_view) facCvToggle();
}

function facWorking(d){
  d.w = JSON.parse(JSON.stringify(d.faction));
  // which lines the record actually HAS: an emptied one of these deletes its
  // line, and a key not in here that gains a value is inserted at its canonical
  // place in the file's own order (the server's edit_keys does that placing).
  d.had = new Set((d.vocab.order||[]).filter(k => (d.w[k]||'') !== ''));
  d.locEdits = {};
  return d;
}

function facPaint(){
  const el = document.getElementById('facMain');
  if(el) el.innerHTML = facDetailHtml();
  const d = state.fac && state.fac.d;
  if(d && d.cv){ cvWire(d.cv); cvBindHover(d.cv, document.getElementById('facGui')); }
}

function facPaintForm(){
  const d = state.fac.d, el = document.getElementById('facGui');
  if(!d || !el) return;
  el.innerHTML = facFindingsHtml(d) + facFormHtml(d);
  if(d.cv) cvBindHover(d.cv, el);
}

/* ---- the detail pane ---- */
function facDetailHtml(){
  const f = state.fac, d = f.d;
  if(!f.sel) return `<div class="empty">${ttN('factions.pick_a_faction_counted', f.count, {file:esc(f.file)})}
    <div class="trnote med2" style="max-width:600px;margin:14px auto;text-align:left">${
      esc(f.refused)}</div></div>`;
  if(!d) return `<div class="empty">${tt('factions.reading_the_faction')}</div>`;
  if(d.error) return `<div class="empty"><span class="w-bad">✗ ${esc(d.error)}</span></div>`;
  return `<div class="trbar">
      <div><b>${esc(d.label)}</b>
        <span class="count">${esc(d.faction.culture||'')}${
          d.modifier?' · '+esc(d.modifier):''}</span></div>
      <span class="sp"></span>
      <button class="med2" title="${ttA('factions.rename_this_slot_in_every_file')}"
        onclick="facRename()">${tt('factions.rename_slot')}</button>
      <button class="${d.cv?'on':''}" title="${ttA('factions.show_this_faction_exactly_as_descr')}"
        onclick="facCvToggle()">${tt('common.code_view')}</button>
      <button class="primary" onclick="facSave()">${tt('common.save')}</button>
    </div>
    <div id="facGui">
      ${facFindingsHtml(d)}
      ${facFormHtml(d)}
    </div>
    ${d.cv ? `<div id="facCodeCol" style="padding-top:12px">${cvHtml(d.cv)}</div>` : ''}`;
}

/* ---- renaming the slot (19b, D3) ----

   The Code View has refused this since 15g, and the refusal named the cost
   exactly: a slot is what descr_strat, every unit's ownership line, every
   `requires factions { … }` clause and its own text entry point at. That was
   right about the problem. `unittransfer/renames.py` does all of them, and the
   dialog shows the list before there is a button, because in a real mod the list
   is twenty-four files and four thousand lines.

   Not a field on this form: renaming rewrites files this screen has never
   opened, so it is its own save, its own backup set and its own undo. */
function facRename(){
  const f = state.fac, d = f && f.d;
  if(!d || d.error) return;
  renameOpen(f.mod, 'faction', fcSlotOf(d.faction.name), async (name) => {
    await loadFactions();              // the roster, the art and the labels moved
    await facOpen(name);
  });
}

function facFindingsHtml(d){
  const out = (d.findings||[]).map(f =>
    `<div class="trfind w-warn">${tt('factions.line',{line:f.line,message:esc(f.message)})}</div>`);
  if((d.missing_loc||[]).length) out.push(`<div class="trfind w-warn">
    ${tt('factions.there_is_no_entry_in_so',{loc_tag:esc(d.loc_tag),loc_file:esc(d.loc_file)})}</div>`);
  return out.join('');
}

/* ---- the form ---- */
/* ---- five tabs over one record (Phase 46) ----
   The form was one long scroll of five sections that were already separate:
   the record, the pictures, what it can do, the movies and the horde. The same
   strip as the Cultures form, no parser work: a tab is only which section is
   drawn. The chosen tab is remembered across factions. */
const FAC_TABS = [['general',tt('common.general')], ['art',tt('factions.art_and_banners')], ['abilities',tt('factions.what_it_can_do')],
                  ['movies',tt('factions.movies')], ['horde',tt('factions.horde')]];
function facTab(id){ state.facTab = id; facPaintForm(); }
function facFormHtml(d){
  const cur = state.facTab || 'general';
  // Art and banners paints Medieval II's sheets
  const strip = recTabsHtml(FAC_TABS.filter(t => t[0] !== 'art' || !romeMod(state.fac.mod)), cur, 'facTab');
  const body = cur === 'art' ? facArtSection(d) : cur === 'abilities' ? facAbilitySection(d)
    : cur === 'movies' ? facMovies(d) : cur === 'horde' ? facHorde(d) : facGeneralSection(d);
  return strip + (body || `<div class="empty" style="padding:18px">${tt('factions.nothing_on_this_tab_for_this')}</div>`);
}
function facGeneralSection(d){
  const w = d.w, v = d.vocab || {};
  const shownName = d.locEdits[d.loc_tag] !== undefined
    ? d.locEdits[d.loc_tag] : ((d.loc||{})[d.loc_tag] || '');
  return `<section class="trsec">
    <div class="trsechead">${tt('factions.the_faction_the_line_order_here')}</div>
    <div class="trgrid">
      <label class="lbl" data-label="name">${tt('factions.slot')}</label>
      <div class="trkey">
        <input data-label="name" value="${esc(d.slot)}" disabled
          title="${ttA('factions.the_faction_slot_descr_strat_every')}">
        <input class="trtext" value="${esc(shownName)}"
          placeholder="${((d.loc||{})[d.loc_tag] === undefined)
            ? tt('factions.not_in_file_yet',{loc_file:esc(d.loc_file)}) : tt('factions.the_factions_name_in_game')}"
          title="${ttA('factions.what_the_player_reads_saved_into',{loc_file:esc(d.loc_file)})}"
          oninput="facSetLoc(this.value)">
      </div>
      ${d.modifier ? `<label class="lbl">${tt('factions.head_modifier')}</label>
        <div><input value="${esc(d.modifier)}" disabled>
        <div class="trhint count">${tt('factions.carried_on_the_faction_line_itself')}</div></div>` : ''}
      ${facPick(d, 'culture', tt('common.culture'), v.cultures)}
      <span></span><div id="facCultPrev">${facCultPrevHtml(d)}</div>
      ${romeMod(state.fac.mod) ? '' : facPick(d, 'religion', tt('factions.religion'), v.religions)}
      ${facColour(d, 'primary_colour', tt('factions.primary_colour'))}
      ${facColour(d, 'secondary_colour', tt('factions.secondary_colour'))}
      ${facPick(d, 'special_faction_type', tt('factions.special_type'), v.special_types, true)}
    </div>
  </section>
  ${facTitlesSection(d)}`;
}
/* 96f: the leader's, heir's and former leader's titles ('King %S'), the
   strengths and the weaknesses: the clone dialog's five keys, kept editable
   after the faction exists. Saved into expanded.txt with the shown name. */
const FAC_TITLE_LABELS = {leader: tt('factions.leader_title'), heir: tt('factions.heir_title'),
  former: tt('factions.former_leader_title'), strength: tt('factions.strengths'), weakness: tt('factions.weaknesses')};
function facTitlesSection(d){
  if(!(d.titles || []).length || romeMod(state.fac.mod)) return '';
  return `<section class="trsec">
    <div class="trsechead">${tt('factions.titles_head')}</div>
    <div class="trgrid">${d.titles.map(t => {
      const cur = d.locEdits[t.tag] !== undefined ? d.locEdits[t.tag] : ((d.loc || {})[t.tag] || '');
      const box = (t.key === 'strength' || t.key === 'weakness')
        ? `<textarea rows="3" style="width:100%" oninput="facSetLocKey('${t.tag}',this.value)">${esc(cur)}</textarea>`
        : `<input value="${esc(cur)}" oninput="facSetLocKey('${t.tag}',this.value)">`;
      return `<label class="lbl">${esc(FAC_TITLE_LABELS[t.key] || t.key)}</label>
        <div>${box}<div class="trhint count"><code>${esc(t.tag)}</code>${t.has ? '' : ` · ${tt('factions.title_not_written')}`}</div></div>`;
    }).join('')}</div>
  </section>`;
}
/* ---- 96f: what a culture change costs, before Save ----
   The Culture pick moves no line but its own. What moves is every EDB clause
   that names a culture (`requires factions { northern_european, }`), so the
   server reads each one both ways (unittransfer/culturechange.py) and this box
   under the pick says the difference: units gained and lost, and the buildings
   in its towns the new culture cannot build. Painted into its own div, so the
   rest of the form is left alone; an Undo back to another culture asks again. */
const FAC_CULT_ROWS = 30;
function facCultPrevHtml(d){
  const cur = d.w.culture || '';
  if(!cur || cur === (d.faction.culture || '')) return '';
  const p = d.cultPrev;
  if(!p || p.culture !== cur.toLowerCase()){
    if(d.cultAsk !== cur) queueMicrotask(facCultFetch);
    return `<div class="trhint count">${tt('factions.cult_prev_reading')}</div>`;
  }
  if(p.error) return `<div class="trfind w-bad">✗ ${esc(p.error)}</div>`;
  const head = `<div>${tt('factions.cult_prev_head',{old:esc(p.old),culture:esc(p.culture)})}</div>`;
  if(!p.has_edb) return `<div class="trnote">${head}<div class="count">${tt('factions.cult_prev_no_edb')}</div></div>`;
  const more = n => n > 0 ? `<div class="count">${tt('factions.cult_prev_more',{n})}</div>` : '';
  const unitRows = rows => rows.slice(0, FAC_CULT_ROWS).map(r => `<div>${esc(r.label || r.unit)}
      <span class="count">${r.label ? '(' + esc(r.unit) + ') · ' : ''}${tt('factions.cult_prev_trained_at',{levels:esc(r.levels.join(', ')) + (r.more ? ' +' + r.more : '')})}</span>${
      r.known && !r.owned ? ` <span class="w-warn">${tt('factions.cult_prev_not_owned')}</span>` : ''}</div>`).join('')
    + more(rows.length - FAC_CULT_ROWS);
  const camps = new Set(p.buildings.map(b => b.campaign)).size;
  const parts = [head];
  if(p.gained.length) parts.push(`<div style="margin-top:6px"><b>${ttN('factions.cult_prev_gained', p.gained.length)}</b></div>${unitRows(p.gained)}`);
  if(p.lost.length) parts.push(`<div style="margin-top:6px"><b>${ttN('factions.cult_prev_lost', p.lost.length)}</b></div>${unitRows(p.lost)}`);
  if(p.buildings.length) parts.push(`<div style="margin-top:6px"><b>${ttN('factions.cult_prev_buildings', p.buildings.length)}</b></div>${
    p.buildings.slice(0, FAC_CULT_ROWS).map(b => `<div>${esc(b.region)}: ${esc(b.level)}
      <span class="count">${esc(b.line)}${camps > 1 ? ' · ' + esc(b.campaign) : ''}</span></div>`).join('')}${
    more(p.buildings.length - FAC_CULT_ROWS)}`);
  if(parts.length === 1) parts.push(`<div class="count">${tt('factions.cult_prev_nothing')}</div>`);
  return `<div class="trnote">${parts.join('')}</div>`;
}
async function facCultFetch(){
  const f = state.fac, d = f && f.d;
  if(!d || d.error) return;
  const cur = d.w.culture || '';
  const paint = () => { const el = document.getElementById('facCultPrev'); if(el) el.innerHTML = facCultPrevHtml(d); };
  if(!cur || cur === (d.faction.culture || '') || (d.cultPrev && d.cultPrev.culture === cur.toLowerCase())){ paint(); return; }
  d.cultAsk = cur;
  paint();
  let p;
  try{ p = await api.get(`/api/factions/culture_preview?mod=${enc(f.mod)}&name=${enc(d.name)}&culture=${enc(cur)}`); }
  catch(e){ p = {error: errText(e)}; }
  if(state.fac !== f || f.d !== d || (d.w.culture || '') !== cur) return;
  d.cultPrev = Object.assign({culture: cur.toLowerCase()}, p);
  paint();
}
/* The same, in one line for Save's confirm, once the box has been read. */
function facCultConfirm(d){
  const cur = d.w.culture || '', p = d.cultPrev;
  if(!cur || cur === (d.faction.culture || '') || !p || p.error || !p.has_edb
     || p.culture !== cur.toLowerCase()) return '';
  return '\n\n⚠ ' + tt('factions.cult_prev_confirm',{old:p.old, culture:p.culture,  // i18n-ok: a mark before a whole sentence
    gained:p.gained.length, lost:p.lost.length, buildings:p.buildings.length});
}
function facArtSection(d){
  const v = d.vocab || {};
  return `<section class="trsec">
    <div class="trsechead">${tt('factions.art_and_banners_symbol_lines_name')}</div>
    ${facPictures(d)}
    ${facEmblemHtml(d)}
    ${facBannerHtml(d)}
    ${facMapHtml(d)}
    ${facRecolourHtml(d)}
    <div class="trgrid">
      ${(v.art_keys||[]).map(k => facArt(d, k)).join('')}
      ${facBox(d, 'standard_index', tt('factions.banner_index'))}
      ${facLogo(d, 'logo_index', tt('factions.logo_index'), v.logo_sprites, v.logo_indexes)}
      ${facLogo(d, 'small_logo_index', tt('factions.small_logo_index'), v.small_logo_sprites, v.small_logo_indexes)}
      ${facBox(d, 'triumph_value', tt('factions.triumph_value'))}
    </div>
  </section>`;
}
function facAbilitySection(d){
  const v = d.vocab || {};
  return `<section class="trsec">
    <div class="trsechead">${tt('factions.what_it_can_do')}</div>
    <div class="trgrid">
      ${(v.yes_no||[]).map(k => facYesNo(d, k)).join('')}
      ${facPick(d, 'has_family_tree', 'has_family_tree', v.family_tree)}
      ${facHomeless(d)}
    </div>
    <div class="trhint count">${tt('factions.has_family_tree_is_not_a')}</div>
  </section>`;
}

const facHas = (d, k) => (d.w[k] || '') !== '';

function facBox(d, key, label, list){
  const id = 'facdl-' + key;
  return `<label class="lbl" data-label="${key}">${esc(label)}</label>
    <div><input data-label="${key}" value="${esc(d.w[key]||'')}"
      ${list&&list.length?ttCode('factions.list',{id}):''}
      oninput="facSet('${key}',this.value.trim())">
    ${list&&list.length?`<datalist id="${id}">${list.map(x =>
      `<option value="${esc(x)}">`).join('')}</datalist>`:''}</div>`;
}

//: 91: a shield is a sprite name in ui/strategy.sd or ui/shared.sd. When the mod
//: ships the sheet, only its names are offered and one that is not in it says
//: so; when the sheet is packed there is nothing to hold it against.
function facLogo(d, key, label, sprites, used){
  return sprites && sprites.length
    ? facPick(d, key, label, sprites, false, true)
    : facBox(d, key, label, used);
}

function facPick(d, key, label, options, optional, sheet){
  const cur = d.w[key] || '', opts = options || [];
  return `<label class="lbl" data-label="${key}">${esc(label)}</label>
    <div><select data-label="${key}" onchange="facSet('${key}',this.value)">
      ${optional?`<option value=""${cur?'':' selected'}>${tt('common.none_2')}</option>`:''}
      ${opts.map(o => `<option value="${esc(o)}"${o===cur?' selected':''}>${esc(o)}</option>`).join('')}
      ${cur && !opts.includes(cur)
        ? `<option value="${esc(cur)}" selected>${sheet ? tt('factions.not_in_the_sheet',{cur:esc(cur)}) : tt('factions.not_in_this_mod',{cur:esc(cur)})}</option>` : ''}
    </select></div>`;
}

function facYesNo(d, key){
  const cur = d.w[key] || '';
  if(!facHas(d, key) && !d.had.has(key)) return '';
  return `<label class="lbl" data-label="${key}">${esc(key)}</label>
    <div><select data-label="${key}" onchange="facSet('${key}',this.value)">
      ${['yes','no'].map(o => `<option value="${esc(o)}"${o===cur?' selected':''}>${esc(o)}</option>`).join('')}
      ${cur && cur!=='yes' && cur!=='no'
        ? `<option value="${esc(cur)}" selected>${tt('factions.not_yes_or_no',{cur:esc(cur)})}</option>` : ''}
    </select></div>`;
}

/* 96a: M2EX's `can_homeless`. Offered only on a mod marked as running on
   M2EX, and never to the papacy or the rebels; a line the record already has
   is shown either way (and kept - the server never removes it unasked), with
   the reason it does nothing beside it. Empty means "no line". */
function facHomeless(d){
  const h = (d.vocab || {}).homeless || {};
  const key = 'can_homeless', cur = d.w[key] || '';
  if(!h.offered && !facHas(d, key) && !d.had.has(key)) return '';
  const why = h.barred ? tt('factions.homeless_barred')
    : !h.m2ex ? tt('factions.homeless_not_m2ex') : tt('factions.homeless_hint');
  const opts = (h.offered ? ['', 'yes', 'no'] : [cur]).map(o =>
    `<option value="${esc(o)}"${o===cur?' selected':''}>${o ? esc(o) : tt('factions.homeless_none')}</option>`).join('');
  return `<label class="lbl" data-label="${key}" title="${esc(tt('factions.homeless_title'))}">${esc(key)}</label>
    <div><select data-label="${key}" ${h.offered ? '' : 'disabled'} onchange="facSet('${key}',this.value)">${opts}</select>
    <div class="trhint count">${why}</div></div>`;
}

/* The two colours, as a swatch and a hex code.

   Two things this row must not do. It must not REPAINT while the swatch is
   being used: the OS colour picker is anchored to that very `<input>`, and
   `oninput` fires on every drag through the gradient - rebuilding the form under
   it replaced the element and shut the picker, so a colour could only be chosen
   one blind click at a time. So the swatch writes straight into the record and
   updates its two siblings by hand, and nothing here re-renders.

   And it must offer the hex, because hex is what a palette, an image editor and
   every other tool on the internet hand you. The file's own words (`red 55,
   green 75, blue 48`) stay on show underneath - that is what is written to disk,
   and the code view edits it verbatim - but they are not what anyone wants to
   type. Either box drives the other. */
function facColour(d, key, label){
  const hex = (d.colours||{})[key] || '#000000';
  return `<label class="lbl" data-label="${key}">${esc(label)}</label>
    <div>
      <div class="faccol">
        <input type="color" id="fcs_${key}" value="${esc(hex)}"
          title="${ttA('factions.pick_a_colour_the_box_stays')}"
          oninput="facSetColour('${key}',this.value)">
        <input class="faccolt" id="fch_${key}" value="${esc(hex)}"
          spellcheck="false" maxlength="7" placeholder="#rrggbb"
          title="${ttA('factions.the_colour_as_a_hex_code')}"
          oninput="facSetHex('${key}',this.value)">
      </div>
      <div class="trhint count" id="fcr_${key}">${esc(d.w[key]||'')}</div>
    </div>`;
}
//: `#rgb` and `#rrggbb`, with or without the hash - what a paste actually looks like
const FAC_HEX = /^#?(?:[0-9a-f]{3}|[0-9a-f]{6})$/i;
function facHexFull(text){
  const s = (text||'').trim().replace(/^#/,'');
  if(!FAC_HEX.test(s)) return '';
  return '#' + (s.length === 3 ? s.split('').map(c => c + c).join('') : s).toLowerCase();
}

/* The faction's pictures. The roster names none of them (see factions.py), so
   they are found where the game itself looks - and a mod that keeps its art in
   a .pack archive simply has none to show, which is not a fault. */
function facPictures(d){
  const pics = d.pictures || [];
  if(!pics.length) return `<div class="trhint count" style="margin-bottom:8px">
    ${tt('factions.no_unpacked_pictures_for_normal_most',{slot:esc(d.slot)})}</div>`;
  return `<div class="facpics">${pics.map(p => {
    const url = `/icon?mod=${enc(state.fac.mod)}&kind=faction&rel=${enc(p.rel)}${iconBust()}`;
    return `<figure>
      <div class="icowrap"><img loading="lazy" onerror="iconRetry(this)"
        title="${ttA('common.replace_this_picture')}" onclick="imgPick('${q1(esc(url))}','facPaint')"
        src="${url}" alt="">${imgEditBtn(url,'facPaint')}</div>
      <figcaption>${esc(p.label)}<span class="count">${esc(p.rel)}</span>
        ${imgRow(url,'facPaint')}</figcaption>
    </figure>`;}).join('')}</div>`;
}

/* 96e6: the whole emblem set from one picture - every menu button and its
   mouse-over, selected and greyed states, the faction-screen symbol, the panels'
   symbol and the loading logo, each at the mod's own size. The server plans it
   (old beside new, nothing written) and Apply writes the ticked ones, undoably. */
function facEmblemHtml(d){
  const e = d.emblem;
  const pick = `<label class="btn">${tt('factions.emblem_pick')}
    <input type="file" accept="image/*,.tga" style="display:none" onchange="facEmblemPick(this.files[0])"></label>`;
  if(!e) return `<div class="facemblem">${pick} <span class="count">${tt('factions.emblem_hint')}</span></div>`;
  if(e.busy) return `<div class="facemblem"><span class="count">${tt('common.reading')}</span></div>`;
  if(e.error) return `<div class="facemblem">${pick} <span class="w-bad">✗ ${esc(e.error)}</span></div>`;
  return `<div class="facemblem">${pick}
    <div class="facemrows">${e.rows.map(r => `<label class="facemrow">
      <input type="checkbox" ${e.skip.has(r.rel) ? '' : 'checked'} onchange="facEmblemTick('${q1(esc(r.rel))}',this.checked)">
      <span class="facemimg">${r.old ? `<img src="${r.old}" alt="">` : '<span class="count">-</span>'}</span> →
      <span class="facemimg"><img src="${r['new']}" alt=""></span>
      <span class="count">${esc(r.rel)} · ${r.size[0]}×${r.size[1]}${r.where === 'new' ? ` · ${tt('factions.emblem_new_file')}` : ''}</span>
    </label>`).join('')}</div>
    <button class="primary" onclick="facEmblemApply()">${tt('factions.emblem_apply',{n:e.rows.length - e.skip.size})}</button>
    <button onclick="state.fac.d.emblem=null;facPaint()">${tt('common.cancel')}</button></div>`;
}
/* ---- 96f: the select-screen map, drawn from the campaign map ----
   The faction-select screen shows the campaign's map_<faction>.tga, and the
   base map_FE.tga when there is none. Drawn by the server
   (unittransfer/mapdraw.py): relief and rivers, no signs, the faction's
   starting land one patch in its primary colour, a line round the outside.
   Drawn on a click, not on open: it reads the whole map. */
function facMapColour(d){
  const row = ((state.fac || {}).factions || []).find(r => r.name === d.name);
  return (row && row.primary) || '#b03030';
}
function facMapHtml(d){
  const m = d.mapdraw;
  const go = `<button onclick="facMapDraw()">${tt('factions.mapdraw_button')}</button>`;
  if(!m) return `<div class="facemblem">${go} <span class="count">${tt('factions.mapdraw_hint')}</span></div>`;
  if(m.busy) return `<div class="facemblem"><span class="count">${tt('common.reading')}</span></div>`;
  if(m.error) return `<div class="facemblem">${go} <span class="w-bad">✗ ${esc(m.error)}</span></div>`;
  const camps = (m.campaigns || []).length > 1 ? `<select onchange="facMapDraw(this.value)">${m.campaigns.map(c =>
    `<option value="${esc(c)}" ${c === m.campaign ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>` : '';
  return `<div class="facemblem">${camps}
    <div><img class="facmapdraw" src="${esc(m.png)}" alt=""></div>
    <div class="count">${ttN('factions.mapdraw_regions', m.regions.length)} · <code>${esc(m.write_rel)}</code>${
      m.write_exists ? ` · ${tt('factions.mapdraw_replaces')}` : ''}</div>
    <button class="primary" onclick="facMapApply()">${tt('factions.mapdraw_apply')}</button>
    <button onclick="state.fac.d.mapdraw=null;facPaint()">${tt('common.cancel')}</button></div>`;
}
async function facMapDraw(campaign){
  const d = state.fac.d;
  if(!d) return;
  const camp = campaign || (d.mapdraw && d.mapdraw.campaign) || '';
  d.mapdraw = {busy: true};
  facPaint();
  const q = `mod=${enc(state.fac.mod)}&faction=${enc(d.name)}${camp ? `&campaign=${enc(camp)}` : ''}`;
  let r;
  try{ r = await api.get('/api/mapdraw?' + q); }
  catch(e){ r = {error: errText(e)}; }
  if(state.fac.d !== d) return;
  if(!r.error) r.png = `/api/mapdraw/png?${q}&campaign=${enc(r.campaign)}&colour=${enc(facMapColour(d))}&t=${Date.now()}`;
  d.mapdraw = r;
  facPaint();
}
async function facMapApply(){
  const d = state.fac.d, m = d && d.mapdraw;
  if(!m || m.busy) return;
  let r;
  try{ r = await api.post('/api/mapdraw/apply', {mod: state.fac.mod, campaign: m.campaign,
                                                   faction: d.name, colour: facMapColour(d)}); }
  catch(e){ r = {error: errText(e)}; }
  if(r.error){ toast('✗ ' + r.error, 6000); return; }
  toast(tt('factions.mapdraw_done', {rel: m.write_rel}), 5000);
  d.mapdraw = null;
  facPaint();
}
async function facEmblemPick(file){
  const d = state.fac.d;
  if(!file || !d) return;
  const buf = new Uint8Array(await file.arrayBuffer());
  let bin = '';
  for(let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
  d.emblem = {busy: true, b64: btoa(bin), skip: new Set()};
  facPaint();
  let r;
  try{ r = await api.post('/api/emblem/plan', {mod: state.fac.mod, faction: d.slot, b64: d.emblem.b64}); }
  catch(e){ r = {error: errText(e)}; }
  if(state.fac.d !== d) return;
  d.emblem = Object.assign(d.emblem, {busy: false}, r);
  facPaint();
}
function facEmblemTick(rel, on){
  const s = state.fac.d.emblem.skip;
  if(on) s.delete(rel); else s.add(rel);
}
async function facEmblemApply(){
  const d = state.fac.d, e = d.emblem;
  const only = e.rows.map(r => r.rel).filter(r => !e.skip.has(r));
  let r;
  try{ r = await api.post('/api/emblem/apply', {mod: state.fac.mod, faction: d.slot, b64: e.b64, only}); }
  catch(err){ toast('✗ ' + errText(err), 6000); return; }
  if(r.error){ toast('✗ ' + r.error, 8000); return; }
  d.emblem = null;
  toast(tt('common.saved_log_can_undo_it'));
  facPaint();
}

/* 96e6: the faction's battle banners painted new - one to three colours in a
   pattern and a symbol on each banner, on a white template the server takes
   from the median of all the mod's banner sheets. Preview first; Write puts
   the sheet in (a shared sheet becomes the faction's own copy). A pattern
   goes as its number in bannermaker.PATTERNS; the names below are in its order. */
function facBannerHtml(d){
  const b = d.banner || (d.banner = {colours: [d.colours && d.colours.primary_colour || '#c81e1e',
    d.colours && d.colours.secondary_colour || '#f0f0f0', '#202020'], pattern: 0, symbol: ''});
  const names = [tt('factions.banner_pattern_0'), tt('factions.banner_pattern_1'), tt('factions.banner_pattern_2'),
    tt('factions.banner_pattern_3'), tt('factions.banner_pattern_4'), tt('factions.banner_pattern_5'),
    tt('factions.banner_pattern_6'), tt('factions.banner_pattern_7'), tt('factions.banner_pattern_8'),
    tt('factions.banner_pattern_9'), tt('factions.banner_pattern_10'), tt('factions.banner_pattern_11'),
    tt('factions.banner_pattern_12'), tt('factions.banner_pattern_13')];
  const pat = names.map((n, i) => `<option value="${i}" ${i === b.pattern ? 'selected' : ''}>${n}</option>`).join('');
  return `<div class="facbanner"><div class="trsechead">${tt('factions.banner_head')}</div>
    <div class="count">${tt('factions.banner_hint')}</div>
    <div class="facbanrow">
      ${b.colours.map((c, i) => `<input type="color" value="${esc(c)}" onchange="state.fac.d.banner.colours[${i}]=this.value">`).join('')}
      <select onchange="state.fac.d.banner.pattern=+this.value">${pat}</select>
      <label class="btn">${b.symbol ? tt('factions.banner_symbol_set') : tt('factions.banner_symbol')}
        <input type="file" accept="image/*,.tga" style="display:none" onchange="facBannerSymbol(this.files[0])"></label>
      ${b.symbol ? `<button onclick="state.fac.d.banner.symbol='';facPaint()">${tt('factions.banner_no_symbol')}</button>` : ''}
      <button onclick="facBannerPlan()" ${b.busy ? 'disabled' : ''}>${tt('factions.banner_preview')}</button>
    </div>
    ${b.busy ? `<div class="count">${tt('factions.banner_busy')}</div>` : ''}
    ${b.error ? `<div class="w-bad">✗ ${esc(b.error)}</div>` : ''}
    ${b.plan ? `<img class="facbanimg" src="${b.plan.preview}" alt="">
      <div class="count">${tt('factions.banner_where',{target:esc(b.plan.target), n:b.plan.sheets})}${
        b.plan.shared ? ` ${tt('factions.banner_shared',{was:esc(b.plan.was)})}` : ''}</div>
      <button class="primary" onclick="facBannerApply()">${tt('factions.banner_write')}</button>` : ''}
  </div>`;
}
async function facBannerSymbol(file){
  const b = state.fac.d.banner;
  if(!file) return;
  const buf = new Uint8Array(await file.arrayBuffer());
  let bin = '';
  for(let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
  b.symbol = btoa(bin); b.plan = null;
  facPaint();
}
function facBannerBody(){
  const d = state.fac.d, b = d.banner;
  return {mod: state.fac.mod, faction: d.slot, colours: b.colours, pattern: b.pattern, symbol: b.symbol};
}
async function facBannerPlan(){
  const d = state.fac.d, b = d.banner;
  b.busy = true; b.error = ''; facPaint();
  let r;
  try{ r = await api.post('/api/bannermaker/plan', facBannerBody()); }catch(e){ r = {error: errText(e)}; }
  if(state.fac.d !== d) return;
  b.busy = false;
  if(r.error){ b.error = r.error; b.plan = null; } else b.plan = r;
  facPaint();
}
async function facBannerApply(){
  const d = state.fac.d;
  let r;
  try{ r = await api.post('/api/bannermaker/apply', facBannerBody()); }catch(e){ toast('✗ ' + errText(e), 6000); return; }
  if(r.error){ toast('✗ ' + r.error, 8000); return; }
  d.banner.plan = null;
  toast(tt('common.saved_log_can_undo_it'));
  facPaint();
}

/* 96e6: the faction's pictures - unit cards, info pictures, battle textures,
   symbols - moved from the colours they are painted in (another faction's, for
   a clone) to this faction's own, the light and shade kept. A few samples are
   shown before and after; a texture other factions share becomes the
   faction's own copy. */
function facRecolourHtml(d){
  const r = d.recol || (d.recol = {source: d.slot, target: [d.colours && d.colours.primary_colour || '#c81e1e',
    d.colours && d.colours.secondary_colour || '#f0f0f0']});
  const slots = (state.fac.factions || []).map(f => f.slot);
  const p = r.plan;
  return `<div class="facbanner"><div class="trsechead">${tt('factions.recol_head')}</div>
    <div class="count">${tt('factions.recol_hint')}</div>
    <div class="facbanrow">
      <span class="count">${tt('factions.recol_from')}</span>
      <select onchange="state.fac.d.recol.source=this.value;state.fac.d.recol.plan=null">
        ${slots.map(s => `<option value="${esc(s)}" ${s === r.source ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>
      <span class="count">${tt('factions.recol_to')}</span>
      ${r.target.map((c, i) => `<input type="color" value="${esc(c)}" onchange="state.fac.d.recol.target[${i}]=this.value;state.fac.d.recol.plan=null">`).join('')}
      <button onclick="facRecolPlan()" ${r.busy ? 'disabled' : ''}>${tt('factions.banner_preview')}</button>
    </div>
    ${r.busy ? `<div class="count">${tt('factions.recol_busy')}</div>` : ''}
    ${r.error ? `<div class="w-bad">✗ ${esc(r.error)}</div>` : ''}
    ${p ? `${facRecolAreaBar(r)}<div class="facemrows">${p.samples.map((x, i) => x.error ? `<div class="count w-warn">${esc(x.rel)}: ${esc(x.error)}</div>`
        : `<div class="facemrow"><span class="facemimg"><img src="${x.old}" alt=""></span> →
           <span class="facemimg"><img class="facrecarea" src="${x['new']}" alt="" title="${ttA('factions.recol_area_click')}"
             onclick="facRecolArea(${i}, event)"></span><span class="count">${esc(x.rel)}${
             (r.touch[x.rel.toLowerCase()] || []).length ? ` · ${ttN('factions.recol_area_n', r.touch[x.rel.toLowerCase()].length)}
             <button onclick="facRecolAreaClear(${i})">${tt('factions.recol_area_clear')}</button>` : ''}</span></div>`).join('')}</div>
      <div class="count">${tt('factions.recol_counts',{cards:(p.counts.card || 0) + (p.counts.info || 0),
        textures:p.counts.texture || 0, symbols:p.counts.symbol || 0, shared:p.shared, mb:(p.new_bytes / 1e6).toFixed(0)})}</div>
      <button class="primary" onclick="facRecolApply()" ${r.busy ? 'disabled' : ''}>${tt('factions.recol_write')}</button>` : ''}
  </div>`;
}
function facRecolBody(){
  const d = state.fac.d, r = d.recol;
  return {mod: state.fac.mod, faction: d.slot, source: r.source, target: r.target, touch: r.touch || {}};
}
/* 96f: an area of like colour in one click. A click on an "after" picture
   takes the patch of the picture's own colour joined to that point (a hood, a
   shield's field) and paints it the new primary or secondary, or keeps it as
   it was; Alike says how far a colour may differ and still belong. The clicks
   ride along with Write, so they are written as previewed. */
function facRecolAreaBar(r){
  r.touch = r.touch || {};
  r.area = r.area || {mode: 'p', alike: 32};
  const opt = (v, label) => `<label class="chk"><input type="radio" name="facrecarea" ${r.area.mode === v ? 'checked' : ''}
    onchange="state.fac.d.recol.area.mode='${v}'">${label}</label>`;
  return `<div class="facbanrow"><span class="count">${tt('factions.recol_area_head')}</span>
    ${opt('p', tt('factions.recol_area_primary'))}${opt('s', tt('factions.recol_area_secondary'))}${opt('keep', tt('factions.recol_area_keep'))}
    <span class="count">${tt('factions.recol_area_alike')}</span>
    <input type="range" min="4" max="96" value="${r.area.alike}" style="width:110px"
      oninput="state.fac.d.recol.area.alike=+this.value"></div>`;
}
async function facRecolArea(i, ev){
  const d = state.fac.d, r = d.recol, x = r.plan && r.plan.samples[i];
  if(!x || r.busy) return;
  const img = ev.target, box = img.getBoundingClientRect();
  const key = x.rel.toLowerCase();
  (r.touch[key] = r.touch[key] || []).push({x: (ev.clientX - box.left) / box.width,
    y: (ev.clientY - box.top) / box.height, mode: r.area.mode, alike: r.area.alike});
  await facRecolSample(i);
}
async function facRecolAreaClear(i){
  const r = state.fac.d.recol, x = r.plan.samples[i];
  delete r.touch[x.rel.toLowerCase()];
  await facRecolSample(i);
}
async function facRecolSample(i){
  const d = state.fac.d, r = d.recol, x = r.plan.samples[i];
  let y;
  try{ y = await api.post('/api/artrecolour/sample', Object.assign(facRecolBody(), {rel: x.rel})); }
  catch(e){ y = {error: errText(e)}; }
  if(state.fac.d !== d) return;
  if(y.error){ toast('✗ ' + y.error, 5000); return; }
  x['new'] = y['new']; x.share = y.share;
  facPaint();
}
async function facRecolPlan(){
  const d = state.fac.d, r = d.recol;
  r.busy = true; r.error = ''; facPaint();
  let x;
  try{ x = await api.post('/api/artrecolour/plan', facRecolBody()); }catch(e){ x = {error: errText(e)}; }
  if(state.fac.d !== d) return;
  r.busy = false;
  if(x.error){ r.error = x.error; r.plan = null; } else r.plan = x;
  facPaint();
}
async function facRecolApply(){
  const d = state.fac.d, r = d.recol;
  r.busy = true; facPaint();
  let x;
  try{ x = await api.post('/api/artrecolour/apply', facRecolBody()); }catch(e){ x = {error: errText(e)}; }
  r.busy = false;
  if(x.error){ r.error = x.error; facPaint(); return; }
  r.plan = null;
  toast(tt('factions.recol_done',{n:x.changed, own:x.own}), 7000);
  facPaint();
}

function facArt(d, key){
  const where = (d.art_where||{})[key], rel = d.w[key] || '';
  const found = where === 'mod', packed = !!where && !found;
  const see = found && /\.cas$/i.test(rel)
    ? ` <button onclick="v3OpenCas(state.fac.mod,'${q1(esc(rel))}')">${tt('packfiles.view_3d')}</button>`
    : found && /\.(tga|dds)$/i.test(rel)
    ? ` <img class="pfthumb" alt="" src="/icon?mod=${enc(state.fac.mod)}&kind=modfile&rel=${enc(rel)}${iconBust()}" onerror="this.remove()">`
    : '';
  return `<label class="lbl" data-label="${key}">${esc(key)}</label>
    <div><input data-label="${key}" value="${esc(rel)}"
      oninput="facSet('${key}',this.value.trim())">
      <div class="trhint count">${found ? `${tt('factions.found_in_this_mod')}${see}`
        : packed ? `${tt(where === 'game' ? 'packfiles.in_the_game_data' : where === 'modpack' ? 'packfiles.in_the_mods_packs' : 'packfiles.in_the_games_packs')}
            <button onclick="pfUnpackOne('${q1(esc(rel))}')">${tt('packfiles.unpack_into_this_mod')}</button>`
        : rel ? tt('factions.not_unpacked_here_normally_that_means') : ''}</div>
    </div>`;
}

function facMovies(d){
  const keys = ['intro_movie','victory_movie','defeat_movie','death_movie'];
  const any = keys.some(k => d.had.has(k) || facHas(d, k));
  if(!any) return `<section class="trsec">
    <div class="trsechead">${tt('factions.movies_this_faction_has_none_and')}</div>
    <button class="trgadd" onclick="facAddGroup('movies')">${tt('factions.add_the_four_movie_lines')}</button>
  </section>`;
  return `<section class="trsec">
    <div class="trsechead">${tt('factions.movies_bik_files_under_data')}</div>
    <div class="trgrid">${keys.map(k => facBox(d, k, k)).join('')}</div>
  </section>`;
}

function facHorde(d){
  const v = d.vocab || {}, keys = v.horde_keys || [];
  const any = keys.some(k => d.had.has(k) || facHas(d, k));
  if(!any) return `<section class="trsec">
    <div class="trsechead">${tt('factions.horde_this_faction_has_none')}</div>
    <button class="trgadd" onclick="facAddGroup('horde')">${tt('factions.make_this_a_horde_faction')}</button>
  </section>`;
  const units = d.w.horde_units || [];
  return `<section class="trsec">
    <div class="trsechead">${tt('factions.horde_the_eight_settings_only_mean')}</div>
    <div class="trgrid">${keys.map(k => facBox(d, k, k)).join('')}</div>
    <div class="treffects">
      <div class="trsechead" style="margin:8px 0 0">${tt('factions.horde_units_what_it_spawns_when',{units_n:units.length})}</div>
      ${units.map((u,k)=>`<div class="treff" data-label="horde_unit#${k+1}">
        <input class="trattr" value="${esc(u)}" list="facUnits" placeholder="${ttA('factions.unit_type')}"
          oninput="facSetUnit(${k},this.value)">
        <span class="count">${esc(facUnitLabel(d, u))}</span>
        <button class="trgdel" onclick="facDelUnit(${k})">✕</button>
      </div>`).join('')}
      <datalist id="facUnits">${(v.units||[]).map(u =>
        `<option value="${esc(u.type)}">${esc(u.label)}</option>`).join('')}</datalist>
      <button class="trgadd" onclick="facAddUnit()">${tt('factions.add_horde_unit')}</button>
    </div>
  </section>`;
}

function facUnitLabel(d, type){
  if(!type) return '';
  const hit = ((d.vocab||{}).units||[]).find(u => u.type === type);
  return hit ? hit.label : tt('factions.not_a_unit_in_this_mod');
}

/* ---- edits ---- */
function facTouched(repaint){
  const d = state.fac.d; if(!d) return;
  if(repaint) facPaintForm();
  if(d.cv) cvFromGui(d.cv);
}
function facSet(key, value){
  const d = state.fac.d; if(!d) return;
  d.w[key] = value;
  facTouched(false);
  if(key === 'culture') facCultFetch();
}
/* Write one colour down, and update the row IN PLACE.

   `facTouched(false)` deliberately: repainting the form here is what used to
   close the OS colour picker on every drag (see facColour). The three things
   the row shows are set by hand instead, and `skip` leaves alone whichever box
   the user is currently typing in - writing a value back into the input you are
   mid-way through editing moves the caret to the end. */
function facWriteColour(key, hex, skip){
  const d = state.fac.d; if(!d) return;
  const n = parseInt(hex.slice(1), 16);
  d.w[key] = tt('factions.red_green_blue',{x:(n>>16)&255,x2:(n>>8)&255,x3:n&255});
  (d.colours = d.colours || {})[key] = hex;
  const sw = document.getElementById('fcs_' + key);
  const hx = document.getElementById('fch_' + key);
  const raw = document.getElementById('fcr_' + key);
  if(sw && skip !== 'swatch') sw.value = hex;
  if(hx && skip !== 'hex') hx.value = hex;
  if(raw) raw.textContent = d.w[key];
  facTouched(false);
}
function facSetColour(key, hex){ facWriteColour(key, hex, 'swatch'); }
/* Typed or pasted hex. An incomplete one (someone is still typing "#3a") is not
   an error and not a value - the record keeps what it had until the box holds a
   whole colour, so a half-typed code never lands in the file. */
function facSetHex(key, text){
  const hex = facHexFull(text);
  if(hex) facWriteColour(key, hex, 'hex');
}
function facSetLocKey(tag, value){
  const d = state.fac.d; if(!d) return;
  (d.locEdits = d.locEdits || {})[tag] = value;
}
function facSetLoc(value){
  const d = state.fac.d; if(!d) return;
  (d.locEdits = d.locEdits || {})[d.loc_tag] = value;
}
function facSetUnit(k, value){
  state.fac.d.w.horde_units[k] = value.trim();
  facTouched(true);
}
function facAddUnit(){
  const w = state.fac.d.w;
  (w.horde_units = w.horde_units || []).push('');
  facTouched(true);
}
function facDelUnit(k){
  state.fac.d.w.horde_units.splice(k, 1);
  facTouched(true);
}
// A group is all-or-nothing in the file, so it is all-or-nothing here: the boxes
// appear together, and the server puts each new line at its canonical place.
function facAddGroup(which){
  const d = state.fac.d, v = d.vocab || {};
  const keys = which === 'horde' ? (v.horde_keys || [])
    : ['intro_movie','victory_movie','defeat_movie','death_movie'];
  for(const k of keys) if(!d.w[k]) d.w[k] = which === 'horde' ? '0' : '';
  if(which === 'horde' && !(d.w.horde_units||[]).length) d.w.horde_units = [''];
  d.added = true;
  facTouched(true);
}

/* ---- the code view ---- */
async function facCvToggle(){
  const f = state.fac, d = f.d; if(!d) return;
  if(d.cv){ cvDrop(d.cv); d.cv = null; state.settings.code_view = false;
    api.post('/api/settings', {code_view:false}); facPaint(); return; }
  state.settings.code_view = true; api.post('/api/settings', {code_view:true});
  d.cv = cvCreate({kind:'factions', mod:f.mod, id:d.name, where:'data/' + f.file,
    edits:() => facEdits(),
    adopt:cv => { const s = state.fac.d;
      if(!cv.detail) return;
      s.w = cv.detail;
      // `base`, never `text`: with comment hiding on, `text` is the view with the
      // comment-only lines cut out of it, and saving that would delete every one
      // of them. `base` is the record's real bytes.
      s.raw = cv.edited ? cv.base : ''; },
    refreshGui:() => facPaintForm()});
  facPaint();
  await cvLoad(d.cv);
  if(state.fac.d !== d || !d.cv) return;
  facPaint();
}

/* ---- writing ---- */
function facEdits(){
  const d = state.fac.d, w = d.w, v = d.vocab || {};
  // Send a key when it has a value (unchanged ones cost nothing - the server
  // skips a key whose value has not moved) or when the record HAD it and the
  // box is now empty, which is how an optional line gets deleted. The repeat
  // key rides as `units`, which is what the shared serialiser calls it.
  const out = {units:(w.horde_units||[]).filter(Boolean)};
  for(const k of (v.order||[])){
    const val = w[k] || '';
    if(val !== '' || d.had.has(k)) out[k] = val;
  }
  return out;
}

function facBody(){
  const d = state.fac.d;
  const body = {mod:state.fac.mod, faction:d.name, action:'edit',
    edits:facEdits(), loc:d.locEdits || {}};
  if(d.raw) body.raw_block = d.raw;
  return body;
}

async function facSave(){
  const f = state.fac, d = f.d;
  if(f.busy) return;
  const body = facBody();
  f.busy = true;
  let plan;
  try{ plan = await api.post('/api/factions/plan', body); }
  finally{ f.busy = false; }
  if(plan.error){ toast('✗ ' + plan.error, 6000); return; }
  const p = plan.plan || {};
  const lines = (p.changes || []).slice(0, 14);
  const found = (p.findings || []).map(x => '⚠ ' + x.message);
  const changes = `${lines.join('\n') || tt('common.no_visible_change')}${
    (p.changes || []).length > 14 ? tt('factions.and_more',{changes:p.changes.length - 14}) : ''}${
    found.length ? '\n\n' + found.slice(0, 4).join('\n') : ''}${facCultConfirm(d)}`;
  if(!confirm(tt('factions.confirm_write',{slot:d.slot,changes}))) return;
  f.busy = true;
  let res;
  try{ res = await api.post('/api/factions/apply', body); }
  finally{ f.busy = false; }
  if(res.error){ toast('✗ ' + res.error, 6000); return; }
  toast(tt('common.saved_log_can_undo_it'));
  if(typeof fauStale === 'function') fauStale();
  const keep = body.faction;
  // 17f: the roster is re-read either way, but only the mode may redraw the
  // page. On the campaign map this form is one div inside a panel, and
  // rebuilding `main` under it would take the map with it.
  try{ await facFetch(f.mod); }catch(e){ toast('✗ ' + errText(e), 6000); return; }
  if(state.mode === 'factions') renderFactions();
  if(keep) facOpen(keep);
}


/* ---- adding a faction, by cloning one that already works ------------------

   The roster tab spent its whole life explaining why it would NOT do this: a
   faction slot lives in thirteen files, and one that exists only in
   descr_sm_factions.txt is a mod that will not load. That is still true - the
   answer is to write all thirteen, which is what /api/factions/clone_plan does
   (see unittransfer/factionclone.py).

   The page's job here is narrow and it matters: this is the one action in the
   Factions tab that touches files the tab does not otherwise own - the EDU, the
   modeldb, descr_character - and it copies a folder of pictures besides. So
   nothing is written until the plan has been fetched and SHOWN, file by file,
   with the count of what each one would gain. The Create button stays disabled
   until that plan exists and is clean. */

/* Whether the engine's faction table has any room left. Asked in two places -
   the button and the dialog's own banner - so it is one answer, not two. A mod
   marked M2EX reports no limit at all, and 0 is never "full". */
function facFull(){
  const f = state.fac;
  return !!(f && f.limit && f.count >= f.limit);
}

function facCloneOpen(source){
  const f = state.fac;
  if(!f || !f.factions || !f.factions.length) return;
  const rows = f.factions.filter(r => r.slot !== 'slave');
  const donor = source || f.sel || (rows[0] && rows[0].name) || '';
  // 56 (M12): one row is the dialog as it always was; more rows are a batch,
  // planned one on top of the other and written as one job with one Undo
  f.clone = {source: fcSlotOf(donor), rows: [fcRowNew()], art: true, rename: true,
             plan: null, batch: null, busy: false, err: '',
             // 96f: `from` is another mod to bring a faction from, '' for a clone here
             from: '', bring: null, faction: '', units: true, frameUnits: false,
             // the town it starts the campaign in, '' for none; null until the list is here
             towns: null, start: ''};
  facCloneRender();
  overlay.classList.add('open');
  facCloneTowns();
}

/* The towns a new faction can be given (factionstart.py): without one it is in
   the mod and in no campaign, which used to be found out in another editor. */
async function facCloneTowns(){
  const c = state.fac.clone;
  let r;
  try{ r = await api.get(`/api/factions/start_towns?mod=${enc(state.src)}`); }catch(e){ r = {}; }
  if(!state.fac || state.fac.clone !== c) return;
  c.towns = r.towns || [];
  const el = document.getElementById('fcStart');
  if(el) el.innerHTML = facCloneStartHtml();
}
function facCloneStartHtml(){
  const c = state.fac.clone;
  if(c.rows.length > 1 || (c.towns && !c.towns.length)) return '';
  const by = new Map();
  (c.towns || []).forEach(t => by.set(t.owner, (by.get(t.owner) || []).concat(t)));
  return `<label class="v3f"><span>${tt('factions.start_in')}</span>
    <select onchange="facCloneStart(this.value)"${c.towns ? '' : ' disabled'}>
      <option value="">${tt('factions.start_nowhere')}</option>${[...by].map(([owner, list]) =>
        `<optgroup label="${q1(esc(facLabel(owner)))}">${list.map(t => `<option value="${q1(esc(t.region))}"${
          t.region === c.start ? ' selected' : ''}>${esc(t.town)}</option>`).join('')}</optgroup>`).join('')}
    </select></label>
    <div class="count fcintro">${c.start ? tt('factions.start_what') : tt('factions.start_none_what')}</div>`;
}
function facCloneStart(region){
  state.fac.clone.start = region;
  document.getElementById('fcStart').innerHTML = facCloneStartHtml();
}
/* What came of the town, said after the faction's own toast. */
function facCloneStartSaid(res, name, wait){
  if(res.start) setTimeout(() => toast(tt('factions.start_done',{name}), 6000), wait);
  if(res.start_error) setTimeout(() => toast(`✗ ${tt('factions.start_failed',{name, why:res.start_error})}`, 12000), wait);
}

function fcRowNew(){ return {name: '', label: '', titles: {}, open: false}; }

/* The five text keys worth asking for at creation - factionclone.TITLE_KEYS.
   Blank leaves the donor's value, which is what a clone does everywhere else. */
const FC_TITLES = [
  ['leader', tt('factions.leader_title'), 'EMT_X_FACTION_LEADER_TITLE'],
  ['heir', tt('factions.heir_title'), 'EMT_X_FACTION_HEIR_TITLE'],
  ['former', tt('factions.former_leader_title'), 'EMT_X_FORMER_FACTION_LEADER_TITLE'],
  ['strength', tt('factions.strengths'), 'X_STRENGTH'],
  ['weakness', tt('factions.weaknesses'), 'X_WEAKNESS'],
];

/* The head line may carry a modifier after a comma (`egypt, spawned_on_event`)
   and everything else in a mod points at the part before it - the same rule as
   factions.py's slot_of, which is why this never sends a whole head line. */
function fcSlotOf(name){ return String(name || '').split(',')[0].trim(); }

/* The plan and the Create button, without rebuilding the fields.

   Redrawing the whole dialog every time a plan lands takes the caret out of the
   box the person is still typing in - they type `arnor`, the preview returns
   280ms later, and the next letter goes nowhere. So the debounced preview
   repaints only the two things it actually changes. */
function facClonePaint(){
  const c = state.fac && state.fac.clone;
  if(!c) return;
  const host = document.getElementById('fcPlan');
  if(!host) return facCloneRender();          // dialog not up: draw it whole
  host.innerHTML = facClonePlanHtml();
  const go = document.querySelector('.foot .primary');
  if(go) go.disabled = !(facCloneReady() && !c.busy);
  const note = document.getElementById('fcNote');
  if(note) note.textContent = c.busy ? tt('common.working_out_what_would_change') : '';
}

function facCloneRender(){
  const f = state.fac, c = f.clone;
  if(!c) return;
  // whatever was focused has to come back after innerHTML replaces it
  const live = document.activeElement || {};
  const keep = (live.id && /^fc(Name|Label|T)/.test(live.id)) ? live.id : '';
  const at = keep ? live.selectionStart : 0;
  const rows = f.factions.filter(r => r.slot !== 'slave');
  const p = c.plan || null;
  const full = facFull();
  document.getElementById('modal').innerHTML = `
    <h2>${tt('factions.add_a_faction_2')} <span class="pill">${esc(f.mod || state.src)}</span></h2>
    <div class="mbody" style="padding:14px 16px">
      ${c.from ? '' : `<div class="count fcintro">
        ${tt('factions.a_faction_is_added_by_copying')}
      </div>`}
      ${full ? `<div class="w-warn fcmsg">${tt('factions.this_mod_already_uses_all_of',{limit:f.limit})}</div>` : ''}
      <div class="fcgrid">
        <label class="v3f"><span>${tt('factions.bring_from')}</span>
          <select onchange="facBringFrom(this.value)">
            <option value=""${c.from ? '' : ' selected'}>${tt('factions.bring_this_mod')}</option>
            ${realMods().filter(m => m.name !== (f.mod || state.src)).map(m => `<option value="${q1(esc(m.name))}"${
              m.name === c.from ? ' selected' : ''}>${esc(m.name)}</option>`).join('')}
          </select></label>
        ${c.from ? `<label class="v3f"><span>${tt('factions.bring_which',{mod:esc(c.from)})}</span>
          <select onchange="facBringPick(this.value)"${c.bring ? '' : ' disabled'}>
            ${c.bring ? `<option value="">${tt('factions.bring_pick')}</option>` + c.bring.map(r => `<option value="${q1(esc(r.slot))}"${
              r.slot === c.faction ? ' selected' : ''}>${esc(r.label)} (${esc(r.slot)}, ${esc(r.culture)})</option>`).join('')
              : `<option>${tt('common.working_out_what_would_change')}</option>`}
          </select></label>` : ''}
        <label class="v3f"><span>${c.from ? tt('factions.bring_made_on') : tt('factions.copy_from')}</span>
          <select onchange="facCloneSet('source', this.value)">
            ${rows.map(r => `<option value="${q1(esc(r.slot))}"${
              r.slot === c.source ? ' selected' : ''
            }>${esc(r.label)}</option>`).join('')}
          </select></label>
        ${c.from ? '' : '<span></span>'}
      </div>
      ${c.from ? `<div class="count fcintro">${tt('factions.bring_intro',{mod:esc(c.from)})}</div>` : ''}
      ${c.rows.map((r, i) => `<div class="fcgrid fcrowin">
        <label class="v3f"><span>${c.rows.length > 1 ? tt('factions.new_faction',{x:i + 1}) : tt('factions.new_faction_slot')}</span>
          <input type="text" id="fcName${i}" value="${q1(esc(r.name))}"
            placeholder="${ttA('factions.e_g_gondor_south')}" spellcheck="false"
            oninput="facCloneSet('name', this.value, ${i})"></label>
        <label class="v3f"><span>${tt('factions.shown_name_optional')}</span>
          <input type="text" id="fcLabel${i}" value="${q1(esc(r.label))}"
            placeholder="${ttA('factions.what_the_game_calls_it')}"
            oninput="facCloneSet('label', this.value, ${i})"></label>
        <span class="fcrowbtns">
          <button onclick="facCloneFold(${i})" class="${r.open ? 'on' : ''}"
            title="${ttA('factions.leader_and_heir_titles_strengths_and')}">${tt('factions.titles',{x:Object.values(r.titles).some(v => v) ? ' ●' : ''})}</button>
          ${c.rows.length > 1 ? `<button onclick="facCloneDrop(${i})" title="${ttA('factions.take_this_one_out')}">✕</button>` : ''}
        </span>
        ${r.open ? `<div class="fctitles">${FC_TITLES.map(([k, lab, key]) =>
          `<label class="v3f"><span>${lab} <code>${esc(key.replace('X', (r.name || 'slot').toUpperCase()))}</code></span>
            <input type="text" id="fcT${i}_${k}" value="${q1(esc(r.titles[k] || ''))}"
              placeholder="${ttA('factions.blank_keeps_the_donors')}" oninput="facCloneTitle(${i}, '${k}', this.value)"></label>`
        ).join('')}</div>` : ''}
      </div>`).join('')}
      ${c.from ? '' : `<button class="fcmore" onclick="facCloneRow()" title="${ttA('factions.add_several_factions_from_the_same')}">${tt('factions.another_faction')}</button>`}
      <div class="count fcintro">
        ${tt('factions.the_slot_is_what_every_other')}
      </div>
      <label class="fcart"><input type="checkbox"${c.art ? ' checked' : ''}
        onchange="facCloneSet('art', this.checked)">
        <span>${c.from ? tt('factions.bring_art') : tt('factions.copy_the_art_too_symbols_banners')}</span></label>
      ${c.from ? `<label class="fcart"><input type="checkbox"${c.units ? ' checked' : ''}
        onchange="facCloneSet('units', this.checked)">
        <span>${tt('factions.bring_units')}</span></label>
      <label class="fcart"><input type="checkbox"${c.frameUnits ? ' checked' : ''}
        onchange="facCloneSet('frameUnits', this.checked)">
        <span>${tt('factions.bring_frame_units')}</span></label>` : `<label class="fcart"><input type="checkbox"${c.rename ? ' checked' : ''}
        onchange="facCloneSet('rename', this.checked)">
        <span>${tt('factions.where_the_donors_shown_name_stands')}</span></label>`}
      <div id="fcStart">${facCloneStartHtml()}</div>
      <div id="fcPlan">${facClonePlanHtml()}</div>
    </div>
    <div class="foot">
      <span class="count" id="fcNote">${c.busy ? tt('common.working_out_what_would_change') : ''}</span>
      <button onclick="facCloneClose()">${tt('common.cancel')}</button>
      <button class="primary"${(facCloneReady() && !c.busy) ? '' : ' disabled'}
        onclick="facCloneApply()">${c.rows.length > 1 ? tt('factions.create_factions',{rows_n:c.rows.length}) : tt('factions.create_faction')}</button>
    </div>`;
  if(keep){
    const box = document.getElementById(keep);
    if(box){ box.focus(); box.setSelectionRange(at, at); }
  }
}

function facCloneReady(){
  const c = state.fac && state.fac.clone;
  if(!c) return false;
  return c.rows.length > 1 ? !!(c.batch && c.batch.ok) : !!(c.plan && c.plan.ok);
}
function facCloneRow(){
  const c = state.fac.clone;
  if(!c) return;
  c.rows.push(fcRowNew());
  facCloneRender();
  const box = document.getElementById('fcName' + (c.rows.length - 1));
  if(box) box.focus();
  facCloneSoon(0);
}
function facCloneDrop(i){
  const c = state.fac.clone;
  if(!c || c.rows.length < 2) return;
  c.rows.splice(i, 1);
  facCloneRender();
  facCloneSoon(0);
}
function facCloneFold(i){
  const c = state.fac.clone;
  if(!c) return;
  c.rows[i].open = !c.rows[i].open;
  facCloneRender();
}
function facCloneTitle(i, k, v){
  const c = state.fac.clone;
  if(!c) return;
  c.rows[i].titles[k] = v;
  facCloneSoon(280);
}
function facCloneSoon(ms){
  clearTimeout(state.fac._fcT);
  state.fac._fcT = setTimeout(facClonePreview, ms);
}

/* The plan, file by file. A file that would gain nothing is shown greyed with
   the reason rather than hidden: "descr_character.txt - sicily is not named in
   it" is a fact about the mod worth reading before you write, not noise. */
function facClonePlanHtml(){
  const c = state.fac.clone;
  if(c.err) return `<div class="w-warn fcmsg">${esc(c.err)}</div>`;
  if(c.rows.length > 1) return facCloneBatchHtml(c.batch);
  return facClonePlanBody(c.plan);
}

/* A batch: one line per new faction, each opening onto its own plan, and the
   files the whole job writes - each once, as the last row leaves it. */
function facCloneBatchHtml(b){
  if(!b) return `<div class="count fcintro">${tt('factions.name_the_new_factions_to_see')}</div>`;
  const rows = b.rows || [];
  return `<div class="fcplan">
    <div class="k">${tt('factions.what_would_be_written_factions_file',{rows_n:rows.length,n:(b.files || []).length,asset_files:b.asset_files ? tt('factions.art_file_s',{asset_files:b.asset_files}) : ''})}</div>
    ${(b.errors || []).length ? `<div class="w-warn fcmsg">${b.errors.map(esc).join('<br>')}</div>` : ''}
    ${rows.map(r => `<details class="fcbatch"><summary>
        <span class="${r.ok ? 'ok' : 'bad'}">${r.ok ? '✓' : '✗'}</span>
        <b>${esc(r.new || 'unnamed')}</b> <span class="count">${tt('factions.from_file_s',{source:esc(r.source),n:(r.files || []).filter(x => x.written).length,asset_files:r.asset_files ? tt('factions.art_file_s',{asset_files:r.asset_files}) : '',art_gaps:(r.art_gaps || []).length ? tt('factions.art_place_s_empty',{art_gaps_n:r.art_gaps.length}) : ''})}</span>
      </summary>${facClonePlanBody(r)}</details>`).join('')}
  </div>`;
}

function facClonePlanBody(p){
  if(!p) return `<div class="count fcintro">${tt('factions.name_the_new_faction_to_see')}</div>`;
  if((p.errors || []).length)
    return `<div class="w-warn fcmsg">${p.errors.map(esc).join('<br>')}</div>`;
  const files = p.files || [];
  const brought = p.bring ? `
    ${(p.laid || []).map(x => `<div class="fcrow"><span class="fcc">✓</span><span class="fcn">${esc(x)}</span></div>`).join('')}
    ${(p.units || []).length ? `<div class="fcrow"><span class="fcc">+${p.units.length}</span><span class="fcn">${tt('factions.bring_units_row',{n:p.units.length})}
      <span class="fcf">${esc(p.units.join(', '))}</span></span></div>` : ''}
    ${(p.shared || []).length ? `<div class="fcrow"><span class="fcc">=${p.shared.length}</span><span class="fcn">${tt('factions.bring_shared_row',{n:p.shared.length})}
      <span class="fcf">${esc(p.shared.join(', '))}</span></span></div>` : ''}` : '';
  return `<div class="fcplan">${brought}
    <div class="k">${tt('factions.what_would_be_written_file_s',{n:files.filter(x => x.written).length,x:p.asset_files ? tt('factions.art_file_s_mb',{asset_files:p.asset_files,asset_bytes:(p.asset_bytes / 1048576).toFixed(1)}) : '',art_gaps:(p.art_gaps || []).length
          ? tt('factions.art_place_s_empty',{art_gaps_n:p.art_gaps.length}) : ''})}</div>
    ${files.map(x => `<div class="fcrow${x.written ? '' : ' off'}">
      <span class="fcc">${x.written ? '+' + x.count : '-'}</span>
      <span class="fcn">${esc(x.label)}
        <span class="fcf">${esc(x.rel)}</span></span>
      <span class="fcw count">${esc(x.written ? (x.note || '') : (x.skipped || ''))}</span>
    </div>`).join('')}
    ${(p.review || []).length ? `<div class="fcrow fcrev">
      <span class="fcc">-</span>
      ${tt('factions.left_for_you_to_decide_the',{x:p.review.map(r => esc(r.rel) + ' (' + r.hits + ')').join(', ')})}</div>` : ''}
    ${(p.art_gaps || []).map(g => `<div class="fcrow fcgap" data-why="${esc(g.reason)}">
      <span class="fcc">0</span>
      <span class="fcn">${esc(g.label)}
        <span class="fcf">${esc(g.rel)}</span></span>
      <span class="fcw count">${esc(g.what)}${
        g.note ? `<span class="fcgw">${esc(g.note)}</span>` : ''}</span>
    </div>`).join('')}
    ${(p.warnings || []).map(w => `<div class="w-warn fcmsg">${esc(w)}</div>`).join('')}
    ${(p.notes || []).map(n => `<div class="fcmsg count">${esc(n)}</div>`).join('')}
  </div>`;
}

function facCloneClose(){ if(state.fac) state.fac.clone = null; closeModal(); }

function facCloneSet(key, value, i){
  const c = state.fac.clone;
  if(!c) return;
  // the slot is typed as it will be written: one lower-case word
  if(key === 'name') value = String(value).toLowerCase().replace(/[^a-z0-9_]+/g, '_');
  if(key === 'name' || key === 'label') c.rows[i || 0][key] = value;
  else c[key] = value;
  facCloneRender();
  facCloneSoon(['art', 'rename', 'source', 'units', 'frameUnits'].includes(key) ? 0 : 280);
}

async function facClonePreview(){
  const c = state.fac && state.fac.clone;
  if(!c) return;
  if(!c.rows.some(r => r.name) || (c.from && !c.faction)){ c.plan = null; c.batch = null; c.err = ''; facClonePaint(); return; }
  c.busy = true; c.err = '';
  const note = document.getElementById('fcNote');
  if(note) note.textContent = tt('common.working_out_what_would_change');
  let r;
  try{ r = await api.post('/api/factions/clone_plan', facCloneBody()); }
  catch(e){ r = {error: String((e && e.message) || e)}; }
  finally{ c.busy = false; }
  if(!state.fac || state.fac.clone !== c) return;   // the dialog moved on
  c.plan = r.plan || null;
  c.batch = r.batch || null;
  // an error the plan already carries is drawn in place; anything else is ours
  const drawn = (r.plan && (r.plan.errors || []).length) || (r.batch && (r.batch.errors || []).length);
  c.err = (r.error && !drawn) ? r.error : '';
  facClonePaint();
}

function facCloneBody(){
  const c = state.fac.clone;
  const titles = r => Object.fromEntries(Object.entries(r.titles).filter(([, v]) => v && v.trim()));
  if(c.from){
    const r = c.rows[0];
    return {mod: state.src, from_mod: c.from, faction: c.faction, source: c.source,
            new: r.name, label: r.label, titles: titles(r), art: !!c.art,
            units: !!c.units, frame_units: !!c.frameUnits, start_region: c.start};
  }
  if(c.rows.length > 1)
    return {mod: state.src, source: c.source, art: !!c.art, rename: !!c.rename,
            rows: c.rows.map(r => ({new: r.name, label: r.label, titles: titles(r)}))};
  const r = c.rows[0];
  return {mod: state.src, source: c.source, new: r.name, label: r.label,
          titles: titles(r), art: !!c.art, rename: !!c.rename, start_region: c.start};
}

async function facCloneApply(){
  const f = state.fac, c = f.clone;
  if(!c || c.busy || !facCloneReady()) return;
  if(c.rows.length > 1) return facCloneApplyMany();
  if(c.from) return facBringApply();
  const p = c.plan, name = c.rows[0].name;
  const files = (p.files || []).filter(x => x.written);
  if(!confirm(tt('factions.confirm_add_one',{name,source:c.source,
    files:files.map(x => `  ${x.rel}  +${x.count}`).join('\n'),
    art:p.asset_files ? tt('factions.art_file_s_copied_and_renamed',{asset_files:p.asset_files}) : '',
    // the review files live in `review`, not in the note, so this dialog names
    // them itself - it has no row to draw them in the way the plan pane does
    review:(p.review || []).length ? tt('factions.confirm_review',
      {mentions:p.review.map(r => tt('factions.mention_s',{rel:r.rel,hits:r.hits})).join('\n')}) : '',
    // 42: the art the clone will NOT get, said here rather than found in the
    // game. A donor with nothing in a folder cannot fill it, so this is the
    // last point at which picking a different donor is still a choice.
    gaps:(p.art_gaps || []).length
      ? tt('factions.confirm_art_gaps',{art_gaps_n:p.art_gaps.length,
          gaps:p.art_gaps.map(g => `  ${g.label}  (${g.rel})\n    ${g.what}`).join('\n')})
      : '',
    notes:(p.notes || []).join('\n\n')}))) return;
  c.busy = true;
  facCloneRender();
  let res;
  try{ res = await api.post('/api/factions/clone_apply', facCloneBody()); }
  finally{ c.busy = false; }
  if(res.error){ c.err = res.error; facCloneRender(); toast('✗ ' + res.error, 6000); return; }
  activity(tt('factions.added_faction'), tt('factions.cloned_from_in',{name,source:c.source,src:state.src}));
  const keep = name;
  f.clone = null;
  closeModal();
  toast(tt('factions.added_one_toast',{keep,files_n:res.files.length,asset_files:res.asset_files}), 5000);
  facCloneStartSaid(res, keep, 5200);
  if(typeof fauStale === 'function') fauStale();
  // 21: the audit offers this dialog from the campaign map's faction screen too,
  // and there `main` is the map - only the mode may redraw the page (17f's rule)
  if(state.mode === 'factions'){ await loadFactions(); facOpen(keep); return; }
  try{ await facFetch(f.mod); }catch(e){}
  if(state.mode === 'campmap' && typeof cjPickFaction === 'function') cjPickFaction(keep);
}

async function facCloneApplyMany(){
  const f = state.fac, c = f.clone, b = c.batch;
  const names = c.rows.map(r => r.name);
  if(!confirm(tt('factions.confirm_add_many',{names_n:names.length,source:c.source,
    names:names.join('\n  '),n:(b.files || []).length,
    art:b.asset_files ? tt('factions.and_art_file_s_copied_and',{asset_files:b.asset_files}) : ''}))) return;
  c.busy = true;
  facCloneRender();
  let res;
  try{ res = await api.post('/api/factions/clone_apply', facCloneBody()); }
  finally{ c.busy = false; }
  if(res.error){ c.err = res.error; facCloneRender(); toast('✗ ' + res.error, 6000); return; }
  activity(tt('factions.added_factions'), tt('factions.cloned_from_in_2',{names:names.join(', '),source:c.source,src:state.src}));
  f.clone = null;
  closeModal();
  toast(tt('factions.added_many_toast',{names_n:names.length,files_n:res.files.length,asset_files:res.asset_files}), 6000);
  if(typeof fauStale === 'function') fauStale();
  if(state.mode === 'factions'){ await loadFactions(); facOpen(names[0]); return; }
  try{ await facFetch(f.mod); }catch(e){}
}

/* 96f: a whole faction from another mod (factionbring.py). The dialog is the
   clone's: the faction picked there is made on a faction of this mod, and its
   own record, texts, names, map figures, art and units are laid over it. */
async function facBringFrom(mod){
  const c = state.fac && state.fac.clone;
  if(!c) return;
  c.from = mod; c.bring = null; c.faction = ''; c.plan = null; c.err = '';
  if(c.rows.length > 1) c.rows = c.rows.slice(0, 1);
  facCloneRender();
  if(!mod) return facCloneSoon(0);
  let r;
  try{ r = await api.get(`/api/factions/bring_list?mod=${enc(state.src)}&from=${enc(mod)}`); }
  catch(e){ r = {error: String((e && e.message) || e)}; }
  if(!state.fac || state.fac.clone !== c || c.from !== mod) return;
  c.bring = r.factions || [];
  c.err = r.error || '';
  facCloneRender();
}

function facBringPick(slot){
  const c = state.fac && state.fac.clone;
  if(!c) return;
  const row = (c.bring || []).find(r => r.slot === slot);
  c.faction = slot;
  if(row){
    const here = new Set((state.fac.factions || []).map(x => fcSlotOf(x.name)));
    const r0 = c.rows[0];
    if(!r0.name) r0.name = here.has(slot) ? slot + '_2' : slot;
    if(!r0.label && row.label !== slot) r0.label = row.label;
    if(row.frame) c.source = row.frame;
  }
  facCloneRender();
  facCloneSoon(0);
}

async function facBringApply(){
  const f = state.fac, c = f.clone, p = c.plan, name = c.rows[0].name;
  if(!confirm(tt('factions.bring_confirm',{name, faction:c.faction, mod:c.from, frame:c.source,
    files:(p.files || []).filter(x => x.written).length, units:(p.units || []).length,
    notes:(p.notes || []).join('\n\n')}))) return;
  c.busy = true;
  facCloneRender();
  toast(tt('factions.bring_working',{n:(p.units || []).length}), 4000);
  let res;
  try{ res = await api.post('/api/factions/clone_apply', facCloneBody()); }
  finally{ c.busy = false; }
  if(res.error){ c.err = res.error; facCloneRender(); toast('✗ ' + res.error, 6000); return; }
  const failed = res.units_failed || [];
  activity(tt('factions.added_faction'), tt('factions.bring_activity',{name, faction:c.faction, mod:c.from,
    units:(res.units || []).length}));
  f.clone = null;
  closeModal();
  toast(tt('factions.bring_toast',{name, units:(res.units || []).length, shared:(res.shared || []).length}), 6000);
  // a unit that did not come is its own message, long enough to read the reasons
  if(failed.length) setTimeout(() => toast(tt('factions.bring_failed',{n:failed.length,
    list:failed.map(x => `${x.unit}: ${x.error}`).join('; ')}), 12000), 6200);
  facCloneStartSaid(res, name, failed.length ? 18400 : 6200);
  if(typeof fauStale === 'function') fauStale();
  if(state.mode === 'factions'){ await loadFactions(); facOpen(name); }
  else{ try{ await facFetch(f.mod); }catch(e){} }
  // the campaign may have armies for it already, written from another faction's units
  oaOpen(name, f.mod, '', true);
}
