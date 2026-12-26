"""M2EX's text battle models: ``data/descr_model_battle.txt`` (Phase 92a).

An M2EX mod can read its battle models from this text file instead of
``unit_models/battle_models.modeldb``, switched on by ``model_battle_source
text`` in the mod's own ``data/descr_caps_ex.txt``. M2EX's file says the
default for mods is the ``.modeldb``, so a mod without the line, or without the
file, reads the ``.modeldb``, and the M2EX tick on its own says nothing about
it. On such a mod a transfer that wrote the ``.modeldb`` wrote models the game
never reads.

**Measured on M2EX's own files** (the base game's ``descr_model_battle.txt``,
11,250 lines and 701 models, "generated from battle_models.modelDB", CRLF,
ASCII, ``;`` comments), not guessed:

* an entry is ``type <name>`` then its lines, to a blank line:
  ``scale <float>`` (7 of 701 write it; 1 when absent),
  ``skeleton <primary>, <secondary>`` with ``skeleton_attachment_primary`` and
  ``_secondary`` lines under it (one per weapon skeleton), the same again as
  ``skeleton_horse``, ``skeleton_camel`` and ``skeleton_elephant`` for the
  other mount types, ``mesh <path>, <distance>`` per LOD,
  ``texture <faction>, <diffuse>, <normal>, <sprite>``,
  ``texture_attachments <faction>, <diffuse>, <normal>`` and
  ``torch <bone>, <six offsets>`` (677 of 701; none means no torch);
* **a mesh distance is the square root of the ``.modeldb``'s.** Tsardoms'
  ``.modeldb`` holds 953 of its 1,015 LOD distances as perfect squares (6400,
  121, 900...), and the text's are 80, 11, 30, 50, 35, 100. A ``.modeldb``
  distance that is not a square (1200, 9400) is written rounded, the one thing
  a round trip through text changes;
* the first skeleton block is written ``skeleton`` whatever its mount type, the
  rest ``skeleton_<type>``: a foot soldier with mounted variants is
  ``skeleton`` + ``skeleton_horse``..., a knight only ``skeleton``. So reading
  text back into a ``.modeldb`` has to be told the first block's type: the
  units that use the model say it (:func:`read_db`), ``horse`` for a mounted
  unit and ``none`` otherwise.

**Rome: Total War's file of the same name** (phase Rome 1) is the older one, read by the
same :func:`parse`: 211 models in Rome, 235 in Barbarian Invasion. A man is
``model_flexi <path>, <distance>`` per LOD (``model_flexi_m`` the nearer ones, which the
game may draw shinier), the last at ``max``; ``texture <faction>, <path>``, or the path
alone for every faction; ``model_sprite <faction>, <distance>, <path>`` or without the
faction. There is no normal map, attachment sheet or weapon skeleton, and
``skeleton_chariot`` and ``skeleton_scorpion_cart`` stand beside the other mounts.
``indiv_range`` and ``model_tri`` stay in ``raw``. A path is from the game's folder
(``data/models_unit/...``, ``bi/data/...``) and is given from the ``data/`` it names, as
every other path in the toolkit is.

Rome's file is written by :func:`rome_fit` (phase Rome 4): an entry keeps its own lines and
only the values an edit changed are, since the ``.modeldb`` form every editor works on has no
place for ``indiv_range``, ``model_tri``, a sprite's distance or which level is ``_m``.
"""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import modeldb as mdb

CAPS_REL = "descr_caps_ex.txt"
TEXT_REL = "descr_model_battle.txt"
ENCODING = "latin-1"
MOUNT_KEYS = {"skeleton_horse": "horse", "skeleton_camel": "camel",
              "skeleton_elephant": "elephant", "skeleton_chariot": "chariot",
              "skeleton_scorpion_cart": "scorpion_cart"}
#: What Rome's ``max`` is given as: further than any distance its files write.
ROME_MAX = 1000.0
_ROME_DATA = re.compile(r"^(?:[\w-]+/)?data/", re.I)
_CAPS = re.compile(r"^\s*model_battle_source\s+(\S+)", re.M | re.I)


