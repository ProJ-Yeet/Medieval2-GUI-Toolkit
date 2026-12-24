"""The interface's sprite sheets: ``ui/strategy.sd`` and ``ui/shared.sd`` (Phase 91).

A sheet is a table of named rectangles on a few ``.tga`` pages. The pages are
per culture (``ui/<culture>/interface/stratpage_02.tga``); the table is not -
there is **one** ``ui/strategy.sd`` and one ``ui/shared.sd`` for every culture,
read once at start-up. ``descr_sm_factions.txt`` names a faction's shield by
sprite name: ``logo_index`` in ``strategy.sd`` (the campaign map's faction
button, the diplomacy scroll), ``small_logo_index`` in ``shared.sd`` (the
settlement scroll, the family tree, the faction lists).

**A name not in the sheet is not refused.** The game loads, and draws sprite 0
of the sheet in the shield's place, which in every sheet measured is some other
button, not a shield. That is the
reported symptom: the faction button is there (the hotkey opens its screen)
and its picture is not. And the name is resolved to a position once, when the
roster is read, so a shield is its name's *position* from then on - which is
why this module only ever appends an entry and never reorders one: a mod
whose roster uses a number (``logo_index 12``) keeps every number meaning
what it meant.

The layout, byte for byte: ``version`` (6), the page count and the sprite
count; each page is a length-prefixed file name, a byte (force 32-bit), its
width and height, and a length-prefixed hit mask one bit a pixel (the shaped
buttons are clickable where it is set, which is why a shield drawn by hand
needs its mask too); each sprite is a length-prefixed name and sixteen bytes -
the page, left, right, top and bottom, the alpha flag, one more byte and a
two-short offset. Every sheet in both installed mods and the reporter's two
parse to their last byte.

Only the names are read for the checks, and the one thing written is
:func:`add_alias`: another name for a picture the sheet already has. That is
what a cloned faction needs to have a shield of its own name, drawn as its
donor's until somebody paints it, and what the audit's repair gives a faction
whose name was never added.
"""
from __future__ import annotations

import html
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from . import i18n as _i18n

STRATEGY = "ui/strategy.sd"
SHARED = "ui/shared.sd"

#: ``descr_sm_factions.txt`` key -> the sheet its value is a name in
SHEET_OF: Dict[str, str] = {"logo_index": STRATEGY, "small_logo_index": SHARED}

#: what the clone names a new faction's shields, the convention every sheet
#: measured keeps (vanilla, DaC, Reforged, the reporter's)
PREFIX: Dict[str, str] = {"logo_index": "FACTION_LOGO_",
                          "small_logo_index": "SMALL_FACTION_LOGO_"}

VERSION = 6
DESCRIPTOR = 16                    # bytes after each sprite's name


#: M2EX's own form of a sheet: the same names and boxes as XML, beside the .sd
#: under the same name. The reading of it is after Mylae's M2TW Editor.
XML = ".xml"
XML_VERSION = "7"
_CAPS = re.compile(r"^[ \t]*sprite_format[ \t]+(\S+)", re.M | re.I)
_TAG = re.compile(r"<(sprite_definitions|page|sprite)\b([^>]*)>")
_ATTR = re.compile(r"""([\w:]+)\s*=\s*("[^"]*"|'[^']*')""")


class SheetError(ValueError):
    pass


@dataclass
class Sprite:
    """A name and its box. ``right`` and ``bottom`` are its last pixels: the
    installed ``.sd.xml`` files give each box of the ``.sd`` one more in width
    and height than ``right - left`` and ``bottom - top``."""
    name: str
    page: int
    left: int
    right: int
    top: int
    bottom: int
    #: the sixteen bytes as they are, so an alias is its original exactly
    raw: bytes = b""


@dataclass
class Page:
    """A page's record past its name: force 32-bit, its size, and its click
    mask, one bit a pixel at ``y * width + x``, the low bit first."""
    force32: int
    width: int
    height: int
    mask: bytes = b""


