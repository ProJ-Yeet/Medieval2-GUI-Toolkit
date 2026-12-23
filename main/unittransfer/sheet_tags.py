"""Stats from tags: a unit's numbers added up from what it is (137).

A roster balanced by hand drifts: two units in the same mail end up four armour
apart because they were made a year apart. Here a unit is TAGGED (its armour, its
training, its people...), each tag is worth something in a TABLE, and the numbers are
the base man plus the rows that apply, with the reason beside each one.

It lives in Unit Sheets, on the sheet's own project, and stages ordinary sheet drafts:
the sheet's review, its apply and its Undo are the only way into the mod.

* **Facts** are read off the unit, not tagged: its weapon, what it fights as, its mount.
* **Guesses** fill what nobody picked: the pick every unit in the same body agrees on
  (:mod:`lookalike`), and the sheet's *Unit Race* for the people. A pick always wins.
* **The tables start from the mod itself** (:func:`fit`): what each tag is worth, by
  least squares over the units tagged so far. So the first preview moves the units
  that stand out, not all of them, and the numbers are then the user's to change.
* **Prices** follow the mod's own: what a man costs for how well he fights, fitted for
  foot, horse, melee and missile apart.
* **Back to the first values**: a unit's numbers before the first staging are kept.

What it never does: give a unit a weapon, a second weapon or a shield it has not got.

The idea of additive tables, reasons, prices off a fitted scale and an outlier list is
M2EX Total Mod's stat generator (``stat_generator/``, MIT); its tables are Stainless
Steel's and are not used.
"""
from __future__ import annotations

import copy
from collections import Counter
from typing import Dict, List, Optional, Tuple

from . import i18n as _i18n
from . import sheet_ops
from . import unit_sheets as sheets

STATS = ("attack", "charge", "sec_attack", "sec_charge", "armor", "defense", "shield", "morale")
PRICES = ("recruit_cost", "upkeep")
FACTS = ("Weapon", "Fights as", "Mount")
GROUPS = [["Armour", ["none", "leather", "chainmail", "scale", "lamellar", "half plate", "plate"]],
          ["Helmet", ["none", "cap", "half helmet", "full helmet"]],
          ["Training", ["levy", "militia", "professional", "veteran", "elite"]],
          ["Class", ["peasant", "citizen", "soldier", "noble"]],
          ["Homeland", ["plains", "hills", "mountains", "forest", "steppe", "desert", "coast"]],
          ["People", []]]
#: how hard a table row is held to 0 until enough units speak for it
_RIDGE = 1.0


def model_of(project: dict) -> dict:
    """The project's tag model, with the defaults of a new one."""
    m = project.get("tag_model") or {}
    return {"groups": copy.deepcopy(m.get("groups") or GROUPS), "tags": copy.deepcopy(m.get("tags") or {}),
            "guesses": copy.deepcopy(m.get("guesses") or {}), "base": dict(m.get("base") or {}),
            "tables": copy.deepcopy(m.get("tables") or {}), "first": copy.deepcopy(m.get("first") or {})}


def _bad() -> None:
    sheets.fail(_i18n.msg("eng.sheettags.bad_model", "the tags or their tables are not in a shape this reads"))


def validate(m: dict) -> dict:
    names = [g[0] for g in m["groups"] if isinstance(g, list) and len(g) == 2 and isinstance(g[1], list)]
    if len(names) != len(m["groups"]) or len(set(names)) != len(names) or set(names) & set(FACTS) \
            or not all(isinstance(x, str) and x.strip() for g in m["groups"] for x in [g[0], *g[1]]):
        _bad()
    for table in [m["base"], *(row for t in m["tables"].values() for row in t.values())]:
        for stat, n in table.items():
            if stat not in STATS:
                _bad()
            sheet_ops.number(n)
    return m


def facts(mod, unit) -> Dict[str, str]:
    sound = unit.stat_pri[8].strip().lower() if len(unit.stat_pri) > 8 else ""
    mount = mod.mount_def(unit.mount) if unit.mount else None
    return {"Weapon": sound or "none", "Fights as": unit.kind().replace("_", " ").lower() or "none",
            "Mount": ((mount.mount_class if mount else "") or "mounted").lower() if unit.mount else "on foot"}


def effective(m: dict, uid: str) -> Dict[str, Tuple[str, str]]:
    """``{group: (value, where from)}``: the pick, else the guess."""
    out = {g: (v[0], v[1]) for g, v in (m["guesses"].get(uid) or {}).items()}
    out.update({g: (v, "") for g, v in (m["tags"].get(uid) or {}).items()})
    known = {g[0] for g in m["groups"]}
    return {g: v for g, v in out.items() if g in known}


