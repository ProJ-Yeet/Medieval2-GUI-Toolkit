"""Phase 141: battle settlements made wider, so large units fit their streets.

A compiled layout (``data/settlements/**/<name>.world`` and the files beside
it) stretched sideways up to 1.6 times: streets, gates and wall tops wider,
heights and men as they were. The stretching is M2EX Total Mod's
(``vendor/settlement_stretch``, MIT); this module finds the layouts, runs it in
hidden processes (:mod:`stretchjob`) and writes the result as one job with
backups and one Undo.

* ``plan`` lists the layouts: the mod's own, and the base game's towns, castles
  and forts out of its packs. Nothing is read beyond their sizes.
* ``start`` builds into a folder inside the mod, ``status`` says how far it is,
  ``stop`` leaves the mod untouched. The mod is written only once every layout
  is built; one that could not be is named and left as it was.
* A gate's opening animation has its hinges moved out by the same factor. It is
  shared by layouts, so it takes the widest of them.
* The computer's armies gather at places measured from the gate, and stall the
  game where such a place is off the map: the cannon towers' range and the
  distance the reserve waits behind a broken gate go with it (``settings``).

What is stretched, and by how much, is kept in the mod (:data:`RECORD`), so a
layout is never stretched twice; Undo takes the record back with the files.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

from . import config, gamepack
from . import i18n as _i18n
from .logutil import caught, file_op, log

VENDOR = Path(__file__).resolve().parents[1] / "vendor" / "settlement_stretch"
WORKER = Path(__file__).with_name("stretchjob.py")
RECORD = "settlements/stretched_by_toolkit.json"
KINDS = ("world", "worldcollision", "worldpathfinding", "worldterrain", "worldvegetation", "animinstances",
         "worldpkgdesc")
#: without these there is nothing to stretch
NEEDED = ("world", "worldcollision", "worldpathfinding", "worldterrain")
LOW, HIGH = 1.1, 1.6
WORKERS = 3
#: the base game's own layouts worth offering: its towns and castles, and forts
_GAME = re.compile(r"settlements/(north_european|south_european|middle_eastern|east_european|greek|mesoamerican|aztec)/"
                   r"(castles|settlements)/.+$|settlements/.+/\w*fort_[a-z]$")
_FORT = re.compile(r"(^|_)fort(_|$|-)")

DESCR_WALLS, AI_BATTLE = "descr_walls.txt", "config_ai_battle.xml"


class StretchError(ValueError):
    """Something the user can fix - shown in the UI, not a traceback."""


def _record(mod) -> dict:
    try:
        r = json.loads((Path(mod.data) / RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        r = {}
    return {"layouts": dict(r.get("layouts") or {}), "gates": dict(r.get("gates") or {}),
            "settings": bool(r.get("settings"))}


def _offered(name: str) -> bool:
    """A mod's own layout people fight in: not a farm, rock or watchtower."""
    leaf = name.rsplit("/", 1)[-1].lower()
    return "/ambient_settlements/" not in f"/{name.lower()}" or bool(_FORT.search(leaf))


def layouts(mod) -> List[dict]:
    """``{name, from, bytes, scale}`` per layout: ``name`` is its path under
    ``data/`` without an ending, ``from`` "mod" or "game", ``scale`` what it was
    stretched by already (0: not)."""
    data, done = Path(mod.data), _record(mod)["layouts"]
    out: Dict[str, dict] = {}
    root = data / "settlements"
    for p in sorted(root.rglob("*")) if root.is_dir() else ():
        if p.suffix.lower() != ".world":
            continue
        name = p.with_suffix("").relative_to(data).as_posix()
        beside = {k: p.with_suffix("." + k) for k in KINDS}
        if _offered(name) and all(beside[k].is_file() for k in NEEDED):
            out[name.lower()] = {"name": name, "from": "mod",
                                 "bytes": sum(q.stat().st_size for q in beside.values() if q.is_file())}
    game = gamepack.game_root_of(mod)
    for pack in reversed(gamepack.packs(game)) if game else ():
        for key in pack.entries:
            if not key.startswith("data/settlements/") or not key.endswith(".world"):
                continue
            name = key[5:-6]
            if name in out or not _GAME.match(name):
                continue
            sizes = {k: pack.size_of(f"data/{name}.{k}") for k in KINDS if f"data/{name}.{k}" in pack}
            if all(k in sizes for k in NEEDED):
                out[name] = {"name": name, "from": "game", "bytes": sum(sizes.values())}
    low = {k.lower(): v for k, v in done.items()}
    return [dict(r, scale=low.get(k, 0)) for k, r in sorted(out.items(), key=lambda t: (t[1]["from"] != "mod", t[0]))]


