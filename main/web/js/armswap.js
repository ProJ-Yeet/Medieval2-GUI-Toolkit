/* =========================================================================
   Weapon swap (138): a weapon from one model into another's hands
   (weaponswap.py). The soldier is a unit of the mod picked at the top of the
   page, the weapon any unit's of any mod; the viewer beside the choices shows
   the result, made in the Armory's own folder, before anything is written.
   ========================================================================= */

function aws(){
  const blank = {mod: state.src, body: '', entry: '', from_mod: state.src, gun: '', from_entry: '', weapon: '',
                 sidearm: 'auto', shields: 'auto', carried: true, hide: [], choice: 'new', name: '', nameAuto: true,
                 new_type: '', new_name: '', newAuto: true, stats: true, sounds: true,
                 pick: 'body', data: {}, donor: null, own: null, look: null, plan: null, err: '', perr: '', busy: '', done: ''};
  const s = state.armSwap = state.armSwap && state.armSwap.mod === state.src ? state.armSwap : blank;
  return s;
}
/* A mod's units, as the unit picker lists them, and the entries it has. */
async function awsUnits(mod){
  const s = aws();
  if(!s.data[mod]) s.data[mod] = await api.get('/api/armory/templates?mod=' + enc(mod));
  return s.data[mod];
}
const awsUnit = (mod, type) => ((aws().data[mod] || {}).units || []).find(u => u.type === type);
/* What a man of the unit looks like, first: his armour models, else his soldier line's. */
const awsModels = u => [...new Set([...(u.ug || []), u.soldier].filter(Boolean).map(m => m.toLowerCase()))];
const awsMade = s => s.entry && s.from_entry;

async function awsOpen(){
  const s = aws();
  document.getElementById('modal').className = 'modal wide';
  modal.innerHTML = `<div class="armexp aws">
    <h3>${tt('armory.swap_title')}</h3>
    <div class="armexpmod"><div class="armexpmodmain" id="awsCtl"></div>
      <div class="awsside"><div id="awsFit"></div><div class="armexpv3" id="awsView"></div></div></div>
    <div class="armimpfoot"><span class="count" id="awsBusy"></span><span style="flex:1"></span>
      <button onclick="closeModal()">${tt('common.close')}</button></div></div>`;
  overlay.classList.add('open');
  s.look = null; s.done = '';
  awsBusy(tt('armory.reading'));
  try{
    if(!ARM.mods) ARM.mods = (await api.get('/api/mods')).map(m => m.name);
    await awsUnits(s.mod); await awsUnits(s.from_mod);
  }catch(e){ s.err = errText(e); }
  awsBusy('');
  awsPaint();
  if(awsMade(s)) awsLook();
}
function awsBusy(text){ aws().busy = text; const el = document.getElementById('awsBusy'); if(el) el.textContent = text; }
/* He stands as the weapon's own men do, so a grip that is wrong shows at once. */
function awsIdle(){
  const rows = ((v3AnimSk() || {}).actions || []).filter(r => r.playable);
  const row = rows.find(r => /stand.*idle|idle/i.test(r.action)) || rows[0];
  if(row) v3AnimPick(v3AnimKey(row));
}
/* The dialog has gone: the viewer's canvas goes with it. */
function awsDrop(){
  if(typeof v3 !== 'undefined' && v3 && v3.host === 'awsView') v3Unmount();
}

