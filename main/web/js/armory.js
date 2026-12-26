/* =========================================================================
   Armory Studio - the kitbash workbench, a tab of the Models Editor (Phase 95e on)

   A port of the behaviour of Armory Studio 3D (muhamadridhomm, MIT) onto this
   toolkit: no three.js, no code of his, none of his art. One model is built out
   of the parts of others.

     * an ASSET is a model loaded to take parts from: a model entry or a unit's
       models out of any installed mod, or a .obj/.glb/.dae on disk;
     * an OBJECT is one part of the model being edited: one group of an asset,
       with what was done to it (moved, renamed, hidden, recoloured);
     * the PROJECT is the assets and the objects, kept in config/armory/ and
       never a copy of anyone's art: the export (95i) reads each source again.

   The page draws with ONE WebGL context on a canvas that is never on the page:
   it draws the viewport and copies it into the viewport's own 2D canvas, and it
   draws each object's thumbnail the same way. Both WebGL traps of this UI apply
   (memory: requestAnimationFrame never fires in a hidden tab, and loseContext is
   final): a frame is asked for, not looped, and a lost context is rebuilt.
   ========================================================================= */

const ARM = {
  gl: null, glCanvas: null, prog: null,
  assets: new Map(),      // key -> {view, geo, buf, tex, img, uScale, err, loading}
  cam: {yaw: 0.6, pitch: 0.25, dist: 4, target: [0, 1, 0]},
  hover: null, sel: new Set(),
  frameAsked: false, catalogue: {}, mods: null,
  thumbs: new Map(),      // "<asset>|<group>" -> dataURL
  saveTimer: 0, loaded: false,
};

const ARM_VERT = `
attribute vec3 aPos; attribute vec3 aNormal; attribute vec2 aUv; attribute float aPart;
uniform mat4 uProj, uView, uModel;
varying vec3 vNormal; varying vec2 vUv; varying vec3 vPos; varying float vPart;
void main(){
  vNormal = mat3(uModel) * aNormal;
  vPart = aPart;
  vUv = aUv;
  vec4 w = uModel * vec4(aPos, 1.0);
  vPos = w.xyz;
  gl_Position = uProj * uView * w;
}`;
// built when the viewport first draws, not at load: V3_ENV is viewer3d.js's,
// and a dropped viewer3d.js that core.js fetches again arrives after this file ran.
// 2026-11-25: a program per light (armUseProg). The plain one has neither bake
// light; 'light' has Light Bake's (armlit.js), 'pbr' PBR Bake's Cycles look
// (armcycles.js). Direct3D under ANGLE runs both sides of a branch that reads
// textures, so a light compiled in costs every pixel, used or not.
const ARM_FRAG_DEFS = {plain: [], light: ['ARM_FULL', 'ARM_LIGHT'], pbr: ['ARM_FULL', 'ARM_PBR'], both: ['ARM_FULL', 'ARM_LIGHT', 'ARM_PBR']};
const armFrag = kind => `#extension GL_OES_standard_derivatives : enable
${ARM_FRAG_DEFS[kind].map(n => '#define ' + n + '\n').join('')}
#if defined(ARM_FULL) && defined(GL_FRAGMENT_PRECISION_HIGH)
precision highp float;
#else
precision mediump float;
#endif
varying vec3 vNormal; varying vec2 vUv; varying vec3 vPos;
uniform sampler2D uTex, uNTex, uSTex, uShTex;
uniform float uHasTex, uUScale, uHi, uSel, uFlip, uXray, uHasN;
uniform float uCard, uMask, uAmb, uLevel, uLN;
uniform float uLAmt[4], uPoint[4];
uniform float uLit, uLitAmb, uLitSoft, uLitSh, uLitN, uHasS, uFlipG, uHasSh;
uniform vec3 uLDir[4], uLPos[4];
uniform vec3 uMaskCol;
uniform vec4 uCrop;
${V3_ENV}
#ifdef ARM_LIGHT
// Light Bake's lamps (armlit.js armLitLamps): the key light, then up
// to three more, each a sun (uKDir towards it) or a point (uKPos); each lamp's
// shadow map is a 512 slot of the object's atlas, set out by uSh*[i]
uniform float uKN, uKPt[4], uKStr[4];
uniform vec3 uKDir[4], uKPos[4];
uniform vec3 uShX[4], uShY[4];
uniform vec2 uShLo[4];
uniform float uShScale[4], uShSpan[4], uShZmax[4], uShZspan[4];
// armlit._visible: how much of a lamp reaches this point past the object's
// own triangles, from its shadow map (armlit.js armLitShadows)
float armShadow(float raw, vec3 X, vec3 Y, vec2 lo, float scale, float span, float zmax, float zspan, vec3 L, vec2 slot){
  vec2 r = (vec2(dot(vPos, X), dot(vPos, Y)) - lo) * scale + 1.0;
  float me = (zmax - dot(vPos, L)) / zspan;
  float bias = span * (0.004 + 0.03 * (1.0 - clamp(raw, 0.0, 1.0))) / zspan;
  float reach = uLitSoft * 5.0;
  float seen = 0.0;
  for(int j = 0; j < 5; j++) for(int i = 0; i < 5; i++){
    vec2 d = reach >= 0.5 ? (vec2(float(i), float(j)) / 2.0 - 1.0) * reach : vec2(0.0);
    vec2 c = clamp(floor(r + d), 0.0, 511.0);
    float z = dot(texture2D(uShTex, (slot + c + 0.5) / 1024.0), vec4(1.0, 1.0 / 255.0, 1.0 / 65025.0, 1.0 / 16581375.0));
    seen += z >= me - bias ? 1.0 : 0.0;
  }
  return seen / 25.0;
}
#endif
#ifdef ARM_PBR
${typeof ARM_CY_GLSL === 'string' ? ARM_CY_GLSL : 'varying float vPart; uniform vec4 uCyObj; vec3 cyShade(vec4 b, vec2 st, vec3 n){ return b.rgb; }'}
#else
uniform vec4 uCyObj;
#endif
void main(){
  // uCrop: a dyed object's own crop of the sheet, (x, y, width, height)
  // in the glued image's 0..1; the whole sheet otherwise
  vec2 st = (vec2(vUv.x * uUScale, vUv.y) - uCrop.xy) / uCrop.zw;
  vec4 base = uHasTex > 0.5 ? texture2D(uTex, st) : vec4(0.72, 0.66, 0.56, 1.0);
  if(uHasTex > 0.5 && base.a < 0.35) discard;
  // 99b: the page mirrors x (ARM_MIRROR) and keeps the game's winding, so a
  // face the game shows from outside winds clockwise here: its front is
  // what GL calls the back. The .glb export reverses the winding for the
  // same reason (modelexport.py), and Blender agrees with that.
  bool front = !gl_FrontFacing;
  vec3 n = normalize(vNormal) * (front ? 1.0 : uFlip);
#ifdef ARM_FULL
  if((uLit > 0.5 && uLit < 1.5 || uLit > 2.5) && uLitN > 0.5){
    // the bake's own tangents (armlit.bake_image): along the image's x and down
    // its y, worked out from how the UVs run, here per pixel; green points down
    // the image unless Flip green is ticked
    vec3 dp1 = dFdx(vPos), dp2 = dFdy(vPos);
    vec2 d1 = dFdx(st), d2 = dFdy(st);
    float det = d1.x * d2.y - d2.x * d1.y;
    det = abs(det) < 1e-12 ? 1e-12 : det;
    vec3 T = (dp1 * d2.y - dp2 * d1.y) / det, B = (dp2 * d1.x - dp1 * d2.x) / det;
    T = normalize(T - n * dot(T, n)); B = normalize(B - n * dot(B, n));
    vec2 m = texture2D(uNTex, st).xy * 2.0 - 1.0;
    m.y *= uFlipG;
    if(uLit > 2.5) m *= uCyObj.w;     // TpacTool's _m2_norm: red and green both the other way
    n = normalize(T * m.x + B * m.y + n * sqrt(max(1.0 - dot(m, m), 0.01)));
  }else
#endif
  if(uHasN > 0.5){
    // 95j: the normal map's preview, its tangents worked out per pixel
    // from how the UVs run across the surface (a cotangent frame)
    vec3 dp1 = dFdx(vPos), dp2 = dFdy(vPos);
    vec2 duv1 = dFdx(st), duv2 = dFdy(st);
    vec3 dp2p = cross(dp2, n), dp1p = cross(n, dp1);
    vec3 T = dp2p * duv1.x + dp1p * duv2.x, B = dp2p * duv1.y + dp1p * duv2.y;
    float inv = inversesqrt(max(max(dot(T, T), dot(B, B)), 1e-12));
    vec3 tn = texture2D(uNTex, st).xyz * 2.0 - 1.0;
    n = normalize(T * inv * tn.x + B * inv * tn.y + n * tn.z);
  }
  vec3 light = v3Env(n) * 0.62 + vec3(1.0, 0.96, 0.9) * 0.5 * max(dot(n, normalize(vec3(0.4, 0.8, 0.5))), 0.0)
             + vec3(0.62, 0.7, 0.85) * 0.2 * max(dot(n, normalize(vec3(-0.6, 0.2, -0.7))), 0.0);
  vec3 col = pow(clamp(base.rgb * light, 0.0, 1.0), vec3(0.78));
  // armlit.js: a baked texture, shown as it is (both programs: it reads nothing)
  if(uLit > 1.5 && uLit < 2.5) col = base.rgb;
#ifdef ARM_PBR
  if(uLit > 2.5) col = cyShade(base, st, n);   // armcycles.js: the Cycles bake, live
#endif
#ifdef ARM_LIGHT
  if(uLit > 0.5 && uLit < 1.5){
    // the pre-rendered bake, live: armlit.bake_image's own arithmetic, its
    // spec map (red metal, green gloss, blue AO), normal map and shadow
    vec3 b = pow(base.rgb, vec3(2.2));
    float metal = 0.0, gloss = 0.0, ao = 1.0;
    if(uHasS > 0.5){ vec3 s = texture2D(uSTex, st).rgb; metal = s.r; gloss = s.g; ao = 0.25 + 0.75 * s.b; }
    float lit = uLitAmb * (0.85 + 0.15 * n.y) * ao, shine = 0.0, wrap = uLitSoft * 0.5;
    for(int i = 0; i < 4; i++){
      if(float(i) >= uKN) break;
      vec3 to = uKDir[i];
      float fall = 1.0;
      if(uKPt[i] > 0.5){
        vec3 d = uKPos[i] - vPos;
        float dist = max(length(d), 1e-6);
        to = d / dist;
        fall = 1.0 / (1.0 + 0.08 * dist * dist);   // the card maker's point light
      }
      float raw = dot(n, to);
      float ndl = clamp((raw + wrap) / (1.0 + wrap), 0.0, 1.0);
      float reach = uHasSh > 0.5 && uLitSh > 0.0
        ? armShadow(raw, uShX[i], uShY[i], uShLo[i], uShScale[i], uShSpan[i], uShZmax[i], uShZspan[i], uKDir[i],
                    vec2(mod(float(i), 2.0), floor(float(i) / 2.0)) * 512.0) : 1.0;
      float key = uKStr[i] * fall * ndl * (1.0 - uLitSh * (1.0 - reach));
      lit += key;
      float ndh = clamp(dot(normalize(n + to), n), 0.0, 1.0);
      shine += key * gloss * pow(ndh, 4.0 + 60.0 * gloss);
    }
    vec3 tint = 0.08 + metal * (b - 0.08);
    col = pow(clamp(b * lit + tint * shine, 0.0, 1.0), vec3(1.0 / 2.2));
  }
#endif
  if(uCard > 0.5){
    // 95m: the card maker's lamps (2026-11-24: up to four, each a sun or a
    // point) and an ambient; none and a full ambient is its flat shading
    float k = 0.0;
    for(int i = 0; i < 4; i++){
      if(float(i) >= uLN) break;
      vec3 L = uPoint[i] > 0.5 ? uLPos[i] - vPos : uLDir[i];
      float att = uPoint[i] > 0.5 ? 1.0 / (1.0 + 0.08 * dot(L, L)) : 1.0;
      k += max(dot(n, normalize(L)), 0.0) * uLAmt[i] * att;
    }
    col = clamp(base.rgb * (uAmb + k) * uLevel, 0.0, 1.0);
  }
  if(uMask > 0.5){ gl_FragColor = vec4(uMaskCol, 1.0); return; }
  col = mix(col, vec3(0.36, 0.55, 0.94), uHi * 0.28);
  col = mix(col, vec3(0.97, 0.62, 0.18), uSel * 0.30);
  // face orientation, Blender's colours: blue the front, red the back
  if(uFlip < 0.0) col = mix(col, front ? vec3(0.2, 0.4, 1.0) : vec3(1.0, 0.15, 0.15), 0.55);
  gl_FragColor = vec4(col, uXray > 0.5 ? 0.45 : 1.0);
}`;

/* --- the project ----------------------------------------------------------- */

function armProj(){
  const p = state.armProj = state.armProj || {};
  // an empty project comes back from the server as {}; fill what it lacks
  if(!p.v){ Object.assign(p, {v: 1, assets: p.assets || [], objects: p.objects || [],
                              collections: p.collections || [], base: p.base || null}); }
  if(!Number.isFinite(p.nextId)){
    // ids lost to that (95e saved null ones) are given back in order
    let top = 0;
    for(const o of p.objects || []) if(Number.isFinite(o.id)) top = Math.max(top, o.id);
    for(const c of p.collections || []) if(Number.isFinite(c.id)) top = Math.max(top, c.id);
    p.nextId = top + 1;
    for(const o of p.objects || []) if(!Number.isFinite(o.id)) o.id = p.nextId++;
  }
  return p;
}
function armSave(){
  armUndoNote();
  clearTimeout(ARM.saveTimer);
  if(!ARM.projReady) return;
  // Reskin mode: nothing of the project is saved; leaving puts it back
  if(ARM.reskin){ if(typeof armReskinPaint === 'function') armReskinPaint(); return; }
  ARM.saveTimer = setTimeout(() => {
    if(typeof armExtrasInto === 'function') armExtrasInto(armProj());
    api.post('/api/armory/project', {project: armProj()}).catch(() => {});
  }, 600);
}

/* --- undo and redo (99i) ------------------------------------------------------

   Every change to the project ends in armSave, so a step is the project as
   armSave last found it: a snapshot of the JSON, which holds no art and is
   small. What only changes the look of the page (folds, an asset's list or
   gallery, the animation chosen) is left out, and kept as it is on a step
   back or forward. A drag or a slider saves once, when it stops, and so is
   one step. */
