"""The keyframe editor's projects (Phase 149g): its keys kept as files.

What the page saves into a mod is every frame; the keys they were filled in
from are kept here, one ``.json`` each under ``config/animations/``, to go on
with later or to send to someone. The page writes and reads what is in one
(``akProject`` in ``akedit.js``, ``akProjectOn`` in ``akcore.js``, which checks
it: a file may come from anyone); this module only keeps them by name.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Dict, List

from . import config
from . import i18n as _i18n

#: what the list says about each
SAID = ("skeleton", "action", "mod")


class ProjectError(ValueError):
    pass


def folder() -> Path:
    return config.CONFIG_DIR / "animations"


def _file(name: str) -> Path:
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name or "")).strip(" .")[:80]
    if not stem:
        raise ProjectError(_i18n.msg("eng.animproj.needs_name", "give the project a name"))
    return folder() / f"{stem}.anim.json"


def names() -> List[Dict]:
    """Every project, the newest first."""
    out = []
    for f in folder().glob("*.anim.json"):
        try:
            data, when = json.loads(f.read_text(encoding="utf-8")), f.stat().st_mtime
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            out.append({"name": f.name[:-len(".anim.json")], "time": when,
                        "when": time.strftime("%Y-%m-%d %H:%M", time.localtime(when)),
                        **{k: str(data.get(k) or "") for k in SAID}})
    return sorted(out, key=lambda p: -p["time"])


def load(name: str) -> Dict:
    try:
        return json.loads(_file(name).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProjectError(_i18n.msg("eng.animproj.not_read", "{name} could not be read", name=repr(name))) from exc


def save(name: str, project: Dict) -> str:
    """Write it under ``name``, over one of the same name; gives the name kept."""
    path = _file(name)
    if not isinstance(project, dict) or not project.get("clip"):
        raise ProjectError(_i18n.msg("eng.animproj.nothing", "there are no keys to keep"))
    text = json.dumps(project, separators=(",", ":"))
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(text, encoding="utf-8")
    part.replace(path)
    return path.name[:-len(".anim.json")]


def delete(name: str) -> None:
    _file(name).unlink(missing_ok=True)
