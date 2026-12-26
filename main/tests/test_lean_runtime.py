"""Phase 144g: what the release's Python leaves out, and that nothing asks for it.

    python -m tests.test_lean_runtime

The build itself runs on the network, so here its trimming runs on a made-up folder.
The proof that the trimmed Python is enough is the whole set of suites run on it.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev" / "release"))

from tests import _tmp  # noqa: E402
import build_release as br  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


site = Path(_tmp.mkdtemp(prefix="ut_lean_"))
drop = [p.replace("lua5[1235].*", "lua51.cp312-win_amd64").replace("luajit*", "luajit21.cp312-win_amd64").replace(".*.", ".cp312-win_amd64.")
        for p in br.UNUSED]
stay = ["lupa/lua54.cp312-win_amd64.pyd", "PIL/_imaging.cp312-win_amd64.pyd", "PIL/_imagingmath.cp312-win_amd64.pyd",
        "numpy/_core/_multiarray_umath.cp312-win_amd64.pyd", "numpy/linalg/_umath_linalg.cp312-win_amd64.pyd", "numpy/linalg/lapack_lite.pyi"]
for rel in drop + stay:
    (site / rel).parent.mkdir(parents=True, exist_ok=True)
    (site / rel).write_bytes(b"x")
br.drop_unused(site)
check("the unused ones go, the used ones stay", sorted(p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()) == sorted(stay))
check("and the folder that held only those", not (site / "bin").exists())
try:
    br.drop_unused(site)
    said = ""
except SystemExit as e:
    said = str(e)
check("a library laid out anew stops the build, naming what is not there", "bin/f2py.exe" in said)

asks = re.compile(r"\b(ImageCms|ImageMorph|ImageTk|AvifImagePlugin|lapack_lite|f2py)\b|numpy\.testing|\.(?:save|open)\([^)]*avif", re.I)
code = [f for f in [*(ROOT / "unittransfer").rglob("*.py"), ROOT / "app.py", ROOT / "transfer_cli.py"]]
found = [f"{f.name}: {m.group(0)}" for f in code for m in [asks.search(f.read_text(encoding="utf-8"))] if m]
print("   ", found)
check("nothing in the toolkit asks for what they are for", not found)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
