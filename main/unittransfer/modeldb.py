"""Parser/writer for battle_models.modeldb (M2TW).

The file is a length-prefixed token stream ("serialization archive"):
  * a string is stored as ``<byte-length> <that many chars>``
  * numbers are bare whitespace-delimited tokens

Header:  ``<len> serialization::archive 3 0 0 0 0 <COUNT> 0 0``
where ``<len>`` is the length of the literal "serialization::archive" and
``<COUNT>`` = number-of-real-models + 1 (the extra one is the leading ``blank`` entry).

Verified end-to-end against Third_Age_Reforged (1026 models) and
Divide_and_Conquer_EUR (2192 models): both parse to a clean EOF and round-trip
byte-exact through :meth:`ModelDb.to_text`.

For every entry we keep the *raw source substring* that produced it, so a
transfer appends a source entry verbatim and only bumps the header count -
untouched entries are never re-serialized.
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from pathlib import Path

from . import keyblock as kb
from typing import Callable, Dict, List, Optional, Tuple
from . import i18n as _i18n

# modeldb is single-byte text (paths are ASCII). latin-1 round-trips every byte
# 1:1, which keeps raw spans exact.
ENCODING = "latin-1"
ARCHIVE_MAGIC = "serialization::archive"


def pbr_beside(rel: str) -> List[str]:
    """M2EX's PBR files of a texture by their names, whether or not they are
    there: ``x_pbr.texture`` (metal, shade, glow, roughness) and ``x_pbrn.texture``
    beside ``x.texture``. No model names them, so whatever copies, moves or clears
    out an entry's textures asks here."""
    stem, dot, ext = (rel or "").rpartition(".")
    if not dot or ext.lower() not in ("texture", "dds", "tga") or stem.lower().endswith(("_pbr", "_pbrn")):
        return []
    return [f"{stem}_pbr.{ext}", f"{stem}_pbrn.{ext}"]


@dataclass
class Animation:
    mount_type: str            # horse | none | elephant | camel
    primary_skeleton: str
    secondary_skeleton: str
    pri_weapons: List[str] = field(default_factory=list)
    sec_weapons: List[str] = field(default_factory=list)

    def skeletons(self) -> List[str]:
        return [s for s in (self.primary_skeleton, self.secondary_skeleton) if s]

    def weapon_skeletons(self) -> List[str]:
        """The weapon skeletons, primary then secondary: skeleton names too, in
        the same pack as the body's (ROCSS 5 372 of 5 375 found there)."""
        return [s for s in self.pri_weapons + self.sec_weapons if s]


@dataclass
class Texture:
    faction: str
    texture: str
    normal: str
    sprite: str


@dataclass
class ModelEntry:
    name: str
    scale: float
    lods: List[Tuple[str, int]]          # (mesh, distance)
    main_textures: List[Texture]
    attach_textures: List[Texture]
    animations: List[Animation]
    torch_index: int
    torch: List[float]                   # 6 floats
    raw: str = ""                        # verbatim source text for this entry
    first_entry_pad: bool = False        # see _read_entry's ``pad`` argument
    #: Rome's own lines for it, which hold more than the ``.modeldb`` form can
    #: (:func:`unittransfer.modeltext.rome_fit`)
    text: str = ""

    def skeletons(self) -> List[str]:
        out: List[str] = []
        for a in self.animations:
            out.extend(a.skeletons())
        return out

    def weapon_skeletons(self) -> List[str]:
        out: List[str] = []
        for a in self.animations:
            out.extend(a.weapon_skeletons())
        return out

    def mesh_files(self) -> List[str]:
        return [mesh for mesh, _ in self.lods if mesh]

    def texture_files(self) -> List[str]:
        files: List[str] = []
        for t in list(self.main_textures) + list(self.attach_textures):
            for p in (t.texture, t.normal, t.sprite):
                if p and p != "0":
                    files.append(p)
        # de-dup, keep order
        seen, out = set(), []
        for f in files:
            if f not in seen:
                seen.add(f)
                out.append(f)
        return out

    def factions(self) -> List[str]:
        return sorted({t.faction for t in self.main_textures} |
                      {t.faction for t in self.attach_textures})

    def content_key_mapped(self, path_fn):
        """content_key with every file path passed through ``path_fn``.

        Lets callers compare two entries *modulo* a path rewrite (e.g. the
        reroute/mod_folder relocation), so a model copied into a mod-specific
        folder still counts as identical to its original for dedup purposes.
        """
        mp = path_fn
        return (
            round(self.scale, 4),
            tuple((mp(m), d) for m, d in self.lods),
            tuple((t.faction, mp(t.texture), mp(t.normal), mp(t.sprite))
                  for t in self.main_textures),
            tuple((t.faction, mp(t.texture), mp(t.normal), mp(t.sprite))
                  for t in self.attach_textures),
            tuple((a.mount_type, a.primary_skeleton, a.secondary_skeleton,
                   tuple(a.pri_weapons), tuple(a.sec_weapons)) for a in self.animations),
            self.torch_index,
            tuple(round(x, 4) for x in self.torch),
        )

    def content_key(self):
        """Everything that defines the entry EXCEPT its name (for dedup compare).

        Includes LOD mesh filenames + all texture paths, so 'identical' means
        truly identical (same content including file names), per spec.
        """
        return self.content_key_mapped(lambda p: p)

    def content_equals(self, other: "ModelEntry") -> bool:
        return self.content_key() == other.content_key()


class _Desync(ValueError):
    """The stream stopped making sense, and where.

    Every field in this file is found by counting from the one before it, so the
    first wrong number does not fail - it silently shifts everything after it by
    a field, and the read dies somewhere else entirely, on whatever innocent word
    now sits where a number should be. ``at`` is that landing point;
    :func:`_desync_message` turns it and the reader's trail back into the place a
    person can actually go and look.
    """

    def __init__(self, at: int, what: Callable[[], str], exact: bool = False):
        self.at = at
        #: ``what`` and ``note`` make their text when it is asked for: a view of a
        #: broken file (:func:`parse_view`) tries thousands of places, and every
        #: message made is remembered for the page
        self.what = what
        #: what the reader was counting through when it lost the thread, set by
        #: whichever loop knows - a list whose count is one too many is the
        #: commonest hand-edit in this file and the only one worth naming.
        self.note: Optional[Callable[[], str]] = None
        #: the number to doubt, as ``(start, end)``, when the message names one: the
        #: list's count that goes with ``note``, or the length :func:`_suspect` saw
        self.cause: Optional[Tuple[int, int]] = None
        #: how many of that list's textures did read
        self.held = 0
        #: True when ``what`` is pointing AT the mistake rather than at where the
        #: read fell over. The long explanation below - "the number that did this
        #: is somewhere above" - is for the second case; printing it after a
        #: sentence that just named the exact character reads like the tool does
        #: not know what it found.
        self.exact = exact
        #: the one edit that mends the file at this spot, when the damage is a
        #: shape this module recognises for certain: ``(start, end, replacement,
        #: note)``. :func:`repair_text` applies it; the reader never does.
        self.fix: Optional[Tuple[int, int, str, str]] = None
        super().__init__()

    def __str__(self) -> str:
        return self.what()


def _is_number(v: str) -> bool:
    try:
        float(v)
    except ValueError:
        return False
    return v[-1:].isdigit()             # not "inf", "nan" or "1e"


def _line_col(text: str, i: int) -> Tuple[int, int]:
    return text.count("\n", 0, i) + 1, i - text.rfind("\n", 0, i)


def _snippet(text: str, i: int, before: int = 30, after: int = 40) -> str:
    """The file either side of ``i``, on one line, with the spot marked."""
    lead = text[max(0, i - before):i].replace("\n", " | ")
    rest = text[i:i + after].replace("\n", " | ")
    return f"...{lead}>>{rest}..."