def reads_text(mod) -> bool:
    """Does this mod read ``descr_model_battle.txt``? Its own caps file decides; Rome
    knows no other."""
    if getattr(mod, "game", "") == "rome":
        return True
    data = getattr(mod, "data", None)
    path = Path(data if data is not None else Path(mod) / "data") / CAPS_REL
    if not path.is_file():
        return False
    text = "\n".join(ln.split(";", 1)[0] for ln in
                     path.read_text(encoding=ENCODING, errors="replace").splitlines())
    m = None
    for m in _CAPS.finditer(text):
        pass
    return bool(m and m.group(1).lower() == "text")


def text_path(mod) -> Path:
    return Path(mod.data) / TEXT_REL


def _rome_path(v: str) -> str:
    return _ROME_DATA.sub("", v.replace("\\", "/"))


def _spans(text: str):
    """What stands before the first entry, and each entry's own stretch of the file, from its
    ``type`` line to the next one's: its comments and the blank lines after it ride with it."""
    starts = [m.start() for m in re.finditer(r"^[ \t]*type[ \t]", text, re.M | re.I)]
    return (text[:starts[0]] if starts else text), [text[a:b] for a, b in zip(starts, starts[1:] + [len(text)])]


def _on_disk(mod, rel: str) -> str:
    """Rome's list names a ``.tga`` and the file is ``<name>.tga.dds``, which it reads first."""
    from . import gamepack
    return rel + ".dds" if gamepack.exists(rel + ".dds", mod) else rel


def _vals(rest: str) -> List[str]:
    return [v.strip() for v in rest.split(",")]


def parse(text: str) -> List[mdb.ModelEntry]:
    """Every entry, in file order. The first skeleton block's mount type is
    ``""`` (the file does not say it; see :func:`read_db`). ``raw`` is the
    entry's own text."""
    out: List[mdb.ModelEntry] = []
    cur: Optional[mdb.ModelEntry] = None
    lines: List[str] = []
    sprites: Dict[str, str] = {}

    def close():
        nonlocal cur, lines
        if cur is not None:
            cur.raw = "\n".join(lines).rstrip() + "\n"
            for t in cur.main_textures if sprites else ():
                t.sprite = sprites.get(t.faction, sprites.get("", ""))
            out.append(cur)
        cur, lines = None, []
        sprites.clear()

    for line in text.splitlines():
        body = line.split(";", 1)[0].strip()
        # a blank line does not end an entry, the next type does: Barbarian
        # Invasion's file has them between a model's skeletons and its textures
        if not body:
            continue
        parts = body.split(None, 1)
        key, rest = parts[0].lower(), (parts[1].strip() if len(parts) > 1 else "")
        if key == "type":
            close()
            cur = mdb.ModelEntry(rest.lower(), 1.0, [], [], [], [], -1, [0.0] * 6)
            lines = [line]
            continue
        if cur is None:
            continue
        lines.append(line)
        v = _vals(rest)
        if key == "scale":
            cur.scale = float(v[0])
        elif key == "skeleton" or key in MOUNT_KEYS:
            cur.animations.append(mdb.Animation(
                MOUNT_KEYS.get(key, ""), v[0], v[1] if len(v) > 1 else "", [], []))
        elif key == "skeleton_attachment_primary" and cur.animations:
            cur.animations[-1].pri_weapons.append(v[0])
        elif key == "skeleton_attachment_secondary" and cur.animations:
            cur.animations[-1].sec_weapons.append(v[0])
        elif key == "mesh":
            cur.lods.append((v[0], float(v[1]) if len(v) > 1 and v[1] else 0.0))
        elif key in ("model_flexi", "model_flexi_m"):
            far = v[1] if len(v) > 1 else "max"
            cur.lods.append((_rome_path(v[0]), ROME_MAX if far.lower() == "max" else float(far)))
        elif key == "model_sprite":
            sprites[v[0].lower() if len(v) > 2 else ""] = _rome_path(v[-1])
        elif key == "texture" and len(v) < 3 and _ROME_DATA.match(v[-1]):
            cur.main_textures.append(mdb.Texture(v[0].lower() if len(v) > 1 else "", _rome_path(v[-1]), "", ""))
        elif key == "texture":
            cur.main_textures.append(mdb.Texture(v[0].lower(), v[1] if len(v) > 1 else "",
                                                 v[2] if len(v) > 2 else "",
                                                 v[3] if len(v) > 3 else ""))
        elif key == "texture_attachments":
            cur.attach_textures.append(mdb.Texture(v[0].lower(), v[1] if len(v) > 1 else "",
                                                   v[2] if len(v) > 2 else "", ""))
        elif key == "torch":
            cur.torch_index = int(float(v[0]))
            cur.torch = [float(x) for x in (v[1:] + ["0"] * 6)[:6]]
    close()
    return out


