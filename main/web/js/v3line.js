/* v3line.js - Phase 133: several models of one unit side by side, captioned

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* The docked viewer shows one model. A unit is several: one per armour level,
   one per officer, and whether level 2 really looks better than level 1 is a
   question about two of them at once (the idea is M2EX Total Mod's unit viewer).

   The first of the line is the viewer's own model, with every control it has.
   The rest stand to its right as v3DrawExtra's second models, each its own mesh
   and sheet, and all of them play the one action: the game animates a man off
   his soldier line whatever his armour, so they move as they will in a battle.
   Parts switched off, the skin's faction and Randomize reach the whole line. */
const V3_LINE_MAX = 12;         // a mixed unit can name dozens; this many fit

/* `who` is [{entry, label}], the first being the model already mounted; null
   or one of them is no line. */
async function v3LineSet(who){
  if(!v3) return;
  const list = (who || []).slice(0, V3_LINE_MAX), key = JSON.stringify(list);
  if(list.length < 2){
    if(v3.line){ v3LineClear(); if(v3.geo) v3Frame(); }
    return;
  }
  if(v3.line && v3.line.key === key) return;
  v3LineClear();
  const mine = v3, line = v3.line = {key, who: list, xs: list.slice(1).map(() => null), errs: {}, yaw: null};
  await Promise.all(list.slice(1).map(async (w, i) => {
    let x = null, err = '';
    try{ x = await v3LineLoad(mine, w.entry); }
    catch(e){ err = '' + (e.message || e); }
    if(v3 !== mine || v3.line !== line) return;
    line.xs[i] = x;
    if(err) line.errs[i + 1] = err;
    v3LinePlace();
    v3LineSkin(x);
    if(v3.anim) v3.anim.dirty = true;
  }));
  if(v3 === mine && v3.line === line && v3.geo){ v3Frame(); v3LineIdle(); }
}

/* Arms out in the bind pose, a line is all weapons across each other: it starts
   in the standing idle, unless an action is on already. */
function v3LineIdle(){
  const a = v3 && v3.line && v3.anim;
  if(!a || !a.list || a.key || a.seqOn) return;
  const acts = (((a.list.skeletons || {})[(a.skel || '').toLowerCase()] || {}).actions || []).filter(x => x.playable);
  const row = ['stand_a_idle', 'stand_idle', 'idle'].map(n => acts.find(x => x.action.toLowerCase() === n)).find(Boolean);
  if(row) v3AnimPick(v3AnimKey(row));
}

function v3LineClear(){
  const gl = v3.gl;
  ((v3.line || {}).xs || []).forEach(x => {
    if(!x || !gl || x.gl !== gl) return;
    [x.bPos, x.bNormal, x.bUv, x.bIdx].forEach(b => b && gl.deleteBuffer(b));
    if(x.texture) gl.deleteTexture(x.texture);
  });
  v3.line = null;
  v3LineCaps();
}

async function v3LineLoad(mine, entry){
  const info = await api.get(`/api/model?mod=${enc(mine.mod)}&entry=${enc(entry)}`);
  if(info.error) throw new Error(info.error);
  const lod = info.lods.find(l => l.exists && l.index === mine.lod) || info.lods.find(l => l.exists) || {index: 0};
  const res = await v3FetchGeo(`/api/model/geometry?mod=${enc(mine.mod)}&entry=${enc(entry)}&lod=${lod.index}`);
  if(!res.ok){
    let msg = tt('viewer3d.the_server_answered', {status: res.status});
    try{ msg = i18nFromServer(await res.json()).error || msg; }catch(e){}
    throw new Error(msg);
  }
  const geo = v3Parse(await res.arrayBuffer());
  return {geo, info, uScale: 0.5, variant: {}, groups: [], world: [0, 0, 0],
          pos: Float32Array.from(geo.positions), nrm: geo.normals ? Float32Array.from(geo.normals) : null};
}

/* Where each stands: shoulder to shoulder with room for a weapon held out, but
   a spear's whole length does not push the next man out of the picture. */
function v3LineGaps(widths){
  const at = [0];
  for(let i = 1; i < widths.length; i++)
    at.push(at[i - 1] + Math.max(1.0, Math.min(1.7, (widths[i - 1] + widths[i]) / 2 + 0.25)));
  return at;
}
function v3LinePlace(){
  const line = v3.line;
  if(!line || !v3.geo) return;
  const wide = g => g ? g.max[0] - g.min[0] : 1;
  line.at = v3LineGaps([wide(v3.geo), ...line.xs.map(x => wide(x && x.geo))]);
  line.xs.forEach((x, i) => { if(x) x.world = [line.at[i + 1], 0, 0]; });
}

/* The faction the viewer's own model is dressed for, where the sheet has one. */
function v3LineSkin(only){
  ((v3 && v3.line && v3.line.xs) || []).forEach(x => {
    if(!x || (only && x !== only)) return;
    const skin = v3AnimMountSkin(x.info);
    if(skin) v3AnimExtraSkin(x, skin, v3);
  });
}