class _Reader:
    """Length-prefixed token reader mirroring the ModdingTool FileStream."""

    def __init__(self, text: str):
        self.s = text
        self.i = 0
        self.n = len(text)
        #: the last few strings read, as (offset, declared length, value, end
        #: offset) - kept only so a failure can point back at the number that
        #: caused it
        self.trail: List[Tuple[int, int, str, int]] = []
        #: name of the entry being read, for the same reason
        self.entry = ""

    def _skip_ws(self) -> None:
        while self.i < self.n and self.s[self.i].isspace():
            self.i += 1

    def token(self) -> str:
        self._skip_ws()
        start = self.i
        while self.i < self.n and not self.s[self.i].isspace():
            self.i += 1
        return self.s[start:self.i]

    def get_int(self) -> int:
        self._skip_ws()
        at, tok = self.i, self.token()
        try:
            return int(tok)
        except ValueError:
            raise self._not_a_number(at, tok) from None

    def _not_a_number(self, at: int, tok: str) -> _Desync:
        """The refusal for a token that should be a number, with the mend when it
        is two numbers that lost the space between them.

        Silmarillion_Total_War's ``baneling_mount`` ends ``0 0-1 0 0 0 0 0 0``
        where every other entry has ``0 0 -1 ...``: a minus sign cannot sit
        inside a number, so ``0-1`` is ``0`` and ``-1`` and nothing else. Read
        as one field it shifts the torch line by one and the next entry's name
        is eaten as a number.
        """
        cut = next((k for k in range(1, len(tok)) if tok[k] == "-"
                    and _is_number(tok[:k]) and _is_number(tok[k:])), 0)
        if not cut:
            return _Desync(at, lambda: _i18n.msg("eng.modeldb.number_expected", "expected a number here and found {tok}", tok=repr(tok)))
        e = _Desync(at, lambda: _i18n.msg("eng.modeldb.two_numbers", "{tok} is two numbers, {a} and {b}, with the space between them lost - a field short here shifts everything after it. Put the space back and the file reads", tok=repr(tok), a=tok[:cut], b=tok[cut:]), exact=True)
        line, col = _line_col(self.s, at)
        e.fix = (at + cut, at + cut, " ",
                 _i18n.msg("eng.modeldb.two_numbers_fix", "line {line}, column {col}: {tok} split back into {a} and {b}, the space between them lost", line=line, col=col, tok=repr(tok), a=tok[:cut], b=tok[cut:]))
        return e

    def skip_blank_fields(self, fields: int) -> None:
        """Read the ``blank`` entry's fields: numbers, plus a name where one sits.

        Nearly every file writes 39 bare numbers. Some put a real name in one of
        those slots (Divide_and_Conquer_EUR has ``14 MTW2_Swordsman`` where the
        others have a ``0``), so the slot is a length-prefixed string that happens
        to be empty elsewhere. A number followed by something that is not a number
        is that length and its name; the name counts as ONE field.
        """
        for _ in range(fields):
            self._skip_ws()
            at, tok = self.i, self.token()
            try:
                int(tok)
            except ValueError:
                raise self._not_a_number(at, tok) from None
            save = self.i
            nxt = self.token()
            self.i = save
            try:
                float(nxt)
                is_name = False
            except ValueError:
                is_name = bool(nxt)
            if is_name:
                self.i = at
                self.get_string()

    def get_float(self) -> float:
        self._skip_ws()
        at, tok = self.i, self.token()
        try:
            return float(tok)
        except ValueError:
            raise self._not_a_number(at, tok) from None

    def get_attach_sprite(self) -> str:
        """The fourth field of an ATTACHMENT texture group: a ``0``, or a sprite.

        Almost every file writes a bare ``0`` here - this format's way of saying
        *no name follows* - and it is easy to conclude the slot can hold nothing
        else. It can. Mods fill it: BOTET writes
        ``44 unit_sprites/france_Elector_count_sprite.spr`` into one and
        Thera_Redux writes another, and with those names read as names both files
        run to a clean EOF and round-trip byte-exact. The TWCenter syntax checker
        walks attachment groups with the same routine it walks body groups, for
        the same reason.

        What is NOT a length is the stray character a hand edit leaves glued to
        the ``0`` - a ``slave`` skin deleted by hand and the ``1`` off the removed
        line left behind, giving ``... .texture 01``. Read 1 as a length and the
        next field is eaten as a one-character name, and the read dies two lines
        down on a word that is fine where it sits, which is the worst error this
        format can produce.

        The two are told apart by looking. A real sprite is a ``.spr`` path that
        fills exactly the characters its length claims and stops on whitespace; a
        stray digit's "name" is none of those things. So a name that holds up is
        read, and anything else is refused AT the stray character with the fix in
        the sentence - refused rather than assumed away, because half a dozen span
        walkers further down this file re-walk the same bytes to place an edit,
        and one of them reading a file differently from the others is how a save
        writes at the wrong offset.
        """
        self._skip_ws()
        at, tok = self.i, self.token()
        try:
            length = int(tok)
        except ValueError:
            lead = len(tok) - len(tok.lstrip("0123456789"))
            if lead and tok[:lead] == "0" * lead:
                e = _Desync(at + lead, lambda: _i18n.msg("eng.modeldb.stray_glued", "a stray {stray} is glued to the {zero} that says this attachment has no sprite, most likely left by a hand edit. Delete it and the file reads", stray=repr(tok[lead:]), zero=tok[:lead]), exact=True)
                line, col = _line_col(self.s, at + lead)
                e.fix = (at + lead, at + len(tok), "",
                         _i18n.msg("eng.modeldb.stray_glued_fix", "line {line}, column {col}: deleted a stray {stray} glued to the 0 after an attachment texture", line=line, col=col, stray=repr(tok[lead:])))
                raise e
            raise _Desync(
                at, lambda: _i18n.msg("eng.modeldb.length_expected", "expected the length of a name here and found {tok}", tok=repr(tok))) from None
        if length == 0:
            return ""
        before = self.i
        self._skip_ws()
        val = self.s[self.i:self.i + length]
        if (len(val) == length
                and not any(c.isspace() for c in val)
                and val.lower().endswith(".spr")
                and (self.i + length >= self.n or self.s[self.i + length].isspace())):
            self.i += length
            self.trail.append((at, length, val, self.i))
            del self.trail[:-6]
            return val
        self.i = before
        e = _Desync(at, lambda: _i18n.msg("eng.modeldb.sprite_length", "an attachment texture's sprite length is written as {tok} here, and it is neither the 0 that says this attachment has no sprite nor the length of a sprite path written after it. A digit left glued to the 0 by a hand edit reads exactly like this. Delete what follows the 0 at this spot and the file reads", tok=repr(tok)), exact=True)
        if len(tok) > 1 and tok[0] == "0":
            # ``01``: the 0 is there and something is glued to it - certain
            # enough to mend. A bare ``1`` might be anything, so it is not.
            line, col = _line_col(self.s, at)
            e.fix = (at + 1, at + len(tok), "",
                     _i18n.msg("eng.modeldb.stray_glued_fix", "line {line}, column {col}: deleted a stray {stray} glued to the 0 after an attachment texture", line=line, col=col, stray=repr(tok[1:])))
        raise e

    def _blank_name(self, length: int) -> bool:
        """True, and past it, if this name is the whitespace after its length.

        The game reads a name the Boost way: the length, ONE separating
        character, then exactly that many characters, whatever they are. This
        reader skips all whitespace before a name instead, which is the same
        thing for every name that is a word. It is not when a hand edit leaves a
        length with only spaces and the line break after it (WOTW writes
        ``19 MTW2_HR_Sword_Slash 2`` with two trailing spaces): the game takes
        the blank as the name and reads on, this reader took the next line's
        number as the name and fell out of step.

        So only when the usual read would end inside a word or take a space
        into the name, and the blank run
        after the separator is long enough to hold the whole name (a line break
        is two characters on disk), is the name the blank. The file is read with
        its line breaks folded to one character, hence the count.
        """
        k = j = self.i
        while j < self.n and self.s[j].isspace():
            j += 1
        end = j + length
        if j - k < 2 or end >= self.n or (self.s[end].isspace() and
                                          not any(c.isspace() for c in self.s[j:end])):
            return False
        run = self.s[k + 1:j]
        if length > len(run) + run.count("\n"):
            return False
        self.i = j
        return True

    def get_string(self) -> str:
        self._skip_ws()
        at, tok = self.i, self.token()
        try:
            length = int(tok)
        except ValueError:
            raise _Desync(
                at, lambda: _i18n.msg("eng.modeldb.length_expected", "expected the length of a name here and found {tok}", tok=repr(tok))) from None
        if length <= 0 or self._blank_name(length):
            return ""
        self._skip_ws()
        if self.i + length > self.n:
            left = self.n - self.i
            raise _Desync(at, lambda: _i18n.msg("eng.modeldb.name_past_end", "a name is written as {length} characters long, and only {left} are left in the file", length=length, left=left))
        val = self.s[self.i:self.i + length]
        self.i += length
        self.trail.append((at, length, val, self.i))
        del self.trail[:-6]
        return val


@dataclass
class ModelDb:
    header_ints: List[int]               # the 8 ints after the archive magic
    blank_raw: str                       # verbatim "blank" entry (leading padding entry)
    entries: List[ModelEntry]
    body_start: int = 0                  # offset in source where the body begins
    trailing: str = ""                   # bytes after the last entry (usually "\n")
    header_raw: str = ""                 # verbatim original header (incl trailing whitespace)

    def by_name(self) -> Dict[str, ModelEntry]:
        return {e.name: e for e in self.entries}

    def get(self, name: str) -> Optional[ModelEntry]:
        return self.by_name().get(name.lower())

    def all_skeletons(self) -> set:
        out: set = set()
        for e in self.entries:
            out.update(e.skeletons())
        out.discard("")
        return out

    def to_text(self) -> str:
        # +1 for the blank sentinel entry, but only if the source file had one
        # -- some mods (e.g. those lacking the vanilla "blank" padding entry)
        # count every entry as real.
        count = len(self.entries) + (1 if self.blank_raw else 0)
        if self.header_raw and count == self.header_ints[5]:
            # No entries added/removed: emit the original header byte-for-byte.
            header = self.header_raw
        else:
            ints = list(self.header_ints)
            ints[5] = count            # entry-count slot
            header = (f"{len(ARCHIVE_MAGIC)} {ARCHIVE_MAGIC} "
                      + " ".join(str(x) for x in ints) + "\n")
        body = self.blank_raw + "".join(e.raw for e in self.entries) + self.trailing
        return header + body

    def write(self, path: str | Path) -> None:
        Path(path).write_text(self.to_text(), encoding=ENCODING)


