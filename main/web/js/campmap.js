/* campmap.js - Campaign Map: the renderer

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it. */
/* =====================================================================
   THE CAMPAIGN MAP - ten TGA layers, one canvas.

   Phase 16c built the renderer: it draws, it pans, it zooms and it tells you
   which tile is under the cursor. Phase 16d added the three things that make
   it readable and the one that makes it an editor - the layer stack remembered
   between sessions, a legend in which a layer's "nothing here" colour stops
   being drawn, a probe naming one tile on all ten layers at once, and the
   region record itself with its Code View. Phase 16e made it an editor of the
   pixels as well: campaint.js arms a brush over this canvas, writes through
   `cmapPixels` and repaints through `cmapAfterPaint`, and everything in this
   file that reads a layer reads the painted copy rather than the picture that
   arrived. It still does not validate; 16f is the validator.

   THE BROWSER NEVER PARSES A TGA. Python decodes every layer, projects it to
   one pixel per tile and serves PNG from /api/map/layer; the manifest at
   /api/map says what the layers are and what every region colour means. That
   is the "one engine" rule: there is one region index, one set of colour
   tables and one file writer, and they are all on the Python side. It is also
   what makes 16e's undo and backups possible at all.

   Four rules keep this fast, and all four are answers to something a reference
   tool does. Demir's editor nulls the layer canvas on every painted pixel, so
   the next render re-uploads the whole image - forty full-image uploads inside
   one 40px drag - and rebuilds its terrain composite over ~820k pixels with
   seven string-keyed Map lookups each. None of that is a language problem:

     1. ONE COMPOSITE, BUILT WHEN THE LAYER SET CHANGES. Not per frame, not
        per pointer event. Pan and zoom never touch it - they only decide which
        part of it to copy.
     2. ONLY THE VISIBLE SUB-RECT IS COPIED. At zoom 20 the screen holds a few
        hundred tiles; blitting all 248,370 of DaC's would be work thrown away.
     3. DIRTY RECTANGLES. Moving the cursor one tile repaints two small
        rectangles - the cell it left and the cell it entered - not the canvas.
     4. NOTHING O(PIXELS) ON THE INTERACTION PATH. Picking is a lookup in a
        colour table the manifest brought. The one per-pixel pass in this file
        builds a selected region's outline, and it runs on the click that
        selects, once, and is cached.

   THE PICKED PIXEL IS THE PIXEL UNDER THE CURSOR, at every zoom. The whole
   transform is two lines - a tile's left edge is `ox + tx*zoom`, and the tile
   under a point is `floor((x - ox)/zoom)` - which are exact inverses of each
   other at any zoom and any device pixel ratio. Everything drawn on the map,
   markers included, goes through the same two lines rather than a second copy
   of the arithmetic, because a second copy is how a marker ends up a pixel off
   the thing it marks.

   Three coordinate systems, same as the Python side, and every name here says
   which one it means:
     image   (0,0) top-left, y down. The canvas, and the layer PNGs.
     game    (0,0) bottom-left, y up. What descr_strat.txt writes.
     screen  CSS pixels in the canvas. Multiplied by DPR only at the very edge.
   ===================================================================== */

/* Zoom is in screen pixels per tile. The floor is below one because DaC's map
   is 510x487 and a small window should still be able to show all of it; the
   ceiling is where one tile fills a quarter of a 1080p screen, which is as far
   in as anyone can want to place a settlement pixel. */
const CMAP_ZOOM_MIN = 0.25, CMAP_ZOOM_MAX = 64;
//: A press that travelled less than this is a pick; more, and it was a pan.
//: Same rule and same number as the UV editor, so the two feel alike.
const CMAP_DRAG_SLOP = 4;
//: Below this, a tile is too small to draw a settlement or port glyph on and
//: the marker pixels in the regions layer say it better by themselves.
const CMAP_GLYPH_ZOOM = 3;

/* 20a, D8: what the river overlay is drawn in until somebody picks otherwise.

   Not any of the three colours it replaces. `map_features.tga` writes a river
   (0,0,255), a crossing (0,255,255) and a source (255,255,255), and the first
   of those is near-black against the ground types the overlay is meant to be
   read over. This is a light blue with enough luminance to sit on both the
   ground layer's greens and the region layer's darker provinces. */
const CMAP_RIVER_RGB = [86, 180, 255];

/* 30: what may go under a tile the terrain could not draw.

   Reported from the beta as "the pink is too jarring on the campaign map".
   TWMapReader draws a texture it cannot find magenta and 23a took that rule as
   it stands; it is the right default and it is not always the right picture to
   work against.

   **A choice of how a gap is drawn and never a choice to hide one.** The count
   stays on the layer row and `terrain.texture` stays in the Check panel
   whichever of these is picked - the locked rule is that a baseline shows and
   stops blocking but never hides, and 23a's own is that a picture of the
   terrain says what it could not draw.

   The order is the server's `gap_fills` and this is only the fallback for a
   build that answers an older shape; `mapterrain.GAP_FILLS` is the authority
   on what the drawing will take. */
const CMAP_GAPS = ['magenta', 'neutral', 'sea'];
const CMAP_GAP_LABELS = {magenta: tt('campmap.pink'), neutral: tt('campmap.neutral'), sea: tt('campmap.sea')};
/* Which one a map with no habit saved opens on.

   Pink is the loudest on purpose and that is what a gap wants while the terrain
   is the thing being worked on, not what it wants on every map that opens.
   A name rather than `CMAP_GAPS[0]`: the order of that list is the server's own
   `gap_fills` and stays it.

   Deliberately not `mapterrain.GAP_DEFAULT`, which is still pink. That one
   answers the other question - what a request naming no gap is drawn with -
   and this screen names one on every fetch. */
const CMAP_GAP_DEF = 'neutral';

/* M18: whether the 3D mode is up, asked in the way this file asks anything of
   a file loaded after it.

   `typeof` and not a bare call, the same as `rszApply` and `cpaintRowOpen`
   further down: the node harnesses in `tests/test_maplayers.py` and
   `tests/test_mapquery.py` load THIS file on its own to run its pixel passes,
   and a bare reference to a name map3d.js declares would fail them. */
const cmap3d = () => typeof cm3On === 'function' && cm3On();

/* ---------- 28a: the side column is a tab strip, not a stack ----------
   ---------- 49: and the strip is two of them ----------

   `#cmSide` was sixteen panels appended one under the last - the mod header,
   the read's own findings, and then Campaigns, Find, Views, Check, Query,
   Paint, Markers, Events, Layers, the picked tile, Delete, Settlement, Forts,
   Characters, Campaign settings and Strat models. On a 1600px window the strat
   models sat four screens below the fold, which is a column you scroll rather
   than a menu you use.

   **A tab is a GROUP of panels, not one panel.** Sixteen tabs would be the same
   column laid on its side. These six are the six errands the screen is for:
   choosing what is read, checking it, asking it questions, painting it, looking
   at one province, and the campaign that runs on it.

   **49: and a group's panels are a strip of their own rather than a stack.**
   28a grouped them and then put every panel of a group one under the next,
   which is the column again as soon as a group has seven of them - Province
   did. Each group now carries a list of SUB-TABS and one of them is showing,
   so `CMAP_TABS` is two levels deep and `cmapTabPanels` is what flattens it.

   **Validate is a tab of its own, and the user asked for it by name.** Mylae's
   map screen is `Strat` / `Validate` / `3D` across the top with the whole of his
   validation behind the middle one, and that placement is better than a section
   in a stack of sixteen. What goes behind ours is the larger half anyway: 32
   rules with a severity, a baseline and auto-fixes, against his eight checks.

   **The layers are not in here**, and that is 20a's ruling standing: the stack
   is the ten files the map is made of and it is what the number keys tick, so
   it is not behind a tab. 50 moved it off this column altogether - it is a
   button at the foot of the map and a panel over it, `cmapLayPop` - which is
   the same ruling and the rest of it: ticking a layer while reading a finding
   is the ordinary errand on this screen, and now it does not cost the tab body
   45% of its height or vanish when the column is collapsed.

   The ids are the ones every panel module already writes into
   (`document.getElementById('cmPick')` and its fifteen siblings), so grouping
   them cost those files nothing: each group is a `<div>` that is hidden or not,
   each sub-tab is a `<div>` inside it that is hidden or not, and every panel
   stays in the DOM and keeps its own state. Strat models is not in the list any
   more - 49 moved it to the Models Editor, where a mod's models are. */
const CMAP_TABS = [
  {id: 'map', label: tt('campmap.map'), icon: '\u{1F5FA}',
   title: tt('campmap.tab_map_title'),
   subs: [
     {id: 'camps', label: tt('campmap.campaigns'), panels: ['cmCamps'],
      open: {fn: 'cbrToggle', at: 'cbr'},
      title: tt('campmap.which_campaign_of_this_mod_the')},
     {id: 'find', label: tt('common.find'), panels: ['cmFind'],
      open: {fn: 'cfdToggle', at: 'cfd'},
      title: tt('campmap.go_to_a_province_by_name')},
     {id: 'views', label: tt('campmap.views'), panels: ['cmViews'],
      open: {fn: 'cvwToggle', at: 'cvw'},
      title: tt('campmap.saved_ways_of_reading_this_map')},
     {id: 'fe', label: tt('campmap.front_end'), panels: ['cmFE'],
      open: {fn: 'cfeToggle', at: 'cfe'},
      title: tt('campmap.the_picture_the_campaign_selection_screen')},
     {id: 'size', label: tt('campmap.size'), panels: ['cmSize'],
      open: {fn: 'mszToggle', at: 'msz'},
      title: tt('campmap.tab_size_title')},
     {id: 'gen', label: tt('campmap.generate'), panels: ['cmGen'],
      open: {fn: 'mgnToggle', at: 'mgn'},
      title: tt('campmap.tab_gen_title')},
     {id: 'osm', label: tt('campmap.real_world'), panels: ['cmOsm'],
      open: {fn: 'osmToggle', at: 'osm'},
      title: tt('campmap.tab_osm_title')},
   ]},
  {id: 'check', label: tt('campmap.validate'), icon: '\u2713',
   title: tt('campmap.tab_check_title'),
   subs: [
     {id: 'findings', label: tt('campmap.findings'), panels: ['cmFindings'],
      title: tt('campmap.what_reading_the_map_already_found')},
     {id: 'rules', label: tt('campmap.rules'), panels: ['cmCheck'],
      open: {fn: 'cchkToggle', at: 'cchk'},
      title: tt('campmap.the_41_rules_their_severity_the')},
   ]},
  {id: 'query', label: tt('campmap.query'), icon: '\u2315',
   title: tt('campmap.ask_the_map_a_question_and'),
   subs: [
     {id: 'query', label: tt('campmap.query'), panels: ['cmQuery'],
      open: {fn: 'cqToggle', at: 'cq'},
      title: tt('campmap.ask_the_map_a_question_and')},
   ]},
  {id: 'paint', label: tt('campmap.paint'), icon: '\u270E',
   title: tt('campmap.tab_paint_title'),
   subs: [
     {id: 'create', label: tt('common.create'), panels: ['cmCreate'],
      title: tt('campmap.add_regions_settlements_ports_characters_and')},
     {id: 'brush', label: tt('campmap.brush'), panels: ['cmPaint'],
      title: tt('campmap.tab_brush_title')},
     {id: 'clim', label: tt('campmap.climates'), panels: ['cmClim'],
      title: tt('campmap.the_climates_this_mod_declares_and')},
     {id: 'marks', label: tt('campmap.markers'), panels: ['cmMarks'],
      title: tt('campmap.settlements_characters_forts_watchtowers_resourc')},
     {id: 'events', label: tt('common.events'), panels: ['cmEvents'],
      open: {fn: 'cevToggle', at: 'cev'},
      title: tt('campmap.the_campaigns_scripted_events_and_its')},
   ]},
  {id: 'place', label: tt('common.province'), icon: '\u25C9',
   title: tt('campmap.tab_place_title'),
   subs: [
     // `cmDel` and `cmRecolour` are not sub-tabs of their own: neither is ever
     // open except on a click of its own button on the record, so they sit in
     // the DOM beside the record that opens them.
     {id: 'record', label: tt('campmap.region'), panels: ['cmPick', 'cmDel', 'cmRecolour'],
      title: tt('campmap.the_record_of_the_province_under')},
     {id: 'rebels', label: tt('campmap.rebels'), panels: ['cmRebels'],
      title: tt('campmap.which_rebel_pool_this_province_spawns')},
     {id: 'mercs', label: tt('campmap.mercenaries'), panels: ['cmMercs'],
      open: {fn: 'mcpToggle', at: 'mcp'},
      title: tt('campmap.tab_mercs_title')},
     {id: 'settle', label: tt('common.settlement'), panels: ['cmSettle'],
      title: tt('campmap.the_settlement_standing_on_this_province')},
     {id: 'chars', label: tt('common.characters'), panels: ['cmChars'],
      title: tt('campmap.the_people_this_campaign_starts_on')},
     {id: 'forts', label: tt('campmap.forts'), panels: ['cmForts'],
      open: {fn: 'cftToggle', at: 'cft'},
      title: tt('campmap.the_forts_and_watchtowers_this_campaign')},
   ]},
  {id: 'camp', label: tt('campmap.campaign'), icon: '\u2691',
   title: tt('campmap.the_campaigns_own_settings'),
   subs: [
     {id: 'settings', label: tt('campmap.settings'), panels: ['cmCamp'],
      open: {fn: 'cjToggle', at: 'cj'},
      title: tt('campmap.what_descr_strat_txt_says_about')},
   ]},
];

/* The two strips, read off one table - 49.

   **A tab is a GROUP and a sub-tab is one panel**, which is the shape the user
   asked for by pointing at Mylae's screen: `Strat / Validate / 3D` across the
   top and, under whichever of those is up, a row of its own. 28a put six groups
   over sixteen panels and then stacked every panel of a group down one scroll;
   this shows one at a time, so the column is a screen rather than a column you
   scroll.

   Everything below reads `CMAP_TABS` and nothing else, so a panel that moves
   moves in one place. `cmapTabPanels` is the flat list a group owns and it is
   what `renderCampmap` writes into the DOM - every panel of every group is
   still in the DOM and still keeps its own state, exactly as 28a had it. */
//: The sub-tabs a Rome campaign has: the map read and looked over, and the two
//: records that save the way Medieval II's do
const CMAP_ROME_SUBS = ['camps', 'find', 'views', 'findings', 'query', 'record', 'settle'];
const cmapSubs = t => (t.subs || []).filter(s =>
  !(state.cmap && romeMod(state.cmap.mod)) || CMAP_ROME_SUBS.includes(s.id));
const cmapTabPanels = t => cmapSubs(t).reduce((a, s) => a.concat(s.panels), []);

//: Which sub-tab is up in a group, defaulting to its first. A group whose saved
//: sub-tab this build no longer has falls to the first rather than to nothing.
function cmapSubId(tab){
  const c = state.cmap, t = CMAP_TABS.find(x => x.id === tab);
  if(!t || !cmapSubs(t).length) return '';
  const want = c && c.sub ? c.sub[tab] : '';
  return cmapSubs(t).some(s => s.id === want) ? want : cmapSubs(t)[0].id;
}

//: The class a panel div carried in the flat stack, for the four that had one.
//: Kept as a table rather than in `CMAP_TABS` so that the grouping stays a list
//: of ids and nothing else - which is what the suite reads it as.
const CMAP_SIDE_CLASS = {cmPick: 'cmpick', cmSettle: 'cmsettle',
                         cmChars: 'cmchars', cmCamp: 'cmcamp'};

//: Which tab holds a panel, by the id the panel's own module writes into.
//: Empty for the mod header, which is not in the strip at all - and for
//: `cmLayers`, which is not even in this column any more (50).
const cmapTabOf = panel =>
  (CMAP_TABS.find(t => cmapTabPanels(t).includes(panel)) || {}).id || '';

//: And which sub-tab of that group holds it. Null when the panel is in neither.
const cmapSubOf = panel => {
  for(const t of CMAP_TABS)
    for(const sb of cmapSubs(t))
      if(sb.panels.includes(panel)) return {tab: t.id, sub: sb.id};
  return null;
};

//: What the drag on the column's left edge is saved under. `splitInstall` owns
//: the live value in `state.settings`; `cmapLayerState` mirrors it so that a
//: named view carries the width with the rest of the reading.
const CMAP_SIDE_KEY = 'map_side_px';
const CMAP_SIDE_DEF = 336;    // the flex-basis .cmside opened at before 28a

function cmapTabsHtml(){
  const c = state.cmap;
  if(!c) return '';
  return `<div class="cmtabs" id="cmTabs">${CMAP_TABS.filter(t => cmapSubs(t).length).map(t => {
    const n = cmapTabBadge(t);
    return `<button class="cmtab${c.tab === t.id ? ' on' : ''}${
      c.fresh[t.id] ? ' fresh' : ''}" title="${esc(t.title)}"
      aria-pressed="${c.tab === t.id}" onclick="cmapTab('${t.id}')">${esc(t.label)}${
      n ? ` <i class="cmtabn">${esc(String(n))}</i>` : ''}</button>`;
  }).join('')}</div>`;
}

/* The second strip: the sub-tabs of whichever group is up.

   Drawn even when a group has only one - Query and Campaign both do - because a
   row that appears and disappears as you move along the top strip is a row that
   moves everything under it. One sub-tab draws as one button, already on, and
   the column below it stays where it was put. */
function cmapSubsHtml(){
  const c = state.cmap;
  if(!c) return '';
  const t = CMAP_TABS.find(x => x.id === c.tab);
  if(!t) return '<div class="cmsubs" id="cmSubs"></div>';
  const up = cmapSubId(t.id);
  return `<div class="cmsubs" id="cmSubs">${cmapSubs(t).map(sb =>
    `<button class="cmsub${up === sb.id ? ' on' : ''}" title="${esc(sb.title || sb.label)}"
      aria-pressed="${up === sb.id}" onclick="cmapSub('${t.id}','${sb.id}')">${esc(sb.label)}</button>`).join('')}</div>`;
}

/* Show one sub-tab, and OPEN the panel behind it.

   The opening is the point. Nine of these panels read nothing until somebody
   presses their own toggle, which was right when they were stacked - a column
   of sixteen panels that each fetched on sight is a screen that fetches
   sixteen times on load. Behind a sub-tab it is wrong: clicking `Forts` and
   getting a button that says `Forts` is one click the screen owes you. So
   choosing the sub-tab presses it, once, and only when it is not already open;
   nothing is read until the tab is chosen, which is the half of the old rule
   that was worth keeping. */
function cmapSub(tab, sub){
  const c = state.cmap, t = CMAP_TABS.find(x => x.id === tab);
  if(!c || !t) return;
  const sb = cmapSubs(t).find(x => x.id === sub);
  if(!sb) return;
  if(!c.sub) c.sub = {};
  c.sub[tab] = sub;
  c.tab = tab;
  c.hid = false;
  delete c.fresh[tab];
  cmapSidePaint();
  cmapSubOpen(sb);
  cmapSaveLayers();
}

//: Press a panel's own toggle, unless it is already open. `at` is where the
//: module keeps its state on `state`; a module that has not been opened at all
//: yet has nothing there, and that counts as closed.
function cmapSubOpen(sb){
  const o = sb && sb.open;
  if(!o) return;
  const k = state[o.at];
  if(k && k.open) return;
  const fn = window[o.fn];
  if(typeof fn === 'function') fn();
}

/* The number on a tab: only where there is a real count to put there.

   Validate carries the read's own findings, which used to be a banner pinned
   above everything and is now behind a tab - so the count is what stops that
   being a quieter screen rather than a tidier one. Nothing else has a number
   worth the ink. */
function cmapTabBadge(t){
  const c = state.cmap;
  if(t.id !== 'check' || !c || !c.man) return '';
  const f = c.man.findings || {};
  const n = (f.layers || []).length + (f.undeclared_land || []).length
          + (f.empty_records || []).length;
  return n || '';
}

//: The collapsed column: the same six tabs as icons, plus the way back out.
//: A control that collapses has to be reversible from the collapsed state,
//: which is why the rail exists at all.
function cmapRailHtml(){
  const c = state.cmap;
  if(!c) return '';
  return `<div class="cmrail" id="cmRail">
    <button class="cmtabx" onclick="cmapSideCollapse()"
      title="${ttA('campmap.open_the_column_again')}">‹</button>
    ${CMAP_TABS.map(t => `<button class="cmrailb${c.tab === t.id ? ' on' : ''}${
      c.fresh[t.id] ? ' fresh' : ''}" title="${esc(t.label)}"
      onclick="cmapTab('${t.id}')">${t.icon}</button>`).join('')}
  </div>`;
}

//: Show one tab. Also the way out of the collapsed rail, which is the one
//: control a collapse has to leave working.
function cmapTab(id){
  const c = state.cmap, t = CMAP_TABS.find(x => x.id === id);
  if(!c || !t) return;
  c.hid = false;
  c.tab = id;
  delete c.fresh[id];
  if(!c.sub) c.sub = {};
  c.sub[id] = cmapSubId(id);
  cmapSidePaint();
  cmapSubOpen(cmapSubs(t).find(x => x.id === c.sub[id]));
  cmapSaveLayers();
}

/* A panel that has just gained content, surfaced.

   The one thing that would make a strip worse than the stack it replaces:
   clicking a province fills `#cmPick`, `#cmSettle` and `#cmChars`, and if the
   strip is on another tab that click does nothing visible.

   So the tab holding the panel is switched to - **once per map**, and after
   that marked with a dot instead. Once, because the switch is only ever
   teaching you where a click lands, and it has taught you the first time it
   happens: from then on somebody on the Paint tab clicking province after
   province is somebody painting, and a screen that drags them to Province on
   every click is the annoyance rather than the help. The dot says the same
   thing and moves nothing.

   A collapsed column is never opened by this either. Collapsing is a decision
   and a click on the map is not a reason to overrule it, so the rail carries
   the mark. */
function cmapSurface(panel){
  const c = state.cmap, where = cmapSubOf(panel);
  if(!c || !where) return;
  const id = where.tab;
  if(c.tab === id && !c.hid && cmapSubId(id) === where.sub) return;
  if(c.hid || c.autoSwitched){
    c.fresh[id] = 1;
    cmapSidePaint();
    return;
  }
  c.autoSwitched = true;
  c.tab = id;
  if(!c.sub) c.sub = {};
  c.sub[id] = where.sub;
  delete c.fresh[id];
  cmapSidePaint();
  cmapSaveLayers();
}

//: The strip, the rail and which group is showing - repainted in place rather
//: than through `renderCampmap`, because every panel in those groups holds its
//: own scroll position and its own half-typed form.
function cmapSidePaint(){
  const c = state.cmap, side = document.getElementById('cmSide');
  if(!c || !side) return;
  side.classList.toggle('hid', !!c.hid);
  for(const t of CMAP_TABS){
    const g = document.getElementById('cmg_' + t.id);
    if(g) g.hidden = !!c.hid || c.tab !== t.id;
    const up = cmapSubId(t.id);
    for(const sb of cmapSubs(t)){
      const b = document.getElementById('cms_' + t.id + '_' + sb.id);
      if(b) b.hidden = sb.id !== up;
    }
  }
  const strip = document.getElementById('cmTabs');
  if(strip) strip.outerHTML = cmapTabsHtml();
  const subs = document.getElementById('cmSubs');
  if(subs) subs.outerHTML = cmapSubsHtml();
  const rail = document.getElementById('cmRail');
  if(rail) rail.outerHTML = cmapRailHtml();
  // collapsing takes the grab bar away with the column, and opening puts it
  // back at the width that was saved
  cmapWireSplit();
}

//: Collapse or open the column. Saved with the rest of the reading, so a map
//: last left with the column shut opens that way.
function cmapSideCollapse(){
  const c = state.cmap;
  if(!c) return;
  c.hid = !c.hid;
  cmapSidePaint();
  cmapSaveLayers();
  // the stage just got wider or narrower; its ResizeObserver resizes the
  // canvas and repaints, which is why neither happens here
}

/* ---------- opening the screen ---------- */

async function loadCampmap(keepWorkspace){
  const mod = state.src;
  const previous = state.cmap && state.cmap.mod === mod ? state.cmap : null;
  const campaign = previous ? previous.campaign || '' : '';
  const camera = previous ? {...previous.view} : null;
  const prior = keepWorkspace && state.cmap && state.cmap.mod === mod ? state.cmap : null;
  // The mode is restored from settings before the mod list has arrived, and a
  // dropped startup request can leave it never arriving (see uiFailedFiles in
  // core.js). Asking for the map of no mod answers "unknown mod", which is true
  // of the request and useless about the situation.
  if(!mod){
    main.innerHTML = `<div class="empty">${tt('campmap.no_mod_is_picked_yet_the')}</div>`;
    return;
  }
  if(!prior) main.innerHTML = `<div class="empty">${tt('campmap.reading_s_campaign_map_ten_layers',{mod:esc(mod)})}</div>`;
  let man;
  try{ man = await api.get(`/api/map?mod=${enc(mod)}`
    + (campaign ? `&campaign=${enc(campaign)}` : '')); }
  catch(e){
    if(stale('campmap', mod)) return;
    state.cmap = null;
    // A mod with no map of its own is the ordinary case, not a failure: most
    // mods ship units and let the game's own map stand. It reads as a 404 here
    // exactly like a real fault would, so the two are told apart by what the
    // server said rather than by the status.
    const why = errText(e);
    main.innerHTML = `<div class="empty" style="max-width:520px;margin:60px auto">
      <b>${esc(mod)}</b> ${tt('campmap.has_no_campaign_map_this_tool',{why:esc(why)})}<br><br>
      <button class="primary" onclick="loadCampmap()">${tt('campmap.try_again')}</button></div>`;
    return;
  }
  if(stale('campmap', mod)) return;
  state.cmap = cmapNew(mod, man);
  state.cmap.campaign = campaign;
  if(prior){
    const c = state.cmap;
    c.campaign = prior.campaign;
    c.tab = prior.tab;
    c.sub = Object.assign({}, prior.sub);
    c.hid = prior.hid;
    c.layPop = prior.layPop;
    c.view = Object.assign({}, prior.view);
    c.pick = prior.pick && prior.pick.slice();
    // These panels hold parsed campaign data. Their layout is retained through
    // the tab state above, but their records must be fetched again after a
    // write rather than painted from the old file.
    state.cset = null;
    state.cx = null;
    state.cj = null;
  }else state.cpin = null;
  // Saves re-read the same map. Fit belongs to opening a different map or
  // explicitly pressing Fit, not to saving a character, settlement or stroke.
  if(previous && camera && camera.fitted && previous.man.width === man.width
     && previous.man.height === man.height) state.cmap.view = camera;
  renderCampmap();
  // A restored pick has to wait for the region layer.  Picking first sees an
  // empty image, concludes that there is no province here, and clears the
  // settlement/region panels.  This used to make any map save appear to
  // unselect the province that was being edited.
  await cmapLoadLayers();
  // 23a: a habit kept between sessions, like the layer stack itself, so a map
  // last left showing its terrain opens showing it
  if(state.cmap.terrain.on) cmapTerrainLoad();
  if(prior && state.cmap.pick) cmapPick(state.cmap.pick);
}

