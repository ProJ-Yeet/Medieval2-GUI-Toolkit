/* testudo.js - a shield wall and a roof of shields for the units picked

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it.

   Opened from Home's mod card (a beta feature). Left the units, each with its
   card and two ranks of shields or three to choose from; right the unit in it, what is
   chosen, and the skeleton folded under Advanced: how it is had is taken
   from what the mod runs on. What the formation is worth and the AI's use of it
   are one setting each for the whole mod (tdWide), so they are over the list of
   units and not beside the unit shown. The page works nothing out: unittransfer/testudo.py
   makes the clips and lays them out, and this draws them (tdDraw). What it
   writes is one job in the Log, and Undo here takes the newest one back. */
let TD = null;   // {mod, r, game, own, as, wall, picks: Map(unit -> {ranks, sides}), names: Map(unit -> what its button says), shown, body, name, num, rule, adv, act, geo, head, ...}

const TD_GAMES = ['eop', 'ex', 'plain'];
// what else every testudo of a mod shares (testudo.py, RULES): what the men are worth in it, and the AI's use of it
const TD_RULES = {eop_new: ['clone_morale', 'clone_cavalry', 'clone_fear_foot', 'clone_fear_horse'], ex: ['charge_deaths', 'melee_defence']};
const TD_AI = {eop_new: ['ai_uses_it', 'hold_light', 'hold_heavy']};
TD_RULES.eop_shield = TD_RULES.eop_new;
TD_AI.eop_shield = TD_AI.eop_new;
const TD_NUMS = {eop_new: ['phalanx_missiles'], eop_shield: ['shield_wall_missiles'], eop_wall: ['shield_wall_missiles'],
                 ex: ['sides_flank', 'sides_top', 'roof_flank', 'roof_top']};

// each ID written out, so the catalogue check can see that the page asks for it
const tdWord = {
  2: () => [tt('testudo.ranks_2'), ttA('testudo.ranks_2_note')], 3: () => [tt('testudo.ranks_3'), ttA('testudo.ranks_3_note')],
  eop: () => tt('testudo.game_eop'), ex: () => tt('testudo.game_ex'), plain: () => tt('testudo.game_plain'),
  sides_flank: () => tt('testudo.num_sides_flank'), sides_top: () => tt('testudo.num_sides_top'),
  roof_flank: () => tt('testudo.num_roof_flank'), roof_top: () => tt('testudo.num_roof_top'),
  ai_uses_it: () => tt('testudo.rule_ai'), hold_light: () => tt('testudo.rule_hold_light'), hold_heavy: () => tt('testudo.rule_hold_heavy'),
  clone_morale: () => tt('testudo.rule_clone_morale'), clone_cavalry: () => tt('testudo.rule_clone_cavalry'),
  clone_fear_foot: () => tt('testudo.rule_clone_fear_foot'), clone_fear_horse: () => tt('testudo.rule_clone_fear_horse'),
  charge_deaths: () => tt('testudo.rule_charge_deaths'), melee_defence: () => tt('testudo.rule_melee_defence'),
  auto: () => tt('testudo.body_auto'), man: () => tt('testudo.body_man'), dwarf: () => tt('testudo.body_dwarf'),
  stand: () => tt('testudo.act_stand'), march: () => tt('testudo.act_march'), form: () => tt('testudo.act_form')};

async function tdOpen(mod){
  TD = {mod, r: null, game: 'plain', own: true, as: 'eop_new', wall: 'vanilla', picks: new Map(), names: new Map(), shown: '', body: 'auto', name: '', num: {}, rule: {}, act: 'stand',
        adv: false, yaw: 0.75, pitch: 0.28, far: 1, plan: null, busy: '', seq: 0};
  document.getElementById('modal').className = 'modal wide';
  document.getElementById('overlay').classList.add('open');
  tdRender();
  const mine = TD;
  await tdLoadMod();
  if(TD !== mine) return;
  if(!mine.r.error){
    mine.game = mine.r.game;
    if(mine.r.used.includes('eop_shield') && !mine.r.used.includes('eop_new')) mine.as = 'eop_shield';
    tdMarked();
  }
  tdRender();
}
// the mod as it is now: at the start, and after anything was written or undone
async function tdLoadMod(){
  const mine = TD;
  let r;
  try{ r = await api.get('/api/testudo?mod=' + enc(mine.mod)); }
  catch(e){ r = {error: errText(e)}; }
  mine.r = r;
  if(r.error) return;
  const at = u => u.has ? 0 : u.marked && !u.why ? 1 : u.why ? 3 : 2;
  r.units.sort((a, b) => at(a) - at(b));         // those that have one, those marked for one, those that can, the rest
  mine.num = Object.assign({}, ...Object.values(r.missiles));
  for(const way in r.rules) mine.rule[way] = Object.fromEntries(Object.entries(r.rules[way]).map(([k, x]) => [k, x.value]));
  mine.rule.eop_shield = mine.rule.eop_new;       // the same settings, whichever wall it is
}
const tdHere = () => !!TD && !!document.getElementById('tdBody');
// how it is had: by the game, and on M2TWEOP by whether it is an ability of its own, and which wall it is or takes the place of
const tdHow = () => TD.game === 'ex' ? 'ex' : TD.game === 'plain' ? 'vanilla' : TD.own ? TD.as : TD.wall;
const tdWords = () => TD.game === 'ex' && TD.r.ex_words;          // the words of the unit file are all it takes
const tdCan = () => TD.game === 'plain' ? TD.r.packs : TD.game === 'eop' ? TD.r.eop && TD.r.packs : tdWords() || (!!TD.r.ex_engine && TD.r.packs);
// on M2TWEOP a unit marked testudo2 or testudo3 by hand still needs its moves: it is picked already
function tdMarked(){
  TD.picks.clear();
  if(TD.game === 'eop') for(const u of TD.r.units) if(u.marked && !u.why) TD.picks.set(u.type, {ranks: u.marked, sides: false});
}
const tdWas = u => u.now ? {ranks: u.now.ranks, sides: u.now.sides && tdWords()} : {ranks: 0, sides: false};
const tdHas = u => TD.picks.get(u.type) || tdWas(u);
const tdUnit = type => TD.r.units.find(u => u.type === type) || {type, name: type};