def plan(mod) -> dict:
    rows = layouts(mod)
    return {"mod": mod.name, "rows": rows, "low": LOW, "high": HIGH, "settings": _record(mod)["settings"],
            "free": shutil.disk_usage(mod.root).free}


# ---------------------------------------------------------------------------
# the job

#: running and finished jobs
JOBS: Dict[str, "_Job"] = {}


class _Job:
    def __init__(self, mod, rows: List[dict], scale: float, settings: bool):
        self.id = config.new_transfer_id()
        self.mod, self.rows, self.scale, self.settings = mod, rows, scale, settings
        self.work = Path(mod.root) / f".ut_stretch_{self.id}"
        self.built: List[dict] = []
        self.procs: List[subprocess.Popen] = []
        self.stopped = False
        self.writing = False
        self.result: Optional[dict] = None
        self.lock = threading.Lock()

    def run(self) -> None:
        try:
            self._build()
            with self.lock:
                stopped = self.stopped
                self.writing = not stopped
            if stopped:
                self.result = {"stopped": True}
            else:
                self.result = _write(self)
        except (StretchError, OSError, ValueError) as e:
            self.result = {"error": str(e)}
        except Exception as e:                      # noqa: BLE001 - a thread's error has nowhere else to go
            caught("STRETCH failed: %s", e)
            self.result = {"error": f"{type(e).__name__}: {e}"}
        finally:
            shutil.rmtree(self.work, ignore_errors=True)

    def _files(self, k: int, row: dict) -> dict:
        """The layout's files where a worker can read them, a packed one's read out."""
        data, out = Path(self.mod.data), {}
        for kind in KINDS:
            rel = f"{row['name']}.{kind}"
            if row["from"] == "mod":
                p = data / rel
                if p.is_file():
                    out[kind] = str(p)
                continue
            raw = gamepack.read_bytes(rel, gamepack.game_root_of(self.mod))
            if raw is not None:
                p = self.work / "from" / f"{k}.{kind}"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
                out[kind] = str(p)
        return out

    def _build(self) -> None:
        self.work.mkdir()
        n = max(1, min(WORKERS, len(self.rows), (os.cpu_count() or 2) - 1))
        lists: List[List[dict]] = [[] for _ in range(n)]
        # the biggest first, dealt round, so no worker is left with the long ones
        for i, (k, row) in enumerate(sorted(enumerate(self.rows), key=lambda t: -t[1]["bytes"])):
            if self.stopped:
                return
            lists[i % n].append({"name": row["name"], "files": self._files(k, row), "out": str(self.work / "to" / str(k))})
        job = self.work / "job.json"
        job.write_text(json.dumps({"lists": lists, "scale": self.scale}), encoding="utf-8")
        exe = Path(sys.executable)
        if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").is_file():
            exe = exe.with_name("python.exe")       # pythonw has no pipe to answer through
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        with self.lock:
            if self.stopped:
                return
            self.procs = [subprocess.Popen([str(exe), str(WORKER), str(job), str(i)], stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=flags)
                          for i in range(n)]
        readers = [threading.Thread(target=self._read, args=(p,), daemon=True) for p in self.procs]
        for t in readers:
            t.start()
        for t in readers:
            t.join()
        if not self.stopped:
            seen = {r["name"] for r in self.built}
            self.built += [{"name": r["name"], "error": _i18n.msg("eng.settlestretch.died", "the worker stopped")}
                           for r in self.rows if r["name"] not in seen]

    def _read(self, p: subprocess.Popen) -> None:
        for line in p.stdout:
            try:
                self.built.append(json.loads(line))
            except ValueError:
                pass
        p.wait()