/* The screen's whole state, in one object, rebuilt whenever the mod changes.

   `layers` is keyed by code and each entry owns its own <img>: a layer is
   fetched once and stays, so ticking it off and on again is free. `comp` is the
   composite - one canvas at map size that everything on screen is copied out
   of. `sel` and `hover` are tile coordinates or null, never a pixel colour,
   because the colour is a lookup away and a stale one would be a lie. */
/* ---------- what the screen remembers ---------- */

/* The layer stack, kept across sessions in `map_layers` on /api/settings.

   Same reasoning and the same road as `pane_sizes` in core.js: which layers a
   person works with, how transparent they want the provinces over the ground,
   and which draw on top are facts about how they read a map, not about the mod
   they happen to have open. 16c built all three controls and remembered none of
   them, so every visit started at the defaults.

   Kept per USER, not per mod, and that is deliberate: the layer codes are the
   engine's own ten and mean the same thing in every mod there is. What is not
   kept is anything about a particular map - the view, the selection and the
   picked tile all start fresh, because they are about a place rather than a
   habit. */
function cmapSettings(){
  const s = state.settings || (state.settings = {});
  const m = s.map_layers && typeof s.map_layers === 'object' ? s.map_layers : {};
  if(!m.on || typeof m.on !== 'object') m.on = {};
  if(!m.opacity || typeof m.opacity !== 'object') m.opacity = {};
  if(!m.hide || typeof m.hide !== 'object') m.hide = {};
  if(!Array.isArray(m.order)) m.order = [];
  // 20a's two ways of reading a layer rather than looking at it. Both are
  // habits rather than facts about a mod, so they are kept beside the rest.
  if(!m.river || typeof m.river !== 'object') m.river = {};
  if(!Array.isArray(m.river.rgb) || m.river.rgb.length !== 3)
    m.river.rgb = CMAP_RIVER_RGB.slice();
  s.map_layers = m;
  return m;
}

/* The layer stack as one plain object, in the shape settings.json keeps it.

   Split out of `cmapSaveLayers` by 20b, T9, and the split is the whole of that
   item's design: a named view preset is this same snapshot with a name on it,
   so there is one description of what the layer stack is and `mapviews.js`
   copies rather than re-derives it. Adding a switch to this screen adds it to
   both the remembered stack and every preset, in one place. */
function cmapLayerState(){
  const c = state.cmap;
  if(!c) return {};
  const m = {order: c.order.slice(), on: {}, opacity: {}, hide: {}};
  for(const [code, L] of Object.entries(c.layers)){
    m.on[code] = !!L.on;
    m.opacity[code] = L.opacity;
    if(L.hide.size) m.hide[code] = [...L.hide];
  }
  m.river = {on: !!c.rivers, rgb: c.riverRgb.slice()};
  m.height_alpha = !!c.heightAlpha;
  // 23a: the third reading, kept beside the other two, and 23b's season
  m.terrain = !!(c.terrain && c.terrain.on);
  m.terrain_season = (c.terrain && c.terrain.season) || 'summer';
  m.terrain_gap = (c.terrain && c.terrain.gap) || CMAP_GAPS[0];   // 30
  /* M18: the height scale and the water plane, which are habits about how the
     3D looks. `on` is deliberately NOT here - see `cm3Toggle`: every other
     switch on this screen is a way of reading a flat map and costs nothing to
     open into, and this one opens a WebGL context. */
  if(c.d3) m.d3 = {height: c.d3.height, water: !!c.d3.water};
  else delete m.d3;   // nothing saved is what `cm3State` falls to its own defaults on
  m.tip = c.tip !== false;
  // 20c, T4: settlement names are a way of looking at the map, not a place
  m.labels = !!c.labels;
  m.faction_names = !!c.fnOn;                 // 97b
  m.icons = c.icons !== false;                // 97c
  /* 28a: the strip's three habits. "The Validate tab, the column this wide"
     is as much a way of reading a map as which layers are ticked, so they ride
     here and are therefore in every named view for nothing.

     The width is a MIRROR: `splitInstall` owns the live value under
     `CMAP_SIDE_KEY` in settings, the same as the 3D dock and the BMDB browser,
     and this copies it so a preset can carry it. A preset saved before 28a has
     none of the three and falls to the defaults below, which is what that view
     looked like when it was saved. */
  m.tab = c.tab;
  // 49: the sub-tab each group is on. Normalised through `cmapSubId` so what
  // is written is always a sub-tab this build has, never a stale id.
  m.sub = {};
  for(const t of CMAP_TABS) m.sub[t.id] = cmapSubId(t.id);
  m.side_hid = !!c.hid;
  // 50: whether the layer stack is open over the map. A habit like the paint
  // row below it and the tab above it.
  m.layer_panel = !!c.layPop;
  // 28b: whether the toolbar's paint row is showing. A habit like the rest -
  // arming the brush is not, so `p.on` stays out of here and out of every view.
  m.paint_row = typeof cpaintRowOpen === 'function' ? cpaintRowOpen() : true;
  m.side_px = +(state.settings && state.settings[CMAP_SIDE_KEY]) || 0;
  return m;
}

let cmapSaveTimer = 0;
//: Coalesced: dragging an opacity slider fires `input` per pixel of travel, and
//: settings.json is rewritten whole either way.
function cmapSaveLayers(){
  const c = state.cmap, m = cmapSettings();
  if(!c) return;
  Object.assign(m, cmapLayerState());
  clearTimeout(cmapSaveTimer);
  cmapSaveTimer = setTimeout(() => {
    // `.catch` and not try/catch: `api.post` is async, so it rejects rather
    // than throwing and a synchronous catch never runs. See core.js's
    // `startHeartbeat`.
    api.post('/api/settings', {map_layers:m}).catch(() => {});
  }, 400);
}

/* Everything about how the map is READ, back to how it first opens.

   Asked for by a user after 20c: the screen remembers a dozen habits across
   sessions (`map_layers`) and three panels hold filters of their own, and when
   the map looks wrong there was no way back but to undo each one by hand. This
   is the one way back. It is the defaults `cmapNew` falls to with nothing
   saved - each layer's own `on`, `opacity` and blank colour, the server's
   order, the terrain textures on in summer with a neutral gap, the rivers and
   heights readings off, and the tooltip and the settlement names on
   - plus the query panel's colouring and filters, the marker layer, 28a's tab
   strip and column width, and the zoom, and it saves the result so the next
   session opens the same way.

   What it does NOT touch, because none of it is a habit: named view presets
   (`map_views`, somebody's own work), the campaign being read, unsaved paint
   strokes and the forms on the right. */
function cmapResetView(){
  const c = state.cmap;
  if(!c) return;
  if(!confirm(tt('campmap.reset_view_confirm')))
    return;
  for(const l of c.man.layers){
    const L = c.layers[l.code];
    if(!L) continue;
    L.on = !!l.on && l.present;
    L.opacity = l.opacity;
    L.hide = new Set(l.blank ? [l.blank.key] : []);
    L.masked = null; L.maskKey = ''; L.ramp = null;
  }
  c.order = cmapOrder(c.man, []);
  c.rivers = false; c.riverRgb = CMAP_RIVER_RGB.slice();
  c.heightAlpha = false; c.tip = true; c.labels = true; c.lab = null;
  c.fnOn = true;                              // 97b: the faction names, back on
  c.icons = true;                             // 97c: and the icons
  // 28a: the strip's three habits are habits like the rest, so the one way
  // back puts them back - first tab, column open, default width
  c.tab = CMAP_TABS[0].id; c.sub = {};
  c.layPop = false;                           // 50: the stack, shut again
  c.hid = false; c.fresh = {}; c.autoSwitched = false;
  cmapSettings().paint_row = true;            // 28b
  state.settings[CMAP_SIDE_KEY] = 0;
  api.post('/api/settings', {[CMAP_SIDE_KEY]: 0}).catch(() => {});
  // the pictures are kept, not thrown away: they are a megabyte each that the
  // server built and nothing about them has changed, so turning the reading
  // back on is instant
  c.terrain.on = true; c.terrain.season = 'summer';
  c.terrain.gap = CMAP_GAP_DEF; c.terrain.shot = {};   // 30
  c.overlay = null; c.overlayEdge = null; c.overlayKey = '';
  c.overlayAlpha = 0.85; c.overlayFill = 'solid';
  c.comp = null; c.compKey = '';
  // M18: the mode off, the height scale and the water back to what a map with
  // nothing saved opens with. The context goes with it rather than being left
  // holding a canvas `renderCampmap` is about to replace.
  if(typeof cm3Stop === 'function') cm3Stop();
  c.d3 = null;
  delete cmapSettings().d3;
  // the query panel and the marker layer are panels of their own; nulling them
  // is how cmapSetCampaign resets them too, and each rebuilds closed and empty
  state.cq = null; state.cmk = null;
  activity(tt('campmap.map_layer'), tt('campmap.reset_the_map_to_its_defaults'));
  cmapSaveLayers();
  renderCampmap();
  for(const code of c.order) if(c.layers[code].img) cmapMask(c, code);
  cmapLoadLayers();
  // the season's picture was thrown away with `shot` above, and the terrain is
  // one of the defaults now, so the reset fetches it the way opening does
  if(c.terrain.on) cmapTerrainLoad();
  cmapFit();
  toast(tt('campmap.the_map_is_back_to_its'));
}

/* The saved draw order, reconciled with the layers this manifest actually has.

   A saved order is a list of codes written by an older run of the tool, and the
   two ways it can be wrong are both ordinary: a layer the manifest no longer
   lists (it was renamed, or this build knows fewer) and a layer the saved list
   never saw. Codes that are still real keep their saved place, anything new
   goes where the server put it, and nothing is dropped or invented. */
function cmapOrder(man, saved){
  const real = man.layers.map(l => l.code);
  // Not a list at all is one of the ways it can be wrong, and 20b is what made
  // that reachable: a preset comes out of settings.json, which is a file a
  // person can open. Reconciling against the manifest means not trusting the
  // type either.
  const out = (Array.isArray(saved) ? saved : []).filter(c => real.includes(c));
  for(let i = 0; i < real.length; i++)
    if(!out.includes(real[i])) out.splice(Math.min(i, out.length), 0, real[i]);
  return out;
}

/* The screen's whole state, in one object, rebuilt whenever the mod changes.

   `layers` is keyed by code and each entry owns its own <img>: a layer is
   fetched once and stays, so ticking it off and on again is free. `comp` is the
   composite - one canvas at map size that everything on screen is copied out
   of. `sel` and `hover` are tile coordinates or null, never a pixel colour,
   because the colour is a lookup away and a stale one would be a lie.

   A layer also carries a `hide` set of packed colour keys and the `masked`
   canvas that set produced. Both start from the manifest's own `blank` - the
   colour that layer uses for "there is nothing here" - so features and trade
   routes open as overlays rather than as a sheet over the map, before any
   legend has been fetched. */
function cmapNew(mod, man){
  const byKey = new Map();
  for(const r of man.regions) byKey.set(r.key, r);
  const saved = cmapSettings();
  const layers = {};
  for(const l of man.layers){
    const hide = (l.code in saved.hide) ? (saved.hide[l.code] || [])
               : (l.blank ? [l.blank.key] : []);
    layers[l.code] = {
      def: l,
      on: (l.code in saved.on ? !!saved.on[l.code] : l.on) && l.present,
      opacity: typeof saved.opacity[l.code] === 'number'
        ? saved.opacity[l.code] : l.opacity,
      img: null, loading: false, failed: '',
      hide: new Set(hide), masked: null, maskKey: '',
      // 20a: how many tiles the river overlay drew out of this layer, and the
      // 256-entry height ramp T2's transparency is read off. Both are produced
      // by the mask pass and both are null until it has run.
      rivertiles: 0, ramp: null,
      // the browser's own readable/writable copy of this layer's pixels, made
      // on first need and from then on the truth about the layer - see
      // cmapPixels. 16c kept one of these for the region layer alone.
      cv: null, px: null,
      legend: null, legendBusy: false, legendErr: '', open: false,
    };
  }
  return {
    mod, man, byKey,
    /* 20b, D14: which campaign every route that takes one is asked for.

       Empty means the server's own fallback (`imperial_campaign`), which is
       what every request on this screen carried before 20b, so an empty string
       is the same behaviour rather than a missing value. It starts empty on
       every mod and is NOT remembered between sessions, which is the mirror of
       16d's ruling about the layer stack: the layer codes are the engine's own
       ten and mean the same thing everywhere, so they are a habit worth
       keeping; a campaign is one mod's own folder and remembering it would mean
       opening a mod into a campaign that only the last mod had. */
    campaign: '',
    // draw order is the server's until somebody has moved a layer, and then it
    // is theirs - the arrows move a layer within this array and nothing else
    // has to know
    order: cmapOrder(man, saved.order),
    layers,
    comp: null, compKey: '',
    // 16g's colouring: the region layer recoloured through a table the server
    // built, drawn over the whole stack. Null when nothing is themed.
    overlay: null, overlayEdge: null, overlayKey: '', overlayAlpha: 0.85,
    // 23b, T12: `solid` lays the colouring over the map, `tint` colours what is
    // already there and keeps its light. See `cmapThemeDraw`.
    overlayFill: 'solid',
    // 20a's two readings. `rivers` lifts the three river colours out of the
    // features layer and draws them in `riverRgb` alone; `heightAlpha` draws
    // the heights layer as transparency instead of as grey. Both live on the
    // screen rather than on the layer because each belongs to exactly one
    // layer and there is nothing to key them by.
    rivers: !!(saved.river && saved.river.on),
    riverRgb: (saved.river && saved.river.rgb) || CMAP_RIVER_RGB.slice(),
    heightAlpha: !!saved.height_alpha,
    /* 23a, D7 and T1: the ground drawn with the game's own aerial textures.

       A third reading of a layer, and it lives here for the reason the two
       above do - it is `map_ground_types.tga` and `map_climates.tga` read the
       way the engine reads them, not an eleventh file. What is different is
       that Python draws it: it is several pixels a tile rather than one, so it
       cannot go through the mask pass or into the composite, and it arrives as
       one picture that is blitted under the stack. `scale` is how many of its
       pixels a tile is, which is the whole of the arithmetic on this side. */
    terrain: {on: saved.terrain === undefined ? true : !!saved.terrain,
              img: null, scale: 1, loading: false,
              failed: '', facts: null, key: '', stale: false,
              // 30: what goes under a tile with no texture. A habit like the
              // season, so it rides in `cmapLayerState` and a saved view puts
              // it back - and it is baked into the PNG, which is why it is in
              // the request and in the cache key rather than a CSS rule.
              gap: CMAP_GAPS.indexOf(saved.terrain_gap) >= 0
                   ? saved.terrain_gap : CMAP_GAP_DEF,
              // 23b: which texture column is drawn. The pictures are kept per
              // season once fetched, so flipping between them is a blit.
              season: saved.terrain_season === 'winter' ? 'winter' : 'summer',
              shot: {}},
    // 20c, T4: settlement names on the map, and the layout for the zoom on
    // screen - see maplabels.js. On with nothing saved: a map of unnamed
    // markers is the one that has to be read twice, and the layout leaves a
    // name off rather than letting two of them collide, so the count is the
    // zoom's and not two hundred at once. `undefined` and not falsy - somebody
    // who turned them off saved that, and it is a habit like the rest.
    labels: saved.labels === undefined ? true : !!saved.labels, lab: null,
    // 97b: each faction's name over its land, the default look - see
    // mapfactions.js. On with nothing saved, a habit like the names above.
    fnOn: saved.faction_names === undefined ? true : !!saved.faction_names, fn: null,
    // 97c: one switch over every icon on the map, on with nothing saved
    icons: saved.icons !== false,
    view: {zoom: 1, ox: 0, oy: 0, fitted: false},
    hover: null, sel: null, multi: new Set(), multiDetails: null,
    outline: null, outlineKey: -1,
    // 17e's tooltip: where the pointer is in the stage, whether the panel is
    // wanted at all, and whether a drag is holding it down
    ptr: null, tip: saved.tip !== false, tipHold: false, saidTip: '', tipKey: '',
    stageW: 0, stageH: 0,
    /* 28a: which tab of the strip is up, whether the column is collapsed to
       its rail, and which tabs have gained content since they were last
       looked at. `autoSwitched` is the once in "switched to, once": one
       automatic switch per map, and a dot on the tab for every one after. */
    tab: CMAP_TABS.some(t => t.id === saved.tab) ? saved.tab : CMAP_TABS[0].id,
    // 49: and which sub-tab is up inside each group, one entry per group so
    // that walking away from Province and back comes back to the panel you
    // left rather than to the first one
    sub: (saved.sub && typeof saved.sub === 'object') ? Object.assign({}, saved.sub) : {},
    hid: !!saved.side_hid, fresh: {}, autoSwitched: false,
    // 50: the layer stack over the map, shut until somebody opens it - see
    // `cmapLayPop`. The ten number keys tick a layer either way.
    layPop: !!saved.layer_panel,
    // the picked tile, what all ten layers say about it, and the region record
    // it belongs to with the working copy the form edits
    pick: null, probe: null, probeErr: '', det: null, busy: false,
    // which marker the pick landed on, if any, and the tile->region index 17c
    // answers it from
    marker: '', markerAt: null,
    ms: 0,
  };
}

/* `&campaign=…` for a request that takes one, or nothing at all.

   Every campaign-fed route on this screen has accepted a campaign since 16g and
   none of them was ever sent one: the server's fallback was the only campaign
   the browser could name. This is the one place that appends it, so a route
   added later cannot forget - and an empty `c.campaign` appends nothing, which
   is byte-for-byte the request 16g to 19b were making. */
function cmapCampQ(){
  const c = state.cmap;
  return (c && c.campaign) ? `&campaign=${enc(c.campaign)}` : '';
}

/* Read a different campaign, and drop everything that was read out of the last
   one. 20b, D14 - the browser lists and asks; this is what a pick costs.

   Five panels hold a parse of `descr_strat.txt` or something joined to it, and
   every one of them keys its state on the mod alone, because until now the
   campaign could not change without the mod changing. Rather than teach five
   files a second key, the screen that owns the campaign nulls what it
   invalidates and re-renders: each panel's own `…Open` then rebuilds from
   scratch and re-reads if it was open.

   Two things are deliberately kept. The paint session, because unsaved strokes
   are pixels on the base map and the base map is the same map whichever
   campaign reads it - throwing them away here would be a campaign switch that
   destroys work it has nothing to do with. And the view: the zoom and the pan
   are where you were looking, and a province does not move. */
function cmapSetCampaign(rel){
  const c = state.cmap;
  if(!c) return;
  const want = String(rel || '');
  if(want === (c.campaign || '')) return;
  // The one panel here with a dirty test of its own. The settlement and people
  // forms save per field through their own debounce and hold no unsaved copy
  // worth warning about; the events panel builds a whole block before it writes
  // anything, and that is the one somebody can lose.
  if(typeof cevDirty === 'function' && cevDirty()
     && !confirm(tt('campmap.switch_campaign_events_confirm'))) return;
  // 22a: and the forts panel, whose form is a line nobody has saved yet
  if(typeof cftDirty === 'function' && cftDirty()
     && !confirm(tt('campmap.switch_campaign_forts_confirm'))) return;
  c.campaign = want;
  // 20c: every field a pin can write into is one of the panels reset below
  state.cpin = null;
  // Which panels were open, so that switching campaign is not also a panel
  // switch: every one of these keys its state on the mod alone, so the reset
  // below takes it back to closed. They are re-opened through their own
  // toggles rather than by writing their flags, because a toggle is also what
  // knows to re-read - and re-reading is the point.
  const was = {cbr: state.cbr && state.cbr.open,
               cj: state.cj && state.cj.open,
               cev: state.cev && state.cev.open,
               cft: state.cft && state.cft.open,
               cq: state.cq && state.cq.open,
               cchk: state.cchk && state.cchk.open,
               cmk: state.cmk && state.cmk.on};
  // what was read out of the campaign that is being left
  state.cj = null; state.cx = null; state.cset = null;
  state.cmk = null; state.cev = null; state.cq = null; state.cchk = null;
  state.cft = null;
  c.det = null; c.cv = null; c.overlay = null; c.overlayEdge = null;
  c.overlayKey = '';
  activity(tt('campmap.campaign_browser'), tt('campmap.read_campaign',{campaign:want || tt('campmap.the_default_campaign')}));
  renderCampmap();
  if(was.cj) cjToggle();
  if(was.cev) cevToggle();
  if(was.cft) cftToggle();
  if(was.cq) cqToggle();
  if(was.cchk) cchkToggle();
  if(state.cmk && state.cmk.on !== !!was.cmk) cmkToggleLayer();
  if(was.cbr && state.cbr && !state.cbr.open) cbrToggle();
  // the region that was open, re-read out of the campaign now being read: who
  // holds it and what is standing in it are the campaign's answers, not the
  // map's, and the province itself has not moved
  if(c.sel && c.sel.name){
    cmapOpenRegion(c.sel.name);
    csOpen(c.sel.name);
    cmapOpenPeople(c.sel.name);
  }
  // and the map itself, when this campaign reads map files of its own
  cmapRefetchMap();
}

/* A campaign that ships its own map files is drawn from them (22b's follow-up).

   The engine reads each map file separately, a campaign folder's copy first,
   so Third Age Reforged's Fellowship campaign is its own map and DaC's two
   campaigns each have their own front-end picture. The server answers the
   manifest for the campaign picked, and every layer row says which file it
   is (`rel`). A layer whose file changed is dropped and fetched again; the
   rest, and the view, stay - so a switch between two campaigns that read the
   same base map costs one small request and draws nothing twice. */
async function cmapRefetchMap(){
  const c = state.cmap;
  if(!c) return;
  let man;
  try{ man = await api.get(`/api/map?mod=${enc(c.mod)}${cmapCampQ()}`); }
  catch(e){ toast('✗ ' + errText(e), 8000); return; }
  if(state.cmap !== c) return;
  const was = {};
  for(const l of c.man.layers) was[l.code] = l.rel || '';
  let changed = 0;
  for(const l of man.layers){
    const L = c.layers[l.code];
    if(!L) continue;
    if((l.rel || '') !== was[l.code]){
      changed++;
      Object.assign(L, {img: null, raw: null, cv: null, px: null, masked: null,
                        maskKey: '', legend: null, legendErr: '', failed: '',
                        loading: false});
      L.on = L.on && l.present;
    }
    L.def = l;
  }
  const regionsMoved = (man.regions || []).length !== (c.man.regions || []).length
    || JSON.stringify((man.campaign_map || {}).judged) !==
       JSON.stringify((c.man.campaign_map || {}).judged);
  c.man = man;
  if(regionsMoved || changed){
    c.byKey = new Map();
    for(const r of man.regions) c.byKey.set(r.key, r);
    c.comp = null; c.compKey = ''; c.outline = null; c.outlineKey = -1;
    c.lab = null; c.tipKey = ''; c.saidTip = '';
    // a selection is a province of the map that was on the screen
    if(c.sel) c.sel = man.regions.find(r => r.name === c.sel.name) || null;
  }
  // the brush paints the map on the screen (R-20261205-7BF35F): its palette
  // (the region list among it) is that map's, so it is read again
  if(state.cpaint){ state.cpaint.pal = null; if(state.cpaint.on) cpaintLoadPalette(); }
  renderCampmap();
  if(changed) cmapLoadLayers(); else { cmapCompose(); cmapPaint(); }
  // 23a: the composite is of the two layers THIS campaign reads, and its key
  // carries the campaign, so a campaign that ships its own climates gets its
  // own terrain. Fetched again rather than kept, for the same reason a layer is.
  if(c.terrain.on){
    c.terrain.img = null; c.terrain.key = ''; c.terrain.shot = {};
    cmapTerrainLoad();
  }
}

/* Where this campaign's map comes from, said under the Campaign button. Nothing
   at all for a campaign that ships no map file, which is most of them. */
function cmapHomeNote(){
  const c = state.cmap;
  const h = c && c.man && c.man.campaign_map;
  if(!h || !(h.own || []).length) return '';
  const own = h.own.map(f => `<code>${esc(f)}</code>`).join(', ');
  if(!h.judged)
    return `<div class="count">${tt('campmap.ships_its_own_so_that_layer',{campaign:esc(h.campaign),own,folder:esc(h.folder)})}</div>`;
  const readers = (h.readers || []).map(esc).join(', ');
  return `<div class="w-warn">${tt('campmap.reads_own_map',{campaign:esc(h.campaign),own,folder:esc(h.folder),readers_note:readers ? ttN('campmap.which_read_by',h.readers.length,{readers}) : ''})}</div>`;
}

/* Centre the map on a tile and pick it.

   One copy of six lines that were written three times: the query panel's jump
   to a province, the validator's jump to a finding, and 20b's find box. Three
   callers is where a third copy stops being a coincidence - and the rule this
   file states about the two transform lines applies to arriving as well as to
   drawing. `zoom` is a floor rather than a setting: somebody already zoomed
   further in than that was looking at something.

   `region` is the province the caller already knows this tile is in, and it
   closes a half-arrival all three of them had. `cmapPick` resolves a province
   by reading the colour under the tile off the region layer's own pixels, so
   with that layer never fetched - it is one tick away from off, and off is a
   perfectly ordinary way to read a map - a jump would centre on the tile and
   select nothing, with only the probe's sentence to say where you were. Every
   caller that HAS the name passes it: a query row is a province and a find hit
   is one. A finding is not - `mapcheck` reports a tile and a sentence about
   what is wrong there, and half of those are faults with no province at all -
   so the validator's jump passes nothing and is unchanged. The pick is given a
   second chance from the manifest rather than a layer being turned on behind
   somebody's back, which is the call 20a made about controls that rearrange
   the stack. */
function cmapGoTile(tile, zoom, region){
  const c = state.cmap;
  if(!c || !tile) return;
  const [w, h] = cmapCanvasSize();
  const v = c.view;
  v.zoom = Math.max(v.zoom, zoom || 6);
  v.ox = w / 2 - (tile[0] + 0.5) * v.zoom;
  v.oy = h / 2 - (tile[1] + 0.5) * v.zoom;
  v.fitted = true;
  cmapPick(tile);
  cmapLocate(tile);
  if(!region || c.sel) return;
  const r = c.man.regions.find(x => x.name === region);
  if(!r) return;
  c.sel = r;
  cmapOutline(r);                 // a no-op without the layer's pixels, by design
  cmapPaint();
  cmapOpenRegion(r.name);
  csOpen(r.name);
  cmapOpenPeople(r.name);
  if(typeof cftPaint === 'function') cftPaint();
}

