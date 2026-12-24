"""``descr_mount.txt``, edited (Phase 143c).

The game reads a mount block line by line in one fixed order that depends on
the mount's class, and passes over the whole file at the first line that is not
the one it wants. So the block is held as :data:`ORDER` says it: a value that
changes is rewritten on its own line, a new line goes where the order puts it,
and a line the class does not have goes when the class changes. Everything else
- comments, blank lines, the column the values stand in - stays as it is.

M2EX's own: a ``models { skeleton <entry> ... }`` pool in the ``model`` line's
place, ``clamp_riders``, ``driver_offset`` and ``general_offset``, and up to 127
men on an elephant where the original game stops at 15.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import edu as edu_mod
from . import eop, mounts
from . import i18n as _i18n
from . import keyblock as kb
from .keyblock import finding

REL = "descr_mount.txt"
CLASSES = ("horse", "camel", "elephant", "chariot", "scorpion_cart")
CARTS = ("chariot", "scorpion_cart")

#: what a value is: how many numbers, or a word, a path, an entry of the modeldb
NUM, VEC2, VEC3, INT, WORD, ENTRY, TEXT, FLAG = (
    "number", "vec2", "vec3", "int", "word", "entry", "text", "flag")

#: ``(key, kind, required, M2EX's own)`` in the order the game reads them.
_HEAD = (("radius", NUM, True, False), ("x_radius", NUM, False, False))
_BODY = (("height", NUM, True, False), ("mass", NUM, True, False),
         ("banner_height", NUM, True, False), ("bouyancy_offset", NUM, True, False),
         ("water_trail_effect", WORD, False, False), ("clamp_riders", FLAG, False, True))
_RIDDEN = (("model", ENTRY, True, False),) + _HEAD + (("y_offset", NUM, False, False),) + _BODY
_HORSE = _RIDDEN + (("root_node_height", NUM, True, False), ("rider_offset", VEC3, True, False))
_CREW = (("driver_offset", TEXT, False, True), ("general_offset", VEC3, False, True),
         ("riders", INT, True, False), ("rider_offset", VEC3, True, False))
_CART = _HEAD + _BODY + (
    ("axle_width", NUM, True, False), ("wheel_radius", NUM, True, False),
    ("pivot_offset", VEC3, True, False), ("pole_length", NUM, True, False),
    ("pole_pivot", VEC3, True, False), ("pole_connect", NUM, True, False),
    ("harness_connect", NUM, True, False), ("attack_delay", NUM, False, False),
    ("scythe_radius", NUM, False, False), ("revs_per_attack", NUM, False, False),
    ("horse_type", TEXT, True, False), ("horses", INT, True, False),
    ("horse_offset", VEC2, True, False), _CREW[0], _CREW[2], _CREW[3],
    ("texture", TEXT, False, False), ("lods", INT, True, False), ("lod", TEXT, True, False))
ORDER: Dict[str, Tuple] = {
    "horse": _HORSE, "camel": _HORSE,
    "elephant": _RIDDEN + (
        ("root_node_height", NUM, True, False), ("attack_delay", NUM, True, False),
        ("dead_radius", NUM, True, False), ("tusk_z", NUM, True, False),
        ("tusk_radius", NUM, True, False)) + _CREW,
    "chariot": _CART,
    "scorpion_cart": _CART + (
        ("scorpion_offset", VEC3, True, False), ("scorpion_height", NUM, True, False),
        ("scorpion_forward_length", NUM, True, False), ("scorpion_reload_ticks", INT, True, False)),
}
#: lines there is one of per man, horse, level or faction, and the line that
#: says how many (None: as many as there are)
ROWS = {"rider_offset": "riders", "horse_offset": "horses", "lod": "lods", "texture": None}
KNOWN = {k for spec in ORDER.values() for k, *_ in spec} | {"type", "class", "models"}
_SIZE = {NUM: 1, VEC2: 2, VEC3: 3}
MAX_POOL = 255
MAX_CART = {"riders": 4, "horses": 2, "lods": 5}
#: men on an elephant: the original game's, and M2EX's
MAX_RIDERS = (15, 127)
_NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)")


@dataclass
class Item:
    """One line of a block (a pool: its lines), by the key it opens on."""
    key: str
    value: str
    start: int
    end: int                               # exclusive


@dataclass
class Spec:
    """A mount as the form holds it."""
    type: str = ""
    cls: str = ""
    fields: Dict[str, str] = field(default_factory=dict)
    rows: Dict[str, List[str]] = field(default_factory=dict)
    pool: Optional[dict] = None            # {"skeleton": entry, "ids": [entry]}
    #: known keys in the order the block writes them
    seen: List[str] = field(default_factory=list)

    def payload(self) -> dict:
        return {"type": self.type, "class": self.cls, "fields": dict(self.fields),
                "rows": {k: list(v) for k, v in self.rows.items()},
                "pool": dict(self.pool) if self.pool else None}


def _items(lines: List[str]) -> List[Item]:
    out: List[Item] = []
    i = 0
    while i < len(lines):
        key, value = kb.line_kv(lines[i])
        if not key:
            i += 1
            continue
        end = i + 1
        if key.lower() == "models":
            while end < len(lines) and "}" not in kb.code_of(lines[end]):
                end += 1
            end = min(end + 1, len(lines))
        out.append(Item(key.lower(), value, i, end))
        i = end
    return out


def read(raw: str) -> Spec:
    s = Spec()
    for it in _items(raw.splitlines()):
        if it.key in KNOWN:
            s.seen.append(it.key)
        if it.key == "type" and not s.type:
            s.type = it.value
        elif it.key == "class" and not s.cls:
            s.cls = it.value.lower()
        elif it.key == "models":
            m = mounts._parse_block(raw)
            s.pool = {"skeleton": m.model, "ids": list(m.pool)}
        elif it.key in ROWS:
            s.rows.setdefault(it.key, []).append(it.value)
        elif it.key in KNOWN:
            # a bare clamp_riders is on
            s.fields.setdefault(it.key, it.value or ("true" if it.key == "clamp_riders" else ""))
    return s


def _words(value: str) -> List[str]:
    return [w for w in re.split(r"[\s,]+", str(value or "").strip().lower()) if w]


def _target(s: Spec) -> List[Tuple[str, str]]:
    """``(key, value)`` of every line the block should have, in order."""
    out = [("type", s.type), ("class", s.cls)]
    for key, *_ in ORDER.get(s.cls, ()):
        if key == "model" and s.pool:
            out.append(("models", ""))
        elif key in ROWS:
            out += [(key, v) for v in s.rows.get(key, []) if str(v).strip()]
        elif str(s.fields.get(key, "") or "").strip():
            out.append((key, str(s.fields[key]).strip()))
    return out


def _pool_lines(pool: dict, nl: str) -> List[str]:
    ids = list(pool["ids"])
    return ([f"models{nl}", f"{{{nl}", f"\tskeleton\t{pool['skeleton']}{nl}"]
            + [f"\t{' '.join(ids[i:i + 8])}{nl}" for i in range(0, len(ids), 8)] + [f"}}{nl}"])


def render(raw: str, s: Spec) -> str:
    """``raw`` saying ``s``, with every line that already did left as it is."""
    lines = raw.splitlines(keepends=True)
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += kb.newline_of(raw)
    nl = kb.newline_of(raw)
    items = _items(lines)
    was = read(raw)
    by: Dict[str, List[Item]] = {}
    for it in items:
        by.setdefault(it.key, []).append(it)
    column = max((kb.value_column(lines[it.start], it.key) for it in items
                  if it.value and it.key != "models"), default=20)
    rewrites: Dict[int, List[str]] = {}
    inserts: Dict[int, List[str]] = {}
    kept = set()
    at = 0
    for key, value in _target(s):
        old = by.get(key)
        if old:
            it = old.pop(0)
            kept.add(it.start)
            at = max(at, it.end)
            if key == "models":
                if s.pool != was.pool:
                    rewrites[it.start] = _pool_lines(s.pool, nl)
            elif _words(value) != _words(it.value) and not (
                    key == "clamp_riders" and not it.value and value.lower() == "true"):
                body = lines[it.start].rstrip("\r\n")
                rewrites[it.start] = [
                    (kb.sub_value(body, _as_written(body), value) if it.value
                     else f"{body} {value}") + lines[it.start][len(body):]]
            continue
        inserts.setdefault(at, []).extend(
            _pool_lines(s.pool, nl) if key == "models"
            else [kb.pad_to_column(key, "", column) + value + nl])
    out: List[str] = []
    gone = {it.start for it in items if it.key in KNOWN and it.start not in kept}
    span = {it.start: it.end for it in items}
    i = 0
    while i <= len(lines):
        out += inserts.get(i, [])
        if i == len(lines):
            break
        if i in gone or i in rewrites:
            out += rewrites.get(i, [])
            for j in range(i + 1, span[i]):
                out += inserts.get(j, [])
            i = span[i]
            continue
        out.append(lines[i])
        i += 1
    return "".join(out)


def _as_written(line: str) -> str:
    return line.split(None, 1)[0]


# ---------------------------------------------------------------------------
# checking


def _numbers(value: str, n: int) -> bool:
    w = _words(value)
    return len(w) == n and all(_NUMBER.fullmatch(x) for x in w)


def check(s: Spec, m2ex: bool, entries=None, types=None) -> List[dict]:
    """Everything wrong with one mount. ``entries`` are the modeldb's names and
    ``types`` the file's mounts, both lower case; None: not checked."""
    out: List[dict] = []
    add = lambda code, sev, msg, key="": out.append(finding(code, sev, msg, key, 0))  # noqa: E731
    who = s.type or "?"
    if s.cls not in ORDER:
        add("class", "fatal", _i18n.msg(
            "eng.mountedit.no_such_class", "{who}: {cls} is not a class of mount. The game has {classes}",
            who=who, cls=repr(s.cls or "(nothing)"), classes=", ".join(CLASSES)), "class")
        return out
    spec = ORDER[s.cls]
    have = lambda k: bool(s.rows.get(k)) if k in ROWS else bool(str(s.fields.get(k, "") or "").strip())  # noqa: E731
    for key, kind, required, own in spec:
        if key == "model" and s.pool:
            continue
        if not have(key):
            if required:
                add("missing", "fatal", _i18n.msg(
                    "eng.mountedit.line_missing",
                    "{who}: a {cls} needs a `{key}` line. Without it the game stops reading the file there",
                    who=who, cls=s.cls, key=key), key)
            continue
        if own and not m2ex:
            add("m2ex", "warn", _only_m2ex(who, key), key)
        for v in (s.rows[key] if key in ROWS else [s.fields[key]]):
            if kind in _SIZE and not _numbers(v, _SIZE[kind]):
                add("number", "fatal", _i18n.msgN(
                    "eng.mountedit.not_numbers", _SIZE[kind],
                    "{who}: {key} says {value}, and it is one number",
                    "{who}: {key} says {value}, and it is {count} numbers",
                    who=who, key=key, value=repr(v)), key)
            elif kind == INT and not kb.is_int(v):
                add("number", "fatal", _i18n.msg(
                    "eng.mountedit.not_a_whole_number", "{who}: {key} says {value}, and it is a whole number",
                    who=who, key=key, value=repr(v)), key)
            elif key == "driver_offset" and not _driver_ok(v):
                add("driver", "fatal", _i18n.msg(
                    "eng.mountedit.driver_reads_as",
                    "{who}: driver_offset is three numbers, then nothing, `model <entry>` or `model null`",
                    who=who), key)
    if have("x_radius") != have("y_offset") and s.cls not in CARTS:
        add("ellipse", "fatal", _i18n.msg(
            "eng.mountedit.ellipse_needs_both",
            "{who}: x_radius and y_offset go together, one after the other", who=who), "x_radius")
    if s.cls in CARTS and len({have(k) for k in ("attack_delay", "scythe_radius", "revs_per_attack")}) > 1:
        add("scythes", "fatal", _i18n.msg(
            "eng.mountedit.scythes_need_all",
            "{who}: a cart with scythes has attack_delay, scythe_radius and revs_per_attack, all three",
            who=who), "attack_delay")
    for key, count in ROWS.items():
        n = s.fields.get(count or "", "")
        if not count or key not in {k for k, *_ in spec} or count not in {k for k, *_ in spec} \
                or not kb.is_int(n):
            continue
        got = len(s.rows.get(key, []))
        if got != int(n):
            add("count", "fatal", _i18n.msg(
                "eng.mountedit.rows_do_not_match",
                "{who}: {count} says {n} and there are {got} {key} line(s). The game reads exactly that many",
                who=who, count=count, n=n, got=got, key=key), key)
        top = MAX_RIDERS[bool(m2ex)] if s.cls == "elephant" else MAX_CART.get(count, 0)
        driver = str(s.fields.get("driver_offset", "") or "")
        if count == "riders" and driver and _words(driver)[-1:] not in (["null"], ["undefined"]):
            top -= 1                        # the driver takes a man's place
        if top and not 1 <= int(n) <= top:
            add("limit", "fatal", _i18n.msg(
                "eng.mountedit.over_the_limit", "{who}: {count} is {n}, and the game takes 1 to {top}",
                who=who, count=count, n=n, top=top), count)
    if s.cls in ("horse", "camel") and len(s.rows.get("rider_offset", [])) > 1:
        add("count", "fatal", _i18n.msg(
            "eng.mountedit.one_rider", "{who}: a {cls} carries one man, so it has one rider_offset",
            who=who, cls=s.cls), "rider_offset")
    if s.pool is not None:
        if not m2ex:
            add("m2ex", "warn", _only_m2ex(who, "models"), "models")
        if not s.pool.get("skeleton") or not s.pool.get("ids"):
            add("pool", "fatal", _i18n.msg(
                "eng.mountedit.pool_needs_both",
                "{who}: a pool needs the entry whose skeleton it moves by, and at least one entry to show",
                who=who), "models")
        if len(s.pool.get("ids") or ()) > MAX_POOL:
            add("pool", "fatal", _i18n.msg(
                "eng.mountedit.pool_too_long", "{who}: {n} entries in the pool, and the game takes {top}",
                who=who, n=len(s.pool["ids"]), top=MAX_POOL), "models")
    order = ["type", "class"] + ["models" if k == "model" and s.pool else k for k, *_ in spec]
    ranks = [order.index(k) for k in s.seen if k in order]
    # a driver's seat may stand on either side of the general's
    swap = {order.index(k) for k in ("driver_offset", "general_offset") if k in order}
    if any(b < a and not {a, b} <= swap for a, b in zip(ranks, ranks[1:])):
        add("order", "fatal", _i18n.msg(
            "eng.mountedit.out_of_order",
            "{who}: its lines are not in the order the game reads them: {order}",
            who=who, order=", ".join(k for k in order if k in s.seen)), "type")
    if entries is not None:
        lost = [e for e in entries_of(s) if e.lower() not in entries]
        if lost:
            add("entry", "warn", _i18n.msg(
                "eng.mountedit.not_in_the_modeldb", "{who}: not in this mod's model entries: {names}",
                who=who, names=", ".join(lost[:4]) + ("…" if len(lost) > 4 else "")), "model")
    horse = str(s.fields.get("horse_type", "") or "").strip()
    if types is not None and s.cls in CARTS and horse and horse.lower() not in types:
        add("horse", "fatal", _i18n.msg(
            "eng.mountedit.no_such_horse", "{who}: horse_type {horse} is not a mount written above it",
            who=who, horse=horse), "horse_type")
    out.sort(key=lambda f: not f["fatal"])
    return out