class ModelDbView(ModelDb):
    """A file with broken entries, read past them: to look at, never to save."""

    def __init__(self, entries: List[ModelEntry], skipped: List[str]):
        super().__init__([], "", entries)
        self.skipped = skipped

    def to_text(self) -> str:
        raise ValueError(_i18n.msg("eng.modeldb.view_not_saved", "battle_models.modeldb has entries that do not read, so it can be looked at and not saved. Repair it first."))


def _whole_name(g: _Reader) -> Optional[Tuple[int, str]]:
    """The next name and where it starts, if its length ends it on whitespace."""
    g._skip_ws()
    at = g.i
    try:
        val = g.get_string()
    except _Desync:
        return None
    if not val or (g.i < g.n and not g.s[g.i].isspace()):
        return None
    return at, val


def _is_word(v: str) -> bool:
    return bool(v) and all(c.isalnum() or c in "_-" for c in v)


def _is_path(v: str) -> bool:
    return any(c in v for c in "/\\.")


def _files_end(g: _Reader, what: str) -> Optional[int]:
    """Where a skin's texture, normal map and sprite end, if they start here."""
    tex = _whole_name(g)
    nrm = _whole_name(g) if tex else None
    if not (tex and nrm and _is_path(tex[1]) and _is_path(nrm[1])):
        return None
    try:
        g.get_attach_sprite() if what == "attachment" else g.get_string()
    except _Desync:
        return None
    return g.i


def _whole_group(text: str, start: int, what: str) -> Optional[Tuple[int, int, str]]:
    """``(faction end, group end, faction)`` if a sound texture group starts here."""
    g = _Reader(text)
    g.i = start
    fac = _whole_name(g)
    if not fac or not _is_word(fac[1]):
        return None
    fac_end = g.i
    end = _files_end(g, what)
    return (fac_end, end, fac[1]) if end is not None else None


def _list_name(what: str) -> str:
    return (_i18n.msg("eng.modeldb.list_attachment", "attachment texture list") if what == "attachment"
            else _i18n.msg("eng.modeldb.list_main", "main texture list"))


def _skin_without_files(r: _Reader, g_at: int, clean: List[Tuple[str, int, int]],
                        what: str, e: _Desync) -> bool:
    """Name the commonest hand-edit in a texture list exactly, and how to mend it.

    A faction's skin is four lines, and deleting a skin by hand tends to take
    the three file lines and leave the faction behind - Wars_of_Arda's
    ``datower_guards5`` names ``aztecs`` in its attachment list and goes straight
    on to ``denmark``. The reader then takes ``denmark`` as aztecs' texture, and
    the read dies a line later on a sprite length that is not one, blaming a
    stray digit that is not there.

    Seen from the faction it is plain: a faction name followed by another name
    that is not a path. Two hand edits leave that, and they mend differently.
    In Wars_of_Arda's case nothing was lost: below the ``denmark`` skin sits a
    second texture and normal map with no faction in front of them, so the
    ``denmark`` line has only slipped up one skin, and moving it back down
    gives every faction its own files again. Otherwise the files really are
    gone, and if the next name opens a whole, sound skin, or there
    is a skin before this one to copy, ``e`` is rewritten to point at the bare
    faction and carries the fix - the neighbour's files, given to it. Copied
    rather than the faction deleted, because the other list in the entry
    usually still names that faction, and a borrowed look is something to check
    in game where a faction gone from one list is a change nobody asked for.
    """
    g = _Reader(r.s)
    g.i = g_at
    fac = _whole_name(g)
    if not fac or not _is_word(fac[1]):
        return False
    fac_end = g.i
    nxt = _whole_name(g)
    if not nxt or _is_path(nxt[1]):
        return False
    donor = _whole_group(r.s, nxt[0], what)
    line = _line_col(r.s, g_at)[0]
    e.at, e.exact, e.note, e.cause = g_at, True, None, None
    if donor:
        # the files after that skin: a second set with no faction in front of
        # them means nothing was lost - the next faction's line has slipped up
        # above this one's files, and moving it back down mends the list
        g = _Reader(r.s)
        g.i = donor[1]
        stray_end = _files_end(g, what)
        if stray_end is not None:
            n_end = donor[0]
            e.what = lambda: _i18n.msg("eng.modeldb.lines_slipped", "the faction lines in this {list} have slipped: {fac} is followed straight by {next}, and below that a second texture and normal map stand with no faction in front of them. Move the {next} line down one skin, past the first texture and normal map, and the list reads", list=_list_name(what), fac=repr(fac[1]), next=repr(nxt[1]))
            e.fix = (fac_end, donor[1], r.s[n_end:donor[1]] + r.s[fac_end:n_end],
                     _i18n.msg("eng.modeldb.lines_slipped_fix", "line {line}: in the {list} of {name} the {next} line had slipped above the files of {fac}; moved it back down", line=line, list=_list_name(what), name=repr(r.entry), next=repr(nxt[1]), fac=repr(fac[1])))
            return True
    follows = (_i18n.msg("eng.modeldb.follows_skin", "the {next} skin", next=repr(nxt[1])) if donor
               else _i18n.msg("eng.modeldb.follows_end", "whatever comes after the list"))
    if donor is None:
        if not clean:
            return False
        d_fac, d_fac_end, d_end = clean[-1]
        donor = (d_fac_end, d_end, d_fac)
    d_fac_end, d_end, d_fac = donor
    e.what = lambda: _i18n.msg("eng.modeldb.skin_no_files", "the {list} names the faction {fac} and gives it no texture or normal map - straight after it comes {follows}. A skin's three file lines deleted by hand, with its faction line left behind, reads exactly like this. Give {fac} its texture and normal map back, or delete its line and lower the count above the list by one", list=_list_name(what), fac=repr(fac[1]), follows=follows)
    e.fix = (fac_end, fac_end, r.s[d_fac_end:d_end],
             _i18n.msg("eng.modeldb.skin_no_files_fix", "line {line}: in the {list} of {name}, {fac} had no texture or normal map, so it was given the ones {donor} has", line=line, list=_list_name(what), name=repr(r.entry), fac=repr(fac[1]), donor=repr(d_fac)))
    return True


def _read_entry(r: _Reader, pad: bool = False) -> ModelEntry:
    """Read one entry. ``pad`` reproduces a vanilla M2TW quirk: when a
    modeldb has no leading ``blank`` sentinel entry, the game pads the very
    first real entry with 8 extra reserved int-pairs threaded through the
    body (confirmed against the reference C# ModdingTool's ``FirstEntryPad``
    calls). Every other entry, and every entry in a file that does have a
    ``blank`` sentinel, is unpadded.
    """
    def firstpad() -> None:
        if pad:
            r.get_int()
            r.get_int()

    r.entry = ""                 # whose entry this is, once we know
    name = r.get_string().lower()
    r.entry = name
    scale = r.get_float()
    firstpad()
    lod_count = r.get_int()
    firstpad()
    lods = [(r.get_string(), r.get_int()) for _ in range(lod_count)]
    firstpad()

    def read_textures(pad_after_count: bool, what: str) -> List[Texture]:
        r._skip_ws()
        cnt_at = r.i
        cnt = r.get_int()
        cnt_end = r.i
        if pad_after_count:
            firstpad()
        out = []
        clean: List[Tuple[str, int, int]] = []      # (faction, faction end, end) per group
        for k in range(cnt):
            r._skip_ws()
            g_at = r.i
            try:
                fac = r.get_string().lower()
                fac_end = r.i
                tex, nrm = r.get_string(), r.get_string()
                # the sprite: always a name on a main texture, and on an
                # attachment usually - not always - the 0 that means there is
                # none (see get_attach_sprite)
                spr = (r.get_attach_sprite() if what == "attachment"
                       else r.get_string())
            except _Desync as e:
                if e.fix is None and _skin_without_files(r, g_at, clean, what, e):
                    raise
                # A list that says 2 and holds 1 - what deleting a faction's
                # skin without touching the number above it leaves behind - puts
                # the reader into the NEXT field entirely, and everything it
                # says after that is about the wrong place. Say which count.
                line, col = _line_col(r.s, cnt_at)
                e.cause, e.held = (cnt_at, cnt_end), k
                e.note = lambda: _i18n.msg("eng.modeldb.list_count", "This entry's {list} says it holds {count} (line {line}, column {col}) and only {read} read cleanly, so that count is the first number to check: a texture removed without lowering it reads exactly like this.", list=_list_name(what), count=cnt, line=line, col=col, read=k)
                raise
            out.append(Texture(fac, tex, nrm, spr))
            clean.append((fac, fac_end, r.i))
        return out

    main_tex = read_textures(pad_after_count=True, what="main")
    attach_tex = read_textures(pad_after_count=False,   # no padding around this count
                               what="attachment")
    firstpad()

    mount_n = r.get_int()
    firstpad()
    anims: List[Animation] = []
    for _ in range(mount_n):
        mt = r.get_string().lower()
        pri = r.get_string()
        sec = r.get_string()
        priw = [r.get_string() for _ in range(r.get_int())]
        secw = [r.get_string() for _ in range(r.get_int())]
        anims.append(Animation(mt, pri, sec, priw, secw))
    firstpad()

    torch_idx = r.get_int()
    torch = [r.get_float() for _ in range(6)]
    firstpad()
    return ModelEntry(name, scale, lods, main_tex, attach_tex, anims,
                      torch_idx, torch, first_entry_pad=pad)


