"""One worker of :mod:`settlestretch`: battle layouts made wider, each into a folder.

    python stretchjob.py <job.json> <number>

The work is M2EX Total Mod's (``vendor/settlement_stretch``, MIT), run in a
process of its own so the toolkit stays quick and a stop is a kill. The job
file has ``lists``, one list of layouts per worker: each its ``name``, its
``files`` by kind, its ``out`` folder, and the scale asked for. One JSON line
is printed per layout: what it got, or why it was left out.
"""
import json
import os
import re
import sys
from pathlib import Path

VENDOR = Path(__file__).resolve().parents[1] / "vendor" / "settlement_stretch"
sys.path.insert(0, str(VENDOR))
import stretch  # noqa: E402
import worldfile  # noqa: E402

#: a battle map is this many metres across and cannot grow
MAP = 1728
#: how far from the middle a wall may stand, so the besiegers still have room
REACH = 575.0
GATE = re.compile(rb"[\w/ -]+gate_anims/[\w -]+\.anim")

_effect = worldfile.Reader.L_Effect


def _closing_effect(self, v):
    # A layout ends with one plain effect. Where it is the first in the file it
    # is 81 bytes, or 83 with its matrix's class named again (41 of the 161 layouts of
    # Divide and Conquer and SSHIM, none of which could be read before).
    if "StrId" not in self.info and "M4" in self.info and len(self.d) - self.o == 83:
        self.take(2)
    _effect(self, v)


worldfile.Reader.L_Effect = _closing_effect
# a mod's largest cities have more ground than the reader's own limit allows
worldfile.Reader.count.__defaults__ = (60_000_000,)


def reach_of(world: bytes) -> float:
    """How far from the middle the farthest man on a wall top stands."""
    r = worldfile.Reader(world)
    r.obj("Package")
    return max((max(abs(p[0]), abs(p[1])) for m in r.marks if m[0] == "ranks" for rank in m[3] for p in rank),
               default=0.0)


def fitting(files: dict, asked: float):
    """The scale a layout can take, at most ``asked``, and its walls' reach."""
    reach = reach_of(files["world"])
    s = min(asked, REACH / reach) if reach else asked
    ground = stretch.walk_map(files["worldpathfinding"])
    s = min(s, MAP / (2 * max(ground.w, ground.h)))
    return int(s * 1000 + 1e-6) / 1000, reach


def one(job: dict, asked: float) -> dict:
    files = {x: Path(p).read_bytes() for x, p in job["files"].items()}
    s, reach = fitting(files, asked)
    if s < 1.01:
        return {"name": job["name"], "full": True}
    new, _note = stretch.stretch(files, s)
    for x, data in new.items():
        stretch.Edit(x, data)                       # reads to its last byte, or raises
    out = Path(job["out"])
    out.mkdir(parents=True, exist_ok=True)
    changed = [x for x, data in new.items() if data != files[x]]
    for x in new:
        (out / f"layout.{x}").write_bytes(new[x])
    gates = sorted({g.decode("latin-1").strip() for g in GATE.findall(files["world"].lower().replace(b"\\", b"/"))})
    return {"name": job["name"], "scale": s, "reach": round(reach * s, 1), "kinds": sorted(new),
            "changed": changed, "gates": gates, "bytes": sum(map(len, new.values()))}


def main() -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    for layout in job["lists"][int(sys.argv[2])]:
        try:
            row = one(layout, float(job["scale"]))
        except Exception as e:                      # noqa: BLE001 - said per layout, the rest go on
            row = {"name": layout["name"], "error": f"{type(e).__name__}: {e}"[:300]}
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    main()
