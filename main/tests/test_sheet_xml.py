"""M2EX's own form of the interface sheets, ``ui/*.sd.xml``: read, added to, and
written where the mod's ``descr_caps_ex.txt`` says the game looks."""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp                                             # noqa: E402
from unittransfer import cardart, factionclone as fc, menusheets, spritesheet as ss   # noqa: E402
from unittransfer.mod import Mod                                             # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


XML = ('<?xml version="1.0"?>\r\n<sprite_definitions version="7">\r\n'
       '  <!-- <sprite name="OLD" x="0" y="0" w="1" h="1"/> -->\r\n'
       '  <page file="stratpage_01.tga" w="512" h="256">\r\n'
       '    <sprite name="FACTION_LOGO_ENGLAND" x="4" y="8" w="32" h="40" alpha="1"/>\r\n'
       '    <sprite name="POINTER" x="0" y="0" w="16" h="16" alpha="0" cursor="1" hotspot_x="3" hotspot_y="-2"/>\r\n'
       '  </page>\r\n'
       '  <page file="stratpage_02.tga" w="64" h="64">\r\n'
       '    <sprite name="LAST" x="1" y="2" w="3" h="4" alpha="1"/>\r\n'
       '  </page>\r\n</sprite_definitions>\r\n').encode()


def binary(pages, sprites):
    s = lambda b: struct.pack("<I", len(b)) + b
    out = struct.pack("<3I", 6, len(pages), len(sprites))
    for n, w, h in pages:
        out += s(n.encode()) + struct.pack("<B3I", 0, w, h, 0)
    for n, *box in sprites:
        out += s(n.encode()) + struct.pack("<5hBB2h", *box, 1, 0, 0, 0)
    return out


SD = binary([("stratpage_01.tga", 512, 256)], [("FACTION_LOGO_ENGLAND", 0, 4, 35, 8, 47)])

print("\n1) the sheet")
sheet = ss.parse(XML)
check("pages and sprites, a commented one left out",
      sheet.pages == ["stratpage_01.tga", "stratpage_02.tga"] and sheet.names() == ["FACTION_LOGO_ENGLAND", "POINTER", "LAST"])
e = sheet.find("FACTION_LOGO_ENGLAND")
check("a box is left, right, top and bottom as in the other form, the last pixels", (e.page, e.left, e.right, e.top, e.bottom) == (0, 4, 35, 8, 47))
check("...and its sixteen bytes are the ones the other form has", e.raw == ss.parse(SD).sprites[0].raw)
check("a cursor keeps its hotspot", struct.unpack("<BB2h", sheet.find("POINTER").raw[10:]) == (0, 1, 3, -2))

more = ss.add_alias(XML, "FACTION_LOGO_NEW", "FACTION_LOGO_ENGLAND")
line = b'    <sprite name="FACTION_LOGO_NEW" x="4" y="8" w="32" h="40" alpha="1"/>\r\n'
check("a second name is one line, every other byte as it was", more.replace(line, b"", 1) == XML and line in more)
check("...drawing the same", ss.parse(more).find("FACTION_LOGO_NEW").raw == e.raw)
new = ss.add_page_sprite(XML, "FACTION_LOGO_ROMA", "roma.tga", ss.Page(0, 64, 128),
                         ss.Sprite("x", 0, 0, 39, 0, 89, struct.pack("<5hBB2h", 0, 0, 39, 0, 89, 1, 0, 0, 0)))
s = ss.parse(new)
check("a page of its own goes last, so nothing before it moves",
      s.pages == sheet.pages + ["roma.tga"] and s.names() == sheet.names() + ["FACTION_LOGO_ROMA"]
      and (s.page_meta[-1].width, s.page_meta[-1].height) == (64, 128) and s.sprites[-1].bottom == 89 and b'w="40" h="90"' in new
      and new.startswith(XML[:XML.rindex(b"</sprite_definitions>")]))
for bad, why in ((lambda: ss.add_alias(XML, "LAST", "POINTER"), "a name that is there"),
                 (lambda: ss.add_alias(XML, "N", "NOBODY"), "a picture that is not"),
                 (lambda: ss.parse(XML.replace(b'version="7"', b'version="6"')), "another version"),
                 (lambda: ss.parse(b"<root><version>6</version></root>"), "a modder's dump the game does not read")):
    try:
        bad()
        check(f"refused: {why}", False)
    except ss.SheetError:
        check(f"refused: {why}", True)

print("\n2) which file the game reads")


def make(caps, files):
    root = Path(_tmp.mkdtemp(prefix="ut_sdxml_")) / "M"
    (root / "data/ui").mkdir(parents=True)
    if caps:
        (root / "data/descr_caps_ex.txt").write_text(caps)
    for rel, raw in files.items():
        (root / "data" / rel).write_bytes(raw)
    return Mod(root)


S, X = "ui/strategy.sd", "ui/strategy.sd.xml"
both = {S: SD, X: XML}
for caps, files, want, why in (("sprite_format xml\n", both, X, "xml where the mod says so"),
                               ("; sprite_format xml\nsprite_format  sd\n", both, S, "a line behind a semicolon counts for nothing"),
                               ("", both, S, "the .sd otherwise"),
                               ("", {X: XML}, X, "the .xml when there is no .sd")):
    m = make(caps, files)
    check(why, ss.file_of(m.data, S) == want and ss.read_game(m, S).names() == ss.parse(files[want]).names()
          and ss.read(m.data, S).names() == ss.parse(files[want]).names())
m = make("sprite_format xml\n", both)
check("the card maker and the menu pictures read it too",
      cardart.find_sprite(m, "LAST") == ("stratpage_02.tga", (1, 2, 3, 4))
      and any(x["name"] == "LAST" for r in menusheets.overview(m)["sheets"] for x in r["sprites"]))

print("\n3) a new faction's shield")
edits, values, _ = fc.own_logos(m.data, {"logo_index": "FACTION_LOGO_ENGLAND"}, "roma")
got = {e.rel: e.data for e in edits}
check("is written in the file the game reads, and in the other one the mod keeps",
      set(got) == {S, X} and all(ss.parse(b).find("FACTION_LOGO_ROMA") for b in got.values())
      and values["logo_index"] == "FACTION_LOGO_ROMA")

print("\n4) the installed sheets")
real = _realmod.mods(required=False)
seen = 0
for f in ([*real.glob("*/data/ui/*.sd.xml"), *(real.parent / "data/ui").glob("*.sd.xml")] if real and real.is_dir() else []):
    if b"<sprite_definitions" not in f.read_bytes()[:2000]:
        continue                         # a modder's dump of the .sd: the game reads the .sd itself
    try:
        x = ss.parse(f.read_bytes())
    except ss.SheetError as err:
        check(f"{f.parent.parent.parent.name}/{f.name} parses ({err})", False)
        continue
    seen += 1
    first = x.sprites[0].name
    check(f"{f.parent.parent.parent.name}/{f.name}: {len(x.sprites)} sprites on {len(x.pages)} pages, an alias undone is the file it was",
          ss.add_alias(f.read_bytes(), "UT_NEW", first).count(b"UT_NEW") == 1)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
