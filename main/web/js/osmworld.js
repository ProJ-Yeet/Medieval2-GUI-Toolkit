/* osmworld.js - Campaign Map: the world picker (Phase 87a)

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* =====================================================================
   THE WORLD PICKER - 87a, from Mylae's New Map Editor (SelectionBox,
   SelectionPanel, the Select Area and Set Resolution steps).

   Every name here starts `owp`. A dialog over the Campaign Map: the whole
   world as OpenStreetMap, where the map's box is drawn by dragging, moved by
   its centre, resized by its corners and turned by the handle above it.
   It works before any box exists, which is the point: the Real world tab's
   four number boxes can only be filled by someone who already knows them.

   THE BOX IS OSMMAP'S BOX. Its four edges are the unturned rectangle and the
   rotation turns it about its centre in degree-scaled Mercator, so the
   helpers in osmmap.js (osmTurnLM, osmMdeg, osmInvMdeg) do the geometry. On
   the slippy map, longitude and Mercator degrees are the same scale, so a
   turn there is a turn on screen and a turned rectangle stays one.

   THE SHAPE. With "keep this map's shape" on, the box is held to the map's
   (W-1):(H-1) in longitude against Mercator, the one shape that does not
   stretch a tile (osmmap.fit), while it is drawn and while a corner is
   dragged; Keep sends it with fit=width so Python makes it exact.

   It sends nothing but through Python, and nothing at all while the switch in
   Settings is off: the tiles through /api/osm/tile, the search through
   /api/osm/world.
   ===================================================================== */

//: How near (screen pixels) a press has to be to a handle to take it.
const OWP_GRAB = 9;
//: The most slippy tiles one frame may ask for; past it the zoom steps down.
const OWP_MAX_TILES = 80;

function owpNew(){
  return {open: false, box: null, lock: true, draw: false, view: null,
          q: '', results: null, busy: false, err: '', drag: null, hover: '',
          mode: 'map', places: [], placing: false, nextName: '',
          sites: null, sq: '', sbusy: false};
}

/* 87e - THE CAMPAIGN MODE. Opened from the new-map form (mapsize.js) rather
   than for the map on screen: the box's shape is free (the new map's height
   follows it), and the cities of the new campaign are picked here - a search
   result added, or a click with "place by clicking" on. They go back to the
   form, which sends them to mapnewreal.py. */
const owpCampaign = () => state.owp && state.owp.mode === 'campaign';

/* ---------- opening and closing ---------- */

function owpOpen(mode){
  const k = state.osm, c = state.cmap;
  if(!k || !c || !k.st) return;
  const o = state.owp = owpNew();
  o.open = true;
  o.W = c.man.width; o.H = c.man.height;
  o.box = osmBoxOk(k.box) ? Object.assign({rotation: 0}, k.box) : null;
  if(mode === 'campaign' && state.mnw){
    const f = state.mnw.f;
    o.mode = 'campaign'; o.lock = false;
    o.W = f.width;
    if(osmBoxOk(f.box)) o.box = Object.assign({rotation: 0}, f.box);
    o.places = f.settlements.map(s => Object.assign({}, s));
    owpSizeFromBox();
  }
  const m = document.getElementById('modal');
  m.className = 'modal wide owp';
  m.innerHTML = owpShell();
  overlay.classList.add('open');
  owpBind();
  owpSide();
  requestAnimationFrame(() => { owpResize(); owpHome(); owpDraw(); });
}

function owpClose(){
  if(state.owp) state.owp.open = false;
  closeModal();
}

function owpShell(){
  return `<h2>${tt('osmworld.pick_the_maps_box_on_the')}</h2>
    <div class="owpbody">
      <div class="owpstage" id="owpStage"><canvas id="owpCanvas"></canvas>
        <div class="owptip" id="owpTip"></div></div>
      <div class="owpside" id="owpSide"></div>
    </div>
    <div class="foot">
      <span class="count" style="margin-right:auto">${tt('osmworld.drag_to_pan_wheel_to_zoom')}</span>
      <button onclick="owpClose()">${tt('common.cancel')}</button>
      <button class="primary" id="owpUse" onclick="owpUse()">${owpCampaign()
        ? tt('osmworld.use_for_the_new_campaign') : tt('osmworld.use_for_this_map')}</button>
    </div>`;
}

/* ---------- the view: world pixels at zoom z, a centre, a canvas ---------- */

const owpWorld = z => 256 * 2 ** z;

function owpResize(){
  const cv = document.getElementById('owpCanvas');
  if(!cv) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = Math.round((cv.clientWidth || 1) * dpr), h = Math.round((cv.clientHeight || 1) * dpr);
  if(cv.width !== w || cv.height !== h){ cv.width = w; cv.height = h; }
}

function owpSize(){
  const cv = document.getElementById('owpCanvas');
  return cv ? [cv.clientWidth || 1, cv.clientHeight || 1] : [1, 1];
}

//: [lon, Mercator degrees] -> the canvas point
function owpToScreen(lon, md){
  const o = state.owp, v = o.view, S = owpWorld(v.z), [cw, ch] = owpSize();
  return [(lon + 180) / 360 * S - v.cx + cw / 2, (1 - md / 180) / 2 * S - v.cy + ch / 2];
}

