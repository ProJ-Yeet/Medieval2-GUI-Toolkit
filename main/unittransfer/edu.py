"""Parser for data/export_descr_unit.txt (M2TW EDU).

Each unit is a block that starts at a line whose first token is ``type`` and runs
until the next ``type`` (or EOF). We keep every block's *verbatim text* so a
transfer can append a source unit unchanged, and we parse the handful of fields
needed for dependency resolution, UI grouping and the animation check.

Field reference: ModdingTool ``UnitDb.AssignFields``. Comments start with ``;``.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import keyblock as kb
from typing import Dict, List, Optional

# EDU is plain 8-bit text; latin-1 round-trips every byte.
ENCODING = "latin-1"

# --- the tool's own metadata line ----------------------------------------
# A unit's TIER is not a field, not a value and appears in no game file - it is
# ours, and it exists so the Phase 14e sorter has something to sort by. It is
# written as a comment the engine never reads, under one owned prefix, on the
# line directly above the unit's `type`:
#
#     ;@m2gt tier=3 variant=aor
#     type   Gondor Heavy Infantry
#
# That placement is why :func:`parse_text` starts a block at the marker rather
# than at `type`: a comment above a `type` line otherwise belongs to the
# PREVIOUS unit, so the marker would describe one unit while living inside
# another, and every operation that moves a block - transfer, replace, the
# sorter - would leave it behind. Starting the block at the marker makes it
# travel with ``Unit.raw`` without any of them knowing it exists.
MARKER = ";@m2gt"


def is_marker(line: str) -> bool:
    """Is this line the tool's own metadata comment?"""
    s = line.strip()
    return s.startswith(MARKER) and (len(s) == len(MARKER) or s[len(MARKER)].isspace())


def _split_fields(line: str) -> tuple[str, List[str]]:
    """Return (key, values) for one EDU line.

    Handles the multi-word keys (``banner faction``, ``banner holy``,
    ``era 0/1/2``) and comma-separated value lists.
    """
    # strip trailing comment
    if ";" in line:
        # keep ai_unit_value / value_per lines intact (they use ';' as data marker
        # in ModdingTool) - but for field parsing we only need the pre-';' part.
        line = line.split(";", 1)[0]
    line = line.rstrip()
    if not line.strip():
        return "", []
    stripped = line.strip()
    first = stripped.split(None, 1)
    key = first[0]
    remainder = first[1].strip() if len(first) > 1 else ""

    multiword = {"banner", "era"}
    if key in multiword and remainder:
        sub = remainder.split(None, 1)
        key = key + " " + sub[0]
        remainder = sub[1].strip() if len(sub) > 1 else ""

    values = [v.strip() for v in remainder.split(",")] if remainder else []
    return key, values


# --- M2EX's mixed units ---------------------------------------------------
# In place of the `soldier` line, M2EX takes a block:
#
#     soldiers  60, 0, 2            men, extras, mass (radius, height)
#     {
#         skeleton  <model>         optional: its skeleton drives every man;
#                                   without it each man plays his own model's
#         default   { <model> ... }
#         armour 1  { <model> ... } the pool from that armour level up
#     }
#
# Everything else in the EDU is one field to a line, and every helper here works
# line by line. So the block is handled as ONE line that has line breaks in it:
# `field_lines` hands it out whole, under the key `soldiers`, and nothing inside
# it is ever read as a field of its own.
_SOLDIERS_HEAD = re.compile(r"[ \t]*soldiers(?=\s|$)")
_SOLDIERS_TOKEN = re.compile(r";[^\r\n]*|[{}]|[^\s{};,]+")


def field_lines(block: str) -> List[str]:
    """``block`` split into lines, ends kept, a ``soldiers`` block as one."""
    lines = block.splitlines(keepends=True)
    if not any(_SOLDIERS_HEAD.match(l) for l in lines):
        return lines
    out: List[str] = []
    i = 0
    while i < len(lines):
        j = i + 1
        if _SOLDIERS_HEAD.match(lines[i]):
            depth, opened = 0, False
            for k in range(i, len(lines)):
                code = lines[k].split(";", 1)[0]
                if k > i and not opened and code.strip() and not code.lstrip().startswith("{"):
                    break                                   # no block after the count
                depth += code.count("{") - code.count("}")
                opened = opened or "{" in code
                if opened:
                    j = k + 1
                    if depth <= 0:
                        break
        out.append("".join(lines[i:j]))
        i = j
    return out


def _head(line: str) -> tuple[str, str]:
    """A field line and what follows its first line break (a block's body)."""
    cut = line.find("\n") + 1
    return (line[:cut], line[cut:]) if cut else (line, "")


def _soldier_names(line: str) -> List[tuple]:
    """``(armour level, model, start, end)`` for every model the ``soldiers``
    line names, in file order. The skeleton's level is None."""
    head, _body = _head(line)
    at = line.find("{") if "{" in head.split(";", 1)[0] else len(head)
    out: List[tuple] = []
    level, want = 0, ""
    for m in _SOLDIERS_TOKEN.finditer(line, at):
        word = m.group(0)
        if word[0] in ";{":
            continue
        if word == "}":
            want = ""
        elif want == "skeleton":
            out.append((None, word, m.start(), m.end()))
            want = ""
        elif want == "armour":
            level, want = (int(word) if word.isdigit() else 0), "pool"
        elif want == "pool":
            out.append((level, word, m.start(), m.end()))
        elif word in ("skeleton", "armour"):
            want = word
        elif word == "default":
            level, want = 0, "pool"
    return out


def _soldier_pools(line: str) -> tuple[str, List[tuple]]:
    """``(the model whose skeleton drives the men, the pools)`` of a mixed unit."""
    names = _soldier_names(line)
    pools: Dict[int, List[str]] = {}
    for level, model, _a, _b in names:
        if level is not None:
            pools.setdefault(level, []).append(model)
    lead = next((n[1] for n in names if n[0] is None), names[0][1] if names else "")
    return lead, [(level, tuple(models)) for level, models in pools.items()]


def soldier_slots(block: str) -> List[Dict]:
    """The places in a mixed unit's block that name a model, as
    :func:`set_model_slot` takes them: ``soldiers#1`` is the first."""
    for line in field_lines(block):
        if line_key(line) == "soldiers":
            return [{"slot": f"soldiers#{i}", "level": level, "model": model}
                    for i, (level, model, _a, _b) in enumerate(_soldier_names(line), 1)]
    return []


