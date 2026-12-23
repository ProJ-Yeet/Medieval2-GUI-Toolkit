// 2026-12-23: the detail view's pivot and hinge, and the install screen's texture names.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const read = f => fs.readFileSync(path.join(root, 'web/js', f), 'utf8');
const take = (src, name) => {
  const L = src.replace(/\r/g, '').split('\n'), i = L.findIndex(l => new RegExp(`^(const|function) ${name}\\b`).test(l));
  assert.ok(i >= 0, name);
  if(/[;}]$/.test(L[i])) return L[i];                    // all on one line
  return L.slice(i, L.findIndex((l, k) => k > i && /^}/.test(l)) + 1).join('\n');
};
const c = {state: {src: 'fixture'}, ARM: {mods: ['fixture']}, ARM_BODY_SCALES: {}, armSave(){}, armProj: () => ({collections: []}),
  document: {getElementById: () => null}, window: {addEventListener(){}, removeEventListener(){}}, Math,
  esc: String, enc: encodeURIComponent, tt: id => id, ttA: String, ARM_PIVOT: new WeakMap()};
vm.createContext(c);
const mem = read('armory.js'), view = read('armview.js'), edit = read('armedit.js'), v3 = read('viewer3d.js');
vm.runInContext([take(v3, 'v3Dot'), take(v3, 'v3Norm'), take(mem, 'armMul'), take(mem, 'armRot'), take(mem, 'armTrans'), take(mem, 'armScale'), take(mem, 'armObjMatrix'), take(mem, 'armPivot'),
  take(view, 'm3'), take(view, 'm3vec'), take(view, 'm3axis'), take(view, 'm3about'), take(view, 'armHinge'), take(edit, 'armPivotLine'), take(read('armobj.js'), 'armFixPivot'),
  read('armexport.js')].join('\n'), c);
const near = (a, b, m) => a.flat().forEach((v, i) => assert.ok(Math.abs(v - b.flat()[i]) < 1e-6, m));
// a turn about a line is m3axis's own turn when the line is an axis
[[1, 0, 0], [0, 1, 0], [0, 0, 1]].forEach((u, i) => near(c.m3about(u, 37), c.m3axis(i, 37), 'axis ' + i));
// vertices along one line give a hinge; a corner or one point does not
near(Array.from(c.armPivotLine([[0, 0, 0], [0, 1, 0.02], [0, 2, 0]])).map(Math.abs), [0, 1, 0], 'line');
assert.equal(c.armPivotLine([[0, 0, 0], [1, 0, 0], [0, 1, 0]]), null);
assert.equal(c.armPivotLine([[1, 1, 1]]), null);
// a new pivot leaves a turned and scaled object where it stood
const o = {src: [], t: [0.1, 0.2, 0.3], r: [10, 20, 30], s: [1.5, 1, 1], pivot: [0, 0, 0]};
const before = c.armObjMatrix(o, o.pivot);
o.pivot = [0.4, 1.2, -0.3];
c.armFixPivot(o, [0, 0, 0]);
near(c.armObjMatrix(o, o.pivot), before, 'kept in place');
assert.ok(Math.abs(o.t[0] - 0.1) > 1e-3, 'by moving it back');
// the hinge turns with its object
o.hinge = [1, 0, 0]; o.r = [0, 0, 90];
near(Array.from(c.armHinge(o)), [0, 1, 0], 'hinge');
// the install sends the names and folders, blank ones blank
c.armExportPaint = () => {};
const m = c.armExpMod();
Object.assign(m, {name: 'guard', texture_name: ' guard_diff ', attach_folder: 'unit_models/att'});
const body = c.armExpModBody();
assert.deepEqual([body.texture_name, body.normal_name, body.attach_folder, body.texture_folder], ['guard_diff', '', 'unit_models/att', '']);
assert.match(c.armExpSheetsHtml(), /placeholder="unit_models\/_units\/armory\/guard\/textures"/);
assert.match(c.armExpSheetsHtml(), /placeholder="guard_diff_normal"/);
console.log('Armory pivot, hinge and texture names passed');
