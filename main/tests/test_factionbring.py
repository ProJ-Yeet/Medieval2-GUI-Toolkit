"""96f: a whole faction brought from another mod.

Run:  python -m tests.test_factionbring

Two small mods in a temp folder, shaped like real ones and CRLF like the game's
files: ``Here`` (sicily, milan) and ``Other`` (aragon, milan). ``aragon`` is
brought into ``Here`` and made on ``sicily``, the faction of the same culture.
What has to hold:

* **the frame is the same culture's**, and the clone underneath is a whole one;
* **aragon's own laid over**: its colours and religion, its symbol (the file
  brought, since ``Here`` lacks it), its texts, its name lists and their texts,
  its spy's campaign-map texture, its art in place of sicily's;
* **its units sorted**: the unit both mods have line for line is shared, the
  one only ``Other`` has is left to Unit Transfer, and sicily's own units are
  out of the new faction's ownership;
* **one Undo takes the faction back out**, every file byte for byte.
"""
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import _minimod, _tmp  # noqa: E402
from unittransfer import config                                    # noqa: E402
from unittransfer import factionbring as fb                        # noqa: E402
from unittransfer import keyblock as kb                            # noqa: E402
from unittransfer import stringsbin                                # noqa: E402
from unittransfer import transfer                                  # noqa: E402
from unittransfer.mod import Mod                                   # noqa: E402

cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
if config.SETTINGS_PATH.is_file():
    shutil.copy2(config.SETTINGS_PATH, cfg / "settings.json")
config.CONFIG_DIR = cfg; config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"; config.LOG_PATH = cfg / "transfers.json"

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")
    return bool(cond)


NL = chr(13) + chr(10)


def crlf(text: str) -> str:
    return NL.join(text.strip("\n").split("\n")) + NL


def record(slot, culture, religion, colour, symbol):
    return f"""
faction						{slot}
culture						{culture}
religion					{religion}
symbol						models_strat/symbol_{symbol}.CAS
rebel_symbol				models_strat/symbol_rebels.CAS
primary_colour				{colour}
secondary_colour			red 130, green 20, blue 30
loading_logo				loading_screen/symbols/symbol128_{slot}.tga
standard_index				6
logo_index					FACTION_LOGO_{slot.upper()}
small_logo_index			SMALL_FACTION_LOGO_{slot.upper()}
triumph_value				5
custom_battle_availability	yes
can_sap						yes
prefers_naval_invasions		no
can_have_princess			yes
has_family_tree				yes
"""


SHARED = """
type             Shared Militia
dictionary       Shared_Militia
category         infantry
class            light
soldier          militia, 40, 0, 1
ownership        {own}
"""


def unit(name, own, soldier="spear"):
    return f"""
type             {name}
dictionary       {name.replace(' ', '_')}
category         infantry
class            light
soldier          {soldier}, 40, 0, 1
ownership        {own}
"""


HERE = {
    "descr_sm_factions.txt": record("sicily", "southern_european", "catholic",
                                    "red 245, green 245, blue 245", "sicily")
    + record("milan", "southern_european", "catholic", "red 10, green 90, blue 40", "milan"),
    "descr_religions.txt": "religions\n{\n    catholic\n    orthodox\n}\n",
    "export_descr_unit.txt": unit("Sicilian Spearmen", "sicily")
    + SHARED.format(own="sicily, milan") + unit("Milanese Only", "milan"),
    "descr_character.txt": """
type					spy
faction			sicily, milan
strat_model		sm_spy
""",
    "descr_model_strat.txt": """
type				sm_spy
skeleton			strat_spy
texture				sicily, models_strat/textures/spy_sicily.tga
texture				milan, models_strat/textures/spy_milan.tga
model_flexi_m		data/models_strat/spy.CAS, max
""",
    "descr_names.txt": """
faction: sicily

	characters
		Ruggiero
		Tancredi

faction: milan

	characters
		Ottone
""",
}
HERE_TEXT = """
{SICILY}	Kingdom of Sicily
{EMT_SICILY_SPY}	Sicilian Spy
{MILAN}	Duchy of Milan
"""
HERE_NAMES = """
{Ruggiero}Ruggiero
{Tancredi}Tancredi
{Ottone}Ottone
"""
HERE_ART = ["ui/faction_symbols/sicily.tga", "ui/units/sicily/#sicilian_spearmen.tga",
            "menu/symbols/fe_buttons_24/symbol24_sicily.tga",
            "models_strat/textures/spy_sicily.tga", "models_strat/symbol_sicily.CAS"]

