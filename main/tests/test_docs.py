"""The documents say what is true: the module map is whole, links lead somewhere,
and STATE.md is still one screen."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "dev" / "docs")]
import module_map                                                 # noqa: E402

DOCS = ROOT / "docs"
HISTORY = {"ROADMAP_ARCHIVE.md", "STATE_ARCHIVE.md", "CODEX_HANDOFF.md", "HANDOFF_ARCHIVE.md", "HANDOFF.md",
           "CHATGPT_INTRO.md"}
LIVING = [p for p in sorted(DOCS.glob("*.md")) if p.name not in HISTORY]
ok = []


def check(label, cond, more=()):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")
    for line in [] if cond else more:
        print("        ", line)


here, placed = module_map.modules(), module_map.placed()
check("every module has an area (dev/docs/module_map.py)", here <= set(placed), sorted(here - set(placed)))
check("and only one", len(placed) == len(set(placed)), sorted({m for m in placed if placed.count(m) > 1}))
check("every area names modules that exist", set(placed) <= here, sorted(set(placed) - here))
check("docs/MODULES.md is what the modules say (python dev/docs/module_map.py)",
      module_map.OUT.read_text(encoding="utf-8") == module_map.render())

lines = (DOCS / "STATE.md").read_text(encoding="utf-8").count("\n")
check(f"STATE.md is under 100 lines ({lines}); a write-up goes to STATE_ARCHIVE.md", lines < 100)

dead = []
for p in LIVING + [ROOT.parent / "README.md"]:
    for link in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", p.read_text(encoding="utf-8")):
        if not re.match(r"[a-z]+:|\.\./\.\./releases", link) and not (p.parent / link).exists():
            dead.append(f"{p.name}: {link}")
check("every link in a living document leads to a file", not dead, dead)
index = (DOCS / "README.md").read_text(encoding="utf-8")
missing = [p.name for p in LIVING if p.name != "README.md" and f"({p.name})" not in index]
check("docs/README.md lists every living document", not missing, missing)

print(f"\n{sum(ok)}/{len(ok)} checks - {'ALL PASSED' if all(ok) else 'SOME FAILED'}")
sys.exit(0 if all(ok) else 1)
