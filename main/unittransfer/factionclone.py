"""Adding a faction by cloning one that already works.

:mod:`unittransfer.factions` edits the roster and says, at length, why it will
not create a slot: a faction lives in nine files at once and one that exists
only in ``descr_sm_factions.txt`` is a mod that will not load. That refusal was
right about the *problem* and wrong about the *conclusion* - the answer is not
to refuse, it is to do all the files. This module does thirteen of them, and
names the three it will not touch rather than leaving them to be discovered.

**It clones rather than invents,** which is the whole reason it can be safe.
TWCenter's own step-by-step for this job (``Reference/TWCenter/Creating a world
- adding a new faction/adding_cloned_faction_steps.txt``) never writes a value
from scratch: every step is "find where the old faction is named and name the
new one too, with the same value". So there is no question of what colour, what
banner, what strat model or what unit roster the new faction gets - it gets the
donor's, everywhere, and the modder changes what they want afterwards in the
editors this toolkit already has. A clone that is a perfect copy under a new
name is a mod that loads, and a mod that loads is something you can then edit.

**What the donor's name is doing in each file is different every time**, which
is why this is a cloner per shape and not one search-and-replace:

* ``descr_sm_factions.txt`` - a whole record to copy and re-head.
* ``descr_names.txt`` - an indented ``faction: x`` section to copy.
* ``descr_lbc_db.txt`` - a ``faction x`` paragraph to copy.
* ``descr_offmap_models.txt`` - a braced ``faction x { … }`` block to copy.
* ``descr_character.txt`` and ``descr_sounds_accents.txt`` - a **shared list**:
  ``faction venice, sicily, milan`` names every faction that uses the block
  under it, so the clone joins the lists the donor is in rather than being given
  blocks of its own.
* ``export_descr_buildings.txt`` and ``descr_faction_standing.txt`` - the same
  idea inside braces, ``requires factions { sicily, }``. The EDB one is not
  optional: those clauses are what let a faction build and recruit at all, and
  one installed mod has 424 of them naming a single faction. The standing file
  spells its list **two ways** and which one a mod uses is the mod's own habit,
  so both are matched - see :func:`clone_braced_list`.
* ``descr_model_strat.txt`` - one ``texture <faction>, <path>`` line per faction
  per agent model, so each of the donor's is duplicated.
* ``export_descr_unit.txt`` - ``ownership`` lines, appended to, which is what
  gives the clone the donor's entire unit roster, and the ``era 0/1/2`` lines
  beside them, which give it the same units in a custom battle.
* ``battle_models.modeldb`` - texture records, which are length-prefixed and
  counted, so :func:`unittransfer.modeldb.add_texture_factions` does it: it
  already clones a donor record and fixes the group's count, and it is the same
  call the model card's faction checklist makes.
* ``text/expanded.txt`` - the shown name and the ~30 ``EMT_*`` keys, which are
  the donor's text with the donor's slot swapped out of the key.
* 91c: every campaign's ``descr_win_conditions.txt`` - the donor's block with
  its ``hold_regions`` emptied, since those provinces are the donor's - and
  ``text/campaign_descriptions.txt``, a title (the clone's name) and a
  description (the donor's text, to rewrite) per campaign. See
  :func:`campaign_jobs`.

**The art is found, not listed.** Every faction file in a real mod carries the
slot in its own name - ``symbol24_sicily_roll.tga``, ``faction_banner_sicily``,
``captain_card_sicily``, ``ui/units/sicily/`` - so the copier globs for the
donor's name as a *token* under the art roots and copies each hit to the same
path with the name swapped. A hardcoded list would have been wrong for every
mod that ships a folder vanilla does not, and mods do that constantly.

**Where the donor's name is a decision, it is reported, not cloned.** A trait
named after the faction, an ancillary's ``and FactionType sicily`` operand, a
prebattle speech - none of those is a list to join, and appending to them would
either invent a trait the engine has never heard of or silently rewrite a
boolean. :data:`REVIEW_FILES` is that list and :func:`review_mentions` counts
the hits, so the plan can say which other places name the donor instead of
letting them be discovered in a crash log.

**What it does not do, and says so.** ``descr_strat.txt`` is not cloned. A
faction's campaign entry is a region, a settlement, a starting army, a family
tree and map coordinates - the one part of this job with no correct answer to
copy, since two factions cannot start in the same settlement. The tutorial
treats it as its own step for the same reason. The clone is written, the mod
loads for custom battles, and the plan says in as many words that the campaign
needs a ``descr_strat`` entry before the faction will play. Same ruling as the
missing-picture one in :mod:`unittransfer.factions`: report the gap, do not
invent a value nobody can check.
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import factions as fac
from . import flatrecord as fr
from . import keyblock as kb
from . import modeldb as mdb
from . import i18n as _i18n

ENCODING = fr.ENCODING

#: A faction slot is a bare word in every file that names one. Anything else in
#: a mod's own naming (a hyphen, a space) the engine would not read back.
SLOT_RE = re.compile(r"^[a-z][a-z0-9_]*$")

#: Reserved because the engine means something specific by them.
RESERVED: Tuple[str, ...] = ("slave", "merc", "mercs", "all")

CloneError = fr.RecordError


# ---------------------------------------------------------------------------
# the text files, one cloner each
#
# Every one takes the file's whole text plus the two slot names and hands back
# the new text and a count of what it touched. None of them ever writes a value
# the donor did not already have.


def _tok(name: str) -> str:
    """The donor's slot as a regex, bounded so ``sicily`` never matches
    ``sicily_clone`` - the single mistake that would corrupt every file here.

    Underscore counts as part of a word: in a data file a slot is a whole token,
    and ``sicily`` and ``sicily_clone`` are two different factions.
    """
    return r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])"


def _key_tok(name: str) -> str:
    """The same, for a text KEY, where underscore separates words rather than
    belonging to one.

    ``{EMT_SICILY_ADMIRAL}`` is the slot ``sicily`` inside a key built by joining
    words with underscores, so here ``_`` is a boundary and only a letter or
    digit either side means "this is a longer word, leave it alone". Using the
    data-file boundary here finds the bare ``{SICILY}`` and none of the thirty
    ``EMT_`` keys, which is a faction whose every event message is missing.
    """
    return r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])"


def clone_roster(text: str, src: str, new: str,
                 logos: Optional[Dict[str, str]] = None) -> Tuple[str, int]:
    """``descr_sm_factions.txt``: the donor's record again, under the new head.

    Inserted straight after the donor so the file stays readable and a diff
    shows the pair together. The head keeps only the slot - a modifier like
    ``spawned_on_event`` is the donor's own campaign wiring and cloning it would
    hand the new faction an event it has no entry in.
    """
    rf = fac.parse_text(text)
    rec = rf.get(src) or next(
        (r for r in rf.records if fac.slot_of(r.name) == src), None)
    if rec is None:
        raise CloneError(_i18n.msg("eng.factionclone.is_not_a_faction_in_descr", "{src} is not a faction in descr_sm_factions.txt", src=src))
    block = rf.block_text(rec)
    lines = block.split("\n")
    lines[0] = kb.sub_head(lines[0], "faction", new)
    block = "\n".join(lines)
    if logos:
        # 91: the shields of its own name that :func:`own_logos` put in the sheets
        block = fr.render_record(fac.SHAPE, block, dict(logos))
    return rf.replace(rec.end, rec.end, block), 1


def clone_paragraph(text: str, src: str, new: str, kw: str = "faction") -> Tuple[str, int]:
    """``descr_lbc_db.txt``: ``faction x`` and the indented run under it.

    The paragraph ends at the next line that starts the same keyword, or at the
    end of the file - blank lines are inside it, not terminators, because the
    real file separates its paragraphs with exactly one.
    """
    head = re.compile(r"^[ \t]*" + re.escape(kw) + r"[ \t]+" + _tok(src) + r"[ \t]*(;.*)?$",
                      re.M | re.I)
    # NOT `\b` after the keyword: `descr_names.txt` heads its sections with
    # `faction:`, and `\b` after a colon demands a word character next, so it
    # never matched the space that is really there - the paragraph then ran to
    # the end of the file and cloned 10,000 lines of every other faction's names.
    nxt = re.compile(r"^[ \t]*" + re.escape(kw) + r"(?![A-Za-z0-9_])", re.M | re.I)
    m = head.search(text)
    if not m:
        return text, 0
    after = nxt.search(text, m.end())
    end = after.start() if after else len(text)
    body = text[m.start():end].rstrip("\r\n")
    clone = re.sub(_tok(src), new, body, count=1, flags=re.I)
    nl = kb.newline_of(text)
    return text[:end] + clone + nl + nl + text[end:], 1


def clone_win_conditions(text: str, src: str, new: str) -> Tuple[str, int]:
    """``descr_win_conditions.txt``: the donor's block, as the clone's (91c).

    A block is the faction's bare name on a line of its own and the lines under
    it, to the blank line. It is copied whole but for ``hold_regions``, which
    names the DONOR's provinces: a clone holds none of them, so the list is
    left empty, the form Divide and Conquer writes for every faction it has.
    ``take_regions``, ``outlive`` and ``short_campaign`` are copied as they are.
    """
    lines = text.split("\n")
    names = [ln.split(";", 1)[0].strip().lower() for ln in lines]
    if new in names:
        return text, 0
    try:
        i = names.index(src)
    except ValueError:
        return text, 0
    j = i + 1
    while j < len(lines) and lines[j].strip():
        j += 1
    block = [lines[i].replace(lines[i].strip().split(";", 1)[0].strip(), new, 1)]
    for ln in lines[i + 1:j]:
        m = re.match(r"^(\s*(?:short_campaign\s+)?hold_regions)\b.*$", ln, re.I)
        block.append(m.group(1) if m else ln)
    return "\n".join(lines[:j] + [""] + block + lines[j:]), 1


def clone_campaign_descriptions(text: str, src: str, new: str,
                                label: str = "") -> Tuple[str, int]:
    """``text/campaign_descriptions.txt``: ``{<CAMPAIGN>_<SLOT>_TITLE}`` and
    ``_DESCR`` for every campaign that has the donor's (91c).

    The title is the clone's shown name when one was given, the description the
    donor's text as a start, since it describes the donor and is the modder's
    to rewrite. A key the file already has is left alone.
    """
    from . import stringsbin
    pairs = stringsbin.from_txt(text)
    have = {t for t, _ in pairs}
    want = re.compile(r"^(.+)_" + re.escape(src.upper()) + r"_(TITLE|DESCR)$")
    writes: Dict[str, str] = {}
    for tag, value in pairs:
        m = want.match(tag)
        if not m:
            continue
        key = f"{m.group(1)}_{new.upper()}_{m.group(2)}"
        if key in have or key in writes:
            continue
        writes[key] = label if (m.group(2) == "TITLE" and label) else value
    if not writes:
        return text, 0
    return stringsbin.upsert_txt(text, writes), len(writes)


def clone_braced(text: str, src: str, new: str) -> Tuple[str, int]:
    """``descr_offmap_models.txt``: every ``faction x { … }`` block, duplicated.

    The donor may have one per section (a navy block, and whatever else a mod
    has added), so all of them are cloned, each just after its own original.
    Brace counting rather than indentation: the file nests.
    """
    pat = re.compile(r"^([ \t]*)faction[ \t]+" + _tok(src) + r"[ \t]*(;[^\n]*)?$",
                     re.M | re.I)
    out, done, pos = [], 0, 0
    for m in pat.finditer(text):
        brace = text.find("{", m.end())
        if brace < 0:
            continue
        depth, i = 0, brace
        while i < len(text):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        if depth != 0:
            continue                       # unbalanced: leave the file alone
        end = i + 1
        block = text[m.start():end]
        clone = re.sub(_tok(src), new, block, count=1, flags=re.I)
        nl = kb.newline_of(text)
        out.append(text[pos:end] + nl + nl + clone)
        pos, done = end, done + 1
    out.append(text[pos:])
    return "".join(out), done


#: A list keyword that carries a number before its factions: the EDU's
#: ``era 0 poland, hungary``. Mylae's M2TW Editor found a clone missing from
#: these (``verifyEduOwnershipInheritance.js``, 2026-11-05); without them the
#: clone has no units in a custom battle.
_NUMBERED_KW = {"era": r"era[ \t]+\d+"}


def clone_list_lines(text: str, src: str, new: str, kw) -> Tuple[str, int]:
    """A keyword whose value is a comma list of factions - append the clone.

    ``descr_character.txt``'s ``faction venice, sicily, milan`` and the EDU's
    ``ownership`` are the same shape and the same rule: the block underneath is
    shared by everyone named on the line, so the clone joins the line rather
    than getting a block of its own. A line that already names the clone is left
    alone, which is what makes a re-run safe. ``kw`` is one keyword or a tuple
    of them; the EDU's ``era <n>`` lines are joined the same way.
    """
    kws = (kw,) if isinstance(kw, str) else tuple(kw)
    alt = "|".join(_NUMBERED_KW.get(k.lower(), re.escape(k)) for k in kws)
    pat = re.compile(r"^([ \t]*(?:" + alt + r")[ \t]+)([^\n;]*)(;[^\n]*)?$",
                     re.M | re.I)
    done = 0

    def fix(m):
        nonlocal done
        head, value, comment = m.group(1), m.group(2), m.group(3) or ""
        names = [t.strip() for t in value.split(",")]
        low = {n.lower() for n in names if n}
        if src not in low or new in low:
            return m.group(0)
        done += 1
        # The file's own spacing after a comma, so the line still reads like its
        # neighbours. A line with only ONE faction on it has no comma to copy the
        # style from, and every real file writes `a, b` rather than `a,b` - so
        # the tight form is used only when the line itself demonstrates it.
        sep = "," if ("," in value and ", " not in value) else ", "
        return head + value.rstrip() + sep + new + comment

    return pat.sub(fix, text), done


def clone_braced_list(text: str, src: str, new: str,
                      kw=("factions",)) -> Tuple[str, int]:
    """A brace-delimited faction list - join it, the way a comma list is joined.

    ``export_descr_buildings.txt`` is the one that matters: every recruitment and
    construction line is gated by ``requires factions { sicily, }``, so a clone
    that does not join those clauses is a faction that can build nothing and
    recruit nobody - which is most of what a faction *is*. 424 clauses in one
    installed mod name a single faction.

    ``descr_faction_standing.txt``'s ``exclude_factions { … }`` is the same
    shape and gets the same treatment, including where the list is an exclusion:
    the clone is supposed to behave exactly like the donor, so it belongs
    wherever the donor is named, on whichever side of the rule that puts it.

    The file's own trailing comma is kept - ``{ sicily, }`` becomes
    ``{ sicily, x, }`` and ``{ sicily }`` becomes ``{ sicily, x }`` - because
    both spellings are in the real files and neither is ours to normalise.

    ``kw`` is a *set* of keywords, because ``descr_faction_standing.txt`` uses
    both ``factions { … }`` and ``exclude_factions { … }`` and which one it
    prefers is per mod: Third Age Reforged writes 96 of the first and 20 of the
    second, Divide and Conquer writes 164 of the first and none of the second.
    Handling only ``exclude_factions`` would have cloned nothing at all in one
    of the two installed mods. The lookbehind keeps them apart - inside
    ``exclude_factions`` the bare ``factions`` is preceded by ``_`` and does not
    match - so the alternation needs no ordering.
    """
    names = (kw,) if isinstance(kw, str) else tuple(kw)
    pat = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(re.escape(k) for k in names)
                     + r")([ \t]*\{)([^{}]*)(\})", re.I)
    done = 0

    def fix(m):
        nonlocal done
        body = m.group(3)
        listed = {t.strip().lower() for t in body.split(",") if t.strip()}
        if src not in listed or new in listed:
            return m.group(0)
        done += 1
        stripped = body.rstrip()
        gap = body[len(stripped):]              # the space before the brace
        add = (" " + new + ",") if stripped.endswith(",") else (", " + new)
        return m.group(1) + m.group(2) + stripped + add + gap + m.group(4)

    return pat.sub(fix, text), done


def clone_texture_lines(text: str, src: str, new: str) -> Tuple[str, int]:
    """``descr_model_strat.txt``: ``texture <faction>, <path>``, duplicated.

    One line per faction per agent model, and the clone gets the donor's path -
    the same art, which is exactly what a clone should look like until somebody
    paints it something else.
    """
    pat = re.compile(r"^([ \t]*texture[ \t]+)" + _tok(src) + r"([ \t]*,[^\n]*)$",
                     re.M | re.I)
    done = 0
    have = re.compile(r"^[ \t]*texture[ \t]+" + _tok(new) + r"[ \t]*,", re.M | re.I)

    def fix(m):
        nonlocal done
        done += 1
        nl = kb.newline_of(text)
        return m.group(0) + nl + m.group(1) + new + m.group(2)

    if have.search(text):
        return text, 0                     # already cloned once; do not double it
    return pat.sub(fix, text), done


def clone_text_models(text: str, src: str, new: str,
                      names: Optional[set] = None) -> Tuple[str, int]:
    """``descr_model_battle.txt``, M2EX's text models (92a): the donor's
    ``texture`` and ``texture_attachments`` lines in every model, each
    followed by the same line for the clone - the clone_modeldb of a mod that
    reads its models as text.

    Model by model: one that already has the clone's line is left, and says
    nothing about the others (2026-12-23, R-20261222-7F0F63: one model that
    came with ``novgorod`` stopped the whole file, and its armies were
    invisible). With ``names`` only those models are looked at, and one the
    donor has no line in copies the first faction's that is not the rebels'."""
    done = 0

    def model(m):
        nonlocal done
        block = m.group(0)
        if names is not None and m.group(1).lower() not in names:
            return block
        for kw in ("texture", "texture_attachments"):
            pat = re.compile(r"^([ \t]*" + kw + r"[ \t]+)([^\s,;]+)([ \t]*,[^\n]*)$", re.M | re.I)
            have = [x.group(2).lower() for x in pat.finditer(block)]
            if not have or new.lower() in have or "all" in have:
                continue
            donor = src.lower()
            if donor not in have:
                if names is None:
                    continue
                donor = next((f for f in have if f != "slave"), have[0])

            def fix(x):
                nonlocal done
                if x.group(2).lower() != donor:
                    return x.group(0)
                done += 1
                return x.group(0) + "\n" + x.group(1) + new + x.group(3)
            block = pat.sub(fix, block)
        return block

    out = re.sub(r"^[ \t]*type[ \t]+(\S+)[^\n]*(?:\n(?![ \t]*type[ \t])[^\n]*)*", model, text,
                 flags=re.M | re.I)
    return out, done


def clone_names(text: str, src: str, new: str) -> Tuple[str, int]:
    """``descr_names.txt``: the donor's ``faction: x`` section, copied whole.

    The section is indented under its head and runs to the next ``faction:``,
    carrying the ``characters`` / ``surnames`` / ``women`` sub-lists with it.
    The tutorial says to paste it into an empty file and check it before putting
    it back; doing it by span means there is nothing to check.
    """
    return clone_paragraph(text, src, new, kw="faction:")


#: The five per-faction text keys worth being asked for at creation (Phase 56,
#: M12), as ``body["titles"]`` names them -> the key, with ``{N}`` the slot in
#: upper case. Measured on DaC and ROCSS: 28 and 27 factions carry the three
#: titles, 31 and 30 the strengths and weaknesses. No ``ADJECTIVE`` key exists
#: in either mod's text, so the reference tool's adjective field has nothing
#: to write here and is not offered.
TITLE_KEYS: Dict[str, str] = {
    "leader": "EMT_{N}_FACTION_LEADER_TITLE",
    "heir": "EMT_{N}_FACTION_HEIR_TITLE",
    "former": "EMT_{N}_FORMER_FACTION_LEADER_TITLE",
    "strength": "{N}_STRENGTH",
    "weakness": "{N}_WEAKNESS",
}


def _shown_name(text: str, up: str) -> str:
    """The value of the bare ``{SLOT}`` key - what the game calls the faction."""
    m = re.search(r"^[ \t]*\{" + re.escape(up) + r"\}[ \t]*([^\n]*)$", text, re.M)
    return m.group(1).strip() if m else ""


def _swap_name(value: str, old: str, new: str) -> Tuple[str, int]:
    """``old`` as a whole word in ``value`` -> ``new``. Whole word, because a
    donor called "Rohan" must not turn "Rohanrim" into something else; and a
    word is letters in any script, since DaC's names carry accents."""
    rx = re.compile(r"(?<![^\W\d_])" + re.escape(old) + r"(?![^\W\d_])")
    return rx.subn(new, value)