def _slot6(vals: List[str]) -> str:
    """6th CSV value of a stat_pri/stat_sec line, lowercased ('' if absent).

    That slot is the weapon tech class: ``melee`` / ``missile`` / ``thrown`` /
    ``no`` (``no`` = the unit has no such weapon).
    """
    return vals[5].strip().lower() if len(vals) > 5 else ""


@dataclass
class Unit:
    type: str = ""                       # display/internal name (may have spaces)
    dictionary: str = ""                 # localisation + icon key
    category: str = ""
    class_type: str = ""
    ownership: List[str] = field(default_factory=list)
    era0: List[str] = field(default_factory=list)
    era1: List[str] = field(default_factory=list)
    era2: List[str] = field(default_factory=list)
    soldier_model: str = ""              # first CSV token of `soldier`; in a `soldiers` block
                                         # (see soldier_tiers) the model whose skeleton drives the men
    #: M2EX's mixed unit, ``soldiers N, extras, mass { ... }`` in place of the
    #: ``soldier`` line: ``(armour level, (model, ...))`` per pool, in file
    #: order. Empty for every other unit.
    soldier_tiers: List[tuple] = field(default_factory=list)
    officers: List[str] = field(default_factory=list)
    mount: str = ""
    ship: str = ""
    engine: str = ""
    mounted_engine: str = ""
    animal: str = ""
    armour_ug_models: List[str] = field(default_factory=list)
    #: M2EX: a picture per armour level, `#<name>.tga` and `<name>.tga`
    armour_ug_card: List[str] = field(default_factory=list)
    armour_ug_info: List[str] = field(default_factory=list)
    #: M2EX: the entry a dismounted rider moves by, and the foot unit whose
    #: weapons he takes
    dismount_model: str = ""
    dismount_as: str = ""
    card_pic_dir: Optional[str] = None
    info_pic_dir: Optional[str] = None
    attributes: List[str] = field(default_factory=list)
    #: stat_pri_attr / stat_sec_attr without the empty ``no``, and the words of
    #: the ``formation`` line (the unit grid filters on these)
    stat_pri_attr: List[str] = field(default_factory=list)
    stat_sec_attr: List[str] = field(default_factory=list)
    formations: List[str] = field(default_factory=list)
    mercenary_unit: bool = False
    stat_pri: List[str] = field(default_factory=list)   # CSV values of stat_pri
    stat_sec: List[str] = field(default_factory=list)   # CSV values of stat_sec
    stat_ter: List[str] = field(default_factory=list)   # CSV values of stat_ter
    tier: str = ""                       # tool metadata, not a game field (see MARKER)
    variant: str = ""                    # tool metadata, not a game field (see MARKER)
    #: ``general`` / ``hero`` / ``none`` … - the roster classification the EDU
    #: cleanup sorts special units by. Tool metadata like the two above; see
    #: :data:`unittransfer.edusort.SPECIAL_VALUES` for what it may say.
    special: str = ""
    order: str = ""                      # hand-placed position within its section
    raw: str = ""                        # verbatim block text (incl. leading blank/comment lines)
    # M2TWEOP unit: this block lives in one of the extender's own files rather than
    # in data/export_descr_unit.txt. Everything else about it is a normal unit -
    # same fields, same models, same icons - so the flag exists purely to say where
    # an edit to it gets written back. See :mod:`unittransfer.eop`.
    is_eop: bool = False
    eop_file: str = ""                   # absolute path of that file ("" for EDU units)

    def kind(self) -> str:
        """Refined category used for grouping and base-unit matching.

        ``cavalry`` and ``infantry`` split by what the unit actually fights with -
        the 6th CSV slot of ``stat_pri``/``stat_sec`` (the weapon's tech type:
        ``missile`` / ``thrown`` / ``melee`` / ``no``):
          * cavalry, ``stat_pri`` slot 6 == ``missile``  -> ``Cavalry_Archer``
          * cavalry, ``stat_pri`` slot 6 == ``thrown``   -> ``Cavalry_Javelin``
          * cavalry, melee primary + a real ``stat_sec`` -> ``Cavalry_Lance``
            (lance primary, sidearm secondary)
          * cavalry, otherwise                           -> ``Cavalry``
          * infantry, ``stat_pri`` slot 6 == ``missile`` -> ``Infantry_Archer``
          * infantry, ``stat_pri`` slot 6 == ``thrown``  -> ``Infantry_Javelin``
          * infantry, otherwise                          -> ``Infantry``
        Every other category is returned unchanged. So a base unit is only offered
        for a same-fighting-style unit (a javelin unit only bases on a javelin unit).
        """
        cat = (self.category or "").lower()
        pri = _slot6(self.stat_pri)
        if cat == "cavalry":
            if pri == "missile":
                return "Cavalry_Archer"
            if pri == "thrown":
                return "Cavalry_Javelin"
            sec = _slot6(self.stat_sec)
            if sec and sec != "no":
                return "Cavalry_Lance"
            return "Cavalry"
        if cat == "infantry":
            if pri == "missile":
                return "Infantry_Archer"
            if pri == "thrown":
                return "Infantry_Javelin"
            return "Infantry"
        return self.category or ""

    @property
    def upgrade_models(self) -> List[str]:
        """The models the men wear by armour level: ``armour_ug_models``, or
        every model of a mixed unit's pools."""
        return self.armour_ug_models or [m for _level, pool in self.soldier_tiers for m in pool]

    def model_names(self) -> List[str]:
        """All battle-model names this unit references (lowercased, deduped)."""
        names: List[str] = []
        if self.soldier_model:
            names.append(self.soldier_model)
        names.extend(self.officers)
        names.extend(self.upgrade_models)
        names.append(self.dismount_model)
        seen, out = set(), []
        for n in names:
            k = n.lower()
            if k and k not in seen:
                seen.add(k)
                out.append(k)
        return out

    def projectiles(self) -> List[str]:
        """Projectile names this unit fires (3rd CSV slot of its stat lines).

        A melee weapon has ``no`` in that slot; only real projectile names are
        returned, deduped and in pri, sec, ter order. The third is a cannon's
        other shot, and the game will not start without it.
        """
        out: List[str] = []
        for stat in (self.stat_pri, self.stat_sec, self.stat_ter):
            if len(stat) > 2:
                p = stat[2].strip()
                if p and p.lower() != "no":
                    out.append(p)
        seen, res = set(), []
        for p in out:
            if p.lower() not in seen:
                seen.add(p.lower()); res.append(p)
        return res

    @property
    def projectile(self) -> str:
        """Primary projectile name (stat_pri slot 3), or '' for a melee unit."""
        ps = self.projectiles()
        return ps[0] if ps else ""

    def _icon_dirs(self, pic_dir: Optional[str], merc_default: str,
                   other_merc: str) -> List[str]:
        """Faction folders to search for one icon kind, best-first.

        ``card_pic_dir`` and ``info_pic_dir`` are INDEPENDENT EDU fields - a unit
        can pin its card to ``mercs`` while leaving ``info_pic_dir`` unset (so the
        info card is looked up under its ownership faction instead). Each kind
        therefore needs its OWN pic_dir here, not the card's.
        """
        if pic_dir:
            base = [pic_dir]
        elif self.mercenary_unit:
            base = [merc_default]
        else:
            base = [f for f in self.ownership if f != "slave"] or list(self.ownership)
        # merc folders are the universal fallback (this kind's own merc folder first)
        for fb in (merc_default, other_merc):
            if fb not in base:
                base.append(fb)
        return base

    def card_dirs(self) -> List[str]:
        """Faction folders to search for the unit CARD, best-first."""
        return self._icon_dirs(self.card_pic_dir, "mercs", "merc")

    def info_dirs(self) -> List[str]:
        """Faction folders to search for the INFO card, best-first."""
        return self._icon_dirs(self.info_pic_dir, "merc", "mercs")


