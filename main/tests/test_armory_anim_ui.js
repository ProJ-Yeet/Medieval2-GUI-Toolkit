const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const calls=[],gets=[];
let project={assets:[],anim:{mod:'fixture',skel:'human'}};
// a skeleton read after a save plays its walk out of the kit's loose file
const skeletonList=skel=>({skeletons:{[skel.toLowerCase()]:{actions:[{slot:2,action:'walk',playable:true,rel:`animations/kit/${skel}.cas`}]}}});
const c={ARM:{},state:{},armProj:()=>project,armFrame(){},armSave(){},enc:encodeURIComponent,activity(){},armAnimLoop(){},
  document:{getElementById:()=>null},performance:{now:()=>0},
  v3aBind:d=>d,v3aTravel:()=>[0,0],v3aCarried:()=>false,
  tt:x=>x,esc:String,errText:String,confirm:()=>true,
  api:{get:async url=>{gets.push(url);const m=url.match(/armory\/skeleton\?.*skel=([^&]+)/);return m ? skeletonList(decodeURIComponent(m[1])) : {times:[0,1],bones:[]};},
    post:async(url,body)=>{calls.push({url,body});return url.endsWith('save_plan') ? {plan:{ok:true,target:'animations/scaled.cas',notes:[]}} : url.endsWith('kit_plan') ? {plan:{ok:true,rows:[]}} : {times:[0,1],bones:[]};}}};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/js/armanim.js'),'utf8'),c);
