"""A name whose length is spent on nothing but the line break after it.

From a WOTW modeldb sent in on the Discord bug forum (2026-12-18). Two mounts
of one entry read::

    5 horse
    19 MTW2_HR_Sword_Slash 2
    1
    18 MTW2_Sword_Primary

The ``2`` is the secondary skeleton's length. The game reads a name the way
every Boost text archive does: the length, ONE separating character, then
exactly that many characters, whatever they are. With trailing spaces on the
line those two characters are a space and the line break, so the game gets a
blank secondary skeleton, the ``1`` that follows is the attachment count, and
the file loads. This reader skips all whitespace before a name, so it took
``1`` plus a space as the name, ``18`` as the count, and died on
``MTW2_Sword_Primary``. The whole toolkit then refused the mod.

    python -m tests.test_modeldb_blank_name
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import modeldb

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


BLANK = "\n5 blank " + " ".join(["0"] * 39) + " "
HEADER = "22 serialization::archive 3 0 0 0 0 2 0 0"
TEX = "unit_models/x/kn.texture"
SPR = "unit_sprites/kn.spr"


def entry(horse_secondary):
    return (f"\n7 debruce \n1.0 \n1 \n9 m/kn.mesh 121 "
            f"\n1 \n8 scotland \n{len(TEX)} {TEX} \n{len(TEX)} {TEX} \n{len(SPR)} {SPR} "
            f"\n0 "
            f"\n2 "
            f"\n4 None \n20 MTW2_Swordsman_Slash 0  \n1 \n18 MTW2_Sword_Primary \n0 "
            f"\n5 horse \n19 MTW2_HR_Sword_Slash {horse_secondary}\n1 \n18 MTW2_Sword_Primary \n0 "
            f"\n-1 0 0 0 0 0 0 \n")


for label, tail in (("two spaces after the 2", "2  "),
                    ("three spaces after the 2", "2   "),
                    ("one space after the 2, the line break making up the second", "2 ")):
    text = HEADER + BLANK + entry(tail)
    try:
        db = modeldb.parse_text(text)
        e = db.entries[0]
        horse = [a for a in e.animations if a.mount_type == "horse"]
        check(f"{label}: the file reads", True)
        check(f"{label}: the horse mount's secondary skeleton is blank",
              horse and horse[0].secondary_skeleton == "")
        check(f"{label}: and its one attachment is the sword",
              horse and horse[0].pri_weapons == ["MTW2_Sword_Primary"])
        check(f"{label}: and the file writes back byte for byte", db.to_text() == text)
        spans = modeldb.animation_spans(e.raw)
        check(f"{label}: the span walker reads the same mounts",
              [s["mount_type"][2].lower() for s in spans] == ["none", "horse"]
              and spans[1]["weapons"][0][2] == "MTW2_Sword_Primary")
    except Exception as ex:   # noqa: BLE001 - the failure is the finding
        check(f"{label}: the file reads ({str(ex)[:160]})", False)

# A length that runs into the next real word is still a fault, not a blank name.
bad = HEADER + BLANK + entry("5 ")
try:
    modeldb.parse_text(bad)
    check("a length longer than the blank run after it is still refused", False)
except Exception:  # noqa: BLE001
    check("a length longer than the blank run after it is still refused", True)

print(f"\n{sum(ok)}/{len(ok)} checks - " + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
