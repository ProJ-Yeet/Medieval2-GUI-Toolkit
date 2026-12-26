/* Phase 149i: the kitbasher in the keyframe editor (web/js/akswap.js) under node, the
   page, the drawing and the server stood in for.

   Another slot taken in hand, an empty one too; another skeleton's action beside it and
   where the blow lands; the swaps kept as a list, taken back, written as one job; the
   new animation taken into the keyframes; the second man and mount beside the first. */
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const js = f => fs.readFileSync(path.join(__dirname, '..', 'web', 'js', f), 'utf8');
const store = new Map(), posts = [], asked = [], els = {}, copy = x => JSON.parse(JSON.stringify(x));
const el = id => els[id] = els[id] || {id, innerHTML: '', scrollTop: 0, clientHeight: 100, style: {}, classList: {toggle(){}, contains: () => false}, querySelector: () => null};
const PAGE = ['akTime', 'akHead_a', 'akHead_b', 'akClock_a', 'akClock_b', 'akSlotList', 'akNeeds', 'akAll', 'akKitBox', 'akSide', 'akSource', 'akLayer'];

const frames = (n, turn) => ({times: Array.from({length: n}, (_, i) => i / 20), weapons: [], notes: ['held'], bones: [['Scene Root', -1, [0,0,0]], ['bone_pelvis', 0, [0,0,0]], ['bone_torso', 1, [0,.3,0]], ['bone_Rhand', 2, [.3,.2,0]], ['bone_weapon01', 3, [0,0,.1]]].map(([name, parent, pivot], i) => ({name, parent, pivot,
  rot: Array.from({length: n}, (_, f) => i === 2 ? [Math.sin(turn * f / n), 0, 0, Math.cos(turn * f / n)] : [0,0,0,1]), pos: i === 1 ? Array.from({length: n}, () => [0, .9, 0]) : []}))});
const act = (slot, action, n, hit, more) => ({slot, action, path: `${action}.cas`, frames: n, impact_frame: hit, playable: true, events: [], family: 'x', ...more});
const NEEDS = {required: {1: 'walks', 686: 'appears'}, missing: [{slot: 12, action: 'jump', family: 'x', level: 'crash', why: 'jumps'}]};
const mine = {packed: true, needs: {required: {}, missing: []}, actions: [act(0, 'stand_a_idle', 5, 2), act(1, 'walk', 21, 10), act(5, 'attack', 21, 8), act(7, 'gone', 0, 0, {playable: false}), act(686, 'default', 3, 1)]};
const other = [act(1, 'walk', 31, 15), act(5, 'attack', 41, 30), act(9, 'cheer', 11, 5)];
const list = () => ({packs: 'own', families: [{id: 'x', label: 'All'}], sets: [{mount: 'none', primary: 'S'}], skeletons: {s: copy(mine), s_kit: copy(mine)}});
const c = {console, performance: {now: () => 0}, document: {getElementById: id => PAGE.includes(id) ? el(id) : null, activeElement: null}, tt: (x, p) => x + (p ? JSON.stringify(p) : ''), ttA: x => x, ttN: (x, n) => x + n, esc: String, errText: String, enc: encodeURIComponent,
  activity(){}, toast(){}, confirm: t => { asked.push(t); return true; }, state: {mods: [{name: 'M'}, {name: 'N'}, {name: 'Rome', game: 'rome'}]}, window: {}, structuredClone, AT_HOST: 'atV3', atState: () => ({list: {skeletons: [{name: 'S', entries: 12}]}}), atWant: () => '',
  v3AnimMod: () => 'M', v3IsFolder: () => false, romeMod: n => n === 'Rome', v3ExtraUpload(){}, keptGet: k => store.has(k) ? store.get(k) : null, keptSet: (k, v) => v === null ? store.delete(k) : store.set(k, v),
  api: {get: async url => /slot_names/.test(url) ? {slots: [1, 5, 7, 9, 12, 686].map(s => ({slot: s, label: {1: 'walk', 5: 'attack', 7: 'gone', 9: 'cheer', 12: 'jump', 686: 'default'}[s], family: 'x'})), presets: [{id: 'relentless', slots: [5]}]}
      : /kit_names/.test(url) ? {names: ['S_old']} : /skeleton_bones/.test(url) ? {bones: ['bone_pelvis']} : /skeleton_names/.test(url) ? {names: ['S', 'T']}
      : /armory\/skeleton/.test(url) ? {skeletons: {t: {actions: copy(other)}, s: copy(mine)}} : /model\/anims/.test(url) ? list() : /model\/anim\?/.test(url) ? frames(/default/.test(url) ? 3 : 21, .4) : {},
    post: async (url, body) => { posts.push({url, body: copy(body)}); return /kit_preview/.test(url) ? frames(body.change.source_slot === 5 ? 41 : 31, 1) : /kit_plan/.test(url) ? {plan: {ok: true, rows: [{action: 'walk', notes: ['carried']}], notes: [], appends: 1, bytes: 1}} : /kit_apply/.test(url) ? {name: body.name, summary: 's'} : {plan: {ok: true, notes: []}}; }}};