def clone_expanded(text: str, src: str, new: str, label: str = "",
                   rename: bool = False, titles: Optional[Dict[str, str]] = None
                   ) -> Tuple[str, int]:
    """``text/expanded.txt``: the shown name and every ``EMT_*`` key.

    A faction's text keys are its slot in UPPER CASE inside a brace - ``{SICILY}``,
    ``{EMT_SICILY_SPY}``, ``{EMT_VICTORY_SICILY}`` - so the donor's whole family
    is found by the slot appearing as a token inside the key, wherever in the key
    it sits (the ``VICTORY_SICILY`` ones put it last). The *value* is copied
    unchanged, so the clone reads as the donor everywhere, EXCEPT the bare
    ``{NEW}`` key when a ``label`` is given: that one is the faction's shown name
    and it is the one thing worth being asked at creation, since a roster with
    two factions both called "Gondor" is unusable the moment it loads. The other
    thirty keys stay the donor's until they are edited - ``{EMT_X_SPY}`` is a
    sentence, not a name, and guessing at thirty of them from one word would put
    text in the game nobody wrote.

    Two things are added for Phase 56 (M12), both only when asked. ``rename``
    puts the new shown name wherever the donor's shown name stands as a word
    in the copied values - DaC's Mordor has "Mordor Scout", "Mordor Diplomat"
    and twenty more, which is a rename and not a guess. ``titles`` sets the
    keys in :data:`TITLE_KEYS` outright, adding any the donor lacks.
    """
    up_s, up_n = src.upper(), new.upper()
    shown = str(label or "").strip()
    donor_shown = _shown_name(text, up_s) if (rename and shown) else ""
    forced = {TITLE_KEYS[k].replace("{N}", up_n): str(v).strip()
              for k, v in (titles or {}).items()
              if k in TITLE_KEYS and str(v or "").strip()}
    key = re.compile(r"^([ \t]*\{)([A-Z0-9_]*" + re.escape(up_s) + r"[A-Z0-9_]*)(\}[^\n]*)$",
                     re.M)
    tok = re.compile(_key_tok(up_s))
    seen, adds = set(), []
    for m in key.finditer(text):
        name = m.group(2)
        if not tok.search(name):
            continue                       # SICILY inside a longer word, not the slot
        made = tok.sub(up_n, name)
        if made == name or made in seen:
            continue
        seen.add(made)
        tail = m.group(3)
        gap = re.match(r"\}([ \t]*)", tail)
        sep = gap.group(1) if gap else "\t"
        if shown and made == up_n:
            # the shown name, and only it: keep the file's own separator between
            # the key and its value so the column still lines up
            tail = "}" + sep + shown
        elif made in forced:
            tail = "}" + sep + forced[made]
        elif donor_shown and donor_shown != shown:
            tail = "}" + _swap_name(tail[1:], donor_shown, shown)[0]
        adds.append(m.group(1) + made + tail)
    # a title the donor never had is still the one asked for
    for key, value in forced.items():
        if key not in seen:
            seen.add(key)
            adds.append("{" + key + "}\t" + value)
    if not adds:
        return text, 0
    # anything already there is the file's, not ours to duplicate
    present = set(re.findall(r"^[ \t]*\{([A-Z0-9_]+)\}", text, re.M))
    adds = [a for a in adds if re.search(r"\{([A-Z0-9_]+)\}", a).group(1) not in present]
    if not adds:
        return text, 0
    nl = kb.newline_of(text)
    return text.rstrip("\r\n") + nl + nl + nl.join(adds) + nl, len(adds)


