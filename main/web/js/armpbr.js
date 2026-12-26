/* armpbr.js - Armory Studio's PBR maps for M2EX, in the bake step

   Part of the Medieval 2 GUI Toolkit UI. These files are plain
   <script> tags sharing ONE global scope, loaded in the order set in
   index.html - there is no build step and no module system. Two rules
   follow from that: a top-level name must be unique across all of
   them, and a file's top-level side effects may not depend on a file
   loaded after it.

   Kept on the project as `pbr`: {on, materials: {metal: {metal, rough}, ...}}.
   The server does the rest (armpbr.py): a part whose model brings maps of its
   own gets those, the others the two numbers of their material here. */
// armpbr.MATERIALS
const ARM_PBR_MATERIALS = {metal: [1, 0.35], fabric: [0, 0.9], leather: [0, 0.6], wood: [0, 0.75],
  skin: [0, 0.55], hair: [0, 0.6], bone: [0, 0.5], other: [0, 0.7]};
function armPbr(){ const p = armProj(); return p.pbr = p.pbr || {on: false}; }

function armPbrHtml(){
  const pbr = armPbr(), plan = armExp().plan;
  const tick = `<div class="armexprow"><label class="armcheck" title="${ttA('armory.pbr_title')}"><input type="checkbox"${pbr.on ? ' checked' : ''}
      onchange="armPbrOn(this.checked)"> ${tt('armory.pbr_on')}</label></div>`;
  if(!pbr.on) return tick;
  // the parts with maps of their own need no numbers
  const own = new Set(((plan && plan.objects) || []).filter(o => o.source_pbr).map(o => o.id));
  const rest = armProj().objects.filter(o => !own.has(o.id)), used = new Set(rest.map(o => o.material || 'other'));
  const range = (m, key, i, label) => {
    const v = ((pbr.materials || {})[m] || {})[key], at = v == null ? ARM_PBR_MATERIALS[m][i] : v;
    return `<label class="armrange">${label}<input type="range" min="0" max="100" value="${Math.round(at * 100)}"
      oninput="this.nextElementSibling.textContent=(this.value/100).toFixed(2)" onchange="armPbrMat('${m}','${key}',this.value/100)"><span class="count">${at.toFixed(2)}</span></label>`;
  };
  return tick + `<div class="count">${tt('armory.pbr_note')}</div>
    ${own.size ? `<div class="count">${ttN('armory.pbr_own', own.size)}</div>` : ''}
    ${Object.keys(ARM_PBR_MATERIALS).filter(m => used.has(m)).map(m => `<div class="armnormmat"><b>${esc(armMatLabel(m))}</b>
      <span class="count">${ttN('armory.norm_objects', rest.filter(o => (o.material || 'other') === m).length)}</span>
      <div class="armpropsrow armnormrow">${range(m, 'metal', 0, tt('armory.pbr_metal'))}${range(m, 'rough', 1, tt('armory.pbr_rough'))}</div></div>`).join('')}`;
}
// the plan says which parts bring maps, so it is asked again; a preview shown is out of date
async function armPbrOn(on){
  const e = armExp();
  armPbr().on = on; e.peek = null;
  if(!on && e.peekView === 'pbr') e.peekView = 'art';
  armSave(); armExportPaint();
  if(on){ await armExportPlan(); armExportPaint(); }
}
function armPbrMat(m, key, v){
  const pbr = armPbr();
  pbr.materials = pbr.materials || {};
  (pbr.materials[m] = pbr.materials[m] || {})[key] = v;
  armExp().peek = null;
  armSave(); armExportPaint();
}
