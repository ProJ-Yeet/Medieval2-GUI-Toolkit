"""Which method answers which address.

A route is a method of one of this package's classes, marked with what it answers:

    @get("/api/dirs")
    def _get_dirs(self, u, q): ...       # u: the parsed URL, q: its query (name -> list)

    @post("/api/pack/plan", "/api/pack/write")
    def _post_pack(self, u, body): ...   # body: the JSON the page sent

    @get(prefix="/api/map/")             # everything under it with no route of its own

An exact address is tried first, then the prefixes. Two routes for one address, or
a prefix inside another, are refused when the server is imported: which of them
answered would depend on the order they were written in.
"""
from __future__ import annotations

from typing import Callable, Dict, List, NamedTuple, Optional, Tuple


class Route(NamedTuple):
    verb: str
    paths: Tuple[str, ...]
    prefix: Optional[str]


def _marker(verb: str):
    def route(*paths: str, prefix: Optional[str] = None):
        def mark(fn: Callable) -> Callable:
            fn.route = Route(verb, paths, prefix)
            return fn
        return mark
    return route


get = _marker("GET")
post = _marker("POST")


def marked(cls) -> List[Callable]:
    """The routes ``cls`` itself declares, in the order they are written."""
    return [fn for fn in vars(cls).values() if hasattr(fn, "route")]


class Table:
    """The routes of ``classes``, by verb and address."""

    def __init__(self, classes):
        self.exact: Dict[Tuple[str, str], Callable] = {}
        self.prefixes: Dict[str, List[Tuple[str, Callable]]] = {"GET": [], "POST": []}
        for cls in classes:
            for fn in marked(cls):
                verb, paths, prefix = fn.route
                for p in paths:
                    if (verb, p) in self.exact:
                        raise ValueError(f"{verb} {p} has two routes: "
                                         f"{self.exact[verb, p].__qualname__} and {fn.__qualname__}")
                    self.exact[verb, p] = fn
                if prefix:
                    for other, theirs in self.prefixes[verb]:
                        if other.startswith(prefix) or prefix.startswith(other):
                            raise ValueError(f"{verb} {prefix} overlaps {other} ({theirs.__qualname__})")
                    self.prefixes[verb].append((prefix, fn))

    def find(self, verb: str, path: str) -> Optional[Callable]:
        fn = self.exact.get((verb, path))
        if fn is None:
            fn = next((f for p, f in self.prefixes[verb] if path.startswith(p)), None)
        return fn