/* 22b, G5's "Localize": where your eye should land.

   Going to a tile centres it, and on a 510-tile map at zoom 10 the centre of
   the screen is still a field of look-alike pixels. Geomod draws a circle that
   shrinks onto the item; this is that, a ring closing from ninety pixels onto
   the tile over a second, drawn over everything else and then gone. Every "go
   to" on the screen - a finding in ✓ Check, a query row, a fort's ◎ - arrives
   through cmapGoTile, so every one of them gets it. With reduced motion asked
   for, the ring is drawn closed and still, for the same second. */
const CMAP_LOCATE_MS = 1000;

function cmapLocate(tile){
  const c = state.cmap;
  if(!c || !tile) return;
  const still = !!(window.matchMedia
                   && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const mark = c.locate = {tile: tile.slice(), t0: performance.now(), still};
  const step = () => {
    const now = state.cmap;
    if(!now || now.locate !== mark) return;       // a newer one took over
    if(performance.now() - mark.t0 >= CMAP_LOCATE_MS){
      now.locate = null;
      cmapPaint();
      return;
    }
    if(!still) cmapPaint();
    requestAnimationFrame(step);
  };
  cmapPaint();
  requestAnimationFrame(step);
}

//: The ring, for cmapOverlay. Its radius in screen pixels, closing to just
//: outside the tile's own edge.
function cmapLocateDraw(x){
  const c = state.cmap, L = c.locate, v = c.view;
  if(!L) return;
  const t = L.still ? 1 : Math.min(1, (performance.now() - L.t0) / CMAP_LOCATE_MS);
  const ease = 1 - Math.pow(1 - t, 3);
  const end = Math.max(6, v.zoom * 0.9);
  const r = 90 + (end - 90) * ease;
  const X = cmapX(L.tile[0]) + v.zoom / 2, Y = cmapY(L.tile[1]) + v.zoom / 2;
  x.save();
  x.lineWidth = 3;
  x.strokeStyle = 'rgba(0,0,0,.55)';
  x.beginPath(); x.arc(X, Y, r + 1.5, 0, Math.PI * 2); x.stroke();
  x.lineWidth = 2;
  x.strokeStyle = 'rgba(255,214,90,.98)';
  x.beginPath(); x.arc(X, Y, r, 0, Math.PI * 2); x.stroke();
  x.restore();
}

function renderCampmap(){
  const c = state.cmap;
  if(!c || c.mod !== state.src) return loadCampmap();
  const m = c.man;
  count.textContent = `${m.width}×${m.height}`;
  main.innerHTML = `
    <div class="cmworkspace">
    <div class="cmwrap">
      <!-- 49: the colours, on the left, where the user asked for them. Empty and hidden until the brush is armed - see cpaintDockPaint. -->
      <aside class="cmpalcol" id="cmPalCol" hidden></aside>
      <div class="cmstage" id="cmStage">
        <canvas id="cmCanvas" aria-label="${ttA('campmap.campaign_map_drag_to_pan_scroll')}"${
          cmap3d() ? ' hidden' : ''}></canvas>
        <!-- M18: the mesh, over the same stage and under the same bar. Hidden until the mode is on; the flat canvas keeps its pixels while it is, so coming back is a repaint and not a reload. -->
        <canvas id="cm3Canvas" aria-label="${ttA('campmap.the_campaign_map_as_a_surface')}"${
          cmap3d() ? '' : ' hidden'}></canvas>
        <div class="cm3msg" id="cm3Msg" hidden></div>
        <div class="cm3card" id="cm3Card"${cmap3d() ? '' : ' hidden'}></div>
        <div class="cmbar" id="cmBar">
          <div class="cmbarrow">
          <button onclick="cmapFit()" title="${ttA('campmap.fit_the_whole_map_shift_0')}">${tt('campmap.fit')}</button>
          <button onclick="cmapZoomTo(1)"
            title="${ttA('campmap.one_screen_pixel_per_tile_shift')}">1:1</button>
          <button onclick="cmapZoomBy(1/1.4)" title="${ttA('campmap.zoom_out')}">−</button>
          <button onclick="cmapZoomBy(1.4)" title="${ttA('campmap.zoom_in')}">+</button>
          <button id="cmTipBtn" class="${c.tip === false ? '' : 'on'}"
            onclick="cmapTipToggle()"
            title="${ttA('campmap.show_region_names_and_coordinates_under')}">${tt('campmap.names')}</button>
          <button id="cmLabBtn" class="${c.labels ? 'on' : ''}" onclick="clnToggle()"
            title="${ttA('campmap.settlement_character_and_port_names_beside')}">${tt('campmap.aa_labels')}</button>
          <!-- 97b: each faction's name lettered over its land. See mapfactions.js. -->
          <button id="cmFacBtn" class="${c.fnOn ? 'on' : ''}" onclick="cfnToggle()"
            title="${ttA('campmap.each_factions_name_lettered_over_its')}">${tt('campmap.factions')}</button>
          <!-- 97c: every icon on the map at once. See cmapIconsToggle. -->
          <button id="cmIcoBtn" class="${c.icons !== false ? 'on' : ''}" onclick="cmapIconsToggle()"
            title="${ttA('campmap.show_or_hide_every_icon_on')}">${tt('campmap.icons')}</button>
          <!-- M18: the same map, as a mesh. A MODE and not a screen - the layers, the opacities, the season and the colouring are the ones already set here. See map3d.js. -->
          <button id="cm3Btn" class="${cmap3d() ? 'on' : ''}" aria-pressed="${cmap3d()}"
            onclick="cm3Toggle()"
            title="${ttA('campmap.the_heights_as_a_surface_with')}">⛰ 3D</button>
          <button onclick="cmapResetView()"
            title="${ttA('campmap.put_the_map_back_to_how')}">${tt('campmap.reset')}</button>
            <span class="count" id="cmZoom"></span>
          </div>
          <!-- 28b: the brush, over the map it paints. A stroke is made with the eyes on the map, so the controls that make one are here rather than in a panel beside it. -->
          <div class="cmbarrow cmpaint" id="cmPaintBar"></div>
        </div>
        <div class="cmpin" id="cmPin" hidden></div>
        <!-- 50: the layer stack, over the map instead of under the column. Hidden until the foot's button opens it, and the same markup under the same id, so cmapRepanel and cmapWireLayers did not move with it. (No backticks in here: this is inside a template literal.) -->
        <div class="cmlaypop" id="cmLayPop"${c.layPop ? '' : ' hidden'}>
          <div class="cmlayers" id="cmLayers">${cmapLayersHtml()}</div>
        </div>
        <div class="cmfoot">
          <button id="cmLayBtn" class="cmlaybtn${c.layPop ? ' on' : ''}"
            onclick="cmapLayPop()"
            title="${ttA('campmap.the_ten_map_layers_what_is')}">${tt('campmap.layers')}
            <span class="count" id="cmLayN">${cmapLayerCount()}</span></button>
          <div class="cmread" id="cmRead">${tt('campmap.move_the_pointer_over_the_map')}</div>
        </div>
        <div class="cmtip" id="cmTip" hidden></div>
        <div class="cmperf" id="cmPerf"></div>
      </div>
      <div class="cmside${c.hid ? ' hid' : ''}" id="cmSide">
        ${cmapRailHtml()}
        <div class="cmhead">
          <div>
            <b>${esc(c.mod)}</b>
            <span class="count">${tt('campmap.tiles_regions_settlements_ports',{width:m.width,height:m.height,n:m.regions.filter(r => r.id >= 0).length,n2:m.regions.filter(r => r.settlement).length,n3:m.regions.filter(r => r.port).length})}</span>
          </div>
          <button class="cmtabx" onclick="cmapSideCollapse()"
            title="${ttA('campmap.collapse_the_column_the_tabs_stay')}">›</button>
        </div>
        ${cmapTabsHtml()}
        ${cmapSubsHtml()}
        <div class="cmbody" id="cmBody">
          ${CMAP_TABS.map(t => `<div class="cmgroup" id="cmg_${t.id}"${
            c.tab === t.id && !c.hid ? '' : ' hidden'}>${
            cmapSubs(t).map(sb => `<div class="cmsec" id="cms_${t.id}_${sb.id}"${
              cmapSubId(t.id) === sb.id ? '' : ' hidden'}>${
              sb.panels.map(id => id === 'cmFindings'
                ? `<div id="cmFindings">${cmapFindingsHtml(m.findings)}</div>`
                : `<div class="${CMAP_SIDE_CLASS[id] || ''}" id="${id}"></div>`
              ).join('')}</div>`).join('')}</div>`).join('')}
        </div>
      </div>
    </div>
      <footer class="cmworkspacehead">
        <div>${tt('campmap.campaign_map',{mod:esc(c.mod)})}</div>
        <nav class="cmquick" aria-label="${ttA('campmap.campaign_map_actions')}">
          <button onclick="cmapSub('map','find');cfdFocus()" title="${ttA('campmap.find_a_province_or_settlement_f')}">${tt('campmap.regions')} <kbd>F</kbd></button>
          <button class="med2" onclick="cmapSub('paint','brush')">${tt('campmap.paint_terrain')}</button>
          <button class="primary med2" onclick="cmapSub('paint','create')">${tt('campmap.create')}</button>
          <button class="med2" onclick="cmapSub('paint','marks')">${tt('campmap.map_icons')}</button>
          <button class="med2" onclick="cmapSub('check','rules')">${tt('campmap.validate_map')}</button>
          <details class="cmhelp"><summary>${tt('campmap.help')}</summary><div>
            <b>${tt('campmap.move_around')}</b><p>${tt('campmap.drag_to_pan_scroll_to_zoom')}</p>
            <b>${tt('campmap.edit_the_map')}</b><p>${tt('campmap.click_a_province_to_inspect_it')}</p>
            <b>${tt('campmap.keyboard_shortcuts')}</b><p>${tt('campmap.f_find_a_place_l_settlement')}</p>
            <b>${tt('campmap.save_your_work')}</b><p>${tt('campmap.paint_changes_stay_pending_until_you')}</p>
          </div></details>
        </nav>
        <div class="cmworkstate" id="cmWorkState"></div>
      </footer>
    </div>`;
  cmapWire();
  cbrOpen();          // 20b, D14, and it reads nothing until somebody opens it
  cfdOpen();          // 20b, T8, and it never reads anything at all
  cvwOpen();          // 20b, T9, out of the settings the page already has
  cfeOpen();          // 37b, and it reads nothing until somebody opens it
  osmOpen();          // 25, and it sends nothing until it is switched on
  mszOpen();          // 26, and it reads nothing until a plan is asked for
  mgnOpen();          // 27, and it sends nothing until the switch is on
  cchkOpen();
  cqOpen();
  cpaintOpen();
  cclOpen();          // 34, and it reads nothing until somebody opens it
  rebOpen();          // 35, and it reads nothing until somebody opens it
  mcpOpen();          // 32b, and it reads nothing until somebody opens it
  cmkOpen();          // 17d, and it reads nothing until the layer is ticked
  cmapCreatePaint();
  cevOpen();          // 18b, and it reads its two files only once opened
  cftOpen();          // 22a, and it reads nothing until somebody opens it
  cmapPickPaint();
  rdlPaint();         // 24, G1: only ever open on a click of its own button
  rclPaint();         // 36: the same, from the Colour row of the record
  csPaint();          // 16h: kept out of cmapPickPaint, which owns #cmPick only
  cxPaint();          // 16i, for the same reason
  cjOpen();           // 16j, and it reads nothing until somebody opens it
  // 49: the strat models' 3D browser was here (16k) and is now a panel of the
  // Models Editor, beside the descr_model_strat.txt entries it draws - see
  // stratview.js. Nothing on this screen edited it, and nothing here draws it.
  cpinPaint();        // 20c, M8: a pin still waiting keeps its banner
  cmapResize();
  if(!c.view.fitted) cmapFit(); else cmapPaint();
  // M18: the markup was rebuilt wholesale, so the scene's canvas is a fresh
  // element and the context that was drawing to the old one is gone. Mount
  // again rather than trying to keep it - the mesh is one pass over the
  // heights the screen is already holding.
  if(cmap3d()){ cm3Show(); cm3Mount(); }
  if(typeof rszApply === 'function') rszApply(main);
}

/* What the read already knows is wrong with this map.

   Shown, and shown quietly. Every one of these is a real state a real mod is
   in - DaC paints a province descr_regions.txt never declares - and none of
   them stops the map being drawn. 16f is the validator; this is the read's own
   findings put where they can be seen rather than kept in a log. */
function cmapFindingsHtml(f){
  const rows = [];
  for(const line of f.layers) rows.push(['bad', line]);
  for(const u of f.undeclared_land) rows.push(['warn',
    tt('campmap.a_tile_province_at_to_is',{pixels:u.pixels,bbox:u.bbox[0],bbox2:u.bbox[1],bbox3:u.bbox[2],bbox4:u.bbox[3],rgb:u.rgb.join(','),rgb2:u.rgb.join(', ')})]);
  if(f.sea_colours) rows.push(['note',
    ttN('campmap.sea_colours_declared_nowhere',f.sea_colours)]);
  if(f.empty_records.length) rows.push(['warn',
    ttN('campmap.regions_with_no_pixels',f.empty_records.length,{names:esc(f.empty_records.slice(0, 4).join(', '))})]);
  if(f.orphan_settlements.length) rows.push(['warn',
    ttN('campmap.settlement_pixels_in_no_region',f.orphan_settlements.length,{places:f.orphan_settlements.map(p => p.join(',')).join(' · ')})]);
  if(f.undecided_ports.length) rows.push(['warn',
    ttN('campmap.port_pixels_undecided',f.undecided_ports.length)]);
  for(const p of f.record_problems.slice(0, 5))
    rows.push(['warn', `${esc(p.name)}: ${esc(p.problems.join('; '))}`]);
  if(!rows.length) return '';
  const cls = {bad: 'w-bad', warn: 'w-warn', note: 'count'};
  return `<div class="cmfind">${rows.map(([k, t]) =>
    `<div class="${cls[k]}">${t}</div>`).join('')}</div>`;
}

/* 50: the stack is a button on the map, not a block in the column.

   20a's ruling stands and this is it standing: the stack is the ten files the
   map is made of, it is what the ten number keys tick, and it is not a tab. It
   was under the tab strip whichever tab was up, which cost the column 45% of
   its height on every errand and vanished with the column when that was
   collapsed. On the map it is neither - the keys still tick a layer with the
   panel shut, the button says how many are on, and the panel is over the art it
   is about rather than beside it.

   Closed until asked for, and remembered like every other habit on this screen
   (`layer_panel` in `cmapLayerState`), so a session that works with it open
   opens with it open. */
function cmapLayPop(open){
  const c = state.cmap;
  if(!c) return;
  c.layPop = open === undefined ? !c.layPop : !!open;
  const pop = document.getElementById('cmLayPop');
  const btn = document.getElementById('cmLayBtn');
  if(pop) pop.hidden = !c.layPop;
  if(btn) btn.classList.toggle('on', c.layPop);
  cmapSaveLayers();
}

//: How many of the ten are being drawn, on the button that opens them. The
//: whole reason a shut panel is not a hidden one: a map that looks wrong is
//: usually a layer that is off, and the count says so without opening anything.
function cmapLayerCount(){
  const c = state.cmap;
  if(!c) return '';
  return `${c.order.filter(code => c.layers[code].on).length}/${c.order.length}`;
}

function cmapLayersHtml(){
  const c = state.cmap;
  return `<div class="cmlayerhead"><div>${tt('campmap.map_layers_top_layers_appear_above')}</div>
    <button onclick="cmapLayPop(false)" aria-label="${ttA('campmap.close_layers')}" title="${ttA('campmap.close_layers_s')}">×</button></div>`
    + c.order.map((code, i) => {
    const L = c.layers[code], d = L.def;
    // the panel reads top-down as "what you see first", so it is the draw order
    // upside down - the arrows move a layer in what is on screen, not in an array
    const note = !d.present ? `<span class="${d.required ? 'w-bad' : 'count'}">${esc(d.problem)}</span>`
      : L.failed ? `<span class="w-bad">${esc(L.failed)}</span>`
      : d.problem ? `<span class="w-bad">${esc(d.problem)}</span>`
      : !d.aligned ? `<span class="w-warn">${tt('campmap.not_on_the_tile_grid_stretched',{native:d.native[0],native2:d.native[1]})}</span>`
      : `<span class="count">${d.file}${d.native[0] !== d.width
          ? tt('campmap.sampled_per_tile',{native:d.native[0],native2:d.native[1]}) : ''}</span>`;
    // how much of this layer is not being drawn, so a layer that is on and
    // invisible is never a mystery
    const hid = L.hide.size && !(code === 'features' && c.rivers)
      ? ` <span class="cmhid" title="${ttA('campmap.colours_punched_through')}">
      ${tt('campmap.hidden',{hide_n:L.hide.size})}</span>` : '';
    // 20a, T11: the key that ticks this layer, printed on the row it ticks. The
    // digit is the server's - campmap.HOTKEYS - so the panel cannot promise a
    // key the handler does not answer to.
    const key = d.hotkey ? `<b class="cmkey" title="${ttA('campmap.press_to_show_or_hide_this',{hotkey:d.hotkey})}">${esc(d.hotkey)}</b>` : '';
    return `<div class="cmlayer${L.on ? ' on' : ''}${d.present ? '' : ' off'}" data-code="${code}">
      <label class="chk"><input type="checkbox" ${L.on ? 'checked' : ''}
        ${d.present ? '' : 'disabled'} data-lcheck="${code}">
        ${key}<span class="cmnm">${esc(d.label)}</span></label>
      <span class="cmmove">
        <button data-lleg="${code}" ${d.present ? '' : 'disabled'} class="${L.open ? 'on' : ''}"
          aria-expanded="${!!L.open}" title="${ttA('campmap.layer_options_and_colour_legend')}"
          >${tt('campmap.options',{x:L.open ? '▴' : '▾'})}</button>
        <button data-lup="${code}" ${i === c.order.length - 1 ? 'disabled' : ''} aria-label="${ttA('campmap.move_up',{label:esc(d.label)})}" title="${ttA('campmap.draw_later_up')}">↑</button>
        <button data-ldn="${code}" ${i === 0 ? 'disabled' : ''} aria-label="${ttA('campmap.move_down',{label:esc(d.label)})}"
          title="${ttA('campmap.draw_earlier_down')}">↓</button></span>
      <div class="cmlayeropacity"><span>${tt('campmap.opacity_2')}</span>
      <input type="range" min="0" max="100" value="${Math.round(L.opacity * 100)}" aria-label="${ttA('campmap.opacity',{label:esc(d.label)})}"
        data-lop="${code}" ${d.present && L.on ? '' : 'disabled'}>
      <span class="cmpct">${Math.round(L.opacity * 100)}%</span></div>
      ${L.open || !d.present || L.failed || d.problem || !d.aligned || hid ? `<div class="cmnote">${note}${hid}</div>` : ''}
      ${d.present && L.open ? cmapModeHtml(code) : ''}
      ${L.open ? cmapLegendHtml(code) : ''}
    </div>`;
  }).reverse().join('');
}

/* The two layers 20a gave a second way of being read, and their controls.

   Neither is a layer of its own and that is the decision worth stating. The
   stack is the ten files the map is made of - it is what the ten number keys
   count, what the draw order orders and what `check_layers` validates - so a
   river overlay that is `map_features.tga` read differently belongs ON that
   layer's row rather than beside it as an eleventh entry. Same for the heights.
   Ticking either one ticks its layer on, because a reading of a layer that is
   not being drawn is a control that appears to do nothing. */
function cmapModeHtml(code){
  const c = state.cmap;
  if(code === 'ground_types') return cmapTerrainHtml();
  if(code === 'features'){
    const n = c.layers.features.rivertiles;
    return `<div class="cmmode">
      <label class="chk" title="${ttA('campmap.draw_only_the_river_network_river')}">
        <input type="checkbox" data-lriver ${c.rivers ? 'checked' : ''}>
        <span>${tt('campmap.rivers_only')}</span></label>
      <input type="color" data-lrivercol value="${cmapHex(c.riverRgb)}"
        title="${ttA('campmap.what_the_river_network_is_drawn')}" ${c.rivers ? '' : 'disabled'}>
      ${c.rivers ? `<span class="count">${ttN(c.layers.features.hide.size ? 'campmap.river_tiles_hidden_colours' : 'campmap.river_tiles',n)}</span>` : ''}
    </div>`;
  }
  if(code === 'heights'){
    // A layer drawn as transparency is a layer you see THROUGH, so anything
    // still drawn over it hides it whatever its alpha says - and the default
    // stack has the ground types over the heights. Said, and offered, rather
    // than done: the draw order is one of the three things this screen keeps
    // between sessions, and a control that quietly rearranged it would be
    // taking a habit away to make its own feature look better.
    const over = c.heightAlpha
      ? c.order.slice(c.order.indexOf('heights') + 1)
          .filter(x => c.layers[x].on && c.layers[x].def.present) : [];
    // this map's own median land height, counted by the pass that built the
    // ramp. Zero until that pass has run, and then the sentence appears.
    const med = (c.layers.heights.ramp || {}).median || 0;
    return `<div class="cmmode">
      <label class="chk" title="${ttA('campmap.darker_is_more_transparent_so_what')}">
        <input type="checkbox" data-lalpha ${c.heightAlpha ? 'checked' : ''}>
        <span>${tt('campmap.height_as_transparency')}</span></label>
      ${c.heightAlpha ? `<span class="count">${med ? tt('campmap.heights_ramp_note_median',{median:med}) : tt('campmap.heights_ramp_note')}</span>` : ''}
      ${over.length ? `<span class="w-warn">${ttN('campmap.layers_still_draw_over_it',over.length,{layer:esc(c.layers[over[over.length - 1]].def.label),more:over.length - 1})}</span>
        <button data-ltop="heights" title="${ttA('campmap.put_the_heights_at_the_top')}">${tt('campmap.put_it_on_top')}</button>` : ''}
    </div>`;
  }
  return '';
}

/* ---------- 23a: the terrain composite ---------- */

/* The ground types row's own control, and what the composite is made of.

   It sits on that row and not beside the stack, which is 20a's ruling applied
   again: the stack is the ten files the map is made of, and this is two of them
   read the way the engine reads them. The row's own opacity slider is what
   fades it, so a control that was already there keeps meaning what it meant.

   The count is the point of the sentence under it. A picture that is mostly
   right is the hardest kind to check, so the panel says how many textures went
   into it and how many tiles it could not draw, and the ✓ Check panel carries
   the same figure with a tile to jump to for each one. */
function cmapTerrainHtml(){
  const c = state.cmap, t = c.terrain, f = t.facts;
  // A stroke on either of the two layers it is made of makes it a picture of
  // pixels that have moved. Said and offered, never done: the composite is a
  // second of work and a brush that rebuilt it per stroke would be the lag 16c
  // was written to avoid.
  const old = (t.on && t.stale) ? `<span class="w-warn">${tt('campmap.the_ground_types_or_the_climates')}</span>
      <button data-lterraindraw title="${ttA('campmap.build_the_composite_again_from_the')}">${tt('campmap.redraw')}</button>` : '';
  const note = t.loading ? `<span class="count">${tt('campmap.building_the_composite')}</span>`
    : old ? old
    : t.failed ? `<span class="w-bad">${esc(t.failed)}</span>`
    : (f && !f.have) ? `<span class="w-warn">${esc(f.problem)}</span>`
    : (f && t.on) ? ttN(f.pink_tiles ? 'campmap.textures_out_of' : 'campmap.textures_out_of_all_drawn',f.textures,{folder:esc(f.vocabulary.folder),scale:f.scale,gaps:f.pink_tiles
        ? ` <span class="w-warn" title="${esc(f.gaps.map(g => g.why).join('\n\n'))}">
            ${ttN('campmap.tiles_have_no_texture',f.pink_tiles,{colour:esc((CMAP_GAP_LABELS[t.gap]
              || 'pink').toLowerCase())})}</span>` : ''})
    : '';
  return `<div class="cmmode">
    <label class="chk" title="${ttA('campmap.draw_the_ground_the_way_the')}">
      <input type="checkbox" data-lterrain ${t.on ? 'checked' : ''}>
      <span>${tt('campmap.terrain_textures')}</span></label>
    <span class="cmseg">${[['summer', tt('campmap.summer')], ['winter', tt('campmap.winter')]].map(([sn, lab]) =>
      `<button data-lseason="${sn}" class="${t.season === sn ? 'on' : ''}"
        ${t.on ? '' : 'disabled'} title="${ttA('campmap.draw_the_texture_of_every_climate',{sn})}">${lab}</button>`).join('')}</span>
    <span class="cmseg" title="${ttA('campmap.what_goes_under_a_tile_the')}"
      >${((f && f.gap_fills) || CMAP_GAPS).map(g =>
      `<button data-lgap="${g}" class="${(t.gap || CMAP_GAPS[0]) === g ? 'on' : ''}"
        ${t.on ? '' : 'disabled'}>${esc(CMAP_GAP_LABELS[g] || g)}</button>`).join('')}</span>
    ${note}
  </div>`;
}

/* Ticked, and the rest follows. Same shape as `cmapMode`: the layer it is a
   reading of is ticked on with it, because a reading of a layer nobody is
   drawing is a control that appears to do nothing. */
function cmapTerrain(on){
  const c = state.cmap, L = c.layers.ground_types;
  c.terrain.on = !!on;
  activity(tt('campmap.map_layer'), tt(on ? 'campmap.drew_ground_textures' : 'campmap.stopped_drawing_ground_textures'));
  if(on && L.def.present && !L.on) L.on = true;
  L.maskKey = '';
  if(L.img) cmapMask(c, 'ground_types');
  cmapCompose(); cmapPaint(); cmapSaveLayers(); cmapRepanel();
  if(on) cmapTerrainLoad();
  if(!L.img && L.on) cmapLoadLayers();
}

/* Summer or winter (23b). The switch, and nothing else moves.

   The winter set doubles 23a for nothing because the file already carries it:
   `descr_aerial_map_ground_types.txt` writes two texture columns a line, and
   `mapterrain.Vocabulary.texture` has taken a season since the day it was
   written. What is on this side is which one to ask for and keeping both once
   they have arrived. Measured on the installed maps: 99,000 of DaC's tiles and
   166,898 of Reforged's are drawn with a different texture in winter. */
/* 30: which colour goes under a gap. The switch, and nothing else moves.

   The same shape as the season above it and for the same reason - it is a
   different picture of the same plan, so the facts, the count and the Check
   panel's rule are untouched and only the request changes. A colour already
   fetched is a blit out of `shot`, like a season. */
function cmapTerrainGap(gap){
  const c = state.cmap, t = c.terrain;
  const want = CMAP_GAPS.indexOf(gap) >= 0 ? gap : CMAP_GAPS[0];
  if((t.gap || CMAP_GAPS[0]) === want) return;
  t.gap = want;
  activity(tt('campmap.map_layer'), tt('campmap.drew_a_tile_with_no_texture',{want}));
  cmapSaveLayers();
  if(!t.on) return cmapRepanel();
  cmapTerrainLoad().then(() => {
    if(state.cmap !== c) return;
    cmapPaint();
    cmapRepanel();
  });
  cmapRepanel();
}

function cmapTerrainSeason(season){
  const c = state.cmap, t = c.terrain;
  const want = season === 'winter' ? 'winter' : 'summer';
  if(t.season === want) return;
  t.season = want;
  activity(tt('campmap.map_layer'), tt('campmap.drew_the_terrain_in',{want}));
  cmapSaveLayers();
  if(!t.on) return cmapRepanel();
  cmapTerrainLoad().then(() => {
    if(state.cmap !== c) return;
    cmapPaint();
    cmapRepanel();
  });
  cmapRepanel();
}

/* The facts, then the picture. Both once per map and campaign.

   FETCHED AS A PICTURE, deliberately, and it is the one thing on this screen
   that is. 20c's rule is that a browser may alter a picture's PIXELS, so
   anything whose colour is an answer arrives as bytes (`cmapFetchLayer`). This
   is the opposite case: nothing reads a colour back off the terrain, because a
   texture's colour means nothing - it is a photograph of a hillside. The rule
   the terrain has to keep instead is that it is built once and never rebuilt by
   a pan or a zoom, and an <img> the browser decodes once keeps it exactly. */
async function cmapTerrainLoad(again){
  const c = state.cmap, t = c.terrain;
  const season = t.season || 'summer';
  const gap = t.gap || CMAP_GAPS[0];
  // 30: the colour is baked into the PNG, so it is part of what `shot` is
  // holding. Keyed without it, flipping to Neutral and back would hand over
  // the pink picture out of the cache.
  const key = `${c.mod}|${c.campaign || ''}|${season}|${gap}`;
  // 23b: a season already fetched is a blit, not a request. `shot` holds one
  // picture per season and `key` says which one `img` is, so flipping back to
  // a season looked at a minute ago costs nothing.
  if(!again && t.shot[key]){
    t.img = t.shot[key].img; t.facts = t.shot[key].facts;
    t.scale = t.facts.scale || 1; t.key = key;
    return;
  }
  if(t.loading) return;
  // a redraw is a redraw of both seasons: a stroke on the ground types moved
  // tiles that the winter set draws as well
  if(again) t.shot = {};
  t.loading = true; t.failed = ''; t.stale = false;
  const q = `?mod=${enc(c.mod)}${cmapCampQ()}&season=${enc(season)}&gap=${enc(gap)}`;
  try{
    const r = await fetch(`/api/map/terrain${q}`, {cache: 'no-store'});
    if(!r.ok) throw new Error(`the server answered ${r.status}`);
    const f = await r.json();
    if(state.cmap !== c) return;
    t.facts = f;
    // a mod with no texture table is not a failure, it is an answer: the panel
    // prints `f.problem` and there is no picture to ask for
    if(!f.have) return;
    const img = new Image();
    await new Promise((ok, no) => {
      img.onload = ok;
      img.onerror = () => no(new Error('the composite would not decode'));
      // `&drawn=` is not read by the server: it is the cache-buster for a
      // redraw after painting, because the URL is otherwise identical and the
      // browser would hand back the picture of the map before the stroke.
      img.src = `/api/map/terrain${q}&format=png${again ? `&drawn=${Date.now()}` : ''}`;
    });
    if(state.cmap !== c) return;
    t.img = img; t.scale = f.scale || 1; t.key = key;
    t.shot[key] = {img, facts: f};
  }catch(e){
    if(state.cmap === c) t.failed = errText(e);
  }finally{
    if(state.cmap === c){
      t.loading = false;
      // the picture arriving (or failing to) is what decides whether the flat
      // ground types come out, so the mask and the composite are both redone
      // here rather than when the tickbox moved
      const L = c.layers.ground_types;
      L.maskKey = '';
      if(L.img) cmapMask(c, 'ground_types');
      cmapCompose();
      cmapPaint();
      cmapRepanel();
    }
  }
}

/* Whether the backdrop is actually being drawn right now.

   Three places have to agree about this and they used to be able to disagree:
   the draw below, the composite's opaque background (which is left out only
   when something is under it) and the composite's cache key. Ticking the
   ground types layer off while the terrain was on took the picture away and
   left the background out, and the map went black. One answer, read by all
   three. */
function cmapTerrainOn(c){
  const t = c && c.terrain, L = c && c.layers.ground_types;
  return !!(t && t.on && t.img && L && L.on && L.def.present);
}

/* The composite, blitted under everything, clipped to the tiles being repainted.

   Its source rectangle is the dirty tile range times `scale`, so the picture is
   addressed in tiles like every other coordinate on this screen and the pan and
   the zoom need to know nothing about it. Smoothing while it is being shrunk
   and not while it is being magnified, which is `cmapPaint`'s own rule: a
   texture blurred down reads as terrain, and a texture blurred up reads as fog
   over the tile you are trying to look at. */
function cmapTerrainDraw(x, s0, t0, s1, t1){
  const c = state.cmap, t = c.terrain, L = c.layers.ground_types;
  if(!cmapTerrainOn(c)) return;
  const v = c.view, z = t.scale;
  x.imageSmoothingEnabled = v.zoom < z;
  x.globalAlpha = L.opacity;
  x.drawImage(t.img, s0 * z, t0 * z, (s1 - s0) * z, (t1 - t0) * z,
              cmapX(s0), cmapY(t0), (s1 - s0) * v.zoom, (t1 - t0) * v.zoom);
  x.globalAlpha = 1;
}

//: `#rrggbb` for an `<input type="color">`, and back. The screen keeps a triple
//: because everything else about a map colour is one. The climate and recolour
//: forms use it too; no colour yet is black.
function cmapHex(rgb){
  return '#' + (rgb || [0, 0, 0]).map(v => Math.max(0, Math.min(255, v | 0))
    .toString(16).padStart(2, '0')).join('');
}
function cmapUnhex(hex){
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ''));
  if(!m) return CMAP_RIVER_RGB.slice();
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/* A layer shown or hidden, from the tickbox or from its number key.

   One path for both, which is 20a's doing: T11 gave every layer a key, and two
   places that tick a layer are two places to forget to save the setting or to
   fetch the picture. `want` omitted flips it, which is what a key does. */
