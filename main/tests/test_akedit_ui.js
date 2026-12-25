/* Phase 149b: the keyframe editor's screen (web/js/akedit.js) under node, the page
   and the drawing stood in for.

   Pulling each handle and turning each ring moves what it says and keeps what it
   should; letting go is a key of what moved; undo and redo; the draft left in the
   browser; the three ways to start; what is sent to be saved. */
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const js = f => fs.readFileSync(path.join(__dirname, '..', 'web', 'js', f), 'utf8');
const store = new Map(), posts = [];
const c = {console, performance: {now: () => 0}, document: {getElementById: () => null}, tt: x => x, ttA: x => x, ttN: x => x, esc: String, errText: String, enc: encodeURIComponent,
  activity(){}, toast(){}, confirm: () => true, state: {}, window: {}, structuredClone,
  localStorage: {getItem: k => store.has(k) ? store.get(k) : null, setItem: (k, v) => store.set(k, v), removeItem: k => store.delete(k)},
  api: {get: async () => ({slots: []}), post: async (url, body) => { posts.push({url, body}); return url.endsWith('plan') ? {plan: {ok: true, new_path: 'x', notes: [], bytes: 1}} : {new_path: 'x', summary: 's'}; }}};
vm.createContext(c);
for(const f of ['cgrig.js', 'v3anim.js', 'akcore.js', 'akedit.js']) vm.runInContext(js(f), c);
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

/* what akOpenEditor and akReady set up, without the page */
function open(){
  run(`v3 = {host: 'akV3', mod: 'M', anim: {data, skel: 'S', key: '3', list: {packs: 'own'}, carried: false, speed: 1}};
    AK = {mod: 'M', entry: 'E', skel: 'S', key: '3', row: {slot: 3, action: 'attack', path: 'a.cas', frames: 21, impact_frame: 10, events: []}, rel: '', packable: true, clip: null, f: 0, pose: null, mode: 'ik', sel: '', hover: '',
      whole: false, selKey: null, undo: [], redo: [], held: null, copied: null, name: 'mine', into: '', keep: true, msg: '', scope: 'whole', locked: ['bone_weapon01'], hasPos: new Set(['bone_pelvis', 'bone_head'])};
    AK.clip = akOpen(data, AK.locked); AK.srcs = [AK.clip.src]; AK.first = akSnap(); akDefaults(); AK.first = akSnap(); akDraftBack(); akBaked();`);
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
  console.log(`\n${n} checks passed`);
})().catch(e => { console.error(e); process.exit(1); });
