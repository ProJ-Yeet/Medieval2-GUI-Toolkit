"""The place where battle_models.modeldb stopped reading, to be mended by hand.

A modeldb is a third of a million lines on a big mod, more than a browser text box
holds and more than Notepad likes, and :mod:`unittransfer.rawtext` leaves it out for
that reason. An error that names line 8,287 is then no help to anyone. So the page
opens the part of the file around the spot instead (:func:`read`): the model being
read, with where the reading stopped marked, and the number that probably did it
when the reader can name one.

An edit is checked against the whole file before anything is written
(:func:`plan`), and one that does not mend it may still be saved: a file broken in
three places is mended one place at a time. The write is Raw text's own
(:func:`rawtext.apply`), so it is backed up and the Log undoes it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Tuple

from . import i18n as _i18n
from . import modeldb, rawtext

REL = "unit_models/battle_models.modeldb"

#: lines shown before and after the spot; the whole model being read is always there
BEFORE, AFTER = 60, 40


def _bytes(mod) -> Tuple[Path, bytes]:
    path = Path(mod.modeldb_path)
    if not path.is_file():
        raise rawtext.RawError(_i18n.msg("eng.rawtext.has_no_data", "{getattr} has no data/{rel}", getattr=mod.name, rel=REL))
    return path, path.read_bytes()


def _plain(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read(mod) -> Dict:
    """The part of the file to look at, and the marks on it.

    ``reads`` is the number of models when there is nothing wrong. A mark is a line of
    the file (from 1), a column (from 1) and a length; ``kind`` is ``stop``, where the
    reading stopped, or ``cause``, the number that probably did it.
    """
    _, raw = _bytes(mod)
    text = _plain(raw.decode(modeldb.ENCODING))
    out: Dict = {"rel": REL, "sig": rawtext.signature(raw), "reads": None, "error": "",
                 "total": text.count("\n") + 1, "start": 1, "lines": 0, "text": "", "marks": []}
    try:
        out["reads"] = len(modeldb.parse_text(text).entries)
        return out
    except ValueError as e:
        err = e
    out["error"] = str(err)
    cause = getattr(err, "cause", None)
    # a count of models too high is only noticed at the very end of the file
    at = cause[0] if getattr(err, "auto", False) else getattr(err, "at", 0)

    def mark(kind: str, a: int, b: int) -> None:
        line, col = modeldb._line_col(text, a)
        out["marks"].append({"kind": kind, "line": line, "col": col, "len": b - a})
    if cause:
        mark("cause", *cause)
    if not cause or cause[0] != at:
        mark("stop", at, re.compile(r"\S*").match(text, at).end())
    here = text.count("\n", 0, at) + 1
    first = text.count("\n", 0, min(at, getattr(err, "entry_at", at), cause[0] if cause else at)) + 1
    start = max(1, min(here - BEFORE, first))
    end = min(out["total"], here + AFTER)
    out.update(start=start, lines=end - start + 1, text="\n".join(text.split("\n")[start - 1:end]))
    return out


@dataclass
class SpotPlan(rawtext.RawPlan):
    reads: Optional[int] = None         # models in the whole file with the edit in it

    def payload(self) -> Dict:
        return {**super().payload(), "reads": self.reads}


def plan(mod, body: dict) -> SpotPlan:
    """The whole file with ``text`` in place of ``lines`` lines from ``start``."""
    path, raw = _bytes(mod)
    p = SpotPlan(mod=mod, rel=REL, path=path, before=len(raw))
    if str(body.get("sig") or "") != rawtext.signature(raw):
        p.errors.append(_i18n.msg("eng.rawtext.data_changed_on_disk_after_it", "data/{rel} changed on disk after it was opened here - reload it first, or this save would undo that change", rel=REL))
        return p
    old, ends = rawtext.split_eol(raw.decode(modeldb.ENCODING))
    i = int(body["start"]) - 1
    j = i + int(body["lines"])

    def joined(a: int, b: int) -> str:
        return "".join(c + e for c, e in zip(old[a:b], ends[a:b]))
    last = ends[j - 1]
    piece = joined(i, j)
    piece = piece[:len(piece) - len(last)]
    edited = _plain(str(body.get("text") or ""))
    if edited == _plain(piece):
        p.errors.append(_i18n.msg("eng.rawtext.nothing_to_change", "nothing to change"))
        return p
    new, ops = rawtext.splice(piece, edited)
    whole = joined(0, i) + new + last + joined(j, len(old))
    try:
        p.data = whole.encode(modeldb.ENCODING)
    except UnicodeEncodeError as e:
        p.errors.append(_i18n.msg("eng.rawtext.line_cannot_be_written_as_the", "line {line}: {text} cannot be written as {label}, the encoding this file is in", line=whole.count("\n", 0, e.start) + 1, text=repr(whole[e.start:e.end]), label=modeldb.ENCODING))
        return p
    p.hunks, p.counts = rawtext.hunks(piece, edited, ops)
    for h in p.hunks:
        h["at"] += i
    try:
        p.reads = len(modeldb.parse_text(_plain(whole)).entries)
    except ValueError as e:
        if getattr(e, "auto", False):       # modeldb.mend_count does it at the next read
            p.reads = len(modeldb.parse_text(modeldb.repair_text(_plain(whole))[0]).entries)
            p.notes.append(_i18n.msg("eng.modelspot.count_follows", "The count of models at the top of the file is then too high. The toolkit puts it right by itself."))
        else:
            p.warnings.append(str(e))
    return p