def _num(x: float) -> str:
    return format(x, "g")


def _dist_to_text(d) -> str:
    """A text distance (already the root), written whole, as every one of M2EX's is."""
    return str(int(round(float(d))))


def render(e: mdb.ModelEntry) -> str:
    """One entry as text, the way M2EX writes it: tab-aligned keys, the first
    skeleton block as ``skeleton``.

    Every value is stripped: a ``.modeldb`` string is length-prefixed and can
    hold a newline (Reforged's has a ``MTW2_Mace_Primary`` with one in it), which
    a line of text cannot."""
    t = lambda v: (v or "").strip()  # noqa: E731
    e = mdb.ModelEntry(
        t(e.name), e.scale, [(t(m), d) for m, d in e.lods],
        [mdb.Texture(t(x.faction), t(x.texture), t(x.normal), t(x.sprite)) for x in e.main_textures],
        [mdb.Texture(t(x.faction), t(x.texture), t(x.normal), "") for x in e.attach_textures],
        [mdb.Animation(t(a.mount_type), t(a.primary_skeleton), t(a.secondary_skeleton),
                       [t(w) for w in a.pri_weapons], [t(w) for w in a.sec_weapons])
         for a in e.animations], e.torch_index, e.torch)
    out = [f"type\t\t\t\t{e.name}"]
    if abs(e.scale - 1.0) > 1e-9:
        out.append(f"scale\t\t\t\t{_num(e.scale)}")
    for i, a in enumerate(e.animations):
        key = "skeleton" if i == 0 else f"skeleton_{a.mount_type or 'horse'}"
        # "fs_horse, " with its space, as M2EX writes a skeleton with no second
        out.append(f"{key}\t\t\t{a.primary_skeleton}, {a.secondary_skeleton}")
        out += [f"skeleton_attachment_primary\t{w}" for w in a.pri_weapons]
        out += [f"skeleton_attachment_secondary\t{w}" for w in a.sec_weapons]
    out += [f"mesh\t\t\t\t{m}, {_dist_to_text(d)}" for m, d in e.lods]
    out += [f"texture\t\t\t\t{t.faction}, {t.texture}, {t.normal}, {t.sprite}".rstrip(", ")
            for t in e.main_textures]
    out += [f"texture_attachments\t\t{t.faction}, {t.texture}, {t.normal}"
            for t in e.attach_textures]
    if e.torch_index >= 0:
        out.append("torch\t\t\t\t" + ", ".join([str(e.torch_index)] + [_num(x) for x in e.torch]))
    return "\r\n".join(out) + "\r\n"


def _s(v: str) -> str:
    return f"{len(v)} {v}" if v else "0"