/* ---- the window ---- */
function tdRender(){
  if(!TD) return;
  const r = TD.r;
  document.getElementById('modal').innerHTML = `<h2>${tt('testudo.title', {mod: esc(TD.mod)})}</h2>
    <div class="mbody" id="tdBody">${!r ? `<div class="count">${tt('common.reading')}</div>`
      : r.error ? `<div class="w-bad">${esc(r.error)}</div>` : `
      <div class="tdtop" id="tdTop"></div>
      <details class="tdbox" style="margin:0 0 10px" ${TD.wide ? 'open' : ''} ontoggle="TD.wide=this.open"><summary>${tt('testudo.wide')} <span class="count" id="tdWideSum"></span></summary><div id="tdWide"></div></details>
      <div class="tdgrid">
        <div>${upkHtml('testudo', r.units, {oneKind: true, mod: TD.mod, current: TD.shown, onPick: tdShow, name: u => u.name, sub: tdSub, end: tdEnd,
            off: u => !u.has && u.why, facName: f => facTwoNames(f, r.faction_names[f]), hide: u => !u.has && u.why, hideLabel: tt('testudo.show_all')})}</div>
        <div>
          <div class="tdstage"><canvas id="tdCanvas"></canvas><div class="tdmsg" id="tdMsg"></div></div>
          <div class="barrow" id="tdActs" style="margin-top:7px"></div>
          <div class="tdbox"><h3>${tt('testudo.chosen')}</h3><div class="tdchips" id="tdChips"></div></div>
          <details class="tdbox" ${TD.adv ? 'open' : ''} ontoggle="TD.adv=this.open"><summary>${tt('testudo.advanced')}</summary><div id="tdOpts"></div></details>
          <details class="tdbox" ${TD.how ? 'open' : ''} ontoggle="TD.how=this.open;tdExplain()"><summary>${tt('testudo.explained')}</summary><div id="tdHowTo"></div></details>
        </div>
      </div>`}</div>
    <div class="foot" id="tdFoot"></div>`;
  if(r && !r.error){ tdTop(); tdChips(); tdWide(); tdOpts(); tdActs(); tdStage(); }
  tdFoot(); tdExplain();
}
function tdSub(u){
  const all = (u.factions || []).filter(f => f !== 'slave').map(f => TD.r.faction_names[f] || f), facs = all.slice(0, 3).map(esc).join(', ');
  return [u.name !== u.type ? esc(u.type) : '', all.length > 3 ? tt('testudo.and_more', {names: facs, count: all.length - 3}) : facs,
          u.shield ? tt('testudo.shield', {n: u.shield}) : ''].filter(Boolean).join(' · ');
}
function tdEnd(u){
  if(!u.has && u.why) return `<span class="count">${esc(u.why)}</span>`;
  const now = tdHas(u), q = q1(esc(u.type));
  return `<div class="tdkinds">${[2, 3].map(k => `<button class="${now.ranks === k ? 'on' : ''}" title="${tdWord[k]()[1]}"
    onclick="event.stopPropagation();tdPick('${q}',${k})">${tdWord[k]()[0]}</button>`).join('')}</div>${tdWords()
    ? `<button class="tdside${now.sides && now.ranks ? ' on' : ''}" title="${ttA('testudo.sides_title')}" onclick="event.stopPropagation();tdPick('${q}',0)">${tt('testudo.sides')}</button>` : ''}`;
}
// the rows stay where they are: only what is marked in them changes
function tdMark(){
  const o = UPK.get('testudo');
  if(o) o.opts.current = TD.shown;
  document.querySelectorAll('#upk_testudo .upkrow').forEach(el => {
    const now = tdHas(tdUnit(el.dataset.u)), side = el.querySelector('.tdside');
    el.classList.toggle('sel', el.dataset.u === TD.shown);
    el.querySelectorAll('.tdkinds button').forEach((b, i) => b.classList.toggle('on', now.ranks === i + 2));
    if(side) side.classList.toggle('on', !!(now.sides && now.ranks));
  });
}
function tdShow(type){ TD.shown = type; tdMark(); tdLook(); tdExplain(); }
/* A press of 2 or 3 ranks, or of the side shields (0). The one that is lit is
   let go again: a new unit is off the list then, and one that has a testudo
   loses it on M2EX, where that is a word less in the unit file. */
