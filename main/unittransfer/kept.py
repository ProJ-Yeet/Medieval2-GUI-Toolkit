"""What the page remembers between visits: card maker sessions, the folders exported to,
which sections are folded, a keyframe draft.

Kept here and not by the browser, whose own store starts empty in another browser, in
the toolkit's own window and on another port. The page (``web/js/kept.js``) reads all of
it when it opens and sends what changes. A value is text the page made and only the page
reads; each key is a file of its own in ``config/kept/``, so a save writes one session
and not all of them.
"""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Dict, Optional

from . import config

_LOCK = threading.Lock()


def _folder() -> Path:
    return Path(config.CONFIG_DIR) / "kept"


def read() -> Dict[str, str]:
    out = {}
    for f in sorted(_folder().glob("*.json")):
        try:
            got = json.loads(f.read_text(encoding="utf-8"))
            out[got["key"]] = got["value"]
        except (OSError, ValueError, KeyError, TypeError):
            continue                    # one that does not read is not worth the others
    return out


def write(changes: Dict[str, Optional[str]]) -> None:
    """Each key set to its text, or forgotten where that is None."""
    with _LOCK:
        for key, value in changes.items():
            f = _folder() / (hashlib.sha1(key.encode("utf-8")).hexdigest()[:20] + ".json")
            if value is None:
                f.unlink(missing_ok=True)
            else:
                config._write_json(f, {"key": key, "value": value})