@dataclass
class EduFile:
    """The mod's units - ``export_descr_unit.txt`` plus any M2TWEOP unit files.

    ``units`` deliberately holds both kinds, because every feature in the tool
    wants the mod's full roster: a unit is a unit whether the engine read it from
    the EDU or from the extender's folder. What must NOT blur is where they are
    written back, so :meth:`to_text` - the "this is the EDU file" accessor - emits
    only the main file's units, and EOP blocks are routed by
    :func:`unittransfer.eop.compose`.
    """
    preamble: str                        # text before the first `type` (header comments)
    units: List[Unit]
    # ``{eop file path: its own preamble}``, so a rewrite of one EOP file keeps
    # whatever header comment it had instead of losing it.
    eop_preambles: Dict[str, str] = field(default_factory=dict)

    def by_type(self) -> Dict[str, Unit]:
        return {u.type: u for u in self.units}

    @property
    def main_units(self) -> List[Unit]:
        """Units that live in data/export_descr_unit.txt."""
        return [u for u in self.units if not u.is_eop]

    @property
    def eop_units(self) -> List[Unit]:
        """Units that live in an M2TWEOP unit file."""
        return [u for u in self.units if u.is_eop]

    def to_text(self) -> str:
        """The text of ``export_descr_unit.txt`` - EOP units excluded on purpose."""
        return self.preamble + "".join(u.raw for u in self.main_units)

    def write(self, path: str | Path) -> None:
        Path(path).write_text(self.to_text(), encoding=ENCODING)


def marker_fields(raw: str) -> Dict[str, str]:
    """The ``key=value`` pairs on a block's :data:`MARKER` line (``{}`` if none).

    Only the marker line above ``type`` is read. A token without an ``=`` is
    ignored rather than guessed at, so a marker written by a later version of
    the tool degrades to the part this one understands instead of being lost -
    :func:`set_marker` rewrites only the keys it was given for the same reason.
    """
    out: Dict[str, str] = {}
    for line in raw.splitlines():
        if not is_marker(line):
            if line.strip() and not line.strip().startswith(";"):
                break                     # a real field line: the marker is behind us
            continue
        for tok in line.strip()[len(MARKER):].split():
            key, sep, val = tok.partition("=")
            if sep and key:
                out[key] = val
    return out


def set_marker(raw: str, **fields: str) -> str:
    """Write ``key=value`` metadata onto the block's marker line.

    A key set to ``""`` is removed; a marker left with no keys at all is deleted
    outright rather than written as a bare prefix. Keys the caller does not
    mention keep whatever they had. The line is created directly above ``type``
    when the block has no marker yet.
    """
    merged = marker_fields(raw)
    merged.update(fields)
    merged = {k: v for k, v in merged.items() if v != ""}
    text = (MARKER + " " + " ".join(f"{k}={v}" for k, v in sorted(merged.items()))
            if merged else "")

    lines = raw.splitlines(keepends=True)
    at = next((i for i, l in enumerate(lines) if is_marker(l)), None)
    if at is not None:
        eol = lines[at][len(lines[at].rstrip("\r\n")):] or "\n"
        if text:
            lines[at] = text + eol
        else:
            del lines[at]
        return "".join(lines)
    if not text:
        return raw
    at = next((i for i, l in enumerate(lines) if line_key(l) == "type"), None)
    if at is None:
        return raw
    eol = lines[at][len(lines[at].rstrip("\r\n")):] or "\n"
    lines.insert(at, text + eol)
    return "".join(lines)


#: Parsed blocks by their text. A file re-read after an edit is the same text but
#: for the edited block, so a run of edits (a Lua script's, 127) parses one block
#: each time rather than the file's thousand. A hit is a copy, lists included:
#: callers set fields on the units they get.
_BLOCKS: dict = {}
_BLOCKS_MAX = 20000
_LISTS = ("ownership", "era0", "era1", "era2", "officers", "armour_ug_models", "soldier_tiers",
          "armour_ug_card", "armour_ug_info",
          "attributes", "stat_pri", "stat_sec", "stat_pri_attr", "stat_sec_attr", "formations")


def _parse_block(raw: str) -> Unit:
    held = _BLOCKS.get(raw)
    if held is None:
        if len(_BLOCKS) >= _BLOCKS_MAX:
            _BLOCKS.clear()
        held = _BLOCKS[raw] = _read_block(raw)
    u = copy.copy(held)
    for f in _LISTS:
        setattr(u, f, list(getattr(held, f)))
    return u