//: and back: the canvas point -> [lon, Mercator degrees]
function owpFromScreen(sx, sy){
  const o = state.owp, v = o.view, S = owpWorld(v.z), [cw, ch] = owpSize();
  return [(sx - cw / 2 + v.cx) / S * 360 - 180, (1 - 2 * (sy - ch / 2 + v.cy) / S) * 180];
}

//: the view that shows [west, east] x [Mercator south, north] with a margin
function owpLook(west, east, mdS, mdN){
  const o = state.owp, [cw, ch] = owpSize();
  const fw = (east - west) / 360, fh = (mdN - mdS) / 360;
  let z = Math.log2(Math.min(cw / Math.max(fw * 256, 1e-9), ch / Math.max(fh * 256, 1e-9)) * 0.7);
  z = Math.max(1, Math.min(17, z));
  const S = owpWorld(z);
  o.view = {z, cx: ((west + east) / 2 + 180) / 360 * S, cy: (1 - (mdN + mdS) / 360) / 2 * S};
}

//: where the dialog opens: on the box, or on Mylae's Europe (45N 15E, zoom 4)
function owpHome(){
  const o = state.owp;
  if(o.box){
    const cs = owpCorners(o.box);
    owpLook(Math.min(...cs.map(p => p[0])), Math.max(...cs.map(p => p[0])),
            Math.min(...cs.map(p => p[1])), Math.max(...cs.map(p => p[1])));
  } else {
    const S = owpWorld(4);
    o.view = {z: 4, cx: (15 + 180) / 360 * S, cy: (1 - osmMdeg(45) / 180) / 2 * S};
  }
}

function owpZoomAbout(z, sx, sy){
  const o = state.owp, v = o.view;
  z = Math.max(1, Math.min(18, z));
  const [lon, md] = owpFromScreen(sx, sy);
  const S = owpWorld(z), [cw, ch] = owpSize();
  v.z = z;
  v.cx = (lon + 180) / 360 * S - (sx - cw / 2);
  v.cy = (1 - md / 180) / 2 * S - (sy - ch / 2);
  owpDraw();
}

/* ---------- the box's geometry, in [lon, Mercator degrees] ---------- */

//: the four corners as they stand, north-west first, clockwise
function owpCorners(b){
  const r = osmRot(b), mn = osmMdeg(b.north), ms = osmMdeg(b.south);
  return [[b.west, mn], [b.east, mn], [b.east, ms], [b.west, ms]]
    .map(([l, m]) => osmTurnLM(b, l, m, r));
}

//: the box's pivot, as osmmap turns it: the plain middle of its edges
const owpPivot = b => [(b.east + b.west) / 2, osmMdeg((b.north + b.south) / 2)];

//: where the rotation handle stands: above the top edge's middle
function owpRotHandle(b){
  const mn = osmMdeg(b.north), ms = osmMdeg(b.south);
  return osmTurnLM(b, (b.east + b.west) / 2, mn + (mn - ms) * 0.18, osmRot(b));
}

//: the map's shape, as longitude per Mercator degree
const owpWant = () => (state.owp.W - 1) / Math.max(state.owp.H - 1, 1);

//: A box from two opposite corners in the box's own (unturned) frame, held to
//: the map's shape when asked: the fixed corner stays, the other gives way.
function owpRect(fix, mov, rotation){
  const o = state.owp;
  let dx = mov[0] - fix[0], dy = mov[1] - fix[1];
  if(o.lock){
    const want = owpWant(), ax = Math.abs(dx), ay = Math.abs(dy);
    if(ax / Math.max(ay, 1e-9) > want) dy = Math.sign(dy || 1) * ax / want;
    else dx = Math.sign(dx || 1) * ay * want;
  }
  const w = Math.min(fix[0], fix[0] + dx), e = Math.max(fix[0], fix[0] + dx);
  const s = Math.min(fix[1], fix[1] + dy), n = Math.max(fix[1], fix[1] + dy);
  return {north: osmInvMdeg(n), south: osmInvMdeg(s), west: w, east: e, rotation: rotation || 0};
}

//: a vector [dlon, dMercator degrees] turned by `ang`, as osmTurnLM turns a point
function owpVec(v, ang){
  const a = ang * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
  return [v[0] * c + v[1] * s, v[1] * c - v[0] * s];
}

