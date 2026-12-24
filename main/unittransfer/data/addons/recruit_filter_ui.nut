// The buttons and the cards of the Recruitment Filter add-on (script/modules/recruit_filter.nut).
let { sw, sh, flex, Picture } = require("daRg")
let { px, Behaviors, Watched, hud } = require("ui.lib")
let { label, button, colours } = require("ui.forms")
let ui = require("game.ui")

const COLS = 11
const EVERY = 10                         // frames between two reads of the list

return function(ctl) {
    let shown = Watched(false)
    let kind = Watched("")               // "" is everything
    let page = Watched(0)
    let kinds = Watched([])
    let cards = Watched([])              // what the kind leaves of the list
    let grid = Watched([0, 0, 0, 0])     // where the game draws its own cards
    let all = { list = [], key = "", town = "" }
    local frame = 0

    let rows = (ctl.cards + COLS - 1) / COLS
    let keyOf = @(list) ";".join(list.map(@(c) c.index + ":" + c.name + ":" + c.left))
    let pages = @() (cards.get().len() + ctl.cards - 1) / ctl.cards
    // the game's own list is enough while nothing is picked and all of it fits
    let covers = @() kind.get() != "" || all.list.len() > ctl.cards

    function pick(k) {
        kind.set(k)
        page.set(0)
        cards.set(all.list.filter(@(c) k == "" || c.kind == k))
    }
    function read(s) {
        let list = ctl.read(s)
        let key = keyOf(list)
        if (key == all.key && s.name == all.town) {
            return
        }
        let same = s.name == all.town
        all.list = list
        all.key = key
        all.town = s.name
        kinds.set(ctl.offered(list))
        let was = page.get()
        pick(same && kinds.get().indexof(kind.get()) != null ? kind.get() : "")
        if (same && was < pages()) {
            page.set(was)
        }
    }
    function sync() {
        let s = ctl.settlement()
        let g = s == null ? null : ui.element("available_training_options")
        if (g == null) {
            if (shown.get()) {
                shown.set(false)
                all.town = ""
                all.key = ""
            }
            return {}
        }
        let r = [g.screenX, g.screenY, g.screenWidth, g.screenHeight]
        let was = grid.get()
        if (r[0] != was[0] || r[1] != was[1] || r[2] != was[2] || r[3] != was[3]) {
            grid.set(r)
        }
        frame += 1
        if (!shown.get() || frame % EVERY == 0) {
            read(s)
        }
        if (!shown.get()) {
            shown.set(true)
        }
        return {}
    }
    function card(c, x, y, w, h) {
        let empty = c.left != null && c.left < 1
        let tip = c.name + "\nCost: " + c.cost + "   Turns: " + c.turns + "   Men: " + c.men + (empty ? "\nNone left: more come over the next turns" : "")
        return {
            pos = [x, y]
            size = [w, h]
            behavior = Behaviors.Button
            onHover = @(on) hud.tooltip(on ? tip : "")
            onClick = function(...) {
                if (!empty && !ctl.recruit(c)) {
                    hud.tooltip("Cannot be recruited now: money, or the queue is full")
                }
            }
            children = [
                c.picture == null ? label(c.name) : { rendObj = ROBJ_IMAGE, image = Picture(c.picture), size = flex(), color = empty ? 0xFF5A5A5A : 0xFFFFFFFF }
                c.left == null ? null : label("" + c.left, { hplace = ALIGN_RIGHT })
            ]
        }
    }
    function cover() {
        let r = grid.get()
        let w = r[2] / COLS
        let h = r[3] / rows
        let first = page.get() * ctl.cards
        let list = cards.get().slice(first, first + ctl.cards < cards.get().len() ? first + ctl.cards : cards.get().len())
        return {
            watch = [grid, cards, page]
            pos = [r[0], r[1]]
            size = [r[2], r[3]]
            rendObj = ROBJ_SOLID
            color = colours.bg
            stopMouse = true
            children = list.map(@(c, i) card(c, (i % COLS) * w, (i / COLS) * h, w, h))
        }
    }
    // beside the scroll: over the cards it would lie on the tabs
    function bar() {
        let r = grid.get()
        let left = ui.element("own_settlement_info_scroll")?.screenX ?? (r[0] - px(80))
        let row = []
        if (kinds.get().len() > 0) {
            row.append(button(kind.get() == "" ? "[ All ]" : "All", @() pick("")))
            foreach (k in kinds.get()) {
                let name = k
                row.append(button(kind.get() == name ? "[ " + name + " ]" : name, @() pick(name)))
            }
        }
        if (covers() && pages() > 1) {
            row.append({ flow = FLOW_HORIZONTAL, gap = px(4), valign = ALIGN_CENTER, children = [
                button("<", @() page.set(page.get() > 0 ? page.get() - 1 : 0))
                label((page.get() + 1) + " / " + pages())
                button(">", @() page.set(page.get() + 1 < pages() ? page.get() + 1 : page.get()))
            ] })
        }
        return {
            watch = [grid, kinds, kind, cards, page]
            pos = [left - px(136), r[1]]
            size = [px(132), SIZE_TO_CONTENT]
            flow = FLOW_VERTICAL
            gap = px(4)
            halign = ALIGN_RIGHT
            stopMouse = true
            children = row
        }
    }
    return @() {
        watch = [shown, kind, cards]
        size = [sw(100), sh(100)]
        children = [
            { behavior = Behaviors.RtPropUpdate, update = sync }
            shown.get() && covers() ? cover : null
            shown.get() ? bar : null
        ]
    }
}