OTHER = {
    "descr_sm_factions.txt": record("aragon", "southern_european", "orthodox",
                                    "red 200, green 180, blue 0", "aragon")
    + record("milan", "southern_european", "catholic", "red 10, green 90, blue 40", "milan"),
    "export_descr_unit.txt": unit("Almogavars", "aragon", "almogavar")
    + SHARED.format(own="aragon, milan") + unit("Milanese Only", "milan"),
    "descr_model_strat.txt": """
type				sm_spy
skeleton			strat_spy
texture				aragon, models_strat/textures/spy_aragon.tga
model_flexi_m		data/models_strat/spy.CAS, max
""",
    "descr_names.txt": """
faction: aragon

	characters
		Jaume
		Pere

	women
		Violant

faction: milan

	characters
		Ottone
""",
}
OTHER_TEXT = """
{ARAGON}	Crown of Aragon
{EMT_ARAGON_SPY}	Aragonese Spy
{MILAN}	Duchy of Milan
"""
OTHER_NAMES = """
{Jaume}Jaume
{Pere}Pere
{Violant}Violant
{Ottone}Ottone
"""
OTHER_ART = ["ui/faction_symbols/aragon.tga", "ui/units/aragon/#almogavars.tga",
             "models_strat/textures/spy_aragon.tga", "models_strat/symbol_aragon.CAS"]


def build(root: Path, files, text, names, art) -> Mod:
    data = root / "data"
    for rel, body in files.items():
        path = data / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        kb.write_text(path, crlf(body), fb.fac.ENCODING)
    for rel, body in (("text/expanded.txt", text), ("text/names.txt", names)):
        path = data / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        kb.write_text(path, crlf(body), "utf-16")
    for rel in art:
        path = data / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"ART " + rel.encode("utf-8"))
    return Mod(root)


tmp = Path(_tmp.mkdtemp(prefix="m2gui_bring_"))
here = build(tmp / "Here", HERE, HERE_TEXT, HERE_NAMES, HERE_ART)
other = build(tmp / "Other", OTHER, OTHER_TEXT, OTHER_NAMES, OTHER_ART)
print(f"=== {tmp} ===")
before = {p.relative_to(here.root).as_posix(): p.read_bytes()
          for p in Path(here.root).rglob("*") if p.is_file()}


# ---------------------------------------------------------------------------
# what the other mod offers

rows = {r["slot"]: r for r in fb.factions_of(other)}
check("the other mod's factions are listed with their shown names",
      rows.get("aragon", {}).get("label") == "Crown of Aragon")
check("the frame is the same culture's, never the rebels",
      fb.frame_for(here, "southern_european") == "sicily")
check("own_units reads ownership by faction", fb.own_units(other, "aragon")
      == ["Almogavars", "Shared Militia"])


# ---------------------------------------------------------------------------
# the plan

p = fb.plan(here, other, {"faction": "aragon", "new": "aragon"})
pl = p.payload()
check(f"the plan is clean ({pl['errors']})", pl["ok"] and not pl["errors"])
check("made on sicily", p.frame == "sicily")
check("Shared Militia is shared, alike line for line", p.shared == ["Shared Militia"])
check("Almogavars is left to Unit Transfer", p.bring == ["Almogavars"])

ed = {e.rel: e for e in p.clone.written()}
rf = fb.fac.parse_text(kb.to_newline(ed["descr_sm_factions.txt"].text, "\n"))
rec = rf.get("aragon")
check("its colour is aragon's", rec.get("primary_colour") == "red 200, green 180, blue 0")
check("its religion is aragon's (this mod has orthodox)", rec.get("religion") == "orthodox")
check("its symbol line names aragon's symbol", rec.get("symbol") == "models_strat/symbol_aragon.CAS")
check("the roster keeps CRLF", NL in ed["descr_sm_factions.txt"].text
      and "\r\r" not in ed["descr_sm_factions.txt"].text)
check("the symbol file is brought from the other mod",
      any(a.dst == "models_strat/symbol_aragon.CAS" and a.root for a in p.clone.assets))

exp = dict(stringsbin.from_txt(ed["text/expanded.txt"].text))
check("the shown name is aragon's", exp.get("ARAGON") == "Crown of Aragon")
check("its EMT text is aragon's, not sicily's", exp.get("EMT_ARAGON_SPY") == "Aragonese Spy")

names = kb.to_newline(ed["descr_names.txt"].text, "\n")
sec = names[names.index("faction: aragon"):names.index("faction: milan")]
check("its name lists are aragon's", "Jaume" in sec and "Violant" in sec and "Ruggiero" not in sec)
check("sicily's own names are untouched",
      "Ruggiero" in names[:names.index("faction: aragon")])
nt = dict(stringsbin.from_txt(ed["text/names.txt"].text))
check("the names' texts this mod lacked are added", nt.get("Jaume") == "Jaume"
      and nt.get("Violant") == "Violant" and nt.get("Ruggiero") == "Ruggiero")

ms = kb.to_newline(ed["descr_model_strat.txt"].text, "\n")
check("the spy wears aragon's texture",
      "texture				aragon, models_strat/textures/spy_aragon.tga" in ms)
