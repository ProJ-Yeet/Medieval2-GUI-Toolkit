-- Testudo: a special formation of its own, for any unit with the attribute "testudo" in export_descr_unit.txt.
-- Put here by the Medieval 2 GUI Toolkit. What it lets you set is in the file beside this one, testudo_settings.lua.
--
-- Such a unit is written with "square, shield_wall", whose button is the one used, and has a second entry, its name + " Testudo",
-- written with "square, phalanx": the engine gives a brace pose by rank to every man whose unit type can form a phalanx, and the
-- testudo is made of those poses. The button puts the unit on the second entry, in that formation and with guard mode held on;
-- pressed again, back on its own. The button's text says Testudo for these units only.
-- With the attribute "testudo_shield" on the second entry the unit is left in its shield wall while formed, and only the entry can form a
-- phalanx: one that could form a shield wall would march with every shield before it and no roof.
-- A battle gives men the spears that hold those poses as it loads, only if their own entry can form a phalanx: so it can
-- outside battles, and cannot during one.
local ATTRIBUTE, SUFFIX = "testudo", " Testudo"
local WALL = "testudo_wall"                    -- instead of ATTRIBUTE: one entry only, whose shield wall is the testudo
local STAYS = "testudo_shield"                 -- on a second entry: formed, the unit stays in its shield wall
local BULWARK = "iron_bulwark"                 -- a second attribute, of units whose testudo goes by the name of Iron Bulwark
local found, SET = pcall(require, ((...) or "testudo") .. "_settings")
if not found or type(SET) ~= "table" then SET = {} end
SET.names = SET.names or {}                    -- by unit type: what its button says
local SQUARE, PHALANX, SHIELD_WALL = 2, 5, 7   -- formationType
local CONFLICT, FINISHED = 5, 6                -- battleState: the battle itself; the victory scroll, and all after it
local LEAVE = "Disable Special Ability: Leave the Testudo"
local TEXT = {
    ["Special Ability: Shield wall"] = "Special Ability: Testudo",
    ["Special Ability: Spearwall formation"] = "Special Ability: Testudo",
    ["Disable Special Ability: Remove from shield wall formation"] = LEAVE,
    ["Disable Special Ability: Stop spearwall formation"] = LEAVE,
}
local single                      -- entries with the attribute WALL, by index
local COPY = 50000                -- the script's own copy of one of them, whose type can form a phalanx, has its index and this added; its name is another
local inWall, leaving = {}, {}    -- of those units, by unit ID: formed; on the way out of the phalanx a battle puts them in as it loads
local formed, own                 -- entries by unit type: own type -> second entry, second type -> own entry
local stays                       -- by second type: whether it has the attribute STAYS
local active = false              -- between a battle's start and its end
local looks, tries = 0, 0         -- since a unit was last put on its second entry
local fought, settled = 0, false  -- ticks of the battle itself, the first few counted; and whether they are over
local fresh = {}                  -- by unit ID: ticks since the button put a unit in testudo during the battle
local want = {}                   -- by unit ID: what the player's last press asked for, until it is so
local opening = {}                -- by unit ID: ticks since a unit left the testudo and has to open its ranks again
local tidied = 0                  -- times units were taken out of the phalanx a battle puts them in as it loads

local minds, ticks = {}, 0        -- the AI's units, by unit ID: what think() remembers of each; and ticks of the battle itself

local function load()
    if formed then return true end
    local num = M2TWEOPDU.getEduEntryNum()
    if not num or num == 0 then return false end
    local f, o, w, s = {}, {}, {}, {}
    for i = 0, num - 1 do
        local entry = M2TWEOPDU.getEduEntry(i)
        if entry and entry:hasAttribute(WALL) then w[entry.index] = entry end
        if entry and entry:hasAttribute(ATTRIBUTE) then
            local second = M2TWEOPDU.getEduEntryByType(entry.eduType .. SUFFIX)
            if second then
                f[entry.eduType], o[second.eduType] = second, entry
                if second:hasAttribute(STAYS) then s[second.eduType] = true end
            end
        end
    end
    formed, own, single, stays = f, o, w, s
    for index in pairs(w) do
        if not M2TWEOPDU.getEopEduEntryByID(COPY + index) then
            local copy = M2TWEOPDU.addEopEduEntryFromEDUID(index, COPY + index)
            if copy then
                for faction = 0, 30 do copy:setOwnership(faction, false) end     -- nobody recruits it
            end
        end
    end
    return true
