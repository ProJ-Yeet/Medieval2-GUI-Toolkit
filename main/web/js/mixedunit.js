/* =========================================================================
   mixedunit.js - several models in one unit (Phase 143d, M2EX)

   M2EX takes a `soldiers { }` block in the place of the soldier line: a pool
   of models for each armour level, every man picked from his level's pool, and
   the entry whose skeleton they all move by (or none, and each man moves by
   his own model's). The panel sits under the soldier card of the Unit
   Editor's fields. What it holds is `state.ed.mix`: undefined while nobody has
   touched it, `{tiers: null}` for a unit going back to one model a level. The
   server writes the block and checks it (edit.py, _plan_soldiers).
   ========================================================================= */

const muNow = () => { const e = state.ed; return e.mix !== undefined ? e.mix : e.d.soldier_pools; };

function gfMixHtml(host){
  if(host.id !== 'ed' || !state.ed) return '';
  const cur = muNow();
  if(!cur || !cur.tiers){
    if(!gfModEx(host)) return '';
    return `<div class="gfnote info">${cur ? tt('mixedunit.going_back') : ''}
      <button class="mini" onclick="muStart()">${tt('mixedunit.start')}</button> <span class="count">M2EX</span></div>`;
  }
  const box = (v, t, i) => `<span class="gfcombo"><input value="${esc(v)}" list="gfdl-model" spellcheck="false" style="width:230px"
      oninput="muSet(${t}, ${i}, this.value)"><button type="button" class="gfbrowse" title="${ttA('guided.find_an_entry_by_skeleton_by')}"
      onclick="muFind(${t}, ${i})">⌕</button></span>`;
  return `<div class="mupanel"><b>${tt('mixedunit.title')}</b>
    <div class="count">${tt('mixedunit.note')}</div>
    <div class="murow"><span class="k">${tt('mixedunit.moves_by')}</span>${box(cur.skeleton || '', -1, 0)}
      <span class="count">${tt('mixedunit.moves_by_note')}</span></div>
    ${cur.tiers.map((t, n) => `<div class="murow"><span class="k">${tt('mixedunit.armour_level')}
        <input value="${t.level}" inputmode="numeric" style="width:44px" onchange="muLevel(${n}, this.value)"></span>
      <div>${t.models.map((m, i) => `<div class="mumodel">${box(m, n, i)}${t.models.length > 1
        ? ` <button class="x danger" onclick="muDrop(${n}, ${i})" title="${ttA('common.remove')}">🗑</button>` : ''}</div>`).join('')}
        <button class="mini" onclick="muAdd(${n})">${tt('mixedunit.add_model')}</button>
        ${cur.tiers.length > 1 ? `<button class="mini" onclick="muDropLevel(${n})">${tt('mixedunit.drop_level')}</button>` : ''}</div></div>`).join('')}
    <div><button class="mini" onclick="muAddLevel()">${tt('mixedunit.add_level')}</button>
      <button class="mini" onclick="muBack()">${tt('mixedunit.one_model')}</button></div></div>`;
}

/* The working copy, made on the first change. */
function muEdit(change, repaint){
  const e = state.ed;
  if(e.mix === undefined) e.mix = JSON.parse(JSON.stringify(e.d.soldier_pools || {skeleton: '', tiers: []}));
  change(e.mix);
  edStale();
  if(repaint) edRenderTab();
}
//: The unit as it is: a pool of one at each of its armour levels.
function muStart(){
  const models = csv(edFieldVal('armour_ug_models')), levels = csv(edFieldVal('armour_ug_levels'));
  const own = (edFieldVal('soldier').split(',')[0] || '').trim();
  const kept = state.ed.d.soldier_pools;
  muEdit(m => Object.assign(m, kept ? JSON.parse(JSON.stringify(kept)) : {skeleton: own,
    tiers: models.length ? models.map((x, i) => ({level: +(levels[i] || i), models: [x]})) : [{level: 0, models: [own]}]}), true);
}
function muBack(){
  const e = state.ed;
  if(e.d.soldier_pools) muEdit(m => { m.tiers = null; }, true);
  else{ e.mix = undefined; edStale(); edRenderTab(); }
}
function muSet(t, i, v){ muEdit(m => { if(t < 0) m.skeleton = v.trim(); else m.tiers[t].models[i] = v.trim(); }); }
function muLevel(t, v){ muEdit(m => { m.tiers[t].level = Math.max(0, parseInt(v, 10) || 0); }, true); }
function muAdd(t){ muEdit(m => m.tiers[t].models.push(''), true); }
function muDrop(t, i){ muEdit(m => m.tiers[t].models.splice(i, 1), true); }
function muDropLevel(t){ muEdit(m => m.tiers.splice(t, 1), true); }
function muAddLevel(){
  muEdit(m => { const last = m.tiers[m.tiers.length - 1];
    m.tiers.push({level: Math.max(...m.tiers.map(t => t.level)) + 1, models: last.models.slice()}); }, true);
}
//: The Models picker, writing into one box of the panel.
function muFind(t, i){
  const cur = muNow();
  mpOpen(edFieldVal('soldier') ? 'soldier' : 'soldiers', 0,
         {cur: t < 0 ? cur.skeleton : cur.tiers[t].models[i], pick: name => muSet(t, i, name)});
}
