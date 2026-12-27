/* 2026-11-24: the one unit picker. Armory Studio's: a search over a unit's
   type and model, and the unit editor's faction, category and class filters,
   with the rows under them repainted alone, so typing never loses its box.
   Anywhere a unit is chosen (Armory Studio's export, the card maker, its Save
   menu) it is this, never a bare drop-down.

   upkHtml(id, units, opts) returns its markup; opts:
     onPick(type)   a row taken (a click; with onPeek, a double click)
     onPeek(type)   a click, when a click only shows the unit
     current        the type marked as chosen
     tiles          cards with their picture (the unit editor's), else rows
     end(u)         wide rows with the picture, the name and this markup at their end
     name(u)        the name shown there, and searched as well
     sub(u)         the line under it
     hide(u)        left out until a tick, named hideLabel, asks for them too
     oneKind        no category and class filters, as only one kind of unit is of use
     model(u)       the model line shown under a unit (its soldier by default)
     skip           types left out of the list
     mod            the mod the tiles' cards come from (the FROM mod by default)
     picked         a Set of types ticked, where several are chosen
     off(u)         why a unit cannot be taken, shown in its row, or ''
     facName(code)  a faction's shown name in the filter (facLabel: "Name (code)")
   Its filters are kept per id while the page lives. */
const UPK = new Map();
const upkQ = id => UPK.get(id) || {f: {q: '', faction: '', category: '', cls: ''}};
function upkHtml(id, units, opts){
  const st = {...upkQ(id), units: units || [], opts: opts || {}};
  UPK.set(id, st);
  const f = st.f, L = st.units, k = esc(JSON.stringify(id));
  const uniq = list => [...new Set(list.filter(Boolean))].sort((x, y) => x.localeCompare(y));
  const sel = (key, label, list, name = v => v) => `<select onchange="upkSet(${k},'${key}',this.value)"><option value="">${label}</option>
    ${list.map(v => `<option value="${esc(v)}"${f[key] === v ? ' selected' : ''}>${esc(name(v))}</option>`).join('')}</select>`;
  const facName = st.opts.facName || (typeof facLabel === 'function' ? facLabel : v => v);
  setTimeout(() => upkRows(id), 0);
  return `<div class="upk"><div class="armexprow"><input placeholder="${ttA('armory.find')}" value="${esc(f.q)}" oninput="upkSet(${k},'q',this.value)">
      ${sel('faction', tt('armory.exp_all_factions'), uniq(L.flatMap(u => u.factions || [])).sort((x, y) => facName(x).localeCompare(facName(y))), facName)}
      ${st.opts.oneKind ? '' : sel('category', tt('armory.exp_all_categories'), uniq(L.map(u => u.category)))
        + sel('cls', tt('armory.exp_all_classes'), uniq(L.map(u => u['class'])))}
      ${st.opts.hide ? `<label class="chk"><input type="checkbox" ${f.all ? 'checked' : ''} onchange="upkSet(${k},'all',this.checked)"> ${st.opts.hideLabel}</label>` : ''}</div>
    <div class="${st.opts.tiles ? 'grid upktiles' : st.opts.end ? 'upkwide' : 'armexplist'}" id="upk_${esc(id)}"></div></div>`;
}
function upkSet(id, key, value){ upkQ(id).f[key] = value; upkRows(id); }
function upkRows(id){
  const el = document.getElementById('upk_' + id), st = UPK.get(id);
  if(!el || !st) return;
  const f = st.f, o = st.opts, q = (f.q || '').trim().toLowerCase(), skip = new Set(o.skip || []);
  const model = u => (o.model ? o.model(u) : u.soldier) || '';
  const name = u => (o.name ? o.name(u) : '') || u.type;
  const rows = st.units.filter(u => !skip.has(u.type) && !(o.hide && !f.all && o.hide(u))
    && (!q || u.type.toLowerCase().includes(q) || name(u).toLowerCase().includes(q) || model(u).toLowerCase().includes(q))
    && (!f.faction || (u.factions || []).includes(f.faction)) && (!f.category || u.category === f.category) && (!f.cls || u['class'] === f.cls));
  // a click takes the unit, or with onPeek only shows it; a double click takes it
  const k = esc(JSON.stringify(id)), t = u => esc(JSON.stringify(u.type)), take = o.onPeek ? 'false' : 'true';
  // every one of them: a list cut short without a word hid the units a mod adds last
  el.innerHTML = rows.map(u => o.end
    ? `<div class="upkrow${u.type === o.current ? ' sel' : ''}${o.off && o.off(u) ? ' off' : ''}" data-u="${esc(u.type)}" onclick="upkClick(${k},${t(u)},${take})">
        <img loading="lazy" onerror="iconRetry(this)" src="${iconUrl(o.mod || state.src, u.type, 'card')}" alt="">
        <div><div class="nm">${esc(name(u))}</div><div class="sub">${o.sub ? o.sub(u) : esc(model(u))}</div></div>
        <div class="upkend">${o.end(u)}</div></div>`
    : o.tiles
    ? `<div class="card${u.type === o.current ? ' sel' : ''}" onclick="upkClick(${k},${t(u)},${take})" ondblclick="upkClick(${k},${t(u)},true)" title="${esc(u.type)}">
        <img loading="lazy" onerror="iconRetry(this)" src="${iconUrl(o.mod || state.src, u.type, 'card')}" alt="">
        <button class="icozoom" title="${ttA('core.img_zoom')}" onclick="imgZoom(this.previousElementSibling.src,event)" ondblclick="event.stopPropagation()">⤢</button>
        <div class="meta"><div class="nm">${esc(u.type)}</div><div class="sub">${esc(u.category)} · ${esc(u['class'])}</div><div class="sub">${esc(model(u))}</div></div></div>`
    : `<button class="armexprowbtn${u.type === o.current || (o.picked && o.picked.has(u.type)) ? ' on' : ''}" ${o.off && o.off(u) ? 'disabled' : ''} onclick="upkClick(${k},${t(u)},${take})" ondblclick="upkClick(${k},${t(u)},true)">
        ${o.picked ? `<input type="checkbox" tabindex="-1" style="pointer-events:none" ${o.picked.has(u.type) ? 'checked' : ''} ${o.off && o.off(u) ? 'disabled' : ''}> ` : ''}<b>${esc(u.type)}</b> <span class="count">${esc(u.category)} · ${esc(u['class'])} · ${esc((o.off && o.off(u)) || model(u))}</span></button>`).join('')
    || `<div class="count">${tt('armory.nothing_matches')}</div>`;
}
function upkClick(id, type, take){
  const st = UPK.get(id);
  if(!st) return;
  if(!take && st.opts.onPeek){ st.opts.current = type; upkRows(id); st.opts.onPeek(type); return; }
  if(st.opts.onPick) st.opts.onPick(type);
}