const ARM_UNDO_MAX = 200;
function armUndoState(){
  const p = armProj();
  return JSON.stringify(Object.assign({}, p, {ui: undefined, anim: undefined, extra: undefined, session: undefined,
    assets: (p.assets || []).map(a => Object.assign({}, a, {open: undefined, show: undefined}))}));
}
function armUndoNote(){
  const u = ARM.undo || (ARM.undo = {past: [], future: [], last: null});
  if(u.restoring || !ARM.loaded) return;
  const now = armUndoState();
  if(u.last === null || now === u.last){ u.last = now; return; }
  u.past.push(u.last);
  if(u.past.length > ARM_UNDO_MAX) u.past.shift();
  u.future = [];
  u.last = now;
  armUndoButtons();
}
function armUndoButtons(){
  const u = ARM.undo, a = document.getElementById('armUndoBtn'), b = document.getElementById('armRedoBtn');
  if(a) a.disabled = !(u && u.past.length);
  if(b) b.disabled = !(u && u.future.length);
}
function armUndo(redo){
  if(ARM.xform) return;
  armUndoNote();             // a change still waiting on its save is a step too
  const u = ARM.undo;
  const from = u && (redo ? u.future : u.past);
  if(!from || !from.length){ toast(redo ? tt('armory.nothing_to_redo') : tt('armory.nothing_to_undo')); return; }
  (redo ? u.past : u.future).push(u.last);
  u.last = from.pop();
  armUndoApply(JSON.parse(u.last));
}
/* Puts a project back, keeping how the page shows it. */
function armUndoApply(next){
  const keep = armProj();
  next.ui = keep.ui; next.anim = keep.anim; next.extra = keep.extra; next.session = keep.session;
  for(const a of next.assets || []){
    const was = (keep.assets || []).find(x => armAssetKey(x) === armAssetKey(a));
    if(was){ a.open = was.open; a.show = was.show; }
  }
  state.armProj = next;
  // the animation scale a step brings back is previewed again
  if(ARM.anim && typeof armAnimScaleFrom === 'function') armAnimScaleFrom(next.animScale);
  // an asset a step brings back is read again
  for(const a of next.assets || []) armLoadAsset(a);
  ARM.sel = new Set([...ARM.sel].filter(id => next.objects.some(o => o.id === id)));
  if(ARM.detail && !next.objects.some(o => o.id === ARM.detail.id)) ARM.detail = null;
  const quiet = ARM.dyeQuiet;
  for(const o of next.objects) if(typeof armDyeChanged === 'function') armDyeChanged(o);
  ARM.dyeQuiet = quiet;
  const u = ARM.undo;
  u.restoring = true; armSave(); u.restoring = false;
  armPaintAssets(); armPaintObjects(); armPaintBar(); armPaintFoot();
  if(typeof armPaintDetailBar === 'function') armPaintDetailBar();
  armUndoButtons();
  armFrame();
  // the UV editor redraws the step's UVs (100m)
  if(ARM.uvEd){ if(armObj(ARM.uvEd.id)){ ARM.uvEd.sel.clear(); armUvBuild(); armUvPanel(); } else armUvClose(); }
}
/* A project opened or started afresh starts its own history. */
function armUndoReset(){ ARM.undo = {past: [], future: [], last: null}; armUndoNote(); }

function armAssetKey(a){ return a.kind === 'external' ? 'ext|' + (a.path || '').toLowerCase() : `${a.mod}|${a.entry}`; }
function armAssetLabel(a){
  if(!a) return '';
  if(a.kind === 'external') return a.path.split(/[\\/]/).pop();
  return a.unit ? `${a.entry} · ${a.unit}` : a.entry;
}
function armObj(id){ return armProj().objects.find(o => o.id === id); }

/* --- the tab --------------------------------------------------------------- */

/* The project and its assets, read once a session; the card maker (95m)
   draws the same model without the tab being opened. */
async function armEnsureLoaded(){
  if(ARM.loaded) return;
  ARM.loaded = true;
  try{ state.armProj = await api.get('/api/armory/project'); }catch(e){ state.armProj = null; }
  // 99o: from here the page's project is the one on disk, and only from
  // here may it be sent back (a page closing while it loads sends nothing)
  ARM.projReady = true;
  const p = armProj();
  p.objects = p.objects || []; p.assets = p.assets || []; p.collections = p.collections || [];
  // 95e kept one source per object; an object holds pieces from 95f on
  for(const o of p.objects) if(!o.src){ o.src = [{asset: o.asset, group: o.group}]; delete o.asset; delete o.group; }
  armUndoReset();
  // 99o: the camera and the card maker's and export's settings ride with it
  if(typeof armExtrasFrom === 'function'){ armExtrasFrom(p); armSessCheck(); }
  ARM.loading = Promise.all(p.assets.map(a => armLoadAsset(a)));
  armLoadPresets().then(() => { if(state.mode === 'armory') armPaintObjects(); });
}

async function renderArmory(){
  count.textContent = '';
  if(typeof cgUnitAnimOut === 'function') cgUnitAnimOut();
  if(!ARM.loaded){
    await armEnsureLoaded();
    if(stale('armory')) return;
  }
  main.innerHTML = bmdbTabsHtml(tt('armory.tab_note')) + armNoGlHtml() + `<div class="armgrid${armSideShut('left') ? ' lshut' : ''}${armSideShut('right') ? ' rshut' : ''}" id="armGrid">
    <aside class="armleft" id="armLeft"></aside>
    <div class="armgrip armgripv" id="armGripL"></div>
    <section class="armmid">
      <div class="armbar" id="armBar"></div>
      <div class="armview" id="armView"></div>
      <div class="armgrip armgriph" id="armGripF"></div>
      <div class="armfoot" id="armFoot"></div>
    </section>
    <div class="armgrip armgripv" id="armGripR"></div>
    <aside class="armright" id="armRight"></aside>
  </div>
  <button class="armfullexit" onclick="armFullView(false)" title="${esc(tt('armory.full_view_exit_title'))}">✕ ${tt('armory.full_view_exit')}</button>`;
  document.body.classList.remove('armfull');
  armGripsInstall();
  armMountView();
  armPaintAssets();
  armPaintObjects();
  armPaintBar();
  armPaintFoot();
  if(typeof armAnimPaint === 'function') armAnimPaint();
  armFrame();
  if(ARM.uvEd && armObj(ARM.uvEd.id)){ armUvBuild(); armUvPanel(); } else ARM.uvEd = null;
}

function armPaintBar(){
  const el = document.getElementById('armBar');
  if(!el) return;
  const p = armProj();
  const tris = p.objects.filter(o => !o.hidden).reduce((s, o) => s + armObjTris(o), 0);
  const sess = (p.session || {}).name;
  el.innerHTML = `<b>${esc(sess || p.name || tt('armory.untitled'))}</b>
    ${ARM.unclean ? `<button class="mini warn" onclick="armSessOpen()" title="${esc(tt('armory.sess_crash_title'))}">${tt('armory.sess_crash')}</button>` : ''}
    <span class="count">${tt('armory.bar_counts', {objects: p.objects.length, tris: tris.toLocaleString()})}</span>
    <span style="flex:1"></span>
    <button class="mini" id="armUndoBtn" onclick="armUndo(false)" title="${esc(tt('armory.undo_title'))}"${ARM.undo && ARM.undo.past.length ? '' : ' disabled'}>↶</button>
    <button class="mini" id="armRedoBtn" onclick="armUndo(true)" title="${esc(tt('armory.redo_title'))}"${ARM.undo && ARM.undo.future.length ? '' : ' disabled'}>↷</button>
    <span class="armgrp"><span class="armshade" id="armShade">${typeof armShadeHtml === 'function' ? armShadeHtml() : ''}</span>
      <label class="armcheck"><input type="checkbox"${ARM.stats ? ' checked' : ''} onchange="armToggle('stats')"> ${tt('armory.statistics')}</label>
      <label class="armcheck"><input type="checkbox"${ARM.faceOrient ? ' checked' : ''} onchange="armToggle('faceOrient')"> ${tt('armory.face_orientation')}</label>
      ${typeof armLitBarHtml === 'function' ? armLitBarHtml() : ''}</span>
    <span class="armbarbreak"></span>
    <span class="armgrp"><button class="mini" onclick="armFullView()" title="${esc(tt('armory.full_view_title'))}">⛶ ${tt('armory.full_view')}</button>
      <button class="mini" onclick="armFrameAll()" title="${esc(tt('armory.frame_all_title'))}">${tt('armory.frame_all')}</button></span>
    <span class="armgrp" id="armEditBox">${armEditBoxHtml()}</span>
    <button class="mini" onclick="armTexOpen()" title="${esc(tt('armory.textures_title'))}">🖼 ${tt('armory.textures')}</button>
    <button class="mini${ARM.reskin ? ' on' : ''}" onclick="armReskinToggle()" title="${esc(tt('armory.reskin_button_title'))}">🎨 ${tt('armory.reskin_button')}</button>
    <button class="mini" id="armSwapBtn" onclick="awsOpen()"${ARM.reskin ? ' disabled' : ''} title="${esc(tt('armory.swap_button_title'))}">⚔ ${tt('armory.swap_button')}</button>
    <span class="armgrp" id="armSelTools">${typeof armSelToolsHtml === 'function' ? armSelToolsHtml() : ''}</span>
    <button class="mini primary" onclick="armSessSaveCurrent()"${ARM.reskin ? ' disabled' : ''}>${tt('common.save')}</button>
    <button class="mini" onclick="armSessOpen()" title="${esc(tt('armory.sess_button_title'))}">${tt('armory.sess_button')}</button>
    <button class="mini" onclick="armLibOpen()" title="${esc(tt('armory.lib_open_title'))}">${tt('armory.lib_open')}</button>
    <button class="mini primary" onclick="armExportOpen()"${p.objects.length && !ARM.reskin ? '' : ' disabled'} title="${esc(tt('armory.export_title'))}">${tt('armory.export_button')}</button>
    ${ARM.reskin && typeof armReskinHtml === 'function' ? `<span class="armbarbreak"></span>${armReskinHtml()}` : ''}`;
}
/* 2026-11-24: the object's edit modes side by side, Detail view and UV edit. */
function armEditBoxHtml(){
  const n = armSelected().length;
  return `<button class="mini${ARM.detail ? ' on' : ''}" onclick="armDetailToggle()"${n === 1 || ARM.detail ? '' : ' disabled'} title="${esc(tt('armory.detail_title'))}">${tt('armory.detail')}</button>
    <button class="mini${ARM.uvEd ? ' on' : ''}" onclick="armUvToggle()" title="${esc(tt('armory.uv_edit_title'))}">${tt('armory.uv_edit')}</button>`;
}
function armPaintFoot(){
  if(typeof armPaintSliders === 'function') armPaintSliders();
}
function armObjTris(o){
  let n = 0;
  for(const pc of o.src || []){
    if(pc.tris){ n += pc.tris.length; continue; }
    const a = ARM.assets.get(pc.asset);
    const ob = a && a.view && a.view.objects[pc.group];
    n += ob ? ob.triangles : 0;
  }
  return n;
}
/* An object holds pieces: a whole group of an asset, or some of its
   triangles (a split, 95f), each with a matrix of its own once merged. */
const armUses = (o, key, group) => (o.src || []).some(pc => pc.asset === key && (group == null || pc.group === group));

/* --- the assets panel ------------------------------------------------------ */

function armPaintAssets(){
  const el = document.getElementById('armLeft');
  if(!el) return;
  const p = armProj();
  if(armSideShut('left')){ el.innerHTML = armStripHtml('left', tt('armory.loaded_assets'), p.assets.length); return; }
  armKeepScroll(el, () => {
    el.innerHTML = `<div class="armhead">
        <button class="armfold" onclick="armSideToggle('left')" title="${esc(tt('armory.panel_fold'))}">◂ ${tt('armory.loaded_assets')}</button>
        <span class="count">${p.assets.length}</span>
        <span style="flex:1"></span>
        <button class="mini primary" onclick="armImportOpen()">${tt('armory.import')}</button>
      </div>
      ${typeof armFacBarHtml === 'function' ? armFacBarHtml() : ''}
      ${p.assets.length ? `<label class="armcheck armonlyused" title="${esc(tt('armory.only_used_title'))}"><input type="checkbox"${armOnlyUsed() ? ' checked' : ''}
        onchange="armSetOnlyUsed(this.checked)"> ${tt('armory.only_used')}</label>` : ''}
      ${p.assets.length ? p.assets.map(armAssetHtml).join('')
        : `<div class="empty armempty">${tt('armory.no_assets_yet')}</div>`}`;
  });
  armThumbsPaint();
}

/* 99a: a panel repainted keeps its scroll, and so does the page under it;
   a Pull used to move both when the rows under the cursor were rebuilt. */
function armKeepScroll(el, paint){
  const doc = document.scrollingElement, top = el.scrollTop, page = doc ? doc.scrollTop : 0;
  paint();
  el.scrollTop = top;
  if(doc && doc.scrollTop !== page) doc.scrollTop = page;
}

/* 99d: Loaded assets (left) and Objects (right) fold to a strip and open
   again, the viewport taking the room; how they were left is a setting. */
const armSideShut = side => !!(state.settings || {})['armory_' + side + '_shut'];
function armSideToggle(side){
  const k = 'armory_' + side + '_shut', v = !armSideShut(side);
  state.settings[k] = v;
  api.post('/api/settings', {[k]: v}).catch(() => {});
  const g = document.getElementById('armGrid');
  if(g){ g.classList.toggle('lshut', armSideShut('left')); g.classList.toggle('rshut', armSideShut('right')); }
  if(side === 'left') armPaintAssets(); else armPaintObjects();
  armFrame();
}
/* 2026-11-23: the bars between the panels drag. Left and right set the
   side columns' widths, the one under the view the tools' height, and the
   animations window grows from its top edge; each is a setting.
   Double-click a bar to give it back its default. */
