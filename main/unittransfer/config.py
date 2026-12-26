"""Persistent settings + transfer log for the Unit Transfer tool.

Everything is stored in one data folder, the program's own ``config/`` unless
``UT_DATA_DIR`` names another, so nothing leaks into the game folders:
  config/settings.json   -> {"med2_root": "...", "last_source": "...", "last_dest": "..."}
  config/transfers.json  -> list of transfer records (for the log + undo)

Backups for in-place transfers live under ``config/backups/<transfer_id>/``.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
#: What the toolkit keeps for the person. An installed copy names a folder of the
#: user's in ``UT_DATA_DIR``, because its program folder is cleared and replaced. The
#: updates it downloads stay in the program's own ``config/updates`` all the same: the
#: updater swaps whole folders, which takes one drive (:mod:`unittransfer.updater`).
CONFIG_DIR = Path(os.path.abspath(os.environ["UT_DATA_DIR"])) if os.environ.get("UT_DATA_DIR") else PROJECT_ROOT / "config"
BACKUP_DIR = CONFIG_DIR / "backups"
SETTINGS_PATH = CONFIG_DIR / "settings.json"
LOG_PATH = CONFIG_DIR / "transfers.json"


#: One writer at a time within this process - two threads racing on the same temp
#: name would have each other's bytes, which is the bug this is here to stop.
_WRITE_LOCK = threading.Lock()

#: Held from the read to the write by everything that changes the log or the
#: settings. The server answers several requests at once: two saves that each read
#: the log, added their record and wrote it back left one record, and the other
#: save had no Undo (2026-12-25).
STATE_LOCK = threading.RLock()

#: Seconds to wait before each new try of :func:`replace`, about one and a quarter in all.
_REPLACE_WAITS = (0.01, 0.02, 0.04, 0.08, 0.16, 0.32, 0.64)


def replace(src, dst) -> None:
    """``os.replace``, tried again while Windows says the file is in use.

    A virus scanner or the search index opens what was just written for a moment,
    and a page may be reading the file being replaced. ``os.replace`` fails at once
    then, "Access is denied", and the save with it: five of them in one person's
    Armory Studio log (2026-12-25). A name somebody really holds still raises.
    """
    for wait in _REPLACE_WAITS:
        try:
            return os.replace(src, dst)
        except PermissionError:
            time.sleep(wait)
    os.replace(src, dst)


#: path -> ((size, mtime_ns), the file's TEXT). :func:`get_med2_root` is called
#: on every mod the server resolves - that was a disk read per icon request - and
#: every one of those reads is also a file handle open on the very file a settings
#: save is trying to rename over. The stat is what tells us we can skip both.
#:
#: The text is cached rather than the parsed object on purpose: callers do
#: ``s = load_settings(); s.update(...)``, and handing out the cached dict would
#: let one of them edit everybody else's copy.
_JSON_CACHE: Dict[str, Any] = {}


def _stamp(path: Path):
    try:
        st = path.stat()
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def _read_json(path: Path, default):
    """Read a config file, remembering its text until it changes on disk.

    Keyed by path and re-read whenever size or mtime moves, so a test that swaps
    :data:`SETTINGS_PATH` and a person editing the file by hand both still work.
    """
    key = str(path)
    stamp = _stamp(path)
    hit = _JSON_CACHE.get(key)
    body = hit[1] if hit is not None else None
    # GONE is not the same as BUSY, and the fallback below is only for busy. A
    # file that no longer exists really has no contents, and remembering the last
    # ones made a deleted settings file invisible for the rest of the run - the
    # tool went on reporting a MED2 root that had been removed. `os.replace` never
    # leaves the destination missing, so nothing legitimate lands here.
    if stamp is None and not path.exists():
        _JSON_CACHE.pop(key, None)
        return default
    if hit is None or hit[0] != stamp:
        try:
            body = path.read_text(encoding="utf-8")
        except OSError:
            # Windows makes the destination briefly unopenable while a writer's
            # os.replace goes through, and answering "there are no settings" for
            # those few microseconds is exactly the bug this file is fixing. What
            # we read last is far closer to the truth than an empty default.
            if body is None:
                return default
        else:
            _JSON_CACHE[key] = (stamp, body)
    try:
        return json.loads(body)
    except ValueError:
        return default


def _write_json(path: Path, obj) -> None:
    _write_text(path, json.dumps(obj, indent=2, ensure_ascii=False))


def _write_text(path: Path, body: str) -> None:
    """Write a config file so a concurrent reader never sees a half-written one.

    ``Path.write_text`` truncates and then writes, and the server is threaded:
    while the page's ``POST /api/settings`` was inside that gap, any other
    request resolving a mod called :func:`get_med2_root` -> :func:`load_settings`,
    read a truncated file, got ``{}`` back and concluded the machine had no
    Medieval II install - so every mod vanished for that instant and the request
    404'd. It was invisible because the page's GET helper retries; the retry
    always landed after the write finished. Measured as a real 404 on
    ``/api/codeview`` the moment an editor saved the ``code_view`` toggle and
    opened a record in the same breath.

    A temp file plus ``os.replace`` closes it: the rename is atomic on Windows
    and POSIX alike, so a reader sees either the old file or the new one. It also
    means a crash mid-write can no longer lose the settings outright.

    :func:`replace` waits out a reader that has the destination open at that instant,
    which under a burst of icon requests happens often enough to measure. Losing the
    write would put the same bug back the other way round.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with _WRITE_LOCK:
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        try:
            tmp.write_text(body, encoding="utf-8")
            replace(tmp, path)
            # our own write is authoritative straight away, whatever the
            # filesystem's mtime resolution has to say about it
            _JSON_CACHE[str(path)] = (_stamp(path), body)
        finally:
            try:
                tmp.unlink()
            except OSError:
                pass                  # the replace consumed it, which is the norm


