// The window of the Unit Upgrades add-on (script/modules/unit_upgrade.nut).
let { sw, sh } = require("daRg")
let { px, Behaviors, Watched } = require("ui.lib")
let { window, label, button, colours } = require("ui.forms")

return function(ctl) {
    let shown = Watched(null)            // the offer on the open card
    let said = Watched("")
    let place = Watched([px(40), px(320)])
    local seen = 0

    function sync() {
        let u = ctl.unit()
        let id = u == null ? 0 : u.id
        if (id != seen) {
            seen = id
            said.set("")
        }
        let o = u == null ? null : ctl.offer(u)
        let was = shown.get()
        if ((o == null) != (was == null) || (o != null && (o.from != was.from || o.money != was.money || o.experience != was.experience))) {
            shown.set(o)
        }
        return {}
    }
    function offer() {
        let o = shown.get()
        if (o == null) {
            return { watch = [shown, said] }
        }
        let no = ctl.refusal(o)
        return {
            watch = [shown, said]
            flow = FLOW_VERTICAL
            gap = px(6)
            children = [
                label(o.from + "  ->  " + o.to)
                label("Costs " + o.price + ", you have " + o.money)
                label("Loses " + o.loses + " experience, keeps its name and equipment", { color = colours.dim })
                no == "" ? button("Upgrade", @() said.set(ctl.upgrade())) : label(no, { color = colours.warn })
                said.get() == "" ? null : label(said.get(), { color = colours.warn })
            ]
        }
    }
    let panel = window({ title = "Upgrade this unit", pos = place, width = px(400), children = [offer], onClose = null })
    return @() {
        watch = shown
        size = [sw(100), sh(100)]
        children = [
            { behavior = Behaviors.RtPropUpdate, update = sync }
            shown.get() == null ? null : panel
        ]
    }
}
