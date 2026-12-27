"""The *What's new* window's pages, out of the release notes.

    python dev/release/whatsnew.py

Reads every ``docs/releases/RELEASE_2_*.md`` and writes ``web/whatsnew/notes.json``: newest
first, each with its version, its day (of its tag; today for one not tagged yet), the bold
sentence it opens with, and the rest as HTML. Run it after writing or changing a release's
notes; ``tests/test_whatsnew.py`` fails until then.

A release's own pictures are in ``web/whatsnew/img/<version>/``. They ship with the toolkit, so
the window shows them offline, and the notes on GitHub show the same files by their address
in the repository (:data:`PICTURES`). **None is attached to the release**: whatever is attached
stands among the downloads. Older notes still name pictures attached to their release, which
load from GitHub when that version is looked at.
"""
from __future__ import annotations

import datetime
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List

MAIN = Path(__file__).resolve().parents[2]
NOTES, OUT = MAIN / "docs" / "releases", MAIN / "web" / "whatsnew" / "notes.json"
PICTURES = re.compile(r"https://raw\.githubusercontent\.com/ProJ-Yeet/Medieval2-GUI-Toolkit/v[\d.]+/main/web/(whatsnew/img/[^)\s]+)")
#: said in every release, and of no use to who has it running already
SAID_ELSEWHERE = re.compile(r"^(\*\*What to download|A portable install of|Questions, reports|The source and every release|A portable copy)", re.I)


def inline(text: str) -> str:
    out, codes = html.escape(text, quote=False), []

    def keep(m):
        codes.append(m.group(1))
        return f"\0{len(codes) - 1}\0"
    out = re.sub(r"`([^`]+)`", keep, out)
    out = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", r'<img src="\2" alt="\1" loading="lazy">', out)
    out = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', out)
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", out)
    return re.sub(r"\0(\d+)\0", lambda m: f"<code>{codes[int(m.group(1))]}</code>", out)


def _list(lines: List[str]) -> str:
    """Bullets, one level of them inside another, and their lines that run on."""
    items: List[List[str]] = []
    for line in lines:
        if re.match(r"[*-] ", line):
            items.append([line[2:]])
        else:
            items[-1].append(line)
    out = []
    for own in items:
        at = next((i for i, x in enumerate(own) if re.match(r"\s+[*-] ", x)), len(own))
        indent = min((len(x) - len(x.lstrip()) for x in own[at:]), default=0)
        inner = _list([x[indent:] for x in own[at:]]) if at < len(own) else ""
        out.append(f"<li>{inline(' '.join(x.strip() for x in own[:at]))}{inner}</li>")
    return f"<ul>{''.join(out)}</ul>"


def body(md: str) -> str:
    out = []
    for block in re.split(r"\n\s*\n", md.strip("\n")):
        lines = [x for x in block.split("\n") if x.strip()]
        if not lines or SAID_ELSEWHERE.match(lines[0]):
            continue
        # a heading straight on top of its text, without an empty line between
        while lines and lines[0].startswith("#"):
            level = len(lines[0]) - len(lines[0].lstrip("#"))
            out.append(f"<h{min(level + 1, 4)}>{inline(lines.pop(0).lstrip('# '))}</h{min(level + 1, 4)}>")
        if not lines:
            continue
        if re.match(r"[*-] ", lines[0]):
            made = _list(lines)
            # bullets with empty lines between them are one list still
            if out and out[-1].endswith("</ul>") and out[-1].startswith("<ul>"):
                out[-1] = out[-1][:-5] + made[4:]
            else:
                out.append(made)
        elif lines[0].startswith("|"):
            rows = [[c.strip() for c in x.strip().strip("|").split("|")] for x in lines if not re.fullmatch(r"[|\s:-]+", x)]
            out.append("<table>" + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table>")
        else:
            picture = re.fullmatch(r"!\[([^\]]*)\]\(([^)\s]+)\)", " ".join(x.strip() for x in lines))
            out.append(f'<figure><img src="{picture.group(2)}" alt="" loading="lazy"><figcaption>{inline(picture.group(1))}</figcaption></figure>'
                       if picture else f"<p>{inline(' '.join(x.strip() for x in lines))}</p>")
    return PICTURES.sub(r"\1", "\n".join(out))


def days() -> Dict[str, str]:
    r = subprocess.run(["git", "for-each-ref", "--format=%(refname:short) %(creatordate:short)", "refs/tags"], cwd=MAIN,
                       capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return dict(line.split() for line in r.stdout.splitlines() if len(line.split()) == 2)


def pages(known: Dict[str, str]) -> List[dict]:
    """Every release's page. ``known``: the day of each version."""
    out = []
    for path in NOTES.glob("RELEASE_2_*.md"):
        version = ".".join(path.stem.split("_")[1:])
        md = re.sub(r"\A\s*#[^\n]*\n", "", path.read_text(encoding="utf-8").replace("\r\n", "\n"))
        lead = re.match(r"\s*\*\*(.+?)\*\*[ \t]*", md, re.S)
        if lead:
            md = md[lead.end():]
        out.append({"version": version, "day": known.get(version) or datetime.date.today().isoformat(),
                    "lead": inline(" ".join(lead.group(1).split())) if lead else "", "body": body(md)})
    return sorted(out, key=lambda p: [int(x) for x in p["version"].split(".")], reverse=True)


def main() -> int:
    was = {p["version"]: p["day"] for p in json.loads(OUT.read_text(encoding="utf-8"))} if OUT.is_file() else {}
    made = pages({**was, **{k.lstrip("v"): v for k, v in days().items()}})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(made, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"wrote {OUT}: {len(made)} releases, {OUT.stat().st_size / 1000:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
