// "every time I try and replace a specific unit model it just replaces every
// unit model" (2026-12-06): a model opened from a mod's entry was named after
// that entry, the name was taken, and Overwrite rewrote the entry every unit
// shares. The default is now a free name, and Overwrite names who else changes.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const c = {state:{src:'fixture'}, ARM:{mods:['fixture']}, ARM_BODY_SCALES:{}, iconUrl:()=>'', armSave(){},
  armProj:()=>({collections:[]}), document:{getElementById:()=>null}, window:{addEventListener(){},removeEventListener(){}},
  esc:String, enc:encodeURIComponent, tt:(id,args)=>id+JSON.stringify(args||{}), ttA:String, ttN:(id,n,args)=>id+JSON.stringify(Object.assign({count:n},args||{})),
  errText:String, toast(){}, localStorage:{getItem:()=>null, setItem(){}}, upkHtml:()=>'',
  api:{get:async()=>({entries:['spearmen', 'spearmen_2'], templates:{},
    units:[{type:'Spears', soldier:'Spearmen'}, {type:'Militia', soldier:'spearmen'}, {type:'Town Guard', soldier:'spearmen'}, {type:'Archers', soldier:'archers'}]})}};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(root,'web/js/armexport.js'),'utf8'), c);
c.armExportPaint=()=>{}; c.armExpUnitFolders=()=>{}; c.armExpImportedName=()=>'spearmen';
(async () => {
  const m = c.armExpMod();
  m.choice = 'add'; m.unit = 'Spears';
  await c.armExpModLoad();
  assert.equal(m.name, 'spearmen_3', 'a taken name is not the default');
  // a name the user typed is kept as typed
  m.name = 'spearmen'; await c.armExpModLoad();
  assert.equal(m.name, 'spearmen');
  // Overwrite on a shared entry names the other units it changes
  m.replace = true;
  const html = c.armExpModHtml();
  assert.match(html, /armory\.exp_replace_shared/);
  assert.match(html, /Militia, Town Guard/);
  assert.match(html, /"count":2/);
  console.log('Armory shared entry overwrite passed');
})().catch(err => { console.error(err); process.exit(1); });