#: The mark Notepad writes into anything it saves as UTF-8 (:data:`kb.BOMS`).
#: A modeldb's very first token is a NUMBER - the length of the magic string -
#: so the mark lands glued to it and the file used to die on int(). Skipped for
#: parsing and left in `header_raw`, so a file that arrived with one is written
#: back with one: this reads the file, it does not quietly repair it.
_BOM = kb.BOMS[0]


def _suspect(text: str, r: "_Reader") -> Optional[Tuple[str, Tuple[int, int]]]:
    """The wrong number, if the trail shows one: the sentence, and where it stands.

    A length that does not match its name leaves a mark right where it is: the
    slice it took ends in the middle of the next token instead of on a space, or
    it swallowed a line break. Both are things a reader can only see by looking
    back, and both name the ONE number worth editing - which is the difference
    between "your modeldb is broken somewhere" and a line to open.

    A name that ran off its own line gets one thing more: how long the rest of
    that line is. Paths in this file contain spaces (``Final European
    Light_hre_diff``), so that measurement is where the name PROBABLY ends rather
    than where it certainly does - but it is the number to try first, and for
    BOTET's ``Elephant_normal2`` it is exactly the 61 that a 64 was written for.
    """
    for at, length, val, end in r.trail:
        line, col = _line_col(text, at)
        span = (at, at + len(re.match(r"\S+", text[at:at + 20]).group()))
        if "\n" in val:
            start = end - length
            rest = text[start:text.index("\n", start)].rstrip()
            return _i18n.msg("eng.modeldb.name_runs_off", "The name at line {line} column {col} says it is {length} characters long and so runs off the end of its own line - that number is the likely culprit, and the rest of that line measures {rest}.", line=line, col=col, length=length, rest=len(rest)), span
        if end < r.n and not text[end].isspace():
            return _i18n.msg("eng.modeldb.name_mid_word", "The name at line {line} column {col} says it is {length} characters long and reads {val}, which stops in the middle of the word after it - that number is the likely culprit.", line=line, col=col, length=length, val=repr(val)), span
    return None


def _count_did_it(text: str, start: int, e: "_Desync") -> bool:
    """Does the entry at ``start`` read once its list's count is the number of
    textures that did read? Then the count is the mistake, whatever else looks odd."""
    a, b = e.cause
    try:
        _read_entry(_Reader(text[start:a] + str(e.held) + text[b:b + 200_000]))
    except ValueError:
        return False
    return True


def _desync_message(text: str, r: "_Reader", e: "_Desync", n: int, start: int = 0) -> str:
    """The failure as a sentence - which entry, which line, which number to doubt.

    Two things can name that number, and they are not equally sure of themselves.
    :func:`_suspect` reports a length the reader WATCHED overrun its own name;
    ``e.note`` reports a texture count that disagrees with how far the list got,
    which is inferred from where the read landed - and a wrong length lands it in
    exactly the same place. So the sighting outranks the inference: BOTET's
    ``mount_elephant_rocket`` has an honest count of 2 above a normal-map length
    written 64 for a 61-character name, and led with the count it sent the reader
    off to delete a texture group that was never the problem. Only a count that is
    shown to be wrong (:func:`_count_did_it`) goes before it: one too high makes the
    reader take the next list's count for a length, which then looks like a sighting.
    """
    line, col = _line_col(text, e.at)
    who = f" ({r.entry!r})" if r.entry else ""
    at = {"n": n + 1, "who": who, "line": line, "col": col, "what": e.what(), "here": _snippet(text, e.at)}
    if e.exact:
        return _i18n.msg("eng.modeldb.stopped_at", "Reading model entry #{n}{who} it stopped at line {line}, column {col}: {what}. Here: {here}", **at)
    seen = _suspect(text, r)
    if seen and not (e.note and _count_did_it(text, start, e)):
        hint, e.cause = seen
    else:
        hint = e.note() if e.note else ""
    if hint:
        return _i18n.msg("eng.modeldb.stopped_hint", "Reading model entry #{n}{who} it stopped making sense at line {line}, column {col}: {what}. Every name in this file is stored as '<length> <name>', so one length that does not match the name after it shifts every field that follows by one and the read dies further down, on a word that is fine where it is. {hint} Here: {here}", hint=hint, **at)
    return _i18n.msg("eng.modeldb.stopped", "Reading model entry #{n}{who} it stopped making sense at line {line}, column {col}: {what}. Every name in this file is stored as '<length> <name>', so one length that does not match the name after it shifts every field that follows by one and the read dies further down, on a word that is fine where it is. Here: {here}", **at)


def _count_too_high(text: str, span: Tuple[int, int], count: int, held: int) -> ValueError:
    """The file ends cleanly after ``held`` entries and its first line promises more.

    ago_beta: a model deleted by hand with the count left as it was. The read
    then dies at the very end of the file, on nothing, and the usual sentence
    sends the reader looking for a wrong name length that is not there.
    """
    line, col = _line_col(text, span[0])
    err = ValueError(
        _i18n.msg("eng.modeldb.count_too_high", "The count of models at line {line}, column {col} says {count}, and the file ends after {held}. A model deleted by hand without lowering that number reads exactly like this: write {held} there and the file reads. If no model was deleted on purpose, the end of the file is missing, so put a backup back instead", line=line, col=col, count=count, held=held))
    err.at = len(text)
    err.auto = True                 # mend_count makes this one without asking
    err.cause = span
    err.fix = (span[0], span[1], str(held),
               _i18n.msg("eng.modeldb.count_too_high_note", "line {line}, column {col}: the count of models said {count} and the file holds {held}, so it now says {held}", line=line, col=col, count=count, held=held))
    return err


def parse_text(text: str) -> ModelDb:
    r = _Reader(text)
    for mark in kb.BOMS:
        if text.startswith(mark):
            r.i = len(mark)
            break
    try:
        magic = r.get_string()
    except ValueError:
        raise ValueError(
            _i18n.msg("eng.modeldb.this_does_not_start_like_a", "this does not start like a battle_models.modeldb: its first token should be the length of 'serialization::archive', and it is {split}. A file re-saved by a text editor in the wrong encoding usually looks like this.", split=repr(r.s[r.i:r.i + 24].split(chr(10))[0]))) from None
    if magic != ARCHIVE_MAGIC:
        raise ValueError(_i18n.msg("eng.modeldb.not_a_modeldb_archive_magic", "not a modeldb archive (magic={magic})", magic=repr(magic)))
    header_ints, header_spans = [], []
    for _ in range(8):
        r._skip_ws()
        at = r.i
        header_ints.append(r.get_int())
        header_spans.append((at, r.i))
    count = header_ints[5]

    # The body starts at the first token AFTER the header ints. Locating it by
    # the first newline instead would assume the header is exactly one line -
    # true for most mods, but some wrap it (`...0 0 \n595 \n0 0 \n5 blank`),
    # and reading from mid-header makes the next int look like a string length
    # and swallows the first entry.
    r._skip_ws()
    body_start = r.i
    prev_end = body_start

    blank_raw = ""
    entries: List[ModelEntry] = []
    for n in range(count):
        pad = False
        try:
            if n == 0:
                name = r.get_string().lower()
                if name == "blank":
                    r.skip_blank_fields(39)
                    blank_raw = text[prev_end:r.i]
                    prev_end = r.i
                    continue
                # No blank entry: rewind and treat as a normal first entry.
                # Vanilla M2TW pads this specific entry with extra reserved
                # ints (see _read_entry's ``pad`` docstring).
                r.i = prev_end
                pad = True
            entry = _read_entry(r, pad=pad)
        except _Desync as e:
            if entries and not text[prev_end:].strip():
                raise _count_too_high(text, header_spans[5], count, n) from None
            # Re-raised as a plain ValueError carrying the whole story: the
            # caller (:meth:`unittransfer.mod.Mod.modeldb`) puts the file's name
            # in front of it and the UI shows the sentence, which is the only
            # form of this failure anyone can act on.
            err = ValueError(_desync_message(text, r, e, n, prev_end))
            err.at, err.fix = e.at, e.fix      # for repair_text
            err.cause, err.entry_at = e.cause, prev_end     # for modelspot
            raise err from None
        entry.raw = text[prev_end:r.i]
        entries.append(entry)
        prev_end = r.i

    trailing = text[prev_end:]
    header_raw = text[:body_start]
    return ModelDb(header_ints, blank_raw, entries, body_start, trailing, header_raw)


_ENTRY_START = re.compile(r"(?<=\s)(\d{1,3}) (\S+)(?=\s)")


