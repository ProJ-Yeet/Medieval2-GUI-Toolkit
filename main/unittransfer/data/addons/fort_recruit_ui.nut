// The button of the Recruiting for Forts add-on (script/modules/fort_recruit.nut).
let { sw, sh } = require("daRg")
let { px, Behaviors, Watched, hud } = require("ui.lib")
let { label, button, colours } = require("ui.forms")

return function(ctl) {
    let fort = Watched(null)
    let words = Watched("")

    function sync() {
        let now = ctl.fort()
        let was = fort.get()
        if ((now == null) != (was == null) || (now != null && (now.x != was.x || now.y != was.y || now.name != was.name))) {
            fort.set(now)
        }
        let w = ctl.sync()
        if (w != words.get()) {
            words.set(w)
        }
        return {}
    }
    return @() {
        watch = [fort, words]
        size = [sw(100), sh(100)]
        children = [
            { behavior = Behaviors.RtPropUpdate, update = sync }
            fort.get() == null ? null : button("Recruit for this fort from " + fort.get().town, @() ctl.open(fort.get()), {
                hplace = ALIGN_CENTER
                pos = [0, px(80)]
                onHover = @(on) hud.tooltip(on ? "Units queued there march here when they are trained" : "")
            })
            words.get() == "" ? null : { hplace = ALIGN_CENTER, pos = [0, px(80)], rendObj = ROBJ_SOLID, color = colours.bg, padding = px(6), children = label(words.get()) }
        ]
    }
}
