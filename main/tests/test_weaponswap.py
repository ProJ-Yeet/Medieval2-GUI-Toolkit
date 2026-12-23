"""138: a weapon from one model into another's hands (weaponswap.py)."""
import shutil
import sys
import tempfile
from array import array
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import numpy as np
from PIL import Image

import _minimod
from unittransfer import armbake, armory, mesh, meshfolder, modeldb, sprites, weaponswap as ws
from unittransfer.bowbones import STRING_BONES
from unittransfer.mod import Mod

fails = 0


def ok(what, cond, more=""):
    global fails
    print(("ok   " if cond else "FAIL ") + what + (f"  {more}" if not cond else ""))
    fails += 0 if cond else 1


PLAIN = list(armbake.STANDARD_BONES)


def quad(at, uv, bone, size=0.1):
    """Four corners and two triangles: place, sheet rectangle (u 0..2), bone name."""
    x, y, z = at
    u0, v0, u1, v1 = uv
    return ([(x, y, z), (x + size, y, z), (x + size, y + size, z), (x, y + size, z)],
            [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], bone)


def model(groups, table=PLAIN):
    """``groups``: ``[(type, name, [quad, ...])]``."""
    m = mesh.MeshFile(source="test", format="mesh")
    m.bones, m.bone_links = [n for n, _l in table], [l for _n, l in table]
    slot = {}
    for i, n in enumerate(m.bones):
        slot.setdefault(n.lower(), i)
    ids = bytearray()
    for kind, name, quads in groups:
        ix = array("H")
        for pts, uvs, bone in quads:
            at = m.vertices
            for p, t in zip(pts, uvs):
                m.positions.extend(p)
                m.normals.extend((0.0, 0.0, 1.0))
                m.uvs.extend(t)
                m.weights.extend((1.0, 0.0))
                ids += bytes((0, slot[bone], slot[bone], 0))
            ix.extend((at, at + 1, at + 2, at, at + 2, at + 3))
        m.groups.append(mesh.MeshGroup(kind, name, ix))
    m.bone_ids = bytes(ids)
    m.lod_name = "characterlod0"
    return mesh.write_mesh(m)


def hands(dx=0.0):
    """Enough right hand vertices to find the hand by."""
    return ("hands0", "hands", [quad((dx + i * 0.01, 1.0, 0.0), (0.0, 0.0, 0.1, 0.1), "bone_rhand", 0.02) for i in range(8)])


def body(dx=0.0):
    return ("body0", "tunic", [quad((0, 0, 0), (0.0, 0.1, 0.9, 0.95), "bone_torso", 1.0)])


@lru_cache(None)
def sheet(colour, size=256):
    im = Image.new("RGBA", (size, size), colour)
    return sprites.dds_to_texture(armbake.dds_with_mipmaps(im))


# the swordsman: two swords, two shields, one belt, a hand at x = 0.5
SWORDSMAN = [hands(0.5), body(),
             ("primaryactive0", "sword_1", [quad((0.5, 1.0, 0), (1.0, 0.0, 1.2, 0.2), "bone_rhand")]),
             ("primaryactive0", "sword_2", [quad((0.5, 1.0, 0), (1.2, 0.0, 1.4, 0.2), "bone_rhand")]),
             ("shield0", "shield_1", [quad((0.2, 1.0, 0), (1.0, 0.2, 1.5, 0.7), "bone_lelbow")]),
             ("shield0", "shield_2", [quad((0.2, 1.0, 0), (1.5, 0.2, 2.0, 0.7), "bone_lelbow")]),
             ("shieldbelts", "belt", [quad((0.2, 0.5, 0), (0.9, 0.9, 1.0, 1.0), "bone_torso")])]
# the gunman: a gun held in the right hand with a match box at the hip, and a sword
GUNMAN = [hands(0.4), body(),
          ("primaryactive0", "gun_1", [quad((0.4, 1.0, 0), (1.0, 0.0, 1.25, 0.25), "bone_weapon01"),
                                       quad((0.0, 0.8, 0), (1.5, 0.5, 1.6, 0.6), "bone_pelvis")]),
          ("secondaryactive0", "sabre", [quad((0.4, 1.0, 0), (1.0, 0.75, 1.1, 1.0), "bone_rhand")])]
