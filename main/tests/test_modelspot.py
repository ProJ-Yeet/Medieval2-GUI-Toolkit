"""The place where a modeldb stopped reading: shown, mended by hand, checked, saved.

An error that names line 8,287 of a 350,000 line file is no help to somebody whose
editor will not open it. The page's "Show me the place" gets that part of the file
(:func:`modelspot.read`), marks where reading stopped and the number that probably
did it, and every edit is checked against the whole file before it is written.

    python -m tests.test_modelspot
"""
import json
import shutil
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp
from unittransfer import config, modeldb, modelspot, transfer
from unittransfer.mod import Mod
from unittransfer.server import Handler, Registry, _Server

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def nm(v):
    return f"{len(v)} {v}"


TEX, NRM, SPR = "units/a.texture", "units/a_norm.texture", "sprites/a.spr"


def entry(name, factions=("aztecs", "denmark", "slave")):
    main = [x for f in factions for x in (nm(f), nm(TEX), nm(NRM), nm(SPR))]
    att = [x for f in factions for x in (nm(f), nm(TEX), nm(NRM) + " 0")]
    return "\n".join([nm(name), "1 1", nm(f"units/{name}.mesh") + " 6400", str(len(factions)), *main,
                      str(len(factions)), *att, "1", nm("None"), nm("MTW2_Spear") + " 0",
                      "1", nm("MTW2_Spear_primary"), "0", "16 -0.09 0 0 -0.35 0.8 0.6"]) + "\n"


NAMES = [f"unit_{k:03d}" for k in range(40)]
GOOD = (f"{len(modeldb.ARCHIVE_MAGIC)} {modeldb.ARCHIVE_MAGIC} 0 0 0 0 0 {len(NAMES) + 1} 0 0\n"
        + nm("blank") + " " + " ".join(["0"] * 39) + "\n" + "".join(map(entry, NAMES)))
#: unit_020's second normal map says it is three characters longer than it is
at = GOOD.index(nm(NRM), GOOD.index(nm(NRM), GOOD.index(nm("unit_020"))) + 5)
WRONG = GOOD[:at] + str(len(NRM) + 3) + GOOD[at + len(str(len(NRM))):]
LINE = WRONG.count("\n", 0, at) + 1

tmp = Path(_tmp.mkdtemp(prefix="ut_modelspot_"))
config.CONFIG_DIR = tmp / "cfg"
config.BACKUP_DIR = config.CONFIG_DIR / "backups"
config.SETTINGS_PATH = config.CONFIG_DIR / "settings.json"
config.LOG_PATH = config.CONFIG_DIR / "transfers.json"
root = tmp / "med2" / "mods" / "M"
path = root / "data" / "unit_models" / "battle_models.modeldb"
path.parent.mkdir(parents=True)
(root / "data" / "export_descr_unit.txt").write_text(";\n")
config.save_settings(med2_root=str(tmp / "med2"), run_full_cleaner=False)


def put(text, eol="\n"):
    path.write_bytes(text.replace("\n", eol).encode(modeldb.ENCODING))


def on_disk():
    return path.read_bytes().decode(modeldb.ENCODING)


def spot():
    return modelspot.read(Mod(root))


def marked(s, kind):
    """The text a mark covers, and the file line it is on."""
    m = next((m for m in s["marks"] if m["kind"] == kind), None)
    return m and (s["text"].split("\n")[m["line"] - s["start"]][m["col"] - 1:m["col"] - 1 + m["len"]], m["line"])


def body(s, text):
    return {"mod": "M", "sig": s["sig"], "start": s["start"], "lines": s["lines"], "text": text}


