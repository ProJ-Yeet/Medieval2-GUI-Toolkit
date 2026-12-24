"""Bringing a whole faction over from another installed mod.

The new faction is first made as a clone of a "frame" faction of this mod (one
of the same culture where there is one), so every file the game needs already
names it. The faction being brought then has its own data laid over the clone's
edits before anything is written: its record's colours, religion, culture and
symbol files, its texts, its name lists, the textures of its campaign-map
figures, its pictures, and the ownership of the units both mods have alike.
The units only the other mod has are brought afterwards by Unit Transfer, one
log entry each, once the slot exists. Planning touches no disk; applying
writes through the clone's own writer, so one Undo takes the faction out again.
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import config
from . import edu
from . import factionclone as fc
from . import factions as fac
from . import gamepack
from . import i18n as _i18n
from . import keyblock as kb
from . import minorfiles
from . import packfiles
from . import sidefiles
from . import stringsbin

FILE_KEYS = ("symbol", "rebel_symbol", "loading_logo", "intro_movie",
             "victory_movie", "defeat_movie", "death_movie")
PLAIN_KEYS = ("primary_colour", "secondary_colour")
NAMES_TXT = "text/names.txt"
LOC_ENCODING = "utf-16"
SECTIONS = ("characters", "surnames", "women", "settlements")

_EXPANDED = "text/expanded.txt"
_EDU = "export_descr_unit.txt"
_EDB = "export_descr_buildings.txt"
_NAMES = "descr_names.txt"
_STRAT_MODELS = "descr_model_strat.txt"
_STAND_IN = "zz_bring_"


@dataclass
class BringPlan:
    mod: object = None
    src_mod: object = None
    faction: str = ""
    frame: str = ""
    clone: Optional[fc.ClonePlan] = None
    shared: List[str] = field(default_factory=list)
    bring: List[str] = field(default_factory=list)
    laid: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    @property
    def new(self) -> str:
        return (self.clone.new if self.clone else "") or ""

    def payload(self) -> Dict:
        out = (self.clone.payload() if self.clone
               else {"files": [], "assets": [], "ok": False})
        clone_ok = bool(out.get("ok"))
        for key, own in (("errors", self.errors), ("warnings", self.warnings),
                         ("notes", self.notes)):
            out[key] = list(own) + list(out.get(key) or [])
        out.update({
            "bring": True, "faction": self.faction, "frame": self.frame,
            "from_mod": getattr(self.src_mod, "name", ""),
            "shared": list(self.shared), "units": list(self.bring),
            "laid": list(self.laid),
            "ok": clone_ok and not self.errors,
        })
        return out


# ---------------------------------------------------------------------------
# reading


def _read(mod, rel: str, encoding: str) -> Optional[str]:
    """A file as the game would find it for ``mod``, or None."""
    try:
        path, _ = gamepack.lookup(rel, mod)
        if path is None:
            return None
        return kb.read_text(Path(path), encoding)
    except (OSError, UnicodeError, ValueError):
        return None


def _strings(mod, rel: str) -> Optional[str]:
    """A text file of ``text/`` as ``.txt``, or its compiled ``.strings.bin``
    read back into one: a Kingdoms campaign ships only the second, inside its
    packs (2026-12-13, Novgorod's names came without their texts)."""
    text = _read(mod, rel, LOC_ENCODING)
    if text is not None:
        return text
    try:
        path, _ = gamepack.lookup(rel + ".strings.bin", mod)
        return stringsbin.to_txt(stringsbin.read(path)) if path is not None else None
    except (OSError, ValueError, stringsbin.StringsBinError):
        return None


def _roster(mod) -> Optional[object]:
    text = _read(mod, fac.REL, fac.ENCODING)
    return None if text is None else fac.parse_text(text)


def _find(rf, slot: str):
    if rf is None:
        return None
    return rf.get(slot) or next(
        (r for r in rf.records if fac.slot_of(r.name) == slot), None)


def _texts(mod) -> Dict[str, str]:
    text = _strings(mod, _EXPANDED)
    if text is not None:
        return dict(stringsbin.from_txt(text))
    try:
        return dict(fac.loc(mod))
    except Exception:
        return {}


def _clean_rel(value: str) -> str:
    rel = (value or "").replace("\\", "/").strip().lstrip("/")
    return rel[5:] if rel.lower().startswith("data/") else rel


def factions_of(mod) -> List[Dict]:
    rf = _roster(mod)
    if rf is None:
        return []
    texts = _texts(mod)
    rows = []
    for rec in rf.records:
        slot = fac.slot_of(rec.name)
        if not slot or slot == "slave":
            continue
        rows.append({"slot": slot, "culture": rec.get("culture") or "",
                     "label": texts.get(slot.upper()) or slot})
    return rows


def frame_for(mod, culture: str, prefer: str = "") -> str:
    rf = _roster(mod)
    if rf is None:
        return ""
    cands = [(fac.slot_of(r.name), r) for r in rf.records
             if fac.slot_of(r.name) not in fac.HOMELESS_BARRED_SLOTS
             and not r.get("special_faction_type")]
    if prefer and any(s == prefer for s, _ in cands):
        return prefer
    return next((s for s, r in cands if culture and r.get("culture") == culture),
                cands[0][0] if cands else "")


def own_units(src_mod, faction: str) -> List[str]:
    return [u.type for u in src_mod.edu.units
            if faction in [o.strip().lower() for o in u.ownership]]


# ---------------------------------------------------------------------------
# the clone's file edits, read and written back


def _edit_for(p: BringPlan, rel: str):
    return next((e for e in p.clone.edits if e.rel == rel), None)


def _working(p: BringPlan, rel: str, encoding: str) -> Optional[str]:
    """The text the clone will write for ``rel``, or this mod's file when the
    clone left it alone; None when there is neither."""
    e = _edit_for(p, rel)
    if e is not None and e.text:
        return e.text
    return _read(p.mod, rel, encoding)


def _store(p: BringPlan, rel: str, label: str, text: str, encoding: str) -> None:
    e = _edit_for(p, rel)
    if e is None:
        p.clone.edits.append(fc.FileEdit(rel, label, text=text, encoding=encoding))
        return
    e.text, e.skipped = text, ""
    if e.encoding != encoding:
        e.encoding = encoding


def _schedule(p: BringPlan, rel: str) -> bool:
    """Copy ``rel`` from the source mod when the clone does not already."""
    if any(a.dst == rel and a.root for a in p.clone.assets):
        return True
    try:
        path, _ = gamepack.lookup(rel, p.src_mod)
    except (OSError, ValueError):
        return False
    if path is None:
        return False
    path = Path(path)
    try:
        src, root = path.relative_to(Path(p.src_mod.data)).as_posix(), str(p.src_mod.data)
    except ValueError:
        src, root = path.name, str(path.parent)
    p.clone.assets.append(fc.AssetCopy(src, rel, False, 1, path.stat().st_size, root=root))
    return True


# ---------------------------------------------------------------------------
# the parts


def _lay_record(p: BringPlan, srcrec) -> None:
    text = _working(p, fac.REL, fac.ENCODING)
    if text is None:
        return
    rf = fac.parse_text(text)
    rec = _find(rf, p.new)
    here = _roster(p.mod)
    if rec is None:
        return
    new, faction, frame = p.new, p.faction, p.frame
    edits: Dict[str, str] = {}
    copies: List[str] = []

    culture = srcrec.get("culture")
    if culture and culture != rec.get("culture"):
        if here is not None and any(r.get("culture") == culture for r in here.records):
            edits["culture"] = culture
        else:
            p.warnings.append(_i18n.msg(
                "eng.factionbring.culture_missing",
                "{faction}'s culture {culture} is not in this mod, so {new} keeps {frame}'s ({theirs}).",
                faction=faction, culture=culture, new=new, frame=frame,
                theirs=rec.get("culture") or "?"))
    religion = srcrec.get("religion")
    if religion and religion != rec.get("religion"):
        known = {r.get("religion") for r in (here.records if here else [])}
        rtext = _read(p.mod, "descr_religions.txt", fac.ENCODING)
        if rtext is not None:
            known.update(minorfiles.parse_religions(rtext).listed)
        if religion in known:
            edits["religion"] = religion
        else:
            p.warnings.append(_i18n.msg(
                "eng.factionbring.religion_missing",
                "{faction}'s religion {religion} is not in this mod, so {new} keeps {frame}'s.",
                faction=faction, religion=religion, new=new, frame=frame))
    for key in PLAIN_KEYS:
        value = srcrec.get(key)
        if value and value != rec.get(key):
            edits[key] = value
    for key in FILE_KEYS:
        value = srcrec.get(key)
        if not value or value == rec.get(key):
            continue
        rel = _clean_rel(value)
        if gamepack.exists(rel, p.mod):
            edits[key] = value
        elif gamepack.lookup(rel, p.src_mod)[0] is not None:
            copies.append(rel)
            edits[key] = value
    if not edits:
        return
    try:
        block = fac.render_block(rf.block_text(rec), edits)
    except fac.FactionError:
        return
    for rel in copies:
        _schedule(p, rel)
    if "symbol" in edits:
        _lay_symbol_textures(p, _clean_rel(edits["symbol"]))
    index = _lay_standard(p, srcrec)
    if index is not None:
        edits["standard_index"] = str(index)
        block = fac.render_block(rf.block_text(rec), edits)
    _store(p, fac.REL, "Faction roster", rf.replace(rec.start, rec.end, block),
           fac.ENCODING)
    p.laid.append(_i18n.msg(
        "eng.factionbring.laid_record", "{rel}: {keys} - {faction}'s own",
        rel=fac.REL, keys=", ".join(edits), faction=faction))


def _find_art(rel: str, mod) -> Tuple[str, Optional[Path]]:
    """A texture as the game finds it for ``mod``: under its own name, or as
    the ``.dds`` kept beside it. ``("", None)`` when neither is there."""
    for name in (rel, rel + ".dds"):
        path = gamepack.lookup(name, mod)[0]
        if path is not None:
            return name, Path(path)
    return "", None


def _lay_symbol_textures(p: BringPlan, symbol: str) -> None:
    """The textures the brought ``symbol`` model names, which the art copy
    does not look for (``models_strat`` is not one of its roots): without
    ``#banner_symbol_novgorod.tga`` the banner over a city was drawn black
    (2026-12-23, R-20261222-7F0F63)."""
    path = gamepack.lookup(symbol, p.src_mod)[0]
    if path is None:
        return
    for rel in packfiles.cas_textures(Path(path).read_bytes(), symbol):
        if _find_art(rel, p.mod)[0]:
            continue
        name = _find_art(rel, p.src_mod)[0]
        if name:
            _schedule(p, name)


#: symbols on one sheet of descr_standards.txt, left to right then down
_PER_SHEET = 4


def _symbol_cell(im, cell: int):
    """Where ``cell`` is on a symbol sheet: a quarter of it, left to right then down."""
    w, h = im.size[0] // 2, im.size[1] // 2
    x, y = cell % 2 * w, cell // 2 * h
    return x, y, x + w, y + h


def _lay_standard(p: BringPlan, srcrec) -> Optional[int]:
    """The ``standard_index`` that draws the brought faction's own symbol on
    its army banners, or None to keep the frame's.

    The index counts through the ``factions`` sheets of descr_standards.txt,
    four symbols each, so the number means nothing without the sheet: the
    base game has 24 and Teutonic's Novgorod is 26 (2026-12-23,
    R-20261222-7F0F63: it flew Russia's 17). The game keeps one symbol per
    faction and reads an index past them out of the rebels' symbols, so it
    also has to be under the number of factions (2026-12-24, seen in M2EX: 26
    of 26 flew the rebels' mark). With no more cells than this mod had
    factions, a sheet of its own goes after the mod's last, the symbol first
    on it; otherwise the symbol goes in a cell no faction uses, on a copy of
    that sheet. Neither moves another faction's symbol. A roster that already
    counts past its own sheets (DaC) would be changed by one more, so there
    the frame's symbol stays, with a warning."""
    from PIL import Image
    value = (srcrec.get("standard_index") or "").strip()
    theirs = _read(p.src_mod, sidefiles.STANDARDS_REL, sidefiles.ENCODING)
    text = _working(p, sidefiles.STANDARDS_REL, sidefiles.ENCODING)
    here = _roster(p.mod)
    if not value.isdigit() or theirs is None or text is None or here is None:
        return None

    def sheets(body):
        rows = sidefiles.parse_standards(kb.to_newline(body, "\n"))[1]
        return [r for r in rows if r.kind == "symbols" and r.section == "factions" and r.values]

    def picture(row, mod):
        path = _find_art(_clean_rel(row.values[0]), mod)[1]
        return Image.open(path).convert("RGBA") if path is not None else None

    source, mine = sheets(theirs), sheets(text)
    at, cell = divmod(int(value), _PER_SHEET)
    if at >= len(source) or not mine:
        return None
    cells = len(mine) * _PER_SHEET
    used = {int(v) for v in ((r.get("standard_index") or "").strip() for r in here.records) if v.isdigit()}
    if used and max(used) >= cells:
        p.warnings.append(_i18n.msg(
            "eng.factionbring.standard_kept",
            "{new}'s army banners on the campaign map show {frame}'s symbol: this mod's factions already use a standard_index past its own symbol sheets, so adding {faction}'s sheet could change theirs.",
            new=p.new, frame=p.frame, faction=p.faction))
        return None
    # one more faction than the mod has, so an index under the count is always free
    index = cells if cells <= len(here.records) else \
        next(i for i in range(len(here.records) + 1) if i not in used)
    row = mine[index // _PER_SHEET] if index < cells else None
    try:
        symbol = picture(source[at], p.src_mod)
        if symbol is None:
            return None
        sheet = _blank(*symbol.size) if row is None else picture(row, p.mod)
        if sheet is None:
            return None
    except (OSError, ValueError) as e:
        p.warnings.append(f"{sidefiles.STANDARDS_REL}: {e}")
        return None
    box = _symbol_cell(sheet, index % _PER_SHEET)
    symbol = symbol.crop(_symbol_cell(symbol, cell))
    size = (box[2] - box[0], box[3] - box[1])
    sheet.paste(symbol if symbol.size == size else symbol.resize(size), box)
    dst = f"banners/symbols_{p.new}.tga"
    out = config.cache_dir("bring_symbols") / p.mod.name / p.new
    out.mkdir(parents=True, exist_ok=True)
    name = dst.rsplit("/", 1)[-1]
    sheet.save(out / name, "TGA")
    p.clone.assets.append(fc.AssetCopy(name, dst, False, 1, (out / name).stat().st_size, root=str(out)))
    nl = kb.newline_of(text)
    lines = kb.to_newline(text, "\n").split("\n")
    if row is None:
        last = mine[-1]
        lines.insert(last.line + 1, re.match(r"\s*\S+\s+", lines[last.line]).group(0) + dst)
    else:
        lines[row.line] = lines[row.line].replace(row.values[0], dst, 1)
    _store(p, sidefiles.STANDARDS_REL, "Campaign banner symbols",
           kb.to_newline("\n".join(lines), nl), sidefiles.ENCODING)
    p.laid.append(_i18n.msg(
        "eng.factionbring.laid_standard",
        "descr_standards.txt: {faction}'s own symbol sheet, for {new}'s army banners on the campaign map",
        faction=p.faction, new=p.new))
    return index


#: the base game's cultures, where a page is looked for when the mods name none
_CULTURES = ("northern_european", "southern_european", "eastern_european", "greek",
             "middle_eastern", "mesoamerican")


def _source_page(p: BringPlan, page: str, culture: str):
    """The source mod's picture of ``page`` as the game would find it: the
    faction's culture first, then the mod's others (a Kingdoms campaign keeps
    its extra pages under one culture only and the engine falls back to it)."""
    from PIL import Image
    seen = []
    for c in [culture] + minorfiles.culture_names(p.src_mod) + list(_CULTURES):
        if not c or c in seen:
            continue
        seen.append(c)
        try:
            path, _ = gamepack.lookup(f"ui/{c}/interface/{page}", p.src_mod)
            if path is not None:
                return Image.open(path).convert("RGBA")
        except (OSError, ValueError):
            continue
    return None


def _blank(w: int, h: int):
    from PIL import Image
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def _pow2(n: int) -> int:
    k = 1
    while k < n:
        k <<= 1
    return k


def _lay_shields(p: BringPlan, srcrec) -> None:
    """The faction's own shields, out of the source mod's sheets into the
    sheets the game reads for this mod (2026-12-21, R-20261220-C2105E: Novgorod
    brought onto the base game's sheets had no shield on the end-turn scroll or
    the faction summary, which draw ``logo_index`` / ``small_logo_index`` by
    name). Each shield goes on a page of its own: its box cut out of the source
    page into ``ui/<culture>/interface/<sheet>page_<new>.tga`` for every culture
    this mod has, its click mask the source's bits, appended to the sheet so no
    page or sprite moves (:func:`spritesheet.add_page_sprite`). The roster then
    names it. A sheet that already draws the name keeps its own picture."""
    from . import spritesheet as ss
    data_rf = fac.parse_text(_working(p, fac.REL, fac.ENCODING) or "")
    rec = _find(data_rf, p.new)
    if rec is None:
        return
    cultures = list(dict.fromkeys(minorfiles.culture_names(p.mod)
                                  + [r.get("culture") for r in data_rf.records if r.get("culture")]))
    values: Dict[str, str] = {}
    for key, rel in ss.SHEET_OF.items():
        theirs = (srcrec.get(key) or "").strip()
        want = ss.PREFIX[key] + p.new.upper()
        mine_raw = ss.game_bytes(p.mod, rel)
        src_raw = ss.game_bytes(p.src_mod, rel)
        if not theirs or theirs[:1].isdigit() or mine_raw is None or src_raw is None:
            continue
        try:
            mine, src = ss.parse(mine_raw), ss.parse(src_raw)
        except ss.SheetError:
            continue
        if mine.find(want) is not None:
            values[key] = want
            continue
        sp = src.find(theirs)
        if sp is None or not 0 <= sp.page < len(src.pages):
            continue
        pic = _source_page(p, src.pages[sp.page], srcrec.get("culture") or "")
        if pic is None:
            p.warnings.append(_i18n.msg(
                "eng.factionbring.shield_page_missing",
                "{name} is on {page} in {mod}, which none of its cultures has, so {new} keeps {frame}'s shield there",
                name=theirs, page=src.pages[sp.page], mod=p.src_mod.name, new=p.new, frame=p.frame))
            continue
        w, h = max(1, sp.right - sp.left + 1), max(1, sp.bottom - sp.top + 1)
        pw, ph = _pow2(w), _pow2(h)
        page = _blank(pw, ph)
        page.paste(pic.crop((sp.left, sp.top, sp.left + w, sp.top + h)), (0, 0))
        smeta = src.page_meta[sp.page]
        mask = bytearray((pw * ph >> 3) + 1)
        for y in range(h):
            for x in range(w):
                i = (sp.top + y) * smeta.width + sp.left + x
                if (i >> 3) < len(smeta.mask):
                    on = smeta.mask[i >> 3] & (1 << (i & 7))
                else:
                    on = page.getpixel((x, y))[3]
                if on:
                    j = y * pw + x
                    mask[j >> 3] |= 1 << (j & 7)
        name = f"{rel.rsplit('/', 1)[-1].split('.')[0]}page_{p.new}.tga"
        while name in mine.pages:
            name = name[:-4] + "_b.tga"
        like = ss.Sprite(want, 0, 0, w - 1, 0, h - 1, struct.pack("<5h", 0, 0, w - 1, 0, h - 1) + sp.raw[10:])
        meta = ss.Page(smeta.force32, pw, ph, bytes(mask))
        try:
            body = ss.add_page_sprite(mine_raw, want, name, meta, like)
        except ss.SheetError as e:
            p.warnings.append(f"{rel}: {e}")
            continue
        out = config.cache_dir("bring_shields") / p.new
        out.mkdir(parents=True, exist_ok=True)
        page.save(out / name, "TGA")
        size = (out / name).stat().st_size
        for c in cultures:
            dst = f"ui/{c}/interface/{name}"
            if not any(a.dst == dst for a in p.clone.assets):
                p.clone.assets.append(fc.AssetCopy(name, dst, False, 1, size, root=str(out)))
        note = f"{want}, {p.faction}'s own shield from {p.src_mod.name}"
        for dst, made in [(ss.file_of(p.mod.data, rel), body),
                          *ss.in_step(p.mod.data, rel, lambda r: ss.add_page_sprite(r, want, name, meta, like))]:
            e = _edit_for(p, dst)
            if e is None:
                p.clone.edits.append(fc.FileEdit(dst, fc.LOGO_LABELS[key], data=made, encoding="", count=1, note=note))
            else:
                e.data, e.note, e.skipped, e.count = made, note, "", 1
        values[key] = want
        p.laid.append(_i18n.msg(
            "eng.factionbring.laid_shield",
            "{rel}: {name}, {faction}'s own shield, on a page of its own for {n} culture(s)",
            rel=rel, name=want, faction=p.faction, n=len(cultures)))
    edits = {k: v for k, v in values.items() if rec.get(k) != v}
    if not edits:
        return
    try:
        block = fac.render_block(data_rf.block_text(rec), edits)
    except fac.FactionError:
        return
    _store(p, fac.REL, "Faction roster", data_rf.replace(rec.start, rec.end, block), fac.ENCODING)


def _lay_text(p: BringPlan, label: str) -> None:
    text = _working(p, _EXPANDED, LOC_ENCODING)
    # 2026-12-21: a Kingdoms campaign has only the compiled one, in its packs
    theirs = _strings(p.src_mod, _EXPANDED)
    if text is None or theirs is None:
        return
    src_texts = dict(stringsbin.from_txt(theirs))
    tok = re.compile(fc._key_tok(p.new.upper()))
    writes: Dict[str, str] = {}
    for tag, _ in stringsbin.from_txt(text):
        if not tok.search(tag):
            continue
        value = src_texts.get(tok.sub(lambda m: p.faction.upper(), tag), "")
        if not value.strip() or (label and tag == p.new.upper()):
            continue
        writes[tag] = value
    if not writes:
        return
    _store(p, _EXPANDED, "Faction name and event text",
           stringsbin.upsert_txt(text, writes), LOC_ENCODING)
    p.laid.append(_i18n.msg(
        "eng.factionbring.laid_text", "text/expanded.txt: {n} text(s) of {faction}'s",
        n=len(writes), faction=p.faction))


_HEAD = re.compile(r"^\s*faction\s*:\s*(\S+)", re.I)


def _section(lines: List[str], slot: str) -> Optional[Tuple[int, int]]:
    """``[start, end)`` of a ``faction: slot`` section, trailing blanks off."""
    heads = [(i, m.group(1).lower()) for i, ln in enumerate(lines)
             for m in [_HEAD.match(ln)] if m]
    for n, (i, name) in enumerate(heads):
        if name == slot:
            end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
            while end > i + 1 and not lines[end - 1].strip():
                end -= 1
            return i, end
    return None


def _lay_names(p: BringPlan) -> None:
    text = _working(p, _NAMES, fac.ENCODING)
    theirs = _read(p.src_mod, _NAMES, fac.ENCODING)
    if text is None or theirs is None:
        return
    nl = kb.newline_of(text)
    mine = kb.to_newline(text, "\n").split("\n")
    other = kb.to_newline(theirs, "\n").split("\n")
    at, got = _section(mine, p.new), _section(other, p.faction)
    if got is None:
        p.warnings.append(_i18n.msg(
            "eng.factionbring.no_names",
            "{faction} has no name lists in {mod}, so {new} keeps {frame}'s.",
            faction=p.faction, mod=p.src_mod.name, new=p.new, frame=p.frame))
        return
    if at is None:
        return
    body = [re.sub(r"(?i)faction\s*:\s*\S+", "faction: " + p.new, other[got[0]], count=1)]
    body += other[got[0] + 1:got[1]]
    mine[at[0]:at[1]] = body
    _store(p, _NAMES, "Character names", kb.to_newline("\n".join(mine), nl),
           fac.ENCODING)

    names: List[str] = []
    for line in body[1:]:
        code = line.split(";", 1)[0].strip()
        if code and code.lower() not in SECTIONS and " " not in code and "\t" not in code \
                and code not in names:
            names.append(code)
    mytxt = _strings(p.mod, NAMES_TXT)
    theirtxt = _strings(p.src_mod, NAMES_TXT)
    have = {k.lower() for k, _ in stringsbin.from_txt(mytxt or "")}
    src_has = {k.lower(): (k, v) for k, v in stringsbin.from_txt(theirtxt or "")}
    adds: Dict[str, str] = {}
    neither: List[str] = []
    for name in names:
        low = name.lower()
        if low in have:
            continue
        if low in src_has:
            key, value = src_has[low]
            adds[key] = value
        else:
            neither.append(name)
    if adds:
        # a mod with only the compiled file starts its names.txt from all of it,
        # never from these few, or its other names go at the next rebuild
        base = _working(p, NAMES_TXT, LOC_ENCODING)
        if base is None:
            base = mytxt
        _store(p, NAMES_TXT, "Character name text",
               stringsbin.upsert_txt(base if base is not None else "\r\n", adds),
               LOC_ENCODING)
    if neither:
        p.warnings.append(_i18n.msg(
            "eng.factionbring.names_no_text",
            "{n} of {faction}'s names have a text in neither mod and will show as their raw token: {names}",
            n=len(neither), faction=p.faction, names=", ".join(sorted(neither)[:12])))
    p.laid.append(_i18n.msg(
        "eng.factionbring.laid_names",
        "descr_names.txt: {faction}'s name lists ({n} name(s), {t} new text(s))",
        faction=p.faction, n=len(names), t=len(adds)))


_TYPE_LINE = re.compile(r"^\s*type\s+(\S.*?)\s*$")


def _figure_textures(lines: List[str], slot: str) -> Dict[str, Tuple[int, str]]:
    """``{figure type: (line index, path)}`` for the ``texture <slot>, path`` lines."""
    rx = re.compile(r"^\s*texture\s+" + re.escape(slot) + r"\s*,\s*(\S+)", re.I)
    found, cur = {}, None
    for i, ln in enumerate(lines):
        code = ln.split(";", 1)[0]
        m = _TYPE_LINE.match(code)
        if m:
            cur = m.group(1)
            continue
        m = rx.match(code)
        if m and cur is not None and cur not in found:
            found[cur] = (i, m.group(1))
    return found


def _lay_figures(p: BringPlan) -> None:
    text = _working(p, _STRAT_MODELS, fac.ENCODING)
    theirs = _read(p.src_mod, _STRAT_MODELS, fac.ENCODING)
    if text is None or theirs is None:
        return
    nl = kb.newline_of(text)
    mine = kb.to_newline(text, "\n").split("\n")
    ours = _figure_textures(mine, p.new)
    brought = _figure_textures(kb.to_newline(theirs, "\n").split("\n"), p.faction)
    done = 0
    for figure, (i, path) in ours.items():
        want = brought.get(figure)
        if want is None or want[1] == path:
            continue
        rel = _clean_rel(want[1])
        if not gamepack.exists(rel, p.mod) and not _schedule(p, rel):
            continue
        mine[i] = re.sub(r"^(\s*texture\s+" + re.escape(p.new) + r"\s*,\s*)\S+",
                         lambda m: m.group(1) + want[1], mine[i], count=1, flags=re.I)
        done += 1
    if not done:
        return
    _store(p, _STRAT_MODELS, "Campaign map models",
           kb.to_newline("\n".join(mine), nl), fac.ENCODING)
    p.laid.append(_i18n.msg(
        "eng.factionbring.laid_figures",
        "descr_model_strat.txt: {n} campaign-map figure(s) in {faction}'s textures",
        n=done, faction=p.faction))


def _lay_art(p: BringPlan, src_rf) -> None:
    slots = sorted({fac.slot_of(r.name) for r in src_rf.records})
    mine = Path(p.mod.data)
    pat = re.compile(re.escape(_STAND_IN + p.faction), re.I)

    def named(m):
        return p.new.upper() if m.group(0).isupper() else p.new

    items: List[fc.AssetCopy] = []
    for hit in fc._asset_hits(p.src_mod, p.faction, _STAND_IN + p.faction, slots):
        dst = pat.sub(named, hit.dst)
        if (mine / dst).exists():
            continue
        items.append(fc.AssetCopy(hit.src, dst, hit.is_dir, hit.files, hit.bytes,
                                  root=str(p.src_mod.data)))
    # 2026-12-13: a Kingdoms campaign keeps its art in its own packs, not loose
    have = {a.dst.lower() for a in items}
    for hit in _packed_art(p.src_mod, p.faction, slots):
        dst = pat.sub(named, hit.dst) if _STAND_IN in hit.dst else hit.dst
        if dst.lower() in have or any(dst.lower().startswith(d + "/") for d in have) or (mine / dst).exists():
            continue
        items.append(fc.AssetCopy(hit.src, dst, False, 1, hit.bytes, root=hit.root))
    if items:
        dsts = [a.dst for a in items]
        p.clone.assets = [
            a for a in p.clone.assets
            if a.root or not any(a.dst == d or a.dst.startswith(d + "/") for d in dsts)]
        p.clone.assets.extend(items)
        p.laid.append(_i18n.msg(
            "eng.factionbring.laid_art",
            "{n} art item(s) of {faction}'s, {files} file(s), in place of {frame}'s",
            n=len(items), faction=p.faction, files=sum(a.files for a in items),
            frame=p.frame))
        _regap(p)
    left = [a.dst for a in p.clone.assets if not a.root]
    if left:
        p.notes.append(_i18n.msg(
            "eng.factionbring.frame_art_left",
            "{n} picture(s) {faction} has none of in {mod} are {frame}'s, as a clone's would be: {list}",
            n=len(left), faction=p.faction, mod=p.mod.name, frame=p.frame,
            list=", ".join(left[:8])))


def _regap(p: BringPlan) -> None:
    """The clone's art gaps and their two warnings measured again once the
    brought faction's art is laid: they were the frame's, and a frame with no
    art of its own (a packed Kingdoms campaign) said all nine places were
    empty when the faction being brought fills them (2026-12-13)."""
    c = p.clone
    stale = {_i18n.msg("eng.factionclone.no_art_was_found_carrying_in", "no art was found carrying `{src}` in its name - the clone will fall back to whatever the engine shows for a faction with no symbol, banner or unit cards of its own", src=p.frame),
             _i18n.msg("eng.factionclone.of_the_places_a_factions_art", "{art_n} of the {ART_PLACES_n} places a faction's art lives got nothing, and `{new}` will show whatever the engine falls back to there until you draw one. Each is named with its reason, and none of them is something the copy could have done differently - a clone gets what the donor has.", art_n=len(c.art), ART_PLACES_n=len(fc.ART_PLACES), new=p.new)}
    c.warnings = [w for w in c.warnings if w not in stale]
    c.art = [g for g in c.art if not any(a.dst == g["rel"] or a.dst.startswith(g["rel"] + "/") for a in c.assets)]
    if c.art:
        c.warnings.append(_i18n.msg("eng.factionclone.of_the_places_a_factions_art", "{art_n} of the {ART_PLACES_n} places a faction's art lives got nothing, and `{new}` will show whatever the engine falls back to there until you draw one. Each is named with its reason, and none of them is something the copy could have done differently - a clone gets what the donor has.", art_n=len(c.art), ART_PLACES_n=len(fc.ART_PLACES), new=p.new))


def _packed_art(src_mod, faction: str, slots) -> List[fc.AssetCopy]:
    """The faction's art inside ``src_mod``'s own packs (a Kingdoms campaign:
    ``mods/<name>/data/...`` in ``packs/data_0.pack``), under the same roots
    and by the same name rule as :func:`factionclone._asset_hits`: a file whose
    path names the faction, the longest slot owning a name. Each is read out
    into the toolkit's cache (as :func:`gamepack.lookup` does); the mod is
    never written. A file the mod also has loose is the loose one's."""
    prefix = gamepack.own_prefix(src_mod)
    if not prefix or not prefix.startswith("mods/"):
        return []
    tok = re.compile(fc._key_tok(faction), re.I)
    rivals = [re.compile(fc._key_tok(s), re.I) for s in slots
              if s != faction and len(s) > len(faction) and tok.search(s)]
    roots = tuple(r.lower().rstrip("/") + "/" for r in fc.ART_ROOTS)
    data = Path(src_mod.data)
    out: List[fc.AssetCopy] = []
    seen = set()
    for pack in gamepack.packs(src_mod.root):
        for name in pack.entries:
            if not name.startswith(prefix):
                continue
            rel = name[len(prefix):]
            if not rel.startswith(roots) or rel in seen or (data / rel).exists():
                continue
            parts = rel.split("/")
            if not any(tok.search(x) and not any(r.search(x) for r in rivals) for x in parts[1:]):
                continue
            seen.add(rel)
            path = gamepack.extract(rel, src_mod.root, prefix)
            if path is None:
                continue
            dst = "/".join(tok.sub(lambda m: (_STAND_IN + faction).upper() if m.group(0).isupper()
                                   else _STAND_IN + faction, x) if i else x for i, x in enumerate(parts))
            out.append(fc.AssetCopy(path.name, dst, False, 1, path.stat().st_size, root=str(path.parent)))
    return out


_MODELDB = "unit_models/battle_models.modeldb"
_CHARACTERS = "descr_character.txt"
_BANNERS = "descr_banners_new.xml"


def _character_models(text: str, slot: str) -> set:
    """The ``battle_model`` names descr_character.txt gives ``slot``: a
    general's own model in battle, which the engine draws in its faction's
    skin as it does a unit's."""
    out, facs = set(), []
    for line in text.splitlines():
        w = line.split(None, 1)
        if not w:
            continue
        if w[0].lower() == "faction":
            facs = [x.strip().lower() for x in w[1].split(",")] if len(w) > 1 else []
        elif w[0].lower() == "battle_model" and slot in facs and len(w) > 1:
            out.add(w[1].split(";")[0].strip().lower())
    return out


#: a faction's banner picture by kind, whichever slot it is named after:
#: ``Faction_banner_<slot>[_trans].texture``, ``royal_banner_<slot>.texture``
_BANNER_KIND = re.compile(r"^(faction_banner|royal_banner)_(.+?)(_trans)?(\.\w+)$", re.I)


def _lay_banners(p: BringPlan) -> None:
    """The new faction's rows in descr_banners_new.xml name the banner art
    brought for it. The clone copied its frame's rows, and kept the frame's
    pictures there because the faction's own were not in this mod yet; they
    come out of the other mod after (2026-12-20, R-20261220-C2105E: Novgorod
    flew Russia's banners). A picture named after another slot, as SSHIM's
    cumans fly ``Faction_banner_aztecs``, is matched by its kind instead: a
    faction or royal banner, or its translucency map."""
    text = _working(p, _BANNERS, fc.ENCODING)
    if text is None:
        return
    laid = {a.dst.lower() for a in p.clone.assets if a.root}
    tok = re.compile(fc._key_tok(p.frame), re.I)
    row = re.compile(r'<[^>]*\bFaction\s*=\s*"' + re.escape(p.new) + r'"[^>]*>', re.I)
    done = 0

    def laid_as(path: str) -> bool:
        rel = path.replace("\\", "/").lower()
        return (rel[len("data/"):] if rel.startswith("data/") else rel) in laid

    def swap(m):
        nonlocal done
        value = m.group(2)
        name = value.replace("\\", "/").rsplit("/", 1)[-1]
        head = value[:len(value) - len(name)]
        kind = _BANNER_KIND.match(name)
        if tok.search(name):
            renamed = head + tok.sub(lambda t: p.new.upper() if t.group(0).isupper() else p.new, name)
        elif kind and kind.group(2).lower() != "trans":
            renamed = f"{head}{kind.group(1)}_{p.new}{kind.group(3) or ''}{kind.group(4)}"
        else:
            return m.group(0)
        if not laid_as(renamed):
            return m.group(0)
        done += 1
        return m.group(1) + renamed + m.group(3)

    out = row.sub(lambda r: re.sub(r'(\w+Map\s*=\s*")([^"]*)(")', swap, r.group(0)), text)
    if done:
        _store(p, _BANNERS, "Battle banners", out, fc.ENCODING)
        p.laid.append(_i18n.msg(
            "eng.factionbring.laid_banners",
            "descr_banners_new.xml: {n} banner picture(s) of {new}'s own in place of {frame}'s",
            n=done, new=p.new, frame=p.frame))


def _lay_skins(p: BringPlan) -> None:
    """A texture record for the new faction in every battle model of a unit
    it will own. The clone gives it one wherever its frame has one; the units
    it shares with the other mod keep this mod's models, which may carry no
    record for the frame either, and a model with no record for the faction
    showing it is drawn invisible (2026-12-13: Novgorod's 29 shared units had
    russia's records only). The frame's record is the one copied where there
    is one, else the first that is not the rebels'."""
    from . import edu as edumod
    from . import modeldb as mdb
    from . import modeltext
    # the file this mod's game reads: M2EX's text models, or the .modeldb
    in_text = bool(getattr(p.mod, "text_models", False))
    rel, enc = (modeltext.TEXT_REL, modeltext.ENCODING) if in_text else (_MODELDB, fc.ENCODING)
    edu_text = _working(p, _EDU, fac.ENCODING)
    text = _working(p, rel, enc)
    if edu_text is None or text is None:
        return
    names = set()
    for u in edumod.parse_text(edu_text).units:
        if p.new in [o.strip().lower() for o in u.ownership]:
            names.update(n.lower() for n in [u.soldier_model] + u.upgrade_models if n)
            # 2026-12-20 (R-20261220-C2105E): the captain and the horse are
            # drawn in the faction's skin as well, or the captain is invisible
            names.update(n.lower() for n in u.officers if n)
            if u.mount:
                names.update(p.mod.mount_models(u.mount))
    names.update(_character_models(_working(p, _CHARACTERS, fac.ENCODING) or "", p.new))
    done = 0
    if in_text:
        bare = {e.name.lower() for e in modeltext.parse(text) if e.name.lower() in names
                and not {t.faction.lower() for t in e.main_textures} & {p.new, "all"}}
        out, lines = fc.clone_text_models(text, p.frame, p.new, names=bare)
        done = len(bare) if lines else 0
    else:
        db = mdb.parse_text(text)
        for e in db.entries:
            if e.name.lower() not in names or any(t.faction.lower() == p.new for t in e.main_textures):
                continue
            raw = mdb.add_texture_factions(e.raw, [p.new], prefer=p.frame, pad=e.first_entry_pad)
            if raw != e.raw:
                e.raw, done = raw, done + 1
        out = db.to_text()
    if done:
        _store(p, rel, "Battle model skins", out, enc)
        p.laid.append(_i18n.msg(
            "eng.factionbring.laid_skins",
            "{rel}: a skin for {new} in {n} model(s) of the units it owns, so none is drawn invisible",
            rel=rel.rsplit("/", 1)[-1], new=p.new, n=done))


def _signature(raw: str) -> List[Tuple[str, ...]]:
    sig = []
    for line in raw.splitlines():
        code = line.split(";", 1)[0].replace(",", " , ").split()
        if code and code[0] != "ownership":
            sig.append(tuple(code))
    return sig


def _split_units(p: BringPlan, owned: List[str]) -> None:
    try:
        here = p.mod.edu.by_type()
        theirs = p.src_mod.edu.by_type()
    except Exception:
        here, theirs = {}, {}
    for name in owned:
        mine, src = here.get(name), theirs.get(name)
        if mine is not None and src is not None \
                and _signature(mine.raw) == _signature(src.raw):
            p.shared.append(name)
        else:
            p.bring.append(name)


_OWN = re.compile(r"^(\s*ownership\s+)([^;]*?)(\s*(?:;.*)?)$")


def _set_ownership(text: str, new: str, shared: List[str], drop: bool) -> str:
    nl = kb.newline_of(text)
    lines = kb.to_newline(text, "\n").split("\n")
    cur = None
    for i, ln in enumerate(lines):
        m = _TYPE_LINE.match(ln.split(";", 1)[0])
        if m:
            cur = m.group(1)
            continue
        m = _OWN.match(ln)
        if not m or cur is None:
            continue
        owners = [o.strip() for o in m.group(2).split(",") if o.strip()]
        if cur in shared:
            if new not in owners:
                owners.append(new)
        elif drop and new in owners:
            owners.remove(new)
        else:
            continue
        lines[i] = m.group(1) + ", ".join(owners) + m.group(3)
    return kb.to_newline("\n".join(lines), nl)


_ERA = re.compile(r"^(\s*era\s+\d+\s+)([^;]*?)(\s*(?:;.*)?)$", re.I)
_RECRUIT = re.compile(r'^\s*(?:recruit_pool|recruit|retrain_pool|retrain)\s+(?:"([^"]+)"|(\S+))', re.I)
_FACTIONS = re.compile(r"(\bnot\s+)?\bfactions\s*\{([^{}]*)\}", re.I)


def _owned_types(text: str, new: str, culture: str) -> set:
    """The units of an EDU ``new`` may field: named, by its culture, or ``all``."""
    names = {new.lower(), culture.lower(), "all"}
    return {u.type for u in edu.parse_text(text).units
            if names & {o.strip().lower() for o in u.ownership}}


def _leave_eras(text: str, new: str, owned: set) -> str:
    """``new`` out of the ``era`` lines of the units it does not own: the
    custom battle list goes by those, and showed the frame's units there
    beside the faction's own (2026-12-24, 23 of Russia's)."""
    nl = kb.newline_of(text)
    out, cur = [], None
    for ln in kb.to_newline(text, "\n").split("\n"):
        t = _TYPE_LINE.match(ln.split(";", 1)[0])
        m = _ERA.match(ln)
        if t:
            cur = t.group(1)
        elif m and cur is not None and cur not in owned:
            names = [o.strip() for o in m.group(2).split(",") if o.strip()]
            kept = [o for o in names if o.lower() != new]
            if not kept:
                continue                          # an empty era line is not valid
            if kept != names:
                ln = m.group(1) + ", ".join(kept) + m.group(3)
        out.append(ln)
    return kb.to_newline("\n".join(out), nl)


def _leave_pools(text: str, new: str, owned: set) -> str:
    """``new`` out of the recruit lines of units it does not own, which the
    clone put it in beside the frame: the game logs an error for each
    (2026-12-24, 132 of them). A ``not`` list keeps it, since leaving that
    would allow the unit; so does a list with nobody else on it."""
    nl = kb.newline_of(text)
    name = re.compile(r"[ \t]*(?<![\w-])" + re.escape(new) + r"[ \t]*,|,[ \t]*" + re.escape(new) + r"(?=\s*$)", re.I)

    def leave(m):
        names = [x for x in re.split(r"[\s,]+", m.group(2).lower()) if x]
        if m.group(1) or new not in names or len(names) == 1:
            return m.group(0)
        at = m.start(2) - m.start()
        return m.group(0)[:at] + name.sub("", m.group(2), count=1) + "}"

    lines = kb.to_newline(text, "\n").split("\n")
    for i, ln in enumerate(lines):
        m = _RECRUIT.match(ln)
        if m and (m.group(1) or m.group(2)).strip() not in owned:
            lines[i] = _FACTIONS.sub(leave, ln)
    return kb.to_newline("\n".join(lines), nl)


def _lay_units(p: BringPlan, want_units: bool, frame_units: bool) -> None:
    new, faction, frame = p.new, p.faction, p.frame
    if not want_units:
        p.notes.append(_i18n.msg(
            "eng.factionbring.units_left",
            "Its units were not asked for: {new} fields {frame}'s units, as a clone would.",
            new=new, frame=frame))
        return
    owned = own_units(p.src_mod, faction)
    if not owned:
        p.warnings.append(_i18n.msg(
            "eng.factionbring.no_units",
            "No unit in {mod} names {faction} in its ownership, so {new} keeps {frame}'s units.",
            mod=p.src_mod.name, faction=faction, new=new, frame=frame))
        return
    _split_units(p, owned)
    text = _working(p, _EDU, fac.ENCODING)
    if text is not None:
        text = _set_ownership(text, new, p.shared, not frame_units)
        if not frame_units:
            rec = _find(fac.parse_text(_working(p, fac.REL, fac.ENCODING) or ""), new)
            owned_here = _owned_types(text, new, (rec.get("culture") if rec else "") or "")
            text = _leave_eras(text, new, owned_here)
            pools = _working(p, _EDB, fac.ENCODING)
            left = _leave_pools(pools, new, owned_here) if pools is not None else None
            if left != pools:
                _store(p, _EDB, "Recruitment and construction", left, fac.ENCODING)
        _store(p, _EDU, "Unit roster ownership", text, fac.ENCODING)
    if not frame_units:
        p.laid.append(_i18n.msg(
            "eng.factionbring.laid_units",
            "export_descr_unit.txt: {new} owns {shared} unit(s) this mod has just as {faction} has them, and none of {frame}'s",
            new=new, shared=len(p.shared), faction=faction, frame=frame))
    if p.bring:
        p.notes.append(_i18n.msg(
            "eng.factionbring.units_follow",
            "{n} unit(s) of {faction}'s come by Unit Transfer once {new} is written, each its own entry in the Log: {list}",
            n=len(p.bring), faction=faction, new=new, list=", ".join(p.bring)))


# ---------------------------------------------------------------------------
# plan and apply


def plan(mod, src_mod, body: dict) -> BringPlan:
    given = str(body.get("faction") or "").strip().lower()
    new = str(body.get("new") or "").strip().lower()
    p = BringPlan(mod=mod, src_mod=src_mod, faction=given)
    src_rf = _roster(src_mod)
    srcrec = _find(src_rf, given) if given else None
    if srcrec is None:
        p.clone = fc.ClonePlan(mod=mod, new=new)
        p.errors.append(_i18n.msg(
            "eng.factionbring.not_in_source", "{faction} is not a faction in {mod}",
            faction=given or "?", mod=getattr(src_mod, "name", "") or "?"))
        return p
    p.faction = fac.slot_of(srcrec.name)
    p.frame = frame_for(mod, srcrec.get("culture") or "",
                        str(body.get("source") or "").strip().lower())
    label = str(body.get("label") or "").strip() or _texts(src_mod).get(p.faction.upper()) \
        or p.faction
    want_art = bool(body.get("art", True))
    p.clone = fc.plan(mod, {"source": p.frame, "new": new, "label": label,
                            "titles": body.get("titles"), "art": want_art,
                            "rename": False})
    if p.clone.errors:
        return p

    _lay_record(p, srcrec)
    _lay_text(p, label)
    _lay_names(p)
    _lay_figures(p)
    if want_art:
        _lay_art(p, src_rf)
        _lay_banners(p)
        _lay_shields(p, srcrec)
    _lay_units(p, bool(body.get("units", True)), bool(body.get("frame_units", False)))
    _lay_skins(p)
    p.notes.append(_i18n.msg(
        "eng.factionbring.not_brought",
        "Not brought from {mod}: {faction}'s towns, armies and family (give {new} a place in descr_strat.txt), scripts and events naming it, and traits only it has.",
        mod=src_mod.name, faction=p.faction, new=p.new))
    return p


def apply(p: BringPlan, reload: Callable[[], object]) -> Dict:
    from . import cleaner, config, transfer

    if p.errors:
        raise ValueError(_i18n.msg("eng.factionclone.cannot_apply",
                                   "cannot apply: {why}", why="; ".join(p.errors)))
    out = fc.apply(p.clone)
    new, src_mod = p.new, p.src_mod
    record = out.get("record") or {}
    record.setdefault("options", {})["brought_from"] = f"{src_mod.name}:{p.faction}"
    try:
        config.update_log(record.get("id") or out["id"], options=record["options"])
    except Exception:
        pass

    done: List[Dict] = []
    failed: List[Dict] = []
    for unit in p.bring:
        try:
            dest = reload()
            known = src_mod.edu.by_type().get(unit)
            opts = transfer.TransferOptions(
                set_recruitment=True, recruit_as=p.frame, field_overrides={"ownership": new},
                new_type=f"{unit} ({new})",
                new_dictionary=f"{known.dictionary}_{new}" if known else None)
            tp = transfer.plan_transfer(src_mod, unit, dest, opts)
            if tp.skipped:
                failed.append({"unit": unit, "error": "skipped"})
                continue
            res = transfer.apply_transfer(tp)
            done.append({"unit": unit, "as": tp.resolved_type, "id": res.get("id")})
        except Exception as e:
            failed.append({"unit": unit, "error": str(e)})
    if done:
        out["strings_bin"] = cleaner.refresh_strings_bin(
            Path(reload().root), cleaner.STRINGS_BIN_REL)
    out.update({"faction": new, "from_mod": src_mod.name, "brought": p.faction,
                "units": done, "units_failed": failed, "shared": list(p.shared)})
    return out
