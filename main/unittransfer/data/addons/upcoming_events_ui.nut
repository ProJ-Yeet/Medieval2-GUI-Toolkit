// The window of the Upcoming Events add-on (script/modules/upcoming_events.nut).
let { sw, sh } = require("daRg")
let { px, Behaviors, Watched, hud } = require("ui.lib")
let { window, label, button, colours } = require("ui.forms")

return function(ctl) {
    let open = Watched(false)
    let now = Watched(null)
    let onMap = Watched(false)
    let place = Watched([px(20), px(244)])

    function sync() {
        let t = ::battle.current() == null ? ctl.now() : null
        if ((t != null) != onMap.get()) {
            onMap.set(t != null)
        }
        if (t?.into != now.get()?.into) {
            now.set(t)
        }
        return {}
    }
    let row = @(e) {
        flow = FLOW_HORIZONTAL
        gap = px(10)
        children = [
            label(e.when, { size = [px(190), SIZE_TO_CONTENT] })
            label("" + e.year, { size = [px(50), SIZE_TO_CONTENT], color = colours.dim })
            label(e.title)
        ]
    }
    function list() {
        let t = now.get()
        if (t == null) {
            return { watch = now }
        }
        let rows = ctl.next(t).map(row)
        if (rows.len() == 0) {
            rows.append(label("Nothing more on the calendar.", { color = colours.dim }))
        } else if (ctl.more(t) > 0) {
            rows.append(label("... and " + ctl.more(t) + " more after that", { color = colours.dim }))
        }
        return { watch = now, flow = FLOW_VERTICAL, gap = px(6), children = rows }
    }
    let panel = window({ title = "Upcoming events", pos = place, width = px(560), children = [list], onClose = @() open.set(false) })
    // under the advisor
    let opener = button("Events", @() open.set(!open.get()), {
        pos = [px(20), px(210)]
        onHover = @(on) hud.tooltip(on ? "The next events of this campaign" : "")
    })
    return @() {
        watch = [onMap, open]
        size = [sw(100), sh(100)]
        children = [
            { behavior = Behaviors.RtPropUpdate, update = sync }
            onMap.get() ? opener : null
            onMap.get() && open.get() ? panel : null
        ]
    }
}