# an archer on the string skeleton: his table is not the gunman's
ARCHER = [hands(0.5), body(),
          ("primaryactive0", "bow", [quad((0.2, 1.0, 0), (1.0, 0.0, 1.2, 0.2), "bone_bowoffset")]),
          ("secondaryactive0", "knife", [quad((0.5, 1.0, 0), (1.3, 0.0, 1.4, 0.2), "bone_rhand"),
                                         quad((0.2, 1.2, 0), (1.0, 0.0, 1.2, 0.2), "bone_torso")]),
          ("quiver0", "arrows", [quad((0.0, 0.8, 0), (1.5, 0.0, 1.6, 0.1), "bone_sling")])]


def entry(name, skeleton, second, weapons, skins=("england", "france"), shared=False):
    s = _minimod._s
    main = "".join(f"{s(f)}\n{s('unit_models/' + name + '_' + f + '.texture')}\n{s('unit_models/n.texture')}\n"
                   f"{s('unit_sprites/' + name + '.spr')}\n" for f in skins)
    att = "".join(f"{s(f)}\n{s('unit_models/' + name + '_att_' + (skins[0] if shared else f) + '.texture')}\n"
                  f"{s('unit_models/n.texture')}\n0\n" for f in skins)
    return (f"{s(name)}\n1.12 1\n{s('unit_models/' + name + '.mesh')} 6400\n{len(skins)}\n{main}{len(skins)}\n{att}"
            f"1\n4 None\n{s(skeleton)}\n{s(second) if second else '0'}\n1\n{s(weapons[0])}\n"
            f"{'1' + chr(10) + s(weapons[1]) if second else '0'}\n16 -0.09 0 -0.35 0.8 0.6 0\n")


