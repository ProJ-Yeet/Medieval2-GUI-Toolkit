"""Add a Faction brings the faction's own shields (report R-20261220-C2105E).

Run:  python -m tests.test_factionbring_shields

Novgorod brought from Kingdoms' Teutonic campaign into a mod on the base
game's sheets had no shield on the end-turn scroll or the faction summary. The
engine finds ``logo_index`` by name in ``ui/strategy.sd`` (``small_logo_index``
in ``ui/shared.sd``); the base game's sheets have no Novgorod, and the bring
left the frame's name. What has to hold:

* **the shield comes across**: the sheet the game reads for the mod (here the
  game's own, since the mod ships none) is written into the mod with one more
  page and one more sprite, every existing page and sprite where it was;
* **the picture is the source's**: the page holds exactly the source sprite's
  box, for every culture the mod has, and its click mask is the source's bits;
* **the roster names it**, and a destination that already draws that name keeps
  its own;
* **Undo takes it all back**;
* **the editor says so** when a roster names a shield the sheet the game reads
  does not have, a packed or game sheet included.
"""
import io
import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image  # noqa: E402

from tests import _tmp  # noqa: E402
from unittransfer import config                                    # noqa: E402
from unittransfer import factionbring as fb                        # noqa: E402
from unittransfer import factions as fac                           # noqa: E402
from unittransfer import keyblock as kb                            # noqa: E402
from unittransfer import spritesheet as ss                         # noqa: E402
from unittransfer import transfer                                  # noqa: E402
from unittransfer.mod import Mod                                   # noqa: E402

cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
if config.SETTINGS_PATH.is_file():
    shutil.copy2(config.SETTINGS_PATH, cfg / "settings.json")
config.CONFIG_DIR = cfg; config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"; config.LOG_PATH = cfg / "transfers.json"

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")
    return bool(cond)


NL = chr(13) + chr(10)


def crlf(text: str) -> str:
    return NL.join(text.strip("\n").split("\n")) + NL


def pascal(b: bytes) -> bytes:
    return struct.pack("<I", len(b)) + b


def mask_of(w, h, on):
    """A page mask, bit y*w+x low bit first, as the engine reads it."""
    bits = bytearray((w * h >> 3) + 1)
    for y in range(h):
        for x in range(w):
            if on(x, y):
                i = y * w + x
                bits[i >> 3] |= 1 << (i & 7)
    return bytes(bits)


def sheet(pages, sprites) -> bytes:
    """pages: (name, w, h, mask); sprites: (name, page, l, r, t, b)."""
    out = struct.pack("<3I", 6, len(pages), len(sprites))
    for name, w, h, mask in pages:
        out += pascal(name.encode()) + b"\x00" + struct.pack("<2I", w, h) + pascal(mask)
    for name, page, left, right, top, bottom in sprites:
        out += pascal(name.encode()) + struct.pack("<5h", page, left, right, top, bottom)
        out += b"\x01\x00" + struct.pack("<2h", 0, 0)
    return out


def record(slot, logo, small):
    return f"""
faction						{slot}
culture						southern_european
religion					catholic
symbol						models_strat/symbol_{slot}.CAS
rebel_symbol				models_strat/symbol_rebels.CAS
primary_colour				red 10, green 20, blue 30
secondary_colour			red 130, green 20, blue 30
loading_logo				loading_screen/symbols/symbol128_{slot}.tga
standard_index				6
logo_index					{logo}
small_logo_index			{small}
triumph_value				5
custom_battle_availability	yes
can_sap						yes
prefers_naval_invasions		no
can_have_princess			yes
has_family_tree				yes
"""


def unit(name, own):
    return f"""
type             {name}
dictionary       {name.replace(' ', '_')}
category         infantry
class            light
soldier          spear, 40, 0, 1
ownership        {own}
"""


def write(data: Path, files):
    for rel, body in files.items():
        path = data / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(body, bytes):
            path.write_bytes(body)
        else:
            kb.write_text(path, crlf(body), "utf-16" if rel.startswith("text/") else fac.ENCODING)


def tga(im) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "TGA")
    return buf.getvalue()


tmp = Path(_tmp.mkdtemp(prefix="m2gui_shield_"))
game = tmp / "game"
(game / "packs").mkdir(parents=True)

# The base game's sheets: no aragon. Its page is a plain grey.
G_STRAT = sheet([("stratpage_01.tga", 64, 64, mask_of(64, 64, lambda x, y: True))],
                [("MAP_BUTTON", 0, 0, 16, 0, 16), ("FACTION_LOGO_SICILY", 0, 16, 48, 16, 48)])