def _read_block(raw: str) -> Unit:
    u = Unit(raw=raw)
    meta = marker_fields(raw)
    u.tier, u.variant = meta.get("tier", ""), meta.get("variant", "")
    u.special = meta.get("special", "")
    u.order = meta.get("order", "")
    for line in field_lines(raw):
        s = line.strip()
        if not s or s.startswith(";"):
            continue
        key, vals = _split_fields(line)
        if not key:
            continue
        v0 = vals[0] if vals else ""
        if key == "type":
            u.type = v0
        elif key == "dictionary":
            u.dictionary = v0
        elif key == "category":
            u.category = v0
        elif key == "class":
            u.class_type = v0
        elif key == "soldier":
            u.soldier_model = v0
        elif key == "soldiers":
            u.soldier_model, u.soldier_tiers = _soldier_pools(line)
        elif key == "officer":
            if v0:
                u.officers.append(v0)
        elif key == "mount":
            u.mount = v0
        elif key == "ship":
            u.ship = v0
        elif key == "engine":
            u.engine = v0
        elif key == "mounted_engine":
            u.mounted_engine = v0
        elif key == "animal":
            u.animal = v0
        elif key == "armour_ug_models":
            u.armour_ug_models = [x for x in vals if x]
        elif key in TIER_ART_KEYS:
            setattr(u, key, [x for x in vals if x])
        elif key in ("dismount_model", "dismount_as"):
            setattr(u, key, v0)
        elif key == "ownership":
            u.ownership = [x for x in vals if x]
        elif key == "era 0":
            u.era0 = [x for x in vals if x]
        elif key == "era 1":
            u.era1 = [x for x in vals if x]
        elif key == "era 2":
            u.era2 = [x for x in vals if x]
        elif key == "stat_pri":
            u.stat_pri = vals
        elif key == "stat_sec":
            u.stat_sec = vals
        elif key == "stat_ter":
            u.stat_ter = vals
        elif key in ("stat_pri_attr", "stat_sec_attr"):
            setattr(u, key, [x for x in vals if x and x != "no"])
        elif key == "formation":
            # five numbers, then one or two words
            u.formations = [x for x in vals[5:] if x]
        elif key == "card_pic_dir":
            u.card_pic_dir = v0 or None
        elif key == "info_pic_dir":
            u.info_pic_dir = v0 or None
        elif key == "attributes":
            for a in vals:
                if not a:
                    continue
                u.attributes.append(a)
                if a == "mercenary_unit":
                    u.mercenary_unit = True
    return u


def parse_text(text: str) -> EduFile:
    lines = text.splitlines(keepends=True)
    # Find block boundaries: a line whose first non-space token is `type`.
    starts: List[int] = []
    for idx, line in enumerate(lines):
        # `without_bom`: an EDU that opens on a `type` line rather than a comment
        # loses its FIRST unit, silently, if the file carries a byte-order mark.
        s = line.lstrip()
        if not idx:  # a mark can only open the file
            s = kb.without_bom(s)
        if s.startswith("type") and (len(s) == 4 or s[4].isspace()):
            # not a comment line
            if not line.lstrip().startswith(";"):
                # A marker directly above `type` belongs to THIS unit, not the
                # one before it - see :data:`MARKER`.
                starts.append(idx - 1 if idx and is_marker(lines[idx - 1]) else idx)
    if not starts:
        return EduFile(preamble=text, units=[])

    preamble = "".join(lines[:starts[0]])
    units: List[Unit] = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(lines)
        raw = "".join(lines[start:end])
        units.append(_parse_block(raw))
    return EduFile(preamble=preamble, units=units)


def parse_file(path: str | Path) -> EduFile:
    return parse_text(Path(path).read_text(encoding=ENCODING))


# --- block rewriting (for rename conflicts + model renames) --------------
import re as _re

_FIELD_RE = _re.compile(r"^([ \t]*(type|dictionary|soldier|officer|armour_ug_models|dismount_model)[ \t]+)(.*)$")


def _split_comment(value: str):
    if ";" in value:
        i = value.index(";")
        return value[:i].rstrip(), value[i:]
    return value.rstrip(), ""


def rewrite_block(raw: str, *, type_new: str | None = None,
                  dict_new: str | None = None,
                  model_map: dict | None = None) -> str:
    """Return a copy of a unit block with fields/model refs rewritten.

    ``model_map`` maps lowercased old model name -> new name; it rewrites the
    model token(s) in ``soldier`` (1st CSV field), ``officer`` (whole value) and
    ``armour_ug_models`` (each CSV field). Whitespace/comments are preserved.
    """
    model_map = {k.lower(): v for k, v in (model_map or {}).items()}
    out_lines = []
    for line in field_lines(raw):
        if line_key(line) == "soldiers":
            for _level, model, a, b in reversed(_soldier_names(line)):
                line = line[:a] + model_map.get(model.lower(), model) + line[b:]
            out_lines.append(line)
            continue
        body = line.rstrip("\r\n")
        eol = line[len(body):]
        m = _FIELD_RE.match(body)
        if not m:
            out_lines.append(line)
            continue
        prefix, field, value = m.group(1), m.group(2), m.group(3)
        val, comment = _split_comment(value)

        if field == "type" and type_new is not None:
            val = type_new
        elif field == "dictionary" and dict_new is not None:
            val = dict_new
        elif field == "soldier" and model_map:
            parts = val.split(",")
            tok = parts[0].strip()
            if tok.lower() in model_map:
                lead = parts[0][:len(parts[0]) - len(parts[0].lstrip())]
                parts[0] = lead + model_map[tok.lower()]
            val = ",".join(parts)
        elif field in ("officer", "dismount_model") and model_map:
            tok = val.strip()
            if tok.lower() in model_map:
                val = model_map[tok.lower()]
        elif field == "armour_ug_models" and model_map:
            parts = val.split(",")
            for i, p in enumerate(parts):
                t = p.strip()
                if t.lower() in model_map:
                    lead = p[:len(p) - len(p.lstrip())]
                    parts[i] = lead + model_map[t.lower()]
            val = ",".join(parts)

        rebuilt = prefix + val + ((" " + comment) if comment and not val.endswith(" ") else comment) + eol
        out_lines.append(rebuilt)
    return "".join(out_lines)


def block_fields(raw: str):
    """List (key, value) pairs for the editable field lines of a unit block.

    Repeated keys (e.g. multiple ``officer`` lines) are numbered key#2, key#3 so
    the field editor can address each. Comments/blank lines are skipped.
    """
    pairs = []
    counts: dict[str, int] = {}
    for line in field_lines(raw):
        line = _head(line)[0]              # a `soldiers` block reads as its numbers
        s = line.strip()
        if not s or s.startswith(";"):
            continue
        k, vals = _split_fields(line)
        if not k:
            continue
        # recover the raw value text (after the key)
        stripped = line.strip()
        after = stripped[len(k):].lstrip() if stripped.lower().startswith(k.lower()) else ", ".join(vals)
        # strip trailing comment for display
        after, _ = _split_comment(after)
        counts[k] = counts.get(k, 0) + 1
        label = k if counts[k] == 1 else f"{k}#{counts[k]}"
        pairs.append((label, after))
    return pairs