def clone_modeldb(text: str, src: str, new: str) -> Tuple[str, int]:
    """``battle_models.modeldb``: a texture record for the clone in every entry
    the donor has one in.

    Per ENTRY, because :func:`unittransfer.modeldb.add_texture_factions` reads
    ONE entry's raw text - handed the whole file it finds no texture groups and
    silently changes nothing, which is a clone with no skins and no error to say
    so. With the donor as ``prefer`` the clone inherits the donor's texture,
    normal and sprite paths rather than whichever record happened to be first,
    and that function rewrites each group's length-prefixed count, which is the
    part of this file nobody can maintain by hand.

    Only entries the donor really has a record in are touched: a model it does
    not use has nothing worth copying, and giving the clone a skin there would
    be inventing one. ``to_text`` re-emits the header byte-for-byte while the
    entry count is unchanged, and adding a texture record never changes it.
    """
    db = mdb.parse_text(text)
    done = 0
    for e in db.entries:
        if not any(t.faction.lower() == src for t in e.main_textures):
            continue
        raw = mdb.add_texture_factions(e.raw, [new], prefer=src,
                                       pad=e.first_entry_pad)
        if raw != e.raw:
            e.raw = raw
            done += 1
    return (db.to_text() if done else text), done


def clone_banners(text: str, src: str, new: str, data: Optional[Path] = None,
                  art: bool = False, mod=None) -> Tuple[str, int]:
    """``descr_banners_new.xml`` (Phase 65): every ``<Texture>`` and
    ``<MeshAndTexture>`` row naming the donor copied under it for the clone.

    A row names its art by path, so which picture the copy points at is a
    choice. The donor's own is always there; the renamed copy the art copier
    makes of ``faction_banner_<donor>`` is only there if the art is copied. So
    a path swaps the donor's slot for the clone's when that file already exists
    or is about to - ``art`` and the donor's file in the mod or its game
    (:func:`game_art`) - and otherwise keeps the donor's, which loads."""
    from . import banners as bn, gamepack
    tok = re.compile(_key_tok(src), re.I)

    def copied(value: str) -> bool:
        path = bn._path_file(data, value)
        return path.is_file() or (mod is not None and gamepack.lookup_own(
            path.relative_to(data).as_posix(), mod) is not None)

    def swap(value: str) -> Optional[str]:
        name = value.replace("\\", "/").rsplit("/", 1)[-1]
        if data is None or not tok.search(name):
            return None
        head = value[:len(value) - len(name)]
        renamed = head + tok.sub(lambda m: new.upper() if m.group(0).isupper() else new, name)
        if bn._path_file(data, renamed).is_file() or (art and copied(value)):
            return renamed
        return None
    return bn.clone_rows(text, src, new, swap)


# ---------------------------------------------------------------------------
# what gets cloned, in the order the plan reports it


@dataclass(frozen=True)
class Job:
    rel: str
    label: str
    how: str                       # which cloner above
    #: the keyword(s) the cloner looks for. A tuple where one file spells the
    #: same list two ways - see `clone_braced_list`.
    kw: object = ""
    required: bool = False
    encoding: str = ENCODING
    note: str = ""


def jobs_for(mod) -> Tuple[Job, ...]:
    """:data:`JOBS`, with the skins written into ``descr_model_battle.txt``
    on a mod that reads its battle models from it (92a)."""
    if not getattr(mod, "text_models", False):
        return JOBS
    from . import modeltext
    return tuple(Job(modeltext.TEXT_REL, j.label, "text_models", note=j.note, encoding=modeltext.ENCODING)
                 if j.how == "modeldb" else j for j in JOBS)