G_SHARED = sheet([("sharedpage_01.tga", 32, 32, mask_of(32, 32, lambda x, y: True))],
                 [("OK_BUTTON", 0, 0, 8, 0, 8), ("SMALL_FACTION_LOGO_SICILY", 0, 8, 24, 8, 24)])
write(game / "data", {"ui/strategy.sd": G_STRAT, "ui/shared.sd": G_SHARED,
                      "ui/southern_european/interface/stratpage_01.tga": tga(Image.new("RGBA", (64, 64), (90, 90, 90, 255))),
                      "ui/southern_european/interface/sharedpage_01.tga": tga(Image.new("RGBA", (32, 32), (90, 90, 90, 255)))})

# The other mod: aragon's shields on a page of its own, a red box with a
# checkered mask, on a ground and mask that are something else.
def src_page(w, h, box):
    im = Image.new("RGBA", (w, h), (0, 0, 255, 255))
    l, r, t, b = box
    for y in range(t, b):
        for x in range(l, r):
            im.putpixel((x, y), (200 + (x % 7), (y * 3) % 256, 10, 255 if (x + y) % 5 else 128))
    return im


BIG, SMALL = (10, 42, 6, 40), (3, 19, 5, 21)
O_STRAT = sheet([("stratpage_01.tga", 64, 64, mask_of(64, 64, lambda x, y: False)),
                 ("stratpage_other.tga", 64, 64, mask_of(64, 64, lambda x, y: (x * y) % 3 == 0))],
                [("MAP_BUTTON", 0, 0, 16, 0, 16), ("FACTION_LOGO_ARAGON", 1) + BIG])
O_SHARED = sheet([("sharedpage_01.tga", 32, 32, mask_of(32, 32, lambda x, y: False)),
                  ("sharedpage_other.tga", 32, 32, mask_of(32, 32, lambda x, y: (x + 2 * y) % 3 == 0))],
                 [("OK_BUTTON", 0, 0, 8, 0, 8), ("SMALL_FACTION_LOGO_ARAGON", 1) + SMALL])
STRAT_PAGE, SHARED_PAGE = src_page(64, 64, BIG), src_page(32, 32, SMALL)

COMMON = {"descr_religions.txt": "religions\n{\n    catholic\n}\n",
          "descr_cultures.txt": "culture southern_european\n{\n}\nculture northern_european\n{\n}\n",
          "descr_character.txt": "type spy\nfaction sicily\nstrat_model sm_spy\n",
          "text/names.txt": "{Ruggiero}Ruggiero\n",
          "descr_names.txt": "faction: sicily\n\n\tcharacters\n\t\tRuggiero\n"}
# The shown names: Here has no expanded.txt of its own, so the game reads its
# own compiled one, as Big_Map does (R-20261220-C2105E, "this mod has no
# expanded.txt"); the other mod names aragon.
from unittransfer import stringsbin  # noqa: E402
GAME_TEXT = "{SICILY}\tSicily\n{EMT_SICILY_FACTION_DESTROYED}\tSicily is no more\n{OTHER_KEY}\tKept\n"
write(game / "data", {"text/expanded.txt.strings.bin": stringsbin.encode(stringsbin.compile_txt(crlf(GAME_TEXT)))})
# Its banners, as SSHIM's cumans: art named after another slot (aztecs), and a
# shared translucency map that names none (R-20261220-C2105E, on the SSHIM copy)
BANNERS = """<Banners>
  <FactionBanners>
    <Banner Name="main_spear" MainMesh="a.mesh">
      <Textures>
        <Texture Faction="Sicily" DiffuseMap="banners\\textures\\Faction_banner_aztecs.texture" TranslucencyMap="banners\\textures\\Faction_banner_aztecs_trans.texture"/>
      </Textures>
    </Banner>
  </FactionBanners>
  <RoyalBanners>
    <Banner Name="royal"><MeshesAndTextures>
      <MeshAndTexture Faction="Sicily" Mesh="data\\banners\\main_royal.mesh" DiffuseMap="banners\\textures\\royal_banner_aztecs.texture" TranslucencyMap="banners\\textures\\royal_banner_trans.texture"/>
    </MeshesAndTextures></Banner>
  </RoyalBanners>
</Banners>
"""
here_data = game / "mods" / "Here" / "data"
write(here_data, {**COMMON, "descr_banners_new.xml": BANNERS, "descr_sm_factions.txt": record("sicily", "FACTION_LOGO_SICILY", "SMALL_FACTION_LOGO_SICILY"),
                  "export_descr_unit.txt": unit("Sicilian Spearmen", "sicily")})