c.armAnimPaint=()=>{};
const a=c.armAnim();
a.data={times:[0,1],bones:[]};a.orig=a.data;
a.source={mod:'fixture',rel:'animations/walk.cas',skeleton:'human',slot:2};
a.scale=[1,1,1];a.saveAs='animations/scaled.cas';a.saveTarget='loose';
assert.equal(JSON.stringify(c.armAnimScaleEdits()),'{}');
(async()=>{
  await c.armAnimScaleSet(-1,2);
  assert.equal(calls.at(-1).url,'/api/model/anim/preview');
  assert.deepEqual(JSON.parse(JSON.stringify(calls.at(-1).body.edits)),{scale:[2,2,2]});
  await c.armAnimScaleSet(1,3);
  assert.equal(JSON.stringify(c.armAnimScaleEdits()),'{"scale":[2,3,2]}');
  assert.match(c.armAnimScaleHtml(),/armAnimScaleSet\(-1/);
  assert.match(c.armAnimScaleHtml(),/armAnimScaleSet\(2/);
  await c.armAnimScaleSave();
  assert.deepEqual(calls.slice(-2).map(c=>c.url),['/api/model/anim/save_plan','/api/model/anim/save_apply']);
  assert.equal(calls.at(-1).body.save_as,'animations/scaled.cas');
  a.saveTarget='pack';a.packName='walk_scaled';
  await c.armAnimScaleSave();
  // ab7c9b06: Into a pack saves the whole skeleton scaled, as a kit
  assert.deepEqual(calls.slice(-2).map(c=>c.url),['/api/model/skeleton/kit_plan','/api/model/skeleton/kit_apply']);
  assert.equal(calls.at(-1).body.name,'walk_scaled');
  assert.equal(calls.at(-1).body.base,'human');
  assert.deepEqual(JSON.parse(JSON.stringify(calls.at(-1).body.scale)),[2,3,2]);
  // 2026-12-12 (report R-20261209-B0EB27): the new skeleton is what plays next,
  // the same action, at a scale of 1 (its actions are scaled already)
  assert.deepEqual(JSON.parse(JSON.stringify(project.anim)),{mod:'fixture',skel:'walk_scaled'});
  assert.equal(a.skel,'walk_scaled');
  assert.equal(a.key,'2');
  assert.match(gets.at(-1),/rel=animations%2Fkit%2Fwalk_scaled.cas/);
  assert.deepEqual(JSON.parse(JSON.stringify(a.scale)),[1,1,1],'the scale is not applied twice');
  // Fit to the model's own skeleton: every action of the played skeleton onto
  // the loaded model's skeleton's bones, a kit with no scale
  a.list={skeletons:{human:{actions:[{slot:2,action:'walk',playable:true,rel:'animations/walk.cas'},{slot:5,action:'run',playable:true},{slot:9,action:'none',playable:false}]}}};
  a.skel='human';a.source={mod:'fixture',rel:'animations/walk.cas',skeleton:'human',slot:2};a.key='2';
  a.fitTo={mod:'fixture',skel:'troll'};
  assert.match(c.armAnimScaleHtml(),/armAnimFitSave\(\)/);
  await c.armAnimFitSave();
  assert.deepEqual(calls.slice(-2).map(c=>c.url),['/api/model/skeleton/kit_plan','/api/model/skeleton/kit_apply']);
  const fit=JSON.parse(JSON.stringify(calls.at(-1).body));
  assert.equal(fit.base,'troll');
  assert.equal(fit.name,'troll_human');
  assert.equal(fit.scale,undefined);
  assert.deepEqual(fit.changes,[{slot:2,skeleton:'human'},{slot:5,skeleton:'human'}]);
  assert.deepEqual(JSON.parse(JSON.stringify(project.anim)),{mod:'fixture',skel:'troll_human'});
  a.source={mod:'fixture',rel:'animations/walk.cas',skeleton:'human',slot:2};
  a.fitTo={mod:'fixture',skel:'Human'};
  assert.doesNotMatch(c.armAnimScaleHtml(),/armAnimFitSave/,'no Fit when the model already plays this skeleton');
  // 2026-12-12: a body preset is EUR's own shape for that body, not one scale
  a.source={mod:'fixture',rel:'animations/walk.cas',skeleton:'human',slot:2};a.saveTarget='pack';a.packName='';
  c.armAnimScalePreset('troll');
  assert.deepEqual(JSON.parse(JSON.stringify(c.armAnimScaleEdits())),{shape:'troll'});
  assert.deepEqual(JSON.parse(JSON.stringify(a.scale)),[1,1,1]);
  await new Promise(r=>setTimeout(r,0));
  assert.deepEqual(JSON.parse(JSON.stringify(calls.at(-1).body.edits)),{shape:'troll'},'the preview reshapes');
  assert.match(c.armAnimScaleHtml(),/armory\.anim_body_shape_note/);
  await c.armAnimScaleSave();
  const shaped=JSON.parse(JSON.stringify(calls.at(-1).body));
  assert.equal(calls.at(-1).url,'/api/model/skeleton/kit_apply');
  assert.equal(shaped.shape,'troll');
  assert.equal(shaped.scale,undefined);
  assert.equal(shaped.name,'human_troll');
  a.source={mod:'fixture',rel:'animations/walk.cas',skeleton:'human',slot:2};
  c.armAnimScalePreset('troll');
  await c.armAnimScaleSet(0,2);
  assert.deepEqual(JSON.parse(JSON.stringify(c.armAnimScaleEdits())),{scale:[2,1,1]},'typing a number is a plain scale again');
  await c.armAnimScaleSet(-1,1);
  const count=calls.length;
  await c.armAnimScaleSave();assert.equal(calls.length,count,'scale 1 writes nothing');
  await c.armAnimScaleSet(0,0); assert.equal(calls.length,count,'invalid scale never previews or writes');
  let resolvePreview;
  c.api.post=()=>new Promise(resolve=>{resolvePreview=resolve;});
  const preview=c.armAnimScaleSet(-1,2);
  c.armAnimRest();
  resolvePreview({times:[0,1],bones:[]});await preview;
  assert.equal(a.data,null,'a late preview cannot restore an action after Rest');
  assert.equal(a.source,null,'Rest removes the editable source');
  console.log('Armory animation scale preview and save passed');
})().catch(err=>{console.error(err);process.exitCode=1;});
