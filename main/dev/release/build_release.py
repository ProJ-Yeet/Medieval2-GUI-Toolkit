"""Build the shareable release zip: the tool plus a Python runtime, ready to run.

    python main/dev/release/build_release.py          # portable (bundles Python + Pillow)
    python main/dev/release/build_release.py --no-runtime   # code only; needs Python there
    python main/dev/release/build_release.py --version v1.4.0   # name the zip

The point is that the person you send it to installs nothing. The zip carries
Python's official *embeddable* distribution with Pillow already in it, so they
unzip and double-click `Launch-Medieval2-GUI-Toolkit.bat`.

Only the bare minimum ships: `app.py`, `transfer_cli.py`, `Full Cleaner.bat`,
`unittransfer/`, `web/`, the launcher, `Install-Dependencies.bat` and a README.
Never `config/` (personal settings, backups and the transfer log), `.cache/`,
`tests/`, `graphify-out/` or `__pycache__` - shipping `config/` would hand over
someone else's mod paths and undo history.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
#: The launcher and the dependency installer are the two files a person
#: double-clicks, so they live at the top of the repo rather than under main/.
#: Both are copied into the zip, where the layout is flat again.
REPO = ROOT.parent
DIST = ROOT / "dist"
BUILD_CACHE = ROOT / ".cache" / "build"

APP_NAME = "Medieval2-GUI-Toolkit"
# The embeddable build must match the Python that resolves the Pillow wheel.
PY_VERSION = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
PY_TAG = f"{sys.version_info.major}{sys.version_info.minor}"
EMBED_URL = (f"https://www.python.org/ftp/python/{PY_VERSION}/"
             f"python-{PY_VERSION}-embed-amd64.zip")

#: everything the tool needs at runtime, and nothing else
#: Full Cleaner.bat is not run by the tool any more - unittransfer/cleaner.py
#: deletes export_units.txt.strings.bin itself instead. It still ships so anyone
#: who wants the full sweep can copy it into a mod and run it by hand.
#: lua_cli.py ships inside unittransfer/ and the Lua guide and examples inside
#: web/lua/: see UPDATABLE_TOP_LEVEL for why nothing new goes at the top.
INCLUDE_FILES = ("app.py", "transfer_cli.py", "Full Cleaner.bat")
#: vendor/ carries other people's programs the tool runs: KeyForce's light baker and
#: the settlement stretcher. The developer scripts are under dev/ and nothing here
#: reaches them.
INCLUDE_DIRS = ("unittransfer", "web", "vendor")
#: Nothing optional ships beside the app any more. Until Phase 98f the vanilla
#: building art went in as `vanilla_ui/` (35 MB, a rule of its own after four
#: releases forgot it); it is now read out of the player's own game, from its
#: data/ui or its packs, so a release is about 22 MB and `vanilla_ui` is on the
#: forbidden list below: one in the zip is a stale folder, not the art.
#: never ship these, whatever they contain
EXCLUDE_NAMES = {"__pycache__", ".pytest_cache", ".DS_Store"}


def log(msg: str) -> None:
    print(f"  {msg}", flush=True)


def rmtree(path: Path) -> None:
    """Delete a staging tree even when Windows is being difficult.

    A previous build's runtime may still have read-only files or a handle that
    hasn't been released (antivirus, Explorer preview, or a subprocess we only
    just waited on - Windows can keep the handle alive for a moment after the
    process exits), so clear the read-only bit and retry a few times rather than
    failing the build. If it still won't go, say so here, with the real OS
    error, instead of letting the leftovers surface later as a confusing
    "refusing to package".
    """
    import os
    import stat

    # The first failure of an attempt is the cause (the locked file); the ones
    # after it are its knock-on effects ("directory not empty"), so keep the first.
    first_error: OSError | None = None

    def note(err):
        nonlocal first_error
        if first_error is None and isinstance(err, OSError):
            first_error = err

    def on_error(func, p, exc):
        note(exc[1] if isinstance(exc, tuple) else exc)
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError as e:
            note(e)

    # onerror is deprecated from 3.12 and gone in 3.14; onexc replaces it.
    handler = ({"onexc": on_error} if sys.version_info >= (3, 12)
               else {"onerror": on_error})

    for attempt in range(5):
        if not path.exists():
            return
        first_error = None
        shutil.rmtree(path, **handler)
        if not path.exists():
            return
        time.sleep(0.5 * (attempt + 1))
    detail = f"\n  {first_error}" if first_error else ""
    raise SystemExit(
        f"could not remove {path} - close anything using it and retry{detail}")


def _copy_tree(src: Path, dst: Path) -> int:
    n = 0
    for p in sorted(src.rglob("*")):
        if any(part in EXCLUDE_NAMES for part in p.parts):
            continue
        if p.is_dir():
            continue
        target = dst / p.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)
        n += 1
    return n


def stage_app(stage: Path) -> None:
    """Copy the tool's own files into the staging folder."""
    for name in INCLUDE_FILES:
        shutil.copy2(ROOT / name, stage / name)
    total = len(INCLUDE_FILES)
    for name in INCLUDE_DIRS:
        total += _copy_tree(ROOT / name, stage / name)
    log(f"app files: {total}")


