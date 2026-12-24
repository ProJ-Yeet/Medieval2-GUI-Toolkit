"""Parser/writer for data/descr_mount.txt (M2TW mount definitions).

A unit's EDU ``mount`` field names a mount defined here, and that definition's
``model`` field names the battle_models.modeldb entry to use:

    type                gondor horse        ;;;;;  Gondor Cavalry
    class               horse
    model               mount_gondor_horse
    radius              1.2
    ...

So transferring a mounted unit needs THREE things in the destination: the EDU
block, this mount definition, and the mount's modeldb entry. Missing the mount
definition leaves a dangling ``mount`` reference and the unit never shows up.

Blocks start at a line whose first token is ``type`` (same shape as the EDU) and
run until the next one. Each block's verbatim text is kept so a transfer can
append it unchanged. ``;`` starts a comment.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from . import keyblock as kb
from .keyblock import line_kv as _line_kv

ENCODING = "latin-1"

#: A mount name not already used in the destination (one helper for all three
#: descr_* readers; see :func:`unittransfer.keyblock.unique_name`).
unique_mount_name = kb.unique_name


@dataclass
class Mount:
    type: str = ""
    mount_class: str = ""
    model: str = ""                  # -> battle_models.modeldb entry name
    raw: str = ""                    # verbatim block text
    #: M2EX's `models { skeleton X  a b c }`: `model` is then X, whose skeleton
    #: moves the mount, and these are what is drawn, one to a horse
    pool: List[str] = field(default_factory=list)
    driver_model: str = ""           # M2EX: `driver_offset x, y, z, model <entry>`

    def entries(self) -> List[str]:
        """Every modeldb entry the mount needs, its skeleton's first."""
        return list(dict.fromkeys(e for e in (self.model, *self.pool, self.driver_model) if e))

    def content_key(self):
        """Everything defining the mount EXCEPT its name (for dedup compare)."""
        out = []
        for line in self.raw.splitlines():
            k, v = _line_kv(line)
            if k and k != "type":
                out.append((k.lower(), v.lower()))
        return tuple(out)

    def content_equals(self, other: "Mount") -> bool:
        return self.content_key() == other.content_key()


@dataclass
class MountFile:
    preamble: str = ""
    mounts: List[Mount] = field(default_factory=list)

    def by_type(self) -> Dict[str, Mount]:
        return {m.type: m for m in self.mounts}

    def get(self, name: str) -> Optional[Mount]:
        if not name:
            return None
        exact = self.by_type().get(name)
        if exact is not None:
            return exact
        low = name.lower()                      # mount names are case-insensitive
        for m in self.mounts:
            if m.type.lower() == low:
                return m
        return None

    def to_text(self) -> str:
        return self.preamble + "".join(m.raw for m in self.mounts)


def _parse_block(raw: str) -> Mount:
    m = Mount(raw=raw)
    inside = False
    for line in raw.splitlines():
        k, v = _line_kv(line)
        if inside:
            words = f"{k} {v}".replace("{", " ").split()
            if words and words[0].lower() == "skeleton":
                m.model = " ".join(words[1:])
            else:
                inside = "}" not in words
                m.pool += [w for w in words if w != "}"]
            continue
        if k == "models":
            inside = True
        elif k == "driver_offset":
            words = v.replace(",", " ").split()
            if len(words) > 4 and words[4].lower() not in ("null", "undefined"):
                m.driver_model = words[4]
        if k == "type" and not m.type:
            m.type = v
        elif k == "class" and not m.mount_class:
            m.mount_class = v
        elif k == "model" and not m.model:
            m.model = v
    return m


def parse_text(text: str) -> MountFile:
    lines = text.splitlines(keepends=True)
    starts: List[int] = []
    for i, line in enumerate(lines):
        s = line.lstrip()
        if s.startswith(";"):
            continue
        if s.startswith("type") and (len(s) == 4 or s[4].isspace()):
            starts.append(i)
    if not starts:
        return MountFile(preamble=text, mounts=[])
    out = MountFile(preamble="".join(lines[:starts[0]]))
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        out.mounts.append(_parse_block("".join(lines[start:end])))
    return out


def parse_file(path: str | Path) -> MountFile:
    p = Path(path)
    if not p.exists():
        return MountFile()
    # Read WITHOUT letting the platform decide what a line ending is: `to_text`
    # is a pure splice of these raws, so whatever comes in goes back out. With
    # universal newlines a file mixing CRLF and lone LF (Third Age Reforged
    # ships one) came back longer than it went in, which is the one thing these
    # modules promise not to do.
    return parse_text(kb.read_text(p, ENCODING))


def rewrite_mount_raw(raw: str, *, type_new: Optional[str] = None,
                      model_map: Optional[Dict[str, str]] = None) -> str:
    """Copy of a block with its ``type`` and/or ``model`` value rewritten.

    Indentation and trailing ``;`` comments are preserved; ``model_map`` is keyed
    by lowercased model name (modeldb entries are stored lowercased).
    """
    model_map = {k.lower(): v for k, v in (model_map or {}).items()}
    out: List[str] = []
    done_type = inside = False
    for line in raw.splitlines(keepends=True):
        k = _line_kv(line)[0]
        if inside or k == "driver_offset":      # names of entries among other words
            code = kb.code_of(line)
            inside = inside and "}" not in code
            swapped = re.sub(r"[^\s,{}]+", lambda w: model_map.get(w.group(0).lower(), w.group(0)), code)
            out.append(line.replace(code, swapped, 1) if code else line)
            continue
        inside = k == "models"
        body = line.rstrip("\r\n")
        eol = line[len(body):]
        stripped = body.lstrip()
        indent = body[:len(body) - len(stripped)]
        parts = stripped.split(None, 1)
        key = parts[0] if parts else ""
        rest = parts[1] if len(parts) > 1 else ""
        # split value from its trailing comment
        if ";" in rest:
            i = rest.index(";")
            value, comment = rest[:i], rest[i:]
        else:
            value, comment = rest, ""
        ws = value[len(value.rstrip()):]        # spacing before the comment
        val = value.rstrip()

        new_val = None
        if key == "type" and type_new is not None and not done_type:
            new_val, done_type = type_new, True
        elif key == "model" and val.lower() in model_map:
            new_val = model_map[val.lower()]

        if new_val is None:
            out.append(line)
        else:
            sep = stripped[len(key):len(stripped) - len(stripped[len(key):].lstrip())]
            out.append(f"{indent}{key}{sep}{new_val}{ws}{comment}{eol}")
    return "".join(out)