/* One variant a part, and the parts the viewer's list has switched off. */
function v3LineParts(x){
  if(!x.parts){
    x.parts = new Map();
    x.geo.groups.forEach((g, idx) => {
      const k = (g.name || '(unnamed)').toLowerCase();
      if(!x.parts.has(k)) x.parts.set(k, []);
      x.parts.get(k).push(idx);
    });
  }
  return x.parts;
}
function v3LineGroups(x){
  const out = [];
  v3LineParts(x).forEach((idxs, k) => {
    const off = v3.hidden[k] !== undefined ? v3.hidden[k] : v3SlotHidden(k);
    if(!off) out.push(x.variant[k] !== undefined ? x.variant[k] : idxs[0]);
  });
  return out;
}
function v3LineRoll(){
  ((v3.line || {}).xs || []).forEach(x => x && v3LineParts(x).forEach((idxs, k) => {
    x.variant[k] = idxs[Math.floor(Math.random() * idxs.length)];
  }));
}

/* The action's pose onto every other model of the line, by bone name. */
function v3LineStep(pose, shift, mounted){
  const a = v3.anim;
  ((v3.line || {}).xs || []).forEach(x => {
    if(!x || !x.geo.skinned) return;
    if(x.forData !== a.data){ x.map = v3aBoneMap(x.geo.bones, a.data).map; x.forData = a.data; }
    const lift = mounted || a.carried ? shift[1] : x.geo.min[1];
    v3aSkin(x.geo, pose, a.bind, x.map, x.pos, x.nrm, [shift[0], lift, shift[2]]);
    v3ExtraUpload(x);
  });
}
function v3LineRest(){
  ((v3.line || {}).xs || []).forEach(x => {
    if(!x) return;
    x.pos.set(x.geo.positions);
    if(x.nrm) x.nrm.set(x.geo.normals);
    v3ExtraUpload(x);
  });
}

function v3LineDraw(proj, view){
  const line = v3.line;
  if(!line) return;
  const a = v3.anim, m = a && a.data && a.mount;
  const horse = m && m.on && m.data && m.x && m.x.pos ? m.x : null;
  line.xs.forEach(x => {
    if(!x) return;
    x.groups = v3LineGroups(x);
    if(x.gl && (x.img || null) !== x.texFor) x.gl = null;      // its sheet has landed: bound with new buffers
    v3DrawExtra(x);
    // the same horse again, under him
    if(horse){ const w = horse.world; horse.world = x.world; v3DrawExtra(horse); horse.world = w; }
  });
  // a panel dragged wider, or full screen, is a line that fits differently
  const c = v3.gl.canvas, aspect = c.width / c.height || 1;
  if(line.aspect && Math.abs(line.aspect / aspect - 1) > 0.15) v3LineFrame();
  v3LineCaps(proj, view);
}

/* The whole line in view, near enough from the front to compare. */
function v3LineFrame(){
  const line = v3.line, c = v3.gl && v3.gl.canvas;
  if(!line || !v3.geo) return;
  v3LinePlace();
  const all = [v3.geo, ...line.xs.filter(Boolean).map(x => x.geo)];
  const low = Math.min(...all.map(g => g.min[1]));
  let tall = Math.max(...all.map(g => g.max[1])) - low;
  const m = v3.anim && v3.anim.mount;
  if(m && m.on && m.x) tall = tall * 0.6 + (m.x.geo.max[1] - m.x.geo.min[1]);
  const wide = line.at[line.at.length - 1] + 2.0;
  line.aspect = c && c.clientHeight ? c.clientWidth / c.clientHeight : 1;
  v3.centre = [line.at[line.at.length - 1] / 2, low + tall * 0.46, 0];
  v3.dist = Math.max(tall * 1.2, wide / (2 * Math.tan(0.45) * line.aspect));
  v3.yaw = 0.12; v3.pitch = 0.1;
}

/* The captions: under each one's feet, moved with the camera. */
function v3LineCaps(proj, view){
  const box = document.getElementById('v3caps');
  if(!box) return;
  const line = v3 && v3.line;
  if(!line){ if(box.innerHTML) box.innerHTML = ''; return; }
  if(box.dataset.key !== line.key + Object.keys(line.errs)){
    box.dataset.key = line.key + Object.keys(line.errs);
    box.innerHTML = line.who.map((w, i) => `<div class="v3cap${line.errs[i] ? ' bad' : ''}" title="${esc(line.errs[i] || w.entry)}"><b>${
      esc(w.label)}</b><span>${esc(w.entry)}</span></div>`).join('');
  }
  if(!proj) return;
  const mul = (M, v) => [0, 1, 2, 3].map(r => M[r]*v[0] + M[r+4]*v[1] + M[r+8]*v[2] + M[r+12]*v[3]);
  const low = v3.geo.min[1] - 0.06;
  [...box.children].forEach((el, i) => {
    const p = mul(proj, mul(view, [(line.at || [])[i] || 0, low, 0, 1]));
    el.style.display = p[3] > 0 ? '' : 'none';
    el.style.left = `${(p[0] / p[3] * 0.5 + 0.5) * 100}%`;
    el.style.top = `${Math.min(97, (0.5 - p[1] / p[3] * 0.5) * 100)}%`;
  });
}
