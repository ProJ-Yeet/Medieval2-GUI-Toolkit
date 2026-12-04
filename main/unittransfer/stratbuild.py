"""A campaign map (strat) model from an Armory bake.

Ported from the user's Medieval 2 Toolkit Blender add-on (tasks/strat_model.py,
strat_data.py, strat_cas_export.py), which turns a battle unit into a strat
model inside Blender. The same steps, on the Armory's own output instead of a
Blender rig:

1. every vertex keeps its strongest bone, and a bone the strat skeleton has not
   got (clavicles, jaw, weapon and shield bones, anything custom) is folded into
   the strat bone that stands for it;
2. the main and attachment sheets become one texture: the bake's UVs already
   address them as one image (main u 0-1, attach u 1-2), so side by side in a
   2:1 atlas every u simply halves;
3. each vertex is stored relative to its bone's place in the strat skeleton,
   the way a strat ``.cas`` keeps them, and written with ``cas.write_cas``.

The battle model's space and the strat skeleton's are the same (y up, right
is +x, the pelvis at the origin, the head at 0.66), measured on Divide and
Conquer's own models, so nothing is moved.

``plan`` / ``apply`` install it: ``data/models_strat/<name>.cas``, its texture
``data/models_strat/textures/<name>.tga.dds``, and a ``descr_model_strat.txt``
entry copied from one the mod already has, all undone by Log's Undo.
"""
from __future__ import annotations

import io
import re
import shutil
import time
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import cas, config, mesh, stratmap
from . import i18n as _i18n
from . import keyblock as kb
from .logutil import file_op, log

# The strat skeleton: (bone, parent, head in the model's space). From the
# kit's strat_data.STRAT_BONES (Blender, z up), turned to y up as its
# strat_cas_export does; DaC's dale_general.cas has the same pivots.
STRAT_BONES: List[Tuple[str, str, Tuple[float, float, float]]] = [
    ("bone_pelvis", "", (0.0, 0.0, 0.0)),
    ("bone_RThigh", "bone_pelvis", (0.09523902, 0.00075231, 8.19564e-08)),
    ("bone_Rlowerleg", "bone_RThigh", (0.1186518, -0.4638515, -0.004995093)),
    ("bone_Rfoot", "bone_Rlowerleg", (0.1418080, -0.8644766, -0.01740009)),
    ("bone_abs", "bone_pelvis", (-2e-08, 0.2124624, -2.23517e-08)),
    ("bone_torso", "bone_abs", (-0.00029457, 0.4240205, 0.0)),
    ("bone_head", "bone_torso", (-0.00035631, 0.6589939, 0.0)),
    ("bone_cloak_top", "bone_torso", (0.00371941, 0.3396939, -0.2039877)),
    ("bone_cloak_mid", "bone_cloak_top", (0.00371945, 0.07939978, -0.2737334)),
    ("bone_cloak_bottom", "bone_cloak_mid", (0.00371950, -0.1806268, -0.3434074)),
    ("bone_Rupperarm", "bone_torso", (0.1783193, 0.5022484, -0.02390071)),
    ("bone_Relbow", "bone_Rupperarm", (0.4805275, 0.5133376, -0.03768679)),
    ("bone_Rhand", "bone_Relbow", (0.7643642, 0.5103310, -0.01133226)),
    ("bone_Lupperarm", "bone_torso", (-0.1783194, 0.5022483, -0.02390068)),
    ("bone_Lelbow", "bone_Lupperarm", (-0.4805276, 0.5133374, -0.03768676)),
    ("bone_Lhand", "bone_Lelbow", (-0.7643642, 0.5103309, -0.01133214)),
    ("bone_LThigh", "bone_pelvis", (-0.09523902, 0.00075235, 2.98023e-08)),
    ("bone_Llowerleg", "bone_LThigh", (-0.1186517, -0.4638512, -0.004995219)),
    ("bone_Lfoot", "bone_Llowerleg", (-0.1418078, -0.8644764, -0.01740020)),
]
ROOT = "Scene_Root"
PARTICLE = "Particle View 01"     # the campaign map hangs effects off it

