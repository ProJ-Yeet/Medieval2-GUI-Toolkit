"""The server's route table and the request check in front of it."""
import http.client
import json
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests._tmp import mkdtemp                                    # noqa: E402
from unittransfer import config, origin                           # noqa: E402

config.SETTINGS_PATH = Path(mkdtemp(prefix="ut_routes_")) / "settings.json"
from unittransfer.routes import ALL, ROUTES, apidoc               # noqa: E402
from unittransfer.routes.table import Table, get, marked, post    # noqa: E402
from unittransfer.server import Handler, Registry, _Server        # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


print("== the table ==")


class A:
    @get("/a", "/b")
    def one(self, u, q): return "one"

    @get(prefix="/a/")
    def two(self, u, q): return "two"

    @post("/a")
    def three(self, u, body): return "three"


t = Table([A])
check("an address finds its route", t.find("GET", "/b")(None, None, None) == "one")
check("by verb", t.find("POST", "/a")(None, None, None) == "three" and t.find("POST", "/b") is None)
check("a prefix takes what has no route of its own", t.find("GET", "/a/x") is A.two)
check("and nothing else", t.find("GET", "/ab") is None)


def refused(cls):
    try:
        Table([A, cls])
    except ValueError as e:
        return str(e)
    return ""


class Twice:
    @get("/a")
    def other(self, u, q): pass


class Inside:
    @get(prefix="/a/b/")
    def other(self, u, q): pass


check("two routes for one address are refused, both named",
      "A.one" in refused(Twice) and "Twice.other" in refused(Twice))
check("a prefix inside another is refused", "/a/b/" in refused(Inside))
names = [n for c in ALL for n in vars(c) if not n.startswith("__")]
check("no two areas share a method name", len(names) == len(set(names)))
check("docs/API.md is what the routes say (python -m unittransfer.routes.apidoc)",
      apidoc.OUT.is_file() and apidoc.OUT.read_text(encoding="utf-8") == apidoc.render())

print("\n== who is answered ==")
Handler.registry = Registry(Path(mkdtemp(prefix="ut_routes_cache_")))
srv = _Server(("127.0.0.1", 0), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]
own = f"127.0.0.1:{port}"


def ask(verb="GET", path="/api/ping", body=None, host=own, **headers):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    c.putrequest(verb, path, skip_host=True, skip_accept_encoding=True)
    data = json.dumps(body).encode() if body is not None else b""
    if host:
        c.putheader("Host", host)
    for k, v in headers.items():
        c.putheader(k.replace("_", "-"), v)
    c.putheader("Content-Length", str(len(data)))
    c.endheaders(data)
    r = c.getresponse()
    r.read()
    c.close()
    return r.status


SAVE = dict(verb="POST", path="/api/settings", body={"routes_test": 1})
saved = lambda: "routes_test" in config.load_settings()           # noqa: E731
check("a program with no browser headers", ask() == 200)
check("the page itself", ask(Origin=f"http://{own}", Sec_Fetch_Site="same-origin") == 200)
check("the page opened as localhost", ask(host=f"localhost:{port}", Origin=f"http://localhost:{port}") == 200)
check("a link to it from another site", ask(path="/", Sec_Fetch_Site="cross-site", Sec_Fetch_Mode="navigate") == 200)
check("NOT another site's POST", ask(**SAVE, Origin="https://evil.example", Content_Type="text/plain") == 403)
check("NOT one from a sandboxed frame", ask(**SAVE, Origin="null") == 403)
check("NOT another program's page on this computer", ask(**SAVE, Origin="http://127.0.0.1:3000") == 403)
check("NOT another site's picture or script tag", ask(Sec_Fetch_Site="cross-site", Sec_Fetch_Mode="no-cors") == 403)
check("NOT a name pointed at this computer (DNS rebinding)",
      ask(host=f"evil.example:{port}", Origin=f"http://evil.example:{port}") == 403)
check("NOT its heartbeat either", ask("POST", "/api/bye", Origin="https://evil.example") == 403)
check("and none of those saved anything", not saved())
check("while the page's own save does", ask(**SAVE, Origin=f"http://{own}") == 200 and saved())
check("an IPv6 loopback name is ours", origin.refusal({"Host": "[::1]:8756"}) is None)
check("an address nobody answers is a 404", ask(path="/api/no_such_thing") == 404
      and ask("POST", "/api/no_such_thing", body={}) == 404)