check("the texture file is brought",
      any(a.dst == "models_strat/textures/spy_aragon.tga" for a in p.clone.assets))

edu = kb.to_newline(ed["export_descr_unit.txt"].text, "\n")
blocks = {b.split("\n")[0].split(None, 1)[1].strip(): b for b in edu.split("type ")[1:]
          for b in ["type " + b] if b}
own = {k: [x.strip() for x in b.split("ownership", 1)[1].split("\n")[0].split(",")]
       for k, b in blocks.items()}
check("the shared unit is aragon's too", "aragon" in own["Shared Militia"])
check("sicily's own unit is not aragon's", "aragon" not in own["Sicilian Spearmen"])

dsts = {a.dst: a for a in p.clone.assets}
check("aragon's faction symbol replaces sicily's copy",
      dsts.get("ui/faction_symbols/aragon.tga") is not None
      and dsts["ui/faction_symbols/aragon.tga"].root)
check("aragon's unit cards replace sicily's folder",
      dsts.get("ui/units/aragon") is not None and dsts["ui/units/aragon"].root)
check("a place aragon has nothing for keeps the frame's picture",
      "menu/symbols/fe_buttons_24/symbol24_aragon.tga" in dsts
      and not dsts["menu/symbols/fe_buttons_24/symbol24_aragon.tga"].root)
check("the units left to transfer are said", any("Almogavars" in n for n in pl["notes"]))

# 2026-12-13 (report R-20261212-275C07): Novgorod brought from Kingdoms'
# Teutonic campaign came without its art or its names' texts. A Kingdoms
# campaign keeps both in its own packs (mods/<name>/data/... inside
# packs/data_0.pack), the names only as text/names.txt.strings.bin.
import struct  # noqa: E402
from unittransfer import gamepack  # noqa: E402


def write_pack(path: Path, files):
    """A PACK file holding ``files`` ({name: bytes}), every block stored (as test_gamepack's)."""
    names = list(files)
    blocks, firsts = [], []
    for name in names:
        firsts.append(len(blocks))
        blocks += [len(files[name][i:i + gamepack.BLOCK]) for i in range(0, len(files[name]), gamepack.BLOCK)]

    def records(data_at):
        out, starts = b"", []
        for name, first in zip(names, firsts):
            starts.append(len(out))
            rec = struct.pack("<4I", data_at, first, len(files[name]), len(files[name])) + name.encode() + b"\0"
            out += rec + b"\0" * (-len(rec) % 4)
            data_at += len(files[name])
        return out, starts

    head = 24 + 4 * (len(names) - 1) + 4 * len(blocks)
    index, starts = records(head + len(records(0)[0]))
    path.write_bytes(b"PACK" + struct.pack("<HHIIII", 0, 3, len(names), len(index), len(blocks), 0)
                     + struct.pack(f"<{len(names) - 1}I", *starts[1:])
                     + struct.pack(f"<{len(blocks)}I", *blocks) + index + b"".join(files[n] for n in names))

packed_root = tmp / "kingdoms" / "mods" / "Packed"
packed = build(packed_root, OTHER, OTHER_TEXT, OTHER_NAMES, [])
(Path(packed.data) / "text" / "names.txt").unlink()
(packed_root / "packs").mkdir(parents=True)
inside = {f"mods/packed/data/{rel}".lower(): b"ART " + rel.encode("utf-8") for rel in OTHER_ART}
inside["mods/packed/data/text/names.txt.strings.bin"] = stringsbin.encode(stringsbin.compile_txt(crlf(OTHER_NAMES)))
write_pack(packed_root / "packs" / "data_0.pack", inside)
packed = Mod(packed_root)
pp = fb.plan(here, packed, {"faction": "aragon", "new": "aragon"})
pdst = {a.dst.lower(): a for a in pp.clone.assets}
sym = pdst.get("ui/faction_symbols/aragon.tga")
card = next((a for d, a in pdst.items() if d.startswith("ui/units/aragon/")), None)
check("a packed campaign's faction symbol and unit cards are brought out of its pack",
      sym is not None and sym.root and (Path(sym.root) / sym.src).read_bytes() == b"ART ui/faction_symbols/aragon.tga"
      and card is not None and card.root)
pnt = dict(stringsbin.from_txt({e.rel: e for e in pp.clone.written()}["text/names.txt"].text))
check("its names' texts are read out of its names.txt.strings.bin",
      pnt.get("Jaume") == "Jaume" and pnt.get("Violant") == "Violant"
      and not any("neither mod" in w for w in pp.payload()["warnings"]))