JOBS: Tuple[Job, ...] = (
    Job(fac.REL, "Faction roster", "roster", required=True,
        note="the new slot itself: culture, religion, colours, banners"),
    Job("text/expanded.txt", "Faction name and event text", "expanded",
        encoding="utf-16",
        note="the shown name and the ~30 EMT_* keys that go with it"),
    Job("export_descr_unit.txt", "Unit roster ownership", "list",
        kw=("ownership", "era"),
        note="every unit the donor may recruit, the clone may recruit, and in "
             "the same custom battle eras"),
    Job("unit_models/battle_models.modeldb", "Battle model skins", "modeldb",
        note="a texture record per model, cloned from the donor's"),
    Job("export_descr_buildings.txt", "Recruitment and construction", "braced_list",
        kw=("factions",),
        note="every `requires factions { … }` that lets the donor build or recruit"),
    Job("descr_character.txt", "Agents and generals", "list", kw="faction",
        note="which character types the faction may field"),
    Job("descr_sounds_accents.txt", "Voice accent", "list", kw="factions",
        note="the accent its characters speak with"),
    Job("descr_faction_standing.txt", "Diplomatic standing", "braced_list",
        kw=("factions", "exclude_factions"),
        note="the standing rules the donor is named in, on either side"),
    Job("descr_model_strat.txt", "Campaign map models", "texture",
        note="the strat-map art for each agent type"),
    Job("descr_names.txt", "Character names", "names",
        note="the name pool its characters are drawn from"),
    Job("descr_lbc_db.txt", "Settlement populace", "paragraph", kw="faction",
        note="the civilian models that walk its streets"),
    Job("descr_offmap_models.txt", "Off-map navy models", "braced",
        note="the ships shown at the edge of the map"),
    Job("descr_banners_new.xml", "Battle banners", "banners",
        note="a texture row in every banner the donor has one in"),
)

def campaign_jobs(mod) -> Tuple[Job, ...]:
    """91c: the two campaign files, one victory-conditions job per campaign.

    Measured before this was written: both are per-faction blocks, but
    ``descr_win_conditions.txt`` does name places - ``hold_regions`` lists the
    donor's provinces and ``outlive`` other factions - so :func:`clone_win_conditions`
    copies the block with the provinces taken out. Every campaign the mod has
    keeps its own file (Reforged's Fellowship, DaC's Shattered Alliances)."""
    from . import campstrat
    data = Path(mod.data)
    out: List[Job] = []
    for rel in campstrat.campaign_paths(mod):
        r = f"{campstrat.CAMPAIGN_DIR_REL}/{rel}/descr_win_conditions.txt"
        if (data / r).is_file():
            out.append(Job(r, f"Victory conditions ({rel.rsplit('/', 1)[-1]})", "wincond",
                           note="the donor's block, its hold_regions left empty"))
    out.append(Job("text/campaign_descriptions.txt", "Campaign descriptions", "campdesc",
                   encoding="utf-16",
                   note="the title and description on the faction picker"))
    return tuple(out)


#: Where a mod keeps art the engine finds BY CONVENTION - from the faction's own
#: name, with nothing pointing at it: ``ui/units/<faction>/``, ``symbol24_<faction>``,
#: ``faction_banner_<faction>``, ``captain_card_<faction>``. That art has to be
#: copied and renamed or the clone has none.
#:
#: Deliberately NOT here: ``models_strat/textures``, ``models_building/textures``
#: and ``loading_screen``. Those are named by a *line* - ``texture sicily,
#: models_strat/textures/spy_gondor.tga``, the roster's ``loading_logo`` - and
#: the clone's own copies of those lines already point at the donor's file, which
#: is what the tutorial has them do. Copying and renaming them would leave a
#: duplicate that nothing in the mod refers to.
ART_ROOTS: Tuple[str, ...] = ("ui", "menu", "banners")

#: Where a faction's art is *expected* to end up, one entry per place the engine
#: looks. :data:`ART_ROOTS` is what the copier scans; this is what a person goes
#: looking for afterwards, and the gap between the two is the whole of Phase 42.
#: The copier takes everything the donor has and says nothing about the places
#: the donor had nothing in, so a clone can come out of a clean, error-free run
#: with a blank button and no line anywhere saying why.
#:
#: ``kind`` is how the place names a faction: ``named`` puts the slot in the
#: file's own name (``symbol24_sicily_roll.tga``), ``folder`` makes the slot a
#: sub-folder (``ui/units/sicily/``). The copier finds both the same way and the
#: distinction is only used to word the message.
#:
#: **No two installed mods agree on which of these they fill**, which is why it
#: is a list of places to check rather than a list of files to require. Measured
#: 2026-09-14 over the four mods here, as slots covered of slots declared:
#:
#: =========================== ======= ========= ======= ==========
#: place                       DaC 31  Reforged  Redux   Kingdoms
#:                                     30        25      35
#: =========================== ======= ========= ======= ==========
#: ``fe_buttons_24``           29      30        25      13
#: ``fe_buttons_48``           29      30        25      14
#: ``fe_symbols_80``           17      **0**     22      13
#: ``fe_faction_units``        28      28        22      19
#: ``ui/faction_symbols``      31      30        22      13
#: ``ui/captain banners``      26      14        25      14
#: ``ui/units``                29      29        25      35
#: ``ui/unit_info``            29      25        25      35
#: ``banners/textures``        28      21        23      13
#: =========================== ======= ========= ======= ==========
#:
#: Reforged's ``fe_symbols_80`` is an **empty folder**, so cloning any one of
#: its thirty factions leaves the 80px symbol missing however the copy goes.
#: That is the reported defect exactly, and it is the donor's gap rather than
#: the copier's fault.
#:
#: One oddity seen while measuring and deliberately left alone: Divide and
#: Conquer ships a nested ``menu/symbols/fe_buttons_24/fe_buttons_24/`` whose
#: four files are picked up as items of their own and copied to an equally
#: nested destination. That is faithful to the mod, a place still counts as
#: filled when its hits came from inside the nest, and inventing a rule to
#: flatten it would be this module guessing at the mod's own layout.
@dataclass(frozen=True)
class ArtPlace:
    rel: str                       # relative to data/
    label: str                     # what a person would call it
    kind: str = "named"            # "named" | "folder"
    note: str = ""                 # where it shows up in the game


ART_PLACES: Tuple[ArtPlace, ...] = (
    ArtPlace("menu/symbols/fe_buttons_24", "24px faction button", "named",
             "the small flag on the front-end campaign and faction pickers"),
    ArtPlace("menu/symbols/fe_buttons_48", "48px faction button", "named",
             "the larger flag beside it, and the one custom battle uses"),
    ArtPlace("menu/symbols/fe_symbols_80", "80px faction symbol", "named",
             "the big symbol on the faction selection screen"),
    ArtPlace("menu/symbols/fe_faction_units", "faction unit backdrop", "named",
             "the plate the unit roster is drawn on in the front end"),
    ArtPlace("ui/faction_symbols", "in-game faction symbol", "named",
             "the symbol on the campaign scroll and the diplomacy screen"),
    ArtPlace("ui/captain banners", "captain card", "named",
             "the card shown for an army with no named general"),
    ArtPlace("ui/units", "unit cards", "folder",
             "one card per unit, in the recruitment and army panels"),
    ArtPlace("ui/unit_info", "unit information cards", "folder",
             "the larger picture on a unit's own scroll"),
    ArtPlace("banners/textures", "battle banners", "named",
             "the banners the faction's soldiers carry on the battle map"),
)

#: Files whose faction mentions are NOT a list to join, so they are reported
#: rather than cloned. Each names the donor in a way that needs a decision:
#:
#: * ``export_descr_character_traits.txt`` - traits named *after* the faction
#:   (``Trait Fearssicily``) and engine effect names (``Combat_V_Faction_Sicily``).
#:   Cloning would mean inventing whole new traits and an effect the engine has
#:   never heard of.
#: * ``export_descr_ancillaries.txt`` - ``and FactionType sicily`` is one operand
#:   of a boolean condition. Adding the clone means rewriting the expression's
#:   logic, not appending to a list, and getting that wrong silently changes
#:   which characters an ancillary can reach.
#: * ``export_descr_sounds_prebattle.txt`` / ``descr_missions.txt`` /
#:   ``descr_sounds_music.txt`` - per-faction blocks whose contents are a
#:   judgement (which speech, which mission, which theme).
#:
#: The Traits and Ancillaries editors already open all of these, which is where
#: the decision belongs.
REVIEW_FILES: Tuple[str, ...] = (
    "export_descr_character_traits.txt", "export_descr_ancillaries.txt",
    "export_descr_sounds_prebattle.txt", "descr_missions.txt",
    "descr_sounds_music.txt", "descr_banners.txt")

#: the campaign file this deliberately leaves alone, and why
STRAT_REL = "world/maps/campaign/imperial_campaign/descr_strat.txt"
STRAT_NOTE = (
    "The campaign start position is NOT cloned. A faction's descr_strat entry is "
    "a region, a settlement, a starting army, a family tree and map coordinates - "
    "and two factions cannot begin in the same settlement, so there is nothing "
    "here that can be copied and still be right. The clone will load, appear in "
    "custom battles and own its units; give it a settlement in descr_strat.txt "
    "before expecting it in the campaign.")


# ---------------------------------------------------------------------------
# the plan


@dataclass
class AssetCopy:
    src: str                       # relative to data/
    dst: str
    is_dir: bool = False
    files: int = 0
    bytes: int = 0
    #: 96f: the data/ folder ``src`` is under when it is not this mod's own - a
    #: picture of the faction being brought from another mod
    root: str = ""
    #: the donor's own picture where the mod ships none: which of gamepack's places had
    #: it (``root`` is then where it was read out to). "" for every other item
    where: str = ""


