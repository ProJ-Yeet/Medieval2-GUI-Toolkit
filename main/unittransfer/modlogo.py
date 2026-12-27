"""The picture that stands for a mod on its Home card.

A mod says nowhere which picture is its logo, so the likeliest one it has is taken:

1. an ``.ico`` in its folder, the one its shortcut wears; of several, one whose name is
   part of the folder's (``eur.ico`` of ``Divide_and_Conquer_EUR``), else the newest;
2. its loading screen's logo, ``data/loading_screen/loading_logo.tga``;
3. its first screen, ``data/menu/splash.tga``.

2 and 3 count only where the mod has a file of its own, loose or in its own archives: the
game's would put the same picture on every mod. The game itself and the four Kingdoms
campaigns wear their helmets, which are icons inside the game's program, as they are in
M2EX's. A mod with none of these has no picture.
"""
from __future__ import annotations

import io
import re
import struct
from pathlib import Path
from typing import Dict, Iterator, Optional, Tuple

from PIL import Image

from . import cardart, gamepack

OWN = ("loading_screen/loading_logo.tga", "menu/splash.tga")        # under data/
#: the helmets in medieval2.exe, kingdoms.exe and M2EX's exe, by the number of the icon
KINGDOMS = {"americas": 108, "british_isles": 109, "crusades": 110, "teutonic": 111}
MEDIEVAL = 101
#: twice what the card shows, for a sharp picture on a scaled screen
SIZE = (260, 136)
#: an icon out of a program is 48 pixels at most: drawn no larger than it can stand
HELMET = 104



def _icon(path: Path) -> Image.Image:
    """The largest picture in an ``.ico``. Pillow refuses one whose only entry is a bare PNG
    with a size of its own."""
    try:
        im = Image.open(path)
        im.load()
        return im
    except (OSError, ValueError, SyntaxError):
        blob = path.read_bytes()
        count = struct.unpack_from("<H", blob, 4)[0]
        size, at = max(struct.unpack_from("<II", blob, 6 + 16 * i + 8) for i in range(count))
        im = Image.open(io.BytesIO(blob[at:at + size]))
        im.load()
        return im


def _icons(root: Path) -> Iterator[Path]:
    def rank(p: Path) -> Tuple[bool, float]:
        return re.sub(r"[^a-z0-9]", "", p.stem.lower()) not in re.sub(r"[^a-z0-9]", "", root.name.lower()), -p.stat().st_mtime
    return iter(sorted(root.glob("*.ico"), key=rank))


def exe_icon(exe: Path, number: int = 0) -> Optional[Image.Image]:
    """An icon out of a Windows program, at its largest: the one of that number, else the first."""
    b = exe.read_bytes()
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    count, optional = struct.unpack_from("<H", b, pe + 6)[0], struct.unpack_from("<H", b, pe + 20)[0]
    for at in range(pe + 24 + optional, pe + 24 + optional + 40 * count, 40):
        if b[at:at + 5] == b".rsrc":
            _size, address, _raw, start = struct.unpack_from("<4I", b, at + 8)
            break
    else:
        return None

    def under(at: int, depth: int = 0, path: tuple = ()) -> Iterator[tuple]:
        named, plain = struct.unpack_from("<HH", b, start + at + 12)
        for k in range(named + plain):
            name, to = struct.unpack_from("<II", b, start + at + 16 + 8 * k)
            if depth == 0 and name not in (3, 14):              # RT_ICON, RT_GROUP_ICON
                continue
            if to & 0x80000000:
                yield from under(to & 0x7FFFFFFF, depth + 1, path + (name,))
            else:
                where, size = struct.unpack_from("<II", b, start + to)
                yield path + (name,), b[where - address + start:where - address + start + size]
    found = list(under(0))
    pictures = {path[1]: data for path, data in found if path[0] == 3}
    group = next((data for path, data in found if path[0] == 14 and number in (0, path[1])), None)
    if group is None:
        return None
    w, h, _c, _r, _p, bits, _s, nr = max((struct.unpack_from("<4B2HIH", group, 6 + 14 * k) for k in range(struct.unpack_from("<H", group, 4)[0])),
                                         key=lambda e: (e[5], e[0] or 256))
    data = pictures[nr]
    im = Image.open(io.BytesIO(struct.pack("<3H4B2H2I", 0, 1, 1, w, h, 0, 0, 1, bits, len(data), 22) + data))
    im.load()
    return im


def _helmet(game: Path, number: int) -> Optional[Image.Image]:
    """The game's own icon of that number, on the right of a clear square as large as other logos."""
    exes = [game / "medieval2.exe", game / "kingdoms.exe", *sorted(game.glob("M2EX*.exe"))] if number else sorted(game.glob("RomeTW*.exe"))
    for exe in exes:
        try:
            im = exe_icon(exe, number) if exe.is_file() else None
        except (OSError, ValueError, SyntaxError, struct.error, KeyError, IndexError):
            continue
        if im is not None:
            out = Image.new("RGBA", (HELMET, SIZE[1]))
            out.paste(im.convert("RGBA").resize((HELMET, HELMET), Image.LANCZOS), (0, (SIZE[1] - HELMET) // 2))
            return out
    return None


def picture(mod, game: str = "") -> Optional[Image.Image]:
    """The logo of ``mod``, or None. ``game``: ``med2`` or ``rome`` when this is a game itself."""
    root = Path(mod.root)
    for path in _icons(root):
        try:
            return _icon(path)
        except (OSError, ValueError, SyntaxError, struct.error):
            continue
    if game:
        return _helmet(root, MEDIEVAL if game == "med2" else 0)
    if root.name.lower() in KINGDOMS:
        im = _helmet(root.parent.parent, KINGDOMS[root.name.lower()])
        if im is not None:
            return im
    for rel in OWN:
        path = root / "data" / rel
        path = path if path.is_file() else gamepack.own_packed(rel, mod)[0]
        if path:
            try:
                im = Image.open(path).convert("RGBA")
            except (OSError, ValueError, SyntaxError):
                continue
            box = im.getchannel("A").getbbox()
            if box:
                return im.crop(box)
    return None


_MADE: Dict[Tuple[str, str], Optional[bytes]] = {}


def png(mod, game: str = "") -> Optional[bytes]:
    """:func:`picture` at the card's size, made once while the toolkit runs."""
    key = (str(mod.root), game)
    if key not in _MADE:
        im = picture(mod, game)
        if im is not None:
            im = im.convert("RGBA")
            im.thumbnail(SIZE, Image.LANCZOS)
        _MADE[key] = cardart.png_bytes(im) if im is not None else None
    return _MADE[key]
