/* stratedit.js - Campaign Map: the settlement a province starts with

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* =====================================================================
   THE SETTLEMENT PANEL - Phase 16h.

   Every name here starts `cs`, and the only two `cs` names anywhere else in
   the tree are `cssq` and `csv`, neither of which is a `csXxx` - checked, the
   way 16e checked `cp`, 16f checked `cchk` and 16g checked `cq`.

   PYTHON OWNS THE RULES, INCLUDING THE ONES THAT LOOK EASY. Whether a
   `merchant_vault` may stand in a castle, whether `level town` is high enough
   for a `hall_2`, which faction's capital moves when this province changes
   hands: every one of those is decided in stratedit.py and arrives here as a
   sentence. There is no second copy of the ladder on this side deciding
   anything, and the numbers shown beside a building row - its pin, its
   settlement_min - are the server's own data being displayed rather than a
   rule being applied.

   SO THE FORM ASKS. The panel posts /api/map/settlement_plan while somebody is
   still typing, on a 450 ms debounce, and shows what comes back. That is a
   whole plan - the file spliced, re-read and checked - for the price of a
   fifth of a second on the largest campaign installed, and it means the
   findings under the form are the findings the save would produce rather than
   a browser's guess at them.

   THE BUILDING LIST IS THE FILE'S ORDER. What the rows read top to bottom is
   what the block writes top to bottom, so dragging a row and saving reorders
   the block. Rows that keep their level are not rewritten at all, which is
   what lets the five buildings you did not touch keep their comments.
   ===================================================================== */

//: How long after the last keystroke the panel asks the server what it thinks.
//: A plan is a file read, a splice and two parses; 450 ms is long enough that
//: typing a four-digit population asks once rather than four times.
const CS_DEBOUNCE = 450;

/* ---------- state ----------

   Beside `state.cmap` rather than inside it, like the paint tool, the
   validator and the query panel: `loadCampmap` rebuilds that object whenever
   the mod changes, and which settlement somebody has open is not a fact about
   the map. */
function csNew(mod, region){
  return {mod, region, open: true, loading: false, err: '', d: null,
          w: null, blds: [], owner: '', place: '', busy: false,
          preview: null, timer: 0, multi: null, touched: new Set()};
}

//: Called from the map's own pick, so opening a province opens its settlement.
//: A province nobody starts holding has no block to edit and says so.
async function csOpen(region, refresh){
  const c = state.cmap;
  if(!c) return;
  const was = state.cset;
  if(!region){ state.cset = null; csPaint(); return; }
  if(!refresh && was && was.mod === c.mod && was.region === region && was.d){
    csMultiLoad(was);
    return;
  }
  const k = state.cset = csNew(c.mod, region);
  k.open = was ? was.open : true;
  k.loading = true;
  csPaint();
  let d;
  try{ d = await api.get(`/api/map/settlement?mod=${enc(c.mod)}`
    + `&region=${enc(region)}${cmapCampQ()}`); }
  catch(e){ d = {error: errText(e)}; }
  if(state.cset !== k) return;
  k.loading = false;
  if(d.error){ k.err = d.error; csPaint(); return; }
  csAdopt(k, d);
  csPaint();
  csMultiLoad(k);
}

async function csMultiLoad(k){
  const c = state.cmap;
  const regions = c && c.multi ? [...c.multi].map(key => c.byKey.get(key))
    .filter(Boolean).map(r => r.name).filter(Boolean) : [];
  if(regions.length < 2){ k.multi = null; return; }
  let rows;
  try{ rows = await Promise.all(regions.map(region => api.get(`/api/map/settlement?mod=${enc(k.mod)}`
    + `&region=${enc(region)}${cmapCampQ()}`).then(d => ({region, d}), () => ({region, d: null})))); }
  catch(e){ return; }
  if(state.cset !== k) return;
  k.multi = {regions: rows.filter(row => row.d && !row.d.error).map(row => row.region)};
  csPaint();
}

//: The working copy every box edits and every save is built from, and the
//: values beside it are what came off disk - so "has anything changed" is a
//: comparison rather than a flag somebody has to remember to set.
function csAdopt(k, d){
  k.d = d;
  k.w = {settlement_type: d.settlement_type, level: d.level,
         population: d.population == null ? '' : String(d.population),
         year_founded: d.year_founded == null ? '' : String(d.year_founded),
         plan_set: d.plan_set, faction_creator: d.faction_creator};
  k.blds = (d.buildings || []).map(b => ({line: b.line, level: b.level}));
  k.owner = d.owner;
  k.place = '';
  k.preview = null;
  k.touched.clear();
}

function csToggle(){
  const k = state.cset;
  if(!k) return;
  k.open = !k.open;
  csPaint();
}

/* ---------- editing ---------- */

