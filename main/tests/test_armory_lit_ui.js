// Armory Studio's Pre-render lighting panel (web/js/armlit.js).
//   node tests/test_armory_lit_ui.js
// The lights as the viewport draws them (the key light and the extra ones,
// sun or point), which objects show the live light and which their baked
// texture, Render mode, the bake's request and what it leaves on each object,
// and taking it off again.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const calls=[], toasts=[];
let answer={baked:[],skipped:[]};
const project={objects:[{id:1,name:'helm',src:[]},{id:2,name:'cloak',src:[],sheet:'C:/own.png'},{id:3,name:'belt',src:[]}]};
const c={ARM:{sel:new Set([1,2]),sheetCache:new Map(),sheetAllowed:new Set(),sheetStamp:{}},state:{settings:{}},
  armProj:()=>project,armObj:id=>project.objects.find(o=>o.id===id),
  armSelected:()=>project.objects.filter(o=>c.ARM.sel.has(o.id)),armVisibleObjects:()=>project.objects,
  armFrame(){c.frames++;},armRepaint(){c.repaints++;},armPaintObjects(){c.paints++;},frames:0,repaints:0,paints:0,
  tt:(k,p)=>k+(p?JSON.stringify(p):''),ttN:(k,n)=>k+n,esc:String,errText:String,toast:t=>toasts.push(t),
  api:{post:async(url,body)=>{calls.push({url,body:JSON.parse(JSON.stringify(body))});return answer;}},
  // the preview is asked for on a timer: run by hand below (armLitPreview)
  setTimeout:()=>1,clearTimeout(){}};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/js/armlit.js'),'utf8'),c);
// a top-level const of the page's scripts is read in their scope
for(const n of ['armRenderOn','armLitPbrWanted']) c[n]=vm.runInContext(n,c);
const near=(a,b)=>a.every((x,i)=>Math.abs(x-b[i])<1e-6);

