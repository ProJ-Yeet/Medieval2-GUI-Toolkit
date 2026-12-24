// ============================================================================
// Recruiting for Forts - with one of your forts selected, a button opens the
// recruitment of your nearest settlement. What you queue there marches to the
// fort when it is trained: its own cost, turns and queue, as always. For any
// mod on M2EX (Medieval II).
//
// The orders are kept in the saved game. A unit whose place in the queue is
// cancelled loses its order; one that cannot set out stays in the garrison.
//
// After M2EX Total Mod's fort recruitment by bambaryla-mods (MIT); there a new
// captain is raised for them, here the trained units themselves walk.
// Log lines start with "[FORT]".
// ============================================================================

local PREFIX = "[FORT] "

local FR_ENABLED = true
local FR_WAIT = 180                  // frames the button waits for the recruitment panel to open

let fr_ctl = {}
local fr_session = null              // { x, y, town, before, seen, wait }: recruiting for a fort now
local fr_trained = []                // { unit, x, y }: to set out on the next tick

// The orders of the campaign: settlement name -> [[unit type index, x, y], ...].
function fr_orders() {
    if (!("fortRecruit" in ::persistent)) {
        ::persistent.fortRecruit <- { orders = {} }
    }
    return ::persistent.fortRecruit.orders
}

function fr_towns() {
    let f = ::game.localFaction()
    let out = []
    for (local i = 0; i < (f?.settlementCount ?? 0); i++) {
        let s = f.settlement(i)
        if (s != null) {
            out.append(s)
        }
    }
    return out
}

function fr_town(name) {
    foreach (s in fr_towns()) {
        if (s.name == name) {
            return s
        }
    }
    return null
}

function fr_far(s, x, y) {
    return (s.tileX - x) * (s.tileX - x) + (s.tileY - y) * (s.tileY - y)
}

function fr_nearest(x, y) {
    local best = null
    foreach (s in fr_towns()) {
        if (best == null || fr_far(s, x, y) < fr_far(best, x, y)) {
            best = s
        }
    }
    return best
}

// How many of each unit type a settlement has in its queue.
function fr_queue(s) {
    let out = {}
    for (local i = 0; i < (s.recruitmentQueueCount ?? 0); i++) {
        let t = s.queuedRecruitment(i)?.unitType?.index
        if (t != null) {
            out[t] <- (out?[t] ?? 0) + 1
        }
    }
    return out
}

// The player's fort that is selected and the settlement that would recruit for it, or null.
fr_ctl.fort <- function() {
    let fort = require("game.ui").cardManager()?.selectedFort
    if (fort == null || fort.owner?.id != ::game.localFaction()?.id) {
        return null
    }
    let s = fr_nearest(fort.x, fort.y)
    return s == null ? null : { x = fort.x, y = fort.y, town = s.displayName ?? s.name, name = s.name }
}

fr_ctl.open <- function(fort) {
    let s = fr_town(fort.name)
    if (s == null) {
        return
    }
    fr_session = { x = fort.x, y = fort.y, town = s.name, before = fr_queue(s), seen = false, wait = FR_WAIT }
    let ui = require("game.ui")
    let tab = ui.element("settlement_info_recruitment_tab")
    if (tab == null || ui.settlementScroll()?.settlement?.name != s.name) {
        ui.showRecruitment(s)
    } else if (!tab.selected) {          // asking for a scroll that is open closes it
        tab.press()
    }
}

function fr_close() {
    let was = fr_session
    fr_session = null
    let s = fr_town(was.town)
    if (s == null) {
        return
    }
    let orders = fr_orders()
    local added = 0
    foreach (t, n in fr_queue(s)) {
        for (local k = was.before?[t] ?? 0; k < n; k++) {
            if (!(was.town in orders)) {
                orders[was.town] <- []
            }
            orders[was.town].append([t, was.x, was.y])
            added += 1
        }
    }
    println(PREFIX + was.town + ": " + added + " queued for the fort at " + was.x + "," + was.y)
}

// Every frame: whether the panel opened for a fort is still up; the words to show while it is.
fr_ctl.sync <- function() {
    if (fr_session == null) {
        return ""
    }
    let ui = require("game.ui")
    let tab = ui.element("settlement_info_recruitment_tab")
    if (tab != null && tab.selected && ui.settlementScroll()?.settlement?.name == fr_session.town) {
        fr_session.seen = true
        return "What you queue now marches to the fort when it is trained"
    }
    fr_session.wait -= 1
    if (fr_session.seen || fr_session.wait <= 0) {
        fr_close()
    }
    return ""
}

::events.on("UnitTrained", function(e) {
    if (e?.unit == null || e?.settlement == null || e.settlement.owner?.id != ::game.localFaction()?.id) {
        return
    }
    let list = fr_orders()?[e.settlement.name] ?? []
    let at = list.findindex(@(o) o[0] == e.unit.type?.index)
    if (at != null) {
        fr_trained.append({ unit = e.unit, x = list[at][1], y = list[at][2] })
        list.remove(at)
    }
})

// The units trained for one fort leave their garrison together. The order to walk there lasts over the turns.
::events.on("campaignTick", function(...) {
    if (fr_trained.len() == 0) {
        return
    }
    let batch = fr_trained
    fr_trained = []
    let groups = {}
    foreach (t in batch) {
        if (t.unit.valid && t.unit.army != null) {
            let key = t.unit.army.index + "|" + t.x + "|" + t.y
            if (!(key in groups)) {
                groups[key] <- { units = [], x = t.x, y = t.y }
            }
            groups[key].units.append(t.unit)
        }
    }
    foreach (g in groups) {
        local gone = null
        try {
            gone = ::game.localFaction().splitArmy(g.units, g.x, g.y)
        } catch (err) {
            println(PREFIX + "the game refused: " + err)
        }
        println(PREFIX + g.units.len() + (gone == null ? " stay in the garrison: they cannot set out" : " set out for " + g.x + "," + g.y))
    }
})

// An order whose unit is no longer in the queue is dropped.
::events.on("FactionTurnEnd", function(e) {
    if (e?.faction?.id != ::game.localFaction()?.id) {
        return
    }
    foreach (name, list in fr_orders()) {
        let s = fr_town(name)
        let left = s == null ? {} : fr_queue(s)
        let kept = list.filter(function(o) {
            if ((left?[o[0]] ?? 0) < 1) {
                return false
            }
            left[o[0]] -= 1
            return true
        })
        list.clear()
        list.extend(kept)
    }
})

::events.on("unloadCampaign", function(...) {
    fr_session = null
    fr_trained = []
})

if (FR_ENABLED) {
    if (!("uiTools" in getroottable())) {
        ::uiTools <- {}
    }
    ::uiTools.fortRecruit <- { module = "ui.fort_recruit_ui", layer = "under", ctl = fr_ctl }
    require("game.ui").hud.keepScene(true)
}
println(PREFIX + "Recruiting for Forts loaded")