@dataclass
class FileEdit:
    rel: str
    label: str
    text: str = ""                 # the whole new file; "" means unchanged
    encoding: str = ENCODING
    #: 91: a binary file's whole new bytes (a sprite sheet); b"" means unchanged
    data: bytes = b""
    count: int = 0
    note: str = ""
    skipped: str = ""              # why it did nothing, when it did nothing


@dataclass
class ClonePlan:
    mod: object = None
    source: str = ""
    new: str = ""
    #: ``clone`` makes a new slot; ``repair`` (21, D6, :mod:`factionaudit`)
    #: copies only the missing records into a slot that already exists. Same
    #: cloners, same write, same undo - only the log line and its wording differ.
    action: str = "clone"
    edits: List[FileEdit] = field(default_factory=list)
    assets: List[AssetCopy] = field(default_factory=list)
    changes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    review: List[Dict] = field(default_factory=list)
    #: 42: the places the clone got no art, with the reason - see :func:`art_gaps`
    art: List[Dict] = field(default_factory=list)

    def written(self) -> List[FileEdit]:
        return [e for e in self.edits if e.text or e.data]

    def touched(self) -> bool:
        return bool(self.written() or self.assets)

    def summary(self) -> str:
        what = (f"repair faction {self.new} from {self.source}"
                if self.action == "repair"
                else f"clone faction {self.source} -> {self.new}")
        head = (f"{what} in {getattr(self.mod, 'name', '?')} "
                f"({len(self.written())} file(s), {len(self.assets)} art item(s))")
        return "\n".join([head] + [f"  {c}" for c in self.changes])

    def payload(self) -> Dict:
        return {
            "action": self.action, "source": self.source, "new": self.new,
            "files": [{"rel": e.rel, "label": e.label, "count": e.count,
                       "note": e.note, "skipped": e.skipped, "written": bool(e.text or e.data)}
                      for e in self.edits],
            "assets": [{"src": a.src, "dst": a.dst, "dir": a.is_dir,
                        "files": a.files, "bytes": a.bytes} for a in self.assets],
            "asset_files": sum(a.files for a in self.assets),
            "asset_bytes": sum(a.bytes for a in self.assets),
            "changes": list(self.changes), "warnings": list(self.warnings),
            "errors": list(self.errors), "notes": list(self.notes),
            "review": list(self.review),
            "art_gaps": list(self.art),
            "ok": not self.errors and self.touched(),
        }


def _validate(mod, src: str, new: str, p: ClonePlan,
              overlay: Optional[Dict[str, str]] = None) -> Optional[fr.RecordFile]:
    """Everything that can be wrong before a byte is planned. In a batch the
    roster is the one the rows before this one leave, so a slot two rows both
    ask for is caught, and so is the row that takes the last free slot."""
    path = fac.path_for(mod)
    ahead = (overlay or {}).get(fac.REL)
    if ahead is None and not path.is_file():
        p.errors.append(_i18n.msg("eng.factionclone.has_no", "{getattr} has no {REL}", getattr=getattr(mod, 'name', '?'), REL=fac.REL))
        return None
    rf = fac.parse_text(ahead) if ahead is not None else fac.parse_file(path)
    slots = {fac.slot_of(r.name) for r in rf.records}
    if src not in slots:
        p.errors.append(_i18n.msg("eng.factionclone.is_not_a_faction_in_this", "{src} is not a faction in this mod", src=src))
    if not new:
        p.errors.append(_i18n.msg("eng.factionclone.the_new_faction_needs_a_name", "the new faction needs a name"))
    elif not SLOT_RE.match(new):
        p.errors.append(
            _i18n.msg("eng.factionclone.cannot_be_a_faction_slot_it", "`{new}` cannot be a faction slot - it has to start with a letter and hold only lower-case letters, digits and underscores, because every file that names a faction reads it as one bare word", new=new))
    elif new in slots:
        p.errors.append(_i18n.msg("eng.factionclone.is_already_a_faction_in_this", "{new} is already a faction in this mod", new=new))
    elif new in RESERVED:
        p.errors.append(_i18n.msg("eng.factionclone.is_reserved_the_engine_means_something", "`{new}` is reserved - the engine means something specific by it", new=new))
    if new and new == src:
        p.errors.append(_i18n.msg("eng.factionclone.the_clone_needs_a_different_name", "the clone needs a different name from the faction it copies"))
    # the cap is the engine's, and an M2EX mod has replaced the table it came from
    limit = 0 if getattr(mod, "m2ex", False) else fac.FACTION_LIMIT
    if limit and len(rf.records) >= limit:
        p.errors.append(
            _i18n.msg("eng.factionclone.this_mod_already_has_of_the", "this mod already has {records_n} of the engine's {limit} faction slots - one has to go before another can be added", records_n=len(rf.records), limit=limit))
    elif limit and len(rf.records) + 1 == limit:
        p.warnings.append(_i18n.msg("eng.factionclone.this_uses_the_last_of_the", "this uses the last of the engine's {limit} faction slots", limit=limit))
    return rf


def _asset_hits(mod, src: str, new: str, slots=(),
                skips: Optional[List[Tuple[str, str]]] = None) -> List[AssetCopy]:
    """Every file and folder under the art roots whose name carries the donor's
    slot, paired with where its copy goes.

    A folder is taken whole and its contents are not walked again, so
    ``ui/units/sicily`` is one item rather than fifty-eight. Found rather than
    listed: see the module docstring.

    In a *filename* underscore is the separator, not part of the word -
    ``symbol24_sicily_grey.tga`` is the slot ``sicily`` - so this uses the key
    boundary, not the data-file one. Which then raises the problem the data
    files do not have: ``sicily`` also sits inside ``symbol24_sicily_clone.tga``,
    art that belongs to a *different* faction. So the winner is the LONGEST slot
    in the roster that the name carries, and the file is only taken when that
    winner is the donor. Without it, cloning `sicily` in a mod that also has
    `sicily_clone` quietly copies the other faction's banners too.

    ``skips``, when a list is passed in, collects ``(source rel, reason)`` for
    every hit that was found and then NOT taken - ``"rival"`` for a longer slot
    owning the name, ``"exists"`` for a destination the mod already ships. Both
    were silent before Phase 42, and the second one is half of why a clone can
    finish clean and still be missing a symbol. :func:`art_gaps` turns them into
    something to read.
    """
    data = Path(mod.data)
    tok = re.compile(_key_tok(src), re.I)
    rivals = sorted((s for s in slots if s != src and tok.search(s)),
                    key=len, reverse=True)
    rival_res = [(s, re.compile(_key_tok(s), re.I)) for s in rivals]
    out: List[AssetCopy] = []
    # the faction picker's own pictures (leader_pic_<slot>, map_<slot>) lie beside a campaign's
    # files. Files only there: a campaign's folder may be called after a faction itself
    from . import campstrat
    places = [(data / r, "**/*") for r in ART_ROOTS]
    places += [(data / campstrat.CAMPAIGN_DIR_REL / c, "*.tga") for c in campstrat.campaign_paths(mod)]
    for base, found in places:
        if not base.exists():
            continue
        for path in sorted(base.glob(found)):
            name = path.name
            if not tok.search(name):
                continue
            rel = path.relative_to(data).as_posix()
            # a longer slot matching the same name owns this file, not the donor
            if any(len(s) > len(src) and rx.search(name) for s, rx in rival_res):
                if skips is not None:
                    skips.append((rel, "rival"))
                continue
            # inside a folder already being copied whole - it comes along
            if any(rel.startswith(a.src + "/") for a in out):
                continue
            # `SICILY_KING_EVENT.tga` should become `GONDOR_SOUTH_KING_EVENT.tga`,
            # not `gondor_south_KING_EVENT.tga` - a mod that shouts its filenames
            # keeps shouting them
            def swap(m, _new=new):
                hit = m.group(0)
                return _new.upper() if hit.isupper() else _new
            dst = (path.parent.relative_to(data) / tok.sub(swap, name)).as_posix()
            if (data / dst).exists():
                if skips is not None:
                    skips.append((rel, "exists"))
                continue                   # the mod already ships it; never overwrite
            if path.is_dir():
                files = [f for f in path.rglob("*") if f.is_file()]
                out.append(AssetCopy(rel, dst, True, len(files),
                                     sum(f.stat().st_size for f in files)))
            elif path.is_file():
                out.append(AssetCopy(rel, dst, False, 1, path.stat().st_size))
    return out


#: the two folders of unit pictures, by unit name rather than by the faction's
_CARDS = ("ui/units/", "ui/unit_info/")


