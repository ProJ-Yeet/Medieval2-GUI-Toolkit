// ============================================================================
// Unit Upgrades - a seasoned unit becomes the next unit of its line, for money.
// Open a unit's info card: when it has a next unit, a window beside it offers
// the change. Name and equipment are kept, some experience is lost, and no men
// are added. For any mod on M2EX (Medieval II).
//
// After M2EX Total Mod's unit upgrades by bambaryla-mods (MIT).
// Log lines start with "[UPGRADE]".
// ============================================================================

local PREFIX = "[UPGRADE] "

local UU_ENABLED = true
local UU_LINES = []                  // "a unit's type > the type it becomes", one for each step
local UU_PRICE = 2.0                 // times what the new unit costs to recruit
local UU_EXPERIENCE = 4              // the chevrons a unit needs, 0 to 9
local UU_LOSS = 2                    // the chevrons it loses

let { strip } = require("string")

let uu_next = {}
foreach (line in UU_LINES) {
    let parts = line.split(">")
    if (parts.len() == 2) {
        uu_next[strip(parts[0])] <- strip(parts[1])
    }
}

let uu_ctl = {}

// The unit on the open info card, when it is ours, no general's bodyguard, and has a next unit; else null.
uu_ctl.unit <- function() {
    let u = require("game.ui").unitScroll()?.unit
    if (u == null || !u.valid || u.isGeneralUnit || u.general != null) {
        return null
    }
    if (u.army?.faction?.id != ::game.localFaction()?.id || !((u.type?.name ?? "") in uu_next)) {
        return null
    }
    return ::units.get(uu_next[u.type.name]) == null ? null : u
}

uu_ctl.offer <- function(u) {
    let to = ::units.get(uu_next[u.type.name])
    return { from = u.type.displayName, to = to.displayName, type = to, price = (to.recruitCost * UU_PRICE + 0.5).tointeger(),
             experience = u.experience ?? 0, needs = UU_EXPERIENCE, loses = UU_LOSS, money = u.army.faction.money }
}

// Why it cannot be done now, or "".
uu_ctl.refusal <- function(o) {
    if (o.experience < o.needs) {
        return "Needs experience " + o.needs + ", it has " + o.experience
    }
    return o.money < o.price ? "Not enough money" : ""
}

uu_ctl.upgrade <- function() {
    let u = uu_ctl.unit()
    if (u == null) {
        return "That unit is gone"
    }
    let o = uu_ctl.offer(u)
    let no = uu_ctl.refusal(o)
    if (no != "") {
        return no
    }
    let men = u.soldiers
    let faction = u.army.faction
    u.type = o.type
    if (u.type?.name != o.type.name) {
        return "The game refused the change"
    }
    if (u.soldiers > men) {
        u.soldiers = men                 // an upgrade is no reinforcement
    }
    u.experience = o.experience > o.loses ? o.experience - o.loses : 0
    faction.money = faction.money - o.price
    u.showInfoScroll()                   // closes the open card, which still shows the old unit
    println(PREFIX + o.from + " became " + o.to + " for " + o.price)
    return ""
}

if (UU_ENABLED && uu_next.len() > 0) {
    if (!("uiTools" in getroottable())) {
        ::uiTools <- {}
    }
    ::uiTools.unitUpgrade <- { module = "ui.unit_upgrade_ui", ctl = uu_ctl }
    require("game.ui").hud.keepScene(true)
}
println(PREFIX + "Unit Upgrades loaded, " + uu_next.len() + " steps")
