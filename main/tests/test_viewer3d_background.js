// The viewer's background palette (2026-12-30): the sky, or one plain colour, remembered.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const src = fs.readFileSync(path.join(__dirname, '..', 'web', 'js', 'viewer3d.js'), 'utf8');
const from = src.indexOf('const V3_BGS'), to = src.indexOf('const v3TexUrl');
assert.ok(from > 0 && to > from);
const posted = [], row = {innerHTML: ''};
const c = {state: {settings: {}}, api: {post: (u, b) => posted.push([u, b])}, tt: k => k, ttA: k => k,
  document: {getElementById: id => id === 'v3bgrow' ? row : null}};
vm.createContext(c);
vm.runInContext(src.slice(from, to), c);
const run = code => vm.runInContext(code, c);

assert.equal(run('v3BgColour()'), '', 'the sky until a colour is picked');
assert.match(run('v3BgHtml()'), /class="v3sw sky on"/);
run("v3SetBg('#ffffff')");
assert.deepEqual(JSON.parse(JSON.stringify(posted.pop())), ['/api/settings', {viewer_backdrop: '#ffffff'}], 'remembered');
assert.deepEqual([...run('v3BgRgb(v3BgColour())')], [1, 1, 1]);
assert.match(row.innerHTML, /class="v3sw on" style="background:#ffffff"/);
run("v3SetBg('#12AB34')");
assert.match(row.innerHTML, /type="color" class="on" value="#12ab34"/, 'any other colour');
run("v3SetBg('')");
assert.equal(posted.pop()[1].viewer_backdrop, '', 'back to the sky');
run("state.settings.viewer_backdrop = 'url(x)'");
assert.equal(run('v3BgColour()'), '', 'a setting that is no colour is the sky');
console.log('PASS: the background palette');
