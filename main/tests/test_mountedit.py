"""Phase 143c: descr_mount.txt read with M2EX's model pools, and edited.

    python -m tests.test_mountedit

1. The reader: a ``models { skeleton ... }`` pool gives the mount its model and
   its whole pool, a rename follows into it, and everything that asks which
   entries a mount uses is told all of them.
2. The editor: one value is one line, lines go in the order the game reads
   them, a class change swaps the lines that class has, a rename follows into
   the EDU and the chariots, a mount somebody rides is not deleted, one Undo.
3. Every installed mod: each block written back with nothing changed is the
   block it was.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp
from unittransfer import config, modflags, mountedit, mounts, transfer
from unittransfer.mod import Mod

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR = cfg
config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"
config._cache_dir = cfg / "cache"

HORSE = """type\t\t\t\tpony\t\t;;; the small one
class\t\t\t\thorse
model\t\t\t\tmount_pony
radius\t\t\t\t1.5
x_radius\t\t\t0.75
y_offset\t\t\t0.0
height\t\t\t\t2.6
mass\t\t\t\t4.5
banner_height\t\t0
bouyancy_offset\t\t1.8
water_trail_effect\thorse_water_trail
root_node_height\t0.774
rider_offset\t\t0.0, 0.23, 0.35
"""
POOLED = """type\t\t\t\twar horse
class\t\t\t\thorse
models
{
\tskeleton\tmount_rig
\tmount_a mount_b
\tmount_c ; the grey
}
radius\t\t\t\t1.5
height\t\t\t\t2.6
mass\t\t\t\t4.5
banner_height\t\t0
bouyancy_offset\t\t1.8
root_node_height\t0.774
rider_offset\t\t0.0, 0.23, 0.35
"""
ELEPHANT = """type\t\t\t\tmumak
class\t\t\t\telephant
model\t\t\t\tmount_mumak
radius\t\t\t\t3.0
height\t\t\t\t4.0
mass\t\t\t\t20
banner_height\t\t0
bouyancy_offset\t\t3.0
root_node_height\t2.5
attack_delay\t\t1
dead_radius\t\t\t2.5
tusk_z\t\t\t\t4.0
tusk_radius\t\t\t1.25
riders\t\t\t\t2
rider_offset\t\t0.0, 1.8, 1.3
rider_offset\t\t0.6, 2.0, -0.6
"""
CHARIOT = """type\t\t\t\tcart
class\t\t\t\tchariot
radius\t\t\t\t3.0
height\t\t\t\t2.0
mass\t\t\t\t8
banner_height\t\t0
bouyancy_offset\t\t1.0
axle_width\t\t\t1.5
wheel_radius\t\t0.5
pivot_offset\t\t0, 0.4, 0
pole_length\t\t\t2
pole_pivot\t\t\t0, 0.4, 1
pole_connect\t\t1
harness_connect\t\t1
horse_type\t\t\tpony
horses\t\t\t\t2
horse_offset\t\t-0.5, 2
horse_offset\t\t0.5, 2
riders\t\t\t\t1
rider_offset\t\t0, 0.5, 0
lods\t\t\t\t1
lod\t\t\t\t\tcart_model, max
"""
FILE = (";; the mounts\n\n" + "\n".join([HORSE, POOLED, ELEPHANT, CHARIOT])).replace("\n", "\r\n")


def unit(name, mount):
    return (f"type             {name}\ndictionary       {name.replace(' ', '_')}\n"
            f"category         cavalry\nclass            light\nsoldier          {name}_m, 30, 0, 1\n"
            f"mount            {mount}\nmount_effect     elephant -4\nownership        england\n\n")


made = 0


def fresh(m2ex=True):
    global made
    made += 1
    root = Path(_tmp.mkdtemp(prefix="ut_mountedit_")) / "mods" / f"M{made}"
    (root / "data").mkdir(parents=True)
    (root / "data" / "descr_mount.txt").write_bytes(FILE.encode("latin-1"))
    (root / "data" / "export_descr_unit.txt").write_text(
        unit("Riders", "Pony") + unit("Big Riders", "mumak"), encoding="latin-1")
    modflags.set_m2ex(Mod(root), m2ex)
    return Mod(root)


def text_of(m):
    return (m.data / "descr_mount.txt").read_bytes().decode("latin-1")


def lines_changed(a, b):
    a, b = a.split("\r\n"), b.split("\r\n")
    return [(x, y) for x, y in zip(a, b) if x != y] if len(a) == len(b) else None


# ---- 1) the reader --------------------------------------------------------------
print("\n1) the reader")
m = fresh()
mf = m.mount_file
w = mf.get("war horse")
check("a pool gives the mount its rig's model, and the pool", w.model == "mount_rig"
      and w.pool == ["mount_a", "mount_b", "mount_c"])
check("every entry it uses is told", w.entries() == ["mount_rig", "mount_a", "mount_b", "mount_c"]
      and m.mount_models("War Horse") == w.entries()
      and ("war horse", "mount_b") in m.mount_uses and ("pony", "mount_pony") in m.mount_uses)
new = mounts.rewrite_mount_raw(w.raw, type_new="war horse_2",
                               model_map={"mount_b": "mount_b_x", "mount_rig": "rig_x"})
got = mounts.parse_text(new).mounts[0]
check("a renamed entry follows into the pool, the comment kept",
      got.entries() == ["rig_x", "mount_a", "mount_b_x", "mount_c"] and "; the grey" in new
      and got.type == "war horse_2")
drv = mounts.parse_text(ELEPHANT.replace("riders\t", "driver_offset\t0, 1, 2, model mahout\nriders\t", 1)).mounts[0]
check("a driver's own model is one of its entries", "mahout" in drv.entries())

# ---- 2) the editor -----------------------------------------------------------------
print("\n2) the editor")


def spec(mod, name):
    return next(r for r in mountedit.overview(mod)["mounts"] if r["type"] == name)


def plan(mod, which, **body):
    s = spec(mod, which)
    f = dict(s["fields"], **body.pop("fields", {}))
    b = {"action": "edit", "mount": which, "name": which, "class": s["class"], "fields": f,
         "rows": dict(s["rows"], **body.pop("rows", {})), "pool": s["pool"]}
    b.update(body)
    return mountedit.plan(mod, b)


check("nothing changed is nothing to change", bool(plan(m, "pony").errors))
p = plan(m, "pony", fields={"radius": "1.75"})
check("one value is one line, the rest byte for byte",
      not p.errors and lines_changed(FILE, p.mount_text) == [("radius\t\t\t\t1.5", "radius\t\t\t\t1.75")])
p = plan(m, "mumak", rows={"rider_offset": ["0.0, 1.8, 1.3", "0.6, 2.0, -0.6", "-0.6, 2, -0.6"]},
         fields={"riders": "3"})
check("a third seat goes under the other two",
      not p.errors and "rider_offset\t\t0.6, 2.0, -0.6\r\nrider_offset\t\t-0.6, 2, -0.6\r\n" in p.mount_text)
p = plan(m, "pony", fields={"clamp_riders": "true"})
check("clamp_riders goes where the game reads it, before root_node_height",
      not p.errors and "horse_water_trail\r\nclamp_riders" in p.mount_text
      and p.mount_text.index("clamp_riders") < p.mount_text.index("root_node_height"))
p = plan(m, "mumak", fields={"general_offset": "0, 3, 0", "driver_offset": "0, 1, 2, model null"})
i = [p.mount_text.index(x) for x in ("tusk_radius", "driver_offset", "general_offset", "riders\t")]
check("the driver's and the general's seats come before riders", not p.errors and i == sorted(i))
p = plan(m, "pony", pool={"skeleton": "mount_pony", "ids": ["mount_pony", "mount_a"]})
got = mounts.parse_text(p.mount_text).get("pony")
check("a pool takes the model line's place",
      not p.errors and got.model == "mount_pony" and got.pool == ["mount_pony", "mount_a"]
      and "\nmodel\t" not in got.raw)
p = plan(m, "war horse", pool=None, fields={"model": "mount_a"})
got = mounts.parse_text(p.mount_text).get("war horse")
check("and a model line the pool's", not p.errors and got.model == "mount_a" and not got.pool
      and "{" not in got.raw)
p = plan(m, "pony", **{"class": "elephant"}, rows={"rider_offset": ["0, 1, 0"]}, fields={
    "attack_delay": "1", "dead_radius": "2", "tusk_z": "3", "tusk_radius": "1", "riders": "1"})
back = mountedit.read(mounts.parse_text(p.mount_text).get("pony").raw)
check("a class change writes that class's lines in its order",
      not p.errors and not [f for f in mountedit.check(back, True) if f["fatal"]])

print("\n   what is refused")
bad = lambda *a, **k: bool(plan(*a, **k).errors)      # noqa: E731
check("a radius that is no number", bad(m, "pony", fields={"radius": "wide"}))
check("a required line left blank", bad(m, "pony", fields={"mass": ""}))
check("seats that are not as many as riders", bad(m, "mumak", fields={"riders": "3"}))
check("a pool with no skeleton", bad(m, "pony", pool={"skeleton": "", "ids": ["a"]}))
check("over 255 in a pool", bad(m, "pony", pool={"skeleton": "a", "ids": ["a"] * 256}))
old = fresh(m2ex=False)
check("not M2EX: a pool, clamp_riders, a general's seat and a 16th rider",
      bad(old, "pony", pool={"skeleton": "a", "ids": ["a"]})
      and bad(old, "pony", fields={"clamp_riders": "true"})
      and bad(old, "mumak", fields={"general_offset": "0, 3, 0"})
      and bad(old, "mumak", fields={"riders": "16"}, rows={"rider_offset": ["0, 1, 0"] * 16})
      and not bad(m, "mumak", fields={"riders": "16"}, rows={"rider_offset": ["0, 1, 0"] * 16}))
check("not M2EX: a pool already there does not stop another value",
      not bad(old, "war horse", fields={"radius": "2"}))

print("\n   a pool's horses and the skins of who rides them")
MODELS = "".join(
    f"type\t{name}\nskeleton\tfs_horse,\nmesh\tunit_models/{name}.mesh, 100\n"
    + "".join(f"texture\t{f}, unit_models/{name}_{f}.texture, unit_models/{name}_n.texture\n" for f in who) + "\n"
    for name, who in (("mount_rig", ["slave"]), ("mount_a", ["england", "slave"]),
                      ("mount_b", ["russia", "slave", "merc"]), ("mount_c", ["england"])))


def skins(m, name="war horse"):
    row = next(r for r in mountedit.overview(m)["mounts"] if r["type"] == name)
    return [f["message"] for f in row["findings"] if f["code"] == "skin"]


sk = fresh()
(sk.data / "descr_model_battle.txt").write_text(MODELS, encoding="latin-1")
(sk.data / "descr_caps_ex.txt").write_text("model_battle_source text\n", encoding="latin-1")
sk = Mod(sk.root)
check("a pool nobody rides is not said to miss a skin",
      len(sk.model_view.entries) == 4 and skins(sk) == [])
edu = sk.data / "export_descr_unit.txt"
edu.write_text(edu.read_text(encoding="latin-1") + unit("Knights", "War Horse"), encoding="latin-1")
sk = Mod(sk.root)
said = skins(sk)
check("the horse with no skin for the unit's faction is named, with the faction",
      len(said) == 1 and "mount_b (england)" in said[0])
check("...and not the horses that have one, nor the entry the pool only moves by",
      len(said) == 1 and "mount_a" not in said[0] and "mount_c" not in said[0] and "mount_rig" not in said[0])
p = plan(sk, "war horse", pool={"skeleton": "mount_rig", "ids": ["mount_a", "mount_b"]})
check("a save says it before it writes, and is not stopped by it",
      not p.errors and any("mount_b (england)" in w for w in p.warnings))
p = plan(sk, "war horse", pool={"skeleton": "mount_rig", "ids": ["mount_a", "mount_c"]})
check("...and says nothing once the horse is out", not any("(england)" in w for w in p.warnings))
edu.write_text(edu.read_text(encoding="latin-1").replace(
    "mount            War Horse\n", "mount            War Horse\nattributes       sea_faring, mercenary_unit\n"),
    encoding="latin-1")
p = plan(sk, "war horse", pool=None, fields={"model": "mount_b"})
check("a mount of one model is asked the same", any("mount_b (england)" in w for w in p.warnings))
check("a mercenary wears the merc skin, so his owners are not asked for", skins(Mod(sk.root)) == [])

print("\n   new, renamed, deleted")
p = plan(m, "pony", action="new", name="tall pony", fields={"height": "3"})
got = mounts.parse_text(p.mount_text)
check("a copy goes at the end under its own name",
      not p.errors and got.mounts[-1].type == "tall pony" and p.mount_text.startswith(FILE)
      and got.get("pony").raw == mf.get("pony").raw)
check("a name that is taken is refused", bad(m, "pony", action="new", name="Mumak"))
before = {f.name: f.read_bytes() for f in m.data.iterdir()}
p = plan(m, "pony", name="hill pony")
check("a rename follows into the chariot and the unit",
      not p.errors and "horse_type\t\t\thill pony" in p.mount_text
      and "mount            hill pony" in p.edu_text and "mumak" in p.edu_text)
rec = mountedit.apply(p)
m = Mod(m.root)
check("saved, both files read with the new name",
      m.mount_file.get("hill pony") and [u.mount for u in m.edu.units] == ["hill pony", "mumak"])
# the same writer a deleted unit's mount goes through
check("with one ending a line", b"\r\r" not in (m.data / "descr_mount.txt").read_bytes())
transfer.undo(rec["id"])
check("one Undo puts both back", {f.name: f.read_bytes() for f in m.data.iterdir()} == before)
m = Mod(m.root)
check("a mount that is ridden, or pulls a chariot, is not deleted",
      bool(mountedit.plan(m, {"action": "delete", "mount": "mumak"}).errors)
      and bool(mountedit.plan(m, {"action": "delete", "mount": "pony"}).errors))
p = mountedit.plan(m, {"action": "delete", "mount": "war horse"})
check("one nobody rides goes, and only it",
      not p.errors and [x.type for x in mounts.parse_text(p.mount_text).mounts] == ["pony", "mumak", "cart"])

# ---- 3) the installed mods ------------------------------------------------------------
print("\n3) the installed mods")
real = _realmod.mods(required=False)
for d in sorted(real.iterdir()) if real and real.is_dir() else []:
    if not (d / "data" / "descr_mount.txt").is_file():
        continue
    f = Mod(d).mount_file
    off = [x.type for x in f.mounts if mountedit.render(x.raw, mountedit.read(x.raw)) != x.raw]
    fatal = [(x.type, c["message"]) for x in f.mounts for c in mountedit.check(mountedit.read(x.raw), True)
             if c["fatal"]]
    page = mountedit.overview(Mod(d))["mounts"] if (d / "data/unit_models/battle_models.modeldb").is_file() else []
    shown = [r for r in page if r["entry"]]
    check(f"{d.name}: the page has every mount, {len(shown)} with a model to show",
          not page or (len(page) == len(f.mounts) and all(len(r["root"]) == 3 for r in page)))
    check(f"{d.name}: all {len(f.mounts)} mounts write back as they were {off[:3]}", not off)
    check(f"{d.name}: and none has a fatal finding, since the mod loads {fatal[:2]}", not fatal)

print()
print("ALL PASSED" if all(ok) else f"{ok.count(False)} FAILED", f"({len(ok)} checks)")
sys.exit(0 if all(ok) else 1)