function csSet(slot, value){
  const k = state.cset;
  if(!k || !k.w) return;
  k.w[slot] = value;
  k.touched.add(slot);
  // The tier beside Kind/Level changes with those controls. Text inputs do not:
  // rebuilding their parent on every keypress removes the input and its focus.
  csPlanSoon();
  if(slot === 'settlement_type' || slot === 'level') csPaint();
}

function csBld(i, slot, value){
  const k = state.cset;
  if(!k || !k.blds[i]) return;
  k.blds[i][slot] = value;
  k.touched.add('buildings');
  if(slot === 'line'){
    // a line without one of its own levels is not a building the engine can
    // find, so picking a line picks its first level with it
    const line = (k.d.vocab.lines || []).find(L => L.name === value);
    k.blds[i].level = line && line.levels.length ? line.levels[0].level : '';
  }
  csPlanSoon();
  csPaint();
}

function csBldDrop(i){
  const k = state.cset;
  if(!k) return;
  k.blds.splice(i, 1);
  k.touched.add('buildings');
  csPlanSoon();
  csPaint();
}

function csBldMove(i, by){
  const k = state.cset;
  const j = i + by;
  if(!k || j < 0 || j >= k.blds.length) return;
  const row = k.blds[i];
  k.blds[i] = k.blds[j];
  k.blds[j] = row;
  k.touched.add('buildings');
  csPlanSoon();
  csPaint();
}

function csBldAdd(name){
  const k = state.cset;
  if(!k || !name) return;
  const line = (k.d.vocab.lines || []).find(L => L.name === name);
  k.blds.push({line: name,
               level: line && line.levels.length ? line.levels[0].level : ''});
  k.touched.add('buildings');
  csPlanSoon();
  csPaint();
}

function csOwner(value){
  const k = state.cset;
  if(!k) return;
  k.owner = value;
  k.touched.add('owner');
  // a province given to somebody else has to land somewhere in their block,
  // and the file's own habit is at the end
  if(value !== k.d.owner && !k.place) k.place = 'last';
  if(value === k.d.owner && k.place === 'last') k.place = '';
  csPlanSoon();
  csPaint();
}

function csPlace(value){
  const k = state.cset;
  if(!k) return;
  k.place = value;
  k.touched.add('owner');
  csPlanSoon();
  csPaint();
}

/* ---------- what the server makes of it ---------- */

//: Everything the save would post, so the preview and the save cannot disagree
//: about what is being asked for.
function csBody(){
  const k = state.cset;
  const bulk = k.multi && k.multi.regions.length > 1;
  const edits = {};
  for(const slot of ['settlement_type', 'level', 'population', 'year_founded', 'plan_set', 'faction_creator'])
    if(!bulk || k.touched.has(slot))
      edits[slot] = slot === 'population' || slot === 'year_founded'
        ? String(k.w[slot]).trim() : (k.w[slot] || '').trim();
  const body = {mod: k.mod, region: k.region, campaign: k.d.campaign, edits};
  if(!bulk || k.touched.has('buildings')) body.buildings = k.blds.map(b => ({line: b.line, level: b.level}));
  if((!bulk || k.touched.has('owner')) && k.owner && k.owner !== k.d.owner) body.owner = k.owner;
  if((!bulk || k.touched.has('owner')) && k.place) body.place = k.place;
  return body;
}

function csPlanSoon(){
  const k = state.cset;
  if(!k || !k.d) return;
  clearTimeout(k.timer);
  k.timer = setTimeout(() => csPlanNow(k), CS_DEBOUNCE);
}

async function csPlanNow(k){
  if(state.cset !== k || !k.d) return;
  let res;
  try{ res = await api.post('/api/map/settlement_plan', csBody()); }
  catch(e){ res = {plan: {errors: [errText(e)], findings: [], changes: []}}; }
  if(state.cset !== k) return;
  k.preview = res.plan || null;
  csFindingsPaint();
}

