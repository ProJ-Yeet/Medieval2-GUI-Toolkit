/* bldreach.js - the building editor's helpers around one line (hyruleanknight,
   Discord, 2026-12-28): a price typed as it is after a discount, the units a
   bonus goes to, a capability on the higher tiers too, and another building read
   beside this one. The state is on `state.bld`: `off` the discount in hand, `disc`
   what the mod's buildings take off, `reach` the units on show, `side` the
   building beside. */

/* ---- a capability on the higher tiers too (2026-12-30) ----
   ⇅ puts a capability on every tier above and links the rows: which one it is,
   what it requires, its bonus tick and its removal then follow upwards, never
   down. The figure is each tier's own; an added one follows this row's until the
   tier is given another. The link lasts until the building is saved and is in no
   file: pressed again another day, ⇅ finds the rows by what they say.

   A row that is not saved yet is still being picked, so it never changes or
   removes a line the file has: it lets go of that line and has a row of its own. */
const bldTies=new WeakMap();
const bldTieSays=c=>[c.keyword,bldClauseText(c.conds)].join('|');
// the row of one tier that is linked to c
function bldTiePeer(lv,c){ const t=bldTies.get(c); return t&&lv.caps.find(x=>x!==c&&bldTies.get(x)===t); }
const bldTieAbove=()=>state.bld.work.levels.slice(state.bld.lvl+1);
const bldTieOn=c=>bldTieAbove().some(lv=>bldTiePeer(lv,c));
const bldTieDrop=(lv,x)=>{ bldTies.delete(x); if(x.line==null)lv.caps.splice(lv.caps.indexOf(x),1); };
// c on one tier: the row that says it there already, or a copy. True when it is a copy.
function bldTiePut(lv,c){
  let x=bldTiePeer(lv,c);
  if(x&&x.line!=null&&bldTieSays(x)!==bldTieSays(c)){ bldTieDrop(lv,x); x=null; }
  if(x&&x.line!=null)return false;
  const has=lv.caps.find(y=>y!==x&&!y.pool&&!y.del&&(y.line!=null||!x)&&bldTieSays(y)===bldTieSays(c));
  if(has){ if(x)bldTieDrop(lv,x); bldTies.set(has,bldTies.get(c)); return false; }
  const says={keyword:c.keyword,bonus:c.bonus,conds:JSON.parse(JSON.stringify(c.conds||[])),condEdited:c.condEdited,requires:c.requires};
  if(x){ Object.assign(x,says); return false; }
  x=Object.assign({},c,says,{line:null,comment:''});
  lv.caps.push(x); bldTies.set(x,bldTies.get(c));
  return true;
}
// → on how many tiers it was added
function bldTieUp(c){
  let n=0;
  bldTies.set(c,{});
  bldCapEdit(()=>{ n=bldTieAbove().filter(lv=>bldTiePut(lv,c)).length; });
  return n;
}
// What the linked rows of this tier say, before a change and after it.
function bldTieSnap(){
  const lv=state.bld.work.levels[state.bld.lvl];
  return lv.caps.filter(c=>bldTies.has(c)).map(c=>({c,was:Object.assign({},c,{says:bldTieSays(c)})}));
}
function bldTieFollow(tied){
  const lv=state.bld.work.levels[state.bld.lvl];
  let moved=false;
  for(const {c,was} of tied){
    const gone=!lv.caps.includes(c),says=bldTieSays(c)!==was.says;
    if(!gone&&!says&&c.del===was.del&&c.bonus===was.bonus&&c.value===was.value)continue;
    for(const up of bldTieAbove()){
      const x=bldTiePeer(up,c); if(!x)continue;
      moved=true;
      if(gone)bldTieDrop(up,x);
      else if(c.line==null&&(says||c.bonus!==was.bonus&&x.line==null))bldTiePut(up,c);
      else if(c.line!=null){
        if(says)Object.assign(x,{keyword:c.keyword,requires:c.requires,conds:JSON.parse(JSON.stringify(c.conds||[])),condEdited:c.condEdited});
        if(c.bonus!==was.bonus)x.bonus=c.bonus;
        if(c.del!==was.del)x.del=c.del;
      }else if(x.line==null&&x.value===was.value)x.value=c.value;
    }
  }
  if(moved)bldTieChips();
}
const bldTieChips=()=>document.querySelectorAll('.lvchip').forEach((chip,i)=>chip.classList.toggle('dirty',bldLevelDirty(i)));
// `faction_capability` is a block most levels have not got, so its rows have no ⇅
function bldTieBtn(c,i){
  const n=bldTieAbove().length;
  if(!n||c.faction||c.del)return '';
  const on=bldTieOn(c);
  return `<button class="x ${on?'on':''}" aria-pressed="${on}" title="${esc(ttN(on?'bldreach.tie_on_title':'bldreach.tie_title',n))}" onclick="bldTieToggle(${i})">⇅</button>`;
}
function bldTieToggle(i){
  const c=bldCapList()[i]; if(!c)return;
  let said;
  if(bldTieOn(c)){
    bldTieAbove().forEach(lv=>{ const x=bldTiePeer(lv,c); if(x)bldTies.delete(x); });
    said=tt('bldreach.tie_off',{cap:c.keyword});
  }else{
    const n=bldTieUp(c);
    said=n?ttN('bldreach.tie_added',n,{cap:c.keyword}):tt('bldreach.tie_there',{cap:c.keyword});
  }
  bldTouched(); bldTieChips(); toast(said,5000);
}
// New capabilities go up by themselves while this is ticked; remembered between visits.
const bldTieNew=()=>keptGet('bld_tie_new')==='1';
function bldTieNewHtml(){
  return bldTieAbove().length?`<label class="chk" style="margin-left:auto;text-transform:none;letter-spacing:0;font-weight:400" title="${ttA('bldreach.tie_new_title')}"><input type="checkbox" ${bldTieNew()?'checked':''}
    onchange="keptSet('bld_tie_new',this.checked?'1':null)"> ${tt('bldreach.tie_new')}</label>`:'';
}
function bldTieAdded(c){ if(bldTieNew()&&!c.faction&&bldTieAbove().length){ bldTieUp(c); bldTieChips(); } }