def _only_m2ex(who: str, key: str) -> str:
    return _i18n.msg("eng.mountedit.only_m2ex",
                     "{who}: only M2EX reads `{key}`, and this mod is not marked as running on it. "
                     "If it does, tick that on its Home card", who=who, key=key)


def _driver_ok(value: str) -> bool:
    w = _words(value)
    return len(w) in (3, 5) and all(_NUMBER.fullmatch(x) for x in w[:3]) \
        and (len(w) == 3 or w[3] == "model")


def entries_of(s: Spec) -> List[str]:
    """Every modeldb entry the mount names."""
    got = [s.pool["skeleton"], *s.pool["ids"]] if s.pool else [s.fields.get("model", "")]
    w = str(s.fields.get("driver_offset", "") or "").replace(",", " ").split()
    if len(w) == 5 and w[4].lower() not in ("null", "undefined"):
        got.append(w[4])
    return list(dict.fromkeys(e.strip() for e in got if e and e.strip()))


# ---------------------------------------------------------------------------
# the page


def _known(mod):
    """The mod's model entries by name, or None when it has none to read: a mod
    that leaves them to the base game still has its mounts."""
    from .mod import ModDataError
    try:
        return mod.model_view.by_name()
    except ModDataError:
        return None


def _owners(mod) -> Dict[str, List[str]]:
    """``mount -> the factions whose units ride it``, lower case. A mercenary
    wears the ``merc`` skin whoever hires him, so his owners do not count."""
    from . import edit
    slots = set(edit.mod_faction_slots(mod))
    out: Dict[str, List[str]] = {}
    for u in mod.edu.units:
        if u.mount and not u.mercenary_unit:
            got = out.setdefault(u.mount.lower(), [])
            got += [f for f in dict.fromkeys(x.lower() for x in u.ownership)
                    if f not in got and (not slots or f in slots)]
    return out