async function csSave(){
  const k = state.cset;
  if(!k || !k.d || k.busy) return;
  clearTimeout(k.timer);
  k.busy = true;
  const regions = k.multi && k.multi.regions.length > 1 ? k.multi.regions : [k.region];
  const bodies = regions.map(region => Object.assign({}, csBody(), {region}));
  let plans;
  try{ plans = await Promise.all(bodies.map(body => api.post('/api/map/settlement_plan', body))); }
  catch(e){ plans = [{error: errText(e)}]; }
  finally{ k.busy = false; }
  const failedPlan = plans.find(plan => plan.error && plan.error !== 'nothing to change');
  if(failedPlan){ toast('✗ ' + failedPlan.error, 8000); k.preview = failedPlan.plan || null;
    csPaint(); return; }
  const ready = plans.filter(plan => !plan.error);
  if(!ready.length){ toast(tt('common.no_visible_change')); return; }
  const p = ready[0].plan || {};
  k.preview = p;
  csPaint();
  const lines = (p.changes || []).slice(0, 14);
  const notes = (p.capitals || []).concat((p.warnings || []).slice(0, 4))
    .map(x => '⚠ ' + x);
  const changes = `${lines.join('\n') || tt('common.no_visible_change')}${
    (p.changes || []).length > 14 ? tt('stratedit.and_more',{changes:p.changes.length - 14}) : ''}${
    notes.length ? '\n\n' + notes.join('\n') : ''}`;
  if(!confirm(tt('stratedit.confirm_write_settlement',{region:k.region,changes}))) return;
  k.busy = true;
  let results, res;
  try{ results = [];
    for(let i = 0; i < bodies.length; i++) if(!plans[i].error)
      results.push(await api.post('/api/map/settlement_apply', bodies[i]));
  }
  catch(e){ res = {error: errText(e)}; }
  finally{ k.busy = false; }
  const failedApply = results && results.find(res => res.error);
  if(!results || failedApply){ toast('✗ ' + (failedApply || res).error, 8000); return; }
  toast(tt('common.saved_log_can_undo_it'));
  activity('settlement', `${k.mod} ${k.region} saved`);
  // The map canvas, layer choices and open tabs do not depend on this one
  // settlement block. Re-read that block only; loading the whole map destroys
  // the workspace the user is still using.
  await csOpen(k.region, true);
}

function csRevert(){
  const k = state.cset;
  if(!k || !k.d) return;
  csAdopt(k, k.d);
  csPaint();
}

/* ---------- drawing ---------- */

function csPaint(){
  const el = document.getElementById('cmSettle');
  if(!el) return;
  el.innerHTML = csHtml();
}

function csHtml(){
  const k = state.cset;
  if(!k) return '';
  const d = k.d;
  const head = `<div class="cpbar">
    <button class="cptog${k.open ? ' on' : ''}" onclick="csToggle()"
      title="${ttA('stratedit.the_settlement_this_province_starts_with')}"
      >${tt('stratedit.settlement',{open:k.open ? ' ✓' : ''})}</button>
    ${d ? `<span class="count">${esc(d.owner_label || d.owner || 'nobody')}${
      d.is_capital ? tt('stratedit.capital') : ''}</span>` : ''}
    ${k.busy ? `<span class="count">${tt('common.working_2')}</span>` : ''}
  </div>`;
  if(!k.open) return head;
  if(k.loading) return head + `<div class="cspanel count">${tt('stratedit.reading',{region:esc(k.region)})}</div>`;
  if(k.err) return head + `<div class="cspanel w-warn">${esc(k.err)}</div>`;
  if(!d) return head;
  if(d.missing) return head + `<div class="cspanel">
    <div class="count">${esc(d.message)}</div>
    <div class="csown">
      <select id="csNewOwner">${(d.factions || []).map(f => `<option value="${esc(f.name)}">${tt('stratedit.held',{x:esc(f.label || f.name),settlements:f.settlements})}</option>`).join('')}</select>
      <button class="primary" onclick="csCreate()">${tt('stratedit.create_a_village_here')}</button>
    </div>${csTownsHtml()}${csAllHtml()}</div>`;
  return head + `<div class="cspanel">
    <div class="cshead">
      <b>${esc(d.shown_settlement || d.settlement || d.region)}</b>
      <span class="count">${tt('stratedit.lines',{file:esc(d.file),lines:d.lines[0],lines2:d.lines[1]})}</span>
    </div>
    ${csFormHtml()}
    ${csBuildingsHtml()}
    ${csOwnerHtml()}
    ${csGarrisonHtml()}
    <div id="csFindings">${csFindingsHtml()}</div>
    <div class="csbtns">
      <button class="primary" onclick="csSave()">${tt('stratedit.save_settlement')}</button>
      <button onclick="csRevert()">${tt('common.revert')}</button>
      <button onclick="csDelete()" title="${ttA('stratedit.take_this_settlement_out_of_descr')}">${tt('stratedit.delete')}</button>
    </div>
    ${csCopyHtml()}
    ${csTownsHtml()}
    ${csAllHtml()}
  </div>`;
}

/* ---------- B2 (Phase 61): delete, create, and copy into another mod ----------
   Three more writes over the same file, each a whole plan from the server with
   the read-back guard the create already had: exactly one settlement fewer or
   more, and every other block the text it was. */

async function csAction(body, verb, what){
  const k = state.cset;
  k.busy = true; csPaint();
  let plan;
  try{ plan = await api.post('/api/map/settlement_plan', body); }
  catch(e){ plan = {error: errText(e)}; }
  finally{ k.busy = false; }
  if(plan.error){ toast('✗ ' + plan.error, 9000); csPaint(); return false; }
  const p = plan.plan || {};
  const notes = (p.capitals || []).concat(p.warnings || []).map(x => '⚠ ' + x);
  const changes = `${(p.changes || []).join('\n')}${notes.length ? '\n\n' + notes.join('\n') : ''}`;
  if(!confirm(tt('stratedit.confirm_verb',{verb,changes}))){ csPaint(); return false; }
  k.busy = true; csPaint();
  let res;
  try{ res = await api.post('/api/map/settlement_apply', body); }
  catch(e){ res = {error: errText(e)}; }
  finally{ k.busy = false; }
  if(res.error){ toast('✗ ' + res.error, 9000); csPaint(); return false; }
  toast(tt('stratedit.log_can_undo_it',{what}), 5000);
  activity('settlement', `${body.to_mod || k.mod} ${k.region}: ${what}`);
  return true;
}