const armSize = k => +((state.settings || {})['armory_' + k]) || 0;
function armSizeSave(k, px){
  state.settings['armory_' + k] = px;
  api.post('/api/settings', {['armory_' + k]: px}).catch(() => {});
}
function armGripDrag(bar, axis, start, move, done){
  bar.onpointerdown = ev => {
    if(ev.button) return;
    ev.preventDefault();
    const s0 = axis === 'x' ? ev.clientX : ev.clientY, v0 = start();
    try{ bar.setPointerCapture(ev.pointerId); }catch(e){}
    bar.classList.add('drag');
    document.body.classList.add('splitting');
    document.body.style.cursor = axis === 'x' ? 'col-resize' : 'row-resize';
    const mv = e => { move(v0, (axis === 'x' ? e.clientX : e.clientY) - s0); armFrame(); };
    const up = () => {
      bar.removeEventListener('pointermove', mv);
      bar.removeEventListener('pointerup', up);
      bar.removeEventListener('pointercancel', up);
      bar.classList.remove('drag');
      document.body.classList.remove('splitting');
      document.body.style.cursor = '';
      done();
    };
    bar.addEventListener('pointermove', mv);
    bar.addEventListener('pointerup', up);
    bar.addEventListener('pointercancel', up);
  };
}
function armGripsApply(){
  const g = document.getElementById('armGrid');
  if(g){
    g.style.setProperty('--armL', (armSize('left_w') || 300) + 'px');
    g.style.setProperty('--armR', (armSize('right_w') || 300) + 'px');
  }
  const f = document.getElementById('armFoot'), fg = document.getElementById('armGripF');
  const shut = typeof armFootShut === 'function' && armFootShut();
  if(f) f.style.height = !shut && armSize('foot_h') ? armSize('foot_h') + 'px' : '';
  if(fg) fg.style.display = shut ? 'none' : '';
}
function armGripsInstall(){
  const g = document.getElementById('armGrid');
  if(!g) return;
  armGripsApply();
  const side = (id, k, sign) => {
    const bar = document.getElementById(id), pane = document.getElementById(k === 'left_w' ? 'armLeft' : 'armRight');
    if(!bar || !pane) return;
    let w = 0;
    armGripDrag(bar, 'x', () => pane.getBoundingClientRect().width, (w0, d) => {
      const other = document.getElementById(k === 'left_w' ? 'armRight' : 'armLeft');
      const room = g.clientWidth - (other ? other.getBoundingClientRect().width : 0) - 340;
      w = Math.round(Math.max(180, Math.min(w0 + sign * d, Math.max(180, room))));
      g.style.setProperty(k === 'left_w' ? '--armL' : '--armR', w + 'px');
    }, () => { if(w) armSizeSave(k, w); });
    bar.ondblclick = () => { armSizeSave(k, 0); armGripsApply(); armFrame(); };
  };
  side('armGripL', 'left_w', 1);
  side('armGripR', 'right_w', -1);
  const fb = document.getElementById('armGripF'), foot = document.getElementById('armFoot');
  if(fb && foot){
    let h = 0;
    armGripDrag(fb, 'y', () => foot.getBoundingClientRect().height, (h0, d) => {
      const mid = foot.parentNode.getBoundingClientRect().height;
      h = Math.round(Math.max(40, Math.min(h0 - d, mid - 200)));
      foot.style.height = h + 'px';
    }, () => { if(h) armSizeSave('foot_h', h); });
    fb.ondblclick = () => { armSizeSave('foot_h', 0); armGripsApply(); armFrame(); };
  }
}
function armStripHtml(side, label, n){
  return `<button class="armstrip" onclick="armSideToggle('${side}')" title="${esc(tt('armory.panel_open'))}">
    <span>${side === 'left' ? '▸' : '◂'}</span><span class="armstriptext">${esc(label)}</span><span class="count">${n}</span></button>`;
}

// 100h: "only the parts in the model", a setting like the panels' folds
const armOnlyUsed = () => !!(state.settings || {}).armory_only_used;
function armSetOnlyUsed(v){
  state.settings.armory_only_used = v;
  api.post('/api/settings', {armory_only_used: v}).catch(() => {});
  armPaintAssets();
}
function armAssetHtml(a){
  const key = armAssetKey(a), live = ARM.assets.get(key) || {};
  const v = live.view;
  const used = v ? v.objects.filter(ob => armProj().objects.some(o => armUses(o, key, ob.index))).length : 0;
  const open = !!a.open;
  // 100j's gallery default reaches Loaded assets too (the tester's notes)
  const mode = a.show || 'gallery';
  let body = '';
  if(open){
    if(live.err) body = `<div class="w-bad armnote">${esc(live.err)}
        <button class="mini" onclick="armRetryAsset('${esc(q1(key))}')">${tt('common.retry')}</button></div>`;
    else if(!v) body = `<div class="count armnote">${tt('armory.reading')}</div>`;
    else{
      const objs = v.objects.filter(ob => !armOnlyUsed() || armProj().objects.some(o => armUses(o, key, ob.index)))
        .map(o => armAssetObjHtml(a, key, o, mode)).join('');
      body = `<div class="armobjtools">
          <button class="mini${mode === 'list' ? ' on' : ''}" onclick="armAssetShow('${esc(q1(key))}','list')">${tt('armory.as_list')}</button>
          <button class="mini${mode === 'gallery' ? ' on' : ''}" onclick="armAssetShow('${esc(q1(key))}','gallery')">${tt('armory.as_gallery')}</button>
          <span style="flex:1"></span>
          <button class="mini" onclick="armPullAll('${esc(q1(key))}')" title="${esc(tt('armory.pull_all_title'))}">${tt('armory.pull_all')}</button>
        </div>
        ${armSkinPickHtml(a, key, v)}
        <div class="${mode === 'gallery' ? 'armtiles' : 'armrows'}">${objs}</div>`;
    }
  }
  const sub = a.kind === 'external' ? tt('armory.external_file') : esc(a.mod);
  const isBase = armProj().base === key;
  return `<div class="armasset${open ? ' open' : ''}">
    <div class="armassethead" onclick="armAssetToggle('${esc(q1(key))}')">
      <span class="armcaret">${open ? '▾' : '▸'}</span>
      <span class="armname" title="${esc(a.kind === 'external' ? a.path : a.mesh || '')}">${esc(armAssetLabel(a))}</span>
      ${isBase ? `<span class="pill">${tt('armory.base')}</span>` : ''}
      <span class="count">${v ? ttN('armory.asset_sub', v.objects.length, {where: sub}) : sub}</span>
      ${v ? `<span class="pill${used ? '' : ' warn'}" title="${esc(tt('armory.asset_used_title'))}">${tt('armory.asset_used', {used, n: v.objects.length})}</span>` : ''}
      ${a.kind === 'external' ? `<button class="mini" onclick="event.stopPropagation();armPickSheetsAll('${esc(q1(key))}')" title="${esc(tt('armory.sheets_all_title'))}">🎨</button>` : ''}
      <button class="mini" onclick="event.stopPropagation();armLibAddAsset('${esc(q1(key))}')" title="${esc(tt('armory.lib_add_title'))}">${tt('armory.lib_add')}</button>
      <button class="mini armx" onclick="event.stopPropagation();armRemoveAsset('${esc(q1(key))}')" title="${esc(tt('armory.remove_asset'))}">✕</button>
    </div>${body}</div>`;
}

function armSkinPickHtml(a, key, v){
  if(a.kind === 'external' || !v.skins || v.skins.length < 2) return '';
  return `<label class="count armskin">${tt('armory.skin')}
    <select onchange="armSetSkin('${esc(q1(key))}', +this.value)">${v.skins.map((s, i) =>
      `<option value="${i}"${(a.skin || 0) === i ? ' selected' : ''}>${esc(v3SkinLabel(s))}</option>`).join('')}</select></label>`;
}

/* Two objects are the same art when their triangles hash the same, or when
   their triangle count, centre and spread agree to a tenth of a millimetre:
   the second catches a copy that went through an .obj's six decimals. */
function armSameArt(a, b){
  if(a.fingerprint === b.fingerprint) return true;
  const x = a.shape, y = b.shape;
  if(!x || !y || x[0] !== y[0] || !x[0]) return false;
  for(let i = 1; i < 5; i++) if(Math.abs(x[i] - y[i]) > 1e-4) return false;
  return true;
}
function armDupOf(key, ob){
  // the same triangles somewhere else already loaded
  const hits = [];
  for(const [k, live] of ARM.assets){
    if(k === key || !live.view) continue;
    for(const o of live.view.objects)
      if(armSameArt(o, ob)){ hits.push(`${o.mesh} · ${armAssetLabel(live.asset)}`); break; }
  }
  return hits;
}

function armAssetObjHtml(a, key, ob, mode){
  const inModel = armProj().objects.some(o => armUses(o, key, ob.index));
  const dups = armDupOf(key, ob);
  const sheet = ob.sheets === 'attach' ? tt('armory.sheet_attach') : ob.sheets === 'both' ? tt('armory.sheet_both') : tt('armory.sheet_main');
  const tex = a.kind === 'external'
    ? (armObjTexture(a, ob.index) ? '' : `<button class="mini" onclick="event.stopPropagation();armPickTexture('${esc(q1(key))}',${ob.index})" title="${esc(tt('armory.no_texture_found'))}">🎨 ${tt('armory.pick_sheet')}</button>`)
    : '';
  const badge = dups.length ? `<span class="pill warn" title="${esc(tt('armory.duplicate_title', {where: dups.join(', ')}))}">${tt('armory.duplicate')}</span>` : '';
  const title = `${ob.name} / ${ob.mesh}${ob.flag ? ' (opt)' : ''}`;
  const tk = `${key}|${ob.index}`;
  if(mode === 'gallery')
    return `<div class="armtile${inModel ? ' in' : ''}" ondblclick="armPull('${esc(q1(key))}',${ob.index})" title="${esc(title)}">
      <img class="armthumb" data-thumb="${esc(tk)}" alt="">
      <div class="armtilename">${esc(ob.mesh)}</div>
      <div class="armtilefoot">${badge}${tex}
        <button class="mini" onclick="armPull('${esc(q1(key))}',${ob.index})">${inModel ? '✓' : tt('armory.pull')}</button></div>
    </div>`;
  return `<div class="armrow${inModel ? ' in' : ''}" ondblclick="armPull('${esc(q1(key))}',${ob.index})">
    <span class="armrowname" title="${esc(title)}"><b>${esc(ob.name)}</b> ${esc(ob.mesh)}${ob.flag ? ` <i class="count">${tt('armory.opt')}</i>` : ''}</span>
    <span class="count">${ob.triangles.toLocaleString()} · ${sheet}</span>${badge}${tex}
    <button class="mini" onclick="armPull('${esc(q1(key))}',${ob.index})">${inModel ? '✓' : tt('armory.pull')}</button>
  </div>`;
}

function armAssetToggle(key){
  const a = armProj().assets.find(x => armAssetKey(x) === key);
  if(!a) return;
  a.open = !a.open; armSave(); armPaintAssets();
}
function armAssetShow(key, mode){
  const a = armProj().assets.find(x => armAssetKey(x) === key);
  if(!a) return;
  a.show = mode; armSave(); armPaintAssets();
}
function armSetSkin(key, i){
  const a = armProj().assets.find(x => armAssetKey(x) === key);
  if(!a) return;
  a.skin = i; armSave();
  const live = ARM.assets.get(key);
  if(live) armLoadSkin(a, live);
  armMountSkinFollow(key);
}
/* 2026-12-06: a loaded horse under a loaded rider changes into the sheet of
   the rider's faction, where its own entry lists one (v3SkinFor). */
async function armMountSkinFollow(key){
  if(typeof armAnimMountOf !== 'function') return;
  const a = armProj().assets.find(x => armAssetKey(x) === key), live = ARM.assets.get(key);
  const mine = live && live.view && (live.view.skins || [])[(a && a.skin) || 0];
  if(!mine) return;
  const found = await armAnimMountOf(key), mkey = found && armAssetKey(found.asset), mlive = mkey && ARM.assets.get(mkey);
  if(!mlive || !mlive.view) return;
  const at = v3SkinFor(mlive.view.skins, mine.factions);
  if(at < 0 || (found.asset.skin || 0) === at) return;
  found.asset.skin = at; armSave();
  armLoadSkin(found.asset, mlive);
  armPaintAssets();
}
function armRemoveAsset(key){
  const p = armProj();
  const used = p.objects.filter(o => armUses(o, key)).length;
  if(used && !confirm(ttN('armory.remove_asset_confirm', used))) return;
  p.objects = p.objects.filter(o => !armUses(o, key));
  p.assets = p.assets.filter(a => armAssetKey(a) !== key);
  if(p.base === key) p.base = null;
  const live = ARM.assets.get(key);
  if(live && live.buf && ARM.gl) armFreeBuffers(live);
  ARM.assets.delete(key);
  armSave(); armPaintAssets(); armPaintObjects(); armPaintBar(); armFrame();
}

/* --- pulling a part into the model ----------------------------------------- */

function armPull(key, group){
  const p = armProj();
  const live = ARM.assets.get(key);
  if(!live || !live.view) return;
  const ob = live.view.objects[group];
  if(p.objects.some(o => armUses(o, key, group))){
    toast(tt('armory.already_in_model', {name: ob.mesh}));
    return;
  }
  p.objects.push(armNewObject(key, ob));
  if(typeof armBoneCheck === 'function') armBoneCheck(key, [group]);
  armSave(); armPaintAssets(); armPaintObjects(); armPaintBar(); armFrame();
}
/* Blender's duplicate suffixes (.001, .002) come off a name as it is pulled
   in, wherever they are in it; two that then clash are numbered as the mods
   number them. Only a name that is nothing but a suffix is kept, and said. */
function armCleanNames(name, mesh){
  const strip = v => String(v || '').replace(/\.\d{3,}(?=$|_|\.)/g, '');
  let n = strip(name) || name, m = strip(mesh);
  if(!m){ toast(tt('armory.name_suffix_kept', {name: mesh}), 6000); m = mesh; }
  if(m !== mesh && armProj().objects.some(o => o.name === n && o.mesh === m)) m = armUniqueMesh(n, m);
  return [n, m];
}
/* 2026-12-07: a piece remembers the group it came from, so that the file
   saved again in another order (an export over the same entry, a Blender
   re-save after a rename) cannot hand it a neighbour's triangles. The rule is
   armory.refind_group's: the same place while its names and size agree, else
   the one group of the same triangles, of the same names and size, of the
   same names; two candidates or none, and the piece is left out (-1). */
const armPieceWas = ob => ({name: ob.name, mesh: ob.mesh, tris: ob.triangles, fp: ob.fingerprint});
function armRefindGroup(objects, was, at){
  const same = ob => ob.name === was.name && ob.mesh === was.mesh;
  const here = objects[at];
  if(here && same(here) && here.triangles === was.tris) return at;
  for(const t of [ob => was.fp && ob.fingerprint === was.fp, ob => same(ob) && ob.triangles === was.tris, same]){
    const hits = objects.filter(t);
    if(hits.length === 1) return hits[0].index;
  }
  return -1;
}
/* Every piece of the project on the model just read: found again where the
   file moved it, stamped where it has no record yet; said once. */
