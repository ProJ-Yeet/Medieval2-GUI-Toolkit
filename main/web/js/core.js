/* core.js - shared state, the API client, the module registry and the burger
   menu, mod loading, filters, and the card grid every mode paints into

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */

/* ---------- the files this page is made of ----------
   One dropped <script> used to look like a dead server.

   index.html asks for two dozen files at once, and the page loads whether or
   not they all arrive: a missing one leaves its module's functions simply
   absent, so the first call into it throws a ReferenceError far from the cause
   - and the startup screen said the server could not be reached, while that
   server's own log showed every request of that same second answered. It is
   the one place the reader would never look.

   iconRetry below already refetches a dropped unit card for exactly this
   reason. A dropped module is the same accident with a worse ending, so it
   gets the same answer: fetch it again, in the order index.html lists them
   (a file may not depend on one loaded after it), and only give up out loud,
   naming the file, once it really will not come. */
// 2026-12-25: i18n.js stands before this file, so nothing was listening when it
// was fetched. Without it every file from here on throws, and the page never began.
const uiFailedFiles=typeof tt==='function'?[]:['js/i18n.js'];
/* 2026-11-25: a file that THREW while the page loaded, after one before it was
   dropped: armory.js missing, armtex.js stops at "ARM is not defined". Running
   it again cannot mend it - its `const` names, made but never set by the first
   run, refuse a second - so startUi loads the page again instead. */
const uiBrokenFiles=[];
// A resource error does not bubble, so this is a CAPTURING listener on window -
// the one place that sees it. core.js stands near the top of index.html precisely
// so this is armed before the modules are fetched.
window.addEventListener('error',e=>{
  const t=e.target;
  if(t&&t.tagName==='SCRIPT'&&t.src){uiFailedFiles.push(t.src);return;}
  // only after a drop: a script that throws on its own is its own fault, and
  // the bug bar (applog.js) says so
  if(!uiStarted&&uiFailedFiles.length&&e.filename){
    uiBrokenFiles.push(e.filename);
    e.stopImmediatePropagation();
  }
},true);

const UI_RETRIES=3;
let uiStarted=false;
// The order the page asked for them in, which is the order they must run in.
const uiScriptOrder=()=>[...document.querySelectorAll('script[src]')].map(s=>s.src);

// `async=false` is not a stray line: a script element created here is async BY
// DEFAULT and would run whenever it happened to land.
function loadUiFile(src,attempt){
  return new Promise((done,fail)=>{
    const s=document.createElement('script');
    s.async=false;
    // Same trick as iconRetry: ask for a URL the browser has not already
    // written off as failed.
    s.src=src.split('#')[0]+'#retry'+attempt;
    s.onload=()=>done();
    s.onerror=()=>fail(new Error(src));
    document.head.appendChild(s);
  });
}

async function retryDroppedUiFiles(){
  const order=uiScriptOrder();
  // boot.js is skipped: all it does is call startUi, which is already running.
  const todo=[...new Set(uiFailedFiles)].filter(s=>!s.split('#')[0].endsWith('/boot.js'))
    .sort((a,b)=>order.indexOf(a)-order.indexOf(b));
  uiFailedFiles.length=0;
  const lost=[];
  for(const src of todo){
    let got=false;
    for(let i=1;i<=UI_RETRIES&&!got;i++){
      try{ await loadUiFile(src,i); got=true; }
      catch(e){ await new Promise(r=>setTimeout(r,120*i*i)); }
    }
    if(!got)lost.push(src);
  }
  return lost;
}