@dataclass
class Sheet:
    pages: List[str] = field(default_factory=list)
    sprites: List[Sprite] = field(default_factory=list)
    page_meta: List[Page] = field(default_factory=list)
    #: the byte the sprites start at, where another page record goes
    pages_end: int = 0

    def names(self) -> List[str]:
        return [s.name for s in self.sprites]

    def find(self, value: str) -> Optional[Sprite]:
        """The sprite a roster value points at: a name (exact case, as the
        engine's map compares), or a number, which is a position."""
        value = (value or "").strip()
        if value[:1].isdigit():
            try:
                i = int(value)
            except ValueError:
                return None
            return self.sprites[i] if 0 <= i < len(self.sprites) else None
        return next((s for s in self.sprites if s.name == value), None)


def file_of(data: Path, rel: str) -> str:
    """The file the game reads for the sheet ``rel`` (an ``.sd``): the ``.sd``
    itself, or the ``.sd.xml`` where the mod's ``descr_caps_ex.txt`` asks for
    ``sprite_format xml``, or has no ``.sd`` beside it."""
    data = Path(data)
    try:
        said = _CAPS.findall((data / "descr_caps_ex.txt").read_text(encoding="latin-1"))
    except OSError:
        said = []
    if said and said[-1].lower() == "xml":
        return rel + XML
    return rel + XML if (data / (rel + XML)).is_file() and not (data / rel).is_file() else rel


def in_step(data: Path, rel: str, change) -> List[tuple]:
    """``[(file, bytes)]``: the other form of the sheet, when the mod keeps one
    loose beside the form the game reads, with the same ``change`` made to it."""
    data, used = Path(data), file_of(data, rel)
    out = []
    for other in (rel, rel + XML):
        if other != used and (data / other).is_file():
            try:
                out.append((other, change((data / other).read_bytes())))
            except (OSError, SheetError):
                pass                     # not the game's file: never a reason to stop
    return out


def _is_xml(raw: bytes) -> bool:
    return raw.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<")


def _xml_tags(raw: bytes):
    """``(tag, attributes, match)`` for each tag of an XML sheet, comments left out."""
    text = raw.decode("latin-1")
    text = re.sub(r"<!--.*?-->", lambda m: " " * len(m.group(0)), text, flags=re.S)
    for m in _TAG.finditer(text):
        yield m.group(1), {k: html.unescape(v[1:-1]) for k, v in _ATTR.findall(m.group(2))}, m


def _parse_xml(raw: bytes) -> Sheet:
    sheet = Sheet()
    version = next((a.get("version") for tag, a, _m in _xml_tags(raw) if tag == "sprite_definitions"), None)
    if version != XML_VERSION:
        raise SheetError(_i18n.msg("eng.spritesheet.version_not", "version {version}, not {want}", version=version or "?", want=XML_VERSION))
    try:
        for tag, a, _m in _xml_tags(raw):
            if tag == "page":
                sheet.pages.append(a["file"])
                sheet.page_meta.append(Page(0, int(a["w"]), int(a["h"])))
            elif tag == "sprite":
                x, y, w, h = (int(a.get(k) or 0) for k in "xywh")
                body = struct.pack("<5hBB2h", len(sheet.pages) - 1, x, x + w - 1, y, y + h - 1, int(a.get("alpha") or 0),
                                   int(a.get("cursor") or 0), int(a.get("hotspot_x") or 0), int(a.get("hotspot_y") or 0))
                sheet.sprites.append(Sprite(a["name"], len(sheet.pages) - 1, x, x + w - 1, y, y + h - 1, body))
    except (KeyError, ValueError, struct.error) as e:
        raise SheetError(_i18n.msg("eng.spritesheet.xml_does_not_read", "a page or sprite does not read: {e}", e=e)) from None
    return sheet