def start(mod, names: List[str], scale: float = HIGH, settings: bool = True) -> dict:
    """Build the named layouts and, once all are built, write them."""
    try:
        scale = float(scale)
    except (TypeError, ValueError):
        scale = HIGH
    scale = min(HIGH, max(LOW, scale))
    if any(j.result is None and j.mod.name == mod.name for j in JOBS.values()):
        raise StretchError(_i18n.msg("eng.settlestretch.running", "this mod's settlements are being widened already"))
    by = {r["name"].lower(): r for r in layouts(mod)}
    rows = []
    for n in dict.fromkeys((x or "").lower() for x in names or []):
        r = by.get(n)
        if r is None:
            raise StretchError(_i18n.msg("eng.settlestretch.no_layout", "{name} is not a settlement of this mod", name=n))
        if r["scale"]:
            raise StretchError(_i18n.msg("eng.settlestretch.twice",
                                         "{name} was widened already; undo that job in the log first", name=r["name"]))
        rows.append(r)
    if not rows:
        raise StretchError(_i18n.msg("eng.settlestretch.nothing", "no settlement was picked"))
    # room for the wider files (up to 1.5 times), those read out of the packs
    # and, on their own drive, the backups
    total, own = sum(r["bytes"] for r in rows), sum(r["bytes"] for r in rows if r["from"] == "mod")
    need = {Path(mod.root): int(total * 1.5) + total - own}
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    if os.stat(config.BACKUP_DIR).st_dev == os.stat(mod.root).st_dev:
        need[Path(mod.root)] += own
    else:
        need[config.BACKUP_DIR] = own
    for where, n in need.items():
        free = shutil.disk_usage(where).free
        if free < n + (200 << 20):
            raise StretchError(_i18n.msg("eng.settlestretch.no_room",
                                         "{where} needs about {need} MB free for this and has {free} MB",
                                         where=where, need=(n >> 20) + 200, free=free >> 20))
    job = _Job(mod, rows, scale, bool(settings))
    JOBS[job.id] = job
    log.info("STRETCH %s: %d layout(s) at %s, id=%s", mod.name, len(rows), scale, job.id)
    threading.Thread(target=job.run, daemon=True).start()
    return {"job": job.id, "total": len(rows)}


def _of(key: str) -> _Job:
    job = JOBS.get(key)
    if job is None:
        raise StretchError(_i18n.msg("eng.settlestretch.no_job", "no such job"))
    return job


def status(key: str) -> dict:
    job = _of(key)
    if job.result is not None:
        return dict(job.result, done=True)
    return {"done": False, "built": len(job.built), "total": len(job.rows), "writing": job.writing}


def stop(key: str) -> dict:
    """Stop before the mod is written; once it is being written, it finishes."""
    job = _of(key)
    with job.lock:
        if not job.writing and job.result is None:
            job.stopped = True
            for p in job.procs:
                if p.poll() is None:
                    p.kill()
    return status(key)


# ---------------------------------------------------------------------------
# writing it


class _Writer:
    """Files put into ``data/``, each one replaced backed up first."""

    def __init__(self, mod, tid: str):
        self.data, self.root = Path(mod.data), config.backup_root_for(tid)
        self.manifest: Dict[str, List[str]] = {"backed_up": [], "created": []}

    def _ready(self, rel: str) -> Path:
        out = self.data / rel
        if rel in self.manifest["backed_up"] or rel in self.manifest["created"]:
            return out
        if out.is_file():
            kept = self.root / "data" / rel
            kept.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(out, kept)
            self.manifest["backed_up"].append(rel)
        else:
            out.parent.mkdir(parents=True, exist_ok=True)
            self.manifest["created"].append(rel)
        return out

    def move(self, src: Path, rel: str) -> None:
        config.replace(src, self._ready(rel))

    def write(self, rel: str, raw: bytes) -> None:
        out = self._ready(rel)
        tmp = out.with_name(out.name + ".new")
        tmp.write_bytes(raw)
        config.replace(tmp, out)

    def drop(self, rel: str) -> None:
        self._ready(rel).unlink()


def _swing(raw: bytes, s: float) -> bytes:
    if str(VENDOR) not in sys.path:
        sys.path.append(str(VENDOR))
    import swing
    return swing.stretch(raw, s)[0]


def _gates(mod, w: _Writer, rec: dict, good: List[dict], warnings: List[str]) -> int:
    want: Dict[str, float] = {}
    for r in good:
        for g in r["gates"]:
            rel = g[5:] if g.startswith("data/") else g
            want[rel] = max(r["scale"], want.get(rel, 0))
    n = 0
    for rel, s in sorted(want.items()):
        had = rec["gates"].get(rel, 1.0)
        if s <= had:
            continue
        src, _where = gamepack.lookup(rel, mod)
        try:
            if src is None:
                raise StretchError(_i18n.msg("eng.settlestretch.no_file", "the file is not there"))
            w.write(rel, _swing(src.read_bytes(), s / had))
        except (ValueError, OSError, IndexError, ArithmeticError) as e:
            warnings.append(_i18n.msg("eng.settlestretch.gate", "{file} keeps its hinges where they were: {why}",
                                      file=rel, why=e))
            continue
        except Exception as e:                      # noqa: BLE001 - struct.error, numpy's LinAlgError
            warnings.append(_i18n.msg("eng.settlestretch.gate", "{file} keeps its hinges where they were: {why}",
                                      file=rel, why=f"{type(e).__name__}: {e}"))
            continue
        rec["gates"][rel] = s
        n += 1
    return n