# The report itself, on the real files when this machine has them: Kingdoms'
# Teutonic campaign (packed) into a mod with the base game's models.
from tests import _realmod  # noqa: E402
GAME = _realmod.game(required=False)
TEUT = GAME / "mods" / "teutonic" if GAME else None
if TEUT is not None and (TEUT / "packs").is_dir() and gamepack.pack_paths(GAME):
    from unittransfer import modeldb as mdb  # noqa: E402
    from unittransfer import edu as edumod  # noqa: E402
    groot = tmp / "game"
    (groot / "mods").mkdir(parents=True)
    import os  # noqa: E402
    for name, target in (("packs", GAME / "packs"), ("mods/teutonic", TEUT)):
        os.symlink(target, groot / name, target_is_directory=True) if hasattr(os, "symlink") else None
    destd = groot / "mods" / "Dest" / "data"
    pre = "mods/teutonic/data/"
    for pk in gamepack.packs(TEUT):
        for name in pk.entries:
            rel = name[len(pre):] if name.startswith(pre) else ""
            if rel.endswith((".txt", ".xml", ".bin")) and not rel.startswith(("animations/", "sounds/")):
                (destd / rel).parent.mkdir(parents=True, exist_ok=True)
                (destd / rel).write_bytes(pk.read(name))
    (destd / "unit_models").mkdir(parents=True, exist_ok=True)
    (destd / "unit_models" / "battle_models.modeldb").write_bytes(
        gamepack.read_bytes("unit_models/battle_models.modeldb", GAME))
    tp = fb.plan(Mod(groot / "mods" / "Dest"), Mod(groot / "mods" / "teutonic"), {"faction": "novgorod", "new": "novgorodx"})
    tpl = tp.payload()
    twr = {e.rel: e for e in tp.clone.written()}
    owned = {n.lower() for u in edumod.parse_text(twr["export_descr_unit.txt"].text).units
             if "novgorodx" in [o.strip().lower() for o in u.ownership]
             for n in [u.soldier_model] + list(u.armour_ug_models or []) if n}
    skinned = mdb.parse_text(twr["unit_models/battle_models.modeldb"].text) if "unit_models/battle_models.modeldb" in twr else None
    bare = sorted(e.name for e in (skinned.entries if skinned else []) if e.name.lower() in owned
                  and not any(t.faction.lower() == "novgorodx" for t in e.main_textures))
    art = sum(1 for a in tp.clone.assets if a.root and "novgorodx" in a.dst.lower())
    check(f"Teutonic's Novgorod: {art} art files out of its packs, its names' texts found, and every one "
          f"of the {len(owned)} models its units wear has a skin for it ({len(bare)} without: {bare[:4]})",
          tpl["ok"] and art >= 100 and skinned is not None and not bare
          and not any("neither mod" in w or "9 of the 9" in w for w in tpl["warnings"]))
    # 2026-12-20 (report R-20261220-C2105E): units seen, but the captain
    # invisible or a riderless horse, and Russia's banners. The officers, the
    # mounts and the generals' battle_model are models the faction shows too,
    # and its banner rows should name the banner art brought for it.
    dest = Mod(groot / "mods" / "Dest")
    mine = [u for u in edumod.parse_text(twr["export_descr_unit.txt"].text).units
            if "novgorodx" in [o.strip().lower() for o in u.ownership]]
    chars, facs = set(), []
    for line in kb.to_newline(twr["descr_character.txt"].text, "\n").split("\n"):
        w = line.split(None, 1)
        if w and w[0] == "faction":
            facs = [x.strip().lower() for x in w[1].split(",")] if len(w) > 1 else []
        elif w and w[0] == "battle_model" and "novgorodx" in facs and len(w) > 1:
            chars.add(w[1].strip().lower())
    worn = ({o.lower() for u in mine for o in u.officers}
            | {dest.mount_model(u.mount) for u in mine if u.mount} | chars) - {None}
    worn &= {e.name.lower() for e in skinned.entries}
    bare2 = sorted(e.name for e in skinned.entries if e.name.lower() in worn
                   and not any(t.faction.lower() == "novgorodx" for t in e.main_textures))
    check(f"its officers, mounts and generals' models have a skin for it too: {len(worn)} model(s), "
          f"{len(bare2)} without: {bare2[:4]}", worn and not bare2)
    rows = re.findall(r'<[^>]*\bFaction\s*=\s*"novgorodx"[^>]*>',
                      twr["descr_banners_new.xml"].text if "descr_banners_new.xml" in twr else "", re.I)
    laid_banners = [a.dst.lower() for a in tp.clone.assets if a.root and a.dst.lower().startswith("banners/")]
    fr = re.escape(tp.frame)
    frame_named = [r for r in rows
                   if any(re.sub(r"(?i)" + fr, "novgorodx", m.lower().replace("\\", "/")) in laid_banners
                          for m in re.findall(r'"([^"]*banner_' + fr + r'[^"]*)"', r, re.I))]
    check(f"its banner rows name the banner art brought for it ({len(rows)} row(s), "
          f"{len(laid_banners)} banner file(s) brought, {len(frame_named)} still the frame's)",
          rows and laid_banners and not frame_named)
    # and its own shields, out of Teutonic's sheets onto the base game's: the
    # end-turn scroll and the faction summary draw them by name (2026-12-21)
    from PIL import Image  # noqa: E402
    from unittransfer import spritesheet as ss  # noqa: E402
    drawn = []
    for rel, theirs in (("ui/strategy.sd", "FACTION_LOGO_NOVGOROD"), ("ui/shared.sd", "SMALL_FACTION_LOGO_NOVGOROD")):
        e = twr.get(rel)
        sh = ss.parse(e.data) if e is not None and e.data else None
        sp = sh.find(theirs + "X") if sh else None
        a = next((x for x in tp.clone.assets if sp and x.dst.endswith("/interface/" + sh.pages[sp.page])), None)
        src = ss.parse(ss.game_bytes(Mod(groot / "mods" / "teutonic"), rel))
        ssp = src.find(theirs)
        tpic = fb._source_page(tp, src.pages[ssp.page], "eastern_european")
        if a is not None:
            got = Image.open(Path(a.root) / a.src).convert("RGBA").crop((sp.left, sp.top, sp.right, sp.bottom))
            want = tpic.crop((ssp.left, ssp.top, ssp.right, ssp.bottom))
            drawn.append(got.tobytes() == want.tobytes() and got.getextrema()[3][1] > 0)
    roster = kb.to_newline(twr["descr_sm_factions.txt"].text, "\n")
    check(f"Teutonic's own Novgorod shields come onto the base game's sheets ({drawn})",
          drawn == [True, True] and "FACTION_LOGO_NOVGORODX" in roster)
    # its shown name and event texts are Teutonic's, read out of its packs
    theirs = dict(stringsbin.from_txt(fb._strings(Mod(groot / "mods" / "teutonic"), "text/expanded.txt")))
    shown = dict(stringsbin.from_txt(twr["text/expanded.txt"].text)) if "text/expanded.txt" in twr else {}
    emt = [k for k in theirs if k.startswith("EMT_NOVGOROD_")]
    same = [k for k in emt if shown.get(k.replace("EMT_NOVGOROD_", "EMT_NOVGORODX_")) == theirs[k]]
    check(f"its shown name and event texts are Teutonic's (name {shown.get('NOVGORODX')!r}, "
          f"{len(same)} of {len(emt)} event texts)",
          theirs.get("NOVGOROD") and shown.get("NOVGORODX") == theirs["NOVGOROD"] and emt and len(same) == len(emt))
    # 2026-12-23 (R-20261222-7F0F63): a mod on M2EX's text models with the base
    # game's own units (none shared) and one model that already names novgorod.
    # Its campaign armies and captains were invisible, its city banner black
    # and its army banners Russia's.
    from unittransfer import modeltext as mt  # noqa: E402
    from unittransfer import sidefiles as sf  # noqa: E402
    textd = groot / "mods" / "TextDest" / "data"
    for pk in gamepack.packs(GAME):
        for name in pk.entries:
            rel = name[5:] if name.startswith("data/") else ""
            if rel.endswith((".txt", ".xml")) and not rel.startswith(("animations/", "sounds/")):
                (textd / rel).parent.mkdir(parents=True, exist_ok=True)
                (textd / rel).write_bytes(gamepack.read_bytes(rel, GAME))
    (textd / "unit_models").mkdir(parents=True, exist_ok=True)
    (textd / "unit_models" / "battle_models.modeldb").write_bytes(
        gamepack.read_bytes("unit_models/battle_models.modeldb", GAME))
    listed = mt.text_from_db(Mod(textd.parent).modeldb)
    listed += ("\r\ntype leftover\r\nskeleton MTW2_Swordsman\r\nmesh a/b.mesh, 80\r\n"
               "texture novgorod, a/b.texture, a/n.texture, a/s.spr\r\n")
    (textd / mt.TEXT_REL).write_bytes(listed.encode("latin-1"))
    (textd / mt.CAPS_REL).write_bytes(b"model_battle_source text\r\n")
    tm = Mod(textd.parent)
    xp = fb.plan(tm, Mod(groot / "mods" / "teutonic"), {"faction": "novgorod", "new": "novgorod"})
    xw = {e.rel: e for e in xp.clone.written()}
    skins = {e.name: {t.faction.lower() for t in e.main_textures}
             for e in mt.parse(xw[mt.TEXT_REL].text if mt.TEXT_REL in xw else listed)}
    russian = [n for n, f in skins.items() if "russia" in f]
    unskinned = [n for n in russian if "novgorod" not in skins[n]]
    check(f"text models: every one of the {len(russian)} models {xp.frame} wears is skinned for it "
          f"({len(unskinned)} not: {unskinned[:3]}), {len(xp.shared)} unit(s) shared",
          tm.text_models and not xp.shared and len(russian) > 50 and not unskinned)
    check("text models: the .modeldb the game does not read is left alone",
          "unit_models/battle_models.modeldb" not in xw)
    # a captain's model the frame has no record in: only the skin step reaches it
    bare_cap = re.sub(r"(?im)^texture(_attachments)?[ \t]+russia[ \t]*,.*\r?\n", "",
                      listed[listed.index("northern_captain"):].split("\r\n\r\n")[0])
    cut = listed.index("northern_captain")
    rest = listed[cut:]
    (textd / mt.TEXT_REL).write_bytes(
        (listed[:cut] + bare_cap + rest[len(rest.split("\r\n\r\n")[0]):]).encode("latin-1"))
    cp = fb.plan(Mod(textd.parent), Mod(groot / "mods" / "teutonic"), {"faction": "novgorod", "new": "novgorod"})
    cw = {e.rel: e for e in cp.clone.written()}
    cap = next(e for e in mt.parse(cw[mt.TEXT_REL].text) if e.name == "northern_captain")
    check("text models: a captain's model with no skin for the frame gets one in the text file",
          not any(t.faction == "russia" for t in cap.main_textures)
          and [t.faction for t in cap.main_textures].count("novgorod") == 1
          and "unit_models/battle_models.modeldb" not in cw)
    dsts = [a.dst.lower() for a in xp.clone.assets]
    check("the campaign symbol's own banner texture comes with it",
          "models_strat/symbol_novgorod.cas" in dsts
          and "models_strat/textures/#banner_symbol_novgorod.tga" in dsts)
    std = [r for r in sf.parse_standards(kb.to_newline(xw["descr_standards.txt"].text, "\n"))[1]
           if r.kind == "symbols"] if "descr_standards.txt" in xw else []
    fsheets = [r.values[0] for r in std if r.section == "factions"]
    rec26 = fb._find(fb.fac.parse_text(xw[fb.fac.REL].text), "novgorod")
    count = len(fb.fac.parse_text(xw[fb.fac.REL].text).records)
    check(f"its army banner's symbol sheet is added after the mod's six and picked "
          f"({len(fsheets)} sheets, index {rec26.get('standard_index')} of {count} factions)",
          len(fsheets) == 7 and len(std) == 9 and rec26.get("standard_index") == "24" and count > 24
          and fsheets[6].lower() in dsts)
    # a roster already counting past its own sheets (DaC) is not shifted
    ros = (textd / fb.fac.REL).read_bytes()
    (textd / fb.fac.REL).write_bytes(re.sub(rb"(?m)^(standard_index\s+)12\b", rb"\g<1>25", ros, count=1))
    sp = fb.plan(Mod(textd.parent), Mod(groot / "mods" / "teutonic"), {"faction": "novgorod", "new": "novgorod"})
    sw = {e.rel: e for e in sp.clone.written()}
    check("a roster that counts past its own sheets gets a warning, not a new sheet",
          "descr_standards.txt" not in sw and any("standard_index" in w for w in sp.warnings))