print("\n== a page that goes away ==")
import logging                                                    # noqa: E402
import socket                                                     # noqa: E402
import struct                                                     # noqa: E402
import time                                                       # noqa: E402
from unittransfer.logutil import log                              # noqa: E402

faults, broken = [], []
grab = logging.Handler(logging.WARNING)
grab.emit = faults.append
log.addHandler(grab)
srv.handle_error = lambda request, address: broken.append(sys.exc_info()[1])
for _ in range(20):
    s = socket.create_connection(("127.0.0.1", port))
    # closed with a reset, as a browser drops a request it no longer wants
    s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0))
    s.sendall(f"GET / HTTP/1.1\r\nHost: {own}\r\n\r\n".encode())
    s.recv(1)
    s.close()
time.sleep(1)
check("20 dropped requests are no fault in the log", not faults)
check("and the next one is answered", ask() == 200)
srv.shutdown()

print("\n== what a path from the page can reach ==")
import inspect                                                    # noqa: E402
import re                                                         # noqa: E402
import urllib.parse                                               # noqa: E402
from tests import _minimod                                        # noqa: E402

top = Path(mkdtemp(prefix="ut_routes_mod_"))
mod = top / "game" / "mods" / "M"
_minimod.write(mod, [_minimod.unit("Spearmen")], [_minimod.entry("swords")])
MARK = "nobody outside this folder may read this"
for d in (top, top / "game", top / "game" / "mods"):
    (d / "secret.txt").write_text(MARK, encoding="utf-8")
config.save_settings(med2_root=str(top / "game"))


class Probe(Handler):
    registry = Registry(Path(mkdtemp(prefix="ut_routes_probe_")))

    def __init__(self, verb, path, body=None):
        self.command, self.path, self.headers, self.body, self.got = verb, path, {}, body, (0, b"")
        getattr(self, "do_" + verb)()

    def _read_body(self):
        return dict(self.body)

    def _send(self, code, body, ctype, headers=None):
        self.got = (code, body)


up = ["../" * n + "secret.txt" for n in range(1, 7)]
OUT = up + [p.replace("/", "\\") for p in up] + ["data/" + p for p in up] + [
    str(top / "secret.txt"), (top / "secret.txt").as_posix()]
KEYS = r'"(rel|path|file|src|url|entry|name|stem|folder|page|target|out|dest)"'
check("the mod itself is read", Probe("GET", "/api/units?mod=M").got[0] == 200)
tries, read, faults = 0, set(), set()
log.setLevel(logging.CRITICAL)
for cls in ALL:
    for fn in marked(cls):
        verb, paths, _prefix = fn.route
        text = inspect.getsource(fn) + "".join(
            inspect.getsource(getattr(cls, h)) for h in set(re.findall(r"self\.(_\w+)\(", inspect.getsource(fn)))
            if h in vars(cls))
        keys = sorted(set(re.findall(KEYS, text)))
        for p in paths:
            if verb == "POST" and not p.endswith("plan"):
                continue                   # a plan writes nothing; the rest may
            for bad in OUT if keys else ():
                asked = [f"{p}?mod=M&kind=modfile&{k}=" + urllib.parse.quote(bad, safe="") for k in keys]
                for probe in ([Probe("GET", a) for a in asked] if verb == "GET"
                              else [Probe("POST", p, {"mod": "M", **{k: bad for k in keys}})]):
                    tries += 1
                    if MARK.encode() in probe.got[1]:
                        read.add(p)
                    if verb == "GET" and probe.got[0] == 500:
                        faults.add(p)
log.setLevel(logging.DEBUG)
check(f"{tries:,} tries through every route that takes a path read nothing outside the mod"
      + (f": {sorted(read)}" if read else ""), tries > 1000 and not read)
check("and none of them was answered as a fault of the toolkit"
      + (f": {sorted(faults)}" if faults else ""), not faults)

print(f"\n{sum(ok)}/{len(ok)} checks - {'ALL PASSED' if all(ok) else 'SOME FAILED'}")
sys.exit(0 if all(ok) else 1)
