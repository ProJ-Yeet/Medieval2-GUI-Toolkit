"""The PBR mask M2EX reads beside a colour sheet, baked with it (Discord, 2026-12-25).

M2EX draws a texture ``x.texture`` as PBR when ``x_pbr.texture`` lies beside it.
Nothing names the file (:func:`modeldb.pbr_beside`). Its four channels:

    red      metal (0 or 1, mostly)
    green    ambient occlusion, 1 = open
    blue     glow, as a share of the colour
    alpha    roughness, 1 = matt

The normal map stays the one the model names: under PBR its alpha is not read.
The original game never looks for the file.

A part's mask comes from what its source has, channel by channel:

* a mod's own ``x_pbr`` beside its sheet, copied and turned with the art;
* for a model from disk, the maps its material names (glTF), or the ones beside
  its colour image by their names (:data:`KINDS`), packed ones taken apart;
* a channel nobody gives is the part's material's (:data:`MATERIALS`, or what
  the bake step sets).

:mod:`armbake` calls :func:`render` after it has drawn the sheets.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

from . import armbake, armory

SUFFIX = "_pbr"
#: metal and roughness of each material, where the source says neither
MATERIALS = {"metal": (1.0, 0.35), "fabric": (0.0, 0.9), "leather": (0.0, 0.6), "wood": (0.0, 0.75),
             "skin": (0.0, 0.55), "hair": (0.0, 0.6), "bone": (0.0, 0.5), "other": (0.0, 0.7)}
#: what the game takes for a sheet without a mask: open, no glow, roughness 0.7
NEUTRAL = (0, 255, 0, 178)

#: each kind of map and the endings that mark it. Only for models from disk: in
#: a mod's folder ``x_s`` may as well be a shield's sheet
KINDS = {
    "colour": ("basecolor", "base_color", "basecolour", "albedo", "diffuse", "diff", "color", "colour", "col", "d"),
    "metal": ("metallic", "metalness", "metal"),
    "rough": ("roughness", "rough"),
    "gloss": ("glossiness", "smoothness", "gloss"),
    "spec": ("specular", "spec", "s"),                   # Bannerlord: metal, gloss, occlusion
    "orm": ("occlusionroughnessmetallic", "orm", "arm"),  # occlusion, roughness, metal
    "mr": ("metallicroughness", "metallic_roughness"),   # glTF: -, roughness, metal
    "mask": ("maskmap", "mask_map"),                     # Unity: metal, occlusion, -, smoothness
    "ao": ("ambientocclusion", "ambient_occlusion", "occlusion", "ao"),
    "emit": ("emissive", "emission", "glow"),
}
_ENDS = sorted(((t, k) for k, ts in KINDS.items() for t in ts), key=lambda x: -len(x[0]))
_EXTS = (".png", ".tga", ".dds", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".texture")
#: a mask with what of it is known: ``(RGBA, (metal, ao, glow, roughness))``
Mask = Tuple[np.ndarray, Tuple[bool, bool, bool, bool]]


def settings_of(project: dict, settings: Optional[dict]) -> Optional[dict]:
    """The bake's PBR settings, None when it writes no mask."""
    p = (settings or {}).get("pbr") or project.get("pbr") or {}
    return p if p.get("on") else None


def material(pbr: dict, obj: dict) -> Tuple[int, int, int, int]:
    """What a part's mask holds where its source says nothing."""
    name = obj.get("material") if obj.get("material") in MATERIALS else "other"
    own = (pbr.get("materials") or {}).get(name) or {}
    byte = lambda key, i: int(min(1.0, max(0.0, float(own.get(key, MATERIALS[name][i])))) * 255 + 0.5)
    return byte("metal", 0), 255, 0, byte("rough", 1)


# ---------------------------------------------------------------------------
# what a source has


def _split(stem: str) -> Tuple[str, str]:
    """``("helmet", "rough")`` for ``Helmet_Roughness``, ``(stem, "")`` for no kind."""
    s = stem.lower()
    for end, kind in _ENDS:
        if s.endswith(end) and len(s) > len(end) + 1 and s[-len(end) - 1] in "_-. ":
            return s[:-len(end) - 1].rstrip("_-. "), kind
    return s, ""


