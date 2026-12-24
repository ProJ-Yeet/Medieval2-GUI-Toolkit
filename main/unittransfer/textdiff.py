"""What changed between two versions of a file, for a file of any size.

:mod:`difflib` alone is right for some thousand lines and hopeless on a
``battle_models.modeldb``: its 350,000 lines are mostly the same few hundred, and
two small edits far apart took minutes to find (2026-12-25). So the lines both
versions start and end with are set aside, and a middle that is still long is cut at
the lines that stand once in each version, in the same order. difflib then sees only
what lies between two of those.
"""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from difflib import SequenceMatcher
from typing import List, Sequence, Tuple

Op = Tuple[str, int, int, int, int]

#: a middle of up to this many lines a side goes to difflib as it is
SMALL = 2000


class _Known(SequenceMatcher):
    """difflib's own grouping into hunks, over opcodes that are known already."""

    def __init__(self, ops: List[Op]):
        super().__init__(None, (), ())
        self._ops = ops

    def get_opcodes(self):
        return self._ops


def _anchors(a, b, alo, ahi, blo, bhi) -> List[Tuple[int, int]]:
    """Where the lines that stand once on each side are, as many of them as are in
    the same order on both."""
    in_a, in_b = Counter(a[alo:ahi]), Counter(b[blo:bhi])
    at = {line: j for j, line in enumerate(b[blo:bhi], blo) if in_b[line] == 1 == in_a.get(line)}
    pairs = [(i, at[line]) for i, line in enumerate(a[alo:ahi], alo) if line in at]
    # the longest run whose second number rises: ends[k] closes the best run of k+1
    ends: List[int] = []
    last: List[int] = []
    before: List[int] = []
    for n, (_i, j) in enumerate(pairs):
        k = bisect_left(ends, j)
        ends[k:k + 1] = [j]
        last[k:k + 1] = [n]
        before.append(last[k - 1] if k else -1)
    run, n = [], last[-1] if last else -1
    while n >= 0:
        run.append(pairs[n])
        n = before[n]
    return run[::-1]


def _match(a, b, alo, ahi, blo, bhi, out: List[Tuple[int, int, int]]) -> None:
    """Add ``(at in a, at in b, how many)`` for every stretch both have, in order."""
    i, j = alo, blo
    while i < ahi and j < bhi and a[i] == b[j]:
        i += 1
        j += 1
    out.append((alo, blo, i - alo))
    tail = 0
    while i < ahi - tail and j < bhi - tail and a[ahi - tail - 1] == b[bhi - tail - 1]:
        tail += 1
    ahi, bhi = ahi - tail, bhi - tail
    if i < ahi and j < bhi:
        large = max(ahi - i, bhi - j) > SMALL
        cuts = _anchors(a, b, i, ahi, j, bhi) if large else []
        for ci, cj in cuts:
            _match(a, b, i, ci, j, cj, out)
            out.append((ci, cj, 1))
            i, j = ci + 1, cj + 1
        if cuts:
            _match(a, b, i, ahi, j, bhi, out)
        else:
            sm = SequenceMatcher(None, a[i:ahi], b[j:bhi], autojunk=large)
            out += [(i + x, j + y, n) for x, y, n in sm.get_matching_blocks()]
    out.append((ahi, bhi, tail))


def opcodes(a: Sequence[str], b: Sequence[str]) -> List[Op]:
    """:meth:`difflib.SequenceMatcher.get_opcodes` for two lists of lines."""
    same: List[Tuple[int, int, int]] = []
    _match(a, b, 0, len(a), 0, len(b), same)
    joined: List[List[int]] = []
    for i, j, n in same:
        if not n:
            continue
        if joined and joined[-1][0] + joined[-1][2] == i and joined[-1][1] + joined[-1][2] == j:
            joined[-1][2] += n
        else:
            joined.append([i, j, n])
    ops: List[Op] = []
    ai = bi = 0
    for i, j, n in joined + [[len(a), len(b), 0]]:
        if ai < i or bi < j:
            ops.append(("replace" if ai < i and bi < j else "delete" if ai < i else "insert", ai, i, bi, j))
        if n:
            ops.append(("equal", i, i + n, j, j + n))
        ai, bi = i + n, j + n
    return ops


def unified(a: Sequence[str], b: Sequence[str], name_a: str = "", name_b: str = "", n: int = 3) -> List[str]:
    """:func:`difflib.unified_diff` with no line endings, as a list."""
    def span(lo: int, hi: int) -> str:
        length = hi - lo
        return f"{lo + 1}" if length == 1 else f"{lo + (length > 0)},{length}"

    out: List[str] = []
    for group in _Known(opcodes(a, b)).get_grouped_opcodes(n):
        if not out:
            out += [f"--- {name_a}", f"+++ {name_b}"]
        first, last = group[0], group[-1]
        out.append(f"@@ -{span(first[1], last[2])} +{span(first[3], last[4])} @@")
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                out += [" " + line for line in a[i1:i2]]
                continue
            out += ["-" + line for line in a[i1:i2]]
            out += ["+" + line for line in b[j1:j2]]
    return out
