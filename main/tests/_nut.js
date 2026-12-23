// 140: the add-ons' Quirrel scripts run in Node against a stand-in for the game.
// Not the engine: the part of the language the scripts keep to, turned into JS line
// by line. It finds wrong logic and wrong names, not what the real game would do.
const fs = require('node:fs');
const path = require('node:path');
const dir = path.resolve(__dirname, '../unittransfer/data/addons');

function toJs(src){
  // strings and comments aside, so that nothing in them is translated
  const kept = [];
  let s = src.replace(/"(?:\\.|[^"\\])*"|\/\/[^\n]*/g, m => m.startsWith('//') ? '' : `\u0001${kept.push(m) - 1}\u0002`);
  // tables: a newline or a comma ends a slot, `name = value` is `name: value`; arrays the same
  const out = [], stack = [];
  const isTable = at => { const b = s.slice(0, at).trimEnd(); return /(?:[=(,\[?:]|<-|\breturn|\bclone|@\([^)]*\))$/.test(b) && !/=>\s*$/.test(b); };
  for(let i = 0; i < s.length; i++){
    const ch = s[i];
    if(ch === '{'){
      const prev = stack.length && stack[stack.length - 1];
      const before = s.slice(0, i).trimEnd();
      const t = isTable(i) || (prev === '[' && !/\)$/.test(before)) || (prev === '[' && /[\n,\[]\s*$/.test(s.slice(0, i)));
      const unpack = /\b(?:let|local)$/.test(before);
      const lambda = /@\([^)]*\)$/.test(before);
      stack.push(unpack ? 'u' : t ? 't' : '{');
      out.push(lambda && t ? '({' : '{');
      if(lambda && t) stack[stack.length - 1] = 'l';
    }else if(ch === '}'){ out.push(stack.pop() === 'l' ? '})' : '}'); }
    else if(ch === '[' || ch === '('){ stack.push(ch); out.push(ch); }
    else if(ch === ']' || ch === ')'){ stack.pop(); out.push(ch); }
    else if(ch === '='){
      const top = stack[stack.length - 1];
      const plain = !/[=!<>]/.test(s[i - 1]) && !/[=>]/.test(s[i + 1]);
      out.push(plain && (top === 't' || top === 'l') ? ':' : ch);
    }else if(ch === '\n'){
      const top = stack[stack.length - 1], next = s.slice(i).trimStart()[0], last = s.slice(0, i).trimEnd().slice(-1);
      if('tl['.includes(top || '-') && !/[,\[{(+&|?:=]/.test(last) && !/[\]},+&|?:)]/.test(next)) out.push(',');
      out.push(ch);
    }else out.push(ch);
  }
  s = out.join('');
  // integer division, before anything adds slashes
  s = s.replace(/(\([^()]*(?:\([^()]*\)[^()]*)*\)|[\w.]+(?:\[\d\])?) \/ ([\w.]+)/g, '__div($1, $2)');
  s = s.replace(/\?\[/g, '?.[').replace(/\(\.\.\.\)/g, '(...vargv)').replace(/@\(([^)]*)\)\s*/g, '($1) => ')
    .replace(/([\w.\])?]+) <=> ([\w.\])?]+)/g, '__cmp($1, $2)')
    .replace(/"?\b(\w+)"? <- /g, '$1 = ').replace(/<-/g, '=')
    .replace(/::(\w+)/g, '__root.$1')
    .replace(/foreach \((\w+), (\w+) in ([^\n]+)\) \{/g, 'for (const [$1, $2] of __pairs($3)) {')
    .replace(/foreach \((\w+) in ([^\n]+)\) \{/g, 'for (const $1 of __values($2)) {')
    .replace(/\blocal /g, 'let ').replace(/\blet function\b/g, 'function').replace(/\bclone (\w+)/g, '__clone($1)')
    .replace(/(\w+|\]|\))(\??)\.len\(\)/g, '$1$2.__len()')
    .replace(/(\u0001\d+\u0002|[\w.]+) in ([\w.]+(?:\(\))?)/g, (m, a, b) => /^(const|let)$/.test(a) ? m : `__has(${b}, ${a})`)
    .replace(/__root\.__root/g, '__root');
  s = s.replace(/\((\(u\.type\?\.name \?\? \u0001\d+\u0002\)) in (\w+)\)/g, '__has($2, $1)');
  return s.replace(/\u0001(\d+)\u0002/g, (m, i) => kept[+i]);
}

