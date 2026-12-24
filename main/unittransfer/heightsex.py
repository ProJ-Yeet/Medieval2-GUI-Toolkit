"""M2EX's exact heights: ``map_heights_ex.png``, and ``map_heights.hgt`` beside it.

``map_heights.tga`` holds a height in one of 256 steps. M2EX reads two exact
forms first: a 16-bit grey PNG, and the ``.hgt`` the base game ships, a float a
corner. Which one it takes is by date: the newer of the two, unless the TGA is
newer than both, when the TGA wins and the map drops to 256 steps. So a tool
that saves the TGA alone flattens the map without a word.

:func:`beside` is what every writer of a heights TGA asks. It gives the PNG to
write **after** the TGA, so that it is the newest: a corner nobody touched keeps
its exact value and a touched one takes the TGA's.

A PNG sample is linear over ``descr_terrain.txt``'s two heights, ``v = 0`` the
sea floor and ``65535`` the highest land. Row 0 is the north edge, as in the
TGA; an ``.hgt`` starts at the south one.
"""
from __future__ import annotations

import math
import struct
from io import BytesIO
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np
from PIL import Image

from . import maptga

TGA = "map_heights.tga"
PNG = "map_heights_ex.png"
HGT = "map_heights.hgt"
TOP = 65535

#: the shallowest sea a TGA can say; its own blue is read no higher than this
SHALLOW = -30.0


def read_png(blob: bytes) -> Optional[np.ndarray]:
    """The samples, north row first; None when it is not 16-bit grey."""
    try:
        img = Image.open(BytesIO(blob))
        img.load()
    except (OSError, ValueError, SyntaxError):
        return None
    if img.format != "PNG" or not img.mode.startswith("I"):
        return None
    return np.asarray(img).astype(np.int64)


def write_png(samples: np.ndarray) -> bytes:
    out = BytesIO()
    Image.fromarray(samples.astype(np.uint16)).save(out, "PNG")
    return out.getvalue()


def read_hgt(blob: bytes) -> Optional[np.ndarray]:
    """The heights in metres, north row first."""
    if len(blob) < 8:
        return None
    w, h = struct.unpack("<ii", blob[:8])
    if w < 1 or h < 1 or len(blob) < 8 + 4 * w * h:
        return None
    flat = np.frombuffer(blob, "<f4", count=w * h, offset=8)
    return flat.reshape(h, w)[::-1].astype(np.float64)


def first_land(terrain) -> int:
    """The lowest sample that is land: 0 metres, rounded up."""
    lo, span = _span(terrain)
    return math.ceil(-lo / span * TOP)


def _span(terrain) -> Tuple[float, float]:
    return terrain.min_sea_height, terrain.max_land_height - terrain.min_sea_height


def to_samples(metres: np.ndarray, terrain) -> np.ndarray:
    """Heights as samples, never across the waterline by rounding."""
    lo, span = _span(terrain)
    land = first_land(terrain)
    v = np.rint((metres - lo) / span * TOP)
    v = np.where(metres >= 0, np.maximum(v, land), np.minimum(v, land - 1))
    return np.clip(v, 0, TOP).astype(np.int64)


def to_metres(samples: np.ndarray, terrain) -> np.ndarray:
    lo, span = _span(terrain)
    m = lo + samples / TOP * span
    return np.where(samples >= first_land(terrain), np.maximum(m, 0.0),
                    np.minimum(m, -1e-3))


def _split(rgb: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    a = rgb.astype(np.int64)
    sea = (a[..., 2] > 0) & (a[..., 0] == 0) & (a[..., 1] == 0)
    return sea, a[..., 2], a.sum(-1) // 3


def tga_metres(rgb: np.ndarray, terrain) -> np.ndarray:
    """What the game makes of a heights TGA."""
    sea, blue, grey = _split(rgb)
    lo, hi = terrain.min_sea_height, terrain.max_land_height
    return np.where(sea, np.minimum(lo * (1 - blue / 255.0), SHALLOW),
                    hi * grey / 255.0)


def says_the_same(samples: np.ndarray, rgb: np.ndarray, terrain) -> np.ndarray:
    """Where a TGA pixel is this exact height, rounded to its 256 steps."""
    sea, blue, grey = _split(rgb)
    lo, hi = terrain.min_sea_height, terrain.max_land_height
    m = to_metres(samples, terrain)
    return np.where(sea, (m <= 0) & (np.abs(255 * (1 - m / lo) - blue) <= 1.5),
                    (m >= 0) & (np.abs(m * 255 / hi - grey) <= 0.75))


def _shifted(a: np.ndarray, margins: Dict[str, int]) -> Tuple[np.ndarray, np.ndarray]:
    """``a`` on a resized map, and which corners it had: two a tile a side."""
    h, w = a.shape[:2]
    n, s, e, o = (2 * margins[k] for k in ("north", "south", "east", "west"))
    pad = [(max(0, n), max(0, s)), (max(0, o), max(0, e))]
    cut = a[max(0, -n):h - max(0, -s), max(0, -o):w - max(0, -e)]
    had = np.pad(np.ones(cut.shape[:2], bool), pad)
    return np.pad(cut, pad + [(0, 0)] * (a.ndim - 2)), had


def _exact(mod, tga: Path) -> Tuple[Optional[Path], bool]:
    """The exact file the game would take for this TGA's map, and whether the
    TGA as it stands is newer than it."""
    found = [(p.stat().st_mtime, p.name == HGT, p)
             for p in (tga.with_name(PNG), tga.with_name(HGT)) if p.is_file()]
    # the .hgt is the original game's too, and there the newer TGA simply wins:
    # it is only worth a PNG where the PNG is read
    if not getattr(mod, "m2ex", False):
        found = [f for f in found if f[2].name == PNG]
    if not found:
        return None, False
    when, _, path = max(found)
    return path, tga.is_file() and tga.stat().st_mtime > when


def beside(mod, rel: str, image: Image.Image, terrain,
           margins: Optional[Dict[str, int]] = None
           ) -> Optional[Tuple[str, bytes, str]]:
    """``(rel, bytes, what changed)`` of the PNG a new heights TGA needs, or None.

    ``rel`` is the TGA being written, still as it was on disk, and ``image`` what
    it is going to hold; ``margins`` are a resize's, in tiles.
    """
    tga = Path(mod.data) / rel
    path, stale = _exact(mod, tga)
    if path is None or terrain.max_land_height <= 0 or terrain.min_sea_height >= 0:
        return None
    blob = path.read_bytes()
    if path.name == PNG:
        samples = read_png(blob)
    else:
        metres = read_hgt(blob)
        samples = None if metres is None else to_samples(metres, terrain)
    old = np.asarray(maptga.read(tga)[0].convert("RGB"))
    new = np.asarray(image.convert("RGB"))
    if samples is None or samples.shape != old.shape[:2]:
        return None                     # the game passes such a file over too
    had = np.ones(samples.shape, bool)
    if margins:
        samples, had = _shifted(samples, margins)
        old, _ = _shifted(old, margins)
    if samples.shape != new.shape[:2]:
        return None
    # a TGA newer than the exact file was edited after it, so it is believed
    # wherever the two differ; otherwise only the corners this save changes are
    keep = had & (says_the_same(samples, new, terrain) if stale
                  else (old == new).all(-1))
    out = np.where(keep, samples, to_samples(tga_metres(new, terrain), terrain))
    n, total = int((~keep).sum()), keep.size
    return (tga.with_name(PNG).relative_to(Path(mod.data)).as_posix(), write_png(out),
            f"{PNG}: {n:,} corner(s) written, the other {total - n:,} keep their "
            f"exact height")
