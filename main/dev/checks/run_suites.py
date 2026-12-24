"""Run the test suites in the background: no browser tab, no console window.

    python main/dev/checks/run_suites.py                  # every suite
    python main/dev/checks/run_suites.py test_cas test_edbimport
    run_suites.bat                                        # the same, hidden

Six at once (the suite is CPU-bound; one full pass is about twenty minutes on
this machine), the longest of the last pass first, each under a 900 s limit, each with ``UT_NO_BROWSER=1`` so a
suite that launches the real app (``test_startup`` does, twice) opens no tab
in the default browser. Each suite runs with no console window of its own.
The page's own suites (``tests/test_*.js``) run under node beside the Python ones;
without node each is skipped and says so. Until 2026-12-25 nothing ran them, and six
had been broken for weeks. The suites in ``TIMED`` assert wall-clock times, so they run one at a time
after the others have finished.

A suite that could not check something says so: a ``SKIPPED`` line, and
``SKIPPED part:`` for one section of it. Those are counted apart from the
passes and listed with their reasons, so lost coverage can be seen.

The report is written next to this file as ``suite_report.txt``, one line per
failed suite with its first failing checks and then one per thing not checked,
and ``suite_report.json`` with
every suite. ``suite_report.txt`` says RUNNING until the pass is done, so a
glance tells whether it has finished.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAIN = HERE.parents[1]
REPORT = HERE / "suite_report.txt"
WORKERS = 6
LIMIT = 900
#: they fail when five others are competing for the processor
TIMED = ("test_codeview", "test_factionaudit", "test_mapcheck", "test_mapquery", "test_stratscene")
#: the ways the suites say something was not checked
SKIP = re.compile(r"\bSKIPPED\b|\[(?:skip|SKIP)\]|^\s*skip |\bskipping\b"
                  r"|(?:^|[(;:)-]\s*)skipped\b|\b(?:is|are) skipped\b"
                  r"|^\s*\(.*\bskipped\b.*\)\s*$")
#: a check's own line, or the app's log, may use the word without meaning it
NOT_SKIP = re.compile(r"\[(?:OK|ok|FAIL)\s*\]|^\d\d:\d\d:\d\d ")
#: No console window for a suite, nor for anything a suite starts in turn.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _python() -> str:
    """python.exe beside whichever interpreter runs this, pythonw.exe included:
    a suite's own output has to come back through a pipe, and pythonw has none."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").is_file():
        return str(exe.parent / "python.exe")
    return str(exe)


def skips(lines) -> tuple:
    """``(the whole suite was skipped, the lines saying what was not checked)``.

    Whole when nothing was checked and it left on saying so.
    """
    found = [ln.strip() for ln in lines if SKIP.search(ln) and not NOT_SKIP.search(ln)]
    whole = (bool(found) and lines[-1].strip() == found[-1]
             and not any("[OK" in ln for ln in lines))
    return whole, list(dict.fromkeys(found))


def longest_first(names) -> list:
    """By the seconds of the last report, so a long suite does not start last and
    stretch the pass. One with no time yet is taken to be long."""
    try:
        secs = {r["suite"]: r["secs"] for r in
                json.loads((HERE / "suite_report.json").read_text(encoding="utf-8"))}
    except (OSError, ValueError, KeyError, TypeError):
        secs = {}
    return sorted(names, key=lambda n: -secs.get(n, LIMIT))


def _command(name: str) -> list:
    script = MAIN / "tests" / f"{name}.js"
    if not script.is_file():
        return [_python(), "-m", f"tests.{name}"]
    node = shutil.which("node")
    return [node, str(script)] if node else [_python(), "-c", "print('SKIPPED - needs node')"]


def run(name: str) -> dict:
    t = time.time()
    env = {**os.environ, "UT_NO_BROWSER": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        r = subprocess.run(_command(name), cwd=MAIN, env=env,
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=LIMIT, creationflags=NO_WINDOW)
        text, code = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired:
        text, code = f"TIMEOUT after {LIMIT} s", -1
    lines = text.strip().splitlines()
    fails = [ln.strip() for ln in lines
             if "[FAIL]" in ln or re.match(r"^\w+(\.\w+)*(Error|Exception)( \[\w+\])?:", ln.strip())
             or ln.startswith("TIMEOUT")]
    whole, missed = skips(lines) if code == 0 and lines else (False, [])
    return {"suite": name, "code": code, "secs": round(time.time() - t),
            "fails": fails[:8], "last": lines[-1] if lines else "",
            "skipped": whole, "skips": missed}


def main(argv) -> int:
    names = argv or sorted(p.stem for kind in ("py", "js") for p in (MAIN / "tests").glob(f"test_*.{kind}"))
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    REPORT.write_text(f"RUNNING since {started}: {len(names)} suite(s)\n", encoding="utf-8")
    t0 = time.time()
    order = longest_first(names)
    with ThreadPoolExecutor(WORKERS) as ex:
        results = list(ex.map(run, [n for n in order if n not in TIMED]))
    results += [run(n) for n in order if n in TIMED]
    results.sort(key=lambda r: r["suite"])
    bad = [r for r in results if r["code"] != 0]
    whole = [r for r in results if r["skipped"]]
    part = [r for r in results if r["skips"] and not r["skipped"]]
    out = [f"{len(results)} suites, {len(bad)} failed, {len(whole)} skipped, "
           f"{len(part)} with skipped parts, {round(time.time() - t0)} s "
           f"(started {started}, finished {time.strftime('%H:%M:%S')})", ""]
    for r in bad:
        out.append(f"{r['suite']} ({r['secs']} s): {r['last']}")
        out += [f"    {f[:200]}" for f in r["fails"][:4]]
    for title, rows in (("skipped", whole), ("with skipped parts", part)):
        if rows:
            out += ["", f"{title}:"]
            out += [f"    {r['suite']}: {ln[:200]}" for r in rows for ln in r["skips"]]
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")
    (HERE / "suite_report.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(out[0])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
