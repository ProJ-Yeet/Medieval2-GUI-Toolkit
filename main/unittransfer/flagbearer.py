"""A model made a flagbearer, rigged as the game's own are.

Measured 2026-12-06 on Divide and Conquer: 61 officer entries carry a flag
(named flag, banner or standard). 60 of them play a spear skeleton
(MTW2_Spear_new, MTW2_Dwarf_Spear_new), and the flag is part of the officer's
own mesh, with no banner attachment and no skeleton of its own. In all 60 the
flag, the bent left forearm and the left hand are weighted 1.0 to
``bone_Lupperarm``, the bone from the shoulder to the elbow. Not one vertex is
on ``bone_Lelbow`` or ``bone_Lhand``, so the arm never bends at the elbow or
the wrist and the flag stays upright while the spear animations play.

:func:`flag_weights` rigs a model that way; :func:`flag_entry` is the entry
whose skeletons an installed flagbearer plays.
"""
from __future__ import annotations

import base64
import re
from array import array
from collections import Counter
from typing import Dict, Sequence

from . import armory
from . import i18n as _i18n

#: the bone the flag, the forearm and the hand ride
ARM = "bone_lupperarm"
#: the bones below the elbow that a flagbearer's arm does not bend at
BELOW = {"bone_lelbow", "bone_lhand"}

_FLAG_NAME = re.compile(r"flag|banner|standard|bearer", re.I)


def _rigged(m, flag: bool):
    """The object's weights with the flag whole on :data:`ARM` and the left
    forearm and hand moved there; None when nothing changes."""
    bones = [ARM]
    w, ids, changed = array("f"), bytearray(), flag

    def slot(name):
        if name not in bones:
            bones.append(name)
        return bones.index(name)

    for v in range(m.vertices):
        if flag:
            w.extend((1.0, 0.0))
            ids += bytes(4)
            continue
        pair = {}
        if len(m.bone_ids) >= (v + 1) * 4:
            b = m.bone_ids[v * 4:v * 4 + 4]
            for k, wt in ((2, m.weights[v * 2]), (1, m.weights[v * 2 + 1])):
                name = (m.bones[b[k]] if b[k] < len(m.bones) else "").lower()
                if wt <= 0 or not name:
                    continue
                if name in BELOW:
                    name, changed = ARM, True
                pair[name] = pair.get(name, 0.0) + wt
        if not pair:
            w.extend((0.0, 0.0))
            ids += bytes(4)
            continue
        (a, wa), *rest = sorted(pair.items(), key=lambda x: -x[1])
        b, wb = rest[0] if rest else (a, 0.0)
        w.extend((wa, wb))
        ids += bytes((0, slot(b), slot(a), 0))
    if not changed:
        return None
    return {"n": m.vertices, "bones": bones, "mode": "rig",
            "data": base64.b64encode(w.tobytes() + bytes(ids)).decode("ascii")}


def flag_weights(project: dict, flag_ids: Sequence[int], mod_of) -> Dict[str, dict]:
    """The page's *Make flagbearer*: each object in ``flag_ids`` (the flag)
    whole on :data:`ARM`, and every left forearm and hand weight of the rest
    of the model moved there. The answer per object id, for the objects that
    change only, is what :func:`armory.transfer_for` stores."""
    assets = armory.project_assets(project)
    flags = set(flag_ids or ())
    out: Dict[str, dict] = {}
    for o in project.get("objects") or []:
        if o.get("hidden") and o.get("id") not in flags:
            continue
        got = _rigged(armory.object_mesh(o, assets, mod_of), o.get("id") in flags)
        if got is not None:
            out[str(o.get("id"))] = got
    if not out:
        raise armory.ArmoryError(_i18n.msg(
            "eng.flagbearer.nothing",
            "nothing in the model is on the left forearm or hand, and no flag is selected: select the flag first"))
    return out


def flag_entry(mod, unit: str = "") -> str:
    """The flag officer entry a flagbearer installed on ``unit`` plays the
    skeletons of: the unit's own, else the one the mod's units use most; ""
    when the mod has none."""
    by_name = mod.modeldb.by_name()

    def flags(u):
        return [o.lower() for o in (u.officers or []) if _FLAG_NAME.search(o) and o.lower() in by_name]

    own = mod.edu.by_type().get(unit or "")
    if own is not None and flags(own):
        return flags(own)[0]
    used = Counter(o for u in mod.edu.units for o in flags(u))
    return used.most_common(1)[0][0] if used else ""