# a battle bone the strat skeleton lacks -> the strat bone that carries it
# (the kit's BATTLE_BONE_FALLBACK, plus the names DaC's rigs use)
FOLD = {
    "bone_rclavical": "bone_torso", "bone_lclavical": "bone_torso",
    "bone_jaw": "bone_head", "bone_eyebrow": "bone_head",
    "bone_weapon_group01": "bone_Rhand", "bone_weapon_group02": "bone_Rhand",
    "bone_weapon_group03": "bone_Lhand", "bone_weapon_group04": "bone_Rhand",
}
# beyond 10,000 triangles the campaign map crashes on load (the kit's limit)
TRIANGLE_LIMIT = 10000
TRIANGLE_CAUTION = 7000


class StratError(ValueError):
    pass


def skeleton() -> Tuple[List[str], List[int], array, List[Tuple[float, float, float]]]:
    """``(nodes, parents, pivots, world)``: the root, the body, the particle node."""
    nodes = [ROOT] + [b for b, _p, _h in STRAT_BONES] + [PARTICLE]
    index = {n: i for i, n in enumerate(nodes)}
    world = [(0.0, 0.0, 0.0)] + [h for _b, _p, h in STRAT_BONES] + [(0.0, 0.0, 0.0)]
    parents = [-1] + [index[p] if p else 0 for _b, p, _h in STRAT_BONES] + [0]
    pivots = array("f")
    for i, p in enumerate(parents):
        w = world[i]
        base = world[p] if p >= 0 else (0.0, 0.0, 0.0)
        pivots.extend((w[0] - base[0], w[1] - base[1], w[2] - base[2]))
    return nodes, parents, pivots, world


def _strongest(m: mesh.MeshFile, v: int) -> int:
    """The bone (index into ``m.bones``) a vertex leans on most; -1 for none.

    A .mesh keeps two weights a vertex, the first one's bone in byte 2 and the
    second's in byte 1 (see armory.object_mesh)."""
    if len(m.bone_ids) < v * 4 + 4 or len(m.weights) < v * 2 + 2:
        return -1
    w0, w1 = m.weights[v * 2], m.weights[v * 2 + 1]
    if w0 <= 0 and w1 <= 0:
        return -1
    b = m.bone_ids[v * 4 + 2] if w0 >= w1 else m.bone_ids[v * 4 + 1]
    return b if b < len(m.bones) else -1


def bone_map(m: mesh.MeshFile, used: Dict[int, List[int]],
             world: Sequence[Tuple[float, float, float]], nodes: Sequence[str]) -> Tuple[Dict[int, int], List[str]]:
    """Each battle bone that holds vertices -> the strat node they go to.

    By name first (case-blind), then the fold table, then by what the name says
    (a clavicle to the torso, a shield to the left hand, a weapon to the hand it
    sits nearest), and last to the strat bone nearest the bone's vertices.
    Returns the map and one line per bone that was folded."""
    by_name = {n.lower(): i for i, n in enumerate(nodes)}
    out: Dict[int, int] = {}
    notes: List[str] = []
    body = range(1, len(nodes) - 1)

    def centre(vs):
        n = len(vs) or 1
        return tuple(sum(m.positions[v * 3 + k] for v in vs) / n for k in range(3))

    def nearest(c, among):
        return min(among, key=lambda i: sum((c[k] - world[i][k]) ** 2 for k in range(3)))

    hands = [by_name["bone_rhand"], by_name["bone_lhand"]]
    for b, vs in used.items():
        name = (m.bones[b] if b < len(m.bones) else "").lower()
        if name in by_name and by_name[name] not in (0, len(nodes) - 1):
            out[b] = by_name[name]
            continue
        target = FOLD.get(name)
        if target is not None:
            out[b] = by_name[target.lower()]
        elif "clav" in name:
            out[b] = by_name["bone_torso"]
        elif "jaw" in name or "eye" in name or "head" in name:
            out[b] = by_name["bone_head"]
        elif "shield" in name:
            out[b] = by_name["bone_lhand"]
        elif any(k in name for k in ("weapon", "sword", "spear", "bow", "arrow", "axe", "mace")):
            out[b] = nearest(centre(vs), hands)
        else:
            out[b] = nearest(centre(vs), body)
        notes.append(f"{name or b} -> {nodes[out[b]]}")
    return out, notes