(async()=>{
  // the settings: the server's defaults, and what the user last chose
  assert.equal(c.armLitOpts().shadows,0.5);
  assert.equal(c.armLitOpts().key,true);

  // the key light towards the page: y up, and x mirrored as the viewport mirrors the model
  const key=()=>c.armLitLamps()[0].dir;
  c.armLitSet('direction',0,true);c.armLitSet('height',90,true);
  assert.ok(near(key(),[0,1,0]));
  c.armLitSet('direction',90,true);c.armLitSet('height',0,true);
  assert.ok(near(key(),[-1,0,0]));
  c.armLitSet('direction',0,true);
  assert.ok(near(key(),[0,0,1]));
  assert.equal(c.armLitLamps().length,1);

  // 2026-11-25: up to three more lights, as the card maker's: a sun, and a point
  // standing its distance from a man's middle (x mirrored too), saved with the rest
  c.armLitLampAdd();
  assert.equal(JSON.stringify(c.armLitOpts().lights),JSON.stringify([{type:'sun',direction:-120,height:25,strength:0.5,distance:2}]));
  assert.equal(calls.at(-1).body.armory_lit.lights.length,1);
  c.armLitLamp(0,'type','point');c.armLitLamp(0,'direction',90);c.armLitLamp(0,'height',0);c.armLitLamp(0,'distance',3);
  const pt=c.armLitLamps()[1];
  assert.equal(pt.point,true);
  assert.ok(near(pt.pos,[-3,1,0]));
  assert.ok(near(pt.dir,[-1,0,0]));
  c.armLitLampAdd();c.armLitLampAdd();c.armLitLampAdd();
  assert.equal(c.armLitOpts().lights.length,3);
  assert.equal(c.armLitLamps().length,4);
  // a light at strength 0 does not shine; the key light is built in, never off,
  // and the normal map is never read with green flipped (2026-11-25)
  c.armLitLamp(2,'strength',0);
  c.armLitSet('key',false,true);
  assert.equal(c.armLitLamps().length,3);
  assert.equal(c.armLitOpts().key,true);
  c.armLitSet('flip_green',true,true);
  assert.equal(c.armLitOpts().flip_green,false);
  c.armLitLampRemove(2);c.armLitLampRemove(1);
  assert.equal(c.armLitOpts().lights.length,1);
  assert.equal(c.armLitOpts().lights[0].type,'point');

  // closed: the viewport's own light on everything
  assert.equal(c.armLitMode(project.objects[0]),0);
  const painted=c.paints;
  assert.equal(c.armRenderOn(),false);
  c.armLitToggle();
  assert.equal(c.paints,painted+1);
  // 2026-11-25: opening the Lighting settings ticks Render mode
  assert.equal(c.armRenderOn(),true);
  assert.equal(JSON.stringify(calls.at(-1)),JSON.stringify({url:'/api/settings',body:{armory_render_mode:true}}));
  // open: the selected objects show the live light, the others stay as they were
  assert.equal(c.armLitMode(project.objects[0]),1);
  assert.equal(c.armLitMode(project.objects[2]),0);
  const html=c.armLitHtml();
  for(const k of ['key','flip_green']) assert.ok(!html.includes(`armLitSet('${k}'`),k);
  for(const k of ['ambient','direction','height','softness','strength','shadows'])
    assert.match(html,new RegExp("armLitSet\\('"+k+"'"),k);
  assert.match(html,/armLitRun\(\)/);
  // the extra light's own sliders, a point's distance among them, its remove and an add
  for(const k of ['type','direction','height','strength','distance'])
    assert.ok(html.includes(`armLitLamp(0, '${k}'`),k);
  assert.match(html,/armLitLampRemove\(0\)/);
  assert.match(html,/armLitLampAdd\(\)/);

  // a slider being dragged redraws the viewport and saves nothing yet
  const posts=calls.length,frames=c.frames;
  c.armLitSet('ambient',1.2,true);
  assert.equal(calls.length,posts);
  assert.ok(c.frames>frames);
  c.armLitSet('ambient',1.2);
  assert.equal(calls.at(-1).url,'/api/settings');
  assert.equal(calls.at(-1).body.armory_lit.ambient,1.2);

  // the bake: the selected objects and the settings go to the server
  answer={baked:[{source:'C:/helm_d.png',path:'C:/lit/helm_d_lit_1.png',objects:[1]},
                 {source:'C:/own.png',path:'C:/lit/own_lit_2.png',objects:[2]}],skipped:[]};
  await c.armLitRun();
  const sent=calls.findLast(x=>x.url==='/api/armory/lit');
  assert.ok(sent);
  assert.deepEqual(sent.body.ids,[1,2]);
  assert.equal(sent.body.settings.ambient,1.2);
  // each object wears its lit texture and remembers what it wore before
  assert.equal(project.objects[0].sheet,'C:/lit/helm_d_lit_1.png');
  assert.equal(project.objects[0].lit.src,null);
  assert.equal(project.objects[1].sheet,'C:/lit/own_lit_2.png');
  assert.equal(project.objects[1].lit.src,'C:/own.png');
  assert.ok(c.ARM.sheetAllowed.has('C:/lit/own_lit_2.png'));
  assert.ok(c.repaints>0);
  // baked: the texture is shown as it is, with no light over it
  assert.equal(c.armLitMode(project.objects[0]),2);
  assert.equal(c.armLitSheetOf(project.objects[1]),'C:/lit/own_lit_2.png');
  // a slider moved after that: the live light again, over the source texture
  c.armLitSet('strength',0.9,true);
  assert.equal(c.armLitMode(project.objects[1]),1);
  assert.equal(c.armLitSheetOf(project.objects[1]),'C:/own.png');
  assert.equal(c.armLitSheetOf(project.objects[0]),null);

  // 2026-11-25: no small bake from the server any more; the live light is the bake's own arithmetic
  assert.equal(c.armLitPreview,undefined);
  answer={baked:[{source:'C:/own.png',path:'C:/lit/own_lit_2.png',objects:[2]}],skipped:[]};

  // a second bake keeps the first source, not the lit texture it now wears
  await c.armLitRun();
  assert.equal(project.objects[1].lit.src,'C:/own.png');

  // what could not be baked is said
  answer={baked:[],skipped:[{id:1,why:'two_sheets'}]};
  const said=toasts.length;
  await c.armLitRun();
  assert.ok(toasts.length>said);
  assert.match(toasts.at(-1),/helm/);

  // closed: a baked object is drawn with its lit texture as it is (2026-11-25: not
  // under the viewport's light too), Render mode or not
  c.armLitToggle();
  assert.equal(c.armLitMode(project.objects[1]),2);
  assert.equal(c.armLitSheetOf(project.objects[1]),'C:/lit/own_lit_2.png');

  // 2026-11-25: the maps the bake would use, asked once for what the objects wear
  answer={3:{colour:'C:/belt_d.png',spec:'C:/belt_s.png',normal:'C:/belt_n.png'}};
  c.armLitMapsCheck();
  await new Promise(r=>setImmediate(r));
  assert.equal(calls.at(-1).url,'/api/armory/lit_maps');
  assert.deepEqual(calls.at(-1).body.ids,[1,2,3]);
  const asked=calls.length;
  c.armLitMapsCheck();
  await new Promise(r=>setImmediate(r));
  assert.equal(calls.length,asked);
  assert.ok(c.ARM.sheetAllowed.has('C:/belt_s.png'));
  // closed, Render mode off: the viewport's own light
  assert.equal(c.armLitMode(project.objects[2]),0);
  assert.doesNotMatch(c.armLitBarHtml(),/ checked/);
  // Render mode on (and remembered): an object the bake can light shows its live
  // light on its colour map, one already baked its lit texture as it is
  c.armRenderToggle(true);
  assert.equal(JSON.stringify(calls.at(-1)),JSON.stringify({url:'/api/settings',body:{armory_render_mode:true}}));
  assert.match(c.armLitBarHtml(),/ checked/);
  assert.equal(c.armLitMode(project.objects[2]),1);
  assert.equal(c.armLitSheetOf(project.objects[2]),'C:/belt_d.png');
  assert.equal(c.armLitMode(project.objects[1]),2);
  assert.equal(c.armLitMode(project.objects[0]),2);
  // one the bake cannot light (no colour texture found) keeps the viewport's light
  const plain={id:9,name:'rope',src:[]};
  assert.equal(c.armLitMode(plain),0);
  c.armRenderToggle(false);
  assert.equal(c.armLitMode(project.objects[2]),0);

  // 2026-11-25: a bake turns Render mode off and shows the baked textures as they are
  c.armRenderToggle(true);
  answer={baked:[{source:'C:/belt_d.png',path:'C:/lit/belt_lit_3.png',objects:[3]}],skipped:[]};
  c.ARM.sel=new Set([3]);
  await c.armLitRun();
  assert.equal(c.armRenderOn(),false);
  assert.equal(JSON.stringify(calls.at(-1)),JSON.stringify({url:'/api/settings',body:{armory_render_mode:false}}));
  assert.equal(c.armLitMode(project.objects[2]),2);
  assert.equal(c.armLitSheetOf(project.objects[2]),'C:/lit/belt_lit_3.png');
  c.armLitRemove([3]);
  c.ARM.sel=new Set([1,2]);

  // 2026-11-25: Unstack. The box is there and goes to the bake; the moved UVs go on
  // each piece (copies), the ones from before are kept, and Remove puts them back
  assert.match(c.armLitHtml(),/armLitSet\('unstack', this\.checked\)/);
  assert.equal(c.armLitOpts().unstack,false);
  c.armLitSet('unstack',true);
  const belt=project.objects[2], shared={asset:'a',group:0,uv:{5:[0.1,0.2]}};
  belt.src=[shared,{asset:'a',group:1}];
  answer={baked:[{source:'C:/belt_d.png',path:'C:/lit/belt_tall.png',objects:[3],layers:2,
    uv:{3:{0:{5:[0.1,0.1],6:[0.3,0.6]},1:{9:[0.5,0.75]}}}}],skipped:[]};
  c.ARM.sel=new Set([3]);
  await c.armLitRun();
  assert.equal(calls.findLast(x=>x.url==='/api/armory/lit').body.settings.unstack,true);
  assert.equal(JSON.stringify(belt.src[0].uv),JSON.stringify({5:[0.1,0.1],6:[0.3,0.6]}));
  assert.equal(JSON.stringify(belt.src[1].uv),JSON.stringify({9:[0.5,0.75]}));
  assert.notEqual(belt.src[0],shared);                     // a copy: a shared piece keeps its UVs
  assert.equal(JSON.stringify(shared.uv),JSON.stringify({5:[0.1,0.2]}));
  assert.equal(JSON.stringify(belt.lit.uv_before),JSON.stringify([{5:[0.1,0.2]},null]));
  // under the live light it is drawn on its UVs from before
  c.armLitToggle(); c.armLit().live=true;
  assert.equal(c.armLitMode(belt),1);
  assert.equal(JSON.stringify(c.armLitPiece(belt,belt.src[0]).uv),JSON.stringify({5:[0.1,0.2]}));
  assert.equal(c.armLitPiece(belt,belt.src[1]).uv,null);
  // PBR Bake's live light too (a bake of a two-sheet object moves the UVs as well)
  c.armLitSet('bake','pbr'); c.armCyReady=()=>true;
  assert.equal(c.armLitMode(belt),3);
  assert.equal(JSON.stringify(c.armLitPiece(belt,belt.src[0]).uv),JSON.stringify({5:[0.1,0.2]}));
  c.armLitSet('bake','light'); delete c.armCyReady;
  c.armLitToggle();
  // a bake without Unstack after one with it: the UVs from before again
  c.armLitSet('unstack',false);
  answer={baked:[{source:'C:/belt_d.png',path:'C:/lit/belt_flat.png',objects:[3]}],skipped:[]};
  await c.armLitRun();
  assert.equal(JSON.stringify(belt.src[0].uv),JSON.stringify({5:[0.1,0.2]}));
  assert.equal('uv' in belt.src[1],false);
  assert.equal(belt.lit.uv_before,undefined);
  // and Remove after an unstacked bake
  c.armLitSet('unstack',true);
  answer={baked:[{source:'C:/belt_d.png',path:'C:/lit/belt_tall.png',objects:[3],layers:2,uv:{3:{1:{9:[0.5,0.75]}}}}],skipped:[]};
  await c.armLitRun();
  assert.equal(JSON.stringify(belt.src[1].uv),JSON.stringify({9:[0.5,0.75]}));
  c.armLitRemove([3]);
  assert.equal('uv' in belt.src[1],false);
  assert.equal(JSON.stringify(belt.src[0].uv),JSON.stringify({5:[0.1,0.2]}));
  belt.src=[];
  c.armLitSet('unstack',false);
  c.ARM.sel=new Set([1,2]);

  // 2026-11-25: two bakes. Light Bake (the default) draws its own light; PBR Bake
  // draws the Cycles look once Blender has measured it, and its Bake is Blender's
  assert.equal(c.armLitOpts().bake,'light');
  assert.match(c.armLitHtml(),/onclick="armLitRun\(\)"/);
  c.armLitSet('bake','pbr');
  c.armRenderToggle(true);
  assert.equal(c.armLitPbrWanted(),true);
  assert.equal(c.armLitMode(project.objects[2]),0);         // not measured yet: the viewport's own light
  c.armCyReady=()=>true;
  assert.equal(c.armLitMode(project.objects[2]),3);
  assert.equal(c.armLitSheetOf(project.objects[2]),'C:/belt_d.png');
  const ph=c.armLitHtml();
  assert.match(ph,/onclick="armLitCycles\(\)"/);
  assert.doesNotMatch(ph,/armLitSet\('ambient'/);
  // one bake each: no third button for texture files or a second Cycles one
  assert.doesNotMatch(ph,/pbrOpen\(\)/);
  assert.equal((ph.match(/class="primary"/g)||[]).length,1);
  c.armRenderToggle(false);
  assert.equal(c.armLitPbrWanted(),false);
  c.armLitSet('bake','light');
  delete c.armCyReady;

  // taking it off: each object wears what it wore before
  c.armLitRemove([1,2]);
  assert.equal(project.objects[0].sheet,null);
  assert.equal(project.objects[0].lit,undefined);
  assert.equal(project.objects[1].sheet,'C:/own.png');
  console.log('armory lit ui: ok');
})().catch(e=>{console.error(e);process.exit(1);});