function tdPick(type, ranks){
  if(TD.busy) return;
  const u = tdUnit(type), was = tdWas(u), now = {...tdHas(u)};
  if(!ranks){ now.sides = !(now.sides && now.ranks); now.ranks = now.ranks || 2; }
  else if(now.ranks !== ranks) now.ranks = ranks;
  else if(tdWords() || !u.now) now.ranks = 0;
  if(!now.ranks) now.sides = false;
  if(now.ranks === was.ranks && now.sides === was.sides) TD.picks.delete(type); else TD.picks.set(type, now);
  TD.plan = null; TD.done = TD.fail = '';
  tdChips(); tdFoot(); tdShow(type);
}
function tdDrop(type){ TD.picks.delete(type); TD.plan = null; tdChips(); tdFoot(); tdMark(); }
function tdChips(){
  // a name for each on M2TWEOP; M2EX has one for all of them; Spear Wall keeps the game's
  const how = tdHow(), n = TD.picks.size;
  const name = (v, unit) => `<input data-u="${esc(unit)}" value="${esc(v || '')}" maxlength="40" placeholder="${how === 'ex' ? esc(TD.r.name_ex) : ttA('testudo.default_name')}" oninput="tdName(this)">`;
  const chips = [...TD.picks].map(([t, k]) => `<div class="tdchip"><b>${esc(tdUnit(t).name)}</b> ${[k.ranks ? tdWord[k.ranks]()[0] : tt('testudo.taken'), k.sides && tt('testudo.sides')].filter(Boolean).join(' · ')}
      ${how.startsWith('eop') ? `<label>${tt('testudo.name')} ${name(TD.names.get(t), t)}</label>` : ''}
      <button title="${ttA('testudo.take_off')}" onclick="tdDrop('${q1(esc(t))}')">×</button></div>`);
  if(how === 'ex') chips.push(`<label class="tdname">${tt('testudo.name_all')} ${name(TD.name, '')}</label>`);
  document.getElementById('tdChips').innerHTML = n ? chips.join('') : `<span class="count">${tt('testudo.none_picked')}</span>`;
}
function tdName(el){
  if(el.dataset.u) TD.names.set(el.dataset.u, el.value); else TD.name = el.value;
  TD.plan = null;
}

/* ---- the top: what the mod runs on, and M2TWEOP's two choices ---- */
function tdTop(){
  const g = TD.game, seg = (k, v, on, label, title) => `<button class="${on ? 'on' : ''}" title="${title}" onclick="tdSet('${k}',${v})">${label} ⓘ</button>`;
  document.getElementById('tdTop').innerHTML = `<div>${tt('testudo.detected', {game: `<b>${tdWord[TD.r.game]()}</b>`})}
      <select onchange="tdSet('game',this.value)">${TD_GAMES.map(x => `<option value="${x}" ${x === g ? 'selected' : ''}>${tdWord[x]()}</option>`).join('')}</select>
      <span class="count">${tt('testudo.detected_wrong')}</span></div>
    ${!tdCan() ? `<div class="w-warn">${g === 'ex' ? tt('testudo.needs_ex') : g === 'eop' && !TD.r.eop ? tt('testudo.needs_eop') : tt('testudo.no_packs')}</div>` : ''}
    ${g === 'eop' ? `<div>${tt('testudo.own')} <span class="tdkinds">${seg('own', true, TD.own, tt('testudo.yes'), ttA('testudo.own_yes_title'))}${seg('own', false, !TD.own, tt('testudo.no'), ttA('testudo.own_no_title'))}</span>
      ${TD.own ? `${tt('testudo.formed_as')} <span class="tdkinds">${seg('as', "'eop_new'", TD.as === 'eop_new', tt('testudo.wall_spear'), ttA('testudo.as_spear_title'))}${seg('as', "'eop_shield'", TD.as === 'eop_shield', tt('testudo.wall_shield'), ttA('testudo.as_shield_title'))}</span>` : `${tt('testudo.place')} <span class="tdkinds">${seg('wall', "'vanilla'", TD.wall === 'vanilla', tt('testudo.wall_spear'), ttA('testudo.wall_spear_title'))}${seg('wall', "'eop_wall'", TD.wall === 'eop_wall', tt('testudo.wall_shield'), ttA('testudo.wall_shield_title'))}</span>`}</div>
      <div class="count">${tt('testudo.mixing')}</div>` : g === 'ex' ? `<div class="count">${tt('testudo.words_ex')}</div>` : `<div class="count">${tt('testudo.runs_vanilla')}</div>`}`;
}

