/* Phase 149b: the keyframe editor's screen (web/js/akedit.js) under node, the page
   and the drawing stood in for.

   Pulling each handle and turning each ring moves what it says and keeps what it
   should; letting go is a key of what moved; undo and redo; the draft left in the
   browser; the three ways to start; what is sent to be saved; a bone linked to
   another and let go, a weapon hidden and shown again. */
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const js = f => fs.readFileSync(path.join(__dirname, '..', 'web', 'js', f), 'utf8');
const store = new Map(), posts = [];
const c = {console, performance: {now: () => 0}, document: {getElementById: () => null}, tt: x => x, ttA: x => x, ttN: x => x, esc: String, errText: String, enc: encodeURIComponent,
  activity(){}, toast(){}, confirm: () => true, state: {}, window: {}, structuredClone,
  keptGet: k => store.has(k) ? store.get(k) : null, keptSet: (k, v) => v === null ? store.delete(k) : store.set(k, v),
  api: {get: async () => ({slots: []}), post: async (url, body) => { posts.push({url, body}); return url.endsWith('plan') ? {plan: {ok: true, new_path: 'x', notes: [], bytes: 1}} : {new_path: 'x', summary: 's'}; }}};
vm.createContext(c);
for(const f of ['cgrig.js', 'v3anim.js', 'akcore.js', 'akedit.js', 'akswap.js']) vm.runInContext(js(f), c);
const run = s => vm.runInContext(s, c);
let n = 0;
const check = (label, ok) => { assert.ok(ok, label); n++; console.log('  [OK ] ' + label); };
const dist = (a, b) => Math.hypot(a[0]-b[0], a[1]-b[1], a[2]-b[2]);

const MAN = [['Scene Root',-1,[0,0,0]],['bone_pelvis',0,[0,0,0]],['bone_RThigh',1,[.095,.001,0]],['bone_Rlowerleg',2,[.023,-.464,.014]],['bone_Rfoot',3,[.024,-.4,-.032]],
  ['bone_abs',1,[0,.212,0]],['bone_torso',5,[0,.212,0]],['bone_head',6,[0,.235,0]],['bone_Rclavical',6,[.013,.13,-.027]],['bone_Rupperarm',8,[.165,-.052,.003]],
  ['bone_Relbow',9,[.302,.011,-.014]],['bone_Rhand',10,[.284,-.003,.026]],['bone_Lclavical',6,[-.01,.13,-.027]],['bone_Lupperarm',12,[-.168,-.052,.003]],
  ['bone_Lelbow',13,[-.302,.011,-.014]],['bone_Lhand',14,[-.284,-.003,.027]],['bone_LThigh',1,[-.095,.001,0]],['bone_Llowerleg',16,[-.022,-.464,.023]],
  ['bone_Lfoot',17,[-.025,-.399,-.041]],['bone_weapon01',11,[0,0,.05]]];
const at = Object.fromEntries(MAN.map((b, i) => [b[0], i])), q = (ax, d) => run(`akTurnQ(${JSON.stringify(ax)}, ${d * Math.PI / 180})`);
c.data = {times: Array.from({length: 21}, (_, i) => i / 20), weapons: [{bones: ['bone_weapon01']}], bones: MAN.map(([name, parent, pivot], i) => ({name, parent, pivot,
  rot: Array.from({length: 21}, (_, f) => /Thigh/.test(name) ? q([1,0,0], -25) : /lowerleg/.test(name) ? q([1,0,0], 45) : name === 'bone_Rupperarm' ? q([0,0,1], -60 + f) : name === 'bone_Lupperarm' ? q([0,0,1], 60) : [0,0,0,1]),
  pos: name === 'bone_pelvis' ? Array.from({length: 21}, () => [0, .85, 0]) : i === at.bone_head ? [[0,0,0]] : []}))};

/* the mod's rows, one with a sound, one that hits; a model with a sword on its weapon bone, 0.4 m along it */
c.rows = [{slot: 3, action: 'attack', path: 'a.cas', frames: 21, impact_frame: 8, playable: true, events: [{type: 'SOUND', name: 'swing', start: 4, end: 6}]},
  {slot: 9, action: 'idle', path: 'b.cas', frames: 11, impact_frame: 5, playable: true, events: [{type: 'SOUND', name: 'cough', start: 2, end: 0}]}];
