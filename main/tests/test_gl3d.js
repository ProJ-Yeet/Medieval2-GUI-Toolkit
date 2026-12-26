// Why a 3D view stayed blank (web/js/gl3d.js).
//   node tests/test_gl3d.js
// Two people with AMD cards saw no models where others did, and nothing said
// why. A browser that gives no 3D, and a card that refuses the drawing code,
// are kept with the reason, shown with the card and its driver, logged once and
// sent with a report. Armory Studio used to draw nothing, in silence, on a card
// that would not link its program.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const dir = path.join(__dirname, '..', 'web', 'js');
const js = f => fs.readFileSync(path.join(dir, f), 'utf8').replace(/\r\n/g, '\n');
const fn = (src, name) => {
  const m = src.match(new RegExp(`^(async )?function ${name}\\(.*?\\n\\}\\n`, 'ms'));
  assert(m, 'not found: ' + name);
  return m[0];
};
let n = 0;
const ok = (cond, what) => { assert(cond, what); n++; };

// a context as a browser gives it; `bad` names the step the card refuses
const context = (o = {}) => ({
  VERTEX_SHADER: 1, FRAGMENT_SHADER: 2, COMPILE_STATUS: 3, LINK_STATUS: 4, RENDERER: 5, DEPTH_TEST: 6,
  isContextLost: () => !!o.lost,
  getParameter: k => k === 5 ? (o.renderer || 'WebKit WebGL') : k === 99 ? 'ANGLE (AMD, Radeon RX 580)' : null,
  getExtension: k => k === 'WEBGL_debug_renderer_info' ? {UNMASKED_RENDERER_WEBGL: 99} : {},
  createShader: () => ({}), shaderSource(s, src){ s.src = src; }, compileShader(){}, attachShader(p, s){ p.src = (p.src || '') + s.src; },
  getShaderParameter: () => o.bad !== 'shader', getShaderInfoLog: () => 'X4014: too many samplers\0',
  createProgram: () => ({}), linkProgram(){ o.links = (o.links || 0) + 1; },
  getProgramParameter: p => !(o.bad === 'link' || (o.badLight && /LIGHT/.test(p.src))), getProgramInfoLog: () => 'varyings do not match',
  bindAttribLocation(){}, getAttribLocation: () => 0, getUniformLocation: () => ({}), enable(){}, deleteShader(){},
});
// a canvas; `why` is the reason the browser gives for refusing, `late` after the call
const canvas = (gl, why, late) => {
  const on = {};
  return {on, addEventListener: (k, f) => { on[k] = f; }, getContext(){
    if(gl) return gl;
    const say = () => on.webglcontextcreationerror && on.webglcontextcreationerror({statusMessage: why});
    if(why != null) late ? setTimeout(say, 5) : say();
    return null;
  }};
};
const page = () => {
  const els = [], logged = [];
  const c = {console, setTimeout, logged, els, navigator: {userAgent: 'Firefox/146.0'},
    cards: [{name: 'AMD Radeon RX 580', driver: '31.0.21001.45002', date: '2023-05-04'}],
    appLog: (kind, what, extra) => logged.push({kind, what, extra}),
    api: {get: async u => { assert.equal(u, '/api/graphics'); return {cards: c.cards}; }},
    tt: (k, p) => k + (p ? JSON.stringify(p) : ''), ttA: k => k, esc: s => String(s).replace(/</g, '&lt;'),
    document: {querySelectorAll: () => els, createElement: () => c.made(), getElementById: () => null},
    made: () => canvas(context())};
  vm.createContext(c);
  vm.runInContext(js('gl3d.js'), c);
  c.GL3D = vm.runInContext('GL3D', c);
  return c;
};
const wait = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  // the browser refuses, and says why at once
  let c = page();
  ok(c.glContext(canvas(null, 'WebGL is blocked: driver <old>'), {}) === null, 'no 3D: null, as getContext');
  ok(c.GL3D.faults.length === 1 && c.GL3D.faults[0].step === 'context', 'one fault for one refusal');
  let html = c.glWhyHtml();
  ok(/armory\.no_webgl/.test(html) && /driver &lt;old>/.test(html), 'how to turn it on, and the browser\'s own reason, escaped');
  ok(/reportOpen\(/.test(html), 'a button to report it');
  c.glContext(canvas(null, 'WebGL is blocked: driver <old>'), {});
  ok(c.GL3D.faults.length === 1 && c.logged.length === 1, 'asked again on every frame, it is logged once');

  // the card's name comes from the server, into the message already on the page
  const el = {dataset: {i: '0'}, innerHTML: ''};
  c.els.push(el);
  await wait(1);
  ok(/AMD Radeon RX 580/.test(el.innerHTML) && /31\.0\.21001\.45002/.test(el.innerHTML), 'the card and its driver');

  // a browser that gives its reason after the call
  c = page();
  c.glContext(canvas(null, 'AllowWebgl:false restricts context creation', true), {});
  ok(/gl3d\.no_why/.test(c.glWhyHtml()), 'no reason yet: said so');
  await wait(15);
  ok(c.GL3D.faults.length === 1 && /AllowWebgl/.test(c.glWhyHtml()), 'the reason fills the same message');

  // which card draws, when one does
  c = page();
  c.glContext(canvas(context()), {});
  ok(c.GL3D.by === 'ANGLE (AMD, Radeon RX 580)' && !c.GL3D.faults.length, 'Chrome and Edge name it behind an extension');
  c = page();
  c.glContext(canvas(context({renderer: 'Radeon R9 200 Series, or similar'})), {});
  ok(c.GL3D.by === 'Radeon R9 200 Series, or similar', 'Firefox names it itself');

  // the card refuses the drawing code
  c = page();
  assert.throws(() => c.glShader(context({bad: 'shader'}), 1, 'x'), /X4014/);
  ok(c.GL3D.faults[0].step === 'shader' && c.GL3D.faults[0].why === 'X4014: too many samplers', 'a shader refused');
  html = c.glWhyHtml();
  ok(/gl3d\.card_refused/.test(html) && !/armory\.no_webgl/.test(html), 'the card is named, not the browser\'s settings');
  ok(c.glLink(context({bad: 'link'}), {}) === false && c.GL3D.faults[1].step === 'link', 'a program that does not link');
  ok(c.glLink(context(), {}) === true, 'one that does');
  c = page();
  assert.throws(() => c.glShader(context({bad: 'shader', lost: true}), 1, 'x'));
  ok(c.glLink(context({bad: 'link', lost: true}), {}) === false && !c.GL3D.faults.length, 'a context taken away is not the card refusing');

  // what goes with a report
  c = page();
  let r = c.glForReport();
  ok(r.browser === 'Firefox/146.0' && r.drawn_by === 'ANGLE (AMD, Radeon RX 580)' && r.faults.length === 0, 'no 3D view opened yet: tried for the report');
  c = page();
  c.made = () => canvas(null, 'blocked');
  r = c.glForReport();
  ok(r.drawn_by === '' && r.faults[0].why === 'blocked', 'and what refuses it is in there');

  // Armory Studio and the card maker
  const armory = js('armory.js');
  const studio = o => {
    const p = page(), gl = context(o);
    let made = 0;
    p.made = () => { made++; return canvas(o.none ? null : gl, o.none ? 'blocked' : null); };
    Object.assign(p, {ARM: {assets: new Map()}, ARM_VERT: 'v', armFrag: k => k === 'plain' ? 'PLAIN' : 'LIGHT', ARM_UNIFORMS: [],
      toasts: [], toast: t => p.toasts.push(t), armFrame(){}, armUpload(){}, armLoadSkin(){}, count: () => made, o});
    vm.runInContext(['armNoGlHtml', 'armGl', 'armUseProg'].map(f => fn(armory, f)).join('\n'), p);
    return p;
  };
  c = studio({});
  ok(c.armGl() && c.armNoGlHtml() === '' && c.ARM.progKind === 'plain', 'a card that draws: no message');
  c = studio({none: true});
  ok(c.armGl() === null && /blocked/.test(c.armNoGlHtml()), 'no 3D in the browser');
  c = studio({bad: 'link'});
  ok(c.armGl() === null && c.armGl() === null, 'a program that does not link: no 3D, where it drew nothing and said nothing');
  ok(c.o.links === 1 && c.count() === 1, 'and it is not built again on every frame');
  c.glShader(context(), 1, 'x');
  assert.throws(() => c.glShader(context({bad: 'shader'}), 1, 'x'));
  ok(/varyings do not match/.test(c.armNoGlHtml()), 'its own reason, whatever failed after it');
  c = studio({bad: 'shader'});
  ok(c.armGl() === null && /X4014/.test(c.armNoGlHtml()), 'a shader refused does not take the page down');
  c = studio({badLight: true});
  c.armGl(); c.armUseProg('pbr');
  ok(c.ARM.prog === c.ARM.progs.plain.p && c.toasts.length === 1, 'a light the card refuses: the model stays, without it');
  c.armUseProg('pbr');
  ok(c.toasts.length === 1 && c.o.links === 2, 'told once');

  // every view goes through here
  for(const f of fs.readdirSync(dir).filter(x => x.endsWith('.js') && x !== 'gl3d.js')){
    const s = js(f);
    ok(!/getContext\('(experimental-)?webgl/.test(s), f + ' asks for its context through glContext');
    ok(!/\.(linkProgram|compileShader)\(/.test(s), f + ' builds its programs through glShader and glLink');
  }
  console.log(`PASS: ${n} checks`);
})().catch(e => { console.error(e); process.exit(1); });