end

local MOVING = 6                               -- unitStatus: idle, hiding, taunting, celebrating, ready and reforming come before it

local function setPhalanx(entry, on)  -- a number in M2TWEOP, true or false in M2EX
    local v = on and 1 or 0
    if type(entry.canPhalanx) == "boolean" then v = on and true or false end
    if entry.canPhalanx ~= v then entry.canPhalanx = v end
end

local function canForm(on)
    for _, entry in pairs(own) do setPhalanx(entry, on) end
    for _, entry in pairs(single) do setPhalanx(entry, on) end
end

-- the index in the unit file of a unit with one entry, whether it is on that or on the script's copy; nil for other units
local function oneEntry(un)
    local index = un.eduEntry.index
    if not index then return nil end
    if index >= COPY then index = index - COPY end
    return single[index] and index or nil
end

local function isTestudoUnit(un)
    local t = un and un.eduEntry and un.eduEntry.eduType
    return t and (formed[t] or own[t] or oneEntry(un)) and true or false
end

-- a hero's ability has the button of the unit he leads, and would be what is used: such a unit is left alone
local function hasHero(un)
    local ability = un.character and un.character.ability
    return ability ~= nil and ability ~= ""
end

local function each(func, heroes)
    local battle = M2TW.battle
    for s = 1, battle.sidesNum do
        local side = battle.sides[s]
        for a = 0, side.battleArmyNum - 1 do
            local bArmy = side:getBattleArmy(a)
            local army = bArmy and bArmy.army
            if army then
                for u = 0, army.numOfUnits - 1 do
                    local un = army:getUnit(u)
                    if isTestudoUnit(un) and (heroes or not hasHero(un)) then func(un, un.eduEntry.eduType) end
                end
            end
        end
    end
end

local function start()
    if active or not load() then return end
    active = true
    canForm(true)
    looks, tidied, fought, settled, fresh, inWall, leaving, opening, want = 0, 0, 0, false, {}, {}, {}, {}, {}
    minds, ticks = {}, 0
    -- what a formation adds against missiles is one number for every unit in that formation
    if (next(single) or next(stays)) and M2TWEOP.setShieldWallMissileDefense then M2TWEOP.setShieldWallMissileDefense(SET.shield_wall_missiles or 8) end
    if next(own) and SET.phalanx_missiles and M2TWEOP.setPhalanxMissileDefense then M2TWEOP.setPhalanxMissileDefense(SET.phalanx_missiles) end
    each(function(un, t)
        local index = oneEntry(un)
        if own[t] then un.eduEntry = own[t] elseif index then un.eduEntry = single[index] end
    end)
    canForm(false)
end

local function finish(unitsThere)
    if not active then return end
    active = false
    canForm(true)
    if unitsThere then each(function(un, t)
        local index = oneEntry(un)
        if own[t] then un.eduEntry = own[t] elseif index then un.eduEntry = single[index] end
    end) end
end

local function say(name, err)
    if M2TWEOP and M2TWEOP.logGame then M2TWEOP.logGame("testudo " .. name .. ": " .. tostring(err)) end
end

-- A unit put in testudo while the armies are placed stands at ease until it has an order, so it is given one to halt.
-- Never to a unit that is doing something else already.
local function free(un)
    return un:getActionStatusInt() < MOVING
end
-- A unit that stands takes about 0.3 s to act on an order, and another one given in that time, by the player or from here, wipes it. The
-- game says so by calling the unit halted for that long. One that comes just after it has set off makes it forget where to. So nothing is
-- asked of a unit here until it has been quiet for half a second.
local QUIET = 8
local calm = {}                   -- by unit ID: ticks since it last had an order waiting
local function waiting(un)
    local at = un.unitPositionData
    return at ~= nil and at.isHalted == true