def block_spans(raw: str) -> Dict[str, List[List[int]]]:
    """Map each :func:`block_fields` label to the block line(s) it occupies.

    Lines are 1-based and inclusive, counted from the start of the block, and a
    span is ``[first, last]``: one line per EDU field, all of a ``soldiers``
    block's.

    This is the other half of :func:`block_fields`: same labels, same skipping of
    comments and blanks, so the two can be zipped by label without a second parse.
    """
    spans: Dict[str, List[List[int]]] = {}
    counts: dict[str, int] = {}
    at = 1
    for line in field_lines(raw):
        i, at = at, at + max(1, len(line.splitlines()))
        s = line.strip()
        if not s or s.startswith(";"):
            continue
        k, _ = _split_fields(line)
        if not k:
            continue
        counts[k] = counts.get(k, 0) + 1
        label = k if counts[k] == 1 else f"{k}#{counts[k]}"
        spans.setdefault(label, []).append([i, at - 1])
    return spans


def line_key(line: str) -> str:
    """Return the EDU field key of a line (handles 'banner faction', 'era 0', ...)."""
    s = line.strip()
    if not s or s.startswith(";"):
        return ""
    k, _ = _split_fields(line)
    return k


# Fields the base unit provides when using "use another unit as base".
# Everything else (identity + models + icons) stays from the transferred unit.
BASE_COPY_KEYS = [
    "category", "class", "voice_type", "banner faction", "banner holy", "accent",
    "formation", "move_speed_mod", "mount_effect",
    "stat_health", "stat_pri", "stat_pri_attr", "stat_sec", "stat_sec_attr",
    "stat_ter", "stat_ter_attr", "stat_pri_armour", "stat_sec_armour",
    "stat_heat", "stat_ground", "stat_mental", "stat_charge_dist",
    "stat_fire_delay", "stat_food", "stat_cost", "stat_stl",
    "recruit_priority_offset", "crusading_upkeep_modifier", "attributes",
    "ownership", "era 0", "era 1", "era 2",
]

# Fields the REPLACED unit provides when a transfer overwrites an existing unit
# ("replace an existing unit" mode). Same stats as a base template, plus the two
# icon-folder pins: the replaced unit keeps its identity, so its card and info
# card must still be looked up where they have always been - carrying the source
# unit's `card_pic_dir` across would send the game to a folder that only makes
# sense in the mod the unit came from.
REPLACE_COPY_KEYS = BASE_COPY_KEYS + ["card_pic_dir", "info_pic_dir"]


def apply_base_template(unit_block: str, base_block: str,
                        copy_keys=BASE_COPY_KEYS) -> str:
    """Return the unit block with the given field lines taken from ``base_block``.

    Fields in ``copy_keys`` are replaced by the base's version (dropped if the base
    lacks them, appended if the base has them but the unit doesn't). All other lines
    (identity, models, icons, comments) are kept from ``unit_block``. Field order is
    not significant to the EDU parser except that ``type`` stays first.
    """
    keys = set(copy_keys)
    base_lines: dict[str, str] = {}
    for line in field_lines(base_block):
        k = line_key(line)
        if k in keys:
            base_lines[k] = line          # last occurrence wins
    out, inserted = [], set()
    for line in field_lines(unit_block):
        k = line_key(line)
        if k in keys:
            if k in base_lines and k not in inserted:
                out.append(base_lines[k]); inserted.add(k)
            # else: drop (base has no such field, or already inserted)
        else:
            out.append(line)
    # Base fields the unit didn't have must still be added - at the position the
    # BASE keeps them (accent after voice_type, era 2 after era 1, ...), not
    # dumped at the bottom of the block.
    base_order = _key_order(base_block)
    for key, line in base_lines.items():
        if key not in inserted:
            _insert_positioned(out, key, [line], base_order)
            inserted.add(key)
    return "".join(out)


def _key_order(block: str) -> List[str]:
    """Field keys in the order they first appear in a block."""
    order: List[str] = []
    for line in field_lines(block):
        k = line_key(line)
        if k and k not in order:
            order.append(k)
    return order


def _key_index(lines: List[str], key: str, last: bool = True) -> Optional[int]:
    idxs = [i for i, l in enumerate(lines) if line_key(l) == key]
    if not idxs:
        return None
    return idxs[-1] if last else idxs[0]


def _insert_positioned(out: List[str], key: str, new_lines: List[str],
                       ref_order: List[str]) -> None:
    """Insert ``new_lines`` for ``key`` into ``out`` using ``ref_order`` for placement.

    The slot is chosen by looking at what sits around ``key`` in the reference
    block: insert just after its nearest preceding neighbour that the target
    already has, else just before its nearest following one. Falls back to the
    end of the block (before trailing blank lines).
    """
    new_lines = [l if l.endswith("\n") else l + "\n" for l in new_lines]
    pos = None
    if key in ref_order:
        i = ref_order.index(key)
        for prev in reversed(ref_order[:i]):          # nearest preceding neighbour
            j = _key_index(out, prev, last=True)
            if j is not None:
                pos = j + 1
                break
        if pos is None:
            for nxt in ref_order[i + 1:]:             # else nearest following one
                j = _key_index(out, nxt, last=False)
                if j is not None:
                    pos = j
                    break
    if pos is None:                                   # append, before trailing blanks
        pos = len(out)
        while pos > 0 and not out[pos - 1].strip():
            pos -= 1
    if pos > 0 and out[pos - 1] and not out[pos - 1].endswith("\n"):
        out[pos - 1] += "\n"
    out[pos:pos] = new_lines


def copy_field_group(unit_block: str, base_block: str, key: str) -> str:
    """Replace EVERY ``key`` line in ``unit_block`` with every ``key`` line from
    ``base_block`` (dropping them all if the base has none).

    Unlike :func:`apply_base_template` this preserves repeated keys, so a base
    unit's full set of ``officer`` lines carries over rather than just the last.
    If the unit has no such field, the base's lines are inserted after the last
    real field line (never after the block's trailing blanks).
    """
    # a mixed unit's `soldiers` block stands where the soldier line would
    keys = ("soldier", "soldiers") if key == "soldier" else (key,)
    base_lines = [l if l.endswith("\n") else l + "\n"
                  for l in field_lines(base_block) if line_key(l) in keys]
    out: List[str] = []
    found = inserted = False
    for line in field_lines(unit_block):
        if line_key(line) in keys:
            found = True
            if not inserted:
                out.extend(base_lines)
                inserted = True
            continue                      # drop the unit's own line
        out.append(line)
    if not found and base_lines:
        # unit has no such field - place it where the base keeps it
        _insert_positioned(out, key, base_lines, _key_order(base_block))
    return "".join(out)


