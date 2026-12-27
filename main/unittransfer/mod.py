"""Mod abstraction: locate the data files of one M2TW mod and lazily parse them.

A mod is a folder containing ``data/``. We resolve the canonical file paths,
discover faction folders (for icon lookup / UI grouping) and expose parsed
EDU / localisation / modeldb databases on demand.
"""
from __future__ import annotations

import os
import time
from functools import cached_property
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import (buildings as buildings_mod, edu, engines as engines_mod,
               eop as eop_mod, localization, luascan, modeldb, modflags,
               mounts as mounts_mod, projectiles as projectiles_mod,
               sounds as sounds_mod)
from . import i18n as _i18n


#: How long after a folder's recorded mtime a second change to it could still
#: land on that same mtime - the window :meth:`Mod._dir_index` will not trust a
#: cached listing inside.
#:
#: Not a measurement of one machine: NTFS stores 100 ns timestamps but they are
#: written from the system clock, whose granularity is the timer tick - 15.625 ms
#: by default on Windows, and lower only while some process happens to have asked
#: for a finer one (0.5 ms was what this machine measured, with Pillow loaded).
#: 50 ms clears the default tick three times over and still means "the folder was
#: written to a moment ago", which is the only situation the extra listing costs
#: anything in.
_MTIME_GRAIN_NS = 50_000_000


class ModDataError(OSError, ValueError):
    """A file this mod needs is missing, or will not parse.

    Kept apart from the exceptions that mean "the toolkit is broken", because
    this one never does. A mod whose roster still lives inside a ``.pack``, or
    whose modeldb was hand-edited until no reader can follow it, is a mod
    problem - and the person holding it can fix it the moment they are told
    which file and where. So the server answers these with the sentence and a
    409 instead of a 500 and a traceback nobody outside this repo can read.

    Both bases are deliberate, and neither is decoration. This used to arrive as
    a bare ``FileNotFoundError``, or as the ``ValueError`` a parser raised, and
    the code that copes with an incomplete mod already says so: ``except
    (OSError, AttributeError, ValueError)`` around a best-effort read is the
    pattern in factions, minorfiles and the checks. A fresh ``Exception``
    subclass would have walked straight past every one of those guards and
    turned a tolerated absence into a crash. Inheriting from both keeps them all
    working, and the server can still catch this one first, by name.
    """