@lru_cache(maxsize=32)
def _folder(path: str, _stamp: int) -> Dict[str, Dict[str, str]]:
    out: Dict[str, Dict[str, str]] = {}
    for q in sorted(Path(path).iterdir()):
        if q.suffix.lower() in _EXTS:
            base, kind = _split(q.stem)
            if kind:
                out.setdefault(base, {}).setdefault(kind, str(q))
    return out


def _maps_beside(sheet: str) -> Dict[str, str]:
    p = Path(sheet)
    if not p.parent.is_dir():
        return {}
    found = dict(_folder(str(p.parent), p.parent.stat().st_mtime_ns).get(_split(p.stem)[0]) or {})
    found.pop("colour", None)
    return found


def own_file(sheet: str) -> str:
    """The mask a game texture has beside it, ""."""
    if not sheet:
        return ""
    p = Path(sheet)
    for ext in dict.fromkeys((p.suffix, ".texture", ".dds", ".tga", ".png")):
        q = p.with_name(p.stem + SUFFIX + ext)
        if q.is_file():
            return str(q)
    return ""


def _joined(maps: Dict[str, np.ndarray], given: dict) -> Optional[Mask]:
    """One mask out of the separate and packed maps of a set."""
    if not maps and not given:
        return None
    h, w = max((m.shape[:2] for m in maps.values()), default=(4, 4))
    out, known = np.empty((h, w, 4), np.uint8), [False] * 4
    out[:] = NEUTRAL

    def put(i: int, kind: str, channel: int, inverse: bool = False) -> None:
        m = maps.get(kind)
        if m is None:
            return
        px = np.asarray(Image.fromarray(m[..., channel]).resize((w, h), Image.BILINEAR)) if m.shape[:2] != (h, w) else m[..., channel]
        out[..., i], known[i] = 255 - px if inverse else px, True

    # the packed ones first: a map of one thing alone says it better
    put(0, "spec", 0); put(3, "spec", 1, True); put(1, "spec", 2)
    put(1, "orm", 0); put(3, "orm", 1); put(0, "orm", 2)
    put(3, "mr", 1); put(0, "mr", 2)
    put(0, "mask", 0); put(1, "mask", 1); put(3, "mask", 3, True)
    put(0, "metal", 0); put(3, "gloss", 0, True); put(3, "rough", 0); put(1, "ao", 0)
    if maps.get("emit") is not None:
        maps = dict(maps, emit=np.repeat(maps["emit"][..., :3].max(axis=2)[..., None], 4, axis=2))
        put(2, "emit", 0)
    # glTF's factors: on their map where it has one, the value itself where not
    for i, key in ((0, "metal"), (3, "rough")):
        if key in given:
            f = min(1.0, max(0.0, float(given[key])))
            out[..., i] = (out[..., i] * f + 0.5).astype(np.uint8) if known[i] else int(f * 255 + 0.5)
            known[i] = True
    return (out, tuple(known)) if any(known) else None


def of_piece(sheets: "armbake._Sheets", pc: dict) -> Tuple[Optional[Mask], Optional[Mask]]:
    """``(main, attachment)`` masks of the sheets a piece is painted from."""
    key = ("pbr", pc.get("asset"), int(pc.get("group") or 0), pc.get("sheet") or "")
    if key in sheets._paths:
        return sheets._paths[key]
    out: List[Optional[Mask]] = []
    for i, sheet in enumerate(sheets.paths(pc)):
        whole = sheets.image(own_file(sheet))
        if whole is not None:
            out.append((whole, (True,) * 4))
            continue
        maps, given = {}, {}
        if sheets.external(pc) and sheet and i == 0:
            maps = _maps_beside(sheet)
            if not pc.get("sheet"):
                named, given = armory.external_pbr(sheets.assets.get(pc.get("asset")) or {}, int(pc.get("group") or 0))
                maps.update(named)
        read = {k: sheets.image(p) for k, p in maps.items()}
        out.append(_joined({k: m for k, m in read.items() if m is not None}, given))
    sheets._paths[key] = (out[0], out[1])
    return sheets._paths[key]


def _filled(mask: Optional[Mask], const, shape) -> np.ndarray:
    """A mask at the art's size, a channel nobody gave filled with the material's."""
    h, w = shape[:2]
    out = np.empty((h, w, 4), np.uint8)
    out[:] = const
    if mask is not None:
        px, known = mask
        for i in range(4):
            if known[i]:
                band = px[..., i]
                out[..., i] = band if band.shape == (h, w) else np.asarray(
                    Image.fromarray(band).resize((w, h), Image.BILINEAR))
    return out