def parse_view(text: str) -> ModelDbView:
    """Every entry that reads, of a file :func:`parse_text` refuses.

    An editor has to stop at the first entry it cannot follow, or its save would
    write at the wrong place. Somebody only looking loses 1,800 good models to
    one bad one. After a bad entry the read goes on at the next place where two
    entries in a row read cleanly (from M2EX Total Mod's unit viewer, MIT)."""
    r = _Reader(text)
    r.i = next((len(m) for m in kb.BOMS if text.startswith(m)), 0)
    if r.get_string() != ARCHIVE_MAGIC:
        raise ValueError(_i18n.msg("eng.modeldb.not_a_modeldb_archive_magic", "not a modeldb archive (magic={magic})", magic=repr(text[:24])))
    count = [r.get_int() for _ in range(8)][5]

    def entry_at(at: int, pad: bool = False) -> Optional[ModelEntry]:
        r.i = at
        try:
            entry = _read_entry(r, pad=pad)
        except ValueError:
            return None
        entry.raw = text[at:r.i]
        return entry

    r._skip_ws()
    entries: List[ModelEntry] = []
    skipped: List[str] = []
    n, at = 0, r.i
    if r.get_string().lower() == "blank":
        r.skip_blank_fields(39)
        n, at = 1, r.i
    first = n == 0
    while at < len(text) and text[at:at + 400].strip() and n < count:
        entry = entry_at(at, pad=first)
        first = False
        n += 1
        if entry is not None:
            entries.append(entry)
            at = r.i
            continue
        r.i = at
        try:
            skipped.append(r.get_string().lower() or f"#{n}")
        except ValueError:
            skipped.append(f"#{n}")
        for m in _ENTRY_START.finditer(text, at + 1):
            if (int(m.group(1)) == len(m.group(2)) and entry_at(m.start())
                    and (not text[r.i:].strip() or entry_at(r.i))):
                at = m.start()
                break
        else:
            break
    return ModelDbView(entries, skipped)


def parse_file(path: str | Path) -> ModelDb:
    return parse_text(Path(path).read_text(encoding=ENCODING))


def entry_text(e: ModelEntry) -> str:
    """An entry written out from its fields, as :func:`_read_entry` reads one."""
    def s(v: str) -> str:
        return f"{len(v)} {v}" if v else "0"

    def skins(rows: List[Texture]) -> str:
        return f"{len(rows)}\n" + "".join(f"{s(t.faction)}\n{s(t.texture)}\n{s(t.normal)}\n{s(t.sprite)}\n" for t in rows)

    def named(rows: List[str]) -> str:
        return f"{len(rows)}\n" + "".join(s(w) + "\n" for w in rows)
    return (f"{s(e.name)}\n{e.scale:g} {len(e.lods)}\n" + "".join(f"{s(m)} {d}\n" for m, d in e.lods)
            + skins(e.main_textures) + skins(e.attach_textures) + f"{len(e.animations)}\n"
            + "".join(f"{s(a.mount_type)}\n{s(a.primary_skeleton)}\n{s(a.secondary_skeleton)}\n"
                      + named(a.pri_weapons) + named(a.sec_weapons) for a in e.animations)
            + f"{e.torch_index} " + " ".join(f"{t:g}" for t in e.torch) + "\n")


def parse_entry(text: str) -> ModelEntry:
    """One entry on its own, with no archive header before it.

    The shape a Blender export writes beside its mesh as ``<name>_bmdb.txt``:
    the entry as it would sit in a modeldb, ready to paste into one.
    """
    r = _Reader(text)
    for mark in kb.BOMS:
        if text.startswith(mark):
            r.i = len(mark)
            break
    try:
        entry = _read_entry(r)
    except _Desync as e:
        raise ValueError(_desync_message(text, r, e, 0)) from None
    entry.raw = text[:r.i]
    return entry


#: More mends than any hand-edited file has needed; a file past this is not
#: damaged in a way this knows, whatever the next error says.
REPAIR_MAX = 200


def repairable(err: BaseException) -> bool:
    """True when the error :func:`parse_text` raised carries a mend."""
    return getattr(err, "fix", None) is not None


def repair_text(text: str) -> Tuple[str, List[str]]:
    """Mend the hand-edit damage the reader can name for certain, until it reads.

    Each read that fails on a shape the reader recognises - a stray digit glued
    to an attachment's ``0``, a skin left with its faction and none of its files,
    a count of models higher than the file holds - comes back with the one edit that mends it, and that edit is made and the
    file read again, so a file broken in six places is mended in one go. Only a
    mend that moves the read past the place it failed is kept; anything else is
    reported as the error it was, untouched, with the file left exactly as
    given. Returns the mended text and one line per edit, for the person to
    check: a borrowed skin is a guess at the look the modder meant.
    """
    notes: List[str] = []
    try:
        parse_text(text)
        return text, notes
    except ValueError as e:
        err = e
    for _ in range(REPAIR_MAX):
        if not repairable(err):
            raise err
        start, end, new, note = err.fix
        mended = text[:start] + new + text[end:]
        notes.append(note)
        try:
            parse_text(mended)
            return mended, notes
        except ValueError as nxt:
            if getattr(nxt, "at", -1) < start + len(new):
                raise err from None
            text, err = mended, nxt
    raise ValueError(_i18n.msg("eng.modeldb.repair_gave_up", "battle_models.modeldb still does not read after {n} repairs, so none of them were saved.", n=REPAIR_MAX))


def apply_repair(mod) -> dict:
    """Mend ``mod``'s battle_models.modeldb on disk, as one job the Undo list holds.

    The file is kept in the job's backup first, exactly like a transfer's, so
    the mend is undone from the same place as everything else this tool writes.
    Nothing is written unless the whole file reads afterwards.
    """
    import shutil
    import time
    from . import config
    from .logutil import file_op, log

    path = Path(mod.modeldb_path)
    raw = path.read_bytes()
    fixed, notes = repair_text(raw.decode(ENCODING))
    if not notes:
        return {"id": "", "notes": [], "summary": ""}
    data = Path(mod.data)
    rel = path.relative_to(data).as_posix()
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    keep = backup_root / "data" / rel
    keep.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, keep)
    path.write_bytes(fixed.encode(ENCODING))
    file_op("WRITE", path, f"repaired: {len(notes)} edit(s)")
    summary = _i18n.msgN("eng.modeldb.repaired_summary", len(notes),
                         "battle_models.modeldb of {mod}: {count} repair",
                         "battle_models.modeldb of {mod}: {count} repairs", mod=mod.name)
    config.append_log({
        "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "models", "action": "modeldb repair",
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": "", "resolved_type": "", "options": {},
        "applied": True, "undone": False, "note": "", "summary": summary,
        "warnings": list(notes), "manifest": {"backed_up": [rel], "created": []},
        "backup_root": str(backup_root),
    })
    log.info("REPAIR %s, id=%s: %s", summary, tid, "; ".join(notes))
    return {"id": tid, "notes": notes, "summary": summary}


#: mends made without being asked, until the page has shown them (the heartbeat's reply)
MENDED: List[dict] = []
_MEND_LOCK = threading.Lock()


def mend_count(mod, err: Optional[BaseException]) -> bool:
    """Put a wrong count of models right without asking; True when the file reads now.

    Only the count: the other mends guess at what the modder meant, so they stay
    an offer. Not after the same mend of this mod was undone in the Log, or the
    next screen would make it again; the offer is what is left then."""
    if not getattr(err, "auto", False):
        return False
    from . import config
    from .logutil import log
    note = str(err.fix[3])
    with _MEND_LOCK:                # two requests can read a mod at once
        if any(r.get("action") == "modeldb repair" and r.get("undone")
               and r.get("dest_root") == str(mod.root) and r.get("warnings") == [note]
               for r in config.load_log()):
            return False
        try:
            res = apply_repair(mod)
        except (OSError, ValueError) as e:
            log.warning("REPAIR %s: the count could not be put right: %s", mod.name, e)
            return False
        if res["id"]:
            MENDED.append(res)
    return True


import re as _re

_NAME_PREFIX_RE = _re.compile(r"(\d+)\s+")


class _SpanReader(_Reader):
    """Reader that also reports the byte span of each length-prefixed string."""

    def get_string_span(self) -> Tuple[int, int, str]:
        """Return (start, end, value) covering the whole ``<len> <chars>`` token."""
        self._skip_ws()
        start = self.i
        length = int(self.token())
        if length <= 0 or self._blank_name(length):
            return (start, self.i, "")
        self._skip_ws()
        val = self.s[self.i:self.i + length]
        self.i += length
        return (start, self.i, val)


def entry_path_spans(raw: str, pad: bool = False) -> List[Tuple[int, int, str, str]]:
    """Locate every mesh/texture *file path* string inside one entry's raw text.

    Returns (start, end, value, kind) tuples where kind is
    ``mesh`` | ``texture`` | ``normal`` | ``sprite``. Faction names, skeletons and
    weapon names are deliberately excluded - they are not file paths.

    ``pad`` must be True when ``raw`` came from a :class:`ModelEntry` with
    ``first_entry_pad`` set (see ``_read_entry``) - otherwise this walk
    desyncs on the extra reserved ints and misidentifies path spans.
    """
    r = _SpanReader(raw)
    out: List[Tuple[int, int, str, str]] = []

    def firstpad() -> None:
        if pad:
            r.get_int()
            r.get_int()

    r.get_string()                      # name
    r.get_float()                       # scale
    firstpad()
    lod_n = r.get_int()
    firstpad()
    for _ in range(lod_n):              # LODs
        s, e, v = r.get_string_span()
        out.append((s, e, v, "mesh"))
        r.get_int()                     # distance
    firstpad()

    def textures(pad_after_count: bool):
        cnt = r.get_int()
        if pad_after_count:
            firstpad()
        for _ in range(cnt):
            r.get_string()              # faction (not a path)
            for kind in ("texture", "normal", "sprite"):
                s, e, v = r.get_string_span()
                out.append((s, e, v, kind))

    textures(pad_after_count=True)      # main textures
    textures(pad_after_count=False)     # attach textures (no padding around this count)
    firstpad()

    anim_n = r.get_int()
    firstpad()
    for _ in range(anim_n):             # animations
        r.get_string(); r.get_string(); r.get_string()   # mount type, pri/sec skeleton
        for _ in range(r.get_int()):
            r.get_string()              # primary weapons
        for _ in range(r.get_int()):
            r.get_string()              # secondary weapons
    firstpad()

    r.get_int()                         # torch index
    for _ in range(6):
        r.get_float()
    return out