/* ---- for the whole mod: what the formation is worth, and the AI ---- */
// the numbers against arrows a testudo of this mod goes by: on M2TWEOP those of the walls in use, and of the one picked
const tdKeys = () => { const h = tdHow(); return h === 'vanilla' ? [] : h === 'ex' ? TD_NUMS.ex : [...new Set([h, ...TD.r.used].flatMap(w => w.startsWith('eop') ? TD_NUMS[w] : []))]; };
const TD_WALL = {spear: 'phalanx_missiles', shield: 'shield_wall_missiles'};
const tdNumIn = k => `<input type="number" min="0" max="63" value="${TD.num[k]}" onchange="tdNum('${k}',this)">`;
// what the game's two walls give against arrows, and what they give in this mod: one number each for every unit in it
function tdWallsHtml(){
  if(TD.game !== 'eop') return '';
  const row = (w, name, k) => `<tr><td>${name}</td><td>${w.usual}</td><td>${!w.where ? tt('testudo.walls_same', {n: w.now})
    : w.now === null ? tt('testudo.walls_worked_out', {file: esc(w.where)}) : tt('testudo.walls_set', {n: w.now, file: esc(w.where)})}</td><td>${tdKeys().includes(k) ? tdNumIn(k) : ''}</td></tr>`;
  return `<table class="nutab tdwalls"><thead><tr><th>${tt('testudo.walls_head')}</th><th>${tt('testudo.walls_usual')}</th><th>${tt('testudo.walls_now')}</th><th>${tdKeys().length ? tt('testudo.walls_new') : ''}</th></tr></thead>
    <tbody>${row(TD.r.walls.spear, tt('testudo.wall_spear'), TD_WALL.spear)}${row(TD.r.walls.shield, tt('testudo.wall_shield'), TD_WALL.shield)}</tbody></table>
    <div class="count" style="margin-bottom:8px">${tt('testudo.walls_note')}</div>${Object.entries(TD_WALL).filter(([w, k]) => tdKeys().includes(k) && TD.r.walls[w].now !== TD.num[k]).map(([w, k]) =>
      `<div class="w-warn">${tt('testudo.wide_change', {wall: w === 'spear' ? tt('testudo.wall_spear') : tt('testudo.wall_shield'), was: TD.r.walls[w].now ?? '?', n: TD.num[k]})}</div>`).join('')}`;
}
function tdNumHtml(){
  if(tdHow() === 'vanilla') return `<div class="count">${tt('testudo.arrows_fixed')}</div>`;
  return tdHow() !== 'ex' ? '' : `<div class="tdnums">${TD_NUMS.ex.map(k => `<label><span>${tdWord[k]()}</span>${tdNumIn(k)}</label>`).join('')}</div>
    <div class="count">${tt('testudo.arrows_ex')}</div>`;
}
/* Only what this game can do, so an M2EX build that reads one number of the
   two is shown one. A rule from 0 to 1 is a tick. */
