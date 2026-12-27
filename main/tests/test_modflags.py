"""The M2EX mark: what it turns off, and - more importantly - what it does not.

M2EX replaces the engine's hardcoded tables, so a mod that runs on it is over
several of the ceilings the toolkit checks against by design. The mark exists
because nothing in a mod's ``data/`` says which engine it runs on, and reporting
those ceilings anyway turned every check on such a mod into a page of findings
that were all deliberate.

The risk in a feature like this is that it becomes a mute button. So the gate
here is two-sided:

  * the ceiling findings go - and go for the right mod, since the mark is stored
    per mod root and two mods must not share it;
  * **every other finding stays.** A missing text key, a header line in the wrong
    order, an antitrait naming a trait the file does not define: none of those
    are things M2EX makes legal, and a mark that silenced them would be worse
    than no mark at all.

Needs no game install.

    python -m tests.test_modflags
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp
from unittransfer import (config, factions, flatrecord as fr, modflags,
                          traits, ancillaries)

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


cfg = Path(_tmp.mkdtemp(prefix="tk-flags-"))
config.CONFIG_DIR = cfg
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"


class FakeMod:
    """Just a root and a name - the mark is stored by path and reads nothing."""

    def __init__(self, root, name):
        self.root = Path(root)
        self.name = name

    @property
    def m2ex(self):
        return modflags.is_m2ex(self)


one = FakeMod(cfg / "ModOne", "ModOne")
two = FakeMod(cfg / "ModTwo", "ModTwo")

print("the mark itself")
check("a mod starts unmarked", not one.m2ex)
modflags.set_m2ex(one, True)
check("marking it sticks", one.m2ex)
check("and it is per mod - the other one is untouched", not two.m2ex)
check("the same folder spelled the other way is the same mod",
      modflags.is_m2ex(FakeMod(str(cfg / "ModOne").replace("\\", "/"), "again")))

# The mark is read two ways: off a Mod, and off a bare path - /api/mods answers
# the header dropdown before anything has been parsed, so it has only the folder
# the registry discovered. Those two have to agree.
#
# They did not. `getattr(mod, "root", mod)` looks like it means "the Mod's root,
# or the path itself", but a Path HAS a `.root`: its anchor, "\\" on Windows.
# Every path-shaped caller therefore keyed to the drive root of the working
# directory instead of to its own folder - one shared row for every mod on the
# machine. Ticking a mod still looked right, because that response is answered
# from a Mod; the tick then vanished the next time the mod list was fetched, and
# came back on a mod nobody had marked.
check("reading the mark off a bare Path agrees with reading it off a Mod",
      modflags.is_m2ex(Path(cfg / "ModOne")))
check("...and off a string",
      modflags.is_m2ex(str(cfg / "ModOne")))
check("an unmarked mod read as a bare Path is still unmarked",
      not modflags.is_m2ex(Path(cfg / "ModTwo")))
check("no row is keyed to a drive root",
      not any(len(k.rstrip("/")) <= 2
              for k in (config.load_settings().get("m2ex") or {})))

modflags.set_m2ex(one, False)
check("unmarking it sticks too", not one.m2ex)


print("\nfound by itself: what the mod's folder and the game's say")


def mod_in(game, name, files=(), game_files=("medieval2.exe",)):
    """A mod folder with these files, in a game folder with those."""
    root = cfg / game / "mods" / name
    (root / "data").mkdir(parents=True, exist_ok=True)
    for base, rels in ((root, files), (cfg / game, game_files)):
        for rel in rels:
            rel, _, text = rel.partition("|")
            (base / rel).parent.mkdir(parents=True, exist_ok=True)
            (base / rel).write_text(text, encoding="utf-8")
    return FakeMod(root, name)


def runs(mod):
    return modflags.is_eop(mod), modflags.is_m2ex(mod)


for label, mod, want in (
        ("a mod with nothing to tell by has neither", mod_in("g1", "Plain"), (False, False)),
        ("M2TWEOP's launcher in the mod folder", mod_in("g1", "Launcher", ["M2TWEOP_GUI.exe"]), (True, False)),
        ("or its library", mod_in("g1", "Library", ["M2TWEOPLibrary.dll"]), (True, False)),
        ("or eopData", mod_in("g1", "Scripts", ["eopData/eopScripts/luaPluginScript.lua"]), (True, False)),
        ("a file only M2EX reads", mod_in("g1", "Caps", ["data/descr_caps_ex.txt"]), (False, True)),
        ("both", mod_in("g1", "Both", ["M2TWEOP_GUI.exe", "data/descr_ex.txt"]), (True, True)),
        ("a .bat of the mod that starts M2EX", mod_in("g1", "Bat", ["Start.bat|cd ..\\..\nstart M2EX.exe @mods/Bat/Bat.cfg"]), (False, True)),
        ("a .bat that starts the original does not", mod_in("g1", "Old", ["Start.bat|start medieval2.exe @%0\\..\\Old.cfg"]), (False, False)),
        ("a .bat of the game folder that starts M2EX with it",
         mod_in("g2", "Named", game_files=("medieval2.exe", 'My mod.bat|start "" "%~dp0M2EX_own.exe" --features.mod=mods/Named')), (False, True)),
        ("and not with a mod whose name only begins like it", mod_in("g2", "Name", game_files=()), (False, False)),
        ("a game folder that holds M2EX and no original", mod_in("g3", "Any", game_files=("M2EX.exe",)), (False, True)),
        ("one that holds both says nothing of the mod", mod_in("g4", "Any", game_files=("M2EX.exe", "kingdoms.exe")), (False, False)),
        ("a mod folder that is not there", FakeMod(cfg / "g1" / "mods" / "Gone", "Gone"), (False, False))):
    check(f"{label}: {runs(mod)}", runs(mod) == want)
caps, both, plain = (FakeMod(cfg / "g1" / "mods" / n, n) for n in ("Caps", "Both", "Plain"))
check(f"it says by what: {modflags.found(both)}", modflags.found(both) == {"eop": "M2TWEOP_GUI.exe", "m2ex": "descr_ex.txt"})
modflags.set_m2ex(caps, False)
modflags.set_eop(plain, True)
check("a tick set by hand stands against what is found", runs(caps) == (False, False) and runs(plain) == (True, False))
modflags.set_m2ex(caps, True)
modflags.set_eop(plain, False)
rows = config.load_settings()
check("set back to what is found, nothing is kept of it", not any(k.endswith(("caps", "plain")) for t in ("m2ex", "eop") for k in rows.get(t) or {}))
(plain.root / "M2TWEOP_GUI.exe").write_bytes(b"")
check("and a mod that gets M2TWEOP later is seen", modflags.is_eop(plain))
modflags.set_eop(both, False)
new = mod_in("g1", "Fork", ["M2TWEOP_GUI.exe", "data/descr_ex.txt"])
modflags.copy_marks(both, new)
check("a new mod made from it gets the ticks set by hand", runs(new) == (False, True))


print("\nover the faction cap")
# 33 faction records: two past the vanilla 31
over = "".join(f"faction f{i}\n    culture northern_european\n    religion catholic\n\n"
               for i in range(33))
found = factions.check_file(fr.parse_records(factions.SHAPE, over), None)
caps = [f for f in found if f["kind"] == "too-many-factions"]
check("the check still fires for an ordinary mod", len(caps) == 1)
check("...naming the first faction past the end", caps[0]["name"] == "f31")
modflags.set_m2ex(one, True)
left = modflags.uncapped(found, one)
check("marked M2EX, the ceiling finding goes",
      not any(f["kind"] == "too-many-factions" for f in left))
check("and NOTHING else does", len(left) == len(found) - len(caps))
check("unmarked, the finding is back", len(modflags.uncapped(found, two)) == len(found))


print("\nthe other four ceilings, and the findings that are not ceilings")
TRAIT = (
    "Trait Overloaded\n"
    "    Characters family\n"
    "    AntiTraits " + ", ".join(f"Ghost{i}" for i in range(25)) + "\n"
    + "".join(
        f"\n    Level Over_{n}\n"
        f"        Description Over_{n}_desc\n"
        f"        EffectsDescription Over_{n}_ed\n"
        f"        Threshold {n}\n" for n in range(1, 12))
)
t_found = traits.check(traits.parse_block(TRAIT + "\n"), set())
kinds = {f["kind"] for f in t_found}
check("a trait over both of its ceilings reports both",
      {"too-many-levels", "too-many-antitraits"} <= kinds)
check("...and the antitraits it names that the file has not got, which is not a ceiling",
      "unknown-antitrait" in kinds)
t_left = {f["kind"] for f in modflags.uncapped(t_found, one)}
check("marked M2EX, both ceilings go",
      not ({"too-many-levels", "too-many-antitraits"} & t_left))
check("and the unknown antitrait stays - M2EX does not make that legal",
      "unknown-antitrait" in t_left)

ANC = (
    "Ancillary Overloaded\n"
    "    Type item\n"
    "    Transferable 2\n"                       # not 0 or 1: not a ceiling
    "    Image over.tga\n"
    "    Description over_desc\n"
    "    EffectsDescription over_ed\n"
    "    ExcludedAncillaries a, b, c, d, e\n"
    + "".join(f"    Effect Command {n}\n" for n in range(1, 11))
)
a_found = ancillaries.check(ancillaries.parse_block(ANC + "\n"))
a_kinds = {f["kind"] for f in a_found}
check("an ancillary over both of its ceilings reports both",
      {"too-many-excluded", "too-many-effects"} <= a_kinds)
a_left = {f["kind"] for f in modflags.uncapped(a_found, one)}
check("marked M2EX, both go",
      not ({"too-many-excluded", "too-many-effects"} & a_left))
check("and `Transferable 2` still stands - that is a wrong value, not a ceiling",
      "bad-transferable" in a_left)

check("every kind in the list is one a module actually raises",
      modflags.CAP_FINDINGS >= {"too-many-factions", "too-many-levels",
                                "too-many-antitraits", "too-many-excluded",
                                "too-many-effects"})

shutil.rmtree(cfg, ignore_errors=True)
print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