function cmapToggleLayer(code, want){
  const c = state.cmap, L = c && c.layers[code];
  // a layer this mod does not ship has a disabled tickbox, and its key does the
  // same nothing rather than turning on a layer there is no picture for
  if(!L || !L.def.present) return;
  L.on = want === undefined ? !L.on : !!want;
  activity(tt('campmap.map_layer'), tt(L.on ? 'campmap.showed_layer' : 'campmap.hid_layer',{code}));
  cmapLoadLayers();
  cmapSaveLayers();
  cmapRepanel();
}

/* One of 20a's two readings, switched. `field` is the flag on the screen state
   and `code` is the layer it is a reading OF - the pair is fixed, and the panel
   is the only caller.

   The layer is ticked on when the reading is: `cmapCompose` draws what `on`
   says, and a river overlay on a features layer nobody has ticked is a control
   that does nothing and does not say why. */
function cmapMode(code, field, on){
  const c = state.cmap, L = c.layers[code];
  c[field] = on;
  if(on && L.def.present && !L.on){
    L.on = true;
    activity(tt('campmap.map_layer'), `showed ${code}`);
  }
  L.maskKey = '';
  if(L.img) cmapMask(c, code);
  cmapCompose(); cmapPaint(); cmapSaveLayers(); cmapRepanel();
  if(!L.img && L.on) cmapLoadLayers();
}

/* The canvas's handlers, bound ONCE per screen.

   Kept apart from the panel's on purpose, and that separation is a bug fix
   rather than tidiness: `cmapRepanel` rebuilds the layer list and re-wires it,
   and it used to re-wire this too - so every tick of a layer added another full
   set of pointer listeners to the same canvas and a 10-pixel drag moved the map
   by 10 pixels per listener. Measured at 110 after eleven repanels. 16d ticks
   far more often than 16c did (every legend opened, every colour hidden), which
   is what made it visible.

   `state.cmapBound` is the canvas element itself rather than a flag, because a
   new mod rebuilds the markup and hands us a different <canvas> that does need
   wiring. */
function cmapWireCanvas(){
  const cv = document.getElementById('cmCanvas');
  if(!cv || state.cmapBound === cv) return;
  state.cmapBound = cv;
  cmapPointers(cv);
  cmapKeys();
  // The canvas is a flex child of a stage that moves with the window, and it is
  // the one thing on the page that has to be told.
  if(state.cmapRO) state.cmapRO.disconnect();
  state.cmapRO = new ResizeObserver(() => { cmapResize(); cmapPaint(); });
  state.cmapRO.observe(document.getElementById('cmStage'));
}

function cmapWire(){
  cmapWireCanvas();
  cmapWireLayers();
  cmapWireSplit();
}

/* 28a: the column's left edge drags, and the width is remembered.

   `splitInstall` is already a left-edge drag on a right-hand panel with a saved
   width, a floor on both sides and a double-click back to the default - the 3D
   dock and the BMDB browser are the other two callers. This is a third caller
   and not a second implementation, which is why the drag behaves the same on
   all three screens.

   Re-installed on every render because the markup is rebuilt wholesale and the
   bar is a fresh element each time; `splitInstall` is written for exactly that.
   Skipped while the column is collapsed, since a rail has nothing to drag. */
function cmapWireSplit(){
  const c = state.cmap;
  const split = document.querySelector('.cmwrap');
  const side = document.getElementById('cmSide');
  if(!split || !side) return;
  const bar = split.querySelector(':scope > .splitbar');
  // Two states size themselves and an inline flex would beat the class that
  // does it: the rail, and 16d's Code View at `.cmside.wide`. Same fix and the
  // same reason as `edPrevMin` in editor.js.
  if(c && (c.hid || side.classList.contains('wide'))){
    if(bar) bar.remove();
    side.style.flex = '';
    return;
  }
  splitInstall(split, side, CMAP_SIDE_KEY, CMAP_SIDE_DEF);
}

//: The layer list's own handlers. Re-run every time that markup is rebuilt,
//: which is often - and nothing outside the list is touched by it.
function cmapWireLayers(){
  const box = document.getElementById('cmLayers');
  if(!box) return;
  box.querySelectorAll('[data-lcheck]').forEach(cb => cb.onchange = () =>
    cmapToggleLayer(cb.dataset.lcheck, cb.checked));
  // `input` rather than `change`: an opacity slider that only answers on release
  // is a slider you cannot judge a blend with
  box.querySelectorAll('[data-lop]').forEach(sl => sl.oninput = () => {
    state.cmap.layers[sl.dataset.lop].opacity = (+sl.value) / 100;
    sl.parentElement.querySelector('.cmpct').textContent = sl.value + '%';
    cmapCompose(); cmapPaint(); cmapSaveLayers();
  });
  box.querySelectorAll('[data-lup]').forEach(b => b.onclick = () => cmapMove(b.dataset.lup, 1));
  box.querySelectorAll('[data-ldn]').forEach(b => b.onclick = () => cmapMove(b.dataset.ldn, -1));
  box.querySelectorAll('[data-lleg]').forEach(b => b.onclick = () => {
    const L = state.cmap.layers[b.dataset.lleg];
    L.open = !L.open;
    cmapRepanel();
    if(L.open) cmapLegend(b.dataset.lleg);
  });
  box.querySelectorAll('[data-lhide]').forEach(cb => cb.onchange = () =>
    cmapHideColour(cb.dataset.lhide, +cb.dataset.key, cb.checked));
  // 20a's two readings
  box.querySelectorAll('[data-lriver]').forEach(cb => cb.onchange = () => {
    activity(tt('campmap.map_layer'), tt(cb.checked ? 'campmap.lifted_rivers_out_of_features' : 'campmap.put_rivers_back_into_features'));
    cmapMode('features', 'rivers', cb.checked);
  });
  // `input` rather than `change`, same as the opacity slider: a colour you can
  // only judge after closing the picker is a colour you pick twice
  box.querySelectorAll('[data-lrivercol]').forEach(el => el.oninput = () => {
    const c = state.cmap;
    c.riverRgb = cmapUnhex(el.value);
    const L = c.layers.features;
    L.maskKey = '';
    if(L.img) cmapMask(c, 'features');
    cmapCompose(); cmapPaint(); cmapSaveLayers();
  });
  box.querySelectorAll('[data-ltop]').forEach(b => b.onclick = () => cmapMoveTop(b.dataset.ltop));
  box.querySelectorAll('[data-lalpha]').forEach(cb => cb.onchange = () => {
    activity(tt('campmap.map_layer'), tt(cb.checked ? 'campmap.drew_heights_as_transparency' : 'campmap.drew_heights_as_grey'));
    cmapMode('heights', 'heightAlpha', cb.checked);
  });
  // 23a's third reading. Its own toggler rather than `cmapMode`: the picture is
  // fetched, not masked, so what follows a tick here is a request.
  box.querySelectorAll('[data-lterrain]').forEach(cb => cb.onchange = () =>
    cmapTerrain(cb.checked));
  box.querySelectorAll('[data-lseason]').forEach(b => b.onclick = () =>
    cmapTerrainSeason(b.dataset.lseason));
  box.querySelectorAll('[data-lgap]').forEach(b => b.onclick = () =>
    cmapTerrainGap(b.dataset.lgap));
  box.querySelectorAll('[data-lterraindraw]').forEach(b => b.onclick = () => {
    activity(tt('campmap.map_layer'), tt('campmap.redrew_the_terrain_composite'));
    cmapTerrainLoad(true);
    cmapRepanel();
  });
}

//: Redraw the panel in place. The canvas is deliberately not in it - rebuilding
//: the markup would throw away the <canvas> and its context with it.
function cmapRepanel(){
  const box = document.getElementById('cmLayers');
  if(!box) return;
  box.innerHTML = cmapLayersHtml();
  cmapWireLayers();
  // 50: the button is outside the list, so the count on it is updated here
  // rather than being rebuilt with the rows
  const n = document.getElementById('cmLayN');
  if(n) n.textContent = cmapLayerCount();
}

function cmapMove(code, dir){
  const o = state.cmap.order, i = o.indexOf(code), j = i + dir;
  if(i < 0 || j < 0 || j >= o.length) return;
  o[i] = o[j]; o[j] = code;
  cmapCompose(); cmapPaint(); cmapSaveLayers(); cmapRepanel();
}

//: All the way up, in one press. The arrows are one step each and 20a made a
//: nine-press journey worth having a button for - see `cmapModeHtml`.
function cmapMoveTop(code){
  const o = state.cmap.order, i = o.indexOf(code);
  if(i < 0 || i === o.length - 1) return;
  o.splice(i, 1); o.push(code);
  activity(tt('campmap.map_layer'), tt('campmap.drew_last',{code}));
  cmapCompose(); cmapPaint(); cmapSaveLayers(); cmapRepanel();
}

/* ---------- the layer pictures ---------- */

/* Fetch every layer that is ticked and not already here, then compose.

   One set of bytes per layer (see cmapFetchLayer for why bytes and not a
   picture), kept for the life of the screen with a canvas written from them.
   A layer is fetched at most once, and a layer repainted underneath us is read
   fresh the next time the screen opens rather than served stale. */
async function cmapLoadLayers(){
  const c = state.cmap;
  const want = c.order.filter(code => (c.layers[code].on || code === 'regions')
    && c.layers[code].def.present && !c.layers[code].img && !c.layers[code].loading);
  if(!want.length){ cmapCompose(); cmapPaint(); return; }
  await Promise.all(want.map(code => cmapFetchLayer(c, code)));
  if(state.cmap !== c) return;
  for(const code of want) cmapMask(c, code);
  cmapCompose();
  cmapPaint();
  cmapRepanel();
}

//: How many times a layer picture is asked for before the failure is believed.
//: Same reasoning as core.js's `uiFailedFiles`: this server answers one request
//: per connection, the browser pools connections, and a request that never
//: makes it onto the wire is a thing that happens. It was measured happening
//: here - one of three layers asked for at once came back
//: ERR_CONNECTION_REFUSED, and the same URL answered 200 two milliseconds later.
const CMAP_LAYER_TRIES = 3;

/* One layer's pixels, with the retries and - only when they are all spent - the
   server's own sentence about why not.

   FETCHED AS BYTES, NOT AS A PICTURE (fixed after 20c, on a user's report). An
   <img> drawn into a canvas and read back with getImageData is not guaranteed
   to give the file's colours: canvas anti-fingerprinting - Brave's default
   shields, Firefox's resist-fingerprinting, several privacy extensions - adds
   one-step noise to every read, and colour management can shift a picture the
   same way. Every answer this screen gives is an exact colour match, so the
   hover panel said "no region" over most provinces and read dense forest,
   0,64,0 in every table, as 0,65,1 - in the user's browser and never in ours.
   So the server sends the raw RGB (`format=rgb`, unittransfer.campmap.layer_rgb),
   `L.raw` keeps it, every read on this screen goes through `cmapRawOf`, and the
   canvases are only ever WRITTEN, with putImageData, which nothing alters.

   A status that is not 200 is read for the server's JSON sentence, the way the
   picture route always was; a request that never reached the server is retried
   first, for core.js's `uiFailedFiles` reason. */
function cmapFetchLayer(c, code){
  const L = c.layers[code];
  const url = `/api/map/layer?mod=${enc(c.mod)}&code=${enc(code)}`
    + `&fit=${enc(L.def.fit)}&format=rgb${cmapCampQ()}`;
  L.loading = true;
  const finish = why => {
    L.loading = false;
    L.failed = why || '';
    if(why && state.cmap === c) cmapRepanel();
  };
  const go = async n => {
    let r;
    try{ r = await fetch(n > 1 ? `${url}&try=${n}` : url, {cache: 'no-store'}); }
    catch(e){
      if(n < CMAP_LAYER_TRIES && !e.retried){
        await new Promise(ok => setTimeout(ok, 150 * n));
        return go(n + 1);
      }
      return finish(errText(e));
    }
    if(!r.ok){
      let why = tt('campmap.the_server_answered',{status:r.status});
      try{ const j = await r.json(); if(j && j.error) why = j.error; }catch(e){}
      return finish(why);
    }
    const w = parseInt(r.headers.get('X-Map-Width'), 10);
    const h = parseInt(r.headers.get('X-Map-Height'), 10);
    const rgb = new Uint8Array(await r.arrayBuffer());
    if(!(w > 0 && h > 0) || rgb.length !== w * h * 3)
      return finish(tt('campmap.the_layer_arrived_the_wrong_size',{rgb_n:rgb.length,x:w,x2:h}));
    if(state.cmap !== c) return finish('');
    L.raw = cmapRawFromRgb(rgb, w, h);
    L.img = cmapCanvasFrom(L.raw);
    finish('');
  };
  return go(1);
}

//: `{w, h, data}` with `data` RGBA - the shape an ImageData has, so a canvas
//: can be written straight out of it and a lookup is one index.
function cmapRawFromRgb(rgb, w, h){
  const data = new Uint8ClampedArray(w * h * 4);
  for(let i = 0, j = 0, n = w * h; i < n; i++, j += 3){
    const p = i * 4;
    data[p] = rgb[j]; data[p + 1] = rgb[j + 1]; data[p + 2] = rgb[j + 2]; data[p + 3] = 255;
  }
  return {w, h, data};
}

//: An ImageData where the page has one, and the same shape where it does not
//: (the node harness in tests/test_maplayers.py runs this file bare).
function cmapImageData(data, w, h){
  return (typeof ImageData === 'function') ? new ImageData(data, w, h)
                                           : {data, width: w, height: h};
}

//: A canvas holding these pixels, written and never read.
function cmapCanvasFrom(raw){
  const cv = document.createElement('canvas');
  cv.width = raw.w; cv.height = raw.h;
  const x = cv.getContext('2d');
  x.putImageData(cmapImageData(new Uint8ClampedArray(raw.data), raw.w, raw.h), 0, 0);
  return cv;
}

/* A layer's pixels as `{w, h, data}`, the one thing this screen reads.

   `L.raw` whenever the layer was fetched here, which is always in the page.
   The fallback reads a picture back the old way and is for the node harness,
   whose "images" are byte arrays already; it is cached so it runs once. */
function cmapRawOf(L){
  if(!L) return null;
  if(L.raw) return L.raw;
  const src = L.cv || L.img;
  if(!src) return null;
  if(src.data && !src.getContext){           // the harness's stand-in for an <img>
    L.raw = {w: src.naturalWidth || src.width, h: src.naturalHeight || src.height,
             data: src.data};
    return L.raw;
  }
  const w = src.naturalWidth || src.width, h = src.naturalHeight || src.height;
  const cv = document.createElement('canvas');
  cv.width = w; cv.height = h;
  const x = cv.getContext('2d', {willReadFrequently: true});
  x.imageSmoothingEnabled = false;
  x.drawImage(src, 0, 0);
  L.raw = {w, h, data: x.getImageData(0, 0, w, h).data};
  return L.raw;
}

/* THE COMPOSITE. Every ticked layer, in draw order, at one pixel per tile.

   This is the whole of the per-pixel work on this screen, it is at most a
   megapixel (descr_terrain.txt caps a map at 510x510), and it runs when the
   layer set, an opacity or the order changes - never on a pan, a zoom, a hover
   or a pick. `compKey` is what the composite was built from, so a repaint that
   changes nothing does not rebuild it. */
function cmapCompose(){
  const c = state.cmap;
  if(!c) return;
  const m = c.man;
  /* 37b: the front-end picture is NOT in here any more. This canvas is one
     pixel per tile, map_FE.tga has no relationship to the tile grid, and
     putting it in meant DaC's 768x768 was squeezed to 510x487 and then scaled
     back up by the view - the double resampling T3 exists to avoid. It is
     drawn on the canvas itself now, at its own resolution, on the frame the FE
     panel holds. See `cfeDraw` in mapfe.js. */
  const shown = c.order.filter(code => code !== 'fe'
    && c.layers[code].on && c.layers[code].img);
  // what the mask pass did is in the key: punching a colour through, lifting
  // the rivers out or drawing the heights as transparency all change the
  // picture, and a composite that did not notice would show the old one
  const key = ttCode('campmap.comp_key',{layers:shown.map(code => `${code}:${c.layers[code].opacity}`
    + `:${cmapModeKey(c, code)}`).join('|'),terrain:cmapTerrainOn(c) ? 1 : 0,fe:c.layers.fe && c.layers.fe.on ? 1 : 0});
  if(key === c.compKey && c.comp) return;
  if(!c.comp){
    c.comp = document.createElement('canvas');
    c.comp.width = m.width; c.comp.height = m.height;
  }
  const x = c.comp.getContext('2d');
  x.setTransform(1, 0, 0, 1, 0, 0);
  x.clearRect(0, 0, m.width, m.height);
  // a map with every layer off is not a blank screen: it is the sea the tool
  // draws around the map, so the shape of the thing is still there.
  // 23a's backdrop covers every tile of the map itself - texture, sea or pink -
  // so while it is on this fill would be an opaque sheet over it and is left
  // out. It is in the key above, so ticking the terrain off puts it back.
  // 37b: and not while the front-end picture is on either, for the same reason
  // one step further out. That picture is now drawn UNDER this canvas rather
  // than in it, so an opaque backdrop here is a sheet over it - which is what
  // it was, and the picture never appeared with every other layer off.
  if(!cmapTerrainOn(c) && !(c.layers.fe && c.layers.fe.on)){
    x.fillStyle = '#0b0d11';
    x.fillRect(0, 0, m.width, m.height);
  }
  x.imageSmoothingEnabled = false;
  for(const code of shown){
    const L = c.layers[code];
    x.globalAlpha = L.opacity;
    // A layer with no relationship to the tile grid - the front-end picture,
    // the water surface - is stretched over the map rather than left out. It
    // is a guess and the panel says so; leaving it out would be a different lie.
    x.drawImage(L.masked || L.cv || L.img, 0, 0, m.width, m.height);
  }
  // 16g's colouring used to be drawn here, last. 23b moved it out to
  // `cmapThemeDraw`, and the reason is T12's tint: a tint takes the luminosity
  // of what is under it, and what is under it is the terrain composite, which
  // is not in this canvas and cannot be - it is four pixels a tile and this is
  // one. A colouring blended against the layer stack alone would be a tint of
  // the wrong picture.
  x.globalAlpha = 1;
  c.compKey = key;
}

/* ---------- the view transform ---------- */

//: Where tile (tx,ty)'s top-left corner lands, in CSS pixels. Every other
//: screen coordinate in this file is built out of these two, on purpose.
function cmapX(tx){ const v = state.cmap.view; return v.ox + tx * v.zoom; }
function cmapY(ty){ const v = state.cmap.view; return v.oy + ty * v.zoom; }
//: And the exact inverse: the tile a point in the canvas is over.
function cmapTileAt(px, py){
  const v = state.cmap.view;
  return [Math.floor((px - v.ox) / v.zoom), Math.floor((py - v.oy) / v.zoom)];
}

function cmapCanvasSize(){
  const cv = document.getElementById('cmCanvas');
  return cv ? [cv.clientWidth || 1, cv.clientHeight || 1] : [1, 1];
}

/* The canvas's backing store, in device pixels.

   Kept separate from the drawing because it is the one thing that must NOT
   happen per frame: assigning to canvas.width clears the canvas and reallocates
   it, and doing that inside a pan is how a drag flickers. */
function cmapResize(){
  const cv = document.getElementById('cmCanvas');
  if(!cv) return false;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = Math.round((cv.clientWidth || 1) * dpr), h = Math.round((cv.clientHeight || 1) * dpr);
  // The stage's size, kept here because 17e's tooltip decides which side of the
  // cursor to sit on from it, and reading it back per pointer event would force
  // a layout on the one path that is not allowed to cost anything.
  const c = state.cmap, st = document.getElementById('cmStage');
  if(c && st){ c.stageW = st.clientWidth; c.stageH = st.clientHeight; }
  if(cv.width === w && cv.height === h) return false;
  cv.width = w; cv.height = h;
  return true;
}

function cmapFit(){
  const c = state.cmap;
  if(!c) return;
  const [w, h] = cmapCanvasSize();
  const z = Math.min(w / c.man.width, h / c.man.height) * 0.98;
  c.view.zoom = Math.max(CMAP_ZOOM_MIN, Math.min(CMAP_ZOOM_MAX, z));
  c.view.ox = (w - c.man.width * c.view.zoom) / 2;
  c.view.oy = (h - c.man.height * c.view.zoom) / 2;
  c.view.fitted = true;
  cmapPaint();
}

//: Zoom about the middle of the canvas, for the buttons and the keys. The wheel
//: zooms about the cursor instead - see cmapPointers.
function cmapZoomBy(f){
  const [w, h] = cmapCanvasSize();
  cmapZoomAbout(state.cmap.view.zoom * f, w / 2, h / 2);
}
function cmapZoomTo(z){
  const [w, h] = cmapCanvasSize();
  cmapZoomAbout(z, w / 2, h / 2);
}

/* Zoom, keeping whatever is at (px,py) exactly where it is.

   The tile under a fixed point must not move, or you lose the coastline you
   leaned in to look at. Worked in tile coordinates rather than by scaling the
   origin, because the tile under the point is the thing being held still. */
