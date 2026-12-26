// Phase 144c: the page's half of what it remembers between visits (web/js/kept.js).
// Read once when the page opens, answered at once after that, sent to the server a
// moment after a change; what the browser's own store still holds moves in once.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const src = fs.readFileSync(path.join(__dirname, '..', 'web', 'js', 'kept.js'), 'utf8');
const wait = ms => new Promise(r => setTimeout(r, ms));

const server = new Map();
let down = false, posts = [];
function page(old = {}){
  const local = new Map(Object.entries(old)), on = {};
  const localStorage = new Proxy({getItem: k => local.has(k) ? local.get(k) : null, removeItem: k => local.delete(k)},
    {ownKeys: () => [...local.keys()], getOwnPropertyDescriptor: () => ({enumerable: true, configurable: true})});
  const c = {Map, Object, JSON, Promise, setTimeout: (f, ms) => setTimeout(f, ms / 20), clearTimeout, localStorage,
    window: {addEventListener: (ev, f) => { on[ev] = f; }}, document: {addEventListener: (ev, f) => { on[ev] = f; }, visibilityState: 'visible'},
    api: {get: async () => { if(down) throw new Error('down'); return {kept: Object.fromEntries(server)}; }},
    fetch: async (url, o) => { if(down) throw new Error('down'); await wait(3); const b = JSON.parse(o.body); posts.push(b.set);
      for(const [k, v] of Object.entries(b.set)) if(v === null) server.delete(k); else server.set(k, v); return {ok: true}; }};
  vm.createContext(c); vm.runInContext(src, c);
  return Object.assign(c, {local, on});
}

(async () => {
  // set in one browser, there in another
  let a = page(); await a.keptLoad();
  a.keptSet('cardgen_shut', '["x"]'); a.keptSet('cardgen_shut', '["y"]');
  assert.equal(a.keptGet('cardgen_shut'), '["y"]', 'answered at once, before it is sent');
  assert.equal(posts.length, 0, 'not sent for every change');
  await wait(120);
  assert.deepEqual(posts.map(p => ({...p})), [{cardgen_shut: '["y"]'}], 'sent once, the last of a burst');
  let b = page(); await b.keptLoad();
  assert.equal(b.keptGet('cardgen_shut'), '["y"]');
  assert.equal(b.keptGet('no such'), null);

  // the list of a mod's sessions, and one forgotten
  b.keptSet('cardgen_sess|M|A', '{"when":1}'); b.keptSet('cardgen_sess|M|B', '{"when":2}'); b.keptSet('cardgen_sess|N|C', '{}');
  assert.deepEqual([...b.keptKeys('cardgen_sess|M|')], ['cardgen_sess|M|A', 'cardgen_sess|M|B']);
  b.keptSet('cardgen_sess|M|A', null);
  assert.equal(b.keptGet('cardgen_sess|M|A'), null);
  b.on.pagehide();                              // closed before the moment is over
  await wait(30);
  assert.ok(!server.has('cardgen_sess|M|A') && server.has('cardgen_sess|M|B'), 'a page that closes sends what is left');

  // from the browser's own store, once, and not what others keep there
  server.set('armory.folders.M', '["here"]'); server.set('cardgen_sess|M|Old', '{"when":5}'); server.set('cardgen_sess|M|New', '{"when":9}');
  const old = {'cardgen.shut': '["old name"]', 'armory.folders.M': '["there"]', 'armory.folders.K': '["k"]', 'cardgen_sess|M|Old': '{"when":7}',
    'cardgen_sess|M|New': '{"when":3}', 'ak|M|S|3': '{"clip":1}', 'reportChecked': '12', 'somebody else': 'x'};
  let m = page(old); await m.keptLoad();
  assert.equal(m.keptGet('armory.folders.K'), '["k"]');
  assert.equal(m.keptGet('armory.folders.M'), '["here"]', 'the server has one already: that one stays');
  assert.equal(m.keptGet('cardgen_sess|M|Old'), '{"when":7}', 'of two sessions the later one');
  assert.equal(m.keptGet('cardgen_sess|M|New'), '{"when":9}');
  assert.equal(m.keptGet('cardgen_shut'), '["y"]');
  await wait(60);
  assert.equal(server.get('ak|M|S|3'), '{"clip":1}');
  assert.deepEqual([...m.local.keys()], ['somebody else'], 'gone from the browser once the server has them');

  // a server that does not answer loses nothing
  down = true;
  let d = page({'armory.folders.Z': '["z"]'}); await d.keptLoad();
  d.keptSet('cardgen_shut', '["later"]');
  await wait(100);
  assert.ok(d.local.has('armory.folders.Z'), 'not taken out of the browser');
  down = false;
  d.keptSet('reportChecked', '99');
  await wait(100);
  assert.equal(server.get('cardgen_shut'), '["later"]', 'what could not be sent goes with the next change');
  console.log('PASS: kept by the server, moved in from the browser, and nothing lost while the server is away');
})().catch(e => { console.error(e); process.exit(1); });
