"""The transfer log and the settings when several requests save at once, and what a
save costs on a long log (2026-12-25)."""
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests._tmp import mkdtemp                                    # noqa: E402
from unittransfer import config                                   # noqa: E402

tmp = Path(mkdtemp(prefix="ut_logw_"))
config.SETTINGS_PATH, config.LOG_PATH = tmp / "settings.json", tmp / "transfers.json"
ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def at_once(jobs):
    gate = threading.Barrier(len(jobs))
    ts = [threading.Thread(target=lambda j=j: (gate.wait(), j())) for j in jobs]
    [t.start() for t in ts]
    [t.join() for t in ts]


print("== several saves at once ==")


def save(i):
    config.append_log({"id": f"job{i}", "applied": True})
    config.update_log(f"job{i}", strings_bin={"rebuilt": i})


at_once([lambda i=i: save(i) for i in range(24)])
log = config.load_log()
check("every save is in the log", sorted(e["id"] for e in log) == sorted(f"job{i}" for i in range(24)))
check("each with what was added to it afterwards",
      all(e.get("strings_bin") == {"rebuilt": int(e["id"][3:])} for e in log))
at_once([lambda i=i: config.save_settings(**{f"k{i}": i}) for i in range(24)])
check("every setting saved at once is kept", all(config.load_settings().get(f"k{i}") == i for i in range(24)))

print("\n== a file somebody else has open ==")
import os                                                         # noqa: E402
import re                                                         # noqa: E402

new, live = tmp / "new.txt", tmp / "live.txt"
live.write_text("old", encoding="utf-8")
new.write_text("new", encoding="utf-8")
held = open(live, encoding="utf-8")                # as a virus scanner holds what was just written
try:
    os.replace(new, live)
    print("  SKIPPED part: this system renames over an open file")
except PermissionError:
    threading.Timer(0.2, held.close).start()
    config.replace(new, live)
    check("the save waits for it and goes through", live.read_text(encoding="utf-8") == "new")
    new.write_text("newer", encoding="utf-8")
    with open(live, encoding="utf-8"):
        try:
            config.replace(new, live)
            said = False
        except PermissionError:
            said = True
    check("one that is never let go is still an error", said and live.read_text(encoding="utf-8") == "new")
bare = [p.name for p in Path(config.__file__).parent.rglob("*.py")
        if re.search(r"(?<![\w.])os\.replace\(|\btmp\.replace\(\w+\)", p.read_text(encoding="utf-8"))]
check("every module goes through config.replace (two caches and the update worker apart)",
      sorted(bare) == ["config.py", "gamepack.py", "icons.py", "update_worker.py"])

print("\n== the file ==")
old = [{"id": "a", "note": "caf\u00e9 \"quoted\"\nline"}, {"id": "b", "same": "a"}, {"id": "a2"}]
config.LOG_PATH.write_text(json.dumps(old, indent=2), encoding="utf-8")
check("a log written by an older version is read", config.load_log() == old)
config.append_log({"id": "c"})
check("and added to", config.load_log() == old + [{"id": "c"}])
config.update_log("a", undone=True)
check("the record named is the one changed", config.load_log()[0] == {**old[0], "undone": True}
      and config.load_log()[1:] == old[1:] + [{"id": "c"}])
before = config.LOG_PATH.stat().st_mtime_ns
config.update_log("nobody", undone=True)
check("a record that is not there writes nothing", config.LOG_PATH.stat().st_mtime_ns == before)
config.LOG_PATH.write_text(json.dumps(old[:1]), encoding="utf-8")
config.append_log({"id": "d"})
check("a log changed by another program is read again", [e["id"] for e in config.load_log()] == ["a", "d"])
rec = {"id": "e", "n": 1}
config.append_log(rec)
rec["n"] = 2
config.append_log({"id": "f"})
check("changing a record after it was logged does not change the log", config.load_log()[2] == {"id": "e", "n": 1})
config.LOG_PATH.unlink()
config.append_log({"id": "g"})
check("a deleted log starts again", config.load_log() == [{"id": "g"}])

print("\n== a long log ==")
config.save_log([{"id": f"r{i}", "manifest": {"files": [f"data/ui/file_{n}.tga" for n in range(40)]}} for i in range(6000)])
config.update_log("r0", warm=1)
t = time.perf_counter()
config.append_log({"id": "last"})
config.update_log("last", done=1)
cost = time.perf_counter() - t
t = time.perf_counter()
json.dumps(config.load_log(), indent=2)
whole = time.perf_counter() - t
check(f"a save does not write out every record again ({cost * 1000:.0f} ms, all of them take {whole * 1000:.0f} ms)",
      cost < whole)

print(f"\n{sum(ok)}/{len(ok)} checks - {'ALL PASSED' if all(ok) else 'SOME FAILED'}")
sys.exit(0 if all(ok) else 1)