function cmapZoomAbout(z, px, py){
  const v = state.cmap.view;
  z = Math.max(CMAP_ZOOM_MIN, Math.min(CMAP_ZOOM_MAX, z));
  if(z === v.zoom) return;
  const tx = (px - v.ox) / v.zoom, ty = (py - v.oy) / v.zoom;
  v.zoom = z;
  v.ox = px - tx * z; v.oy = py - ty * z;
  cmapPaint();
}

/* ---------- drawing ---------- */

/* One frame, or one rectangle of one.

   `dirty` is a CSS-pixel rectangle [x0,y0,x1,y1] or nothing for the whole
   canvas. Passing one is not an optimisation of the same drawing - it changes
   how much is drawn: the source rectangle is narrowed to the tiles the dirty
   rectangle covers, so moving the hover cursor one tile copies a few dozen
   pixels out of the composite instead of a screenful. */
function cmapPaint(dirty){
  const c = state.cmap;
  const cv = document.getElementById('cmCanvas');
  if(!c || !cv || !c.comp) return;
  /* M18: the mesh is painted with this stack, so anything that changes the
     stack changes the picture on it.

     ONE hook, here, rather than one per caller. Everything that moves a layer,
     an opacity, the order, a punched colour, the season, the gap, a colouring
     or a stroke ends in a `cmapPaint`, and a list of those callers kept in
     map3d.js would be a list to forget to add to. `cm3Retexture` keys off what
     it last drew and returns on a match, so the pans and the hovers that also
     land here cost a string compare. */
  if(typeof cm3Retexture === 'function') cm3Retexture();
  const t0 = performance.now();
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = cv.width / dpr, h = cv.height / dpr;
  const x = cv.getContext('2d');
  x.setTransform(dpr, 0, 0, dpr, 0, 0);

  /* 17b - the trail the hover box left behind.

     A dirty rectangle is worked out in CSS pixels and the canvas is backed at
     devicePixelRatio, which on a 150% Windows display is 1.5. A rectangle on a
     CSS pixel boundary therefore lands half way through a device pixel, and the
     clip, the fill and the blit are all antialiased against that edge - so the
     boundary pixel keeps half of the frame before it. One tile of hover leaves
     a one-pixel darker outline, and a pointer sweep leaves a trail of them:
     1,330 pixels of residue over two sweeps on this machine, measured by
     diffing the dirty-rect frame against a full repaint of the same view.

     Snapping the rectangle outwards to whole device pixels costs at most one
     pixel of extra repaint per edge and removes the class of fault, rather than
     the hover box's instance of it. */
  const snap = r => [Math.floor(r[0] * dpr) / dpr, Math.floor(r[1] * dpr) / dpr,
                     Math.ceil(r[2] * dpr) / dpr, Math.ceil(r[3] * dpr) / dpr];
  const R = dirty ? snap(dirty) : [0, 0, w, h];
  x.save();
  if(dirty){ x.beginPath(); x.rect(R[0], R[1], R[2] - R[0], R[3] - R[1]); x.clip(); }
  x.fillStyle = '#0e1013';
  x.fillRect(R[0], R[1], R[2] - R[0], R[3] - R[1]);

  const v = c.view, m = c.man;
  // the tiles this rectangle covers, clamped to the map
  const x0 = Math.max(0, Math.floor((R[0] - v.ox) / v.zoom));
  const y0 = Math.max(0, Math.floor((R[1] - v.oy) / v.zoom));
  const x1 = Math.min(m.width, Math.ceil((R[2] - v.ox) / v.zoom));
  const y1 = Math.min(m.height, Math.ceil((R[3] - v.oy) / v.zoom));
  if(x1 > x0 && y1 > y0){
    // 23a's backdrop first, at its own several pixels a tile. It is under the
    // whole stack rather than in it, which is the one thing about it worth
    // stating: it is the ground, everything else on this screen is drawn on
    // top of the ground, and it is too detailed to go into a composite that is
    // one pixel a tile.
    cmapTerrainDraw(x, x0, y0, x1, y1);
    // 37b, and it is before the composite because the picture's draw order is
    // 0 - it is the bottom of the stack. Unclipped: the frame runs past the
    // grid on every installed mod and a picture cut off at the coast would be
    // a lie about what is being authored.
    if(typeof cfeDraw === 'function') cfeDraw(x);
    // Crisp once a tile is bigger than a screen pixel: this is a tool for
    // seeing which pixel a settlement stands on, and blur is the enemy of that.
    x.imageSmoothingEnabled = v.zoom < 1;
    x.drawImage(c.comp, x0, y0, x1 - x0, y1 - y0,
                cmapX(x0), cmapY(y0), (x1 - x0) * v.zoom, (y1 - y0) * v.zoom);
    // 16g's colouring, over the terrain and the stack both, because in tint
    // mode it is a reading of them rather than a sheet over them
    cmapThemeDraw(x, x0, y0, x1, y1);
    // 25: OpenStreetMap and the real coastline, over the stack at their own
    // opacity - the layers are opaque, so a backdrop under them is not seen
    if(typeof osmDraw === 'function') osmDraw(x, x0, y0, x1, y1);
    cmapOverlay(x, x0, y0, x1, y1);
  }
  x.restore();

  // 37b's frame, over everything and outside the dirty-rect clip, because it
  // is a control rather than a layer and it only exists while its panel is
  // open.
  if(typeof cfeDrawFrame === 'function') cfeDrawFrame(x);

  // What the last frame cost, on screen. It is here because this sub-phase's
  // exit criterion is a frame rate, and a number nobody can see is a claim.
  c.ms = performance.now() - t0;
  cmapReadout();
}

/* 16g's colouring, and T12's tint (23b).

   Two canvases rather than one, and the split is the whole of the tint:

     `overlay`      the fill - each province in its group's colour, or nothing
                    where it is in no group.
     `overlayEdge`  the frontiers, which are a line and are drawn as one.

   `solid` lays the fill over the map at the panel's opacity, which is what 16g
   always did. `tint` draws it with the canvas `color` blend, which takes the
   HUE AND SATURATION of the fill and the LUMINOSITY of what is already on the
   canvas - so the terrain's relief, its forests and its snow all still read and
   only the colour is the theme's. That is exactly TWMapReader's HSB fill: he
   runs the region's own pixels through a grayscale filter and then an
   HSBAdjustFilter set to the tint's hue and saturation, which is the same
   operation in two steps. His brightness stretch and its two cutoffs have
   nothing to port - they exist because his filter REPLACES the brightness and
   has to be stopped from crushing the relief, and the blend keeps it untouched.

   The frontiers are always laid on rather than blended. A border colour is a
   near-black with almost no saturation, and a `color` blend of that is a grey
   wash, not a line - it would delete the borders exactly when the tint made
   them most necessary. They take the same opacity as the fill, as they did when
   they were pixels inside it. */
function cmapThemeDraw(x, s0, t0, s1, t1){
  const c = state.cmap, v = c.view;
  if(!c.overlay && !c.overlayEdge) return;
  const dx = cmapX(s0), dy = cmapY(t0);
  const dw = (s1 - s0) * v.zoom, dh = (t1 - t0) * v.zoom;
  x.imageSmoothingEnabled = v.zoom < 1;
  x.globalAlpha = c.overlayAlpha == null ? 0.85 : c.overlayAlpha;
  if(c.overlay){
    x.globalCompositeOperation = c.overlayFill === 'tint' ? 'color' : 'source-over';
    x.drawImage(c.overlay, s0, t0, s1 - s0, t1 - t0, dx, dy, dw, dh);
    x.globalCompositeOperation = 'source-over';
  }
  if(c.overlayEdge)
    x.drawImage(c.overlayEdge, s0, t0, s1 - s0, t1 - t0, dx, dy, dw, dh);
  x.globalAlpha = 1;
}

/* Everything that is not a layer: the map's edge, the markers, the selected
   region's outline and the cell under the cursor. Clipped to the tile range the
   caller is repainting, so a dirty-rect frame does not walk 200 markers. */
function cmapOverlay(x, s0, t0, s1, t1){
  const c = state.cmap, v = c.view;
  // Rebuild only when edits or reloads invalidated the selected outline.
  cmapOutline(c.sel);

  if(c.outline && c.outline.width){
    x.save();
    x.shadowColor = '#000';
    x.shadowBlur = 3;
    x.imageSmoothingEnabled = false;
    x.drawImage(c.outline, s0, t0, s1 - s0, t1 - t0,
                cmapX(s0), cmapY(t0), (s1 - s0) * v.zoom, (t1 - t0) * v.zoom);
    x.restore();
  }

  /* The stroke being drawn right now, before the server has answered.

     A map-sized canvas that tiles are added to as the pointer passes over them
     and blitted here like the outline, rather than a few thousand strokeRects
     per frame. It is a promise, not a result: what lands is what Python did
     with the same samples, and this is thrown away and replaced by that on
     pointer-up. */
  const trail = cpaintTrail();
  if(trail){
    x.imageSmoothingEnabled = false;
    x.globalAlpha = 0.7;
    x.drawImage(trail, s0, t0, s1 - s0, t1 - t0,
                cmapX(s0), cmapY(t0), (s1 - s0) * v.zoom, (t1 - t0) * v.zoom);
    x.globalAlpha = 1;
  }

  const icons = cmapIconsOn();
  if(icons && v.zoom >= CMAP_GLYPH_ZOOM){
    // A glyph is drawn ON the tile, from the same two lines as everything else,
    // so it cannot drift off the pixel it is about however far you zoom in.
    // 17d: with the markers layer drawing settlements, this glyph is the same
    // pixel said twice - the campaign file's icon stands on it. The port glyph
    // stays either way: no record in descr_strat.txt is a port, so nothing else
    // draws one.
    const settleGlyph = !(state.cmk && state.cmk.on && state.cmk.cats.settlement
                          && state.cmk.groups.length);
    for(const r of c.man.regions){
      for(const [p, kind] of [[r.settlement, 's'], [r.port, 'p']]){
        if(!p || (kind === 's' && !settleGlyph)) continue;
        if(p[0] < s0 - 1 || p[0] > s1 || p[1] < t0 - 1 || p[1] > t1) continue;
        const X = cmapX(p[0]), Y = cmapY(p[1]), z = v.zoom;
        x.lineWidth = Math.max(1, z / 8);
        x.strokeStyle = kind === 's' ? 'rgba(255,255,255,.9)' : 'rgba(90,200,255,.95)';
        x.beginPath();
        if(kind === 's'){
          x.moveTo(X + z / 2, Y - z * .35); x.lineTo(X + z * 1.35, Y + z / 2);
          x.lineTo(X + z / 2, Y + z * 1.35); x.lineTo(X - z * .35, Y + z / 2);
          x.closePath();
        }else{
          if(state.cmk && state.cmk.on && state.cmk.cats.port) continue;
          x.arc(X + z / 2, Y + z / 2, z * .8, 0, Math.PI * 2);
        }
        x.stroke();
      }
    }
  }

  // 17d's markers sit above the layers and below the hover cell, so the cell
  // the pointer is on is never hidden by what is standing on it
  // 89c: a watchtower's line of sight goes under the markers it is about
  // 97b: the faction names are lettering on the land, so they go under every
  // marker and every settlement name that stands on it
  if(typeof cfnDraw === 'function') cfnDraw(x, s0, t0, s1, t1);
  if(icons && typeof cmkSightDraw === 'function') cmkSightDraw(x, s0, t0, s1, t1);
  if(icons && typeof cmkDraw === 'function') cmkDraw(x, s0, t0, s1, t1);
  // 20c's names go over the markers they are beside, and under the hover cell
  if(typeof clnDraw === 'function') clnDraw(x, s0, t0, s1, t1);

  // 22b: the Localize ring is over the markers and the names it is finding
  cmapLocateDraw(x);

  if(c.hover){
    const [hx, hy] = c.hover;
    if(hx >= s0 - 1 && hx <= s1 && hy >= t0 - 1 && hy <= t1){
      x.lineWidth = 1;
      // green while 20c's pin is waiting for a tile: the cell is the answer
      x.strokeStyle = state.cpin ? 'rgba(120,220,140,.98)' : 'rgba(200,164,92,.95)';
      // +0.5 so a one-pixel stroke lands on a pixel rather than across two
      x.strokeRect(cmapX(hx) - 0.5, cmapY(hy) - 0.5, v.zoom + 1, v.zoom + 1);
    }
  }

  // the map's own edge, so an all-sea corner is not mistaken for the window
  x.lineWidth = 1;
  x.strokeStyle = 'rgba(120,132,150,.55)';
  x.strokeRect(cmapX(0) - 0.5, cmapY(0) - 0.5,
               c.man.width * v.zoom + 1, c.man.height * v.zoom + 1);
}

//: The screen rectangle one tile occupies, grown by a pixel so a stroked
//: outline is inside the rectangle that repaints it.
function cmapCellRect(tx, ty){
  const z = state.cmap.view.zoom;
  return [cmapX(tx) - 2, cmapY(ty) - 2, cmapX(tx) + z + 2, cmapY(ty) + z + 2];
}

/* ---------- pan, zoom, hover and pick ---------- */

/* Lifted from the UV editor's pointer handling (viewer3d.js), including its one
   good rule: a press that never travelled is a pick, one that did was a pan. It
   is the difference between clicking a region and losing your place.

   Drawn synchronously in the handler rather than from requestAnimationFrame. A
   frame costs a fraction of a millisecond here, and scheduling it would put the
   picture one event behind the pointer - which is the exact thing named as this
   sub-phase's anti-goal. */
/* …and one thing 16e adds: which of the two the left button is for.

   With the paint tool armed the left button draws and the other two still pan,
   because a tool you have to put down to move the view is a tool you fight.
   With it off, nothing below behaves differently from 16c. */
function cmapPointers(cv){
  let last = null, moved = 0, mode = '';
  cv.addEventListener('contextmenu', e => e.preventDefault());
  cv.addEventListener('pointerdown', e => {
    last = [e.clientX, e.clientY]; moved = 0;
    cv.setPointerCapture(e.pointerId);
    // 20c: a pin waiting for a tile outranks the brush and the marker drag. It
    // is a question somebody just asked, and the press is its answer.
    const pin = typeof cpinArmed === 'function' && cpinArmed();
    mode = (e.button === 0 && !pin && cpaintArmed()) ? 'paint' : 'pan';
    // 17d: with the brush down the left button paints, as 16e settled. With it
    // up, a left press that starts on a character takes the button off the pan
    // and onto that character - the same rule, one layer further out.
    if(mode === 'pan' && !state.cmap.selectMode && e.button === 0 && !pin && typeof cmkDragStart === 'function'
       && cmkDragStart(cmapEventTile(cv, e))) mode = 'mark';
    // 37b: and with the FE panel open, a press on its frame or a corner of it
    // takes the button off the pan. Behind the brush, the pin and a character,
    // because those are all things somebody armed on purpose and this is a
    // rectangle that happens to be lying over the map.
    if(mode === 'pan' && !state.cmap.selectMode && e.button === 0 && !pin && typeof cfeDragStart === 'function'){
      const r = cv.getBoundingClientRect();
      if(cfeDragStart(e.clientX - r.left, e.clientY - r.top)) mode = 'fe';
    }
    if(mode === 'paint') cpaintDown(cmapEventTile(cv, e));
  });
  cv.addEventListener('pointerup', e => {
    if(mode === 'fe') cfeDragEnd();
    else if(mode === 'paint') cpaintUp();
    else if(mode === 'mark'){
      // a press on a character that never travelled is still a pick, exactly as
      // it is anywhere else on the map - taking the click away from the tile
      // because something is standing on it is how 17c happened
      if(last && moved < CMAP_DRAG_SLOP) cmapMarkClick(cmapEventTile(cv, e), e.shiftKey);
      else cmkDrop();
    }
    else if(last && moved < CMAP_DRAG_SLOP && state.cmap)
      cmapClickTile(cmapEventTile(cv, e), e.button, e.shiftKey);
    last = null; mode = '';
    if(state.cmap){ state.cmap.tipHold = false; cmapTipPaint(); }
    try{ cv.releasePointerCapture(e.pointerId); }catch(err){}
  });
  cv.addEventListener('pointercancel', () => {
    if(mode === 'paint') cpaintCancel();
    if(mode === 'fe') cfeDragEnd();
    if(mode === 'mark' && state.cmk){ state.cmk.drag = null; cmapPaint(); }
    last = null; mode = '';
  });
  cv.addEventListener('pointerleave', cmapHoverOff);
  cv.addEventListener('pointermove', e => {
    const c = state.cmap;
    if(!c) return;
    // where the panel goes, in the stage's own pixels. 17e.
    const b = cv.getBoundingClientRect(), st = document.getElementById('cmStage');
    const s = st ? st.getBoundingClientRect() : b;
    c.ptr = [e.clientX - s.left, e.clientY - s.top];
    // A drag is not a read: the panel would sit under the stroke being painted
    // and follow a pan it is not about, so it stands down until the button is up
    c.tipHold = !!(mode || last);
    if(mode === 'paint'){
      cpaintMove(cmapEventTile(cv, e));
      cmapHover(cmapEventTile(cv, e));
      return;
    }
    if(mode === 'fe'){
      const r = cv.getBoundingClientRect();
      cfeDragMove(e.clientX - r.left, e.clientY - r.top);
      return;
    }
    if(mode === 'mark'){
      // 22b: the travel is counted here too. It was only counted for a pan, so
      // a marker drag always ended with `moved` at 0 and pointerup read it as
      // a click - every drag since 17d was a pick, and nothing was ever dropped
      if(last){
        moved += Math.abs(e.clientX - last[0]) + Math.abs(e.clientY - last[1]);
        last = [e.clientX, e.clientY];
      }
      cmkDragMove(cmapEventTile(cv, e));
      cmapHover(cmapEventTile(cv, e));
      return;
    }
    if(last){
      const dx = e.clientX - last[0], dy = e.clientY - last[1];
      moved += Math.abs(dx) + Math.abs(dy);
      last = [e.clientX, e.clientY];
      c.view.ox += dx; c.view.oy += dy;
      // a pan moves everything, so this is the one interaction that is a whole
      // frame - and a whole frame is one drawImage of a sub-rect
      cmapPaint();
      cmapTipPaint();
      return;
    }
    cmapHover(cmapEventTile(cv, e));
  });
  cv.addEventListener('wheel', e => {
    if(!state.cmap) return;
    e.preventDefault();
    const r = cv.getBoundingClientRect();
    cmapZoomAbout(state.cmap.view.zoom * (e.deltaY > 0 ? 1 / 1.15 : 1.15),
                  e.clientX - r.left, e.clientY - r.top);
  }, {passive: false});
}

/* A click that landed on a tile, whichever view it landed in.

   97a: the 3D view picks a tile with a ray and then hands it here, so a click
   there and a click on the flat map are one piece of code and cannot drift.
   20c, M8: the pin takes the click, and nothing is selected by it. */
//: Shift adds the province to the ones picked, or takes it out (bulk region edit)
function cmapClickTile(tile, button, multi){
  if(button === 0 && typeof cpinTake === 'function' && cpinTake(tile)) return;
  if(button !== 0 || !cmapObjectPick(tile)) cmapPick(tile, multi);
  if(button === 2) cpaintPickRegion(state.cmap.sel);
}

//: A press on a character that never travelled. Still a pick, exactly as it is
//: anywhere else on the map: taking the click away from the tile because
//: something is standing on it is how 17c happened.
function cmapMarkClick(tile, multi){
  if(state.cmk) state.cmk.drag = null;
  cmapPaint();
  if(!cmapObjectPick(tile)) cmapPick(tile, multi);
}

/* 97c: whether the map's icons are drawn. One switch over all of them - the
   markers layer with every category it has, 16c's settlement and port glyphs,
   the dot 20c draws under a name, a watchtower's sight - so a map can be read
   for its land and its names alone without unticking nine boxes and
   remembering which they were. The boxes stay as they are underneath, and an
   icon that is not drawn cannot be clicked or dragged either: a press goes to
   the tile, as it would anywhere with nothing on it. */
function cmapIconsOn(){
  const c = state.cmap;
  return !c || c.icons !== false;
}

function cmapIconsToggle(){
  const c = state.cmap;
  if(!c) return;
  c.icons = !cmapIconsOn();
  const b = document.getElementById('cmIcoBtn');
  if(b) b.classList.toggle('on', c.icons);
  activity(tt('campmap.map_icons'), c.icons ? tt('campmap.showed_the_map_icons') : tt('campmap.hid_the_map_icons'));
  c.lab = null; c.saidZoom = null;
  if(typeof cm3Icons === 'function') cm3Icons();
  cmapPaint();
  cmapSaveLayers();
}

//: The pointer left the map, in either view.
function cmapHoverOff(){
  const c = state.cmap;
  if(!c) return;
  c.ptr = null;
  if(!c.hover){ cmapTipPaint(); return; }
  const was = cmapCellRect(...c.hover);
  c.hover = null;
  cmapPaint(was);
  cmapTipPaint();
}

function cmapEventTile(cv, e){
  const r = cv.getBoundingClientRect();
  return cmapTileAt(e.clientX - r.left, e.clientY - r.top);
}

/* The hover cell, in two rectangles.

   Rule 3, and the whole reason it is worth having: the cell the pointer left
   and the cell it entered are repainted, and nothing else is. On a 4K screen
   that is two rectangles of a few hundred pixels instead of eight million. */
function cmapHover(tile){
  const c = state.cmap;
  const [tx, ty] = tile;
  const on = tx >= 0 && ty >= 0 && tx < c.man.width && ty < c.man.height;
  const next = on ? [tx, ty] : null;
  const same = (!next && !c.hover) || (next && c.hover && next[0] === c.hover[0]
                                       && next[1] === c.hover[1]);
  if(same){ cmapReadout(); cmapTipPaint(); return; }
  // 89c: a new watchtower's sight follows the pointer, and a disc 21 tiles
  // across is not the one cell the two repaints below would redraw
  if(typeof cmkSightPlacing === 'function' && cmkSightPlacing()){
    c.hover = next;
    cmapPaint();
    cmapTipPaint();
    return;
  }
  const was = c.hover ? cmapCellRect(...c.hover) : null;
  c.hover = next;
  if(next) cmapPaint(cmapCellRect(tx, ty));
  if(was) cmapPaint(was);
  if(!next && !was) cmapReadout();
  cmapTipPaint();
}

/* What is under the cursor, said in the three things worth saying: the tile,
   the coordinates descr_strat.txt would write for it, and the region.

   No round trip and no per-pixel work. The colour comes off the composite's
   own source - the regions layer as the browser decoded it - and the region
   comes out of the manifest's table by packed key, which is the same key the
   Python index is built on. */
function cmapReadout(){
  const c = state.cmap, el = document.getElementById('cmRead');
  if(!el) return;
  // A pan is one of these per frame, and writing text into the DOM forces a
  // style recalculation whether the text changed or not. Only what moved is
  // written; `said` is what is on screen already.
  const z = c.view.zoom;
  const named = typeof clnCount === 'function' ? clnCount() : '';
  const zt = `${z >= 1 ? z.toFixed(z < 10 ? 1 : 0) : z.toFixed(2)}× · `
           + `${c.man.width}×${c.man.height}${named ? ' · ' + named : ''}`;
  const ze = document.getElementById('cmZoom');
  if(ze && c.saidZoom !== zt){ ze.textContent = zt; c.saidZoom = zt; }
  const pe = document.getElementById('cmPerf');
  const pt = `${c.ms.toFixed(2)} ms/frame`;
  if(pe && c.saidPerf !== pt){ pe.textContent = pt; c.saidPerf = pt; }

  // 17e: with the pointer on the map the tooltip beside it says all of this and
  // nine layers more, so the corner line would be the same tile twice, two
  // centimetres apart. It goes back to being the affordance it started as.
  let html = tt('campmap.move_the_pointer_over_the_map');
  if(c.hover){
    const [tx, ty] = c.hover;
    const r = cmapRegionAt(tx, ty);
    // game y, the transform descr_strat.txt is written in
    const gy = c.man.height - 1 - ty;
    html = `<b>${tx}, ${ty}</b> ${tt('campmap.image_game',{tx,gy})} `
      + (r === 'settlement' ? `<span class="w-good">${tt('campmap.settlement_pixel')}</span>`
       : r === 'port' ? `<span class="w-good">${tt('campmap.port_pixel')}</span>`
       : r ? `${cmapRegionName(r)}${r.id >= 0 ? ` <span class="count">#${r.id}</span>` : ''}`
       : `<span class="count">${tt('campmap.no_region')}</span>`);
  }
  // 17d: a drag holds the tooltip down, so this is the only line on screen
  // while one is in progress - and where it would land, and why it may not, is
  // the whole of what somebody dragging wants to read.
  const drag = state.cmk && state.cmk.drag;
  if(drag && drag.tile){
    html = `<b>${esc(drag.item.name || drag.item.kind)}</b> → `
      + `<b>${drag.tile[0]}, ${c.man.height - 1 - drag.tile[1]}</b> ${tt('campmap.game')}`
      + (drag.fault ? ` · <span class="w-bad">${esc(drag.fault)}</span>`
                    : ` ${tt('campmap.drop_to_plan_the_move')}`);
  }
  // 20c: while a pin waits, the line says what it would write, in the numbers
  // the field will get - which is the only coordinate somebody picking wants
  const pin = state.cpin;
  if(pin && !drag){
    const g = c.hover && typeof cpinGame === 'function'
      ? cpinGame(c.hover, c.man.width, c.man.height) : null;
    html = `⌖ ${esc(pin.what)} ← `
      + (g ? `<b>${g[0]}, ${g[1]}</b> ${tt('campmap.game_click_to_take_it')}`
           : `<span class="count">${tt('campmap.move_onto_the_map')}</span>`);
  }
  const hide = !drag && !pin && !!(c.hover && c.tip !== false);
  if(el.hidden !== hide) el.hidden = hide;
  if(!hide && c.saidRead !== html){ el.innerHTML = html; c.saidRead = html; }
}

/* ---------- the hover tooltip (17e) ----------

   Mylae's `MapPixelTooltip` is the thing his map reads best: hover a tile and a
   small panel beside the cursor names it on every layer at once. 16d had the
   same answer already - `campmap.probe_pixel` names one tile across all ten
   layers in 0.17 ms on vanilla and 0.80 ms on DaC - but put it behind a CLICK,
   because a round trip on the pointer is what this screen's rules exist to
   prevent. So this is the probe's answer, worked out in the browser: the layer
   pixels are the ones it was already served and the three tables it cannot
   derive travel with the manifest (`_vocab_view`).

   Two things his version gets wrong and this one does not. He nearest-colour
   matches a layer's legend within a distance of 30, which names colours that
   are not in the file at all, and tolerance-matches regions within 6, which on
   a map carrying a one-channel painting slip - and both real maps carry
   several - confidently names the wrong province. Every match here is exact,
   and a colour no table claims is said to be one. */

/* The panel on or off, remembered with the layer settings.

   It is on by default: naming what is under the pointer is the whole point of
   a map editor, and the cost is ten 1x1 reads. Off is for painting a long
   stroke, or for a screenshot. */