c.geo = null;
const armed = () => {
  const [x, y, z] = run('v3aBind(data)')[at.bone_weapon01];
  c.data.weapons = [{skeleton: 'Sword', slot: 686, bones: ['bone_weapon01']}];
  c.geo = {bones: ['bone_weapon01'], vertices: 2, joints: [0, 0, 0, 0], weights: [1, 0, 1, 0], positions: [x, y, z, x, y, z + .8]};
};
/* what akOpenEditor and akReady set up, without the page */
function open(){
  run(`v3 = {host: 'akV3', mod: 'M', anim: {data, skel: 'S', key: '3', list: {packs: 'own'}, carried: false, speed: 1}};
    v3.geo = geo;
    AK = Object.assign({mod: 'M', entry: 'E', side: 'rider', sides: {}, more: {}, tab: 'keys', kits: {}, kit: null, asked: 0, home: {}, f: 0, mode: 'ik', hover: '', held: null, keep: true, msg: '', scope: 'whole'}, akFresh('S', {actions: rows}, rows[0], true), {name: 'mine'});
    akBegin(data); akBaked();`);
}
const world = () => run('v3aPoseOf(AK.clip.bones, AK.pose)').map(b => b.p);
const pull = (id, by) => run(`(() => { const x = akCtls().find(x => x.id === '${id}'), from = akCopy(AK.pose), w = x.at(v3aPoseOf(AK.clip.bones, from));
  AK.pose = akPull(x, from, akAdd(w, ${JSON.stringify(by)})); const after = x.at(v3aPoseOf(AK.clip.bones, AK.pose)); akShow(); akKeep(from); return [w, after]; })()`);
const spin = (id, ax, deg) => run(`(() => { const x = akCtls().find(x => x.id === '${id}'), from = akCopy(AK.pose); AK.pose = akSpin(x, from, akTurnQ(${JSON.stringify(ax)}, ${deg} * Math.PI / 180)); akKeep(from); })()`);
const keyed = () => run('AK_PARTS.filter(p => AK.clip.keys[p].length)').join();

console.log('\n1) the handles');
open();
check("the card maker's thirteen controllers", run('akCtls().map(x => x.id)').sort().join() === ['hips','chest','head','shoulderR','shoulderL','handR','handL','elbowR','elbowL','footR','footL','kneeR','kneeL'].sort().join());
run('akSeek(10)');
let W = world(), [a, b] = pull('handR', [-.1, .15, .1]);
check('a hand pulled is where the mouse put it', dist(b, [a[0] - .1, a[1] + .15, a[2] + .1]) < 1e-4);
check('and only that arm is keyed, with a key of no change at each end', keyed() === 'armR' && !run('AK.clip.loop') && run('akFrames(AK.clip)').join() === '0,10,20');
W = world(); pull('hips', [0, -.12, .05]);
let V = world();
check('the hips go down, the feet stay', Math.abs(W[1][1] - V[1][1] - .12) < 1e-6 && dist(V[at.bone_Rfoot], W[at.bone_Rfoot]) < 1e-3 && dist(V[at.bone_Lfoot], W[at.bone_Lfoot]) < 1e-3 && keyed() === 'body,armR,legR,legL');
W = world(); [a, b] = pull('chest', [0, -.02, .1]); V = world();
check('the chest leans, the hips and feet do not', b[2] - a[2] > .05 && dist(V[1], W[1]) < 1e-9 && dist(V[at.bone_Lfoot], W[at.bone_Lfoot]) < 1e-3);
W = world(); [a, b] = pull('head', [.1, 0, 0]); check('the head tilts on its neck', b[0] - a[0] > .05 && dist(world()[at.bone_head], W[at.bone_head]) < 1e-9);
W = world(); [a, b] = pull('shoulderL', [0, .06, 0]); check('a shoulder lifts its arm', b[1] - a[1] > .03 && world()[at.bone_Lhand][1] > W[at.bone_Lhand][1]);
W = world(); [a, b] = pull('elbowR', [0, 0, -.2]); check('an elbow goes round, the hand stays', dist(a, b) > .02 && dist(world()[at.bone_Rhand], W[at.bone_Rhand]) < 1e-3);
W = world(); [a, b] = pull('footL', [0, .1, .1]); check('a foot is lifted', dist(b, [a[0], a[1] + .1, a[2] + .1]) < 1e-4 && dist(world()[1], W[1]) < 1e-9);
W = world(); spin('hips', [0,1,0], 25); V = world();
check('the hips turned, the feet stay', dist(V[at.bone_Rfoot], W[at.bone_Rfoot]) < 1e-3 && dist(V[at.bone_RThigh], W[at.bone_RThigh]) > .02);
W = world(); spin('handR', [1,0,0], 40); check('a hand turned does not move', dist(world()[at.bone_Rhand], W[at.bone_Rhand]) < 1e-6);

console.log('\n2) bones');
run("AK.mode = 'bones'; AK.sel = ''");
check('every joint but the weapon', run('akCtls().length') === MAN.length - 2);
W = world(); [a, b] = pull('b' + at.bone_Relbow, [0, .1, 0]);
check('an elbow pulled swings the upper arm', b[1] - a[1] > .05 && dist(world()[at.bone_Rupperarm], W[at.bone_Rupperarm]) < 1e-9);
W = world(); spin('b' + at.bone_Llowerleg, [1,0,0], 20);
check('a leg turned by hand is as it was turned, kept feet or not', dist(world()[at.bone_Lfoot], W[at.bone_Lfoot]) > .05 && (run('akSeek(0); akSeek(10)'), dist(world()[at.bone_Lfoot], W[at.bone_Lfoot]) > .05));

