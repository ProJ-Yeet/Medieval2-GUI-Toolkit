/* whatsnew.js - What's new: the notes of every release, with their pictures.

   Opens by itself once after an update, and from the version in the top bar and
   Settings > Updates. The pages are whatsnew/notes.json, made out of the release
   notes by dev/release/whatsnew.py; they ship with the toolkit, so nothing is
   asked of the internet for them. Pictures of older releases are the exception:
   they are on GitHub, and load when that version is looked at. */
const WN_SEEN = 'whatsNewSeen';
let WN = null;

async function wnPages(){
  if(!WN){
    const r = await fetch('whatsnew/notes.json');
    if(!r.ok) throw new Error('whatsnew/notes.json: ' + r.status);
    WN = await r.json();
  }
  return WN;
}
const wnVersion = () => (appBuild || '').replace(/^v/, '');

async function whatsNew(){
  const m = document.getElementById('modal');
  let pages;
  try{ pages = await wnPages(); }catch(e){ toast(errText(e), 5000); return; }
  m.className = 'modal wide';
  m.innerHTML = `<h2>${tt('whatsnew.title')}</h2>
    <div class="wnew">
      <nav class="wnlist" aria-label="${ttA('whatsnew.title')}">${pages.map((p, i) => `<button data-i="${i}" onclick="wnShow(${i})">
        <b>v${esc(p.version)}</b><span class="count">${esc(p.day)}</span></button>`).join('')}</nav>
      <article class="wnpage" id="wnPage" tabindex="0"></article>
    </div>
    <div class="foot"><a class="count" id="wnLink" target="_blank" rel="noopener">${tt('whatsnew.github')}</a>
      <button class="primary" onclick="closeModal()">${tt('common.close')}</button></div>`;
  document.getElementById('overlay').classList.add('open');
  wnShow(Math.max(0, pages.findIndex(p => p.version === wnVersion())));
  keptSet(WN_SEEN, wnVersion());
}
function wnShow(i){
  const p = WN[i], at = document.getElementById('wnPage');
  // the pages are this build's own files, made by a script of ours: they are HTML already
  at.innerHTML = `<h1>v${esc(p.version)}</h1>${I18N.lang === 'en' ? '' : `<p class="count">${tt('whatsnew.english')}</p>`}
    ${p.lead ? `<p class="wnlead">${p.lead}</p>` : ''}${p.body}`;
  at.scrollTop = 0;
  document.querySelectorAll('.wnlist button').forEach(b => b.classList.toggle('on', +b.dataset.i === i));
  const on = document.querySelector('.wnlist button.on');
  if(on) on.scrollIntoView({block: 'nearest'});
  document.getElementById('wnLink').href = 'https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/tag/v' + encodeURIComponent(p.version);
}
/* As the page starts: once for each version that has a page. Somebody who has
   never picked a game folder or a mod has nothing to compare it with. */
async function whatsNewOnce(){
  const now = wnVersion(), seen = keptGet(WN_SEEN), s = state.settings || {};
  if(!now || seen === now) return;
  if(seen === null && !s.med2_root && !s.last_source){ keptSet(WN_SEEN, now); return; }
  try{ if(!(await wnPages()).some(p => p.version === now)) return; }catch(e){ return; }
  if(!document.getElementById('overlay').classList.contains('open')) whatsNew();
}