else:
    print("  (Kingdoms' teutonic is not installed here: the real-files check is skipped)")

# 2026-12-24, seen in M2EX with the reporter's own mod: the game keeps one symbol
# slot per faction and reads an index past them out of the rebels' symbols, so
# Novgorod's 26 in a mod of 26 factions flew the rebels' mark; 23 of the frame's
# units stayed in its custom battle list; and 132 recruit lines gave it units it
# does not own, an error each in the game's log.
from PIL import Image  # noqa: E402
from unittransfer import sidefiles as sf  # noqa: E402
CELLS = ((0, 0), (32, 0), (0, 32), (32, 32))


def sheet_of(*colours):
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    for at, c in zip(CELLS, colours):
        if c:
            im.paste(c, (at[0], at[1], at[0] + 32, at[1] + 32))
    return im


def flagged(name, slots, sheets, more=None):
    """A mod whose factions are ``slots`` ({slot: standard_index}) on ``sheets``."""
    files = {fb.fac.REL: "".join(
        record(s, "southern_european", "catholic", f"red {len(slots)}, green 2, blue 3", s)
        .replace("standard_index\t\t\t\t6", f"standard_index\t\t\t\t{i}") for s, i in slots.items())}
    files[sf.STANDARDS_REL] = "factions\n" + "".join(
        f"symbols\t\tbanners/s{i}.tga\n" for i in range(len(sheets))) + "rebels_factions\nsymbols\t\tbanners/r.tga\n"
    files["export_descr_unit.txt"] = unit("Plain", ", ".join(slots))
    files.update(more or {})
    mod = build(tmp / name, files, "".join("{%s}\t%s\n" % (s.upper(), s) for s in slots), "{A}A\n", [])
    (Path(mod.data) / "banners").mkdir()
    for i, im in enumerate(sheets):
        im.save(Path(mod.data) / "banners" / f"s{i}.tga")
    return Mod(mod.root)