def add_attribute(block: str, attr: str) -> str:
    """Add ``attr`` to the block's ``attributes`` line (no-op if already listed).

    The rest of the line - order, spacing, trailing comment - is left alone; the
    attribute is appended to the end of the value list. If the unit has no
    ``attributes`` line at all, one is created.
    """
    out, done = [], False
    for line in field_lines(block):
        if not done and line_key(line) == "attributes":
            _, vals = _split_fields(line)
            if attr in vals:
                return block
            body = line.rstrip("\r\n")
            eol = line[len(body):] or "\n"
            head, comment = _split_comment(body)
            sep = ", " if head.split(None, 1)[1:] else "\t\t\t"
            out.append(f"{head}{sep}{attr}{(' ' + comment) if comment else ''}{eol}")
            done = True
        else:
            out.append(line)
    if not done:
        return set_field(block, "attributes", attr)
    return "".join(out)


def set_field(block: str, key: str, value: str) -> str:
    """Replace the value of field ``key`` in ``block`` (append the field if absent).

    ``value`` is the full text after the key (e.g. the whole CSV for stat_pri).
    Whitespace after the key is preserved when the field already exists.
    """
    out, done = [], False
    for line in field_lines(block):
        if not done and line_key(line) == key:
            line, rest = _head(line)
            body = line.rstrip("\r\n"); eol = line[len(body):] or "\n"
            # preserve leading indent + key + following whitespace
            stripped = body.lstrip()
            indent = body[:len(body) - len(stripped)]
            after_key = stripped[len(key):]
            ws = after_key[:len(after_key) - len(after_key.lstrip())] or "\t"
            out.append(f"{indent}{key}{ws}{value}{eol}{rest}")
            done = True
        else:
            out.append(line)
    if not done:
        body = "".join(out)
        if body and not body.endswith("\n"):
            body += "\n"
        out = [body, f"{key}\t\t\t{value}\n"]
    return "".join(out)


def remove_field(block: str, key: str, occurrence: Optional[int] = None) -> str:
    """Delete ``key`` lines outright: every one by default, or only the
    ``occurrence``-th (1-based; no-op if there is no such line).

    Empty era lines are not harmless placeholders in EDU: the game attempts to
    parse them as an ownership list and can crash.  Transfer uses this helper
    (removing every occurrence) when an era override has been cleared instead
    of writing ``era N`` with no value.

    Blanking a field's value is NOT the same as removing it - the game still
    parses the empty line - so the editor needs a real delete; it passes
    ``occurrence`` to reach one of a repeated field (``officer`` #2/#3).
    """
    lines = field_lines(block)
    if occurrence is None:
        return "".join(line for line in lines if line_key(line) != key)
    idxs = [i for i, line in enumerate(lines) if line_key(line) == key]
    if occurrence < 1 or occurrence > len(idxs):
        return block
    del lines[idxs[occurrence - 1]]
    return "".join(lines)


def strip_trailing_filler(block: str) -> str:
    """Drop trailing blank lines and comment-only lines from a unit block.

    A parsed block runs up to the next ``type`` line (see ``parse_text``), so it
    can end with blank lines and a decorative section-banner comment that
    actually introduces the NEXT unit in that file - noise that shouldn't be
    dragged along when this one unit is copied alone into a different file.
    """
    lines = block.splitlines(keepends=True)
    kept = "".join(lines[:_filler_cut(lines)])
    if kept and not kept.endswith("\n"):
        kept += "\n"
    return kept


def trailing_filler(block: str) -> str:
    """The blank/comment lines :func:`strip_trailing_filler` would drop.

    What separates a block from the next one in the file. Rewriting a unit in
    place (replacing it with another mod's) keeps this, so the file's own spacing
    and section banners survive an edit that swaps only the block above them.
    """
    lines = block.splitlines(keepends=True)
    return "".join(lines[_filler_cut(lines):])


def _filler_cut(lines: List[str]) -> int:
    """Index of the first trailing blank/comment line in a block's lines."""
    for i in range(len(lines) - 1, -1, -1):
        s = lines[i].strip()
        if s and not s.startswith(";"):
            return i + 1
    return 0


def set_field_before(block: str, key: str, value: str, anchor_keys: tuple) -> str:
    """Like :func:`set_field`, but a NEWLY-added field is inserted right before
    the first line matching one of ``anchor_keys`` (falling back to right after
    the block's last real field line when none of them are present).

    Updating an already-present ``key`` behaves exactly like ``set_field`` -
    only the append path gets positioned.
    """
    if any(line_key(l) == key for l in block.splitlines(keepends=True)):
        return set_field(block, key, value)
    lines = block.splitlines(keepends=True)
    new_line = f"{key}\t\t\t{value}\n"
    for i, l in enumerate(lines):
        if line_key(l) in anchor_keys:
            if i > 0 and lines[i - 1] and not lines[i - 1].endswith("\n"):
                lines[i - 1] += "\n"
            lines.insert(i, new_line)
            return "".join(lines)
    # no anchor present - append right after the last real field line
    cut = len(lines)
    for i in range(len(lines) - 1, -1, -1):
        s = lines[i].strip()
        if s and not s.startswith(";"):
            cut = i + 1
            break
    lines[cut:cut] = [new_line]
    return "".join(lines)


def rewrite_stat_projectile(block: str, name_map: dict) -> str:
    """Rewrite the projectile token (3rd CSV value) of the three stat lines.

    ``name_map`` maps lowercased old projectile name -> new name. Only the 3rd
    comma-separated value is touched; all other spacing, values and the trailing
    comment are preserved byte-for-byte.
    """
    name_map = {k.lower(): v for k, v in name_map.items()}
    out: List[str] = []
    for line in block.splitlines(keepends=True):
        if line_key(line) not in ("stat_pri", "stat_sec", "stat_ter"):
            out.append(line)
            continue
        body = line.rstrip("\r\n")
        eol = line[len(body):]
        # keep the "stat_pri<ws>" head intact, operate on the CSV remainder
        stripped = body.lstrip()
        indent = body[:len(body) - len(stripped)]
        key = stripped.split(None, 1)[0]
        after = stripped[len(key):]
        ws = after[:len(after) - len(after.lstrip())]
        csv = after[len(ws):]
        # split value from trailing ';' comment (the projectile slot is well before it)
        if ";" in csv:
            j = csv.index(";")
            values, comment = csv[:j], csv[j:]
        else:
            values, comment = csv, ""
        parts = values.split(",")
        if len(parts) > 2 and parts[2].strip().lower() in name_map:
            token = parts[2]
            lead = token[:len(token) - len(token.lstrip())]
            trail = token[len(token.rstrip()):]
            parts[2] = f"{lead}{name_map[token.strip().lower()]}{trail}"
            out.append(f"{indent}{key}{ws}{','.join(parts)}{comment}{eol}")
        else:
            out.append(line)
    return "".join(out)


