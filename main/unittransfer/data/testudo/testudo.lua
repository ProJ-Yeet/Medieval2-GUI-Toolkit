-- Testudo: a special formation of its own, for any unit with the attribute "testudo" in export_descr_unit.txt.
-- Put here by the Medieval 2 GUI Toolkit. What it lets you set is in the file beside this one, testudo_settings.lua.
--
-- Such a unit is written with "square, shield_wall", whose button is the one used, and has a second entry, its name + " Testudo",
-- written with "square, phalanx": the engine gives a brace pose by rank to every man whose unit type can form a phalanx, and the
-- testudo is made of those poses. The button puts the unit on the second entry, in that formation and with guard mode held on;
-- pressed again, back on its own. The button's text says Testudo for these units only.
-- A battle gives men the spears that hold those poses as it loads, only if their own entry can form a phalanx: so it can
-- outside battles, and cannot during one.
local ATTRIBUTE, SUFFIX = "testudo", " Testudo"
local WALL = "testudo_wall"                    -- instead of ATTRIBUTE: one entry only, whose shield wall is the testudo
local BULWARK = "iron_bulwark"                 -- a second attribute, of units whose testudo goes by the name of Iron Bulwark
local found, SET = pcall(require, ((...) or "testudo") .. "_settings")
if not found or type(SET) ~= "table" then SET = {} end
SET.names = SET.names or {}                    -- by unit type: what its button says
local SQUARE, PHALANX, SHIELD_WALL = 2, 5, 7   -- formationType
local CONFLICT, FINISHED = 5, 6                -- battleState: the battle itself; the victory scroll, and all after it
local TEXT = {
    ["Special Ability: Shield wall"] = "Special Ability: Testudo",
    ["Special Ability: Spearwall formation"] = "Special Ability: Testudo",
    ["Disable Special Ability: Remove from shield wall formation"] = "Disable Special Ability: Leave the Testudo",
    ["Disable Special Ability: Stop spearwall formation"] = "Disable Special Ability: Leave the Testudo",
}
local single                      -- entries with the attribute WALL, by index
local COPY = 50000                -- the script's own copy of one of them, whose type can form a phalanx, has its index and this added; its name is another
local inWall, leaving = {}, {}    -- of those units, by unit ID: formed; on the way out of the phalanx a battle puts them in as it loads
local formed, own                 -- entries by unit type: own type -> second entry, second type -> own entry
local active = false              -- between a battle's start and its end
local looks, tries = 0, 0         -- since a unit was last put on its second entry
local fought, settled = 0, false  -- ticks of the battle itself, the first few counted; and whether they are over
local fresh = {}                  -- by unit ID: ticks since the button put a unit in testudo during the battle
local tidied = 0                  -- times units were taken out of the phalanx a battle puts them in as it loads

local function load()
    if formed then return true end
    local num = M2TWEOPDU.getEduEntryNum()
    if not num or num == 0 then return false end
    local f, o, w = {}, {}, {}
    for i = 0, num - 1 do
        local entry = M2TWEOPDU.getEduEntry(i)
        if entry and entry:hasAttribute(WALL) then w[entry.index] = entry end
        if entry and entry:hasAttribute(ATTRIBUTE) then
            local second = M2TWEOPDU.getEduEntryByType(entry.eduType .. SUFFIX)
            if second then f[entry.eduType], o[second.eduType] = second, entry end
        end
    end
    formed, own, single = f, o, w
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

local function each(func)
    local battle = M2TW.battle
    for s = 1, battle.sidesNum do
        local side = battle.sides[s]
        for a = 0, side.battleArmyNum - 1 do
            local bArmy = side:getBattleArmy(a)
            local army = bArmy and bArmy.army
            if army then
                for u = 0, army.numOfUnits - 1 do
                    local un = army:getUnit(u)
                    if isTestudoUnit(un) and not hasHero(un) then func(un, un.eduEntry.eduType) end
                end
            end
        end
    end
end

local function start()
    if active or not load() then return end
    active = true
    canForm(true)
    looks, tidied, fought, settled, fresh, inWall, leaving = 0, 0, 0, false, {}, {}, {}
    -- what a formation adds against missiles is one number for every unit in that formation
    if next(single) and M2TWEOP.setShieldWallMissileDefense then M2TWEOP.setShieldWallMissileDefense(SET.shield_wall_missiles or 8) end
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
local function settle(un)
    if free(un) then un:halt() end