def game_art(mod, src: str, new: str, slots=(),
             skips: Optional[List[Tuple[str, str]]] = None) -> List[AssetCopy]:
    """The donor's art this mod does not ship: what its own packs hold (a Kingdoms
    campaign keeps all of it there), then what its game has, unpacked or not.

    It is what the game shows for the donor today, and nothing shows it for a new name,
    so it is copied like the loose art: by the name rule of :func:`_asset_hits`, one item
    a file, read out into the toolkit's cache. Of the game's unit cards only those of
    units this mod has: Gondor in Sicily's slot needs no Norman Knights."""
    from . import gamepack
    data = Path(mod.data)
    tok = re.compile(_key_tok(src), re.I)
    rivals = [re.compile(_key_tok(s), re.I) for s in slots if len(s) > len(src) and tok.search(s)]
    prefix, home = gamepack.own_prefix(mod), gamepack.home_of(mod)
    places = ([(Path(mod.root), prefix)] if prefix.startswith("mods/") else []) + ([(home, "data/")] if home else [])
    units: Optional[set] = None
    out: List[AssetCopy] = []
    seen = set()
    for root, prefix in places:
        for rel in sorted(gamepack.names_under(root, ART_ROOTS, prefix)):
            top, *parts = rel.split("/")
            if rel in seen or not any(tok.search(x) and not any(r.search(x) for r in rivals) for x in parts) \
                    or (data / rel).exists():
                continue
            if prefix == "data/" and rel.startswith(_CARDS):
                if units is None:
                    units = {u.dictionary.lower() for u in mod.edu.units}
                if re.sub(r"_info$", "", parts[-1].rsplit(".", 1)[0].lstrip("#")) not in units:
                    continue
            seen.add(rel)
            dst = "/".join([top] + [tok.sub(new, x) for x in parts])
            if (data / dst).exists():
                if skips is not None:
                    skips.append((rel, "exists"))
                continue
            path, where = (gamepack.lookup(rel, None, root) if prefix == "data/"
                           else (gamepack.extract(rel, root, prefix), gamepack.MODPACK))
            if path is not None:
                out.append(AssetCopy(path.name, dst, False, 1, path.stat().st_size, str(path.parent), where))
    return out


def art_gaps(mod, src: str, assets: List[AssetCopy],
             skips: List[Tuple[str, str]]) -> List[Dict]:
    """Every place in :data:`ART_PLACES` the clone came away from empty-handed,
    and which of the four reasons it was.

    **The copier is not at fault in any of them**, which is why this is a report
    and not a fix. `_asset_hits` was run over all 31 Divide and Conquer slots
    and misses nothing; ``want_art`` defaults on; ``apply`` copies every hit and
    logs it for undo. A clone simply gets what the donor has, and the donor does
    not always have one - Third Age Reforged keeps an empty ``fe_symbols_80``,
    so cloning any of its thirty factions leaves the 80px symbol blank however
    the copy goes.

    The four reasons, and none of them is a bug:

    * ``donor`` - the donor has nothing here either, in the mod or in its game
      (:func:`game_art`). Nobody can copy it and the art has to be drawn. This is
      the reported case.
    * ``exists`` - the mod already ships a file of the new name here, so it was
      left alone. Never overwriting is the right call, and saying nothing about
      it was not.
    * ``rival`` - the only files here carrying the donor's name belong to a
      longer-named faction, so none of them is the donor's.
    * ``absent`` - the mod has no such folder at all.

    The one warning this module had before fires only when the WHOLE scan comes
    back empty, and banners and unit-card folders are almost always found - so
    it never fired on any of the four installed mods, however many individual
    places came back with nothing.
    """
    data = Path(mod.data)
    name = getattr(mod, "name", "this mod")
    out: List[Dict] = []
    for place in ART_PLACES:
        pre = place.rel + "/"
        if any(a.dst == place.rel or a.dst.startswith(pre) for a in assets):
            continue                       # the clone got at least one here
        why = {r for rel, r in skips if rel == place.rel or rel.startswith(pre)}
        # In the order they matter: a destination that already exists is a
        # fact about the clone, a rival owning the name is a fact about the
        # roster, a missing folder is a fact about the mod, and only what is
        # left over is a fact about the donor.
        if "exists" in why:
            reason, what = "exists", (
                f"{name} already ships one under the new name, so it was left "
                "exactly as it is and nothing here was overwritten")
        elif "rival" in why:
            reason, what = "rival", (
                f"the only files here carrying `{src}` belong to a "
                f"longer-named faction, so none of them is {src}'s to copy")
        elif not (data / place.rel).is_dir():
            reason, what = "absent", (
                f"{name} has no {place.rel} and the game has nothing of `{src}`'s "
                "there, so neither it nor the clone has one")
        else:
            reason, what = "donor", (
                f"`{src}` has nothing here either, in {name} or in the game, so there "
                "is nothing to copy and this one has to be drawn")
        out.append({"rel": place.rel, "label": place.label, "kind": place.kind,
                    "reason": reason, "note": place.note, "what": what})
    return out


#: {(data folder, donor): [{"rel", "hits"}]} - the review scan reads a dozen
#: multi-megabyte files, and the dialog re-plans on every keystroke.
_MENTIONS: Dict[Tuple[str, str], List[Dict]] = {}


def review_mentions(mod, src: str) -> List[Dict]:
    """Which of :data:`REVIEW_FILES` name the donor, and how often.

    Reported so the gap is visible rather than silent: the clone will load and
    play without these, but it will not inherit the donor's traits, ancillary
    conditions or prebattle speeches, and only a person can say what it should
    have instead.
    """
    data = Path(mod.data)
    key = (str(data), src)
    if key in _MENTIONS:
        return _MENTIONS[key]
    tok = re.compile(_tok(src), re.I)
    out: List[Dict] = []
    for rel in REVIEW_FILES:
        path = data / rel
        if not path.is_file():
            continue
        try:
            hits = len(tok.findall(kb.read_text(path, ENCODING)))
        except (OSError, UnicodeError):
            continue
        if hits:
            out.append({"rel": rel, "hits": hits})
    _MENTIONS[key] = out
    return out


def _compiled_text(rel: str, mod) -> Optional[str]:
    """``data/<rel>.strings.bin`` as the game reads it for ``mod`` (its own,
    its packs', its game folder's), back as text; None when there is none."""
    from . import gamepack, stringsbin
    path = gamepack.lookup_own(rel + ".strings.bin", mod)
    try:
        return stringsbin.to_txt(stringsbin.read(path)) if path else None
    except (OSError, ValueError, stringsbin.StringsBinError):
        return None


#: why a file was not written, when neither the mod nor its game has it
NO_FILE = "there is no such file in this mod or its game"


def clone_file(data: Path, job: Job, src: str, new: str, label: str = "",
               overlay: Optional[Dict[str, str]] = None,
               text_opts: Optional[Dict] = None, mod=None) -> FileEdit:
    """One job's cloner run over one file: the new text, or why there is none.

    Shared by the clone and by 21's repair (:mod:`unittransfer.factionaudit`),
    which runs the same cloner for a slot that already exists and is missing
    only this file's record. Never raises; an unreadable file comes back with
    ``skipped`` saying so.

    ``overlay`` is the text a batch (:func:`plan_many`) has already written to
    this file for an earlier row, read instead of the disk so each clone lands
    on top of the one before it. ``text_opts`` is ``rename`` and ``titles`` for
    :func:`clone_expanded`.
    """
    path = data / job.rel
    ahead = (overlay or {}).get(job.rel)
    if ahead is None and not path.is_file() and mod is not None:
        # 2026-12-21 (R-20261220-C2105E): a mod with no expanded.txt of its own
        # shows the compiled one it or its game ships; the clone starts from
        # that, and apply writes the .txt and its .strings.bin into the mod.
        # 2026-12-25: and so for every file. The mod plays the game's, which does
        # not know the new faction; the clone writes it whole, with the new faction in it
        from . import gamepack
        ahead = _compiled_text(job.rel, mod) if job.how == "expanded" else None
        path = gamepack.lookup_own(job.rel, mod) or path
    if ahead is None and not path.is_file():
        return FileEdit(job.rel, job.label, note=job.note, skipped=NO_FILE)
    encoding = job.encoding
    if encoding == "utf-16" and path.is_file():
        from . import stringsbin
        encoding = stringsbin.encoding_of(path)      # an M2EX mod may keep its texts in UTF-8
    try:
        original = ahead if ahead is not None else kb.read_text(path, encoding)
        # Every cloner below anchors on `$`, and in a CRLF file `$` sits
        # AFTER the carriage return - so `[ \t]*$` never reaches the end of
        # a line and the paragraph, braced and names cloners all match
        # nothing, while the list and texture ones match but eat the `\r`
        # and leave the file with mixed endings. Measured, not guessed: the
        # real game files are CRLF and three of the cloners silently did
        # nothing until this was put in. So the cloners see `\n` throughout
        # and the file gets its own ending back at the end.
        # The modeldb is exempt: its strings are length-prefixed and it is
        # rebuilt by its own writer, so nothing here should touch its bytes.
        flat = job.how != "modeldb"
        opts = dict(text_opts or {})
        art = bool(opts.pop("art", False))
        logos = opts.pop("logos", None)
        newline = kb.newline_of(original)
        before = kb.to_newline(original, "\n") if flat else original
        if job.how == "roster":
            after, n = clone_roster(before, src, new, logos)
        elif job.how == "expanded":
            after, n = clone_expanded(before, src, new, label, **opts)
        elif job.how == "list":
            after, n = clone_list_lines(before, src, new, job.kw)
        elif job.how == "braced_list":
            after, n = clone_braced_list(before, src, new, job.kw)
        elif job.how == "texture":
            after, n = clone_texture_lines(before, src, new)
        elif job.how == "names":
            after, n = clone_names(before, src, new)
        elif job.how == "paragraph":
            after, n = clone_paragraph(before, src, new, job.kw)
        elif job.how == "braced":
            after, n = clone_braced(before, src, new)
        elif job.how == "modeldb":
            after, n = clone_modeldb(before, src, new)
        elif job.how == "text_models":
            after, n = clone_text_models(before, src, new)
        elif job.how == "banners":
            after, n = clone_banners(before, src, new, data, art, mod)
        elif job.how == "wincond":
            after, n = clone_win_conditions(before, src, new)
        elif job.how == "campdesc":
            after, n = clone_campaign_descriptions(before, src, new, label)
        else:                                     # unreachable
            after, n = before, 0
    except (fr.RecordError, ValueError, OSError, UnicodeError) as e:
        return FileEdit(job.rel, job.label, note=job.note,
                        skipped=f"could not be read: {e}")
    edit = FileEdit(job.rel, job.label, encoding=encoding, note=job.note,
                    count=n)
    if n and after != before:
        edit.text = kb.to_newline(after, newline) if flat else after
    else:
        edit.skipped = f"{src} is not named in it"
    return edit