def _skinless(s: Spec, known, owners: List[str]) -> List[dict]:
    """The pool's entries with no skin for a faction that rides them. The game
    falls back on no other skin, ``slave`` and ``merc`` included (seen in M2EX)."""
    short = []
    for name in dict.fromkeys((s.pool or {}).get("ids") or ()):
        e = (known or {}).get(name.lower())
        have = {t.faction.lower() for t in e.main_textures} if e else set()
        lost = [f for f in owners if f not in have] if have else []
        if lost:
            short.append(f"{name} ({', '.join(lost[:4])}{'…' if len(lost) > 4 else ''})")
    if not short:
        return []
    return [finding("skin", "warn", _i18n.msg(
        "eng.mountedit.pool_without_skin",
        "{who}: no skin for a faction that rides it, so its men sit on nothing: {names}",
        who=s.type, names=", ".join(short[:4]) + ("…" if len(short) > 4 else "")), "models", 0)]


def overview(mod) -> dict:
    """Every mount, its values, who rides it and what is wrong with it."""
    from . import animpack
    mf = mod.mount_file
    m2ex = bool(getattr(mod, "m2ex", False))
    known = _known(mod)
    db = known or {}
    riders: Dict[str, List[str]] = {}
    for u in mod.edu.units:
        if u.mount:
            riders.setdefault(u.mount.lower(), []).append(u.type)
    owners = _owners(mod)
    packs, _whose = animpack.packs_for(mod.data)
    rest: Dict[str, List[float]] = {}

    def root_of(skeleton: str) -> List[float]:
        """Where the bone the seats are measured from stands at rest."""
        if skeleton not in rest:
            sk = packs.skeleton(skeleton) if packs and skeleton else None
            # the pack's first bone is the root, scaled as the skeleton is
            rest[skeleton] = [v / (sk.scale or 1.0) for v in sk.bones[0].pos] if sk and sk.bones \
                else [0.0, 0.0, 0.0]
        return rest[skeleton]

    rows, above = [], set()
    line = mf.preamble.count("\n") + 1
    for m in mf.mounts:
        s = read(m.raw)
        # what the viewer draws: the first of the pool there is, else the model
        show = next((db[e.lower()] for e in (m.pool or []) + [m.model] if e and e.lower() in db), None)
        rig = db.get((m.model or "").lower()) or show
        skel = next((a.primary_skeleton for a in rig.animations if a.primary_skeleton), "") if rig else ""
        rows.append({**s.payload(), "line": line, "entry": show.name if show else "",
                     "skeleton": skel, "root": root_of(skel),
                     "units": riders.get(m.type.lower(), []),
                     "findings": check(s, m2ex, known, above)
                     + _skinless(s, known, owners.get(m.type.lower(), []))})
        above.add(m.type.lower())
        line += m.raw.count("\n")
    return {"mod": mod.name, "file": REL, "m2ex": m2ex, "mounts": rows,
            "has_file": mod.game_or(mod.descr_mount_path).is_file(),
            "sig": kb.sig(mf.to_text()), "classes": list(CLASSES), "order": {
                c: [{"key": k, "kind": kind, "required": r, "m2ex": own, "rows": k in ROWS}
                    for k, kind, r, own in spec] for c, spec in ORDER.items()},
            "entries": sorted(e.name for e in db.values()),
            "trails": sorted({r["fields"].get("water_trail_effect", "") for r in rows} - {""})}


