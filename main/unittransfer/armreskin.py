"""Armory Reskin mode: a faction's own colours for a model, the mesh untouched.

The Armory's dye (``armbake.dye_pixels``, the preview's twin) is painted onto
the entry's own texture, only inside the UV triangles of each part that
carries one, and the result is saved as a new ``.texture`` beside the old. The
chosen factions' texture records then point at it; a faction the entry has no
record for gets one, its normal and attachment sheets those of the skin the
reskin started from. Nothing about the mesh is written: in Reskin mode moving
and hiding parts only help to see, and the page throws them away on leaving.

Planned and applied through ``edit.plan_bmdb`` / ``edit.apply_edit``, so
My Changes shows it and Undo takes it back.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw

from . import armory, config, edit, gamepack, sprites
from . import i18n as _i18n


class ReskinError(ValueError):
    pass


def _source_records(entry, faction: str):
    """The main and attachment records the reskin starts from."""
    def pick(records):
        return next((t for t in records if t.faction.lower() == (faction or "").lower()),
                    records[0] if records else None)
    return pick(entry.main_textures), pick(entry.attach_textures)


def _image(mod, rel: str) -> Optional[Image.Image]:
    from .armbake import default_image_of
    path, _where = gamepack.lookup((rel or "").replace("\\", "/"), mod)
    if path is None or not path.is_file():
        return None
    return default_image_of(str(path)).copy()


def masks(m, dyes: Dict[int, dict], sizes: Dict[str, Tuple[int, int]]) -> Dict[Tuple[str, int], Image.Image]:
    """``(sheet, group) -> mask`` of the texels each dyed group's triangles cover.

    The UVs address both sheets as one image: u 0-1 the main sheet, 1-2 the
    attachment one. A triangle goes to the sheet its centre is on."""
    out: Dict[Tuple[str, int], Image.Image] = {}
    for gi, _d in dyes.items():
        if gi >= len(m.groups):
            continue
        ix = m.groups[gi].indices
        for t in range(len(ix) // 3):
            uv = [(m.uvs[ix[t * 3 + k] * 2], m.uvs[ix[t * 3 + k] * 2 + 1]) for k in range(3)]
            sheet = "attach" if sum(u for u, _v in uv) / 3 >= 1.0 else "main"
            if sheet not in sizes:
                continue
            w, h = sizes[sheet]
            off = 1.0 if sheet == "attach" else 0.0
            mk = out.get((sheet, gi))
            if mk is None:
                mk = out[(sheet, gi)] = Image.new("L", (w, h), 0)
            ImageDraw.Draw(mk).polygon([((u - off) * w, v * h) for u, v in uv], fill=255)
    return out


def recolour(img: Image.Image, mk: Image.Image, dye: dict) -> Image.Image:
    """``img`` with ``dye`` painted where ``mk`` is set, nowhere else."""
    from .armbake import dye_pixels
    arr = np.asarray(img.convert("RGBA"))
    sel = np.asarray(mk) > 0
    if not sel.any():
        return img
    dyed = dye_pixels(arr, dye)
    out = arr.copy()
    out[sel] = dyed[sel]
    return Image.fromarray(out, "RGBA")


_NAME = re.compile(r"[^A-Za-z0-9_\-]")


def plan(mod, req: dict) -> Tuple["edit.EditPlan", dict]:
    """``(edit plan, facts)`` for saving a reskin.

    ``req``: ``entry``; ``source`` (the faction whose skin it starts from);
    ``factions`` (who wears it); ``dyes`` (``{group index: dye}``, the parts
    recoloured); ``name`` (the new texture's file name, no extension).
    The new sheets are written to the Armory's own folder now and copied into
    the mod by the edit, beside the textures they replace."""
    e = mod.modeldb.by_name().get(str(req.get("entry") or "").lower())
    if e is None:
        raise ReskinError(_i18n.msg("eng.armreskin.no_entry", "{mod} has no model entry {entry}",
                                    mod=mod.name, entry=req.get("entry") or ""))
    targets = [str(f).strip().lower() for f in (req.get("factions") or []) if str(f).strip()]
    if not targets:
        raise ReskinError(_i18n.msg("eng.armreskin.no_factions", "choose the factions that wear it"))
    dyes = {int(k): v for k, v in (req.get("dyes") or {}).items() if isinstance(v, dict)}
    if not dyes:
        raise ReskinError(_i18n.msg("eng.armreskin.no_dyes", "recolour at least one part first"))
    name = _NAME.sub("_", str(req.get("name") or "").strip()) or f"{e.name}_{targets[0]}"
    main_rec, attach_rec = _source_records(e, str(req.get("source") or ""))
    if main_rec is None:
        raise ReskinError(_i18n.msg("eng.armreskin.no_texture", "{entry} names no texture", entry=e.name))
    m, _digest = armory._read_entry_mesh(mod, e)
    sheets = {"main": _image(mod, main_rec.texture)}
    if attach_rec is not None and attach_rec.texture:
        sheets["attach"] = _image(mod, attach_rec.texture)
    if sheets["main"] is None:
        raise ReskinError(_i18n.msg("eng.armreskin.unreadable", "{rel} is in neither the mod, the game nor its packs",
                                    rel=main_rec.texture))
    sizes = {s: img.size for s, img in sheets.items() if img is not None}
    changed = set()
    for (sheet, gi), mk in sorted(masks(m, dyes, sizes).items(), key=lambda kv: kv[0][1]):
        sheets[sheet] = recolour(sheets[sheet], mk, dyes[gi])
        changed.add(sheet)
    if not changed:
        raise ReskinError(_i18n.msg("eng.armreskin.nothing_covered", "the recoloured parts cover no texels of the texture"))
    from .armbake import dds_with_mipmaps
    out_dir = armory.ARMORY_DIR / "reskin" / e.name
    out_dir.mkdir(parents=True, exist_ok=True)
    data = Path(mod.data)
    imports: List[dict] = []
    paths: Dict[str, str] = {}
    for sheet in sorted(changed):
        rec = main_rec if sheet == "main" else attach_rec
        folder = str(Path(rec.texture.replace("\\", "/")).parent).replace("\\", "/")
        stem = name if sheet == "main" else f"{name}_attach"
        n, fname = 2, f"{stem}.texture"
        while (data / folder / fname).exists():          # never over a file the mod has
            fname, n = f"{stem}_{n}.texture", n + 1
        src = out_dir / fname
        src.write_bytes(sprites.dds_to_texture(dds_with_mipmaps(sheets[sheet])))
        imports.append({"src": str(src), "dest_dir": folder})
        paths["texture" if sheet == "main" else "attach_texture"] = f"{folder}/{fname}"
    per = {"normal": main_rec.normal}
    if attach_rec is not None:
        per["attach_texture"] = attach_rec.texture
        per["attach_normal"] = attach_rec.normal
    per.update(paths)
    current = [t.faction for t in e.main_textures]
    me = {"entry": e.name, "imports": imports,
          "factions": current + [f for f in targets if f not in current],
          "faction_paths": {f: dict(per) for f in targets}}
    p = edit.plan_bmdb(mod, edit.bmdb_request_from_dict({"model_edits": [me]}))
    return p, {"entry": e.name, "source": main_rec.faction, "factions": targets,
               "files": sorted(paths.values()), "added": [f for f in targets if f not in current]}