//: Dragging corner `i` to `p`, the opposite corner held where it stands on
//: screen. The box's own frame is only turned, so the diagonal in it is the
//: drag turned back, whatever the pivot. The pivot is the one thing that
//: moves: osmmap turns about the plain middle of the latitudes, a hair off
//: the Mercator middle, so the offset `t` along the box's "up" is found by a
//: few steps of t = -delta(t), each a thousand times smaller than the last.
function owpCornerTo(i, p){
  const o = state.owp, b0 = o.drag.box0, r = osmRot(b0);
  const F = owpCorners(b0)[(i + 2) % 4];
  const d = owpVec([p[0] - F[0], p[1] - F[1]], -r);
  if(o.lock){
    const want = owpWant(), ax = Math.abs(d[0]), ay = Math.abs(d[1]);
    if(ax / Math.max(ay, 1e-9) > want) d[1] = Math.sign(d[1] || 1) * ax / want;
    else d[0] = Math.sign(d[0] || 1) * ay * want;
  }
  const hw = Math.abs(d[0]) / 2, hh = Math.abs(d[1]) / 2, dd = owpVec(d, r);
  const G = [F[0] + dd[0] / 2, F[1] + dd[1] / 2];          // the middle, as it stands
  const u = owpVec([0, 1], r);                              // the box's up, as it stands
  const delta = y => osmMdeg((osmInvMdeg(y + hh) + osmInvMdeg(y - hh)) / 2) - y;
  let t = 0;
  for(let k = 0; k < 6; k++) t = -delta(G[1] + t * (1 - u[1]));
  const px = G[0] - t * u[0], gy = G[1] - t * u[1] + t;
  return {north: osmInvMdeg(gy + hh), south: osmInvMdeg(gy - hh),
          west: px - hw, east: px + hw, rotation: r};
}

//: the whole box moved by [dlon, dMercator degrees]
function owpMoved(b, dl, dm){
  return {north: osmInvMdeg(osmMdeg(b.north) + dm), south: osmInvMdeg(osmMdeg(b.south) + dm),
          west: b.west + dl, east: b.east + dl, rotation: b.rotation || 0};
}

//: a box that stays on the map of the world: poles, date line, a real size
function owpSane(b){
  return b && b.east - b.west > 1e-4 && b.north - b.south > 1e-4
    && owpCorners(b).every(([l, m]) => l > -180 && l < 180 && Math.abs(osmInvMdeg(m)) < 85.05);
}

/* ---------- drawing ---------- */

function owpDraw(){
  const o = state.owp, cv = document.getElementById('owpCanvas');
  if(!o || !o.open || !cv || !o.view) return;
  owpResize();
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const x = cv.getContext('2d'), [cw, ch] = owpSize();
  x.setTransform(dpr, 0, 0, dpr, 0, 0);
  x.fillStyle = '#aac9d6';
  x.fillRect(0, 0, cw, ch);
  owpDrawTiles(x, cw, ch);
  if(o.results) owpDrawPlaces(x);
  if(o.sites) owpDrawSites(x);
  if(o.places.length) owpDrawCities(x);
  if(o.box) owpDrawBox(x);
  if(o.drag && o.drag.kind === 'draw' && o.drag.rect) owpDrawRect(x, o.drag.rect);
}

function owpDrawTiles(x, cw, ch){
  const v = state.owp.view;
  let tz = Math.max(0, Math.min(osmMaxZoom(), Math.round(v.z)));
  let x0, x1, y0, y1, n, sc;
  for(;; tz--){
    n = 2 ** tz; sc = 2 ** (v.z - tz);
    const left = (v.cx - cw / 2) / sc, top = (v.cy - ch / 2) / sc;
    x0 = Math.max(0, Math.floor(left / 256)); x1 = Math.min(n - 1, Math.floor((left + cw / sc) / 256));
    y0 = Math.max(0, Math.floor(top / 256)); y1 = Math.min(n - 1, Math.floor((top + ch / sc) / 256));
    if(tz === 0 || (x1 - x0 + 1) * (y1 - y0 + 1) <= OWP_MAX_TILES) break;
  }
  const size = 256 * sc;
  x.imageSmoothingEnabled = true;
  for(let ty = y0; ty <= y1; ty++){
    for(let tx = x0; tx <= x1; tx++){
      const img = osmTileImg(tz, tx, ty);
      if(!img) continue;
      // a hair of overlap hides the seam antialiasing leaves between tiles
      x.drawImage(img, tx * size - v.cx + cw / 2, ty * size - v.cy + ch / 2, size + 0.5, size + 0.5);
    }
  }
}

function owpPath(x, pts){
  x.beginPath();
  pts.forEach(([l, m], i) => { const [sx, sy] = owpToScreen(l, m); i ? x.lineTo(sx, sy) : x.moveTo(sx, sy); });
  x.closePath();
}

function owpDrawRect(x, b){
  x.save();
  owpPath(x, owpCorners(b));
  x.fillStyle = 'rgba(245,158,11,0.15)'; x.fill();
  x.strokeStyle = '#f59e0b'; x.lineWidth = 2; x.stroke();
  x.restore();
}

