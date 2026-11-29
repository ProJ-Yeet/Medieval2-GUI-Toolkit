"""Phase 130k: pictures to the game's ``.texture`` and back, a folder at a time.

A ``.texture`` is a DXT1/DXT5 DDS behind a 48-byte header (``sprites``). Going
to ``.texture`` a picture is compressed as Armory's export writes a sheet (DXT5
with its mipmaps, ``armory.export_sheet``); going to ``.dds`` from a
``.texture`` the header is only taken off, so nothing is compressed twice.

Each file is written beside its source with the new suffix, or into ``out``
keeping its place under the folder. A source is never written over, and an
existing target is left alone unless ``overwrite`` is set.
"""
from __future__ import annotations

from pathlib import Path
from typing import List

from . import i18n as _i18n

PICTURES = (".png", ".tga", ".jpg", ".jpeg", ".bmp", ".dds")
#: what each direction reads
FROM = {"texture": PICTURES, "png": (".texture",), "tga": (".texture",), "dds": (".texture",)}


class TexConvError(Exception):
    """Something the user can fix - shown in the UI, not a traceback."""


def plan(folder: str, to: str, sub: bool = False, out: str = "") -> dict:
    """Every file under ``folder`` that ``to`` reads, and where each one goes."""
    if to not in FROM:
        raise TexConvError(_i18n.msg("eng.texconv.bad_target", "convert to .texture, .png, .tga or .dds, not {to}", to=to))
    root = Path(folder or "")
    if not folder or not root.is_dir():
        raise TexConvError(_i18n.msg("eng.texconv.no_folder", "{folder} is not a folder", folder=folder or "-"))
    dest = Path(out) if out else None
    walk = root.rglob("*") if sub else root.glob("*")
    files: List[dict] = []
    for src in sorted(p for p in walk if p.is_file() and p.suffix.lower() in FROM[to]):
        target = ((dest / src.relative_to(root)) if dest else src).with_suffix("." + to)
        files.append({"src": str(src), "to": str(target), "exists": target.is_file()})
    return {"folder": str(root), "to": to, "files": files}


def convert_one(src: Path, target: Path) -> None:
    """``src`` written as ``target``, in the format ``target``'s suffix names."""
    if src.suffix.lower() == ".texture" and target.suffix.lower() == ".dds":
        from . import sprites
        try:
            raw = sprites.texture_to_dds(src.read_bytes())
        except sprites.SpriteError as e:
            raise TexConvError(f"{src.name}: {e}") from e
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        return
    from . import armory
    try:
        armory.export_sheet(src, target)
    except armory.ArmoryError as e:
        raise TexConvError(str(e)) from e


def apply(folder: str, to: str, sub: bool = False, out: str = "", overwrite: bool = False) -> dict:
    """Convert what :func:`plan` lists; one file failing does not stop the rest."""
    p = plan(folder, to, sub, out)
    done, skipped, errors = [], [], []
    for f in p["files"]:
        src, target = Path(f["src"]), Path(f["to"])
        if target == src:
            skipped.append(f["src"])
            continue
        if f["exists"] and not overwrite:
            skipped.append(f["src"])
            continue
        try:
            convert_one(src, target)
            done.append(f["to"])
        except (TexConvError, OSError, ValueError) as e:
            errors.append({"src": f["src"], "error": str(e)})
    return {"done": done, "skipped": skipped, "errors": errors}
