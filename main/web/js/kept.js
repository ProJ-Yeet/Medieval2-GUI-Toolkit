/* kept.js - what the page remembers between visits, kept by the server (kept.py).

   Card maker sessions, the folders exported to, folded sections, a keyframe
   draft, when reports were last looked for. Up to 2.5.6 the browser kept these,
   and its store starts empty in another browser, in the toolkit's own window
   and on another port.

   Read once as the page starts (init in core.js) and answered from memory after
   that, so a caller never waits. A change goes to the server a moment later,
   one request for a burst of them, and at once when the page is put away. */
const KEPT = {map: new Map(), out: new Map(), timer: 0, busy: null};
const KEPT_OURS = /^(cardgen_sess\||cardgen[_.]shut$|armory\.folders\.|ak\||reportChecked$)/;

function keptGet(key){ const v = KEPT.map.get(key); return v == null ? null : v; }
/* null forgets it */
function keptSet(key, text){
  if(text === null) KEPT.map.delete(key); else KEPT.map.set(key, text);
  KEPT.out.set(key, text);
  if(!KEPT.timer) KEPT.timer = setTimeout(keptSend, 800);
}
function keptKeys(prefix){ return [...KEPT.map.keys()].filter(k => k.startsWith(prefix)); }

/* One request at a time, or an older value could arrive after a newer one. What
   could not be sent goes with the next change. */
async function keptSend(){
  clearTimeout(KEPT.timer); KEPT.timer = 0;
  while(KEPT.busy) await KEPT.busy;
  if(!KEPT.out.size) return true;
  const sent = new Map(KEPT.out), body = JSON.stringify({set: Object.fromEntries(sent)});
  KEPT.out.clear();
  // keepalive outlives the page, for a body up to 64 KB
  KEPT.busy = fetch('/api/kept', {method: 'POST', headers: {'Content-Type': 'application/json'}, body, keepalive: body.length < 60000})
    .then(r => r.ok, () => false);
  const ok = await KEPT.busy;
  KEPT.busy = null;
  if(!ok) for(const [k, v] of sent) if(!KEPT.out.has(k)) KEPT.out.set(k, v);
  return ok;
}
window.addEventListener('pagehide', () => { keptSend(); });
document.addEventListener('visibilitychange', () => { if(document.visibilityState === 'hidden') keptSend(); });

async function keptLoad(){
  let got;
  try{ got = (await api.get('/api/kept')).kept || {}; }
  catch(e){ return; }                 // this visit does without; the server still has it
  for(const [k, v] of Object.entries(got)) if(!KEPT.out.has(k)) KEPT.map.set(k, v);
  keptMoveIn();
}
/* What this browser kept itself, once: the server's own copy stays where it has
   one, but of a session on both sides the later one. */
async function keptMoveIn(){
  let old;
  try{ old = Object.keys(localStorage).filter(k => KEPT_OURS.test(k)); }catch(e){ return; }
  if(!old.length) return;
  const when = text => { try{ return JSON.parse(text).when || 0; }catch(e){ return 0; } };
  for(const k of old){
    const to = k.replace(/^cardgen\.shut$/, 'cardgen_shut'), mine = localStorage.getItem(k), has = keptGet(to);
    if(has === null || when(mine) > when(has)) keptSet(to, mine);
  }
  if(await keptSend()) old.forEach(k => localStorage.removeItem(k));
}
