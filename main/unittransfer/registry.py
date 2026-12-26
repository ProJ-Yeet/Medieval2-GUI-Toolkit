"""The mods the server knows, each read once and kept until its files change."""
from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

from . import campaint, campmap, campstrat, config, mapquery, modeltext, modfork, rome, unitlib
from .icons import IconCache
from .logutil import log
from .mod import Mod
from .webstate import _safe_stem, _stat_sig

#: How long a resolved mod is trusted before its files are stat'ed again. Short
#: enough that editing a mod's file in another program still shows up on the next
#: click; long enough that a page full of unit cards resolves the mod once
#: instead of once per card.
REVALIDATE_SECONDS = 1.0


class Registry:
    def __init__(self, cache_dir: Path):
        self.icons = IconCache(cache_dir)
        self._mods: Dict[str, Mod] = {}
        self._sigs: Dict[str, tuple] = {}      # name -> on-disk signature when cached
        # name -> extracted root, for unit packs mounted this session
        self._packs: Dict[str, Path] = {}
        self._libraries: Dict[str, Path] = {}
        # ThreadingHTTPServer serves the ~dozens of icon requests of one page
        # concurrently; Mod's cached_property parsers and this dict are not
        # thread-safe, so serialise mod resolution + first-parse behind a lock.
        self._lock = threading.RLock()
        # name -> when this mod was last checked against the disk. Every request
        # used to re-scan the mods folder and stat thirteen files before it could
        # be answered, all of it inside the lock above: a screen of unit cards is
        # hundreds of requests, so they queued behind each other for no reason.
        # An on-disk edit still shows up without a restart, just up to a second
        # later - and our own writes call invalidate(), so they are immediate.
        self._checked: Dict[str, float] = {}
        # name -> (signature, CampaignMap). Its own cache rather than a field on
        # Mod: the map is half a second to read and most modes never touch it.
        self._maps: Dict[str, tuple] = {}
        #: (mod, campaign) -> (the map it was built from, the campaign
        #: files' signature, the fact table). See :meth:`map_facts`.
        self._facts: Dict[tuple, tuple] = {}

    @staticmethod
    def _signature(mod: Mod) -> tuple:
        """(size, mtime) of a mod's key data files, so an edit on disk is noticed.

        Lets a running server pick up a changed source bmdb / EDU / projectile file
        without a restart - every request rebuilds the Mod when the files move.
        """
        sig = []
        for p in (mod.edu_path, mod.export_units_path, mod.modeldb_path, modeltext.text_path(mod),
                  mod.descr_mount_path, mod.descr_projectile_path,
                  mod.descr_engines_path, mod.descr_mounted_engines_path,
                  mod.descr_engine_skeleton_path, mod.expanded_path,
                  mod.eds_path, mod.edb_path, mod.building_loc_path):
            try:
                st = p.stat()
                sig.append((p.name, st.st_size, int(st.st_mtime_ns)))
            except OSError:
                sig.append((p.name, -1, -1))
        return tuple(sig)

    # ---- mod discovery from the MED2 root ----
    def mods_root(self) -> Optional[Path]:
        root = config.get_med2_root()
        if not root:
            return None
        p = Path(root)
        # accept either the install root (has a 'mods' subfolder) or a mods folder itself
        if (p / "mods").is_dir():
            return p / "mods"
        return p

    def discover(self) -> Dict[str, Path]:
        mr = self.mods_root()
        out: Dict[str, Path] = {}
        if mr and mr.is_dir():
            for child in sorted(mr.iterdir()):
                if child.is_dir() and (child / "data").is_dir():
                    out[child.name] = child
        # A mounted unit pack is a mod like any other from here on - that is the
        # whole point of the format (see :mod:`unittransfer.pack`). Registering it
        # here means the composer, the base picker, the conflict handling, the
        # preview and the undo log all work on it with no import-specific code.
        for name, root in self._packs.items():
            if (root / "data").is_dir():
                out[name] = root
        # 136: the unit library's copies, sources that take no write
        self._libraries = unitlib.copies()
        guard = [os.path.abspath(p / "data").replace("\\", "/").lower() + "/" for p in self._libraries.values()]
        if guard != modfork.LIBRARY:
            modfork.READ_ONLY[:] = [x for x in modfork.READ_ONLY if x not in modfork.LIBRARY] + guard
            modfork.LIBRARY[:] = guard
        for name, root in self._libraries.items():
            out.setdefault(name, root)
        # The base game itself, read only: a source for transfers and a roster
        # and buildings to look at, its files read out of its packs as the
        # Kingdoms campaigns' are. Its data/ refuses every write (the write
        # guard); changing it is done in a mod made from it, unless Settings'
        # "Let me edit the base game" is ticked (base_locked).
        game = self.base_root()
        if game is not None and game.name not in out:
            out[game.name] = game
        # Rome: Total War and its mods; the game's own folders are read only
        install = config.get_rome_root()
        found = rome.folders(install) if install else {}
        for name, root in found.items():
            out.setdefault(name, root)
        guard = [os.path.abspath(p / "data").replace("\\", "/").lower() + "/" for p in found.values() if rome.is_own(p)]
        if guard != modfork.ROME:
            modfork.READ_ONLY[:] = [x for x in modfork.READ_ONLY if x not in modfork.ROME] + guard
            modfork.ROME[:] = guard
        modfork.ROME_HOME[:] = [os.path.abspath(install).replace("\\", "/").lower() + "/"] if found else []
        return out

    def is_rome(self, name: str) -> bool:
        root = self.discover().get(name)
        return root is not None and rome.game_root(root) is not None

    def base_root(self) -> Optional[Path]:
        mr = self.mods_root()
        game = mr.parent if mr is not None and mr.name.lower() == "mods" else None
        if game is None or not ((game / "packs").is_dir() or (game / "data").is_dir()):
            return None
        ro = os.path.abspath(game / "data").replace("\\", "/").lower() + "/"
        if self.base_locked():
            if ro not in modfork.READ_ONLY:
                modfork.READ_ONLY.append(ro)
        elif ro in modfork.READ_ONLY:
            modfork.READ_ONLY.remove(ro)
        return game

    @staticmethod
    def base_locked() -> bool:
        """False once Settings' "Let me edit the base game" is ticked: its
        data/ then takes writes (loose files the game reads over its packs)
        and it is offered as a destination like any mod."""
        return not config.load_settings().get("edit_base_game")

    def is_base(self, name: str) -> bool:
        game = self.base_root()
        return game is not None and name == game.name

    # ---- unit packs mounted as read-only source mods ----
    def mount_pack(self, zip_path) -> dict:
        """Unpack a zip and register it as a source mod for this session."""
        from . import pack as pack_mod
        manifest = pack_mod.read_manifest(Path(zip_path))
        # named after the mod it CAME from, not the zip: the transfer engine puts
        # relocated assets in a folder named after the source, and
        # "unit_models/p-20260811-155044/" tells nobody anything
        # …and the source's name comes FIRST, because transfer._tag builds rename
        # suffixes from a mod's leading letters: "pack_Divide…" would tag every
        # renamed entry "_pack", which says nothing about where it came from.
        stem = _safe_stem(manifest.get("source_mod") or Path(zip_path).stem)
        with self._lock:
            name = f"{stem}_pack"
            n = 2
            while name in self._packs:
                name = f"{stem}_pack{n}"
                n += 1
            root = config.CONFIG_DIR / "packs" / name
            shutil.rmtree(root, ignore_errors=True)
            pack_mod.unpack(Path(zip_path), root)
            self._packs[name] = root
        log.info("PACK   mounted %s as %s", zip_path, name)
        return {"name": name, "root": str(root), "manifest": manifest}

    def unmount_pack(self, name: str) -> bool:
        with self._lock:
            root = self._packs.pop(name, None)
            self._mods.pop(name, None)
            self._sigs.pop(name, None)
        if root is None:
            return False
        shutil.rmtree(root, ignore_errors=True)
        log.info("PACK   unmounted %s", name)
        return True

    def is_library(self, name: str) -> bool:
        return name in self._libraries

    def is_pack(self, name: str) -> bool:
        return name in self._packs

    def names(self) -> List[str]:
        return list(self.discover())

    def get(self, name: str) -> Mod:
        """The mod, with its light databases already parsed."""
        return self._locate(name, warm=True)

    def describe(self, name: str) -> Mod:
        """The mod object, having read nothing.

        Home's readiness report and the M2TWEOP folder list ask only about files
        on disk. Warming the parsed databases for them meant a mod whose roster
        is missing could not even be asked WHY: the report that exists to say
        "this file is not there" was itself the request that died on it, and the
        card that should have explained the mod went blank instead.

        Deliberately does not stamp ``_checked``: the next real
        :meth:`get` must still take the slow path and warm the databases inside
        the lock, or it reopens the parse race that stamp exists to close.
        """
        return self._locate(name, warm=False)

    def _locate(self, name: str, warm: bool) -> Mod:
        with self._lock:
            fresh = self._checked.get(name)
            cached = self._mods.get(name)
            if (cached is not None and fresh is not None
                    and time.monotonic() - fresh < REVALIDATE_SECONDS):
                return cached
            paths = self.discover()
            if name not in paths:
                raise KeyError(name)
            # cache by resolved path; drop cache if the path changed OR any of the
            # mod's data files changed on disk (so edits to the source bmdb/EDU show
            # up without restarting the tool).
            key = str(paths[name])
            cached = self._mods.get(name)
            if cached is not None and str(cached.root) == key:
                if self._signature(cached) != self._sigs.get(name):
                    cached = None                # a data file changed -> reparse
            elif cached is not None:
                cached = None                    # mod path changed
            cold = cached is None
            if cold:
                cached = Mod(paths[name])
                self._mods[name] = cached
                self._sigs[name] = self._signature(cached)
            if not warm:
                # describe(): the object, not its contents - see its docstring
                return cached
            if cold:
                # The log has to say what the tool was doing while the screen was
                # still empty, and this is it: the first request for a mod reads
                # its files, everything after that is served from memory.
                log.info("PARSE  %s: reading its files (%s)", name, paths[name])
                started = time.perf_counter()
            # Warm the light parsed DBs *inside the lock* so concurrent icon /
            # units requests never trigger a cached_property parse race (which
            # would surface as sporadic 500s -> broken card images). The heavy
            # modeldb is left lazy; it's only needed by the serialised plan/apply.
            _ = cached.edu, cached.loc, cached.faction_names, cached.mounts
            if cold:
                # `faction_names` is the mod's whole name lookup, not its factions
                # (which /api/units counts) - say which, or the number reads as a
                # mod with 1941 factions in it.
                log.info("PARSE  %s: %d units, %d mounts, %d localised names in %.2fs",
                         name, len(cached.edu.units), len(cached.mounts),
                         len(cached.faction_names), time.perf_counter() - started)
            self._checked[name] = time.monotonic()
            return cached

    def invalidate(self, name: str):
        with self._lock:
            self._mods.pop(name, None)
            self._sigs.pop(name, None)
            self._checked.pop(name, None)
            self._maps.pop(name, None)
            for k in [k for k in self._facts if k[0] == name]:
                self._facts.pop(k, None)

    # ---- the campaign map, kept because building its index is not free ----

    @staticmethod
    def _map_signature(mod: Mod) -> tuple:
        """(size, mtime) of every file the map is read out of.

        The same trick as :meth:`_signature`, over a different set: the terrain
        header, the regions file and the ten layers. 16e paints through this
        server and calls :meth:`invalidate`, but a layer edited in Photoshop
        while the tool is open is a real workflow too, and this is what makes
        the next request notice.
        """
        base = mod.data / campmap.BASE_REL
        sig = []
        for rel in ("descr_terrain.txt", "descr_regions.txt"):
            sig.append(_stat_sig(base / rel))
        for ly in campmap.LAYERS:
            sig.append(_stat_sig(base / ly["file"]))
        return tuple(sig)

    @staticmethod
    def _campaign_signature(mod: Mod, campaign: str) -> tuple:
        """(size, mtime) of the campaign files the fact table is joined from.

        The map's own signature is not enough: a query reads descr_strat.txt,
        the mercenary pools and the win conditions, and none of those is a
        layer. Editing descr_strat.txt in a text editor while the panel is open
        is an ordinary workflow, and this is what makes the next query notice.
        """
        base = mod.data / campstrat.CAMPAIGN_DIR_REL / campaign
        return tuple(_stat_sig(base / rel) for rel in
                     (campstrat.STRAT_NAME, mapquery.MERCS_NAME,
                      mapquery.WIN_NAME)) + (
            _stat_sig(mod.data / mapquery.MUSIC_REL),)

    def map_facts(self, name: str, campaign: str = "") -> "mapquery.Facts":
        """This mod's campaign-map fact table, built once and kept.

        Held beside the map rather than inside it, and dropped when either the
        map object it was built from is replaced or a campaign file it was
        joined from changes on disk. The join is the expensive half of a query
        - one pass over descr_strat.txt and every settlement's buildings - and
        the filters after it are dictionary lookups, so a panel that changes a
        dropdown pays nothing.
        """
        campaign = campaign or campstrat.DEFAULT_CAMPAIGN
        mod = self.describe(name)
        cm = self.map_for(name, campaign)
        sig = self._campaign_signature(mod, campaign)
        with self._lock:
            held = self._facts.get((name, campaign))
            if held is not None and held[0] is cm and held[1] == sig:
                return held[2]
        facts = mapquery.Facts(mod, cm, campaign)
        with self._lock:
            self._facts[(name, campaign)] = (cm, sig, facts)
        log.info("QUERY  %s/%s: %d regions in %d ms", name, campaign,
                 len(facts.regions), facts.ms)
        return facts

    def map_for(self, name: str, campaign: str = "") -> "campmap.CampaignMap":
        """The map ``campaign`` is drawn and judged on.

        :meth:`campaign_map` - the base map, the object the paint tool paints -
        unless the campaign ships its own copy of a file a judgement reads, when
        it is :func:`campmap.campaign_map`'s object reading that folder first.
        Third Age Reforged's Fellowship campaign ships all thirteen; nothing else
        installed ships one that decides anything, so everywhere else this is
        :meth:`campaign_map` itself and an unsaved stroke is seen as it was.
        """
        base = self.campaign_map(name)
        with self._lock:
            return campmap.campaign_map(self.describe(name),
                                        campaign or campstrat.DEFAULT_CAMPAIGN, base)

    def campaign_map(self, name: str) -> "campmap.CampaignMap":
        """This mod's campaign map, read once and kept.

        Reading it is about half a second on DaC - the ten layers, the exact
        label image and the per-region pass - and every layer request, every
        probe and every stroke would otherwise pay it again. Held per mod,
        dropped when any file it was read from changes on disk.

        Raises :class:`campmap.MapError` when the mod has no map of its own,
        which is normal: most mods ship units and let the game's own map stand.

        :meth:`describe` rather than :meth:`get`, deliberately. A map needs
        ``data/world/maps/base`` and nothing else, and warming the unit
        databases first would mean a mod that ships only a map - or one whose
        roster is missing - could not have its map read at all, which is the
        same mistake Home's readiness report was fixed for.
        """
        mod = self.describe(name)
        with self._lock:
            held = self._maps.get(name)
            sig = self._map_signature(mod)
            if held is not None and held[0] == sig:
                return held[1]
            started = time.perf_counter()
            cm = campmap.CampaignMap(mod)
            # The expensive half, warmed inside the lock so two requests never
            # build it twice. Warmed in a try: a map whose layers disagree
            # cannot have an index, and refusing the whole map for it would
            # take away the one screen that says WHICH file is the wrong shape.
            # campmap.view degrades to the layer list; that is the answer here.
            try:
                regions = len(cm.index.regions)
            except campmap.MapError as exc:
                regions = -1
                log.info("MAP    %s: %s", name, exc)
            self._maps[name] = (sig, cm)
            # 89d: a save that re-read the map (a settlement, a character) is
            # not a reason to lose the strokes not yet saved. Carried here,
            # where the map is read, so the page's own reload after that save
            # already shows them - see campaint.PaintSession.rebase
            held = campaint.peek(name)
            # a session painting a campaign's own map is not this object's
            if (held is not None and held.cm.home is None and held.cm is not cm
                    and not held.rebase(mod, cm)):
                log.warning("MAP    %s: a painted layer changed on disk; the "
                            "unsaved strokes cannot follow the re-read", name)
        log.info("MAP    %s: %dx%d, %s, read in %.2fs", name,
                 cm.terrain.width, cm.terrain.height,
                 f"{regions} regions" if regions >= 0 else "no index (see above)",
                 time.perf_counter() - started)
        return cm


def _engine_groups(m: Mod, u) -> list:
    """Model-group names of the unit's siege engine, for the composer's summary.

    ['normal', 'dying', 'dead'] for a typical engine, [] when the unit has none or
    the engine isn't defined in this mod (a mounted engine has no model groups).
    """
    for name, defs in ((u.engine, m.engine_defs), (u.mounted_engine, m.mounted_engine_defs)):
        if not name:
            continue
        groups = [g.name for b in defs(name) for g in b.groups]
        return list(dict.fromkeys(groups))
    return []


def _mounted_engine_class(m: Mod, u) -> str:
    """The ``descr_engine_skeleton.txt`` entry a mounted engine's ``class`` names.

    A mounted engine has no model groups (the model is the mount's), so ``class``
    is the only thing pointing at an animation set - usually ``serpentine``,
    ``rocket_launcher`` or ``ballista``. '' when the unit has no mounted engine or
    this mod doesn't define it.
    """
    if not u.mounted_engine:
        return ""
    for b in m.mounted_engine_defs(u.mounted_engine):
        if b.engine_class:
            return b.engine_class
    return ""