function tdRuleHtml(list){
  const has = TD.r.rules[tdHow()] || {}, v = TD.rule[tdHow()] || {}, keys = (list[tdHow()] || []).filter(k => has[k]);
  return keys.map(k => has[k].most === 1
    ? `<label class="chk"><input type="checkbox" ${v[k] ? 'checked' : ''} onchange="tdRule('${k}',this)"> ${tdWord[k]()}</label>`
    : `<div class="tdnums"><label><span>${tdWord[k]()}</span><input type="number" min="${has[k].least}" max="${has[k].most}" value="${v[k]}"
        ${k.startsWith('hold_') && !v.ai_uses_it ? 'disabled' : ''} onchange="tdRule('${k}',this)"></label></div>`).join('');
}
function tdRule(k, el){
  const has = TD.r.rules[tdHow()][k];
  if(el.type === 'checkbox'){ TD.rule[tdHow()][k] = el.checked ? 1 : 0; tdWide(); }
  else{ const v = Math.max(has.least, Math.min(has.most, Math.round(+el.value || 0))); el.value = v; TD.rule[tdHow()][k] = v; }
  TD.plan = null; tdFoot();
}
// the mod has a testudo that way already, so the numbers can be written with no unit picked
const tdSaves = () => (TD.r && TD.r.used || []).includes(tdHow()) && tdHow() !== 'vanilla';
function tdWide(){
  const ai = tdRuleHtml(TD_AI), worth = tdRuleHtml(TD_RULES);
  document.getElementById('tdWideSum').textContent = TD.game === 'eop' ? tt('testudo.wide_now', {walls: `${tt('testudo.wall_spear')} ${TD.r.walls.spear.now ?? '?'}, ${tt('testudo.wall_shield')} ${TD.r.walls.shield.now ?? '?'}`}) : '';
  document.getElementById('tdWide').innerHTML = `<div class="count">${tt('testudo.wide_note')}</div><h3>${tt('testudo.stats')}</h3>${tdWallsHtml()}${tdNumHtml()}${worth}
      ${worth ? `<div class="count">${tdHow() === 'ex' ? tt('testudo.rules_ex') : tt('testudo.rules_eop')}</div>` : ''}
    ${ai ? `<h3>${tt('testudo.ai')}</h3>${ai}` : ''}
    ${tdSaves() ? `<div class="barrow" style="margin-top:8px"><button onclick="tdSave()" ${TD.busy ? 'disabled' : ''} title="${ttA('testudo.save_title')}">${tt('testudo.save')}</button></div>` : ''}`;
}
/* ---- the advanced part: the skeleton, and a look at what would be written ---- */
function tdOpts(){
  document.getElementById('tdOpts').innerHTML = `${tdWords() ? '' : `<h3>${tt('testudo.body')}</h3>
    <div class="barrow">${['auto', 'man', 'dwarf'].map(b => `<label class="chk"><input type="radio" name="td_body" ${TD.body === b ? 'checked' : ''} onchange="tdSet('body','${b}')"> ${tdWord[b]()}</label>`).join(' ')}</div>`}
    <div class="barrow" style="margin-top:12px"><button onclick="tdPlan(false)" ${TD.picks.size && !TD.busy && tdCan() ? '' : 'disabled'}>${tt('testudo.check')}</button></div>`;
}
/* ---- how it is done: every step with its file and its lines, for the unit shown ---- */
async function tdExplain(){
  const el = document.getElementById('tdHowTo'), mine = TD;
  if(!el || !TD.how) return;
  let r;
  const asked = mine.asked = {};
  el.innerHTML = `<div class="count">${tt('common.working')}</div>`;
  try{ r = await api.post('/api/testudo/explained', tdBody()); }catch(e){ r = {error: errText(e)}; }
  if(TD !== mine || mine.asked !== asked || !el.isConnected) return;
  const word = {ex_words: tt('testudo.step_ex_words'), ex_numbers: tt('testudo.step_ex_numbers'), ex_name: tt('testudo.step_ex_name'), moves: tt('testudo.step_moves'), model: tt('testudo.step_model'),
                spear: tt('testudo.step_spear'), wall: tt('testudo.step_wall'), own: tt('testudo.step_own'), second: tt('testudo.step_second'), second_shield: tt('testudo.step_second_shield'), start: tt('testudo.step_start'),
                settings: tt('testudo.step_settings'), script: tt('testudo.step_script')};
  mine.steps = r.steps || [];
  el.innerHTML = r.error ? `<div class="w-bad">${esc(r.error)}</div>` : `<div class="count">${tt('testudo.explained_note')}</div>${mine.steps.map((s, i) => `<div class="tdstep">
      <div><b>${i + 1}.</b> ${word[s.step]}</div><div class="tdfile"><code>${esc(s.file)}</code> <button onclick="tdCopy(${i})">${tt('testudo.copy')}</button></div><pre>${esc(s.code)}</pre></div>`).join('')}`;
}
async function tdCopy(i){
  try{ await navigator.clipboard.writeText(TD.steps[i].code); toast(tt('testudo.copied')); }catch(e){ toast(errText(e)); }
}
function tdSet(k, v){
  TD[k] = v;
  TD.plan = null;
  if(k === 'game'){ tdMarked(); TD.names.clear(); return tdRender(); }
  tdTop(); tdChips(); tdWide(); tdOpts(); tdFoot(); tdLook(); tdExplain();
}
function tdNum(k, el){
  const v = Math.max(0, Math.min(63, Math.round(+el.value || 0)));
  el.value = v; TD.num[k] = v; TD.plan = null; tdWide(); tdFoot();
}
function tdActs(){
  document.getElementById('tdActs').innerHTML = ['stand', 'march', 'form'].map(a =>
    `<button class="${TD.act === a ? 'primary' : ''}" onclick="TD.act='${a}';TD.t0=performance.now();tdActs()">${tdWord[a]()}</button>`).join('')
    + `<span class="count" style="margin-left:8px">${tt('testudo.drag')}</span>`;
}
const tdBody = extra => ({mod: TD.mod, units: [...TD.picks.keys()], picks: Object.fromEntries(TD.picks), names: Object.fromEntries(TD.names), unit: TD.shown,
                          ranks: Object.fromEntries([...TD.picks].map(([u, k]) => [u, k.ranks]).concat(TD.shown ? [[TD.shown, tdHas(tdUnit(TD.shown)).ranks || 2]] : [])), how: tdHow(), body: TD.body, sides: tdHow() === 'ex' && (!tdWords() || tdHas(tdUnit(TD.shown)).sides),
                          name: TD.name, missiles: Object.fromEntries(tdKeys().map(k => [k, TD.num[k]])), rules: TD.rule[tdHow()] || {}, ...extra});

/* ---- Install and Undo ---- */
function tdFoot(){
  const f = document.getElementById('tdFoot');
  if(!f) return;
  const p = TD.plan, d = TD.done, r = TD.r || {}, last = r.last, lost = last ? last.changed : [];
  f.innerHTML = `<div style="flex:1" class="count">${TD.busy ? esc(TD.busy) : TD.fail ? `<span class="w-bad">${esc(TD.fail)}</span>`
      : d ? `<span class="w-good">${esc(d)}</span>` : p ? `${ttN('testudo.plan_line', TD.picks.size, {clips: p.clips, size: homeSize(p.bytes)})}
        ${p.notes.map(n => `<div>${esc(n)}</div>`).join('')}<div title="${esc(p.files.join('\n'))}">${tt('testudo.plan_files', {files: esc(p.files.slice(0, 3).join(', '))})}</div>`
      : lost.length ? tt('testudo.undo_changed', {files: esc(lost.join(', '))}) : ''}</div>
    <button onclick="closeModal()">${tt('common.close')}</button>
    <button onclick="tdUndo()" ${last && !lost.length && !TD.busy ? '' : 'disabled'} title="${last ? ttA('testudo.undo_title', {when: last.when}) : ''}">${tt('testudo.undo')}</button>
    <button class="primary" onclick="tdPlan(true)" ${TD.picks.size && !TD.busy && tdCan() ? '' : 'disabled'}>${tt('testudo.write')}</button>`;
}
// one thing asked of the server: said while it runs, then what came of it. ``after`` gives the words for it when the mod was
// changed and read again: then the window is drawn anew
async function tdAsk(saying, url, body, after){
  const mine = TD;
  Object.assign(mine, {busy: saying, fail: '', done: ''});
  tdFoot();
  let r, said;
  try{
    r = await api.post(url, body);
    if(!r.error) mine.done = said = await after(r);
  }catch(e){ r = {error: errText(e)}; }
  mine.busy = '';
  if(r.error) mine.fail = r.error;
  if(TD !== mine || !tdHere()) return;
  if(said) tdRender(); else{ tdWide(); tdOpts(); tdFoot(); }
}
const tdSave = () => tdAsk(tt('testudo.writing'), '/api/testudo/settings', tdBody(), async () => { await tdLoadMod(); return tt('testudo.saved'); });
const tdUndo = () => tdAsk(tt('testudo.undoing'), '/api/undo', {id: TD.r.last.id}, async () => { await tdLoadMod(); return tt('testudo.undone'); });
function tdPlan(write){
  const mine = TD;
  if(!write) return tdAsk(tt('testudo.making'), '/api/testudo/plan', tdBody(), r => { mine.plan = r.plan; });
  return tdAsk(tt('testudo.writing'), '/api/testudo/apply', tdBody(), async () => {
    Object.assign(mine, {plan: null, shown: ''});
    mine.picks.clear();
    mine.names.clear();
    await tdLoadMod();
    return tdHow() === 'vanilla' ? tt('testudo.done_vanilla') : tt('testudo.done');
  });
}