end
local function quiet(un)
    return not waiting(un) and (calm[un.ID] or QUIET) >= QUIET
end
local function settle(un)
    if free(un) and not waiting(un) then un:halt() end
end

-- The same can happen in the battle, most of all when the button is pressed again soon after: the men stand about "reforming" until halted.
-- So a unit is halted a second after the button and twice more, unless it has had another order by then.
local function settleFresh(un)
    local n = fresh[un.ID]
    if not n or want[un.ID] then return end
    n = n + 1
    if n > 90 or not free(un) then n = nil elseif n == 15 or n == 45 or n == 90 then settle(un) end
    fresh[un.ID] = n
end

-- The second entry's own ability is the phalanx, so using it puts the unit in one: the button then shows it as on, and a press as off.
-- It is asked for again if it did not take, a few times only, as an order clears the ones the unit has.
local function form(un)
    tries = tries + 1
    un:useSpecialAbility(false)
    say("form", "try " .. tries .. ", formation now " .. un:getFormation())
end

local function inTestudo(un)
    return own[un.eduEntry.eduType] ~= nil or (un:getFormation() == SHIELD_WALL and not opening[un.ID])
end

-- An order given right after the button (a march, a halt, all those given while the game is paused) wipes the press: the unit stayed in
-- testudo, or out of it. So the press is noted, and made again until it is done.
local function insist(un)
    local w = want[un.ID]
    if not w or leaving[un.ID] then return end     -- on its way out already
    if inTestudo(un) == w.on or w.tries > 8 then want[un.ID] = nil return end
    w.n = w.n + 1
    if w.n < QUIET or not quiet(un) then return end
    w.n, w.tries = 0, w.tries + 1
    un:useSpecialAbility(false)
end

-- A unit whose shield wall is the testudo. In a shield wall with guard mode on the engine gives the first rank, the second and those behind
-- the poses of a testudo, if the unit's type can form a phalanx. That goes for every unit of a type, so the one that is formed, and no other,
-- is put on another entry, which can: its second one, or the script's copy if it has only one in the unit file.
local function lookAtWall(un, plain, copy, placing, settling)
    local f, id = un:getFormation(), un.ID
    if f == PHALANX then                       -- a battle loads it in one, and the button of a second entry puts it in one: told to leave it.
        local n = leaving[id] or 0             -- not at every tick, as each order wipes the one before
        if n % 8 == 0 and not waiting(un) then un:changeFormation(SQUARE) end
        leaving[id] = n + 1
        return
    end
    leaving[id] = nil
    if f == SHIELD_WALL then
        un:setBattleProperty(unitBattleProperties.guardMode, true)
        if not inWall[id] then
            inWall[id] = true
            if copy then
                setPhalanx(copy, true)
                un.eduEntry = copy
            else say("wall", "no copy of " .. plain.eduType) end
            say("wall", "formed, formation " .. f)
            if placing then settle(un) else fresh[id] = 1 end
        elseif settling then settle(un)
        else settleFresh(un) end
    elseif inWall[id] then
        inWall[id], fresh[id] = nil, nil
        un.eduEntry = plain
        un:setBattleProperty(unitBattleProperties.guardMode, false)
    end
end

