"""A part with several faction skins keeps them in one entry (2026-12-08).

A flag carried by another body: the model is one mesh, and the bake writes a
sheet for each faction skin the flag wears, on the same layout. The entry the
install writes points each faction's record at its own sheet. Checked here, on
DaC's dwarf captain flag (four skins):

  * faction_variants groups the factions by the skin they wear, the shown one
    first, and an assignment moves a faction or adds one
  * the bake writes the variants' sheets and <stem>.factions.json, kept as
    they are and baked anew alike, and the mesh is the same either way
  * "one" mode bakes the skin it names and writes no variants
  * the preview lists every skin with its factions and a picture
  * the install's new entry points each faction at its own sheet

    python -m tests.test_armory_faction_skins
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import _realmod
from unittransfer import armbake, armunit, edit, mesh, modeldb
from unittransfer.mod import Mod

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


MOD = _realmod.pick("Divide_and_Conquer_EUR", need="unit_models/battle_models.modeldb")
mod = Mod(MOD)
ENTRY = "dwarf_captain_early_flag"
entry = mod.modeldb.by_name().get(ENTRY)
if entry is None:
    print(f"SKIPPED - {MOD.name} has no {ENTRY}")
    sys.exit(0)
view = mesh.entry_view(entry, mod.data, mod)
skins = view["skins"]
mod_of = lambda name: mod
key = f"{mod.name}|{ENTRY}"
m = mesh.read_mesh(mod.data / view["lods"][0]["rel"])
project = {"assets": [{"mod": mod.name, "entry": ENTRY, "skin": 0}], "collections": [],
           "objects": [{"id": i + 1, "name": g.name, "mesh": g.texture_group, "flag": g.flag,
                        "src": [{"asset": key, "group": i}], "t": [0, 0, 0], "r": [0, 0, 0], "s": [1, 1, 1]}
                       for i, g in enumerate(m.groups)]}
print(f"{ENTRY}: {len(skins)} skins, {len(m.groups)} group(s)")

# ---- 1) the variants ---------------------------------------------------------
vs = armbake.faction_variants(project, mod_of)
check("one variant per distinct skin", len(vs) == len({(s["rel"].lower(), s["attach"].lower()) for s in skins}))
check("the shown skin comes first", vs and vs[0]["default"] and vs[0]["skins"] == {key: 0})
check("its factions are skin 0's", vs and set(vs[0]["factions"]) == set(skins[0]["factions"]))
check("every faction is in exactly one variant",
      sorted(f for v in vs for f in v["factions"]) == sorted({f for s in skins for f in s["factions"]}))
moved = skins[1]["factions"][0]
va = armbake.faction_variants(project, mod_of, assign={moved: vs[0]["id"], "my_new_faction": vs[1]["id"]})
check("an assignment moves a faction onto another skin",
      moved in va[0]["factions"] and not any(moved in v["factions"] for v in va[1:]))
check("and adds a faction the source does not list",
      any("my_new_faction" in v["factions"] for v in va))
only = skins[-1]["factions"]
emptied = armbake.faction_variants(project, mod_of, assign={f: vs[0]["id"] for f in vs[-1]["factions"]})
check("a skin every faction was moved off is not baked", len(emptied) == len(vs) - 1)
listed = armbake.faction_skin_list(project, mod_of, settings={"faction_skins": {
    "mode": "per", "assign": {f: vs[0]["id"] for f in vs[-1]["factions"]}}})
check("but the panel still lists it, so a faction can go back", len(listed["skins"]) == len(vs)
      and any(not r["factions"] for r in listed["skins"]))
check("an assignment to an unknown skin is ignored",
      armbake.faction_variants(project, mod_of, assign={moved: "nope"}) == vs)

# ---- 1b) two faction-skinned parts, each chosen on its own --------------------
ENTRY2 = "mordor_captain_early_flag"
key2 = f"{mod.name}|{ENTRY2}"
e2 = mod.modeldb.by_name().get(ENTRY2)
if e2 is not None:
    v2 = mesh.entry_view(e2, mod.data, mod)
    m2 = mesh.read_mesh(mod.data / v2["lods"][0]["rel"])
    two = {"assets": project["assets"] + [{"mod": mod.name, "entry": ENTRY2, "skin": 0}], "collections": [],
           "objects": project["objects"] + [
               {"id": 100 + i, "name": g.name, "mesh": g.texture_group, "flag": g.flag,
                "src": [{"asset": key2, "group": i}], "t": [0, 0, 0], "r": [0, 0, 0], "s": [1, 1, 1]}
               for i, g in enumerate(m2.groups)]}
    lst = armbake.faction_skin_list(two, mod_of, settings={"faction_skins": {"mode": "per"}})
    check("two parts: the panel lists both, each with its skins",
          sorted(x["key"] for x in lst["parts"]) == sorted([key, key2])
          and all(len(x["skins"]) >= 2 for x in lst["parts"]))
    check("two parts: each faction's skin is given per part",
          all(set(w) == {key, key2} for w in lst["wears"].values()))
    f0 = sorted(lst["wears"])[0]
    now = lst["wears"][f0]
    pick = {key2: (now[key2] + 1) % len(v2["skins"])}
    after = armbake.faction_skin_list(two, mod_of, settings={"faction_skins": {"mode": "per", "assign": {f0: pick}}})
    check("two parts: one part's skin changed alone, the other kept",
          after["wears"][f0] == dict(now, **pick))
    combos = {r["id"] for r in lst["skins"]}
    check("a choice no source faction makes becomes a sheet of its own",
          any(f0 in r["factions"] for r in after["skins"])
          and (armbake.skin_id(after["wears"][f0]) in combos or len(after["skins"]) >= len(lst["skins"])))

tmp = Path(tempfile.mkdtemp(prefix="ut_facskin_"))
try:
    # ---- 2) the bake, kept and baked anew --------------------------------------
    per = {"faction_skins": {"mode": "per", "assign": {}}}
    got = armbake.bake(project, mod_of, per, str(tmp / "kept"), "flag")
    others = [v for v in vs if not v["default"]]
    check("kept: a skin list for each other skin",
          [sorted(x["factions"]) for x in got["faction_skins"]] == [sorted(v["factions"]) for v in others])
    man = json.loads((tmp / "kept" / "flag.factions.json").read_text(encoding="utf-8"))
    check("kept: <stem>.factions.json names them",
          len(man["variants"]) == len(others))
    check("kept: each variant's sheets and normal maps are there",
          all((tmp / "kept" / f"{n}.texture").is_file() and (tmp / "kept" / f"{n}_normal.texture").is_file()
              for v in man["variants"] for n in v["sheets"].values()))
    check("kept: a sheet no skin changes is not copied for each (this flag's main sheet)",
          all(v["sheets"]["main"] == "flag" for v in man["variants"]))
    # this flag's colours are on its attachment sheet
    a = (tmp / "kept" / "flag_attach.texture").read_bytes()
    b = (tmp / "kept" / f"{man['variants'][0]['sheets']['attach']}.texture").read_bytes()
    check("kept: a variant's attachment sheet is not the shown one", a != b)

    base = armbake.bake(project, mod_of, {"rebake": True}, str(tmp / "plain"), "flag")
    anew = armbake.bake(project, mod_of, dict(per, rebake=True), str(tmp / "anew"), "flag")
    check("baked anew: the variants are written too", len(anew["faction_skins"]) == len(others))
    man2 = json.loads((tmp / "anew" / "flag.factions.json").read_text(encoding="utf-8"))
    check("baked anew: the unchanged main sheet is shared, the flag sheet is not",
          all(v["sheets"]["main"] == "flag" and v["sheets"]["attach"] != "flag_attach" for v in man2["variants"]))
    check("baked anew: the mesh is the same with or without them",
          (tmp / "plain" / "flag.mesh").read_bytes() == (tmp / "anew" / "flag.mesh").read_bytes())
    check("without the setting nothing is listed and no list is written",
          not base.get("faction_skins") and not (tmp / "plain" / "flag.factions.json").exists())

    one = armbake.bake(project, mod_of, {"faction_skins": {"mode": "one", "one": vs[1]["id"]}},
                       str(tmp / "one"), "flag")
    check("one skin: no variants", not one.get("faction_skins")
          and not (tmp / "one" / "flag.factions.json").exists())
    check("one skin: the sheet is the skin named",
          (tmp / "one" / "flag_attach.texture").read_bytes() == b)

    # ---- 3) the preview ----------------------------------------------------------
    pv = armbake.preview(project, mod_of, per, skins=True)
    check("the preview lists every skin with its factions",
          [sorted(r["factions"]) for r in pv["faction_skins"]] == [sorted(v["factions"]) for v in vs])
    check("each with a picture of the sheet that differs",
          all(r["art"].get("attach", "").startswith("data:image/png") for r in pv["faction_skins"]))

    lst = armbake.faction_skin_list(project, mod_of, settings=per)
    check("the panel's list names each skin by the sheet that sets it apart",
          lst["mode"] == "per" and all(r["name"] for r in lst["skins"])
          and len({r["name"] for r in lst["skins"]}) == len(lst["skins"]))
    check("the UV menu's art draws no skins", not armbake.preview(project, mod_of, per, side=256)["faction_skins"])

    # ---- 4) the install ----------------------------------------------------------
    fs = armunit.faction_sheets(str(tmp / "kept"), "flag")
    check("the install reads which sheet each faction wears",
          set(fs) == {f for v in others for f in v["factions"]})
    dest = Path(tempfile.mkdtemp(prefix="ut_facdest_"))
    (dest / "data" / "unit_models").mkdir(parents=True)
    shutil.copy2(MOD / "data/unit_models/battle_models.modeldb", dest / "data/unit_models/battle_models.modeldb")
    dmod = Mod(dest)
    files = armunit.baked_files(str(tmp / "kept"), "flag")
    nm = edit.NewModel(name="flag_test", clone_from=ENTRY, dest_dir="unit_models/test",
                       mesh_src=files["mesh_src"], texture_src=files["texture_src"],
                       normal_src=files["normal_src"], attach_texture_src=files.get("attach_texture_src", ""),
                       attach_normal_src=files.get("attach_normal_src", ""), faction_textures=fs)
    p = edit.EditPlan(mod=dmod, unit_type="", request=edit.request_from_dict({}))
    edit._plan_new_model(p, dmod, nm, dmod.modeldb.by_name(), set())
    raw = p.new_entries[0][1]
    slots = modeldb.path_slots_raw(raw, pad=p.new_entries[0][2])
    tex = {s["faction"].lower(): s["value"] for s in slots if s["kind"] == "texture" and s["group"] == "main"}
    first_other = others[0]["factions"][0]
    check("a faction of another skin points at its own sheet",
          tex.get(first_other, "").endswith(f"{man['variants'][0]['sheets']['main']}.texture"))
    shown = vs[0]["factions"][0]
    check("a faction of the shown skin points at the main sheet", tex.get(shown, "").endswith("/flag.texture"))
    att = {s["faction"].lower(): s["value"] for s in slots if s["kind"] == "texture" and s["group"] == "attach"}
    check("its attachment record points at its own flag sheet",
          att.get(first_other, "").endswith(f"{man['variants'][0]['sheets']['attach']}.texture"))
    check("the shown skin's faction keeps the shown flag sheet", att.get(shown, "").endswith("/flag_attach.texture"))
    copies = [rel for _src, rel in p.copies]
    check("each distinct sheet is copied into the mod once", len(copies) == len(set(copies)))
    check("no error planning the entry", not p.errors)
    # ---- 5) characters and mounts: a clone that lists fewer factions ----------
    own = {"england": fs[first_other], "no_such_faction": fs[first_other]}
    for clone in ("goblin_king", "mount_naru_horse"):
        ce = dmod.modeldb.by_name().get(clone)
        if ce is None:
            check(f"{clone}: in the mod", False)
            continue
        nm2 = edit.NewModel(name=f"{clone}_t", clone_from=clone, dest_dir="unit_models/test",
                            mesh_src=files["mesh_src"], texture_src=files["texture_src"],
                            normal_src=files["normal_src"], attach_texture_src=files.get("attach_texture_src", ""),
                            attach_normal_src=files.get("attach_normal_src", ""), faction_textures=own)
        p2 = edit.EditPlan(mod=dmod, unit_type="", request=edit.request_from_dict({}))
        edit._plan_new_model(p2, dmod, nm2, dmod.modeldb.by_name(), set())
        sl = modeldb.path_slots_raw(p2.new_entries[0][1], pad=p2.new_entries[0][2])
        main = {x["faction"].lower(): x["value"] for x in sl if x["kind"] == "texture" and x["group"] == "main"}
        check(f"{clone} ({', '.join(ce.factions())}): a record is added for a faction with a sheet",
              "england" in main and "england" not in ce.factions())
        want = own["england"].get("texture_src", "").replace("\\", "/").split("/")[-1]
        check(f"{clone}: it points at that faction's sheet", main.get("england", "").endswith(want))
        check(f"{clone}: the clone's own factions keep theirs",
              all(main.get(f, "").endswith("/flag.texture") for f in ce.factions() if f not in own))
        check(f"{clone}: a faction the mod has not got is not added, and is reported",
              "no_such_faction" not in main and any("no_such_faction" in w for w in p2.warnings))
        att2 = {x["faction"].lower(): x["value"] for x in sl if x["kind"] == "texture" and x["group"] == "attach"}
        want_att = own["england"].get("attach_texture_src", "").replace("\\", "/").split("/")[-1]
        check(f"{clone}: its attachment record points at its own flag sheet"
              + (" (the clone had none, so they were added first)" if not ce.attach_textures else ""),
              want_att and att2.get("england", "").endswith(want_att))
        check(f"{clone}: the other factions' attachment records wear the shown flag",
              all(v.endswith("/flag_attach.texture") for f, v in att2.items() if f not in own))
        check(f"{clone}: nothing says the attachment sheets go unused",
              not any("attachment halves" in w for w in p2.warnings))
        check(f"{clone}: no error", not p2.errors)
    shutil.rmtree(dest, ignore_errors=True)

    # ---- 6) the sheets renamed ---------------------------------------------------
    ren = {"faction_skins": {"mode": "per", "names": {others[0]["id"]: "My Flag Sheet", others[1]["id"]: "my_flag_sheet"}}}
    rn = armbake.bake(project, mod_of, ren, str(tmp / "named"), "flag")
    man3 = json.loads((tmp / "named" / "flag.factions.json").read_text(encoding="utf-8"))
    names = [v["sheets"]["attach"] for v in man3["variants"]]
    check("a sheet given a name is written under it, cleaned as the bake cleans names",
          "My_Flag_Sheet_attach" in names and (tmp / "named" / "My_Flag_Sheet_attach.texture").is_file())
    check("two sheets given the same name are kept apart",
          len(set(n.lower() for n in names)) == len(names))
    check("a sheet with no name keeps <stem>_<its first faction>",
          any(n.startswith("flag_") for n in names))
    lst2 = armbake.faction_skin_list(project, mod_of, settings=ren, stem="flag")
    check("the panel shows each sheet's file name, the given ones as given",
          any(r["file"] == "My_Flag_Sheet" and r["own_name"] == "My Flag Sheet" for r in lst2["skins"])
          and next(r for r in lst2["skins"] if r["default"])["file"] == "flag")
    check("the install reads the renamed sheets",
          set(armunit.faction_sheets(str(tmp / "named"), "flag")) == set(fs))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\n" + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
