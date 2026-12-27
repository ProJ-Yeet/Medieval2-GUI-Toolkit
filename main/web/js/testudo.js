/* testudo.js - a shield wall and a roof of shields for the units picked

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it.

   Opened from Home's mod card (a beta feature). Left the units, each with its
   card and two ranks of shields or three to choose from; right the unit in it, what is
   chosen, and everything else folded under Advanced: how it is had is taken
   from what the mod runs on. The page works nothing out: unittransfer/testudo.py
   makes the clips and lays them out, and this draws them (tdDraw). What it
   writes is one job in the Log, and Undo here takes the newest one back. */
let TD = null;   // {mod, r, ranks: Map(unit -> 2 or 3), names: Map(unit -> what its button says), shown, how, body, sides, name, num, rule, adv, act, geo, head, ...}

const TD_WAYS = ['vanilla', 'eop_new', 'eop_wall', 'ex'];
// what else every testudo of a mod shares (testudo.py, RULES): what the men are worth in it, and the AI's use of it
const TD_RULES = {eop_new: ['clone_morale', 'clone_cavalry', 'clone_fear_foot', 'clone_fear_horse'], ex: ['charge_deaths', 'melee_defence']};
const TD_AI = {eop_new: ['ai_uses_it', 'hold_light', 'hold_heavy']};
const TD_NUMS = {eop_new: ['phalanx_missiles'], eop_wall: ['shield_wall_missiles'],
                 ex: ['sides_flank', 'sides_top', 'roof_flank', 'roof_top']};

// each ID written out, so the catalogue check can see that the page asks for it
const tdWord = {
  2: () => [tt('testudo.ranks_2'), ttA('testudo.ranks_2_note')], 3: () => [tt('testudo.ranks_3'), ttA('testudo.ranks_3_note')],
  vanilla: () => [tt('testudo.way_vanilla'), tt('testudo.way_vanilla_note'), tt('testudo.runs_vanilla')], eop_new: () => [tt('testudo.way_eop_new'), tt('testudo.way_eop_new_note'), tt('testudo.runs_eop_new')],
  eop_wall: () => [tt('testudo.way_eop_wall'), tt('testudo.way_eop_wall_note'), tt('testudo.runs_eop_wall')], ex: () => [tt('testudo.way_ex'), tt('testudo.way_ex_note'), tt('testudo.runs_ex')],
  phalanx_missiles: () => tt('testudo.num_phalanx_missiles'), shield_wall_missiles: () => tt('testudo.num_shield_wall_missiles'),
  sides_flank: () => tt('testudo.num_sides_flank'), sides_top: () => tt('testudo.num_sides_top'),
  roof_flank: () => tt('testudo.num_roof_flank'), roof_top: () => tt('testudo.num_roof_top'),
  ai_uses_it: () => tt('testudo.rule_ai'), hold_light: () => tt('testudo.rule_hold_light'), hold_heavy: () => tt('testudo.rule_hold_heavy'),
  clone_morale: () => tt('testudo.rule_clone_morale'), clone_cavalry: () => tt('testudo.rule_clone_cavalry'),
  clone_fear_foot: () => tt('testudo.rule_clone_fear_foot'), clone_fear_horse: () => tt('testudo.rule_clone_fear_horse'),
  charge_deaths: () => tt('testudo.rule_charge_deaths'), melee_defence: () => tt('testudo.rule_melee_defence'),
  auto: () => tt('testudo.body_auto'), man: () => tt('testudo.body_man'), dwarf: () => tt('testudo.body_dwarf'),
  stand: () => tt('testudo.act_stand'), march: () => tt('testudo.act_march'), form: () => tt('testudo.act_form')};