const add = (proto, name, fn) => { if(!proto[name]) Object.defineProperty(proto, name, {value: fn, enumerable: false, configurable: true, writable: true}); };
const none = i => i < 0 ? null : i;
add(Array.prototype, 'append', function(x){ this.push(x); return this; });
add(Array.prototype, 'extend', function(a){ this.push(...a); return this; });
add(Array.prototype, 'clear', function(){ this.length = 0; return this; });
add(Array.prototype, 'remove', function(i){ return this.splice(i, 1)[0]; });
add(Array.prototype, 'findindex', function(f){ return none(this.findIndex(f)); });
add(Array.prototype, 'indexof', function(x){ return none(this.indexOf(x)); });
add(String.prototype, 'indexof', function(x){ return none(this.indexOf(x)); });
add(String.prototype, 'tolower', function(){ return this.toLowerCase(); });
add(String.prototype, 'tointeger', function(){ return parseInt(this, 10); });
add(String.prototype, 'join', function(a){ return a.join(this); });
add(Number.prototype, 'tointeger', function(){ return Math.trunc(this); });
add(Object.prototype, '__len', function(){ return typeof this.length === 'number' ? this.length : Object.keys(this).length; });

/* A game: `root` is what `::name` finds, `modules` what require() gives. */
function game(root, modules){
  const g = {root, said: [], handlers: {}};
  root.events = {on: (n, f) => (g.handlers[n] = g.handlers[n] || []).push(f)};
  root.persistent = root.persistent || {};
  g.fire = (n, e) => (g.handlers[n] || []).forEach(f => f(e));
  const loaded = {string: {strip: s => s.trim()}, ...modules};
  const Watched = v => ({get: () => v, set: x => { v = x; }});
  const draw = {sw: () => 1920, sh: () => 1080, flex: () => 'flex', Picture: p => p};
  const Behaviors = {Button: 'Button', RtPropUpdate: 'RtPropUpdate'};
  loaded.daRg = draw;
  loaded['ui.lib'] = {px: v => v, Behaviors, Watched, hud: (modules['game.ui'] || {}).hud};
  loaded['ui.forms'] = {window: o => ({window: o.title, children: o.children}), label: (t, x) => ({text: t, ...x}),
                        button: (t, f, x) => ({button: t, onClick: f, ...x}), colours: {}};
  g.require = n => { if(!(n in loaded)) throw new Error('no module ' + n); return loaded[n]; };
  g.run = (file, change) => {
    let src = fs.readFileSync(path.join(dir, file), 'utf8');
    for(const k in change || {}){
      const was = new RegExp(`^local ${k} = .*$`, 'm');
      if(!was.test(src)) throw new Error('no setting ' + k);
      src = src.replace(was, `local ${k} = ${JSON.stringify(change[k])}`);
    }
    const js = toJs(src);
    const consts = ['SIZE_TO_CONTENT', 'FLOW_VERTICAL', 'FLOW_HORIZONTAL', 'ALIGN_CENTER', 'ALIGN_RIGHT', 'ROBJ_SOLID', 'ROBJ_IMAGE'];
    try{
      return new Function('__root', 'require', 'println', 'getroottable', '__div', '__cmp', '__pairs', '__values', '__clone', '__has', ...consts, js)(
        root, g.require, t => g.said.push(t), () => root, (a, b) => Math.trunc(a / b), (a, b) => a < b ? -1 : a > b ? 1 : 0,
        o => Array.isArray(o) ? [...o.entries()] : Object.entries(o).map(([k, v]) => [/^\d+$/.test(k) ? +k : k, v]),
        o => Array.isArray(o) ? [...o] : Object.values(o), o => Array.isArray(o) ? [...o] : {...o}, (o, k) => k in o, ...consts);
    }catch(e){ if(e instanceof SyntaxError) fs.writeFileSync(path.join(require('node:os').tmpdir(), 'nut_fail.js'), js); throw e; }
  };
  return g;
}
/* Every component of a drawn tree, functions called, null left out. */
function* walk(c){
  if(typeof c === 'function') c = c();
  if(!c) return;
  if(Array.isArray(c)){ for(const x of c) yield* walk(x); return; }
  yield c;
  if(c.children) yield* walk(c.children);
}
module.exports = {game, walk, toJs, dir};
