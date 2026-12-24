"""Trait and ancillary texts nobody wrote: named by Health, added in one save."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp                                                       # noqa: E402
from unittransfer import ancillaries, config, health, stringsbin, traits    # noqa: E402
from unittransfer.mod import Mod                                             # noqa: E402
from unittransfer.transfer import undo                                       # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR, config.BACKUP_DIR = cfg, cfg / "backups"
config.SETTINGS_PATH, config.LOG_PATH = cfg / "settings.json", cfg / "log.json"

EDCT = """Trait Brave
    Characters family

    Level Is_Brave
        Description Is_Brave_desc
        EffectsDescription Is_Brave_effects_desc
        Epithet Is_Brave_epithet_desc
        Threshold 1

        Effect Command 1
        Effect TroopMorale -2

Trait Calm
    Characters family

    Level Is_Calm
        Description Is_Calm_desc
        EffectsDescription IS_CALM_EFFECTS_DESC
        Threshold 1

"""
EDA = """Ancillary old_guard
    Type Guard
    Transferable 0
    Image old_guard.tga
    Description old_guard_desc
    EffectsDescription old_guard_effects_desc
    Effect PersonalSecurity 2

"""


def make(name, txt=True):
    root = Path(_tmp.mkdtemp(prefix="ut_texts_")) / "mods" / name
    text = root / "data" / "text"
    text.mkdir(parents=True)
    (root / "data/export_descr_character_traits.txt").write_text(EDCT, encoding="latin-1")
    (root / "data/export_descr_ancillaries.txt").write_text(EDA, encoding="latin-1")
    for rel, body in (("export_VnVs.txt", "\u00ac\n{Is_Brave}Brave\n{Is_Calm}Calm\n{Is_Calm_desc}Calm.\n{Is_Calm_effects_desc}Nothing\n"),
                      ("export_ancillaries.txt", "\u00ac\n{old_guard}Old Guard\n{old_guard_desc}A guard.\n")):
        (text / rel).write_text(body, encoding="utf-16")
        stringsbin.refresh_from_txt(text / rel)
        if not txt:
            (text / rel).unlink()
    return Mod(root)


def named(mod, source):
    return [f for f in health.run(mod)["findings"] if f["source"] == source and f["code"].endswith("missing-text")]


def compiled(mod, rel):
    sb = stringsbin.read(mod.data / "text" / (rel + ".strings.bin"))
    return dict(zip(sb.tags, sb.values))


for txt in (True, False):
    print("\n" + ("a mod with its .txt files" if txt else "a mod with the compiled texts alone"))
    m = make("T1" if txt else "T2", txt)
    before = {p: p.read_bytes() for p in (m.data / "text").iterdir()}
    said = named(m, "traits")
    check("the trait with texts missing is named, with the keys",
          len(said) == 1 and "Brave" in said[0]["message"] and "Is_Brave_desc" in said[0]["message"]
          and "Is_Brave_epithet_desc" in said[0]["message"])
    check("...and not a key that only differs in its capitals", "CALM" not in str(said))
    check("the ancillary too", len(named(m, "ancillaries")) == 1)
    p = traits.plan(m, {"action": "texts"})
    check("one save adds all of them, and says each", not p.errors and p.payload()["ok"] and not p.text
          and set(p.loc_new) == {"Is_Brave_desc", "Is_Brave_effects_desc", "Is_Brave_epithet_desc"} and len(p.changes) == 3)
    check("an effects text says the effects", p.loc_writes["Is_Brave_effects_desc"] == "+1 Command, -2 Troop Morale")
    check("any other is its key in words", p.loc_writes["Is_Brave_desc"] == p.loc_writes["Is_Brave_epithet_desc"] == "Is Brave")
    rec = traits.apply(p)
    rec2 = ancillaries.apply(ancillaries.plan(m, {"action": "texts"}))
    m = Mod(m.root)
    check("the game reads them, and what was there is as it was",
          compiled(m, "export_VnVs.txt")["Is_Brave_effects_desc"] == "+1 Command, -2 Troop Morale"
          and compiled(m, "export_VnVs.txt")["Is_Calm_desc"] == "Calm."
          and compiled(m, "export_ancillaries.txt")["old_guard_effects_desc"] == "+2 Personal Security")
    check("Health has nothing left to name", not named(m, "traits") and not named(m, "ancillaries"))
    check("and there is nothing more to add", not traits.plan(m, {"action": "texts"}).payload()["ok"])
    undo(rec2["id"])
    undo(rec["id"])
    check("undone, every text file is the one it was", {p: p.read_bytes() for p in (m.data / "text").iterdir()} == before)

print("\na mod whose texts are UTF-8, as M2EX reads them too")
m = make("T4")
f = m.data / "text/export_VnVs.txt"
plain = f.read_text(encoding="utf-16").encode("utf-8").replace(b"\n", b"\r\n")
f.write_bytes(plain)
stringsbin.bin_path_for(f).unlink()
m = Mod(m.root)
check("the names are read", traits.loc(m)["Is_Brave"] == "Brave")
p = traits.plan(m, {"action": "texts"})
check("only what is missing is added", set(p.loc_new) == {"Is_Brave_desc", "Is_Brave_effects_desc", "Is_Brave_epithet_desc"})
rec = traits.apply(p)
check("the file stays UTF-8, what was there untouched, and gets no compiled twin it did not have",
      f.read_bytes().startswith(plain.rstrip()) and "{Is_Brave_desc}Is Brave" in f.read_text(encoding="utf-8")
      and not stringsbin.bin_path_for(f).exists())
undo(rec["id"])
check("undone, the bytes it had", f.read_bytes() == plain)

print("\na hidden trait")
m = make("T5")
f = m.data / "export_descr_character_traits.txt"
f.write_text(EDCT.replace("Trait Brave\n", "Trait Brave\n    Hidden\n"), encoding="latin-1")
check("is never shown, so it needs no words", not named(Mod(m.root), "traits"))

print("\na mod without the file")
m = make("T3")
for p in (m.data / "text").iterdir():
    p.unlink()
check("the game's own texts are used, so nothing is said", not named(Mod(m.root), "traits") and not named(Mod(m.root), "ancillaries"))

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