def fetch_embed_zip() -> Path:
    """Download (and cache) Python's embeddable distribution."""
    BUILD_CACHE.mkdir(parents=True, exist_ok=True)
    dest = BUILD_CACHE / EMBED_URL.rsplit("/", 1)[-1]
    if dest.exists() and dest.stat().st_size > 1_000_000:
        log(f"runtime: using cached {dest.name}")
        return dest
    log(f"runtime: downloading {EMBED_URL}")
    tmp = dest.with_suffix(".part")
    with urllib.request.urlopen(EMBED_URL, timeout=120) as r, open(tmp, "wb") as fh:
        shutil.copyfileobj(r, fh)
    tmp.replace(dest)
    log(f"runtime: downloaded {dest.stat().st_size / 1e6:.1f} MB")
    return dest


#: Program files in the three libraries that nothing here uses, under site-packages.
#: None of them is signed, and Smart App Control and an antivirus look at each: what
#: does not ship cannot be flagged. The two in bin/ also hold a path of this PC.
UNUSED = ("bin/f2py.exe", "bin/numpy-config.exe",
          "numpy/linalg/lapack_lite.*.pyd", "numpy/_core/_simd.*.pyd",
          "numpy/_core/_multiarray_tests.*.pyd", "numpy/_core/_operand_flag_tests.*.pyd",
          "numpy/_core/_rational_tests.*.pyd", "numpy/_core/_struct_ufunc_tests.*.pyd",
          "numpy/_core/_umath_tests.*.pyd",
          "PIL/_avif.*.pyd", "PIL/_imagingcms.*.pyd", "PIL/_imagingmorph.*.pyd", "PIL/_imagingtk.*.pyd",
          # lupa ships seven Lua runtimes; Lua scripts (luarun.py) use 5.4 only
          "lupa/lua5[1235].*.pyd", "lupa/luajit*.pyd")


def drop_unused(site: Path) -> None:
    """:data:`UNUSED` out of ``site``. A name that is not there any more stops the build:
    a library was laid out anew, and what it brings has to be looked at again."""
    gone = 0
    for pattern in UNUSED:
        found = list(site.glob(pattern))
        if not found:
            raise SystemExit(f"nothing matches {pattern} in the bundled libraries - see UNUSED in {Path(__file__).name}")
        for f in found:
            gone += f.stat().st_size
            f.unlink()
    if not any((site / "bin").iterdir()):
        (site / "bin").rmdir()
    left = [f for f in site.rglob("*") if f.suffix.lower() in (".pyd", ".dll", ".exe")]
    log(f"runtime: {gone / 1e6:.1f} MB of unused program files left out, {len(left)} stay")


