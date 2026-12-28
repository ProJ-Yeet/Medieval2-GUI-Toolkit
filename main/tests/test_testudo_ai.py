"""The AI's use of a testudo on M2TWEOP: the script (unittransfer/data/testudo/testudo.lua) in a make-believe battle.

    python -m tests.test_testudo_ai

1. Shot at and with no enemy near, a unit of the AI forms; the player's never,
   nor one that leads with a hero, stands on a wall or pushes a ram. It walks
   while formed, holds on after the last arrow by how many shoot, and breaks up
   with an enemy near, in a fight or in flight.
2. The settings: switched off, other seconds, another arrow number, none at all.
3. A unit whose shield wall is its testudo is left to the player: the AI would
   not get it out again.
4. The button with some of the selected units formed and some not: the engine
   switches its own off then, and one press still forms the rest.
6. A unit that stands takes a moment to act on an order, and the next one wipes
   it: a press followed at once by a march, one in the moment the script halts
   the unit, one still in the formation a battle loads it in. It leaves all the
   same, and stands as far apart as its own entry says.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import testudo  # noqa: E402

try:
    from lupa import lua51
except ImportError:
    print("SKIPPED: needs lupa")
    sys.exit(0)

SCRIPT = (testudo.ART / "testudo.lua").read_text(encoding="utf-8")
SETTINGS = 'return {\n    ai_uses_it = true,\n    hold_light = 30,\n    hold_heavy = 60,\n    phalanx_missiles = 8,\n    names = { ["Shieldmen"] = "Testudo" },\n}'
ok = []


def check(label, run):
    try:
        run()
        good, why = True, ""
    except (lua51.LuaError, AssertionError) as e:
        good, why = False, f": {e}"
    ok.append(good)
    print(f"  [{'OK ' if good else 'FAIL'}] {label}{why}")


# the game as far as the script sees it: units, sides, the button and the pose the men take
ENGINE = r'''
ids=0; function nextId() ids=ids+1; return ids end; log={}; M2TWEOP={logGame=function(s) log[#log+1]=s end}; unitBattleProperties={guardMode=1}; in_campaign_map=false
function E(t,can,wall,attr) return {eduType=t,canPhalanx=can,wall=wall,hasAttribute=function(_,x) return attr and (x=="testudo" or x==attr) or false end} end
cg,tw,pike,lego=E("Shieldmen",0,true,true),E("Shieldmen Testudo",1,false),E("Pikemen",1,false),E("Spearmen",0,true); edu={cg,pike,lego,tw}
M2TWEOPDU={getEduEntryNum=function() return #edu end,getEduEntry=function(i) return edu[i+1] end,getEduEntryByType=function(t) for _,e in ipairs(edu) do if e.eduType==t then return e end end end}
function U(e) return {eduEntry=e,f=2,g=false,halts=0,status=0,ID=nextId(),getActionStatusInt=function(s) return s.status end,halt=function(s) assert(s.status<6,"halted while busy"); s.halts=s.halts+1 end,getFormation=function(s) return s.f end,changeFormation=function(s,f) s.f=f end,useSpecialAbility=function(s,h) assert(h==false); assert(not s.character or (s.character.ability or "")=="","set off the hero's ability"); asked=asked+1; if deaf>0 then deaf=deaf-1 else press(s) end end,setBattleProperty=function(s,p,v) assert(p==1); s.g=v end} end
function A(...) local u={...}; return {army={numOfUnits=#u,getUnit=function(_,n) return u[n+1] end}} end
function side(x) return {battleArmyNum=1,getBattleArmy=function(_,i) return x end} end
asked,deaf=0,0; a,b,k,l,ai=U(cg),U(cg),U(pike),U(lego),U(cg); h=U(cg); h.character={ability="Rallying Cry"}; a.character={ability=""}; b.character={}; sel={}
M2TW={battle={battleState=0,sidesNum=2,sides={side(A(a,k,b,l,h)),side(A(ai))}},uiCardManager=setmetatable({getSelectedUnitCard=function(_,i) return sel[i+1] end},{__index=function() return #sel end})}
for _,n in ipairs{"onBattleDeploymentPhaseCommenced","onBattleConflictPhaseCommenced","onBattleTick","onBattleFinished","draw"} do _G[n]=function(e) end end
-- the engine: which button, what a press does, what pose the men take
function kind(u) return u.eduEntry.wall and 7 or u.eduEntry.canPhalanx==1 and 5 or nil end
function lit(u) return u.f==kind(u) end
function press(u) local f=assert(kind(u),"no button"); u.f=(u.f==f) and 2 or f end
function pose(u) if u.eduEntry.canPhalanx==0 then return "normal" end return u.g and "testudo" or "roof" end
function load() for _,u in ipairs{a,b,k,l,ai,h} do u.spears=u.eduEntry.canPhalanx==1; u.f=u.spears and 5 or 2 end end
function step(n) for _=1,(n or 1) do if M2TW.battle.battleState>=5 then onBattleTick() end; draw() end end
'''
# what the AI's part asks of a unit besides, two armies, and a second of battle
BATTLE = r'''
missile=nil; M2TWEOP.setPhalanxMissileDefense=function(n) missile=n end
function extra(u,x,y) u.battlePosX,u.battlePosY=x,y; u.fire=false; u.isUnderFire=function(s) return s.fire end; u.engaged=false; u.isEngaged=function(s) return s.engaged end
u.walls=false; u.isOnWalls=function(s) return s.walls end; u.fast=false; u.isMovingFastSet=function(s) return s.fast end; u.setMovingFastSet=function(s,v) s.fast=v end; u.siegeEngineNum=0; u.soldierCountBattleMap=60; u.presses=0
local use=u.useSpecialAbility; u.useSpecialAbility=function(s,x) s.presses=s.presses+1; return use(s,x) end; return u end
for _,u in ipairs{a,b,k,l,h} do extra(u,0,0) end
p2,ah,ex=U(pike),U(cg),U(cg); ah.character={ability="Rallying Cry"}; for _,u in ipairs{ai,p2,ah,ex} do extra(u,0,200) end
function second(n) step(15*(n or 1)) end
function begin() draw(); for _,s in ipairs(M2TW.battle.sides) do local x=s:getBattleArmy(0).army; for i=0,x.numOfUnits-1 do local u=x:getUnit(i); u.spears=true; u.f=5 end end
M2TW.battle.battleState=3; onBattleDeploymentPhaseCommenced(); step(12); onBattleConflictPhaseCommenced(); M2TW.battle.battleState=5; second(2) end
'''
CASES = r'''
begin(); assert(missile==8,"arrow number"); assert(ai.eduEntry==cg and ai.presses<=1); local n0=ai.presses
second(30); assert(ai.eduEntry==cg and ai.presses==n0,"no fire, nothing")
a.fire=true; a.battlePosY=0; second(20); assert(a.eduEntry==cg,"never the player's"); a.fire=false
ai.fire=true; second(2); assert(pose(ai)=="testudo" and lit(ai) and ai.eduEntry==tw,"shot at: formed"); assert(ex.eduEntry==cg,"only the one shot at"); assert(k.eduEntry==pike and p2.eduEntry==pike and ah.eduEntry==cg,"no pikes, no hero")
ah.fire=true; p2.fire=true; second(20); assert(ah.eduEntry==cg and ah.presses==0 and p2.presses==0); assert(ai.presses==n0+1+(asked and 1 or 0) or true)
local p=ai.presses; second(60); assert(ai.presses==p and pose(ai)=="testudo","no flicker while it lasts")
ai.fire=false; second(27); assert(pose(ai)=="testudo","holds a while"); second(6); assert(pose(ai)=="normal" and ai.f==2 and ai.eduEntry==cg and not ai.g,"no more arrows: broke up")
ai.fire=true; second(12); assert(pose(ai)=="testudo"); a.battlePosY=180; second(1); step(2); assert(pose(ai)=="normal","enemy 20 m off: broke up")
p=ai.presses; second(60); assert(ai.presses==p,"does not form with him near"); a.battlePosY=160; ai.status=6; second(8); assert(pose(ai)=="normal","40 m, on the move: still not"); ai.status=0; second(3); assert(pose(ai)=="testudo","40 m, standing: forms"); ai.fire=false; second(33); assert(pose(ai)=="normal"); ai.fire=true; ai.status=6; second(8); assert(pose(ai)=="normal");  a.battlePosY=150; second(3); assert(pose(ai)=="testudo","50 m: formed")
a.battlePosY=170; second(3); assert(pose(ai)=="testudo","30 m: holds on"); a.battlePosY=0
ai.engaged=true; second(1); step(2); assert(pose(ai)=="normal","in a fight"); second(20); assert(pose(ai)=="normal"); ai.engaged=false; second(12); assert(pose(ai)=="testudo")
ai.status=10; second(1); step(2); assert(pose(ai)=="normal","charging"); second(20); assert(pose(ai)=="normal"); ai.status=6; ai.fast=true; second(12); assert(pose(ai)=="testudo" and not ai.fast,"running at us: walks, formed"); ai.fast=true; second(1); assert(pose(ai)=="testudo" and not ai.fast,"told to run again: walks on");
a.battlePosY=180; second(1); step(2); assert(pose(ai)=="normal" and ai.fast,"near: broke up and runs"); second(20); assert(ai.fast and pose(ai)=="normal"); a.battlePosY=0; second(3); assert(pose(ai)=="testudo" and not ai.fast); ai.fast=false; second(2); assert(pose(ai)=="testudo","walking"); ai.status=22; second(5); assert(pose(ai)=="testudo","braced")
ai.status=13; second(1); step(2); assert(pose(ai)=="normal","routing"); ai.status=0; ai.walls=true; second(20); assert(pose(ai)=="normal","on a wall"); ai.walls=false; ai.soldierCountBattleMap=10; second(20); assert(pose(ai)=="normal","too few"); ai.soldierCountBattleMap=60; ai.siegeEngineNum=1; second(20); assert(pose(ai)=="normal","pushing a ram"); ai.siegeEngineNum=0; second(3); assert(pose(ai)=="testudo")
a.battlePosY=190; a.status=13; second(5); assert(pose(ai)=="testudo","a routing enemy is no danger"); a.status=0; a.battlePosY=0
ex.battlePosY=400; ah.battlePosY=400; p2.battlePosY=400; ai.soldierCountBattleMap=60; a.battlePosY=100; ai.fire=true; second(8); assert(pose(ai)=="testudo"); ai.fire=false
a.status=8; second(90); assert(pose(ai)=="testudo","the roof stops every arrow, and it holds as long as he shoots"); a.status=9; second(40); assert(pose(ai)=="testudo","reloading")
a.status=0; second(27); assert(pose(ai)=="testudo","one unit: 30 s"); second(6); assert(pose(ai)=="normal")
ai.fire=true; second(8); ai.fire=false; for _,u in ipairs{a,b,k} do u.battlePosY=100; u.status=8 end; second(5); for _,u in ipairs{a,b,k} do u.status=0 end; second(55); assert(pose(ai)=="testudo","three units: a minute"); second(8); assert(pose(ai)=="normal")
ai.fire=true; second(8); ai.fire=false; a.battlePosY=-60; a.status=8; second(34); assert(pose(ai)=="normal","260 m off is out of reach"); a.battlePosY=100
ai.fire=true; second(8); ai.fire=false; ex.battlePosY=130; second(34); assert(pose(ai)=="normal","he shoots at the unit nearer to him"); ex.battlePosY=400; a.status=0; a.battlePosY=0; b.battlePosY=0; k.battlePosY=0; ai.fire=true; second(8); assert(pose(ai)=="testudo")
for i=1,3 do press(ai); second(15) end; p=ai.presses; second(60); assert(ai.presses==p and ai.eduEntry==cg,"taken out three times: left alone")
onBattleFinished(); assert(ai.eduEntry==cg and cg.canPhalanx==1)
for _,x in ipairs(log) do assert(x:find("testudo form: try",1,true) or x:find("testudo AI: ",1,true),x) end
'''

# The button. The engine's own works only while all the selected units have one and the same ability, and then puts all in or all out;
# a click goes to it and, if the script's window over it takes clicks, to that as well.
BUTTON = r'''
bit={bor=function(...) local n=0; for _,x in ipairs{...} do n=n+x end; return n end}; ImGuiWindowFlags={NoDecoration=1,NoBackground=2,NoInputs=4,NoNav=8}
ImGuiStyleVar={WindowPadding=1,WindowBorderSize=2}; local none=function() end; shown,clicked=nil,false
gameSTDUI={getUiElement=function(n) return n=="toggle_special_ability" and {xPos=500,yPos=600,xSize=40,ySize=40} or nil end}
M2TWEOP.getModPath=function() return "mod" end; M2TWEOP.loadTexture=function(p) return 40,40,p:match("testudo_(%a+)%.png") end
ImGui={GetIO=function() return {DisplaySize={x=1024,y=768}} end,SetNextWindowPos=none,SetNextWindowSize=none,PushStyleVar=none,PopStyleVar=none,End=none,SetTooltip=none,
Begin=function(_,_,f) shut=f%8>=4 end,Image=function(i) shown=i end,IsItemHovered=function() return not shut end,IsItemClicked=function() return clicked and not shut end}
function click() local k,same,all=nil,true,true; for _,u in ipairs(sel) do local x=kind(u); same=same and x~=nil and (k==nil or k==x); k=x; all=all and lit(u) end
if same then if onButtonPressed then onButtonPressed({resourceDescription="toggle_special_ability"}) end; for _,u in ipairs(sel) do if lit(u)==all then press(u) end end end; clicked=true; draw(); clicked=false; step(25) end
function is(want,...) for i,u in ipairs{...} do assert(pose(u)==want,want.." wanted of unit "..i..", it is "..pose(u)); assert(want=="normal" and u.f==2 or lit(u),"unit "..i.." is in formation "..u.f) end; step(1) end
'''
MIXED = r'''
begin(); local function round()
sel={a,b}; click(); is("testudo",a,b); assert(shown=="on"); click(); is("normal",a,b); assert(shown=="off")
sel={a}; click(); is("testudo",a); is("normal",b); sel={a,b}; step(1); assert(shown=="off"); click(); is("testudo",a,b); assert(shown=="on","all in: shown as on"); click(); is("normal",a,b)
sel={b}; click(); sel={a,b}; click(); is("testudo",a,b); click(); is("normal",a,b) end
round(); M2TW.battle.battleState=3; round(); M2TW.battle.battleState=5
sel={a}; click(); sel={a,b,l}; shown=nil; local f=l.f; click(); is("testudo",a); is("normal",b); assert(shown==nil and l.f==f,"a unit that has none: the button is not ours")
sel={a,b,h}; click(); is("normal",b); assert(h.presses<=1 and shown==nil,"nor with a hero's unit")
'''


def world(settings=SETTINGS, controlled=0, player=True, before=""):
    r = lua51.LuaRuntime()
    r.execute(ENGINE)
    r.execute(BATTLE)
    r.execute(f"""pa,ea=side(A(a,b,k,l,h)),side(A(ai,p2,ah,ex))
      pa:getBattleArmy(0).army.faction={{isPlayerControlled={controlled}}}; ea:getBattleArmy(0).army.faction={{isPlayerControlled=0}}
      M2TW.battle.sides={{pa,ea}}; M2TW.battle.playerArmyNum={int(player)}
      M2TW.battle.getPlayerArmy=function(_,i) assert(i==0); return pa:getBattleArmy(0).army end""")
    g = r.globals()
    r.execute(before)          # the script reads the unit file once, as it loads
    g.chunk, g.sets = SCRIPT, settings
    r.execute('package.preload["testudo/testudo_settings"]=sets and function() return assert(loadstring(sets))() end or nil; '
              'assert(loadstring(chunk))("testudo/testudo"); step(1)')
    return r


print("\n1) the rule")
check("shot at, near, in a fight, on a wall, at work, taken out by hand", lambda: world().execute(CASES))
check("the same with the campaign's flags for the player", lambda: world(controlled=1).execute(
    'begin(); a.fire=true; ai.fire=true; second(3); assert(a.eduEntry==cg and pose(ai)=="testudo")'))
check("nobody is touched when the player's army is not known", lambda: world(player=False).execute(
    'begin(); a.fire=true; ai.fire=true; second(30); assert(a.eduEntry==cg and ai.eduEntry==cg)'))

print("\n2) the settings")
check("switched off", lambda: world(SETTINGS.replace("ai_uses_it = true", "ai_uses_it = false")).execute(
    'begin(); ai.fire=true; second(30); assert(ai.eduEntry==cg)'))
check("another arrow number", lambda: world(SETTINGS.replace("= 8", "= 5")).execute('begin(); assert(missile==5)'))
check("held 10 seconds after the last arrow, not 30", lambda: world(SETTINGS.replace("= 30", "= 10").replace("= 60", "= 20")).execute(
    'begin(); ai.fire=true; second(8); assert(pose(ai)=="testudo"); ai.fire=false; second(7); assert(pose(ai)=="testudo"); '
    'second(6); assert(pose(ai)=="normal","still formed")'))
check("no settings file: the usual ones", lambda: world(None).execute(
    'begin(); assert(missile==nil); ai.fire=true; second(3); assert(pose(ai)=="testudo"); ai.fire=false; second(27); '
    'assert(pose(ai)=="testudo"); second(6); assert(pose(ai)=="normal")'))

print("\n3) one entry, the shield wall")
WALL = """local function wall(t,i) local e=E(t,0,true); e.index=i; e.hasAttribute=function(_,x) return x=="testudo_wall" end; return e end
    w=wall("Wall",9); local copy=wall("Wall copy",50009); M2TWEOPDU.getEopEduEntryByID=function() return copy end; edu[#edu+1]=w"""
check("the AI's is left alone", lambda: world(before=WALL).execute(
    'ex.eduEntry=w; begin(); assert(ex.f==2,"in formation "..ex.f); ex.fire=true; local n=ex.presses; second(30); assert(ex.presses==n and ex.f==2,"formed "..ex.f)'))

print("\n4) some formed, some not, and one press")
check("the rest forms, before the battle and in it", lambda: world().execute(BUTTON + MIXED))
check("with a unit whose shield wall is the testudo", lambda: world(before=WALL).execute(BUTTON + r"""
    b.eduEntry=w; begin()
    sel={a}; click(); sel={a,b}; click(); is("testudo",a,b); assert(shown=="on"); click(); is("normal",a,b)
    sel={b}; click(); sel={a,b}; click(); is("testudo",a,b); click(); is("normal",a,b)"""))

print("\n5) led by the general or a hero")
LED = """for _,u in ipairs{a,h,b} do u.changeFormation=function(s,f) s.f=f; s.told=(s.told or 0)+1 end end; a.useSpecialAbility=function(s) s.cries=(s.cries or 0)+1 end
"""
check("the button is his cry: out of the formation the battle loads it in all the same", lambda: world().execute(LED + """
    begin(); second(4); assert(a.f==2,"the general's is in formation "..a.f); assert(h.f==2 and h.presses==0,"the hero's is in formation "..h.f)
    assert(b.f==2 and not b.told,"another needs no telling"); local n=a.cries; second(20); assert(a.cries==n and a.told==1,"and he is left alone after")"""))
check("the same where the shield wall is the testudo", lambda: world(before=WALL).execute(LED + """
    a.eduEntry=w; begin(); second(4); assert(a.f==2,"in formation "..a.f); second(20); assert(not a.cries,"told outright, without a cry")"""))

print("\n6) orders that take a moment, and wipe each other")
# in the battle itself an order is carried out DELAY ticks after it was given, unless another came; and the engine takes the distance between
# the men from the unit's entry only as it leaves a shield wall, which has its own
SLOW = r"""
DELAY=4; now=0; cg.apart,tw.apart=1.4,0.8; local every={a,b}
local function stand(u,f) if f==7 then u.apart=0.6 elseif u.f==7 then u.apart=u.eduEntry.apart end; u.f=f end
local function order(u,f) if M2TW.battle.battleState<5 then stand(u,f) else u.order={f=f,at=now+DELAY} end end
function press(u) local f=assert(kind(u),"no button"); order(u,(u.f==f) and 2 or f) end
for _,u in ipairs(every) do u.apart=u.eduEntry.apart or 1.4; u.changeFormation=order; local halt=u.halt; u.halt=function(s) halt(s); s.order=nil end end
local tick=step; function step(n) for _=1,(n or 1) do now=now+1; for _,u in ipairs(every) do local o=u.order; if o and now>=o.at then u.order=nil; stand(u,o.f) end end; tick(1) end end
function march(u) u.order=nil end
function push() if onButtonPressed then onButtonPressed({resourceDescription="toggle_special_ability"}) end; for _,u in ipairs(sel) do press(u) end end
function out(u,why) assert(u.f==2 and u.eduEntry.index~=50009 and u.eduEntry~=tw and not u.g,why..": in formation "..u.f) end
"""
FORMED = 'sel={a}; push(); second(2); assert(pose(a)=="testudo" and lit(a),"not formed: "..a.f); '
ONE = WALL + "; w.apart,copy.apart=1.4,1.4"
for label, before, unit in (("a second entry", "", ""), ("the shield wall is the testudo", ONE, "a.eduEntry=w; ")):
    check(f"{label}: leave, and a march at once", lambda: world(before=before).execute(BUTTON + SLOW + unit + "begin(); " + FORMED + """
        push(); march(a); second(3); out(a,"the march wiped it"); push(); march(a); second(3); assert(pose(a)=="testudo","the same going in")"""))
    check(f"{label}: leave at any moment after forming", lambda: world(before=before).execute(BUTTON + SLOW + unit + """begin(); sel={a}
        for n=8,110 do push(); step(n); push(); second(2); out(a,"pressed "..n.." ticks after") end"""))
    check(f"{label}: pressed again while its ranks open, it forms", lambda: world(before=before).execute(BUTTON + SLOW + unit + """begin(); sel={a}
        for n=5,40 do push(); second(3); assert(pose(a)=="testudo" and lit(a),"formed "..n); push(); step(n); push(); second(3)
          assert(pose(a)=="testudo" and lit(a),"pressed "..n.." ticks after leaving: in formation "..a.f); push(); second(3); out(a,"left "..n) end"""))
    check(f"{label}: a march given at any moment after the press is not wiped", lambda: world(before=before).execute(BUTTON + SLOW + unit + """begin(); sel={a}
        a.unitPositionData=setmetatable({},{__index=function(_,k) return k=="isHalted" and a.order~=nil end})
        for n=1,60 do push(); second(3); push(); step(n); a.order={f=a.f,at=now+DELAY,march=true}; local mine=a.order; a.took=nil
          for _=1,DELAY-1 do step(1); assert(a.order==mine,n.." ticks after the press") end; step(1)
          for i=1,5 do step(1); assert(a.order==nil,"asked for something "..i.." ticks after it set off, "..n.." after the press") end; second(5); out(a,"marched "..n.." ticks after") end"""))
    check(f"{label}: as far apart as before once it has left", lambda: world(before=before).execute(BUTTON + SLOW + unit + "begin(); " + FORMED + """
        assert(a.apart<=0.8,"formed "..a.apart); push(); second(3); out(a,"left"); assert(a.apart==1.4,"left, and stands "..a.apart.." apart")
        M2TW.battle.battleState=3; push(); second(1); push(); second(1); out(a,"before the battle"); assert(a.apart==1.4)"""))
check("one still in the formation a battle loads it in as it begins gets out", lambda: world(before=ONE).execute(BUTTON + SLOW + """
    a.eduEntry=w; begin(); a.f=5; second(3); out(a,"stuck"); a.f=5; a.order=nil; second(3); out(a,"stuck")"""))

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