/* ---- the preview ---- */
function tdMsg(t, bad, note){
  const m = document.getElementById('tdMsg');
  if(m) m.innerHTML = t ? `<span class="${bad ? 'w-bad' : ''}">${esc(t)}</span>${note ? `<div class="tdnote">${esc(note)}</div>` : ''}` : '';
}
async function tdLook(){
  if(!TD.shown){ TD.head = null; tdMsg(tt('testudo.pick_to_see')); tdDraw(); return; }
  const mine = TD, want = ++TD.seq;
  tdMsg(tt('testudo.making'));
  try{
    const res = await fetch('/api/testudo/preview', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(tdBody())});
    if(!res.ok) throw new Error(i18nFromServer(await res.json()).error);
    const buf = await res.arrayBuffer();
    if(TD !== mine || want !== TD.seq || !tdHere()) return;
    const n = new DataView(buf).getUint32(4, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, n)));
    head.mats = new Float32Array(buf, 8 + n, head.matrices / 4);
    const geo = v3Parse(buf.slice(8 + n + head.matrices));
    TD.head = head; TD.t0 = performance.now();
    tdLoad(geo, head);
    const seen = {unit: TD.shown, x: head.spacing[0], z: head.spacing[1]};
    tdMsg(head.dwarf ? tt('testudo.seen_dwarf', seen) : tt('testudo.seen_man', seen), false, head.bare && tt('testudo.seen_bare'));
    tdSkins(head.entry, want);
  }catch(e){
    if(TD !== mine || want !== TD.seq) return;
    TD.head = null; tdDraw(); tdMsg(errText(e), true);
  }
}
const TD_VERT = `
attribute vec3 aPos, aNormal; attribute vec2 aUv, aBone, aWeight;
uniform mat4 uProj, uView; uniform vec4 uBones[60]; uniform vec3 uAt;
varying vec3 vNormal; varying vec2 vUv;
void main(){
  ivec2 b = ivec2(aBone + 0.5) * 3;
  vec4 p = vec4(aPos, 1.0);
  vec4 r0 = uBones[b.x] * aWeight.x + uBones[b.y] * aWeight.y;
  vec4 r1 = uBones[b.x + 1] * aWeight.x + uBones[b.y + 1] * aWeight.y;
  vec4 r2 = uBones[b.x + 2] * aWeight.x + uBones[b.y + 2] * aWeight.y;
  vec3 w = vec3(dot(r0, p), dot(r1, p), dot(r2, p)) + uAt;
  w.x = -w.x;                      // the game's hand, as the model viewer has it
  vNormal = vec3(-dot(r0.xyz, aNormal), dot(r1.xyz, aNormal), dot(r2.xyz, aNormal));
  vUv = aUv;
  gl_Position = uProj * uView * vec4(w, 1.0);
}`;
// a function: V3_ENV is in viewer3d.js, which is loaded after this
const tdFrag = () => `
precision mediump float;
varying vec3 vNormal; varying vec2 vUv;
uniform sampler2D uMain, uAttach; uniform float uCase, uGround; uniform vec3 uKey, uEye;   // uCase: 0 no sheet, 1 one over both halves, 2 one a half, 3 a pair
${V3_ENV}
void main(){
  vec4 c = vec4(0.62, 0.60, 0.56, 1.0);
  if(uCase > 2.5) c = mod(floor(vUv.x), 2.0) < 0.5 ? texture2D(uMain, vUv) : texture2D(uAttach, vUv);
  else if(uCase > 1.5) c = texture2D(uMain, vUv);
  else if(uCase > 0.5) c = texture2D(uMain, vec2(vUv.x * 0.5, vUv.y));
  if(c.a < 0.35) discard;
  if(uGround > 0.5) c = vec4(0.40, 0.42, 0.34, 1.0);
  vec3 n = normalize(vNormal);
  vec3 light = v3Env(n) * 0.62 + vec3(1.0, 0.96, 0.90) * 0.55 * max(dot(n, normalize(uKey)), 0.0) + vec3(0.16) * max(dot(n, normalize(uEye)), 0.0);
  gl_FragColor = vec4(pow(clamp(c.rgb * light, 0.0, 1.0), vec3(0.78)), 1.0);
}`;
function tdStage(){
  const cv = document.getElementById('tdCanvas');
  const gl = glContext(cv, {antialias: true, preserveDrawingBuffer: true});
  const prog = gl && v3Program(gl, TD_VERT, tdFrag());
  if(!prog){ document.getElementById('tdMsg').innerHTML = glWhyHtml(); return; }
  gl.useProgram(prog);
  TD.gl = gl; TD.cv = cv; TD.a = {}; TD.u = {}; TD.mesh = null;
  for(const n of ['aPos', 'aNormal', 'aUv', 'aBone', 'aWeight']) TD.a[n] = gl.getAttribLocation(prog, n);
  for(const n of ['uProj', 'uView', 'uBones', 'uAt', 'uMain', 'uAttach', 'uCase', 'uGround', 'uKey', 'uEye']) TD.u[n] = gl.getUniformLocation(prog, n);
  gl.enable(gl.DEPTH_TEST);
  // the ground: one square, on a bone that does nothing
  TD.ground = tdBuffers({positions: new Float32Array([-9,0,-9, 9,0,-9, 9,0,9, -9,0,9]), normals: new Float32Array([0,1,0, 0,1,0, 0,1,0, 0,1,0]),
    uvs: new Float32Array(8), bones: new Float32Array(8), weights: new Float32Array([1,0, 1,0, 1,0, 1,0])});
  TD.ground.sets = [tdIndex(new Uint16Array([0,1,2, 0,2,3]))];
  let drag = null;
  cv.onpointerdown = e => { drag = [e.clientX, e.clientY]; cv.setPointerCapture(e.pointerId); };
  cv.onpointerup = () => { drag = null; };
  cv.onpointermove = e => {
    if(!drag) return;
    TD.yaw -= (e.clientX - drag[0]) * 0.01; TD.pitch = Math.max(-0.05, Math.min(1.45, TD.pitch + (e.clientY - drag[1]) * 0.008));
    drag = [e.clientX, e.clientY]; tdDraw();
  };
  cv.onwheel = e => { e.preventDefault(); TD.far = Math.max(0.35, Math.min(2, TD.far * (e.deltaY > 0 ? 1.1 : 0.9))); tdDraw(); };
  tdLook();
  const mine = TD, tick = () => { if(TD !== mine || TD.cv !== cv || !cv.isConnected) return; tdDraw(); requestAnimationFrame(tick); };
  requestAnimationFrame(tick);
}
function tdBuffers(m){
  const gl = TD.gl, make = d => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, d, gl.STATIC_DRAW); return b; };
  return {aPos: make(m.positions), aNormal: make(m.normals), aUv: make(m.uvs), aBone: make(m.bones), aWeight: make(m.weights)};
}
function tdIndex(list){
  const gl = TD.gl, b = gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, list, gl.STATIC_DRAW);
  return {b, n: list.length};
}
/* Six men put together the way the game does, a variant of each part and some
   of the optional ones, each once as he is and once with the other hand's kit. */
