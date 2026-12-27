"""Boiling oil over the gates, for a mod that has none (Discord, 2026-12-27).

The Kingdoms campaigns pour oil on whoever stands at a gate; the base game does
not, and neither does a mod made from it. Everything the models need is there
already: each stone castle and city of the base game, northern, southern and
Middle Eastern, has its spouts built into the gatehouses. What is missing is
settings, and :func:`plan` adds the ones a mod lacks:

* ``descr_walls.txt``: an ``oil_level`` in the ``gatehouse`` of every wall level
  from :data:`STONE` up. The base game's file has no ``gatehouse`` at all, and
  without one the gatehouse does nothing, so it is written too, with the name of
  its gate and the arrows of its wall's tower: the game wants a firing level before
  the oil. Defenders hold it from :data:`REACH` metres away.
* ``descr_projectile.txt``: the projectile ``oil``, let fall and not shot.
* ``descr_area_effects.xml``: what it does where it lands.
* the look: two effect sets in a file of their own (:data:`EFFECTS`), named in
  ``descr_effects.txt``. The drops are drawn here (:func:`drops`), the steam is
  the base game's smoke, so nothing of Kingdoms is needed or copied.
* with ``auto``: ``gate_defences`` for the buildings that give those walls. The
  battle does not ask for it; the settlement's scroll and a battle fought
  automatically do.

What a mod has under one of these names stays as it is: Divide and Conquer has
all of it but the ``oil_level`` lines, which it switched off.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import areaeffects, config, effects, gamepack, projectiles, rome, transfer, walls
from . import i18n as _i18n
from . import keyblock as kb
from .logutil import file_op, log
from .settlestretch import _Writer

#: the first wall level built of stone; wooden gates have no spouts
STONE = 2
#: metres from its middle at which defenders hold a gatehouse. Kingdoms has 10, and
#: behind the deep gate of a large town a regiment cannot come that near: it held
#: both towers beside the gate, and no oil came (seen in the original game)
REACH = 20
EFFECTS = "descr_gate_oil.txt"
EDB = "export_descr_buildings.txt"
CAMPAIGN = "descr_campaign_db.xml"
POUR, SPLASH = "boiling_oil_set", "boiling_oil_ground_impact_set"
HIT, HITS = "ae_boiling_oil", "aeset_boiling_oil"
TEXTURE = "battlefield/fire/gate_oil_{}.texture"

OIL_LEVEL = """\
oil_level
{
	stat		1, 0, oil, 50, 10, missile, missile_mechanical, piercing, arrow_tower, 40, 1
	stat_attr	no
	shot_sfx	TOWER_ARROW_FIRING
	shot_gfx	boiling_oil_set
	fire_angle	90
	slot_yaw	-135 135
	slot_pitch	-95 -70

	; unit size 	 reload_ms flaming_reload_ms
	fire_rate small  32500	   31000
	fire_rate normal 32500	   31000
	fire_rate large  32500	   31000
	fire_rate huge   32500	   31000
}"""

GATEHOUSE = """\
gatehouse
{
	full_health %s
	control_area_radius 20
	manned 1
	battle_stats flammability_none impact_damage_high
	localised_name %s
"""

PROJECTILE = """\

; boiling oil, poured from a gatehouse (descr_walls.txt)
projectile oil

effect
end_shatter_effect		boiling_oil_ground_impact_set

area_effect			aeset_boiling_oil
no_ae_on_ram			; a ram's roof keeps it off
damage				2
damage_to_troops		4
radius				1.0
mass				3.8
area				10.0
fiery
min_angle			-80
max_angle			-70
velocity			0
ground_shatter
body_piercing
display				aimed
effect_only
"""

#: the seconds after landing at which it burns whoever stands in it
BURNS = ("0.2", "0.4", "0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8", "2.0")
AREA_HIT = """\
      <area_effect>
         <name>ae_boiling_oil</name>
         <type>explosion</type>
         <impulse_radius>3.0</impulse_radius>
         <impulse_force>0.0</impulse_force>
         <effective_radius>1.5</effective_radius>
         <effective_damage>1.0</effective_damage>
         <kill_radius>1.5</kill_radius>
         <kill_damage>1.0</kill_damage>
         <fiery>1</fiery>
      </area_effect>
"""
AREA_HITS = """\
      <area_effect>
         <name>aeset_boiling_oil</name>
         <type>area_effect_set</type>
%s      </area_effect>
""" % "".join(f'         <effect delay="{t}">ae_boiling_oil</effect>\n' for t in BURNS)


def _particles(name: str, texture: str, *rows: str, emitter: str, keys: str) -> str:
    body = "\n".join(f"\t\t{r}" for r in (f"texture\t\t\t{texture}", *rows, "batched", "system_radius\t\t20", "max_particles\t\t2500",
                                          "keyframe_colour", "{", *("\t" + k for k in keys.split("|")), "}", *emitter.split("\n"),
                                          "clr_adjust_by_ambient_intensity"))
    return f"effect {name}\n{{\n\ttype particle\n\t{{\n{body}\n\t}}\n}}\n\n"


_DOWN = "emitter\t\t\ttime\n{\n\tdensity\t\t\t%d\n\toffset_from_surface\t0,%d,0\n\temitter_falloff_dist\t500\n\temitter_falloff_bias\t0.6\n}"
_ROUND = "emitter hemisphere\n{\n\tdensity\t\t\t%d\n\tmin_angle\t\t%d\n\tmax_angle\t\t%d\n\tshrink_factor\t\t0.5\n}"
EFFECT_FILE = (
    "; boiling oil at the gates: the oil on its way down, the splash, and the steam of both\n\n"
    + _particles("gate_oil_stream", "battlefield/fire/gate_oil_pour.tga", "size_range\t\t3.0, 0.5", "initial_size\t\t0.7, 1.1",
                 "age_range\t\t1.6, 2.0", "grow_range\t\t2, 2", "alpha_max\t\t240", "sort_bias\t\t0", "fade_time\t\t0.5",
                 "blend_type\t\tstandard", "vel_range\t\t-3.5, 0.0", "spin_rate\t\t-0.01, 0.01", "acceleration\t\t0,-20.0,0",
                 "random_emit_radius\t0.2, 0.2", emitter=_DOWN % (170, 0),
                 keys="0.0,\t160,\t190,\t190,\t190|0.1,\t240,\t190,\t190,\t190|2.0,\t0,\t190,\t190,\t190")
    + _particles("gate_oil_steam", "battlefield/fire/smoke4_chimney.tga", "size_range\t\t3.0, 0.6", "initial_size\t\t0.8, 1.6",
                 "age_range\t\t1.3, 3.0", "grow_range\t\t1, 2", "alpha_max\t\t60", "sort_bias\t\t-1", "fade_time\t\t1.0",
                 "blend_type\t\tstandard", "vel_range\t\t-1.0, -6.0", "spin_rate\t\t-0.01, 0.01", "acceleration\t\t0,1.0,0",
                 "wind_modifier\t\t5", emitter=_DOWN % (20, -2),
                 keys="0.0,\t0,\t255,\t255,\t255|0.4,\t45,\t255,\t255,\t255|3.0,\t0,\t255,\t255,\t255")
    + _particles("gate_oil_splash", "battlefield/fire/gate_oil_splash.tga", "size_range\t\t3.0, 0.4", "initial_size\t\t1.2, 1.8",
                 "age_range\t\t0.5, 1.4", "grow_range\t\t2, 2", "alpha_max\t\t255", "sort_bias\t\t0", "fade_time\t\t0.8",
                 "blend_type\t\tstandard", "vel_range\t\t5.0, 3.0", "spin_rate\t\t-0.01, 0.01", "acceleration\t\t0,-5.8,0",
                 "random_emit_radius\t0.0, 0.5", emitter=_ROUND % (45, 60, 90),
                 keys="0.0,\t0,\t190,\t190,\t190|0.1,\t255,\t190,\t190,\t190|1.4,\t0,\t190,\t190,\t190")
    + _particles("gate_oil_ground_steam", "battlefield/fire/smoke4_chimney.tga", "size_range\t\t4.0, 1.0", "initial_size\t\t1.0, 2.5",
                 "age_range\t\t1.3, 5.0", "grow_range\t\t1, 2", "alpha_max\t\t90", "sort_bias\t\t-1", "fade_time\t\t1.0",
                 "blend_type\t\tstandard", "vel_range\t\t0.5, 0.1", "spin_rate\t\t-0.01, 0.01", "acceleration\t\t0,0.4,0",
                 "random_emit_radius\t2.0, 2.0", "wind_modifier\t\t5", emitter=_ROUND % (16, 0, 30),
                 keys="0.0,\t0,\t255,\t255,\t255|0.4,\t80,\t255,\t255,\t255|5.0,\t0,\t255,\t255,\t255")
    + "effect_set boiling_oil_set\n{\n\tplay_time 2.5\n\tlod 1000\n\t{\n\t\tgate_oil_steam\n\t\tgate_oil_stream\n\t}\n}\n\n"
      "effect_set boiling_oil_ground_impact_set\n{\n\tplay_time 2\n\tlod 1000\n\t{\n\t\tgate_oil_ground_steam\n\t\tgate_oil_splash\n\t}\n}\n")


class OilError(ValueError):
    pass


def drops(splash: bool = False, size: int = 128) -> bytes:
    """A ``.texture`` of dark oil drops: close together for the stream, flung
    apart for the splash. The same picture every time."""
    import numpy as np
    from PIL import Image, ImageFilter
    from .dxt import dds
    from .modelexport import dds_to_texture
    rng, n = np.random.default_rng(7 + splash), size * 2
    y, x = np.mgrid[0:n, 0:n].astype("float32")
    alpha, light = np.zeros((n, n), "float32"), np.zeros((n, n), "float32")
    for _ in range(170 if splash else 260):
        far, turn = abs(rng.normal(0, 0.24 if splash else 0.13)), rng.uniform(0, 2 * np.pi)
        cx, cy = n * (0.5 + far * np.cos(turn)), n * (0.5 + far * np.sin(turn))
        r = rng.uniform(0.006, 0.02) * n * (1 if splash else max(0.5, 2.2 - far * 9))
        edge = max(0.0, 1 - 2 * max(abs(cx / n - 0.5), abs(cy / n - 0.5)))      # nothing is cut off at the rim
        spot = np.clip((r - np.hypot(x - cx, y - cy)) / 2 + 0.5, 0, 1) * min(1.0, edge * 5)
        shine = np.clip((r * 0.45 - np.hypot(x - cx + r * 0.3, y - cy + r * 0.3)) / 2 + 0.5, 0, 1)
        alpha, light = np.maximum(alpha, spot), np.maximum(light * (1 - spot), shine * spot)
    dark, gold = np.array([34, 24, 14], "float32"), np.array([150, 112, 58], "float32")
    rgb = dark + (gold - dark) * (light * 0.8)[..., None]
    im = Image.fromarray(np.dstack([rgb, alpha * 255]).astype("uint8"), "RGBA").filter(ImageFilter.GaussianBlur(0.8))
    return dds_to_texture(dds(im.resize((size, size), Image.LANCZOS)))


@dataclass
class OilPlan:
    mod: object
    levels: List[int] = field(default_factory=list)       # wall levels that get it now
    had: List[int] = field(default_factory=list)          # and those that pour already
    changes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    writes: List[Tuple[str, bytes]] = field(default_factory=list)

    def payload(self) -> dict:
        return {"levels": self.levels, "had": self.had, "changes": self.changes, "warnings": self.warnings,
                "files": [rel for rel, _raw in self.writes]}


def _text(mod, rel: str) -> str:
    """The file as the mod plays it: its own, or the base game's."""
    path, _where = gamepack.lookup(rel, mod)
    if path is None:
        raise OilError(_i18n.msg("eng.boilingoil.no_file", "neither {mod} nor the game has a {file} that can be read", mod=mod.name, file=rel))
    return kb.read_text(path, "latin-1")


def _indented(block: str, tab: str) -> List[str]:
    return [tab + ln if ln else "" for ln in block.split("\n")]


def _walls(p: OilPlan, text: str) -> str:
    """The oil in every stone gatehouse that has none, and the gatehouse where
    the file has none."""
    doc = walls.parse(text)
    if doc.errors:
        raise OilError(_i18n.msg("eng.boilingoil.braces", "{file} has a brace out of place ({why}); mend it first, in Raw text", file=walls.REL, why=doc.errors[0][1]))
    eol, add, houses, near = "\r" if text.count("\r\n") * 2 > text.count("\n") else "", {}, [], set()
    for j, wall in enumerate(doc.nodes):
        level = wall.value("level")
        if wall.kind != "wall" or wall.parent >= 0 or not level.isdigit() or int(level) < STONE:
            continue
        level, house, tower = int(level), doc.kids(j, "gatehouse"), doc.kids(j, "tower")
        if house:
            i, node = house[0]
            if doc.kids(i, "oil_level"):
                p.had.append(level)
                continue
            tab = kb.indent_of(doc.lines[node.line].rstrip("\r")) + "\t"
            add[node.close - 1] = [""] + _indented(OIL_LEVEL, tab)
            reach = node.row("control_area_radius")
            if reach and re.fullmatch(r"\d+(\.\d*)?", reach[1][1]) and float(reach[1][1]) < REACH:
                ln = doc.lines[reach[0]]
                doc.lines[reach[0]] = kb.sub_value(ln.rstrip("\r"), reach[1][0], str(REACH)) + ("\r" if ln.endswith("\r") else "")
                near.add(reach[1][1])
        else:
            firing = [n for i, _t in tower[:1] for _k, n in doc.kids(i) if n.kind in walls.FIRING]
            if not firing:
                p.warnings.append(_i18n.msg("eng.boilingoil.no_tower", "wall level {level} has no tower that shoots, so its gatehouse is left alone", level=level))
                continue
            node, first = tower[0][1], firing[0]
            # the base game's text has no "gatehouse", and a name it lacks stops the game: the gate's own name
            name = next((n.value("localised_name") for _i, n in doc.kids(j, "gateway")), "") or node.value("localised_name")
            tab = kb.indent_of(doc.lines[node.line].rstrip("\r"))
            arrows = [ln.rstrip("\r") for ln in doc.lines[first.line:first.close + 1]]
            add[node.close] = (_indented(GATEHOUSE % (node.value("full_health") or "800", name), tab) + arrows + [""]
                               + _indented(OIL_LEVEL, tab + "\t") + [tab + "}"])
            houses.append(level)
        p.levels.append(level)
    if p.levels:
        p.changes.append(_i18n.msg("eng.boilingoil.levels", "oil at the gates of wall level {levels}", levels=", ".join(map(str, p.levels))))
    if houses:
        p.changes.append(_i18n.msg("eng.boilingoil.gatehouse", "the gatehouses there shoot arrows too, as their towers do: this mod gave them nothing to do"))
    if near:
        p.changes.append(_i18n.msg("eng.boilingoil.reach", "defenders hold those gatehouses from up to {n} metres away instead of {was}, so that a unit standing behind a deep gate counts too", n=REACH, was=", ".join(sorted(near))))
    out: List[str] = []
    for i, ln in enumerate(doc.lines):
        out.append(ln)
        out += [x + eol for x in add.get(i, [])]
    return "\n".join(out)


def _buildings(text: str) -> Tuple[str, int]:
    """``gate_defences 1`` after each ``wall_level`` of stone whose building has none."""
    lines, out, n = text.split("\n"), [], 0
    for i, ln in enumerate(lines):
        out.append(ln)
        m = re.match(r"(\s*)wall_level\s+(\d+)\b(.*)$", ln)
        if not m or int(m[2]) < STONE:
            continue
        near = []
        for step in (-1, 1):                       # the rest of this building's capabilities
            k = i + step
            while 0 <= k < len(lines) and not re.fullmatch(r"(\w+\s*)?[{}]", kb.code_of(lines[k]).strip()):
                near.append(lines[k])
                k += step
        if any(re.match(r"\s*gate_defences\b", x) for x in near):
            continue
        needs = re.search(r"\brequires\b[^;]*", m[3])
        out.append(f"{m[1]}gate_defences 1{' ' + needs[0].rstrip() if needs else ''}" + ("\r" if ln.endswith("\r") else ""))
        n += 1
    return "\n".join(out), n


def _strength(text: str) -> str:
    """A mod that set the oil to nothing in battles fought automatically
    (Divide and Conquer) gets the game's own numbers back."""
    for tag, kind, value in (("gate_defence_num_oil_attacks", "int", "3"), ("gate_defence_strength_oil_base", "float", "8.0")):
        text = re.sub(rf'(<{tag}\s+{kind}\s*=\s*")0(?:\.0*)?(")', rf"\g<1>{value}\g<2>", text)
    return text


def plan(mod, auto: bool = True) -> OilPlan:
    """Everything ``mod`` lacks for boiling oil, worked out and not written."""
    if rome.is_rome(mod):
        raise OilError(_i18n.msg("eng.boilingoil.rome", "Rome: Total War has boiling oil of its own, so this is for Medieval II mods"))
    p = OilPlan(mod)
    data = Path(mod.data)

    def write(rel: str, was: str, now: str, change: Optional[str]) -> None:
        if now == was:
            return
        now = kb.to_newline(now, kb.newline_of(was))
        p.writes.append((rel, now.encode("latin-1")))
        if change:
            p.changes.append(change)

    was = _text(mod, walls.REL)
    now = _walls(p, was)
    write(walls.REL, was, now, None)
    if not p.levels and not p.had:
        raise OilError(_i18n.msg("eng.boilingoil.no_stone", "{file} has no stone wall with a tower, so there is no gate to pour it from", file=walls.REL))

    was = _text(mod, "descr_projectile.txt")
    if not any(x.name.lower() == "oil" for x in projectiles.parse_text(was).projectiles):
        write("descr_projectile.txt", was, was.rstrip() + "\n" + PROJECTILE, _i18n.msg("eng.boilingoil.projectile", "the projectile: oil that is let fall"))

    was = _text(mod, areaeffects.REL)
    have = {e["name"].lower() for e in areaeffects.area_effects(areaeffects.parse(was))}
    new = (AREA_HIT if HIT not in have else "") + (AREA_HITS if HITS not in have else "")
    if new:
        end = was.rfind("</area_effects>")
        if end < 0:
            raise OilError(_i18n.msg("eng.boilingoil.no_end", "{file} has no closing area_effects tag", file=areaeffects.REL))
        end = was.rfind("\n", 0, end) + 1
        write(areaeffects.REL, was, was[:end] + new + was[end:], _i18n.msg("eng.boilingoil.damage", "what it does: burns whoever stands in it for two seconds"))

    sets = effects.index(data).sets
    if POUR not in sets or SPLASH not in sets:
        was = _text(mod, effects.MANIFEST)
        p.changes.append(_i18n.msg("eng.boilingoil.look", "the look: the oil coming down, the splash and the steam"))
        p.writes.append((EFFECTS, EFFECT_FILE.replace("\n", "\r\n").encode("latin-1")))
        p.writes += [(TEXTURE.format(n), drops(n == "splash")) for n in ("pour", "splash")]
        write(effects.MANIFEST, was, was.rstrip() + "\n" + EFFECTS + "\n", None)

    if auto:
        was = _text(mod, EDB)
        now, n = _buildings(was)
        write(EDB, was, now, _i18n.msg("eng.boilingoil.buildings", "{n} building(s) list Boiling Oil", n=n))
        path, _where = gamepack.lookup(CAMPAIGN, mod)
        if path:
            was = kb.read_text(path, "latin-1")
            write(CAMPAIGN, was, _strength(was), _i18n.msg("eng.boilingoil.strength", "the oil counts in automatic battles again; this mod had it at 0"))
    return p


def apply(p: OilPlan) -> dict:
    """The files written as one job, with one Undo."""
    mod = p.mod
    if not p.writes:
        raise OilError(_i18n.msg("eng.boilingoil.nothing", "{mod} has boiling oil already", mod=mod.name))
    tid = config.new_transfer_id()
    w = _Writer(mod, tid)
    try:
        for rel, raw in p.writes:
            w.write(rel, raw)
            file_op("WRITE", Path(mod.data) / rel, f"{len(raw)} bytes")
    except BaseException:
        transfer._put_back(w.data, w.root, w.manifest)
        raise
    summary = _i18n.msg("eng.boilingoil.summary", "boiling oil at the gates of {mod}", mod=mod.name)
    config.append_log({
        "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"), "mode": "minor", "action": "boiling_oil",
        "source": mod.name, "source_root": str(mod.root), "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": walls.REL, "resolved_type": "", "options": {}, "applied": True, "undone": False, "note": "",
        "summary": summary, "warnings": p.warnings, "manifest": w.manifest, "backup_root": str(w.root)})
    log.info("BOILING OIL %s: wall levels %s, %d file(s), id=%s", mod.name, p.levels, len(p.writes), tid)
    return dict(p.payload(), ok=True, id=tid, summary=summary)