# ---- settings -----------------------------------------------------------
def load_settings() -> Dict[str, Any]:
    return _read_json(SETTINGS_PATH, {})


def save_settings(**kw) -> Dict[str, Any]:
    with STATE_LOCK:
        s = load_settings()
        s.update({k: v for k, v in kw.items() if v is not None})
        _write_json(SETTINGS_PATH, s)
    return s


def detect_med2_root() -> Optional[str]:
    """Look up the install path from the registry, same key + value the game's own
    installers write (`med2_mod_installer.iss` reads it as ``AppPath`` under
    ``SOFTWARE\\SEGA\\Medieval II Total War``). A 32-bit installer's writes land in
    the WOW6432Node view on 64-bit Windows, so both views are tried explicitly
    rather than relying on this process's own bitness.
    """
    if sys.platform != "win32":
        return None
    import winreg
    key_path = r"SOFTWARE\SEGA\Medieval II Total War"
    for flags in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY, 0):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path, 0,
                                 winreg.KEY_READ | flags) as key:
                value, _ = winreg.QueryValueEx(key, "AppPath")
        except OSError:
            continue
        if value and Path(value).is_dir():
            return value
    return None


def get_med2_root() -> Optional[str]:
    """The saved root, falling back to a registry-detected install when unset."""
    return load_settings().get("med2_root") or detect_med2_root()


def get_rome_root() -> Optional[str]:
    """Rome: Total War's folder as Settings has it; "" when it was never given. Unlike
    Medieval II's it is not looked up unasked, so nobody finds Rome in their mod list who
    did not put it there."""
    return load_settings().get("rome_root") or ""


#: Where vanilla building art is looked for when the user hasn't pointed
#: elsewhere. Since Phase 98f the art is read out of the game itself (its
#: data/ui, then its packs: ``buildings.game_ui``) and nothing ships with the
#: toolkit; a folder here is only for a machine whose game has neither - a
#: ``vanilla_ui`` packed by ``dev/release/pack_vanilla_ui.py``, or a raw folder
#: somebody unpacked themselves.
VANILLA_UI_DIRS = (PROJECT_ROOT / "vanilla_ui", PROJECT_ROOT / "unpackaded_vanilla_ui")