def flown(plan_):
    """(index, factions, sheets, the colour in the middle of that cell, every sheet) as planned."""
    w = {e.rel: e for e in plan_.clone.written()}
    recs = fb.fac.parse_text(kb.to_newline(w[fb.fac.REL].text, "\n"))
    text = w[sf.STANDARDS_REL].text if sf.STANDARDS_REL in w else fb._read(plan_.mod, sf.STANDARDS_REL, sf.ENCODING)
    names = [r.values[0] for r in sf.parse_standards(kb.to_newline(text, "\n"))[1]
             if r.kind == "symbols" and r.section == "factions"]
    pics = []
    for n in names:
        a = next((x for x in plan_.clone.assets if x.dst == n), None)
        path = Path(a.root) / a.src if a else Path(plan_.mod.data) / n
        pics.append(Image.open(path).convert("RGBA"))
    index = int(fb._find(recs, "bear").get("standard_index"))
    x, y = CELLS[index % 4]
    colour = pics[index // 4].getpixel((x + 16, y + 16)) if index // 4 < len(pics) else None
    return index, len(recs.records), names, colour, pics


R, G, B, Y, BEAR = [(200, 0, 0, 255), (0, 200, 0, 255), (0, 0, 200, 255), (200, 200, 0, 255), (90, 60, 30, 255)]
bears = flagged("Bears", {"x0": 0, "x1": 1, "x2": 2, "x3": 3, "x4": 4, "x5": 5, "bear": 6},
                [sheet_of(R, G, B, Y), sheet_of(R, G, BEAR, Y)])
full = flagged("Full", {"a": 0, "b": 1, "c": 2, "d": 3}, [sheet_of(R, G, B, Y)])
idx, n, names_, colour, pics = flown(fb.plan(full, bears, {"faction": "bear", "new": "bear"}))
check(f"a sheet is added when the mod's are full, and the index is one the game has a slot for "
      f"(index {idx} of {n} factions, {len(names_)} sheets, {colour})",
      idx == 4 and idx < n and len(names_) == 2 and colour == BEAR)
check("only its own symbol is on the added sheet",
      len(pics) == 2 and all(pics[1].getpixel((x + 16, y + 16))[3] == 0 for x, y in CELLS[1:]))
room = flagged("Room", {"a": 0, "b": 1, "c": 3, "d": 4}, [sheet_of(R, G, B, Y), sheet_of(R, G, B, Y)])
idx, n, names_, colour, pics = flown(fb.plan(room, bears, {"faction": "bear", "new": "bear"}))
check(f"with more cells than factions it takes one no faction uses, under the count "
      f"(index {idx} of {n}, {len(names_)} sheets, {colour})",
      idx == 2 and len(names_) == 2 and colour == BEAR)
check("the other symbols of that sheet are as they were, and the mod's own file is not written over",
      [pics[0].getpixel((x + 16, y + 16)) for x, y in (CELLS[0], CELLS[1], CELLS[3])] == [R, G, Y]
      and names_[0] != "banners/s0.tga" and names_[1] == "banners/s1.tga")
same = flagged("Same", {"a": 0, "b": 1, "c": 2, "d": 3},
               [sheet_of(R, G, B, Y), sheet_of(R, G, BEAR, Y)])
idx, n, names_, colour, pics = flown(fb.plan(same, bears, {"faction": "bear", "new": "bear"}))
check(f"the source's sheet already here is not used past the count (index {idx} of {n}, {colour})",
      idx < n and idx not in (0, 1, 2, 3) and colour == BEAR)

EDU_ERA = "".join(u.rstrip("\n") + "\n" + e for u, e in (
    (unit("Theirs", "a, b"), "era 0            a, b\nera 1            a ; late\n"),
    (unit("Engine", "southern_european"), "era 0            a, b\n"),
    (unit("Both Have", "b, a, bear"), "era 0            a, bear\n")))
EDB = """
building barracks
{
    levels town_watch
    {
        town_watch city requires factions { a, b, }
        {
            capability
            {
                recruit_pool "Theirs"  1   0.2   2  0  requires factions { a, b, }  ; note
                recruit_pool "Theirs"  1   0.2   2  0  requires factions { a }
                recruit_pool "Theirs"  1   0.2   2  0  requires not factions { a, }
                recruit_pool "Engine"  1   0.2   2  0  requires factions { a, b, }
                recruit_pool "Both Have"  1   0.2   2  0  requires factions { a, b, }
            }
        }
    }
}
"""
units_here = flagged("UnitsHere", {"a": 0, "b": 1}, [sheet_of(R, G)],
                     {"export_descr_unit.txt": EDU_ERA, "export_descr_buildings.txt": EDB})
units_there = flagged("UnitsThere", {"b": 0, "bear": 1}, [sheet_of(R, BEAR)],
                      {"export_descr_unit.txt": unit("Both Have", "bear").rstrip("\n") + "\nera 0            a, bear\n"})
for keep in (False, True):
    up = fb.plan(units_here, units_there, {"faction": "bear", "new": "bear", "source": "a", "frame_units": keep})
    uw = {e.rel: kb.to_newline(e.text, "\n") for e in up.clone.written() if e.text}
    eras = [re.sub(r"\s+", " ", x) for x in uw["export_descr_unit.txt"].split("\n") if x.startswith("era")]
    pools = [x.strip() for x in uw["export_descr_buildings.txt"].split("\n") if "recruit_pool" in x]
    head = next(x for x in uw["export_descr_buildings.txt"].split("\n") if "town_watch city" in x)
    if keep:
        check("frame_units keeps the frame's units in its custom battles and recruitment",
              eras[0] == "era 0 a, b, bear" and "bear" in pools[0] and "bear" in pools[1])
        continue
    check(f"a unit it does not own leaves its custom battle list too ({eras})",
          up.shared == ["Both Have"] and eras[:2] == ["era 0 a, b", "era 1 a; late"])
    check("one it owns, by name or through its culture, stays in it",
          "bear" in eras[2] and "bear" in eras[3])
    check(f"the recruit lines of a unit it does not own do not name it, and are as they were ({pools[:2]})",
          pools[:2] == ['recruit_pool "Theirs"  1   0.2   2  0  requires factions { a, b, }  ; note',
                        'recruit_pool "Theirs"  1   0.2   2  0  requires factions { a }'])
    check("a `not` list still names it, as do its own units' lines and the building itself",
          all("bear" in x for x in pools[2:] + [head]))

# the units that come after are renamed copies of the frame's, and their recruit
# lines are copies of its own: with those no longer naming the new faction, none
# of the 29 could be recruited anywhere (2026-12-24, on the reporter's mod)
own_there = flagged("OwnThere", {"b": 0, "bear": 1}, [sheet_of(R, BEAR)],
                    {"export_descr_unit.txt": unit("Theirs", "bear", "bearman"),
                     "unit_models/battle_models.modeldb": _minimod.modeldb()})
(Path(units_here.data) / "unit_models").mkdir()
kb.write_text(Path(units_here.data) / "unit_models" / "battle_models.modeldb", _minimod.modeldb(), "latin-1")
rp = fb.plan(units_here, own_there, {"faction": "bear", "new": "bear", "source": "a"})
rr = fb.apply(rp, lambda: Mod(units_here.root))
lines = [re.sub(r"\s+", " ", x.strip()) for x in kb.to_newline(
    fb._read(Mod(units_here.root), "export_descr_buildings.txt", fb.fac.ENCODING), "\n").split("\n") if "recruit_pool" in x]
mine_ = [x for x in lines if '"Theirs (bear)"' in x]
check(f"a unit brought beside the frame's own is recruited where the frame's is, by the new faction alone "
      f"({mine_}, failed {rr['units_failed']})",
      any("requires factions { bear, }" in x for x in mine_)
      and not any("bear" in x for x in lines if '"Theirs"' in x and "not factions" not in x))

p2 = fb.plan(here, other, {"faction": "nobody", "new": "x"})
check("a faction the other mod lacks is refused", p2.errors and not p2.payload()["ok"])
p3 = fb.plan(here, other, {"faction": "aragon", "new": "aragon", "frame_units": True})
e3 = kb.to_newline({e.rel: e for e in p3.clone.written()}["export_descr_unit.txt"].text, "\n")
check("frame_units keeps sicily's units too",
      "sicily, aragon" in e3.split("Sicilian Spearmen")[1].split("type")[0])


# ---------------------------------------------------------------------------
# the write, then one Undo

res = fb.apply(p, lambda: Mod(here.root))
data = Path(here.root) / "data"
check("the faction is written", res.get("faction") == "aragon" and res.get("id"))
check("the brought symbol landed", (data / "models_strat/symbol_aragon.CAS").read_bytes()
      == b"ART models_strat/symbol_aragon.CAS")
check("aragon's unit card landed",
      (data / "ui/units/aragon/#almogavars.tga").is_file())
check("a unit that cannot come is reported, not fatal",
      isinstance(res.get("units_failed"), list)
      and len(res.get("units") or []) + len(res["units_failed"]) == 1)
for u in res.get("units") or []:
    transfer.undo(u["id"])
undo = transfer.undo(res["id"])
after = {p_.relative_to(here.root).as_posix(): p_.read_bytes()
         for p_ in Path(here.root).rglob("*") if p_.is_file()}
check("undo puts every file back byte for byte",
      all(after.get(k) == v for k, v in before.items()))
check("undo removes every file the bring created",
      not [k for k in after if k not in before and not k.endswith(".strings.bin")])

print()
print(f"{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