console.log('\n3) undo, the draft, the ways to start');
const steps = run('AK.undo.length'), last = run('akSnap()');
run('for(let i = 0; i < 99; i++) akUndo(false)');
check(`${steps} steps undone is the action again`, steps === 11 && keyed() === '' && run('akSnap() === AK.first') && store.size === 0);
run('for(let i = 0; i < 99; i++) akUndo(true)');
check('and redone is all of it', run('akSnap()') === last);
open();
check('opened again, the keys are back, and Undo takes them off', run('akSnap()') === last && (run('akUndo(false)'), keyed() === ''));
run('akUndo(true)'); store.set([...store.keys()][0], store.get([...store.keys()][0]).replace('"a.cas|21"', '"other.cas|21"')); open();
check('keys over an action that has since changed are not put on the new one', keyed() === '' && run('AK.undo.length') === 0);
store.clear(); open(); run('akSeek(10)'); pull('handR', [0, .2, 0]);
const posed = world();
run("akStart('poses')"); run('akSeek(10)');
check('its key poses are of the motion with its changes in', run('AK.clip.mode') === 'free' && dist(world()[at.bone_Rhand], posed[at.bone_Rhand]) < .035 && run('AK.whole'));
const whole = run('AK.clip.keys.armR.length'); store.set([...store.keys()][0], store.get([...store.keys()][0]).replace('"a.cas|21"', '"other.cas|21"')); open(); run('akSeek(10)');
check('a draft of whole poses comes back, even over a changed action', run('AK.clip.mode') === 'free' && run('AK.clip.keys.armR.length') === whole && dist(world()[at.bone_Rhand], posed[at.bone_Rhand]) < .035);
run('akSeek(5)'); const here = world(); run("akStart('blank')");
check('one pose: a single key, that pose', run('akFrames(AK.clip)').join() === '0' && dist(world()[at.bone_Rhand], here[at.bone_Rhand]) < 1e-5);
run('akLengthTo(40)'); run('akSeek(20)'); pull('handL', [0, .3, .1]);
check('a longer one, keyed whole', run('AK.clip.n') === 41 && run("AK_PARTS.every(p => !AK.clip.keys[p].length || AK.clip.keys[p].some(k => k.f === 20))"));
const mine = world(); run('akCopyPose()'); run('akSeek(30)'); run('akPastePose(true)');
check('pasted mirrored on another frame', Math.abs(world()[at.bone_Rhand][1] - mine[at.bone_Lhand][1]) < .02);
run("AK.selKey = {f: 30, part: 'all'}; akEase('hold')"); check('how a key goes on is kept on it', run("AK.clip.keys.body.find(k => k.f === 30).e") === 'hold');
run('akDelete()'); check('a key deleted', run('akFrames(AK.clip)').join() === '0,20');

console.log('\n3b) one part of a copied pose, on another action');
{
  const kept = [...store], left = run('[AK, v3]');
  const bare = () => { store.clear(); open(); }, angles = () => run('AK.pose.map(b => b.q)'), same = (a, b) => 1 - Math.abs(a.reduce((s, v, k) => s + v * b[k], 0)) < 1e-6;
  const ARM_R = ['bone_Rclavical', 'bone_Rupperarm', 'bone_Relbow', 'bone_Rhand'].map(b => at[b]);
  bare(); run('AK_COPY = null'); run('akSeek(6)'); pull('handR', [-.1, .2, .1]); pull('handL', [.1, .2, .1]); run('akCopyPose()');
  const took = angles();
  bare(); run("AK.row = rows[1]; AK.key = '9'"); run('akSeek(12)');
  const was = angles();
  check('the copy is still there on another action', run('!!akCopied()'));
  run("AK.sel = 'handR'"); run('akPastePose(false, true)');
  let now = angles();
  check('only the right arm is pasted', ARM_R.every(i => same(now[i], took[i])) && !ARM_R.every(i => same(was[i], took[i])) && now.every((q, i) => ARM_R.includes(i) || same(q, was[i])));
  check('as a key of that arm alone', keyed() === 'armR' && run('AK.clip.keys.armR.some(k => k.f === 12)'));
  run('akUndo(false)'); check('one Undo takes it off', keyed() === '');
  run('akSeek(12)'); run("akMode('bones')"); run(`AK.sel = 'b${at.bone_Rupperarm}'`); run('akPastePose(false, true)'); now = angles();
  check('with the bones to pick, that bone alone', same(now[at.bone_Rupperarm], took[at.bone_Rupperarm]) && now.every((q, i) => i === at.bone_Rupperarm || same(q, was[i])));
  bare(); run('akSeek(12)'); run('AK.sel = ""'); run('akPastePose(false, true)');
  check('nothing picked, nothing pasted', keyed() === '');
  run('akPastePose(false)'); now = angles(); check('and the whole pose as before', ARM_R.every(i => same(now[i], took[i])) && same(now[at.bone_Lupperarm], took[at.bone_Lupperarm]));
  // a body half as tall: its own bones' places are kept, the hips at half the height
  bare(); run('akSeek(12)'); run("AK.skel = 'Dwarf'; AK.clip.bones.forEach(b => { b.pivot = b.pivot.map(x => x / 2); }); AK_COPY.pose[AK.clip.hub].p[1] = .8");
  const own = run('AK.pose.map(b => b.p)'); run('akPastePose(false)');
  check('on a shorter body the hips are as low as it is', Math.abs(run('AK.pose[AK.clip.hub].p[1]') - .4) < 1e-6 && dist(run('AK.pose')[at.bone_Rhand].p, own[at.bone_Rhand]) < 1e-9);
  run('AK_COPY.names = AK_COPY.names.map(n => "horse_" + n)'); check('a pose of another kind of body is not offered', run('akCopied()') === null);
  c.left = left; run('AK_COPY = null; [AK, v3] = left'); store.clear(); kept.forEach(([k, v]) => store.set(k, v));
}

