"""The *What's new* window's pages: that they are what the release notes say, that this build has
one, and that its pictures are where both the window and GitHub look for them.

    python -m tests.test_whatsnew
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev" / "release"))

import whatsnew  # noqa: E402

from unittransfer import __version__  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


pages = json.loads(whatsnew.OUT.read_text(encoding="utf-8"))
check(f"notes.json is what the notes say, {len(pages)} releases (python dev/release/whatsnew.py)",
      whatsnew.pages({p["version"]: p["day"] for p in pages}) == pages)
check(f"this build has a page: {__version__}", pages[0]["version"] == __version__.lstrip("v"))
check("newest first", [p["version"] for p in pages] == sorted((p["version"] for p in pages), key=lambda v: [int(x) for x in v.split(".")], reverse=True))

shipped = {p.relative_to(ROOT / "web").as_posix() for p in (ROOT / "web" / "whatsnew" / "img").rglob("*") if p.is_file()}
named = {s for p in pages for s in re.findall(r'src="(whatsnew/[^"]+)"', p["body"])}
check(f"every picture that ships is shown, and every one shown ships ({len(shipped)}) {sorted(shipped ^ named)[:4]}", shipped == named)
check(f"and they are small enough to ship: {sum((ROOT / 'web' / s).stat().st_size for s in shipped) / 1e6:.1f} MB",
      all((ROOT / "web" / s).stat().st_size < (3_000_000 if s.endswith(".webp") else 400_000) for s in shipped))
late = [p for p in whatsnew.NOTES.glob("RELEASE_2_*.md") if [int(x) for x in p.stem.split("_")[1:]] >= [2, 6, 0]]
check("since 2.6.0 no picture is attached to a release, where it would stand among the downloads",
      not any("/releases/download/" in p.read_text(encoding="utf-8") for p in late))
wrong = [(p.stem, v) for p in late for v in re.findall(r"Medieval2-GUI-Toolkit/(v[\d.]+)/main/web/whatsnew", p.read_text(encoding="utf-8"))
         if v != "v" + ".".join(p.stem.split("_")[1:])]
check(f"their address is of the release's own tag {wrong[:2]}", not wrong)

md = """## New

* **One** thing with `a *b* <c>` and
  a second line.

* Two
  * inside
  * [there](https://x.y/z)

![A *picture*](https://raw.githubusercontent.com/ProJ-Yeet/Medieval2-GUI-Toolkit/v2.6.0/main/web/whatsnew/img/2.6.0/p.jpg)

A portable install of v1 fetches this one by itself.
"""
check("bullets, bullets in them, code, links, pictures", whatsnew.body(md) == "\n".join([
    "<h3>New</h3>",
    "<ul><li><b>One</b> thing with <code>a *b* &lt;c&gt;</code> and a second line.</li>"
    '<li>Two<ul><li>inside</li><li><a href="https://x.y/z" target="_blank" rel="noopener">there</a></li></ul></li></ul>',
    '<figure><img src="whatsnew/img/2.6.0/p.jpg" alt="" loading="lazy"><figcaption>A <i>picture</i></figcaption></figure>']))

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