function armRefindPieces(key, view){
  let moved = 0, lost = 0;
  for(const o of armProj().objects) for(const pc of o.src || []){
    if(pc.asset !== key) continue;
    if(!pc.was){ const ob = view.objects[pc.group]; if(ob) pc.was = armPieceWas(ob); continue; }
    const i = armRefindGroup(view.objects, pc.was, pc.group);
    if(i === pc.group) continue;
    if(i < 0) lost++; else moved++;
    pc.group = i;
  }
  if(moved || lost){
    toast(tt('armory.pieces_refound', {moved, lost, name: view.entry || key}), 8000);
    armSave();
  }
}
function armNewObject(key, ob){
  const p = armProj();
  const [name, mesh] = armCleanNames(ob.name, ob.mesh);
  return {id: p.nextId++, src: [{asset: key, group: ob.index, was: armPieceWas(ob)}], name, mesh,
          flag: ob.flag, hidden: false, coll: null, t: [0, 0, 0], r: [0, 0, 0], s: [1, 1, 1],
          material: '', dye: null};
}
/* A blank variant: one triangle hidden in the body, or none, that the game
   picks for a soldier without that part. A fold holding nothing else is left
   out of an import; one beside real parts stays, as the game's choice. */
const armIsBlank = n => n <= 1;
function armPullAll(key){
  const live = ARM.assets.get(key);
  if(!live || !live.view) return;
  const p = armProj();
  const fresh = live.view.objects.filter(ob => !p.objects.some(o => armUses(o, key, ob.index)))
    .map(ob => [ob, armNewObject(key, ob)]);
  const real = new Set(p.objects.filter(o => !armIsBlank(armObjTris(o))).map(o => o.name)
    .concat(fresh.filter(([ob]) => !armIsBlank(ob.triangles)).map(([, o]) => o.name)));
  let added = 0;
  for(const [, o] of fresh){
    if(!real.has(o.name)) continue;
    p.objects.push(o); added++;
  }
  toast(ttN('armory.pulled_n', added));
  if(added && typeof armBoneCheck === 'function') armBoneCheck(key);
  armSave(); armPaintAssets(); armPaintObjects(); armPaintBar(); armFrameAll();
}

/* --- loading an asset ------------------------------------------------------ */

function armRetryAsset(key){
  const live = ARM.assets.get(key);
  if(!live || live.loading) return;
  ARM.assets.delete(key);
  live.err = '';
  armPaintAssets();
  armLoadAsset(live.asset).then(() => { armPaintObjects(); armFrameAll(); });
}
async function armLoadAsset(a){
  const key = armAssetKey(a);
  let live = ARM.assets.get(key);
  // a model whose geometry never came is not loaded: it is asked for again
  if(live && (live.geo || live.loading)) return live;
  live = {asset: a, loading: true};
  ARM.assets.set(key, live);
  // a server restarting answers nothing for a moment ("Failed to fetch"), so
  // the whole load is tried again before it is shown as failed
  for(let i = 0; i < 4; i++){
    try{
      live.view = a.kind === 'external'
        ? await api.get('/api/armory/external?path=' + enc(a.path))
        : await api.get(`/api/armory/asset?mod=${enc(a.mod)}&entry=${enc(a.entry)}`);
      if(a.kind === 'external') a.id = live.view.id;
      armRefindPieces(key, live.view);
      const url = a.kind === 'external' ? '/api/armory/geometry?ext=' + enc(live.view.id)
        : `/api/model/geometry?mod=${enc(a.mod)}&entry=${enc(a.entry)}&lod=0`;
      const r = await fetch(url, {cache: 'no-store'});
      if(!r.ok) throw await httpAnswer(r);
      live.geo = v3Parse(await r.arrayBuffer());
      live.err = '';
      armUpload(live);
      live.skinP = armLoadSkin(a, live);   // 129: a run of cards waits for it
      break;
    }catch(e){
      live.err = errText(e);
      if(e && e.deliberate) break;      // the server said no: asking again changes nothing
      if(e && e.retried) break;         // fetchRetrying (core.js) already asked again
      await new Promise(ok => setTimeout(ok, 500 * (i + 1)));
    }
  }
  live.loading = false;
  if(state.mode === 'armory'){ armPaintAssets(); armPaintBar(); armFrame(); }
  return live;
}

/* Calls fn(vertex) for each index of a piece, every `step`-th one. */
function armPieceEach(live, pc, fn, step){
  const g = live.geo.groups[pc.group];
  if(!g) return;
  const I = live.geo.indices, k = step || 1;
  if(pc.weld || pc.flip){
    // 100n: Optimize's merges and outward turns, as armory.piece_indices reads them
    const W = pc.weld || {}, F = armFlipSet(pc);
    const n = pc.tris ? pc.tris.length : g.count / 3;
    for(let i = 0; i < n; i++){
      const t = pc.tris ? pc.tris[i] : i;
      let c3 = [I[g.start + t*3], I[g.start + t*3 + 1], I[g.start + t*3 + 2]];
      if(F.has(t)) c3 = [c3[0], c3[2], c3[1]];
      for(let c = 0; c < 3; c += k){ const v = c3[c]; fn(W[v] != null ? W[v] : v); }
    }
    return;
  }
  if(pc.tris){
    for(const t of pc.tris) for(let c = 0; c < 3; c += k) fn(I[g.start + t*3 + c]);
  }else for(let i = g.start; i < g.start + g.count; i += k) fn(I[i]);
}
/* An object's centre, which it turns and scales about: the mean of its
   pieces' indices where they stand, the way armory.object_mesh counts it. */
const ARM_PIVOT = new WeakMap();
function armPivot(o){
  // 2026-12-23: set by hand in the detail view, before the object's own move
  if(o.pivot) return o.pivot;
  const sig = JSON.stringify(o.src || []);
  const hit = ARM_PIVOT.get(o);
  if(hit && hit.sig === sig && hit.ready) return hit.p;
  let x = 0, y = 0, z = 0, n = 0, ready = true;
  for(const pc of o.src || []){
    const live = ARM.assets.get(pc.asset);
    if(!live || !live.geo){ ready = false; continue; }
    const P = armPieceP(live, pc), m = pc.xf;
    armPieceEach(live, pc, v => {
      let px = P[v*3], py = P[v*3+1], pz = P[v*3+2];
      if(m){ const q = [m[0]*px + m[4]*py + m[8]*pz + m[12], m[1]*px + m[5]*py + m[9]*pz + m[13], m[2]*px + m[6]*py + m[10]*pz + m[14]]; px = q[0]; py = q[1]; pz = q[2]; }
      x += px; y += py; z += pz; n++;
    });
  }
  const p = n ? [x/n, y/n, z/n] : [0, 0, 0];
  ARM_PIVOT.set(o, {sig, p, ready});
  return p;
}
/* A split piece's own index buffer, made once per triangle list. */
const ARM_SUB = new WeakMap();
const ARM_FLIP = new WeakMap();
function armFlipSet(pc){
  let hit = ARM_FLIP.get(pc);
  if(!hit || hit.flip !== pc.flip){ hit = {flip: pc.flip, set: new Set(pc.flip || [])}; ARM_FLIP.set(pc, hit); }
  return hit.set;
}
function armPieceBuffer(live, pc){
  let hit = ARM_SUB.get(pc);
  if(hit && hit.tris === pc.tris && hit.weld === pc.weld && hit.flip === pc.flip) return hit;
  const gl = armGl();
  const flat = [];
  armPieceEach(live, pc, v => flat.push(v));
  const idx = new Uint16Array(flat);
  if(hit && hit.buf) gl.deleteBuffer(hit.buf);
  const buf = gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buf);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idx, gl.STATIC_DRAW);
  hit = {buf, count: idx.length, tris: pc.tris, weld: pc.weld, flip: pc.flip};
  ARM_SUB.set(pc, hit);
  return hit;
}

function armObjTexture(a, group){
  const over = (a.textures || {})[group];
  if(over) return over;
  const live = ARM.assets.get(armAssetKey(a));
  const ob = live && live.view && live.view.objects[group];
  return ob ? ob.texture_file || '' : '';
}

/* 100k: a main sheet, then an attachment sheet if wanted, for every object
   of a file from disk at once, each object taking the one it is drawn on */
async function armPickSheetsAll(key){
  const a = armProj().assets.find(x => armAssetKey(x) === key);
  const live = ARM.assets.get(key);
  if(!a || !live || !live.view) return;
  const pick = async title => {
    let r;
    try{ r = await api.post('/api/browse_file', {title, filter: 'Images|*.png;*.tga;*.dds;*.jpg;*.jpeg;*.texture;*.bmp'}); }
    catch(e){ toast(errText(e)); return ''; }
    if(!r || !r.path) return '';
    const ok = await api.post('/api/armory/allow_texture', {path: r.path}).catch(() => ({}));
    if(!ok.ok){ toast(tt('armory.not_an_image')); return ''; }
    return r.path;
  };
  const main = await pick(tt('armory.sheets_all_main'));
  if(!main) return;
  const objs = live.view.objects;
  const att = objs.some(o => o.sheets === 'attach') ? await pick(tt('armory.sheets_all_attach')) : '';
  a.textures = a.textures || {};
  for(const o of objs) a.textures[o.index] = o.sheets === 'attach' && att ? att : main;
  armSave();
  armLoadSkin(a, live);
  armPaintAssets(); armFrame();
}
async function armPickTexture(key, group){
  const a = armProj().assets.find(x => armAssetKey(x) === key);
  if(!a) return;
  let r;
  try{ r = await api.post('/api/browse_file', {title: tt('armory.pick_sheet_title'),
    filter: 'Images|*.png;*.tga;*.dds;*.jpg;*.jpeg;*.texture;*.bmp'}); }
  catch(e){ toast(errText(e)); return; }
  if(!r || !r.path) return;
  const ok = await api.post('/api/armory/allow_texture', {path: r.path}).catch(() => ({}));
  if(!ok.ok){ toast(tt('armory.not_an_image')); return; }
  a.textures = a.textures || {};
  a.textures[group] = r.path;
  armSave();
  const live = ARM.assets.get(key);
  if(live) armLoadSkin(a, live);
  armPaintAssets();
}

function armImageOnce(src){
  return new Promise((res, rej) => {
    const img = new Image();
    img.onload = () => res(img);
    img.onerror = () => rej(new Error(src));
    img.src = src;
  });
}
/* A sheet from this toolkit's server. Windows refuses the odd connection to it
   before the server ever sees the request, and an object then stood bare for
   good; such a sheet is asked for again until it arrives. Only the server
   answering with an error ends it, since asking again will not change that. */
async function armImage(url){
  try{ return await armImageOnce(url); }catch(e){}
  for(let wait = 250;; wait = Math.min(wait * 2, 2000)){
    let blob = null;
    try{
      const r = await fetch(url);
      if(!r.ok) throw new Error(url + ' (' + r.status + ')');
      blob = await r.blob().catch(() => null);
    }catch(e){
      if(!(e instanceof TypeError)) throw e;   // a TypeError is the connection, not the answer
    }
    if(blob){
      const obj = URL.createObjectURL(blob);
      try{ return await armImageOnce(obj); }finally{ URL.revokeObjectURL(obj); }
    }
    await new Promise(ok => setTimeout(ok, wait));
  }
}

/* An entry's skin is its main and attachment sheets glued side by side, the
   way the game lays them out and the viewer draws them (viewer3d.js). An
   external model's objects each have their own sheet. */
const ARM_TEX_WAIT = [600, 1200, 2400, 4800];
async function armLoadSkin(a, live){
  const gl = armGl();
  if(!gl || !live.view) return;
  if(a.kind === 'external'){
    live.objTex = live.objTex || {};
    for(const ob of live.view.objects){
      const file = armObjTexture(a, ob.index);
      if(!file){ live.objTex[ob.index] = null; continue; }
      try{
        await armAllow(file);
        const img = await armImage(armSheetUrl(file));
        live.objTex[ob.index] = armTexture(img, 1);
        (live.objImg = live.objImg || {})[ob.index] = img;
      }catch(e){ live.objTex[ob.index] = null; }
    }
    armFrame(); armThumbsPaint(true);
    return;
  }
  const mine = (live.view.skins || [])[a.skin || 0];
  live.tex = null; live.uScale = 0.5;
  // 100l: a sheet edited or swapped in the Textures tab stands in for the mod's
  const over = a.over || {};
  const skin = Object.assign({}, mine || {}, over.main ? {rel: over.main, exists: true} : {},
    over.attach ? {attach: over.attach, attach_exists: true} : {});
  if(!skin.exists){ armFrame(); return; }
  const url = rel => (rel === over.main || rel === over.attach) ? armSheetUrl(rel) : `/model_texture?mod=${enc(a.mod)}&rel=${enc(rel)}`;
  // 2026-11-24: a server answering with an error for a sheet (busy converting
  // it, or with the model) asked again four times before the model stands bare
  const image = async rel => {
    for(let n = 0; ; n++){
      try{ return await armImage(url(rel) + (n ? '&try=' + n : '')); }
      catch(e){ if(n >= ARM_TEX_WAIT.length) throw e; await new Promise(ok => setTimeout(ok, ARM_TEX_WAIT[n])); }
    }
  };
  try{
    await armAllow(over.main); await armAllow(over.attach);
    const main = await image(skin.rel);
    const same = skin.attach && skin.attach.toLowerCase() === skin.rel.toLowerCase();
    let img = main;
    if(skin.attach && skin.attach_exists && !same){
      try{ img = v3Atlas(main, await image(skin.attach)); }catch(e){ img = main; }
    }else if(skin.attach && !same){
      live.uScale = 1.0;       // named and not here: the game repeats the main sheet
    }
    if(same) live.uScale = 1.0;
    live.tex = armTexture(img, live.uScale);
    live.img = img;
  }catch(e){ live.tex = null; }
  armFrame(); armThumbsPaint(true);
}

/* --- GL -------------------------------------------------------------------- */

/* 2026-12-11, a Firefox user: the card maker drew no model and no
   thumbnails, and Brave did. His Firefox gave no WebGL (webgl.disabled, as
   privacy setups such as LibreWolf and arkenfox set it), and nothing said
   so. Armory Studio and the card maker now say it, and how to turn it on;
   and since 2026-12-26 a card that refuses the program too (gl3d.js). */
