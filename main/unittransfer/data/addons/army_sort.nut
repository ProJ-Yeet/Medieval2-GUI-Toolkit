// ============================================================================
// Army Sort - an army's cards in the same order every time you select it, or a
// settlement: its garrison. By what a unit fights with, then by its name. For
// any mod on M2EX (Medieval II).
//
// Install: put this file in   <the game's folder>\script\modules\
//
// Named generals stay where they are (the game pins them). Only your own land
// armies are sorted, on the campaign map, and never around a battle. Nothing
// is written into the mod's files or the saved game.
//
// After M2EX Total Mod's army_sort by bambaryla-mods (MIT); there a tool works
// the kinds out beforehand, here the script asks the game.
// Log lines start with "[ASORT]".
// ============================================================================

local PREFIX = "[ASORT] "

local AS_ENABLED = true
local AS_ORDER = ["spear", "spearwall", "halberd", "sword1h", "twohand", "archer", "crossbow", "gun", "heavy_cav", "light_cav", "missile_cav", "artillery"]
local AS_FIXED = []                  // "a unit's type = its kind", where the script guesses wrong

let { strip } = require("string")

const AS_MOVES = 90                  // give up on an army after so many moves

local as_job = null                  // { army, moves }: the army being sorted
local as_prebattle = false           // the pre-battle scroll is open
let as_kinds = {}                    // unit type name -> its kind, found once

function as_has(text, words) {
    foreach (w in words) {
        if (text.indexof(w) != null) {
            return true
        }
    }
    return false
}

// What a man holds, by the name of the skeleton he fights with; null when it does not say.
function as_melee(skeleton) {
    if (as_has(skeleton, ["pike"])) {
        return "spearwall"
    }
    if (as_has(skeleton, ["halberd", "poleaxe"])) {
        return "halberd"
    }
    if (as_has(skeleton, ["2h"])) {
        return "twohand"
    }
    if (as_has(skeleton, ["spear", "lance"])) {
        return "spear"
    }
    if (as_has(skeleton, ["sword", "mace", "axe", "hammer", "knife", "club", "dagger", "flail"])) {
        return "sword1h"
    }
    return null
}

// The kind of a unit type; "" for ships and what does not fight, which keep their place.
function as_kind_of(t) {
    foreach (line in AS_FIXED) {
        let parts = line.split("=")
        if (parts.len() == 2 && strip(parts[0]) == t.name) {
            return strip(parts[1])
        }
    }
    let C = ::Enum.UnitCategory
    let cat = t.category
    if (cat == C.ship || cat == C.nonCombatant) {
        return ""
    }
    if (cat != C.infantry && cat != C.cavalry) {
        return "artillery"
    }
    let shoots = t.isMissile(0) == true
    if (cat == C.cavalry) {
        return shoots ? "missile_cav" : t.unitClass == ::Enum.UnitClass.heavy ? "heavy_cav" : "light_cav"
    }
    let first = (t.primaryAnim ?? "").tolower()
    let second = (t.secondaryAnim ?? "").tolower()
    // javelin men go by what they draw afterwards
    let throws = as_has(first, ["javelin", "pilum"])
    if (shoots && !throws) {
        let shot = (t.projectileName(0) ?? "").tolower()
        if (as_has(shot, ["bullet", "musket", "arquebus", "naphtha"]) || as_has(first, ["musket", "arquebus", "handgun"])) {
            return "gun"
        }
        return as_has(shot, ["bolt"]) || as_has(first, ["crossbow"]) ? "crossbow" : "archer"
    }
    let held = as_melee(throws && second != "" ? second : first)
    if (held != null) {
        return held
    }
    return (t.spearBonus(0) ?? 0) > 0 || t.unitClass == ::Enum.UnitClass.spearmen ? "spear" : "sword1h"
}

function as_rank(t) {
    if (t == null) {
        return 99
    }
    if (!(t.name in as_kinds)) {
        as_kinds[t.name] <- as_kind_of(t)
    }
    return AS_ORDER.indexof(as_kinds[t.name]) ?? 99
}

// Moving units while a battle is pending or being settled can crash the game.
function as_battle(army) {
    return as_prebattle || ::battle.current() != null || army.inBattle || (army.battleOutcome ?? 0) != 0 || army.battleFinished
}

// One move towards the order; true when it is reached. The game carries a move out later, so there is one a tick.
function as_step(army) {
    let units = []
    let slots = []
    for (local k = 0; k < (army.unitCount ?? 0); k++) {
        let u = army.unit(k)
        if (u == null || u.general != null) {
            continue
        }
        slots.append(k)
        units.append({ unit = u, at = k, id = u.id, rank = as_rank(u.type), name = u.type?.displayName ?? "" })
    }
    let want = clone units
    want.sort(@(a, b) a.rank <=> b.rank || a.name <=> b.name || a.at <=> b.at)
    foreach (i, w in want) {
        if (w.id != units[i].id) {
            army.moveUnit(w.unit, slots[i])
            return false
        }
    }
    return true
}

function as_selected(army) {
    if (!AS_ENABLED || army == null || !army.valid || army.isNavy == true || (army.unitCount ?? 0) < 2) {
        return
    }
    if (army.faction?.id == ::game.localFaction()?.id) {
        as_job = { army = army, moves = 0 }
    }
}

function as_card(name) {
    try {
        return require("game.ui").cardManager()?[name]
    } catch (err) {
        return null
    }
}

::events.on("CharacterSelected", function(e) {
    let who = e?.character ?? as_card("selectedCharacter")
    as_selected(who?.bodyguard?.army ?? who?.army)
})

::events.on("SettlementSelected", function(e) {
    let where = e?.settlement ?? as_card("selectedSettlement")
    as_selected(where?.army)
})

::events.on("campaignTick", function(...) {
    if (as_job == null) {
        return
    }
    let job = as_job
    try {
        if (!job.army.valid) {
            as_job = null
        } else if (!as_battle(job.army)) {
            job.moves += 1
            if (job.moves > AS_MOVES || as_step(job.army)) {
                as_job = null
            }
        }
    } catch (err) {
        println(PREFIX + "stopped: " + err)
        as_job = null
    }
})

::events.on("PreBattlePanelOpen", function(...) { as_prebattle = true })
::events.on("PostBattle", function(...) { as_prebattle = false })
::events.on("PreBattleWithdrawal", function(...) { as_prebattle = false })
::events.on("FactionTurnStart", function(...) { as_prebattle = false })
::events.on("unloadCampaign", function(...) {
    as_job = null
    as_prebattle = false
})

println(PREFIX + "Army Sort loaded")