console.log('\n4) saving');
(async () => {
  run("AK.into = '7'; AK.clip.hit = 12"); await run('akSave()');
  const body = posts[0].body, bones = body.edits.baked.bones;
  check('planned, then written, into the slot picked', posts.map(p => p.url).join() === '/api/model/anim/pack_plan,/api/model/anim/pack_apply' && body.slot === 3 && body.into === 7 && body.name === 'mine');
  check('every frame of every bone but the weapon and the scene, the hit with it', body.edits.baked.frames === 41 && body.edits.baked.impact === 12 && Object.keys(bones).length === MAN.length - 2 && Object.values(bones).every(x => x.rot.length === 41));
  check('places only for the bones the action gave them to', !!bones.bone_pelvis.pos && !!bones.bone_head.pos && !bones.bone_Rhand.pos);
  store.clear(); open(); run('AK.crop = true; akLengthTo(14)');
  check('cut shorter, the hit stays on its frame', run('akScaled(10)') === 10 && run('akEdits().baked.map').join() === Array.from({length: 15}, (_, i) => i).join());
  run('AK.crop = false; akLengthTo(28)');
  check('then slower, it goes with it, and still does once made into key poses', run('akScaled(10)') === 20 && (run("akStart('poses')"), run('akScaled(10)')) === 20);

  console.log('\n5) the hit, the sounds, another action, both hands, the weapon, a project');
  store.clear(); posts.length = 0; open();
  check("the action's own hit and sound are where it has them", run('akHits()') && run('akHitAt()') === 8 && run('JSON.stringify(akCues())') === '[{"slot":3,"i":0,"at":4}]' && run('akEdits().baked.cues') === undefined);
  console.log("  the action's own keys");
  const own = p => run(`akOwnKeys('${p}')`).join();
  check('a turn that goes evenly has its ends, and so has a part that stands still', own('armR') === '0,20' && own('head') === '0,20');
  c.bent = structuredClone(c.data); c.even = c.data;
  c.bent.bones[at.bone_Rupperarm].rot = Array.from({length: 21}, (_, f) => q([0,0,1], f < 7 ? -60 + 8 * f : -4 - 4 * (f - 7)));
  c.data = c.bent; store.clear(); open();
  check('one that turns back has the frame it does at, in its own row and in the whole body\'s', own('armR') === '0,7,20' && own('all') === '0,7,20' && own('legL') === '0,20');
  c.els = {akTime: {innerHTML: ''}}; c.document.getElementById = id => c.els[id] || null;
  run('akTimePaint()'); const shown = () => (run('els.akTime.innerHTML').match(/data-own="7"/g) || []).length;
  check('they are on the timeline before any key is made', shown() === 2 && !/class="akkey/.test(run('els.akTime.innerHTML')));
  run('akSeek(7)'); pull('handR', [0, .1, 0]); run('akTimePaint()');
  check('under a key made on the same frame there is none', shown() === 0 && /class="akkey/.test(run('els.akTime.innerHTML')));
  run('AK_OWN = false; akTimePaint()'); check('and none at all when they are not to be shown', !/akown/.test(run('els.akTime.innerHTML'))); run('AK_OWN = true');
  c.ev = {button: 0, preventDefault(){}, clientX: 66, target: {closest: s => s === '.aklane' ? {dataset: {}, getBoundingClientRect: () => ({left: 0, width: 200})} : s === '.akown' ? {dataset: {own: '7'}} : null}};
  c.window.addEventListener = c.window.removeEventListener = () => {}; run('akSeek(0); akTimeDown(ev)');
  check('one pressed goes to its frame', run('AK.f') === 7);
  run('akLengthTo(40)'); check('twice as long, they go with the motion', own('armR') === '0,14,40');
  run('akUndo(false); AK.crop = true; akLengthTo(6)'); check('cut shorter, those cut off are gone', own('armR') === '0'); run('AK.crop = false');
  c.document.getElementById = () => null; c.data = c.even; store.clear(); open();
  /* the timeline: a mark pressed, dragged to a frame and let go */
  const drag = (mark, to) => { const on = {}; c.window.addEventListener = (k, f) => { on[k] = f; }; c.window.removeEventListener = () => {};
    const el = {dataset: {mark}, style: {}}, lane = {dataset: {}, getBoundingClientRect: () => ({left: 0, width: 200})};
    c.ev = {button: 0, preventDefault(){}, clientX: 0, target: {closest: s => s === '.aklane' ? lane : s === '.akcue' ? el : null}}; run('akTimeDown(ev)'); on.pointermove({clientX: to * 10}); on.pointerup(); };
  drag('0', 12); drag('hit', 15);
  check('dragged, they are where they were let go, and are sent', run('akHitAt()') === 15 && run('JSON.stringify(akEdits().baked.cues)') === '[{"slot":3,"i":0,"at":12}]' && run('akEdits().baked.impact') === 15);
  run('akLengthTo(40)'); check('twice as long, they go with it', run('akHitAt()') === 30 && run('akCues()[0].at') === 24);
  run('akUndo(false); akUndo(false); akUndo(false)'); check('each one step of Undo', run('AK.clip.cues') === undefined && run('AK.clip.hit') === undefined && run('AK.clip.n') === 21);
  run("v3AnimFetch = async () => ({times: data.times.slice(0, 11), bones: data.bones.map(b => ({...b, rot: b.rot.slice(0, 11), pos: b.pos.slice(0, 11)}))}); AK.joins = '9'");
  await run('akJoinNow()');
  check("another action after it: its sound comes with it, the first one's hit stays", run('AK.clip.n') === 27 && run('JSON.stringify(akCues())') === '[{"slot":3,"i":0,"at":4},{"slot":9,"i":0,"at":18}]' && run('akHitAt()') === 8 && run('AK.f') === 16);
  const joined = run('akSnap()'); open();
  check('and the draft of it comes back whole', JSON.parse(run('akSnap()')).n === 27 && run('AK.clip.src.length') === 27 && JSON.stringify(JSON.parse(run('akSnap()')).cues) === JSON.stringify(JSON.parse(joined).cues));
  run('akUndo(false)'); check('Undo is the action alone again', run('AK.clip.n') === 21 && run('AK.clip.src === AK.srcs[0]'));

  store.clear(); open(); run("AK.mode = 'ik'; akSeek(10); akChange(c => akGrip(c, true))");
  const held = run('JSON.stringify(akRel(AK.clip, v3aPoseOf(AK.clip.bones, AK.pose)).p)'); pull('handR', [-.05, .05, .05]);
  const now = JSON.parse(run('JSON.stringify(akRel(AK.clip, v3aPoseOf(AK.clip.bones, AK.pose)).p)'));
  check('both hands on the weapon: the right pulled, the left goes along and is keyed', dist(now, JSON.parse(held)) < 2e-3 && keyed() === 'armR,armL');
  W = world(); pull('handL', [0, .03, 0]); check('the left one pulled moves alone', Math.abs(world()[at.bone_Lhand][1] - W[at.bone_Lhand][1] - .03) < 1e-3 && dist(world()[at.bone_Rhand], W[at.bone_Rhand]) < 1e-4);

  store.clear(); armed(); open();
  const wid = 'w' + at.bone_weapon01;
  check('a weapon the model has can be taken hold of, at its middle', run('akCtls().some(x => x.id === "' + wid + '")') && dist(run('akCtls().find(x => x.id === "' + wid + '").at(v3aPoseOf(AK.clip.bones, AK.pose))'), run('(() => { const w = v3aPoseOf(AK.clip.bones, AK.pose)[' + at.bone_weapon01 + ']; return akAdd(w.p, v3aApply(w.m, [0, 0, .4])); })()')) < 1e-6);
  check('untouched, only the man is saved', run('akWeaponEdits(akBake(AK.clip)).length') === 0);
  run('akSeek(10)'); W = world(); [a, b] = pull(wid, [0, .1, 0]); spin(wid, [1,0,0], 30);
  check('it slides in the hand and turns in it, the hand still', Math.abs(b[1] - a[1] - .1) < 1e-6 && dist(world()[at.bone_Rhand], W[at.bone_Rhand]) < 1e-9 && run('AK_ALL.filter(p => AK.clip.keys[p].length)').join() === 'weapon');
  posts.length = 0; await run('akSave()');
  let bodies = posts.filter(p => p.url.endsWith('apply')).map(p => p.body);
  check("saved to the weapon's skeleton alone, into the man's slot and not its default", bodies.length === 1 && bodies[0].skeleton === 'Sword' && bodies[0].slot === 686 && bodies[0].into === 3 && bodies[0].edits.baked.keep && Object.keys(bodies[0].edits.baked.bones).join() === 'bone_weapon01');
  pull('handR', [0, .1, 0]); posts.length = 0; await run('akSave()');
  check('the man moved as well: two plans before anything is written', posts.map(p => p.url.split('_').pop() + ' ' + p.body.skeleton).join() === 'plan S,plan Sword,apply S,apply Sword');
  run("akStart('poses')"); check('its key poses keep what was done to the weapon', run('AK.clip.keys.weapon.length') === 0 && run('akWeaponEdits(akBake(AK.clip)).length') === 1);

  const file = JSON.parse(JSON.stringify(run('akProject()'))), was = run('akSnap()'); store.clear(); open();
  c.file = file; run('akProjectOpen(file)');
  const strip = t => { const x = JSON.parse(t); delete x.src; return x; }, near = (x, y) => typeof x === 'number' ? Math.abs(x - y) < 1e-4 : x && typeof x === 'object' ? Object.keys(x).every(k => near(x[k], y[k])) : x === y;
  check('a project written out and opened again is the same keys', near(strip(was), strip(run('akSnap()'))) && !run('AK.bad'));
  c.file = {kind: 'x'}; run('akProjectOpen(file)'); check('a file that is none is said to be none, the keys kept', run('AK.bad') && run('AK.clip.mode') === 'free');
  c.file = {...file, action: 'other', clip: {...file.clip, cues: [{slot: 3, i: 0, at: 2}]}}; store.clear(); open(); run('akProjectOpen(file)');
  check("one of another action brings its keys, not its sounds, and this one's go as far through", run('AK.clip.cues') === undefined && run('akCues()[0].at') === 4);

  console.log('\n6) a bone linked for a while, a weapon hidden');
  /* the mouse: a handle pressed, pulled and let go */
  const tug = (id, by) => run(`(() => { const x = akCtls().find(x => x.id === '${id}'), from = akCopy(AK.pose), w = x.at(v3aPoseOf(AK.clip.bones, from)); AK.sel = '${id}';
    AK.pose = akPull(x, from, akAdd(w, ${JSON.stringify(by)})); const seen = v3aPoseOf(AK.clip.bones, AK.pose).map(b => b.p); akShow(); akKeep(from, x); return seen; })()`);
  const wi = at.bone_weapon01, hip = at.bone_pelvis, on = (b, to) => JSON.parse(run(`JSON.stringify(akIn(AK.clip, AK.pose, ${b}, ${to}))`)), rows = () => run("akTracks(AK.clip).map(p => p + '=' + AK.clip.keys[p].map(k => k.f + ('on' in k ? (k.on ? '+' : '-') : '>' + k.to)).join(' ')).join('|')");
  store.clear(); armed(); open(); run("akSeek(4); AK.sel = '" + wid + "'; akLinkNow(1)");
  let sits = on(wi, hip);
  check('the picked weapon linked to the hips: one key, picked, and nothing moves', rows() === `link:${wi}=4>1` && run('AK.selKey.part') === `link:${wi}` && run('AK.undo.length') === 1);
  run('akSeek(10)'); let was10 = world(), seen = tug('handR', [.1, .1, .1]);
  check('the right hand pulled goes, the weapon stays, in the hand of the mouse and after', dist(seen[at.bone_Rhand], was10[at.bone_Rhand]) > .1 && dist(seen[wi], was10[wi]) < 1e-9 && dist(world()[wi], was10[wi]) < 1e-6 && dist(world()[at.bone_Rhand], seen[at.bone_Rhand]) < 1e-4);
  check('and only the arm is keyed', run('AK_ALL.filter(p => AK.clip.keys[p].length)').join() === 'armR');
  tug('hips', [.2, 0, 0]);
  check('it goes along with the hips', dist(on(wi, hip).p, sits.p) < 1e-6 && Math.abs(world()[wi][0] - was10[wi][0] - .2) < 1e-6);
  seen = tug(wid, [0, .15, 0]);
  check('pulled itself, that is a key of the link, and it slides there', rows() === `link:${wi}=4>1 10>1` && dist(world()[wi], seen[wi]) < 1e-6 && run('AK.clip.keys.weapon.length') === 0 && (run('akSeek(7)'), dist(on(wi, hip).p, sits.p) > .02) && (run('akSeek(4)'), dist(on(wi, hip).p, sits.p) < 1e-6));
  run('akSeek(12)'); const before = world()[wi]; run('akLetNow()');
  check('let go: where it is on that frame, in the hand four on', rows() === `link:${wi}=4>1 10>1 12>-1` && dist(world()[wi], before) < 1e-6 && (run('akSeek(16)'), dist(run('AK.pose')[wi].p, run('akSrc(AK.clip, 16)')[wi].p) < 1e-9));
  run('akSeek(14)'); seen = tug(wid, [0, .1, 0]);
  check('taken hold of on its way back it stays where it is put', dist(world()[wi], seen[wi]) < 1e-6 && run(`AK.clip.keys['link:${wi}'][2].over`) === 2 && run('AK.clip.keys.weapon.length') > 0);
  run('akUndo(false)'); run(`AK.selKey = {f: 12, part: 'link:${wi}'}; akOver(0)`);
  check('or at once, when asked', (run('akSeek(12)'), dist(run('AK.pose')[wi].p, run('akSrc(AK.clip, 12)')[wi].p) < 1e-9));
  run('akKeep()'); check('a key of the whole body leaves the link out of it', run(`akPoseAt(AK.clip, 6, null, true)[${wi}].p.every((v, k) => Math.abs(v - akSrc(AK.clip, 6)[${wi}].p[k]) < 1e-9)`));
  run('akDelete()'); check('its keys go like any other', rows() === `link:${wi}=4>1 10>1`);
  drag('0', 12); check('and the sounds are dragged as before', run('akCues()[0].at') === 12);

  posts.length = 0; store.clear(); open(); run("akSeek(5); AK.sel = '" + wid + "'; akLinkNow(1)"); await run('akSave()');
  bodies = posts.filter(p => p.url.endsWith('apply')).map(p => p.body);
  check("a linked weapon is saved to its own skeleton alone", bodies.map(b => b.skeleton).join() === 'Sword' && bodies[0].edits.baked.bones.bone_weapon01.pos.length === 21);
  store.clear(); posts.length = 0; open(); run("akSeek(5); AK.sel = 'handL'; akLinkNow(0)"); const stay = world()[at.bone_Lhand]; run('akSeek(11)');
  check('a hand linked to the ground stays there', dist(world()[at.bone_Lhand], stay) < 1e-3);
  tug('elbowL', [0, 0, -.2]); check('its elbow can still be swung round, the hand in place', dist(world()[at.bone_Lhand], stay) < 1e-3 && run('AK.clip.keys.armL.length') > 0 && rows() === `link:${at.bone_Lhand}=5>0`);
  await run('akSave()'); check('and is saved with the man', posts.filter(p => p.url.endsWith('apply')).map(p => p.body.skeleton).join() === 'S');
  store.clear(); posts.length = 0; open(); run("AK.mode = 'bones'; akSeek(5); AK.sel = 'b" + at.bone_head + "'; akLinkNow(" + at.bone_Rhand + ')'); run('akSeek(9)');
  await run('akSave()'); check('a head linked to a hand: its places are saved too', posts.some(p => p.url.endsWith('apply') && p.body.edits.baked.bones.bone_head.pos.some(x => Math.hypot(...x) > .01)) && !posts.some(p => p.body.edits.baked.bones.bone_torso && p.body.edits.baked.bones.bone_torso.pos));
  run("AK.sel = 'b" + at.bone_Lelbow + "'"); check('an elbow is not linked: the hand is', run('akLinkHtml(akCtls().find(x => x.id === AK.sel))').includes('ak.link_end') && (run('akLinkNow(1)'), rows()) === `link:${at.bone_head}=5>${at.bone_Rhand}`);

  store.clear(); posts.length = 0; open(); run(`akSeek(6); akHideNow(${wi})`);
  check('hidden from a frame on, under the ground', rows() === `hide:${wi}=6+` && world()[wi][1] < -90 && (run('akSeek(5)'), world()[wi][1] > 0) && run('akHideHtml()').includes('ak.hide<'));
  run('akSeek(10)'); W = world(); seen = tug('handR', [0, .2, 0]);
  check('the hand moved meanwhile keys the arm alone, and it stays under', run('AK_ALL.filter(p => AK.clip.keys[p].length)').join() === 'armR' && Math.abs(world()[wi][1] - seen[wi][1]) < 1e-6 && world()[wi][1] < -90 && run('akHideHtml()').includes('ak.show<'));
  run(`akSeek(14); akHideNow(${wi})`); check('shown again: a second key', rows() === `hide:${wi}=6+ 14-` && world()[wi][1] > 0);
  await run('akSave()'); const sword = posts.filter(p => p.url.endsWith('apply')).map(p => p.body).find(b => b.skeleton === 'Sword').edits.baked.bones.bone_weapon01.pos;
  check('saved that way, frame by frame', sword.every((p, f) => (Math.hypot(...p) > 90) === (f >= 6 && f < 14)));
  run(`akSeek(6); akHideNow(${wi})`); check('shown on the key that hid it, it was never hidden', rows() === `hide:${wi}=14-` || rows() === '');
  run(`akUndo(false); akSeek(8)`); run("akStart('blank')"); check('one pose from there has it hidden still', world()[wi][1] < -90 && rows() === '');
  run("akStart('over')"); check('the action again: nothing hidden', rows() === '' && run('akSnap() === AK.first'));

  console.log('\n7) the curves');
  store.clear(); open(); run('akSeek(10)'); pull('handR', [0, .2, 0]); run('akCurveRow("armR")');
  check('the row picked has its stretches drawn, a dot a frame, the handles on the one the playhead is in', run('AK_CURVES') && (run('akCurveHtml()').match(/class="akgrab"/g) || []).length === 2 && run('akCurveHtml()').includes('data-f="10"') && run('akStretches(AK.clip, ["armR"]).length') === 2 && (run('akCurveHtml()').match(/h\.01/g) || []).length === 22);
  /* a handle pressed, pulled to a frame and a height, and let go */
  const grab = (f, i, x, y) => { const on = {}; c.window.addEventListener = (k, g) => { on[k] = g; }; c.window.removeEventListener = () => {};
    const lane = {dataset: {curve: '1'}, getBoundingClientRect: () => ({left: 0, top: 0, width: 200, height: 170})}, h = i === null ? null : {dataset: {f: String(f), h: String(i)}};
    c.ev = {button: 0, preventDefault(){}, clientX: f * 10 + 5, clientY: 85, target: {closest: s => s === '.aklane' ? lane : s === '.akgrab' ? h : null}}; run('akTimeDown(ev)'); if(h){ on.pointermove({clientX: x * 10, clientY: (1.35 - y) * 100}); on.pointerup(); } };
  const steps7 = run('AK.undo.length'), y5 = world()[at.bone_Rhand][1]; grab(0, 0, 8, 0); grab(0, 1, 9, .1);
  check('its two handles pulled: a curve of its own, a step of Undo each', JSON.stringify(run("AK.clip.keys.armR[0].e").map(v => +v.toFixed(3))) === '[0.8,0,0.9,0.1]' && run('AK.undo.length') === steps7 + 2 && run('AK.selKey.f') === 0);
  run('akSeek(5)'); const slow = world()[at.bone_Rhand][1]; run('akUndo(false); akUndo(false); akSeek(5)');
  check('slow to leave, the hand is lower halfway; undone it is not', slow < world()[at.bone_Rhand][1] - .02 && run('AK.clip.keys.armR[0].e') === 'smooth');
  grab(10, null); check('pressed anywhere else, that stretch is picked', run('AK.selKey.f') === 10);
  run("akEase('own')"); check('from the list: the curve it goes by, to be pulled', Array.isArray(run('AK.clip.keys.armR[1].e')));
  run("AK.selKey = {f: 10, part: 'all'}; akEase('in')"); check('and back to a ready-made one', run('AK.clip.keys.armR[1].e') === 'in');
  c.file = JSON.parse(JSON.stringify(run("(AK.clip.keys.armR[0].e = [.8, 0, .9, .1], akProject())"))); store.clear(); open(); run('akProjectOpen(file)');
  check('a project keeps them', JSON.stringify(run('AK.clip.keys.armR[0].e')) === '[0.8,0,0.9,0.1]');

  store.clear(); c.geo = null; c.data.weapons = []; open();
  /* his mount: made here of the same bones, called its own */
  run(`v3.anim.mount = {on: true, skel: 'Horse', same: true, row: {...rows[1], path: 'horse.cas'}, data: JSON.parse(JSON.stringify(data)), list: {mounts: [{type: 'h', entry: 'e'}]},
    x: {list: {packs: 'own', skeletons: {horse: {packed: true, actions: [rows[1]]}}}}}; v3.anim.root = {at: {p: [0, 1, 0], m: v3aMat(akTurnQ([0,1,0], Math.PI / 2))}, off: [0, .1, 0], lift: [0, .05, 0]};`);
  check('a rider is drawn where his mount carries him', dist(run('akDrawn([0, 0, 1])'), [1, 1.15, 0]) < 1e-9);
  pull('handR', [0, .1, 0]); const riders = run('akSnap()');
  run("akSide('mount')");
  check('the mount in hand: its own action, skeleton and keys, nothing done yet', run('[AK.skel, AK.row.path, AK.key, AK.name].join()') === 'Horse,horse.cas,9,horse_edited' && keyed() === '' && dist(run('akDrawn([0, 0, 1])'), [0, .05, 1]) < 1e-9);
  run('akSeek(5)'); pull('head', [.1, 0, 0]); posts.length = 0; await run('akSave()');
  check("saved to the mount's skeleton", posts.map(p => p.body.skeleton + p.body.slot).join() === 'Horse9,Horse9' && run('v3.anim.mount.data.times.length') === 21);
  run("akSide('rider')"); check('and back: his keys and his own Undo', run('akSnap()') === riders && run('AK.undo.length') === 1 && run('AK.skel') === 'S');
  check('each has a draft of its own', [...store.keys()].sort().join() === 'ak|M|Horse|9,ak|M|S|3');
  console.log(`\n${n} checks passed`);
})().catch(e => { console.error(e); process.exit(1); });