def entry_raw(e: mdb.ModelEntry) -> str:
    """One entry in ``.modeldb`` form, for everything that works on raw entries
    (transfer's rename, relocation and texture records). ``e`` is in
    ``.modeldb`` distances; an unknown first mount type is ``none``."""
    b = [f" \n{_s(e.name)} \n{_num(e.scale)} {len(e.lods)} "]
    for m, d in e.lods:
        b.append(f"\n{_s(m)} {int(round(float(d)))} ")
    b.append(f"\n{len(e.main_textures)} ")
    for t in e.main_textures:
        b.append(f"\n{_s(t.faction)} \n{_s(t.texture)} \n{_s(t.normal)} {_s(t.sprite)} ")
    b.append(f"\n{len(e.attach_textures)} ")
    for t in e.attach_textures:
        b.append(f"\n{_s(t.faction)} \n{_s(t.texture)} \n{_s(t.normal)} 0 ")
    b.append(f"\n{len(e.animations)} ")
    for a in e.animations:
        b.append(f"\n{_s(a.mount_type or 'none')} \n{_s(a.primary_skeleton)} {_s(a.secondary_skeleton)} ")
        b.append(f"\n{len(a.pri_weapons)} " + "".join(f"\n{_s(w)} " for w in a.pri_weapons))
        b.append(f"\n{len(a.sec_weapons)} " + "".join(f"\n{_s(w)} " for w in a.sec_weapons))
    b.append(f"\n{e.torch_index} " + " ".join(_num(x) for x in e.torch))
    return "".join(b)


def from_modeldb(e: mdb.ModelEntry) -> mdb.ModelEntry:
    """A ``.modeldb`` entry with LOD distances as the text writes them."""
    return mdb.ModelEntry(e.name, e.scale, [(m, math.sqrt(max(float(d), 0.0))) for m, d in e.lods],
                          e.main_textures, e.attach_textures, e.animations,
                          e.torch_index, e.torch, raw="")


def first_mounts(mod) -> Dict[str, str]:
    """``{model: mount type}`` for the models a mounted unit wears: the text
    does not write the first skeleton block's type, the units do."""
    out: Dict[str, str] = {}
    try:
        units = mod.edu.units
    except Exception:
        return out
    for u in units:
        if not getattr(u, "mount", ""):
            continue
        low = u.mount.lower()
        kind = "camel" if "camel" in low else "elephant" if "elephant" in low else "horse"
        pools = [m for _level, pool in getattr(u, "soldier_tiers", ()) for m in pool]
        for m in [u.soldier_model] + list(getattr(u, "officers", []) or []) + pools:
            if m:
                out.setdefault(m.lower(), kind)
    return out


def read_db(mod, mounts: Optional[Callable[[], Dict[str, str]]] = None) -> mdb.ModelDb:
    """The text file as a :class:`~unittransfer.modeldb.ModelDb`, each entry
    with ``.modeldb`` distances and a ``raw`` in ``.modeldb`` form, so every
    reader of models works on it unchanged."""
    rome = getattr(mod, "game", "") == "rome"
    path = mod.game_or(text_path(mod)) if rome else text_path(mod)
    text = path.read_text(encoding=ENCODING, errors="replace")
    firsts = (mounts or (lambda: first_mounts(mod)))()
    entries = []
    for e, span in zip(parse(text), _spans(text)[1]):
        # the text's `blank` is the archive's sentinel, not a model
        if e.name == "blank":
            continue
        if e.animations and not e.animations[0].mount_type:
            only = len(e.animations) == 1
            e.animations[0].mount_type = firsts.get(e.name, "none") if only else "none"
        for t in e.main_textures if rome else ():
            t.texture = _on_disk(mod, t.texture)
        conv = mdb.ModelEntry(e.name, e.scale, [(m, int(round(float(d) ** 2))) for m, d in e.lods],
                              e.main_textures, e.attach_textures, e.animations,
                              e.torch_index, e.torch, text=span if rome else "")
        conv.raw = entry_raw(conv)
        entries.append(conv)
    # a real archive's header and its `blank` sentinel, so an editor that
    # writes the list back out as a .modeldb (to_text) writes one the reader
    # takes (without the sentinel it reads the first entry as padded), and
    # redirect() then turns it into text
    return mdb.ModelDb(header_ints=[3, 0, 0, 0, 0, len(entries) + 1, 0, 0], blank_raw=BLANK_RAW,
                       entries=entries, trailing="\n")


