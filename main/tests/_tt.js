/* tt, ttA and ttN for a page script run under node: the English of web/i18n/en.json. */
const fs = require('node:fs'), path = require('node:path');
const en = JSON.parse(fs.readFileSync(path.join(__dirname, '../web/i18n/en.json'), 'utf8'));
const fill = (text, p) => text.replace(/\{(\w+)\}/g, (m, k) => k in p ? String(p[k]) : m);
function tt(id, p = {}){
  if(typeof en[id] !== 'string') throw new Error('no such text: ' + id);
  return fill(en[id], p);
}
const ttA = (id, p) => tt(id, p).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
function ttN(id, n, p = {}){
  const e = en[id];
  if(!e) throw new Error('no such text: ' + id);
  return fill(typeof e === 'string' ? e : n === 1 ? e.one : e.other, {count: n, ...p});
}
module.exports = {tt, ttA, ttN};