function owpDrawBox(x){
  const o = state.owp, b = o.box, cs = owpCorners(b);
  x.save();
  owpPath(x, cs);
  x.fillStyle = 'rgba(245,158,11,0.08)'; x.fill();
  x.setLineDash([6, 4]); x.strokeStyle = '#f59e0b'; x.lineWidth = 2; x.stroke();
  x.setLineDash([]);
  // the rotation handle's stalk, from the top edge's middle
  const top = osmTurnLM(b, (b.east + b.west) / 2, osmMdeg(b.north), osmRot(b));
  const rh = owpRotHandle(b), [ax, ay] = owpToScreen(...top), [rx, ry] = owpToScreen(...rh);
  x.strokeStyle = '#a78bfa'; x.lineWidth = 1.5;
  x.beginPath(); x.moveTo(ax, ay); x.lineTo(rx, ry); x.stroke();
  const dot = (sx, sy, fill, round, hot) => {
    x.fillStyle = fill; x.strokeStyle = '#1e293b'; x.lineWidth = 2;
    x.beginPath();
    const r = hot ? 8 : 6;
    if(round) x.arc(sx, sy, r, 0, Math.PI * 2); else x.rect(sx - r, sy - r, 2 * r, 2 * r);
    x.fill(); x.stroke();
  };
  cs.forEach(([l, m], i) => { const [sx, sy] = owpToScreen(l, m); dot(sx, sy, '#f59e0b', false, o.hover === 'c' + i); });
  const [px, py] = owpToScreen(...owpCentre(b));
  dot(px, py, '#38bdf8', true, o.hover === 'move');
  dot(rx, ry, '#a78bfa', true, o.hover === 'rot');
  x.restore();
}

//: the box's middle as it stands (the middle of its corners)
function owpCentre(b){
  const cs = owpCorners(b);
  return [(cs[0][0] + cs[2][0]) / 2, (cs[0][1] + cs[2][1]) / 2];
}

function owpDrawPlaces(x){
  const o = state.owp;
  x.save();
  x.font = '11px sans-serif';
  o.results.forEach((p, i) => {
    const [sx, sy] = owpToScreen(p.lon, osmMdeg(p.lat));
    x.fillStyle = i === o.pick ? '#ef4444' : '#b91c1c';
    x.beginPath(); x.arc(sx, sy, i === o.pick ? 6 : 4, 0, Math.PI * 2); x.fill();
    if(i === o.pick){
      x.fillStyle = '#111'; x.fillText(p.name, sx + 8, sy + 4);
    }
  });
  x.restore();
}

//: 87f: the historic sites under the box, each a dot in its tag's colour
function owpDrawSites(x){
  const o = state.owp, [cw, ch] = owpSize();
  x.save();
  x.strokeStyle = '#000'; x.lineWidth = 1;
  for(const s of o.sites.sites){
    const [sx, sy] = owpToScreen(s.lon, osmMdeg(s.lat));
    if(sx < -5 || sy < -5 || sx > cw + 5 || sy > ch + 5) continue;
    x.fillStyle = `rgb(${s.colour.join(',')})`;
    x.beginPath(); x.arc(sx, sy, 3.5, 0, Math.PI * 2); x.fill(); x.stroke();
  }
  x.restore();
}

//: 87e: the new campaign's cities, as the settlement marker is drawn: black
function owpDrawCities(x){
  const o = state.owp;
  x.save();
  x.font = 'bold 11px sans-serif';
  for(const p of o.places){
    const [sx, sy] = owpToScreen(p.lon, osmMdeg(p.lat));
    x.fillStyle = '#000'; x.strokeStyle = '#fff'; x.lineWidth = 2;
    x.strokeRect(sx - 4, sy - 4, 8, 8); x.fillRect(sx - 4, sy - 4, 8, 8);
    x.fillStyle = '#fff'; x.strokeStyle = '#000'; x.lineWidth = 3;
    x.strokeText(p.name, sx + 7, sy + 4); x.fillText(p.name, sx + 7, sy + 4);
  }
  x.restore();
}

//: the height the new map comes out at, as the box's shape gives it
function owpSizeFromBox(){
  const o = state.owp;
  if(o.mode === 'campaign' && o.box) o.H = Math.max(2, 1 + Math.round((o.W - 1) / osmAspect(o.box)));
}

function owpAddCity(name, lat, lon){
  const o = state.owp;
  name = (name || '').trim() || tt('osmworld.place',{places:o.places.length + 1});
  o.places.push({name, lat, lon, faction: ''});
  owpSide(); owpDraw();
}

function owpCityField(i, field, value){
  const o = state.owp;
  if(!o.places[i]) return;
  o.places[i][field] = value;
  owpDraw();
}

function owpCityDrop(i){
  state.owp.places.splice(i, 1);
  owpSide(); owpDraw();
}

/* ---------- the pointer ---------- */

function owpHit(sx, sy){
  const o = state.owp, b = o.box;
  if(!b) return '';
  const near = (l, m) => { const [px, py] = owpToScreen(l, m); return Math.hypot(px - sx, py - sy) <= OWP_GRAB; };
  if(near(...owpRotHandle(b))) return 'rot';
  const cs = owpCorners(b);
  for(let i = 0; i < 4; i++) if(near(...cs[i])) return 'c' + i;
  if(near(...owpCentre(b))) return 'move';
  return '';
}