#: the vanilla `blank` sentinel as a .modeldb writes it
BLANK_RAW = "5 blank " + " ".join(["0"] * 39) + "\n"


MODELDB_REL = "unit_models/battle_models.modeldb"


def redirect(mod, rel: str, text: str, encoding: str, coming=()):
    """Where an editor's write of the ``.modeldb`` really belongs.

    Every editor that changes battle models builds a whole ``.modeldb`` and
    writes it. On a mod that reads ``descr_model_battle.txt`` (M2EX's text
    models) the game never opens that file, so the write is turned here into
    the text file: ``(rel, text, encoding)`` to write instead. An entry the
    edit left as it was keeps its own lines byte for byte, comments, case and
    spacing included; a changed or new one is written as M2EX writes them;
    one the edit dropped is gone. On any other mod, or another file, the
    arguments come back unchanged. ``coming`` are the files the same edit is
    about to write, which Rome's list names by the mod's folder."""
    if rel.replace("\\", "/").lower() != MODELDB_REL or not getattr(mod, "text_models", False):
        return rel, text, encoding
    # in \n: every one of those editors writes in text mode, which on Windows
    # puts back the \r the file is written with (\r\n in would be \r\r\n out)
    from . import keyblock as kb
    return TEXT_REL, kb.to_newline(text_from_modeldb(mod, text, coming), "\n"), ENCODING


def text_from_modeldb(mod, db_text: str, coming=()) -> str:
    """A whole ``.modeldb`` text as the mod's ``descr_model_battle.txt``,
    keeping every unchanged entry's own text (see :func:`redirect`)."""
    from . import keyblock as kb
    db = mdb.parse_text(db_text)
    rome, fresh = getattr(mod, "game", "") == "rome", {c.lower() for c in coming}
    from . import rome as _rome
    old_text = kb.read_text(mod.game_or(text_path(mod)) if rome else text_path(mod), ENCODING)
    nl = kb.newline_of(old_text)
    head, spans = _spans(old_text)
    # by name, in file order: a name the file lists twice is matched in turn
    old: Dict[str, List[tuple]] = {}
    for e, span in zip(parse(old_text), spans):
        old.setdefault(e.name, []).append((e, span))
    out = [head]
    # the text's `blank`, which the list carries as its sentinel, stays first
    if old.get("blank"):
        out.append(old["blank"].pop(0)[1])
    for e in db.entries:
        t = from_modeldb(e)
        mine = old.get(e.name.lower()) or []
        o, span = mine.pop(0) if mine else (None, "")
        if rome:
            # a new entry takes what the text form cannot say from the one it was made of
            like = span or next((s for x, s in zip(parse(old_text), spans) if x.lods == t.lods), "")
            block = rome_fit(like, t)
            if block != span or fresh.intersection(x.lower() for x in e.mesh_files() + e.texture_files()):
                block = _rome.repath(block, mod, fresh)
            if o is None:
                out[-1] = out[-1].rstrip("\r\n") + nl + nl
                block = block.rstrip("\r\n") + nl
            out.append(block)
            continue
        if o is not None and render(o) == render(t):
            out.append(span)
            continue
        block = render(t)
        if o is not None:
            # the name as the file spells it (Mount_Eastern_Armoured_Horse2)
            spelt = span.split(None, 2)[1]
            block = re.sub(r"^(type\s+)\S+", lambda x: x.group(1) + spelt, block)
        if out[-1] and not out[-1].endswith(nl + nl):
            out[-1] = out[-1].rstrip("\r\n") + nl + nl
        out.append(kb.to_newline(block, nl) + nl)
    return "".join(out)