function cmapTipToggle(){
  const c = state.cmap;
  if(!c) return;
  c.tip = c.tip === false;
  const b = document.getElementById('cmTipBtn');
  if(b) b.classList.toggle('on', c.tip !== false);
  c.saidRead = null;
  cmapReadout();
  cmapTipPaint();
  cmapSaveLayers();
}

/* What one layer's colour at this tile is called, and its code name.

   A mirror of `campmap._colour_name`, and deliberately a small one: the tables
   arrive in the manifest and the four rules are four rules. `code` of null is
   the load-bearing half - it means NO TABLE THIS TOOLKIT HAS NAMES THIS
   COLOUR, which on DaC is a real answer (a stray (1,1,1) in map_features.tga,
   five colours in map_climates.tga that no climate declares) and is never
   rounded to the nearest thing that is named. */
function cmapNameColour(code, rgb){
  const c = state.cmap, v = (c.man && c.man.vocab) || {};
  const [r, g, b] = rgb;
  const k = (r << 16) | (g << 8) | b;
  const hit = list => (list || []).find(e => e.rgb && ((e.rgb[0] << 16) | (e.rgb[1] << 8) | e.rgb[2]) === k);
  if(code === 'regions'){
    const mk = c.man.markers;
    if(k === ((mk.settlement[0] << 16) | (mk.settlement[1] << 8) | mk.settlement[2]))
      return {name: tt('campmap.settlement_marker'), code: 'settlement'};
    if(k === ((mk.port[0] << 16) | (mk.port[1] << 8) | mk.port[2]))
      return {name: tt('campmap.port_marker'), code: 'port'};
    const reg = c.byKey.get(k);
    if(reg && reg.name) return {name: reg.name, code: reg.name, region: reg};
    return {name: '', code: null, region: reg || null};
  }
  if(code === 'heights'){
    // the measured rule, not the ground types: sea iff not greyscale, or black
    if(r === 0 && g === 0 && b === 0) return {name: tt('campmap.sea_pure_black'), code: 'sea'};
    if(!(r === g && g === b)) return {name: tt('campmap.sea_not_greyscale'), code: 'sea'};
    return {name: tt('campmap.land_height_of_255',{x:r}), code: 'land'};
  }
  if(code === 'ground_types'){
    const e = hit(v.ground_types);
    return e ? {name: e.name, code: e.code} : {name: '', code: null};
  }
  if(code === 'features'){
    const e = hit(v.features);
    if(!e) return {name: '', code: null};
    return {name: e.code === 'none' ? tt('campmap.nothing_here') : e.name, code: e.code};
  }
  if(code === 'climates'){
    const e = hit(v.climates);
    return e ? {name: e.name, code: e.code} : {name: '', code: null};
  }
  if(code === 'trade_routes')
    return k === 0 ? {name: tt('campmap.no_trade_route'), code: 'none'}
                   : {name: tt('campmap.trade_route'), code: 'route'};
  if(code === 'roughness'){
    if(!(r === g && g === b)) return {name: '', code: null};
    return r === 0 ? {name: tt('campmap.flat'), code: 'flat'}
                   : {name: tt('campmap.roughness_of_255',{x:r}), code: 'rough'};
  }
  if(code === 'fog'){
    if(r === 255 && g === 255 && b === 255) return {name: tt('campmap.unmarked'), code: 'unmarked'};
    if(r === 0 && g === 0 && b === 0) return {name: tt('campmap.marked'), code: 'marked'};
    return {name: '', code: null};
  }
  return {name: '', code: null};
}

/* One layer's pixel at one tile, or null.

   Layers are served at tile fit, so this is a 1x1 read at the tile's own
   coordinates - O(1) per layer, ten of them, which is what keeps rule 4. A
   layer that is not aligned to the grid has no value at a tile and says so
   rather than being sampled at coordinates that mean nothing in it. */
function cmapLayerRgb(code, tx, ty){
  const R = cmapRawOf(state.cmap.layers[code]);
  if(!R || tx < 0 || ty < 0 || tx >= R.w || ty >= R.h) return null;
  const p = (ty * R.w + tx) * 4, d = R.data;
  return [d[p], d[p + 1], d[p + 2]];
}

/* One layer's row, and there is always exactly one.

   28b: this used to return `''` three ways - a layer the map has not got, a
   layer whose picture has not arrived, and a tile the layer has no pixel for -
   so the row COUNT changed as the pointer crossed a layer's edge and the panel
   under the cursor jumped. The frame is fixed now: the manifest names ten
   layers and the tooltip writes ten rows, each one saying what it has to say,
   which is what the unaligned row has done since 17e.

   A row with nothing to report is dim rather than absent, because "this layer
   has no value on this tile" is an answer and a missing line is not. */
function cmapTipRow(ly, tx, ty){
  const none = why => `<div class="cmtiprow"><i class="none"></i>
    <span class="cmtipk">${esc(ly.label)}</span>
    <span class="cmtipv count">${why}</span></div>`;
  if(!ly.present) return none(tt('campmap.not_in_this_map'));
  if(!ly.aligned) return `<div class="cmtiprow"><i class="none"></i>
    <span class="cmtipk">${esc(ly.label)}</span>
    <span class="cmtipv w-bad">${esc(ly.problem || tt('campmap.the_wrong_size_for_this_map'))
      }</span></div>`;
  const L = state.cmap.layers[ly.code];
  if(L && !L.img) return none(L.failed ? tt('campmap.could_not_be_read') : tt('campmap.still_reading'));
  const rgb = cmapLayerRgb(ly.code, tx, ty);
  if(!rgb) return none(tt('campmap.no_value_here'));
  const n = cmapNameColour(ly.code, rgb);
  const val = n.code
    ? `${esc(n.name)}${n.code !== n.name ? ` <span class="count">(${esc(n.code)})</span>` : ''}`
    : tt('campmap.no_table_names_this_colour_rgb',{rgb:rgb.join(', ')});
  return `<div class="cmtiprow"><i style="background:rgb(${rgb.join(',')})"></i>
    <span class="cmtipk">${esc(ly.label)}</span>
    <span class="cmtipv">${val}</span></div>`;
}

// Keep hover compact; detailed layer values belong in the clicked-tile inspector.
function cmapTipHtml(tx, ty){
  const c = state.cmap, m = c.man;
  const objects = typeof cmkHoverHtml === 'function' ? cmkHoverHtml(tx,ty) : '';
  if(objects) return objects;
  const gy = m.height - 1 - ty;
  const rgb = cmapLayerRgb('regions', tx, ty);
  const n = rgb ? cmapNameColour('regions', rgb) : null;
  let name = `<span class="count">${tt('campmap.reading_the_region_layer')}</span>`, sub = '';
  if(n && (n.code === 'settlement' || n.code === 'port')){
    // 17c again: the marker belongs to the region around it, and saying which
    // is the whole difference between a readout and an answer
    const own = cmapMarkerOwner(tx, ty);
    name = `<span class="w-good">${esc(n.name)}</span>`;
    sub = own
      ? `${esc(own.region.settlement_name || own.region.name)} · ${esc(own.region.name)}`
      : `<span class="w-warn">${tt('campmap.no_region_claims_this_marker')}</span>`;
  }else if(n && n.region && n.region.name){
    const r = n.region;
    name = `${esc(r.name)}${r.id >= 0 ? ` <span class="count">#${r.id}</span>` : ''}`;
    sub = r.settlement_name
      ? `${esc(r.settlement_name)}${r.faction ? ` · ${esc(r.faction)}` : ''}` : '';
  }else if(n){
    // the sea, or a colour descr_regions.txt never declares - which is a real
    // state both real maps are in, and the sentence cmapRegionName already owns
    name = `<span class="count">${n.region ? esc(cmapRegionName(n.region))
                                           : tt('campmap.no_region')}</span>`;
  }
  return `<div class="cmtiphead">
      <div class="cmtipn">${name}</div>
      <div class="cmtipsub count">${sub || '&nbsp;'}</div>
    </div>
    <div class="cmtipxy"><b>${tx}, ${ty}</b> ${tt('campmap.image_game_2',{tx,gy})}</div>`;
}

// Hover only needs region identity, not the ten terrain layers.
function cmapTipLoad(){
  const c = state.cmap;
  if(!c || c.tipLoad) return;
  const want = Object.keys(c.layers).filter(code => {
    const L = c.layers[code];
    return code === 'regions' && L.def.present && L.def.aligned && !L.img && !L.loading && !L.failed;
  });
  if(!want.length){ c.tipLoad = !Object.values(c.layers).some(L => L.loading); return; }
  c.tipLoad = true;
  Promise.all(want.map(code => cmapFetchLayer(c, code))).then(() => {
    if(state.cmap !== c) return;
    c.saidTip = ''; c.tipKey = '';   // the panel can say more now than it could
    cmapTipPaint();
  });
}

/* Draw it, and put it where it can be read.

   Beside the cursor, flipped to the other side when it would run off the stage,
   so the panel never leaves the window and never sits under the pointer. The
   HTML is rebuilt only when it changed, for the same reason the corner readout
   is: writing into the DOM forces a style recalculation whether the text is
   different or not, and this runs per pointer event. */
function cmapTipPaint(){
  const c = state.cmap, el = document.getElementById('cmTip');
  if(!el || !c) return;
  if(!c.hover || !c.ptr || c.tip === false || c.tipHold){
    if(!el.hidden){ el.hidden = true; c.saidTip = ''; }
    return;
  }
  cmapTipLoad();
  /* The panel is about a TILE and it follows a POINTER, and at any zoom over
     1:1 most pointer events are still inside the tile the last one was in. So
     the contents are worked out when the tile changes and only the two edge
     offsets below are written when it does not: 0.65 ms against 0.17 ms,
     measured on Third Age Reforged with all eight aligned layers named. */
  const tile = `${c.hover[0]},${c.hover[1]}`;
  if(c.tipKey !== tile){
    const html = cmapTipHtml(c.hover[0], c.hover[1]);
    if(c.saidTip !== html){ el.innerHTML = html; c.saidTip = html; }
    c.tipKey = tile;
  }
  if(el.hidden) el.hidden = false;
  /* Which side of the cursor, decided from the pointer and the stage rather
     than from the panel's own width. Asking the panel how big it is means
     reading `offsetWidth` right after writing its HTML, which forces a layout
     per pointer event - so the panel is anchored by whichever two edges are
     furthest from the cursor and CSS lays it out afterwards. It also means the
     panel cannot leave the stage however long a province name is. */
  const [px, py] = c.ptr;
  const W = c.stageW || 0, H = c.stageH || 0;
  if(W && px > W * 0.55){ el.style.left = 'auto'; el.style.right = `${Math.round(W - px + 18)}px`; }
  else { el.style.right = 'auto'; el.style.left = `${Math.round(px + 18)}px`; }
  if(H && py > H * 0.6){ el.style.top = 'auto'; el.style.bottom = `${Math.round(H - py + 14)}px`; }
  else { el.style.bottom = 'auto'; el.style.top = `${Math.round(py + 14)}px`; }
}

/* The region a tile belongs to, or the string 'settlement' / 'port' when the
   tile is one of the two markers.

   Reads the regions layer's own bytes (`cmapRawOf`), one index per lookup. It
   used to read a 1x1 box back off a canvas, which a browser with canvas
   anti-fingerprinting answers with noise - see cmapFetchLayer. */
/* What to call a region on screen.

   A colour with no record in descr_regions.txt is either a hole in the mod or
   it is the sea, and the manifest carries the count that tells them apart -
   how many of its tiles the engine treats as sea. Vanilla's four undeclared
   colours are all ocean; DaC's ocean is one of two, and the other is a real
   517-tile province nobody wrote down. */
function cmapRegionName(r){
  if(r.name) return esc(r.name);
  if(r.pixels && r.sea * 2 >= r.pixels) return 'sea';
  return tt('campmap.a_region_descr_regions_txt_never');
}

/* One layer's pixels as a canvas the browser can read AND write.

   16c kept one of these for the region layer alone and called it `scratch`,
   because the hover readout needs a colour per pointer event and a round trip
   there is the exact thing this screen's rules exist to prevent. 16e paints, so
   any layer can need one - and once a layer has been painted, this canvas
   rather than its <img> is the truth about it. So everything that reads or
   draws a layer goes through here: there is one copy per layer, and never two
   that can disagree.

   Layers are served at tile fit, so one pixel here is one tile, which is the
   coordinate system every stroke and every answer from the server is in. */
function cmapPixels(code){
  const c = state.cmap, L = c && c.layers[code];
  if(!L || !L.img) return null;
  if(!L.cv){
    const R = cmapRawOf(L);
    if(!R) return null;
    // written from the bytes, never drawn from the picture and read back: the
    // bytes are the truth about the layer, and this canvas only shows them
    L.cv = cmapCanvasFrom(R);
    L.px = L.cv.getContext('2d');
    L.px.imageSmoothingEnabled = false;
  }
  return L.cv;
}

/* The region a settlement or port marker belongs to, from the manifest.

   Built once and kept: 200 regions is 265 markers on this map, and a Map keyed
   by the tile answers a click in one lookup. `null` is a real answer - a marker
   the read could not pair with a region is exactly what `findings.orphan_
   settlements` and `extra_settlements` are about, and 17c's rule is that a dead
   click says why rather than doing nothing. */
function cmapMarkerOwner(tx, ty){
  const c = state.cmap;
  if(!c.markerAt){
    c.markerAt = new Map();
    for(const r of c.man.regions){
      if(r.settlement) c.markerAt.set(r.settlement.join(','), {region: r, kind: 'settlement'});
      if(r.port) c.markerAt.set(r.port.join(','), {region: r, kind: 'port'});
    }
  }
  return c.markerAt.get(`${tx},${ty}`) || null;
}

function cmapRegionAt(tx, ty){
  const c = state.cmap;
  if(tx < 0 || ty < 0 || tx >= c.man.width || ty >= c.man.height) return null;
  const R = cmapRawOf(c.layers.regions);
  if(!R) return null;
  const p = (ty * R.w + tx) * 4, d = R.data;
  const k = (d[p] << 16) | (d[p + 1] << 8) | d[p + 2];
  const mk = c.man.markers;
  if(k === ((mk.settlement[0] << 16) | (mk.settlement[1] << 8) | mk.settlement[2]))
    return 'settlement';
  if(k === ((mk.port[0] << 16) | (mk.port[1] << 8) | mk.port[2])) return 'port';
  return c.byKey.get(k) || null;
}

/* The selected region, outlined.

   The one per-pixel pass in this file, and it is on the click rather than on
   the pointer: one scan of the region layer marking every pixel of this region
   that has a neighbour outside it. Cached by region, because clicking back and
   forth between two provinces should not pay for it twice. */
function cmapOutline(r){
  const c = state.cmap;
  const wants = c.multi && c.multi.size ? [...c.multi].sort((a, b) => a - b) : (r ? [r.key] : []);
  if(!r || !wants.length){ c.outline = null; c.outlineKey = -1; return; }
  const outlineKey = wants.join(',');
  if(c.outlineKey === outlineKey) return;
  const W = c.man.width, H = c.man.height;
  const R = cmapRawOf(c.layers.regions);
  if(!R){ c.outline = null; return; }
  const src = R.data;
  const out = document.createElement('canvas');
  out.width = W; out.height = H;
  const im = out.getContext('2d').createImageData(W, H);
  const dst = im.data;
  const want = new Set(wants);
  // one packed key per pixel, once, so the neighbour tests below are integer
  // comparisons rather than four more shifts each
  const keys = new Int32Array(W * H);
  for(let i = 0, n = W * H; i < n; i++)
    keys[i] = (src[i * 4] << 16) | (src[i * 4 + 1] << 8) | src[i * 4 + 2];
  for(let y = 0; y < H; y++){
    for(let xx = 0; xx < W; xx++){
      const j = y * W + xx;
      if(!want.has(keys[j])) continue;
      // The map's own edge counts as an edge of the region: a province running
      // off the side of the map is outlined there too, rather than opening.
      const edge = xx === 0     || !want.has(keys[j - 1])
                || xx === W - 1 || !want.has(keys[j + 1])
                || y === 0      || !want.has(keys[j - W])
                || y === H - 1  || !want.has(keys[j + W]);
      if(!edge) continue;
      const i = j * 4;
      dst[i] = 255; dst[i + 1] = 232; dst[i + 2] = 100; dst[i + 3] = 255;
    }
  }
  out.getContext('2d').putImageData(im, 0, 0);
  c.outline = out; c.outlineKey = outlineKey;
}

/* ---------- the legend ---------- */

/* One layer's colours, named. Fetched once per layer, on the disclosure.

   16c composited every layer honestly and that is what made two of them
   useless: `map_features.tga` is 97.7% black on DaC, black there means "nothing
   here", and ticking the layer at full opacity therefore hid the map under a
   black sheet with a few rivers on it. The fix is not a blend mode - it is
   knowing what the colours MEAN, which is the server's to say, because the
   vocabularies and the mod's own descr_climates.txt live there. */
async function cmapLegend(code){
  const c = state.cmap, L = c.layers[code];
  if(L.legend || L.legendBusy) return;
  L.legendBusy = true; L.legendErr = '';
  cmapRepanel();
  let r;
  try{ r = await api.get(`/api/map/legend?mod=${enc(c.mod)}&code=${enc(code)}`
                         + cmapCampQ()); }
  catch(e){ r = null; L.legendErr = errText(e); }
  if(state.cmap !== c) return;
  L.legendBusy = false;
  if(r) L.legend = r;
  cmapRepanel();
}

function cmapLegendHtml(code){
  const L = state.cmap.layers[code];
  if(L.legendBusy) return `<div class="cmleg"><span class="count">${tt('campmap.reading_the_layer')}</span></div>`;
  if(L.legendErr) return `<div class="cmleg"><span class="w-bad">${esc(L.legendErr)}</span></div>`;
  const g = L.legend;
  if(!g) return '';
  // 20a: the river overlay is a whitelist and it supersedes the hide set, so
  // these say so rather than silently doing nothing while it is on
  const whitelisted = code === 'features' && state.cmap.rivers;
  const rows = g.colours.map(k => {
    const pct = g.total ? (k.count * 100 / g.total) : 0;
    // the localised name first and the code name in brackets, which is the
    // shape every other picker in this toolkit uses - and an empty code name
    // is a colour no table knows, said as that rather than rounded to a guess
    const nm = k.code_name
      ? `${esc(k.name)} <span class="count">(${esc(k.code_name)})</span>`
      : `<span class="w-warn">${tt('campmap.no_table_names_this_colour')}</span>`;
    return `<div class="cmlegrow${L.hide.has(k.key) ? ' hid' : ''}">
      <label class="chk" title="${whitelisted
        ? tt('campmap.rivers_only_is_on_and_it')
        : tt('campmap.stop_drawing_this_colour_so_what')}">
        <input type="checkbox" data-lhide="${code}" data-key="${k.key}"
          ${whitelisted ? 'disabled' : ''}
          ${L.hide.has(k.key) ? 'checked' : ''}></label>
      <i style="background:rgb(${k.rgb.join(',')})"></i>
      <span class="cmlegnm">${nm}</span>
      <span class="count">${k.count.toLocaleString()} ·
        ${pct >= 0.1 ? pct.toFixed(1) : '<0.1'}%</span>
    </div>`;
  }).join('');
  const b = g.blank;
  return `<div class="cmleg">
    ${whitelisted ? `<div class="count">${tt('campmap.rivers_only_is_on_the_three')}</div>` : ''}
    ${b ? `<div class="count">${tt('campmap.hiding_rgb_makes_this_an_overlay',{rgb:b.rgb.join(','),rgb2:b.rgb.join(', '),why:esc(b.why),sourced:b.sourced ? '' : tt('campmap.measured_on_both_real_maps_rather')})}
      </div>` : ''}
    ${rows || `<span class="count">${tt('campmap.nothing_to_list')}</span>`}
    ${g.note ? `<div class="count">${esc(g.note)}</div>` : ''}
  </div>`;
}

/* Which packed colours are a river, off the manifest's own vocabulary.

   20a, D8. `mapvocab.RIVER_CODES` says which feature codes make up a river
   network and `_vocab_view` sends both the codes and the table out with the
   manifest, so the three colours are looked up here rather than written down a
   second time. mapcheck's four-connected river graph walks exactly these, which
   is the point: the overlay draws the tiles the validator complains about. */
function cmapRiverKeys(){
  const v = (state.cmap.man && state.cmap.man.vocab) || {};
  const want = new Set(v.rivers || []);
  const out = new Set();
  for(const f of v.features || [])
    if(want.has(f.code) && f.rgb)
      out.add((f.rgb[0] << 16) | (f.rgb[1] << 8) | f.rgb[2]);
  return out;
}

/* Grey level -> alpha for the heights layer, over the heights THIS map has.

   20a, T2. TWMapReader's rule is "darker means more transparent", and taken
   literally - alpha = the grey itself - it does not work on a real map. Land on
   both installed mods runs 1 to 255 but is nowhere near evenly spread: the
   median land tile is 32 of 255 on Divide and Conquer and 31 on Third Age
   Reforged, and a quarter of the land is under 19. A linear ramp draws half the
   continent at under 13% alpha, which is a layer you have ticked and cannot
   see.

   So the ramp is the land's own distribution: a tile's alpha is how much of the
   land is no higher than it. Darker is still more transparent - the mapping is
   monotonic, so no two heights swap places - but the ramp is spread over the
   heights the map actually contains rather than over a 0-255 nothing uses the
   top of. The panel says this in a sentence, because a ramp that is not the
   obvious one has to be readable off the screen.

   Sea is not on the ramp at all. `mapvocab.is_sea_height`'s measured rule - sea
   iff the pixel is not greyscale, or is black - is the same one `cmapNameColour`
   mirrors, and sea has no height to be a depth of.

   Comes back with the map's own median land height beside the ramp, because the
   panel has to be able to say what the ramp is spread over and the histogram is
   already in hand. The two installed mods happen to agree at 32 and 31; that is
   not a reason to print either of them over somebody else's map.

   One pass to count and one to write, both inside the mask pass's own budget.
   Cached on the layer and thrown away with the mask whenever the pixels move. */
function cmapHeightRamp(src){
  // the layer's bytes; a bare picture is read the way cmapRawOf reads one
  const R = (src && src.data && src.w) ? src : cmapRawOf({img: src});
  const w = R.w, h = R.h, d = R.data;
  const hist = new Float64Array(256);
  let land = 0;
  for(let i = 0, n = w * h; i < n; i++){
    const p = i * 4, r = d[p];
    if(r === 0 || r !== d[p + 1] || d[p + 1] !== d[p + 2]) continue;   // sea
    hist[r]++; land++;
  }
  const alpha = new Uint8Array(256);
  if(!land) return {alpha, median: 0, land: 0};
  // the midpoint of its own band, so the lowest land is not invisible and the
  // highest is not the only thing that is solid
  let below = 0, median = 0;
  for(let v = 1; v < 256; v++){
    alpha[v] = Math.round(255 * (below + hist[v] / 2) / land);
    below += hist[v];
    if(!median && below * 2 >= land) median = v;
  }
  return {alpha, median, land};
}

//: Everything about a layer that changes its pixels rather than where they are
//: drawn. Empty means the layer is drawn as it arrived and no copy is needed.
function cmapModeKey(c, code){
  const L = c.layers[code];
  const bits = [...L.hide].sort().join('.');
  const riv = (code === 'features' && c.rivers) ? ttCode('campmap.riv',{riverRgb:c.riverRgb.join(',')}) : '';
  const alp = (code === 'heights' && c.heightAlpha) ? 'alpha' : '';
  // 23a: with the terrain on, the ground types layer draws nothing INTO the
  // composite - the composite would be one flat colour a tile over a picture
  // that is several pixels a tile, which is the detail the whole feature is.
  // It is in the key like the other two readings, so turning it off brings the
  // colours back without anything else having to remember to rebuild.
  // `cmapTerrainOn` and not `terrain.on`, so the flat colours stay on screen
  // while the composite is being built and stay there for good if it will not
  // build. A layer emptied for a picture that never arrived is a blank map.
  const ter = (code === 'ground_types' && cmapTerrainOn(c)) ? 'terrain' : '';
  return [bits, riv, alp, ter].filter(Boolean).join('|');
}

/* A layer picture with its colours punched out, lifted out, or turned into
   transparency.

   One pass over at most a megapixel, on the tick that changes what the pass
   does, cached by that. Never per frame, never per pointer event: rule 4 of
   this phase holds, and 20a added two more reasons to run it without adding
   one to run it more often.

   Three transforms, and the order they are in is the order they mean:

     the river overlay   a whitelist. Every colour that is not one of the three
                         river colours goes, and the three that stay become one
                         colour - which is D8's whole point, because those three
                         inside a layer that is 97.7% black are not a picture of
                         a river system. It supersedes the hide set rather than
                         combining with it, and the legend says so by disabling
                         those tickboxes while it is on.
     the hide set        16d's, unchanged: named colours stop being drawn.
     height as alpha     T2's, and it is not a colour transform at all - the
                         grey stays and the alpha is read off the ramp. */
function cmapMask(c, code){
  const L = c.layers[code];
  const want = cmapModeKey(c, code);
  if(!L.img || !want){ L.masked = null; L.maskKey = ''; L.rivertiles = 0; return; }
  if(L.masked && L.maskKey === want) return;
  // the layer's bytes as they are NOW - painting writes them - copied, because
  // the pass below rewrites alpha and the bytes are what every lookup reads
  const R = cmapRawOf(L);
  if(!R){ L.masked = null; L.maskKey = ''; return; }
  const w = R.w, h = R.h;
  const cv = document.createElement('canvas');
  cv.width = w; cv.height = h;
  const x = cv.getContext('2d');
  x.imageSmoothingEnabled = false;
  const im = cmapImageData(new Uint8ClampedArray(R.data), w, h), d = im.data;
  // 23a: the terrain composite IS this layer, drawn properly and underneath, so
  // the flat colours come out entirely rather than being blended with it. The
  // layer stays ticked on: it is what the row's opacity fades and what the
  // legend still names, and both are about the same pixels.
  if(code === 'ground_types' && cmapTerrainOn(c)){
    for(let p = 3, n = w * h * 4; p < n; p += 4) d[p] = 0;
    x.putImageData(im, 0, 0);
    L.masked = cv; L.maskKey = want; return;
  }
  const riv = (code === 'features' && c.rivers) ? cmapRiverKeys() : null;
  const rgb = c.riverRgb;
  const ramp = (code === 'heights' && c.heightAlpha)
    ? (L.ramp || (L.ramp = cmapHeightRamp(R))) : null;
  let drawn = 0;
  for(let i = 0, n = w * h; i < n; i++){
    const p = i * 4, r = d[p], g = d[p + 1], b = d[p + 2];
    if(riv){
      if(riv.has((r << 16) | (g << 8) | b)){
        d[p] = rgb[0]; d[p + 1] = rgb[1]; d[p + 2] = rgb[2];
        drawn++;
      }else d[p + 3] = 0;
      continue;
    }
    if(L.hide.has((r << 16) | (g << 8) | b)){ d[p + 3] = 0; continue; }
    // sea has no height, and the ramp's own zero is the rest of the rule
    if(ramp) d[p + 3] = (r === g && g === b) ? ramp.alpha[r] : 0;
  }
  x.putImageData(im, 0, 0);
  L.masked = cv; L.maskKey = want; L.rivertiles = drawn;
}

