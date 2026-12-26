"""Phase 144c: what the page remembers between visits is kept by the server.

    python -m tests.test_kept

It was the browser's own store, which starts empty in another browser, in the
toolkit's own window and on another port. The page's half: ``test_kept.js``.
"""
import json
import sys
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp  # noqa: E402
from unittransfer import config, kept  # noqa: E402
from unittransfer.server import Handler, Registry, _Server  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


tmp = Path(_tmp.mkdtemp(prefix="ut_kept_"))
config.CONFIG_DIR, config.BACKUP_DIR = tmp, tmp / "backups"
config.SETTINGS_PATH, config.LOG_PATH = tmp / "settings.json", tmp / "transfers.json"

print("1) the module")
check("nothing kept yet", kept.read() == {})
odd = "cardgen_sess|Divide_and_Conquer_EUR|Gondor: Fountain Guard/é"
kept.write({odd: '{"c":1}', "cardgen_shut": "[]"})
check("what is written is read, whatever the key holds", kept.read() == {odd: '{"c":1}', "cardgen_shut": "[]"})
kept.write({odd: '{"c":2}'})
check("written again it is replaced, and the others stay", kept.read() == {odd: '{"c":2}', "cardgen_shut": "[]"})
(tmp / "kept" / "0broken.json").write_text("{half a fi", encoding="utf-8")
check("a file that does not read costs nobody the others", len(kept.read()) == 2)
kept.write({odd: None, "never there": None})
check("None forgets it", kept.read() == {"cardgen_shut": "[]"})
threads = [threading.Thread(target=kept.write, args=({f"k{i}": str(i)},)) for i in range(16)]
[t.start() for t in threads]
[t.join() for t in threads]
check("sixteen at once are all kept", all(kept.read().get(f"k{i}") == str(i) for i in range(16)))

print("\n2) over HTTP")
Handler.registry = Registry(tmp / "icons")
httpd = _Server(("127.0.0.1", 0), Handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()


def call(body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}/api/kept",
                                 data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"code": e.code}


check("saved by one page", call({"set": {"armory.folders.Mod": '["unit_models/x"]'}}) == {"ok": True})
check("read by another", call()["kept"]["armory.folders.Mod"] == '["unit_models/x"]')
check("anything but text is refused and nothing of it kept",
      call({"set": {"a": "fine", "b": {"not": "text"}}}).get("code") == 400 and "a" not in call()["kept"])
httpd.shutdown()

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
