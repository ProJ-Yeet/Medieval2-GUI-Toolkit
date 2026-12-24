// 140: the five M2EX add-ons, run against a stand-in for the game (_nut.js)
const assert = require('node:assert/strict');
const {game, walk} = require('./_nut.js');
const E = {UnitCategory: {infantry: 0, cavalry: 1, siege: 2, nonCombatant: 3, ship: 4, handler: 5}, UnitClass: {light: 0, heavy: 1, skirmish: 2, spearmen: 3, missile: 4}};
const type = (name, o) => ({name, displayName: name, category: 0, unitClass: 0, primaryAnim: 'MTW2_Swordsman', secondaryAnim: '', shot: '', spear: 0, recruitCost: 100,
  isMissile(){ return !!this.shot; }, projectileName(){ return this.shot; }, spearBonus(){ return this.spear; }, ...o});
const me = {id: 1, name: 'england', money: 1000};
const texts = v => [...walk(v)].map(c => c.text || c.button || c.window).filter(Boolean);

/* --- army sort --------------------------------------------------------------- */
{
  const T = [type('Knights', {category: 1, unitClass: 1}), type('Musketeers', {shot: 'musket_bullet', primaryAnim: 'MTW2_Musket'}), type('Archers', {shot: 'arrow', primaryAnim: 'MTW2_Longbowman'}),
    type('Javelins', {shot: 'javelin', primaryAnim: 'MTW2_Fast_Javelin', secondaryAnim: 'MTW2_Swordsman'}), type('Pikes', {primaryAnim: 'MTW2_Pike'}), type('Spears', {primaryAnim: 'MTW2_Spear'}),
    type('Crossbows', {shot: 'crossbow_bolt', primaryAnim: 'MTW2_Crossbow'}), type('Catapult', {category: 2, shot: 'boulder'}), type('Axes', {primaryAnim: 'MTW2_2H_Axe'}), type('Odd', {primaryAnim: 'EOP_Thing'})];
  const army = names => { const a = {valid: true, isNavy: false, faction: me, inBattle: false, battleOutcome: 0, battleFinished: false, list: [], moves: 0,
      get unitCount(){ return this.list.length; }, unit(k){ return this.list[k]; },
      moveUnit(u, k){ this.moves++; this.list.splice(this.list.indexOf(u), 1); this.list.splice(k, 0, u); return true; }};
    a.list = names.map((n, i) => ({id: i + 1, type: T.find(t => t.name === n), general: n === 'Knights' && i === 0 ? {} : null})); return a; };
  const start = change => { const g = game({Enum: E, game: {localFaction: () => me}, battle: {current: () => g.fight || null}}, {'game.ui': {cardManager: () => null}}); g.run('army_sort.nut', change); return g; };
  const order = a => a.list.map(u => u.type.name).join(' ');
  const sort = (g, a) => { g.fire('CharacterSelected', {character: {army: a}}); for(let i = 0; i < 100; i++) g.fire('campaignTick'); return order(a); };
  let a = army(['Knights', 'Catapult', 'Knights', 'Musketeers', 'Crossbows', 'Archers', 'Javelins', 'Axes', 'Pikes', 'Spears', 'Odd', 'Archers']);
  assert.equal(sort(start(), a), 'Knights Spears Pikes Javelins Odd Axes Archers Archers Crossbows Musketeers Knights Catapult', 'by kind, the general left in his place');
  const n = a.moves;
  assert.equal(sort(start(), a) && a.moves, n, 'a sorted army is left alone');
  a = army(['Archers', 'Spears']);
  assert.equal(sort(start({AS_FIXED: ['Archers = spear', 'Spears=gun']}), a), 'Archers Spears', 'a correction counts');
  a = army(['Archers', 'Spears']); a.faction = {id: 2};
  assert.equal(sort(start(), a), 'Archers Spears', 'another faction\'s army is not touched');
  let g = start(); a = army(['Archers', 'Spears']); g.fight = {};
  assert.equal(sort(g, a), 'Archers Spears', 'nor any around a battle');
  g.fight = null; for(let i = 0; i < 5; i++) g.fire('campaignTick');
  assert.equal(order(a), 'Spears Archers', 'it waits for the battle to be over');
  g = start(); a = army(['Archers', 'Spears']); g.fire('SettlementSelected', {settlement: {army: a}}); g.fire('campaignTick');
  assert.equal(order(a), 'Spears Archers', 'a garrison too');
  a = army(['Archers', 'Spears']); assert.equal(sort(start({AS_ENABLED: false}), a), 'Archers Spears');
}