let owpResizeWired = false;
function owpBind(){
  const cv = document.getElementById('owpCanvas');
  if(!cv) return;
  const at = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  cv.addEventListener('pointerdown', e => {
    const o = state.owp;
    if(!o || e.button !== 0) return;
    const [sx, sy] = at(e), hit = owpHit(sx, sy);
    cv.setPointerCapture(e.pointerId);
    const kind = hit || (o.draw || e.shiftKey ? 'draw' : 'pan');
    o.drag = {kind, sx, sy, cx: o.view.cx, cy: o.view.cy, box0: o.box ? Object.assign({}, o.box) : null,
              at: owpFromScreen(sx, sy)};
  });
  cv.addEventListener('pointermove', e => {
    const o = state.owp;
    if(!o) return;
    const [sx, sy] = at(e), d = o.drag;
    if(!d){
      const h = owpHit(sx, sy);
      cv.style.cursor = h === 'rot' ? 'crosshair' : h === 'move' ? 'move' : h ? 'nwse-resize'
        : o.draw ? 'crosshair' : 'grab';
      if(h !== o.hover){ o.hover = h; owpDraw(); }
      owpTip(sx, sy);
      return;
    }
    const p = owpFromScreen(sx, sy);
    if(d.kind === 'pan'){
      o.view.cx = d.cx - (sx - d.sx); o.view.cy = d.cy - (sy - d.sy);
    } else if(d.kind === 'draw'){
      d.rect = owpRect(d.at, p, 0);
    } else if(d.kind === 'move'){
      const nb = owpMoved(d.box0, p[0] - d.at[0], p[1] - d.at[1]);
      if(owpSane(nb)) o.box = nb;
    } else if(d.kind === 'rot'){
      const [pl, pm] = owpPivot(d.box0);
      let a = Math.atan2(p[0] - pl, p[1] - pm) * 180 / Math.PI;
      a = e.shiftKey ? Math.round(a / 5) * 5 : Math.round(a * 10) / 10;
      const nb = Object.assign({}, d.box0, {rotation: a});
      if(owpSane(nb)) o.box = nb;
    } else if(d.kind[0] === 'c'){
      const nb = owpCornerTo(+d.kind.slice(1), p);
      if(owpSane(nb)) o.box = nb;
    }
    owpSizeFromBox();
    owpDraw();
    if(d.kind !== 'pan') owpSide(true);
  });
  const up = e => {
    const o = state.owp;
    if(!o || !o.drag) return;
    const d = o.drag;
    o.drag = null;
    // 87e: a click that did not travel, with "place by clicking" on, is a city
    const [ux, uy] = at(e);
    if(d.kind === 'pan' && o.placing && Math.hypot(ux - d.sx, uy - d.sy) < 4){
      const [lon, md] = owpFromScreen(ux, uy);
      owpAddCity(o.nextName, osmInvMdeg(md), lon);
      o.nextName = '';
      return;
    }
    if(d.kind === 'draw' && d.rect && owpSane(d.rect)){
      const [ax, ay] = owpToScreen(d.rect.west, osmMdeg(d.rect.north));
      const [bx, by] = owpToScreen(d.rect.east, osmMdeg(d.rect.south));
      if(Math.abs(bx - ax) > 6 && Math.abs(by - ay) > 6){ o.box = d.rect; o.draw = false; }
    }
    owpDraw(); owpSide();
  };
  cv.addEventListener('pointerup', up);
  cv.addEventListener('pointercancel', up);
  cv.addEventListener('pointerleave', () => { const t = document.getElementById('owpTip'); if(t) t.style.display = 'none'; });
  cv.addEventListener('wheel', e => {
    e.preventDefault();
    const [sx, sy] = at(e);
    owpZoomAbout(state.owp.view.z + (e.deltaY > 0 ? -0.5 : 0.5), sx, sy);
  }, {passive: false});
  // the window's listener is the page's, not the canvas's: added on every open,
  // it drew the map once more per time the dialog had ever been opened
  if(!owpResizeWired){
    owpResizeWired = true;
    window.addEventListener('resize', () => { if(state.owp && state.owp.open) owpDraw(); });
  }
}

//: the latitude and longitude under the pointer, in the corner
function owpTip(sx, sy){
  const t = document.getElementById('owpTip');
  if(!t) return;
  const [lon, md] = owpFromScreen(sx, sy), lat = osmInvMdeg(md);
  t.style.display = 'block';
  t.textContent = `${Math.abs(lat).toFixed(3)}°${lat >= 0 ? 'N' : 'S'}  ${Math.abs(lon).toFixed(3)}°${lon >= 0 ? 'E' : 'W'}`;
}

/* ---------- the side panel ---------- */

//: `quiet` repaints only the numbers, so a drag does not rebuild inputs under
//: the pointer or steal the focus from a box being typed in
function owpSide(quiet){
  const el = document.getElementById('owpSide'), o = state.owp;
  if(!el || !o) return;
  if(quiet){
    const f = document.getElementById('owpNums');
    if(f && o.box){
      ['north', 'south', 'west', 'east', 'rotation'].forEach(k => {
        const i = document.getElementById('owpF_' + k);
        if(i && document.activeElement !== i) i.value = (+o.box[k] || 0).toFixed(k === 'rotation' ? 1 : 4);
      });
      const r = document.getElementById('owpRead');
      if(r) r.innerHTML = owpReadout();
      return;
    }
  }
  el.innerHTML = owpSideHtml();
  const use = document.getElementById('owpUse');
  if(use) use.disabled = !owpSane(o.box);
}