def build_scene(m: mesh.MeshFile, texture: str, halve_u: bool) -> Tuple[cas.CasScene, List[str]]:
    """The strat ``.cas`` scene for a baked model: one mesh per group."""
    nodes, parents, pivots, world = skeleton()
    report: List[str] = []
    used: Dict[int, List[int]] = {}
    pick: Dict[int, int] = {}
    loose: List[int] = []
    for v in range(m.vertices):
        b = _strongest(m, v)
        pick[v] = b
        if b < 0:
            loose.append(v)
        else:
            used.setdefault(b, []).append(v)
    if not used:
        raise StratError(_i18n.msg("eng.stratbuild.no_weights",
                                   "the model has no bone weights; a strat model moves with its skeleton"))
    to_node, folded = bone_map(m, used, world, nodes)
    if folded:
        report.append(_i18n.msg("eng.stratbuild.folded", "bones the strat skeleton has not got, folded: {bones}",
                                bones=", ".join(folded)))
    node_of = {v: to_node[b] for v, b in pick.items() if b >= 0}
    if loose:
        # the kit's weldUnweighted: the nearest weighted vertex's bone
        weighted = list(node_of)
        for v in loose:
            p = (m.positions[v * 3], m.positions[v * 3 + 1], m.positions[v * 3 + 2])
            near = min(weighted, key=lambda w: (m.positions[w * 3] - p[0]) ** 2
                       + (m.positions[w * 3 + 1] - p[1]) ** 2 + (m.positions[w * 3 + 2] - p[2]) ** 2)
            node_of[v] = node_of[near]
        report.append(_i18n.msg("eng.stratbuild.welded", "{n} vertices with no weight took their nearest neighbour's bone",
                                n=len(loose)))
    scene = cas.CasScene(source="", version=3.2, key_times=array("f", [0.0]))
    scene.nodes, scene.parents, scene.pivots = nodes, parents, pivots
    scene.materials = [cas.CasMaterial(texture=texture)]
    for g in m.groups:
        if not g.indices:
            continue
        obj = cas.CasObject(name=g.texture_group or g.name or "part", skinned=True, material=0)
        local: Dict[int, int] = {}
        for v in g.indices:
            if v not in local:
                local[v] = len(local)
                n = node_of[v]
                w = world[n]
                obj.positions.extend((m.positions[v * 3] - w[0], m.positions[v * 3 + 1] - w[1],
                                      m.positions[v * 3 + 2] - w[2]))
                obj.normals.extend((m.normals[v * 3], m.normals[v * 3 + 1], m.normals[v * 3 + 2])
                                   if len(m.normals) >= v * 3 + 3 else (0.0, 1.0, 0.0))
                u, t = (m.uvs[v * 2], m.uvs[v * 2 + 1]) if len(m.uvs) >= v * 2 + 2 else (0.0, 0.0)
                obj.uvs.extend((u / 2.0 if halve_u else u, t))
                obj.bones.append(n)
            obj.indices.append(local[v])
        scene.objects.append(obj)
    if not scene.objects:
        raise StratError(_i18n.msg("eng.stratbuild.no_triangles", "the model has no triangles"))
    tris = scene.triangles
    if tris > TRIANGLE_LIMIT:
        report.append(_i18n.msg("eng.stratbuild.too_many", "{n:,} triangles: the campaign map crashes past {limit:,}; lower the model first",
                                n=tris, limit=TRIANGLE_LIMIT))
    elif tris > TRIANGLE_CAUTION:
        report.append(_i18n.msg("eng.stratbuild.many", "{n:,} triangles, close to the campaign map's {limit:,}",
                                n=tris, limit=TRIANGLE_LIMIT))
    cas.write_cas(scene)          # refuses what the game could not open, before anything is staged
    return scene, report


def atlas(main, attach):
    """One image for a strat model: the main sheet, and the attachment sheet
    beside it at the same size when the model uses one."""
    from PIL import Image
    if attach is None:
        return main.convert("RGBA"), False
    w, h = main.size
    out = Image.new("RGBA", (w * 2, h))
    out.paste(main.convert("RGBA"), (0, 0))
    out.paste(attach.convert("RGBA").resize((w, h)), (w, 0))
    return out, True