def _rows(mod, project) -> Tuple[List[dict], dict]:
    return sheet_ops.records(mod, project)[0], sheets.live_units(mod)


def _applies(row: dict, stat: str) -> bool:
    """Has the unit this number at all? A second weapon or a shield is never invented."""
    v = sheet_ops.valid_number(row, stat)
    if v is None:
        return False
    if stat in ("sec_attack", "sec_charge"):
        return bool(sheet_ops.valid_number(row, "sec_attack"))
    return bool(v) if stat == "shield" else True


def _labels(m: dict, uid: str, fact: Dict[str, str]) -> List[Tuple[str, str]]:
    return [(g, fact[g]) for g in FACTS] + sorted((g, v[0]) for g, v in effective(m, uid).items())


def compute(m: dict, row: dict, labels: List[Tuple[str, str]]) -> Tuple[Dict[str, int], Dict[str, list]]:
    """``({stat: number}, {stat: [[why, amount], ...]})`` for one unit."""
    want, why = {}, {}
    for stat in STATS:
        if not _applies(row, stat):
            continue
        parts = [["", m["base"].get(stat, 0)]]
        for g, v in labels:
            n = ((m["tables"].get(g) or {}).get(v) or {}).get(stat, 0)
            if n:
                parts.append([f"{g}: {v}", n])
        low = 1 if stat in ("attack", "morale", "shield") else 0
        want[stat] = max(low, int(round(sum(p[1] for p in parts))))
        why[stat] = parts
    return want, why


def fit(mod, project: dict) -> dict:
    """The tables as the mod's own tagged units have it.

    Each group's commonest value is worth 0 and the base is that common man, so a
    row reads as "this much more than most"."""
    import numpy as np
    m = model_of(project)
    rows, live = _rows(mod, project)
    # a unit staged off these tables once speaks with the numbers it had before
    use = [(dict(r, **(m["first"].get(r["id"]) or {})), _labels(m, r["id"], facts(mod, live[r["id"]])))
           for r in rows if effective(m, r["id"])]
    if len(use) < 5:
        sheets.fail(_i18n.msg("eng.sheettags.too_few", "tag at least 5 units first: the tables are worked out from them"))
    seen = Counter(lab for _r, labels in use for lab in labels)
    common: Dict[str, str] = {}
    for (g, v), _n in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0])):
        common.setdefault(g, v)
    cols = [lab for lab in sorted(seen) if common[lab[0]] != lab[1]]
    at = {lab: i for i, lab in enumerate(cols)}
    base: Dict[str, float] = {}
    tables: Dict[str, dict] = {g: {v: {}} for g, v in common.items()}
    for g, v in cols:
        tables[g][v] = {}
    for stat in STATS:
        mine = [(r, labels) for r, labels in use if _applies(r, stat)]
        if not mine:
            continue
        X = np.zeros((len(mine), len(cols) + 1))
        X[:, -1] = 1
        for i, (_r, labels) in enumerate(mine):
            for lab in labels:
                if lab in at:
                    X[i, at[lab]] = 1
        y = np.array([float(r[stat]) for r, _l in mine])
        hold = np.eye(len(cols) + 1) * _RIDGE
        hold[-1, -1] = 1e-6                              # the base itself is not held
        weight = np.ones(len(y))
        for _turn in range(8):                           # a freak unit does not drag its tags along
            coef = np.linalg.solve(X.T @ (X * weight[:, None]) + hold, X.T @ (y * weight))
            gap = np.abs(y - X @ coef)
            weight = np.minimum(1.0, max(0.5, 1.5 * float(np.median(gap))) / np.maximum(gap, 1e-9))
        base[stat] = int(round(coef[-1]))
        for (g, v), n in zip(cols, coef):
            if int(round(n)):
                tables[g][v][stat] = int(round(n))
    m["base"], m["tables"] = base, tables
    return validate(m)


# ---- prices --------------------------------------------------------------

def _power(n: dict) -> float:
    second = n.get("sec_attack", 0) if n.get("shoots") else n.get("charge", 0)
    return n.get("attack", 0) + second / 2 + n.get("armor", 0) + n.get("defense", 0) + n.get("shield", 0) + n.get("morale", 0)


def _numbers(row: dict, fact: Dict[str, str]) -> dict:
    n = {s: sheet_ops.valid_number(row, s) or 0 for s in STATS}
    n["shoots"] = fact["Fights as"].endswith(("archer", "javelin"))
    n["rides"] = fact["Mount"] != "on foot"
    n["size"] = max(1, sheet_ops.valid_number(row, "unit_size") or 1) * max(1, sheet_ops.valid_number(row, "health") or 1)
    return n