def stage_runtime(stage: Path) -> None:
    """Unpack the embeddable Python and install Pillow into it."""
    runtime = stage / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(fetch_embed_zip()) as z:
        z.extractall(runtime)

    # The embeddable build REPLACES sys.path with whatever its `._pth` lists, and
    # ships with site-packages off. Every entry is relative to runtime/, so:
    #   .                  -> runtime/ itself
    #   ..                 -> the app folder, where app.py and unittransfer/ live
    #   Lib\site-packages  -> Pillow, installed below
    # Without `..` the app can't import its own package; without `import site`
    # site-packages is never added. Write the file outright rather than patching.
    for pth in runtime.glob("python*._pth"):
        pth.write_text(
            "\n".join([f"python{PY_TAG}.zip", ".", "..", "Lib\\site-packages",
                       "", "import site", ""]),
            encoding="utf-8")
        log(f"runtime: wrote {pth.name} (app folder + site-packages on sys.path)")

    site = runtime / "Lib" / "site-packages"
    site.mkdir(parents=True, exist_ok=True)
    log("runtime: installing Pillow, numpy and lupa…")
    res = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--upgrade", "--target", str(site),
         "--only-binary=:all:", "Pillow", "numpy", "lupa"],
        capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit("pip install Pillow failed:\n" + res.stdout + res.stderr)
    # pip's bookkeeping is dead weight in a shipped runtime
    for junk in list(site.glob("*.dist-info")) + list(site.glob("*.egg-info")):
        shutil.rmtree(junk, ignore_errors=True)
    for junk in site.rglob("__pycache__"):
        rmtree(junk)
    drop_unused(site)

    ok = subprocess.run([str(runtime / "python.exe"), "-c",
                         "import PIL, numpy, lupa.lua54 as L;from PIL import Image;"
                         "print(PIL.__version__, numpy.__version__, L.LuaRuntime().lua_version)"],
                        capture_output=True, text=True)
    if ok.returncode != 0:
        raise SystemExit("bundled runtime cannot import Pillow, numpy or lupa:\n" + ok.stdout + ok.stderr)
    log(f"runtime: Pillow, numpy and lupa (Lua) {ok.stdout.strip()} verified inside the bundle")

    size = sum(p.stat().st_size for p in runtime.rglob("*") if p.is_file())
    log(f"runtime: {size / 1e6:.1f} MB")


def smoke_test(stage: Path, portable: bool) -> None:
    """Run the staged copy's own preflight - catches a broken bundle before it ships.

    Uses ``--check`` so nothing is served and no browser opens. It runs against
    the staged folder, so a missing file or an unimportable package fails the
    build instead of the person who receives the zip.
    """
    exe = str(stage / "runtime" / "python.exe") if portable else sys.executable
    res = subprocess.run([exe, "app.py", "--check"], cwd=str(stage),
                         capture_output=True, text=True, timeout=120)
    tail = (res.stdout + res.stderr).strip().splitlines()[-12:]
    if res.returncode != 0 or "Startup checks passed" not in (res.stdout + res.stderr):
        raise SystemExit("staged build failed its own startup checks:\n  "
                         + "\n  ".join(tail))
    log("smoke test: the staged build passes its own startup checks")


#: paths that must never end up in a shipped zip. `config/` is the dangerous one:
#: running the staged build (the smoke test does) creates it, and it holds the
#: builder's own mod paths, transfer log and backups.
FORBIDDEN_DIRS = ("config", "__pycache__", ".cache", "dist", "tests", "graphify-out",
                  "vanilla_ui")
FORBIDDEN_SUFFIXES = (".log", ".pyc", ".pyo")
#: transcripts the launcher/troubleshooter write next to themselves at runtime
FORBIDDEN_NAMES = ("launcher-output.txt", "troubleshoot-output.txt")