function armNoGlHtml(){
  return armGl() ? '' : glWhyHtml(ARM.glNo);
}

function armGl(){
  if(ARM.glNo) return null;      // the card refused the program: not built again on every frame
  if(ARM.gl && !ARM.gl.isContextLost()) return ARM.gl;
  const c = document.createElement('canvas');
  c.width = 640; c.height = 480;
  const gl = glContext(c, {antialias: true, alpha: false, preserveDrawingBuffer: true});
  if(!gl) return null;
  gl.getExtension('OES_standard_derivatives');
  c.addEventListener('webglcontextlost', e => { e.preventDefault(); });
  c.addEventListener('webglcontextrestored', () => {
    ARM.gl = null; armGl();
    for(const live of ARM.assets.values()){ live.buf = null; if(live.geo) armUpload(live); armLoadSkin(live.asset, live); }
    armFrame();
  });
  ARM.glCanvas = c; ARM.gl = gl;
  // the plain program now, a bake light's the first time an object needs it
  // (armUseProg); the same attribute slots in each
  ARM.progs = {};
  ARM.mkProg = kind => {
    const p = gl.createProgram();
    gl.attachShader(p, glShader(gl, gl.VERTEX_SHADER, ARM_VERT));
    gl.attachShader(p, glShader(gl, gl.FRAGMENT_SHADER, armFrag(kind)));
    ['aPos', 'aNormal', 'aUv', 'aPart'].forEach((n, i) => gl.bindAttribLocation(p, i, n));
    if(!glLink(gl, p)) throw new Error(tt('gl3d.no_why'));
    const loc = {};
    for(const n of ['aPos', 'aNormal', 'aUv', 'aPart']) loc[n] = gl.getAttribLocation(p, n);
    for(const n of ARM_UNIFORMS) loc[n] = gl.getUniformLocation(p, n);
    return ARM.progs[kind] = {p, loc, kind};
  };
  try{ armUseProg('plain'); }catch(e){
    if(!gl.isContextLost()){ ARM.glNo = GL3D.last; ARM.gl = null; }
    return null;
  }
  gl.enable(gl.DEPTH_TEST);
  return gl;
}
// the program armRender draws with: 'plain', or the bake light the objects on
// show are under live (armLitMode 1: 'light', 3: 'pbr', both: 'both'). A light's
// program the card refuses leaves the plain one, so the model stays in sight.
function armUseProg(kind){
  let pr = ARM.progs[kind];
  if(!pr) try{ pr = ARM.mkProg(kind); }catch(e){
    if(kind === 'plain') throw e;
    pr = ARM.progs[kind] = ARM.progs.plain;
    toast(tt('gl3d.no_light', {why: (GL3D.last || {}).why || e.message}), 9000);
  }
  ARM.prog = pr.p; ARM.loc = pr.loc; ARM.progKind = kind;
}
const ARM_UNIFORMS = ['uProj', 'uView', 'uModel', 'uTex', 'uHasTex', 'uUScale', 'uHi', 'uSel', 'uFlip', 'uXray', 'uCrop', 'uNTex', 'uHasN',
                  'uCard', 'uMask', 'uLAmt', 'uAmb', 'uLevel', 'uPoint', 'uLDir', 'uLPos', 'uLN',
                  'uLit', 'uLitAmb', 'uLitSoft', 'uMaskCol',
                  'uSTex', 'uShTex', 'uLitSh', 'uLitN', 'uHasS', 'uFlipG', 'uHasSh', 'uShScale', 'uShSpan',
                  'uShZmax', 'uShZspan', 'uShX', 'uShY', 'uShLo', 'uKN', 'uKPt', 'uKStr', 'uKDir', 'uKPos',
                  'uCyEnv', 'uCyLut', 'uCyAt', 'uCyRows', 'uCyView', 'uCySunN', 'uCyHasAt', 'uCyLutR', 'uCyMix',
                  'uCyMix2', 'uCyObj', 'uCyAlb', 'uCySun', 'uCySunA', 'uCyAo', 'uCyM1', 'uCyM2'];

function armUpload(live){
  const gl = armGl();
  if(!gl || !live.geo) return;
  const g = live.geo;
  const mk = (data, type) => { const b = gl.createBuffer(); gl.bindBuffer(type, b); gl.bufferData(type, data, gl.STATIC_DRAW); return b; };
  live.buf = {
    pos: mk(g.positions, gl.ARRAY_BUFFER),
    nrm: mk(g.normals || new Float32Array(g.vertices * 3), gl.ARRAY_BUFFER),
    uv: mk(g.uvs || new Float32Array(g.vertices * 2), gl.ARRAY_BUFFER),
    idx: mk(g.indices, gl.ELEMENT_ARRAY_BUFFER),
  };
}
function armFreeBuffers(live){
  const gl = ARM.gl;
  if(!gl || !live.buf) return;
  for(const b of Object.values(live.buf)) gl.deleteBuffer(b);
  live.buf = null;
}
function armTexture(img, uScale){
  const gl = armGl();
  const t = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, t);
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
  const pot = n => n > 0 && (n & (n - 1)) === 0;
  if(pot(img.width) && pot(img.height)){
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  }else{
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }
  return t;
}

/* --- matrices -------------------------------------------------------------- */

function armMul(a, b){
  const o = new Array(16).fill(0);
  for(let c = 0; c < 4; c++) for(let r = 0; r < 4; r++){
    let s = 0;
    for(let k = 0; k < 4; k++) s += a[k*4 + r] * b[c*4 + k];
    o[c*4 + r] = s;
  }
  return o;
}
const armTrans = (x, y, z) => [1,0,0,0, 0,1,0,0, 0,0,1,0, x,y,z,1];
const armScale = (x, y, z) => [x,0,0,0, 0,y,0,0, 0,0,z,0, 0,0,0,1];
function armRot(rx, ry, rz){
  const d = Math.PI / 180;
  const [a, b, c] = [rx*d, ry*d, rz*d];
  const X = [1,0,0,0, 0,Math.cos(a),Math.sin(a),0, 0,-Math.sin(a),Math.cos(a),0, 0,0,0,1];
  const Y = [Math.cos(b),0,-Math.sin(b),0, 0,1,0,0, Math.sin(b),0,Math.cos(b),0, 0,0,0,1];
  const Z = [Math.cos(c),Math.sin(c),0,0, -Math.sin(c),Math.cos(c),0,0, 0,0,1,0, 0,0,0,1];
  return armMul(Z, armMul(Y, X));
}
/* An object's matrix in the game's own space: about its pivot, scale, then
   turn, then move. The page mirrors x once on top, as the viewer does. */
function armObjMatrix(o, pivot){
  const [px, py, pz] = pivot || [0, 0, 0];
  let m = armTrans(-px, -py, -pz);
  m = armMul(armScale(o.s[0], o.s[1], o.s[2]), m);
  m = armMul(armRot(o.r[0], o.r[1], o.r[2]), m);
  m = armMul(armTrans(px + o.t[0], py + o.t[1], pz + o.t[2]), m);
  return m;
}
const ARM_MIRROR = [-1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1];

/* --- the viewport ---------------------------------------------------------- */

function armMountView(){
  const host = document.getElementById('armView');
  if(!host) return;
  if(!ARM.view){
    ARM.view = document.createElement('canvas');
    ARM.view.className = 'armcanvas';
    armInstallControls(ARM.view);
    // 2026-11-24: Shift + click is a view control, never a text selection
    ARM.view.addEventListener('mousedown', e => { if(e.shiftKey) e.preventDefault(); });
  }
  host.appendChild(ARM.view);
  if(typeof armViewWire === 'function') armViewWire();
  if(!ARM.resizeObs){
    ARM.resizeObs = new ResizeObserver(() => armFrame());
  }
  ARM.resizeObs.disconnect();
  ARM.resizeObs.observe(host);
}

function armFrame(){
  if(ARM.frameAsked) return;
  ARM.frameAsked = true;
  const go = () => { ARM.frameAsked = false; armDraw(); };
  // requestAnimationFrame never fires in a hidden tab (memory: two WebGL
  // traps); a draw asked for there waits for the tab to come back
  if(document.hidden){
    const back = () => { document.removeEventListener('visibilitychange', back); go(); };
    document.addEventListener('visibilitychange', back);
  }else requestAnimationFrame(go);
}

function armVisibleObjects(){
  // the detail view (armobj.js) shows its one object and nothing else
  if(ARM.detail) return armProj().objects.filter(o => o.id === ARM.detail.id);
  return armProj().objects.filter(o => !o.hidden && !armCollHidden(o));
}
function armCollHidden(o){
  if(!o.coll) return false;
  const c = armProj().collections.find(x => x.id === o.coll);
  return !!(c && c.hidden);
}

function armBounds(objs){
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for(const o of objs){
    // o.post: the card maker's own move of an object, on top (cardgen.js, cgXf)
    const om = o.post ? armMul(o.post, armObjMatrix(o, armPivot(o))) : armObjMatrix(o, armPivot(o));
    for(const pc of o.src || []){
      const live = ARM.assets.get(pc.asset);
      if(!live || !live.geo) continue;
      const m = pc.xf ? armMul(om, pc.xf) : om;
      const P = armPieceP(live, pc);
      armPieceEach(live, pc, v => {
        const x = P[v*3], y = P[v*3+1], z = P[v*3+2];
        const w = [m[0]*x + m[4]*y + m[8]*z + m[12], m[1]*x + m[5]*y + m[9]*z + m[13], m[2]*x + m[6]*y + m[10]*z + m[14]];
        for(let k = 0; k < 3; k++){ if(w[k] < lo[k]) lo[k] = w[k]; if(w[k] > hi[k]) hi[k] = w[k]; }
      }, 3);
    }
  }
  return lo[0] === Infinity ? null : [lo, hi];
}
function armFrameAll(){
  const b = armBounds(armVisibleObjects());
  if(b){
    const [lo, hi] = b;
    ARM.cam.target = [-(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2];
    ARM.cam.dist = Math.max(0.5, Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) * 1.15);
  }
  armFrame();
}

function armCamera(aspect){
  const c = ARM.cam;
  const eye = [c.target[0] + c.dist * Math.cos(c.pitch) * Math.sin(c.yaw),
               c.target[1] + c.dist * Math.sin(c.pitch),
               c.target[2] + c.dist * Math.cos(c.pitch) * Math.cos(c.yaw)];
  return {proj: c.ortho ? armOrtho(c.dist, aspect) : v3Perspective(0.75, aspect, Math.max(0.01, c.dist / 200), c.dist * 20),
          view: v3LookAt(eye, c.target, [0, 1, 0]), eye};
}
function armOrtho(dist, aspect){
  const h = dist * 0.42, w = h * aspect, n = -dist * 20, f = dist * 20;
  return [1/w,0,0,0, 0,1/h,0,0, 0,0,-2/(f-n),0, 0,0,-(f+n)/(f-n),1];
}