def path_key(p: str) -> str:
    """One file however a modeldb spells it: one entry's rows often name the
    same texture with other case, backslashes or a leading ``data/``, and the
    game finds the one file for all of them."""
    p = (p or "").replace("\\", "/")
    while "//" in p:
        p = p.replace("//", "/")
    p = p.lstrip("/")
    if p.lower().startswith("data/"):
        p = p[5:]
    return p.lower()


def rewrite_entry_paths(raw: str, path_map: Dict[str, str], pad: bool = False) -> str:
    """Return ``raw`` with mesh/texture paths remapped via ``path_map``.

    Only the path strings are touched, and each replacement re-emits its own
    ``<len> <chars>`` prefix so the length numbering stays correct. Every other
    byte (floats, counts, whitespace) is preserved verbatim, which keeps entries
    that we did not reroute byte-identical. ``pad`` - see ``entry_path_spans``.
    """
    if not path_map:
        return raw
    # a row that spells a mapped file another way is moved with it: left
    # behind, it named a file the destination may hold for another unit
    # (the first row right, the rows below a glitched texture)
    by_key = {path_key(k): v for k, v in path_map.items()}
    spans = entry_path_spans(raw, pad=pad)
    out: List[str] = []
    pos = 0
    for start, end, val, _kind in spans:
        new = path_map.get(val) or by_key.get(path_key(val))
        if not new or new == val:
            continue
        out.append(raw[pos:start])
        out.append(f"{len(new)} {new}")
        pos = end
    out.append(raw[pos:])
    return "".join(out)


def rewrite_paths_indexed(raw: str, index_map: Dict[int, str],
                          pad: bool = False) -> str:
    """Return ``raw`` with the path at each *span index* replaced.

    Indices are positions in :func:`entry_path_spans`' output. Unlike
    :func:`rewrite_entry_paths` (which maps by value) this addresses one slot at
    a time, so two LODs that happen to share a mesh file can be pointed at
    different files. Each replacement re-emits its own ``<len> <chars>`` prefix;
    every other byte is preserved. ``pad`` - see :func:`entry_path_spans`.
    """
    index_map = {int(k): v for k, v in (index_map or {}).items() if v is not None}
    if not index_map:
        return raw
    spans = entry_path_spans(raw, pad=pad)
    out: List[str] = []
    pos = 0
    for i, (start, end, val, _kind) in enumerate(spans):
        new = index_map.get(i)
        if new is None or new == val:
            continue
        out.append(raw[pos:start])
        out.append(f"{len(new)} {new}")
        pos = end
    out.append(raw[pos:])
    return "".join(out)


def animation_spans(raw: str, pad: bool = False) -> List[Dict[str, Tuple[int, int, str]]]:
    """Per animation record, the spans of its three name strings.

    ``[{"mount_type": (s, e, value), "primary": …, "secondary": …,
    "weapons": [(s, e, value), …]}, …]`` in file order. ``weapons`` is the
    primary list then the secondary one: they are the model's own weapons,
    which :func:`rewrite_animations` never touches and only
    :func:`rename_skeletons` (a skeleton renamed as it is ported, Phase 83)
    rewrites.
    ``pad`` - see :func:`entry_path_spans`.
    """
    r = _SpanReader(raw)

    def firstpad() -> None:
        if pad:
            r.get_int()
            r.get_int()

    r.get_string()                      # name
    r.get_float()                       # scale
    firstpad()
    lod_n = r.get_int()
    firstpad()
    for _ in range(lod_n):
        r.get_string()
        r.get_int()
    firstpad()

    def textures(pad_after_count: bool):
        cnt = r.get_int()
        if pad_after_count:
            firstpad()
        for _ in range(cnt):
            for _ in range(4):          # faction, texture, normal, sprite
                r.get_string()

    textures(pad_after_count=True)
    textures(pad_after_count=False)
    firstpad()

    out: List[Dict[str, Tuple[int, int, str]]] = []
    anim_n = r.get_int()
    firstpad()
    for _ in range(anim_n):
        rec = {"mount_type": r.get_string_span(),
               "primary": r.get_string_span(),
               "secondary": r.get_string_span()}
        weapons = [r.get_string_span() for _ in range(r.get_int())]     # primary weapons
        weapons += [r.get_string_span() for _ in range(r.get_int())]    # secondary weapons
        rec["weapons"] = weapons
        out.append(rec)
    return out


def rewrite_animations(raw: str, anims: List["Animation"],
                       pad: bool = False) -> str:
    """Return ``raw`` with each animation record's mount type and two skeleton
    names replaced by ``anims``', matched up by position.

    Only those three strings move; the record count, the weapon lists and every
    other byte stay exactly as they were, so an entry keeps its own weapons while
    borrowing another entry's animation set. When ``raw`` has more records than
    ``anims``, the last of ``anims`` is reused for the rest - a mount with two
    records and a donor with one still ends up driven entirely by the donor.
    A mount type that only differs in case is left alone (a parsed
    ``mount_type`` is lower-cased, so writing one back would otherwise never be
    a no-op). A skeleton name is compared exactly: the game looks it up by its
    exact name, so a case-only change is a real one.
    ``pad`` - see :func:`entry_path_spans`.
    """
    if not anims:
        return raw
    spans = animation_spans(raw, pad=pad)
    edits: List[Tuple[int, int, str]] = []
    for i, rec in enumerate(spans):
        a = anims[i] if i < len(anims) else anims[-1]
        for key, value in (("mount_type", a.mount_type),
                           ("primary", a.primary_skeleton),
                           ("secondary", a.secondary_skeleton)):
            start, end, old = rec[key]
            if (old or "") == (value or "") or                     (key == "mount_type" and (old or "").lower() == (value or "").lower()):
                continue
            # an empty string is the bare "0" token - no trailing space, or the
            # next read would start one byte later than the writer meant
            edits.append((start, end, f"{len(value)} {value}" if value else "0"))
    if not edits:
        return raw
    out = raw
    for start, end, text in sorted(edits, key=lambda e: e[0], reverse=True):
        out = out[:start] + text + out[end:]
    return out


def rename_skeletons(raw: str, renames: Dict[str, str], pad: bool = False) -> str:
    """``raw`` with every skeleton name in its animation records, body and
    weapon alike, that ``renames`` maps (case-blind) written as the new name.
    Everything else stays byte for byte. Phase 83: a skeleton ported into a
    mod whose pack already has that name is added under another one, and the
    entry has to ask for it by that name."""
    m = {k.lower(): v for k, v in renames.items() if k and v}
    if not m:
        return raw
    edits: List[Tuple[int, int, str]] = []
    for rec in animation_spans(raw, pad=pad):
        for start, end, old in [rec["primary"], rec["secondary"], *rec["weapons"]]:
            new = m.get((old or "").lower())
            if old and new and new != old:
                edits.append((start, end, f"{len(new)} {new}"))
    out = raw
    for start, end, text in sorted(edits, key=lambda e: e[0], reverse=True):
        out = out[:start] + text + out[end:]
    return out


def renamed_animations(anims: List["Animation"], renames: Dict[str, str]) -> List["Animation"]:
    """The parsed counterpart of :func:`rename_skeletons`."""
    m = {k.lower(): v for k, v in renames.items() if k and v}
    r = lambda n: m.get((n or "").lower(), n)
    return [Animation(a.mount_type, r(a.primary_skeleton), r(a.secondary_skeleton),
                      [r(w) for w in a.pri_weapons], [r(w) for w in a.sec_weapons]) for a in anims]


def merged_animations(entry_anims: List["Animation"],
                      donor_anims: List["Animation"]) -> List["Animation"]:
    """The parsed counterpart of :func:`rewrite_animations`: the entry's records
    with the donor's mount type and skeletons, keeping each record's weapons."""
    if not donor_anims:
        return list(entry_anims)
    out: List[Animation] = []
    for i, a in enumerate(entry_anims):
        d = donor_anims[i] if i < len(donor_anims) else donor_anims[-1]
        out.append(Animation(d.mount_type, d.primary_skeleton, d.secondary_skeleton,
                             list(a.pri_weapons), list(a.sec_weapons)))
    return out


def path_slots_raw(raw: str, pad: bool = False) -> List[dict]:
    """:func:`path_slots` straight off an entry's raw text.

    The editor rewrites an entry in stages (faction records added/removed, then
    per-faction texture paths set), and every stage shifts the span indices - so
    each stage has to re-derive the slots from the text it is about to edit
    rather than from the originally parsed :class:`ModelEntry`.
    """
    spans = entry_path_spans(raw, pad=pad)
    groups = _texture_group_spans(raw, pad=pad)
    records = [("main" if gi == 0 else "attach", rec["fac"])
               for gi, g in enumerate(groups) for rec in g["records"]]
    slots: List[dict] = []
    lod_i = rec_i = 0
    for i, (_s, _e, value, kind) in enumerate(spans):
        if kind == "mesh":
            slots.append({"i": i, "kind": "mesh", "value": value, "group": "lod",
                          "faction": "", "label": f"LOD {lod_i} mesh"})
            lod_i += 1
            continue
        group, faction = records[rec_i] if rec_i < len(records) else ("main", "")
        pretty = {"texture": "texture", "normal": "normal map", "sprite": "sprite"}[kind]
        slots.append({"i": i, "kind": kind, "value": value, "group": group,
                      "faction": faction,
                      "label": f"{faction} {pretty}"
                               + (" (attachment)" if group == "attach" else "")})
        if kind == "sprite":            # texture/normal/sprite = one faction record
            rec_i += 1
    return slots