def price_rule(rows: List[Tuple[dict, dict]]) -> dict:
    """What a man costs for his power, per way of fighting, off ``(row, facts)``."""
    import numpy as np
    seen: Dict[tuple, list] = {}
    ratios = []
    for row, fact in rows:
        cost, keep = (sheet_ops.valid_number(row, c) for c in PRICES)
        if not cost or cost <= 0:
            continue
        n = _numbers(row, fact)
        seen.setdefault((n["rides"], n["shoots"]), []).append((_power(n), cost / n["size"], cost))
        if keep:
            ratios.append(keep / cost)
    every = [x for xs in seen.values() for x in xs]
    if not every:
        return {}

    def line(xs):
        x, y = np.array([a[0] for a in xs]), np.array([a[1] for a in xs])
        slope = float(((x - x.mean()) * (y - y.mean())).sum() / max(1e-9, ((x - x.mean()) ** 2).sum())) if len(xs) > 4 else 0.0
        slope = max(0.0, slope)                          # more of anything never costs less
        return float(y.mean() - slope * x.mean()), slope

    return {"lines": {k: line(xs if len(xs) > 4 else every) for k, xs in seen.items()}, "any": line(every),
            "low": min(x[2] for x in every), "high": max(x[2] for x in every),
            "keep": float(np.median(ratios)) if ratios else 0.0}


def price(rule: dict, n: dict) -> Dict[str, int]:
    if not rule:
        return {}
    a, b = rule["lines"].get((n["rides"], n["shoots"]), rule["any"])
    cost = min(rule["high"], max(rule["low"], (a + b * _power(n)) * n["size"]))
    out = {"recruit_cost": int(round(cost / 10)) * 10}
    if rule["keep"]:
        out["upkeep"] = int(round(cost * rule["keep"] / 5)) * 5
    return out


# ---- the page ------------------------------------------------------------

