// The bar a refused read puts up (core.js repairOffer): the whole error, the mend
// when there is one, and Show me the place when the reader knows where it stopped.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const src = fs.readFileSync(path.resolve(__dirname, '../web/js/core.js'), 'utf8');
const cut = (a, b) => src.slice(src.indexOf(a), src.indexOf(b));

const els = {};
const el = id => els[id] = els[id] || {id, innerHTML: '', shown: false, kids: [],
  classList: {add(c){ if(c !== 'bad') els[id].shown = true; }, remove(){ els[id].shown = false; }, toggle(){}},
  appendChild(k){ this.kids.push(k); }};
const ctx = vm.createContext({
  document: {getElementById: el, createElement: () => el('made'), body: {appendChild(){}}},
  esc: s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'),
  tt: (id, p) => id + (p ? JSON.stringify(p) : ''),
  TOAST_BAD: /x^/, setTimeout: () => 0, clearTimeout(){}, api: {}, errText: String,
  opened: [], console,
});
vm.runInContext('const mspotOpen=mod=>opened.push(mod);' + cut('function toast(m', 'function repairBar()').replace(/^\/\*/, '/*')
  + cut('function repairBar()', '// A faction has two names'), ctx);
const run = js => vm.runInContext(js, ctx);
const at = {mod: 'M', file: 'data/x.modeldb'};
ctx.stop = {error: "M: could not be read, '<length> <name>'", spot: at};
ctx.both = {error: 'M: a stray digit', spot: at, repair: at};

run('repairOffer(stop)');
const bar = els.repairbar;
assert(bar.shown && bar.innerHTML.includes('&lt;length> &lt;name>'), 'the error itself is in the bar, escaped');
assert(bar.innerHTML.includes('id="repairspot"') && !bar.innerHTML.includes('id="repairgo"'), 'the place, and no mend where there is none');
run("toast('Black Spiders: '+stop.error)");
assert(!els.toast.shown, 'the same error is not said a second time under it');
run("toast('Saved')");
assert(els.toast.shown, 'anything else still is');
els.toast.shown = false;
els.repairspot.onclick();
assert(!bar.shown && run('opened.join()') === 'M', 'the button opens the place and puts the bar away');
run('toast(stop.error)');
assert(els.toast.shown, 'with the bar gone the error is said as before');

run('repairOffer(both)');
assert(bar.innerHTML.includes('id="repairgo"') && bar.innerHTML.includes('id="repairspot"')
  && bar.innerHTML.includes('core.repair_offer'), 'a mend and the place side by side');
els.repairno.onclick();
assert(!bar.shown, 'Not now puts it away');
run('repairOffer(both)');
assert(bar.shown, 'and the next refusal brings it back');
console.log('ALL PASSED');