/* Draws into the shared context, at `w` x `h`, the objects given. */
function armRender(objs, w, h, cam, opts){
  const gl = armGl();
  if(!gl) return false;
  const o = opts || {};
  if(ARM.glCanvas.width < w || ARM.glCanvas.height < h){
    ARM.glCanvas.width = Math.max(ARM.glCanvas.width, w);
    ARM.glCanvas.height = Math.max(ARM.glCanvas.height, h);
  }
  // the bake's live light (armlit.js): each object's shadow map first, off screen
  if(!o.plain && !o.mask && typeof armLitShadows === 'function') armLitShadows(gl, armLitShadowItems(objs, o, 1));
  // and the Cycles look's shadow atlases (armcycles.js), under PBR Bake
  if(!o.plain && !o.mask && typeof armCyShadows === 'function') armCyShadows(gl, armLitShadowItems(objs, o, 3));
  gl.viewport(0, ARM.glCanvas.height - h, w, h);
  gl.enable(gl.SCISSOR_TEST);
  gl.scissor(0, ARM.glCanvas.height - h, w, h);
  const bg = o.bg || [0.16, 0.18, 0.21];
  if(!o.noClear){
    gl.clearColor(bg[0], bg[1], bg[2], 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  }
  // the bake lights' program only while one of these objects is under one live
  // (a baked texture shown as it is, mode 2, needs only the plain one)
  const modes = new Set(!o.plain && typeof armLitMode === 'function' ? objs.map(armLitMode) : []);
  armUseProg(modes.has(1) && modes.has(3) ? 'both' : modes.has(1) ? 'light' : modes.has(3) ? 'pbr' : 'plain');
  gl.useProgram(ARM.prog);
  const L = ARM.loc;
  gl.uniformMatrix4fv(L.uProj, false, new Float32Array(cam.proj));
  gl.uniformMatrix4fv(L.uView, false, new Float32Array(cam.view));
  gl.uniform1f(L.uFlip, o.faceOrient ? -1 : 1);
  // the card maker's light (cardgen.js); the viewport's own otherwise
  const lt = o.light;
  gl.uniform1f(L.uCard, lt ? 1 : 0);
  gl.uniform1f(L.uMask, o.mask ? 1 : 0);
  gl.uniform3fv(L.uMaskCol, o.maskCol || [1, 1, 1]);
  // the viewport's own shading (armedit.js): never a card's, a mask's or a thumbnail's
  const live3d = !o.plain && !o.mask;
  const xray = live3d && typeof armXrayOn === 'function' && armXrayOn();
  const wire = live3d && ARM.shade === 'wire';
  if(lt){
    // lt.list: its lamps, at most four (one lamp given as lt itself before)
    const list = (lt.list || [lt]).slice(0, 4), amt = new Float32Array(4), pt = new Float32Array(4), dir = new Float32Array(12), pos = new Float32Array(12);
    list.forEach((x, i) => { amt[i] = x.amount; pt[i] = x.point ? 1 : 0; dir.set(x.dir, i * 3); pos.set(x.pos || [0, 0, 0], i * 3); });
    gl.uniform1f(L.uAmb, lt.ambient); gl.uniform1f(L.uLevel, lt.level); gl.uniform1f(L.uLN, list.length);
    gl.uniform1fv(L.uLAmt, amt); gl.uniform1fv(L.uPoint, pt); gl.uniform3fv(L.uLDir, dir); gl.uniform3fv(L.uLPos, pos);
  }
  // the pre-render panel's light on the objects it is about to bake (armlit.js)
  const litOf = !o.plain && typeof armLitMode === 'function' ? armLitMode : () => 0;
  if(ARM.progKind !== 'plain' && ARM.progKind !== 'pbr' && typeof armLitUniforms === 'function') armLitUniforms(gl, L);
  if((ARM.progKind === 'pbr' || ARM.progKind === 'both') && typeof armCyUniforms === 'function') armCyUniforms(gl, L);
  if(xray && !wire){ gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); }
  // Wireframe: the faces only as depth, so the wires behind them hide (with
  // X-ray, not even that)
  if(wire) gl.colorMask(false, false, false, false);
  const bindTex = (live, pc, ob) => {
    // a dyed object draws from its own crop of the sheet (armobj.js)
    const dyed = typeof armDyedTexture === 'function' ? armDyedTexture(ob, pc) : null;
    // 100l: an object wearing a sheet of its own (armtex.js)
    // under the pre-render panel's live light, the sheet it wore before its bake
    const sheet = !o.plain && typeof armLitSheetOf === 'function' ? armLitSheetOf(ob) : ob.sheet;
    const own = !dyed && sheet && typeof armSheetTex === 'function' ? armSheetTex(sheet) : null;
    gl.uniform1f(L.uLit, litOf(ob));
    const tex = dyed ? dyed.tex : own ? own : live.objTex ? live.objTex[pc.group] : live.tex;
    gl.uniform1f(L.uHasTex, tex ? 1 : 0);
    // a dyed crop of a worn sheet is laid out as that sheet, one copy wide
    gl.uniform1f(L.uUScale, own || live.objTex || (dyed && ob.sheet) ? 1.0 : (live.uScale || 0.5));
    gl.uniform4fv(L.uCrop, dyed ? dyed.crop : [0, 0, 1, 1]);
    if(tex){ gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tex); gl.uniform1i(L.uTex, 0); }
    const nTex = dyed && dyed.nTex && (!o.plain || o.card) ? dyed.nTex : null;
    gl.uniform1f(L.uHasN, nTex ? 1 : 0);
    if(nTex){ gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, nTex); gl.uniform1i(L.uNTex, 1); gl.activeTexture(gl.TEXTURE0); }
    // under the bake's live light: its spec, normal and shadow maps (armlit.js)
    if(typeof armLitBindMaps === 'function') armLitBindMaps(gl, L, ob, litOf(ob));
    else gl.uniform1f(L.uLitN, 0);
    if(typeof armCyBindObj === 'function') armCyBindObj(gl, L, ob, litOf(ob));
  };
  // the card maker's own move and turn of the whole model (99m), in the
  // game's space, under the page's mirror
  const top = o.pre ? armMul(ARM_MIRROR, o.pre) : ARM_MIRROR;
  for(const ob of (wire && xray ? [] : objs)){
    // posed by the animation previewer (armanim.js): already in the game's
    // space, its own move, turn and scale in it
    // a card (95m) is drawn plain, but posed
    const posed = (!o.plain || o.card) && typeof armAnimGeoFor === 'function' ? armAnimGeoFor(ob, o.card) : null;
    if(posed){
      gl.uniformMatrix4fv(L.uModel, false, new Float32Array(ob.post ? armMul(top, ob.post) : top));
      gl.uniform1f(L.uHi, (live3d && ARM.hover === ob.id) || (o.hi && o.hi.has(ob.id)) ? 1 : 0);
      gl.uniform1f(L.uSel, 0);               // selected is an outline now (armedit.js)
      gl.uniform1f(L.uXray, xray ? 1 : 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, posed.glPos);
      gl.enableVertexAttribArray(L.aPos); gl.vertexAttribPointer(L.aPos, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, posed.glNrm);
      gl.enableVertexAttribArray(L.aNormal); gl.vertexAttribPointer(L.aNormal, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, posed.glUv);
      gl.enableVertexAttribArray(L.aUv); gl.vertexAttribPointer(L.aUv, 2, gl.FLOAT, false, 0, 0);
      if(typeof armCyPart === 'function') armCyPart(gl, L, posed, posed.idx, posed.vertices);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, posed.glIdx);
      for(const r of posed.ranges){
        const live = ARM.assets.get(r.pc.asset);
        if(!live) continue;
        bindTex(live, r.pc, ob);
        gl.drawElements(gl.TRIANGLES, r.count, gl.UNSIGNED_SHORT, r.start * 2);
      }
      continue;
    }
    const om = armMul(ob.post ? armMul(top, ob.post) : top, armObjMatrix(ob, armPivot(ob)));
    for(const pc of ob.src || []){
      const live = ARM.assets.get(pc.asset);
      if(!live || !live.buf || !live.geo) continue;
      const g = live.geo.groups[pc.group];
      if(!g) continue;
      gl.uniformMatrix4fv(L.uModel, false, new Float32Array(pc.xf ? armMul(om, pc.xf) : om));
      bindTex(live, pc, ob);
      gl.uniform1f(L.uHi, (live3d && ARM.hover === ob.id) || (o.hi && o.hi.has(ob.id)) ? 1 : 0);
      gl.uniform1f(L.uSel, 0);
      gl.uniform1f(L.uXray, xray ? 1 : 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, armPosBuffer(live, pc));
      gl.enableVertexAttribArray(L.aPos); gl.vertexAttribPointer(L.aPos, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, pc.nrm ? armNrmBuffer(live, pc) : live.buf.nrm);
      gl.enableVertexAttribArray(L.aNormal); gl.vertexAttribPointer(L.aNormal, 3, gl.FLOAT, false, 0, 0);
      // an unstacked bake's object under the live light draws on its UVs from before (armlit.js)
      const upc = !o.plain && typeof armLitPiece === 'function' ? armLitPiece(ob, pc) : pc;
      gl.bindBuffer(gl.ARRAY_BUFFER, upc.uv && typeof armUvBuffer === 'function' ? armUvBuffer(live, upc) : live.buf.uv);
      gl.enableVertexAttribArray(L.aUv); gl.vertexAttribPointer(L.aUv, 2, gl.FLOAT, false, 0, 0);
      if(typeof armCyPart === 'function') armCyPart(gl, L, live, live.geo.indices, live.geo.positions.length / 3);
      if(pc.tris || pc.weld || pc.flip){
        const sub = armPieceBuffer(live, pc);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, sub.buf);
        gl.drawElements(gl.TRIANGLES, sub.count, gl.UNSIGNED_SHORT, 0);
      }else{
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, live.buf.idx);
        gl.drawElements(gl.TRIANGLES, g.count, gl.UNSIGNED_SHORT, g.start * 2);
      }
    }
  }
  gl.colorMask(true, true, true, true);
  gl.disable(gl.BLEND); gl.depthMask(true);
  // 2026-11-23: Solid + wire draws the wires over the shaded model
  if((wire || (live3d && ARM.shade === 'both')) && typeof armWireDraw === 'function') armWireDraw(objs, cam, top);
  gl.disable(gl.SCISSOR_TEST);
  return true;
}

/* What each object under the bake's live light is drawn with, for its shadow
   map: the same buffers and matrices as armRender's own pass below, and the
   positions its extent is measured on (bStart/bCount into I, or all of P). */
function armLitShadowItems(objs, o, mode){
  const top = o.pre ? armMul(ARM_MIRROR, o.pre) : ARM_MIRROR, items = [];
  for(const ob of objs){
    if(armLitMode(ob) !== mode) continue;
    const draws = [];
    const posed = typeof armAnimGeoFor === 'function' ? armAnimGeoFor(ob, o.card) : null;
    if(posed){
      const model = ob.post ? armMul(top, ob.post) : top;
      const P = posed.outPos || posed.positions;
      posed.ranges.forEach((r, k) => draws.push({model, pos: posed.glPos, idx: posed.glIdx, idxStart: r.start, count: r.count,
                                                 P: k ? new Float32Array(0) : P, I: null,
                                                 holder: posed, partI: posed.idx, partN: posed.vertices}));
    }else{
      const om = armMul(ob.post ? armMul(top, ob.post) : top, armObjMatrix(ob, armPivot(ob)));
      for(const pc of ob.src || []){
        const live = ARM.assets.get(pc.asset);
        if(!live || !live.buf || !live.geo) continue;
        const g = live.geo.groups[pc.group];
        if(!g) continue;
        const model = pc.xf ? armMul(om, pc.xf) : om;
        const sub = pc.tris || pc.weld || pc.flip ? armPieceBuffer(live, pc) : null;
        draws.push({model, pos: armPosBuffer(live, pc), idx: sub ? sub.buf : live.buf.idx, idxStart: sub ? 0 : g.start,
                    count: sub ? sub.count : g.count, P: armPieceP(live, pc), I: live.geo.indices, bStart: g.start, bCount: g.count,
                    holder: live, partI: live.geo.indices, partN: live.geo.positions.length / 3});
      }
    }
    if(draws.length) items.push({ob, draws, posed: !!posed});
  }
  return items;
}

function armDraw(){
  const view = ARM.view;
  // 2026-11-23: a texture landing while the card maker is shown redraws it
  if(state.mode === 'cards' && typeof cgTexturesIn === 'function') cgTexturesIn();
  if(!view || !view.isConnected || state.mode !== 'armory') return;
  const r = view.parentElement.getBoundingClientRect();
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = Math.max(64, Math.round(r.width * dpr)), h = Math.max(64, Math.round(r.height * dpr));
  if(view.width !== w || view.height !== h){ view.width = w; view.height = h; }
  const cam = armCamera(w / h);
  if(typeof armAnimPose === 'function') armAnimPose();
  const objs = armVisibleObjects();
  // which objects have PBR maps for the bake's live light (armlit.js)
  if(typeof armLitMapsCheck === 'function') armLitMapsCheck();
  // PBR Bake's light, measured in Blender, only once Render mode or the panel wants it
  if(typeof armCyCheck === 'function' && typeof armLitPbrWanted === 'function' && armLitPbrWanted()) armCyCheck();
  if(!armRender(objs, w, h, cam, {faceOrient: ARM.faceOrient})) return;
  if(typeof armEditDraw === 'function') armEditDraw();
  if(typeof armOutlineDraw === 'function') armOutlineDraw(objs, cam, w, h);
  const ctx = view.getContext('2d');
  ctx.drawImage(ARM.glCanvas, 0, 0, w, h, 0, 0, w, h);
  if(typeof armOverlay === 'function') armOverlay(ctx, w, h, cam);
}

/* --- thumbnails ------------------------------------------------------------ */