vm.createContext(c);
for(const f of ['cgrig.js', 'v3anim.js', 'akcore.js', 'akedit.js', 'akswap.js']) vm.runInContext(js(f), c);
const run = s => vm.runInContext(s, c), settle = async () => { for(let i = 0; i < 60; i++) await null; };
let n = 0;
const check = (label, ok) => { assert.ok(ok, label); n++; console.log('  [OK ] ' + label); };
async function open(tab){
  c.L = list(); c.D = frames(21, .4);
  run(`v3 = {host: 'akV3', mod: 'M', entry: 'E', centre: [0, 1, 0], dist: 3, geo: null, anim: {data: D, skel: 'S', set: 0, key: '1', list: L, weapons: true, speed: 1, t: 0}};
    AK = Object.assign({mod: 'M', entry: 'E', home: {skel: 'S', key: '1'}, side: 'rider', sides: {}, more: {}, f: 0, mode: 'ik', tab: '${tab}', kits: {}, kit: null, find: '', asked: 0, keep: true, msg: '', scope: 'whole'}, akFresh('S', L.skeletons.s, L.skeletons.s.actions[1], true));
    akBegin(D); akBaked();`);
  if(tab === 'swap') await run('akSwapSlot()');
  await settle();
}

(async () => {
  console.log('\n1) the slots');
  await open('keys');
  run('akPaint()');
  check('every action of the skeleton is listed, the one in hand marked, one not in the pack off', /akslot on"[^>]*title="walk\nwalk.cas"/.test(els.akSlotList.innerHTML) && (els.akSlotList.innerHTML.match(/class="akslot/g) || []).length === 5 && /disabled title="gone\ngone.cas"/.test(els.akSlotList.innerHTML));
  run("AK.find = 'att'; akSlotsPaint()"); check('found by a part of its name', (els.akSlotList.innerHTML.match(/class="akslot/g) || []).length === 1); run("AK.find = ''");
  run("akChange(c => akSetKey(c, 5, AK.pose.map((b, i) => i === 2 ? {q: [1,0,0,0], p: b.p} : b), ['body']))");
  await run("akGo('5')"); await settle();
  check('another one taken in hand: its own action and no keys', run('AK.row.action') === 'attack' && run('AK.key') === '5' && run('AK.undo.length') === 0 && run('v3.anim.key') === '5' && run('AK.home.key') === '5');
  check('the one left keeps a mark for its keys', /walk<\/span><b title="ak.slot_keys"/.test(els.akSlotList.innerHTML));
  const got = c.api.get; c.api.get = async () => { throw 'refused'; }; await run("akGo('1')"); await settle(); c.api.get = got;
  check('one that cannot be read says so', run('AK.clip') === null && /refused/.test(run('AK.msg')));
  await run("akGo('1')"); await settle(); check('and is read again on the next click', run('AK.clip') !== null);
  check('and has them again when it is gone back to', run('AK.clip.keys.body.length') > 0 && run('AK.msg') === 'ak.draft_back');
  store.clear();
  c.NEEDS = NEEDS; run("AK.sk.needs = NEEDS; akShowSlots('has')"); await settle();
  check('one that is missing and crashes the game is listed first in its family, in red, and counted', /⚠ 5 \/ 7/.test(els.akSlotList.innerHTML) && els.akSlotList.innerHTML.indexOf('jump') < els.akSlotList.innerHTML.indexOf('walk<') && /akslot lack crash/.test(els.akSlotList.innerHTML) && /jumps/.test(els.akSlotList.innerHTML) && /ak.needs_crash1/.test(els.akNeeds.innerHTML) && !/cheer/.test(els.akSlotList.innerHTML));
  check('one that has to stay is marked', /walk<\/span><b class="must"/.test(els.akSlotList.innerHTML));
  run("akShowSlots('missing')"); check('only what is missing, if asked for', (els.akSlotList.innerHTML.match(/class="akslot/g) || []).length === 1);
  run("akShowSlots('all')"); check('the empty ones too', /cheer/.test(els.akSlotList.innerHTML));
  run("akFold('x')"); check('a family folds away', !/class="akslot/.test(els.akSlotList.innerHTML)); run("akFold('x')");
  await run("akGo('', 9)"); await settle();
  check('an empty one opens on the man standing, to be saved into it', run('[AK.empty, AK.into, AK.row.slot, akHere()].join()') === '9,9,0,cheer' && run('akDraftKey()') === 'ak|M|S|e9');

  console.log('\n2) beside it');
  await open('swap');
  check('this mod first, the others after it, Rome not', /value="M" selected/.test(els.akSide.innerHTML) && /value="N"/.test(els.akSide.innerHTML) && !/value="Rome"/.test(els.akSide.innerHTML));
  check('the skeletons to pick from', /data-n="T"/.test(els.akSource.innerHTML) && run('AK.beside') === null);
  posts.length = 0; await run("akSwapSkel('T')"); await settle();
  check("a skeleton picked plays its action of the same slot, as this one's slot would", posts.length === 1 && posts[0].body.base === 'S' && posts[0].body.change.slot === 1 && posts[0].body.change.skeleton === 'T' && posts[0].body.change.source_slot === 1 && run('AK.beside.row.action') === 'walk' && run('v3.anim.playing'));
  check('two that do not strike: the impact is left alone', run('AK.kit.add.impact') === '');
  await run("akGo('5')"); await settle();
  check('the next slot brings its own, the blow where the new one lands it', run('AK.beside.row.action') === 'attack' && run('AK.kit.add.impact') === 30 && /impact at|timing_impact/.test(els.akSide.innerHTML));
  run('akSwapPick(9)'); await settle(); check('any other of its actions can go there', posts[posts.length - 1].body.change.source_slot === 9 && run('AK.beside.row.action') === 'cheer');
  const late = c.api.post; let free; c.api.post = (u, b) => new Promise(r => { free = () => late(u, b).then(r); });
  run('akSwapPick(5)'); await settle(); const first = free; c.api.post = late; run('akSwapPick(1)'); await settle(); first(); await settle();
  check('an answer that comes late is not put over a newer pick', run('AK.beside.row.action') === 'walk');

  console.log('\n3) the list, and writing it');
  await run('akSwapPick(5)'); await settle(); run('akSwapPut()'); await run("akGo('1')"); await settle(); run('akSwapPut()');
  check('two swaps in the list, both marked in the slots', run('AK.kit.changes.map(c => c.slot).join()') === '5,1' && (els.akSlotList.innerHTML.match(/⇄/g) || []).length === 2 && /ak.swaps2/.test(els.akKitBox.innerHTML) && /ak.into_own_note12/.test(els.akKitBox.innerHTML));
  run("AK.kit.changes[0].impact_frame = 4"); await run("akGo('5')"); await settle();
  check('gone back to one: what was picked for it, the impact as well', run('AK.beside.row.action') === 'attack' && run('AK.kit.add.impact') === 4);
  run('akSwapPut(true)'); check('emptied instead', run('AK.kit.changes.find(c => c.slot === 5).clear') === true && run('AK.kit.changes.length') === 2);
  run('akSwapDrop(1)'); await settle(); check('and that taken back', run('AK.kit.changes.map(c => c.slot).join()') === '1');
  store.set('ak|M|S|1', 'x'); posts.length = 0; asked.length = 0; await run('akSwapWrite()'); await settle();
  const w = posts.find(p => /kit_apply/.test(p.url)).body;
  check('written into the skeleton itself, planned first and what is carried said', posts[0].url.endsWith('kit_plan') && w.extend && w.name === 'S' && w.entry === '' && w.changes.length === 1 && asked.length === 1 && /walk: carried/.test(asked[0]));
  check('the list is empty again, the keys of a slot swapped are not put on the new one', run('AK.kit.changes.length') === 0 && !store.has('ak|M|S|1') && run('AK.wrote') && /ak.swap_written/.test(els.akKitBox.innerHTML) && run('AK.kit.add.skel') === 'T');
  await run('akSwapPick(5)'); run('akSwapPut()'); run("akSwapInto('new')"); posts.length = 0; await run('akSwapWrite()'); await settle();
  const k = posts.find(p => /kit_apply/.test(p.url)).body;
  check('into a new skeleton: the model shown plays it from then on, and it is the one in hand', !k.extend && k.name === 'S_kit' && k.entry === 'E' && k.entry_skeleton === 'S' && run('AK.skel') === 'S_kit' && run('AK.home.skel') === 'S_kit' && run('AK.clip') !== null);

  console.log('\n4) changed with keyframes first');
  await open('swap'); await run("akSwapSkel('T')"); await settle(); await run("akGo('5')"); await settle();
  const turned = run('AK.beside.data.bones[2].rot[20]');
  run('akBesideTake()');
  check('the new motion under the keys, its length and its blow', run('AK.tab') === 'keys' && run('AK.beside') === null && run('AK.clip.n') === 41 && run('AK.clip.hit') === 30 && run('akMine()') && run('akPoseAt(AK.clip, 20)')[2].q.every((v, i) => Math.abs(v - turned[i]) < 1e-6));
  check('one step of Undo', (run('akUndo(false)'), run('AK.clip.n') === 21 && run('AK.clip.src === AK.srcs[0]'))); run('akUndo(true)');
  check('saved as keys are, into the slot', run('akEdits().baked.frames') === 41 && run('akEdits().baked.impact') === 30);

  await open('swap'); await run("akSwapSkel('T')"); await settle();
  c.api.post = async (u, b) => { posts.push({url: u, body: copy(b)}); return {...frames(31, 1), pairs: [['bone_pelvis', 'Hips'], ['bone_jaw', '']]}; };
  run('akSwapPick(1)'); await settle();
  check('bones by other names: which turns which, and what rests', /ak.bones_paired{"n":1}/.test(els.akSide.innerHTML) && /ak.bones_rest{"n":1}/.test(els.akSide.innerHTML) && /akpair other"><span>bone_pelvis/.test(els.akSide.innerHTML));
  run("akSwapBone('bone_pelvis', 'Spine')"); await settle(); check('another picked for one goes with the change', JSON.stringify(posts[posts.length - 1].body.change.bone_map) === '{"Spine":"bone_pelvis"}');
  run("akSwapBone('bone_pelvis', '')"); await settle(); check('or none', JSON.stringify(posts[posts.length - 1].body.change.still) === '["bone_pelvis"]' && JSON.stringify(posts[posts.length - 1].body.change.bone_map) === '{}');
  run('akSwapAll()'); check('all that are listed at once, each to its own name, the blow where it lands, the bones as picked', run('AK.kit.changes.map(c => c.slot).join()') === '1,5,9' && run('AK.kit.changes[1].impact_frame') === 30 && run('AK.kit.changes[2].still.join()') === 'bone_pelvis' && /ak.swap_all3/.test(els.akAll.textContent));
  c.api.post = late;

  console.log('\n5) the second man, and his mount');
  await open('swap'); await run("akSwapSkel('T')"); await settle();
  c.G = {bones: ['bone_torso'], vertices: 1, joints: [0, 0], weights: [1, 0], positions: new Float32Array([0, 1.5, 0]), normals: null, min: [-.5, 0, -.2], max: [.5, 1.8, .2]};
  run('v3.geo = G; v3.anim.t = 0; AK.view = {view: [0,0,1,0, 0,1,0,0, -1,0,0,0, 0,0,0,1]}; akBesideStep(G, null)');
  const x = run('AK.beside.xs[0]');
  check('he stands to the right as the view is, clear of the first, and the view is between them', x.shared && Math.abs(x.world[0]) < 1e-9 && x.world[2] < -1 && Math.abs(run('v3.centre[2]') - x.world[2] / 2) < 1e-9 && run('v3.dist') > 3);
  run("v3.dist = 9; akTab('keys')"); check('and as it was once he is gone', Math.abs(run('v3.centre[2]')) < 1e-9 && run('v3.dist') === 3 && run('akBesideXs().length') === 0);
  await run("akTab('swap')"); await settle();
  run(`v3.anim.mount = {on: true, hub: 1, data: D, bind: v3aBind(D), map: v3aBoneMap(G.bones, D).map, travel: null, x: {geo: G, pos: new Float32Array(3), nrm: null, groups: [0], uScale: .5}}; v3.anim.bind = v3aBind(D); v3.anim.map = v3aBoneMap(G.bones, D).map;
    R = {at: {p: [0, 1, 0], m: [1,0,0,0,1,0,0,0,1]}, off: [0, .2, 0], lift: [0, 0, 0]}; akBesideStep(G, R)`);
  check('a rider beside has a mount of his own under him', run('AK.beside.xs.length') === 2 && !run('AK.beside.xs[1].shared') && Math.abs(run('AK.beside.xs[1].pos')[1] - 2.4) < 1e-5 && Math.abs(run('AK.beside.xs[0].pos')[1] - 3.5) < 1e-5 && run('v3AnimExtras().includes(AK.beside.xs[1])'));

  console.log('\n6) two timelines, together and apart');
  store.clear(); await open('swap'); await run("akSwapSkel('T')"); await settle(); await run("akGo('5')"); await settle();
  check('one under each of the two, both playing, bound together', (els.akTime.innerHTML.match(/class="akrow ruler"/g) || []).length === 2 && (els.akTime.innerHTML.match(/v3anim.pause/g) || []).length === 2 && /ak.link_both/.test(els.akTime.innerHTML) && /T · attack/.test(els.akTime.innerHTML));
  run('AK.both = 0; akClocks(1.5)');
  check('the shorter one waits at its end for the longer', Math.abs(run('v3.anim.t') - 1) < 1e-3 && Math.abs(run('AK.beside.t') - 1.5) < 1e-6);
  run('akClocks(.6)'); check('and both begin again at once', Math.abs(run('v3.anim.t') - .1) < 1e-6 && Math.abs(run('AK.beside.t') - .1) < 1e-6);
  run("akDuoPlay('b')"); check('stopped by either button, both stop', !run('v3.anim.playing') && !run('AK.beside.playing'));
  run('akSeek(6)'); check('his playhead moved takes the other along', Math.abs(run('AK.beside.t') - .3) < 1e-5 && run('akDuoFrame()') === 6);
  run('akDuoSeek(12)'); check("and the other's takes his", run('AK.f') === 12 && Math.abs(run('v3.anim.t') - .6) < 1e-5 && els.akHead_a.style.left === '60.000%' && els.akHead_b.style.left === '30.000%');
  run('akDuoLink()'); run("akDuoPlay('b')"); run('akClocks(.5)');
  check('apart, one plays and the other stays', !run('v3.anim.playing') && run('AK.f') === 12 && Math.abs(run('AK.beside.t') - 1.1) < 1e-5);
  run('akSeek(3)'); check('and each is moved by itself', run('AK.f') === 3 && Math.abs(run('AK.beside.t') - 1.1) < 1e-5);
  run('akDuoSeek(1, true)'); check('a frame on from where it is', run('akDuoFrame()') === 23 && run('AK.f') === 3 && !run('AK.beside.playing'));
  run("akDuoPlay('a')"); run('akDuoLink()'); check('bound again, they go on from his time', run('v3.anim.playing') && run('AK.beside.playing') && Math.abs(run('AK.beside.t') - run('v3.anim.t')) < 1e-5);

  console.log('\n7) where it cannot');
  run("v3.anim.list.packs = 'vanilla'"); run('akSidePaint()');
  check('a mod on the base game\'s packs is told so', run('akCanSwap()') === false && /ak.swap_no_packs/.test(els.akSide.innerHTML));
  console.log(`\n${n} checks passed`);
})().catch(e => { console.error(e); process.exit(1); });
