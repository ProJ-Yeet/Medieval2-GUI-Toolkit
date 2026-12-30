"""Write ``docs/MODULES.md``: every module by area, in its own first sentence.

    python dev/docs/module_map.py                 # from main/

A new module gets its area in :data:`AREAS` below; ``tests/test_docs.py`` fails
while one is missing or the file is not what this would write.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

MAIN = Path(__file__).resolve().parents[2]
PKG, JS, OUT = MAIN / "unittransfer", MAIN / "web" / "js", MAIN / "docs" / "MODULES.md"

AREAS = {
    "The server": "server origin webstate kept registry payloads startup updater update_worker report folder_dialog",
    "Mods, saves and the log": "mod config logutil i18n modflags modlogo modfork modfiles modreport changesets cleaner "
        "fileswap projectzip gamepack packfiles vanilla engines eop rawtext modelspot codeview gamelog",
    "Checks": "health crashrules launchcheck rehearse diplocheck educeil standcalc",
    "Text and file formats": "textdiff flatrecord keyblock leafxml localization strings stringsbin namekeys minorfiles "
        "sidefiles maptga cas casanim rome",
    "Units": "edu edit vocab edusort bulkstats marks unitlib unitrefs unittypical unrecruitable unusedunits "
        "lookalike mounts mountedit projectiles effects weaponsounds weaponrest weaponswap",
    "Unit designer and Unit Sheets": "builder_calculator builder_contract builder_designer builder_mercs "
        "builder_projects unit_sheets sheet_interchange sheet_native sheet_ops sheet_recruit sheet_tags edb_balance",
    "Transfers between mods": "transfer pack portrecords romeback romeport",
    "Battle models": "modeldb bmdb bmdbdedupe bmdborganise dupes mesh meshwrite meshfolder loosemesh modelexport "
        "modeltext texconv dxt normalregen sprites spritesheet skelslots bowbones testudo testudomotion",
    "Animations": "animconvert animcross animedit animimport animkit animloose animmatch animpack animproj animslot animview packdupes packhouse skeltables slotneeds",
    "Armory Studio": "armory armbake armengine armlib armlit armpbr armreskin armtargets armunit cycleslook keyforce "
        "flagbearer folderimport",
    "Pictures": "icons images cards cardart cardpreset artbrowse artrecolour bannermaker banners emblem menusheets",
    "Factions": "factions factionaudit factionbring factionclone factionsites factionstart characters charmodels culturechange "
        "heroabilities radar",
    "Buildings and settlements": "buildings bldreach edbimport edbvocab walls boilingoil settlemech settlemodel settlestretch stretchjob",
    "Traits, guilds, sounds and rules": "traits ancillaries guilds triggers winconds areaeffects vegtext voices "
        "sounds soundbanks soundscripts rebelpools mercpools",
    "Campaign map": "campmap campaint mapbundle mapcheck mapdraw mapfe mapgen maphelpers mapnew mapnewreal "
        "mapquery mapreal mapresize mapsnap mapterrain mapvocab osmmap osmsites hydrorivers heightsex riverfix "
        "climatenew regiondel renames spawns",
    "Campaigns and descr_strat": "campnew campimport campstrat campdb campevents campfiles stratcamp stratchar "
        "stratedit stratfamily ownarmies settlefaction stratobj stratmap stratbuild stratscene hordestart manytowns",
    "Scripts and Lua": "scripts scriptbuilder scriptfiles scriptaddons scriptcompat scriptdocs scriptwords "
        "campscript luaapi luarun luascan lua_cli",
}
HEAD = """# Modules

Every module by area, in the first sentence of its own docstring. Written by
`python dev/docs/module_map.py`; the areas are set there. How the pieces work
together is in [ARCHITECTURE.md](ARCHITECTURE.md), the traps of single modules in
[MODULE_NOTES.md](MODULE_NOTES.md).
"""


def sentence(text: str) -> str:
    """The first sentence that says something: past "Phase 87h.", "96f:" and a script's own name."""
    text = re.sub(r"[=\-*_]{4,}", "", text).strip()
    text = " ".join(re.split(r"\n\s*\n|Part of the Medieval 2 GUI", text, maxsplit=1)[0].split())
    text = re.sub(r"^((Phase )?\d+[a-z0-9]*[.:]|\w+\.js -+)\s+", "", text)
    text = re.split(r"(?<=[^.][.;)])\s+(?=[A-Z`\"(*])|:: |: python ", text, maxsplit=1)[0]
    if len(text) > 170:
        text = text[:170].rsplit(" ", 1)[0].rstrip(",;:") + " ..."
    text = re.sub(r":mod:`(?:~?unittransfer\.)?([^`]+)`", r"`\1`", text).replace("``", "`")
    return text.replace("|", "\\|").rstrip(";:" if text.endswith("...") else ".;:")


def modules() -> set:
    return {p.stem for p in PKG.glob("*.py")} - {"__init__"}


def placed() -> list:
    return [m for names in AREAS.values() for m in names.split()]


def render() -> str:
    out = [HEAD]
    here = modules()
    for area, names in AREAS.items():
        out += [f"## {area}", "", "| Module | |", "|---|---|"]
        for m in names.split():
            if m in here:
                doc = ast.get_docstring(ast.parse((PKG / f"{m}.py").read_text(encoding="utf-8"))) or ""
                out.append(f"| `{m}.py` | {sentence(doc)} |")
        out.append("")
    out += ["## The page (`web/js/`)", "",
            "Plain scripts sharing one global scope, loaded in the order `web/index.html` lists "
            "them. `core.js` holds the page's state, the modes and the API calls.", "",
            "| Script | |", "|---|---|"]
    for p in sorted(JS.glob("*.js")):
        m = re.match(r"\s*(?:/\*(.*?)\*/|((?://[^\n]*\n)+))", p.read_text(encoding="utf-8"), re.S)
        text = re.sub(r"(?m)^\s*(//|\*)", "", (m.group(1) or m.group(2)) if m else "")
        out.append(f"| `{p.name}` | {sentence(text)} |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8", newline="\n")
    print(f"wrote {OUT}; without an area: {sorted(modules() - set(placed()))}")