/* ---- a price after a discount ----
   The game rounds the reduced cost down and the turns taken off down, and never
   goes under 1. Back from what is to be paid: the lowest cost and the longest
   time that come to it, so 10000 and 10 at 50% are 20000 and 20. */
const bldOffPay=(v,pct)=>v>0?Math.max(1,Math.floor(v*(100-pct)/100+1e-9)):0;
const bldOffWait=(t,pct)=>t>0?Math.max(1,t-Math.floor(t*pct/100+1e-9)):0;
const bldOffCost=(pay,pct)=>pay>0?Math.ceil(pay*100/(100-pct)-1e-9):0;
const bldOffTime=(wait,pct)=>wait>0?Math.floor(wait*100/(100-pct)+1e-9):0;
// The discount in hand: a building's, worked out for the level on show, or one typed.
function bldOffNow(){
  const b=state.bld,o=b.off||(b.off={pick:'',cost:0,time:0}),row=o.pick&&((b.disc||{}).levels||[]).find(r=>`${r.line}|${r.level}`===o.pick);
  return row?Object.assign(o,bldOffFor(row,b.work.levels[b.lvl])):o;
}
// What a building takes off this level: by what it is made of and by its class.
function bldOffFor(row,lv){
  const cls=(state.bld.disc||{}).class,out={};
  for(const k of ['cost','time']){
    const of=x=>x&&!bldCapMeta(`construction_${k}_bonus_${x}`).no_effect&&row[k][x]||0;
    out[k]=Math.max(0,Math.min(99,of(lv.scalars.material)+of(cls)));
  }
  return out;
}
async function bldOffLoad(){
  const b=state.bld,line=b.line;
  if(b.disc&&b.disc.line===line)return;
  b.disc={line,levels:[]};
  let r;
  try{ r=await api.get(`/api/buildings/discounts?mod=${enc(b.mod)}&line=${enc(line)}&culture=${enc(b.culture||'')}`); }
  catch(e){ return; }
  if(state.bld!==b||b.line!==line||r.error)return;
  b.disc=r; bldOffPaint();
}
function bldOffHtml(lv){
  const b=state.bld,o=bldOffNow(),pct=x=>x.cost===x.time?`${x.cost}%`:`${x.cost}% / ${x.time}%`;
  const rows=((b.disc||{}).levels||[]).map(r=>({r,id:`${r.line}|${r.level}`,off:bldOffFor(r,lv)})).filter(x=>x.off.cost||x.off.time);
  return `<span class="k">${qm(tt('bldreach.off_help'),tt('bldreach.off'))} ${tt('bldreach.off')}</span>
    <select data-off="pick"><option value="">${tt('bldreach.off_none')}</option>${rows.map(x=>
      `<option value="${esc(x.id)}" ${x.id===o.pick?'selected':''}>${esc(x.r.label)} · ${pct(x.off)}</option>`).join('')}</select>
    <label>${tt('common.cost')} −${numBox('data-off="cost"',o.cost,'5','%')}</label><label>${tt('bldreach.off_time')} −${numBox('data-off="time"',o.time,'5','%')}</label>
    <label title="${ttA('bldreach.off_pay_title')}">${tt('bldreach.off_pay')} ${numBox('data-off="pay"',bldOffPay(+lv.scalars.cost||0,o.cost),'100')}</label>
    <label title="${ttA('bldreach.off_pay_title')}">${tt('bldreach.off_wait')} ${numBox('data-off="wait"',bldOffWait(+lv.scalars.construction||0,o.time),'1')}</label>`;
}
function bldOffPaint(){
  const el=document.getElementById('bldOff');
  if(!el)return;
  el.innerHTML=bldOffHtml(state.bld.work.levels[state.bld.lvl]);
  wireNumBoxes(el); bldOffWire();
}
// The figures again after a cost or a percentage changed, but not the box being typed in.
function bldOffSync(){
  const el=document.getElementById('bldOff'),lv=state.bld.work.levels[state.bld.lvl],o=bldOffNow();
  if(!el)return;
  const now={cost:o.cost,time:o.time,pay:bldOffPay(+lv.scalars.cost||0,o.cost),wait:bldOffWait(+lv.scalars.construction||0,o.time)};
  el.querySelectorAll('input[data-off]').forEach(x=>{ if(x!==document.activeElement)x.value=now[x.dataset.off]; });
}
function bldOffWire(){
  const el=document.getElementById('bldOff');
  if(!el)return;
  const lv=state.bld.work.levels[state.bld.lvl],o=bldOffNow();
  const put=(key,v)=>{ const box=document.querySelector(`#bldBody [data-scalar="${key}"]`); box.value=v; box.dispatchEvent(new Event('input')); };
  el.querySelector('select').onchange=e=>{
    Object.assign(o,{pick:e.target.value,cost:0,time:0}); bldOffSync();
  };
  el.querySelectorAll('input[data-off]').forEach(x=>{ x.oninput=()=>{
    const v=Math.max(0,parseFloat(x.value)||0),k=x.dataset.off;
    if(k==='pay')put('cost',String(bldOffCost(Math.round(v),o.cost)));
    else if(k==='wait')put('construction',String(bldOffTime(Math.round(v),o.time)));
    else{ o[k]=Math.min(99,Math.round(v)); o.pick=''; el.querySelector('select').value=''; }
    bldOffSync();
  }; });
}