def get_vanilla_ui_root() -> Optional[Path]:
    """Folder holding vanilla building art, packed or raw - or None.

    Mods ship only the building icons they changed and let the game fall back to
    the vanilla ones, so without this the browser would show a placeholder for
    most of a mod's buildings. Optional: absent just means more placeholders.
    """
    saved = load_settings().get("vanilla_ui_root")
    cands = ((Path(saved),) if saved else ()) + VANILLA_UI_DIRS
    for cand in cands:
        if cand.is_dir():
            return cand
    return None


def get_vanilla_ancillary_dir() -> Optional[Path]:
    """Folder holding the GAME's own ``ui/ancillaries`` pictures - or None.

    Not the same thing as :func:`get_vanilla_ui_root`, which holds *building*
    art (its manifest says so) and no ancillary pictures at all. Reading one as
    the other is why every ancillary reusing a stock picture was reported as a
    blank slot: the fallback it was checked against could never contain it.

    Vanilla ships these inside its ``.pack`` archives, so there is usually
    nothing on disk to point at and this answers None - which means "cannot be
    checked", not "the picture is missing". A user who unpacks the UI can set
    ``vanilla_ancillaries_dir`` and get the check back.
    """
    saved = load_settings().get("vanilla_ancillaries_dir")
    cands = [Path(saved)] if saved else []
    root = get_med2_root()
    if root:
        cands.append(Path(root) / "data" / "ui" / "ancillaries")
    for cand in cands:
        try:
            if cand.is_dir() and any(cand.iterdir()):
                return cand
        except OSError:
            continue
    return None


# ---- derived data (caches) ----------------------------------------------
#: Cached so the probe below runs once per launch, not once per icon.
_cache_dir: Optional[Path] = None


def _cache_candidates():
    """Where the decoded-icon cache may live, best first.

    Deliberately NOT next to the app. Unzipping the toolkit inside OneDrive or
    Dropbox puts a *synced* folder in the middle of every icon read, and a synced
    file can be dehydrated into a cloud placeholder: reading it then blocks on a
    download that can take seconds, or fails outright with ``OSError: [Errno 22]``.
    Measured on this machine - 400 cached icons took over two minutes to read back
    out of a OneDrive folder, with the server's own liveness heartbeat queued
    behind them. ``config/`` stays where it is because it is the user's own data
    and it is small; a cache is recomputable and has no reason to be synced.

    Same folder as the log's fallback, so the tool leaves one stray directory
    rather than two.
    """
    local = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME")
    if local:
        yield Path(local) / "UnitTransfer" / "cache"
    home = Path.home()
    if str(home) != ".":
        yield home / ".cache" / "unit-transfer"
    yield Path(tempfile.gettempdir()) / "UnitTransfer" / "cache"
    yield PROJECT_ROOT / ".cache"          # last resort: better than no cache


def cache_dir(sub: str = "") -> Path:
    """A writable folder for derived data, created. Falls back until one works."""
    global _cache_dir
    if _cache_dir is None:
        for cand in _cache_candidates():
            try:
                cand.mkdir(parents=True, exist_ok=True)
                probe = cand / ".writable"
                probe.write_bytes(b"1")
                probe.unlink()
                _cache_dir = cand
                break
            except OSError:
                continue
        else:
            _cache_dir = Path(tempfile.gettempdir())
    out = _cache_dir / sub if sub else _cache_dir
    try:
        out.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return out


# ---- transfer log -------------------------------------------------------
#: How the log writes a path into :data:`BACKUP_DIR`, whatever that folder is. The
#: words are where it is in a portable copy, whose server runs in the program's
#: folder, so a version up to 2.5.6 finds the backups by them too.
_KEPT = "config/backups/"