local function look()
    if not active then return end
    looks = looks + 1
    local tidy = tidied < 3 and looks % 10 == 1
    if tidy then tidied = tidied + 1 end
    local placing = M2TW.battle.battleState < CONFLICT
    if not placing and fought < 15 then fought = fought + 1 end
    local settling = not placing and not settled and (fought == 1 or fought == 15)
    if fought == 15 then settled = true end
    -- a unit led by a hero or by the general has his ability on the button, so it is told outright to leave the phalanx it was loaded in
    if tidy then
        each(function(un, t)
            if un:getFormation() == PHALANX and (hasHero(un) or (formed[t] and not stays[formed[t].eduType] and tidied > 1)) then un:changeFormation(SQUARE) end
        end, true)
    end
    each(function(un, t)
        -- The engine takes the distance between the men from the unit file only as a unit leaves a shield wall, so one that has left the
        -- testudo is put in one for a moment: back on its own entry, it comes out of it as far apart as that says.
        calm[un.ID] = waiting(un) and 0 or (calm[un.ID] or QUIET) + 1
        local n = opening[un.ID]
        if n and want[un.ID] and want[un.ID].on then n, opening[un.ID] = nil, nil end      -- it is to form again
        if n and (placing or quiet(un)) then
            if un:getFormation() == SHIELD_WALL then
                n = math.min(n, 0) - 1         -- below nothing: ticks in it, and done as soon as it is out
                if placing or n % QUIET == 0 then un:changeFormation(SQUARE) end
            elseif n < 0 or n > 60 then n = nil
            else
                n = n + 1
                if placing or n % QUIET == 0 then un:changeFormation(SHIELD_WALL) end
            end
            opening[un.ID] = n
        end
        if opening[un.ID] then return end
        insist(un)
        local index = oneEntry(un)
        if index then return lookAtWall(un, single[index], M2TWEOPDU.getEopEduEntryByID(COPY + index), placing, settling) end
        local second = formed[t] or un.eduEntry
        if stays[second.eduType] then return lookAtWall(un, own[second.eduType], second, placing, settling) end
        local f = un:getFormation()
        if tidy and formed[t] and f == PHALANX then
            un.eduEntry = formed[t]
            un:useSpecialAbility(false)
            un.eduEntry = own[formed[t].eduType]
            f = un:getFormation()
        end
        if formed[t] and f == SHIELD_WALL then
            un.eduEntry = formed[t]
            un:setBattleProperty(unitBattleProperties.guardMode, true)
            looks, tries = 0, 0
            form(un)
            if placing then settle(un) else fresh[un.ID] = 1 end
        elseif own[t] and f == SQUARE then
            un.eduEntry = own[t]
            un:setBattleProperty(unitBattleProperties.guardMode, false)
            fresh[un.ID] = nil
            opening[un.ID] = 1
        elseif own[t] then
            un:setBattleProperty(unitBattleProperties.guardMode, true)
            if settling then settle(un) else settleFresh(un) end
            if f == SHIELD_WALL and looks % 10 == 0 and tries < 5 and not want[un.ID] and not waiting(un) then form(un) end
        end
    end)
end

-- The AI never presses the button by itself, so this does it for its units, by one rule: under fire and with no enemy near, form up;
-- with an enemy near, in a fight or no longer shot at, break up. A unit that runs at its enemy, as the AI's do, is slowed to a walk while
-- it is formed and let run again after. It looks once a second. look() does the rest, as for a player.
local SECOND, BRACING = 15, 22                 -- ticks; unitStatus
local FORM_CLEAR, BREAK_NEAR = 45, 25          -- metres to the nearest enemy: on the move it forms only if he is farther than the first; it
                                               -- breaks up once he is nearer than the second, and standing it forms as long as he is not
local HOLD_LIGHT, HOLD_HEAVY = SET.hold_light or 30, SET.hold_heavy or 60   -- seconds it stays formed after the last shot: one unit shooting at it, or HEAVY and more
local HEAVY, SHOT_FROM = 3, 200                -- units; metres
local FIRING, RELOADING = 8, 9                 -- unitStatus
local REST, FEWEST = 5, 20                     -- seconds before it forms again; men it needs

-- the player's units by ID, and nil if it cannot be told who the player is: then nothing is done for anyone
local function playersUnits()
    local battle, his, known = M2TW.battle, {}, false
    for i = 0, (battle.playerArmyNum or 0) - 1 do
        local army = battle:getPlayerArmy(i)
        for u = 0, army and army.numOfUnits - 1 or -1 do
            local un = army:getUnit(u)
            if un then his[un.ID], known = true, true end
        end
    end
    return known and his or nil