function tdLoad(geo, head){
  const w = new Float32Array(geo.weights);
  for(let i = 0; i < w.length; i += 2){ const s = w[i] + w[i + 1]; if(s < 0.01){ w[i] = 1; w[i + 1] = 0; } else { w[i] /= s; w[i + 1] /= s; } }
  const bones = Float32Array.from(geo.joints, j => head.table[j] || 0);
  TD.mesh = tdBuffers({positions: geo.positions, normals: geo.normals || new Float32Array(geo.positions.length), uvs: geo.uvs || new Float32Array(geo.vertices * 2), bones, weights: w});
  const parts = new Map();
  geo.groups.forEach(g => { const k = g.name.toLowerCase(); if(!parts.has(k)) parts.set(k, []); parts.get(k).push(g); });
  let seed = 7;
  const chance = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const one = right => [0, 1, 2, 3, 4, 5].map(() => {
    const out = [];
    parts.forEach((list, k) => {
      if(v3SlotHidden(k) || k.startsWith('primarypassive')) return;
      const other = k === 'shieldmirrored0' || k === 'primarymirrored0', his = k === 'shield0' || k === 'primaryactive0';
      if(right ? his && parts.has('shieldmirrored0') : other) return;
      if(list.every(g => g.optional) && !k.startsWith('helmet') && !k.startsWith('shield') && !head.held.includes(k) && chance() < 0.4) return;
      const g = list[Math.floor(chance() * list.length)];
      out.push(geo.indices.subarray(g.start, g.start + g.count));
    });
    const all = new Uint16Array(out.reduce((s, x) => s + x.length, 0));
    let at = 0;
    for(const x of out){ all.set(x, at); at += x.length; }
    return tdIndex(all);
  });
  TD.mesh.sets = one(false); TD.mesh.right = one(true);
  TD.sheets = {kind: 0};
}
async function tdSkins(entry, want){
  let info;
  try{ info = await api.get(`/api/model?mod=${enc(TD.mod)}&entry=${enc(entry)}`); }catch(e){ return; }
  const skin = (info.skins || []).find(s => s.exists);
  if(!TD || want !== TD.seq || !skin) return;
  const get = rel => new Promise(ok => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = `/model_texture?mod=${enc(TD.mod)}&rel=${enc(rel)}`; });
  const same = !skin.attach || skin.attach.toLowerCase() === skin.rel.toLowerCase();
  const [a, b] = await Promise.all([get(skin.rel), same || !skin.attach_exists ? null : get(skin.attach)]);
  if(!TD || want !== TD.seq || !tdHere() || !a) return;
  const gl = TD.gl, put = img => {
    const c = document.createElement('canvas'), t = gl.createTexture();
    c.width = c.height = 1024; c.getContext('2d').drawImage(img, 0, 0, 1024, 1024);
    gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, c); gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    return t;
  };
  TD.sheets = {kind: b ? 3 : skin.attach ? 2 : 1, a: put(a), b: b ? put(b) : null};
  tdDraw();
}
// which clip a man plays and at what frame: 20 frames a second, each a little out of step
function tdNow(head, at, lag){
  const t = Math.max(0, (performance.now() - (TD.t0 || 0)) / 50), clip = n => head.clips[head.use[n][at] || head.use[n].rest];
  if(TD.act !== 'form'){ const c = clip(TD.act); return [c, (t + lag) % (c.frames - 1)]; }
  const f = clip('form'), s = clip('stand'), n = (t % 110) - 12 - lag;
  return n < 0 ? [f, 0] : n < f.frames - 1 ? [f, n] : [s, (n - f.frames + 1) % (s.frames - 1)];
}
function tdDraw(){
  if(!TD || !TD.gl || !tdHere()) return;
  const gl = TD.gl, cv = TD.cv, u = TD.u, wide = cv.clientWidth, high = cv.clientHeight, dpr = Math.min(2, window.devicePixelRatio || 1);
  if(cv.width !== Math.round(wide * dpr) || cv.height !== Math.round(high * dpr)){ cv.width = Math.round(wide * dpr); cv.height = Math.round(high * dpr); }
  gl.viewport(0, 0, cv.width, cv.height); gl.clearColor(0.35, 0.39, 0.43, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  const h = TD.head, k = h ? h.tall : 1, back = h ? (h.ranks - 1) * h.spacing[1] / 2 : 0, d = 8.6 * k * TD.far;
  const at = [0, 0.85 * k, -back], eye = [at[0] + d * Math.cos(TD.pitch) * Math.sin(TD.yaw), at[1] + d * Math.sin(TD.pitch), at[2] + d * Math.cos(TD.pitch) * Math.cos(TD.yaw)];
  gl.uniformMatrix4fv(u.uProj, false, v3Perspective(0.6, wide / Math.max(1, high), 0.1, 60));
  gl.uniformMatrix4fv(u.uView, false, v3LookAt(eye, at, [0, 1, 0]));
  gl.uniform3f(u.uKey, 0.5, 0.9, 0.6); gl.uniform3f(u.uEye, eye[0] - at[0], eye[1] - at[1], eye[2] - at[2]);
  gl.uniform1i(u.uMain, 0); gl.uniform1i(u.uAttach, 1);
  const bind = m => { for(const n in TD.a){ const l = TD.a[n]; if(l < 0) continue; gl.bindBuffer(gl.ARRAY_BUFFER, m[n]); gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, n === 'aPos' || n === 'aNormal' ? 3 : 2, gl.FLOAT, false, 0, 0); } };
  const draw = s => { gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, s.b); gl.drawElements(gl.TRIANGLES, s.n, gl.UNSIGNED_SHORT, 0); };
  const still = new Float32Array(240);
  for(let b = 0; b < 20; b++){ still[b * 12] = still[b * 12 + 5] = still[b * 12 + 10] = 1; }
  gl.uniform4fv(u.uBones, still); gl.uniform3f(u.uAt, 0, 0, 0); gl.uniform1f(u.uGround, 1); gl.uniform1f(u.uCase, 0);
  bind(TD.ground); draw(TD.ground.sets[0]);
  if(!h || !TD.mesh) return;
  gl.uniform1f(u.uGround, 0); gl.uniform1f(u.uCase, TD.sheets.kind);
  if(TD.sheets.a){ gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, TD.sheets.b || TD.sheets.a); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, TD.sheets.a); }
  bind(TD.mesh);
  const m = new Float32Array(240), rows = ['front', 'second', 'third'];
  for(let r = 0; r < h.ranks; r++) for(let q = 0; q < h.files; q++){
    const n = r * h.files + q, use = h.use.stand, side = q === 0 && use.left ? 'left' : q === h.files - 1 && use.right ? 'right' : '';
    const place = side && r ? side : rows[r] || 'rest';
    const [c, f] = tdNow(h, place, (n * 7) % 5 * 0.6), lo = Math.floor(f), w = f - lo, a = c.start + lo * 240, z = c.start + Math.min(lo + 1, c.frames - 1) * 240;
    for(let i = 0; i < 240; i++) m[i] = h.mats[a + i] * (1 - w) + h.mats[z + i] * w;
    gl.uniform4fv(u.uBones, m); gl.uniform3f(u.uAt, (q - (h.files - 1) / 2) * h.spacing[0], 0, -r * h.spacing[1]);
    const sets = place === 'right' ? TD.mesh.right : TD.mesh.sets;
    draw(sets[(n * 5 + r) % sets.length]);
  }
}