def _slashes(path) -> str:
    return str(path).replace("\\", "/")


def _with_backups(rec: Dict[str, Any], turn) -> Dict[str, Any]:
    """``rec`` with ``turn`` done to each path it holds into the backups."""
    out, man = dict(rec), rec.get("manifest") or {}
    if rec.get("backup_root"):
        out["backup_root"] = turn(rec["backup_root"])
    if man.get("ext_backed_up") or man.get("outside_backed_up"):
        out["manifest"] = man = dict(man)
        if man.get("ext_backed_up"):
            man["ext_backed_up"] = [{**e, "backup": turn(e.get("backup") or "")} for e in man["ext_backed_up"]]
        if man.get("outside_backed_up"):
            man["outside_backed_up"] = [[path, turn(kept)] for path, kept in man["outside_backed_up"]]
    return out


def _line(rec: Dict[str, Any]) -> str:
    """``rec`` as the log holds it: its backups named from the data folder on, so
    that a folder moved or copied elsewhere still undoes what is in it."""
    base = _slashes(BACKUP_DIR) + "/"

    def turn(path):
        s = _slashes(path)
        return _KEPT + s[len(base):] if os.path.normcase(s).startswith(os.path.normcase(base)) else path
    return json.dumps(_with_backups(rec, turn), ensure_ascii=False)


def load_log() -> List[Dict[str, Any]]:
    """Every record, each with full paths to its backups. One written up to 2.5.6
    holds the path they had then: when this data folder has them they are here now."""
    base, here = _slashes(BACKUP_DIR) + "/", None
    out = []
    for rec in _read_json(LOG_PATH, []):
        rid = "/" + str(rec.get("id") or "") + "/"

        def turn(path):
            nonlocal here
            s = _slashes(path)
            if s.startswith(_KEPT):
                return str(BACKUP_DIR / s[len(_KEPT):])
            at = (s + "/").find(rid)
            if at < 0 or s.startswith(base):
                return path
            if here is None:
                here = {p.name for p in BACKUP_DIR.iterdir()} if BACKUP_DIR.is_dir() else set()
            return str(BACKUP_DIR / s[at + 1:]) if rid.strip("/") in here else path
        out.append(_with_backups(rec, turn))
    return out


#: The log's records as they are written, one a line, with the file they were read
#: from. A save writes its own record's JSON and not that of every one before it:
#: on a log of 7,585 records the rest was 2.3 seconds of each save.
_LOG_LINES: List[Any] = [None, []]


def _log_lines() -> List[str]:
    at = (str(LOG_PATH), _stamp(LOG_PATH))
    if at[1] is None or _LOG_LINES[0] != at:
        _LOG_LINES[:] = [at, [_line(e) for e in load_log()]]
    return _LOG_LINES[1]


def _write_log(lines: List[str]) -> None:
    _write_text(LOG_PATH, "[\n" + ",\n".join(lines) + "\n]\n")
    _LOG_LINES[:] = [(str(LOG_PATH), _stamp(LOG_PATH)), lines]


def save_log(entries: List[Dict[str, Any]]) -> None:
    """The whole log. Hold :data:`STATE_LOCK` from the ``load_log`` before it."""
    with STATE_LOCK:
        _write_log([_line(e) for e in entries])


def append_log(record: Dict[str, Any]) -> None:
    line = _line(record)
    with STATE_LOCK:
        _write_log(_log_lines() + [line])


def update_log(transfer_id: str, **changes) -> None:
    named = json.dumps(transfer_id, ensure_ascii=False)
    with STATE_LOCK:
        lines = list(_log_lines())
        for i, line in enumerate(lines):
            if named in line:
                entry = json.loads(line)
                if entry.get("id") == transfer_id:
                    entry.update(changes)
                    lines[i] = _line(entry)
                    return _write_log(lines)


def new_transfer_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


def backup_root_for(transfer_id: str) -> Path:
    return BACKUP_DIR / transfer_id