#: what stands in for the lines of a Rome entry that has none: every one of the 446 models of
#: Rome and Barbarian Invasion says the first, and 377 of them the second.
_ROME_NEW = "type\t\t\t\tx\nskeleton\t\t\tx\nindiv_range\t\t\t40\nmodel_tri\t\t\t400, 0.5f, 0.5f, 0.5f\n"
_ROME_VALUE = re.compile(r"^(\s*\S+[ \t]+)([^;]*?)(\s*(?:;.*)?)$")
_ROME_KIND = {"model_flexi": "lod", "model_flexi_m": "lod", "model_flexi_c": "lod", "skeleton": "skeleton",
              **{k: "skeleton" for k in MOUNT_KEYS}}


def rome_fit(span: str, e: mdb.ModelEntry) -> str:
    """An entry's own lines (``span``; none for a new one) saying what ``e`` says, every value
    ``e`` leaves alone, every other line and every comment as they were. ``e`` has the text's
    distances."""
    from . import keyblock as kb
    nl = kb.newline_of(span) if span else "\r\n"
    lines = kb.to_newline(span or _ROME_NEW, "\n").split("\n")
    was = parse("\n".join(lines))[0]
    rows: List[list] = []                       # [kind, its line], and the ones of a kind in order
    of: Dict[str, List[list]] = {k: [] for k in ("type", "scale", "skeleton", "lod", "texture", "model_sprite", "model_tri")}
    for line in lines:
        key = (line.split(";", 1)[0].split(None, 1) or [""])[0].lower()
        rows.append([_ROME_KIND.get(key, key), line])
        if rows[-1][0] in of:
            of[rows[-1][0]].append(rows[-1])
    where = lambda row: next(i for i, r in enumerate(rows) if r is row)                            # noqa: E731

    def put(row, value: str) -> None:
        row[1] = _ROME_VALUE.sub(lambda m: m.group(1) + value + m.group(3), row[1])

    def add(kind: str, line: str, after=(), before=()) -> None:
        spot = next((where(of[k][-1]) + 1 for k in after if of[k]), None)
        spot = next((where(of[k][0]) for k in before if of[k]), len(rows)) if spot is None else spot
        rows.insert(spot, [kind, line])
        of[kind].append(rows[spot])

    def drop(row) -> None:
        del rows[where(row)]
        of[row[0]] = [r for r in of[row[0]] if r is not row]

    def at(path: str) -> str:
        return "data/" + (path[:-4] if path.lower().endswith(".tga.dds") else path)

    same = lambda a, b: at(a or "").lower() == at(b or "").lower()                                 # noqa: E731
    if e.name.lower() != was.name:
        put(of["type"][0], e.name)
    if abs(e.scale - was.scale) > 1e-6:
        if of["scale"]:
            put(of["scale"][0], _num(e.scale))
        else:
            add("scale", f"scale\t\t\t\t{_num(e.scale)}", ["skeleton"])
    for i, a in enumerate(e.animations):
        names = ", ".join(s for s in (a.primary_skeleton, a.secondary_skeleton) if s)
        if i >= len(was.animations):
            add("skeleton", f"skeleton_{a.mount_type or 'horse'}\t\t{names}", ["skeleton"])
        elif (a.primary_skeleton, a.secondary_skeleton) != (was.animations[i].primary_skeleton, was.animations[i].secondary_skeleton):
            put(of["skeleton"][i], names)

    far = lambda i, d: "max" if i == len(e.lods) - 1 or d >= ROME_MAX - 1 else _num(round(d, 1))    # noqa: E731
    old_lods = list(of["lod"])
    for i, (m, d) in enumerate(e.lods):
        if i >= len(old_lods):
            add("lod", f"model_flexi\t\t\t{at(m)}, {far(i, d)}", ["lod"], ["model_sprite", "model_tri"])
        elif not same(m, was.lods[i][0]) or abs(d - was.lods[i][1]) > 0.05 or (i == len(e.lods) - 1) != (i == len(was.lods) - 1):
            put(old_lods[i], f"{at(m)}, {far(i, d)}")
    for row in old_lods[len(e.lods):]:
        drop(row)

    now: Dict[str, mdb.Texture] = {}
    twice: Dict[str, List[mdb.Texture]] = {}         # Rome's own royal cavalry lists two factions twice
    for t in e.main_textures:
        now.setdefault(t.faction.lower(), t)
        twice.setdefault(t.faction.lower(), []).append(t)
    for row, t in zip(list(of["texture"]), was.main_textures):
        n = twice[t.faction].pop(0) if twice.get(t.faction) else None
        if n is None:
            drop(row)
        elif not same(n.texture, t.texture):
            put(row, (f"{n.faction}, " if n.faction else "") + at(n.texture))
    had = {t.faction for t in was.main_textures}
    every = now.get("")
    for f, t in now.items():
        # a sheet for every faction needs no line for one that wears the same
        if f not in had and not (f and every and same(t.texture, every.texture)):
            add("texture", f"texture\t\t\t\t{t.faction + ', ' if f else ''}{at(t.texture)}", ["texture"], ["lod", "model_sprite", "model_tri"])

    # a sprite's line is touched only when the faction's own sprite is another than it was
    lines_of, distance = {}, "60.0"
    for row in of["model_sprite"]:
        v = _vals(_ROME_VALUE.sub(lambda m: m.group(2), row[1]))
        distance = v[-2] if len(v) > 1 else distance
        lines_of[v[0].lower() if len(v) > 2 else ""] = (row, v)
    before = {t.faction: t.sprite for t in reversed(was.main_textures)}
    for f in before:
        if f and f not in now and f in lines_of:
            drop(lines_of.pop(f)[0])
    shared = _rome_path(lines_of[""][1][-1]) if "" in lines_of else ""
    for f, t in now.items():
        if not t.sprite or same(t.sprite, before.get(f, shared)):
            continue
        if f in lines_of:
            put(lines_of[f][0], ", ".join(lines_of[f][1][:-1] + [at(t.sprite)]))
        else:
            add("model_sprite", f"model_sprite\t\t{t.faction + ', ' if f else ''}{distance}, {at(t.sprite)}", ["model_sprite", "lod"], ["model_tri"])
    return kb.to_newline("\n".join(r[1] for r in rows), nl)