#: what the two sheet edits are called in the plan
LOGO_LABELS: Dict[str, str] = {"logo_index": "Faction shield",
                               "small_logo_index": "Small faction shield"}


def own_logos(data: Path, donor: Dict[str, str], new: str,
              overlay: Optional[Dict] = None) -> Tuple[List[FileEdit], Dict[str, str], List[str]]:
    """Phase 91: shields of the new faction's own name, drawn as the donor's.

    For each of ``logo_index`` and ``small_logo_index`` whose sheet the mod
    ships loose, the new faction gets ``FACTION_LOGO_<NEW>`` (or
    ``SMALL_FACTION_LOGO_<NEW>``), appended to the sheet as another name for the
    donor's picture - the name a modder repaints and the tutorial's own
    convention - and its roster record points at it. A name already in the
    sheet is used as it is: somebody drew it already. A sheet that is packed,
    or a donor whose own name is not in the sheet, leaves the donor's value
    alone, which is what the clone always did.

    Returns the sheet edits, the roster values to write, and notes. ``overlay``
    is a batch's bytes for a sheet an earlier row already added to.
    """
    from . import spritesheet as ss
    edits: List[FileEdit] = []
    values: Dict[str, str] = {}
    notes: List[str] = []
    for key, rel in ss.SHEET_OF.items():
        want = ss.PREFIX[key] + new.upper()
        rel, base = ss.file_of(data, rel), rel
        ahead = (overlay or {}).get(rel)
        path = data / rel
        if not isinstance(ahead, bytes) and not path.is_file():
            continue
        try:
            raw = ahead if isinstance(ahead, bytes) else path.read_bytes()
            sheet = ss.parse(raw)
        except (OSError, ss.SheetError):
            continue
        if sheet.find(want) is not None:
            values[key] = want
            notes.append(_i18n.msg("eng.factionclone.logo_already_drawn", "{rel} already has {want}, so the new faction uses it and keeps that picture", rel=rel, want=want))
            continue
        like = (donor.get(key) or "").strip()
        if not like or sheet.find(like) is None:
            continue
        for dst, made in [(rel, ss.add_alias(raw, want, like)),
                          *ss.in_step(data, base, lambda r: ss.add_alias(r, want, like))]:
            edits.append(FileEdit(dst, LOGO_LABELS[key], data=made, encoding="", count=1,
                                  note=f"{want}, drawn as {like} until it is painted"))
        values[key] = want
    return edits, values, notes


def plan(mod, body: dict, overlay: Optional[Dict[str, str]] = None) -> ClonePlan:
    """Work out every file and every copy, without touching the disk.

    ``overlay`` is for :func:`plan_many` - see :func:`clone_file`."""
    src = str(body.get("source") or "").strip().lower()
    new = str(body.get("new") or body.get("faction") or "").strip().lower()
    p = ClonePlan(mod=mod, source=src, new=new)
    rf = _validate(mod, src, new, p, overlay)
    if rf is None or p.errors:
        return p
    slots = sorted({fac.slot_of(r.name) for r in rf.records})

    label = str(body.get("label") or "").strip()
    # Art is the one part a modder may genuinely not want copied - they may be
    # drawing their own. The thirteen FILES are all or nothing: a roster naming a
    # slot the EDU and the modeldb have never heard of is not a faction, it is a
    # crash, so there is no per-file opt-out here to get wrong.
    want_art = bool(body.get("art", True))
    data = Path(mod.data)

    donor = rf.get(src) or next((r for r in rf.records if fac.slot_of(r.name) == src), None)
    logo_edits, logos, logo_notes = own_logos(
        data, {k: donor.get(k) for k in LOGO_LABELS} if donor else {}, new, overlay)
    text_opts = {"rename": bool(body.get("rename")),
                 "titles": body.get("titles") if isinstance(body.get("titles"), dict) else None,
                 "art": want_art, "logos": logos}
    for job in jobs_for(mod) + campaign_jobs(mod):
        edit = clone_file(data, job, src, new, label, overlay, text_opts, mod=mod)
        p.edits.append(edit)
        if edit.skipped and job.required and not edit.count:
            if edit.skipped == NO_FILE:
                p.errors.append(_i18n.msg("eng.factionclone.has_no_2", "{getattr} has no {rel}", getattr=getattr(mod, 'name', '?'), rel=job.rel))
            elif edit.skipped.startswith("could not be read"):
                p.errors.append(f"{job.rel}: {edit.skipped}")
        if edit.text:
            p.changes.append(f"{job.label} ({Path(job.rel).name}) - {edit.count} "
                             + ("entry" if edit.count == 1 else "entries"))
    for edit in logo_edits:
        p.edits.append(edit)
        p.changes.append(f"{edit.label} ({edit.rel}) - {edit.note}")
    p.notes.extend(logo_notes)

    if want_art:
        skips: List[Tuple[str, str]] = []
        # the mod's own first: a folder is only copied whole where there is none yet
        p.assets = _asset_hits(mod, src, new, slots, skips) + game_art(mod, src, new, slots, skips)
        if p.assets:
            n, out_of = sum(a.files for a in p.assets), sum(1 for a in p.assets if a.where)
            p.changes.append(f"{len(p.assets)} art item(s), {n} file(s), copied "
                             f"from {src}'s and renamed"
                             + (f", {out_of} of them the game's own, which this mod does not ship" if out_of else ""))
        else:
            p.warnings.append(
                _i18n.msg("eng.factionclone.no_art_was_found_carrying_in", "no art was found carrying `{src}` in its name - the clone will fall back to whatever the engine shows for a faction with no symbol, banner or unit cards of its own", src=src))
        # 42: the whole-scan warning above almost never fires, because banners
        # and unit-card folders are almost always found. This is the per-place
        # answer, and it is what a person needs before they launch the game and
        # find a blank button. The rows carry the reason; the warning is the
        # headline, so the dialog does not have to read nine sentences to know
        # whether anything is wrong.
        p.art = art_gaps(mod, src, p.assets, skips)
        if p.art:
            # The rows carry the labels and the reasons, so this does not
            # re-list them - the same ruling the review note is written under.
            p.warnings.append(
                _i18n.msg("eng.factionclone.of_the_places_a_factions_art", "{art_n} of the {ART_PLACES_n} places a faction's art lives got nothing, and `{new}` will show whatever the engine falls back to there until you draw one. Each is named with its reason, and none of them is something the copy could have done differently - a clone gets what the donor has.", art_n=len(p.art), ART_PLACES_n=len(ART_PLACES), new=new))

    # The files themselves are in `review`, so the note explains rather than
    # re-lists them: the dialog draws both, and saying it twice reads as noise.
    p.review = review_mentions(mod, src)
    if p.review:
        p.notes.append(
            _i18n.msg("eng.factionclone.some_files_name_in_a_way", "Some files name {src} in a way that is a decision rather than a list, and those are left for you. A trait named after the faction, an ancillary's `FactionType` condition and a prebattle speech cannot be cloned by appending to them - the Traits and Ancillaries editors open all three.", src=src))
    p.notes.append(STRAT_NOTE)
    wrote = {e.rel for e in p.written()}
    if any(r.endswith("descr_win_conditions.txt") for r in wrote):
        p.notes.append(_i18n.msg("eng.factionclone.win_conditions_copied",
                                 "{src}'s victory conditions were copied, but its hold_regions list was left empty, because those provinces are {src}'s. Name the ones `{new}` must hold in descr_win_conditions.txt once it has a place in descr_strat.txt.",
                                 src=src, new=new))
    if "text/campaign_descriptions.txt" in wrote:
        p.notes.append(_i18n.msg("eng.factionclone.descriptions_copied",
                                 "The campaign descriptions' text is {src}'s, as a start: it describes {src}, and is yours to rewrite in text/campaign_descriptions.txt.",
                                 src=src))
    if not (data / STRAT_REL).is_file():
        p.notes.append(_i18n.msg("eng.factionclone.this_mod_has_no_descr_strat", "This mod has no descr_strat.txt where one is expected ({STRAT_REL}), so nothing here was checked against it.", STRAT_REL=STRAT_REL))
    if not p.touched() and not p.errors:
        p.errors.append(_i18n.msg("eng.factionclone.nothing_in_this_mod_names_so", "nothing in this mod names `{src}`, so there is nothing to clone", src=src))
    return p


# ---------------------------------------------------------------------------
# apply