# --- edit mode: in-place field editing -----------------------------------
# The order M2TW's own EDU files (and ModdingTool's UnitDb.AssignFields) keep
# fields in. Used to place a field the unit doesn't have yet in the slot a
# modder would expect, instead of dumping it at the bottom of the block.
#: Lines only M2EX reads, in the order it reads them: what a rider does on foot
#: and what his horse is worth, how a unit crowds, a picture per armour level.
#: The original game stops at the first of them.
DISMOUNT_KEYS = ("dismount_skeleton", "dismount_model", "dismount_as",
                 "dismount_attack", "dismount_attack_sec", "dismount_armour",
                 "dismount_health", "dismount_morale", "dismount_speed",
                 "dismount_stat_pri", "dismount_stat_pri_attr",
                 "dismount_stat_sec", "dismount_stat_sec_attr",
                 "mount_health", "mount_armour", "mount_speed", "mount_charge")
TESTUDO_KEYS = ("testudo_spacing",)     # and of these only one that closes a testudo's ranks as it forms
SPACING_KEYS = ("spacing_factor", "status_spacing", "fatigue_spacing", "morale_spacing")
TIER_ART_KEYS = ("armour_ug_info", "armour_ug_card")
M2EX_KEYS = DISMOUNT_KEYS + TESTUDO_KEYS + SPACING_KEYS + TIER_ART_KEYS

CANONICAL_ORDER = [
    "type", "dictionary", "category", "class", "voice_type", "accent",
    "banner faction", "banner holy", "soldier", "soldiers", "officer", "ship", "engine",
    "mounted_engine", "animal", "mount", "mount_effect", "attributes",
    "move_speed_mod", *DISMOUNT_KEYS, "formation", *TESTUDO_KEYS, "stat_health", "stat_pri", "stat_pri_ex",
    "stat_pri_attr", "stat_sec", "stat_sec_ex", "stat_sec_attr", "stat_ter",
    "stat_ter_ex", "stat_ter_attr", "stat_pri_armour", "stat_armour_ex",
    "stat_sec_armour", "stat_heat", "stat_ground", "stat_mental", *SPACING_KEYS,
    "stat_charge_dist", "stat_fire_delay", "stat_food", "stat_cost", "stat_stl",
    "armour_ug_levels", "armour_ug_models", *TIER_ART_KEYS, "ownership", "era 0", "era 1", "era 2",
    "recruit_priority_offset", "info_pic_dir", "card_pic_dir",
    "crusading_upkeep_modifier", "unit_info",
]


#: the lines of Rome: Total War's unit file, all of them measured in it, in its order
ROME_FIELDS = [
    "type", "dictionary", "category", "class", "voice_type", "soldier", "officer", "ship", "engine", "animal", "mount",
    "mount_effect", "attributes", "formation", "stat_health", "stat_pri", "stat_pri_attr", "stat_sec", "stat_sec_attr",
    "stat_pri_armour", "stat_sec_armour", "stat_heat", "stat_ground", "stat_mental", "stat_charge_dist",
    "stat_fire_delay", "stat_food", "stat_cost", "ownership"]


def known_fields(m2ex: bool, rome: bool = False) -> List[str]:
    """The lines an editor offers to add. A ``soldiers`` block is not one: it
    takes the soldier line's place (:func:`set_soldier_pools`), and a testudo's
    distances are the testudo window's to write, for the engines that read them."""
    if rome:
        return list(ROME_FIELDS)
    return [k for k in CANONICAL_ORDER if k != "soldiers" and k not in TESTUDO_KEYS and (m2ex or k not in M2EX_KEYS)]


#: what a ``soldiers`` block stands in for: the game reads none of these beside it
_POOLED_AWAY = ("armour_ug_levels", "armour_ug_models") + TIER_ART_KEYS


def set_soldier_pools(block: str, skeleton: str, tiers) -> str:
    """``block`` as a mixed unit: ``tiers`` is ``[(armour level, [model, ...])]``.

    The numbers and the comment of the line it replaces stay. With no
    ``skeleton`` each man plays the animations of his own model.
    """
    lines = field_lines(block)
    i = next((n for n, ln in enumerate(lines) if line_key(ln) in ("soldier", "soldiers")), None)
    if i is None:
        return block
    head = _head(lines[i])[0]
    body = head.rstrip("\r\n")
    nl = head[len(body):] or "\n"
    key, vals = _split_fields(head)
    numbers = ", ".join(vals[1:] if key == "soldier" else vals)
    comment = _split_comment(body)[1]
    out = [f"soldiers         {numbers}" + (f"      {comment}" if comment else ""), "{"]
    if skeleton:
        out.append(f"\tskeleton\t{skeleton}")
    for level, models in sorted(tiers, key=lambda t: t[0]):
        out += [f"\tarmour {level}" if level else "\tdefault", "\t{",
                *(f"\t\t{m}" for m in models), "\t}"]
    lines[i] = "".join(ln + nl for ln in out + ["}"])
    return "".join(ln for ln in lines if line_key(ln) not in _POOLED_AWAY)


def one_soldier_model(block: str) -> str:
    """A mixed unit's ``block`` with a soldier line again: the first model of
    each armour level, as ``armour_ug_levels`` and ``armour_ug_models``."""
    lines = field_lines(block)
    i = next((n for n, ln in enumerate(lines) if line_key(ln) == "soldiers"), None)
    if i is None:
        return block
    lead, tiers = _soldier_pools(lines[i])
    head = _head(lines[i])[0]
    body = head.rstrip("\r\n")
    comment = _split_comment(body)[1]
    numbers = ", ".join(_split_fields(head)[1])
    lines[i] = (f"soldier          {lead}, {numbers}" + (f"      {comment}" if comment else "")
                + (head[len(body):] or "\n"))
    out = "".join(lines)
    if len(tiers) > 1 or any(level for level, _models in tiers):
        out = add_field(out, "armour_ug_levels", ", ".join(str(level) for level, _models in tiers))
        out = add_field(out, "armour_ug_models", ", ".join(models[0] for _level, models in tiers))
    return out


def without_m2ex(block: str) -> tuple[str, List[str]]:
    """``block`` as the original game can read it, and the lines that went."""
    gone = [k for k in _key_order(block) if k in M2EX_KEYS or k == "soldiers"]
    if not gone:
        return block, []
    block = one_soldier_model(block)
    return "".join(ln for ln in field_lines(block) if line_key(ln) not in M2EX_KEYS), gone