def clean_stage(stage: Path) -> None:
    """Remove anything the build or the smoke test generated in the staging tree.

    The smoke test runs the staged runtime's own python.exe, which writes
    __pycache__ next to the packages it imports; Windows can still hold a handle
    on those folders for a moment after that process exits. Delete through
    ``rmtree`` so it retries - with ignore_errors the failure was silent and only
    showed up as assert_clean refusing to package.
    """
    removed = 0
    for name in FORBIDDEN_DIRS:
        for d in list(stage.rglob(name)):
            if d.is_dir():
                rmtree(d)
                removed += 1
    for p in list(stage.rglob("*")):
        if p.is_file() and (p.suffix.lower() in FORBIDDEN_SUFFIXES
                            or p.name in FORBIDDEN_NAMES):
            p.unlink(missing_ok=True)
            removed += 1
    if removed:
        log(f"cleaned {removed} generated item(s) out of the staging folder")


def assert_clean(stage: Path) -> None:
    """Refuse to ship a zip containing personal or generated files."""
    bad = []
    for p in stage.rglob("*"):
        rel = p.relative_to(stage)
        if any(part in FORBIDDEN_DIRS for part in rel.parts) or (
                p.is_file() and (p.suffix.lower() in FORBIDDEN_SUFFIXES
                                 or p.name in FORBIDDEN_NAMES)):
            bad.append(str(rel))
    if bad:
        raise SystemExit("refusing to package - these must not ship:\n  "
                         + "\n  ".join(bad[:20])
                         + (f"\n  …and {len(bad) - 20} more" if len(bad) > 20 else ""))
    log("verified: no config/, logs or caches in the package")
    new = sorted(p.name for p in stage.iterdir() if p.name not in UPDATABLE_TOP_LEVEL)
    if new:
        raise SystemExit(
            "refusing to package - an installed toolkit's updater rejects the whole update "
            "for a top-level name it does not know:\n  " + "\n  ".join(new)
            + "\nPut it inside unittransfer/, web/ or vendor/ instead.")
    log("verified: every top-level name is one installed updaters accept")


#: The top-level names the oldest updater in the field (v2.4.12's
#: update_worker.COMPONENTS, plus its manifest) accepts. An update is checked by
#: the toolkit already installed, not by the new one, so a name added here only
#: reaches users once every install's own list has it: v2.4.13's first zip added
#: lua/ and lua_cli.py at the top and every v2.4.12 install refused it. Never
#: widen this; ship new things inside an existing folder.
UPDATABLE_TOP_LEVEL = frozenset({
    "app.py", "transfer_cli.py", "Full Cleaner.bat", "Launch-Medieval2-GUI-Toolkit.bat",
    "Install-Dependencies.bat", "Troubleshoot.bat", "README.txt", "LICENSE", "NOTICE",
    "unittransfer", "web", "vendor", "runtime", "release-manifest.json"})