end

-- The same can happen in the battle, most of all when the button is pressed again soon after: the men stand about "reforming" until halted.
-- So a unit is halted a second after the button and twice more, unless it has had another order by then.
local function settleFresh(un)
    local n = fresh[un.ID]
    if not n then return end
    n = n + 1
    if n > 90 or not free(un) then n = nil elseif n == 15 or n == 45 or n == 90 then un:halt() end
    fresh[un.ID] = n
end

-- The second entry's own ability is the phalanx, so using it puts the unit in one: the button then shows it as on, and a press as off.
-- It is asked for again if it did not take, a few times only, as an order clears the ones the unit has.
local function form(un)
    tries = tries + 1
    un:useSpecialAbility(false)
    say("form", "try " .. tries .. ", formation now " .. un:getFormation())
end

-- A unit with one entry in the unit file. In a shield wall with guard mode on the engine gives the first rank, the second and those behind
-- the poses of a testudo, if the unit's type can form a phalanx. That goes for every unit of a type, so the one that is formed, and no other,
-- is put on the script's copy of its entry, which can.
local function lookAtWall(un, index, placing, settling)
    local f, id = un:getFormation(), un.ID
    if f == PHALANX or (f == SHIELD_WALL and leaving[id]) then
        leaving[id] = f == PHALANX or nil      -- its button puts it in the wall, and once more out of it
        un:useSpecialAbility(false)
        return
    end
    if f == SHIELD_WALL then
        un:setBattleProperty(unitBattleProperties.guardMode, true)
        if not inWall[id] then
            inWall[id] = true
            local copy = M2TWEOPDU.getEopEduEntryByID(COPY + index)
            if copy then
                setPhalanx(copy, true)
                un.eduEntry = copy
            else say("wall", "no copy of entry " .. index) end
            say("wall", "formed, formation " .. f)
            if placing then settle(un) else fresh[id] = 1 end
        elseif settling then settle(un)
        else settleFresh(un) end
    elseif inWall[id] then
        inWall[id], fresh[id] = nil, nil
        un.eduEntry = single[index]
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
    each(function(un, t)
        local index = oneEntry(un)
        if index then return lookAtWall(un, index, placing, settling) end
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
        elseif own[t] then
            un:setBattleProperty(unitBattleProperties.guardMode, true)
            if settling then settle(un) else settleFresh(un) end
            if f == SHIELD_WALL and looks % 10 == 0 and tries < 5 then form(un) end
        end
    end)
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

-- the button's own picture, over the one the engine gives it: that of a shield wall when off and of a spear wall when on, which other units
-- have too. The window takes no clicks, so the button under it works as ever.
local BUTTON, pictures = "toggle_special_ability", nil
local function button()
    if not active or not selected() then return end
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
    local cards, on = M2TW.uiCardManager, true
    for i = 0, cards.selectedUnitCardsCount - 1 do
        local un = cards:getSelectedUnitCard(i)
        if hasHero(un) then return end
        local t = un.eduEntry.eduType
        on = on and (own[t] ~= nil or (oneEntry(un) ~= nil and un:getFormation() == SHIELD_WALL))
    end
    local img = pictures[on and "on" or "off"]
    if not img then return end
    local screen = ImGui.GetIO().DisplaySize       -- the game counts in 1024 x 768, whatever the screen
    local kx, ky = screen.x / 1024, screen.y / 768
    ImGui.SetNextWindowPos(at.xPos * kx, at.yPos * ky)
    ImGui.SetNextWindowSize(at.xSize * kx, at.ySize * ky)
    ImGui.PushStyleVar(ImGuiStyleVar.WindowPadding, 0, 0)
    ImGui.PushStyleVar(ImGuiStyleVar.WindowBorderSize, 0)
    ImGui.Begin("testudo_button", true, bit.bor(ImGuiWindowFlags.NoDecoration, ImGuiWindowFlags.NoBackground, ImGuiWindowFlags.NoInputs))
    ImGui.Image(img, at.xSize * kx, at.ySize * ky)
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
after("onBattleTick", look)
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
                if ok and ours then return string.sub(text, 1, i - 1) .. string.gsub(to, "Testudo", ours) .. string.sub(text, j + 1) end
            end
        end
    end
    return text
end