end

local function isAi(army)
    local faction = army.faction
    if not faction then return false end
    return faction.isPlayerControlled == 0 or faction.isPlayerControlled == false
end

local function shotAt(un)
    local v = un:isUnderFire()
    return v ~= nil and v ~= false and v ~= 0
end

local function gone(status)
    return status == 13 or status == 18 or status == 19 or status == 21    -- routing, dead, leaving, left
end

-- How many enemy units are shooting at it. The game says "under fire" only of a unit whose blood was drawn, and under a good roof that is
-- seldom, so the archers are looked at as well: one that shoots, from no farther than bows reach, is taken to shoot at the unit nearest to it.
local function shooters(un, own_side)
    local battle, n = M2TW.battle, 0
    for s = 1, battle.sidesNum do
        local side = s ~= own_side and battle.sides[s]
        for a = 0, side and side.battleArmyNum - 1 or -1 do
            local bArmy = side:getBattleArmy(a)
            local army = bArmy and bArmy.army
            for u = 0, army and army.numOfUnits - 1 or -1 do
                local foe = army:getUnit(u)
                local status = foe and foe:getActionStatusInt()
                if status == FIRING or status == RELOADING then
                    local best, least = nil, SHOT_FROM * SHOT_FROM
                    local mine = battle.sides[own_side]
                    for b = 0, mine.battleArmyNum - 1 do
                        local theirs = mine:getBattleArmy(b)
                        theirs = theirs and theirs.army
                        for v = 0, theirs and theirs.numOfUnits - 1 or -1 do
                            local other = theirs:getUnit(v)
                            if other and not gone(other:getActionStatusInt()) then
                                local x, y = foe.battlePosX - other.battlePosX, foe.battlePosY - other.battlePosY
                                if x * x + y * y < least then best, least = other.ID, x * x + y * y end
                            end
                        end
                    end
                    if best == un.ID then n = n + 1 end
                end
            end
        end
    end
    return n
end

local function enemyWithin(un, own_side, reach)
    local battle = M2TW.battle
    for s = 1, battle.sidesNum do
        local side = s ~= own_side and battle.sides[s]
        for a = 0, side and side.battleArmyNum - 1 or -1 do
            local bArmy = side:getBattleArmy(a)
            local army = bArmy and bArmy.army
            for u = 0, army and army.numOfUnits - 1 or -1 do
                local foe = army:getUnit(u)
                local status = foe and foe:getActionStatusInt()
                if foe and not gone(status) then
                    local x, y = foe.battlePosX - un.battlePosX, foe.battlePosY - un.battlePosY
                    if x * x + y * y < reach * reach then return true end
                end
            end
        end
    end
    return false
end

local function decide(un, side, now)
    local mind = minds[un.ID]
    if not mind then mind = {shot = -1000, changed = -1000, lost = 0, hold = HOLD_LIGHT}; minds[un.ID] = mind end
    local hit, archers = shotAt(un), mind.formed and shooters(un, side) or 0
    if hit or archers > 0 then
        mind.shot = now
        mind.hold = HOLD_LIGHT + (HOLD_HEAVY - HOLD_LIGHT) * math.min(1, math.max(0, archers - 1) / (HEAVY - 1))
    end
    local on, f, status = own[un.eduEntry.eduType] ~= nil, un:getFormation(), un:getActionStatusInt()
    if mind.formed and not on and now - mind.changed > 2 then    -- the game took it out again: three times and it is left alone
        mind.formed, mind.changed, mind.lost = false, now, mind.lost + 1
    end
    local busy = (status > MOVING and status ~= BRACING) or un:isEngaged() or un:isOnWalls()
    local running = status == MOVING and un:isMovingFastSet()
    if on then
        if f == (stays[un.eduEntry.eduType] and SHIELD_WALL or PHALANX) and (busy or now - mind.shot > mind.hold or enemyWithin(un, side, BREAK_NEAR)) then
            mind.formed, mind.changed = false, now
            un:useSpecialAbility(false)
            if mind.ran then un:setMovingFastSet(true) end
            mind.ran = false
            say("AI", "broke up")
        elseif running then
            un:setMovingFastSet(false)
            mind.ran = true
        end
    elseif f ~= SHIELD_WALL and not busy and mind.lost < 3 and now - mind.shot < 2 and now - mind.changed >= REST
        and (un.siegeEngineNum or 0) == 0 and (un.soldierCountBattleMap or FEWEST) >= FEWEST and not enemyWithin(un, side, status == MOVING and FORM_CLEAR or BREAK_NEAR) then
        mind.formed, mind.changed, mind.ran = true, now, running
        if running then un:setMovingFastSet(false) end
        un:useSpecialAbility(false)
        say("AI", "formed")
    end