PORTABLE_BAT = r"""@echo off
setlocal
title Medieval 2 GUI Toolkit
cd /d "%~dp0"

rem Everything needed is in this folder - no Python install required. The window
rem shows the startup checks and the unit-card conversions, then closes itself
rem once the server is up (turn on Settings -> Show console window to keep it).
rem
rem It stays open, with the reason, whenever anything is off:
rem   exit 3 = the server started but no browser opened, so this window is the
rem            only place the address is visible.
rem   exit 4 = a DIFFERENT build of the toolkit already holds the port, so this
rem            one was not started and no window was opened.
rem   other  = a real failure.
rem Either way the full detail is in config\server.log.

if not exist "runtime\python.exe" (
    echo.
    echo The bundled Python runtime is missing.
    echo Unzip the WHOLE folder somewhere first - don't run this from inside the zip.
    echo Right-click the .zip -^> "Extract All...", then run this from the extracted folder.
    echo.
    pause
    exit /b 1
)

"runtime\python.exe" app.py %*
set "RC=%errorlevel%"

if "%RC%"=="0" (
    echo.
    echo  Started. This window closes in a few seconds.
    timeout /t 6 >nul 2>&1
    goto :done
)

echo.
if "%RC%"=="3" (
    echo ============================================================
    echo  Medieval 2 GUI Toolkit IS RUNNING - but no browser opened by itself.
    echo ============================================================
    echo.
    echo  Open this address in your browser:   http://127.0.0.1:8756/
    echo.
    echo  Keep this window open while you use the tool, or use the Quit
    echo  button in the tool's settings to stop it.
) else if "%RC%"=="5" (
    echo ============================================================
    echo  Medieval 2 GUI Toolkit IS RUNNING.
    echo ============================================================
    echo.
    echo  Browser opening is disabled. Copy the address printed above.
    echo.
    echo  Keep this window open while you use the tool, or use the Quit
    echo  button in the tool's settings to stop it.
) else if "%RC%"=="4" (
    rem Code 4 = a DIFFERENT build of the toolkit is already on the port. The
    rem message box and the lines above name both builds and their folders; this
    rem window must not suggest the port is merely "taken", because the thing
    rem holding it is the tool itself and reopening it would have handed over the
    rem wrong build - two releases look perfectly healthy side by side.
    echo ============================================================
    echo  Another BUILD of the Medieval 2 GUI Toolkit is already running.
    echo ============================================================
    echo.
    echo  Nothing was started, and no window was opened - the one already
    echo  running is a different copy, and showing it would have given you a
    echo  build you did not launch.
    echo.
    echo  The lines above name both: what is running, and what you launched.
    echo.
    echo  To use the one you just launched, stop the other first: open
    echo  http://127.0.0.1:8756/ and press Quit in its Settings ^(gear icon^),
    echo  then run this again.
    echo.
    echo  To run both at once, give this one its own port:
    echo     Launch-Medieval2-GUI-Toolkit.bat --port 8757
) else (
    echo ============================================================
    echo  Medieval 2 GUI Toolkit exited with an error ^(code %RC%^).
    echo ============================================================
    echo.
    echo  * Port 8756 taken?   run:  Launch-Medieval2-GUI-Toolkit.bat --port 8757
    echo  * Wrong mods folder? set it in the tool's settings ^(gear icon^)
    echo  * Blocked by antivirus/SmartScreen? unblock the folder and retry.
    echo.
    echo  Full log:  config\server.log
    echo  For a diagnostic you can share, run:  Troubleshoot.bat
)
echo.
pause

:done
endlocal
exit /b %RC%
"""

TROUBLESHOOT_BAT = r"""@echo off
setlocal
title Medieval 2 GUI Toolkit - Troubleshoot
cd /d "%~dp0"

rem Run this when Launch-Medieval2-GUI-Toolkit.bat doesn't work. It never closes on its own,
rem and writes everything to troubleshoot-output.txt to send on for help.

echo ============================================================
echo  Medieval 2 GUI Toolkit - diagnostic
echo ============================================================
echo.

echo ==== %DATE% %TIME% ==== > "troubleshoot-output.txt"

echo [1/4] Folder contents >> "troubleshoot-output.txt"
dir /b >> "troubleshoot-output.txt" 2>&1

echo [2/4] Bundled runtime >> "troubleshoot-output.txt"
if exist "runtime\python.exe" (
    echo runtime\python.exe FOUND >> "troubleshoot-output.txt"
    "runtime\python.exe" -c "import sys;print(sys.version);print(sys.executable)" >> "troubleshoot-output.txt" 2>&1
    "runtime\python.exe" -c "import PIL;print('Pillow',PIL.__version__)" >> "troubleshoot-output.txt" 2>&1
) else (
    echo runtime\python.exe MISSING - the folder was not fully extracted >> "troubleshoot-output.txt"
)

echo [3/4] Startup checks >> "troubleshoot-output.txt"
if exist "runtime\python.exe" (
    "runtime\python.exe" app.py --check >> "troubleshoot-output.txt" 2>&1
)

echo [4/4] Recent server log >> "troubleshoot-output.txt"
if exist "config\server.log" (
    powershell -NoProfile -Command "Get-Content 'config\server.log' -Tail 60" >> "troubleshoot-output.txt" 2>&1
) else (
    echo config\server.log does not exist >> "troubleshoot-output.txt"
)

type "troubleshoot-output.txt"

echo.
echo ============================================================
echo  Saved to troubleshoot-output.txt - send that file on for help.
echo ============================================================
echo.
pause
endlocal
"""