async function awsPick(side, type){
  const s = aws(), body = side === 'body', u = awsUnit(body ? s.mod : s.from_mod, type);
  if(!u) return;
  s[body ? 'body' : 'gun'] = type;
  s.pick = body && !s.gun ? 'gun' : '';
  await awsModel(side, awsModels(u)[0]);
}
async function awsModel(side, entry){
  const s = aws(), body = side === 'body';
  s[body ? 'entry' : 'from_entry'] = entry;
  if(body) s.hide = []; else s.weapon = '';
  s[body ? 'own' : 'donor'] = null;
  s.err = '';
  awsNames();
  awsPaint();
  try{
    const got = await api.get(`/api/armory/swap/parts?mod=${enc(body ? s.mod : s.from_mod)}&entry=${enc(entry)}`);
    if(s[body ? 'entry' : 'from_entry'] !== entry) return;
    s[body ? 'own' : 'donor'] = got;
    if(!body){ const w = got.weapons.find(x => x.role === 'primary') || got.weapons[0]; s.weapon = w ? w.index : ''; }
  }catch(e){ s.err = errText(e); }
  awsPaint();
  awsLook();
}
/* The names follow the choices until the user types their own. */
function awsNames(){
  const s = aws(), taken = (s.data[s.mod] || {});
  if(!awsMade(s)) return;
  if(s.nameAuto){
    const stem = `${s.entry}_${s.from_entry}`.replace(/[^a-z0-9_\-]/g, '_');
    s.name = armExpFreeName(stem, taken.entries || []);
  }
  if(s.newAuto && s.body){
    s.new_type = armExpFreeName(`${s.body} ${s.gun}`.trim(), (taken.units || []).map(u => u.type));
    s.new_name = s.new_type;
  }
}
/* A choice that changes the model draws it again; one that does not only drops the plan. */
function awsSet(k, v, still){
  const s = aws();
  s[k] = v; s.plan = null; s.done = s.perr = '';
  if(k === 'name') s.nameAuto = false;
  if(k === 'new_type' || k === 'new_name') s.newAuto = false;
  if(still === 'typed') return;
  awsPaint();
  if(!still) awsLook();
}
function awsHide(part, on){
  const s = aws();
  awsSet('hide', on ? [...new Set([...s.hide, part])] : s.hide.filter(x => x !== part));
}
async function awsFrom(mod){
  const s = aws();
  Object.assign(s, {from_mod: mod, gun: '', from_entry: '', weapon: '', donor: null, look: null, plan: null, pick: 'gun'});
  awsDrop();
  awsBusy(tt('armory.reading'));
  try{ await awsUnits(mod); }catch(e){ s.err = errText(e); }
  awsBusy('');
  awsPaint();
}

function awsReq(){
  const s = aws(), body = awsUnit(s.mod, s.body), gun = awsUnit(s.from_mod, s.gun);
  return {mod: s.mod, entry: s.entry, from_mod: s.from_mod, from_entry: s.from_entry, weapon: s.weapon,
          moves: gun ? gun.soldier.toLowerCase() : '', like: s.gun, skin: body ? (body.factions[0] || '') : '',
          sidearm: s.sidearm, shields: s.shields, carried: s.carried, hide: s.hide,
          choice: s.choice, name: s.name.trim().toLowerCase(), unit: s.body, new_type: s.new_type.trim(), new_name: s.new_name.trim(),
          stats: s.stats, sounds: s.sounds};
}
/* A refusal comes back as an answer with `error` in it. */
async function awsPost(what){
  const r = await api.post('/api/armory/swap/' + what, awsReq());
  if(r.error) throw new Error(r.error);
  return r;
}
let awsSeq = 0;
async function awsLook(){
  const s = aws(), seq = ++awsSeq;
  if(!awsMade(s) || s.weapon === '') return;
  awsBusy(tt('armory.swap_making'));
  let got = null, err = '';
  try{ got = await awsPost('look'); }catch(e){ err = errText(e); }
  if(seq !== awsSeq) return;
  awsBusy('');
  s.look = got; s.err = err;
  awsSaid();
  if(!document.getElementById('awsView')) return;
  awsDrop();
  if(got) await v3MountLoose('awsView', 'folder:' + got.folder, got.mesh);
}
async function awsGo(write){
  const s = aws();
  if(s.busy) return;
  s.perr = ''; s.done = '';
  awsBusy(tt(write ? 'armory.swap_writing' : 'armory.swap_planning'));
  awsSaid();
  try{
    if(!write || !s.plan) s.plan = await awsPost('plan');
    if(write && s.plan.ok){
      const out = await awsPost('apply');
      s.done = out.unit ? tt('armory.swap_done_unit', {entry: out.entry, unit: out.unit}) : tt('armory.swap_done', {entry: out.entry});
      s.plan = null; s.nameAuto = s.newAuto = true;
      delete s.data[s.mod];
      await awsUnits(s.mod);
      awsNames();
      toast(s.done, 6000);
    }
  }catch(e){ s.perr = errText(e); }
  awsBusy('');
  awsPaint();
}