def path_slots(entry: "ModelEntry") -> List[dict]:
    """Describe every editable path slot of an entry, in span-index order.

    Returns ``{"i", "kind", "value", "group", "faction", "label"}`` per slot -
    the shape the editor UI renders. The span order is fixed by the format:
    LOD meshes, then main-texture records (faction: texture/normal/sprite),
    then attachment-texture records.
    """
    slots = path_slots_raw(entry.raw, pad=entry.first_entry_pad)
    for lod_i, (_mesh, dist) in enumerate(entry.lods):     # label with the LOD distance
        if lod_i < len(slots) and slots[lod_i]["kind"] == "mesh":
            slots[lod_i]["label"] = f"LOD {lod_i} mesh (dist {dist})"
    return slots


def _texture_group_spans(raw: str, pad: bool = False) -> List[dict]:
    """Span info for an entry's two texture groups (main, then attach).

    Each group reports its count token span, every record's span, and where the
    group ends, so records can be appended and the count fixed in place.
    ``pad`` - see ``entry_path_spans``.
    """
    r = _SpanReader(raw)

    def firstpad() -> None:
        if pad:
            r.get_int()
            r.get_int()

    r.get_string()                       # name
    r.get_float()                        # scale
    firstpad()
    lod_n = r.get_int()
    firstpad()
    for _ in range(lod_n):               # LODs
        r.get_string_span()
        r.get_int()
    firstpad()

    groups: List[dict] = []
    for is_main in (True, False):        # main textures, then attach textures
        r._skip_ws()
        cnt_start = r.i
        count = int(r.token())
        cnt_end = r.i
        if is_main:
            firstpad()                   # no padding around the attach count
        records_start = r.i             # after any padding -- where a new record inserts
        records = []
        for _ in range(count):
            f_start, f_end, fac = r.get_string_span()
            r.get_string_span()          # texture
            r.get_string_span()          # normal
            _, s_end, _ = r.get_string_span()   # sprite
            records.append({"fac": fac, "start": f_start, "fac_end": f_end, "end": s_end})
        groups.append({"cnt_start": cnt_start, "cnt_end": cnt_end, "count": count,
                       "records": records, "records_start": records_start,
                       "group_end": records[-1]["end"] if records else records_start})
    return groups


def add_texture_factions(raw: str, factions, prefer: Optional[str] = None,
                          pad: bool = False) -> str:
    """Ensure the entry has a texture record for every faction in ``factions``.

    A faction with no record has no skin, so the game fails to show the unit.
    Missing factions are given a clone of an existing record (same texture /
    normal / sprite paths), and each group's count token is bumped to match -
    this is what makes a transfer valid after a base unit changes ownership.
    ``pad`` - see ``entry_path_spans``.
    """
    wanted = [f for f in dict.fromkeys(factions) if f]
    if not wanted:
        return raw
    groups = _texture_group_spans(raw, pad=pad)
    edits: List[Tuple[int, int, str]] = []          # (start, end, replacement)
    for g in groups:
        if not g["records"]:
            continue                                # nothing to clone from
        have = {rec["fac"] for rec in g["records"]}
        missing = [f for f in wanted if f not in have]
        if not missing:
            continue
        donor = None
        if prefer:
            donor = next((rec for rec in g["records"] if rec["fac"] == prefer), None)
        if donor is None:                           # 'slave' is the generic rebel skin
            donor = next((rec for rec in g["records"] if rec["fac"] != "slave"),
                         g["records"][0])
        # everything after the donor's faction string (its texture/normal/sprite,
        # with the file's own whitespace) is reused verbatim
        tail = raw[donor["fac_end"]:donor["end"]]
        added = "".join(f"\n{len(f)} {f}{tail}" for f in missing)
        edits.append((g["group_end"], g["group_end"], added))
        edits.append((g["cnt_start"], g["cnt_end"], str(g["count"] + len(missing))))
    if not edits:
        return raw
    # apply back-to-front so earlier offsets stay valid
    out = raw
    for start, end, text in sorted(edits, key=lambda e: e[0], reverse=True):
        out = out[:start] + text + out[end:]
    return out


def add_texture_record(raw: str, faction: str, main: Texture,
                       attach: Optional[Texture] = None, pad: bool = False) -> str:
    """``faction`` given a skin record of its own, its files those of ``main``
    (and of ``attach`` in a filled attachment group). A group that already has
    the faction is left alone. ``pad`` - see :func:`entry_path_spans`."""
    out = raw
    for g, t in reversed(list(zip(_texture_group_spans(raw, pad=pad), (main, attach)))):
        if t is None or not g["records"] or faction in {r["fac"].lower() for r in g["records"]}:
            continue
        rec = "".join(f"\n{len(v)} {v}" if v else "\n0" for v in (faction, t.texture, t.normal, t.sprite))
        out = out[:g["group_end"]] + rec + out[g["group_end"]:]
        out = out[:g["cnt_start"]] + str(g["count"] + 1) + out[g["cnt_end"]:]
    return out


def add_attach_records(raw: str, texture: str, normal: str, pad: bool = False) -> str:
    """Give an entry with no attachment records one per main-texture faction.

    A model baked over two sheets needs both, but a clone source can have main
    textures only (every horse in the mods we know). Each record is written the
    way a unit entry's is: faction, texture, normal map and the bare ``0`` that
    says an attachment has no sprite. Checked in game: a horse drawn this way
    shows both sheets. An entry that already has attachment records is left
    alone. ``pad`` - see :func:`entry_path_spans`.
    """
    main, att = _texture_group_spans(raw, pad=pad)
    if att["records"] or not main["records"]:
        return raw
    added = "".join(f"\n{len(r['fac'])} {r['fac']}\n{len(texture)} {texture}\n{len(normal)} {normal} 0"
                    for r in main["records"])
    out = raw[:att["records_start"]] + added + raw[att["records_start"]:]
    return out[:att["cnt_start"]] + str(len(main["records"])) + out[att["cnt_end"]:]


def set_texture_factions(raw: str, factions, prefer: Optional[str] = None,
                         pad: bool = False) -> str:
    """Make each texture group hold *exactly* ``factions``, in that order.

    Unlike :func:`add_texture_factions` (which only ever adds) this is what the
    editor's faction checklist needs: ticking a faction clones an existing record
    for it, unticking one drops that record, and each group's count token is
    rewritten to match. A kept record is spliced back **verbatim**, so its own
    texture/normal/sprite paths survive the reshuffle. Refuses to empty a group -
    a texture group with zero records is not a model the game can draw.
    ``pad`` - see :func:`entry_path_spans`.
    """
    wanted = [f for f in dict.fromkeys((f or "").strip().lower() for f in factions) if f]
    if not wanted:
        return raw
    groups = _texture_group_spans(raw, pad=pad)
    edits: List[Tuple[int, int, str]] = []
    for g in groups:
        recs = g["records"]
        if not recs:
            continue                                # nothing to clone from
        if [r["fac"] for r in recs] == wanted:
            continue                                # already exactly right
        have = {r["fac"]: r for r in recs}
        donor = have.get(prefer or "")
        if donor is None:                           # 'slave' is the generic rebel skin
            donor = next((r for r in recs if r["fac"] != "slave"), recs[0])
        tail = raw[donor["fac_end"]:donor["end"]]
        # reuse whatever separated the count from the first record (usually "\n")
        lead = raw[g["records_start"]:recs[0]["start"]] or "\n"
        parts = [raw[have[f]["start"]:have[f]["end"]] if f in have
                 else f"{len(f)} {f}{tail}" for f in wanted]
        body = "".join((lead if i == 0 else "\n") + p for i, p in enumerate(parts))
        edits.append((g["records_start"], g["group_end"], body))
        edits.append((g["cnt_start"], g["cnt_end"], str(len(wanted))))
    if not edits:
        return raw
    out = raw
    for start, end, text in sorted(edits, key=lambda e: e[0], reverse=True):
        out = out[:start] + text + out[end:]
    return out


def map_texture_factions(raw: str, mapping: Dict[str, str], pad: bool = False) -> str:
    """Each texture record's faction renamed through ``mapping``.

    ``mapping`` is ``{source faction: destination faction}``; a faction mapped
    to ``""`` loses its record, and a faction not in it keeps its name. Where
    two records land on one faction the first is kept. Only the faction string
    of a kept record changes (with its ``<len>`` prefix); its paths and the
    file's whitespace are spliced back verbatim. Refuses to empty a group, as
    :func:`set_texture_factions` does.
    """
    mp = {k.lower(): (v or "").strip().lower() for k, v in (mapping or {}).items()}
    if not mp:
        return raw
    groups = _texture_group_spans(raw, pad=pad)
    edits: List[Tuple[int, int, str]] = []
    for g in groups:
        recs = g["records"]
        if not recs:
            continue
        seen, parts = set(), []
        for r in recs:
            to = mp.get(r["fac"].lower(), r["fac"])
            if not to or to in seen:
                continue
            seen.add(to)
            parts.append(f"{len(to)} {to}{raw[r['fac_end']:r['end']]}"
                         if to != r["fac"] else raw[r["start"]:r["end"]])
        if not parts:
            continue                                # never empty a group
        if parts == [raw[r["start"]:r["end"]] for r in recs]:
            continue
        lead = raw[g["records_start"]:recs[0]["start"]] or "\n"
        body = "".join((lead if i == 0 else "\n") + p for i, p in enumerate(parts))
        edits.append((g["records_start"], g["group_end"], body))
        edits.append((g["cnt_start"], g["cnt_end"], str(len(parts))))
    out = raw
    for start, end, text in sorted(edits, key=lambda e: e[0], reverse=True):
        out = out[:start] + text + out[end:]
    return out