README = """Medieval 2 GUI Toolkit - edit Medieval II: Total War mods
=======================================================

Getting started
---------------
1. Unzip this whole folder somewhere (Desktop is fine). Don't run it from
   inside the zip.
2. Double-click **Launch-Medieval2-GUI-Toolkit.bat**.
3. A window appears with the startup checks, then your browser opens the tool.
   The window closes on its own once everything is up.
4. First run only: click the gear icon and point it at your Medieval II
   install folder - the one containing a `mods` folder.

{runtime_note}

Using it
--------
* Pick a **From** mod and a **To** mod at the top.
* Browse units by faction, filter by type/class/era, or search.
* Click a unit, then **Transfer to <mod>**.
* Set the options, hit **Preview** to see exactly what will change, then
  **Apply**.
* Every transfer is undoable from the clock icon - it backs up each file it
  touches first.
* Portable builds check official GitHub releases and download newer versions in
  the background. A verified update installs automatically on the next launch
  or restart. Settings, sessions and backups stay in config/. Settings has an
  automatic-update switch, status and Check now. Source checkouts are never
  overwritten; locally changed application files require a manual update.

The other modes
---------------
The dropdown in the top-left corner switches what you are working on:

* **Unit Editor** - one mod instead of two. Click a unit to edit every EDU
  field, its name and description, the battle-model entries it uses, to build a
  new unit from it, or to delete it.
* **BMDB Editor** - the mod's whole battle_models.modeldb. Browse and edit any
  entry, even ones no unit points at, and use **Clean up BMDB** to find the
  entries nothing references, the soldier-only entries that could share an
  existing model, and the files under unit_models nothing mentions. Nothing is
  deleted: you choose a folder and everything ticked is moved there, laid out
  like the mod itself so it can be pasted straight back - and the whole removal
  is undoable from the clock icon like anything else.
* **Unit Sounds** - the mod's voice bank, which decides what a unit's soldiers
  shout when you select them. Three tabs: units with no voice entry, units with
  one, and entries whose unit no longer exists. Pick the unit to copy the
  sounds from and the row is ready; **Set all shown to copy** does a whole
  filtered list at once. It writes the voice bank AND the matching accent /
  voice_type lines in the EDU, because a unit is silent unless those two agree.
* **Buildings** - the mod's export_descr_buildings.txt, as a picture grid of
  every building line. Open one and you get a tab per level with its icons, its
  name and description, its cost, build time, material and settlement size, its
  capabilities, its upgrade path, and - the main event - its recruitment: which
  units it trains, the starting pool, the per-turn refill, the cap, the starting
  experience and the conditions on each, as rows or as a card grid. Add or
  remove units, filter the list to one faction, and hit the pencil on any unit
  to jump straight into the Unit Editor and back again with everything you had
  typed still there.

  Requirements are edited as a list of conditions rather than typed: factions
  come as a checklist of real in-game names with the code name in brackets,
  events carry their title out of historic_events.txt, and hidden resources and
  religions show which regions they actually apply to. If you let a faction
  recruit a unit it doesn't own, the editor says so and saving puts it right.

  The upgrade path is drawn as a graph - lines branch, and one of DaC's is a
  single root with everything hanging off it - and every building in it is
  clickable.

  Building icons are per culture, so there is a culture picker in the sidebar.
  Mods ship only the art they changed, so anything missing falls back to the
  base game's own art, read straight out of your game's packs (nothing is
  unpacked), then to another culture's, then to a drawn placeholder. The badge on each picture says which you are looking at.

What gets carried across
------------------------
The unit's EDU entry, its localised name and description, its battle models and
all their meshes/textures/sprites, its unit card and info card, its mount, its
projectile, its voice, and - for artillery - its full siege engine: the
descr_engines block, the engine skeletons and animations, the meshes, bone maps,
collision models, and the textures baked inside those meshes.

Things it warns you about rather than guessing: missing animations, files the
destination mod overrides, and effects/sounds it can't port.

Stopping it
-----------
Close the browser tab, or use the Quit button in the tool's settings.

Something went wrong?
---------------------
**The window opened and closed and nothing happened.**
That usually means the tool started fine but your browser didn't open by
itself. The tool is still running - open this address manually:

    http://127.0.0.1:8756/

If that page loads, everything is working. (Newer builds keep the window open
and tell you when this happens.)

**Still stuck?** Run **Troubleshoot.bat**. It never closes on its own, prints
what it finds, and saves `troubleshoot-output.txt` - send that file on for help.

Every run is logged in detail to `config\\server.log` (or, if this folder can't
be written, to `%LOCALAPPDATA%\\UnitTransfer\\server.log`).

To re-run just the startup checks:

    {check_cmd}
"""


