/* =========================================================================
   Why a 3D view stayed blank (2026-12-26: two people, both with AMD cards,
   saw no models where others did, and nothing on the page said why).

   Every 3D view asks for its context, and builds its programs, through here. A
   browser that gives no 3D and a card that refuses the drawing code are kept in
   GL3D.faults with the reason given: shown where the model would be, with the
   card and its driver as Windows lists them, written once in the page's log,
   and sent with a report (graphics.json, report.py).
   ========================================================================= */

// by: the card the browser says it draws with; cards: Windows' list, asked for with the first fault
const GL3D = {faults: [], last: null, by: '', cards: null};

// step: 'context' (the browser gives no 3D), 'shader' or 'link' (the card or its driver refuses the code)
function glFault(step, why){
  why = String(why || '').replace(/\0/g, '').trim().slice(0, 600);
  let f = GL3D.faults.find(x => x.step === step && (x.why === why || !x.why || !why));
  const known = f && (f.why || !why);
  if(!f) GL3D.faults.push(f = {step, why});
  GL3D.last = f;
  if(known) return;
  f.why = why;
  appLog('3d', step, {why});
  glWhyPaint();
}

function glContext(canvas, opts){
  // its reason comes by an event, before getContext returns or after
  canvas.addEventListener('webglcontextcreationerror', e => glFault('context', e.statusMessage));
  const gl = canvas.getContext('webgl', opts) || canvas.getContext('experimental-webgl', opts);
  if(!gl){ glFault('context', ''); return null; }
  if(!GL3D.by){
    GL3D.by = String(gl.getParameter(gl.RENDERER) || '');
    // Firefox names the card there, Chrome and Edge only behind an extension
    const x = /^WebKit/.test(GL3D.by) && gl.getExtension('WEBGL_debug_renderer_info');
    if(x) GL3D.by = String(gl.getParameter(x.UNMASKED_RENDERER_WEBGL) || GL3D.by);
  }
  return gl;
}
// a context taken away fails both steps too, and that is not the card refusing
function glShader(gl, type, src){
  const s = gl.createShader(type);
  gl.shaderSource(s, src); gl.compileShader(s);
  if(gl.getShaderParameter(s, gl.COMPILE_STATUS)) return s;
  const why = gl.getShaderInfoLog(s) || '';
  if(!gl.isContextLost()) glFault('shader', why);
  throw new Error(why || tt('gl3d.no_why'));
}
function glLink(gl, p){
  gl.linkProgram(p);
  if(gl.getProgramParameter(p, gl.LINK_STATUS)) return true;
  if(!gl.isContextLost()) glFault('link', gl.getProgramInfoLog(p));
  return false;
}

/* --- on the page ------------------------------------------------------------ */

function glWhyHtml(f){
  glCards();
  return `<div class="glwhy" data-i="${GL3D.faults.indexOf(f || GL3D.last)}">${glWhyInner(f || GL3D.last)}</div>`;
}
function glWhyInner(f){
  const cards = (GL3D.cards || []).map(c => tt('gl3d.card', {name: esc(c.name), driver: esc(c.driver), date: esc(c.date)}));
  return `<div class="w-bad">${f.step === 'context' ? tt('armory.no_webgl') : tt('gl3d.card_refused')}</div>
    <div>${f.why ? tt('gl3d.why', {why: esc(f.why)}) : tt('gl3d.no_why')}</div>
    ${cards.length ? `<div>${tt('gl3d.cards', {cards: cards.join('; ')})}</div>` : ''}
    <button class="mini" onclick="reportOpen(state.mode)">${tt('report.bug_report')}</button>`;
}
function glWhyPaint(){
  document.querySelectorAll('.glwhy').forEach(el => { el.innerHTML = glWhyInner(GL3D.faults[+el.dataset.i]); });
}
async function glCards(){
  if(GL3D.cards) return;
  GL3D.cards = [];
  try{ GL3D.cards = (await api.get('/api/graphics', 1)).cards; }catch(e){ return; }
  glWhyPaint();
}

// for a report: with no 3D view opened yet, one is tried now
function glForReport(){
  if(!GL3D.by && !GL3D.faults.length) glContext(document.createElement('canvas'));
  return {browser: navigator.userAgent, drawn_by: GL3D.by, faults: GL3D.faults};
}