# ---------------------------------------------------------------------------
# install


@dataclass
class StratPlan:
    mod: object = None
    name: str = ""
    cas_bytes: bytes = b""
    dds_bytes: bytes = b""
    strat_text: str = ""
    files: List[str] = field(default_factory=list)     # data-relative, written
    changes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    triangles: int = 0

    def summary(self) -> str:
        return "\n".join([f"models_strat/{self.name}.cas"] + ["  " + c for c in self.changes])

    def payload(self) -> dict:
        return {"name": self.name, "files": list(self.files), "changes": list(self.changes),
                "warnings": list(self.warnings), "errors": list(self.errors),
                "triangles": self.triangles, "ok": not self.errors}


NAME_RE = re.compile(r"[A-Za-z0-9_\-]+")


def templates(mod) -> List[dict]:
    """The mod's strat entries a new one can copy its settings from."""
    return [{"name": e.name, "skeleton": e.skeleton, "factions": e.factions}
            for e in stratmap.strat_file(mod).entries if e.skeleton]


def _entry_text(template: "stratmap.StratEntry", name: str, factions: Sequence[str], eol: str) -> str:
    """The template's block with its name, textures and model replaced."""
    tex = f"models_strat/textures/{name}.tga"
    out: List[str] = []
    textures_done = model_done = False
    for line in template.raw.splitlines():
        body = line.split(";", 1)[0]
        parts = body.split(None, 1)
        key = parts[0].lower() if parts else ""
        indent = re.match(r"\s*", line).group(0)
        gap = body[len(indent) + len(parts[0]):len(body) - len(body[len(indent) + len(parts[0]):].lstrip())] if parts else ""
        gap = gap or "\t\t\t\t"
        if key == "type":
            out.append(f"{indent}type{gap}{name}")
        elif key in ("texture", "texture_no_move"):
            if not textures_done:
                out += [f"{indent}{parts[0]}{gap}{f}, {tex}" for f in factions]
                textures_done = True
        elif key.startswith("model_flexi") or key in ("model_rigid", "model"):
            if not model_done:
                out.append(f"{indent}{parts[0]}{gap}models_strat/{name}.cas, max")
                model_done = True
        else:
            out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return eol.join(out) + eol + eol


