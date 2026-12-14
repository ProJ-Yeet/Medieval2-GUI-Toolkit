// 2026-12-14 (report R-20261212-DB9491): Sessions -> Rename crashed the screen
// ("Something on this screen went wrong") for a session named with an
// apostrophe: the name went into the onclick as &#39;, which the browser
// decodes back to ' before the script runs, so the call broke. Every
// session button's onclick must compile, and Rename must get the name as it is.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const core = fs.readFileSync(path.join(__dirname, '../web/js/core.js'), 'utf8');
const pick = re => { const m = core.match(re); assert.ok(m, 'core.js still defines ' + re); return m[0]; };
const helpers = pick(/^const esc=.*$/m) + '\n' + pick(/^const q1=.*$/m);

const names = ["Gimilthôn's heir", 'The "Black" Fleet', 'Plain one', "back\\slash'"];
const sessions = names.map((n, i) => ({id: 's' + i, name: n, objects: 3, saved: 1800000000}));
const modal = {innerHTML: '', className: ''};
const renamed = [];
const c = {document: {getElementById: id => (id === 'modal' ? modal : null)}, modal, overlay: {classList: {add() {}, remove() {}}}, armSave() {}, setTimeout,
  tt: k => k, ttN: k => k, toast() {}, ARM: {}, state: {}, armProj: () => ({}), armPaintBar() {},
  prompt: (_q, given) => { renamed.push(given); return null; },
  api: {get: async () => ({sessions, backups: [], current: 's2', name: 'Plain one'}), post: async () => ({})}};
vm.createContext(c);
vm.runInContext(helpers.replace(/^const /gm, 'var '), c);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../web/js/armsess.js'), 'utf8'), c);

(async () => {
  await c.armSessOpen();
  const html = modal.innerHTML;
  // what the browser hands the script: the attribute with its entities decoded
  const decode = s => s.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
  const clicks = [...html.matchAll(/onclick="([^"]*)"/g)].map(m => decode(m[1]));
  assert.ok(clicks.length >= names.length * 3, 'every session row has its buttons');
  for (const js of clicks) assert.doesNotThrow(() => new vm.Script(js), 'onclick compiles: ' + js);
  for (const js of clicks.filter(x => x.startsWith('armSessRename'))) vm.runInContext(js, c);
  await new Promise(r => setTimeout(r, 0));
  assert.deepEqual(renamed, names, 'Rename is offered each name exactly as it is');
  console.log('test_armsess_names_ui: session buttons compile for any name, Rename gets it whole');
})().catch(err => { console.error(err); process.exitCode = 1; });