def _of_block(sheets, b, const) -> Optional[np.ndarray]:
    """The block's mask laid out as its art is, None when the source has none."""
    _sid, img, base, span, pc = b.src
    if img is None:
        return None
    main, att = of_piece(sheets, pc)
    if main is None and att is None:
        return None
    if sheets.external(pc):
        return _filled(main, const, img.shape)
    if span == 2.0:
        half = (img.shape[0], img.shape[1] // 2)
        return np.concatenate([_filled(main, const, half), _filled(att or main, const, half)], axis=1)
    mine = (att or main) if int(base) % 2 == 1 and sheets.paths(pc)[1] else main
    return _filled(mine, const, img.shape) if mine is not None else None


def has_source(sheets, b) -> bool:
    """Whether the block's source says anything of its metal or roughness."""
    main, att = of_piece(sheets, b.src[4])
    return any(m is not None and (m[1][0] or m[1][3]) for m in (main, att))


# ---------------------------------------------------------------------------
# the sheets


def render(st: dict, pbr: dict, image_of) -> Dict[str, np.ndarray]:
    """``{sheet: mask}`` for a packed bake, on the layout of its colour sheets."""
    out = {}
    for s in armbake.SHEETS:
        size = st["per"][s]["size"]
        if not size:
            continue
        margin = armbake.margin_px(st["margin_pct"], size)
        canvas = np.empty((size, size, 4), np.uint8)
        canvas[:] = NEUTRAL
        for b in st["per"][s]["blocks"]:
            const = material(pbr, b.islands[0].obj)
            shape = b.shape(margin)
            x, y = b.x - margin, b.y - margin
            h, w = shape.shape
            ax, ay, bx, by = max(0, x), max(0, y), min(size, x + w), min(size, y + h)
            keep = shape[ay - y:by - y, ax - x:bx - x]
            src = _of_block(st["sheets"], b, const)
            px = const if src is None else armbake._block_pixels(st, b, margin, image_of, src, True)[
                ay - y:by - y, ax - x:bx - x][keep]
            canvas[ay:by, ax:bx][keep] = px
        out[s] = canvas
    return out


def render_kept(kept: dict, pbr: dict, objs: List[dict], assets: Dict[str, dict], mod_of, image_of) -> Dict[str, np.ndarray]:
    """The same for sheets an export keeps as they are: the mask they have, and
    each part's material drawn under its own triangles where they have none."""
    sheets = armbake._Sheets(assets, mod_of, image_of)
    masks = of_piece(sheets, kept["piece"])
    out = {}
    for i, s in enumerate(armbake.SHEETS):
        path = kept["main" if s == "main" else "attach"]
        if not path:
            continue
        W, H = image_of(path).size
        canvas = np.empty((H, W, 4), np.uint8)
        canvas[:] = NEUTRAL
        if masks[i] is None or not all(masks[i][1]):
            for o in objs:
                m = armory.object_mesh(o, assets, mod_of)
                polys = []
                for g in m.groups:
                    for at in range(0, len(g.indices), 3):
                        tri = [(m.uvs[v * 2] - i, m.uvs[v * 2 + 1]) for v in g.indices[at:at + 3]]
                        if any(-1e-3 <= u <= 1 + 1e-3 for u, _v in tri):
                            polys.append([(u * W, v * H) for u, v in tri])
                if polys:
                    canvas[armbake._draw(polys, 2, W, H)[2:-2, 2:-2]] = material(pbr, o)
        if masks[i] is not None:
            known = np.array(masks[i][1])
            canvas[..., known] = _filled(masks[i], NEUTRAL, (H, W))[..., known]
        out[s] = canvas
    return out


def write(out: Path, name: str, mask: Optional[np.ndarray]) -> List[str]:
    """The mask of the sheet ``name`` written beside it. With none, the pair an
    earlier bake of the same name left is taken away: it fits another layout."""
    if mask is not None:
        return armbake._write_sheet(out, name + SUFFIX, mask, normal=True)
    old = [out / f"{name}{SUFFIX}{ext}" for ext in (".texture", ".png")]
    if all(p.is_file() for p in old):
        for p in old:
            p.unlink()
    return []