function owpReadout(){
  const o = state.owp, b = o.box;
  if(!b) return '';
  const [ew, ns] = osmKmPerTile(b, o.W, o.H), st = osmStretch(b, o.W, o.H);
  const f = v => v >= 10 ? v.toFixed(0) : v.toFixed(1);
  return tt('osmworld.one_tile_of_this_map_km',{W:o.W,H:o.H,x:f(ew),x2:f(ns),x3:Math.abs(st) < 0.005 ? `<span class="w-good">${tt('osmworld.the_box_is_this_maps_shape')}</span>`
      : `<span class="w-warn">${tt(st > 0 ? 'osmworld.the_box_would_stretch_the_map_wider' : 'osmworld.the_box_would_stretch_the_map_taller',{st:Math.abs(st * 100).toFixed(1)})}</span>`});
}

function owpSideHtml(){
  const o = state.owp, b = o.box;
  const res = o.results || [];
  const num = (k, step) => `<label style="flex:1 1 90px">${osmBoxLabel(k)}
      <input type="number" id="owpF_${k}" step="${step}"
        value="${b ? (+b[k] || 0).toFixed(k === 'rotation' ? 1 : 4) : ''}"
        onchange="owpField('${k}',this.value)" ${b ? '' : 'disabled'}></label>`;
  return `
    ${o.err ? `<div class="w-bad">${esc(o.err)}</div>` : ''}
    <div class="bsec"><h4>${tt('osmworld.the_world_as')}</h4>${osmStyleHtml()}</div>
    <div class="bsec"><h4>${tt('osmworld.find_a_place')}</h4>
      <div class="brow"><input id="owpQ" value="${esc(o.q)}" placeholder="${ttA('osmworld.a_town_a_region_a_country')}"
        onkeydown="if(event.key==='Enter')owpSearch()">
        <button onclick="owpSearch()" ${o.busy ? 'disabled' : ''}>${tt('osmworld.search')}</button></div>
      ${res.map((p, i) => `<div class="osmres">
          <div><b>${esc(p.name)}</b> <span class="count">${esc(p.kind)}${p.admin_level ? ' ' + p.admin_level : ''}</span></div>
          <div class="count">${esc(p.display)}</div>
          <div class="cmbar2"><button onclick="owpGo(${i})">${tt('osmworld.go')}</button>
            <button onclick="owpFitPlace(${i})" ${p.extent ? '' : 'disabled'}>${tt('osmworld.fit_the_box_around_it')}</button>
            ${o.mode === 'campaign' ? `<button onclick="owpAddCity(state.owp.results[${i}].name, state.owp.results[${i}].lat, state.owp.results[${i}].lon)">${tt('osmworld.a_city_here')}</button>` : ''}</div>
        </div>`).join('')}
      ${o.results && !res.length ? `<div class="count">${tt('osmworld.nothing_found')}</div>` : ''}
    </div>
    <div class="bsec"><h4>${tt('osmworld.the_box')}</h4>
      <div class="cmbar2">
        <button class="${o.draw ? 'primary' : ''}" onclick="owpDrawMode()">${o.draw
          ? tt('osmworld.drag_on_the_map') : b ? tt('osmworld.draw_it_again') : tt('osmworld.draw_the_box')}</button>
        <label class="btnlike">${tt('osmworld.import_bbox_coords_txt')}
          <input type="file" accept=".txt" style="display:none" onchange="owpFile(this)"></label>
      </div>
      <div class="count">${tt('osmworld.or_hold_shift_and_drag_anywhere')}</div>
      <div class="brow" id="owpNums" style="flex-wrap:wrap">${num('north', 0.01)}${num('south', 0.01)}
        ${num('west', 0.01)}${num('east', 0.01)}${num('rotation', 1)}</div>
      ${o.mode === 'campaign' ? `<label class="mszbox">${tt('osmworld.the_new_maps_width')}
          <input type="number" min="24" max="2048" value="${o.W}" onchange="state.owp.W=Math.max(24,+this.value||0);owpSizeFromBox();owpSide();owpDraw()"></label>
        <div class="count">${tt('osmworld.it_comes_out_the_height_follows',{W:o.W,H:o.H})}</div>`
      : `<label class="chk"><input type="checkbox" ${o.lock ? 'checked' : ''}
        onchange="owpLock(this.checked)"> ${tt('osmworld.keep_this_maps_shape',{W:o.W,H:o.H})}</label>`}
      ${b ? `<div class="count" id="owpRead">${owpReadout()}</div>
        <div class="cmbar2"><button onclick="owpShape()">${tt('osmworld.give_it_this_maps_shape')}</button>
          <button onclick="owpField('rotation',0)" ${osmRot(b) ? '' : 'disabled'}>${tt('osmworld.straighten')}</button></div>`
        : `<div class="count">${tt('osmworld.no_box_yet_draw_one_import')}</div>`}
    </div>
    ${o.mode === 'campaign' ? owpSitesHtml() + owpCitiesHtml() : ''}`;
}

/* ---------- 87f: historic sites, as cities of the new campaign ---------- */