# ---------------------------------------------------------------------------
# Code View support: which line each field of an entry sits on, and putting
# right the one thing a person cannot maintain by hand


def parse_entry_text(raw: str, pad: bool = False) -> ModelEntry:
    """Read ONE entry out of its own text, as :func:`parse_text` reads them all.

    The same :func:`_read_entry` the file parser uses - there is no second reader
    - plus the check the file parser gets for free from knowing the entry count:
    that the text holds exactly one entry and nothing after it. Without that,
    text with a stray extra record would read as one entry and silently drop the
    rest on the next save.
    """
    r = _Reader(raw)
    entry = _read_entry(r, pad=pad)
    entry.raw = raw
    entry.first_entry_pad = pad
    r._skip_ws()
    if r.i < r.n:
        raise ValueError(_i18n.msg("eng.modeldb.characters_left_over_after_the_entry", "{x} characters left over after the entry", x=r.n - r.i))
    return entry


def _line_of(text: str, offset: int) -> int:
    """1-based line number of a character offset."""
    return text.count("\n", 0, offset) + 1


def entry_spans(raw: str, pad: bool = False) -> Dict[str, List[List[int]]]:
    """Map each editable field of one entry to the line(s) it occupies.

    Labels match how the editor addresses the same field, so a hover needs no
    translation table:

        name                     the entry's own name
        path#<i>                 the i-th slot of :func:`path_slots_raw`
        fac:<faction>:<kind>     the same slot by faction + kind, which is how
                                 the texture boxes are keyed (kind is prefixed
                                 ``attach_`` for an attachment record)
        anim#<i>                 the i-th animation record's three names

    Derived from the very span walkers the rewriters use, so a label can never
    point at a line the editor would not have edited.
    """
    spans: Dict[str, List[List[int]]] = {}

    def put(label: str, start: int, end: int) -> None:
        spans.setdefault(label, []).append(
            [_line_of(raw, start), _line_of(raw, max(start, end - 1))])

    lead = len(raw) - len(raw.lstrip())
    m = _NAME_PREFIX_RE.match(raw[lead:])
    if m:
        put("name", lead, lead + m.end() + int(m.group(1)))

    slots = path_slots_raw(raw, pad=pad)
    for (start, end, _v, _k), slot in zip(entry_path_spans(raw, pad=pad), slots):
        put(f"path#{slot['i']}", start, end)
        if slot["kind"] != "mesh":
            kind = slot["kind"] if slot["group"] == "main" else "attach_" + slot["kind"]
            put(f"fac:{slot['faction']}:{kind}", start, end)

    for i, a in enumerate(animation_spans(raw, pad=pad)):
        # The three names only: "weapons" is a list of spans, not one span.
        names = [a[k] for k in ("mount_type", "primary", "secondary")]
        put(f"anim#{i}", min(v[0] for v in names), max(v[1] for v in names))
    return spans


#: One length-prefixed string on its own line: ``<indent><length> <characters>``,
#: optionally with a trailing token of its own (a LOD's draw distance).
_PREFIXED_LINE_RE = _re.compile(r"^(\s*)(\d+)( )(.*)$")


def prefix_problems(base: str, edited: str, pad: bool = False) -> List[dict]:
    """Length prefixes the user's edit has left behind, against a known-good text.

    A modeldb string is written ``<length> <that many characters>``, so editing a
    texture path in a text box and not also counting its new characters desyncs
    the reader for the whole rest of the file. The length is bookkeeping, not
    content, and nobody should be asked to maintain it by hand - so the editor
    has to be able to say exactly which line is wrong and offer to fix it.

    Doing that needs to know which lines hold a *string* at all: a count (``5``),
    a torch index followed by six floats (``0 -1 0 0 0 0 0 0``) and a texture
    path all look alike from the outside. Guessing gets those wrong, so this
    takes the answer from ``base`` - text that parsed - and only reports lines
    the span walkers already identified as strings there. That means the two
    texts must still line up: once a line has been added or removed, this reports
    nothing and the reader's own error stands.

    Returns ``[{"line", "said", "should", "value"}, …]``, 1-based.
    """
    base_lines, new_lines = base.split("\n"), edited.split("\n")
    if len(base_lines) != len(new_lines):
        return []
    try:
        spans = entry_spans(base, pad=pad)
    except (ValueError, IndexError):
        return []
    # every line the trustworthy parse says carries a length-prefixed string
    holders = sorted({a for label, ranges in spans.items()
                      if label == "name" or label.startswith("path#")
                      for a, _b in ranges})

    out: List[dict] = []
    for n in holders:
        old, new = base_lines[n - 1].rstrip("\r"), new_lines[n - 1].rstrip("\r")
        if old == new:
            continue
        mo, mn = _PREFIXED_LINE_RE.match(old), _PREFIXED_LINE_RE.match(new)
        if not mo or not mn:
            continue
        said_old, rest_old = int(mo.group(2)), mo.group(4)
        said_new, rest_new = int(mn.group(2)), mn.group(4)
        # whatever followed the string on the old line (a LOD distance, or
        # nothing) is not part of it and is expected to still be there
        trailing = rest_old[said_old:]
        should = len(rest_new) - len(trailing) if rest_new.endswith(trailing) else len(rest_new)
        if should < 0 or should == said_new:
            continue
        out.append({"line": n, "said": said_new, "should": should,
                    "value": rest_new[:should]})
    return out


def repair_prefixes(base: str, edited: str, pad: bool = False) -> str:
    """Rewrite each stale ``<length>`` in ``edited`` to match its own string.

    Only ever called because someone pressed the button: the numbers change on
    screen, so nothing is corrected behind their back.
    """
    problems = {p["line"]: p for p in prefix_problems(base, edited, pad=pad)}
    if not problems:
        return edited
    lines = edited.split("\n")
    for n, p in problems.items():
        body = lines[n - 1].rstrip("\r")
        eol = "\r" if lines[n - 1].endswith("\r") else ""
        m = _PREFIXED_LINE_RE.match(body)
        lines[n - 1] = f"{m.group(1)}{p['should']}{m.group(3)}{m.group(4)}{eol}"
    return "\n".join(lines)


def rename_entry_raw(raw: str, new_name: str) -> str:
    """Return a copy of an entry's raw text with its (length-prefixed) name
    replaced by ``new_name``. The name is the first length-prefixed string in
    the entry body; everything after it is preserved verbatim.
    """
    lead_len = len(raw) - len(raw.lstrip())
    lead, rest = raw[:lead_len], raw[lead_len:]
    m = _NAME_PREFIX_RE.match(rest)
    if not m:
        return raw
    n = int(m.group(1))
    after = rest[m.end() + n:]
    return f"{lead}{len(new_name)} {new_name}{after}"


def standard_layout(raw: str, nl: str = "\r\n", pad: bool = False) -> str:
    """A one-line entry laid out one value per line, as mods' own entries are.

    The base game's modeldb, and so every campaign read from its packs, holds
    all its entries on one line; copied as it is, an entry lands as a single
    9000-character line among neatly laid ones. Every token is kept verbatim,
    only the whitespace between them changes. An entry that already has line
    breaks, or the padded first entry, is returned untouched.
    """
    if pad or "\n" in raw.strip():
        return raw
    r = _Reader(raw)

    def s() -> str:          # a length-prefixed name, as written
        r._skip_ws()
        at = r.i
        r.get_string()
        return raw[at:r.i]

    def t() -> str:          # one bare number, as written
        r._skip_ws()
        return r.token()

    def n(line: List[str]) -> int:
        tok = t()
        line.append(tok)
        return int(tok)

    out: List[str] = [s()]
    head = [t()]
    lods = n(head)
    out.append(" ".join(head))
    out += [f"{s()} {t()}" for _ in range(lods)]
    for what in ("main", "attachment"):
        cnt = [t()]
        out.append(cnt[0])
        for _ in range(int(cnt[0])):
            out += [s(), s()]
            if what == "main":
                out += [s(), s()]
            else:
                nrm = s()
                r._skip_ws()
                at = r.i
                r.get_attach_sprite()
                spr = raw[at:r.i]
                out.append(f"{nrm} {spr}" if spr == "0" else nrm)
                if spr != "0":
                    out.append(spr)
    mounts = int(t())
    out.append(str(mounts))
    for _ in range(mounts):
        out += [s(), f"{s()} {s()}"]
        for _w in range(2):
            cnt = int(t())
            out.append(str(cnt))
            out += [s() for _ in range(cnt)]
    torch = [t() for _ in range(7)]
    out[-1] += " " + " ".join(torch)
    return nl + nl.join(out)