def rome_append(text: str, entries: List[tuple], mod, coming=()) -> str:
    """``mod``'s file with entries added at the end: ``(the entry's own lines or "", the
    entry)``, in ``.modeldb`` distances. The lines come from another mod and may end in the
    banner of the entry that stood after them; ``coming`` are the files they bring."""
    from . import keyblock as kb, rome
    nl = kb.newline_of(text)
    clean = lambda s: re.sub(r"(?:[ \t]*(?:;[^\n]*)?\n)+$", "\n", kb.to_newline(s, "\n"))          # noqa: E731
    blocks = [kb.to_newline(rome.repath(rome_fit(clean(span), from_modeldb(e)), mod, coming), nl).rstrip("\r\n") for span, e in entries]
    return text.rstrip("\r\n") + nl + nl + (nl + nl).join(blocks) + nl


def append(text: str, entries: List[mdb.ModelEntry]) -> str:
    """The file with these entries added at the end, a blank line before each,
    in its own line endings. An entry is in ``.modeldb`` distances."""
    nl = "\r\n" if "\r\n" in text else "\n"
    blocks = [render(from_modeldb(e)).replace("\r\n", nl) for e in entries]
    body = text.rstrip("\r\n")
    return body + nl + nl + (nl).join(blocks)


# ---------------------------------------------------------------------------
# a .modeldb mod turned into a text-models one (M2EX's own dumper does this
# from inside the running game; the .modeldb holds all of it already)

#: the two comment lines M2EX's dumper opens its file with
TEXT_HEAD = ("; descr_model_battle.txt - generated from battle_models.modelDB\r\n"
             "; This file defines battle model types, their meshes, textures, and skeletons.\r\n\r\n")
_CAPS_LINE = re.compile(r"^([ \t]*model_battle_source[ \t]+)(\S+)", re.M | re.I)