/* The layers whose pixels just changed, put back on screen.

   Called by the paint tool after it has written the server's answer into
   `cmapPixels`. Three things are stale after that and all three are named here
   rather than left to a cache key that cannot see pixels: the punched-through
   copy of a layer whose hidden colours may now cover different tiles, the
   composite (whose key is the layer SET, which has not changed), and the
   selected region's outline when it was the region layer that moved. */
function cmapAfterPaint(codes){
  const c = state.cmap;
  if(!c) return;
  for(const code of codes){
    const L = c.layers[code];
    if(!L) continue;
    // 20a: the height ramp is a count of the pixels, so a stroke on the heights
    // layer invalidates it exactly as it invalidates the mask
    L.maskKey = ''; L.ramp = null;
    cmapMask(c, code);
  }
  // 23a: the terrain is built out of the ground types and the climates, so a
  // stroke on either makes the picture on screen one of the map before it. The
  // panel says so and offers the redraw; see `cmapTerrainHtml`.
  const wasStale = c.terrain.stale;
  if(c.terrain.on && codes.some(x => x === 'ground_types' || x === 'climates'))
    c.terrain.stale = true;
  c.compKey = '';
  if(codes.indexOf('regions') >= 0){
    c.outline = null; c.outlineKey = -1;
    // 97b: the provinces moved under the names, so they are laid out again
    if(typeof cfnRelayout === 'function') cfnRelayout();
    // A colouring is a recolour of THIS layer, so a stroke on it makes the one
    // on screen a picture of pixels that have moved. It is dropped rather than
    // rebuilt: rebuilding would need the table for a province the server has
    // not been told about yet, and a stale theme is worse than none.
    if(c.overlay){ c.overlay = null; c.overlayEdge = null; c.overlayKey = ''; }
  }
  cmapCompose();
  cmapPaint();
  // M18: `cmapPaint` above has already put the stroke on the mesh's texture.
  // A stroke on the HEIGHTS is the one that moves the surface itself, and
  // nothing in the texture's key would have noticed it.
  if(codes.indexOf('heights') >= 0 && typeof cm3Remesh === 'function') cm3Remesh();
  // the one thing here that changes the panel rather than the canvas
  if(c.terrain.stale && !wasStale) cmapRepanel();
}

function cmapHideColour(code, key, on){
  const c = state.cmap, L = c.layers[code];
  if(on) L.hide.add(key); else L.hide.delete(key);
  cmapMask(c, code);
  cmapCompose(); cmapPaint(); cmapSaveLayers();
  cmapRepanel();
}

/* ---------- the picked tile ---------- */

/* A pick is two questions and they have two different answers.

   "What is this tile?" is every layer at once, and only Python can name the
   colours - the ground and feature tables are the arbiter's, and the climate
   names come out of this mod's own descr_climates.txt, because DaC renames all
   twelve. "What is this region?" is a record in descr_regions.txt plus what the
   pixels say about it, and it is editable.

   Both are one small request on a CLICK. The hover readout stays where 16c put
   it - answered in the browser off the region layer it already has - because
   that one runs per pointer event and a round trip there would be the exact
   thing this phase's rules exist to prevent. */
async function cmapPick(tile, multi){
  const c = state.cmap;
  c.objectRequest = (c.objectRequest || 0) + 1;
  c.objectSel = null;
  const [tx, ty] = tile;
  const hit = cmapRegionAt(tx, ty);
  let r = (hit && typeof hit === 'object') ? hit : null;
  /* 17c - the settlement is the thing people click on, and it was the one tile
     that answered nothing.

     A settlement pixel is black and a port pixel is white, neither is a region
     colour, and both are excluded from the region-id scan - so the colour under
     the pointer named no region and the panel said "no region record on this
     tile" while the pointer was on Nottingham. Measured on Third Age Reforged:
     199 of its 200 settlements and all 65 ports behaved that way, which is most
     of "not every region is clickable".

     The marker belongs to whatever region surrounds it and the manifest already
     says which - `descr_regions.txt` names the settlement, and the read paired
     it with the pixel. This is the same hole `mapquery` had to close for a
     resource standing on a marker, closed the same way. */
  c.marker = '';
  if(!r && (hit === 'settlement' || hit === 'port')){
    const own = cmapMarkerOwner(tx, ty);
    if(own){ r = own.region; c.marker = own.kind; }
    else c.marker = `${hit}-orphan`;
  }
  const selected = c.multi || (c.multi = new Set());
  if(multi && r && r.name){
    if(selected.has(r.key)) selected.delete(r.key); else selected.add(r.key);
  }else{
    selected.clear();
    if(r && r.name) selected.add(r.key);
  }
  c.sel = r;
  c.pick = (tx >= 0 && ty >= 0 && tx < c.man.width && ty < c.man.height) ? [tx, ty] : null;
  cpaintWorkspacePaint();
  c.probe = null; c.probeErr = '';
  activity(tt('campmap.map_pick'), `${c.mod} ${tx},${ty} -> ${r ? r.name || 'undeclared' : hit || 'nothing'}`
    + (c.marker ? tt('campmap.on_the_marker',{marker:c.marker}) : ''));
  cmapOutline(r);
  cmapPaint();
  cmapPickPaint();
  // 28a: this click has just filled #cmPick, and #cmSettle, #cmChars and
  // #cmForts below - all four are the Province tab, and a click that fills a
  // panel nobody can see is the one way the strip is worse than the stack
  if(r && !cpaintArmed()) cmapSub('place', 'record');
  else cmapSurface('cmPick');
  // 22a: the forts panel lists the picked province's, and opens the one the
  // click landed on
  if(typeof cftPicked === 'function') cftPicked(c.pick);
  if(!c.pick) return;
  const want = c.pick.join(',');
  cmapProbe(c, tx, ty, want);
  // A region with no record has nothing to edit, and saying so is better than
  // an empty form: the ocean is the usual case, and a colour nobody declared is
  // the interesting one - both are named by cmapRegionName.
  if(r && r.name){ cmapOpenRegion(r.name); csOpen(r.name); cmapOpenPeople(r.name); }
  else { c.det = null; c.cv = null; state.cset = null; state.cx = null;
         cmapPickPaint(); csPaint(); cxPaint(); }
}

async function cmapProbe(c, tx, ty, want){
  let p;
  try{ p = await api.get(`/api/map/probe?mod=${enc(c.mod)}&x=${tx}&y=${ty}`
                         + cmapCampQ()); }
  catch(e){ if(state.cmap === c && c.pick && c.pick.join(',') === want){
    c.probeErr = errText(e); cmapPickPaint(); } return; }
  if(state.cmap !== c || !c.pick || c.pick.join(',') !== want) return;
  c.probe = p;
  cmapPickPaint();
}

/* Whose people to show beside a province: the faction that starts holding it.

   16i's panel is about a faction rather than about a tile, and the map has no
   other way to name one - so picking a province opens the people of whoever
   owns it, which is what somebody clicking on Nottingham to find its garrison
   is asking for. A province nobody holds leaves the panel where it was rather
   than emptying it, because that is a click on the sea, not a decision. */
async function cmapOpenPeople(region){
  const c = state.cmap;
  const request = c.objectRequest, campaign = c.campaign;
  let owner = '';
  try{
    const d = await api.get(`/api/map/settlement?mod=${enc(c.mod)}`
      + `&region=${enc(region)}${cmapCampQ()}`);
    owner = d.owner || '';
  }catch(e){ return; }
  if(state.cmap !== c || c.objectRequest !== request || c.campaign !== campaign || !owner) return;
  cxOpen(owner);
}

/* One region's record, its pixels and the pickers its boxes need.

   `w` is the working copy every box edits and every save is built from - the
   same shape the traits, ancillaries, factions and minor-file editors use, and
   the shape Ctrl+Z snapshots (see UNDO_SCOPES). The values beside it are what
   came off disk, so whether anything has changed is a comparison rather than a
   flag somebody has to remember to set. */
async function cmapOpenRegion(name, refresh){
  const c = state.cmap;
  if(!refresh && c.det && c.det.name === name && !c.det.error){
    cmapMultiRegionLoad(c, c.det);
    return;
  }
  c.det = {name, loading: true};
  c.cv = null;
  cmapPickPaint();
  let d;
  try{ d = await api.get(`/api/map/region?mod=${enc(c.mod)}&name=${enc(name)}`
    + cmapCampQ()); }
  catch(e){ d = {error: errText(e)}; }
  if(state.cmap !== c || !c.det || c.det.name !== name) return;
  c.det = d.error ? {name, error: d.error} : Object.assign({name}, d, {
    w: {legion: d.legion, faction: d.faction, rebels: d.rebels,
        resources: d.resources.slice(), triumph: d.triumph, farming: d.farming,
        religions: Object.assign({}, d.religions)},
    raw: '', touched: new Set(),
  });
  cmapPickPaint();
  undoReset();          // the working copy exists now: this is Ctrl+Z's baseline
  cmapMultiRegionLoad(c, c.det);
}

async function cmapMultiRegionLoad(c, d){
  const names = [...(c.multi || [])].map(key => c.byKey.get(key)).filter(Boolean)
    .map(r => r.name).filter(Boolean);
  if(names.length < 2){ d.multi = null; return; }
  let rows;
  try{ rows = await Promise.all(names.map(name => api.get(`/api/map/region?mod=${enc(c.mod)}&name=${enc(name)}`
    + cmapCampQ()))); }
  catch(e){ return; }
  if(state.cmap !== c || c.det !== d) return;
  const slots = ['legion', 'faction', 'rebels', 'resources', 'triumph', 'farming', 'religions'];
  d.multi = {names, differs: slots.filter(slot =>
    new Set(rows.map(row => JSON.stringify(row[slot]))).size > 1)};
  cmapPickPaint();
}

//: Everything below the layer stack: what the tile is, and what the region is.
//: The canvas is deliberately not in it - rebuilding that markup would throw
//: away the <canvas> and its 2d context with it.
function cmapPickPaint(){
  const el = document.getElementById('cmPick');
  if(!el) return;
  el.innerHTML = cmapProbeHtml() + cmapRegionHtml();
  // 32b: the mercenary panel follows the province the map has picked
  if(state.mcp && state.mcp.open && state.mcp.view === 'province') mcpPaint();
  const c = state.cmap;
  const side = document.getElementById('cmSide');
  if(side){
    side.classList.toggle('wide', !!(c.det && c.det.cv));
    cmapWireSplit();     // 28a: `.wide` and the dragged width cannot both size it
  }
  if(c.det && c.det.cv){
    cvWire(c.det.cv);
    cvBindHover(c.det.cv, document.getElementById('cmGui'));
  }
}

//: The form only, never the pane - the caret is in the pane.
function cmapRegionPaint(){
  const el = document.getElementById('cmGui');
  if(!el) return;
  el.innerHTML = cmapFormHtml();
  const d = state.cmap.det;
  if(d && d.cv) cvBindHover(d.cv, el);
}

function cmapProbeHtml(){
  const c = state.cmap;
  if(!c.pick) return `<div class="k">${tt('campmap.this_tile')}</div>
    <div class="count">${tt('campmap.click_the_map_to_name_a')}</div>`;
  const [tx, ty] = c.pick;
  const head = `<div class="k">${tt('campmap.this_tile_image_game',{tx,ty,tx2:tx,x:c.man.height - 1 - ty})}
    <button class="cmcopy" onclick="cmapCopyTile()"
      title="${ttA('campmap.copy_this_tile_as_x_y',{tx,x:c.man.height - 1 - ty})}">⧉</button></div>`;
  if(c.probeErr) return head + `<div class="w-bad">${esc(c.probeErr)}</div>`;
  if(!c.probe) return head + `<div class="count">${tt('campmap.reading_the_ten_layers')}</div>`;
  const p = c.probe;
  const rows = p.layers.map(L => {
    const val = L.problem
      ? `<span class="count">${esc(L.problem)}</span>`
      : L.code_name
        ? `${esc(L.name)} <span class="count">(${esc(L.code_name)})</span>`
        : `<span class="w-warn">${esc(L.name) || tt('campmap.no_table_names_this_colour')}</span>`;
    // one line per layer, and it has to READ as one line at 336px: the label,
    // the value and the raw triple in that order, wrapping rather than each
    // fighting the others for a column of its own
    return `<div class="cmtrow">
      <i style="background:${L.rgb ? `rgb(${L.rgb.join(',')})` : 'transparent'}"></i>
      <span class="cmtval"><span class="cmtnm">${esc(L.label)}</span> ${val}${
        L.rgb ? ` <span class="count">· ${L.rgb.join(', ')}</span>` : ''}</span>
    </div>`;
  }).join('');
  const marker = p.marker
    ? `<div class="w-good">${tt('campmap.this_is_the_marker_pixel_it',{marker:esc(p.marker)})}</div>` : '';
  return head + marker + `<div class="cmprobe">${rows}</div>
    <div class="count">${tt(p.sea === null ? 'campmap.engine_treats_tile_unknown' : p.sea ? 'campmap.engine_treats_tile_sea' : 'campmap.engine_treats_tile_land')}</div>`;
}

/* ---------- the region, editable ---------- */

function cmapRegionHtml(){
  const c = state.cmap, d = c.det;
  if(!c.pick) return '';
  if(!d){
    // 17c: a click that opens no form says which of the three reasons it is,
    // rather than the one sentence that used to cover all of them.
    if(c.marker && c.marker.endsWith('-orphan')){
      const kind = c.marker.split('-')[0];
      return `<div class="k">${tt('campmap.this_region')}</div>
        <div class="w-warn">${tt('campmap.this_is_a_marker_pixel_and',{kind:esc(kind),kind2:esc(kind)})}</div>`;
    }
    return `<div class="k">${tt('campmap.this_region')}</div>
      <div class="count">${tt('campmap.nothing_in_descr_regions_txt_to',{x:c.sel ? esc(cmapRegionName(c.sel)).replace(/<[^>]+>/g, '')
        : tt('campmap.no_region_record_on_this_tile')})}</div>`;
  }
  if(d.loading) return `<div class="k">${tt('campmap.this_region')}</div>
    <div class="count">${tt('campmap.reading',{name:esc(d.name)})}</div>`;
  if(d.error) return `<div class="k">${tt('campmap.this_region')}</div>
    <div class="w-bad">${esc(d.error)}</div>`;
  return `<div class="cmbar2">
      <div><b>${esc(d.shown || d.name)}</b>
        <span class="count">${tt('campmap.lines',{file:esc(d.file),lines:d.lines[0],lines2:d.lines[1]})}</span></div>
      <span class="sp"></span>
      <button class="${d.cv ? 'on' : ''}" onclick="cmapCvToggle()"
        title="${ttA('campmap.show_this_region_exactly_as_descr')}"
        >${tt('common.code_view')}</button>
      <button class="danger med2" onclick="rdlOpen()"
        title="${ttA('campmap.delete_this_province_and_give_its')}"
        >${tt('common.delete')}</button>
      <button class="primary" onclick="cmapSave()">${tt('common.save')}</button>
    </div>
    <div id="cmGui">${cmapFormHtml()}</div>
    ${d.cv ? `<div id="cmCodeCol" style="padding-top:12px">${cvHtml(d.cv)}</div>` : ''}`;
}

//: The three fields nobody may retype here, and why. Said on the form rather
//: than only when a save is refused, because a box you cannot use should look
//: like one before you have typed into it.
/* 19b corrected the settlement sentence. It used to say descr_strat.txt points
   at a settlement's name, and measured over both installed mods it does not: a
   settlement block carries `region <province>` and never names itself. Every
   whole-word hit in either mod's descr_strat.txt is a unit type, a portrait or
   a comment. */
const CMAP_LOCKED = {
  name: tt('campmap.locked_name_tip'),
  settlement: tt('campmap.locked_settlement_tip'),
  rgb: tt('campmap.locked_rgb_tip'),
};

/* ---- renaming the province or its settlement (19b, D2) ----

   The box stays read-only and the rename is its own dialog, because it is its
   own save: it rewrites files this panel has never opened - the win conditions,
   the mercenary pools, the music types, a second campaign's descr_strat - and it
   is one backup set over all of them rather than a field on this form.

   Afterwards the panel re-opens under the NEW name: the record it was showing
   does not exist any more, so repainting the old one would find nothing. */
function cmapRename(subject){
  const c = state.cmap, d = c.det;
  if(!d || c.busy) return;
  const was = d.name;
  renameOpen(c.mod, subject, subject === 'region' ? d.name : d.settlement,
             async (name) => { c.det = null;
                               await cmapOpenRegion(subject === 'region' ? name : was); });
}

/* 89d: "how do I redraw a province?" - asked by someone who had painted one,
   gone on to its settlement, and not found the way back. The brush lived only
   on the Paint tab and the map's toolbar; this puts it on the province itself.
   One press: the Paint tab's brush, this province as its colour, armed. */
function cmapPaintProvince(name){
  const c = state.cmap;
  if(!c || typeof cpaintOpen !== 'function') return;
  if(state.cpin && typeof cpinCancel === 'function') cpinCancel();
  c.selectMode = false;
  cpaintOpen();
  const p = state.cpaint;
  if(!p) return;
  cpaintPickRegion({name});
  if(!['brush', 'bucket', 'pencil'].includes(p.tool)) p.tool = 'brush';
  if(!p.on) cpaintToggle();
  if(!p.on) return;                     // refused, and the panel says why
  cmapSub('paint', 'brush');
  cpaintPaint();
  toast(tt('campmap.painting_province',{name}), 5000);
}

function cmapFormHtml(){
  const d = state.cmap.det, w = d.w, v = d.vocab;
  //: `rename` is the subject the rename dialog opens on, for the two fields a
  //: rename can follow. The colour is not one of them: it is pixels, not a name.
  const lock = (label, value, why, extra, rename) => `<div class="cmfield">
    <label>${tt('campmap.locked',{label:esc(label),why:esc(why),x:rename ? `<button class="cmrename med2" title="${esc(why)}"
        onclick="cmapRename('${esc(rename)}')">${tt('campmap.rename')}</button>` : ''})}</label>
    <input value="${esc(value)}" readonly>
    ${extra ? `<div class="count">${extra}</div>` : ''}</div>`;
  const pick = (label, slot, list, labels) => `<div class="cmfield">
    <label>${esc(label)}</label>
    <input list="cml-${slot}" value="${esc(w[slot] || '')}"
      oninput="cmapSet('${slot}', this.value)">
    <datalist id="cml-${slot}">${(list || []).map(x =>
      `<option value="${esc(x)}">${esc((labels && labels[x]) || '')}</option>`).join('')}
    </datalist></div>`;
  const total = cmapReligionTotal();
  const px = d.pixels;
  return cmapFindingsHtml2() + `
    <div class="cmform">
      ${lock(tt('campmap.region_name'), d.name, CMAP_LOCKED.name,
             d.shown ? `${tt('campmap.shown_in_game_as')} <b>${esc(d.shown)}</b>`
                     : `<span class="w-warn">${tt('campmap.no_line_in_the_names_file')} `
                       + `${tt('campmap.player_reads_this_key')}</span>`, 'region')}
      ${d.has.settlement ? lock(tt('common.settlement'), d.settlement, CMAP_LOCKED.settlement,
             d.settlement_shown ? `${tt('campmap.shown_in_game_as')} <b>${esc(d.settlement_shown)}</b>`
                                : `<span class="w-warn">${tt('campmap.no_line_in_the_names_file_2')}`
                                  + '</span>', 'settlement')
        : `<div class="count">${tt('campmap.this_is_the_short_wasteland_form')}</div>`}
      ${lock(tt('campmap.colour'), d.rgb.join(' '), CMAP_LOCKED.rgb,
             `<i class="cmsw" style="background:rgb(${d.rgb.join(',')})"></i>
              ${tt('campmap.region_id',{x:px && px.region_id >= 0 ? px.region_id : '-'})}
              <button class="cmrename med2" title="${ttA('campmap.repaint_every_tile_of_this_province')}" onclick="rclOpen('${esc(d.name)}')">${tt('campmap.change_colour')}</button>
              <button class="cmrename med2" title="${ttA('campmap.paint_tiles_title')}" onclick="cmapPaintProvince('${esc(d.name)}')">${tt('campmap.paint_tiles')}</button>`)}
      ${pick(tt('campmap.legion'), 'legion', [d.name])}
      ${d.has.faction ? pick(tt('campmap.creator_faction'), 'faction', v.factions, v.faction_labels) : ''}
      ${d.has.rebels ? pick(tt('campmap.rebel_type'), 'rebels', v.rebels) : ''}
      ${d.has.resources || !d.wasteland ? cmapResourceHtml() : ''}
      ${d.has.triumph ? `<div class="cmfield"><label>${tt('campmap.triumph_value')}</label>
        <input type="number" value="${w.triumph}" min="0" max="20"
          oninput="cmapSet('triumph', this.value)">
        <div class="count med2">${tt('campmap.geomods_manual_leave_it_at_5')}</div></div>` : ''}
      ${d.has.farming ? `<div class="cmfield"><label>${tt('campmap.base_farming_level')}</label>
        <input type="number" value="${w.farming}" min="0" max="${romeMod(state.cmap.mod) ? 14 : 7}"
          oninput="cmapSet('farming', this.value)">
        <div class="count med2">${tt('campmap.4_is_about_average_6_7')}</div></div>` : ''}
    </div>
    ${romeMod(state.cmap.mod) ? '' : cmapNamesHtml() + cmapMercHtml()}
    ${cmapMusicHtml()}
    ${d.has.religions ? `<div class="k">${tt('campmap.religions_total',{total:total === 100 ? 'count' : 'w-bad',total2:total,x:total === 100 ? '' : tt('campmap.the_game_crashes_on_load_unless',{total:total > 100 ? '+' : '',total2:total - 100})})}</div>
      <div class="cmrels">${cmapReligionRows()}</div>` : ''}
    ${cmapPixelHtml()}`;
}

/* ---- the words the player reads (19a, D4) ----

   `imperial_campaign_regions_and_settlement_names.txt` keys a province and its
   settlement by their own code names. 16f has reported a missing key since it
   was written and nothing in the toolkit could write one, which is a fault the
   new-region wizard was creating and then complaining about.

   Its own save, for 17f's reason and the mercenary pool's: a third file, a
   third undo entry, each naming what it put back. The region record is not
   touched by this button and this button does not touch the region record. */
//: What each row of the names panel is called. 33 made it three; the slots
//: are `namekeys.ROW_WHAT`'s and the two tables are meant to stay in step.
const CMAP_NAME_ROWS = {region: tt('common.province'), settlement: tt('common.settlement'),
                        legion: tt('campmap.legion')};

function cmapNamesHtml(){
  const d = state.cmap.det, n = d.names;
  if(!n) return '';
  if(!n.have) return `<div class="k">${tt('campmap.names_the_player_reads')}
    <span class="count">${esc(n.problem || tt('campmap.no_names_file'))}</span></div>`;
  const pick = d.namePick || {};
  const rows = (n.rows || []).map(r => {
    const now = pick[r.slot] === undefined ? r.value : pick[r.slot];
    /* 33, G4. The legion is the third key and the only one that need not name
       this province: DaC writes the line on 199 of its 200 records and only 80
       of those point at the record's own name, the rest at another province's
       key or at a settlement's. So the label says whose key it is rather than
       letting it read as this province's third name. */
    const mine = r.key === d.name || r.key === d.settlement;
    return `<div class="cmfield">
      <label>${CMAP_NAME_ROWS[r.slot] || r.slot}
        <span class="count">{${esc(r.key)}}${
          r.slot === 'legion' && !mine ? tt('campmap.another_records_key') : ''}</span></label>
      <input value="${esc(now)}" placeholder="${esc(r.key)}"
        oninput="cmapNameSet('${esc(r.slot)}', this.value)">
      ${r.set ? '' : `<div class="w-warn">${tt('campmap.no_line_in_this_file_yet')}</div>`}</div>`;
  }).join('');
  const dirty = (n.rows || []).some(r =>
    pick[r.slot] !== undefined && pick[r.slot] !== r.value);
  return `<div class="k">${ttN('campmap.names_player_reads_keys',n.keys,{file:esc(n.file)})}</div>
    <div class="cmform">${rows}
      <div class="count">${dirty
        ? tt('campmap.names_unsaved',{file:esc(n.file)})
        : tt('campmap.blank_here_and_the_campaign_map')}</div>
      ${dirty ? `<button class="primary" style="margin-top:6px"
        onclick="cmapNamesSave()">${tt('campmap.save_names')}</button>` : ''}
    </div>`;
}

function cmapNameSet(slot, value){
  const d = state.cmap.det;
  if(!d) return;
  d.namePick = Object.assign({}, d.namePick || {}, {[slot]: value});
  cmapRegionPaint();
}

async function cmapNamesSave(){
  const c = state.cmap, d = c.det;
  if(!d || c.busy || !d.namePick) return;
  const edits = {};
  for(const r of (d.names.rows || []))
    if(d.namePick[r.slot] !== undefined && d.namePick[r.slot] !== r.value)
      edits[r.slot] = d.namePick[r.slot];
  if(!Object.keys(edits).length) return;
  const body = {mod: c.mod, what: 'region_names', region: d.name, edits};
  c.busy = true;
  let plan;
  try{ plan = await api.post('/api/namekeys/plan', body); }
  finally{ c.busy = false; }
  if(plan.error){ toast('✗ ' + plan.error, 8000); return; }
  const p = plan.plan || {};
  if(!confirm(tt('campmap.write_names_confirm',{changes:(p.changes || []).join('\n') || tt('common.no_visible_change'),
      warnings:(p.warnings || []).length ? (p.warnings || []).slice(0, 3).join('\n') + '\n\n' : '',
      files:(p.files || []).join(', ')}))) return;
  c.busy = true;
  let res;
  try{ res = await api.post('/api/namekeys/apply', body); }
  finally{ c.busy = false; }
  if(res.error){ toast('✗ ' + res.error, 8000); return; }
  toast(tt('campmap.names_saved_and_the_compiled_archive'));
  const name = d.name;
  c.det = null;
  await cmapOpenRegion(name);
}

/* ---- the province's mercenary pool (18a, G3) ----

   `descr_mercenaries.txt` groups provinces into pools and sells a different
   roster in each. 16b read it and the picker has been deferred ever since.

   It saves on its own rather than riding on the region save, and that is 17f's
   ruling rather than a shortcut: this is one screen over two files, and the
   pool is not a field of the region record - it is a word on a `regions` line
   in another file, in the campaign folder. Two files, two saves, two undo
   entries, each naming the file it put back.

   Measured across both installed mods: 84 pools over 341 provinces, and not one
   province is in two pools. That is what lets this be a single choice rather
   than a set of tick boxes. */