# ---------------------------------------------------------------------------
# the save


def _spec(body: dict, name: str) -> Spec:
    pool = body.get("pool")
    if pool is not None:
        pool = {"skeleton": str(pool.get("skeleton") or "").strip(),
                "ids": [str(i).strip() for i in pool.get("ids") or () if str(i).strip()]}
    return Spec(type=name, cls=str(body.get("class") or "").strip().lower(),
                fields={str(k): str(v if v is not None else "").strip()
                        for k, v in (body.get("fields") or {}).items()},
                rows={str(k): [str(x).strip() for x in v if str(x).strip()]
                      for k, v in (body.get("rows") or {}).items()}, pool=pool)


def plan(mod, body: dict):
    """What one save writes, as an :class:`edit.EditPlan`.

    ``action`` is ``edit`` (with ``name`` other than ``mount``: a rename too),
    ``new`` (a copy of ``mount`` called ``name``) or ``delete``.
    """
    from . import edit
    action = str(body.get("action") or "edit")
    mf = mod.mount_file
    want = str(body.get("mount") or "").strip()
    name = " ".join(str(body.get("name") or want).split())
    p = edit.EditPlan(mod=mod, unit_type="", request=edit.EditRequest(unit="", delete=action == "delete"),
                      label=f"{REL}: {action} '{name}'", resolved_type=name)
    if body.get("sig") and body["sig"] != kb.sig(mf.to_text()):
        p.errors.append(_i18n.msg("eng.mountedit.changed_on_disk",
                                  "{rel} changed since it was read. Open it again", rel=REL))
        return p
    src = mf.get(want)
    if src is None:
        p.errors.append(_i18n.msg("eng.mountedit.no_such_mount", "{mod} has no mount {mount}",
                                  mod=mod.name, mount=want))
        return p
    m2ex = bool(getattr(mod, "m2ex", False))
    low = src.type.lower()
    if action == "delete":
        return _plan_delete(mod, p, src)
    if not name or ";" in name or "," in name:
        p.errors.append(_i18n.msg("eng.mountedit.name_needed",
                                  "a mount needs a name, with no comma or semicolon in it"))
        return p
    other = mf.get(name)
    if other is not None and (action == "new" or other is not src):
        p.errors.append(_i18n.msg("eng.mountedit.name_taken", "{mod} already has a mount {mount}",
                                  mod=mod.name, mount=name))
        return p
    before, spec = read(src.raw), _spec(body, name)
    raw = render(src.raw, spec)
    after = read(raw)
    if raw == src.raw and action != "new":
        p.errors.append(_i18n.msg("eng.mountedit.nothing_to_change", "nothing to change"))
        return p
    at = mf.mounts.index(src)
    above = {m.type.lower() for m in (mf.mounts if action == "new" else mf.mounts[:at])}
    known = _known(mod)
    found = check(after, m2ex, known, above)
    if action != "new":
        found += _skinless(after, known, _owners(mod).get(low, []))
    was = {f["message"].replace(before.type, name) for f in check(before, m2ex)}
    if not m2ex:
        # one that is there already is said; one put there now is refused
        p.errors += [f["message"] for f in found if f["code"] == "m2ex" and (
            action == "new" or f["key"] not in before.seen)]
    p.errors += [f["message"] for f in found if f["fatal"]]
    p.warnings += [f["message"] for f in found if not f["fatal"] and f["message"] not in was]
    if p.errors:
        return p
    p.changes += _described(before, after)
    if action == "new":
        text = mf.to_text()
        nl = kb.newline_of(text)
        gap = "" if text.endswith(nl * 2) else nl if text.endswith("\n") else nl * 2
        p.mount_text = text + gap + raw
        p.changes.insert(0, f"new mount '{name}', a copy of '{src.type}'")
        return p
    raws = [m.raw for m in mf.mounts]
    raws[at] = raw
    if name != src.type:
        _plan_rename(mod, p, src.type, name, raws, at)
    p.mount_text = mf.preamble + "".join(raws)
    riders = [u.type for u in mod.edu.units if (u.mount or "").lower() == low]
    if riders and not p.edu_text:
        p.warnings.append(_i18n.msgN("eng.mountedit.ridden_by", len(riders),
                                     "{count} unit rides it: {names}", "{count} units ride it: {names}",
                                     names=", ".join(riders[:6]) + ("…" if len(riders) > 6 else "")))
    return p


