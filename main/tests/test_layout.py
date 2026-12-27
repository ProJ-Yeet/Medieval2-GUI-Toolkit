"""The layout at every interface size - Phase 90.

The sweep itself (every screen at 1280, 1600 and 1920 px times 60, 80, 100 and
125%, and 375 px at 100%) is a browser measurement, recorded in ROADMAP.md
under Phase 90. What is held here is what keeps it true in the source:

    1  no breakpoint is a media query: each is a container query on the body,
       which measures the page as zoomed, not the window
    2  the Minor Files tab strip is one row that scrolls in itself, with the
       file's path on a line of its own, outside it
    3  the "+ New ..." buttons sit in a row, the size of their labels
    4  the list and the record stack at one shared width, and the filters go
       above the list on a page that narrow

    python -m tests.test_layout
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests import _webtext  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S))

print("\n1) breakpoints that see the page")
check("no @media (max-width) left: Settings' zoom is invisible to one",
      not re.search(r"@media\s*\(\s*max-width", css))
n = len(re.findall(r"@container page \(max-width:", css))
check(f"every breakpoint is a container query on the page ({n})", n >= 13)
check("and the body is that container", "body{container:page/inline-size}" in css)

print("\n2) the tab strip")
check("the strip scrolls sideways inside itself",
      re.search(r"\.mftabs\{overflow-x:auto", css) is not None)
check("and a tab keeps its width and its one line",
      ".mftab{flex:0 0 auto;white-space:nowrap}" in css)
core = _webtext.read(ROOT / "web" / "js" / "core.js")
body = core[core.index("function minorTabsHtml"):core.index("function mfTabsReveal")]
check("the path is its own line, after the strip closes, not inside it",
      body.index("</div>${note?") < body.index('class="mfpath'))

print("\n3) the action buttons")
for f in ("traits", "ancillaries", "guilds", "minorfiles"):
    src = _webtext.read(ROOT / "web" / "js" / f"{f}.js")
    bare = [m.start() for m in re.finditer(r'<button class="trnew"', src)
            if 'class="trnewrow"' not in src[max(0, m.start() - 200):m.start()]
            and "margin:4px 4px 0 0" not in src[m.start():m.start() + 120]]
    check(f"{f}.js: every + New button is in a row of its own size", not bare)
check("the row does not stretch them", ".trnewrow .trnew{flex:0 0 auto}" in css)

print("\n4) stacking")
check("list and record stack at one width for every screen built on them",
      re.search(r"@container page \(max-width:760px\)\{\s*\.trwrap\{flex-direction:column", css)
      is not None)
check("the filters go above the list on a narrow page",
      re.search(r"@container page \(max-width:600px\)\{\s*\.layout\{flex-direction:column", css)
      is not None)
check("a wide table scrolls in its own box", ".smxtab{display:block;max-width:100%;overflow-x:auto}" in css)

print("\n5) 96b: the campaign map's two layout faults")
check("the pin banner is hidden when no pin waits, not an empty green box",
      ".cmpin[hidden]{display:none}" in css)
# the bar (50) and the trail (30) above it, the page's 16px foot below: 96,
# and 16 with the bar folded. 12px more was the empty band under the map.
check("the map's workspace reaches the page's foot, with no band under it",
      "height:calc(calc(100vh / var(--uiz)) - 96px)" in css
      and "body.topshut .cmworkspace,body.topshut .cmwrap{height:calc(calc(100vh / var(--uiz)) - 16px)}" in css)

print("\n== every window size, from a small laptop to 4K (2026-12-25) ==")
check("a strip too long for the page goes on in a second row", re.search(r"\.mftabs\{[^}]*flex-wrap:wrap\}", css) is not None)
forgets = [d for d in re.findall(r"[\w-]+:[^;{}\n]*\d+v[hw][^;{}\n]*", css) if "--uiz" not in d]
check(f"no height or width in the page forgets the interface size {forgets[:3]}", not forgets)
js = {f: (ROOT / "web" / "js" / f"{f}.js").read_text(encoding="utf-8") for f in ("core", "settings", "armview", "armanim", "editor")}
check("until a size is picked, a window as wide as a 4K screen is drawn at 150%",
      "ui_scale)||(innerWidth>=3000?150:100)" in js["core"] and "p===uiScaleNow()" in js["settings"])
check("the Armory's tools start folded where the window is too short for them and the view",
      "armory_foot_shut ?? globalThis.innerHeight < 760" in js["armview"])
check("and so does its animations window, which would cover the model",
      "{open: !(globalThis.innerHeight < 760)," in js["armanim"])

print("\n== opened things: units, buildings, the Armory and its dialogs (2026-12-25) ==")
# a flex or grid column that names a scroller lets it shrink to nothing: whatever
# has to stay readable says flex:none, and the list beside it gives way instead
check("the 3D column's window buttons stay on its bar, whatever else stands there",
      'class="edprevwhat"' in js["editor"] and re.search(r"\.edprevwhat\{flex:1 1 0;min-width:0;[^}]*flex-wrap:wrap", css) is not None)
check("on a low window a dialog's list gives way, not its tabs or the box written in",
      ".armimp>.mftabs,.armimp>textarea{flex:none}" in css)
half = re.search(r"@container page \(max-width:1100px\)\{\s*\.armgrid\{height:auto.*?\n  \}", css, re.S)
check("half a screen: the Armory's model stands above its two panels, folded sides or not",
      half is not None and "order:-1" in half.group(0)
      and all(f".armgrid{side}{{grid-template-columns:" in half.group(0) for side in (".lshut", ".rshut", ".lshut.rshut")))
check("the UV editor's sheet takes the height its view has", ".armuvpanel>#armUvCanvas{flex:0 1 460px" in css)
check("cards on one row are counted by the form's width, which the 3D column cuts",
      re.search(r"\.gfpair\{[^}]*repeat\(auto-fit,", css) is not None)
check("and no field is wider than its card", ".gfpart input,.gfpart select{max-width:100%}" in css)
check("the map stacked over its panel has the page's height, not the window's, with its bar at the foot",
      re.search(r"@container page \(max-width:1000px\)\{\s*\.cmworkspace,body\.topshut \.cmworkspace\{height:auto;min-height:0\}"
                r"\s*\.cmworkspacehead\{position:sticky;bottom:-16px", css) is not None)
card = re.search(r"\.cm3card\{([^}]*)\}", css).group(1)
check("the map's 3D card stands at the foot, off the toolbar and its 3D button", "bottom:38px" in card and "top:" not in card)
check("the city and castle comparison goes on two lines where one is too long",
      re.search(r"@container page \(max-width:1100px\)\{\s*\.vcrow\{flex-wrap:wrap\}", css) is not None)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
core = (ROOT / "web" / "js" / "core.js").read_text(encoding="utf-8")
check("a dialog's remembered size is held to the window at the interface size, and kept without it",
      "Math.min(s.w,window.innerWidth/z-24)" in core and "Math.min(s.h,window.innerHeight/z-24)" in core and "w:Math.round(r.width/z),h:Math.round(r.height/z)" in core)

print("ALL PASSED" if all(ok) else "SOME FAILED")
sys.exit(0 if all(ok) else 1)