other_data = tmp / "elsewhere" / "Other" / "data"
write(other_data, {**COMMON, "descr_sm_factions.txt": record("aragon", "FACTION_LOGO_ARAGON", "SMALL_FACTION_LOGO_ARAGON"),
                   "export_descr_unit.txt": unit("Almogavars", "aragon"),
                   "banners/textures/faction_banner_aragon.texture": b"FLAG", "banners/textures/faction_banner_aragon_trans.texture": b"TRANS",
                   "banners/textures/royal_banner_aragon.texture": b"ROYAL",
                   "text/expanded.txt": "{ARAGON}\tCrown of Aragon\n{EMT_ARAGON_FACTION_DESTROYED}\tAragon is no more\n",
                   "ui/strategy.sd": O_STRAT, "ui/shared.sd": O_SHARED,
                   "ui/southern_european/interface/stratpage_other.tga": tga(STRAT_PAGE),
                   "ui/southern_european/interface/sharedpage_other.tga": tga(SHARED_PAGE)})
here, other = Mod(here_data.parent), Mod(other_data.parent)
print(f"=== {tmp} ===")
before = {p.relative_to(here.root).as_posix(): p.read_bytes() for p in Path(here.root).rglob("*") if p.is_file()}

# ---------------------------------------------------------------------------
# the plan

p = fb.plan(here, other, {"faction": "aragon", "new": "aragon", "units": False})
check("the bring plans without errors", not p.errors and p.payload()["ok"])
edits = {e.rel: e for e in p.clone.edits}
assets = {a.dst: a for a in p.clone.assets}
for rel, game_raw, want, box, srcpage, src_raw in (
        ("ui/strategy.sd", G_STRAT, "FACTION_LOGO_ARAGON", BIG, STRAT_PAGE, O_STRAT),
        ("ui/shared.sd", G_SHARED, "SMALL_FACTION_LOGO_ARAGON", SMALL, SHARED_PAGE, O_SHARED)):
    e = edits.get(rel)
    new = ss.parse(e.data) if e is not None and e.data else None
    old = ss.parse(game_raw)
    sp = new.find(want) if new else None
    check(f"{rel}: the game's sheet comes into the mod with {want} on a page of its own",
          sp is not None and len(new.pages) == len(old.pages) + 1 and sp.page == len(old.pages))
    check(f"{rel}: every page and sprite the game's sheet had is where it was",
          new is not None and new.pages[:len(old.pages)] == old.pages
          and [(s.name, s.raw) for s in new.sprites[:len(old.sprites)]] == [(s.name, s.raw) for s in old.sprites])
    if sp is None:
        continue
    page = new.pages[sp.page]
    dsts = [f"ui/{c}/interface/{page}" for c in ("southern_european", "northern_european")]
    check(f"{rel}: its page is written for every culture the mod has ({page})",
          all(d in assets for d in dsts))
    a = assets.get(dsts[0])
    pic = Image.open(Path(a.root) / a.src).convert("RGBA") if a else None
    l, r, t, b = box
    got = pic.crop((sp.left, sp.top, sp.right, sp.bottom)) if pic else None
    check(f"{rel}: the page draws the source's shield pixel for pixel",
          got is not None and got.tobytes() == srcpage.crop((l, t, r, b)).tobytes()
          and (sp.right - sp.left, sp.bottom - sp.top) == (r - l, b - t))
    meta = new.page_meta[sp.page]
    smeta = ss.parse(src_raw).page_meta[1]
    bit = lambda m, w, x, y: bool(m[(y * w + x) >> 3] & (1 << ((y * w + x) & 7)))
    check(f"{rel}: its click mask is the source's, bit for bit, and as long as the page needs",
          len(meta.mask) >= (meta.width * meta.height >> 3)
          and all(bit(meta.mask, meta.width, sp.left + x, sp.top + y) == bit(smeta.mask, smeta.width, l + x, t + y)
                  for y in range(b - t) for x in range(r - l))
          and (meta.width, meta.height) == pic.size)
roster = fac.parse_text(edits["descr_sm_factions.txt"].text)
rec = next(r for r in roster.records if fac.slot_of(r.name) == "aragon")
check("the roster names the brought shields",
      rec.get("logo_index") == "FACTION_LOGO_ARAGON" and rec.get("small_logo_index") == "SMALL_FACTION_LOGO_ARAGON")