async function owpSites(){
  const o = state.owp;
  if(!o || o.sbusy || !owpSane(o.box) || !osmHistTags().length) return;
  o.sbusy = true; o.err = ''; owpSide();
  let r;
  try{ r = await api.post('/api/osm/historic', {box: o.box, tags: osmHistTags()},
                          {label: tt('osmworld.fetching_the_historic_sites')}); }
  catch(e){ r = {error: errText(e)}; }
  if(state.owp !== o) return;
  o.sbusy = false;
  if(r.error){ o.err = r.error; o.sites = null; }
  else o.sites = r;
  owpSide(); owpDraw();
}

function owpSiteCity(i){
  const s = state.owp.sites && state.owp.sites.sites[i];
  if(s) owpAddCity(s.name || s.label, s.lat, s.lon);
}

function owpSiteGo(i){
  const o = state.owp, s = o.sites && o.sites.sites[i];
  if(!s) return;
  const [cw, ch] = owpSize();
  o.view.z = Math.max(o.view.z, 9);
  const S = owpWorld(o.view.z);
  o.view.cx = (s.lon + 180) / 360 * S; o.view.cy = (1 - osmMdeg(s.lat) / 180) / 2 * S;
  owpDraw();
}

let _owpSq = 0;
function owpSiteFilter(v){
  state.owp.sq = v;
  clearTimeout(_owpSq);
  _owpSq = setTimeout(() => {
    caretKeep('owpSq', owpSide);
  }, 250);
}

function owpSitesHtml(){
  const o = state.owp, h = o.sites, q = (o.sq || '').trim().toLowerCase();
  const rows = h ? h.sites.map((s, i) => [s, i]).filter(([s]) => !q
    || s.name.toLowerCase().includes(q) || s.label.toLowerCase().includes(q)) : [];
  const shown = rows.slice(0, 100);
  return `<div class="bsec"><h4>${tt('osmworld.historic_sites')} <span class="count">${h ? h.sites.length : ''}</span></h4>
    ${osmHistTagsHtml('owpSide()')}
    <div class="cmbar2"><button onclick="owpSites()" ${o.sbusy || !owpSane(o.box) || !osmHistTags().length ? 'disabled' : ''}
      >${o.sbusy ? tt('osmworld.fetching') : h ? tt('osmworld.again') : tt('osmworld.fetch_the_sites_in_the_box')}</button></div>
    ${h ? `<input id="owpSq" value="${esc(o.sq)}" placeholder="${ttA('osmworld.filter_by_name_or_kind')}" oninput="owpSiteFilter(this.value)">
      ${shown.map(([s, i]) => `<div class="osmres">
        <div><span class="osmsw" style="background:rgb(${s.colour.join(',')})"></span><b>${esc(s.name || tt('common.no_name'))}</b>
          <span class="count">${esc(s.label)}</span></div>
        <div class="cmbar2"><button onclick="owpSiteGo(${i})">${tt('osmworld.go')}</button>
          <button class="${s.suggest === 'settlement' ? 'primary' : ''}" onclick="owpSiteCity(${i})">${tt('osmworld.a_city_here')}</button></div></div>`).join('')}
      ${rows.length > shown.length ? `<div class="count">${tt('osmworld.more_narrow_them_with_the_filter',{n:rows.length - shown.length})}</div>` : ''}`
    : `<div class="count">${tt('osmworld.castles_monasteries_mosques_and_the_rest')}</div>`}
  </div>`;
}