end

local function think()
    if not active or SET.ai_uses_it == false or M2TW.battle.battleState ~= CONFLICT then return end
    ticks = ticks + 1
    if ticks % SECOND ~= 0 then return end
    local battle, his = M2TW.battle, playersUnits()
    if not his then
        if ticks == SECOND then say("AI", "not used: the player's army was not found") end
        return
    end
    for s = 1, battle.sidesNum do
        local side = battle.sides[s]
        for a = 0, side.battleArmyNum - 1 do
            local bArmy = side:getBattleArmy(a)
            local army = bArmy and bArmy.army
            if army and isAi(army) then
                for u = 0, army.numOfUnits - 1 do
                    local un = army:getUnit(u)
                    local t = un and un.eduEntry and un.eduEntry.eduType
                    -- not one whose shield wall is the testudo (WALL): it would not get out of it again
                    if t and (formed[t] or own[t]) and not hasHero(un) and not his[un.ID] then decide(un, s, ticks / SECOND) end
                end
            end
        end
    end
end

local function drawn()
    if active then
        local state = M2TW.battle.battleState
        if state == 0 or state >= FINISHED then finish(state ~= 0)
        elseif state < CONFLICT then look() end    -- no onBattleTick while the armies are being placed
    elseif load() then
        canForm(not in_campaign_map)  -- on the campaign map their description would list a spear wall
    end
end

-- the name of what the selected units form, if all of them can
local function selected()
    local cards, name = M2TW.uiCardManager, nil
    for i = 0, cards.selectedUnitCardsCount - 1 do
        local un = cards:getSelectedUnitCard(i)
        if not isTestudoUnit(un) then return nil end
        local index = oneEntry(un)
        local entry = own[un.eduEntry.eduType] or (index and single[index]) or un.eduEntry
        local his = SET.names[entry.eduType] or (entry:hasAttribute(BULWARK) and "Iron Bulwark") or "Testudo"
        name = (name == nil or name == his) and his or "Testudo"
    end
    return name
end

local function allFormed()
    local cards = M2TW.uiCardManager
    for i = 0, cards.selectedUnitCardsCount - 1 do
        if not inTestudo(cards:getSelectedUnitCard(i)) then return false end
    end
    return cards.selectedUnitCardsCount > 0
end

-- a press of the button by a selection the engine has none for: those that are not in testudo go in, and only if all are do they come out
local function press(all)
    local cards = M2TW.uiCardManager
    for i = 0, cards.selectedUnitCardsCount - 1 do
        local un = cards:getSelectedUnitCard(i)
        if all or not inTestudo(un) then
            un:useSpecialAbility(false)
            want[un.ID] = {on = not all, n = 0, tries = 0}
        end
    end
end

