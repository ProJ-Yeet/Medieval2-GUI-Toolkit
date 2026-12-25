"""Time limits that mean the same on a busy computer.

The limits in the suites were set on a quiet one. Other programs on its cores make the
same work take twice as long (2026-12-25: the map's rules in 610 ms, then in 1,420, an
hour's calculation of somebody else's running beside them), and the red that follows
says nothing about the toolkit. So a limit is stretched by how much longer than usual a
fixed piece of work takes at that moment, and never made shorter: code that got twice as
slow still fails, busy or not.
"""
import time

#: seconds :func:`_work` takes on the machine the limits were set on, with nothing else running
QUIET = 0.015


def _work() -> dict:
    seen = {}
    for i in range(30000):
        word, number = f"name_{i % 997} {i}".split()
        seen[word] = seen.get(word, 0) + len(number)
    return seen


def _once() -> float:
    t = time.perf_counter()
    _work()
    return time.perf_counter() - t


def slower() -> float:
    """How many times slower than usual this computer is right now; at least 1."""
    return max(1.0, sorted(_once() for _ in range(7))[3] / QUIET)


def limit(ms: float) -> float:
    """``ms`` on a quiet computer, in milliseconds of this moment."""
    return ms * slower()
