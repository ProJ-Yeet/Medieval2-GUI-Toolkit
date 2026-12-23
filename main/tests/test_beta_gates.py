"""The features put behind *Opt into beta features* for the subrelease after
v2.5.0: each entry point is drawn only when betaOn() is true.

Organise into folders and Identical textures (Clean up BMDB), the card
gallery's Into the mod, and .glb / .dae animation
import (.ms3d shipped in v2.5.0 and stays open)."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, "web", "js")


def src(name):
    with open(os.path.join(JS, name), encoding="utf-8") as f:
        return f.read()


def check(label, ok):
    print(("ok   " if ok else "FAIL ") + label)
    return ok


def main():
    packs, editor, cg, v3 = src("packs.js"), src("editor.js"), src("cgpreset.js"), src("v3anim.js")
    good = True
    good &= check("Clean up: Organise into folders and Identical textures behind betaOn()",
                  re.search(r"\$\{betaOn\(\)\?`<fieldset[^`]*packs\.org_head[^`]*packs\.dedupe_head[^`]*`:''\}", packs) is not None)
    good &= check("Model entry: Normals open to everyone (the user, 2026-12-03)",
                  "<button title=\"${ttA('editor.normals_title')}\"" in editor
                  and "betaOn()?`<button title=\"${ttA('editor.normals_title')}" not in editor)
    good &= check("Card gallery: Into the mod behind betaOn()",
                  "if(!j) return n && betaOn() ? `" in cg and "cgGalInstPlan()" in cg)
    good &= check("Home: Widen battle settlements behind betaOn()",
                  "${betaOn() ? `<button onclick=\"ssOpen(" in src("home.js"))
    good &= check("Load animation: picker offers .glb/.dae only in beta",
                  "accept=\"${betaOn() ? '.glb,.dae,.ms3d' : '.ms3d'}\"" in v3)
    good &= check("Load animation: both file paths refuse .glb/.dae outside beta",
                  v3.count("(betaOn() ? /\\.(glb|dae|ms3d)$/i : /\\.ms3d$/i).test(f.name)") == 2
                  and not re.search(r"if\(!/\\\.\(glb\|dae\|ms3d\)\$/i\.test", v3))
    print("PASS" if good else "FAILED")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