class Mod:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.data = self.root / "data"
        if not self.data.is_dir():
            raise FileNotFoundError(_i18n.msg("eng.mod.no_data_folder_under", "no data/ folder under {root}", root=self.root))
        # folder -> (its mtime when listed, {lower-case filename: path},
        # whether that mtime was too fresh to trust). See :meth:`_dir_index`.
        self._icon_dirs: Dict[Path, Tuple[int, Dict[str, Path], bool]] = {}

    @property
    def name(self) -> str:
        return self.root.name

    @cached_property
    def rome_root(self) -> Optional[Path]:
        """Rome: Total War's folder when this is Rome or a mod folder of its, else None."""
        from . import rome
        return rome.game_root(self.root)

    @property
    def game(self) -> str:
        """Which game this is for, off its files: ``"med2"`` or ``"rome"``."""
        return "rome" if self.rome_root is not None else "med2"

    # ---- canonical file paths ------------------------------------------
    @property
    def edu_path(self) -> Path:
        return self.data / "export_descr_unit.txt"

    @property
    def export_units_path(self) -> Path:
        return self.data / "text" / "export_units.txt"

    @property
    def modeldb_path(self) -> Path:
        return self.data / "unit_models" / "battle_models.modeldb"

    @property
    def ui_units_dir(self) -> Path:
        return self.data / "ui" / "units"

    @property
    def ui_unit_info_dir(self) -> Path:
        return self.data / "ui" / "unit_info"

    @property
    def unit_models_dir(self) -> Path:
        return self.data / "unit_models"

    @property
    def descr_mount_path(self) -> Path:
        return self.data / "descr_mount.txt"

    @property
    def models_strat_dir(self) -> Path:
        """The strat map's model tree - the other half of a mod's 3D art."""
        return self.data / "models_strat"

    @property
    def descr_model_strat_path(self) -> Path:
        return self.data / "descr_model_strat.txt"

    @property
    def descr_projectile_path(self) -> Path:
        # Rome reads the second of the two it ships
        return self.data / ("descr_projectile_new.txt" if self.game == "rome" else "descr_projectile.txt")

    @property
    def descr_engines_path(self) -> Path:
        return self.data / "descr_engines.txt"

    @property
    def descr_mounted_engines_path(self) -> Path:
        return self.data / "descr_mounted_engines.txt"

    @property
    def descr_engine_skeleton_path(self) -> Path:
        return self.data / "descr_engine_skeleton.txt"

    @property
    def expanded_path(self) -> Path:
        if self.rome_root is not None:
            # Barbarian Invasion's, which the Rome it is installed with reads too: only
            # it names the factions
            for data in (self.data, self.rome_root / "data"):
                if (data / "text" / "expanded_bi.txt").is_file():
                    return data / "text" / "expanded_bi.txt"
        return self.data / "text" / "expanded.txt"

    @property
    def eds_path(self) -> Path:
        """The unit voice bank (``export_descr_sounds_units_voice.txt``)."""
        return self.data / sounds_mod.EDS_REL

    @property
    def edct_path(self) -> Path:
        """Character traits (``export_descr_character_traits.txt``)."""
        return self.data / "export_descr_character_traits.txt"

    @property
    def eda_path(self) -> Path:
        """Ancillaries (``export_descr_ancillaries.txt``)."""
        return self.data / "export_descr_ancillaries.txt"

    @property
    def edb_path(self) -> Path:
        """The settlement-building database (``export_descr_buildings.txt``)."""
        return self.data / buildings_mod.EDB_REL

    @property
    def building_loc_path(self) -> Path:
        return self.data / buildings_mod.LOC_REL

    def drop_caches(self) -> None:
        """Forget every cached read of this mod's files, after writing to them.

        Derived from the class's own ``cached_property`` set, never from a list
        of names. Two hand-written lists lived in ``edit`` and ``transfer`` and
        had drifted to 17 and 14 of the 23: ``ownership_factions`` is built from
        ``self.edu.units`` and was not among them while ``edu`` was, so after an
        edit it went on answering out of the EDU that had just been replaced.
        A property added later cannot be forgotten to be listed here.
        """
        for klass in type(self).__mro__:
            for name, attr in vars(klass).items():
                if isinstance(attr, cached_property):
                    self.__dict__.pop(name, None)

    # ---- parsed databases (cached) -------------------------------------
    def _rel(self, path: Path) -> str:
        """``data/export_descr_unit.txt`` - the way a person names the file."""
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return str(path)

    def packed_or(self, path: Path) -> Path:
        """``path``, or the copy this mod's own packs hold when it is not on
        disk (a Kingdoms campaign, or the base game read only). Readers that
        only look at the file go on seeing ``path`` missing when neither has it."""
        if path.exists():
            return path
        from . import gamepack
        try:
            packed, _found = gamepack.own_packed(self._rel(path), self)
        except (OSError, ValueError):
            packed = None
        return packed if packed is not None else path

    def game_or(self, path: Path) -> Path:
        """``path``, or where the game reads it when this mod does not ship it: in
        its own packs (a Kingdoms campaign, the base game), or in the game it
        sits in, whose file it then plays. A save still goes to ``path``."""
        if path.exists():
            return path
        from . import gamepack
        return gamepack.lookup_own(self._rel(path), self) or path

    def _icon_packs(self) -> list:
        """``(pack, prefix)`` for every pack a unit icon of this mod can come
        out of, in the order the game looks: its own, then the base game's.
        Empty for a plain mod, whose icons are only ever on disk here."""
        from . import gamepack
        seen, out = self.__dict__.get("_icon_packs_seen", (None, []))
        if seen is not None and time.monotonic() - seen < gamepack.RECHECK_SECONDS:
            return out                  # the unit list asks twice for every unit
        prefix = gamepack.own_prefix(self)
        out = [(p, prefix) for p in gamepack.packs(self.root)] if prefix else []
        if prefix and prefix != "data/":
            game = gamepack.game_root_of(self)
            if game is not None:
                out += [(p, "data/") for p in gamepack.packs(game)]
        if not prefix and self.game == "rome":
            out = [(p, "data/") for p in gamepack.packs(self.rome_root)]      # a card the mod leaves to the game
        self.__dict__["_icon_packs_seen"] = (time.monotonic(), out)
        return out

    def _read_required(self, path: Path, parse, missing: str):
        """Parse a file this mod cannot be opened without, or say why not.

        Two failures used to leave the same mark - a raw traceback and an HTTP
        500 - and both are ordinary states for a folder that merely LOOKS like a
        mod: the file is not there, or it is there and something has desynced
        it. Neither is a fault here, so both come back as a
        :class:`ModDataError` naming the file, with whatever the parser worked
        out about the damage kept on the end of the sentence.
        """
        # a Kingdoms campaign keeps every file in its own packs/, and a small mod
        # ships only what it changes: read it where the game does
        path = self.game_or(path)
        if not path.exists():
            raise ModDataError(_i18n.msg("eng.mod.is_not_there", "{name}: {rel} is not there. {missing}", name=self.name, rel=self._rel(path), missing=missing))
        try:
            return parse(path)
        except (ValueError, UnicodeError) as e:
            err = ModDataError(
                _i18n.msg("eng.mod.could_not_be_read", "{name}: {rel} could not be read. {e}", name=self.name, rel=self._rel(path), e=e))
            if getattr(e, "fix", None) is not None:
                # the parser recognised the damage and knows the mend; the
                # server offers it as a button (POST /api/repair_file)
                err.repair = {"mod": self.name, "file": self._rel(path)}
            if getattr(e, "at", None) is not None and path.is_relative_to(self.data):
                # it knows where it stopped, and the file is the mod's own: the page
                # offers to open it there (:mod:`unittransfer.modelspot`)
                err.spot = {"mod": self.name, "file": self._rel(path)}
            raise err from e
        except OSError as e:
            raise ModDataError(
                _i18n.msg("eng.mod.could_not_be_opened", "{name}: {rel} could not be opened - {e}", name=self.name, rel=self._rel(path), e=e)) from e

    #: Said about a required file found neither loose nor in the mod's own
    #: packs. The four Kingdoms campaigns keep everything in ``packs/`` and are
    #: read from there since 98f (``_read_required``), so this is now for a folder
    #: that is no whole mod.
    _PACKED = "It is not in the mod's own packs/ or in a game around it either, so there is nothing to read."

    @cached_property
    def edu(self) -> edu.EduFile:
        """Every unit the mod defines: the EDU *plus* its M2TWEOP unit files.

        Merged into one list on purpose - the unit picker, the transfer planner,
        the editor, the voice bank and the modeldb cleanup all want the mod's real
        roster, and an EOP unit that was invisible to the cleanup is exactly how a
        still-used battle model gets deleted. Each EOP unit keeps ``is_eop`` and
        the file it came from so writes go back to the right place.
        """
        parsed = self._read_required(
            self.edu_path, edu.parse_file,
            "Every unit the toolkit shows comes out of that file, so there is "
            "nothing here to open. " + self._PACKED)
        units, preambles = eop_mod.parse(self)
        parsed.units.extend(units)
        parsed.eop_preambles = preambles
        if self.game == "rome":
            # each faction of a culture that owns a unit fields it with a card of its own
            for u in parsed.units:
                u.ownership = self.owners_of(u.ownership)
        return parsed

    def owners_of(self, names) -> List[str]:
        """An ``ownership`` line's factions: Rome gives a unit to a culture ("roman") as often
        as to a faction."""
        of = {f.lower(): (c or "").lower() for f, c in self.faction_cultures.items()}
        return list(dict.fromkeys(
            f for o in names for f in ([o] if o in of or o not in of.values() else [k for k, c in of.items() if c == o])))

    @cached_property
    def eop_dirs(self) -> List[Path]:
        """Folders this mod's M2TWEOP unit files are read from (may be empty)."""
        return eop_mod.eop_dirs(self)

    @cached_property
    def m2ex(self) -> bool:
        """Has this mod been marked as running on M2EX?

        A per-mod setting somebody ticked, not something read off the files -
        nothing in ``data/`` records it. What it turns off is the engine's
        hardcoded ceilings, which M2EX replaces: see
        :mod:`unittransfer.modflags`. Separate from :attr:`eop_dirs`, which is
        about M2TWEOP and about where unit files live.
        """
        return modflags.is_m2ex(self)

    @cached_property
    def scanned_files(self) -> Dict[str, List[Path]]:
        """Every file the bmdb cleanup's safety nets read, from ONE tree walk.

        ``{"lua", "campaign", "modeldb"}`` - see :func:`luascan.mod_files`.
        Cached because finding them means walking the whole mod (a hundred
        thousand files on an overhaul) and three callers need three slices of the
        same answer.
        """
        return luascan.mod_files(self)

    @cached_property
    def lua_files(self) -> List[Path]:
        """Every ``.lua`` script in the mod."""
        return list(self.scanned_files["lua"])

    @cached_property
    def lua_tokens(self) -> Dict[str, "luascan.LuaHit"]:
        """Every identifier the mod's ``.lua`` scripts name -> where it was found.

        Cached on the mod because both the modeldb audit and the cleanup that
        follows it need the same answer, and re-walking a big mod's scripts for
        the second one is pure waste.
        """
        return luascan.scan(self)

    @cached_property
    def loc(self) -> localization.Localization:
        """Unit names and descriptions, read through the compiled cache if needed.

        The game reads ``export_units.txt.strings.bin``, not the ``.txt``, and a
        released mod can ship only the compiled one. Falling back to it means a
        mod like that shows real unit names here instead of bare dictionary keys.

        Guarded the way :attr:`building_loc` twenty lines down has always been
        guarded, and it is worth more here: this one is warmed inside the
        registry lock on every ``/api/units``, so anything it raises is a 500 on
        the first thing the transfer composer asks for, and the screen says the
        destination mod could not be read. :func:`localization.read_file` now
        takes the encoding a file actually has, so there is little left to
        raise - but names are a nicety and the unit list is not, and this is not
        the place to find that out.
        """
        # Rome has no compiled form: a mod of its that ships no names plays the game's
        path = self.game_or(self.export_units_path) if self.game == "rome" else self.export_units_path
        if path.exists():
            try:
                read = localization.parse_file(path)
                if self.game == "rome":             # a tab stands between its key and its name
                    for e in read.entries.values():
                        e.name = (e.name or "").strip("\t")
                return read
            except (OSError, UnicodeError):
                pass
        return self._packed_loc(self.export_units_path)

    def _packed_loc(self, txt_path: Path, descr_suffix: str = "_descr") -> localization.Localization:
        """:meth:`loc_from_bin`, the archive read out of the mod's own packs
        when it is not on disk."""
        from . import stringsbin
        b = self.packed_or(stringsbin.bin_path_for(txt_path))
        return self.loc_from_bin(stringsbin.txt_path_for(b), descr_suffix)

    @staticmethod
    def loc_from_bin(txt_path: Path, descr_suffix: str = "_descr"
                     ) -> localization.Localization:
        """A :class:`Localization` built from a ``.txt``'s compiled ``.strings.bin``.

        Empty when there is no readable archive - the callers all treat a missing
        localisation as "show the code name", which is the right answer anyway.
        """
        from . import stringsbin
        pairs = stringsbin.load_pairs(stringsbin.bin_path_for(txt_path))
        if not pairs:
            return localization.Localization()
        short = descr_suffix + "_short"
        entries: Dict[str, localization.LocEntry] = {}
        for key, value in pairs.items():
            if key.endswith(short):
                entries.setdefault(key[: -len(short)],
                                   localization.LocEntry()).descr_short = value
            elif key.endswith(descr_suffix):
                entries.setdefault(key[: -len(descr_suffix)],
                                   localization.LocEntry()).descr = value
            else:
                entries.setdefault(key, localization.LocEntry()).name = value
        return localization.Localization(entries=entries)

    @cached_property
    def text_models(self) -> bool:
        """92a: does this mod read ``descr_model_battle.txt`` (M2EX, set by
        ``model_battle_source text`` in its own ``descr_caps_ex.txt``) rather
        than the ``.modeldb``? See :mod:`unittransfer.modeltext`."""
        from . import modeltext
        return modeltext.reads_text(self) and (
            self.game == "rome" or modeltext.text_path(self).is_file())

    @cached_property
    def modeldb(self) -> modeldb.ModelDb:
        if self.text_models:
            from . import modeltext
            return modeltext.read_db(self)
        def read():
            return self._read_required(
                self.modeldb_path, modeldb.parse_file,
                "It holds the battle models every unit names, so a unit cannot be "
                "opened without it. " + self._PACKED)
        try:
            db = read()
        except ModDataError as err:
            if not modeldb.mend_count(self, err.__cause__):
                raise
            db = read()
        from . import animkit
        animkit.mend_kits(self)
        return db

    @cached_property
    def model_view(self) -> modeldb.ModelDb:
        """:attr:`modeldb` to look at: when an entry does not read, every other
        one, with ``skipped`` naming what was left out. Nothing may be saved
        from it, so whatever writes asks for :attr:`modeldb`."""
        try:
            return self.modeldb
        except ModDataError as err:
            if self.text_models or not isinstance(err.__cause__, ValueError):
                raise
            try:
                view = modeldb.parse_view(self.modeldb_path.read_text(encoding=modeldb.ENCODING))
            except (OSError, ValueError):
                raise err from None
            if not view.entries:
                raise
            return view

    @cached_property
    def strat_models(self):
        """Parsed data/descr_model_strat.txt (blocks kept verbatim).

        Imported inside the property rather than at the top of the file:
        :mod:`unittransfer.stratmap` needs :class:`Mod` and this needs it back,
        and one of the two circles has to be broken somewhere. A cached_property
        rather than the module's own dict so :meth:`drop_caches` forgets it with
        everything else after a write - which is the whole reason it is here and
        not in stratmap.py.
        """
        from . import stratmap as stratmap_mod
        return stratmap_mod.parse_file(self.game_or(self.descr_model_strat_path))

    @cached_property
    def mount_file(self) -> "mounts_mod.MountFile":
        """Parsed data/descr_mount.txt (blocks kept verbatim for transfers)."""
        return mounts_mod.parse_file(self.game_or(self.descr_mount_path))

    @cached_property
    def mounts(self) -> Dict[str, str]:
        """Map mount name -> battle-model name, from data/descr_mount.txt."""
        return {m.type: m.model.lower() for m in self.mount_file.mounts if m.model}

    def mount_model(self, mount_name: str) -> Optional[str]:
        m = self.mount_file.get(mount_name)
        return m.model.lower() if m and m.model else None

    def mount_models(self, mount_name: str) -> List[str]:
        """Every modeldb entry a mount uses: one, or an M2EX pool's and its
        driver's, lower case, the one that moves it first."""
        m = self.mount_file.get(mount_name)
        return [e.lower() for e in m.entries()] if m else []

    @cached_property
    def mount_uses(self) -> List[Tuple[str, str]]:
        """``(mount, entry)`` for every entry every mount uses."""
        return [(m.type, e.lower()) for m in self.mount_file.mounts for e in m.entries()]

    def mount_def(self, mount_name: str):
        """The full mount definition block, or None."""
        return self.mount_file.get(mount_name)

    @cached_property
    def projectile_file(self) -> "projectiles_mod.ProjectileFile":
        """Parsed data/descr_projectile.txt (blocks kept verbatim for transfers)."""
        return projectiles_mod.parse_file(self.game_or(self.descr_projectile_path))

    def projectile_def(self, name: str):
        """The full projectile definition block, or None."""
        return self.projectile_file.get(name)

    @cached_property
    def engine_file(self) -> "engines_mod.EngineFile":
        """Parsed data/descr_engines.txt (blocks kept verbatim for transfers)."""
        return engines_mod.parse_file(self.game_or(self.descr_engines_path))

    @cached_property
    def mounted_engine_file(self) -> "engines_mod.EngineFile":
        """Parsed data/descr_mounted_engines.txt (same block format)."""
        return engines_mod.parse_file(self.game_or(self.descr_mounted_engines_path))

    @cached_property
    def engine_skeleton_file(self) -> "engines_mod.EngineSkeletonFile":
        """Parsed data/descr_engine_skeleton.txt."""
        return engines_mod.parse_skeleton_file(self.game_or(self.descr_engine_skeleton_path))

    def engine_defs(self, name: str):
        """Every descr_engines block for an engine type ([] when absent).

        One type can span several blocks (one per culture / variant), so a
        transfer must carry all of them.
        """
        return self.engine_file.get_all(name)

    def mounted_engine_defs(self, name: str):
        return self.mounted_engine_file.get_all(name)

    def engine_skeleton_def(self, name: str):
        """The descr_engine_skeleton block for a skeleton name, or None."""
        return self.engine_skeleton_file.get(name)

    @cached_property
    def sounds(self) -> "sounds_mod.SoundBank":
        """Parsed voice bank (lines kept verbatim so edits are splices)."""
        return sounds_mod.parse_file(self.eds_path)

    @cached_property
    def edb(self) -> "buildings_mod.EdbFile":
        """Parsed export_descr_buildings.txt (lines verbatim, edits are splices)."""
        read = self.game_or if self.rome_root is not None else self.packed_or
        return buildings_mod.parse_file(read(self.edb_path))

    @cached_property
    def recruiting_factions(self) -> Dict[str, set]:
        """Unit type -> explicit EDB recruiting factions, scanned once per mod.

        Cleared by drop_caches after writes, like the parsed EDB itself.
        Other requirements are not evaluated here.
        """
        out: Dict[str, set] = {}
        for building in self.edb.buildings:
            for level in building.blocks:
                for pool in level.recruits:
                    names = buildings_mod.clause_factions(pool.requires)
                    out.setdefault(pool.unit.lower(), set()).update(
                        buildings_mod._expand_factions(self, names))
        return out

    @cached_property
    def faction_unit_cards(self) -> bool:
        """EOP prefers faction mercenary pictures unless explicitly disabled.

        Inspect the entry script as text only. Reuse EOP folder detection;
        no script execution or recursive Lua scan is needed.
        """
        import re
        script_dirs = {self.root / 'eopData' / 'eopScripts'}
        script_dirs.update(p / 'eopScripts' for p in self.eop_dirs)
        present = [p for p in script_dirs if p.is_dir()]
        if not present:
            return False
        for folder in present:
            try:
                text = (folder / 'luaPluginScript.lua').read_text(
                    encoding='utf-8-sig', errors='replace')
            except OSError:
                continue
            live = luascan.strip_comments(text)
            # Ignore quoted examples as well as comments.
            live = re.sub(r"\[(=*)\[.*?\]\1\]|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'",
                          ' ', live, flags=re.S)
            if re.search(r'\bhandleUnitCards\s*\(\s*false\s*\)', live):
                return False
        return True

    @cached_property
    def building_loc(self) -> localization.Localization:
        """Building names/descriptions - same format as export_units.txt, but
        keyed with ``_desc`` / ``_desc_short`` instead of ``_descr``."""
        p = self.building_loc_path
        if self.rome_root is not None:
            p = self.game_or(p)
        if p.exists():
            try:
                return localization.parse_file(p, descr_suffix="_desc")
            except (OSError, UnicodeError):
                pass
        return self._packed_loc(p, descr_suffix="_desc")

    @cached_property
    def edb_vocab(self) -> Dict[str, object]:
        """What a building's ``requires`` clause may name (see :mod:`edbvocab`).

        Cached on the mod: building it walks the campaign scripts for event
        counters, which is seconds on a big mod, and the buildings browser asks
        for it on every load.
        """
        from . import edbvocab
        return edbvocab.build(self)

    @cached_property
    def cultures(self) -> List[str]:
        """Culture folders that hold building icons (``data/ui/<culture>/buildings``)."""
        return buildings_mod.cultures_of(self)

    @cached_property
    def faction_cultures(self) -> Dict[str, str]:
        """faction slot -> culture, from data/descr_sm_factions.txt."""
        return buildings_mod.faction_cultures(self)

    def find_building_icon(self, culture: str, level: str, kind: str = "small",
                           vanilla_root=None, any_culture: bool = False):
        """(path, source) for one building icon - see :func:`buildings.find_icon`."""
        return buildings_mod.find_icon(self, culture, level, kind, vanilla_root,
                                       any_culture)

    @cached_property
    def effect_sets(self) -> set:
        """Effect-set names this mod defines (for the projectile effect check)."""
        return projectiles_mod.effect_sets(self.data)

    @cached_property
    def effect_index(self):
        """The effect-set and effect BLOCKS this mod declares, not just the names.

        :attr:`effect_sets` answers "does this mod define that set?", which is all
        the placeholder rule needs. Importing a set instead of blanking it needs
        the text, the effects it lists and the files those name - see
        :mod:`unittransfer.effects`. Cached because reading it is every file
        ``descr_effects.txt`` lists, 12 of them on DaC.
        """
        from . import effects as effects_mod
        return effects_mod.index(self.data)

    @cached_property
    def edu_vocab(self) -> Dict[str, object]:
        """Drop-down values for the guided EDU editor (see :mod:`vocab`).

        Cached because building it walks every unit in the EDU: the guided editor
        asks for it each time a unit is opened.
        """
        from . import vocab as vocab_mod
        return vocab_mod.build(self)

    @cached_property
    def faction_names(self) -> Dict[str, str]:
        """Map faction slot (code) -> localized display name, from text/expanded.txt.

        e.g. {'poland': 'Dol Guldur', 'england': 'Mordor'}. Empty if the file is absent.
        """
        import re
        out: Dict[str, str] = {}
        p = self.expanded_path
        if not p.exists():
            # same read-through as `loc`: a released mod may ship only the
            # compiled expanded.txt.strings.bin, and faction names are worth having
            from . import stringsbin
            return {k.lower(): v for k, v in
                    stringsbin.load_pairs(self.packed_or(stringsbin.bin_path_for(p))).items()}
        try:
            txt = p.read_text(encoding="utf-16")
        except (OSError, UnicodeError):
            try:
                txt = p.read_text(encoding="latin-1")
            except OSError:
                return out
        for line in txt.splitlines():
            m = re.match(r"^\s*\{([^}]+)\}(.*)$", line.strip())
            if m:
                out[m.group(1).strip().lower()] = m.group(2).strip()
        return out

    def faction_label(self, slot: str) -> str:
        name = self.faction_names.get(slot.lower())
        return f"{name} ({slot})" if name else slot

    # ---- faction discovery ---------------------------------------------
    @cached_property
    def icon_factions(self) -> List[str]:
        """Faction folders present under data/ui/units."""
        if not self.ui_units_dir.is_dir():
            return []
        return sorted(p.name for p in self.ui_units_dir.iterdir() if p.is_dir())

    @cached_property
    def ownership_factions(self) -> List[str]:
        """Distinct ownership factions referenced by units (excludes 'slave')."""
        seen: Dict[str, int] = {}
        for u in self.edu.units:
            for f in u.ownership:
                if f == "slave":
                    continue
                seen[f] = seen.get(f, 0) + 1
        return sorted(seen, key=lambda f: (-seen[f], f))

    # ---- icon resolution -----------------------------------------------
    def find_unit_card(self, unit: "edu.Unit", faction: str = "") -> Optional[Path]:
        """Locate the in-game unit card: data/ui/units/<faction>/#<dict>.tga.

        With ``faction``, that faction's own card where it has one (100c: a
        faction can wear its own card for a unit the others share), else the
        card the unit falls back to."""
        if faction and faction in self.own_card_factions(unit):
            return self._find_icon(self.ui_units_dir, [faction],
                                   f"#{unit.dictionary}", (".tga", ".dds"))
        return self._find_icon(self.ui_units_dir, unit.card_dirs(),
                               f"#{unit.dictionary}", (".tga", ".dds"))

    def own_card_factions(self, unit: "edu.Unit") -> List[str]:
        """The owning factions with a card of their own for ``unit`` in their
        own folder (100c). A unit whose ``card_pic_dir`` pins every faction to
        one folder has none: the game never looks in theirs."""
        if unit.card_pic_dir:
            return []
        stem = f"#{unit.dictionary}"
        packs = self._icon_packs()
        return [f for f in unit.ownership
                if self._icon_in(self.ui_units_dir, f, stem, (".tga", ".dds"), packs, path=False)]

    def find_unit_info(self, unit: "edu.Unit", faction: str = "") -> Optional[Path]:
        """Locate the info card: data/ui/unit_info/<faction>/<dict>_info.tga.

        With ``faction``, that faction's own info card where it has one (as
        :meth:`find_unit_card`), else the one the unit falls back to.

        Uses ``info_pic_dir`` (falling back to ownership / mercenary status), NOT
        ``card_pic_dir`` - a unit can pin its card to ``mercs`` while its info
        card stays looked up under its ownership faction, and conflating the two
        made the info card silently unfindable for exactly that (common) case.
        """
        stem = f"{unit.dictionary}_info"
        if faction and not unit.info_pic_dir and faction in unit.ownership:
            hit = self._find_icon(self.ui_unit_info_dir, [faction], stem, (".tga", ".dds"))
            if hit is not None:
                return hit
        return self._find_icon(self.ui_unit_info_dir, unit.info_dirs(), stem, (".tga", ".dds"))

    def _dir_index(self, fdir: Path) -> Dict[str, Path]:
        """``lower-case filename -> path`` for one icon folder, listed once.

        The lookup below has to be case-insensitive (a card named ``#Foo.tga``
        for a dictionary of ``foo`` is common, and Linux would miss it), and it
        used to get that by globbing the whole faction folder per extension per
        candidate faction. Building the list of a mod's unit cards then cost
        **224,712 globs** and 4.8 of the 4.9 seconds it took to answer
        ``/api/units`` for Divide and Conquer - the visible half of "switching
        mods doesn't switch the units".

        One listing per folder replaces all of it. The folder's mtime is the
        key, so a card that appears while the tool is running is still picked up:
        adding or removing a file changes the folder's mtime, and the next
        lookup re-lists it.

        ...except that "changes the folder's mtime" is only true to the
        filesystem's own resolution, which is the one thing that stamp cannot
        tell you about itself. Two changes inside one tick of it land on the SAME
        mtime, and then the cache is served for a folder that no longer looks
        like that. Measured on NTFS here: replacing a file in place (unlink, then
        create under a different name) left the folder's mtime untouched in
        **70 of 2000 rounds - 3.5%**, and every one of those is a unit card the
        tool then reports as missing.

        So an entry listed while its folder's mtime was still inside that window
        is marked *racy* and re-listed next time, which is the rule git uses for
        exactly this problem ("racily clean" index entries). It costs one extra
        listing per lookup, but only for a folder something wrote to within the
        last :data:`_MTIME_GRAIN_NS`; a folder that has been sitting still - which
        is every folder, during the bulk lookup this index exists to make fast -
        is answered from the cache as before.
        """
        try:
            stamp = fdir.stat().st_mtime_ns
        except OSError:
            return {}
        hit = self._icon_dirs.get(fdir)
        if hit is not None and hit[0] == stamp and not hit[2]:
            return hit[1]
        index: Dict[str, Path] = {}
        try:
            with os.scandir(fdir) as it:
                for entry in it:
                    if entry.is_file():
                        index.setdefault(entry.name.lower(), Path(entry.path))
        except OSError:
            return {}
        # Only the band between "the folder changed" and one grain later is
        # untrustworthy. A stamp in the FUTURE (a clock that went backwards, or
        # files restored from a backup that kept their old times) is deliberately
        # not racy: it would never leave the band, and re-listing that folder on
        # every lookup for the life of the process is a worse bug than the one
        # this is fixing.
        age = time.time_ns() - stamp
        racy = 0 <= age < _MTIME_GRAIN_NS
        self._icon_dirs[fdir] = (stamp, index, racy)
        return index

    def _find_icon(self, base: Path, factions: List[str], stem: str,
                   exts: tuple) -> Optional[Path]:
        packs = self._icon_packs()
        if not packs and not base.is_dir():
            return None
        for fac in factions:
            hit = self._icon_in(base, fac, stem, exts, packs)
            if hit is not None:
                return hit
        return None

    def _icon_in(self, base: Path, fac: str, stem: str, exts: tuple,
                 packs: list, path: bool = True):
        """One faction folder's icon: on disk, else out of ``packs`` (read
        out into the cache when ``path``, else just ``True``)."""
        stem_lower = stem.lower()
        index = self._dir_index(base / fac) if base.is_dir() else {}
        for ext in exts:
            hit = index.get(stem_lower + ext)
            if hit is not None:
                return hit
        if self.game == "rome" and self.root != self.rome_root:
            theirs = self._dir_index(self.rome_root / "data" / base.relative_to(self.data) / fac)
            for ext in exts:
                if stem_lower + ext in theirs:
                    return theirs[stem_lower + ext]
        if not packs:
            return None
        rel = f"{base.relative_to(self.data).as_posix()}/{fac}/{stem_lower}".lower()
        for pack, prefix in packs:
            for ext in exts:
                if prefix + rel + ext in pack.entries:
                    if not path:
                        return True
                    from . import gamepack
                    return gamepack.extract(rel + ext, pack.path.parent.parent, prefix)
        return None
