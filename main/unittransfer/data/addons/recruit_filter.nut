// ============================================================================
// Recruitment Filter - shows one kind of unit at a time in a settlement's
// recruitment list, and pages through a list longer than the panel can show
// (the game draws 33 cards and drops the rest). For any mod on M2EX
// (Medieval II).
//
// "All" is the game's own list, untouched, unless there is more of it than fits.
// A click recruits exactly as the game's card does.
//
// After M2EX Total Mod's recruitment filter by bambaryla-mods (MIT).
// Log lines start with "[RFILTER]".
// ============================================================================

local PREFIX = "[RFILTER] "

local RF_ENABLED = true
local RF_CARDS = 33                  // the cards the game's panel has room for

let rf_ctl = { cards = RF_CARDS, kinds = ["infantry", "spearmen", "missiles", "cavalry", "horse archers", "siege", "ships", "other"] }

// The player's settlement whose recruitment tab is open, or null.
rf_ctl.settlement <- function() {
    let ui = require("game.ui")
    let tab = ui.element("settlement_info_recruitment_tab")
    let s = ui.settlementScroll()?.settlement
    if (tab == null || !tab.selected || s == null || s.owner?.id != ::game.localFaction()?.id) {
        return null
    }
    return s
}

rf_ctl.kind <- function(t) {
    let C = ::Enum.UnitCategory
    let K = ::Enum.UnitClass
    if (t == null) {
        return "other"
    }
    let shoots = t.unitClass == K.missile || t.unitClass == K.skirmish
    if (t.category == C.infantry) {
        return shoots ? "missiles" : t.unitClass == K.spearmen ? "spearmen" : "infantry"
    }
    if (t.category == C.cavalry) {
        return shoots ? "horse archers" : "cavalry"
    }
    return t.category == C.siege ? "siege" : t.category == C.ship ? "ships" : "other"
}

// Everything on offer, in the game's order.
rf_ctl.read <- function(s) {
    let left = {}
    for (local j = 0; j < (s.recruitPoolCount ?? 0); j++) {
        let p = s.recruitPool(j)
        if (p?.unitTypeIndex != null) {
            left[p.unitTypeIndex] <- (p.available ?? 0).tointeger()
        }
    }
    let out = []
    for (local i = 0; i < 400; i++) {
        let o = s.recruitmentOption(i)
        if (o == null) {
            break
        }
        let t = o?.unitType
        out.append({ index = i, kind = rf_ctl.kind(t), picture = o?.cardPath, name = t?.displayName ?? "?",
                     cost = o?.cost ?? 0, turns = o?.recruitTime ?? 0, men = o?.soldierCount ?? 0, left = left?[t?.index] })
    }
    return out
}

// The kinds this list has, in order; one alone is nothing to choose between.
rf_ctl.offered <- function(list) {
    let kinds = rf_ctl.kinds.filter(@(k) list.findindex(@(c) c.kind == k) != null)
    return kinds.len() > 1 ? kinds : []
}

rf_ctl.recruit <- function(card) {
    let s = rf_ctl.settlement()
    return s != null && s.queueRecruitmentOption(card.index) == true
}

if (RF_ENABLED) {
    if (!("uiTools" in getroottable())) {
        ::uiTools <- {}
    }
    ::uiTools.recruitFilter <- { module = "ui.recruit_filter_ui", ctl = rf_ctl }
    require("game.ui").hud.keepScene(true)
}
println(PREFIX + "Recruitment Filter loaded")