async function csReload(){
  const at = state.cmap && state.cmap.pick;
  state.cset = null;
  await loadCampmap();
  if(at && state.cmap) cmapPick(at);
}

async function csDelete(){
  const k = state.cset;
  if(!k || !k.d || k.busy) return;
  if(await csAction({mod: k.mod, region: k.region, campaign: k.d.campaign, action: 'delete'},
                    tt('stratedit.delete_the_settlement_in',{region:k.region}), tt('stratedit.s_settlement_deleted',{region:k.region})))
    await csReload();
}

async function csCreate(){
  const k = state.cset;
  if(!k || !k.d || k.busy) return;
  const owner = (document.getElementById('csNewOwner') || {}).value || '';
  if(await csAction({mod: k.mod, region: k.region, campaign: k.d.campaign, action: 'create', owner},
                    tt('stratedit.give_a_village_held_by',{region:k.region,owner}), tt('stratedit.a_village_in',{region:k.region})))
    await csReload();
}

/* Into another installed mod's campaign, under the same province name - a
   submod on the same map is what this is for. The other mod's own buildings
   decide what comes across; the rest is named and left out. */
function csCopyHtml(){
  const k = state.cset;
  const others = (state.mods || []).map(m => m.name).filter(n => n !== k.mod);
  if(!others.length) return '';
  return `<details class="cscopy"><summary class="count">${tt('stratedit.copy_to_another_mod')}</summary>
    <div class="csown">
      <select id="csCopyTo">${others.map(n => `<option>${esc(n)}</option>`).join('')}</select>
      <button onclick="csCopy()">${tt('stratedit.copy_there',{region:esc(k.region)})}</button>
      <div class="count">${tt('stratedit.the_same_province_in_that_mods')}</div>
    </div></details>`;
}

async function csCopy(){
  const k = state.cset;
  if(!k || !k.d || k.busy) return;
  const to = (document.getElementById('csCopyTo') || {}).value || '';
  const body = {mod: k.mod, region: k.region, campaign: k.d.campaign, action: 'copy', to_mod: to};
  let probe;
  try{ probe = await api.post('/api/map/settlement_plan', body); }
  catch(e){ probe = {error: errText(e)}; }
  if(probe.error && /name the faction/.test(probe.error)){
    const owner = (prompt(tt('stratedit.holds_nothing_in_which_of_its',{to,region:k.region})) || '').trim();
    if(!owner) return;
    body.owner = owner;
  }
  await csAction(body, tt('stratedit.copy_into',{region:k.region,to}), tt('stratedit.copied_into',{region:k.region,to}));
}

function csFormHtml(){
  const k = state.cset, d = k.d, w = k.w, v = d.vocab;
  const tier = w.settlement_type === 'castle'
    ? (v.castle_tier || {})[w.level] || '' : '';
  const list = (slot, values) => `<datalist id="csl-${slot}">${
    (values || []).map(x => `<option value="${esc(x)}">`).join('')}</datalist>`;
  return `<div class="cmform">
    <div class="csrow2">
      <div class="cmfield"><label>${tt('stratedit.kind')}</label>
        <select onchange="csSet('settlement_type', this.value)">
          ${(v.types || []).map(t => `<option value="${esc(t)}"${
            t === w.settlement_type ? ' selected' : ''}>${esc(t)}</option>`).join('')}
        </select></div>
      <div class="cmfield"><label>${tt('stratedit.level')}</label>
        <select onchange="csSet('level', this.value)">
          ${(v.ladder || []).map(l => `<option value="${esc(l)}"${
            l === w.level ? ' selected' : ''}>${esc(l)}</option>`).join('')}
          ${(v.ladder || []).includes(w.level) ? ''
            : `<option value="${esc(w.level)}" selected>${esc(w.level)}</option>`}
        </select>
        ${tier ? `<div class="count">${tt('stratedit.a_castle_at_this_level_is')}
          <b>${esc(tier)}</b></div>` : ''}</div>
    </div>
    <div class="csrow2">
      <div class="cmfield"><label>${tt('stratedit.population')}</label>
        <input type="number" value="${esc(w.population)}" min="0"
          oninput="csSet('population', this.value)"></div>
      <div class="cmfield"><label>${tt('stratedit.year_founded')}</label>
        <input type="number" value="${esc(w.year_founded)}"
          oninput="csSet('year_founded', this.value)"></div>
    </div>
    <div class="csrow2">
      <div class="cmfield"><label>${tt('stratedit.plan_set')}</label>
        <input list="csl-plan" value="${esc(w.plan_set)}"
          oninput="csSet('plan_set', this.value)">
        ${list('plan', v.plan_sets)}
        <div class="count">${tt('stratedit.the_street_plan_the_battle_map',{plan_sets:(v.plan_sets || []).length > 1
          ? tt('stratedit.this_campaign_uses',{n:(v.plan_sets || []).length})
          : tt('stratedit.this_campaign_uses_one')})}</div></div>
      <div class="cmfield"><label>${tt('stratedit.faction_creator')}</label>
        <input list="csl-creator" value="${esc(w.faction_creator)}"
          oninput="csSet('faction_creator', this.value)">
        ${list('creator', v.factions)}
        <div class="count">${tt('stratedit.whose_architecture_it_is_built_in')}</div></div>
    </div>
  </div>`;
}

