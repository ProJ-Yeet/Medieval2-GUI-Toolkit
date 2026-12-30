"""The settlements a faction fights in on the battle map.

    python -m tests.test_settlefaction

1. a description file read and written back byte for byte
2. a new eastern European faction given Russia's towns: small files that name the
   same models, and nobody else's towns change
3. a faction with files of its own keeps them, pointed at other towns; one that
   lived off those files is given its own that keep what it had
4. what is refused or left out, and Undo
5. the wall textures and campaign map models that go by a faction's name come along,
   under the names its own culture asks for, and go again with another set
6. the installed game's and mods' own files, when they are here (read only)
"""
import hashlib
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import _tmp  # noqa: E402
from unittransfer import config, gamepack, settlefaction as sf, transfer  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def refused(fn):
    try:
        fn()
    except sf.LookError as e:
        return str(e)
    return ""


tmp = Path(_tmp.mkdtemp(prefix="ut_lookfac_"))
config.CONFIG_DIR = tmp / "cfg"; config.BACKUP_DIR = tmp / "cfg" / "backups"
config.SETTINGS_PATH = tmp / "cfg" / "settings.json"; config.LOG_PATH = tmp / "cfg" / "transfers.json"
config.CONFIG_DIR.mkdir(parents=True)
real_game = gamepack.game_root_of()
game, root = tmp / "game", tmp / "game" / "mods" / "M"
data = root / "data"
gamepack.game_root_of = lambda _mod=None: game
HEAD = sf._MAGIC + b"\x03\x04\x04\x04\x08\x01\0\0\0\0\0"


def raw(name, world, **params):
    t = lambda s: struct.pack("<I", len(s)) + s.encode()
    return (HEAD + t(name) + t("settlement") + b"\0\0" + t(world) + b"\0\0" + struct.pack("<I", len(params)) + b"\0\0"
            + b"".join(t(k) + t(v) for k, v in sorted(params.items())))


def put(base, rel, name, world, **params):
    p = base / "settlements" / f"{rel}.worldpkgdesc"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw(name, world, environment="generic", **params))
    w = base / world
    w.parent.mkdir(parents=True, exist_ok=True)
    w.write_bytes(b"world")


NE, EE = "northern_european", "eastern_european"
for kind in ("city", "village"):
    put(game / "data", f"north/{kind}", f"ne_{kind}", f"settlements/north/{kind}.world", culture=NE, type=kind)
put(game / "data", "north/castle", "ne_castle", "settlements/north/castle.world", culture=NE, type="castle", faction="any")
put(game / "data", "north/fort", "ne_fort", "settlements/north/fort.world", culture=NE, type="default_fort")
# the mod: Russia's own towns, kept as northern European ones of that faction
for kind in ("city", "castle"):
    put(data, f"rus/{kind}", f"rus_{kind}", f"settlements/rus/{kind}.world", culture=NE, type=kind, faction="russia",
        variant="none")
# and a culture only one faction has files for: the other lives off them
put(data, "orc/city", "orc_city", "settlements/orc/city.world", culture="orcs", type="city", faction="gundabad")
mod = SimpleNamespace(name="M", root=root, data=data, m2ex=False, faction_cultures={
    "russia": EE, "tver": EE, "england": NE, "gundabad": "orcs", "moria": "orcs", "slave": NE})