tmp = Path(tempfile.mkdtemp(prefix="ut_swap_"))
armory.ARMORY_DIR = tmp / "armory"
try:
    red, blue, gun = (200, 30, 30, 255), (30, 30, 200, 255), (20, 160, 60, 255)
    files = {
        "unit_models/swords.mesh": model(SWORDSMAN), "unit_models/guns.mesh": model(GUNMAN),
        "unit_models/bows.mesh": model(ARCHER, STRING_BONES), "unit_models/n.texture": sheet((128, 128, 255, 128)),
        "descr_sounds_weapons.txt": "bank: weapons\n\ttype fire\n\t\tunit Gunners\n"}
    for name, c in (("swords", red), ("bows", red), ("guns", gun)):
        for f in ("england", "france"):
            files[f"unit_models/{name}_{f}.texture"] = sheet(c)
            files[f"unit_models/{name}_att_{f}.texture"] = sheet(c if f == "england" or name == "guns" else blue)
    data = _minimod.write(tmp / "m", [
        _minimod.unit("Swords", "swords", lines="armour_ug_levels 0, 1\narmour_ug_models swords, bows\n"), _minimod.unit("Bows", "bows"),
        _minimod.unit("Gunners", "guns", cls="missile",
                      pri="14, 1, arquebus_bullet, 90, 12, missile, missile_gunpowder, piercing, none, 25, 1",
                      lines="")],
        [entry("swords", "MTW2_Swordsman", "", ["MTW2_Sword_Primary"]),
         entry("bows", "MTW2_Longbowman_String", "MTW2_Non_Shield", ["bow", "MTW2_Sword_Primary"]),
         entry("guns", "MTW2_Musket", "MTW2_Non_Shield", ["MTW2_Musket_Primary", "MTW2_Sword_Primary"])], files)
    mod = Mod(data.parent)

    # --- what a model holds
    ok("a part's role comes from its type", [ws.role(n) for n in
       ("primaryactive0", "SecondaryActive1", "shield", "shieldactive0", "shieldpassive0", "shieldbelts", "body0")]
       == ["primary", "secondary", "shield", "shield", "slung", "strap", ""])
    rows = ws.weapons(mod, "guns")
    ok("the donor's weapons are listed", [(r["role"], r["name"]) for r in rows]
       == [("primary", "gun_1"), ("secondary", "sabre")], rows)

    # --- the gun into the swordsman's hands
    out = ws.build(mod, {"entry": "swords", "from_entry": "guns", "name": "sword_guns"}, lambda n: mod)
    m = mesh.read_mesh(out["mesh"])
    kinds = [g.name for g in m.groups]
    ok("no group is added or taken away", len(m.groups) == len(SWORDSMAN), kinds)
    ok("both sword parts hold the gun", [g.triangles for g in m.groups if g.name == "primaryactive0"] == [4, 4], kinds)
    ok("the swords move to the shield parts as the second weapon",
       [g.triangles for g in m.groups if g.name == "secondaryactive0"] == [2, 2], kinds)
    ok("the belt is one flat triangle", [g.triangles for g in m.groups if g.texture_group == "belt"] == [1]
       and len(set([g for g in m.groups if g.texture_group == "belt"][0].indices)) == 1)
    P = np.array(m.positions).reshape(-1, 3)
    uv = np.array(m.uvs).reshape(-1, 2)
    gi = [g for g in m.groups if g.name == "primaryactive0"][0].indices
    held, hip = P[list(gi[:6])], P[list(gi[6:])]
    ok("what the hand holds moves with the hand", abs(held[:, 0].min() - 0.5) < 1e-4, held[:, 0].min())
    ok("what hangs at the hip stays there", abs(hip[:, 0].min()) < 1e-4)
    before = np.array(mesh.read_mesh(data / "unit_models/swords.mesh").uvs).reshape(-1, 2)
    ok("the model's own coordinates are not touched", np.allclose(uv[:len(before)], before, atol=1e-4))

    e = modeldb.parse_entry_text(out["entry_text"])
    ok("the entry keeps the body's sheets and factions", [t.faction for t in e.main_textures] == ["england", "france"]
       and e.main_textures[0].texture == "unit_models/swords_england.texture", e.main_textures)
    ok("only the sheet painted on is a new file", all("sword_guns" in t.texture and "sword_guns" in t.normal
       for t in e.attach_textures) and out["sheets"] == ["attach"], e.attach_textures)
    ok("each skin has its own copy", len({t.texture for t in e.attach_textures}) == 2)
    ok("it moves as the gunman does", (e.animations[0].primary_skeleton, e.animations[0].secondary_skeleton,
       e.animations[0].pri_weapons) == ("MTW2_Musket", "MTW2_Non_Shield", ["MTW2_Musket_Primary"]))
    ok("scale and torch are the body's", e.scale == 1.12 and e.torch_index == 16 and e.torch[2] == -0.35, e.torch)

    def art(rel, tri):
        im = np.asarray(armbake.default_image_of(out["files"][rel]))
        c = uv[list(tri)].mean(0)
        return im[int(c[1] * im.shape[0]) % im.shape[0], int((c[0] % 1) * im.shape[1])][:3].astype(int)
    for t, was in zip(e.attach_textures, (red, blue)):
        got, own = art(t.texture, gi[:3]), art(t.texture, m.groups[2].indices[:3])
        im = np.asarray(armbake.default_image_of(out["files"][t.texture]))
        ok(f"{t.faction}: the gun wears its own art", np.abs(got - gun[:3]).max() < 14, got)
        ok(f"{t.faction}: the shield's sheet is as it was", np.abs(im[2, 2][:3].astype(int) - was[:3]).max() < 14, im[2, 2])

    # --- another skeleton's bone table
    out2 = ws.build(mod, {"entry": "bows", "from_entry": "guns", "name": "bow_guns", "hide": ["quiver0"]}, lambda n: mod)
    m2 = mesh.read_mesh(out2["mesh"])
    ok("the mesh gets the table of the skeleton it will play", [b.lower() for b in m2.bones] == [n for n, _l in PLAIN])
    ids = m2.bone_ids
    hand = m2.groups[0].indices[0]
    ok("a hand is still a hand", m2.bones[ids[hand * 4 + 2]].lower() == "bone_rhand")
    ok("the archer keeps his knife, without the bow on his back",
       [(g.name, g.triangles) for g in m2.groups if g.texture_group == "knife"] == [("secondaryactive0", 2)],
       [(g.name, g.triangles) for g in m2.groups])
    ok("the quiver is hidden when asked", [g.triangles for g in m2.groups if g.texture_group == "arrows"] == [1])

    # --- other choices
    out3 = ws.build(mod, {"entry": "swords", "from_entry": "guns", "name": "s3", "sidearm": "donor", "carried": False}, lambda n: mod)
    m3 = mesh.read_mesh(out3["mesh"])
    ok("the donor's own sidearm can come too", [g.triangles for g in m3.groups if g.name == "secondaryactive0"] == [2, 2])
    ok("what the gun part hangs at the hip can be left", [g.triangles for g in m3.groups if g.name == "primaryactive0"] == [2, 2])
    out4 = ws.build(mod, {"entry": "guns", "from_entry": "swords", "name": "g4"}, lambda n: mod)
    m4 = mesh.read_mesh(out4["mesh"])
    ok("a sword for a gun: the old sidearm stays", [g.triangles for g in m4.groups if g.name == "secondaryactive0"] == [2])
    for why, req in (("an entry that is not there", {"entry": "nobody", "from_entry": "guns", "name": "x"}),
                     ("a weapon that is not there", {"entry": "swords", "from_entry": "guns", "weapon": 0, "name": "x"}),
                     ("a name already taken", {"entry": "swords", "from_entry": "guns", "name": "bows"})):
        try:
            ws.build(mod, req, lambda n: mod)
            ok(why + " is refused", False)
        except ws.SwapError:
            ok(why + " is refused", True)

    # --- a weapon from a mod whose skeletons this one does not know
    other = Mod(_minimod.write(tmp / "m2", [_minimod.unit("Swords", "swords")],
                               [entry("swords", "MTW2_Swordsman", "", ["MTW2_Sword_Primary"])], files).parent)
    try:
        ws.build(other, {"entry": "swords", "from_mod": "m", "from_entry": "guns"}, lambda n: mod, look=True)
        ok("a skeleton the mod does not know is said at the first look", False)
    except ws.SwapError as err:
        ok("a skeleton the mod does not know is said at the first look", "MTW2_Musket" in str(err), err)

    # --- a quick look at it
    seen = ws.build(mod, {"entry": "swords", "from_entry": "guns", "name": "sword_guns", "skin": "france"}, lambda n: mod, look=True)
    src = meshfolder.open_folder(seen["folder"], True)
    v = src.view(seen["mesh"])
    ok("the viewer finds the look's two sheets", [(r["rel"], r["attach"]) for r in v["skins"]][:1]
       == [("textures/swords.tga", "textures/swords_attach.tga")], v)
    ok("and the skeletons it plays", src.skeleton_sets(seen["mesh"], [])["sets"][0]["primary"] == "MTW2_Musket")
    ok("it is the same model", mesh.read_mesh(Path(seen["folder"]) / seen["mesh"]).vertices == m.vertices)
    ok("the look is that of the faction asked for", [t.faction for t in src._bmdb_entry(src.root / seen["mesh"])[0].main_textures] == ["france"])

    said = []
    for ws.REACH in (0.05, 0.2):                           # their hands are 0.1 apart
        said.append(ws.build(mod, {"entry": "swords", "from_entry": "guns"}, lambda n: mod, look=True)["warnings"])
    ok("a body of another size is said", ["size" in " ".join(w) for w in said] == [True, False], said)

    # --- into the mod
    req = {"entry": "swords", "from_entry": "guns", "name": "sword_guns", "choice": "new", "unit": "Swords",
           "new_type": "Sword Gunners", "new_name": "Sword Gunners", "stats": True, "sounds": True}
    shown = ws.payload(ws.plan(mod, req, lambda n: mod))
    ok("the install plans clean", shown["ok"], shown)
    mods = {"m": mod}
    ws.apply(lambda n: mods["m"], "m", req, lambda n: mods.update(m=Mod(data.parent)))
    mod = Mod(data.parent)
    u = mod.edu.by_type().get("Sword Gunners")
    ok("the new unit wears the new model", u is not None and u.soldier_model.lower() == "sword_guns", u)
    ok("and shoots as the gunman does", u is not None and u.stat_pri[2:4] == ["arquebus_bullet", "90"], u and u.stat_pri)
    ok("its sword is the second weapon's numbers", u is not None and u.stat_sec[:2] == ["9", "3"], u and u.stat_sec)
    ok("every armour level shows it", u is not None and [m.lower() for m in u.armour_ug_models] == ["sword_guns"] * len(u.armour_ug_models)
       and len(u.armour_ug_models) == 2, u and u.armour_ug_models)
    ok("the first unit is as it was", mod.edu.by_type()["Swords"].soldier_model == "swords")
    ok("the entry and its files are in the mod", "sword_guns" in mod.modeldb.by_name()
       and all((data / f).is_file() for f in mod.modeldb.by_name()["sword_guns"].mesh_files()
               + [t.texture for t in mod.modeldb.by_name()["sword_guns"].attach_textures]))
    ok("its shots are heard", "Gunners, Sword Gunners" in (data / "descr_sounds_weapons.txt").read_text("latin-1"))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("FAILED" if fails else "all passed", fails or "")
sys.exit(1 if fails else 0)