function awsSideHtml(side){
  const s = aws(), body = side === 'body', mod = body ? s.mod : s.from_mod, type = body ? s.body : s.gun, entry = body ? s.entry : s.from_entry;
  const u = awsUnit(mod, type), models = u ? awsModels(u) : [], open = s.pick === side || !u;
  return `${body ? '' : `<div class="armexprow"><label>${tt('armory.swap_from_mod')}<select id="awsFromMod" onchange="awsFrom(this.value)">${(ARM.mods || []).map(m =>
      `<option${m === mod ? ' selected' : ''}>${esc(m)}</option>`).join('')}</select></label></div>`}
    <div class="armexprow">${u ? `<img class="armexpunitcard" onerror="iconRetry(this)" src="${iconUrl(mod, type, 'card')}" alt=""><span class="armexpunit">${esc(type)}</span>`
      : `<span class="count">${tt('armory.exp_unit_none')}</span>`}
      ${u ? `<button class="mini${open ? ' on' : ''}" onclick="aws().pick=aws().pick==='${side}'?'':'${side}';awsPaint()">${tt('armory.exp_unit_change')}</button>` : ''}
      ${models.length > 1 ? `<label>${tt('armory.swap_model')}<select onchange="awsModel('${side}',this.value)">${models.map(m =>
        `<option${m === entry ? ' selected' : ''}>${esc(m)}</option>`).join('')}</select></label>` : ''}
      ${!body && s.donor && s.donor.weapons.length ? `<label>${tt('armory.swap_part')}<select id="awsWeapon" onchange="awsSet('weapon',+this.value)">${s.donor.weapons.map(w =>
        `<option value="${w.index}"${w.index === s.weapon ? ' selected' : ''}>${esc(w.name)} (${esc(tt(w.role === 'primary' ? 'armory.swap_first' : 'armory.swap_second'))})</option>`).join('')}</select></label>` : ''}
      ${!body && s.donor && !s.donor.weapons.length ? `<span class="armexpwarn">${tt('armory.swap_no_weapon')}</span>` : ''}</div>
    ${open ? `<div class="armexppick awspick">${upkHtml('aws_' + side, (s.data[mod] || {}).units || [], {tiles: true, mod, current: type, onPick: t => awsPick(side, t)})}</div>` : ''}`;
}
function awsPaint(){
  const el = document.getElementById('awsCtl'), s = aws();
  if(!el) return;
  const sel = (k, rows, still) => `<select id="aws_${k}" onchange="awsSet('${k}',this.value${still ? ",'still'" : ''})">${rows.map(([v, t]) =>
    `<option value="${v}"${s[k] === v ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select>`;
  const box = (k, label, still) => `<label class="armcheck"><input type="checkbox"${s[k] ? ' checked' : ''} onchange="awsSet('${k}',this.checked${still ? ",'still'" : ''})"> ${label}</label>`;
  const radio = (v, label) => `<label class="armcheck armexpchoice"><input type="radio" name="awsChoice"${s.choice === v ? ' checked' : ''} onchange="awsSet('choice','${v}','still')"> ${label}</label>`;
  const text = (k, label, cls) => `<label>${label}<input class="${cls || ''}" value="${esc(s[k])}" oninput="awsSet('${k}',this.value,'typed')"></label>`;
  let h = armExpSec('swap_body', tt('armory.swap_sec_body', {mod: esc(s.mod)}), awsSideHtml('body'))
    + armExpSec('swap_gun', tt('armory.swap_sec_weapon'), awsSideHtml('gun'));
  if(awsMade(s)){
    const parts = (s.own || {}).parts || [];
    h += armExpSec('swap_how', tt('armory.swap_sec_how'), `<div class="armexprow">
        <label>${tt('armory.swap_sidearm')}${sel('sidearm', [['auto', tt('armory.swap_auto')], ['own', tt('armory.swap_sidearm_own')],
          ['old', tt('armory.swap_sidearm_old')], ['donor', tt('armory.swap_sidearm_donor')], ['none', tt('armory.swap_sidearm_none')]])}</label>
        <label>${tt('armory.swap_shields')}${sel('shields', [['auto', tt('armory.swap_auto')], ['keep', tt('armory.swap_shields_keep')], ['hide', tt('armory.swap_shields_hide')]])}</label>
        ${box('carried', tt('armory.swap_carried'))}</div>
      ${parts.length ? `<div class="armexprow armchips"><span class="count">${tt('armory.swap_hide')}</span>${parts.map(p =>
        `<label class="armchip${s.hide.includes(p) ? ' on' : ''}"><input type="checkbox"${s.hide.includes(p) ? ' checked' : ''} onchange="awsHide('${q1(esc(p))}',this.checked)"> ${esc(p)}</label>`).join('')}</div>` : ''}`);
    h += armExpSec('swap_into', tt('armory.swap_sec_into', {mod: esc(s.mod)}), `<div class="armexpchoices">
        ${radio('new', tt('armory.swap_choice_new', {unit: esc(s.body)}))}${radio('add', tt('armory.swap_choice_add', {unit: esc(s.body)}))}${radio('skip', tt('armory.swap_choice_skip'))}</div>
      <div class="armexprow">${text('name', tt('armory.exp_entry_name'), 'armwide')}</div>
      ${s.choice === 'new' ? `<div class="armexprow">${text('new_type', tt('armory.exp_new_type'), 'awsname')}${text('new_name', tt('armory.exp_new_name'), 'awsname')}</div>` : ''}
      ${s.choice === 'skip' ? '' : `<div class="armexprow">${box('stats', tt('armory.swap_stats', {unit: esc(s.gun)}), true)}${box('sounds', tt('armory.swap_sounds'), true)}</div>`}
      <div class="armexprow"><button onclick="awsGo(false)">${tt('armory.exp_plan')}</button>
        <button class="primary" onclick="awsGo(true)">${tt('armory.exp_write')}</button></div><div id="awsPlan"></div>`);
  }
  armKeepScroll(el, () => { el.innerHTML = h; });
  awsSaid();
}
/* What the swap came to, over the picture; what the plan would write, under its button. */
function awsSaid(){
  const fit = document.getElementById('awsFit'), plan = document.getElementById('awsPlan'), s = aws(), k = s.look, p = s.plan;
  const bad = e => `<div class="armissue error"><div class="armexperr">${esc(e)}</div></div>`;
  if(fit) fit.innerHTML = s.err ? bad(s.err) : !k ? `<div class="empty">${tt('armory.swap_empty')}</div>`
    : `<div class="count">${tt(k.sheets.length > 1 ? 'armory.swap_fits_both' : k.sheets[0] === 'main' ? 'armory.swap_fits_main' : 'armory.swap_fits_attach')}
        ${tt(k.sidearm ? 'armory.swap_has_second' : 'armory.swap_no_second')}</div>
      ${k.warnings.map(w => `<div class="armexpwarn">${esc(w)}</div>`).join('')}`;
  if(plan) plan.innerHTML = `${s.perr ? bad(s.perr) : ''}
    ${p ? `<div class="armissue ${p.ok ? 'ok' : 'error'}">${p.steps.map(st => `${st.lines.map(l => `<div class="count">${esc(l)}</div>`).join('')}
        ${st.warnings.map(w => `<div class="armexpwarn">${esc(w)}</div>`).join('')}${st.errors.map(w => `<div class="armexperr">${esc(w)}</div>`).join('')}`).join('')}
      ${p.warnings.filter(w => !k || !k.warnings.includes(w)).map(w => `<div class="armexpwarn">${esc(w)}</div>`).join('')}</div>` : ''}
    ${s.done ? `<div class="armissue ok">${esc(s.done)}</div>` : ''}`;
}
