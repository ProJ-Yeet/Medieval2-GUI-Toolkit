"""The two ways a bow is rigged, and turning one into the other.

Measured 2026-12-05 on vanilla and Divide and Conquer:

* **rigid** (all 126 vanilla bow entries: MTW2_Bowman, Fast_Bowman, HR_Bow,
  CR_Bow): the bow is one piece on ``bone_weapon01``, in the 26-bone table
  (:data:`armbake.STANDARD_BONES`). The string never bends.
* **string** (the ``_String`` skeletons mods add: Longbowman_String,
  Goblin_*_String; 167 of DaC's 248 bow entries): the table has 29 bones,
  ``bone_bowoffset``, ``bone_bowstring`` and ``bone_sling`` at slots 20-22 and
  the weapon bones after them. The bow hangs from the left hand and the
  string (0.6 / 0.4 on the limbs), the bow on the back from ``bone_sling``.

The game reads a bone by its slot, so a mesh's table has to be the one its
skeleton plays. A string bow installed on a plain bow skeleton is made rigid
(:func:`to_rigid`); a rigid bow already works on a string skeleton, where slot
20 is ``bone_bowoffset``, the bone the bow rides (16 of DaC's string entries
do exactly that).
"""
from __future__ import annotations

import re
from typing import Optional

from . import mesh

STRING_BONES = [
    ("bone_pelvis", 0), ("bone_rthigh", 1), ("bone_rlowerleg", 2), ("bone_rfoot", 3), ("bone_abs", 4),
    ("bone_torso", 5), ("bone_head", 6), ("bone_jaw", 7), ("bone_eyebrow", 8), ("bone_rclavical", 9),
    ("bone_rupperarm", 10), ("bone_relbow", 11), ("bone_rhand", 12), ("bone_lclavical", 13),
    ("bone_lupperarm", 14), ("bone_lelbow", 15), ("bone_lhand", 16), ("bone_lthigh", 17),
    ("bone_llowerleg", 18), ("bone_lfoot", 19), ("bone_bowoffset", 20), ("bone_bowstring", 21),
    ("bone_sling", 22), ("bone_weapon01", 23), ("bone_weapon", 23), ("bone_weapon02", 24),
    ("bone_weapon03", 25), ("bone_shield01", 25), ("bone_shield", 25)]

#: the bones a string bow's limbs and string ride; on a plain skeleton the
#: whole vertex goes to bone_weapon01, which carries a vanilla bow
STRING = {"bone_bowoffset", "bone_bowstring"}
#: the bow slung on the back; on a plain skeleton it rests at the hip
SLING = "bone_sling"
BOW_BONES = ("bone_bowoffset", "bone_bowstring", "bone_sling")

_BOW_NAME = re.compile(r"bow|archer", re.I)


def skeleton_kind(packs, name: str) -> str:
    """``string`` (has the bow bones), ``bow`` (a plain bow skeleton) or ``other``.

    From the skeleton's own bones when the mod's packs are at hand, else from
    its name (``_String``, and bow or archer that is not a crossbow)."""
    low = (name or "").lower()
    bones: Optional[set] = None
    if packs is not None and getattr(packs, "skels", None) is not None:
        try:
            if packs.skels.first(name) is not None:
                bones = {b.name.lower() for b in packs.skeleton(name).bones}
        except Exception:
            bones = None
    if bones is not None:
        if STRING <= bones:
            return "string"
    elif "_string" in low:
        return "string"
    if "crossbow" not in low and _BOW_NAME.search(low):
        return "bow"
    return "other"


def rigid_slot(name: str) -> Optional[str]:
    """Where a string-bow bone goes on a plain table; None for any other bone."""
    low = (name or "").lower()
    if low in STRING:
        return "bone_weapon01"
    if low == SLING:
        return "bone_pelvis"
    return None


def to_rigid(m: mesh.MeshFile) -> int:
    """A string-bow model rewritten for a plain bow skeleton, in place.

    The table becomes the 26-bone one; a vertex on the limbs or the string goes
    wholly to bone_weapon01, one on the sling to the pelvis, every other bone
    to its own slot by name. Returns the vertices moved; 0 (and nothing
    changed) for a model with no string-bow bones."""
    from .armbake import STANDARD_BONES
    names = [(b or "").lower() for b in m.bones]
    if not any(n in BOW_BONES for n in names):
        return 0
    slot = {}
    for i, (n, _l) in enumerate(STANDARD_BONES):
        slot.setdefault(n, i)
    pelvis, weapon = slot["bone_pelvis"], slot["bone_weapon01"]
    remap = [slot.get(rigid_slot(n) or n, pelvis) for n in names]
    ids = bytearray(m.bone_ids)
    moved = 0
    for v in range(min(len(m.weights) // 2, len(ids) // 4)):
        w0, w1 = m.weights[v * 2], m.weights[v * 2 + 1]
        a, b = ids[v * 4 + 2], ids[v * 4 + 1]
        na = names[a] if a < len(names) else ""
        nb = names[b] if b < len(names) and w1 > 0 else ""
        if na in STRING or nb in STRING:
            ids[v * 4 + 2], ids[v * 4 + 1] = weapon, weapon
            m.weights[v * 2], m.weights[v * 2 + 1] = 1.0, 0.0
            moved += 1
            continue
        if na == SLING or nb == SLING:
            moved += 1
        ids[v * 4 + 2] = remap[a] if a < len(remap) else pelvis
        ids[v * 4 + 1] = remap[b] if b < len(remap) else pelvis
    m.bone_ids = bytes(ids)
    m.bones = [n for n, _l in STANDARD_BONES]
    m.bone_links = [l for _n, l in STANDARD_BONES]
    return moved