def write_docs(stage: Path, portable: bool) -> None:
    (stage / "Launch-Medieval2-GUI-Toolkit.bat").write_text(
        PORTABLE_BAT if portable else (REPO / "Launch-Medieval2-GUI-Toolkit.bat").read_text(
            encoding="utf-8"),
        encoding="utf-8")
    if portable:
        (stage / "Troubleshoot.bat").write_text(TROUBLESHOOT_BAT, encoding="utf-8")
    # Ship the standalone installer either way: even the portable build's
    # bundled runtime can be missing/blocked (antivirus, partial extract), and
    # someone running from source needs it as the auto-install fallback.
    (stage / "Install-Dependencies.bat").write_text(
        (REPO / "Install-Dependencies.bat").read_text(encoding="utf-8"),
        encoding="utf-8")
    # The GPLv3 asks for its text and the copyright notices to go with every copy.
    for name in ("LICENSE", "NOTICE"):
        (stage / name).write_text((REPO / name).read_text(encoding="utf-8"), encoding="utf-8")
    note = ("Nothing else to install - Python and the image library are already\n"
            "inside this folder (`runtime\\`)."
            if portable else
            "This build does NOT include Python. Run Install-Dependencies.bat first:\n"
            "it installs Python for you (downloaded from python.org, your user only,\n"
            "no administrator prompt, added to PATH) along with the image library.\n"
            "After that, Launch-Medieval2-GUI-Toolkit.bat works on its own.")
    cmd = ("runtime\\python.exe app.py --check" if portable else "py app.py --check")
    (stage / "README.txt").write_text(
        README.format(runtime_note=note, check_cmd=cmd), encoding="utf-8")


#: Every ``Something.bat`` named in the text we ship. Deliberately no spaces in
#: the pattern - a filename may contain them, but so does the prose around it,
#: and "Double-click Launch-X.bat" would come back as one long "filename".
_BAT_MENTION = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.bat")

#: Names we have shipped under before, which no longer exist. A spaced name
#: cannot be found by the pattern above, so the ones we know about are checked
#: literally: this is exactly the drift that shipped v2.3.4 with an
#: Install-Dependencies.bat pointing at a launcher the zip did not contain.
_RETIRED_NAMES = ("Launch-Medieval 2 GUI Toolkit.bat",)

