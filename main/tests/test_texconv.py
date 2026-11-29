"""Phase 130k: a folder of pictures to .texture and back (unittransfer/texconv.py)."""
import io
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from unittransfer import sprites, texconv  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


tmp = Path(tempfile.mkdtemp(prefix="ut_texconv_"))
try:
    src = tmp / "in"
    (src / "deeper").mkdir(parents=True)
    Image.new("RGBA", (64, 32), (200, 40, 40, 255)).save(src / "red.png")
    Image.new("RGB", (32, 32), (40, 200, 40)).save(src / "green.tga")
    Image.new("RGBA", (16, 16), (40, 40, 200, 255)).save(src / "deeper" / "blue.png")
    (src / "notes.txt").write_text("not a picture")

    print("== pictures to .texture ==")
    p = texconv.plan(str(src), "texture")
    check("the folder's two pictures, not the text file nor the subfolder",
          sorted(Path(f["src"]).name for f in p["files"]) == ["green.tga", "red.png"])
    check("each goes beside its source as .texture",
          all(Path(f["to"]) == Path(f["src"]).with_suffix(".texture") for f in p["files"]))
    check("with subfolders, the deeper picture too",
          len(texconv.plan(str(src), "texture", sub=True)["files"]) == 3)
    r = texconv.apply(str(src), "texture")
    check(f"two written, no errors ({r['errors']})", len(r["done"]) == 2 and not r["errors"])
    tex = (src / "red.texture").read_bytes()
    dds = sprites.texture_to_dds(tex)
    check("a .texture is a DDS behind its 48-byte header", dds[:4] == b"DDS "
          and len(tex) - len(dds) == sprites.TEXTURE_HEADER_LEN)
    check("its size kept (64 x 32)", Image.open(io.BytesIO(dds)).size == (64, 32))
    r = texconv.apply(str(src), "texture")
    check("a second run leaves the existing ones alone", not r["done"] and len(r["skipped"]) == 2)
    check("…unless told to write over them",
          len(texconv.apply(str(src), "texture", overwrite=True)["done"]) == 2)

    print("== .texture back ==")
    out = tmp / "out"
    r = texconv.apply(str(src), "png", out=str(out))
    check("to PNG, into another folder", sorted(Path(x).name for x in r["done"]) == ["green.png", "red.png"]
          and all(Path(x).parent == out for x in r["done"]))
    px = Image.open(out / "red.png").convert("RGBA").getpixel((5, 5))
    check(f"the colour comes back near enough after DXT ({px})",
          abs(px[0] - 200) < 12 and abs(px[1] - 40) < 12 and abs(px[2] - 40) < 12)
    r = texconv.apply(str(src), "dds", out=str(out))
    check(".texture to .dds only takes the header off, nothing recompressed",
          (out / "red.dds").read_bytes() == dds)
    r = texconv.apply(str(src), "tga", out=str(out))
    check("to TGA too", (out / "green.tga").is_file() and not r["errors"])

    print("== refused ==")
    for args, what in (((str(src), "jpg"), "a target it does not write"),
                       ((str(tmp / "nowhere"), "texture"), "a folder that is not there")):
        try:
            texconv.plan(*args)
            check(f"{what} is refused", False)
        except texconv.TexConvError:
            check(f"{what} is refused", True)
    (src / "broken.texture").write_bytes(b"short")
    r = texconv.apply(str(src), "png", out=str(tmp / "out2"))
    check("a broken .texture is an error of its own, the rest still written",
          [Path(e["src"]).name for e in r["errors"]] == ["broken.texture"] and len(r["done"]) == 2)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{sum(ok)}/{len(ok)} checks - " + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