/* --- upcoming events ----------------------------------------------------------- */
{
  const camp = {isOpen: true, year: 1140, startYear: 1132};
  const g = game({game: {campaign: () => camp}, battle: {current: () => null}}, {'game.ui': {hud: {keepScene: v => { g.kept = v; }, tooltip(){}}}});
  g.run('upcoming_events.nut', {UE_SHOWN: 2, UE_EVENTS: ['5|5|Over', '9|9|Windmill', '20|30|Gunpowder', '12|12|Council', '99|99|Late']});
  const tool = g.root.uiTools.upcomingEvents;
  assert.equal(tool.layer, 'under', 'the game\'s own scrolls lie over the button');
  assert.equal(tool.module, 'ui.upcoming_events_ui'); assert.equal(g.kept, true);
  assert.equal(JSON.stringify(tool.ctl.next(tool.ctl.now())), JSON.stringify([{when: 'next year', year: 1141, title: 'Windmill'}, {when: 'in 4 years', year: 1144, title: 'Council'}]));
  camp.year = 1155;
  assert.equal(tool.ctl.next(tool.ctl.now())[0].when, 'within 7 years', 'an event with a span may come any year of it');
  const view = g.run('upcoming_events_ui.nut')(tool.ctl);
  assert.deepEqual(texts(view), [], 'nothing before the first frame');
  view().children[0].update();
  assert.deepEqual(texts(view), ['Events']);
  [...walk(view)].find(c => c.button === 'Events').onClick();
  assert.ok(texts(view).includes('Gunpowder') && !texts(view).includes('Windmill'), 'the button opens the list');
  const none = game({game: {}}, {'game.ui': {hud: {keepScene(){ throw new Error('no'); }}}});
  none.run('upcoming_events.nut'); assert.equal(none.root.uiTools, undefined, 'no events, no button');
}

/* --- recruitment filter ----------------------------------------------------------- */
{
  const types = [...Array(40)].map((_, i) => type('U' + i, {index: i, category: i % 4 === 3 ? 1 : 0, unitClass: i % 4 === 1 ? 4 : i % 4 === 2 ? 3 : 0}));
  let offer = types; const queued = []; let open = true, tab = true;
  const town = {name: 'London', owner: me, recruitPoolCount: 1, recruitPool: () => ({unitTypeIndex: 1, available: 0.4}),
    recruitmentOption: i => offer[i] ? {unitType: offer[i], cardPath: 'c' + i, cost: 5, recruitTime: 1, soldierCount: 60} : null, queueRecruitmentOption: i => { queued.push(i); return true; }};
  const ui = {hud: {keepScene(){}, tooltip(){}}, settlementScroll: () => open ? {settlement: town} : null,
    element: n => n === 'settlement_info_recruitment_tab' ? {selected: tab} : {screenX: 100, screenY: 200, screenWidth: 1100, screenHeight: 300}};
  const g = game({Enum: E, game: {localFaction: () => me}}, {'game.ui': ui});
  g.run('recruit_filter.nut');
  const ctl = g.root.uiTools.recruitFilter.ctl, view = g.run('recruit_filter_ui.nut')(ctl);
  const tick = n => { for(let i = 0; i < (n || 1); i++) view().children[0].update(); };
  const cards = () => [...walk(view)].filter(c => c.behavior === 'Button' && c.size && !c.button);
  const press = t => [...walk(view)].find(c => c.button === t).onClick();
  tick();
  assert.equal(cards().length, 33, 'a list longer than the panel is shown in pages');
  press('>'); assert.equal(cards().length, 7); press('>'); assert.equal(cards().length, 7, 'the last page stays');
  press('spearmen'); assert.equal(cards().length, 10); assert.ok(texts(view).includes('[ spearmen ]'));
  cards()[1].onClick(); assert.deepEqual(queued, [6], 'a card recruits its own unit');
  press('missiles'); cards()[0].onClick(); assert.deepEqual(queued, [6], 'an empty pool does not');
  offer = types.slice(0, 8); tick(10);
  assert.ok(texts(view).includes('[ missiles ]') && cards().length === 2, 'the kind picked stays when the list changes');
  press('All'); assert.equal(cards().length, 0, 'the game\'s own list when all of it fits');
  offer = [types[0]]; tick(10); assert.deepEqual(texts(view), [], 'one kind is nothing to choose between');
  offer = types; tab = false; tick(); assert.equal([...walk(view)].length, 2, 'gone with the recruitment tab');
  tab = true; tick(); assert.equal(cards().length, 33); open = false; tick(); assert.equal([...walk(view)].length, 2, 'gone with the scroll');
}