async function tdOpen(mod){
  TD = {mod, r: null, ranks: new Map(), names: new Map(), shown: '', how: 'vanilla', body: 'auto', sides: false, name: '', num: {}, rule: {}, act: 'stand',
        adv: false, yaw: 0.75, pitch: 0.28, far: 1, plan: null, busy: '', seq: 0};
  document.getElementById('modal').className = 'modal wide';
  document.getElementById('overlay').classList.add('open');
  tdRender();
  const mine = TD;
  await tdLoadMod();
  if(TD !== mine) return;
  if(!mine.r.error){
    mine.how = mine.r.ex_engine ? 'ex' : mine.r.eop ? 'eop_new' : 'vanilla';
    mine.sides = mine.how === 'ex';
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
  const at = u => u.has ? 0 : u.why ? 2 : 1;
  r.units.sort((a, b) => at(a) - at(b));         // those that have one, those that can, the rest
  for(const k in r.missiles) mine.num[k] = {...r.missiles[k]};
  for(const way in r.rules) mine.rule[way] = Object.fromEntries(Object.entries(r.rules[way]).map(([k, x]) => [k, x.value]));
}
const tdHere = () => !!TD && !!document.getElementById('tdBody');
const tdCan = how => how === 'vanilla' || (how === 'ex' ? !!TD.r.ex_engine : !!TD.r.eop);
const tdUnit = type => TD.r.units.find(u => u.type === type) || {type, name: type};

/* ---- the window ---- */
function tdRender(){
  if(!TD) return;
  const r = TD.r;
  document.getElementById('modal').innerHTML = `<h2>${tt('testudo.title', {mod: esc(TD.mod)})}</h2>
    <div class="mbody" id="tdBody">${!r ? `<div class="count">${tt('common.reading')}</div>`
      : r.error ? `<div class="w-bad">${esc(r.error)}</div>` : !r.packs ? `<div class="w-warn">${tt('testudo.no_packs')}</div>` : `
      <div class="tdgrid">
        <div>${upkHtml('testudo', r.units, {oneKind: true, mod: TD.mod, current: TD.shown, onPick: tdShow, name: u => u.name, sub: tdSub, end: tdEnd,
            off: u => u.has || u.why, facName: f => facTwoNames(f, r.faction_names[f]), hide: u => !u.has && u.why, hideLabel: tt('testudo.show_all')})}</div>
        <div>
          <div class="tdstage"><canvas id="tdCanvas"></canvas><div class="tdmsg" id="tdMsg"></div></div>
          <div class="barrow" id="tdActs" style="margin-top:7px"></div>
          <div class="tdbox"><h3>${tt('testudo.chosen')}</h3><div class="tdchips" id="tdChips"></div><div class="count" id="tdRuns"></div></div>
          <details class="tdbox" ${TD.adv ? 'open' : ''} ontoggle="TD.adv=this.open"><summary>${tt('testudo.advanced')}</summary><div id="tdOpts"></div></details>
        </div>
      </div>`}</div>
    <div class="foot" id="tdFoot"></div>`;
  if(r && !r.error && r.packs){ tdChips(); tdOpts(); tdActs(); tdStage(); }
  tdFoot();
}
function tdSub(u){
  const all = (u.factions || []).filter(f => f !== 'slave').map(f => TD.r.faction_names[f] || f), facs = all.slice(0, 3).map(esc).join(', ');
  return [u.name !== u.type ? esc(u.type) : '', all.length > 3 ? tt('testudo.and_more', {names: facs, count: all.length - 3}) : facs,
          u.shield ? tt('testudo.shield', {n: u.shield}) : ''].filter(Boolean).join(' · ');
}
function tdEnd(u){
  if(u.has) return `<span class="w-good">${tt('testudo.has')}</span>`;
  if(u.why) return `<span class="count">${esc(u.why)}</span>`;
  return `<div class="tdkinds">${[2, 3].map(k => `<button class="${TD.ranks.get(u.type) === k ? 'on' : ''}" title="${tdWord[k]()[1]}"
    onclick="event.stopPropagation();tdPick('${q1(esc(u.type))}',${k})">${tdWord[k]()[0]}</button>`).join('')}</div>`;
}
// the rows stay where they are: only what is marked in them changes
function tdMark(){
  const o = UPK.get('testudo');
  if(o) o.opts.current = TD.shown;
  document.querySelectorAll('#upk_testudo .upkrow').forEach(el => {
    el.classList.toggle('sel', el.dataset.u === TD.shown);
    el.querySelectorAll('.tdkinds button').forEach((b, i) => b.classList.toggle('on', TD.ranks.get(el.dataset.u) === i + 2));
  });
}
function tdShow(type){ TD.shown = type; tdMark(); tdLook(); }
function tdPick(type, ranks){
  if(TD.busy) return;
  if(TD.ranks.get(type) === ranks) TD.ranks.delete(type); else TD.ranks.set(type, ranks);
  TD.plan = null; TD.done = TD.fail = '';
  tdChips(); tdFoot(); tdShow(type);
}
function tdChips(){
  // a name for each on M2TWEOP; M2EX has one for all of them; Spear Wall keeps the game's
  const name = (v, unit) => `<input data-u="${esc(unit)}" value="${esc(v || '')}" maxlength="40" placeholder="${TD.how === 'ex' ? esc(TD.r.name_ex) : ttA('testudo.default_name')}" oninput="tdName(this)">`;
  const each = TD.how.startsWith('eop'), n = TD.ranks.size;
  document.getElementById('tdChips').innerHTML = n ? [...TD.ranks].map(([t, k]) => `<div class="tdchip"><b>${esc(tdUnit(t).name)}</b> ${tdWord[k]()[0]}
      ${each ? `<label>${tt('testudo.name')} ${name(TD.names.get(t), t)}</label>` : ''}
      <button title="${ttA('testudo.take_off')}" onclick="tdPick('${q1(esc(t))}',${k})">×</button></div>`).join('')
      + (TD.how === 'ex' ? `<label class="tdname">${tt('testudo.name_all')} ${name(TD.name, '')}</label>` : '')
    : `<span class="count">${tt('testudo.none_picked')}</span>`;
  document.getElementById('tdRuns').innerHTML = tdWord[TD.how]()[2];
}

function tdName(el){
  if(el.dataset.u) TD.names.set(el.dataset.u, el.value); else TD.name = el.value;
  TD.plan = null;
}

/* ---- the advanced part: what the formation is worth, the AI, how it is had ---- */
function tdNeeds(how){
  const ok = tdCan(how);
  const what = how === 'vanilla' ? tt('testudo.needs_none') : how === 'ex'
    ? (ok ? tt('testudo.needs_ex_found', {name: esc(TD.r.ex_engine)}) : tt('testudo.needs_ex'))
    : (ok ? tt('testudo.needs_eop_found') : tt('testudo.needs_eop'));
  return `<span class="needs ${ok ? 'w-good' : 'w-warn'}">${what}</span>`;
}
function tdNumHtml(){
  const keys = TD_NUMS[TD.how];
  if(!keys) return `<div class="count">${tt('testudo.arrows_fixed')}</div>`;
  const n = TD.num[TD.how] || {};
  return `<div class="tdnums">${keys.filter(k => TD.sides || !k.startsWith('sides_')).map(k =>
      `<label><span>${tdWord[k]()}</span><input type="number" min="0" max="63" value="${n[k]}" onchange="tdNum('${k}',this)"></label>`).join('')}</div>
    <div class="count">${TD.how === 'ex' ? tt('testudo.arrows_ex') : TD.how === 'eop_new' ? tt('testudo.arrows_spear') : tt('testudo.arrows_wall')}</div>`;
}
/* Only what this game can do, so an M2EX build that reads one number of the
   two is shown one. A rule from 0 to 1 is a tick. */
function tdRuleHtml(list){
  const has = TD.r.rules[TD.how] || {}, v = TD.rule[TD.how] || {}, keys = (list[TD.how] || []).filter(k => has[k]);
  return keys.map(k => has[k].most === 1
    ? `<label class="chk"><input type="checkbox" ${v[k] ? 'checked' : ''} onchange="tdRule('${k}',this)"> ${tdWord[k]()}</label>`
    : `<div class="tdnums"><label><span>${tdWord[k]()}</span><input type="number" min="${has[k].least}" max="${has[k].most}" value="${v[k]}"
        ${k.startsWith('hold_') && !v.ai_uses_it ? 'disabled' : ''} onchange="tdRule('${k}',this)"></label></div>`).join('');
}
function tdRule(k, el){
  const has = TD.r.rules[TD.how][k];
  if(el.type === 'checkbox'){ TD.rule[TD.how][k] = el.checked ? 1 : 0; tdOpts(); }
  else{ const v = Math.max(has.least, Math.min(has.most, Math.round(+el.value || 0))); el.value = v; TD.rule[TD.how][k] = v; }
  TD.plan = null; tdFoot();
}
// the mod has a testudo that way already, so the numbers can be written with no unit picked
const tdSaves = () => (TD.r && TD.r.used || []).includes(TD.how) && TD.how !== 'vanilla';
function tdOpts(){
  const ai = tdRuleHtml(TD_AI), worth = tdRuleHtml(TD_RULES);
  document.getElementById('tdOpts').innerHTML = `<h3>${tt('testudo.stats')}</h3>${tdNumHtml()}${worth}
      ${worth ? `<div class="count">${TD.how === 'ex' ? tt('testudo.rules_ex') : tt('testudo.rules_eop')}</div>` : ''}
    ${ai ? `<h3>${tt('testudo.ai')}</h3>${ai}` : ''}
    ${tdSaves() ? `<div class="barrow" style="margin-top:8px"><button onclick="tdSave()" ${TD.busy ? 'disabled' : ''} title="${ttA('testudo.save_title')}">${tt('testudo.save')}</button></div>` : ''}
    <h3>${tt('testudo.how')}</h3>
    ${TD_WAYS.map(w => `<label class="tdway${TD.how === w ? ' on' : ''}${tdCan(w) ? '' : ' off'}">
      <input type="radio" name="td_how" ${TD.how === w ? 'checked' : ''} ${tdCan(w) ? '' : 'disabled'} onchange="tdSet('how','${w}')">
      <b>${tdWord[w]()[0]}</b> <span class="count">${tdWord[w]()[1]}</span>${tdNeeds(w)}</label>`).join('')}
    ${TD.how === 'ex' ? `<label class="chk" title="${ttA('testudo.sides_title')}"><input type="checkbox" ${TD.sides ? 'checked' : ''}
      onchange="tdSet('sides',this.checked)"> ${tt('testudo.sides')} <span class="count">${tt('testudo.sides_note')}</span></label>` : ''}
    <h3>${tt('testudo.body')}</h3>
    <div class="barrow">${['auto', 'man', 'dwarf'].map(b => `<label class="chk"><input type="radio" name="td_body" ${TD.body === b ? 'checked' : ''} onchange="tdSet('body','${b}')"> ${tdWord[b]()}</label>`).join(' ')}</div>
    <div class="barrow" style="margin-top:12px"><button onclick="tdPlan(false)" ${TD.ranks.size && !TD.busy ? '' : 'disabled'}>${tt('testudo.check')}</button></div>`;
}
function tdSet(k, v){
  TD[k] = v;
  if(k === 'how') TD.sides = v === 'ex';
  TD.plan = null;
  tdChips(); tdOpts(); tdFoot(); tdLook();
}
function tdNum(k, el){
  const v = Math.max(0, Math.min(63, Math.round(+el.value || 0)));
  el.value = v; TD.num[TD.how][k] = v; TD.plan = null; tdFoot();
}
function tdActs(){
  document.getElementById('tdActs').innerHTML = ['stand', 'march', 'form'].map(a =>
    `<button class="${TD.act === a ? 'primary' : ''}" onclick="TD.act='${a}';TD.t0=performance.now();tdActs()">${tdWord[a]()}</button>`).join('')
    + `<span class="count" style="margin-left:8px">${tt('testudo.drag')}</span>`;
}
const tdBody = extra => ({mod: TD.mod, units: [...TD.ranks.keys()], ranks: Object.fromEntries(TD.ranks), names: Object.fromEntries(TD.names), unit: TD.shown, how: TD.how, body: TD.body, sides: TD.sides,
                          name: TD.name, missiles: TD.num[TD.how] || {}, rules: TD.rule[TD.how] || {}, ...extra});

/* ---- Install and Undo ---- */
function tdFoot(){
  const f = document.getElementById('tdFoot');
  if(!f) return;
  const p = TD.plan, d = TD.done, r = TD.r || {}, last = r.last, lost = last ? last.changed : [];
  f.innerHTML = `<div style="flex:1" class="count">${TD.busy ? esc(TD.busy) : TD.fail ? `<span class="w-bad">${esc(TD.fail)}</span>`
      : d ? `<span class="w-good">${esc(d)}</span>` : p ? `${ttN('testudo.plan_line', TD.ranks.size, {clips: p.clips, size: homeSize(p.bytes)})}
        ${p.notes.map(n => `<div>${esc(n)}</div>`).join('')}<div title="${esc(p.files.join('\n'))}">${tt('testudo.plan_files', {files: esc(p.files.slice(0, 3).join(', '))})}</div>`
      : lost.length ? tt('testudo.undo_changed', {files: esc(lost.join(', '))}) : ''}</div>
    <button onclick="closeModal()">${tt('common.close')}</button>
    <button onclick="tdUndo()" ${last && !lost.length && !TD.busy ? '' : 'disabled'} title="${last ? ttA('testudo.undo_title', {when: last.when}) : ''}">${tt('testudo.undo')}</button>
    <button class="primary" onclick="tdPlan(true)" ${TD.ranks.size && !TD.busy ? '' : 'disabled'}>${tt('testudo.write')}</button>`;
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
  if(said) tdRender(); else{ tdOpts(); tdFoot(); }
}
const tdSave = () => tdAsk(tt('testudo.writing'), '/api/testudo/settings', tdBody(), async () => { await tdLoadMod(); return tt('testudo.saved'); });
const tdUndo = () => tdAsk(tt('testudo.undoing'), '/api/undo', {id: TD.r.last.id}, async () => { await tdLoadMod(); return tt('testudo.undone'); });
function tdPlan(write){
  const mine = TD;
  if(!write) return tdAsk(tt('testudo.making'), '/api/testudo/plan', tdBody(), r => { mine.plan = r.plan; });
  return tdAsk(tt('testudo.writing'), '/api/testudo/apply', tdBody(), async () => {
    Object.assign(mine, {plan: null, shown: ''});
    mine.ranks.clear();
    mine.names.clear();
    await tdLoadMod();
    return mine.how === 'vanilla' ? tt('testudo.done_vanilla') : tt('testudo.done');
  });
}

/* ---- the preview ---- */
function tdMsg(t, bad){
  const m = document.getElementById('tdMsg');
  if(m) m.innerHTML = t ? `<span class="${bad ? 'w-bad' : ''}">${esc(t)}</span>` : '';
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
    tdMsg(head.dwarf ? tt('testudo.seen_dwarf', seen) : tt('testudo.seen_man', seen));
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
      if(list.every(g => g.optional) && !k.startsWith('helmet') && !k.startsWith('shield') && chance() < 0.4) return;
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
