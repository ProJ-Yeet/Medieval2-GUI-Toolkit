"""What a packed skeleton keeps behind its slots (unittransfer/skeltables.py, Phase 149m).

    python -m tests.test_skeltables

1. Made anew from its own slots, every skeleton of the installed packs keeps every byte.
2. A slot emptied or filled: the tables follow it. A swordsman without his defends keeps
   no table of them, one attack taken out is in no list, one put in is; without his walk
   he has no walking speed; without a bow's release nobody shoots.
3. The kitbasher and the single swap write them.
"""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod  # noqa: E402
from unittransfer import animkit, animpack, animslot, skelslots, skeltables as K  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


at = lambda n: skelslots.slots_of(n)[0]
GAME, DAC = _realmod.game(), _realmod.mods() / "Divide_and_Conquer_EUR"
places = [p for p in (GAME, DAC) if (p / "data" / "animations" / "skeletons.dat").is_file()]
if not places:
    print("SKIPPED: no installed packs")
    sys.exit(0)

print("\n1) every skeleton of the installed packs")
check("all 234 attack slots and 26 defend slots are placed", (len(K.strikes()), len(K.blocks())) == (234, 26))
for place in places:
    packs, odd = animpack.for_data(place / "data"), []
    for e in packs.skels.entries:
        sk = animpack.PackedSkeleton(packs.skels.read_entry(e), e.name)
        if K.rebuild(sk, packs) and sk.slots[at("walk")] is not None:      # a weapon's follows its man's and needs none
            odd.append(e.name)
    check(f"{place.name}: {len(packs.skels.entries)} made from their own slots, not a byte differs {odd or ''}", not odd)

print("\n2) the tables follow the slots")
place = places[-1]
packs = animpack.for_data(place / "data")


def body(name):
    return animpack.PackedSkeleton(packs.skels.read_entry(packs.skels.first(name)), name)


def lists(sk):
    """The attack slots its table names, the defend slots, and the table itself."""
    head, a, d, _rest = K.split(sk.tail)
    hits = set()
    for i in range(struct.unpack_from("<I", a)[0] if a else 0):
        row = struct.unpack_from("<8i", a, 4 + 48 * i + 12)
        hits |= {s for s in row[1::2] if s >= 0}
    return hits, {s for s in struct.unpack_from("<40i", d) if s != 687} if d else set(), head


sk = body("MTW2_Swordsman")
filled = {i for i, _s in sk.filled()}
A, D = {r[0] for r in K.strikes()}, {b[0] for b in K.blocks()}
hits, guards, head = lists(sk)
check("a swordsman's table names the attacks and defends he has, and no other", hits == filled & A and guards <= filled & D and hits and guards)
for i in D:
    sk.slots[i] = None
check("without defends it says so", K.rebuild(sk, packs) and lists(sk)[1] == set() and lists(sk)[0] == hits and len(sk.tail) < len(body("MTW2_Swordsman").tail))
sk = body("MTW2_Swordsman")
gone = at("eager_defend_overhead_stab")
sk.slots[gone] = None
K.rebuild(sk, packs)
check("one defend gone: another stands in for it", gone not in lists(sk)[1] and lists(sk)[1])
sk = body("MTW2_Swordsman")
blow = [i for i in filled & A if skelslots.names(i)[0].startswith("eager_attack_centre_lo")]
for i in blow:
    sk.slots[i] = None
K.rebuild(sk, packs)
check("an attack taken out is struck no more", blow and lists(sk)[0] == hits - set(blow))
new = [at("eager_attack_left_mid_b_stab_success"), at("eager_attack_left_mid_b_stab_fail")]
donor = body("MTW2_Swordsman")
for i, n in zip(new, sorted(blow)):
    sk.slots[i] = donor.slots[n]
K.rebuild(sk, packs)
check("one put into an empty slot is struck", lists(sk)[0] == hits - set(blow) | set(new))
before = sk.tail
check("made twice it is the same", not K.rebuild(sk, packs) and sk.tail == before)
sk.slots[at("walk")] = None
K.rebuild(sk, packs)
check("no walk, no walking speed", lists(sk)[2][0] == 0 and lists(sk)[2][1] == head[1] > 0)
bow = next(e.name for e in packs.skels.entries if "longbow" in e.name.lower() or "bowman" in e.name.lower() and body(e.name).slots[at("attack_missile_release")])
sk = body(bow)
was = lists(sk)[2][3]
sk.slots[at("attack_missile_release")] = None
K.rebuild(sk, packs)
check(f"{bow} cannot shoot without letting go", was and not lists(sk)[2][3])

print("\n3) what the toolkit writes")
mod = Mod(DAC if DAC in places else GAME)
sources = [animkit.Change(slot=i, clear=True) for i in sorted(filled & D)]
plan = animkit.plan_kit(mod, "MTW2_Swordsman", "ut_no_defends", sources)
got = animpack.PackedSkeleton(plan.skeleton_bytes, "x") if plan.skeleton_bytes else None
check(f"a kit without defends has no table of them {plan.payload()['errors'] or ''}", got and lists(got)[1] == set() and lists(got)[0] == hits)
run = next(e.name for e in packs.skels.entries if body(e.name).slots[at("run")] and abs(body(e.name).speeds[1] - head[1]) > 0.5
           and [(b.name, b.parent, b.pos) for b in body(e.name).bones] == [(b.name, b.parent, b.pos) for b in body("MTW2_Swordsman").bones])
plan = animkit.plan_kit(mod, "MTW2_Swordsman", "ut_other_run", [animkit.Change(slot=at("run"), skeleton=run)])
got = animpack.PackedSkeleton(plan.skeleton_bytes, "x") if plan.skeleton_bytes else None
check(f"with the run of {run} he covers the ground as fast as it steps", got and abs(got.speeds[1] - body(run).speeds[1]) < 0.02
      and got.speeds[0] == body("MTW2_Swordsman").speeds[0])
edit = animslot.plan_edit(mod, "MTW2_Swordsman", at("run"), {"speed": 2})
got = animpack.PackedSkeleton(edit.skeleton_bytes, "x") if edit.skeleton_bytes else None
check(f"a run played twice as fast covers the ground twice as fast {edit.errors or ''}", got and 1.6 < got.speeds[1] / head[1] < 2.2)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
