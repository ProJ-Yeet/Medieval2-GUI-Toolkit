/* modelspot.js - Show me the place: a modeldb that stops reading, opened at the spot, marked, checked and saved

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* =====================================================================
   A refused read names a line of a file of a third of a million lines. The
   button beside that error (core.js repairOffer) opens this: the part of the
   file around the spot, the number that probably did it and the place reading
   stopped both marked. unittransfer/modelspot.py picks the part and checks an
   edit against the whole file; the save is Raw text's, so Log undoes it.

   IT IS A DIALOG OF ITS OWN and not #modal: the read that failed is often one
   the transfer composer made, with thirty unsaved edits in the dialog under
   this one.
   ===================================================================== */

let mspot = null;      // {mod, s: what the server sent, cm, plan, busy, said}

async function mspotOpen(mod, said){
  const k = mspot = {mod, s: null, cm: null, plan: null, busy: false, said: said || ''};
  let el = document.getElementById('mspotDlg');
  if(!el){
    el = document.createElement('div');
    el.id = 'mspotDlg'; el.className = 'overlay';
    el.addEventListener('keydown', e => {
      if(e.key === 'Escape'){ e.stopPropagation(); e.preventDefault(); mspotShut(); }
    });
    document.body.appendChild(el);
  }
  el.classList.add('open');
  el.innerHTML = `<div class="modal wide" role="dialog" aria-modal="true"><div class="mbody"><div class="empty">${tt('modelspot.reading')}</div></div></div>`;
  let s;
  try{ [s] = await Promise.all([api.get('/api/modelspot/file?mod=' + enc(mod)), sxCmLoad()]); }
  catch(e){ s = {error: errText(e), marks: []}; }
  if(mspot !== k) return;
  if(s.reads !== null && s.reads !== undefined){ mspotShut(true); toast(tt('modelspot.reads_already')); return; }
  k.s = s;
  mspotPaint();
}

const mspotMark = kind => (mspot.s.marks || []).find(m => m.kind === kind);

function mspotPaint(){
  const k = mspot, s = k.s;
  const key = (kind, id) => {
    const m = mspotMark(kind);
    return m ? `<button class="mini mspotkey" onclick="mspotGo('${kind}')"><span class="mspot${kind}">&nbsp;&nbsp;&nbsp;</span> ${
      esc(tt(id, {line: m.line}))}</button>` : '';
  };
  document.getElementById('mspotDlg').innerHTML = `<div class="modal wide" role="dialog" aria-modal="true">
    <h2>battle_models.modeldb <span class="count">${esc(k.mod)}</span></h2>
    <div class="mbody">
      ${k.said ? `<div class="w-good" style="margin-bottom:6px">${esc(k.said)}</div>` : ''}
      <div class="mspoterr">${esc(s.error)}</div>
      <div class="csbtns" style="margin:8px 0">${key('cause', 'modelspot.cause')}${key('stop', 'modelspot.stop')}</div>
      <textarea id="mspotText" class="rtbox mspotbox" spellcheck="false" wrap="off"></textarea>
      <div id="mspotPlan"></div>
    </div>
    <div class="foot"><span class="count" style="flex:1">${tt('modelspot.hint')}</span>
      <button onclick="mspotShut()">${tt('common.close')}</button>
      <button id="mspotCheck" onclick="mspotCheck()">${tt('modelspot.check')}</button>
      <button id="mspotSave" onclick="mspotSave()">${tt('modelspot.save')}</button></div></div>`;
  const ta = document.getElementById('mspotText');
  ta.value = s.text || '';
  if(window.CodeMirror){
    k.cm = CodeMirror.fromTextArea(ta, {mode: null, theme: 'toolkit', lineNumbers: true, firstLineNumber: s.start || 1});
    for(const m of s.marks || []){
      const line = m.line - s.start;
      k.cm.addLineClass(line, 'background', 'mspotline');
      if(m.len) k.cm.markText({line, ch: m.col - 1}, {line, ch: m.col - 1 + m.len},
        {className: 'mspot' + m.kind, inclusiveLeft: true, inclusiveRight: true, clearWhenEmpty: false});
    }
    k.cm.on('change', mspotEdited);
  }else ta.oninput = mspotEdited;       // the editor could not load: the plain box stays
  mspotPlanPaint();
  mspotGo(mspotMark('cause') ? 'cause' : 'stop');
}

const mspotText = () => mspot.cm ? mspot.cm.getValue() : document.getElementById('mspotText').value;
const mspotDirty = () => !!(mspot && mspot.s && mspot.s.text && mspotText() !== mspot.s.text);

function mspotGo(kind){
  const m = mspotMark(kind), cm = mspot.cm;
  if(!m || !cm) return;
  const at = {line: m.line - mspot.s.start, ch: m.col - 1 + m.len};
  cm.setCursor(at);
  cm.scrollIntoView(at, 160);
  cm.focus();
}

function mspotEdited(){
  if(mspot.plan){ mspot.plan = null; }
  mspotPlanPaint();
}

/* What the check said, and which button is next: Save opens up once the edit
   has been checked, whether or not it mends the whole file. */
function mspotPlanPaint(){
  const k = mspot, p = k.plan, box = document.getElementById('mspotPlan');
  const check = document.getElementById('mspotCheck'), save = document.getElementById('mspotSave');
  if(!box) return;
  const good = p && !(p.errors || []).length;
  check.disabled = k.busy || !!p || !mspotDirty();
  save.disabled = k.busy || !good;
  check.className = good ? '' : 'primary';
  save.className = good ? 'primary' : '';
  box.innerHTML = k.busy ? `<div class="count">${tt('modelspot.reading')}</div>`
    : !p ? '' : (p.errors || []).length ? p.errors.map(e => `<div class="w-bad">✗ ${esc(e)}</div>`).join('')
    : p.reads !== null ? `<div class="w-good">✓ ${esc(tt('modelspot.reads', {n: p.reads}))}</div>`
        + (p.notes || []).map(n => `<div class="count">${esc(n)}</div>`).join('')
    : `<div class="w-warn">⚠ ${tt('modelspot.still_stops')} ${esc((p.warnings || []).join(' '))}</div>`;
}

async function mspotAsk(what){
  const k = mspot;
  k.busy = true; mspotPlanPaint();
  let r;
  try{ r = await api.post('/api/modelspot/' + what, {mod: k.mod, sig: k.s.sig, start: k.s.start, lines: k.s.lines, text: mspotText()}); }
  catch(e){ r = {error: errText(e)}; }
  if(mspot !== k) return null;
  k.busy = false;
  k.plan = r.plan || {errors: [r.error]};
  mspotPlanPaint();
  return r.error ? null : r;
}
const mspotCheck = () => mspotAsk('plan');

async function mspotSave(){
  const mod = mspot.mod, r = await mspotAsk('apply');
  if(!r) return;
  rtForget(r.plan.rel);
  if(r.plan.reads === null) return mspotOpen(mod, tt('modelspot.saved_next'));
  mspotShut(true);
  toast(tt('modelspot.saved'));
}

function mspotShut(sure){
  if(!sure && mspotDirty() && !confirm(tt('rawtext.leave_without_saving_the_edits_are', {rel: 'battle_models.modeldb'}))) return;
  mspot = null;
  const el = document.getElementById('mspotDlg');
  if(el){ el.classList.remove('open'); el.innerHTML = ''; }
}
