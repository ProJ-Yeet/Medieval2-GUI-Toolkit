"""Write ``docs/API.md`` from the routes themselves.

    python -m unittransfer.routes.apidoc            # from main/

One table per area: the verb, the address, and what the route's own docstring or
first comment says of it. ``tests/test_routes.py`` fails while the file is not
what this would write.
"""
from __future__ import annotations

import inspect
import re
from pathlib import Path

from . import ALL
from .table import marked

OUT = Path(__file__).resolve().parents[2] / "docs" / "API.md"
HEAD = """# API

Every address the local server answers, by area. Written by
`python -m unittransfer.routes.apidoc` from the code: change the route, run it,
commit both. How a route is written is in `unittransfer/routes/table.py`; what the
larger ones take and answer is in [API_DETAILS.md](API_DETAILS.md).

- The server listens on 127.0.0.1 and answers the toolkit's own page only
  (`unittransfer/origin.py`): another site's request gets a 403.
- GET takes a query, POST a JSON object. `mod` is a mod's name as `/api/mods` lists it.
- An answer is JSON unless it is a picture or a file. A refusal is
  `{"error": "a sentence for the person"}` with a 4xx status; a 409 with a
  `repair` key can be mended through `/api/repair_file`.
- `.../plan` answers what would be written and writes nothing; `.../apply` writes
  it, backed up and in the log with an Undo.
- A long job takes a `job` name of the page's choosing, polled at
  `/api/progress?job=`.
"""


def says(fn) -> str:
    """The route in a few words: its docstring's first sentence, else its first comment."""
    text = inspect.getdoc(fn) or ""
    if not text:
        body = inspect.getsource(fn).split("\n")
        notes = []
        for line in body[next(i for i, x in enumerate(body) if x.strip().startswith("def ")) + 1:]:
            if not line.strip().startswith("#"):
                break
            notes.append(line.strip().lstrip("#: ").strip())
        text = " ".join(notes)
    text = re.split(r"(?<=[.;])\s", " ".join(text.split()), maxsplit=1)[0]
    return text.replace("|", "\\|").rstrip(".;")


def render() -> str:
    out = [HEAD]
    for cls in ALL:
        module = cls.__module__.rsplit(".", 1)[-1]
        out += [f"## {module}", "", inspect.getdoc(cls), "", "| | Address | |", "|---|---|---|"]
        for fn in marked(cls):
            verb, paths, prefix = fn.route
            where = [f"`{p}`" for p in paths] + ([f"`{prefix}...`"] if prefix else [])
            out.append(f"| {verb} | {'<br>'.join(where)} | {says(fn)} |")
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")