function uiLoadFailed(lost){
  const names=[...new Set(lost.map(s=>s.split('/').pop().split(/[#?]/)[0]))].join(', ');
  main.innerHTML=`<div class="empty">${tt('core.the_tool_did_not_finish_loading',{names:names?`<b>${esc(names)}</b>`:tt('core.part_of_the_interface')})}<br><br>
    <button class="primary" onclick="location.reload()">${tt('core.reload_the_page')}</button></div>`;
}

/* Start the app once every file it is made of is actually here.

   boot.js calls this, and so does window's load event - because boot.js is one
   of the two dozen and can be the file that goes missing, in which case nothing
   would ever start at all. Whichever gets here first wins. */
async function startUi(){
  if(uiStarted)return;
  uiStarted=true;
  if(uiBrokenFiles.length){
    // three times: the same thing every time is not a blip, and must not loop
    const n=+sessionStorage.getItem('uiReloaded')||0;
    if(n<3){ sessionStorage.setItem('uiReloaded',n+1); return location.reload(); }
    sessionStorage.removeItem('uiReloaded');
    return uiLoadFailed([...new Set(uiBrokenFiles)]);
  }
  sessionStorage.removeItem('uiReloaded');
  const lost=uiFailedFiles.length?await retryDroppedUiFiles():[];
  if(lost.length)return uiLoadFailed(lost);
  wireKeepPlace();
  init();
}
window.addEventListener('load',()=>startUi());

// `dst` is the mod being written to right now, which a single-mod mode mirrors
// onto the source. `xferDst` is the destination the user actually PICKED, kept
// apart so that entering Edit/Buildings doesn't quietly overwrite it - see
// applyMode.
const state={mods:[],src:null,dst:null,xferDst:null,data:null,destData:null,factionNames:{},
  sel:{faction:new Set(),category:new Set(),class:new Set(),era:new Set(),
    attr:new Set(),pri_attr:new Set(),sec_attr:new Set(),formation:new Set()},
  // the unitfilters.js groups switched from "any ticked" to "all ticked"
  selAll:new Set(),
  selMode:false, selected:new Set(), cfg:{}, editing:null, settings:{},
  // group headings the user has folded shut, `groupBy:heading` (see toggleGroup)
  folded:new Set(),
  // 'transfer' = move units between mods; 'edit' = edit the units of ONE mod;
  // 'bmdb' = edit / clean up that mod's whole battle_models.modeldb;
  // 'sounds' = which voice-bank entry each unit uses;
  // 'buildings' = that mod's export_descr_buildings.txt
  // 'traits' = its export_descr_character_traits.txt, both halves;
  // 'ancillaries' = its export_descr_ancillaries.txt, likewise;
  // 'minor' = the five small campaign files (rebels, religions, resources,
  //           cultures, character names) behind one tab strip
  mode:'home', ed:null, bmdb:null, clean:null, snd:null, destSnd:null, str:null,
  tr:null, an:null, mf:null, fac:null,
  // bld survives a hop into the unit editor and back - see openUnitFromBuilding
  bld:null, bldReturn:null,
  // Every place visited, oldest first, and a finger pointing at the one you are
  // on: what the crumb bar draws, what its arrows walk, and what the Back button
  // steps through once every dialog above it is shut. See "a route, the address
  // of one, and the trail of them", and NAV_LAYERS.
  trail:{list:[],i:-1},
  // bumped by imgBust() whenever this tool writes a picture; see iconBust()
  iconV:0};

const VANILLA_UNIT_LIMIT=500;   // M2TW vanilla EDU cap; M2TWEOP/EOP raise it.
const VANILLA_FACTION_LIMIT=31; // M2TW vanilla descr_sm_factions cap; M2EX raises it.

/* ---------- the API client ----------
   Two things every request in this app needs, so they live here rather than in
   twenty modules: it can be ABANDONED (picking another mod half way through a
   load must not paint the mod you just left), and it is what the loading bar
   watches. A module gets both by doing nothing at all - see `loadbar` below. */

// Thrown by a request that was abandoned. Callers check for it and return
// quietly: nothing went wrong, the answer simply stopped being wanted.
const ABORTED='__aborted__';
const isAborted=e=>e===ABORTED||(e&&e.name==='AbortError');
// Bumped by every new load. A response carrying an older number is dropped
// instead of painted - the reason a fast switch back and forth can't leave the
// screen showing the other mod.
let _loadGen=0,_loadAbort=null;
function newLoad(){
  _loadGen++;
  if(_loadAbort)_loadAbort.abort();      // the requests of the load being replaced
  _loadAbort=new AbortController();
  return {gen:_loadGen,signal:_loadAbort.signal};
}
const loadStale=gen=>gen!==_loadGen;

/* 2026-11-25: every request in the page, not only api.get/post, is asked
   again when nothing answered ("Failed to fetch"). Switching menus fast left
   panels showing that error: in a burst the server can refuse a connection it
   answers milliseconds later. Once the tries are spent, onGiveUp shows the
   Retry bar. An abandoned request and a keepalive beacon are never retried. */
const FETCH_WAIT=[250,500,1000,2000];
function fetchRetrying(base,onGiveUp){
  return async function(input,init){
    const sig=init&&init.signal;
    for(let i=0;;i++){
      try{ return await base(input,init); }
      catch(e){
        if((e&&e.name==='AbortError')||(sig&&sig.aborted)||(init&&init.keepalive))throw e;
        if(i>=FETCH_WAIT.length){ if(e&&typeof e==='object')e.retried=true; onGiveUp(input); throw e; }
        await new Promise(ok=>setTimeout(ok,FETCH_WAIT[i]));
      }
    }
  };
}
window.fetch=window.fetch&&fetchRetrying(window.fetch.bind(window),()=>fetchBarShow());
// Before startup has finished, init's own screen offers Retry instead.
let fetchBarArmed=false;
function fetchBarShow(){
  const b=document.getElementById('fetchbar'); if(!b||!fetchBarArmed)return;
  b.innerHTML=`<span>${tt('core.fetch_failed_bar')}</span>
    <button class="primary" onclick="fetchBarRetry()">${tt('common.retry')}</button>
    <button class="toastx" title="${tt('common.close')}" onclick="fetchBarHide()">✕</button>`;
  b.classList.add('show');
}
function fetchBarHide(){ const b=document.getElementById('fetchbar'); if(b)b.classList.remove('show'); }
// render() loads whatever the open screen is still missing
function fetchBarRetry(){ fetchBarHide(); render(); }

// GET with a few automatic retries - a page's request can be dropped transiently
// (e.g. during an icon burst, or if the tab was open across a server restart),
// and we must never hang forever on such a blip. An abandoned request is never
// retried: nobody is waiting for it.
const api={
  get:async(u,opts)=>{
    const o=(typeof opts==='number')?{tries:opts}:(opts||{});
    const tries=o.tries||4; let err;
    loadbar.opened(u,o.label);
    try{
      for(let i=0;i<tries;i++){
        try{const r=await fetch(u,{cache:'no-store',signal:o.signal});
          if(!r.ok) throw await httpAnswer(r);
          return i18nFromServer(await r.json());}
        catch(e){
          if(isAborted(e)||(o.signal&&o.signal.aborted))throw ABORTED;
          err=e;
          if(e.deliberate)break;   // an answer, not a blip - asking again changes nothing
          if(e.retried)break;      // fetchRetrying already asked again
          if(i<tries-1) await new Promise(res=>setTimeout(res,apiWait(i)));}
      }
      throw apiFailed(err,u);
    }finally{loadbar.closed(u);}},
  post:async(u,b,opts)=>{
    const o=opts||{};
    const tries=o.tries||4, body=JSON.stringify(b||{});
    api.postSize=body.length;     // for the page's own log (applog.js)
    loadbar.opened(u,o.label);
    try{
      for(let i=0;;i++){
        // "Failed to fetch": nothing answered (a server restarting, a dropped
        // connection), so it is asked again; an answer, even an error, is not
        let r;
        try{ r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body,signal:o.signal}); }
        catch(e){
          if(isAborted(e)||(o.signal&&o.signal.aborted))throw ABORTED;
          if(i>=tries-1||e.retried)throw apiFailed(e,u);
          await new Promise(res=>setTimeout(res,apiWait(i)));
          continue;
        }
        const out=i18nFromServer(await r.json());
        if(out&&(out.repair||out.spot))repairOffer(out);
        return out;
      }
    }catch(e){ if(e===ABORTED||isAborted(e))throw ABORTED; throw e&&e.apiFailure?e:apiFailed(e,u); }
    finally{loadbar.closed(u);}}};
// the wait before asking again: 0.3, 0.6, 1.2, 2.4 s, long enough for a restart
const apiWait=i=>300*Math.pow(2,i);

/* Say what a failed request actually was.

   Three different things used to arrive at a caller as the same bare error, and
   the startup screen read all three as "the server isn't running": nothing
   answered (it really is gone), it answered and said no (it is running, and the
   reason is in its log), or the request was never made because the code asking
   for it is broken. Only the first is worth sending someone back to the
   launcher window, so each carries its own mark from here on. */
/* What the server said, and whether asking again could change it.

   A non-OK reply used to become the string "HTTP 500" and then be retried four
   times. Both halves were wrong. The reply carries the reason in its body -
   which file, which line, what to fix - and that is the only thing worth
   putting on the screen; and a 404 or a 409 is an answer the server chose, so
   three more of them only put three more stack traces in its log and make the
   wait four times longer. A dropped request is not this: it fails with no
   status at all and is still retried, which is what the retries were for.
   502/503/504 stay retryable too - that is the shape of a server still coming
   up. */
async function httpAnswer(r){
  let said='';
  try{ const b=i18nFromServer(await r.json()); said=(b&&b.error)||''; if(b&&(b.repair||b.spot))repairOffer(b); }catch(e){}
  const err=new Error(said||('HTTP '+r.status));
  err.status=r.status;
  err.serverSaid=said;
  err.deliberate=![502,503,504].includes(r.status);
  return err;
}

/* The sentence out of an error, without the word "Error:" in front of it.

   Every module ends its catch by printing `''+e`, which on an Error object is
   "Error: " and then the part worth reading. Now that a refusal arrives carrying
   the server's own explanation - which file, which line, what to change - that
   prefix is the only thing standing between the reader and it. */
const errText=e=>(e&&e.message)||String(e);

function apiFailed(e,u){
  const err=(e instanceof Error)?e:new Error(String(e));
  err.apiFailure=true;          // it was a request that failed, not the UI's code
  err.request=u;
  err.reachedServer=err.status!==undefined;   // a status means it answered
  return err;
}

/* ---------- the loading bar ----------
   "The menu is open but nothing is on it yet" used to look identical to "this is
   broken": the biggest mod takes a moment to read, and a blank panel says
   nothing about which of the two you are looking at.

   It counts REQUESTS rather than asking each module to report progress, which is
   why every module has one without a line of its own code: opened/closed are
   called by the API client above, the bar appears once a burst has lasted long
   enough to be worth mentioning, and the fraction is "answered / asked for so
   far". Traffic that isn't a load - the heartbeat, a progress poll, a settings
   save - is ignored, or the bar would blink every four seconds forever. */
const LOADBAR_IGNORE=[/\/api\/heartbeat/,/\/api\/bye/,/\/api\/progress/,/\/api\/settings$/];
const LOADBAR_DELAY=180;     // ms a burst must last before the bar is worth showing
const loadbar={
  open:0,done:0,label:'',timer:null,shown:false,hushed:new Map(),
  quiet(u){return typeof cgQuiet==='function'&&cgQuiet(u);},
  ignored(u){return LOADBAR_IGNORE.some(re=>re.test(u));},
  opened(u,label){
    if(this.ignored(u))return;
    // 2026-11-24: a screen that says what it is loading itself (the card
    // maker's "Reading...") keeps its requests off the bar, which otherwise
    // blinks on for an instant each time one lasts just over LOADBAR_DELAY
    if(this.quiet(u)){this.hushed.set(u,(this.hushed.get(u)||0)+1);return;}
    if(!this.open)this.done=0;                 // a new burst
    this.open++;
    if(label)this.label=label;
    if(!this.shown&&!this.timer)this.timer=setTimeout(()=>this.show(),LOADBAR_DELAY);
    this.paint();
  },
  closed(u){
    if(this.ignored(u))return;
    const n=this.hushed.get(u);
    if(n){if(n>1)this.hushed.set(u,n-1);else this.hushed.delete(u);return;}
    this.open=Math.max(0,this.open-1); this.done++;
    if(!this.open)this.hide(); else this.paint();
  },
  // What the bar SAYS. A module that knows better than "Loading…" passes a label
  // with its request; anything else keeps the last one until the burst ends.
  say(label){this.label=label;this.paint();},
  show(){this.timer=null;this.shown=true;
    const el=document.getElementById('loadbar'); if(el)el.classList.add('on');
    this.paint();},
  hide(){clearTimeout(this.timer);this.timer=null;this.shown=false;this.label='';
    const el=document.getElementById('loadbar'); if(el)el.classList.remove('on');},
  paint(){
    if(!this.shown)return;
    const el=document.getElementById('loadbar'); if(!el)return;
    const total=this.done+this.open;
    const pct=total?Math.round(100*this.done/total):0;
    // nothing to divide by yet -> sweep rather than sit at a made-up number
    el.classList.toggle('busy',total<2);
    if(total>=2)el.querySelector('.lbfill').style.width=Math.max(4,pct)+'%';
    el.querySelector('.lbtext').textContent=this.label||tt('core.loading');
    el.querySelector('.lbnum').textContent=total>1?`${this.done}/${total}`:'';
  }};
/* ---------- activity ----------
   What the PERSON did, into the same log as what the tool did.

   The log used to record every file written and nothing about the clicks that
   led there, so reading it back meant inferring intent from effects. These lines
   close that half: mode opened, mod picked, record opened, field changed from
   this to that, dialog closed with edits still pending.

   Batched, because a burst of clicking must not become a burst of requests: a
   flush goes out about once a second, and the queue is drained on the way out of
   the page too. */
const ACTIVITY_FLUSH=1200, ACTIVITY_MAX=60;
let _acts=[],_actT=null;
function activity(what,detail){
  _acts.push({what:what,detail:detail==null?'':''+detail});
  if(_acts.length>ACTIVITY_MAX)_acts.shift();
  if(!_actT)_actT=setTimeout(flushActivity,ACTIVITY_FLUSH);
}
function flushActivity(){
  clearTimeout(_actT); _actT=null;
  if(!_acts.length)return;
  const events=_acts; _acts=[];
  // Fire and forget: the log is a record, never something the UI waits on. The
  // `.catch` is what makes "forget" true - see `startHeartbeat` for why a
  // try/catch round a promise catches nothing at all.
  fetch('/api/activity',{method:'POST',keepalive:true,
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({events})}).catch(()=>{});
}
// A field's OLD value is only knowable before it changes, so it is remembered on
// the way in. `change` rather than `input`: one line per value the user settled
// on, not one per keystroke.
const _actWas=new WeakMap();
document.addEventListener('focusin',e=>{
  const el=e.target;
  if(el&&/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName||''))_actWas.set(el,el.value);
},true);
// Controls that already write a better line of their own, so the generic one
// would only repeat them (and worse: a picker changed by code never saw the
// focusin, so its "was" would be blank).
const ACTIVITY_SKIP=['srcSel','dstSel','search'];
document.addEventListener('change',e=>{
  const el=e.target; if(!el||!el.tagName)return;
  if(ACTIVITY_SKIP.includes(el.id))return;
  const name=el.id||el.getAttribute('data-label')||el.getAttribute('data-row')
    ||el.getAttribute('data-bp')||el.name||el.className||el.tagName.toLowerCase();
  if(el.type==='checkbox'||el.type==='radio')
    return activity('ticked',`${name} -> ${el.checked?'on':'off'}`);
  const was=_actWas.get(el);
  if(was===el.value)return;
  // No focusin means nothing typed in this box - a picker set by code, or a
  // control drawn and changed in one go. Saying so beats printing an empty "was".
  activity('changed',was==null?tt('core.was_not_read',{name,x:(el.value||'').slice(0,120)})
    :`${name}: “${was.slice(0,120)}” -> “${(el.value||'').slice(0,120)}”`);
  _actWas.set(el,el.value);
},true);
window.addEventListener('pagehide',flushActivity);

const esc=s=>(s==null?'':''+s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
// For a value going into a '…' string inside an inline onclick. Backslashes are
// escaped first: a Windows path like `D:\mods\data\ui\x.tga` otherwise reaches
// the parser as `\u`, a broken unicode escape, and the whole handler is a
// SyntaxError - the button silently does nothing.
const q1=v=>v.replace(/\\/g,'\\\\').replace(/'/g,"\\'");
/* Repaint something that holds the box being typed in, and put the box's
   caret back exactly where it was. Not at the end: a letter typed mid-word
   would send it there, and not left to focus(), which puts it at the start.
   Better still is not to repaint the box at all - only the rows under it. */
function caretKeep(id, paint){
  const was=document.getElementById(id);
  const had=!!was&&document.activeElement===was;
  const s=had?was.selectionStart:null, e=had?was.selectionEnd:null;
  const r=paint();
  const n=document.getElementById(id);
  if(n&&had){ n.focus(); try{ n.setSelectionRange(s,e); }catch(_){} }
  return r;
}
// A note is a short lead line and then points. Prose that runs for six lines is
// unreadable in an 11.5px grey box, so anything carrying more than one fact is
// written this way. .count, .bnote, .sprnote and .gfdoc all style the list.
const docPoints=(lead,points)=>{const ps=points.filter(Boolean);
  return ps.length?lead+'<ul>'+ps.map(p=>'<li>'+p+'</li>').join('')+'</ul>':lead;};
/* A message at the bottom of the screen. Users found them gone before they
   could be read, so a message stays longer the longer it is (about a second
   per eight words, up to 15 s), never shorter than asked; one that reports a
   failure is red; the mouse over it holds it; ✕ closes it; the text can be
   selected and copied. */
const TOAST_BAD=/(^\s*[✗✕]|\b(failed|could not|couldn't|cannot|can't|error|refused|not found|went wrong)\b)/i;
/* 130d: a unit card or info card shown big, over everything (the unit editor
   is itself in #modal, so this is its own layer). Scaled to fit the window in
   whole steps where it can, pixels kept square; a click or Esc closes it. */
function imgZoom(src,ev){
  if(ev){ev.stopPropagation();ev.preventDefault();}
  if(!src)return;
  imgZoomShut();
  const box=document.createElement('div');
  box.id='imgZoom'; box.className='imgzoom'; box.title=tt('core.img_zoom_close');
  const img=new Image(), cap=document.createElement('div');
  cap.className='count';
  const fit=()=>{
    const w=img.naturalWidth||img.width, h=img.naturalHeight||img.height; if(!w||!h)return;
    const k=Math.min((innerWidth||screen.width)*0.9/w, (innerHeight||screen.height)*0.85/h), s=k>=1?Math.max(1,Math.floor(k)):k;
    img.style.width=Math.round(w*s)+'px'; img.style.height=Math.round(h*s)+'px';
    cap.textContent=`${w}×${h} · ×${+s.toFixed(2)}`;
  };
  img.onload=fit; img.src=typeof src==='string'?src:src.toDataURL();
  box.append(img,cap); box.onclick=imgZoomShut;
  document.body.appendChild(box);
  document.addEventListener('keydown',imgZoomKey,true);
}
function imgZoomKey(e){ if(e.key==='Escape'){ e.stopPropagation(); e.preventDefault(); imgZoomShut(); } }
function imgZoomShut(){
  const el=document.getElementById('imgZoom'); if(el)el.remove();
  document.removeEventListener('keydown',imgZoomKey,true);
}
function toast(m,ms=2800){
  const t=document.getElementById('toast'); if(!t)return;
  const text=String(m==null?'':m);
  if(_brokenSaid&&text.includes(_brokenSaid))return;    // the bar has it, with its buttons
  const words=text.split(/\s+/).length;
  const life=Math.max(ms,Math.min(15000,1800+words*130));
  t.innerHTML='';
  const span=document.createElement('span'); span.className='toasttext'; span.textContent=text;
  const x=document.createElement('button'); x.className='toastx'; x.textContent='✕';
  x.title=tt('common.close'); x.onclick=()=>{clearTimeout(t._t); t.classList.remove('show');};
  t.appendChild(span); t.appendChild(x);
  t.classList.toggle('bad',TOAST_BAD.test(text));
  t.classList.add('show');
  clearTimeout(t._t);
  const arm=()=>{clearTimeout(t._t); t._t=setTimeout(()=>t.classList.remove('show'),life);};
  t.onmouseenter=()=>clearTimeout(t._t);
  t.onmouseleave=arm;
  arm();
}
/* The mend a refused read offered.

   A modeldb a hand edit has knocked out of step stops every screen that needs
   it, and when the reader recognises the damage it also knows the one edit that
   mends it (modeldb.repair_text). The server sends that offer with its 409, and
   it is put here, in one bar, whichever of the forty places that print an error
   asked - rather than a button in each of them. The mend is kept in the Undo
   list like any other write, so saying yes is not a leap.

   A reader that knows where it stopped sends that too (`spot`), mend or none:
   the bar then says the whole error and opens the file there (modelspot.js). */
let _repairAsked='', _brokenSaid='';
function repairBar(){
  let bar=document.getElementById('repairbar');
  if(!bar){bar=document.createElement('div');bar.id='repairbar';bar.className='repairbar';document.body.appendChild(bar);}
  return bar;
}
const repairNotes=notes=>notes&&notes.length?'<ul>'+notes.map(n=>'<li>'+esc(n)+'</li>').join('')+'</ul>':'';
/* A mend the toolkit made without asking (modeldb.mend_count, animkit.mend_kits), told once: it
   arrives with the heartbeat's reply, whichever screen the read was for. */
function repairedItself(m){
  const bar=repairBar();
  _repairAsked=_brokenSaid='';
  bar.innerHTML=`<span class="rbtext">${esc(tt(m.kits?'core.mended_itself':'core.repaired_itself',{summary:m.summary}))}${repairNotes(m.notes)}</span>
    <button id="repairno">${esc(tt('core.repair_close'))}</button>`;
  bar.classList.add('on');
  document.getElementById('repairno').onclick=()=>bar.classList.remove('on');
}
function repairOffer(ans){
  const rep=ans.repair||ans.spot;
  if(!rep||!rep.mod)return;
  const key=rep.mod+'|'+rep.file+'|'+ans.error;
  if(_repairAsked===key)return;          // one offer per file, not one per request
  _repairAsked=key;
  const bar=repairBar();
  const close=()=>{bar.classList.remove('on');_repairAsked=_brokenSaid='';};
  bar.innerHTML=`<span class="rbtext">${esc(ans.error||'')}${ans.repair?
      `<div class="rbmore">${esc(tt('core.repair_offer',{file:rep.file,mod:rep.mod}))}</div>`:''}</span>
    ${ans.repair?`<button class="primary" id="repairgo">${esc(tt('core.repair_go'))}</button>`:''}
    ${ans.spot?`<button${ans.repair?'':' class="primary"'} id="repairspot">${esc(tt('modelspot.show'))}</button>`:''}
    <button id="repairno">${esc(tt('core.repair_not_now'))}</button>`;
  bar.classList.add('on');
  _brokenSaid=ans.error||'';
  document.getElementById('repairno').onclick=close;
  if(ans.spot)document.getElementById('repairspot').onclick=()=>{close();mspotOpen(rep.mod);};
  if(ans.repair)document.getElementById('repairgo').onclick=async()=>{
    const r=await api.post('/api/repair_file',{mod:rep.mod}).catch(e=>({error:errText(e)}));
    bar.innerHTML=`<span class="rbtext">${esc(r.error||tt('core.repair_done',{summary:r.summary||rep.file}))}${repairNotes(r.notes)}</span>
      <button id="repairno">${esc(tt('core.repair_close'))}</button>`;
    document.getElementById('repairno').onclick=close;
  };
}
// A faction has two names - the EDU's code ("teutonic_order") and the in-game one
// ("Clans of Enedwaith") - and which one you look for depends on what you are
// doing. Whichever is picked leads and sorts; the other rides along in brackets so
// the row is still readable either way.
const facBy=()=>(state.settings.faction_sort==='code'?'code':'name');
const facTwoNames=(code,name)=>!name?code
  :facBy()==='code'?`${code} (${name})`:`${name} (${code})`;
const facLabel=f=>facTwoNames(f,state.factionNames[f]);
// In a CHECKLIST the two names are split rather than run together: the one you
// are reading down the list for leads, and the other appears over the row on
// hover (.facrow .fc), so a long name is never cut short to make room for a code
// you only need to glance at once. Which one leads is the ⚙ faction_sort setting.
const facLead=(code,name)=>!name?code:(facBy()==='code'?code:name);
const facBehind=(code,name)=>!name?'':(facBy()==='code'?name:code);
// One checklist row: tick box, the leading name, and the hover-only detail.
function facCheckRow(code,name,onchange,checked,note,edited){
  const behind=[facBehind(code,name),note].filter(Boolean).join(' · ');
  return `<div class="facrow${edited?' edited':''}">
    <label class="chk"><input type="checkbox" ${checked?'checked':''} onchange="${onchange}">
      <span class="fn">${esc(facLead(code,name))}</span></label>
    ${behind||edited?`<span class="fc">${esc(behind)}${
      edited?(behind?' · ':'')+(checked?tt('core.added_by_you'):tt('core.removed_by_you')):''}</span>`:''}</div>`;
}
/* The stamp every picture URL carries once this tool has written one.

   `Cache-Control: no-cache` is on every reply, and the browser mostly honours
   it - but a card replaced by the editor kept showing the old picture anyway,
   because patching the <img> tags that were on screen at the time (imgBust)
   only ever fixed those, and the very next render built the URL again from
   scratch. The stamp lives in state instead, so every URL built after a write
   is a URL the cache has never seen. Zero until something is written, so a
   normal session's URLs are exactly what they were.
   `imgUrlOf` strips `_ib` again, which is what keeps a busted picture
   right-clickable. */
const iconBust=()=>state.iconV?`&_ib=${state.iconV}`:'';
const iconUrl=(mod,type,kind,fac)=>`/icon?mod=${encodeURIComponent(mod)}&type=${encodeURIComponent(type)}&kind=${kind||'card'}`+(fac?`&fac=${encodeURIComponent(fac)}`:'')+iconBust();
// Icon requests can be dropped when a page fires dozens at once (connection
// bursts). A missing icon returns a valid blank PNG (onload), so onerror only
// fires on a genuine connection failure - retry it a few times with backoff.
function iconRetry(img){
  const n=(+img.dataset.try||0)+1; img.dataset.try=n;
  if(n>4) return;                       // give up quietly after 4 tries
  const base=img.src.split('#')[0];
  setTimeout(()=>{img.src=base+'#r'+n;}, 120*n*n);
}

// Keep the server alive while this tab is open; tell it to stop when the tab closes
// (so a windowless server doesn't linger holding the port). A refresh sends 'bye'
// too, but the reloaded page resumes heartbeats within the server's grace window.
let _hbStarted=false;
function startHeartbeat(){
  if(_hbStarted)return; _hbStarted=true;
  // `.catch` and not try/catch. `fetch` reports a dead server by REJECTING the
  // promise it already returned, so a synchronous catch never sees it and the
  // browser logs an unhandled rejection instead - once every four seconds, for
  // as long as the server is away. Measured in 23b: 500 buffered console
  // messages, every one of them this, with every real error pushed out of the
  // buffer behind them. Swallowed on purpose, which is what the try/catch here
  // was for: a heartbeat that does not arrive is a server that has gone, and
  // the page finds that out from every other request it makes.
  const beat=()=>{fetch('/api/heartbeat',{method:'POST',keepalive:true}).then(r=>r.json())
    .then(o=>(i18nFromServer(o).mended||[]).forEach(repairedItself)).catch(()=>{});};
  beat(); setInterval(beat,4000);
  const bye=()=>{try{navigator.sendBeacon('/api/bye');}catch(e){}};
  window.addEventListener('pagehide',bye);
  window.addEventListener('beforeunload',bye);
}
/* 99e: the top bar and the tab strip under it fold away and come back, in
   every mode, remembered as a setting. */
function topFoldApply(){document.body.classList.toggle('topshut',!!(state.settings||{}).top_shut);}
/* 2026-11-24: the layout's height is the window less what really stands above
   it, measured: a fixed 80px was short whenever the top bar wrapped, and every
   page ran over by the difference with a second scroll bar that moved a little. */
function layoutTopFit(){
  const lay=document.querySelector('.layout');
  if(!lay)return;
  // offsetTop rounds a fractional header down, which left the page 1px over
  const top=lay.offsetTop+1;
  if(top>0&&document.documentElement.style.getPropertyValue('--laytop')!==top+'px')document.documentElement.style.setProperty('--laytop',top+'px');
}
// the node harness (tests) runs this file with no window
if(typeof addEventListener==='function')addEventListener('resize',layoutTopFit);
if(typeof ResizeObserver==='function')addEventListener('DOMContentLoaded',()=>{const ro=new ResizeObserver(layoutTopFit);for(const el of document.querySelectorAll('header,.crumbs'))ro.observe(el);layoutTopFit();});
function topFold(shut){
  state.settings.top_shut=shut;api.post('/api/settings',{top_shut:shut}).catch(()=>{});
  topFoldApply();layoutTopFit();
  if(state.mode==='armory'&&typeof armFrame==='function')armFrame();
  // 2026-11-24: a page that fits itself to the window (the card maker) measures
  // again, or the room the bar left stayed a black band under it
  window.dispatchEvent(new Event('resize'));
}
async function init(){
  try{
    startHeartbeat();
    const tagged=paintBuildTag();          // not awaited here: a tag, not a dependency
    const [s]=await Promise.all([api.get('/api/settings'),keptLoad()]);state.settings=s;
    uiScaleApply();
    lookApply();
    topFoldApply();
    facSort.value=facBy();                 // remembered across runs like the rest
    restoreFilters();                      // …and so are the filters themselves
    // ?mod=&edit= - how "open this unit in a new tab" arrives. It picks the mod
    // and opens the editor for this tab only; the remembered mod is not changed.
    const qs=new URLSearchParams(location.search);
    const qMod=qs.get('mod'),qEdit=qs.get('edit');
    /* ?go=<mode>&name=… - the same idea for every OTHER screen, one address
       instead of a key per screen. It is a route (see navUrl), so anything that
       can name a place can be a real link to it, and the two above are simply
       the two that were hand-rolled before there was a word for it. */
    const qGo=qs.get('go');
    /* ?building=&lvl=&unit= - how the unit editor's Recruitment tab says "go and
       look at that building". The line opens at the tier the pool sits on and
       the unit's rows are flashed there, which is the whole point of the trip:
       a barracks trains sixty units and scrolling for the one you came for is
       the step the link exists to skip. `unit` is optional - without it this is
       just "open this building line". */
    const qBld=qs.get('building'),qLvl=qs.get('lvl'),qJump=qs.get('unit');
    // A launch lands on Home, whatever module you were in last time - that is
    // the point of having one. The remembered mode is not forgotten: Home offers
    // it as "last time you were in …", so it is a click rather than an ambush.
    // a `?go=` naming a mode this build does not offer is not a mode: land Home
    const go=qGo&&MODES.some(m=>m.id===qGo&&!modeOff(m))?qGo:'';
    state.mode=qEdit?'edit':qBld?'buildings':go||'home';
    await refreshMods(qMod||s.last_source,qMod||s.last_dest);
    wire(); applyMode(false);
    /* The trail starts where this tab opened, so the bar has a first crumb and
       Back has a floor. A tab opened on a link starts its OWN trail: the tab it
       came from keeps its, which is most of the point of a new tab. navGo files
       its own first crumb, so only the other two roads in need one. */
    if(go)navGo(navFromQs(qs));
    else navPush(qEdit?{mode:'edit',name:qEdit}
                 :qBld?{mode:'buildings',name:qBld}:{mode:state.mode});
    if(qEdit){
      if(state.data&&state.data.units.some(u=>u.type===qEdit))openEditor(qEdit);
      else toast(tt('core.is_not_a_unit_in',{qEdit,src:state.src}),4000);
    }
    else if(qBld){
      const lvl=parseInt(qLvl,10);
      await openBuilding(qBld,false,isFinite(lvl)?Math.max(0,lvl):undefined);
      // openBuilding gives up with a message of its own if the line is not there
      if(qJump&&state.bld&&state.bld.line===qBld)bldJumpPool(qJump);
    }
    fetchBarArmed=true;
    if(state.mode==='home') tagged.then(whatsNewOnce);
  }catch(e){
    // Every line of the startup is inside this try, so the catch used to blame
    // the server for anything that happened in any of them - including a plain
    // error in the UI's own code, which is exactly what a dropped <script>
    // looks like (the module's functions are not there, so the first call into
    // it throws). "Is the launcher still running?" is the wrong place to send
    // someone whose server answered every request in the same second, and the
    // log says it did. So each failure now says which one it was.
    console.error('startup failed', e);
    const why=esc(String((e&&e.message)||e));
    main.innerHTML=
      e&&e.apiFailure&&!e.reachedServer
      ? `<div class="empty">${tt('core.couldnt_reach_the_medieval_2_gui')}<br><br>
        <button class="primary" onclick="init()">${tt('common.retry')}</button></div>`
      : e&&e.apiFailure
      ? `<div class="empty">${tt('core.the_server_is_running_but_it',{why,request:esc(e.request||'')})}<br><br>
        <button class="primary" onclick="init()">${tt('common.retry')}</button></div>`
      : `<div class="empty">${tt('core.the_server_is_fine_the_page',{why})}<br><br>
        <button class="primary" onclick="location.reload()">${tt('core.reload')}</button>
        <button onclick="init()">${tt('common.retry')}</button></div>`;
  }
}

const realMods=()=>state.mods.filter(m=>!m.pack);
// a mod as the pickers name it: the base game, a pack, or which game it is of
const modLabel=m=>m.base?tt('core.base_game_name',{name:m.name})
  :m.game==='rome'?`${m.name} (${m.game_title})`:m.pack?'📦 '+m.name:m.name;
const romeMod=name=>((state.mods||[]).find(m=>m.name===(name||state.src))||{}).game==='rome';
//: a unit on its way into the other game, which is ported rather than copied
const romePort=()=>romeMod()!==romeMod(state.dst);
async function refreshMods(pSrc,pDst){
  state.mods=await api.get('/api/mods');
  const opt=m=>`<option value="${esc(m.name)}">${esc(modLabel(m))}</option>`;
  srcSel.innerHTML=state.mods.map(opt).join('');
  // A mounted unit pack can only ever be a SOURCE: it holds a handful of units
  // and nothing else, and writing into it would go nowhere - it is deleted when
  // the pack is unmounted.
  dstSel.innerHTML=realMods().map(opt).join('');
  if(!state.mods.length){main.innerHTML=`<div class="empty">${tt('core.no_mods_found_click_settings_to')}</div>`;return;}
  const real=realMods().length?realMods():state.mods;
  state.src=pSrc&&state.mods.some(m=>m.name===pSrc)?pSrc:real[0].name;
  state.dst=pDst&&real.some(m=>m.name===pDst)?pDst:(real[1]?.name||real[0].name);
  // Older builds persisted a single-mod mode's mirrored destination as
  // last_dest, so a remembered pair can arrive as A -> A. Starting Transfer
  // pointed at the source mod reads as "copy this onto itself" - pick a real
  // second mod instead, exactly as a first run would.
  if(state.mode==='transfer'&&state.dst===state.src&&real.length>1)
    state.dst=real.find(m=>m.name!==state.src).name;
  state.xferDst=state.dst;
  srcSel.value=state.src; dstSel.value=state.dst;
  state.destData=null;
  await loadSource();
}
/* What the unit list says when the mod behind it could not be read.

   Two places paint it and they must not disagree: the load's own catch, and
   render() - which runs again on every mode switch, and had only "Loading…" to
   put there. That is what the person in the log was left looking at: the reason
   was drawn for a moment, then a screen that said the tool was still reading a
   mod nothing was being read for, under a header that had already given up. */
const unitListFailedHtml=(mod,why)=>`<div class="empty">${tt('core.couldnt_load',{mod:esc(mod)})}<br>
  <span class="count">${esc(why)}</span><br><br>
  <button class="primary" onclick="loadSource()">${tt('common.retry')}</button></div>`;

// The unit list is what Transfer and Edit show; the other modes have their own
// workspace, so this must not paint over one of those just because the units
// finished loading underneath it.
const unitListMode=()=>state.mode==='transfer'||state.mode==='edit';
/* The screens follow the mod: the menu is drawn again for it, and a screen it
   does not have is left for Home. */
//: the clean-ups work on a .modeldb and Medieval II's folders
function romeButtons(){
  if(state.mode==='bmdb')for(const b of [cleanBtn,ownBtn,allFacBtn])b.style.display=romeMod()?'none':'inline-block';
  if(state.mode==='edit')for(const b of [unusedUnitsBtn,tidyEduBtn,document.getElementById('unitSheetsBtn')])
    b.style.display=romeMod()?'none':'inline-block';
}
function modeFit(){
  // what Rome has no feature for is marked `med2`, and hidden by the style sheet
  document.body.classList.toggle('rome',romeMod());
  navModesPaint(); romeButtons();
  const d=modeDef(state.mode);
  if(!modeOff(d))return;
  if(!fetchBarArmed){state.mode='home';return;}     // still starting up: init() draws it
  toast(tt('core.rome_no_screen',{screen:d.name,mod:state.src}),5000);
  setAppMode('home');
}
async function loadSource(){
  const mod=state.src;
  modeFit();
  // A crumb's href carries the mod it points into, so the bar is redrawn when
  // the mod changes under it - otherwise middle-clicking a crumb would open a
  // new tab on the mod you had left, while clicking it goes to the one you are
  // in, and the same crumb would mean two places.
  navCrumbs();
  // Every load ABANDONS the one before it. Without this, picking a second mod
  // while the first was still being read left both requests running: the older
  // one held one of the browser's handful of connections to the end, and if it
  // was the one that finished last, its units were the ones you were left
  // looking at. Switching mods is the commonest thing anyone does here.
  const {gen,signal}=newLoad();
  activity(tt('core.reading_mod'),mod);
  state.loadError=null;
  if(unitListMode())main.innerHTML=`<div class="empty">${tt('core.loading_2')} `+esc(mod)+'…</div>';
  let r;
  try{
    r=await api.get('/api/units?mod='+encodeURIComponent(mod),
                    {signal,label:tt('core.reading_s_units',{mod})});
  }catch(e){
    if(isAborted(e)||loadStale(gen)||mod!==state.src)return;   // a later load owns the screen
    state.loadError={mod,why:String((e&&e.message)||e)};
    if(unitListMode())main.innerHTML=unitListFailedHtml(mod,state.loadError.why);
    return;
  }
  if(loadStale(gen)||mod!==state.src)return;   // a later load owns the screen now
  state.data=r;
  state.factionNames=state.data.faction_names||{};
  mkButton();
  // Keep whatever is ticked. Saving a unit or finishing a transfer reloads this
  // list, and re-ticking the same filters every time was maddening. Only values
  // this mod doesn't have are dropped - a filter that can never match would hide
  // everything with no visible reason why.
  let dropped=false;
  const prune=(key,values)=>{const ok=new Set(values||[]);
    for(const v of [...state.sel[key]])if(!ok.has(v)){state.sel[key].delete(v);dropped=true;}};
  prune('faction',state.data.factions);
  prune('category',state.data.categories);
  prune('class',state.data.classes);
  if(dropped)saveFilters();   // don't let the next run resurrect what was dropped
  // same for a pending multi-selection: a unit that was just deleted (or that
  // this mod never had) can't be transferred, so it can't stay ticked
  const types=new Set(state.data.units.map(u=>u.type));
  for(const t of [...state.selected])if(!types.has(t))state.selected.delete(t);
  updateBatchBtn();
  buildFilter('factionFilter',state.data.factions,'faction',true);
  buildFilter('categoryFilter',state.data.categories,'category');
  buildFilter('classFilter',state.data.classes,'class');
  syncEraBoxes();
  ufBuild();
  render();
}
/* ---------- filters remembered ----------
   The filter panel is "where I was looking", the same kind of state as the mod
   pair and the faction sort, so it is persisted the same way and restored on
   the next run instead of only surviving until the next reload. */
function restoreFilters(){
  const f=state.settings.filters||{};
  state.sel={faction:new Set(f.faction||[]),category:new Set(f.category||[]),
             class:new Set(f.class||[]),era:new Set(f.era||[])};
  ufRestore(f);
  if(f.group_by)groupBy.value=f.group_by;
  mercOnly.checked=!!f.merc_only; sharedCards.checked=!!f.shared_cards;
  state.folded=new Set(state.settings.folded_groups||[]);
  syncEraBoxes();
}
function syncEraBoxes(){document.querySelectorAll('.era').forEach(cb=>cb.checked=state.sel.era.has(cb.value));}
let _saveFiltersT=null;
function saveFilters(){                       // debounced: ticking is a burst
  clearTimeout(_saveFiltersT);
  _saveFiltersT=setTimeout(()=>{
    state.settings.filters={faction:[...state.sel.faction],category:[...state.sel.category],
      class:[...state.sel.class],era:[...state.sel.era],...ufSaved(),
      group_by:groupBy.value,merc_only:mercOnly.checked,shared_cards:sharedCards.checked};
    api.post('/api/settings',{filters:state.settings.filters});
  },400);
}
function filtersChanged(){saveFilters();render();ufPaint();}
async function ensureDest(){ if(!state.destData||state.destData.mod!==state.dst){state.destData=await api.get('/api/units?mod='+encodeURIComponent(state.dst));} return state.destData; }

/* ---------- the filter sidebar folds ----------
   Every mode's sidebar is a run of <h3> headings with that group's controls
   under each one, and on a mod with sixty factions the first heading is the only
   one you can see without scrolling. So each heading becomes the control that
   folds its own group, exactly as the group headers in the unit grid already do
   (see toggleGroup), and which ones are shut is remembered across runs like the
   rest of the panel.

   The grouping is read off the markup rather than written into it: a heading
   owns every element after it up to the next heading. That means a sidebar can
   gain a group without anyone remembering to wrap it, and it is why one function
   covers the unit sidebar and the buildings sidebar alike.

   `.fgn` carries "3" when a group has something ticked, so a filter that is
   hiding rows can never be folded out of sight without saying so. */
function wireFilterFolds(){
  document.querySelectorAll('aside.filters').forEach(aside=>{
    if(aside.dataset.folds)return;                 // already wrapped
    aside.dataset.folds='1';
    const kids=[...aside.children];
    let head=null,run=[];
    const close=()=>{
      if(!head)return;
      const body=document.createElement('div');
      body.className='fgbody';
      head.after(body);
      run.forEach(el=>body.appendChild(el));
      const key=aside.id+':'+head.textContent.trim();
      head.classList.add('filtfold');
      head.tabIndex=0; head.setAttribute('role','button');
      head.dataset.fg=key;
      head.innerHTML=`<span class="fgc">▶</span><span class="fgt">${
        esc(head.textContent.trim())}</span><span class="fgn"></span>`;
      head.onclick=()=>toggleFilterFold(key);
      run=[];
    };
    kids.forEach(el=>{
      if(el.tagName==='H3'){close(); head=el;}
      else if(head)run.push(el);
    });
    close();
  });
  paintFilterFolds();
}
const filterFolded=()=>(state.settings.filters_folded||[]);
function toggleFilterFold(key){
  const shut=new Set(filterFolded());
  if(shut.has(key))shut.delete(key); else shut.add(key);
  state.settings.filters_folded=[...shut];
  api.post('/api/settings',{filters_folded:state.settings.filters_folded});
  paintFilterFolds();
}
/* A heading marked data-shut starts folded, so for it the remembered list
   holds the ones that were opened. */
const filterShut=(h,listed)=>h.dataset.shut?!listed.has(h.dataset.fg):listed.has(h.dataset.fg);
// How many boxes a group has ticked, so a folded group still owns up to filtering.
function filterFoldCount(body){
  return body.querySelectorAll('input[type=checkbox]:checked').length;
}
function paintFilterFolds(){
  const shut=new Set(filterFolded());
  document.querySelectorAll('aside.filters h3.filtfold').forEach(h=>{
    const body=h.nextElementSibling;
    if(!body||!body.classList.contains('fgbody'))return;
    const off=filterShut(h,shut);
    h.classList.toggle('shut',off);
    body.classList.toggle('shut',off);
    const n=filterFoldCount(body);
    const tag=h.querySelector('.fgn');
    if(tag)tag.textContent=n?String(n):'';
    h.title=off?tt('core.click_to_open_this_group'):tt('core.click_to_fold_this_group_shut');
    h.setAttribute('aria-expanded',!off);
  });
}
function buildFilter(id,values,key,useLabel){
  const box=document.getElementById(id);
  // factions are listed under whichever name is leading, so the A→Z the user
  // picked is the A→Z they see here as well as in the group headers
  const list=useLabel?[...(values||[])].sort((a,b)=>facLabel(a).localeCompare(facLabel(b)))
                     :(values||[]);
  box.innerHTML=list.map(v=>`<label class="opt"><input type="checkbox" value="${esc(v)}" ${
    state.sel[key].has(v)?'checked':''}>${esc(useLabel?facLabel(v):v)}</label>`).join('')
    ||`<span class="count">${tt('common.none_2')}</span>`;
  box.querySelectorAll('input').forEach(cb=>cb.onchange=()=>{const s=state.sel[key];cb.checked?s.add(cb.value):s.delete(cb.value);filtersChanged();paintFilterFolds();});
  if(id==='factionFilter'){const f=document.getElementById('facFind'); if(f&&f.value)facFindApply(id,f.value);}
  paintFilterFolds();
}
/* The Find box over a sidebar's faction checklist: hides the factions whose
   shown name (or code name) does not contain what was typed. A ticked faction
   stays visible, so a filter in force is never hidden by the search. */
function facFindApply(id,q){
  const box=document.getElementById(id); if(!box)return;
  const s=(q||'').trim().toLowerCase();
  box.querySelectorAll('label.opt').forEach(l=>{
    const cb=l.querySelector('input');
    const hay=(l.textContent+' '+(cb?cb.value:'')).toLowerCase();
    l.style.display=(!s||hay.includes(s)||(cb&&cb.checked))?'':'none';
  });
}
/* ---------- burger menu ----------
   The single registry of modules. Everything the menu shows - and the header
   label, and the per-mode document title - comes from here, so a new module is
   one entry in this array plus its render function. */
// `sub:true` = still a real mode, but reached through a tab strip inside its
// host rather than from this menu (Sprites lives in the BMDB editor; Traits,
// Ancillaries, Factions and Strings live in Minor Files).
// `off:true` = in the build, but on offer nowhere - not this menu, not a Home
// card, not the resume button, not a tab strip. No mode carries it now.
// `beta:true` = offered only with *Opt into beta features* ticked in Settings
// (see modeOff below). No mode carries it since 2.5: the Campaign Map editor
// and Armory Studio (with the card generator in Unit cards, which follows it)
// left beta then. The Guided designer, the Lua tab and the
// Animations tab's keyframe editor (the user, 2026-12-27) still check betaOn().
const MODES=[
  {id:'home',     icon:'⌂', name:tt('core.home'),          hint:tt('core.your_mods_and_what_each_one')},
  {id:'edit',     icon:'✏️', name:tt('core.unit_editor'),   hint:tt('core.change_clone_or_delete_one_mods')},
  {id:'transfer', icon:'⚔', name:tt('core.unit_transfer'), hint:tt('core.copy_a_unit_from_one_mod')},
  {id:'buildings',icon:'🏰', name:tt('common.buildings'),     hint:tt('core.browse_and_edit_export_descr_buildings')},
  {id:'campmap',  icon:'🌍', name:tt('core.campaign_map'), hint:tt('core.the_ten_map_layers_the_regions')},
  {id:'bmdb',     icon:'🗄', name:tt('core.models_editor'),  hint:tt('core.every_model_a_mod_ships_the')},
  {id:'sounds',   icon:'🔊', name:tt('core.unit_sounds'),   hint:tt('core.pick_which_voice_entry_each_unit')},
  {id:'sheets',   icon:'📊', name:tt('sheets.title'),       hint:tt('sheets.mode_hint')},
  {id:'minor',    icon:'🗺', name:tt('core.minor_files'),   hint:tt('core.rebels_religions_cultures_traits_factions_and')},
  {id:'rawtext',  icon:'📝', name:tt('core.raw_text'),      hint:tt('core.any_file_the_toolkit_reads_as')},
  {id:'packfiles',icon:'📦', name:tt('packfiles.title'),     hint:tt('packfiles.mode_hint')},
  {id:'health',   icon:'🩺', name:tt('core.health'),        hint:tt('core.every_check_the_toolkit_has_over')},
  {id:'changes',  icon:'🔀', name:tt('core.my_changes'),    hint:tt('core.everything_you_changed_in_a_mod')},
  {id:'sprites',  icon:'🖼', name:tt('core.sprites'),       sub:true, hint:tt('core.generate_and_wire_the_far_lod')},
  {id:'stratmap', icon:'🗺', name:tt('core.strat_map_models'), sub:true, hint:tt('core.what_descr_model_strat_txt_names')},
  {id:'casmodels', icon:'🏰', name:tt('core.cas_models'), sub:true, hint:tt('core.cas_models_hint')},
  {id:'armory', icon:'⚒', name:tt('core.armory_studio'), sub:true, hint:tt('core.armory_studio_hint')},
  {id:'texconv',  icon:'🔁', name:tt('texconv.title'), sub:true, hint:tt('texconv.hint')},
  {id:'animtab',  icon:'🎞', name:tt('animtab.title'), sub:true, hint:tt('animtab.hint')},
  {id:'mounttab', icon:'🐎', name:tt('mounttab.title'), sub:true, hint:tt('mounttab.hint')},
  {id:'cards',    icon:'🖼', name:tt('core.unit_info_cards'), sub:true, hint:tt('core.the_two_pictures_per_unit_deduplicated')},
  {id:'traits',   icon:'🎖', name:tt('common.traits'),        sub:true, hint:tt('core.character_traits_their_levels_and_the')},
  {id:'ancillaries',icon:'🏅', name:tt('common.ancillaries'),  sub:true, hint:tt('core.the_items_and_followers_a_character')},
  {id:'guilds',   icon:'⚖', name:tt('core.guilds'),       sub:true, hint:tt('core.what_each_guild_grants_and_the')},
  {id:'campdb',   icon:'⚙', name:tt('core.campaign_constants'), sub:true, hint:tt('core.descr_campaign_db_xml_the_campaign')},
  {id:'scripts',  icon:'📜', name:tt('core.scripts'), sub:true, hint:tt('core.scripts_hint')},
  {id:'banners', icon:'🚩', name:tt('core.battle_banners'), sub:true, hint:tt('core.descr_banners_new_xml_the_banner')},
  {id:'walls', icon:'🧱', name:tt('core.walls_gates_and_towers'), sub:true, hint:tt('core.descr_walls_txt_each_wall_levels')},
  {id:'characters', icon:'🧙', name:tt('core.agents_and_generals'), sub:true, hint:tt('core.descr_character_txt_what_each_agent')},
  {id:'heroabilities', icon:'✨', name:tt('core.hero_abilities'), sub:true, hint:tt('core.descr_hero_abilities_xml_a_named')},
  {id:'areaeffects', icon:'💥', name:tt('core.area_effects'), sub:true, hint:tt('core.descr_area_effects_xml_what_a')},
  {id:'sidefiles', icon:'🐕', name:tt('core.animals_standards_advice'), sub:true, hint:tt('core.descr_animals_txt_descr_standards_txt')},
  {id:'factionsites', icon:'⛵', name:tt('core.populace_and_off_map'), sub:true, hint:tt('core.descr_lbc_db_txt_and_descr')},
  {id:'settlemech', icon:'⚒', name:tt('core.settlement_mechanics'), sub:true, hint:tt('core.descr_settlement_mechanics_xml_growth_public')},
  {id:'factions', icon:'🛡', name:tt('common.factions'),      sub:true, hint:tt('core.each_factions_culture_religion_colours_and')},
  {id:'cultures', icon:'🏛', name:tt('core.cultures'),      sub:true, hint:tt('core.descr_cultures_txt_each_cultures_settlements')},
  {id:'strings',  icon:'🔤', name:tt('core.strings'),       sub:true, hint:tt('core.the_compiled_text_files_the_game')},
  {id:'soundbanks',icon:'🔊', name:tt('core.sound_banks'),   sub:true, hint:tt('core.soldier_and_strat_map_voices_battle')},
  {id:'soundscripts',icon:'🔊', name:tt('core.sound_scripts'), sub:true, hint:tt('core.descr_sounds_txt_how_every_sound')},
];
const modeDef=id=>MODES.find(m=>m.id===id)||MODES[0];
//: 2026-10-27: one release line. `beta:true` marks a mode still being tested;
//: it is offered only to someone who ticks *Opt into beta features* at the top
//: of Settings, off by default. `off:true` still means offered nowhere at all.
const betaOn=()=>!!(state.settings||{}).beta_features;
//: The screens Rome: Total War has, `mod` being the one looked at. Rome's own game
//: is read only; a mod folder beside its data/ is written like any other.
const ROME_MODES=['home','edit','transfer','bmdb','casmodels','animtab','buildings','campmap','minor','rawtext','factions','cultures','traits','ancillaries','strings','characters','walls','sidefiles','factionsites'];
const modeOff=(m,mod)=>!!m.off||(!!m.beta&&!betaOn())||(romeMod(mod)&&!ROME_MODES.includes(m.id));
//: The modes anything OFFERS: the burger menu, the Home readiness cards and the
//: resume button all read this, so a mode is hidden in one place rather than in
//: three that can drift apart.
const menuModes=mod=>MODES.filter(m=>!m.sub&&!modeOff(m,mod));
//: Whether a mode is in this build's menu at all - `minorFactions` asks before
//: it routes the Factions tab into the map.
const modeOffered=id=>menuModes().some(m=>m.id===id);

/* ---------- the Minor Files tab strip ----------
   Nine campaign files behind one strip. Five are shapes of one parser and are
   tabs of the `minor` mode; the other four are big enough to have their own
   mode, so their tab switches mode rather than tab. Everything the strip needs
   is here because five different files draw it. */
const MINOR_TABS=[
  {id:'rebels',      label:tt('core.rebel_factions')},
  {id:'religions',   label:tt('common.religions')},
  {id:'resources',   label:tt('common.resources')},
  {id:'names',       label:tt('core.character_names')},
  // 46: a culture is four sections - its settlements, its infrastructure and its
  // agents on top of the record - so it has its own mode like the four below
  {mode:'cultures',    label:tt('core.cultures')},
  {mode:'traits',      label:tt('common.traits')},
  {mode:'ancillaries', label:tt('common.ancillaries')},
  {mode:'guilds',      label:tt('core.guilds')},
  {mode:'campdb',      label:tt('core.campaign_constants')},
  {mode:'scripts',     label:tt('core.scripts')},
  {mode:'settlemech',  label:tt('core.settlement_mechanics')},
  {mode:'factionsites', label:tt('core.populace_and_off_map')},
  {mode:'sidefiles',   label:tt('core.animals_standards_advice')},
  {mode:'banners',     label:tt('core.battle_banners')},
  {mode:'heroabilities', label:tt('core.hero_abilities')},
  {mode:'walls',       label:tt('core.walls_and_towers')},
  {mode:'characters',  label:tt('core.agents_and_generals')},
  {mode:'areaeffects', label:tt('core.area_effects')},
  // A faction is two files - what it IS (descr_sm_factions.txt) and what it
  // starts the campaign WITH (descr_strat.txt). 17f put both on one screen
  // inside the Campaign Map and pointed this tab at it; that route was reverted
  // on 2026-09-12 (see `minorFactions`) and the tab goes to the factions mode,
  // so it lights up like every other tab in this strip.
  {mode:'factions', label:tt('common.factions'), go:'minorFactions()'},
  {mode:'strings',     label:tt('core.strings')},
];
let minorWantTab=null;
/* A record form's own tab strip (Phase 46): the Cultures and Factions forms
   use it, the way the traits and unit editors have always had theirs. `list`
   is [[id,label],...]; `fn` is the name of the function a click calls. */
function recTabsHtml(list,cur,fn){
  return `<div class="mftabs rectabs">${list.map(([id,label])=>
    `<button class="mftab${id===cur?' on':''}" onclick="${fn}('${id}')">${esc(label)}</button>`
  ).join('')}</div>`;
}
/* 90c: nineteen tabs in one row that scrolls sideways inside itself, and the
   file's path on a line of its own under it. They used to shrink into tabs two
   and three lines tall and still push the page sideways by up to 700 px, with
   the path squeezed in after the last one. */
function minorTabsHtml(active,note){
  setTimeout(mfTabsReveal,0);
  // Rome has no religions file of this shape, and only some of the other screens
  const tabs=MINOR_TABS.filter(t=>!romeMod()||(t.mode?ROME_MODES.includes(t.mode):t.id!=='religions'));
  return `<div class="mftabs">${tabs.map(t=>{
    const on=t.mode?state.mode===t.mode:(state.mode==='minor'&&active===t.id);
    const go=t.go?t.go:t.mode?`minorGo(null,'${t.mode}')`:`minorGo('${t.id}')`;
    return `<button class="mftab${on?' on':''}" onclick="${go}">${esc(t.label)}</button>`;
  }).join('')}</div>${note?`<div class="mfpath count">${esc(note)}</div>`:''}`;
}
//: the open tab scrolled into the strip's view, since it may be the nineteenth
function mfTabsReveal(){
  for(const s of document.querySelectorAll('.mftabs')){
    const on=s.querySelector('.mftab.on');
    if(!on) continue;
    const l=on.offsetLeft-s.offsetLeft, r=l+on.offsetWidth;
    if(l<s.scrollLeft) s.scrollLeft=Math.max(0,l-24);
    else if(r>s.scrollLeft+s.clientWidth) s.scrollLeft=r-s.clientWidth+24;
  }
}
function minorGo(tab,mode){
  if(mode)return setAppMode(mode);
  if(state.mode==='minor')return mfTab(tab);
  minorWantTab=tab; state.mf=null; setAppMode('minor');
}

/* Where the Factions tab goes: the factions mode, always.

   17f made this tab a route into the campaign map's combined faction screen
   when the mod had a map, and left it on the old mode when it did not. Nobody
   saw that on a public build, because every 2.x ships with the map off and the
   tab therefore always took the second road. On master, with the map on, the
   same click left Minor Files entirely, landed on the campaign map and left the
   Factions tab unlit behind it - two different screens behind one button
   depending on a flag the person clicking it cannot see.

   **Reverted on 2026-09-12 at the user's request: the tab goes to the factions
   mode on both lines, which is the behaviour every public build has had.** The
   combined screen is not lost; it is still `cjTab('faction')` from inside the
   campaign map, which is where it lives. */
function minorFactions(){
  setAppMode('factions');
}

/* ---------- the findings banner ----------
   "14 things to look at - the marked rows below" was the whole message, so the
   only way to learn WHAT was to open every marked row. It now opens: one line
   per finding, each a link to the record it is about. Shared by Traits,
   Ancillaries, Factions and Minor Files, which all produce the same shape.

   `open` is remembered per screen in `state.findOpen`, so opening it does not
   close again on the next repaint. */
state.findOpen={};
/* 96e7: beside a rule's box, what the base game itself ships for it, with a
   Reset that types that value in (the screen's Save writes it). `known` is
   false when the game's packs were not found, and then nothing is said. */
function vanHtml(van, cur, onreset, known){
  if(!known) return '';
  if(van === undefined) return `<span class="vanval count" title="${ttA('core.vanilla_not_in_title')}">${tt('core.vanilla_none')}</span>`;
  if(String(cur).trim() === van) return `<span class="vanval count same">${tt('core.vanilla_same')}</span>`;
  return `<span class="vanval count">${tt('core.vanilla_is',{value:esc(van)})}</span>
    <button class="vanreset" title="${ttA('core.vanilla_reset_title',{value:van})}" onclick="${onreset}">${tt('core.vanilla_reset')}</button>`;
}

function findingsHtml(key,list,onopen){
  const n=(list||[]).length;
  if(!n)return '';
  const open=!!state.findOpen[key];
  const rows=(list||[]).map(f=>`<div class="findrow">
      ${f.name?`<a class="ulink" onclick="${onopen}('${q1(esc(f.name))}')"
        >${esc(f.name)}</a> `:''}<span>${esc(f.message||f.kind||'')}</span>
    </div>`).join('');
  return `<div class="trnote w-warn">
    <button class="findtog" onclick="findingsToggle('${q1(esc(key))}')">
      ${ttN('core.things_to_look_at',n,{open:open?'▾':'▸'})}</button>
    ${open?`<div class="findlist">${rows}</div>`
          :`<div class="count">${tt('core.the_marked_rows_below_or_open')}</div>`}
  </div>`;
}
function findingsToggle(key){state.findOpen[key]=!state.findOpen[key]; render();}

/* ---------- the draggable divider between a list and its 3D column ----------
   Two screens dock the model viewer beside something else - the unit editor
   beside its fields, BMDB mode beside its entry list - and both used to give it
   a width decided here and no way to change it. Full screen was the only way to
   see a model bigger, and full screen takes the thing you were reading with it.

   So the column gets a grab bar. One implementation for both, because the two
   splits differ in nothing but which element and which saved key: the panel is
   always the LAST child, the bar goes immediately before it, and the drag moves
   the boundary rather than either side, so the list simply takes what is left.

   The width is per-screen and persisted (`/api/settings`), because the answer to
   "how much room should the model get" depends on what you are doing and not on
   which dialog you last opened. Double-click puts back the default. */
const SPLIT_MIN_PANEL = 240;    // narrower than this and the viewer's own bar wraps
const SPLIT_MIN_MAIN  = 320;    // narrower than this and the list beside it is unreadable

/* The width to open at: what was saved, else the screen's own default, clamped
   so neither side can be squeezed out of existence by a window that has since
   been made narrower. `fallback` may be a number or a function of the space. */
function splitWidth(split, key, fallback){
  const avail = split.clientWidth || 0;
  const saved = +(state.settings && state.settings[key]) || 0;
  const want = saved > 0 ? saved
             : (typeof fallback === 'function' ? fallback(avail) : fallback);
  if(!avail) return want;
  return Math.max(SPLIT_MIN_PANEL, Math.min(want, Math.max(SPLIT_MIN_PANEL, avail - SPLIT_MIN_MAIN)));
}

/* Size the panel and put a working grab bar in front of it.

   Called from the same place the panel is appended, every render - the pages
   these live on rebuild their HTML wholesale (a keystroke in the BMDB search
   box does), so the bar is a fresh element each time while the panel itself is
   the detached-and-reattached live canvas. */
function splitInstall(split, panel, key, fallback){
  if(!split || !panel) return;
  panel.style.flex = '0 0 ' + Math.round(splitWidth(split, key, fallback)) + 'px';
  let bar = split.querySelector(':scope > .splitbar');
  if(!bar){
    bar = document.createElement('div');
    bar.className = 'splitbar';
    bar.title = tt('core.drag_to_resize_the_3d_panel');
  }
  split.insertBefore(bar, panel);
  bar.onpointerdown = ev => {
    // Left button only, and never let the drag select the list behind it.
    if(ev.button) return;
    ev.preventDefault();
    const startX = ev.clientX, startW = panel.getBoundingClientRect().width;
    const room = split.clientWidth;
    try{ bar.setPointerCapture(ev.pointerId); }catch(e){}
    bar.classList.add('drag');
    document.body.classList.add('splitting');
    // The panel is on the RIGHT, so dragging left (a falling clientX) makes it
    // wider. The viewer's canvas re-reads its own clientWidth every frame, so
    // nothing has to be told the size changed.
    const move = e => {
      const w = Math.max(SPLIT_MIN_PANEL,
                Math.min(startW + (startX - e.clientX),
                         Math.max(SPLIT_MIN_PANEL, room - SPLIT_MIN_MAIN)));
      panel.style.flex = '0 0 ' + Math.round(w) + 'px';
    };
    const up = () => {
      bar.removeEventListener('pointermove', move);
      bar.removeEventListener('pointerup', up);
      bar.removeEventListener('pointercancel', up);
      bar.classList.remove('drag');
      document.body.classList.remove('splitting');
      splitSave(key, Math.round(panel.getBoundingClientRect().width));
    };
    bar.addEventListener('pointermove', move);
    bar.addEventListener('pointerup', up);
    bar.addEventListener('pointercancel', up);
  };
  bar.ondblclick = () => {
    const w = Math.round(splitWidth(split, '', fallback));
    panel.style.flex = '0 0 ' + w + 'px';
    splitSave(key, w);
  };
}
function splitSave(key, px){
  if(!key || !(px > 0)) return;
  state.settings[key] = px;
  api.post('/api/settings', {[key]: px});
}

/* ---------- panes the user can resize ----------

   Every list in this tool sits in a box whose height someone chose once: 340px
   for a building's recruitment pools, 230px for a unit's upgrade list, 92vh for
   the dialog holding either. Those are fine defaults and wrong for half the
   work. A barracks that trains sixty units gets the same 340px as one that
   trains two, on a monitor the tool never asked about, and the only ways out
   were scrolling a list inside a scrolling dialog or not looking.

   So every scroll box on the page grows a grab corner, and so do the dialog and
   the unit drawer. Three decisions keep that one small piece of code instead of
   fifty scattered ones:

     * **the boxes find themselves.** A scroll box in this stylesheet is a rule
       that sets `max-height` and `overflow:auto` together, and there is no
       second kind of one. `rszSelectors` reads the page's own CSS once at
       startup and collects those selectors, so a list written next month is
       resizable the day it is written, with nothing to remember here.
     * **the browser does the dragging.** `resize` is a real CSS property with a
       real grip and real hit-testing. Two things stop it working out of the
       box: a `max-height` caps the drag, and these screens rebuild their markup
       wholesale so the result is thrown away on the next keystroke. Undoing
       those two is the whole job.
     * **nothing is touched until it is dragged.** A box keeps the height the
       stylesheet gave it, shrink-to-fit and all, until the pointer goes down on
       its corner. Only then does it get a pinned height, so a screen nobody has
       resized still lays out exactly as it always did.

   Sizes are remembered per box, in `pane_sizes` on `/api/settings`, because how
   tall the recruitment list should be is a fact about the user's screen and
   habits rather than about the dialog that happens to be open. Double-click a
   grip to hand the box back to the stylesheet. */

//: Nothing may be dragged smaller than this: a box with no room for a row is a
//: box that looks broken rather than small.
const RSZ_MIN=64;
//: The browser's grip is a small square in the bottom-right corner. This is how
//: far in from that corner a press still counts as aiming at it.
const RSZ_GRIP=20;
/* Boxes this sweep must NOT claim. A `.wpop` is a menu that opens under a
   button and closes on the next click, so a height remembered for it would
   outlive the thing it was measured on. `.modal` passes the same test the sweep
   looks for and is deliberately left to `rszModal`, which sizes it in both
   directions rather than one. */
const RSZ_SKIP=/\.wpop\b|^\.modal\b|\.armanimwin\b/;   // Armory's animations window has its own top-edge grip

//: Built once by `rszInit`, from the stylesheet. Empty until then.
let rszSel='';
//: The box the pointer went down on, waiting for the release that sizes it.
let rszDragging=null;
let rszSaveTimer=0;

/* Every selector in the page's own CSS that describes a scroll box.

   Reading `document.styleSheets` rather than keeping a list here is what makes
   this maintenance-free, and it is safe to do: the toolkit's CSS is a `<style>`
   block in index.html, same origin as the page, so `cssRules` is readable. A
   sheet that refuses is skipped rather than fatal. */
function rszSelectors(){
  const out=[];
  for(const sheet of document.styleSheets){
    let rules=null;
    try{ rules=sheet.cssRules; }catch(e){ continue; }   // a cross-origin sheet gives none
    for(const rule of rules||[]){
      const st=rule.style;
      if(!st||!rule.selectorText)continue;
      // `overflow:auto` and `overflow-y:auto` are the same intent written two ways
      const ov=st.overflow||st.overflowY;
      if(!st.maxHeight||!/^(auto|scroll)$/.test(ov||''))continue;
      if(RSZ_SKIP.test(rule.selectorText))continue;
      out.push(rule.selectorText);
    }
  }
  return out.join(',');
}

//: The saved sizes, as a live object on `state.settings` so a write is seen by
//: the next read without a round trip.
function rszSizes(){
  const s=state.settings||(state.settings={});
  if(!s.pane_sizes||typeof s.pane_sizes!=='object')s.pane_sizes={};
  return s.pane_sizes;
}

/* What a box is called in the saved sizes. Its `id` when it has one: the
   recruitment list is `#bldPools` in both its row and its grid form, and one
   remembered height for "the recruitment list" is the right answer either way.
   Failing that, its classes, which is where the height came from to begin with. */
function rszKey(el){
  if(el.id)return el.id;
  const c=(el.getAttribute('class')||'').trim().replace(/\s+/g,'.');
  return c?'.'+c:'';
}

//: Save, coalesced: a drag ends once but several boxes can be sized in a burst,
//: and settings.json is rewritten whole either way.
function rszSave(){
  const map=rszSizes();
  clearTimeout(rszSaveTimer);
  rszSaveTimer=setTimeout(()=>{
    api.post('/api/settings',{pane_sizes:map}).catch(()=>{});
  },400);
}

/* Give a box an explicit height, which means taking the stylesheet's ceiling off
   first: `max-height` outranks `height`, so leaving it in place is why dragging
   a 340px list downwards used to do nothing at all. The ceiling is remembered on
   the element so a double-click has something to put back. */
function rszPin(el,px){
  if(el.dataset.rszDef===undefined){
    const d=parseFloat(getComputedStyle(el).maxHeight);
    el.dataset.rszDef=(d>0?Math.round(d):'');
  }
  el.style.maxHeight='none';
  el.style.height=Math.max(RSZ_MIN,Math.round(px))+'px';
}

//: Hand a box back to the stylesheet, and forget it was ever dragged.
function rszReset(el){
  el.style.height=''; el.style.maxHeight=''; el.style.width=''; el.style.maxWidth='';
  delete rszSizes()[rszKey(el)];
  rszSave();
}

/* Turn the grip on for every scroll box under `root`, and put back the height
   any of them was last dragged to.

   `dataset.rszOn` is per ELEMENT, not per key: these screens replace their
   markup rather than update it, so the box here now is a different object from
   the one that was here a frame ago and has to be set up again. That is also
   what makes the flag a cheap enough guard to run on every mutation. */
function rszApply(root){
  if(!rszSel)return;
  let els;
  try{ els=(root||document).querySelectorAll(rszSel); }catch(e){ return; }
  const map=rszSizes();
  els.forEach(el=>{
    if(el.dataset.rszOn)return;
    el.dataset.rszOn='1';
    el.style.resize='vertical';
    /* No `title` here on purpose: one on every list means a tooltip trailing the
       pointer across a screen made of lists. The corner is drawn to be seen
       instead, by `::-webkit-resizer` in index.html. */
    const saved=map[rszKey(el)];
    if(saved>0)rszPin(el,saved);
  });
}

/* The dialog itself, which is one element reused by every screen that opens one
   (`#modal`, put back to a bare `class="modal"` by `closeModal`). So its size is
   remembered against the class it is wearing: the wide editor dialog and the
   narrow confirm boxes are different windows to everyone except the DOM.

   Width as well as height here, because a dialog is the one box whose left edge
   is not pinned to something the user already chose. */
function rszModal(){
  const m=document.getElementById('modal');
  if(!m)return;
  const key='dlg:'+(m.getAttribute('class')||'modal').trim().replace(/\s+/g,'.');
  if(m.dataset.rszKey===key)return;      // the same dialog repainting, not a new one
  m.dataset.rszKey=key;
  m.style.resize='both';
  m.style.width=''; m.style.height=''; m.style.maxWidth=''; m.style.maxHeight='';
  const s=rszSizes()[key];
  if(!s||!(s.w>0)||!(s.h>0))return;
  // A size saved on a bigger monitor must not open a dialog wider than the
  // window it is centred in, so both are clamped to what there is now: in the
  // page's own pixels, of which a larger interface size leaves fewer.
  const z=uiScaleNow()/100;
  m.style.maxWidth='none'; m.style.maxHeight='none';
  m.style.width=Math.max(320,Math.min(s.w,window.innerWidth/z-24))+'px';
  m.style.height=Math.max(160,Math.min(s.h,window.innerHeight/z-24))+'px';
}

/* The unit drawer slides in from the right and stays pinned there, so the
   browser's own grip is no use: it sits in the bottom-right corner and drags the
   panel off the screen. This one is a bar down the drawer's LEFT edge, worked
   the way the 3D splitter above is, and it is the only hand-rolled resizer
   here. */
const RSZ_DRAWER_MIN=280;
function rszDrawer(){
  const d=document.getElementById('drawer');
  if(!d)return;
  if(!d.dataset.rszOn){
    d.dataset.rszOn='1';
    const saved=rszSizes()['drawer'];
    if(saved>0)d.style.width=Math.max(RSZ_DRAWER_MIN,Math.min(saved,window.innerWidth-40))+'px';
  }
  // The drawer is repainted by assigning its innerHTML, which takes the bar with
  // it. Asking whether the bar is there beats remembering that it once was.
  if(d.querySelector(':scope > .drawergrip'))return;
  const bar=document.createElement('div');
  bar.className='drawergrip';
  bar.title=tt('core.drag_to_resize_this_panel_double');
  // First child, not last: the bar floats beside the content rather than under
  // the end of it, and a drawer scrolled to the bottom still has one.
  d.insertBefore(bar,d.firstChild);
  bar.onpointerdown=ev=>{
    if(ev.button)return;
    ev.preventDefault();
    const startX=ev.clientX,startW=d.getBoundingClientRect().width;
    try{ bar.setPointerCapture(ev.pointerId); }catch(e){}
    document.body.classList.add('splitting');
    // The drawer's right edge is fixed, so dragging LEFT is what widens it.
    const move=e=>{
      d.style.width=Math.round(Math.max(RSZ_DRAWER_MIN,
        Math.min(startW+(startX-e.clientX),window.innerWidth-40)))+'px';
    };
    const up=()=>{
      bar.removeEventListener('pointermove',move);
      bar.removeEventListener('pointerup',up);
      bar.removeEventListener('pointercancel',up);
      document.body.classList.remove('splitting');
      rszSizes()['drawer']=Math.round(d.getBoundingClientRect().width);
      rszSave();
    };
    bar.addEventListener('pointermove',move);
    bar.addEventListener('pointerup',up);
    bar.addEventListener('pointercancel',up);
  };
  bar.ondblclick=()=>{ d.style.width=''; delete rszSizes()['drawer']; rszSave(); };
}

/* Was this press aimed at the browser's grip? The grip is painted by the box
   itself and hit-tested ahead of its own contents, exactly like a scrollbar, so
   a press on it names the BOX as its target even when a child is sitting under
   the corner. That is what tells a grab from a click on the last row. */
function rszAtGrip(el,ev){
  if(ev.target!==el)return false;
  const r=el.getBoundingClientRect();
  return ev.clientX>=r.right-RSZ_GRIP&&ev.clientY>=r.bottom-RSZ_GRIP;
}

//: The scroll box or dialog a press landed on the grip of, or null.
function rszTarget(ev){
  const t=ev.target;
  if(!t||!t.closest)return null;
  const el=t.closest(rszSel?rszSel+',.modal':'.modal');
  return el&&rszAtGrip(el,ev)?el:null;
}

function rszInit(){
  rszSel=rszSelectors();
  const paint=()=>{ rszApply(document.body); rszModal(); rszDrawer(); };

  /* One observer for the whole page rather than a call at the end of thirty
     render functions. Every screen here rebuilds by assigning `innerHTML`, so
     "a box appeared" is exactly a childList mutation, and folding a burst of
     them into one frame keeps the cost at a single query per repaint. */
  let queued=false;
  const bump=recs=>{
    let worth=false;
    for(const r of recs){
      if(r.type==='attributes'){ if(r.target.id==='modal')worth=true; }
      // 94a: an ELEMENT, not any node. A readout that rewrites its text - the
      // "= 8 turns" beside a recruit rate, on every click of its ▲ - adds a text
      // node, and taking that for a new box re-queried the whole page: 240-290 ms
      // a click on Tsardoms' militia barracks, 265,000 elements in the dialog.
      else for(const n of r.addedNodes){ if(n.nodeType===1){ worth=true; break; } }
      if(worth)break;
    }
    if(!worth||queued)return;
    queued=true;
    /* A timeout rather than `requestAnimationFrame`, which is the obvious choice
       and the wrong one: a window the OS considers occluded gets no frames at
       all, so a dialog opened behind another window came up with none of its
       boxes wired and stayed that way until something forced a repaint. This
       work is a query and a few style writes, not drawing, so it does not need
       to be in a frame to be right. */
    setTimeout(()=>{ queued=false; paint(); },0);
  };
  new MutationObserver(bump).observe(document.body,
    {childList:true,subtree:true,attributes:true,attributeFilter:['class']});

  /* The press has to pin the height BEFORE the browser starts its drag, or the
     `max-height` the box still carries caps that first drag and only the second
     one appears to work. Capture phase on mousedown is the last moment that is
     still true. */
  document.addEventListener('mousedown',ev=>{
    if(ev.button)return;
    const el=rszTarget(ev);
    if(!el)return;
    const r=el.getBoundingClientRect();
    if(el.id==='modal'){
      el.style.maxWidth='none'; el.style.maxHeight='none';
      el.style.width=Math.round(r.width)+'px';
      el.style.height=Math.round(r.height)+'px';
    }else rszPin(el,r.height);
    rszDragging=el;
  },true);

  document.addEventListener('mouseup',()=>{
    const el=rszDragging; rszDragging=null;
    if(!el)return;
    const r=el.getBoundingClientRect(), z=uiScaleNow()/100;      // measured on the screen, kept in the page's pixels
    if(el.id==='modal')rszSizes()[el.dataset.rszKey||'dlg:modal']=
      {w:Math.round(r.width/z),h:Math.round(r.height/z)};
    else rszSizes()[rszKey(el)]=Math.round(r.height/z);
    rszSave();
  },true);

  //: Double-click the grip for the size the stylesheet meant.
  document.addEventListener('dblclick',ev=>{
    const el=rszTarget(ev);
    if(!el)return;
    ev.preventDefault();
    if(el.id==='modal'){
      el.style.width=''; el.style.height=''; el.style.maxWidth=''; el.style.maxHeight='';
      delete rszSizes()[el.dataset.rszKey||'dlg:modal'];
      rszSave();
    }else rszReset(el);
  },true);

  paint();
}

/* Which cleanup dialog the toolbar's 🧹 button opens. One lookup rather than a
   chain of ifs at the click site, because every tab of BMDB mode that grows a
   cleaner adds a row here and nothing else. */
const cleanupFor=mode=>({bmdb:openCleanup, stratmap:openStratCleanup}[mode]
  || (()=>toast(tt('core.nothing_to_clean_up_on_this'))));

/* ---------- the Models Editor's tab strip ----------
   Sprites are the far-LOD half of a modeldb entry, so they are a tab of this
   editor rather than a module of their own - and 49 renamed the mode after what
   the strip already held: every model a mod ships, battle and campaign map
   alike, rather than the modeldb and its sprites. The strat map's own 3D
   browser moved here from the campaign map screen in the same phase, because
   this is where a mod's models are looked at. */
const BMDB_TABS=[{mode:'bmdb',label:tt('core.model_entries')},{mode:'sprites',label:tt('core.sprites')},
  {mode:'stratmap',label:tt('core.strat_models')},{mode:'casmodels',label:tt('core.cas_models')},
  {mode:'armory',label:tt('core.armory_studio')},{mode:'animtab',label:tt('animtab.title')},
  {mode:'mounttab',label:tt('mounttab.title')},
  {mode:'cards',label:tt('core.unit_cards')},{mode:'texconv',label:tt('texconv.title')}];
const bmdbTabsHtml=note=>`<div class="mftabs">${BMDB_TABS.filter(t=>!modeOff(modeDef(t.mode))).map(t=>
  `<button class="mftab${state.mode===t.mode?' on':''}" onclick="setAppMode('${t.mode}')"
    >${esc(t.label)}</button>`).join('')}${
  note?`<span class="count" style="margin-left:auto">${esc(note)}</span>`:''}${
  ['bmdb','stratmap'].includes(state.mode)&&!romeMod()?`<button class="mftab" onclick="openFactionModels()">${tt('charmodels.title')}</button>`:''}</div>`;
/* 93b: a screen switch is a real link to its `navUrl`, so a middle click, a
   Ctrl+click and the context menu's "Open in new tab" are the browser's own,
   and a plain left click still switches this tab in place. Space presses it as
   it pressed the button it was. */
function navPlain(e){
  return e.button===0&&!(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey);
}
function navLinkKey(e){
  if(e.key===' '){e.preventDefault();e.currentTarget.click();}
}
function navOpen(open){
  // the menu's links name the mod on show, which may have changed since
  if(open)navModes.querySelectorAll('.navitem').forEach(a=>{a.href=navUrl({mode:a.dataset.mode});});
  navMenu.classList.toggle('open',open);
  navBack.classList.toggle('open',open);
  navMenu.setAttribute('aria-hidden',open?'false':'true');
}
// NB: not "setMode" - the composer already owns that name (its new/base/replace
// switch), and function declarations hoist, so the later one would silently win.
// The second parameter this used to take - "the Back button coming the other
// way, so nothing new goes onto the trail" - is `navGoing` now, because walking
// the trail is no longer the only thing that must not record a step: navGo's
// own setAppMode must not either.
function setAppMode(id){
  navOpen(false);
  if(id===state.mode)return;
  /* Shut what was stacked on the screen being left. A dialog used to survive a
     mode switch made from the menu and sit over whatever came next; nobody had
     to look at that for long, because the dialog filled the window and the ✕
     was where it always is. The crumb bar is under it, so it is worth the one
     line: this is the same call the Back button has always made. */
  navShut();
  // A switch that navGo is already driving is that move, not a second one: it
  // recorded the route WITH its record ("Buildings · hinterland_castles"), and
  // this would file a thinner copy of it right behind.
  if(!navGoing)navPush({mode:id});
  activity('opened',tt('core.mod',{x:modeDef(id).name,src:state.src||tt('common.none')}));
  state.mode=id;applyMode(true);
}
// keeps the header label and the menu's highlighted row honest - called from
// applyMode so every way of switching (menu, pack mount, building hop) lands here
// A sub-mode has no row of its own in the menu, so its HOST row lights up.
const MODE_HOST={texconv:'bmdb',animtab:'bmdb',mounttab:'bmdb',sprites:'bmdb',stratmap:'bmdb',casmodels:'bmdb',armory:'bmdb',cards:'bmdb',traits:'minor',
  ancillaries:'minor',factions:'minor',strings:'minor',cultures:'minor',
  soundbanks:'sounds',soundscripts:'sounds'};
function syncNav(){
  const d=modeDef(state.mode), host=MODE_HOST[state.mode]||state.mode;
  navCur.textContent=d.icon+' '+d.name;
  document.querySelectorAll('#navModes .navitem').forEach(b=>
    b.classList.toggle('on',b.dataset.mode===host));
}

/* ---------- a route, the address of one, and the trail of them ----------

   A ROUTE is `{mode, name?, tab?, rel?, line?, key?}`: one object naming a
   screen and, where that screen has records, the record inside it. Nothing here
   invented the shape - it is exactly what `health.py` already hangs on every
   finding as `open`, because a Health row was the first thing in this tool that
   had to name a place it was not at. Three things read it now, and they are
   deliberately one piece of knowledge rather than three:

     navGo(r)     go there, in this tab
     navUrl(r)    the ADDRESS of there, so a link to it can be a real <a href>
     init()       reads one back out of `?go=` when a tab opens straight on it

   **Middle click is handled nowhere below, and that is the point.** A middle
   click on an anchor with a real href opens a new tab without asking any
   JavaScript - it is not even a `click` event. So the whole of "open this in a
   new tab" is: make the link an anchor, give it an href, and intercept only the
   plain left button. Ctrl-click, shift-click and the context menu's "Open link
   in new tab" all come free with it. `?mod=&edit=` and `?building=` were the
   first two of these addresses, hand-rolled one screen at a time; `?go=` is the
   same idea with the screen named rather than guessed from which key is there.

   The TRAIL is where those routes have taken you. It is a list with a finger in
   it rather than a stack, which is the difference between Back and Back AND
   FORWARD: stepping back moves the finger instead of throwing the entry away,
   so the way you came is still in front of you to walk along again. Each entry
   also remembers WHERE IN the screen you were, taken as you leave it. A
   screen's own filters already survive the trip - every module caches its state
   per mod and repaints from that, so Health comes back with its Notes tick and
   its source filter where they were - and what does not survive is the scroll,
   because the repaint replaces the markup. That is what `place` carries. Open a
   health finding, fix the file, come back: the row you left from is under the
   cursor rather than a thousand rows above it.

   The browser's own Back button walks this trail (see NAV_LAYERS). Its Forward
   button cannot, and the two arrows in the bar are the only forward there is: a
   Back press reaches us at all by spending a spare history entry pushed AHEAD
   of the page, so there is deliberately nothing ahead for Forward to land on. */

const NAV_KEYS = ['name', 'tab', 'rel', 'line', 'key', 'campaign', 'faction'];
//: The same ceiling the old mode-only trail carried: a session wanders, and
//: twenty-four steps back is already further than anybody presses.
const NAV_MAX = 24;
//: How many of the trail the bar shows at once. Older ones fold behind a `…`.
const NAV_CRUMBS = 5;

function navUrl(r, mod){
  const q=new URLSearchParams(), m=mod||state.src;
  if(m)q.set('mod',m);
  q.set('go',(r&&r.mode)||'home');
  NAV_KEYS.forEach(k=>{const v=r&&r[k]; if(v!=null&&v!=='')q.set(k,String(v));});
  return '/?'+q.toString();
}
function navFromQs(qs){
  const r={mode:qs.get('go')||'home'};
  NAV_KEYS.forEach(k=>{const v=qs.get(k); if(v)r[k]=v;});
  return r;
}
//: What a crumb, a tooltip and a title call a route.
function navLabel(r){
  const what=(r&&(r.name||r.key||r.rel))||'';
  return modeDef((r&&r.mode)||'home').name+(what?' · '+what:'');
}

/* One link, drawn one way. `label` is markup and is NOT escaped (a row puts an
   arrow in it); everything else here is. */
function navLinkHtml(r, label, cls, title){
  return `<a href="${esc(navUrl(r))}" data-nav="${esc(JSON.stringify(r))}"${cls?` class="${esc(cls)}"`:''}${title?` title="${esc(title)}"`:''}>${label}</a>`;
}
/* Wired once, delegated, so a repaint never has to re-attach anything. A plain
   left click is ours and is cancelled; every other button and every modifier is
   handed straight back to the browser, which is what makes ctrl-click and "open
   link in new tab" behave here the way they do everywhere else. */
function navLinkWire(){
  document.addEventListener('click',ev=>{
    if(ev.defaultPrevented||ev.button!==0||ev.metaKey||ev.ctrlKey||ev.shiftKey||ev.altKey)return;
    const a=ev.target&&ev.target.closest&&ev.target.closest('a[data-nav],a[data-crumb]');
    if(!a)return;
    ev.preventDefault();
    if(a.dataset.crumb!=null)return void navSeat(+a.dataset.crumb);
    try{ navGo(JSON.parse(a.dataset.nav)); }catch(e){}
  });
}

/* A screen loads its own list when it is shown, so a record is opened once that
   list has arrived FOR THIS MOD. This waits for it rather than guessing a
   delay, and gives up quietly after a while: landing on the right screen with
   the record unpicked is still most of the way there. (It was `hlWhen` in
   health.js until routes stopped being a Health-only idea.) */
function navWhen(ready, then, tries=80){
  let ok=false;
  try{ ok=!!ready(); }catch(e){ ok=false; }
  if(ok){ try{ then(); }catch(e){} return; }
  if(tries>0)setTimeout(()=>navWhen(ready,then,tries-1),150);
}
const navLoaded=key=>()=>state[key]&&state[key].mod===state.src;

//: >0 while navGo or navSeat is driving, so the setAppMode inside them does not
//: record a second, thinner entry for the move they are already recording.
let navGoing=0;

/* Go where a route points, in this tab. This was the second half of `hlOpen`
   and moved here whole, so a Health row, a `?go=` address, a crumb and the ←
   button all arrive by one road. A mode with no record to pick is a setAppMode
   and nothing else. */
function navGo(r){
  const o=r||{}, name=o.name||'';
  if(!navGoing)navShut();
  if(!navGoing)navPush(o);
  navGoing++;
  try{
    if(o.mode==='minor'){
      minorGo(o.tab||'rebels');
      if(name)navWhen(()=>state.mf&&state.mf.mod===state.src&&state.mf.tab===o.tab,
                      ()=>mfOpen(name));
      return;
    }
    if(o.mode==='edit')return void(name?openEditor(name):setAppMode('edit'));
    // a file with no editor of its own opens as text, at the line
    if(o.mode==='rawtext'&&o.rel)return void rtOpen(o.rel,+o.line||0);
    setAppMode(o.mode);
    // 130e: a unit's card made in the card maker, the unit loaded
    if(o.mode==='cards'&&name){
      state.cgSrc='unit'; cardsSub('generate');
      // the mod's unit list can take most of a minute on a cold start
      return void navWhen(()=>CG_UNIT.units&&CG_UNIT.units.mod===state.src,()=>cgUnitLoad(name),400);
    }
    if(o.mode==='buildings'&&name)
      return void navWhen(()=>state.bld&&state.bld.mod===state.src&&state.bld.ov,
                          ()=>openBuilding(name));
    if(o.mode==='campmap')
      return void navWhen(()=>state.cmap&&state.cmap.mod===state.src,()=>{
        if(o.faction && name) return void cmMapCharacter(o);
        cchkOpen();
        if(!state.cchk.open)cchkToggle();
        if(o.key)navWhen(()=>state.cchk&&state.cchk.rep,()=>cchkGoKey(o.key));
      });
    if(!name)return;
    // built here and not at the top of the file: every one of these lives in a
    // module loaded AFTER this one, and a top-level const would read the names
    // before they exist.
    const open={traits:['tr',trOpen], ancillaries:['an',anOpen], guilds:['gu',guOpen],
                factions:['fac',facOpen], cultures:['mf',mfOpen],
                campdb:['cdb',cdbOpen], settlemech:['smx',smxOpen],
                factionsites:['fsx',fsxOpen], sidefiles:['sdx',sdxOpen], banners:['bnx',bnxOpen],
                heroabilities:['hax',haxOpen], areaeffects:['aex',aexOpen],
                walls:['wlx',wlxOpen], characters:['chx',chxOpen],
                // 69: a character's models open on their own screens
                stratmap:['stm',openStratEntry], bmdb:['bmdb',openBmdbEntry]}[o.mode];
    if(open)navWhen(navLoaded(open[0]),()=>open[1](name));
  }finally{ navGoing--; }
}

/* ---- the trail itself ----
   `list` is every place visited, oldest first; `i` is the finger. */
const navAt=()=>state.trail.list[state.trail.i]||null;
const navCan=d=>{const t=state.trail, j=t.i+d; return j>=0&&j<t.list.length;};

//: Where you are IN the screen you are leaving. Its own filters look after
//: themselves; the scroll is what a repaint throws away.
const navPlace=()=>({scroll:(typeof main!=='undefined'&&main&&main.scrollTop)||0});

/* Repaint a dialog or panel without losing where any list inside it was
   scrolled to. Every scrolled element under `root` (and `root` itself) is
   remembered by its id, or by its class and position among elements with the
   same class, and put back once `paint` has rebuilt the markup. Used where a
   tick box redraws the whole dialog (Unit Transfer's battle-model entries). */
function holdScroll(root, paint){
  if(!root) return paint();
  const keyOf = el => el.id ? '#' + el.id : (el.className ? '.' + String(el.className) : '');
  const seen = {}, saved = [];
  const walk = el => {
    const k = keyOf(el);
    if(k){ const n = seen[k] = (seen[k] || 0) + 1; if(el.scrollTop > 0) saved.push([k, n, el.scrollTop]); }
  };
  walk(root); root.querySelectorAll('*').forEach(walk);
  const page = document.scrollingElement ? document.scrollingElement.scrollTop : 0;
  const out = paint();
  const put = () => {
    const now = {}, at = {};
    const scan = el => { const k = keyOf(el); if(k){ const n = now[k] = (now[k] || 0) + 1; at[k + '|' + n] = el; } };
    scan(root); root.querySelectorAll('*').forEach(scan);
    for(const [k, n, top] of saved){ const el = at[k + '|' + n]; if(el) el.scrollTop = top; }
    if(document.scrollingElement && document.scrollingElement.scrollTop !== page) document.scrollingElement.scrollTop = page;
  };
  put();
  if(out && typeof out.then === 'function') out.then(put, put);
  return out;
}

/* Put a place back, once there is a screen tall enough to hold it. The repaint
   can be a fetch away, so this keeps trying for a few seconds and then lets go:
   landing at the top of the right screen is not a failure worth a message. */
function navSeatPlace(p, tries=40){
  if(!p||!p.scroll||typeof main==='undefined'||!main)return;
  main.scrollTop=p.scroll;
  if(Math.abs(main.scrollTop-p.scroll)<2||tries<=0)return;
  setTimeout(()=>navSeatPlace(p,tries-1),80);
}

/* A move FORWARDS: remember where the screen being left was, drop whatever was
   ahead of the finger (a new move is a new branch, the way a browser's is), and
   add this one. */
function navPush(route){
  const t=state.trail, cur=navAt();
  if(cur)cur.place=navPlace();
  t.list.length=t.i+1;
  t.list.push({route:Object.assign({},route), label:navLabel(route), place:null});
  if(t.list.length>NAV_MAX)t.list.shift();
  t.i=t.list.length-1;
  navCrumbs();
}
//: Back or forward by `d`. Nothing is added: the finger moves along what is there.
const navStep=d=>navSeat(state.trail.i+d);
function navSeat(j){
  const t=state.trail;
  if(j<0||j>=t.list.length||j===t.i)return false;
  const cur=navAt();
  if(cur)cur.place=navPlace();
  t.i=j;
  const e=t.list[j];
  navGoing++;
  try{ navGo(e.route); }finally{ navGoing--; }
  navSeatPlace(e.place);
  navCrumbs();
  return true;
}

/* The bar under the header: ← →, then the trail as links. Each crumb is an
   anchor with a real href, so middle-clicking one opens that screen in a new
   tab; left-clicking it walks the trail already here instead of starting a new
   one. The ones ahead of the finger stay on show, greyed: that is what tells
   you Forward has somewhere to go. */
function navCrumbs(){
  const bar=document.getElementById('crumbs');
  if(!bar)return;
  const t=state.trail, from=Math.max(0,t.i-NAV_CRUMBS+1);
  const arrow=(d,ch)=>`<button class="crbtn" data-step="${d}" ${navCan(d)?'':'disabled'}
    title="${esc(navCan(d)?tt(d<0?'core.crumb_back_to':'core.crumb_forward_to',{label:t.list[t.i+d].label})
                 :tt(d<0?'core.crumb_nothing_back':'core.crumb_nothing_forward'))}">${ch}</button>`;
  const links=t.list.slice(from).map((e,n)=>{
    const j=from+n;
    return `<a class="crumb${j===t.i?' on':j>t.i?' ahead':''}" href="${esc(navUrl(e.route))}"
      data-crumb="${j}" title="${esc(e.label)}${j>t.i?tt('core.ahead_of_here'):''}">${esc(e.label)}</a>`;
  }).join('<span class="crsep">›</span>');
  bar.innerHTML=arrow(-1,'←')+arrow(1,'→')
    +`<div class="crlist">${from?'<span class="crsep">…</span>':''}${links}</div>`;
  bar.querySelectorAll('.crbtn').forEach(b=>b.onclick=()=>navStep(+b.dataset.step));
  const l=bar.querySelector('.crlist');
  if(l)l.scrollLeft=l.scrollWidth;       // where you ARE is the end of the trail
}

// the menu's modules, again whenever the beta features are switched
function navModesPaint(){
  navModes.innerHTML=menuModes().map(m=>`<a class="navitem" role="button" data-mode="${m.id}"
      href="${esc(navUrl({mode:m.id}))}">
      <span class="ic">${m.icon}</span>
      <span><span class="nm">${esc(m.name)}</span><span class="hint">${esc(m.hint)}</span></span>
    </a>`).join('');
  navModes.querySelectorAll('.navitem').forEach(b=>{
    b.onclick=e=>{if(!navPlain(e))return; e.preventDefault(); setAppMode(b.dataset.mode);};
    b.onkeydown=navLinkKey;});
}
/* The page without a mouse, and read aloud. What is clicked but is no <button> (a
   unit's card, a heading that folds) says role="button" and is pressed with Enter or
   Space. The shared dialog is named by its own heading, takes the keyboard when it
   opens and gives it back when it shuts; it is opened from dozens of places by its
   class, so the class is what is watched. */
function wireKeyboard(){
  document.addEventListener('keydown',e=>{
    if((e.key==='Enter'||e.key===' ')&&e.target.matches&&e.target.matches('[role=button]:not(button)')){
      e.preventDefault(); e.target.click(); }});
  const box=document.getElementById('modal');
  const name=()=>{const h=box.querySelector('h2,h3');
    if(h)box.setAttribute('aria-label',h.textContent.trim()); else box.removeAttribute('aria-label');};
  new MutationObserver(name).observe(box,{childList:true});     // "Loading…" turns into the unit
  let open=false,from=null;
  new MutationObserver(()=>{
    const now=overlay.classList.contains('open');
    if(now===open)return;
    open=now;
    if(!open){ if(from&&from.isConnected)from.focus({preventScroll:true}); from=null; return; }
    if(box.contains(document.activeElement))return;      // the dialog chose a field itself
    from=document.activeElement; box.focus({preventScroll:true});
  }).observe(overlay,{attributes:true,attributeFilter:['class']});
}
function wire(){
  wireKeyboard();
  wireFilterFolds();
  navLinkWire();
  navModesPaint();
  navBtn.onclick=()=>navOpen(!navMenu.classList.contains('open'));
  navBack.onclick=()=>navOpen(false);
  creditsBtn.onclick=()=>{navOpen(false);openCredits();};
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&navMenu.classList.contains('open'))navOpen(false);});
  newUnitBtn.onclick=openNewUnitPicker;
  tidyEduBtn.onclick=openEduTidy;
  document.getElementById("unitSheetsBtn").onclick=unitSheetsOpen;
  // Picking the mod that's already on the other side swaps the pair rather than
  // leaving a pointless A -> A: with A -> B, choosing A as the dest gives B -> A.
  srcSel.onchange=async e=>{
    const v=e.target.value;
    // 21: the raw editor's box is the only copy of its edits - ask before the
    // pick is taken, so saying no leaves everything where it was
    if(v!==state.src&&state.rt&&state.rt.dirty&&!confirm(tt('core.leave_without_saving',{rel:state.rt.rel}))){srcSel.value=state.src;return;}
    if(v!==state.src)
      activity(tt('core.picked_mod'),tt('core.was',{mode:state.mode==='transfer'?tt('core.source'):'',x:v,src:state.src}));
    // A ticked pile belongs to the mod it was ticked in - carrying it to another
    // mod would transfer whatever happens to share a type name over there.
    if(v!==state.src)clearSelection();
    // Edit / bmdb mode works on a single mod, so both sides follow the picker.
    if(state.mode!=='transfer'){state.src=state.dst=v;dstSel.value=v;state.destData=null;
      state.cfg={};state.bmdb=null;state.snd=null;state.destSnd=null;state.str=null;
      state.tr=null;state.an=null;state.mf=null;state.fac=null;state.fau=null;
      state.gu=null;state.cdb=null;state.smx=null;state.fsx=null;state.sdx=null;state.bnx=null;state.hax=null;state.aex=null;state.wlx=null;state.chx=null;state.sbk=null;
      state.bld=null;state.bldReturn=null;state.rt=null;
      // the mirrored destination is not the user's transfer pick - don't save it
      await api.post('/api/settings',{last_source:v,last_dest:state.xferDst||v});return loadSource();}
    if(v===state.dst){state.dst=state.xferDst=state.src;dstSel.value=state.dst;state.destData=null;}
    state.src=v;srcSel.value=v;state.cfg={};
    await api.post('/api/settings',{last_source:state.src,last_dest:state.dst});
    loadSource();};
  dstSel.onchange=async e=>{
    const v=e.target.value;
    if(v!==state.dst)activity(tt('core.picked_mod'),tt('core.destination_was',{x:v,dst:state.dst}));
    const srcChanged=(v===state.src);
    if(srcChanged){state.src=state.dst;srcSel.value=state.src;clearSelection();}
    state.dst=state.xferDst=v;dstSel.value=v;state.destData=null;state.destSnd=null;state.cfg={};
    await api.post('/api/settings',{last_source:state.src,last_dest:state.dst});
    if(srcChanged)loadSource();};
  // Strings filters on the SERVER (its biggest archive is 20 757 rows), so its
  // search is a debounced fetch rather than a repaint of what is already here.
  search.oninput=()=>{
    if(state.mode==='strings')return strSearch();
    // 47a: the list is what a search narrows; the pane holds unsaved typing
    if((state.mode==='soundbanks'||state.mode==='soundscripts')&&state.sbk&&document.getElementById('sbkList'))
      return void(document.getElementById('sbkList').innerHTML=sbkListHtml());
    render();};
  mercOnly.onchange=filtersChanged; groupBy.onchange=filtersChanged; sharedCards.onchange=filtersChanged;
  // rebuilds the faction list (its A→Z changes) but keeps whatever is ticked
  facSort.onchange=()=>{state.settings.faction_sort=facSort.value;
    api.post('/api/settings',{faction_sort:facSort.value});
    if(state.data)buildFilter('factionFilter',state.data.factions,'faction',true);
    render();};
  document.querySelectorAll('.era').forEach(cb=>cb.onchange=()=>{cb.checked?state.sel.era.add(cb.value):state.sel.era.delete(cb.value);filtersChanged();});
  settingsBtn.onclick=openSettings;
  topFoldBtn.onclick=()=>topFold(true); topOpenBtn.onclick=()=>topFold(false);
  topKofi.innerHTML=socialLinks();
  // …but not `logBtn.onclick=openLog`: a handler is called WITH the click,
  // and openLog's first argument is the mode to filter by. That filter
  // matched nothing, so the header's own button opened an empty log.
  logBtn.onclick=()=>openLog();
  reportBtn.onclick=()=>reportOpen(state.mode);
  selBtn.onclick=toggleSelMode; batchBtn.onclick=openBatch; clearSelBtn.onclick=clearSelection;
  selShownBtn.onclick=ufSelectShown; ufClearBtn.onclick=ufClear;
  deleteSelectedBtn.onclick=edBatchDeleteDialog;
  bulkStatsBtn.onclick=bsOpen;
  packBtn.onclick=()=>packExport([...state.selected]); importPackBtn.onclick=packImport;
  unusedUnitsBtn.onclick=openUnusedUnits;
  unrecruitableUnitsBtn.onclick=openUnrecruitableUnits;
  document.getElementById('lookalikeBtn').onclick=openLookalike;
  document.getElementById('marksBtn').onclick=openMarks;
  cleanBtn.onclick=()=>cleanupFor(state.mode)(); unusedOnly.onchange=render;
  ownBtn.onclick=()=>openOwnership('units'); allFacBtn.onclick=()=>openOwnership('all');
  sndBtn.onclick=sndApply;
  backBldBtn.onclick=backToBuilding;
  /* Click the backdrop to close - but only a click that BEGAN on the backdrop.

     A `click` is dispatched on the nearest ancestor the mousedown and the mouseup
     still share, so if anything replaces the markup under the pointer between
     the two halves of one press, the click lands on #overlay and the dialog
     shuts. Several dialogs here re-render on `input` and on `change`, which
     makes that a real sequence: press inside a box, the box is rebuilt under the
     finger, release - and the window the user was typing in disappears. Whether
     it happens at all depends on how long the re-render takes, which is why it
     shows up on one machine and not another.

     Remembering where the press started costs one field and closes the hole:
     a click whose mousedown was inside the dialog is not a click on the
     backdrop, whatever the DOM did in between. */
  let overlayDown=false;
  overlay.addEventListener('mousedown',e=>{overlayDown=(e.target.id==='overlay');});
  overlay.onclick=e=>{if(e.target.id==='overlay'&&overlayDown)closeModal();};
  uiBackWire();
  rszInit();
}
/* ---------- mode switching ---------- */
// Edit and bmdb modes work on ONE mod in place, so the destination always mirrors
// the source: that also lets the "new unit" flow reuse the transfer engine with
// source == dest.
function applyMode(persist){
  fetchBarHide();
  syncNav();
  const one=state.mode!=='transfer', edit=state.mode==='edit', bm=state.mode==='bmdb',
        snd=state.mode==='sounds', sbk=state.mode==='soundbanks'||state.mode==='soundscripts', spr=state.mode==='sprites', bld=state.mode==='buildings',
        str=state.mode==='strings', trt=state.mode==='traits',
        anc=state.mode==='ancillaries', mnr=state.mode==='minor'||state.mode==='cultures',
        gld=state.mode==='guilds', cdb=state.mode==='campdb'||state.mode==='scripts'||state.mode==='settlemech'||state.mode==='factionsites'||state.mode==='sidefiles'||state.mode==='banners'||state.mode==='heroabilities'||state.mode==='areaeffects'||state.mode==='walls'||state.mode==='characters',
        fac=state.mode==='factions',
        raw=state.mode==='rawtext',
        // whole-mod screens with no unit list: My changes (52) and Health (54)
        own=state.mode==='changes'||state.mode==='health'||state.mode==='sheets'||state.mode==='packfiles',
        home=state.mode==='home';
  // Home is the one screen that is ABOUT the mods, so it does not sit under a
  // mod picker: every card carries its own.
  document.getElementById('srcLbl').style.display=home?'none':'';
  srcSel.style.display=home?'none':'';
  document.getElementById('srcLbl').textContent=one?tt('core.mod_2'):tt('common.from');
  document.getElementById('dstWrap').style.display=(one||home)?'none':'';
  // The map has nothing to search until 16g brings the query engine, and an
  // input that does nothing is worse than no input.
  search.style.display=(home||state.mode==='campmap'||state.mode==='changes'||state.mode==='health'||state.mode==='packfiles'
    ||state.mode==='casmodels'||state.mode==='armory'||state.mode==='texconv'||state.mode==='animtab'||state.mode==='mounttab')?'none':'';
  selBtn.style.display=(!one||edit)?'inline-block':'none';
  selShownBtn.style.display=((!one||edit)&&state.selMode)?'inline-block':'none';
  batchBtn.style.display=(!one&&state.selMode)?'inline-block':'none';
  deleteSelectedBtn.style.display=bulkStatsBtn.style.display=(edit&&state.selMode&&state.selected.size)?'inline-block':'none';
  clearSelBtn.style.display=((!one||edit)&&state.selMode&&state.selected.size)?'inline-block':'none';
  // A pack is made from the SOURCE mod and imported into the destination, so
  // both live in transfer mode - which is also the only mode where "the other
  // mod" is a thing at all.
  packBtn.style.display=(!one&&state.selMode&&state.selected.size)?'inline-block':'none';
  importPackBtn.style.display=one?'none':'inline-block';
  newUnitBtn.style.display=edit?'inline-block':'none';
  unusedUnitsBtn.style.display=edit?'inline-block':'none';
  unrecruitableUnitsBtn.style.display=edit?'inline-block':'none';
  document.getElementById('lookalikeBtn').style.display=edit?'inline-block':'none';
  mkButton();
  tidyEduBtn.style.display=edit?'inline-block':'none';
  document.getElementById('unitSheetsBtn').style.display=(edit||bld)?'inline-block':'none';
  const stm=state.mode==='stratmap', crd=state.mode==='cards', cas=state.mode==='casmodels'||state.mode==='armory'||state.mode==='texconv'||state.mode==='animtab'||state.mode==='mounttab',
        cmp=state.mode==='campmap';
  cleanBtn.style.display=(bm||stm)?'inline-block':'none';
  // the two faction-record fixers are about the modeldb itself, so they belong
  // to the Model entries tab and nowhere else
  ownBtn.style.display=allFacBtn.style.display=bm?'inline-block':'none';
  romeButtons();
  if(bm||stm)cleanBtn.textContent=bm?tt('core.clean_up_bmdb'):tt('core.clean_up_strat_map');
  sndBtn.style.display=snd?'inline-block':'none';
  unusedWrap.style.display=(bm||stm)?'inline-flex':'none';
  sharedCards.parentElement.style.display=
    (bm||snd||sbk||spr||bld||str||trt||anc||gld||cdb||mnr||fac||raw||home||stm||cas||crd||cmp||own)?'none':'inline-flex';
  mercOnly.parentElement.style.display=sharedCards.parentElement.style.display;
  // these bring their own filters - the sidebar's faction/era ones say nothing
  // about a voice entry, and nothing at all about a modeldb record or a sprite
  document.getElementById('unitFilters').style.display=
    (bm||snd||sbk||spr||bld||str||trt||anc||gld||cdb||mnr||fac||raw||home||stm||cas||crd||cmp||own)?'none':'';
  document.getElementById('bldFilters').style.display=bld?'':'none';
  // Only offered while the unit editor is what you'd be going back FROM: in
  // buildings mode the building is already on screen.
  backBldBtn.style.display=(edit&&state.bldReturn)?'inline-block':'none';
  if(state.bldReturn)backBldBtn.textContent=tt('core.back_to',{label:state.bldReturn.label});
  search.placeholder=bm?tt('core.search_entries'):stm?tt('core.search_strat_models')
                    :crd?tt('core.search_units_and_cards')
                    :snd?tt('core.search_units'):sbk?tt('core.search_blocks_and_samples'):spr?tt('core.search_models')
                    :bld?tt('core.search_buildings'):str?tt('core.search_tags_and_text')
                    :trt?tt('core.search_traits')
                    :anc?tt('core.search_ancillaries_and_types')
                    :gld?tt('core.search_guilds')
                    :cdb?tt('core.search_tags_and_notes')
                    :mnr?tt('core.search_this_file')
                    :fac?tt('core.search_factions')
                    :raw?tt('core.search_file_names'):tt('core.search');
  document.title=tt('core.page_title',{mode:modeDef(state.mode).name});
  if(one&&!edit&&state.selMode)toggleSelMode();
  // A single-mod mode mirrors the destination onto the source, but the pick the
  // user made in Transfer is remembered rather than overwritten - both in
  // `xferDst` and in the persisted setting, so neither this switch nor the next
  // run turns the transfer pair into A -> A. Transfer never shows A -> A anyway
  // (that is what Edit's "new unit from this one" is for), so coming back to it
  // with nothing to restore falls through to any other mod, same as a first run.
  if(one){
    if(state.dst!==state.src){state.xferDst=state.dst;
      state.dst=state.src;dstSel.value=state.src;state.destData=null;}
  }else if(state.dst===state.src&&state.mods.length>1){
    const want=state.xferDst&&state.xferDst!==state.src
      &&state.mods.some(m=>m.name===state.xferDst)
        ? state.xferDst : state.mods.find(m=>m.name!==state.src).name;
    state.dst=state.xferDst=want;dstSel.value=want;state.destData=null;state.destSnd=null;
  }
  if(persist)api.post('/api/settings',
    {mode:state.mode,last_dest:one?(state.xferDst||state.dst):state.dst});
  render();
  // 49: a docked 3D viewer whose host the new screen wrote over. There are two
  // of them now - the BMDB browser's and the Strat map's - and leaving either
  // mode left a WebGL context and an animation loop drawing to an element that
  // is no longer on the page. Here rather than in each mode's own teardown
  // because it is the mode SWITCH that orphans it, and `render()` has just put
  // back every host that is still real.
  if(typeof v3DropOrphan === 'function') v3DropOrphan();
  // M18: and the campaign map's own scene, for exactly the same reason. It is
  // a third context on the same page with the same way of being orphaned.
  if(typeof cm3DropOrphan === 'function') cm3DropOrphan();
}

// Leaving select mode keeps WHAT was ticked - you step out to look at a unit in
// the drawer, or to change a filter, and coming back to an empty pile after
// ticking twenty units was the worst way to lose work here. Only the highlight
// goes (a ticked card outside select mode just looks broken); ✕ Clear, switching
// source mod, and a finished transfer are what actually empty it.
function toggleSelMode(){state.selMode=!state.selMode;document.body.classList.toggle('selmode',state.selMode);
  selBtn.classList.toggle('on',state.selMode);
  paintSelection();
  batchBtn.style.display=(state.mode==='transfer'&&state.selMode)?'inline-block':'none';
  updateBatchBtn();}
function clearSelection(){state.selected.clear();paintSelection();updateBatchBtn();}
// every card of every selected unit, since one unit can render under several groups
function paintSelection(){main.querySelectorAll('.card').forEach(c=>
  c.classList.toggle('sel',state.selMode&&state.selected.has(c.dataset.type)));}
function updateBatchBtn(){batchBtn.textContent=tt('core.transfer_selected',{selected_n:state.selected.size});batchBtn.disabled=state.selected.size===0;
  selShownBtn.style.display=state.selMode?'inline-block':'none';
  const on=state.selMode&&state.selected.size?'inline-block':'none';
  clearSelBtn.style.display=on;
  packBtn.style.display=state.mode==='transfer'?on:'none';
  packBtn.textContent=tt('core.export_pack',{selected_n:state.selected.size});
  deleteSelectedBtn.style.display=bulkStatsBtn.style.display=state.mode==='edit'?on:'none';
  bulkStatsBtn.textContent=tt('core.bulk_stats',{selected_n:state.selected.size});
  deleteSelectedBtn.textContent=tt('core.delete_selected',{selected_n:state.selected.size});}

function unitMatches(u){
  const qq=search.value.trim().toLowerCase();
  if(qq&&!(u.name.toLowerCase().includes(qq)||u.type.toLowerCase().includes(qq)||u.dictionary.toLowerCase().includes(qq)))return false;
  if(mercOnly.checked&&!u.mercenary)return false;
  const S=state.sel;
  if(S.faction.size&&!u.ownership.some(f=>S.faction.has(f)))return false;
  if(S.category.size&&!S.category.has(u.kind))return false;
  if(S.class.size&&!S.class.has(u.class))return false;
  if(S.era.size&&![...S.era].some(e=>(u.eras[e]||[]).length>0))return false;
  return ufMatches(u);
}
/* Every workspace is loaded asynchronously and the mode picker does not wait for
   it, so a read that takes a while - a 6000-entry modeldb, a whole voice bank,
   the first units load of a big mod - can come back after you have already moved
   on. Whoever started a load has to check it is still the one on screen before
   painting, or the new mode ends up wearing the old workspace's content (the
   toolbar and title switch, the body does not). `renderBuildings` has always
   done this; `stale()` is that same check for the rest. */
function stale(mode,mod){return state.mode!==mode||(mod!==undefined&&mod!==state.src);}
function render(){
  if(typeof trViewBarPaint==='function')trViewBarPaint();
  if(state.mode==='home')return renderHome();
  if(state.mode==='bmdb')return renderBmdb();
  if(state.mode==='sounds')return renderSounds();
  if(state.mode==='sheets')return (typeof USHEET!=='undefined'&&USHEET&&USHEET.mod===state.src)?unitSheetsPaint():unitSheetsOpen();
  if(state.mode==='soundbanks'||state.mode==='soundscripts')return renderSoundBanks();
  if(state.mode==='sprites')return renderSprites();
  if(state.mode==='texconv')return renderTexConv();
  if(state.mode==='animtab')return renderAnimTab();
  if(state.mode==='mounttab')return renderMountTab();
  if(state.mode==='stratmap')return state.stm?renderStratmap():loadStratmap();
  if(state.mode==='casmodels')return renderCasModels();
  if(state.mode==='armory')return renderArmory();
  if(state.mode==='cards')return cardsSubNow()==='generate'?renderCardGen():cardsSubNow()==='art'?renderArtBrowse()
    :state.cards?renderCards():loadCards();
  if(state.mode==='campmap')return state.cmap?renderCampmap():loadCampmap();
  if(state.mode==='buildings')return renderBuildings();
  if(state.mode==='strings')return state.str?renderStrings():loadStrings();
  if(state.mode==='traits')return state.tr?renderTraits():loadTraits();
  if(state.mode==='ancillaries')return state.an?renderAncillaries():loadAncillaries();
  if(state.mode==='guilds')return state.gu?renderGuilds():loadGuilds();
  if(state.mode==='campdb')return state.cdb?renderCampDb():loadCampDb();
  if(state.mode==='scripts')return state.sx?renderScripts():loadScripts();
  if(state.mode==='settlemech')return state.smx?renderSettleMech():loadSettleMech();
  if(state.mode==='factionsites')return state.fsx?renderFactionSites():loadFactionSites();
  if(state.mode==='sidefiles')return state.sdx?renderSideFiles():loadSideFiles();
  if(state.mode==='banners')return state.bnx?renderBanners():loadBanners();
  if(state.mode==='heroabilities')return state.hax?renderHeroAbilities():loadHeroAbilities();
  if(state.mode==='areaeffects')return state.aex?renderAreaEffects():loadAreaEffects();
  if(state.mode==='walls')return state.wlx?renderWalls():loadWalls();
  if(state.mode==='characters')return state.chx?renderCharacters():loadCharacters();
  if(state.mode==='minor')return state.mf?renderMinor():loadMinor();
  if(state.mode==='cultures')return renderCultures();
  if(state.mode==='factions')return state.fac?renderFactions():loadFactions();
  if(state.mode==='rawtext')return renderRawtext();
  if(state.mode==='changes')return renderChanges();
  if(state.mode==='health')return renderHealth();
  if(state.mode==='packfiles')return renderPackFiles();
  // the source's model entries or mounts as tiles, not its units (trgallery.js)
  if(typeof trGalOn==='function'&&trGalOn())return trGalRender();
  // the unit list is still loading, or its load failed - which are different
  // things and must not look the same, or a mod that cannot be read presents as
  // one that is taking a long time
  if(!state.data){
    const f=state.loadError;
    main.innerHTML=(f&&f.mod===state.src)?unitListFailedHtml(f.mod,f.why)
      :`<div class="empty">${tt('core.loading_2')} `+esc(state.src)+'…</div>';
    return;}
  const units=state.data.units.filter(unitMatches);
  count.textContent=`${units.length}/${state.data.units.length}`;
  const gb=groupBy.value;
  if(!units.length){main.innerHTML=`<div class="empty">${tt('common.no_units_match')}</div>`;return;}
  // Ticking a filter says "this is what I'm here for", so its group leads -
  // otherwise picking one faction buries it under every OTHER faction its units
  // are also owned by (a unit renders once per faction it belongs to). Alphabetical
  // within the picked ones, then alphabetical for the rest.
  const picked=state.sel[{faction:'faction',kind:'category',class:'class',era:'era'}[gb]]||new Set();
  const byPicked=(ka,kb,la,lb)=>(picked.has(kb)-picked.has(ka))||la.localeCompare(lb);
  let groups;
  if(gb==='none')groups=[[tt('core.all_units'),units]];
  // 100c: grouped by faction, each tile shows that faction's own card, and
  // "only borrowed cards" keeps the tiles that fall back to another's
  else if(gb==='faction'){const map=new Map();for(const u of units){for(const f of (u.ownership.length?u.ownership:['(none)'])){
      if(sharedCards.checked&&!cardBorrowed(u,f))continue;(map.get(f)||map.set(f,[]).get(f)).push(u);}}
    groups=[...map.entries()].sort((a,b)=>byPicked(a[0],b[0],facLabel(a[0]),facLabel(b[0]))).map(([f,us])=>[facLabel(f),us,f]);
    if(!groups.length){main.innerHTML=`<div class="empty">${tt('core.no_borrowed_cards')}</div>`;return;}}
  // An era is a list of factions per era slot, so a unit lands in every era it
  // is fielded in - the same one-card-per-group rule faction grouping follows.
  else if(gb==='era'){const map=new Map();
    for(const u of units){const in_=ERA_KEYS.filter(e=>(u.eras[e]||[]).length);
      for(const e of (in_.length?in_:['-']))(map.get(e)||map.set(e,[]).get(e)).push(u);}
    groups=ERA_KEYS.concat('-').filter(e=>map.has(e)).map(e=>[ERA_LABEL[e],map.get(e)]);}
  else{const map=new Map();for(const u of units){const k=u[gb]||'(none)';(map.get(k)||map.set(k,[]).get(k)).push(u);}
    groups=[...map.entries()].sort((a,b)=>byPicked(a[0],b[0],a[0],b[0]));}
  main.innerHTML=groups.map(([g,us,fac])=>{
    const key=gb+':'+g,off=state.folded.has(key);
    return `<section class="faction-group${off?' folded':''}">
    <div class="faction-head" role="button" tabindex="0" aria-expanded="${!off}" onclick="toggleGroup('${q1(esc(key))}')"
      title="${off?tt('core.show_these_units_again'):tt('core.fold_this_group_away')}">
      <span class="fold">${off?'▸':'▾'}</span>
      <h2>${esc(g)}</h2><span class="n">${tt('core.units',{us_n:us.length})}</span></div>
    ${off?'':`<div class="grid">${us.map(u=>cardHtml(u,fac)).join('')}</div>`}</section>`;}).join('');
  main.querySelectorAll('.card').forEach(c=>c.onclick=()=>onCard(c.dataset.type,c.dataset.fac||''));
}
// Custom-battle era slots, in the order the EDU writes them.
const ERA_KEYS=['0','1','2'];
const ERA_LABEL={'0':tt('core.early'),'1':tt('core.high'),'2':tt('core.late'),'-':tt('core.no_era_campaign_only')};
/* Which group headings are folded shut. Keyed by group-by AND heading, so
   folding half the factions away does not also fold something in the category
   view, and remembered on the user's settings so it survives a reload the way
   the rest of the filter panel does. */
function toggleGroup(key){
  if(state.folded.has(key))state.folded.delete(key); else state.folded.add(key);
  state.settings.folded_groups=[...state.folded];
  api.post('/api/settings',{folded_groups:state.settings.folded_groups});
  render();
}
// A faction's tile shows a card that is not its own: the unit has a card in
// some folder, but none in this faction's, and no card_pic_dir sends it there.
function cardBorrowed(u,fac){
  return !!fac&&fac!=='(none)'&&u.has_card&&!u.card_pin&&!u.mercenary&&!(u.card_facs||[]).includes(fac);
}
function cardHtml(u,fac){
  const s=(state.selMode&&state.selected.has(u.type))?'sel':'';
  const own=fac&&(u.card_facs||[]).includes(fac)?fac:'';
  const lent=cardBorrowed(u,fac);
  return `<div class="card ${s}${lent?' lent':''}" role="button" tabindex="0" data-type="${esc(u.type)}"${fac?` data-fac="${esc(fac)}"`:''}>
    <div class="tick">✓</div>
    ${lent?`<div class="lentmark" title="${ttA('core.card_borrowed_title',{fac:esc(fac)})}">${tt('core.card_borrowed')}</div>`:''}
    <img loading="lazy" onerror="iconRetry(this)" src="${iconUrl(state.src,u.type,'card',own)}" alt="">
    <div class="meta"><div class="nm">${esc(u.name)}</div><div class="sub">${esc(u.type)}</div>
    <div>${state.mode==='edit'?mkBadge(u):''}${u.eop?`<span class="badge eop" title="${ttA('core.m2tweop_unit_defined_in_rather_than',{eop_file:esc(u.eop_file||tt('core.an_eop_unit_file'))})}">${tt('core.eop')}</span>`:''}${u.mercenary?`<span class="badge merc">${tt('core.merc')}</span>`:''}<span class="badge">${esc(u.kind||u.category||'?')}</span>${u.class?`<span class="badge cls">${esc(u.class)}</span>`:''}</div></div></div>`;
}
function onCard(type,fac){
  if(state.selMode){ if(state.selected.has(type))state.selected.delete(type); else state.selected.add(type);
    updateBatchBtn(); markCardSel(type); return; }
  if(state.mode==='edit') return openEditor(type,fac);
  openDrawer(type);
}
// A unit owned by several factions renders one card per faction group (and the
// same goes for the other group-by modes), so EVERY copy has to reflect the
// selection - querySelector would only ever find the first, making a selected
// unit look unselected under its other factions.
function markCardSel(type){const on=state.selMode&&state.selected.has(type);
  main.querySelectorAll(`.card[data-type="${cssq(type)}"]`).forEach(c=>c.classList.toggle('sel',on));}
const cssq=s=>s.replace(/"/g,'\\"');

function openDrawer(type){
  const u=state.data.units.find(x=>x.type===type); if(!u)return;
  const d=document.getElementById('drawer');
  const eras=['0','1','2'].filter(e=>(u.eras[e]||[]).length).map(e=>({0:tt('core.early'),1:tt('core.high'),2:tt('core.late')}[e])).join(', ')||tt('common.none');
  d.innerHTML=`<button class="close" onclick="drawer.classList.remove('open')">×</button>
    <div class="dh"><img onerror="iconRetry(this)" src="${iconUrl(state.src,u.type)}"><div><h2>${esc(u.name)}</h2><div class="sub">${esc(u.type)}</div></div></div>
    ${u.has_info?`<div class="infowrap"><div class="k">${tt('core.info_card')}</div><img onerror="this.parentElement.style.display='none'" src="${iconUrl(state.src,u.type,'info')}"></div>`:''}
    <div class="body">
      ${row(tt('core.dictionary'),esc(u.dictionary))}
      ${row(tt('core.ownership'),u.ownership.map(f=>`<span class="chip">${esc(facLabel(f))}</span>`).join('')||'none')}
      ${row(tt('core.category_class'),esc(u.kind||u.category||'none')+' / '+esc(u.class||'none'))}
      ${row(tt('core.eras'),eras)}
      ${row(tt('core.battle_models'),u.models.map(m=>`<span class="chip">${esc(m)}</span>`).join('')||'none')}
      ${row(tt('core.officers_mount'),(u.officers.map(o=>`<span class="chip">${esc(o)}</span>`).join('')||tt('common.none'))+(u.mount?`  ${tt('core.mount')} <span class="chip">${esc(u.mount)}</span>`:''))}
      ${(u.engine||u.mounted_engine)?row(tt('core.siege_engine'),`<span class="chip">${esc(u.engine||u.mounted_engine)}</span>${u.mounted_engine&&!u.engine?` <span class="count">${tt('common.mounted')}</span>`:''}${(u.engine_groups||[]).length?`<span class="count"> ${tt('core.groups',{engine_groups:(u.engine_groups||[]).map(esc).join(', ')})}</span>`:''}`):''}
      <button class="primary" style="width:100%;margin-top:6px" onclick="drawer.classList.remove('open');openComposer(['${q1(esc(u.type))}'])">${tt('core.transfer_to',{dst:esc(state.dst)})}</button>
    </div>`;
  d.classList.add('open');
}
const row=(k,v)=>`<div class="row"><div class="k">${k}</div><div class="v">${v}</div></div>`;
// The lines of a plan's summary box, one per item: '' plain, 'warn' marked !,
// 'bad' marked ✗. Every "what this writes" box draws its lists with this.
const srowsHtml=(cls,items)=>(items||[]).map(x=>`<div class="srow ${cls}"><span class="sicon">${
  cls==='bad'?'✗':cls==='warn'?'!':'·'}</span><span class="stext">${esc(x)}</span></div>`).join('');
// A clean-up screen's plan box: "Planning…", then what the server planned or
// why it would not. `body` is read after the box says so; `keep` stores the
// plan where the screen's Apply looks for it, and `paint` draws it.
async function planPreview(boxId,url,body,keep,paint){
  const box=document.getElementById(boxId); if(!box)return null;
  box.innerHTML=`<div class="preview">${tt('common.planning')}</div>`;
  const r=await api.post(url,body());
  if(r.error){box.innerHTML=`<div class="preview w-bad">${esc(r.error)}</div>`;return null;}
  keep(r);
  box.innerHTML=paint(r); return r;
}

/* ---------- which build this is ----------
   The server knows; nothing on screen used to say it except the credits dialog,
   three clicks in. That is one click too many for the question it answers: two
   builds of this tool ship at once - a 2.x release with the Campaign Map hidden
   and a beta with it on - and they are identical to look at otherwise. Somebody
   reporting "the map is gone" and somebody running the 2.x line on purpose
   produce the same screen and the same screenshot, so the version goes in the
   header, where a screenshot catches it without anybody being asked to go and
   find it. */
let appBuild='';
//: `2.3.0` is a version and reads better with the v; `beta-2026-09-12` is a name
//: and "vbeta-2026-09-12" is just wrong, which is what the credits used to show.
const verLabel=v=>/^\d/.test(v||'')?'v'+v:(v||'');
async function paintBuildTag(){
  try{const p=await api.get('/api/ping');appBuild=p.version||'';}catch(e){return;}
  const el=document.getElementById('buildTag');
  if(!el||!appBuild)return;
  el.textContent=verLabel(appBuild);
  el.title=tt(/^\d/.test(appBuild)?'core.build_tag_tip_2x':'core.build_tag_tip_beta',{appBuild});
  el.onclick=()=>whatsNew();
  el.hidden=false;
}

/* ---------- credits ---------- */
// The README and the GitHub page link the same one. A plain target=_blank link,
// so it opens in the browser beside the toolkit and never replaces it.
const KOFI_URL='https://ko-fi.com/projyeet';
// Ko-fi, the Discord server and the YouTube channel the README links, as three
// small symbols wherever they are shown: the top bar, the Home footer and the
// credits. Drawn here (no picture off another server), so they work offline.
const DISCORD_URL='https://discord.gg/htkpNjk5yq';
const YOUTUBE_URL='https://www.youtube.com/@proj-yeet';
const SOCIAL_SVG={
  discord:'<path fill-rule="evenodd" d="M19.3 5.3A16.6 16.6 0 0 0 15.2 4l-.5 1a15.4 15.4 0 0 0-5.4 0l-.5-1a16.6 16.6 0 0 0-4.1 1.3C2.1 9.2 1.4 13 1.7 16.7a16.7 16.7 0 0 0 5.1 2.6l1.1-1.7a10.8 10.8 0 0 1-1.7-.8l.4-.3a11.9 11.9 0 0 0 10.8 0l.4.3c-.5.3-1.1.6-1.7.8l1.1 1.7a16.6 16.6 0 0 0 5.1-2.6c.4-4.3-.7-8-3-11.4zM8.7 14.4c-1 0-1.9-.9-1.9-2.1s.8-2.1 1.9-2.1 1.9.9 1.9 2.1-.8 2.1-1.9 2.1zm6.6 0c-1 0-1.9-.9-1.9-2.1s.8-2.1 1.9-2.1 1.9.9 1.9 2.1-.8 2.1-1.9 2.1z"/>',
  youtube:'<path fill-rule="evenodd" d="M21.6 7.2a2.5 2.5 0 0 0-1.8-1.8C18.2 5 12 5 12 5s-6.2 0-7.8.4a2.5 2.5 0 0 0-1.8 1.8C2 8.8 2 12 2 12s0 3.2.4 4.8a2.5 2.5 0 0 0 1.8 1.8c1.6.4 7.8.4 7.8.4s6.2 0 7.8-.4a2.5 2.5 0 0 0 1.8-1.8c.4-1.6.4-4.8.4-4.8s0-3.2-.4-4.8zM10 15V9l5.2 3z"/>',
  kofi:'<path fill-rule="evenodd" d="M3 6h14v7a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5zm14 1h1.5a3 3 0 0 1 0 6H17v-1.8h1.5a1.2 1.2 0 0 0 0-2.4H17zM10 9.2c-.7-1-2.6-.9-2.6.7 0 1.3 1.6 2.4 2.6 3.1 1-.7 2.6-1.8 2.6-3.1 0-1.6-1.9-1.7-2.6-.7z"/>',
};
const socialIcon=(kind,href,title)=>`<a class="socialicon ${kind}" href="${href}" target="_blank" rel="noopener" title="${title}" aria-label="${title}">`
  +`<svg viewBox="0 0 24 24" aria-hidden="true">${SOCIAL_SVG[kind]}</svg></a>`;
const socialLinks=()=>socialIcon('kofi',KOFI_URL,ttA('core.support_on_kofi'))
  +socialIcon('discord',DISCORD_URL,ttA('core.join_discord_title'))
  +socialIcon('youtube',YOUTUBE_URL,ttA('core.youtube_title'));
async function openCredits(){
  let ver=verLabel(appBuild);
  if(!ver){try{const p=await api.get('/api/ping');ver=verLabel(p.version);}catch(e){}}
  const m=document.getElementById('modal');
  m.className='modal';
  m.innerHTML=`
    <div class="ehead"><div>
      <div class="nm" style="font-size:17px;color:var(--accent)">${tt('core.medieval_2_gui_toolkit_2')}</div>
      <div class="count">${esc(ver)}</div>
    </div></div>
    <div style="padding:16px;line-height:1.7">
      <div style="margin-bottom:14px">
        <div class="lbl" style="margin-bottom:4px">${tt('core.developed_by')}</div>
        <b>${tt('core.projyeet')}</b>
      </div>
      <div style="margin-bottom:14px">
        <div class="lbl" style="margin-bottom:4px">${tt('core.co_developed_by')}</div>
        <div><b>${tt('core.demir')}</b> <span class="count">${tt('core.campaign_map_2')}</span></div>
        <div>${tt('core.mreedmm_armory_studio')}</div>
      </div>
      <div style="margin-bottom:14px">
        <div class="lbl" style="margin-bottom:4px">${tt('core.source_code')}</div>
        <div>${tt('core.gui_toolkit_source_link')} · ${tt('core.gplv3')}</div>
      </div>
      <div style="margin-bottom:14px">
        <div class="lbl" style="margin-bottom:4px">${tt('core.built_on_the_work_of_and')}</div>
        <!-- Tool by Creator, and the TOOL NAME is the link. Two of these used to carry a bare URL off to the side instead, which read as a second, lesser thing on the row and made the name itself dead text. The work is what is being credited, so the work is what you click. -->
        <div>${tt('core.m2tw_editor_by_mylae')}</div>
        <div>${tt('core.medieval_ii_total_war_modding_tool')}</div>
        <div>${tt('core.bare_geomod_by_sinople_and_gigantus')}</div>
        <div>${tt('core.twmapreader_by_withwnar')}</div>
        <div>${tt('core.armory_studio_3d_by_mreedmm')}</div>
        <div>${tt('core.ssr_unit_builder_by_lupinemaverick')}</div>
        <div>${tt('core.rmce_by_pfadfinder_adam')} · ${tt('core.gplv3')}</div>
        <div>${tt('core.blender_toolkit_by_wk_and_projyeet')}</div>
      </div>
      <div style="margin-bottom:14px">
        <div class="lbl" style="margin-bottom:4px">${tt('core.sponsored_by')}</div>
        <div><b>${tt('core.featherleaf')}</b></div>
        <div><b>${tt('core.lupinemaverick')}</b></div>
        <div><b>${tt('core.anarchy')}</b></div>
        <div><b>${tt('core.perry')}</b></div>
      </div>
      <div style="margin-bottom:14px">
        <div class="lbl" style="margin-bottom:4px">${tt('core.special_thanks')}</div>
        ${tt('core.gigantus_and_the_twcenter_community_for')}
      </div>
      <div>
        <div class="lbl" style="margin-bottom:4px">${tt('core.testing')}</div>
        ${tt('core.jayzinski_theholypilgrim_espartan_anhlego_lupine')}
      </div>
      <div style="margin-top:14px">
        <div class="lbl" style="margin-bottom:4px">${tt('core.toolkit_icon')}</div>
        <b>${tt('core.jopero')}</b>
      </div>
      <div style="margin-top:14px">
        <div class="lbl" style="margin-bottom:4px">${tt('core.support')}</div>
        <div class="sociallinks">${socialLinks()}</div>
      </div>
      <div class="count" style="margin-top:14px;line-height:1.5">${tt('core.unofficial_fan_tool')}</div>
    </div>
    <div style="padding:0 16px 16px;text-align:right">
      <button class="primary" onclick="closeModal()">${tt('common.close')}</button>
    </div>`;
  overlay.classList.add('open');
}
function closeModal(){
  if(state.builder){state.builder.active=false;++state.builder.seq;}
  state.cm=null;
  // "…and did they save it?" is half of what makes a log readable
  if(overlay.classList.contains('open')&&undo.past.length)
    activity(tt('core.closed_dialog'),tt('core.with_unsaved_change_s',{past_n:undo.past.length}));
  overlay.classList.remove('open');
  // Closing out of a sub-dialog abandons its stashed scroll: leaving it pending
  // would hand a dead snapshot to whatever re-draws next.
  usePlace(null);
  // the unit editor's 3D column is held outside the modal's markup so it can
  // survive a re-render (see edPrevAttach) - which means closing the dialog has
  // to hand it back rather than leaving a WebGL context and a draw loop running
  // for a dialog that is gone
  if(typeof edPrevDrop==='function')edPrevDrop();
  // and Armory's export gives back the animation state its side preview borrowed
  if(typeof armExpSideDrop==='function')armExpSideDrop();
  if(typeof awsDrop==='function')awsDrop();
  // …and the transfer composer's, which is the same column over a different dialog
  if(typeof cmpPrevDrop==='function')cmpPrevDrop();
  // the unit editor widens the modal - put it back for the next dialog
  document.getElementById('modal').className='modal';}

/* ---------- the browser's Back button ----------

   The whole toolkit is one page. A module, a dialog over it, sometimes a second
   panel stacked on the first - none of that is a browser page, so Back used to
   leave the tool outright, usually to the blank tab the launcher opened it in.
   It now steps back through the screens the tool actually has, and so do the
   mouse's own back button and Alt+←, which the browser sends down the same wire.

   There is no recorded history of screens to replay, and there deliberately
   isn't: every layer already knows how to close itself, and its on-screen
   Back / Cancel / ✕ is the call that does it. A press therefore asks the layers,
   innermost first, "are you what is on top?" - and the first one that says yes
   goes back exactly as its own button would, including whatever that button
   stops to ask first. A press and a click can never become two different ways
   out of one screen.

   One spare history entry is what makes a press reach us at all: it sits ahead
   of the page, each press spends it, and a press we answered puts it back. A
   press nothing answers is Home with nothing open - the tool's own root - and
   there the spare is left spent, so a second press leaves the page the way it
   always did. The next thing the user clicks arms it again. */

//: false = the spare has been spent and not replaced.
let uiBackArmed=false;
function uiBackArm(){
  if(uiBackArmed)return;
  // A page served over file:// (or a browser refusing the entry) must not take
  // the rest of the UI down with it - Back simply keeps its old behaviour there.
  try{ history.pushState({m2gt:'step'},''); uiBackArmed=true; }catch(e){}
}
/* The screens a press steps back through, innermost first.

   The three inside a dialog are the panels a dialog can stack on top of itself.
   Each keeps its OWN snapshot of the markup it covered up - that is what tells
   the layer it is the one on top, and it is the same field its Back button
   hands back. */
/* The menu, the drawer and the dialogs: everything that can be stacked ON a
   screen rather than being one. Split out from the list below because going
   somewhere else has to shut them first - a dialog left open over the screen
   you walked away from covers the screen you arrive at, and the crumb bar with
   it. See navShut, which is the one caller. */
const NAV_OVER=[
  {on:()=>navMenu.classList.contains('open'), back:()=>navOpen(false)},
  {on:()=>drawer.classList.contains('open'), back:()=>drawer.classList.remove('open')},
  {on:()=>modalOpen()&&!!mpBack, back:()=>mpCancel()},
  {on:()=>modalOpen()&&!!imgBack, back:()=>imgCancel()},
  {on:()=>modalOpen()&&!!(state.bld&&state.bld.clause), back:()=>bldClauseCancel()},
  {on:()=>modalOpen()&&!!(state.bld&&(state.bld.cmp||state.bld.vc||state.bld.stash)),
   back:()=>bldPickCancel()},
  {on:()=>modalOpen(), back:()=>closeModal()},
];
const NAV_LAYERS=[
  ...NAV_OVER,
  // Out of the dialogs: a unit editor reached FROM a building goes back to the
  // building, which is the trip the header's own ← button makes.
  {on:()=>state.mode==='edit'&&!!state.bldReturn, back:()=>backToBuilding()},
  // …and then the trail, one place at a time, back the way it was walked in.
  // navSeat puts the screen's scroll back with it, so a press lands where the
  // eye was and not at the top of a thousand rows.
  {on:()=>navCan(-1), back:()=>navStep(-1)},
];
/* Step back one screen. Returns whether anything did.

   A layer whose module never loaded (a dropped <script> is a real thing here -
   see uiFailedFiles) would throw on the name that is not there, and taking the
   Back button down with it would be a poor way to report it. Such a layer is
   simply not open. */
function uiBack(){
  const layer=NAV_LAYERS.find(l=>{try{return l.on();}catch(e){return false;}});
  if(!layer)return false;
  layer.back();
  return true;
}
/* Shut whatever is stacked on this screen before leaving it, innermost first,
   each by the call its OWN Back or Cancel makes - so a route taken from inside
   a dialog asks the same questions the dialog's ✕ would, rather than sliding a
   new screen under one that is still open. Only the layers above a screen: the
   trail is what is doing the asking. */
function navShut(){
  for(let n=0;n<NAV_OVER.length+2;n++){
    const l=NAV_OVER.find(x=>{try{return x.on();}catch(e){return false;}});
    if(!l)return;
    l.back();
  }
}
function uiBackWire(){
  uiBackArm();
  window.addEventListener('popstate',()=>{
    uiBackArmed=false;                   // the spare has just been spent
    if(uiBack())uiBackArm();
  });
  // Re-arming on a click keeps the arming in one place instead of in every
  // screen: a screen you can go back FROM is one you clicked your way into.
  // Capture, so a handler that stops the event still arms the way out of what
  // it just opened.
  document.addEventListener('click',()=>uiBackArm(),true);
}

/* ---- a suggestion list under a text box ----
   What a <datalist> was doing, minus two things Chrome does to it. It matches
   what was typed against the LABEL as well as the value, so "Harad" listed every
   resource whose label happened to name the Haradrim Wastes. And it drops the
   option that equals the text exactly, so the one resource actually called Harad
   was the one that never showed. Here the code is matched first, the label only
   after, and an exact match leads the list instead of vanishing from it.

   `opts` is a function, so a list that depends on another box (a building's
   levels) is read when the list opens rather than when the row was drawn. A pick
   sets the value and fires `input` and `change`, so whatever the box was wired
   to behaves as though it had been typed. */
const AC_MAX=60;
function acAttach(input,opts){
  if(!input||input._ac)return;
  const pop=document.createElement('div');
  pop.className='acpop'; pop.hidden=true;
  input.insertAdjacentElement('afterend',pop);
  input.setAttribute('autocomplete','off');
  const ac=input._ac={pop,rows:[],hi:-1};
  const rank=(o,q)=>{
    const v=String(o.value).toLowerCase(),l=String(o.label||'').toLowerCase();
    if(!q)return 3;
    if(v===q)return 0;
    if(v.startsWith(q))return 1;
    if(v.includes(q))return 2;
    return l.includes(q)?4:-1;
  };
  const paint=()=>{
    const q=input.value.trim().toLowerCase();
    ac.rows=(opts()||[]).map((o,i)=>[rank(o,q),i,o]).filter(r=>r[0]>=0)
      .sort((a,b)=>a[0]-b[0]||a[1]-b[1]).slice(0,AC_MAX).map(r=>r[2]);
    ac.hi=ac.rows.length&&q&&String(ac.rows[0].value).toLowerCase()===q?0:-1;
    if(!ac.rows.length){pop.hidden=true;return;}
    pop.innerHTML=ac.rows.map((o,i)=>`<div class="acrow${i===ac.hi?' hi':''}" data-i="${i}">
      <b>${esc(o.value)}</b>${o.label&&o.label!==o.value?`<span>${esc(o.label)}</span>`:''}</div>`).join('');
    pop.hidden=false;
  };
  const pick=o=>{
    input.value=o.value; pop.hidden=true;
    input.dispatchEvent(new Event('input',{bubbles:true}));
    input.dispatchEvent(new Event('change',{bubbles:true}));
  };
  const mark=()=>pop.querySelectorAll('.acrow').forEach((el,i)=>{
    el.classList.toggle('hi',i===ac.hi);
    if(i===ac.hi)el.scrollIntoView({block:'nearest'});});
  input.addEventListener('focus',paint);
  input.addEventListener('input',paint);
  input.addEventListener('blur',()=>{pop.hidden=true;});
  input.addEventListener('keydown',e=>{
    if(pop.hidden){ if(e.key==='ArrowDown'){paint(); e.preventDefault();} return; }
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){
      const n=ac.rows.length; if(!n)return;
      ac.hi=e.key==='ArrowDown'?(ac.hi+1)%n:(ac.hi<=0?n-1:ac.hi-1);
      mark(); e.preventDefault();
    }else if(e.key==='Enter'&&ac.hi>=0){ pick(ac.rows[ac.hi]); e.preventDefault(); }
    else if(e.key==='Escape'){ pop.hidden=true; e.preventDefault(); e.stopPropagation(); }
  });
  // mousedown, not click: a click lands after the blur has already hidden the list
  pop.addEventListener('mousedown',e=>{
    const row=e.target.closest('.acrow'); if(!row)return;
    e.preventDefault(); pick(ac.rows[+row.dataset.i]);
  });
}

/* ---- sections that fold ----
   A dialog made of lists that each scroll on their own is a dialog you cannot
   scroll to the bottom of: the wheel gets caught by the first list under the
   pointer. So a section holding one can be folded down to its heading, and
   starts that way; whichever ones you open stay open, remembered like every
   other "where I was looking" setting.

   A section opts in with `class="fold"` plus a `data-fold` key (foldCls gives
   the class). The heading is the toggle, except for the buttons, pickers and
   links it also carries, which keep doing their own thing. */
const foldIsOpen=k=>((state.settings&&state.settings.open_folds)||[]).includes(k);
const foldCls=k=>'fold'+(foldIsOpen(k)?' open':'');
function foldSet(k,on){
  const was=(state.settings.open_folds||[]).filter(x=>x!==k);
  state.settings.open_folds=on?[...was,k]:was;
  api.post('/api/settings',{open_folds:state.settings.open_folds});
  document.querySelectorAll('.fold[data-fold]').forEach(el=>{
    if(el.dataset.fold===k)el.classList.toggle('open',on);});
}
document.addEventListener('click',e=>{
  const h=e.target.closest('.fold>h4'); if(!h)return;
  const ctl=e.target.closest('button,select,input,label,a,textarea,details,[onclick],.qm');
  if(ctl&&h.contains(ctl)&&ctl!==h)return;
  foldSet(h.parentElement.dataset.fold,!h.parentElement.classList.contains('open'));
});

/* ---- how big the whole interface is drawn ----
   The building editor with the code view beside it wants more than a 1080p
   screen gives it at 100%. The browser's own Ctrl+minus does this too, but it is
   remembered per address, and the tool's address changes with its port. */
const UI_SCALES=[60,70,75,80,85,90,95,100,110,125,150];
/* Until somebody picks a size: 100%, and 150% in a window as wide as a 4K screen
   that Windows does not enlarge itself, where 100% is too small to read. */
const uiScaleNow=()=>+((state.settings||{}).ui_scale)||(innerWidth>=3000?150:100);
window.addEventListener('resize',()=>{
  if(document.documentElement.style.getPropertyValue('--uiz')!==String(uiScaleNow()/100)) uiScaleApply();
});
function uiScaleApply(){
  const pct=uiScaleNow();
  document.documentElement.style.zoom=pct===100?'':String(pct/100);
  document.documentElement.style.setProperty('--uiz',String(pct/100));
}
/* 👁 beside a one-line text box (a trait level's description, its effects
   line, an ancillary's): the whole text in a box big enough to read, with the
   game's `\n` shown as real line breaks, edited there and written back through
   the small box's own oninput - so the screen it sits on needs no code of its
   own, and Ctrl+Z, the dirty mark and the save see it as typing. */
let txtEyeFor=null;
const txtEyeBtn=()=>`<button type="button" class="txteyebtn" title="${ttA('core.read_and_edit_the_whole_text')}"
  onclick="txtEye(this)">👁</button>`;
function txtEye(btn){
  const box=btn.previousElementSibling, row=btn.parentElement;
  if(!box)return;
  txtEyeFor=box;
  const key=(row.querySelector('input')||{}).value||'';
  const label=((row.previousElementSibling||{}).textContent||'').trim();
  const modal=document.getElementById('modal');
  modal.className='modal txteye';
  modal.innerHTML=`<h2>${esc(label||tt('core.text'))} ${key?`<code class="count">${esc(key)}</code>`:''}</h2>
    <div class="mbody">
      <textarea id="txtEyeBox" spellcheck="true">${esc(box.value.replace(/\\n/g,'\n'))}</textarea>
      <div class="count" style="margin-top:6px">${tt('core.line_breaks_are_saved_as_n')}</div>
    </div>
    <div class="foot">
      <button onclick="txtEyeClose()">${tt('common.cancel')}</button>
      <button class="primary" onclick="txtEyeApply()">${tt('common.apply')}</button>
    </div>`;
  overlay.classList.add('open');
  const ta=document.getElementById('txtEyeBox');
  ta.focus(); ta.setSelectionRange(0,0); ta.scrollTop=0;
  ta.onkeydown=e=>{
    if(e.key==='Escape'){e.preventDefault();txtEyeClose();}
    else if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();txtEyeApply();}
  };
}
// Not closeModal: that one reports undo steps as a dialog's lost changes, and
// these belong to the screen underneath, which keeps them.
function txtEyeClose(){
  overlay.classList.remove('open');
  document.getElementById('modal').className='modal';
  if(txtEyeFor&&document.body.contains(txtEyeFor))txtEyeFor.focus();
  txtEyeFor=null;
}
function txtEyeApply(){
  const ta=document.getElementById('txtEyeBox'), box=txtEyeFor;
  if(ta&&box&&document.body.contains(box)){
    const v=ta.value.replace(/\r?\n/g,'\\n');
    if(v!==box.value){ box.value=v; box.dispatchEvent(new Event('input',{bubbles:true})); }
  }
  txtEyeClose();
}
/* "📍 8 settlements" and "📍 1 region passes": the hover card is placed on the
   page rather than in the row, because the rows sit in lists that scroll in
   themselves and an absolutely placed card was cut off at the list's edge,
   leaving a sliver under the chip. Fixed placement is relative to the nearest
   container-query box (they contain layout) and the page may be zoomed, so the
   card is measured where it lands and moved by the difference. It flips above
   the chip when there is no room under it, and touches the chip so the pointer
   can travel into it to scroll without the hover dropping. */
document.addEventListener('mouseover',e=>{
  const host=e.target.closest&&e.target.closest('.where');
  if(!host||host.contains(e.relatedTarget))return;
  const pop=host.querySelector(':scope>.wpop');
  if(pop)wpopPlace(host,pop);
});
function wpopPlace(host,pop){
  Object.assign(pop.style,{position:'fixed',right:'auto',left:'0px',top:'0px'});
  const a=pop.getBoundingClientRect();
  if(!a.width)return;                       // not shown: nothing to place
  pop.style.left='100px'; pop.style.top='100px';
  const b=pop.getBoundingClientRect();
  const sx=(b.left-a.left)/100||1, sy=(b.top-a.top)/100||1;
  const h=host.getBoundingClientRect();
  let x=h.right-a.width, y=h.bottom-1;
  if(y+a.height>innerHeight-8&&h.top-a.height+1>8)y=h.top-a.height+1;
  x=Math.max(8,Math.min(x,innerWidth-a.width-8));
  pop.style.left=((x-a.left)/sx)+'px'; pop.style.top=((y-a.top)/sy)+'px';
}
function uiScaleSet(pct){
  state.settings.ui_scale=+pct;
  api.post('/api/settings',{ui_scale:+pct});
  uiScaleApply();
}
