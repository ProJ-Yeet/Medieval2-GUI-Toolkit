// ============================================================================
// Upcoming Events - a button on the campaign map that lists the next events of
// the campaign's descr_events.txt, with the years left until each. For any mod
// on M2EX (Medieval II).
//
// The list below is filled from the mod when the add-on is put in. Put it in
// again after the campaign's events change.
//
// After M2EX Total Mod's events panel by bambaryla-mods (MIT).
// Log lines start with "[UEVENTS]".
// ============================================================================

local PREFIX = "[UEVENTS] "

local UE_ENABLED = true
local UE_SHOWN = 8                   // how many are listed at once
// "first year|last year|title": years after the campaign's start, between which the event comes
local UE_EVENTS = []

let ue_ctl = { shown = UE_SHOWN, events = [] }
foreach (line in UE_EVENTS) {
    let parts = line.split("|")
    if (parts.len() == 3) {
        ue_ctl.events.append({ from = parts[0].tointeger(), to = parts[1].tointeger(), title = parts[2] })
    }
}

// Years into the campaign, and the year it is; null with no campaign open.
ue_ctl.now <- function() {
    let c = ::game.campaign()
    if (c == null || !c.isOpen) {
        return null
    }
    return { year = c.year.tointeger(), into = (c.year - c.startYear).tointeger() }
}

// What is still to come, the nearest first: { when, year, title }.
ue_ctl.next <- function(now) {
    let left = ue_ctl.events.filter(@(e) e.to > now.into)
    left.sort(@(a, b) a.from <=> b.from || a.to <=> b.to)
    return left.slice(0, left.len() < ue_ctl.shown ? left.len() : ue_ctl.shown).map(function(e) {
        let first = e.from > now.into ? e.from - now.into : 0
        let last = e.to - now.into
        let when = last == 1 ? "next year" : first == 0 ? "within " + last + " years"
            : first == last ? "in " + first + " years" : "in " + first + " to " + last + " years"
        return { when = when, year = now.year + last, title = e.title }
    })
}
ue_ctl.more <- @(now) ue_ctl.events.filter(@(e) e.to > now.into).len() - ue_ctl.shown

if (UE_ENABLED && ue_ctl.events.len() > 0) {
    if (!("uiTools" in getroottable())) {
        ::uiTools <- {}
    }
    ::uiTools.upcomingEvents <- { module = "ui.upcoming_events_ui", layer = "under", ctl = ue_ctl }
    require("game.ui").hud.keepScene(true)
}
println(PREFIX + "Upcoming Events loaded, " + ue_ctl.events.len() + " events")
