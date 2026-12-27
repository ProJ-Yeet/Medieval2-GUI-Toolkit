"""The picture that stands for a mod on its Home card.

A mod says nowhere which picture is its logo, so the likeliest one it has is taken:

1. an ``.ico`` in its folder, the one its shortcut wears; of several, one whose name is
   part of the folder's (``eur.ico`` of ``Divide_and_Conquer_EUR``), else the newest;
2. its loading screen's logo, ``data/loading_screen/loading_logo.tga``;
3. its first screen, ``data/menu/splash.tga``.

2 and 3 count only where the mod has a file of its own, loose or in its own archives: the
game's would put the same picture on every mod. The game itself and the four Kingdoms
campaigns, where they bring none, get the one Steam keeps for its own library. That is read
where Steam put it and never copied or shipped. A mod with none of these has no picture.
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
KINGDOMS = ("americas", "british_isles", "crusades", "teutonic")
#: Steam's numbers for the games
MEDIEVAL, KINGDOMS_APP, ROME = "4700", "4780", "4760"
#: twice what the card shows, for a sharp picture on a scaled screen
SIZE = (260, 144)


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


def _steam() -> Optional[Path]:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            return Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except (ImportError, OSError):
        return None


def _from_steam(app: str) -> Iterator[Path]:
    steam = _steam()
    if steam is not None:
        folder = steam / "appcache" / "librarycache" / app
        for name in ("logo.png", "header.jpg"):
            yield from sorted(folder.rglob(name))


def picture(mod, app: str = "") -> Optional[Image.Image]:
    """The logo of ``mod``, or None. ``app``: Steam's number, when this is a game itself."""
    root = Path(mod.root)
    for path in _icons(root):
        try:
            return _icon(path)
        except (OSError, ValueError, SyntaxError, struct.error):
            continue
    if not app:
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
        app = KINGDOMS_APP if root.name.lower() in KINGDOMS else ""
    for path in _from_steam(app) if app else ():
        try:
            im = Image.open(path)
            im.load()
            return im
        except (OSError, ValueError):
            continue
    return None


_MADE: Dict[Tuple[str, str], Optional[bytes]] = {}


def png(mod, app: str = "") -> Optional[bytes]:
    """:func:`picture` at the card's size, made once while the toolkit runs."""
    key = (str(mod.root), app)
    if key not in _MADE:
        im = picture(mod, app)
        if im is not None:
            im = im.convert("RGBA")
            im.thumbnail(SIZE, Image.LANCZOS)
        _MADE[key] = cardart.png_bytes(im) if im is not None else None
    return _MADE[key]