def apply(p: ClonePlan) -> Dict:
    """Write a planned clone, with the same backups and undo as any other job."""
    import time

    from . import cleaner, config
    from .logutil import file_op, log

    if p.errors:
        raise ValueError(_i18n.msg("eng.factionclone.cannot_apply", "cannot apply: {why}", why="; ".join(p.errors)))
    if not p.touched():
        raise ValueError(_i18n.msg("eng.factionclone.nothing_to_change", "nothing to change"))
    mod = p.mod
    data = Path(mod.data)
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": []}

    def keep(rel: str) -> Path:
        """Back a file up before it is written, or record that it is new - the
        two halves of what undo needs to put this mod back."""
        target = data / rel
        bpath = backup_root / "data" / rel
        bpath.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.copy2(target, bpath)
            manifest["backed_up"].append(rel)
            file_op("BACKUP", target, f"-> {bpath}")
        else:
            manifest["created"].append(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    written: List[str] = []
    for edit in p.written():
        target = keep(edit.rel)
        if edit.data:
            target.write_bytes(edit.data)
            file_op("WRITE", target, f"{len(edit.data)} bytes")
            written.append(edit.rel)
            continue
        kb.write_text(target, edit.text, edit.encoding)
        file_op("WRITE", target, f"{len(edit.text)} bytes")
        written.append(edit.rel)
        # expanded.txt is compiled: the game reads the .bin, not the .txt
        if edit.rel.endswith(".txt") and edit.rel.startswith("text/"):
            keep(edit.rel + ".strings.bin")
            cleaner.refresh_strings_bin(mod.root, "data/" + edit.rel + ".strings.bin")

    # Copied art goes into the manifest ONE FILE AT A TIME, never as a folder.
    # `transfer.undo` removes a created path with `Path.unlink()`, which raises
    # on a directory and is swallowed - so a folder listed here would survive the
    # undo and leave the clone's unit cards behind after the faction itself was
    # taken back out. Listing the files means undo removes every one of them.
    # (The now-empty folders stay, which undo does everywhere else too.)
    copied_files = 0
    for a in p.assets:
        src_path, dst_path = Path(a.root or data) / a.src, data / a.dst
        if not src_path.exists() or dst_path.exists():
            continue
        pairs = ([(f, dst_path / f.relative_to(src_path)) for f in sorted(src_path.rglob("*"))
                  if f.is_file()] if a.is_dir else [(src_path, dst_path)])
        for src_file, dst_file in pairs:
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dst_file)
            manifest["created"].append(dst_file.relative_to(data).as_posix())
            copied_files += 1
        file_op("COPY", dst_path, f"<- {src_path} ({len(pairs)} file(s))")

    rec = {
        "id": tid,
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "factions",
        "action": p.action,
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": p.new, "resolved_type": p.new,
        "options": ({"template": p.source} if p.action == "repair"
                    else {"cloned_from": p.source}),
        "applied": True, "undone": False, "note": "",
        "summary": p.summary(), "warnings": list(p.warnings),
        "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("FACTION %s %s -> %s in %s - %d file(s), %d art file(s), id=%s",
             p.action, p.source, p.new, mod.name, len(written), copied_files, tid)
    return {"id": tid, "faction": p.new, "source": p.source,
            "files": written, "asset_files": copied_files,
            "notes": list(p.notes), "art_gaps": list(p.art), "record": rec}


# ---------------------------------------------------------------------------
# several at once (Phase 56, M12)


@dataclass
class BatchPlan:
    """Several clones planned one on top of the other, written as one job.

    Each row is an ordinary :class:`ClonePlan`, planned against the files as
    the rows before it leave them (:func:`clone_file`'s ``overlay``), so the
    batch is exactly the clones done one after another - with one backup set
    and one Undo instead of one per faction."""
    mod: object = None
    rows: List[ClonePlan] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    #: rel -> (final text, encoding, label): each file once, as the last row left
    #: it; a sprite sheet's is its bytes (91)
    final: Dict[str, Tuple[object, str, str]] = field(default_factory=dict)

    def payload(self) -> Dict:
        rows = [r.payload() for r in self.rows]
        return {"rows": rows, "errors": list(self.errors),
                "files": sorted(self.final),
                "asset_files": sum(r["asset_files"] for r in rows),
                "ok": bool(self.rows) and not self.errors
                and all(r["ok"] for r in rows)}


#: More than this in one batch is a typo in a pasted list, not a plan.
BATCH_LIMIT = 40


def plan_many(mod, body: dict) -> BatchPlan:
    """``body["rows"]``: each ``{new, label, source?, titles?}``, the source
    defaulting to ``body["source"]``; ``art`` and ``rename`` apply to all."""
    bp = BatchPlan(mod=mod)
    rows = body.get("rows") if isinstance(body.get("rows"), list) else []
    if not rows:
        bp.errors.append(_i18n.msg("eng.factionclone.name_at_least_one_new_faction", "name at least one new faction"))
        return bp
    if len(rows) > BATCH_LIMIT:
        bp.errors.append(_i18n.msg("eng.factionclone.factions_in_one_go_is_more", "{rows_n} factions in one go is more than the {BATCH_LIMIT} this will plan at once", rows_n=len(rows), BATCH_LIMIT=BATCH_LIMIT))
        return bp
    overlay: Dict[str, str] = {}
    for i, row in enumerate(rows):
        one = {"source": row.get("source") or body.get("source"),
               "new": row.get("new"), "label": row.get("label"),
               "titles": row.get("titles"),
               "art": body.get("art", True), "rename": body.get("rename")}
        p = plan(mod, one, overlay)
        bp.rows.append(p)
        if p.errors:
            bp.errors.extend(f"row {i + 1} ({p.new or 'unnamed'}): {e}" for e in p.errors)
            continue
        for e in p.written():
            overlay[e.rel] = e.data or e.text
            bp.final[e.rel] = (e.data or e.text, e.encoding, e.label)
    # two rows can plan the same art destination only by sharing a slot, which
    # the roster check already refused; the copies are otherwise independent
    return bp


def apply_many(bp: BatchPlan) -> Dict:
    """Write a batch: each file once, every row's art, one record to undo."""
    if bp.errors or not bp.rows:
        raise ValueError(_i18n.msg("eng.factionclone.cannot_apply", "cannot apply: {why}", why="; ".join(bp.errors) or _i18n.msg("eng.factionclone.nothing_planned", "nothing planned")))
    merged = ClonePlan(mod=bp.mod, source=",".join(sorted({r.source for r in bp.rows})),
                       new=",".join(r.new for r in bp.rows), action="clone")
    for rel, (body, enc, label) in bp.final.items():
        merged.edits.append(FileEdit(rel, label, encoding=enc, count=1,
                                     **({"data": body} if isinstance(body, bytes)
                                        else {"text": body})))
    for r in bp.rows:
        merged.assets.extend(r.assets)
        merged.changes.append(f"{r.source} -> {r.new}")
        merged.warnings.extend(r.warnings)
        merged.notes.extend(n for n in r.notes if n not in merged.notes)
        merged.art.extend(r.art)
    out = apply(merged)
    out["factions"] = [r.new for r in bp.rows]
    return out


# ---------------------------------------------------------------------------
# the faction files as one zip (Phase 56, M12)


#: What a faction lives in besides the thirteen files the clone writes: the
#: two lists a faction's culture and religion come from, the old banner file,
#: and the compiled text the game actually reads.
EXPORT_EXTRA: Tuple[str, ...] = (
    "descr_cultures.txt", "descr_religions.txt",
    "descr_banners.txt", "text/expanded.txt.strings.bin",
)


def export_files(mod, art_for: Sequence[str] = ()) -> List[str]:
    """Every file, relative to ``data/``, that :func:`export_zip` would pack.

    The thirteen files :data:`JOBS` clones into, the lists in
    :data:`EXPORT_EXTRA`, and - for each slot in ``art_for`` - the art that
    carries its name, found the way the clone finds it (the longest slot a
    filename carries owns it). Only files the mod ships; a packed file is not
    here to take."""
    data = Path(mod.data)
    out: List[str] = []
    seen = set()                    # ``out`` in order; this for the membership test
    for rel in [j.rel for j in JOBS] + list(EXPORT_EXTRA):
        if rel not in seen and (data / rel).is_file():
            seen.add(rel)
            out.append(rel)
    if art_for:
        path = fac.path_for(mod)
        slots = sorted({fac.slot_of(r.name) for r in fac.parse_file(path).records}) \
            if path.is_file() else []
        for slot in art_for:
            slot = str(slot).strip().lower()
            if slot not in slots:
                continue
            # a destination nobody ships, so every hit is reported as a copy
            for a in _asset_hits(mod, slot, "zz_export_" + slot, slots):
                src = data / a.src
                files = sorted(f for f in src.rglob("*") if f.is_file()) if a.is_dir else [src]
                for f in files:
                    rel = f.relative_to(data).as_posix()
                    if rel not in seen:
                        seen.add(rel)
                        out.append(rel)
    return out


def export_zip(mod, art_for: Sequence[str] = ()) -> Tuple[bytes, List[str]]:
    """The faction files as a zip, each under ``data/`` as the game lays them
    out, so unpacking it over a mod folder puts every one back where it was."""
    import io
    import zipfile
    rels = export_files(mod, art_for)
    buf = io.BytesIO()
    data = Path(mod.data)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in rels:
            z.write(data / rel, "data/" + rel)
    return buf.getvalue(), rels
