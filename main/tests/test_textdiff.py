"""textdiff finds the changes difflib finds, and does it in a file difflib gives up on."""
import difflib
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from unittransfer import textdiff                                 # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def whole(a, b, ops):
    """The opcodes cover both sides, end to end, and turn one into the other."""
    ai = bi = 0
    made = []
    for tag, i1, i2, j1, j2 in ops:
        if (i1, j1) != (ai, bi) or (tag == "equal") != (a[i1:i2] == b[j1:j2]):
            return False
        made += a[i1:i2] if tag == "equal" else b[j1:j2]
        ai, bi = i2, j2
    return (ai, bi) == (len(a), len(b)) and made == list(b)


def edit(rnd, lines, times):
    out = list(lines)
    for _ in range(times):
        at = rnd.randrange(len(out) + 1)
        kind = rnd.randrange(3)
        if kind == 0:
            out[at:at] = [f"new {rnd.randrange(9)}"] * rnd.randrange(1, 4)
        elif kind == 1:
            del out[at:at + rnd.randrange(1, 4)]
        else:
            out[at:at + 1] = [f"changed {rnd.randrange(99)}"]
    return out


print("== small files: difflib's own answer ==")
rnd = random.Random(7)
same_text = right = 0
for _ in range(400):
    a = [rnd.choice(["{", "}", "0", "1", f"name {rnd.randrange(30)}"]) for _ in range(rnd.randrange(0, 60))]
    b = edit(rnd, a, rnd.randrange(0, 5))
    right += whole(a, b, textdiff.opcodes(a, b))
    # difflib is asked about the same middle: which of two equal lines is "the" new
    # one is a choice, and setting the common start aside makes it
    ours = textdiff.unified(a, b, "x", "y", 2)
    theirs = list(difflib.unified_diff(a, b, "x", "y", lineterm="", n=2))
    count = lambda d, s: sum(1 for x in d if x[:1] == s and x[:3] not in ("+++", "---"))   # noqa: E731
    same_text += (bool(ours) == bool(theirs)
                  and count(ours, "+") - count(ours, "-") == count(theirs, "+") - count(theirs, "-"))
check("400 random edits: the changes turn one version into the other", right == 400)
check("and the unified text agrees with difflib's on what came and went", same_text == 400)
one = (["a", "b", "c", "d", "e"], ["a", "b", "X", "d", "e"])
check("the text is difflib's, line for line",
      textdiff.unified(*one, "a/f", "b/f", 1) == list(difflib.unified_diff(*one, "a/f", "b/f", lineterm="", n=1)))
for a, b in (([], []), (["x"], ["x"]), ([], ["x"]), (["x"], []), (["x", "x"], ["x"])):
    check(f"{a} -> {b}", textdiff.unified(a, b) == list(difflib.unified_diff(a, b, lineterm="")))

print("\n== the size of a real battle_models.modeldb ==")
big = []
for m in range(4500):
    big += [f"{len(str(m)) + 6} model_{m}", "1 ", "4 "]
    big += ["unit_models/x.mesh 121", "0 ", "4 None", "-1 0 0 0 0 0 0"] * 11
now = list(big)
now[2000] += " x"
now[180000:180000] = ["12 a_new_model", "1 ", "4 "]
del now[-1500:-1490]
t = time.perf_counter()
d = textdiff.unified(big, now, n=2)
secs = time.perf_counter() - t
check(f"{len(big):,} lines, three edits far apart: {secs:.1f} s", secs < 15)
check("and they are the only ones", whole(big, now, textdiff.opcodes(big, now))
      and sum(x[:1] in "+-" for x in d) - 2 == 1 + 1 + 3 + 10)
shuffled = list(range(9000))
rnd.shuffle(shuffled)
a, b = [f"l{x}" for x in range(9000)], [f"l{x}" for x in shuffled]
check("lines in another order still add up", whole(a, b, textdiff.opcodes(a, b)))
print(f"\n{sum(ok)}/{len(ok)} checks - {'ALL PASSED' if all(ok) else 'SOME FAILED'}")
sys.exit(0 if all(ok) else 1)
