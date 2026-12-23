"""A mod small enough to write in a test: units, battle models and their cards."""
from pathlib import Path


def _s(v: str) -> str:
    return f"{len(v)} {v}"


def entry(name, factions=("england",), skeleton="MTW2_Sword", second="", mesh=None, texture=None) -> str:
    """One battle_models.modeldb entry of one LOD."""
    mesh = mesh or f"unit_models/{name}.mesh"
    skins = "".join(f"{_s(f)}\n{_s(texture or f'unit_models/{name}_{f}.texture')}\n"
                    f"{_s(f'unit_models/{name}_n.texture')}\n{_s(f'unit_sprites/{name}.spr')}\n"
                    for f in factions)
    return (f"{_s(name)}\n1 1\n{_s(mesh)} 6400\n{len(factions)}\n{skins}0\n1\n4 None\n"
            f"{_s(skeleton)}\n{_s(second) if second else '0'}\n0\n0\n-1 0 0 0 0 0 0\n")


def modeldb(*entries) -> str:
    blank = "5 blank " + "0 " * 39 + "\n"
    return f"22 serialization::archive 3 0 0 0 0 {len(entries) + 1} 0 0\n" + blank + "".join(entries)


def unit(type, model="swords", *, category="infantry", cls="light", men=60, lines="", owner="england",
         attributes="sea_faring", pri="9, 3, no, 0, 0, melee, melee_blade, slashing, sword, 25, 1",
         soldier=None, dictionary=None) -> str:
    soldier = soldier or f"soldier          {model}, {men}, 0, 1\n"
    return (f"type             {type}\ndictionary       {dictionary or type.replace(' ', '_')}\n"
            f"category         {category}\nclass            {cls}\n{soldier}{lines}"
            f"attributes       {attributes}\nstat_health      1, 0\nstat_pri         {pri}\n"
            f"ownership        {owner}\n\n")


def write(root: Path, units, entries=(), files=None) -> Path:
    """The mod's folder; ``files`` is ``{path under data/: text or bytes}``."""
    data = Path(root) / "data"
    out = {"export_descr_unit.txt": "".join(units),
           "unit_models/battle_models.modeldb": modeldb(*entries), **(files or {})}
    for rel, body in out.items():
        p = data / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body if isinstance(body, bytes) else body.encode("latin-1"))
    return data