-- the button's own picture, over the one the engine gives it: that of a shield wall when off and of a spear wall when on, which other units
-- have too. The window takes no clicks, so the button under it works as ever. But the engine switches it off if the selected units do not all
-- have the same ability, and one on its second entry has another than one on its own: then the window is the button.
local BUTTON, pictures = "toggle_special_ability", nil
local function button()
    if not active then return end
    local name = selected()
    if not name then return end
    if not (gameSTDUI and ImGui and M2TWEOP and M2TWEOP.loadTexture) then return end
    local at = gameSTDUI.getUiElement(BUTTON)
    if not at or at.xSize < 8 or at.ySize < 8 then return end
    if not pictures then
        pictures = {}
        for _, name in ipairs({"off", "on"}) do
            local _, _, img = M2TWEOP.loadTexture(M2TWEOP.getModPath() .. "\\eopData\\images\\testudo_" .. name .. ".png")
            pictures[name] = img
        end
        say("button", "at " .. at.xPos .. "," .. at.yPos .. " size " .. at.xSize .. "x" .. at.ySize)
    end
    local cards, on, second, first = M2TW.uiCardManager, true, false, false
    for i = 0, cards.selectedUnitCardsCount - 1 do
        local un = cards:getSelectedUnitCard(i)
        if hasHero(un) then return end
        if own[un.eduEntry.eduType] then second = true else first = true end
        on = on and inTestudo(un)
    end
    local mixed = second and first
    local img = pictures[on and "on" or "off"]
    if not img then return end
    local screen = ImGui.GetIO().DisplaySize       -- the game counts in 1024 x 768, whatever the screen
    local kx, ky = screen.x / 1024, screen.y / 768
    ImGui.SetNextWindowPos(at.xPos * kx, at.yPos * ky)
    ImGui.SetNextWindowSize(at.xSize * kx, at.ySize * ky)
    ImGui.PushStyleVar(ImGuiStyleVar.WindowPadding, 0, 0)
    ImGui.PushStyleVar(ImGuiStyleVar.WindowBorderSize, 0)
    ImGui.Begin("testudo_button", true, bit.bor(ImGuiWindowFlags.NoDecoration, ImGuiWindowFlags.NoBackground, mixed and ImGuiWindowFlags.NoNav or ImGuiWindowFlags.NoInputs))
    ImGui.Image(img, at.xSize * kx, at.ySize * ky)
    if mixed then
        if ImGui.IsItemHovered() then ImGui.SetTooltip((on and "Disable Special Ability: Leave the " or "Special Ability: ") .. name) end
        if ImGui.IsItemClicked(0) then press(on) end
    end
    ImGui.End()
    ImGui.PopStyleVar(2)
end

-- run beside the function that is there already, which runs first and as it did
local function after(name, func)
    local old = _G[name]
    _G[name] = function(...)
        local r
        if old then r = old(...) end
        local ok, err = pcall(func)
        if not ok then say(name, err) end
        return r
    end
end

after("onBattleDeploymentPhaseCommenced", start)
after("onBattleConflictPhaseCommenced", start)
-- the player's press of the button or of its key: all formed, they are to leave; else the rest is to form
local function pressed(event)
    if not active or event.resourceDescription ~= BUTTON or not selected() then return end
    local cards, on = M2TW.uiCardManager, not allFormed()
    for i = 0, cards.selectedUnitCardsCount - 1 do want[cards:getSelectedUnitCard(i).ID] = {on = on, n = 0, tries = 0} end
end
local oldPressed = onButtonPressed
function onButtonPressed(event)
    local ok, err = pcall(pressed, event)
    if not ok then say("pressed", err) end
    if oldPressed then return oldPressed(event) end
end

after("onBattleTick", look)
after("onBattleTick", think)
after("onBattleFinished", function() finish(true) end)
after("draw", drawn)
after("draw", button)

local oldTooltip = onCreateTooltip
function onCreateTooltip(text)
    local new = oldTooltip and oldTooltip(text) or nil
    if new and new ~= "" and new ~= text then return new end
    if active then
        for from, to in pairs(TEXT) do
            local i, j = string.find(text, from, 1, true)
            if i then
                local ok, ours = pcall(selected)
                -- one left in its shield wall has a phalanx it is not in, so the game calls its button off
                local told, all = pcall(allFormed)
                if told and all and string.sub(to, 1, 7) == "Special" then to = LEAVE end
                if ok and ours then return string.sub(text, 1, i - 1) .. string.gsub(to, "Testudo", ours) .. string.sub(text, j + 1) end
            end
        end
    end
    return text
end
