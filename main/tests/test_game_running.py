"""Which games are running, in animpack.game_running: every save into the packs
asks it first.

    python -m tests.test_game_running

It asks Windows for the names. Before 2026-12-26 it read `tasklist`, whose text
is in the console's code page: on a Turkish Windows a byte that could not be
decoded stopped every transfer that ported animations (R-20261209-CC97D8).

1. this very program is among the names, and asking is quick;
2. a game among programs with Turkish names is found, whatever its case;
3. with no game there it finds none.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import animpack  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


if animpack.os.name != "nt":
    print("  [SKIP] game_running only looks on Windows")
    sys.exit(0)

real = animpack._exe_names


def among(names):
    animpack._exe_names = lambda: names
    try:
        return animpack.game_running()
    finally:
        animpack._exe_names = real


print("1. the programs running now")
t = time.perf_counter()
names = real()
took = time.perf_counter() - t
me = Path(getattr(sys, "_base_executable", "") or sys.executable).name.lower()
check(f"this program is one of the {len(names)}", me in {n.lower() for n in names} and len(names) > 5)
check(f"asked in {took * 1000:.0f} ms", took < 1)

print("2. a game among them")
check("found beside Turkish names", among(["Sistem Bo\u015fta \u0130\u015flemi", "medieval2.exe", "Gezgin\u011f.exe"]) == ["medieval2.exe"])
check("whatever its case", among(["m2ex.EXE", "Kingdoms.exe"]) == ["M2EX.exe", "kingdoms.exe"])

print("3. no game")
check("none is found", among(["explorer.exe", "medieval2.exe.bak"]) == [] and among([]) == [])

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