def _settings(mod, w: _Writer, scale: float, reach: float, warnings: List[str]) -> int:
    """The three values that go with it, changed only where a file holds
    exactly what the base game has. How far a gate may be from the middle, the
    longest tower range and 40 m together have to stay on the map."""
    fits = int((864 - 40 - reach) / 1.1 / 10) * 10 - 10
    todo = [(AI_BATTLE, b"<offset>100</offset>", b"<offset>%d</offset>" % round(100 * scale), 1),
            (AI_BATTLE, b"<advance-timer>2.0</advance-timer>", b"<advance-timer>0.0</advance-timer>", 1)]
    if fits < 290:
        todo.append((DESCR_WALLS, b"bombard_shot, 290,", b"bombard_shot, %d," % fits, 2))
    n = 0
    for rel, old, new, times in todo:
        p = Path(mod.data) / rel
        raw = p.read_bytes() if p.is_file() else None
        if raw is None:
            warnings.append(_i18n.msg("eng.settlestretch.setting_no_file",
                                      "{file} is not in this mod, so {value} was not changed", file=rel,
                                      value=old.decode()))
        elif raw.count(old) != times:
            warnings.append(_i18n.msg("eng.settlestretch.setting_other",
                                      "{file} does not hold {value} where the base game does, so it was left as it is",
                                      file=rel, value=old.decode()))
        else:
            w.write(rel, raw.replace(old, new))
            n += 1
    return n


def _write(job: _Job) -> dict:
    mod = job.mod
    number = {r["name"]: k for k, r in enumerate(job.rows)}
    good = [r for r in job.built if r.get("scale")]
    failed = [{"name": r["name"], "why": r["error"]} for r in job.built if r.get("error")]
    full = [r["name"] for r in job.built if r.get("full")]
    if not good:
        return {"error": _i18n.msg("eng.settlestretch.none_built", "none of these settlements could be widened"),
                "failed": failed, "full": full}
    rec, warnings, w = _record(mod), [], _Writer(mod, job.id)
    try:
        for r in good:
            for kind in r["kinds"]:
                w.move(job.work / "to" / str(number[r["name"]]) / f"layout.{kind}", f"{r['name']}.{kind}")
            rec["layouts"][r["name"]] = r["scale"]
            file_op("WRITE", Path(mod.data) / f"{r['name']}.world", f"widened {r['scale']} times")
        gates = _gates(mod, w, rec, good, warnings)
        changed = 0
        if job.settings and not rec["settings"]:
            changed = _settings(mod, w, max(r["scale"] for r in good), max(r["reach"] for r in good), warnings)
            rec["settings"] = bool(changed)
        w.write(RECORD, json.dumps(rec, indent=1, sort_keys=True).encode("utf-8"))
    except BaseException:
        from . import transfer
        transfer._put_back(w.data, w.root, w.manifest)
        raise
    summary = _i18n.msg("eng.settlestretch.summary", "{n} battle settlements widened in {mod}", n=len(good), mod=mod.name)
    config.append_log({
        "id": job.id, "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "models", "action": "settlements widened",
        "source": mod.name, "source_root": str(mod.root), "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": "", "resolved_type": "", "options": {"scale": job.scale, "settings": job.settings},
        "applied": True, "undone": False, "note": "", "summary": summary, "warnings": warnings,
        "manifest": w.manifest, "backup_root": str(w.root),
    })
    log.info("STRETCH %s: %d written, %d failed, %d gate animation(s), %d setting(s), id=%s",
             mod.name, len(good), len(failed), gates, changed, job.id)
    return {"ok": True, "id": job.id, "summary": summary, "warnings": warnings, "failed": failed, "full": full,
            "gates": gates, "settings": changed, "rows": [{"name": r["name"], "scale": r["scale"]} for r in good]}