/* ---- the units a bonus goes to ---- */
const bldReachBtn=(c,i)=>bldCapMeta(c.keyword).units?`<button class="x" onclick="bldReachOpen(${i})" title="${ttA('bldreach.units_title')}">${tt('bldreach.units')}</button>`:'';
async function bldReachOpen(i){
  const b=state.bld,c=bldCapList()[i],modal=document.getElementById('modal');
  if(!b.stash){b.stashScroll=stashPlace(); b.stash=modal.innerHTML;}
  const here=new Set(bldCapList().filter(x=>x.pool&&!x.del).map(x=>x.pool.unit.toLowerCase()));
  const mine=b.reach={kw:c.keyword,value:Math.max(0,parseInt(c.value)||0),here,find:'',missing:false,r:null};
  bldReachRender();
  let r;
  try{ r=await api.get(`/api/buildings/affected?mod=${enc(b.mod)}&cap=${enc(mine.kw)}&value=${mine.value}&culture=${enc(b.culture||'')}`); }
  catch(e){ r={error:errText(e)}; }
  if(state.bld!==b||b.reach!==mine)return;
  mine.r=r; bldReachRender();
}
function bldReachRender(){
  const b=state.bld,s=b.reach,r=s.r,modal=document.getElementById('modal');
  modal.innerHTML=`<h2>${tt('bldreach.units')} <span class="pill">${esc(s.kw)} ${s.value}</span></h2>
    <div class="mbody">${!r?`<div class="empty">${tt('bldreach.reading')}</div>`:r.error?`<div class="w-bad">${esc(r.error)}</div>`:`
      <div class="bnote">${tt('bldreach.units_note',{culture:esc(b.culture||tt('bldreach.every_culture'))})}</div>
      <div class="brow"><input type="text" placeholder="${ttA('bldreach.find')}" value="${esc(s.find)}" oninput="state.bld.reach.find=this.value;bldReachPaint()">
        <div class="viewtoggle"><button class="${s.missing?'':'on'}" onclick="bldReachTab(false)">${tt('bldreach.gets',{n:r.units.length})}</button>
          <button class="${s.missing?'on':''}" onclick="bldReachTab(true)" title="${ttA('bldreach.missing_title')}">${tt('bldreach.missing',{n:r.others.length})}</button></div></div>
      <div id="bldReach"></div>`}</div>
    <div class="foot"><button onclick="state.bld.reach=null;bldPickCancel()">${tt('buildings.back')}</button></div>`;
  bldReachPaint();
}
function bldReachTab(missing){ state.bld.reach.missing=missing; bldReachRender(); }
function bldReachPaint(){
  const el=document.getElementById('bldReach'),s=state.bld.reach;
  if(!el||!s||!s.r)return;
  const q=s.find.trim().toLowerCase(),here=u=>s.here.has(u.type.toLowerCase());
  const rows=(s.missing?s.r.others:s.r.units).filter(u=>!q||`${u.name} ${u.type}`.toLowerCase().includes(q)).sort((x,y)=>here(y)-here(x));
  el.innerHTML=rows.map(u=>`<div class="bldreach"><img loading="lazy" onerror="iconRetry(this)" src="${iconUrl(state.src,u.type)}" alt="">
      <div class="who"><div class="un">${esc(u.name)}${here(u)?` <span class="badge good">${tt('bldreach.here')}</span>`:''}</div>
        <div class="ut">${esc(u.type)} · ${esc(u.category)} · ${esc(u.class)}</div>${u.why?`<div class="w-warn">${esc(u.why)}</div>`:''}</div>
      <button onclick="bldReachEdit('${q1(esc(u.type))}')" title="${ttA('buildings.open_this_unit_in_the_unit')}">${tt('buildings.edit')}</button></div>`).join('')
    ||`<div class="empty">${tt('bldreach.none')}</div>`;
}
function bldReachEdit(type){ const b=state.bld; b.reach=null; b.stash=null; b.stashScroll=null; openUnitFromBuilding(type); }