def text_from_db(db: mdb.ModelDb) -> str:
    """Every model of a ``.modeldb`` as ``descr_model_battle.txt``, as M2EX's
    dumper writes it: its two comment lines, the models in order, a blank
    line between, CRLF. The `blank` sentinel is not a model and is left out,
    as the dumper leaves it out."""
    blocks = [render(from_modeldb(e)).rstrip("\r\n") for e in db.entries if e.name != "blank"]
    return TEXT_HEAD + "\r\n\r\n".join(blocks) + "\r\n"


def caps_with_text(text: str, key: str = "model_battle_source") -> str:
    """``descr_caps_ex.txt`` saying ``<key> text`` (``model_battle_source``,
    or ``vegetation_source`` for vegtext.py): every live line of it set to
    ``text``, or the line added at the end when there is none. Comments and
    every other line as they were."""
    from . import keyblock as kb
    line_re = _CAPS_LINE if key == "model_battle_source" else \
        re.compile(r"^([ \t]*" + re.escape(key) + r"[ \t]+)(\S+)", re.I)
    nl = kb.newline_of(text) if text else "\r\n"
    out, n = [], 0
    for line in kb.to_newline(text, "\n").split("\n"):
        live = line.split(";", 1)[0]
        m = line_re.match(live)
        if m:
            n += 1
            line = m.group(1) + "text" + line[m.end():]
        out.append(line)
    body = "\n".join(out)
    if not n:
        body = body.rstrip("\n") + ("\n" if body.strip() else "") + key + " text\n"
    return kb.to_newline(body, nl)


def convert(mod) -> dict:
    """Write ``descr_model_battle.txt`` from the mod's ``battle_models.modeldb``
    and switch its ``descr_caps_ex.txt`` to it, both backed up and one Undo.
    The ``.modeldb`` is left where it is: switching back is the caps line."""
    import shutil
    import time
    from . import config
    from . import keyblock as kb
    from .logutil import file_op, log
    from . import i18n as _i18n
    data = Path(mod.data)
    if reads_text(mod) and text_path(mod).is_file():
        raise ValueError(_i18n.msg("eng.modeltext.already_text",
                                   "{name} already reads its battle models from {rel}", name=mod.name, rel=TEXT_REL))
    src = data / MODELDB_REL
    if not src.is_file():
        raise ValueError(_i18n.msg("eng.modeltext.no_modeldb",
                                   "{name} has no data/{rel} of its own to convert", name=mod.name, rel=MODELDB_REL))
    db = mdb.parse_file(src)
    text = text_from_db(db)
    caps = data / CAPS_REL
    caps_text = caps_with_text(kb.read_text(caps, ENCODING) if caps.is_file() else "")
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": []}
    for rel, body in ((TEXT_REL, text), (CAPS_REL, caps_text)):
        target = data / rel
        if target.exists():
            bpath = backup_root / "data" / rel
            bpath.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, bpath)
            manifest["backed_up"].append(rel)
            file_op("BACKUP", target, f"-> {bpath}")
        else:
            manifest["created"].append(rel)
        kb.write_text(target, body, ENCODING)
        file_op("WRITE", target, f"{ENCODING}, {len(body)} chars")
    models = sum(1 for e in db.entries if e.name != "blank")
    rec = {"id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"), "mode": "bmdb",
           "action": "battle models to descr_model_battle.txt",
           "source": mod.name, "source_root": str(mod.root), "dest": mod.name, "dest_root": str(mod.root),
           "unit_type": "", "resolved_type": "", "options": {}, "applied": True, "undone": False, "note": "",
           "summary": _i18n.msgN("eng.modeltext.converted", models,
                                 "{count} battle model written to {text}; {caps} says model_battle_source text",
                                 "{count} battle models written to {text}; {caps} says model_battle_source text",
                                 text=TEXT_REL, caps=CAPS_REL),
           "warnings": [], "manifest": manifest, "backup_root": str(backup_root)}
    config.append_log(rec)
    log.info("MODELS %s: %d battle models to %s, id=%s", mod.name, models, TEXT_REL, tid)
    if hasattr(mod, "drop_caches"):
        mod.drop_caches()
    return {"id": tid, "models": models, "record": rec}