def _xml_sprite(name: str, body: bytes) -> str:
    """One sprite line from its sixteen bytes, what is zero left out as the game's own files do."""
    _page, left, right, top, bottom, alpha, cursor, hx, hy = struct.unpack("<5hBB2h", body)
    more = f' cursor="{cursor}"' if cursor else ""
    more += f' hotspot_x="{hx}" hotspot_y="{hy}"' if hx or hy else ""
    return f'<sprite name="{name}" x="{left}" y="{top}" w="{right - left + 1}" h="{bottom - top + 1}" alpha="{alpha}"{more}/>'


def parse(raw: bytes) -> Sheet:
    """Every page's file name and every sprite, of either form. Raises
    :class:`SheetError` on anything that is not a version-6 sheet read to its
    last byte, or M2EX's version-7 XML."""
    if _is_xml(raw):
        return _parse_xml(raw)
    o = 0

    def card(fmt: str) -> int:
        nonlocal o
        size = struct.calcsize(fmt)
        if o + size > len(raw):
            raise SheetError(_i18n.msg("eng.spritesheet.ends_early_at_byte", "ends early, at byte {o}", o=o))
        v = struct.unpack_from(fmt, raw, o)[0]
        o += size
        return v

    def text(limit: int = 4096) -> str:
        nonlocal o
        n = card("<I")
        if n > limit or o + n > len(raw):
            raise SheetError(_i18n.msg("eng.spritesheet.a_name_bytes_long_at", "a name {n} bytes long at byte {at}", n=n, at=o - 4))
        s = raw[o:o + n].decode("latin-1")
        o += n
        return s

    version = card("<I")
    if version != VERSION:
        raise SheetError(_i18n.msg("eng.spritesheet.version_not", "version {version}, not {want}", version=version, want=VERSION))
    npages, nsprites = card("<I"), card("<I")
    sheet = Sheet()
    for _ in range(npages):
        sheet.pages.append(text())
        force = card("<B")
        width, height = card("<I"), card("<I")
        mask = card("<I")
        if o + mask > len(raw):
            raise SheetError(_i18n.msg("eng.spritesheet.a_page_mask_runs_past", "a page mask runs past the end, at byte {o}", o=o))
        sheet.page_meta.append(Page(force, width, height, raw[o:o + mask]))
        o += mask
    sheet.pages_end = o
    for _ in range(nsprites):
        name = text()
        if o + DESCRIPTOR > len(raw):
            raise SheetError(_i18n.msg("eng.spritesheet.sprite_ends_early", "sprite {name} ends early", name=name))
        body = raw[o:o + DESCRIPTOR]
        page, left, right, top, bottom = struct.unpack_from("<5h", body)
        sheet.sprites.append(Sprite(name, page, left, right, top, bottom, body))
        o += DESCRIPTOR
    if o != len(raw):
        raise SheetError(_i18n.msg("eng.spritesheet.bytes_after_the_last_sprite", "{n} bytes after the last sprite", n=len(raw) - o))
    return sheet


def read(data: Path, rel: str) -> Optional[Sheet]:
    """The mod's own loose sheet, or ``None`` when it ships none (the game then
    reads the one in its packs, which nothing here can see) or it will not
    parse - either way there is no evidence, and no check runs."""
    path = Path(data) / file_of(data, rel)
    if not path.is_file():
        return None
    try:
        return parse(path.read_bytes())
    except (OSError, SheetError):
        return None