#: Files that SHIP but are not instructions, and are therefore not scanned.
#:
#: `Full Cleaner.bat` is a payload, not documentation: a 2023 cleaning script
#: whose every line is `if exist <path> del <path>`, run inside a mod folder to
#: strip hundreds of leftovers. The names in it are files to DELETE IF PRESENT,
#: which is the opposite of a name that has to exist - line 119 removes a
#: stray `dac.bat` from a Divide and Conquer install, and the check read that
#: as the build promising somebody a `dac.bat` to run. It blocked v2.3.5, the
#: first build cut after the check landed.
#:
#: The distinction the check is really making is **prose that tells a person to
#: run something**, so the thing to exclude is a script, not a sentence.
_NOT_INSTRUCTIONS = ("full cleaner.bat",)


def assert_docs_name_real_files(stage: Path) -> None:
    """Every .bat the shipped text tells someone to run has to BE in the zip.

    A name in a README is an instruction, and an instruction that names a file
    nobody has is worse than no instruction: the person tries it, it fails, and
    the failure looks like the tool is broken rather than the sentence.

    Scripts we merely carry are skipped - see :data:`_NOT_INSTRUCTIONS`.
    """
    have = {p.name.lower() for p in stage.iterdir() if p.is_file()}
    bad: list[str] = []
    docs = [d for d in sorted(stage.glob("*.bat")) + sorted(stage.glob("*.txt"))
            if d.name.lower() not in _NOT_INSTRUCTIONS]
    for doc in docs:
        text = doc.read_text(encoding="utf-8", errors="replace")
        mentions = set(_BAT_MENTION.findall(text))
        mentions |= {name for name in _RETIRED_NAMES if name in text}
        for mention in sorted(mentions):
            if mention.lower() not in have:
                bad.append(f"{doc.name} names {mention!r}, which is not in the build")
    if bad:
        raise SystemExit("refusing to ship: the instructions name files that do not "
                         "exist.\n  " + "\n  ".join(bad)
                         + "\n  Rename the file or fix the text so the two agree.")
    log(f"verified: every .bat named in the docs exists ({len(have)} files in root)")


def make_zip(stage: Path, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    files = [p for p in sorted(stage.rglob("*")) if p.is_file()]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            z.write(p, Path(APP_NAME) / p.relative_to(stage))
    log(f"zipped {len(files)} files")
    return out


def write_update_manifest(stage: Path) -> None:
    """Authorize only this build's shipped files for future automatic updates."""
    import hashlib
    import json
    version = re.search(r'__version__ = "([^"]+)"', (stage / "unittransfer/__init__.py").read_text(encoding="utf-8")).group(1)
    files = {}
    for p in sorted(stage.rglob("*")):
        if p.is_file():
            files[p.relative_to(stage).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    (stage / "release-manifest.json").write_text(json.dumps(
        {"schema": 1, "version": version, "files": files}, indent=2), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-runtime", action="store_true",
                    help="don't bundle Python (target PC must have it installed)")
    ap.add_argument("--out", default=None, help="output .zip path")
    ap.add_argument("--version", default=None,
                    help="name the build for a release (e.g. v1.4.0) instead of today's date")
    args = ap.parse_args(argv)
    portable = not args.no_runtime

    # A release asset wants to say which version it is; a throwaway build only
    # needs to say when it was made.
    stamp = args.version or time.strftime("%Y%m%d")
    name = f"{APP_NAME}-{stamp}" + ("" if portable else "-noruntime")
    stage = DIST / name
    print(f"Building {name} ({'portable' if portable else 'code only'})")
    if stage.exists():
        rmtree(stage)
    stage.mkdir(parents=True)

    stage_app(stage)
    if portable:
        stage_runtime(stage)
    write_docs(stage, portable)
    assert_docs_name_real_files(stage)
    smoke_test(stage, portable)
    clean_stage(stage)        # the smoke test just created config/ and __pycache__
    assert_clean(stage)
    if portable:
        write_update_manifest(stage)

    out = Path(args.out) if args.out else DIST / f"{name}.zip"
    make_zip(stage, out)
    print(f"\n{out}")
    print(f"  {out.stat().st_size / 1e6:.1f} MB - send this to anyone; "
          f"they unzip it and run 'Launch-Medieval2-GUI-Toolkit.bat'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