//: 87e: the new campaign's cities, each growing a province
function owpCitiesHtml(){
  const o = state.owp, facs = (state.mnw && state.mnw.d && state.mnw.d.factions) || [];
  const picked = (state.mnw && state.mnw.f.factions) || [];
  return `<div class="bsec"><h4>${tt('osmworld.the_cities')} <span class="count">${o.places.length}</span></h4>
    <div class="count">${tt('osmworld.each_grows_a_province_over_the')}</div>
    <label class="chk"><input type="checkbox" ${o.placing ? 'checked' : ''}
      onchange="state.owp.placing=this.checked;owpDraw()"> ${tt('osmworld.place_a_city_with_a_click')}</label>
    ${o.placing ? `<label class="mszbox">${tt('osmworld.name_of_the_next_one')}
      <input value="${esc(o.nextName)}" placeholder="${ttA('osmworld.place',{places:o.places.length + 1})}"
        oninput="state.owp.nextName=this.value"></label>` : ''}
    ${o.places.map((p, i) => `<div class="brow" style="gap:4px;align-items:center">
        <input style="flex:1;min-width:0" value="${esc(p.name)}" onchange="owpCityField(${i},'name',this.value)">
        <select title="${ttA('osmworld.who_holds_it_a_faction_ticked')}" onchange="owpCityField(${i},'faction',this.value)">
          <option value="">${tt('osmworld.given_out')}</option>${facs.filter(n => picked.includes(n)).map(n =>
            `<option${n === p.faction ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select>
        <button title="${ttA('osmworld.leave_it_out')}" onclick="owpCityDrop(${i})">×</button></div>`).join('')}
  </div>`;
}

function owpField(k, v){
  const o = state.owp;
  if(!o.box) return;
  const nb = Object.assign({}, o.box, {[k]: parseFloat(v)});
  if(!isFinite(nb[k])){ owpSide(); return; }
  if(osmBoxOk(nb) && owpSane(nb)){ o.box = nb; o.err = ''; }
  else o.err = tt('osmworld.that_would_put_the_box_past',{x:osmBoxLabel(k)});
  owpSizeFromBox();
  owpSide(); owpDraw();
}

function owpLock(on){
  const o = state.owp;
  o.lock = on;
  owpSide();
}

//: the box given the map's shape, keeping its width (osmmap.fit, keep=width)
function owpShape(){
  const o = state.owp, b = o.box;
  if(!b) return;
  const half = (b.east - b.west) / owpWant() / 2, mid = (osmMdeg(b.north) + osmMdeg(b.south)) / 2;
  const nb = Object.assign({}, b, {north: osmInvMdeg(mid + half), south: osmInvMdeg(mid - half)});
  if(owpSane(nb)){ o.box = nb; o.err = ''; }
  else o.err = tt('osmworld.the_box_cannot_take_this_maps');
  owpSide(); owpDraw();
}

function owpDrawMode(){
  const o = state.owp;
  o.draw = !o.draw;
  owpSide();
}

async function owpFile(input){
  const f = input.files && input.files[0];
  if(!f) return;
  const txt = await f.text(), o = state.owp, v = {};
  txt.split(/\r?\n/).forEach(line => {
    const m = line.match(/^\s*(north|south|east|west|rotation)\s*=\s*([-+\d.eE]+)/i);
    if(m) v[m[1].toLowerCase()] = parseFloat(m[2]);
  });
  // a coordinate of exactly 0 is a coordinate: Mylae's loader drops it
  const nb = {north: v.north, south: v.south, west: v.west, east: v.east, rotation: v.rotation || 0};
  if(!osmBoxOk(nb) || !owpSane(nb)){ o.err = tt('osmworld.that_file_has_no_usable_north'); owpSide(); return; }
  o.box = nb; o.err = '';
  owpHome(); owpSide(); owpDraw();
}

/* ---------- places, anywhere ---------- */

async function owpSearch(){
  const o = state.owp, el = document.getElementById('owpQ');
  if(el) o.q = el.value;
  if(!o.q.trim() || o.busy) return;
  o.busy = true; o.err = ''; owpSide();
  let r;
  try{ r = await api.get(`/api/osm/world?q=${enc(o.q)}`, {label: tt('osmworld.searching_openstreetmap')}); }
  catch(e){ r = {error: errText(e)}; }
  if(state.owp !== o) return;
  o.busy = false;
  if(r.error){ o.err = r.error; o.results = null; }
  else { o.results = r.results || []; o.pick = o.results.length ? 0 : -1; }
  owpSide(); owpDraw();
}

function owpGo(i){
  const o = state.owp, p = o.results[i];
  if(!p) return;
  o.pick = i;
  if(p.extent){
    const e = p.extent;
    owpLook(e.west, e.east, osmMdeg(e.south), osmMdeg(e.north));
  } else {
    const [cw, ch] = owpSize();
    o.view.z = Math.max(o.view.z, 8);
    const S = owpWorld(o.view.z);
    o.view.cx = (p.lon + 180) / 360 * S; o.view.cy = (1 - osmMdeg(p.lat) / 180) / 2 * S;
  }
  owpDraw();
}

//: A box around a place's extent, unturned, grown to the map's shape when that
//: is kept (never shrunk, so the whole place stays inside)
function owpFitPlace(i){
  const o = state.owp, p = o.results[i];
  if(!p || !p.extent) return;
  const e = p.extent;
  let w = e.west, ea = e.east, n = osmMdeg(e.north), s = osmMdeg(e.south);
  if(o.lock){
    const want = owpWant();
    if((ea - w) / Math.max(n - s, 1e-9) > want){
      const half = (ea - w) / want / 2, mid = (n + s) / 2; n = mid + half; s = mid - half;
    } else {
      const half = (n - s) * want / 2, mid = (w + ea) / 2; w = mid - half; ea = mid + half;
    }
  }
  const nb = {north: osmInvMdeg(n), south: osmInvMdeg(s), west: w, east: ea, rotation: 0};
  if(!owpSane(nb)){ o.err = tt('osmworld.that_place_is_too_big_for'); owpSide(); return; }
  o.box = nb; o.err = ''; o.pick = i;
  owpHome(); owpSide(); owpDraw();
}

/* ---------- out ---------- */

async function owpUse(){
  const o = state.owp;
  if(!o || !owpSane(o.box)) return;
  const b = Object.assign({}, o.box);
  if(!osmRot(b)) delete b.rotation;
  if(o.mode === 'campaign' && state.mnw){
    // 87e: back to the new-map form, which plans it
    Object.assign(state.mnw.f, {shape: 'real', box: b, width: o.W,
                                settlements: o.places.map(p => Object.assign({}, p))});
    state.mnw.plan = null;
    owpClose();
    if(typeof mszPaint === 'function') mszPaint();
    return;
  }
  owpClose();
  // Python makes the shape exact (osmmap.fit) when the shape is being kept
  await osmBoxPost(Object.assign({box: b}, o.lock ? {fit: 'width'} : {}));
}