def _described(before: Spec, after: Spec) -> List[str]:
    out = []
    if before.cls != after.cls:
        out.append(f"class: {before.cls or '(none)'} -> {after.cls}")
    for k in dict.fromkeys([*before.fields, *after.fields]):
        a, b = before.fields.get(k, ""), after.fields.get(k, "")
        if _words(a) != _words(b):
            out.append(f"{k}: {a or '(none)'} -> {b or '(none)'}")
    for k in dict.fromkeys([*before.rows, *after.rows]):
        a, b = before.rows.get(k, []), after.rows.get(k, [])
        if [_words(x) for x in a] != [_words(x) for x in b]:
            out.append(f"{k}: {len(a)} -> {len(b)} line(s)" if len(a) != len(b)
                       else f"{k}: " + ", ".join(f"#{i + 1} {x} -> {y}" for i, (x, y) in enumerate(zip(a, b))
                                                 if _words(x) != _words(y)))
    if before.pool != after.pool:
        out.append(f"model pool: {len((before.pool or {}).get('ids', []))} -> "
                   f"{len((after.pool or {}).get('ids', []))} entries")
    return out


def _plan_rename(mod, p, old: str, new: str, raws: List[str], mine: int) -> None:
    """The units that ride it and the carts it pulls take the new name."""
    from . import bmdb, edit
    low = old.lower()
    p.changes.insert(0, f"'{old}' renamed '{new}'")
    for i, raw in enumerate(raws):
        s = read(raw)
        if i != mine and s.fields.get("horse_type", "").lower() == low:
            s.fields["horse_type"] = new
            raws[i] = render(raw, s)
            p.changes.append(f"'{s.type}': horse_type {new}")
    blocks = {u.type: edu_mod.set_field(u.raw, "mount", new)
              for u in mod.edu.units if (u.mount or "").lower() == low}
    if blocks:
        edit._take_split(p, eop.compose(mod, eop.edited(mod.edu.units, blocks)))
        p.changes.append(f"{len(blocks)} unit(s) ride it by the new name: "
                         + ", ".join(list(blocks)[:4]) + ("…" if len(blocks) > 4 else ""))
    where = {k.lower(): v for k, v in bmdb._mount_mentions(mod).items()}.get(low)
    if where:
        p.warnings.append(_i18n.msg("eng.mountedit.named_elsewhere",
                                    "{file} names it too and is left as it is. Change it there by hand",
                                    file=where))