/* One row per building, in the order the block writes them.

   The line and the level are two boxes rather than one, because that is what
   the file writes - `type <line> <level>` - and because picking a line is what
   narrows the levels worth offering. What each level's own EDB block says is
   printed beside it as text; whether that is a problem is the server's to say,
   and it says so in the findings below. */
function csBuildingsHtml(){
  const k = state.cset, v = k.d.vocab;
  const lines = v.lines || [];
  const rows = k.blds.map((b, i) => {
    const L = lines.find(x => x.name === b.line);
    const levels = (L && L.levels) || [{level: b.level, declared: false}];
    const info = levels.find(x => x.level === b.level);
    const note = !info ? ''
      : !info.declared ? tt('stratedit.not_in_an_edb_on_disk')
      : [info.pin ? info.pin + ' only' : '',
         info.min ? 'from ' + info.min : '',
         info.max ? 'to ' + info.max : ''].filter(Boolean).join(' · ');
    return `<div class="csbld">
      <select onchange="csBld(${i}, 'line', this.value)">
        ${lines.map(x => `<option value="${esc(x.name)}"${
          x.name === b.line ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}
        ${L ? '' : `<option value="${esc(b.line)}" selected>${esc(b.line)}</option>`}
      </select>
      <select onchange="csBld(${i}, 'level', this.value)">
        ${levels.map(x => `<option value="${esc(x.level)}"${
          x.level === b.level ? ' selected' : ''}>${esc(x.level)}</option>`).join('')}
        ${info ? '' : `<option value="${esc(b.level)}" selected>${esc(b.level)}</option>`}
      </select>
      <button onclick="csBldMove(${i}, -1)" title="${ttA('stratedit.move_up')}">↑</button>
      <button onclick="csBldMove(${i}, 1)" title="${ttA('stratedit.move_down')}">↓</button>
      <button onclick="csBldDrop(${i})" title="${ttA('stratedit.take_this_building_out')}">✕</button>
      ${note ? `<span class="count csnote">${esc(note)}</span>` : ''}
    </div>`;
  }).join('');
  return `<div class="k">${tt('common.buildings')}
      <span class="count">${k.blds.length}${v.have_edb ? ''
        : tt('stratedit.no_export_edb_lines')}</span></div>
    <div class="csblds">${rows || `<div class="count">${tt('common.none_3')}</div>`}</div>
    <div class="csadd">
      <select onchange="csBldAdd(this.value); this.value=''">
        <option value="">${tt('stratedit.add_a_building')}</option>
        ${lines.map(x => `<option value="${esc(x.name)}">${esc(x.name)}</option>`)
          .join('')}
      </select>
      <button id="csTypical" onclick="csTypical()" title="${ttA('stratedit.typical_title')}">${tt('stratedit.typical')}</button>
    </div>`;
}

/* 139: the buildings most of the campaign's towns of this kind and size start
   with, onto the list: what is missing comes in, a lower level goes up, and
   nothing is taken away. Saved like any other change of the list. */
async function csTypical(){
  const k = state.cset;
  if(!k || !k.d) return;
  let r;
  try{ r = await api.post('/api/map/settlement_typical', {mod: k.mod, campaign: k.d.campaign, region: k.region,
    kind: k.w.settlement_type, level: k.w.level, owner: k.owner || k.d.owner}); }
  catch(e){ r = {error: errText(e)}; }
  if(state.cset !== k) return;
  if(r.error){ toast('✗ ' + r.error, 8000); return; }
  if(!r.buildings.length){ toast(ttN('stratedit.typical_none', r.of), 7000); return; }
  let added = 0, raised = 0;
  for(const t of r.buildings){
    const have = k.blds.find(b => b.line === t.line), order = r.order[t.line] || [];
    if(!have){ k.blds.push({line: t.line, level: t.level}); added++; }
    else if(order.indexOf(have.level) >= 0 && order.indexOf(have.level) < order.indexOf(t.level)){ have.level = t.level; raised++; }
  }
  if(added || raised){ k.touched.add('buildings'); csPlanSoon(); csPaint(); }
  toast(tt('stratedit.typical_done', {added, raised, of: r.of}), 7000);
}

/* ---------- 96d: the garrison ----------

   descr_strat.txt has no garrison inside a settlement block: what defends a
   town is the army of whoever stands on its tile. So this section lists every
   character on the settlement's tile with their army, read off the markers
   layer's own index (the same list the map draws), and every change goes
   through the character editor, which already adds, drops, orders and
   upgrades regiments with the server's checks: one editor for an army,
   reached from here. Adding a garrison starts a new general on this tile in
   the owner's list, with an empty army to fill. */

//: The characters standing in this settlement, or null before the markers
//: layer has been read.
function csGarrison(){
  const k = state.cset, c = state.cmap, m = state.cmk;
  if(!k || !k.d || !c || !m || !m.d || !m.byTile) return null;
  const r = c.man.regions.find(x => x.name === k.region);
  if(!r || !r.settlement) return [];
  const g = m.byTile.get(r.settlement.join(','));
  return g ? g.items.filter(it => it.kind === 'character') : [];
}

function csGarrisonHtml(){
  const k = state.cset;
  const list = csGarrison();
  if(list === null){
    return `<div class="k">${tt('stratedit.garrison')}</div>
      <div class="csadd"><button onclick="csGarrisonRead()">${tt('stratedit.read_the_armies_in_this_settlement')}</button></div>`;
  }
  const rows = list.map((it, i) => {
    const units = (it.roster || []).map(u => esc(u.unit)
      + (u.exp ? ` <span class="count">+${u.exp}</span>` : '')).join(', ');
    return `<div class="csbld">
      <b>${esc(it.name || it.type)}</b>
      <span class="count">${tt('stratedit.units',{type:esc(it.type),faction:esc(it.faction),n:(it.roster || []).length})}</span>
      <button onclick="csGarrisonEdit(${i})" title="${ttA('stratedit.open_this_army_in_the_character')}">${tt('stratedit.edit_units')}</button>
      <button onclick="csGarrisonRemove(${i})" title="${ttA('stratedit.take_this_character_and_the_army')}">${tt('stratedit.remove')}</button>
      ${units ? `<span class="count csnote">${units}</span>` : ''}
    </div>`;
  }).join('');
  return `<div class="k">${tt('stratedit.garrison_2',{list:list.length ? tt('stratedit.in_this_settlement',{list_n:list.length}) : tt('stratedit.nobody_stands_here')})}</div>
    <div class="csblds">${rows}</div>
    <div class="csadd"><button onclick="csGarrisonAdd()"
      title="${ttA('stratedit.a_new_general_on_this_settlements',{owner:esc(k.d.owner || '')})}"
      >${tt('stratedit.add_a_garrison')}</button></div>`;
}

async function csGarrisonRead(){
  if(!state.cmk && typeof cmkOpen === 'function') cmkOpen();
  if(state.cmk && !state.cmk.d) await cmkLoad();
  csPaint();
}

//: The character editor, open on one of this settlement's people, at their army.
async function csGarrisonOpen(it){
  cmapSub('place', 'chars');
  await cxOpen(it.faction);
  const x = state.cx;
  if(!x || !x.d) return false;
  const i = x.d.characters.findIndex(ch => ch.name === it.name);
  if(i < 0){ toast(tt('stratedit.is_not_in_s_list_any',{name:it.name,faction:it.faction}), 5000); return false; }
  cxPick(i);
  setTimeout(() => cxSection('cxArmyEditor'), 250);
  return true;
}

function csGarrisonEdit(i){
  const it = (csGarrison() || [])[i];
  if(it) csGarrisonOpen(it);
}

async function csGarrisonRemove(i){
  const it = (csGarrison() || [])[i];
  if(it && await csGarrisonOpen(it)) cxSave('delete');
}

async function csGarrisonAdd(){
  const k = state.cset, c = state.cmap;
  if(!k || !k.d || !c || !k.d.owner) return;
  const r = c.man.regions.find(x => x.name === k.region);
  if(!r || !r.settlement) return;
  cmapSub('place', 'chars');
  await cxOpen(k.d.owner);
  const x = state.cx;
  if(!x || !x.d) return;
  cxAdd();
  x.w.x = r.settlement[0];
  x.w.y = c.man.height - 1 - r.settlement[1];
  cxPaint();
  cxPlanSoon();
  setTimeout(() => cxSection('cxArmyEditor'), 250);
}

/* ---------- 96e4: many towns at once ----------

   Every province on the map with no settlement in this campaign, ticked, and
   one faction to hold them all: a village in each, and (with a cost limit)
   a general of theirs standing in it with regiments bought up to that cost.
   The server chains the one-village writer and the character writer
   (`manytowns.py`) and writes the file once, so it is one Undo in the Log. */

//: The provinces with a settlement pixel and no settlement in the campaign.
function csEmptyProvinces(){
  const c = state.cmap, m = state.cmk;
  if(!c || !m || !m.d) return null;
  const held = new Set(m.d.items.filter(it => it.kind === 'settlement')
    .map(it => (it.region || '').toLowerCase()));
  return c.man.regions.filter(r => r.name && r.settlement && !held.has(r.name.toLowerCase()));
}

function csTownsHtml(){
  const k = state.cset;
  if(!k || !k.d) return '';
  const facs = k.d.factions || [];
  const t = k.towns || (k.towns = {owner: k.d.owner || (facs[0] && facs[0].name) || '',
                                   cost: '1500', picks: new Set()});
  const list = csEmptyProvinces();
  const body = list === null
    ? `<button onclick="csGarrisonRead()">${tt('stratedit.read_which_provinces_have_no_settlement')}</button>`
    : !list.length ? `<div class="count">${tt('stratedit.every_province_on_this_map_already')}</div>`
    : `<div class="csrow2">
        <select onchange="csTownsSet('owner', this.value)">${facs.map(f => `<option value="${esc(f.name)}"${
          f.name === t.owner ? ' selected' : ''}>${esc(f.label || f.name)}</option>`).join('')}</select>
        <input type="number" min="0" step="50" value="${esc(t.cost)}"
          oninput="csTownsSet('cost', this.value)"
          title="${ttA('stratedit.what_each_towns_garrison_may_cost')}">
      </div>
      <div class="csblds">${list.map(r => `<label class="csbld"><input type="checkbox"${
        t.picks.has(r.name) ? ' checked' : ''} onchange="csTownsPick('${esc(r.name)}', this.checked)">
        ${esc(r.shown || r.name)}</label>`).join('')}</div>
      <button class="primary" onclick="csTownsAdd()" ${t.picks.size ? '' : 'disabled'}
        >${tt('stratedit.add_town_s',{picks_n:t.picks.size})}</button>`;
  return `<details class="cscopy"${t.open ? ' open' : ''} ontoggle="state.cset.towns.open = this.open">
    <summary class="count">${tt('stratedit.many_towns_at_once_with_a')}</summary>
    <div class="csown">${body}</div></details>`;
}

function csTownsSet(slot, value){
  const k = state.cset;
  if(k && k.towns) k.towns[slot] = value;
}

function csTownsPick(name, on){
  const k = state.cset;
  if(!k || !k.towns) return;
  if(on) k.towns.picks.add(name); else k.towns.picks.delete(name);
  csPaint();
}

async function csTownsAdd(){
  const k = state.cset, c = state.cmap;
  if(!k || !k.towns || !c || !k.towns.picks.size) return;
  const t = k.towns;
  // the general stands on the settlement pixel, in game coordinates
  const towns = c.man.regions.filter(r => t.picks.has(r.name) && r.settlement)
    .map(r => ({region: r.name, x: r.settlement[0], y: c.man.height - 1 - r.settlement[1]}));
  const ok = await csAction({mod: k.mod, campaign: k.d.campaign, action: 'towns',
                             owner: t.owner, cost: +t.cost || 0, towns},
                            tt('stratedit.add_town_s_for',{towns_n:towns.length,owner:t.owner}),
                            tt('stratedit.town_s_added',{towns_n:towns.length}));
  if(ok) await csReload();
}

/* Who holds it, and where in their block it sits.

   The two are one control because in the file they are one thing: the block's
   position IS the owner, and its position within the block is whether it is
   the capital. */
function csOwnerHtml(){
  const k = state.cset, d = k.d;
  const rows = d.factions || [];
  const dest = rows.find(f => f.name === k.owner);
  const moving = k.owner !== d.owner;
  return `<div class="k">${tt('stratedit.owner_the_blocks_place_in_the')}</div>
    <div class="csown">
      <select onchange="csOwner(this.value)">
        ${rows.map(f => `<option value="${esc(f.name)}"${
          f.name === k.owner ? ' selected' : ''}>${tt('stratedit.held_2',{x:esc(f.label || f.name),x2:f.roster ? ' · ' + esc(f.roster) : tt('stratedit.in_no_roster'),settlements:f.settlements})}</option>`).join('')}
      </select>
      <select onchange="csPlace(this.value)">
        <option value=""${k.place ? '' : ' selected'}>${tt('stratedit.leave_it_where_it_is')}</option>
        <option value="first"${k.place === 'first' ? ' selected' : ''}
          >${tt('stratedit.first_in_the_block_the_capital')}</option>
        <option value="last"${k.place === 'last' ? ' selected' : ''}
          >${tt('stratedit.last_in_the_block')}</option>
      </select>
      ${dest && dest.capital ? `<div class="count">${tt('stratedit.s_capital_is',{name:esc(dest.name),capital:esc(dest.capital),x:moving && k.place === 'first'
          ? tt('stratedit.and_this_would_take_its_place') : ''})}</div>` : ''}
      ${moving && !k.place ? `<div class="count">${tt('stratedit.a_province_cannot_change_hands_without',{owner:esc(k.owner)})}</div>` : ''}
    </div>`;
}

/* What the server says about the form as it stands.

   `preview` is a whole plan, so what is under the form is what the save would
   do: the same findings, the same changes and the same refusals. Before the
   first plan comes back it is the detail's own findings, which are the same
   check run over the block as it is on disk. */
function csFindingsHtml(){
  const k = state.cset, p = k.preview;
  const findings = p ? (p.findings || []) : (k.d.findings || []);
  const changes = p ? (p.changes || []) : [];
  const errors = p ? (p.errors || []) : [];
  const caps = p ? (p.capitals || []) : [];
  const said = findings.map(f => f.message);
  const real = errors.filter(e => e !== 'nothing to change');
  const rows = findings.map(f =>
    `<div class="${f.fatal ? 'w-bad' : 'w-warn'}">${esc(f.message)}</div>`).join('');
  // the plan's warnings are the findings plus the two a move makes on its own -
  // a faction left holding nothing, and the architecture that does not follow
  // the flag - and those two have no finding to carry them
  const extra = (p ? (p.warnings || []) : []).filter(w => !said.includes(w));
  const problems = (k.d.problems || []).map(x =>
    `<div class="w-warn">${esc(x)}</div>`).join('');
  return `<div class="csfind">
    ${caps.map(c => `<div class="w-good">${esc(c)}</div>`).join('')}
    ${real.filter(e => !said.includes(e))
        .map(e => `<div class="w-bad">${esc(e)}</div>`).join('')}
    ${rows}
    ${extra.map(w => `<div class="w-warn">${esc(w)}</div>`).join('')}
    ${problems}
    ${changes.length ? `<div class="count">${tt('stratedit.would_change',{changes:changes.map(esc).join(' · ')})}</div>`
      : p ? `<div class="count">${tt('stratedit.nothing_to_save_yet')}</div>` : ''}
  </div>`;
}

/* ---------- every settlement at once (after Mylae's validation tab) ----------
   The findings the form shows for the settlement it has open, for every
   settlement of the campaign, plus whether each population fits its level by
   the mod's descr_settlement_mechanics.xml. A row opens that settlement. */

function csAllHtml(){
  const c = state.cmap;
  if(!c) return '';
  const a = state.csAll && state.csAll.mod === c.mod ? state.csAll : null;
  let body;
  if(!a || (!a.d && !a.loading && !a.err)){
    body = `<button onclick="csAllRead()">${tt('stratedit.check_every_settlement')}</button>`;
  }else if(a.loading){
    body = `<div class="count">${tt('common.working_2')}</div>`;
  }else if(a.err){
    body = `<div class="w-warn">${esc(a.err)}</div>`;
  }else{
    const n = a.d.counts;
    const rows = a.d.settlements.map(r => `<div class="csall">
      <a href="#" onclick="csOpen('${esc(r.region)}');return false">${esc(r.region)}</a>
      <span class="count">${esc(r.owner)} · ${esc(r.level)}${r.settlement_type === 'castle' ? tt('stratedit.castle_paren') : ''}</span>
      ${r.findings.map(f => `<div class="${f.fatal ? 'w-bad' : f.severity === 'note' ? 'count' : 'w-warn'}">${esc(f.message)}</div>`).join('')}
    </div>`).join('');
    body = `<div class="count">${tt('stratedit.checked_settlements',{settlements:n.settlements,listed:n.listed,fatal:n.fatal,warn:n.warn,note:n.note})}</div>
      ${a.d.population_checked ? '' : `<div class="count">${tt('stratedit.no_mechanics_no_population')}</div>`}
      ${rows}
      <button onclick="csAllRead()">${tt('stratedit.check_again')}</button>`;
  }
  return `<details class="cscopy"${a && a.open ? ' open' : ''} ontoggle="csAllOpen(this.open)">
    <summary class="count">${tt('stratedit.every_settlement_at_once')}</summary>
    <div class="csown">${body}</div></details>`;
}

function csAllOpen(open){
  const c = state.cmap;
  if(!c) return;
  if(!state.csAll || state.csAll.mod !== c.mod) state.csAll = {mod: c.mod};
  state.csAll.open = open;
}

async function csAllRead(){
  const c = state.cmap;
  if(!c) return;
  const a = state.csAll = {mod: c.mod, open: true, loading: true};
  csPaint();
  try{ a.d = await api.get(`/api/map/settlements_check?mod=${enc(c.mod)}${cmapCampQ()}`); }
  catch(e){ a.err = errText(e); }
  a.loading = false;
  if(state.csAll === a) csPaint();
}

function csFindingsPaint(){
  const el = document.getElementById('csFindings');
  if(el) el.innerHTML = csFindingsHtml();
}