def _all(mod, project: dict, prices: bool):
    """Every unit with its tags, its numbers now and by the tables."""
    m = model_of(project)
    rows, live = _rows(mod, project)
    fact = {r["id"]: facts(mod, live[r["id"]]) for r in rows}
    # a unit already staged is priced off what it cost before
    rule = price_rule([(dict(r, **(m["first"].get(r["id"]) or {})), fact[r["id"]]) for r in rows]) if prices else {}
    out = []
    for r in rows:
        uid = r["id"]
        tags = effective(m, uid)
        want, why = compute(m, r, _labels(m, uid, fact[uid])) if tags and m["base"] else ({}, {})
        if want and rule:
            want.update(price(rule, dict(_numbers(r, fact[uid]), **want)))
        out.append({"id": uid, "tags": {g: list(v) for g, v in tags.items()}, "facts": fact[uid], "want": want, "why": why,
                    "now": {s: r.get(s) for s in (*STATS, *PRICES)}, "first": uid in m["first"], "changed": r["changed"],
                    "stale": r["stale_draft"]})
    # how far each number is from its table, in that stat's own usual distance
    usual = {}
    for s in STATS:
        gaps = sorted(abs(x["want"][s] - float(x["now"][s])) for x in out if s in x["want"])
        usual[s] = max(1.0, gaps[len(gaps) * 3 // 4]) if gaps else 1.0
    for x in out:
        x["off"] = round(sum(abs(x["want"][s] - float(x["now"][s])) / usual[s] for s in STATS if s in x["want"]), 1)
    return m, out


def view(mod, project: dict, prices: bool = True) -> dict:
    m, rows = _all(mod, project, prices)
    for r in rows:
        r["why"] = {s: [p for p in parts if p[1] or not p[0]] for s, parts in r["why"].items()}
    return {"groups": m["groups"], "facts": list(FACTS), "stats": list(STATS), "prices": list(PRICES), "base": m["base"],
            "tables": m["tables"], "rows": rows}


def guess(mod, project: dict, looks: Optional[dict] = None) -> Tuple[dict, int]:
    """What the picks say about the units nobody tagged: ``(model, how many)``."""
    from . import lookalike
    m = model_of(project)
    looks = looks if looks is not None else lookalike.look([mod])
    m["guesses"], made = {}, 0
    for group in looks["bodies"] + looks["same"]:
        for g, _values in m["groups"]:
            said = {(m["tags"].get(u["unit"]) or {}).get(g): u["name"] for u in group}
            said.pop(None, None)
            if len(said) != 1:
                continue                                  # nobody picked, or they disagree
            value, who = next(iter(said.items()))
            for u in group:
                if g not in (m["tags"].get(u["unit"]) or {}):
                    m["guesses"].setdefault(u["unit"], {})[g] = [value, who]
    if any(g[0] == "People" for g in m["groups"]):
        for uid, meta in project.get("units", {}).items():
            race = str((meta.get("annotations") or {}).get("Unit Race", "")).strip()
            if race and "People" not in (m["tags"].get(uid) or {}) and "People" not in m["guesses"].get(uid, {}):
                m["guesses"].setdefault(uid, {})["People"] = [race, "Unit Race"]
    people = next((g for g in m["groups"] if g[0] == "People"), None)
    for tags in m["guesses"].values():
        made += len(tags)
        if people and "People" in tags and tags["People"][0] not in people[1]:
            people[1].append(tags["People"][0])
    return validate(m), made


def tag(mod, project: dict, ids: List[str], group: str, value: str) -> dict:
    """Pick one tag for units, or take the pick off with ``""``."""
    m = model_of(project)
    row = next((g for g in m["groups"] if g[0] == group), None)
    live = sheets.live_units(mod)
    if row is None or not isinstance(ids, list) or not ids or any(i not in live for i in ids):
        _bad()
    value = " ".join(str(value or "").split())[:60]
    if value and value not in row[1]:
        row[1].append(value)
    for uid in ids:
        mine = m["tags"].setdefault(uid, {})
        if value:
            mine[group] = value
        else:
            mine.pop(group, None)
        if not mine:
            m["tags"].pop(uid)
    return validate(m)


def set_table(project: dict, group: str, value: str, stat: str, n) -> dict:
    """One number of a table; group ``""`` is the base man."""
    m = model_of(project)
    if stat not in STATS:
        _bad()
    n = sheet_ops.number(n)
    n = int(n) if n.is_integer() else n
    row = m["base"] if not group else m["tables"].setdefault(group, {}).setdefault(value, {})
    if n or not group:
        row[stat] = n
    else:
        row.pop(stat, None)
    return validate(m)


def stage(mod, project: dict, ids: List[str], prices: bool, back: bool = False) -> Tuple[dict, list]:
    """The tables' numbers (or, ``back``, the first values) as sheet drafts."""
    m, rows = _all(mod, project, prices)
    pick = set(ids or [])
    cells = []
    for r in rows:
        if r["id"] not in pick or r["stale"]:
            continue
        want = m["first"].get(r["id"], {}) if back else r["want"]
        mine = [{"id": r["id"], "column": s, "value": v} for s, v in want.items()
                if r["now"].get(s) is not None and float(r["now"][s]) != float(v)]
        if mine and not back:
            m["first"].setdefault(r["id"], {s: r["now"][s] for s in (*STATS, *PRICES) if r["now"].get(s) is not None})
        cells += mine
    if not cells:
        sheets.fail(_i18n.msg("eng.sheettags.nothing", "none of these units would change"))
    out, changes = copy.deepcopy(project), []
    for i in range(0, len(cells), 9000):                  # a paste holds 10,000 cells
        out, part = sheet_ops.stage_cells(mod, out, cells[i:i + 9000])
        changes += part
    if back:
        for uid in pick:
            m["first"].pop(uid, None)
    out["tag_model"] = m
    return out, changes


def service(mod, action: str, body: dict) -> dict:
    """``tags_*`` of the sheet's API. It writes the sheet project, never the mod."""
    with sheets._LOCK:
        project = sheets.load_project(mod)
        before = sheets.revision(project)
        prices = body.get("prices", True) is not False
        report = {}
        if action != "tags_load" and body.get("revision") != before:
            sheets.fail(_i18n.msg("eng.sheets.the_sheet_project_changed_reload_before_editing", "the sheet project changed; reload before editing"))
        if action == "tags_set":
            project["tag_model"] = tag(mod, project, body.get("ids"), body.get("group"), body.get("value"))
        elif action == "tags_table":
            project["tag_model"] = set_table(project, str(body.get("group") or ""), str(body.get("value") or ""),
                                             body.get("stat"), body.get("number"))
        elif action == "tags_group":
            m = model_of(project)
            name = " ".join(str(body.get("group") or "").split())[:40]
            m["groups"].append([name, []])
            project["tag_model"] = validate(m)
        elif action == "tags_guess":
            project["tag_model"], report["guessed"] = guess(mod, project)
        elif action == "tags_fit":
            project["tag_model"] = fit(mod, project)
        elif action in ("tags_stage", "tags_first"):
            project, changes = stage(mod, project, body.get("ids"), prices, back=action == "tags_first")
            report["staged"] = {"cells": len(changes), "units": len({c["id"] for c in changes})}
        elif action != "tags_load":
            _bad()
        if action != "tags_load":
            sheets.save_project(mod, project, before)
        return {**view(mod, project, prices), **report, "revision": sheets.revision(project)}