/* --- recruiting for forts ----------------------------------------------------------- */
{
  const T = {index: 7}, U = {index: 8};
  const mk = (name, x, y) => ({name, displayName: name, tileX: x, tileY: y, owner: me, q: [U], get recruitmentQueueCount(){ return this.q.length; }, queuedRecruitment(i){ return {unitType: this.q[i]}; }});
  const towns = [mk('Far', 90, 90), mk('Near', 12, 10)], split = [];
  const f = {...me, settlementCount: 2, settlement: i => towns[i], splitArmy: (u, x, y) => { split.push([u.length, x, y]); return {}; }};
  let tab = false, scroll = false; const card = {selectedFort: {x: 10, y: 10, owner: me}};
  const ui = {hud: {keepScene(){}, tooltip(){}}, cardManager: () => card, element: () => scroll ? {selected: tab, press(){ tab = true; }} : null, settlementScroll: () => scroll ? {settlement: towns[1]} : null,
    // the game closes the scroll when it is asked for one that is open
    showRecruitment: s => { ui.shown = s.name; tab = scroll = !scroll; }};
  const g = game({game: {localFaction: () => f}}, {'game.ui': ui});
  g.run('fort_recruit.nut');
  const ctl = g.root.uiTools.fortRecruit.ctl, view = g.run('fort_recruit_ui.nut')(ctl), tick = () => view().children[0].update();
  tick(); [...walk(view)].find(c => c.button).onClick();
  assert.equal(ui.shown, 'Near', 'the nearest settlement recruits');
  tick(); assert.ok(texts(view).some(t => t.startsWith('What you queue')));
  tab = false; ctl.open(ctl.fort()); tick();
  assert.ok(scroll && tab, 'a scroll that is open already stays, on its recruitment tab');
  towns[1].q.push(T, T, U); tab = false; tick();
  const orders = () => JSON.stringify(g.root.persistent.fortRecruit.orders);
  assert.equal(orders(), '{"Near":[[7,10,10],[7,10,10],[8,10,10]]}', 'what was added is for the fort, what was there is not');
  towns[1].q = [T, U]; g.fire('FactionTurnEnd', {faction: me});
  assert.equal(orders(), '{"Near":[[7,10,10],[8,10,10]]}', 'a cancelled unit loses its order');
  const unit = t => ({valid: true, type: t, army: {index: 3}});
  g.fire('UnitTrained', {unit: unit(T), settlement: towns[1]}); g.fire('UnitTrained', {unit: unit(U), settlement: towns[1]}); g.fire('UnitTrained', {unit: unit(U), settlement: towns[1]});
  g.fire('campaignTick'); g.fire('campaignTick');
  assert.deepEqual(split, [[2, 10, 10]], 'they set out together, once, the third stays'); assert.equal(orders(), '{"Near":[]}');
  card.selectedFort = {x: 1, y: 1, owner: {id: 9}}; tick(); assert.deepEqual(texts(view), [], 'not for another\'s fort');
}

/* --- unit upgrades ----------------------------------------------------------- */
{
  const T = {Militia: type('Militia'), Sergeants: type('Sergeants', {recruitCost: 300})};
  const f = {id: 1, money: 1000}, u = {id: 5, valid: true, isGeneralUnit: false, general: null, army: {faction: f}, experience: 3, soldiers: 40, t: T.Militia, shut: 0, showInfoScroll(){ this.shut++; },
    get type(){ return this.t; }, set type(x){ this.t = x; this.soldiers = 60; }};
  let on = u;
  const g = game({game: {localFaction: () => f}, units: {get: n => T[n] || null}}, {'game.ui': {hud: {keepScene(){}}, unitScroll: () => on && {unit: on}}});
  g.run('unit_upgrade.nut', {UU_LINES: ['Militia > Sergeants', 'Sergeants > Nobody']});
  const ctl = g.root.uiTools.unitUpgrade.ctl, view = g.run('unit_upgrade_ui.nut')(ctl), tick = () => view().children[0].update();
  tick(); assert.ok(texts(view).includes('Militia  ->  Sergeants') && texts(view).includes('Needs experience 4, it has 3'));
  assert.equal(ctl.upgrade(), 'Needs experience 4, it has 3'); assert.equal(u.type.name, 'Militia');
  u.experience = 5; f.money = 500; tick(); assert.ok(texts(view).includes('Not enough money'));
  f.money = 1000; tick(); [...walk(view)].find(c => c.button === 'Upgrade').onClick();
  assert.deepEqual([u.type.name, u.soldiers, u.experience, f.money], ['Sergeants', 40, 3, 400], 'no men added, experience lost, money paid');
  assert.equal(u.shut, 1, 'the card still showing the old unit is closed');
  tick(); assert.deepEqual(texts(view), [], 'a step to a unit the mod does not have is not offered');
  u.t = T.Militia; u.general = {}; tick(); assert.deepEqual(texts(view), [], 'nor any to a bodyguard'); on = null; tick();
}
console.log('M2EX add-ons passed');
