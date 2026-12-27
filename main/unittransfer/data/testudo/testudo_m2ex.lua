-- Testudo on an M2EX whose engine has it as an ability of its own: attribute "testudo" and "square, phalanx" in export_descr_unit.txt.
-- Put here by the Medieval 2 GUI Toolkit.
-- This only draws the pictures of its two buttons, over those the engine gives them; the windows take no clicks.
local PHALANX = 5                              -- formationType
local pictures = {}

local function picture(name)
    if pictures[name] == nil then
        local _, _, img = M2TWEOP.loadTexture(M2TWEOP.getModPath() .. "\\eopData\\images\\" .. name .. ".png")
        pictures[name] = img or false
    end
    return pictures[name]
end

local function over(button, name)
    local at, img = gameSTDUI.getUiElement(button), picture(name)
    if not img or not at or at.xSize < 8 or at.ySize < 8 then return end
    local screen = ImGui.GetIO().DisplaySize   -- the game counts in 1024 x 768, whatever the screen
    local kx, ky = screen.x / 1024, screen.y / 768
    ImGui.SetNextWindowPos(at.xPos * kx, at.yPos * ky)
    ImGui.SetNextWindowSize(at.xSize * kx, at.ySize * ky)
    ImGui.PushStyleVar(ImGuiStyleVar.WindowPadding, 0, 0)
    ImGui.PushStyleVar(ImGuiStyleVar.WindowBorderSize, 0)
    ImGui.Begin(button .. "_picture", true, bit.bor(ImGuiWindowFlags.NoDecoration, ImGuiWindowFlags.NoBackground, ImGuiWindowFlags.NoInputs))
    ImGui.Image(img, at.xSize * kx, at.ySize * ky)
    ImGui.End()
    ImGui.PopStyleVar(2)
end

local function buttons()
    local state = M2TW.battle.battleState
    if state == 0 or state >= 6 then return end
    local cards, formed, sides = M2TW.uiCardManager, true, true
    if cards.selectedUnitCardsCount == 0 then return end
    for i = 0, cards.selectedUnitCardsCount - 1 do
        local un = cards:getSelectedUnitCard(i)
        if not un or not un.eduEntry or not un.eduEntry:hasAttribute("testudo") then return end
        local ability = un.character and un.character.ability
        if ability ~= nil and ability ~= "" then return end      -- the button is his hero's
        formed = formed and un:getFormation() == PHALANX
        sides = sides and un:hasBattleProperty(unitBattleProperties.fireAtWill)
    end
    over("toggle_special_ability", formed and "testudo_on" or "testudo_off")
    if formed then over("toggle_fire_at_will", sides and "sides_on" or "sides_off") end      -- there is none out of it
end

local old, told = draw, false
function draw(...)
    local r
    if old then r = old(...) end
    local ok, err = pcall(buttons)
    if not ok and not told then told = true; M2TWEOP.logGame("testudo buttons: " .. tostring(err)) end
    return r
end
