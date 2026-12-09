"""Report R-20261209-CC97D8: every transfer that ported animations failed on a
Turkish Windows, in animpack.game_running.

    python -m tests.test_game_running

`tasklist` prints in the console's code page (cp857 there). Read as text in
the locale's ANSI page, a byte it cannot decode left `stdout` None, and
`None.splitlines()` stopped the transfer. The output is now read as bytes:

1. a tasklist holding cp857 Turkish names still finds the game running;
2. no output at all (None) is read as nothing running, not a crash;
3. a tasklist without the game finds none.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import animpack  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def faked(stdout):
    """game_running with subprocess.run answering `stdout` as tasklist would."""
    real = animpack.subprocess.run

    def run(args, **kw):
        out = stdout
        if kw.get("text") and isinstance(out, bytes):
            # as Popen's reader thread does: an undecodable byte loses the output
            try:
                out = out.decode("cp1254")
            except UnicodeDecodeError:
                out = None
        return subprocess.CompletedProcess(args, 0, out, b"" if not kw.get("text") else "")

    animpack.subprocess.run = run
    try:
        return animpack.game_running()
    finally:
        animpack.subprocess.run = real


if animpack.os.name != "nt":
    print("  [SKIP] game_running only looks on Windows")
    sys.exit(0)

turkish = ('"Sistem Boşta İşlemi","0","Services","0","8 K"\r\n'
           '"medieval2.exe","4242","Console","1","812.004 K"\r\n'
           '"Gezgin.exe","77","Console","1","90.112 K"\r\n').encode("cp857") + b'"x\x81.exe","5","C","1","1 K"\r\n'
print("1. Turkish tasklist output")
try:
    got = faked(turkish)
    check("the game is found in output the locale's code page cannot decode", got == ["medieval2.exe"])
except Exception as e:  # noqa: BLE001
    check(f"no crash on undecodable output ({type(e).__name__}: {e})", False)

print("2. no output")
try:
    check("None from tasklist reads as nothing running", faked(None) == [])
except Exception as e:  # noqa: BLE001
    check(f"no crash on None ({type(e).__name__}: {e})", False)

print("3. the game not running")
check("a list without the game finds none", faked(b'"explorer.exe","1","Console","1","9 K"\r\n') == [])

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