/* ---- another building beside this one, to read ---- */
async function bldSideOpen(){
  const b=state.bld;
  if(b.side){ b.side=null; return renderBuildingEditor(); }
  if(b.cv)await bldCvToggle();
  b.side={line:'',d:null,lvl:b.lvl,err:''};
  renderBuildingEditor();
}
async function bldSidePick(line,lvl){
  const b=state.bld,s=b.side;
  s.line=line; s.d=null; s.err='';
  if(!line)return bldSidePaint();
  let d;
  try{ d=await api.get(`/api/building?mod=${enc(b.mod)}&line=${enc(line)}&culture=${enc(b.culture||'')}`); }
  catch(e){ d={error:errText(e)}; }
  if(state.bld!==b||b.side!==s||s.line!==line)return;
  if(d.error)s.err=d.error; else{ s.d=d; s.lvl=Math.min(lvl==null?b.lvl:lvl,d.levels.length-1); }
  bldSidePaint();
}
function bldSideLevel(i){ state.bld.side.lvl=i; bldSidePaint(); }
// The two change places: the one that was beside is the one edited.
async function bldSideSwap(){
  const b=state.bld,s=b.side;
  if(bldDirty()&&!confirm(tt('buildings.close_without_saving_your_building_changes')))return;
  const line=b.line,lvl=b.lvl;
  b.side={line,d:null,lvl,err:''};
  await openBuilding(s.line,false,s.lvl);
  if(state.bld===b&&b.side)bldSidePick(line,lvl);
}
const bldSideHtml=()=>`<div id="bldSide" class="bldside">${bldSideInner()}</div>`;
function bldSidePaint(){ const el=document.getElementById('bldSide'); if(el)el.innerHTML=bldSideInner(); }
// This building's figure behind the other's, where they are not the same.
const bldSideNum=(there,here,show)=>`<b>${esc(show(there))}</b>${here==null||String(here)===String(there)?'':` <span class="badge">${tt('bldreach.side_here',{x:esc(show(here))})}</span>`}`;
function bldSideInner(){
  const b=state.bld,s=b.side,lines=((b.ov||{}).lines||[]).filter(l=>l.name!==b.line).sort((x,y)=>(x.label||x.name).localeCompare(y.label||y.name));
  const pick=`<div class="brow"><select onchange="bldSidePick(this.value)"><option value="">${tt('bldreach.side_pick')}</option>${lines.map(l=>
      `<option value="${esc(l.name)}" ${l.name===s.line?'selected':''}>${esc(l.label||l.name)} (${esc(l.name)})</option>`).join('')}</select>
    <button onclick="bldSideSwap()" ${s.d?'':'disabled'} title="${ttA('bldreach.side_swap_title')}">${tt('bldreach.side_swap')}</button></div>`;
  if(!s.d)return pick+(s.err?`<div class="w-bad">${esc(s.err)}</div>`:s.line?`<div class="empty">${tt('bldreach.reading')}</div>`:'');
  const lv=s.d.levels[s.lvl],mine=b.work.levels[b.lvl],plain=x=>x===''||x==null?'-':String(x);
  const pools=l=>[...(l.capabilities||l.caps),...(l.faction_capabilities||l.fcaps)].filter(c=>c.pool&&!c.del);
  const same=new Map(pools(mine).map(c=>[c.pool.unit.toLowerCase(),c.pool]));
  const fact=(label,key)=>`<div class="brow"><span class="k">${label}</span><span>${bldSideNum(lv.scalars[key]||'',mine.scalars[key]||'',plain)}</span></div>`;
  return `${pick}<div class="viewtoggle">${s.d.levels.map((l,i)=>`<button class="${i===s.lvl?'on':''}" onclick="bldSideLevel(${i})">${esc(l.label||l.name)}</button>`).join('')}</div>
    ${fact(tt('common.cost'),'cost')}${fact(tt('buildings.turns_to_build'),'construction')}${fact(tt('buildings.settlement_min'),'settlement_min')}
    <div class="brow"><span class="k">${tt('buildings.requires_2')}</span><span>${esc(lv.requires||tt('common.none_2'))}</span></div>
    ${pools(lv).map(c=>{
      const p=c.pool,h=same.get(p.unit.toLowerCase())||{},u=s.d.units[p.unit.toLowerCase()]||{};
      return `<div class="bldreach"><img loading="lazy" onerror="iconRetry(this)" src="${iconUrl(state.src,p.unit)}" alt="">
        <div class="who"><div class="un">${esc(u.name||p.unit)}</div><div class="ut">${esc(p.unit)}${u.cost?` · ${tt('bldreach.unit_cost',{n:u.cost})}`:''}</div>
          <div class="ut">${esc(POOL_LABEL.per_turn)} ${bldSideNum(p.per_turn,h.per_turn,poolTurns)} · ${esc(POOL_LABEL.initial)} ${bldSideNum(p.initial,h.initial,plain)}
            · ${esc(POOL_LABEL.maximum)} ${bldSideNum(p.maximum,h.maximum,plain)} · ${esc(POOL_SHORT.experience)} ${bldSideNum(p.experience,h.experience,plain)}</div></div></div>`;
    }).join('')||`<div class="empty">${tt('bldreach.none')}</div>`}`;
}