def state():
    return {p.relative_to(root).as_posix(): hashlib.md5(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def towns(faction):
    return {t["kind"]: t["world"] for f in sf.view(mod)["factions"] if f["faction"] == faction for t in f["towns"] if t["world"]}


print("1. a description file")
one = raw("a", "settlements/a.world", culture=NE, type="city", faction="russia", environment="generic")
d = sf.parse(one)
check("read", d.world == "settlements/a.world" and d.faction == "russia" and d.get("type") == "city")
check("written back byte for byte", sf.render(d) == one)
check("cut short, or something else: not read", sf.parse(one[:-5]) is None and sf.parse(b"text") is None)

print("2. a new faction of the eastern European culture")
before, others = state(), {f: towns(f) for f in ("england", "slave", "russia", "moria")}
check("it has the northern European towns", towns("tver") == {"village": "village", "city": "city", "castle": "castle"}
      and {f["faction"]: f["asked"] for f in sf.view(mod)["factions"]}["tver"] == NE)
check("Russia's are offered as a set", {"culture": NE, "faction": "russia", "kinds": ["city", "castle"]} in sf.view(mod)["sets"])
p = sf.plan(mod, {"tver": {"culture": NE, "faction": "russia"}})
check("looking writes nothing", state() == before)
check("the village Russia has none of is named", p.rows[0]["missing"][0] == "village" and p.rows[0]["given"] == ["city", "castle"])
r = sf.apply(p)
new = sorted(set(state()) - set(before))
check(f"three small files, the folder list among them ({new})", new == [
    "data/packagedb.txt", "data/settlements/zz_by_faction/tver/castle.worldpkgdesc",
    "data/settlements/zz_by_faction/tver/city.worldpkgdesc"] and all((root / f).stat().st_size < 400 for f in new))
check("the list names the settlements folder", b".\\settlements" in (data / "packagedb.txt").read_bytes())
made = sf.parse((data / "settlements/zz_by_faction/tver/city.worldpkgdesc").read_bytes())
check("it asks for tver, and loads Russia's own model", made.faction == "tver" and made.get("culture") == NE
      and made.world == "settlements/rus/city.world" and made.get("variant") == "none")
check("tver fights in them, in a northern village", towns("tver")["city"] == "city" and made.name == "city_tver"
      and sf._pick(sf.descs(mod), NE, "tver", "city").world == "settlements/rus/city.world"
      and sf._pick(sf.descs(mod), NE, "tver", "village").world == "settlements/north/village.world")
check("nobody else's towns changed", {f: towns(f) for f in others} == others)
check("the same again is nothing to write", refused(lambda: sf.apply(sf.plan(mod, {"tver": {"culture": NE, "faction": "russia"}}))))

print("3. files of its own, and others living off them")
p = sf.plan(mod, {"gundabad": {"culture": NE, "faction": ""}})
r2 = sf.apply(p)
where = lambda f, kind="city": sf._pick(sf.descs(mod), "orcs", f, kind).world
check("gundabad's own file now names the northern city", where("gundabad") == "settlements/north/city.world"
      and sf.parse((data / "settlements/orc/city.worldpkgdesc").read_bytes()).world == "settlements/north/city.world")
check("moria, which had them only through gundabad, keeps them", p.kept == ["moria"] and where("moria") == "settlements/orc/city.world")

print("4. refusals and Undo")
check("no such faction", "nobody" in refused(lambda: sf.plan(mod, {"nobody": {"culture": NE, "faction": ""}})))
check("no such set", refused(lambda: sf.plan(mod, {"tver": {"culture": "greek", "faction": ""}})))
check("a fort is never offered or written", all("fort" not in k for s in sf.view(mod)["sets"] for k in s["kinds"] if k != "fortress"))
(data / "settlements/rus/castle.world").unlink()
p = sf.plan(mod, {"england": {"culture": NE, "faction": "russia"}})
check("a model that is not there is left out and named", p.rows[0]["given"] == ["city"] and "castle.world" in p.warnings[0])
(data / "settlements/rus/castle.world").write_bytes(b"world")
for rid in (r2["id"], r["id"]):
    transfer.undo(rid)
check("Undo puts every file back", state() == before)
mod.m2ex = True
(data / "descr_cultures.txt").write_text("culture\t\teastern_european\npackage_mapping\torcs\n{\n}\n", encoding="utf-8")
check("on M2EX a culture's package_mapping is followed", {f["faction"]: f["asked"] for f in sf.view(mod)["factions"]}["tver"] == "orcs")

print("5. its wall textures and campaign map models")
mod.m2ex = False
WALLS, MAPS = data / sf.WALLS, data / sf.MAPS
RES = "data/models_strat/residences"
(data / "descr_cultures.txt").write_text("".join(
    f"culture\t\t{c}\n{{\n" + "".join(f"\t{k}\n\t{{\n\t\tnormal\t\t{RES}/{pre}_{k}.CAS,\t\tplan\n\t}}\n" for k in ("city", "castle")) + "}\n"
    for c, pre in ((EE, "ee"), (NE, "ne"), ("orcs", "orc"))), encoding="utf-8")


def art(base, files):
    for rel, raw_ in files.items():
        f = base / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(raw_)


def under(base, faction):
    return {f.relative_to(base / faction).as_posix(): f.read_bytes() for f in (base / faction).rglob("*") if f.is_file()}


RUS_WALLS = {"ambient_tudor.texture": b"rus tudor", "winter/ambient_tudor.texture": b"rus snow"}
RUS_MAP = {"ee_city.cas": b"rus city", "ee_castle.cas": b"rus castle", "textures/kremlin.tga.dds": b"red"}
art(WALLS / "russia", RUS_WALLS); art(MAPS / "russia", dict(RUS_MAP, **{"notes - Kremlin.txt": b"a note"}))
art(MAPS / "england", {"ne_city.cas": b"london"})
start = state()
give = lambda who, faction, culture=NE, **kw: sf.plan(mod, {who: {"culture": culture, "faction": faction}}, **kw)
p = give("tver", "russia")
check("looking still writes nothing", state() == start)
check("the row says how many", (p.rows[0]["walls"], p.rows[0]["map"]) == (2, 2) and p.payload()["looks"] == 5)
r = sf.apply(p)
check("tver has Russia's wall textures, winter's too", under(WALLS, "tver") == RUS_WALLS)
check("and Russia's campaign map models with their textures, not the notes", under(MAPS, "tver") == RUS_MAP)
check("the same again is nothing to write", refused(lambda: sf.apply(give("tver", "russia"))))
(MAPS / "tver" / "ee_city.cas").unlink()
check("a set given before gets what it lacks", [rel for rel, _ in give("tver", "russia").copies] == [f"{sf.MAPS}/tver/ee_city.cas"])
(MAPS / "tver" / "ee_city.cas").write_bytes(b"rus city")
mid = state()
r2 = sf.apply(give("tver", ""))
check("back to the shared towns: the copies go, another faction's files stay",
      not under(WALLS, "tver") and not under(MAPS, "tver") and under(MAPS, "russia")["ee_city.cas"] == b"rus city")
transfer.undo(r2["id"])
check("Undo brings the taken away files back", state() == mid)
transfer.undo(r["id"])
check("and Undo of the first leaves nothing behind", state() == start)
r = sf.apply(give("gundabad", "russia"))
check("another culture asks for other names: the models get those", under(MAPS, "gundabad")["orc_city.cas"] == b"rus city"
      and under(MAPS, "gundabad")["orc_castle.cas"] == b"rus castle")
transfer.undo(r["id"])
r = sf.apply(give("england", "russia")); own = under(MAPS, "england")
check("England's own city model is replaced, under the northern name", own["ne_city.cas"] == b"rus city" and own["ne_castle.cas"] == b"rus castle")
transfer.undo(r["id"])
check("and Undo gives London back", under(MAPS, "england") == {"ne_city.cas": b"london"} and state() == start)
p = give("england", "", "orcs") if (("orcs", "") in sf._sets(sf.descs(mod))) else give("england", "gundabad", "orcs")
check("a model nobody else has is kept, and named", p.rows[0]["map"] == 0 and not p.drops and any("england" in w for w in p.warnings))
art(MAPS / "england", {"textures/kremlin.tga.dds": b"red"})
p = give("england", "", "orcs") if (("orcs", "") in sf._sets(sf.descs(mod))) else give("england", "gundabad", "orcs")
check("nor is a texture taken from under it because another faction has the same one", not p.drops and "2 " in p.warnings[-1])
(MAPS / "england" / "textures" / "kremlin.tga.dds").unlink(); (MAPS / "england" / "textures").rmdir()
p = give("tver", "russia", looks=False)
check("left out when it is not wanted", not p.copies and not p.drops and p.writes)

print("6. the files installed here")
if real_game is None:
    print("  SKIPPED: the base game is not on this machine")
else:
    n = bad = 0
    roots = [(real_game, "data/")] + [(m, f"mods/{m.name.lower()}/data/") for m in (Path(real_game) / "mods").glob("*") if (m / "packs").is_dir()]
    for r_, prefix in roots:
        for pack in gamepack.packs(r_):
            for name in pack.entries:
                if name.endswith(sf.EXT):
                    b = pack.read(name); d = sf.parse(b)
                    if d:
                        n += 1; bad += sf.render(d) != b
    for m in (Path(real_game) / "mods").glob("*"):
        for f in (m / "data" / "settlements").rglob("*" + sf.EXT) if (m / "data" / "settlements").is_dir() else ():
            b = f.read_bytes(); d = sf.parse(b)
            if d:
                n += 1; bad += sf.render(d) != b
    check(f"{n} settlements, each written back byte for byte", n > 30 and not bad)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