function cmapMercHtml(){
  const d = state.cmap.det, m = d.mercenaries;
  if(!m) return '';
  if(!m.have) return `<div class="k">${tt('campmap.mercenaries')}
    <span class="count">${esc(m.problem || tt('campmap.no_pool_file'))}</span></div>`;
  const now = d.mercPick === undefined ? m.pool : d.mercPick;
  const dirty = now !== m.pool;
  return `<div class="k">${tt('campmap.mercenaries_which_pool_this_province_hires')}</div>
    <div class="cmform">
      <div class="cmfield">
        <label>${tt('campmap.pool')}</label>
        <select onchange="cmapMercSet(this.value)">
          <option value="" ${now ? '' : 'selected'}>${tt('campmap.none_nothing_is_hired_here')}</option>
          ${(m.pools || []).map(p => `<option value="${esc(p.name)}"
            ${p.name === now ? 'selected' : ''}>${tt('campmap.merc_pool_option',{name:esc(p.name),regions:ttN('campmap.merc_pool_provinces',p.regions),units:ttN('campmap.merc_pool_units',p.units)})}</option>`).join('')}
        </select>
        <div class="count">${m.units && m.units.length && !dirty
          ? tt('campmap.merc_sells',{units:m.units.map(esc).join(', ')})
          : dirty ? tt('campmap.merc_unsaved',{file:esc(m.file)})
          : tt('campmap.this_province_is_in_no_pool')}</div>
        ${dirty ? `<button class="primary" style="margin-top:6px"
          onclick="cmapMercSave()">${tt('campmap.save_mercenary_pool')}</button>` : ''}
      </div>
    </div>`;
}

function cmapMercSet(value){
  const d = state.cmap.det;
  if(!d) return;
  d.mercPick = value;
  cmapRegionPaint();
}

async function cmapMercSave(){
  const c = state.cmap, d = c.det;
  if(!d || c.busy || d.mercPick === undefined) return;
  const body = {mod:c.mod, what:'mercenaries', campaign:d.campaign,
                name:d.name, edits:{pool:d.mercPick}};
  if(!await cmapCampfilesSave(d, body, 'campmap.write_merc_confirm',
      d.mercenaries.file)) return;
  toast(tt('campmap.mercenary_pool_saved_log_can_undo'));
  c.det = null;
  await cmapOpenRegion(d.name);
}

/* ---- 33, G2: which music this province plays ----

   `descr_sounds_music_types.txt` groups provinces into music types. B1 could
   give a NEW province one through `mapquery.add_music_region` and 24 could take
   one away with `drop_music_region`; changing an existing province's is the
   third and last call against that writer.

   It saves on its own, which is the third time this panel makes that ruling -
   17f's, and the mercenary pool and the names boxes before it. The difference
   here is that the file is a fact about the MAP rather than about one campaign:
   it sits beside the ten layers in `world/maps/base`, so no campaign is named
   in the request and switching campaign does not change the answer.

   Two states this panel reports rather than tidies away, because both are real
   on the mods installed here: a province under two music types (58 of
   `vanilla_kingdoms_uncompromised`'s) and one named twice inside a single type
   (2 of Vanilla Redux's). The engine plays one of them either way. Saving is
   what resolves it, and the plan says so before it does. */
function cmapMusicHtml(){
  const d = state.cmap.det, mu = d.music;
  if(!mu) return '';
  if(!mu.have) return `<div class="k">${tt('campmap.music')}
    <span class="count">${esc(mu.problem || tt('campmap.no_music_file'))}</span></div>`;
  const now = d.musicPick === undefined ? mu.type : d.musicPick;
  const dirty = now !== mu.type;
  const odd = (mu.also || []).length
    ? `<span class="w-warn">${tt('campmap.also_under_the_engine_plays_the',{x:(mu.also || []).map(esc).join(', ')})}</span>`
    : mu.twice
      ? `<span class="w-warn">${tt('campmap.named_times_inside_saving_leaves_it',{x:mu.twice + 1,type:esc(mu.type)})}</span>`
      : '';
  return `<div class="k">${tt('campmap.music_which_music_type_this_province')}</div>
    <div class="cmform">
      <div class="cmfield">
        <label>${tt('campmap.music_type')}</label>
        <select onchange="cmapMusicSet(this.value)">
          <option value="" ${now ? '' : 'selected'}>${tt('campmap.none_the_engine_says_so_at')}</option>
          ${(mu.types || []).map(t => `<option value="${esc(t.name)}"
            ${t.name === now ? 'selected' : ''}>${ttN('campmap.music_type_provinces',t.regions,{name:esc(t.name)})}</option>`).join('')}
        </select>
        <div class="count">${dirty
          ? tt('campmap.music_unsaved',{file:esc(mu.file)})
          : odd || tt('campmap.music_shared_note')}</div>
        ${dirty && odd ? `<div class="count">${odd}</div>` : ''}
        ${dirty ? `<button class="primary" style="margin-top:6px"
          onclick="cmapMusicSave()">${tt('campmap.save_music_type')}</button>` : ''}
      </div>
    </div>`;
}

function cmapMusicSet(value){
  const d = state.cmap.det;
  if(!d) return;
  d.musicPick = value;
  cmapRegionPaint();
}

async function cmapMusicSave(){
  const c = state.cmap, d = c.det;
  if(!d || c.busy || d.musicPick === undefined) return;
  const body = {mod: c.mod, what: 'music', name: d.name,
                edits: {music_type: d.musicPick}};
  if(!await cmapCampfilesSave(d, body, 'campmap.write_music_confirm',
      d.music.file)) return;
  toast(tt('campmap.music_type_saved_log_can_undo'));
  c.det = null;
  await cmapOpenRegion(d.name);
}

/* The pool and music pickers write records outside descr_regions.txt, but they
   still follow the Region tab's multi-selection. Each apply request is sent
   separately so the server re-plans it against the file written by the prior
   request instead of overwriting that earlier selection with a stale preview. */
async function cmapCampfilesSave(d, body, confirmKey, file){
  const c = state.cmap;
  const regions = d.multi && d.multi.names.length > 1 ? d.multi.names : [d.name];
  c.busy = true;
  let plans;
  try{ plans = await Promise.all(regions.map(name => api.post('/api/campfiles/plan',
    Object.assign({}, body, {name})))); }
  finally{ c.busy = false; }
  const failedPlan = plans.find(plan => plan.error && plan.error !== 'nothing to change');
  if(failedPlan){ toast('✗ ' + failedPlan.error, 7000); return false; }
  const ready = plans.filter(plan => !plan.error);
  if(!ready.length){ toast(tt('common.no_visible_change')); return false; }
  const p = ready[0].plan || {};
  if(!confirm(tt(confirmKey,{changes:(p.changes || []).join('\n') || tt('common.no_visible_change'),
      warnings:(p.warnings || []).length ? (p.warnings || []).slice(0, 3).join('\n') + '\n\n' : '',
      file}))) return false;
  c.busy = true;
  let results;
  try{ results = [];
    for(let i = 0; i < regions.length; i++) if(!plans[i].error)
      results.push(await api.post('/api/campfiles/apply',
        Object.assign({}, body, {name:regions[i]})));
  }
  finally{ c.busy = false; }
  const failedApply = results.find(res => res.error);
  if(failedApply){ toast('✗ ' + failedApply.error, 7000); return false; }
  return true;
}

function cmapFindingsHtml2(){
  const d = state.cmap.det;
  return (d.findings || []).map(f =>
    `<div class="cmfind2 ${f.fatal ? 'w-bad' : 'w-warn'}">${tt('campmap.line',{line:f.line,message:esc(f.message)})}</div>`).join('');
}

/* The resource line, and what the tool makes of it.

   One box, comma separated, because that is what the line is - and beneath it
   the split into the two kinds, which is the thing no reference tool shows.
   A name in neither list is not silently dropped: it is shown as unknown,
   which is 16f's rule brought forward to where somebody can fix it. */
function cmapResourceHtml(){
  const d = state.cmap.det, w = d.w, v = d.vocab;
  const hidden = new Set(v.hidden_resources.map(x => x.toLowerCase()));
  const trade = new Set(v.trade_resources.map(x => x.toLowerCase()));
  const chip = (r) => {
    const k = r.toLowerCase();
    const cls = hidden.has(k) ? 'h' : trade.has(k) ? 't' : 'u';
    const why = cls === 'h' ? tt('campmap.hidden_resource_the_edb_declares_it')
      : cls === 't' ? tt('campmap.trade_resource_descr_sm_resources_txt')
      : tt('campmap.neither_a_hidden_resource_nor_a');
    return `<span class="cmchip ${cls}" title="${esc(why)}">${esc(r)}</span>`;
  };
  const all = v.hidden_resources.concat(v.trade_resources);
  return `<div class="cmfield"><label>${tt('common.resources')}</label>
    <input list="cml-res" value="${esc(w.resources.join(', '))}"
      oninput="cmapSetResources(this.value)">
    <datalist id="cml-res">${all.map(x =>
      `<option value="${esc(x)}">`).join('')}</datalist>
    <div class="cmchips">${w.resources.map(chip).join('') ||
      `<span class="count">${tt('common.none')}</span>`}</div>
    <div class="count">${tt('campmap.hidden_resources_on_the_edbs_own',{hidden_resources_n:v.hidden_resources.length,trade_resources_n:v.trade_resources.length})}</div></div>`;
}

//: Every religion the mod declares, plus any this region names that it does
//: not - because a percentage pointing at a religion nobody declared is read
//: and ignored by the engine, and dropping the box would hide it.
function cmapReligionNames(){
  const d = state.cmap.det;
  const out = (d.vocab.religions || []).slice();
  for(const n of Object.keys(d.w.religions))
    if(!out.some(x => x.toLowerCase() === n.toLowerCase())) out.push(n);
  return out;
}
function cmapReligionTotal(){
  return Object.values(state.cmap.det.w.religions)
    .reduce((a, b) => a + (parseInt(b, 10) || 0), 0);
}
function cmapReligionRows(){
  const d = state.cmap.det, known = new Set((d.vocab.religions || [])
    .map(x => x.toLowerCase()));
  return cmapReligionNames().map(n => {
    const has = n in d.w.religions;
    return `<div class="cmrel${known.has(n.toLowerCase()) ? '' : ' odd'}">
      <span>${esc(n)}${known.has(n.toLowerCase()) ? ''
        : tt('campmap.religion_undeclared')}</span>
      <input type="number" min="0" max="100" value="${has ? d.w.religions[n] : ''}"
        placeholder="${has ? '' : '-'}"
        oninput="cmapSetReligion('${esc(n)}', this.value)"></div>`;
  }).join('');
}

//: What the pixels say. Read-only in this panel on purpose: moving a border or
//: a settlement means painting map_regions.tga, which is what the brush above
//: is for - a number typed into a box here could not move a pixel.
function cmapPixelHtml(){
  const d = state.cmap.det, px = d.pixels;
  if(d.pixels_problem) return `<div class="k">${tt('campmap.on_the_map')}</div>
    <div class="w-bad">${esc(d.pixels_problem)}</div>`;
  if(!px) return '';
  if(!px.count) return `<div class="k">${tt('campmap.on_the_map')}</div>
    <div class="w-bad">${tt('campmap.this_region_is_declared_in_descr')}</div>`;
  const g = p => p ? `${p[0]}, ${p[1]}` : '-';
  return `<div class="k">${tt('campmap.on_the_map_counted_off_the')}</div>
    <div class="cmkv">
      ${tt('campmap.region_id_tiles_settlement_at_game',{x:px.region_id >= 0 ? px.region_id : '-',count:px.count.toLocaleString(),x2:px.sea
        ? ` <span class="count">${tt('campmap.of_them_sea',{sea:px.sea.toLocaleString()})}</span>` : '',x3:g(px.settlement_game),x4:g(px.settlement),x5:px.port_game ? tt('campmap.game_image',{x:g(px.port_game),x2:g(px.port)}) : tt('common.none'),x6:px.dock_game ? tt('campmap.dock_at_game_image',{x:g(px.dock_game),x2:g(px.dock)}) : '',x7:px.bbox.join(', ')})}
    </div>
    ${typeof cmapMarkerIconsHtml === 'function' ? cmapMarkerIconsHtml() : ''}
    <div class="k">${tt('campmap.neighbours_sharing_an_edge_on_map',{neighbours_n:px.neighbours.length})}</div>
    <div class="cmnb">${px.neighbours.map(n => `<button class="cmchip n"
      onclick="cmapGoRegion(${n.key})"
      title="${esc(n.declared ? tt('campmap.region_number',{id:n.region_id}) : tt('campmap.declared_nowhere_in_descr_regions_txt'))}"
      ><i style="background:rgb(${n.rgb.join(',')})"></i>${
      esc(n.name || tt('campmap.undeclared'))}</button>`).join('')}</div>
    <div class="count">${tt('campmap.adjacency_on_the_region_layer_alone')}</div>`;
}

//: Click a neighbour: select it on the canvas exactly as a click on its own
//: pixels would, so the outline, the probe and the form all follow.
function cmapGoRegion(key){
  const c = state.cmap, r = c.byKey.get(key);
  if(!r || !r.anchor) return;
  cmapPick(r.anchor);
}

/* ---- the working copy ---- */
function cmapSet(slot, value){
  const d = state.cmap.det; if(!d || !d.w) return;
  d.w[slot] = value;
  d.touched.add(slot);
  cmapTouched(false);
}
function cmapSetResources(text){
  const d = state.cmap.det; if(!d || !d.w) return;
  d.w.resources = text.split(',').map(v => v.trim()).filter(Boolean);
  d.touched.add('resources');
  // the chips under the box are the point of it, so this one does repaint -
  // and it repaints the FORM, not the pane, because the caret is in the box
  cmapTouched(true);
}
function cmapSetReligion(name, value){
  const d = state.cmap.det; if(!d || !d.w) return;
  const v = value.trim();
  if(v === '') delete d.w.religions[name];
  else d.w.religions[name] = parseInt(v, 10) || 0;
  d.touched.add('religions');
  cmapTouched(true);
}
function cmapTouched(repaint){
  const d = state.cmap.det;
  if(repaint) cmapRegionPaint();
  else{
    // the running total is the one thing that has to move on every keystroke,
    // because it is the rule a save is refused by
    const el = document.querySelector('.cmrels');
    const k = el && el.previousElementSibling
      ? el.previousElementSibling.querySelector('span') : null;
    if(k){
      const t = cmapReligionTotal();
      k.className = t === 100 ? 'count' : 'w-bad';
      k.textContent = `total ${t}` + (t === 100 ? ''
        : tt('campmap.the_game_crashes_on_load_unless_2',{x:t > 100 ? '+' : '',x2:t - 100}));
    }
  }
  if(d && d.cv) cvFromGui(d.cv);
}

/* ---- the code view ---- */
async function cmapCvToggle(){
  const c = state.cmap, d = c.det;
  if(!d || !d.w) return;
  if(d.cv){ cvDrop(d.cv); d.cv = null; state.settings.code_view = false;
    api.post('/api/settings', {code_view:false}); cmapPickPaint(); return; }
  state.settings.code_view = true; api.post('/api/settings', {code_view:true});
  d.cv = cvCreate({kind:'regions', mod:c.mod, id:d.name, where:'data/' + d.file,
    edits:() => cmapEdits(),
    adopt:cv => { const s = state.cmap.det;
      if(!cv.detail) return;
      s.w = {legion:cv.detail.legion, faction:cv.detail.faction,
             rebels:cv.detail.rebels, resources:cv.detail.resources.slice(),
             triumph:cv.detail.triumph, farming:cv.detail.farming,
             religions:Object.assign({}, cv.detail.religions)};
      // `base`, never `text`: with comment hiding on, `text` is the view with
      // the comment-only lines cut out, and saving that would delete every one
      s.raw = cv.edited ? cv.base : ''; },
    refreshGui:() => cmapRegionPaint()});
  cmapPickPaint();
  await cvLoad(d.cv);
  if(state.cmap !== c || state.cmap.det !== d || !d.cv) return;
  cmapPickPaint();
}

/* ---- writing ----
   `edits` is exactly what campmap.render_block takes, so the pane and the save
   cannot produce different bytes. */
function cmapEdits(){
  const d = state.cmap.det, w = d.w;
  if(d.multi && d.multi.names.length > 1){
    const edits = {};
    for(const slot of d.touched){
      if(slot === 'religions') edits.religions = Object.assign({}, w.religions);
      else if(slot === 'resources') edits.resources = w.resources.map(r => r.trim()).filter(Boolean);
      else edits[slot] = (w[slot] || '').trim();
    }
    return edits;
  }
  return {legion:(w.legion || '').trim(), faction:(w.faction || '').trim(),
          rebels:(w.rebels || '').trim(),
          resources:w.resources.map(r => r.trim()).filter(Boolean),
          triumph:w.triumph, farming:w.farming,
          religions:Object.assign({}, w.religions)};
}

async function cmapSave(){
  const c = state.cmap, d = c.det;
  if(!d || !d.w || c.busy) return;
  const total = cmapReligionTotal();
  const regions = d.multi && d.multi.names.length > 1 ? d.multi.names : [d.name];
  if(regions.length === 1 && total !== 100 && d.has.religions){
    toast(tt(total > 100 ? 'campmap.religion_total_take_off' : 'campmap.religion_total_add_on',{total,amount:Math.abs(total - 100)}), 7000);
    return;
  }
  /* The campaign decides WHICH `descr_regions.txt` this edits. A campaign that
     ships its own copy is drawn and judged on that copy, and until 35 this body
     carried no campaign at all, so every save went to the base file - on
     Reforged's Fellowship, a file that campaign does not read. */
  const body = {mod:c.mod, campaign:c.campaign || '', region:d.name,
                edits:cmapEdits()};
  if(d.raw && regions.length === 1) body.raw_block = d.raw;
  c.busy = true;
  let plans;
  try{ plans = await Promise.all(regions.map(region => api.post('/api/map/plan',
    Object.assign({}, body, {region})))); }
  finally{ c.busy = false; }
  const failedPlan = plans.find(plan => plan.error && plan.error !== 'nothing to change');
  if(failedPlan){ toast('✗ ' + failedPlan.error, 7000); return; }
  const ready = plans.filter(plan => !plan.error);
  if(!ready.length){ toast(tt('common.no_visible_change')); return; }
  const p = ready[0].plan || {};
  const lines = (p.changes || []).slice(0, 14);
  const warn = (p.warnings || []).slice(0, 4).map(x => '⚠ ' + x);
  if(!confirm(tt('campmap.write_save_confirm',{name:regions.length === 1 ? d.name : `${regions.length} regions`,changes:lines.join('\n') || tt('common.no_visible_change'),
      more:(p.changes || []).length > 14 ? tt('campmap.and_more_2',{changes:p.changes.length - 14}) : '',
      warnings:warn.length ? '\n\n' + warn.join('\n') : ''}))) return;
  c.busy = true;
  let results;
  try{ results = [];
    for(let i = 0; i < regions.length; i++) if(!plans[i].error)
      results.push(await api.post('/api/map/apply', Object.assign({}, body, {region: regions[i]})));
  }
  finally{ c.busy = false; }
  const failedApply = results.find(res => res.error);
  if(failedApply){ toast('✗ ' + failedApply.error, 7000); return; }
  toast(tt('campmap.saved_map_rwm_deleted_log_can'));
  // The region record is the only data this save changes.  Re-reading the
  // complete map recreated the workspace and could race its restored pick
  // against the region layer, clearing the settlement selected beside it.
  await cmapOpenRegion(d.name, true);
}

/* ---------- keys ---------- */

//: Bound once and left bound: the handler asks whether this screen is on top
//: before it does anything, which is cheaper than wiring and unwiring it.
/* Which number key this is, whatever it prints.

   20a, T11. `e.key` for a digit is what the layout produces, and the top row
   produces a digit only unshifted and only on some layouts: shift it on a US
   keyboard and `1` is `!`, and on AZERTY the same key is `&` before it is
   anything. `e.code` is the physical key, which is what "the number keys" means
   when somebody is looking at their keyboard rather than at their layout. The
   `e.key` arm is the fallback for anything that does not report one. */
function cmapDigit(e){
  const m = /^Digit([0-9])$/.exec(e.code || '');
  if(m) return m[1];
  return /^[0-9]$/.test(e.key) ? e.key : '';
}

/* The layer a number key ticks, or null. The manifest carries the digit with
   each layer (`campmap.HOTKEYS`), so this is a lookup rather than a second
   opinion about which key is which. */
function cmapLayerForKey(digit){
  const c = state.cmap;
  for(const l of c.man.layers) if(l.hotkey === digit) return l.code;
  return null;
}

/* The keyboard, and the one thing 20a had to take away to give T11 what it
   asks for.

   Ten layers and ten number keys leaves no digit for the two zoom commands 16c
   put on `0` and `1`, so those moved to Shift and the toolbar's own tooltips
   say so. Shift rather than a letter because the digit is the mnemonic - fit is
   still zero - and because Ctrl+1 and Ctrl+0 are the browser's own and a page
   cannot have them.

   The point of the whole item is what it does NOT disturb: a layer is ticked
   without the pointer moving, so the tile under it and the tooltip naming that
   tile on all ten layers stay exactly where they were. `cmapMode`'s repanel
   rebuilds the side panel and nothing else; the canvas, the hover and the
   readout are untouched. */
/* ---- 33, T10: the tile on the clipboard, in the form the file wants ----

   The detail is already under the pointer and has been since 17e; what was
   missing was any way to get it out of the screen and into a text editor. This
   puts it on the clipboard as `x 109, y 147`, which is measured off vanilla's
   own `descr_strat.txt` rather than chosen: every one of its `character` lines
   ends `..., x 109, y 147`, and that is the form the engine reads.

   **Game coordinates, not image ones.** The two differ by `y` counting from the
   bottom, and the whole file counts from the bottom - a copy that handed over
   the image `y` would be a copy that puts a general on the wrong side of the
   map. The readout and the tooltip have shown both since 16c; this copies the
   one that can be pasted.

   **The tile under the cursor, or the middle of the view.** "Copy the view, or
   what is under the cursor" is one key: with the pointer on the map it is the
   tile under it, and with the pointer anywhere else it is the tile at the
   centre of what is on screen, which is the view. A picked tile wins over
   neither - it is the pointer that is being pointed with.

   The write-up says "the shift-X detail is the model" and there is no shift-X
   anywhere in this tool or in its history. Taken as `c` for copy, beside `t`
   for the tooltip and `f` for find, which is the pattern this screen's letters
   already follow. */
function cmapCopyText(){
  const c = state.cmap;
  if(!c) return '';
  let tile = c.hover || c.pick;
  if(!tile){
    // the middle of what is on screen, in tiles - the same two lines as
    // `cmapTileAt`, which is the only arithmetic this file allows itself
    const [w, h] = cmapCanvasSize();
    const v = c.view;
    tile = [Math.floor((w / 2 - v.ox) / v.zoom),
            Math.floor((h / 2 - v.oy) / v.zoom)];
  }
  const [tx, ty] = tile;
  if(tx < 0 || ty < 0 || tx >= c.man.width || ty >= c.man.height) return '';
  return `x ${tx}, y ${c.man.height - 1 - ty}`;
}

async function cmapCopyTile(){
  const text = cmapCopyText();
  if(!text){ toast(tt('campmap.nothing_to_copy_that_is_off')); return; }
  try{
    await navigator.clipboard.writeText(text);
    toast(tt('campmap.copied',{text}));
    activity(tt('campmap.map_copy'), text);
  }catch(e){
    // the same fallback sprites.js takes, and the same reason: a browser that
    // refuses the clipboard is not a browser that has to lose the answer
    toast(tt('campmap.could_not_reach_the_clipboard_the',{text}), 7000);
  }
}

function cmapKeys(){
  if(state.cmapKeys) return;
  state.cmapKeys = true;
  document.addEventListener('keydown', e => {
    if(state.mode !== 'campmap' || !state.cmap) return;
    if(overlay.classList.contains('open')) return;
    const t = e.target.tagName;
    if(t === 'INPUT' || t === 'TEXTAREA' || t === 'SELECT') return;
    const digit = (e.ctrlKey || e.metaKey || e.altKey) ? '' : cmapDigit(e);
    if(digit && e.shiftKey){
      if(digit === '0') cmapFit();
      else if(digit === '1') cmapZoomTo(1);
      else return;
    }
    else if(digit){
      const code = cmapLayerForKey(digit);
      if(!code) return;
      cmapToggleLayer(code);
    }
    else if(e.key === '+' || e.key === '='){ cmapZoomBy(1.4); }
    else if(e.key === '-' || e.key === '_'){ cmapZoomBy(1 / 1.4); }
    else if(e.key === 't' || e.key === 'T'){ cmapTipToggle(); }
    // 33, T10 - `c` for copy. The tile under the pointer as `x 109, y 147`,
    // which is the form every `character` line of descr_strat.txt is written in
    else if(e.key === 'c' || e.key === 'C'){ cmapCopyTile(); }
    // 20c, T4 - `l` for labels, the letter beside the other two view switches
    else if(e.key === 'l' || e.key === 'L'){ clnToggle(); }
    // 20c, M8 - a pin waiting for a tile is the first thing Esc stops, before
    // it clears a selection somebody may still want
    else if(e.key === 'Escape' && state.cpin){ cpinCancel(); }
    // 20b, T8. A letter and not a digit, because the ten digits are the ten
    // layers; `f` for find, beside `t` for the tooltip, and the handler above
    // has already returned if the cursor is in a box - including this one.
    else if(e.key === 'f' || e.key === 'F'){
      const k = state.cfd;
      if(!k) return;
      if(!k.open) cfdToggle(); else cfdFocus();
    }
    // 50 - `s` for the stack, beside `t`, `l` and `f`. The ten digits tick a
    // layer; this is the panel that says what they tick.
    else if(e.key === 's' || e.key === 'S'){ cmapLayPop(); }
    // M18 - `d` for the third dimension, beside the other view switches. A
    // letter for the same reason they are: the ten digits are the ten layers.
    else if(e.key === 'd' || e.key === 'D'){ cm3Toggle(); }
    // 89c - `w` for a watchtower's line of sight. A letter, like the other
    // view switches: the ten digits are the ten image layers
    else if((e.key === 'w' || e.key === 'W') && typeof cmkSightToggle === 'function'){ cmkSightToggle(); }
    else if(e.key === 'Escape' && (state.cmap.sel || state.cmap.pick)){
      const c = state.cmap;
      c.sel = null; c.pick = null; c.probe = null; c.det = null;
      if(c.multi) c.multi.clear();
      c.objectSel = null; c.objectRequest = (c.objectRequest || 0) + 1;
      cpaintWorkspacePaint();
      state.cset = null; state.cx = null;
      cmapOutline(null); cmapPaint(); cmapPickPaint(); csPaint(); cxPaint();
    }
    // 50: last, so Escape stops a pin and clears a selection before it closes
    // a panel somebody is reading
    else if(e.key === 'Escape' && state.cmap.layPop){ cmapLayPop(false); }
    else return;
    e.preventDefault();
  });
}