ex = edits.get("text/expanded.txt")
shown = dict(stringsbin.from_txt(ex.text)) if ex is not None and ex.text else {}
check("a mod on the game's compiled text gets its own expanded.txt, the game's keys and aragon's name in it",
      shown.get("ARAGON") == "Crown of Aragon" and shown.get("SICILY") == "Sicily" and shown.get("OTHER_KEY") == "Kept"
      and "EMT_ARAGON_FACTION_DESTROYED" in shown
      and not any("expanded.txt" in w for w in p.payload()["warnings"]))
import re  # noqa: E402
bx = edits.get("descr_banners_new.xml")
rows = re.findall(r'<[^>]*Faction="Aragon"[^>]*>', bx.text if bx is not None and bx.text else "")
maps = [m.replace("\\", "/").lower() for r in rows for m in re.findall(r'Map="([^"]+)"', r)]
check(f"aragon flies its own banners, though the stand-in's art is named after another slot ({maps})",
      len(rows) == 2 and "banners/textures/faction_banner_aragon.texture" in maps
      and "banners/textures/faction_banner_aragon_trans.texture" in maps
      and "banners/textures/royal_banner_aragon.texture" in maps
      and "banners/textures/royal_banner_trans.texture" in maps)
check("the plan says what it laid", any("FACTION_LOGO_ARAGON" in x for x in p.payload().get("laid", [])))

# a destination that already draws the name keeps its own
write(game / "data", {"ui/strategy.sd": sheet([("stratpage_01.tga", 64, 64, mask_of(64, 64, lambda x, y: True))],
                                              [("MAP_BUTTON", 0, 0, 16, 0, 16), ("FACTION_LOGO_ARAGON", 0, 16, 48, 16, 48)])})
p2 = fb.plan(Mod(here.root), other, {"faction": "aragon", "new": "aragon", "units": False})
e2 = {e.rel: e for e in p2.clone.edits}
r2 = next(r for r in fac.parse_text(e2["descr_sm_factions.txt"].text).records if fac.slot_of(r.name) == "aragon")
check("a sheet that already draws FACTION_LOGO_ARAGON is left alone and named",
      not (e2.get("ui/strategy.sd") and e2["ui/strategy.sd"].data) and r2.get("logo_index") == "FACTION_LOGO_ARAGON")
write(game / "data", {"ui/strategy.sd": G_STRAT})

# ---------------------------------------------------------------------------
# the write, then Undo

res = fb.apply(p, lambda: Mod(here.root))
data = Path(here.root) / "data"
w = ss.parse((data / "ui/strategy.sd").read_bytes()) if (data / "ui/strategy.sd").is_file() else None
check("the mod now has its own sheets, with the shields",
      w is not None and w.find("FACTION_LOGO_ARAGON") is not None
      and (data / "ui/northern_european/interface" / w.pages[-1]).is_file())
check("and the game reads it: the compiled text is written beside it",
      (data / "text/expanded.txt.strings.bin").is_file()
      and dict(stringsbin.from_txt(stringsbin.to_txt(stringsbin.read(data / "text/expanded.txt.strings.bin")))).get("ARAGON") == "Crown of Aragon")
transfer.undo(res["id"])
after = {p_.relative_to(here.root).as_posix(): p_.read_bytes() for p_ in Path(here.root).rglob("*") if p_.is_file()}
check("undo puts every file back and removes the sheets and pages it made",
      all(after.get(k) == v for k, v in before.items())
      and not [k for k in after if k not in before and not k.endswith(".strings.bin")])

# ---------------------------------------------------------------------------
# the editor's check reads the sheet the game reads

write(here_data, {"descr_sm_factions.txt": record("sicily", "FACTION_LOGO_NOVGOROD", "SMALL_FACTION_LOGO_SICILY")})
m = Mod(here.root)
found = [f for f in fac.check_file(fac.parse_text(kb.read_text(here_data / "descr_sm_factions.txt", fac.ENCODING)), m)
         if f.get("kind") == "logo-not-in-sheet"]
check("a shield name the game's own sheet lacks is reported, though the mod ships no sheet",
      len(found) == 1 and "FACTION_LOGO_NOVGOROD" in found[0].get("message", ""))
loose = tmp / "loose" / "Lone" / "data"
write(loose, {"descr_sm_factions.txt": record("sicily", "FACTION_LOGO_NOVGOROD", "SMALL_FACTION_LOGO_SICILY")})
lone = Mod(loose.parent)
check("a mod outside any game folder still reports nothing without evidence",
      not [f for f in fac.check_file(fac.parse_text(kb.read_text(loose / "descr_sm_factions.txt", fac.ENCODING)), lone)
           if f.get("kind") == "logo-not-in-sheet"])

print()
print(f"{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