def plan(mod, req: dict) -> StratPlan:
    """What installing the bake as strat model ``req['name']`` would write.

    ``req``: ``bake_folder`` and ``stem`` (the Armory bake), ``name``,
    ``template`` (an existing entry to copy skeleton, scale and the rest from),
    ``factions`` (who it dresses: a ``texture`` line each)."""
    from PIL import Image
    from .armbake import dds_with_mipmaps
    name = (req.get("name") or "").strip()
    p = StratPlan(mod=mod, name=name)
    if not NAME_RE.fullmatch(name):
        p.errors.append(_i18n.msg("eng.stratbuild.bad_name", "give the strat model a name of letters, digits, _ and -"))
        return p
    sf = stratmap.strat_file(mod)
    if name.lower() in sf.by_name():
        p.errors.append(_i18n.msg("eng.stratbuild.taken", "{mod} already has a strat model {name}", mod=mod.name, name=name))
    if (Path(mod.data) / "models_strat" / f"{name}.cas").exists():
        p.errors.append(_i18n.msg("eng.stratbuild.file_taken", "models_strat/{name}.cas is already in the mod", name=name))
    template = sf.by_name().get(str(req.get("template") or "").lower())
    if template is None:
        p.errors.append(_i18n.msg("eng.stratbuild.no_template", "choose a strat model to copy the settings from"))
    factions = [f.strip() for f in (req.get("factions") or []) if str(f).strip()]
    if not factions:
        p.errors.append(_i18n.msg("eng.stratbuild.no_factions", "choose at least one faction it dresses"))
    folder = Path(str(req.get("bake_folder") or ""))
    stem = str(req.get("stem") or "")
    src = folder / f"{stem}.mesh"
    if not src.is_file():
        p.errors.append(_i18n.msg("eng.stratbuild.no_bake", "export the model first: {path} is not there", path=str(src)))
    if p.errors:
        return p
    try:
        m = mesh.read_mesh(src)
        main_png = folder / f"{stem}.png"
        attach_png = folder / f"{stem}_attach.png"
        if not main_png.is_file():
            raise StratError(_i18n.msg("eng.stratbuild.no_sheet", "{name} is not beside the model", name=main_png.name))
        main = Image.open(main_png)
        attach = Image.open(attach_png) if attach_png.is_file() else None
        sheet, halve = atlas(main, attach)
        scene, report = build_scene(m, f"textures\\{name}.tga", halve)
    except (StratError, cas.CasError, mesh.MeshError, OSError) as e:
        p.errors.append(str(e))
        return p
    p.triangles = scene.triangles
    if p.triangles > TRIANGLE_LIMIT:
        p.errors.append(report.pop())
    p.warnings += report
    p.cas_bytes = cas.write_cas(scene)
    p.dds_bytes = dds_with_mipmaps(sheet)
    text = sf.to_text()
    eol = "\r\n" if "\r\n" in text else "\n"
    if text and not text.endswith(("\n", "\r")):
        text += eol
    p.strat_text = text + eol + _entry_text(template, name, factions, eol)
    p.files = [f"models_strat/{name}.cas", f"models_strat/textures/{name}.tga.dds", stratmap.REL]
    p.changes.append(_i18n.msg("eng.stratbuild.change", "{name}: {objects} meshes, {tris:,} triangles, settings of {source}, for {factions}",
                               name=name, objects=len(scene.objects), tris=p.triangles,
                               source=template.name, factions=", ".join(factions)))
    return p


def assign_slot(mod, wear: dict) -> Optional[dict]:
    """The descr_character.txt line a faction's generals (``kind`` general:
    the ``named character`` block) or captains (``general`` block) take their
    first strat model from: ``{line, now, faction, kind}``, or None."""
    from . import charmodels
    out = charmodels.faction_models(mod, str(wear.get("faction") or ""))
    kind = wear.get("kind") or "general"
    for item in out.get("named" if kind == "general" else "captain") or []:
        if item.get("slots"):
            first = item["slots"][0]
            return {"line": first["line"], "now": first["model"], "faction": out.get("faction"),
                    "kind": kind, "shared": [f for f in item.get("factions") or []
                                             if f.lower() != str(out.get("faction")).lower()]}
    return None


def apply(p: StratPlan) -> dict:
    """Write the strat model, its texture and its entry; Undo takes all three back."""
    if p.errors or not p.cas_bytes:
        raise StratError("; ".join(p.errors) or "nothing to write")
    mod = p.mod
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    data = Path(mod.data)
    manifest = {"backed_up": [], "created": []}
    entry_path = data / stratmap.REL
    if entry_path.is_file():
        bpath = backup_root / "data" / stratmap.REL
        bpath.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(entry_path, bpath)
        file_op("BACKUP", entry_path, f"-> {bpath}")
        manifest["backed_up"].append(stratmap.REL)
    else:
        manifest["created"].append(stratmap.REL)
    for rel, raw in ((f"models_strat/{p.name}.cas", p.cas_bytes),
                     (f"models_strat/textures/{p.name}.tga.dds", p.dds_bytes)):
        t = data / rel
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_bytes(raw)
        manifest["created"].append(rel)
        file_op("WRITE", t, f"{len(raw)} bytes")
    kb.write_text(entry_path, p.strat_text, stratmap.ENCODING)
    file_op("WRITE", entry_path, f"{len(p.strat_text)} chars")
    rec = {
        "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "stratbuild", "action": "create",
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": p.name, "resolved_type": p.name,
        "options": {}, "applied": True, "undone": False, "note": "",
        "summary": p.summary(), "warnings": list(p.warnings),
        "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("STRAT  built %s in %s (%d triangles), id=%s", p.name, mod.name, p.triangles, tid)
    if hasattr(mod, "drop_caches"):
        mod.drop_caches()
    return {"id": tid, "record": rec}