function armThumbsPaint(fresh){
  if(fresh) ARM.thumbs.clear();
  const imgs = document.querySelectorAll('img.armthumb[data-thumb]');
  if(!imgs.length) return;
  const S = 128;
  for(const img of imgs){
    const k = img.dataset.thumb;
    if(ARM.thumbs.has(k)){ img.src = ARM.thumbs.get(k); continue; }
    let ob;
    if(k.startsWith('o:')){
      // an object of the model (the Objects panel's tiles): drawn as it is, dye and all
      ob = armObj(+k.split(':')[1]);
      if(!ob || !(ob.src || []).length || ob.src.some(pc => { const l = ARM.assets.get(pc.asset); return !l || !l.geo || !l.buf; })) continue;
    }else{
      const cut = k.lastIndexOf('|');
      const key = k.slice(0, cut), group = +k.slice(cut + 1);
      const live = ARM.assets.get(key);
      if(!live || !live.geo || !live.buf) continue;
      ob = {id: -1, src: [{asset: key, group}], t: [0,0,0], r: [0,0,0], s: [1,1,1]};
    }
    const b = armBounds([ob]);
    if(!b) continue;
    const [lo, hi] = b;
    const target = [-(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2];
    const dist = Math.max(0.05, Math.hypot(hi[0]-lo[0], hi[1]-lo[1], hi[2]-lo[2]) * 1.1);
    const eye = [target[0] + dist * 0.55, target[1] + dist * 0.25, target[2] + dist * 0.8];
    const cam = {proj: v3Perspective(0.75, 1, dist / 100, dist * 10), view: v3LookAt(eye, target, [0, 1, 0])};
    if(!armRender([ob], S, S, cam, {plain: true, bg: [0.21, 0.24, 0.28]})) return;
    const c = document.createElement('canvas'); c.width = c.height = S;
    c.getContext('2d').drawImage(ARM.glCanvas, 0, 0, S, S, 0, 0, S, S);
    const url = c.toDataURL('image/jpeg', 0.82);
    ARM.thumbs.set(k, url);
    img.src = url;
  }
  armFrame();
}

/* --- viewport controls (95g makes them Blender's) -------------------------- */

/* Two ways to steer the view, chosen on the bar (setting armory_nav):

   Simple, the default, for anyone: a left drag turns the view round the
   model, a right drag (or Shift + left drag) moves it, the wheel zooms, a
   click selects (Shift adds) and Ctrl + left drag draws a box. A double
   click frames what is under it.

   Blender (95g): middle drag orbits, Shift+middle pans, Ctrl+middle zooms,
   the wheel zooms; left click selects and left drag draws a box. Alt+left
   stands in for the middle button on a mouse or pad without one.

   In either, a G, R or S under way (armview.js) takes the mouse while it
   lasts, and the gizmo's drag orbits. */
const armNav = () => ((state.settings || {}).armory_nav === 'blender' ? 'blender' : 'simple');
function armNavSet(v){
  state.settings.armory_nav = v;
  api.post('/api/settings', {armory_nav: v}).catch(() => {});
  if(typeof armPaintSliders === 'function') armPaintSliders();
}
/* What a press does: 'orbit', 'pan', 'zoom', 'box', or 'turn' (orbit when it
   moves, a select when it does not). Blender's middle button reads its
   modifier as it moves, as it always has. */
function armNavAct(e, giz){
  if(giz) return 'orbit';
  if(armNav() === 'blender'){
    if(e.button === 0 && !e.altKey) return 'box';
    if(e.button === 1 || (e.button === 0 && e.altKey)) return 'mid';
    return 'none';
  }
  if(e.button === 0) return e.ctrlKey || e.metaKey ? 'box' : e.shiftKey ? 'panclick' : 'turn';
  if(e.button === 1 || e.button === 2) return 'pan';
  return 'none';
}
function armInstallControls(c){
  let drag = null;
  c.tabIndex = 0;
  c.addEventListener('pointerdown', e => {
    c.focus({preventScroll: true});
    if(typeof armPointerDown === 'function' && armPointerDown(e)) return;
    // the view gizmo (99k): a left drag on it orbits, a click looks down an axis
    const giz = e.button === 0 && typeof armGizmoHit === 'function' ? armGizmoHit(e) : null;
    const act = armNavAct(e, giz);
    // armBoxDrag and the click read `button` 0 for the left button's jobs
    drag = {x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, act,
            button: act === 'box' ? 0 : 1, moved: false, giz};
    c.setPointerCapture(e.pointerId);
    if(e.button === 1) e.preventDefault();
  });
  c.addEventListener('pointermove', e => {
    if(typeof armXformMove === 'function' && armXformMove(e)) return;
    if(!drag){
      if(typeof armGizmoHover === 'function' && armGizmoHover(e)){ if(typeof armHoverAt === 'function') armHoverAt(null); return; }
      if(typeof armHoverAt === 'function') armHoverAt(e);
      return;
    }
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if(Math.abs(e.clientX - drag.x0) + Math.abs(e.clientY - drag.y0) > 3) drag.moved = true;
    drag.x = e.clientX; drag.y = e.clientY;
    if(drag.act === 'box'){ if(typeof armBoxDrag === 'function') armBoxDrag(drag, e); return; }
    if(!drag.moved) return;
    let act = drag.act;
    if(act === 'mid') act = e.shiftKey && !drag.giz ? 'pan' : e.ctrlKey ? 'zoom' : 'orbit';
    if(act === 'turn') act = 'orbit';
    if(act === 'panclick') act = 'pan';
    if(act === 'pan') armPan(dx, dy);
    else if(act === 'zoom') ARM.cam.dist = Math.max(0.05, ARM.cam.dist * Math.exp(dy * 0.01));
    else if(act === 'orbit'){
      ARM.cam.yaw -= dx * 0.01;
      ARM.cam.pitch = Math.max(-1.5, Math.min(1.5, ARM.cam.pitch + dy * 0.01));
    }else return;
    armFrame();
  });
  c.addEventListener('pointerup', e => {
    const d = drag; drag = null;
    if(!d) return;
    if(d.giz){ if(!d.moved) armGizmoClick(d.giz); return; }
    if(d.box && typeof armBoxEnd === 'function'){ armBoxEnd(d, e); return; }
    const clicks = d.act === 'box' || d.act === 'turn' || d.act === 'panclick';
    if(!d.moved && clicks && e.button === 0 && typeof armClick === 'function') armClick(e);
  });
  c.addEventListener('dblclick', e => {
    // Simple: a double click frames what is under it, or everything
    if(armNav() !== 'simple' || e.button !== 0) return;
    const sel = armSelected();
    if(typeof armFrameObjects === 'function') armFrameObjects(sel.length ? sel : armVisibleObjects());
    else armFrameAll();
  });
  c.addEventListener('pointerleave', () => {
    if(typeof armHoverAt === 'function') armHoverAt(null);
    if(ARM.gizmoHover){ ARM.gizmoHover = null; armFrame(); }
  });
  c.addEventListener('contextmenu', e => e.preventDefault());
  c.addEventListener('auxclick', e => e.preventDefault());
  c.addEventListener('keydown', e => { if(typeof armKey === 'function') armKey(e); });
  c.addEventListener('wheel', e => {
    e.preventDefault();
    ARM.cam.dist = Math.max(0.05, ARM.cam.dist * Math.exp(e.deltaY * 0.0012));
    armFrame();
  }, {passive: false});
}
function armPan(dx, dy){
  const c = ARM.cam;
  const k = c.dist * 0.0016;
  const right = [Math.cos(c.yaw), 0, -Math.sin(c.yaw)];
  const up = [-Math.sin(c.pitch) * Math.sin(c.yaw), Math.cos(c.pitch), -Math.sin(c.pitch) * Math.cos(c.yaw)];
  for(let i = 0; i < 3; i++) c.target[i] += (-dx * right[i] + dy * up[i]) * k;
}

/* --- the import dialog ----------------------------------------------------- */

async function armImportOpen(){
  state.armImp = state.armImp || {tab: 'mod', mod: state.src, by: 'units', q: '', picked: new Set(), path: ''};
  const imp = state.armImp;
  if(!imp.picked) imp.picked = new Set();
  if(!ARM.mods){
    try{ ARM.mods = (await api.get('/api/mods')).map(m => m.name); }catch(e){ ARM.mods = [state.src]; }
  }
  armImportPaint();
  overlay.classList.add('open');
  if(imp.tab === 'mod') armImportCatalogue();
}

function armImportPaint(){
  const imp = state.armImp;
  document.getElementById('modal').className = 'modal wide';
  modal.innerHTML = `<div class="armimp">
    <h3>${tt('armory.import_title')}</h3>
    <div class="mftabs">
      <button class="mftab${imp.tab === 'mod' ? ' on' : ''}" onclick="armImportTab('mod')">${tt('armory.from_a_mod')}</button>
      <button class="mftab${imp.tab === 'file' ? ' on' : ''}" onclick="armImportTab('file')">${tt('armory.from_a_file')}</button>
      <button class="mftab${imp.tab === 'library' ? ' on' : ''}" onclick="armImportTab('library')">${tt('armory.from_the_library')}</button>
      ${imp.tab === 'file' && !(imp.disk && imp.disk.folder) ? '' : `<span style="flex:1"></span>
        <button class="mini${armImpGallery() ? '' : ' on'}" onclick="armImportView('list')">${tt('armory.as_list')}</button>
        <button class="mini${armImpGallery() ? ' on' : ''}" onclick="armImportView('gallery')">${tt('armory.as_gallery')}</button>`}
    </div>
    <div id="armImpBody">${armImportBodyHtml()}</div>
    <div class="armimpfoot">
      <span class="count" id="armImpCount"></span><span style="flex:1"></span>
      <button onclick="closeModal()">${tt('common.close')}</button>
      <button class="primary" id="armImpGo" onclick="armImportGo()">${tt('armory.import')}</button>
    </div></div>`;
  armImportCount();
  armImpLibMount();
  if(imp.tab === 'file' && typeof armDiskRows === 'function') armDiskRows();
}
function armImportTab(t){ state.armImp.tab = t; armImportPaint(); if(t === 'mod') armImportCatalogue(); }

/* 99g: the dialog's lists as a List or a Gallery, as the Model entries tab
   has them: the gallery's tiles are 95a's (gallery.js), one WebGL context and
   only the tiles on screen fetched. A click on a tile picks it. Remembered. */
// 100j: the gallery is the default, under a new key so a List saved while
// List was the default does not hold it; a choice made since is kept
const armImpGallery = () => (state.settings || {}).armory_import_view2 !== 'list';
function armImportView(v){
  state.settings.armory_import_view2 = v;
  api.post('/api/settings', {armory_import_view2: v}).catch(() => {});
  armImportPaint();
  if(state.armImp.tab === 'mod') armImportRows();
}
function armImpTileHtml(k, mod, name, label, on, missing){
  if(missing) return `<div class="gtile gmissing" title="${esc(tt('armory.model_missing'))}"><canvas></canvas><span class="gname">${label}</span></div>`;
  return `<div class="gtile armimptile${on ? ' picked' : ''}" data-name="${esc(name)}" data-mod="${esc(mod)}" data-k="${esc(k)}" title="${esc(name)}">
    <canvas></canvas><span class="gname">${label}</span><span class="armimptick">✓</span>
    <button class="mini armimplook" onclick="event.stopPropagation();armImpLook('${esc(mod)}','${esc(name)}')" title="${esc(tt('armory.look_closer_title'))}">🔍</button></div>`;
}
/* 100j: a closer look before it is pulled in: the Models Editor's viewer over
   the dialog (orbit, zoom, skins, variations, animations), the dialog back
   live when it closes */
async function armImpLook(mod, name){
  if(mod === GAL_EXT) return armExtLook(name);
  // the list comes back where it was, not at its top (the tester's notes)
  const rows = document.getElementById('armImpRows'), top = rows ? rows.scrollTop : 0;
  const go = v3Open(mod, name);
  if(v3Back) v3Back.after = () => {
    armImportPaint();
    if(state.armImp.tab === 'mod') armImportRows();
    const el = document.getElementById('armImpRows');
    if(el) el.scrollTop = top;
  };
  await go;
}
function armImpTilePick(t, set, after){
  const k = t.dataset.k, on = !set.has(k);
  if(on) set.add(k); else set.delete(k);
  t.classList.toggle('picked', on);
  if(after) after();
  armImportCount();
}
function armImpLibMount(){
  // the library tab paints its own rows (armlib.js armLibPickRows), tiles and all
}
function armLibTileToggle(t){
  const s = state.armImp.libPicked, id = +t.dataset.k;
  if(s.has(id)) s.delete(id); else s.add(id);
  t.classList.toggle('picked', s.has(id));
  armImportCount();
}

function armImportBodyHtml(){
  const imp = state.armImp;
  if(imp.tab === 'file') return armDiskBodyHtml();
  if(imp.tab === 'library')
    return `<div id="armLibPick">${typeof armLibPickHtml === 'function' ? armLibPickHtml() : ''}</div>`;
  return `<div class="armimpctl">
      <select onchange="state.armImp.mod=this.value;state.armImp.picked.clear();armImportCatalogue()">${(ARM.mods || []).map(m =>
        `<option${m === imp.mod ? ' selected' : ''}>${esc(m)}</option>`).join('')}</select>
      ${[['units', 'armory.units'], ['entries', 'armory.model_entries'], ['characters', 'armory.view_characters'], ['mounts', 'armory.view_mounts'], ['engines', 'armory.view_engines']].map(([by, key]) =>
        `<button class="mini${imp.by === by ? ' on' : ''}" data-by="${by}" onclick="state.armImp.by='${by}';armImportRows()">${tt(key)}</button>`).join('')}
      <input id="armImpQ" placeholder="${esc(tt('armory.find'))}" value="${esc(imp.q)}" oninput="state.armImp.q=this.value;armImportRows()">
      <label class="count" title="${ttA('bmdb.show_soldier_title')}"><input type="checkbox"${galSoldierOn() ? ' checked' : ''}
        onchange="galSet('gallery_show_soldier',this.checked);armImportRows()"> ${tt('bmdb.show_soldier')}</label>
    </div>
    <div class="armimpctl armimpfilt" id="armImpFilt">${armImpFiltHtml()}</div>
    <div class="armimprows" id="armImpRows"><div class="count">${tt('armory.reading')}</div></div>`;
}

async function armImportCatalogue(){
  const imp = state.armImp;
  const mod = imp.mod;
  if(!ARM.catalogue[mod]){
    try{ ARM.catalogue[mod] = await api.get('/api/armory/catalogue?mod=' + enc(mod)); }
    catch(e){ const el = document.getElementById('armImpRows'); if(el) el.innerHTML = `<div class="w-bad">${esc(errText(e))}</div>`; return; }
  }
  // the From disk tab shares #armImpRows: a catalogue that came in after the
  // switch is not painted over the folder's models
  if(state.armImp.mod !== mod || state.armImp.tab !== 'mod') return;
  const f = document.getElementById('armImpFilt');
  if(f) f.innerHTML = armImpFiltHtml();
  armImportRows();
}

/* 100j: faction, category, class and culture, out of the units in the
   catalogue; an entry passes when a unit that passes uses it */
const ARM_IMP_FILTERS = [['fac', 'factions', 'armory.filter_faction'], ['cat', 'category', 'armory.filter_category'],
  ['cls', 'class', 'armory.filter_class'], ['cul', 'cultures', 'armory.filter_culture']];
function armImpFiltHtml(){
  const imp = state.armImp, cat = ARM.catalogue[imp.mod];
  imp.filt = imp.filt || {};
  if(!cat) return '';
  return ARM_IMP_FILTERS.map(([k, field, label]) => {
    const vals = new Set();
    for(const u of cat.units) [].concat(u[field] || []).forEach(v => v && vals.add(v));
    if(imp.filt[k] && !vals.has(imp.filt[k])) imp.filt[k] = '';
    const name = v => k === 'fac' && typeof facLabel === 'function' ? facLabel(v) : v;
    return `<select title="${esc(tt(label))}" onchange="state.armImp.filt.${k}=this.value;armImportRows()">
      <option value="">${tt(label)}: ${tt('armory.filter_any')}</option>${[...vals].sort((a, b) => name(a).localeCompare(name(b))).map(v =>
      `<option value="${esc(v)}"${imp.filt[k] === v ? ' selected' : ''}>${esc(name(v))}</option>`).join('')}</select>`;
  }).join('') + `<button class="mini" onclick="state.armImp.filt={};document.getElementById('armImpFilt').innerHTML=armImpFiltHtml();armImportRows()">${tt('armory.filter_clear')}</button>`;
}
function armImpUnitOk(u){
  const f = state.armImp.filt || {};
  return ARM_IMP_FILTERS.every(([k, field]) => !f[k] || [].concat(u[field] || []).includes(f[k]));
}
function armImpFiltering(){ const f = state.armImp.filt || {}; return ARM_IMP_FILTERS.some(([k]) => f[k]); }

/* Repaints the rows under the Find box only, never the box (memory: never
   repaint the box being typed in). */
function armImportRows(){
  const el = document.getElementById('armImpRows');
  const imp = state.armImp;
  const cat = ARM.catalogue[imp.mod];
  if(!el || !cat) return;
  document.querySelectorAll('.armimpctl .mini[data-by]').forEach(b => b.classList.toggle('on', b.dataset.by === imp.by));
  const q = imp.q.trim().toLowerCase();
  const CAP = 300;
  const filtering = armImpFiltering();
  let usedBy = null;
  if(filtering){
    usedBy = new Set();
    for(const u of cat.units) if(armImpUnitOk(u)) u.models.forEach(m => usedBy.add(m.name));
  }
  const lookBtn = name => `<button class="mini armimplook" onclick="event.preventDefault();event.stopPropagation();armImpLook('${esc(imp.mod)}','${esc(name)}')" title="${esc(tt('armory.look_closer_title'))}">🔍</button>`;
  let html = '', shown = 0, total = 0;
  const tiles = armImpGallery();
  const roleOf = (m) => m.role === 'soldier' ? tt('armory.role_soldier') : m.role === 'officer'
    ? tt('armory.role_officer', {n: m.n}) : tt('armory.role_upgrade', {n: m.n});
  const shownModels = u => {
    const ups = u.models.some(m => m.role === 'upgrade');
    return u.models.filter(m => m.role !== 'soldier' || galSoldierShown(ups));
  };
  if(imp.by === 'engines'){
    // 2026-12-05: siege engines, each opened from the mesh descr_engines.txt
    // names (the mod's, the game's or its packs'), as a model from disk
    for(const r of cat.engines || []){
      const label = `${r.engine}${r.culture && r.culture !== 'all' ? ' · ' + r.culture : ''}`;
      if(q && !label.toLowerCase().includes(q) && !r.mesh.toLowerCase().includes(q)) continue;
      total++;
      if(shown >= CAP) continue;
      shown++;
      const k = 'ext|' + r.path;
      html += `<div class="armimprow"><span class="armimpunit"><b>${esc(label)}</b>
        <span class="count">${esc(r.skeleton || '')}</span></span>
        <span class="armchips">${!r.path ? `<span class="armchip off" title="${esc(tt('armory.model_missing'))}">${esc(r.mesh)}</span>`
          : `<label class="armchip${imp.picked.has(k) ? ' on' : ''}"><input type="checkbox"${imp.picked.has(k) ? ' checked' : ''}
              onchange="armImportPick('${q1(esc(k))}', this.checked, this)"> ${esc(r.mesh.split('/').pop())}</label>`}</span></div>`;
    }
    if(total > shown) html += `<div class="count">${ttN('armory.more_rows', total - shown)}</div>`;
    el.innerHTML = html || `<div class="count">${tt('armory.nothing_matches')}</div>`;
    el.classList.remove('armimpgal');
    return;
  }
  if(imp.by === 'characters' || imp.by === 'mounts'){
    // 2026-12-04: models the EDU does not name - what a faction's generals,
    // captains, leader and heir wear, and what units ride (armtargets.py)
    const rows = (imp.by === 'mounts' ? cat.mounts : cat.characters) || [];
    for(const r of rows){
      const label = imp.by === 'mounts' ? `${r.mount}${r.class ? ' · ' + r.class : ''}`
        : `${typeof facLabel === 'function' ? facLabel(r.faction) : r.faction} · ${armCharKindLabel(r.kind)}${r.who ? ' · ' + r.who : ''}`;
      if(q && !label.toLowerCase().includes(q) && !r.entry.includes(q)) continue;
      if(imp.by === 'characters' && (state.armImp.filt || {}).fac && r.faction !== state.armImp.filt.fac) continue;
      total++;
      if(shown >= CAP) continue;
      shown++;
      const k = `${imp.mod}|${r.entry}|`;
      html += `<div class="armimprow"><span class="armimpunit"><b>${esc(label)}</b>
        ${r.campaign ? `<span class="count">${esc(r.campaign)}</span>` : ''}</span>
        <span class="armchips">${r.missing ? `<span class="armchip off" title="${esc(tt('armory.model_missing'))}">${esc(r.entry)}</span>`
          : `<label class="armchip${imp.picked.has(k) ? ' on' : ''}"><input type="checkbox"${imp.picked.has(k) ? ' checked' : ''}
              onchange="armImportPick('${esc(k)}', this.checked, this)"> ${esc(r.entry)}</label>${lookBtn(r.entry)}`}</span></div>`;
    }
    if(total > shown) html += `<div class="count">${ttN('armory.more_rows', total - shown)}</div>`;
    el.innerHTML = html || `<div class="count">${tt('armory.nothing_matches')}</div>`;
    el.classList.remove('armimpgal');
    return;
  }
  if(tiles && imp.by === 'units'){
    for(const u of cat.units){
      if(q && !u.type.toLowerCase().includes(q) && !u.models.some(m => m.name.includes(q))) continue;
      if(filtering && !armImpUnitOk(u)) continue;
      total++;
      if(shown >= CAP) continue;
      shown++;
      html += `<div class="gunit"><div class="gulabel"><b>${esc(u.type)}</b>
          <span class="count">${esc([u.category, u.class, u.mount].filter(Boolean).join(' · '))}</span></div>
        <div class="gurow">${shownModels(u).map(m => { const k = `${imp.mod}|${m.name}|${u.type}`;
          return armImpTileHtml(k, imp.mod, m.name, `<b>${esc(roleOf(m))}</b> ${esc(m.name)}`, imp.picked.has(k), m.missing); }).join('')}</div></div>`;
    }
  }else if(tiles){
    let row = '';
    for(const e of cat.entries){
      if(q && !e.name.toLowerCase().includes(q) && !e.mesh.toLowerCase().includes(q)) continue;
      if(usedBy && !usedBy.has(e.name.toLowerCase())) continue;
      total++;
      if(shown >= CAP) continue;
      shown++;
      const k = `${imp.mod}|${e.name}|`;
      row += armImpTileHtml(k, imp.mod, e.name, esc(e.name), imp.picked.has(k));
    }
    html = row ? `<div class="galgrid">${row}</div>` : '';
  }else if(imp.by === 'units'){
    for(const u of cat.units){
      if(q && !u.type.toLowerCase().includes(q) && !u.models.some(m => m.name.includes(q))) continue;
      if(filtering && !armImpUnitOk(u)) continue;
      total++;
      if(shown >= CAP) continue;
      shown++;
      html += `<div class="armimprow"><span class="armimpunit"><b>${esc(u.type)}</b>
        <span class="count">${esc([u.category, u.class, u.mount].filter(Boolean).join(' · '))}</span></span>
        <span class="armchips">${shownModels(u).map(m => {
          const k = `${imp.mod}|${m.name}|${u.type}`;
          const role = m.role === 'soldier' ? tt('armory.role_soldier') : m.role === 'officer'
            ? tt('armory.role_officer', {n: m.n}) : tt('armory.role_upgrade', {n: m.n});
          return m.missing ? `<span class="armchip off" title="${esc(tt('armory.model_missing'))}">${esc(role)}: ${esc(m.name)}</span>`
            : `<label class="armchip${imp.picked.has(k) ? ' on' : ''}"><input type="checkbox"${imp.picked.has(k) ? ' checked' : ''}
                onchange="armImportPick('${esc(k)}', this.checked, this)"> ${esc(role)}: ${esc(m.name)}</label>${lookBtn(m.name)}`;
        }).join('')}</span></div>`;
    }
  }else{
    for(const e of cat.entries){
      if(q && !e.name.toLowerCase().includes(q) && !e.mesh.toLowerCase().includes(q)) continue;
      if(usedBy && !usedBy.has(e.name.toLowerCase())) continue;
      total++;
      if(shown >= CAP) continue;
      shown++;
      const k = `${imp.mod}|${e.name}|`;
      html += `<label class="armimprow"><input type="checkbox"${imp.picked.has(k) ? ' checked' : ''}
          onchange="armImportPick('${esc(k)}', this.checked)">
        <b>${esc(e.name)}</b> <span class="count">${esc(e.mesh)} · ${esc(e.skeletons.join(', '))}</span>${lookBtn(e.name)}</label>`;
    }
  }
  if(total > shown) html += `<div class="count">${ttN('armory.more_rows', total - shown)}</div>`;
  el.innerHTML = html || `<div class="count">${tt('armory.nothing_matches')}</div>`;
  el.classList.toggle('armimpgal', tiles);
  if(tiles && typeof galMount === 'function') galMount(el, (name, t) => armImpTilePick(t, imp.picked), imp.mod, () => (imp.filt || {}).fac || '');
}
function armCharKindLabel(kind){
  return tt({general: 'armory.kind_general', captain: 'armory.kind_captain', leader: 'armory.character_leader',
             heir: 'armory.character_heir', named: 'armory.kind_named'}[kind] || 'armory.kind_named');
}
function armImportPick(k, on, input){
  const imp = state.armImp;
  if(on) imp.picked.add(k); else imp.picked.delete(k);
  if(input && input.parentElement) input.parentElement.classList.toggle('on', on);
  armImportCount();
}
function armImportCount(){
  const el = document.getElementById('armImpCount');
  if(el && state.armImp.tab === 'mod') el.textContent = ttN('armory.n_picked', state.armImp.picked.size);
  else if(el && state.armImp.tab === 'library') el.textContent = ttN('armory.n_picked', (state.armImp.libPicked || new Set()).size);
  else if(el && state.armImp.tab === 'file' && state.armImp.disk && state.armImp.disk.picked.size)
    el.textContent = ttN('armory.n_picked', state.armImp.disk.picked.size);
  else if(el) el.textContent = '';
}

async function armImportBrowse(){
  let r;
  try{ r = await api.post('/api/browse_file', {title: tt('armory.file_title'),
    filter: 'Models|*.obj;*.glb;*.gltf;*.dae;*.mesh'}); }
  catch(e){ toast(errText(e)); return; }
  if(r && r.path){
    state.armImp.path = r.path;
    const el = document.getElementById('armImpPath');
    if(el) el.value = r.path;
  }
}

async function armImportGo(){
  const imp = state.armImp, p = armProj();
  const adds = [];
  if(imp.tab === 'file'){
    const disk = armDiskAdds();
    if(disk === null) return;              // a folder: listed, not imported
    if(!disk.length){ toast(tt('armory.file_first')); return; }
    adds.push(...disk);
  }else if(imp.tab === 'library'){
    if(typeof armLibPicked === 'function') adds.push(...armLibPicked());
  }else{
    for(const k of imp.picked){
      if(k.startsWith('ext|')){ adds.push({kind: 'external', path: k.slice(4)}); continue; }
      const [mod, entry, unit] = k.split('|');
      adds.push({kind: 'entry', mod, entry, unit: unit || ''});
    }
  }
  if(!adds.length){ toast(tt('armory.pick_something')); return; }
  await armImportRun(adds);
}

/* Each model asked for patiently (armdisk.js): the dialog stays open saying
   which and which try, and closes only when everything is in; what still
   failed stays on it with Try again. */
async function armImportRun(adds){
  const imp = state.armImp, p = armProj();
  const btn = document.getElementById('armImpGo');
  if(btn) btn.disabled = true;
  const said = [], failed = [], addedKeys = [];
  let added = 0, i = 0;
  for(const a of adds){
    i++;
    const key = armAssetKey(a);
    if(p.assets.some(x => armAssetKey(x) === key)){
      said.push(tt('armory.already_loaded', {name: armAssetLabel(a)}));
      continue;
    }
    const live = await armLoadAssetPatient(a, n => armImportProgress(i, adds.length, armAssetLabel(a), n));
    if(live.err){ ARM.assets.delete(key); failed.push({a, err: live.err}); continue; }
    // the same file under another name (an entry that points at a mesh
    // another loaded entry uses, or a model copied into a second mod)
    const twin = p.assets.find(x => { const l = ARM.assets.get(armAssetKey(x)); return l && l.view && l.view.file_hash === live.view.file_hash; });
    if(twin){
      ARM.assets.delete(key);
      said.push(tt('armory.same_file_as', {name: armAssetLabel(a), other: armAssetLabel(twin)}));
      continue;
    }
    a.open = p.assets.length < 3;
    p.assets.push(a);
    added++;
    addedKeys.push(key);
  }
  // 2026-11-24: a library item that is one object: that object pulled in
  const pulls = ARM.libPulls || []; ARM.libPulls = null;
  for(const [key, group] of pulls) if(p.assets.some(x => armAssetKey(x) === key) && !p.objects.some(o => armUses(o, key, group))){
    const live = ARM.assets.get(key), ob = live && live.view && live.view.objects[group];
    if(ob) p.objects.push(armNewObject(key, ob));
  }
  // what Back on the start chooser puts back on the dialog
  ARM.lastImport = {tab: imp.tab, picked: new Set(imp.picked), keys: addedKeys};
  imp.picked.clear();
  if(imp.disk) imp.disk.picked.clear();
  armSave();
  if(failed.length){
    // the dialog stays: what is in is in, what is not can be tried again
    renderArmory();
    armImportFailed(failed, said);
    return;
  }
  closeModal();
  if(said.length) toast(said.join(' · '), 6000);
  if(added && !p.objects.length && p.base == null && !pulls.length) armStartChooser();
  else renderArmory();
}

/* After the first import into an empty project: which loaded model to start
   from, its every object pulled in, or nothing at all. Each model is a turning
   3D tile, as on the import dialog (gallery.js), a click picks it; Back takes
   the import back and opens the dialog again with the same models ticked. */
function armStartChooser(){
  const p = armProj();
  document.getElementById('modal').className = 'modal wide';
  const tile = a => {
    const key = armAssetKey(a);
    const mod = a.kind === 'external' ? GAL_EXT : a.mod, name = a.kind === 'external' ? a.path : a.entry;
    return `<div class="gtile armimptile armstarttile" data-k="${esc(key)}" data-mod="${esc(mod)}" data-name="${esc(name)}" title="${esc(name)}">
      <canvas></canvas><span class="gname"><b>${esc(armAssetLabel(a))}</b> ${esc(a.kind === 'external' ? a.path : a.mod)}</span>
      <span class="armimptick">✓</span></div>`;
  };
  modal.innerHTML = `<div class="armimp">
    <h3>${tt('armory.start_from')}</h3>
    <div class="count" style="margin-bottom:10px">${tt('armory.start_from_intro')}</div>
    <div class="armimprows armimpgal" id="armStartRows"><div class="galgrid">${p.assets.map(tile).join('')}
      <div class="gtile armimptile armstarttile picked armstartscratch" data-k=""><span class="armstartnone">∅</span>
        <span class="gname"><b>${tt('armory.start_from_scratch')}</b></span><span class="armimptick">✓</span></div></div></div>
    <div class="armimpfoot"><span style="flex:1"></span>
      ${ARM.lastImport ? `<button onclick="armStartBack()" title="${esc(tt('armory.start_back_title'))}">← ${tt('armory.start_back')}</button>` : ''}
      <button class="primary" onclick="armStartGo()">${tt('armory.start')}</button></div>
  </div>`;
  overlay.classList.add('open');
  const host = document.getElementById('armStartRows');
  const pick = t => host.querySelectorAll('.armstarttile').forEach(x => x.classList.toggle('picked', x === t));
  host.querySelector('.armstartscratch').onclick = e => pick(e.currentTarget);
  if(typeof galMount === 'function') galMount(host, (name, t) => pick(t));
  else host.querySelectorAll('.armstarttile').forEach(t => { t.onclick = () => pick(t); });
}
/* Back: the models just imported leave the project (they stay loaded, so a
   second Import is instant) and the dialog opens with them ticked again. */
function armStartBack(){
  const last = ARM.lastImport, p = armProj();
  if(!last) return;
  p.assets = p.assets.filter(a => !last.keys.includes(armAssetKey(a)));
  armSave();
  state.armImp.tab = last.tab;
  if(last.tab === 'mod') state.armImp.picked = new Set(last.picked);
  ARM.lastImport = null;
  armImportOpen();
}
function armStartGo(){
  const pick = document.querySelector('#armStartRows .armstarttile.picked');
  const key = pick ? pick.dataset.k : '';
  ARM.lastImport = null;
  const p = armProj();
  p.base = key || null;
  closeModal();
  if(key) armPullAll(key);
  renderArmory();
  armFrameAll();
}
