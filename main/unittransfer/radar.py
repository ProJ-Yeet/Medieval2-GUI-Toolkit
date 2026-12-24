"""The radar's two pictures, drawn from the campaign map (Phase 143e).

``radar_map1.tga`` and ``radar_map2.tga`` in the campaign's folder are what the
corner map shows: the whole map stretched over the picture, whatever its size.
The original game zooms from the first to the second; M2EX uses the second
alone. A mod whose map changed keeps the old outline there until somebody
paints it again, so this draws both: every province in the colour of whoever
holds it when the campaign starts, a line between two owners, a plain sea.

A picture the mod ships keeps its size and the kind of TGA it is. With none,
they are the original game's 250x125 and 500x250.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image

from . import campmap, campstrat, mapvocab
from . import i18n as _i18n
from .maptga import TgaError, TgaInfo, encode, probe

FILES = (("radar_map1.tga", (250, 125)), ("radar_map2.tga", (500, 250)))
SEA = (44, 74, 108)
#: land no faction holds, and a faction with no colour of its own
NOBODY = (112, 106, 96)


def rel_of(campaign: str, name: str) -> str:
    return f"{campstrat.CAMPAIGN_DIR_REL}/{campstrat.campaign_rel(campaign)}/{name}"


def pictures(mod, campaign: str) -> List[dict]:
    """Both files: where, how big, and what is there now."""
    out = []
    for name, size in FILES:
        rel = rel_of(campaign, name)
        path = Path(mod.data) / rel
        info = None
        try:
            info = probe(path) if path.is_file() else None
        except TgaError:
            pass                            # drawn afresh, at the usual size
        out.append({"name": name, "rel": rel, "present": path.is_file(), "info": info,
                    "size": (info.width, info.height) if info else size})
    return out


def draw(facts, size: Tuple[int, int]) -> Image.Image:
    """The whole map at ``size``. ``facts`` are the campaign's
    (:class:`~unittransfer.mapquery.Facts`)."""
    cm = facts.cm
    idx = cm.index
    h, w = idx.height, idx.width
    raw = idx.labels
    labels = np.array(np.frombuffer(raw, np.uint8) if isinstance(raw, (bytes, bytearray)) else raw,
                      dtype=np.int64).reshape(h, w)
    owner_of = {r.name.lower(): r.owner for r in facts.regions if r.name}
    owners = [""] + sorted({o for o in owner_of.values() if o})
    num = {o: i for i, o in enumerate(owners)}
    held = np.zeros(len(idx.colours), dtype=np.int64)
    for k, rgb in enumerate(idx.colours):
        reg = idx.by_key.get(mapvocab.key(rgb))
        if reg is not None and reg.name:
            held[k] = num.get(owner_of.get(reg.name.lower(), ""), 0)
    who = held[labels]
    # a settlement's and a port's pixel is black or white, not its province's
    for r in idx.regions:
        for at in (r.settlement, r.port):
            if at and r.name:
                who[at[1], at[0]] = num.get(owner_of.get(r.name.lower(), ""), 0)
    colours = np.array([facts.faction_colours.get(o, NOBODY) if o else NOBODY for o in owners],
                       dtype=np.float64)
    rgb = colours[who]
    sea = np.frombuffer(cm.sea, np.uint8).reshape(h, w).astype(bool)
    line = np.zeros((h, w), bool)
    line[:, :-1] |= (who[:, :-1] != who[:, 1:]) & ~sea[:, 1:]
    line[:-1] |= (who[:-1] != who[1:]) & ~sea[1:]
    rgb[line] *= 0.55
    rgb[sea] = SEA
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    return img.resize(size, Image.Resampling.BOX if size[0] < w else Image.Resampling.BILINEAR)


def png(img: Image.Image) -> bytes:
    from .mapdraw import png as as_png
    return as_png(img)


def view(mod, campaign: str) -> dict:
    return {"campaign": campaign, "pictures": [
        {"name": p["name"], "rel": p["rel"], "present": p["present"], "size": list(p["size"])}
        for p in pictures(mod, campaign)]}


def apply(mod, facts, campaign: str) -> Dict:
    """Write both, one backup and one Undo."""
    import shutil
    import time

    from . import config
    from .logutil import file_op, log
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": []}
    # both drawn before the first is written
    done = []
    for p in pictures(mod, campaign):
        img = draw(facts, p["size"])
        # no picture there: 24-bit, not packed, read from the bottom up
        info = p["info"] or TgaInfo(image_type=2, width=img.width, height=img.height,
                                    depth=24, descriptor=0)
        done.append((p["rel"], encode(img.convert(info.mode), replace(info, width=img.width, height=img.height))))
    for rel, blob in done:
        target = Path(mod.data) / rel
        if target.exists():
            kept = backup_root / "data" / rel
            kept.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, kept)
            manifest["backed_up"].append(rel)
            file_op("BACKUP", target, f"-> {kept}")
        else:
            manifest["created"].append(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
        file_op("WRITE", target, f"{len(blob)} bytes, drawn from the map")
    rec = {"id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"), "mode": "campmap", "action": "radar",
           "source": mod.name, "source_root": str(mod.root), "dest": mod.name, "dest_root": str(mod.root),
           "unit_type": "radar", "resolved_type": "radar", "options": {}, "applied": True, "undone": False,
           "note": "", "summary": _i18n.msg("eng.radar.summary", "{campaign}'s radar pictures drawn from the map: {files}",
                                            campaign=campaign, files=", ".join(rel for rel, _ in done)),
           "warnings": [], "manifest": manifest, "backup_root": str(backup_root)}
    config.append_log(rec)
    log.info("RADAR %s/%s, id=%s", mod.name, campaign, tid)
    return rec