def _plan_delete(mod, p, src):
    from . import bmdb
    mf, low = mod.mount_file, src.type.lower()
    riders = [u.type for u in mod.edu.units if (u.mount or "").lower() == low]
    if riders:
        p.errors.append(_i18n.msgN("eng.mountedit.still_ridden", len(riders),
                                   "{count} unit rides it: {names}. Give it another mount first",
                                   "{count} units ride it: {names}. Give them another mount first",
                                   names=", ".join(riders[:6]) + ("…" if len(riders) > 6 else "")))
    pulls = [m.type for m in mf.mounts if m is not src
             and read(m.raw).fields.get("horse_type", "").lower() == low]
    if pulls:
        p.errors.append(_i18n.msg("eng.mountedit.still_pulls", "it pulls {names}", names=", ".join(pulls)))
    where = {k.lower(): v for k, v in bmdb._mount_mentions(mod).items()}.get(low)
    if where:
        p.errors.append(_i18n.msg("eng.mountedit.still_named", "{file} names it", file=where))
    if p.errors:
        return p
    p.mount_text = mf.preamble + "".join(m.raw for m in mf.mounts if m is not src)
    p.changes.append(f"mount '{src.type}' removed")
    return p


def payload(p) -> dict:
    return {"changes": list(p.changes), "warnings": list(p.warnings), "errors": list(p.errors),
            "files": [REL] * bool(p.mount_text) + ["export_descr_unit.txt"] * bool(p.edu_text),
            "ok": not p.errors and bool(p.mount_text)}


def apply(p) -> dict:
    from . import edit
    return edit.apply_edit(p)