httpd = None
try:
    print("\n== a name's length three too high ==")
    put(WRONG)
    s = spot()
    check("the message is the reader's own", "runs off the end" in s["error"] and "unit_020" in s["error"])
    check("the wrong number is marked, on its line", marked(s, "cause") == (str(len(NRM) + 3), LINE))
    check("and where the reading stopped, below it", marked(s, "stop") and marked(s, "stop")[1] == LINE + 1)
    lines = WRONG.split("\n")
    check("the text is the file's own lines, numbered from start",
          s["text"].split("\n") == lines[s["start"] - 1:s["start"] - 1 + s["lines"]])
    check("the whole model being read is there, from its name",
          s["start"] <= WRONG[:WRONG.index(nm("unit_020"))].count("\n") + 1)
    check("but not the whole file", s["lines"] < s["total"])

    print("\n== the edit is checked against the whole file ==")
    mended = s["text"].split("\n")
    mended[LINE - s["start"]] = nm(NRM)
    mended = "\n".join(mended)
    p = modelspot.plan(Mod(root), body(s, mended))
    pay = p.payload()
    check("a right edit reads, with the number of models", pay["ok"] and pay["reads"] == len(NAMES)
          and not pay["warnings"])
    check("one line changes, by its number in the file",
          pay["counts"]["changed"] == 1 and pay["hunks"][0]["at"] == LINE)
    check("nothing is written by a check", on_disk() == WRONG)
    worse = s["text"].replace(nm("unit_020"), "9 unit_020", 1)
    pay = modelspot.plan(Mod(root), body(s, worse)).payload()
    check("a wrong edit says where it stops now, and may still be saved",
          pay["ok"] and pay["reads"] is None and "stopped making sense" in pay["warnings"][0])
    check("no edit is nothing to change", modelspot.plan(Mod(root), body(s, s["text"])).errors)
    put(WRONG + " ")
    check("a file changed since is not written over", modelspot.plan(Mod(root), body(s, mended)).errors)

    print("\n== Windows line breaks, a lone one among them ==")
    crlf = WRONG.replace("\n", "\r\n").replace("\r\n", "\n", 7)
    path.write_bytes(crlf.encode(modeldb.ENCODING))
    s = spot()
    check("the page gets plain lines", "\r" not in s["text"] and marked(s, "cause")[1] == LINE)
    p = modelspot.plan(Mod(root), body(s, mended))
    check("every line break is the one it was",
          p.data.decode(modeldb.ENCODING) == crlf.replace(f"{len(NRM) + 3} {NRM}", nm(NRM), 1))

    print("\n== other damage ==")
    put(GOOD)
    check("a file that reads says so", spot()["reads"] == len(NAMES))
    k = GOOD.index("3\n" + nm("aztecs"), GOOD.index(nm("unit_007")))
    put(GOOD[:k] + "4" + GOOD[k + 1:])
    s = spot()
    check("a list's count one too high is the number marked, and named",
          marked(s, "cause") == ("4", GOOD.count("\n", 0, k) + 1)
          and "list says it holds 4" in s["error"] and "only 3 read" in s["error"])
    put(GOOD.replace("0.8 0.6\n" + nm("unit_031"), "0.8 x.6\n" + nm("unit_031"), 1))
    check("a word where a number belongs is marked itself",
          marked(spot(), "stop")[0] == "x.6" and marked(spot(), "cause") is None)
    put(GOOD.replace(f" {len(NAMES) + 1} 0 0\n", f" {len(NAMES) + 5} 0 0\n", 1))
    s = spot()
    check("the count of models is marked on the first line", marked(s, "cause") == (str(len(NAMES) + 5), 1))
    put(GOOD[:GOOD.index("0.8 0.6", GOOD.index(nm("unit_039")))])
    s = spot()
    check("a file cut off is marked at its last line",
          next(m for m in s["marks"] if m["kind"] == "stop")["line"] == s["total"])
    # a model taken out in the window: the count is put right as the file is next read
    put(WRONG)
    s = spot()
    a = WRONG[:WRONG.index(nm("unit_020"))].count("\n") + 1 - s["start"]
    left = s["text"].split("\n")
    del left[a:a + entry("unit_020").count("\n")]
    pay = modelspot.plan(Mod(root), body(s, "\n".join(left))).payload()
    check("deleting the broken model is a fix too, with the count to follow",
          pay["reads"] == len(NAMES) - 1 and not pay["warnings"] and pay["notes"])

    print("\n== over HTTP: the offer, the save, the undo ==")
    put(WRONG)
    Handler.registry = Registry(tmp / "icons")
    httpd = _Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    BASE = f"http://127.0.0.1:{httpd.server_address[1]}"

    def ask(url, data=None):
        req = urllib.request.Request(BASE + url, None if data is None else json.dumps(data).encode(),
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    code, out = ask("/api/bmdb/entry?mod=M&name=unit_001")
    check("the refusal offers the place", code == 409 and out.get("spot") == {
        "mod": "M", "file": "data/unit_models/battle_models.modeldb"})
    s = ask("/api/modelspot/file?mod=M")[1]
    check("the place comes over HTTP, its message marked for translation",
          marked(s, "cause")[1] == LINE and s["error"] in s.get("_i18n", {}))
    code, out = ask("/api/modelspot/plan", body(s, mended))
    check("checked, not written", out["plan"]["reads"] == len(NAMES) and on_disk() == WRONG)
    code, out = ask("/api/modelspot/apply", body(s, mended))
    check("saved: the file is whole", on_disk() == GOOD and out.get("id"))
    check("the screen that failed opens", ask("/api/bmdb/entries?mod=M")[1]["count"] == len(NAMES))
    transfer.undo(out["id"])
    check("Undo puts the file back, byte for byte", on_disk() == WRONG)
    check("a mod without the file is told so", "error" in ask("/api/modelspot/file?mod=nope")[1])
finally:
    if httpd:
        httpd.shutdown()
        httpd.server_close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
print(f"{sum(ok)}/{len(ok)} checks - "
      + ("ALL PASSED" if all(ok) else f"{len(ok) - sum(ok)} FAILED"))
sys.exit(0 if all(ok) else 1)
