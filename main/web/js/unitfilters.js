/* =========================================================================
   The unit sidebar's groups for what a unit can do: its attributes, each
   weapon's attributes and its formation words. Each lists the values this
   mod's units use with how many have each; a group wants any of its ticks, or
   all of them, and the groups narrow each other like the rest of the sidebar.
   Also the sidebar's "Clear filters" and the header's "Select all shown".
   ========================================================================= */

// filter key (state.sel, settings) -> the unit's field (/api/units), its box
const UF_GROUPS = [
  {key: 'attr', field: 'attributes', box: 'attrFilter'},
  {key: 'pri_attr', field: 'pri_attr', box: 'priAttrFilter'},
  {key: 'sec_attr', field: 'sec_attr', box: 'secAttrFilter'},
  {key: 'formation', field: 'formations', box: 'formationFilter'},
];
const UF_FIND_FROM = 11;       // a shorter list needs no Find box

// [[value, units that have it], …] by value
function ufCounts(units, field){
  const n = new Map();
  for(const u of units) for(const v of new Set(u[field] || [])) n.set(v, (n.get(v) || 0) + 1);
  return [...n].sort((a, b) => a[0].localeCompare(b[0]));
}
function ufMatches(u){
  for(const g of UF_GROUPS){
    const want = state.sel[g.key];
    if(!want.size) continue;
    const has = u[g.field] || [];
    if(state.selAll.has(g.key)){ for(const v of want) if(!has.includes(v)) return false; }
    else if(!has.some(v => want.has(v))) return false;
  }
  return true;
}

function ufRestore(f){
  for(const g of UF_GROUPS) state.sel[g.key] = new Set(f[g.key] || []);
  state.selAll = new Set(f.all_of || []);
}
function ufSaved(){
  const out = {all_of: [...state.selAll]};
  for(const g of UF_GROUPS) out[g.key] = [...state.sel[g.key]];
  return out;
}

// once per unit list read, never per render
function ufBuild(){
  let dropped = false;
  for(const g of UF_GROUPS){
    const counts = ufCounts(state.data.units, g.field), sel = state.sel[g.key];
    const have = new Set(counts.map(c => c[0]));
    // a ticked value this mod does not use would hide every unit unexplained
    for(const v of [...sel]) if(!have.has(v)){ sel.delete(v); dropped = true; }
    const box = document.getElementById(g.box), find = document.getElementById(g.box + '-q');
    box.innerHTML = counts.map(([v, n]) => `<label class="opt" data-n="${n}"><input type="checkbox" value="${esc(v)}" ${
      sel.has(v) ? 'checked' : ''}>${esc(v)}</label>`).join('') || `<span class="count">${tt('common.none_2')}</span>`;
    box.querySelectorAll('input').forEach(cb => cb.onchange = () => {
      cb.checked ? sel.add(cb.value) : sel.delete(cb.value);
      filtersChanged();
    });
    find.style.display = counts.length < UF_FIND_FROM ? 'none' : '';
    if(find.style.display) find.value = '';
    facFindApply(g.box, find.value);
    const mode = document.querySelector(`.ufmode[data-key="${g.key}"]`);
    mode.value = state.selAll.has(g.key) ? 'all' : 'any';
    mode.onchange = () => { mode.value === 'all' ? state.selAll.add(g.key) : state.selAll.delete(g.key); filtersChanged(); };
  }
  if(dropped) saveFilters();
  ufPaint();
}
function ufPaint(){
  paintFilterFolds();
  ufClearBtn.style.display = Object.values(state.sel).some(s => s.size) ? '' : 'none';
}
// every tick in the unit sidebar; the header's own boxes and search stay
function ufClear(){
  Object.values(state.sel).forEach(s => s.clear());
  state.selAll.clear();
  document.querySelectorAll('#unitFilters input[type=checkbox]').forEach(cb => cb.checked = false);
  document.querySelectorAll('#unitFilters .ufmode').forEach(s => s.value = 'any');
  filtersChanged();
}

// the units the grid is showing, folded groups included
function ufShown(){
  const borrowed = sharedCards.checked && groupBy.value === 'faction';
  return (state.data ? state.data.units : []).filter(u => unitMatches(u) &&
    (!borrowed || u.ownership.some(f => cardBorrowed(u, f))));
}
function ufSelectShown(){
  for(const u of ufShown()) state.selected.add(u.type);
  paintSelection();
  updateBatchBtn();
}