def split_label(label: str) -> tuple[str, int]:
    """``'officer#2'`` -> ``('officer', 2)``; a plain key -> ``(key, 1)``.

    ``block_fields`` numbers repeated keys this way, so the editor can address
    each individual ``officer`` / ``era`` line.
    """
    if "#" in label:
        head, _, tail = label.rpartition("#")
        if tail.isdigit():
            return head, int(tail)
    return label, 1


def _line_indices(block: str, key: str) -> List[int]:
    return [i for i, l in enumerate(field_lines(block)) if line_key(l) == key]


def set_field_indexed(block: str, key: str, occurrence: int, value: str) -> str:
    """Replace the value of the ``occurrence``-th ``key`` line (1-based).

    Unlike :func:`set_field` this reaches repeated fields (``officer`` #2/#3).
    Indent, the whitespace after the key and any trailing comment are preserved;
    an absent field is added via :func:`add_field`.
    """
    lines = field_lines(block)
    idxs = _line_indices(block, key)
    if occurrence < 1 or occurrence > len(idxs):
        return add_field(block, key, value)
    i = idxs[occurrence - 1]
    line, rest = _head(lines[i])
    body = line.rstrip("\r\n")
    eol = line[len(body):] or "\n"
    stripped = body.lstrip()
    indent = body[:len(body) - len(stripped)]
    after_key = stripped[len(key):]
    ws = after_key[:len(after_key) - len(after_key.lstrip())] or "\t"
    _, comment = _split_comment(after_key[len(ws):])
    lines[i] = f"{indent}{key}{ws}{value}{(' ' + comment) if comment else ''}{eol}{rest}"
    return "".join(lines)


def add_field(block: str, key: str, value: str) -> str:
    """Insert a field the block doesn't have, in its canonical EDU position."""
    out = field_lines(block)
    _insert_positioned(out, key, [f"{key}\t\t\t{value}"], CANONICAL_ORDER)
    return "".join(out)


def apply_field_edits(block: str, overrides: Dict[str, str],
                      removals=()) -> str:
    """Apply ``{label: value}`` edits and ``[label]`` deletions to one block.

    Labels are the ones :func:`block_fields` produces (``key`` / ``key#2``).
    Deletions are applied last and highest-occurrence-first, so removing
    ``officer#2`` can't shift the line ``officer#3`` refers to mid-flight.
    """
    out = block
    for label, value in (overrides or {}).items():
        key, occ = split_label(label)
        if not key:
            continue
        out = set_field_indexed(out, key, occ, value)
    for label in sorted(set(removals or ()),
                        key=lambda l: split_label(l)[1], reverse=True):
        key, occ = split_label(label)
        if key:
            out = remove_field(out, key, occ)
    return out


# Model slots an EDU block can point at a battle-models entry. ``soldier`` and
# ``armour_ug_models`` hold the model name inside a CSV list; ``officer`` lines
# hold it bare.
def set_model_slot(block: str, slot: str, name: str) -> str:
    """Point one model slot at ``name``.

    ``slot`` is ``soldier``, ``officer`` / ``officer#2``… or
    ``armour_ug_models#N`` (N = position in the CSV list; a position past the
    end appends). Everything else on the line is preserved.

    In a mixed unit's block, ``soldiers#N`` is the Nth model it names
    (:func:`soldier_slots`), and ``soldier`` its soldier model wherever the
    block names that: such a unit has no soldier line and must not be given one.
    """
    key, occ = split_label(slot)
    named = soldier_slots(block) if key in ("soldier", "soldiers") else []
    if named and key == "soldier":
        lead = next((n["model"] for n in named if n["level"] is None), named[0]["model"])
        return rewrite_block(block, model_map={lead: name})
    if named:
        if not 1 <= occ <= len(named):
            return block
        lines = field_lines(block)
        i = _line_indices(block, key)[0]
        _level, _model, a, b = _soldier_names(lines[i])[occ - 1]
        lines[i] = lines[i][:a] + name + lines[i][b:]
        return "".join(lines)
    if key == "officer":
        idxs = _line_indices(block, key)
        if idxs and occ > len(idxs):
            lines = field_lines(block)
            i = idxs[-1]
            body = lines[i].rstrip("\r\n")
            eol = lines[i][len(body):] or "\n"
            lines[i] = body + eol
            lines.insert(i + 1, f"officer\t{name}{eol}")
            return "".join(lines)
        return set_field_indexed(block, "officer", occ, name)
    idxs = _line_indices(block, key)
    if not idxs:
        return add_field(block, key, name)
    lines = field_lines(block)
    i = idxs[0]
    body = lines[i].rstrip("\r\n")
    eol = lines[i][len(body):] or "\n"
    stripped = body.lstrip()
    indent = body[:len(body) - len(stripped)]
    after_key = stripped[len(key):]
    ws = after_key[:len(after_key) - len(after_key.lstrip())] or "\t"
    val, comment = _split_comment(after_key[len(ws):])
    parts = val.split(",")
    pos = 0 if key == "soldier" else occ - 1
    if pos < len(parts):
        lead = parts[pos][:len(parts[pos]) - len(parts[pos].lstrip())]
        parts[pos] = lead + name
    else:
        parts.append(" " + name)
    lines[i] = (f"{indent}{key}{ws}{','.join(parts)}"
                f"{(' ' + comment) if comment else ''}{eol}")
    return "".join(lines)


def sync_armour_levels(block: str) -> str:
    """Give every ``armour_ug_models`` tier a level to trigger it.

    ``armour_ug_levels`` is positional: the Nth level is the armour level that
    promotes the unit to the Nth model. So a models list longer than its levels
    list has tiers the game can never reach - which is exactly what appending a
    tier leaves behind. Missing levels are added one past the highest, ascending,
    which is the only order the engine reads.

    A block with no ``armour_ug_levels`` line is left alone: the unit has no
    armour upgrades to level, and inventing the line would be a change nobody
    asked for.
    """
    fields = dict(block_fields(block))
    raw_levels = fields.get("armour_ug_levels")
    models = [m.strip() for m in (fields.get("armour_ug_models") or "").split(",")
              if m.strip()]
    if raw_levels is None or not models:
        return block
    levels = [x.strip() for x in raw_levels.split(",") if x.strip()]
    if len(levels) >= len(models):
        return block
    nums = [int(x) for x in levels if x.lstrip("-").isdigit()]
    top = max(nums) if nums else 0
    while len(levels) < len(models):
        top += 1
        levels.append(str(top))
    return apply_field_edits(block, {"armour_ug_levels": ", ".join(levels)}, [])