def add_alias(raw: bytes, name: str, like: str) -> bytes:
    """``raw`` with one more sprite, ``name``, drawing exactly what ``like``
    draws. Appended after the last sprite with the count raised by one, so
    every existing sprite keeps its position; every other byte is unchanged.
    In the XML form it is one line, under the line of ``like``."""
    sheet = parse(raw)
    if not name or not all(33 <= ord(ch) < 127 for ch in name):
        raise SheetError(_i18n.msg("eng.spritesheet.is_not_a_sprite_name", "`{name}` is not a sprite name", name=name))
    if sheet.find(name) is not None and not name[:1].isdigit():
        raise SheetError(_i18n.msg("eng.spritesheet.is_already_in_the_sheet", "{name} is already in the sheet", name=name))
    src = sheet.find(like)
    if src is None:
        raise SheetError(_i18n.msg("eng.spritesheet.is_not_in_the_sheet", "{like} is not in the sheet", like=like))
    if _is_xml(raw):
        m = next(m for tag, a, m in _xml_tags(raw) if tag == "sprite" and a.get("name") == src.name)
        start = raw.rfind(b"\n", 0, m.start()) + 1
        end = raw.find(b"\n", m.end()) + 1 or len(raw)
        line = raw[start:end]
        quoted = html.escape(src.name).encode("latin-1")
        return raw[:end] + line.replace(b'"' + quoted + b'"', b'"' + name.encode("latin-1") + b'"', 1) + raw[end:]
    count = struct.unpack_from("<I", raw, 8)[0]
    enc = name.encode("latin-1")
    return (raw[:8] + struct.pack("<I", count + 1) + raw[12:]
            + struct.pack("<I", len(enc)) + enc + src.raw)


def add_page_sprite(raw: bytes, name: str, page: str, meta: Page, like: Sprite) -> bytes:
    """``raw`` with one more page, ``page``, and one more sprite, ``name``, on
    it: ``like``'s sixteen bytes with the new page's index (2026-12-21, a
    brought faction's own shield). The page record goes after the last page
    and the sprite after the last sprite, each count raised by one, so every
    page and sprite keeps its index. A ``meta.mask`` short of the page is
    padded with clear bits: the engine tests a click against it without a
    bounds check."""
    sheet = parse(raw)
    if not name or not all(33 <= ord(ch) < 127 for ch in name):
        raise SheetError(_i18n.msg("eng.spritesheet.is_not_a_sprite_name", "`{name}` is not a sprite name", name=name))
    if sheet.find(name) is not None:
        raise SheetError(_i18n.msg("eng.spritesheet.is_already_in_the_sheet", "{name} is already in the sheet", name=name))
    if _is_xml(raw):
        at = raw.rindex(b"</sprite_definitions>")
        nl = "\r\n" if b"\r\n" in raw else "\n"
        made = (f'  <page file="{page}" w="{meta.width}" h="{meta.height}">{nl}    '
                + _xml_sprite(name, struct.pack("<h", 0) + like.raw[2:]) + f"{nl}  </page>{nl}")
        return raw[:at] + made.encode("latin-1") + raw[at:]
    mask = meta.mask.ljust((meta.width * meta.height >> 3) + 1, b"\0")
    npages, nsprites = struct.unpack_from("<2I", raw, 4)
    enc = page.encode("latin-1")
    record = (struct.pack("<I", len(enc)) + enc + struct.pack("<BII", meta.force32, meta.width, meta.height)
              + struct.pack("<I", len(mask)) + mask)
    body = struct.pack("<h", npages) + like.raw[2:]
    sprite = struct.pack("<I", len(name)) + name.encode("latin-1") + body
    return (raw[:4] + struct.pack("<2I", npages + 1, nsprites + 1) + raw[12:sheet.pages_end]
            + record + raw[sheet.pages_end:] + sprite)


def game_bytes(mod, rel: str) -> Optional[bytes]:
    """The sheet the game reads for ``mod``: its own loose file, else its own
    packs', else the one of the game folder the mod is in (loose or packed).
    A mod that is in no game folder gets nothing past its own: the settings'
    install is another game, and not evidence of what this one reads."""
    from . import gamepack
    path = gamepack.lookup_own(file_of(mod.data, rel), mod)
    try:
        return Path(path).read_bytes() if path else None
    except OSError:
        return None


def read_game(mod, rel: str) -> Optional[Sheet]:
    """:func:`game_bytes` parsed, or None."""
    raw = game_bytes(mod, rel)
    if raw is None:
        return None
    try:
        return parse(raw)
    except SheetError:
        return None
