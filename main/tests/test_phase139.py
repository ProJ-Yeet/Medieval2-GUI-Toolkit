"""139: the map helpers (maphelpers.py, mercpools.split_pool, stratedit.typical_buildings)."""
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PIL import Image

from unittransfer import buildings, campaint, campmap, campstrat, maphelpers as mh, mercpools, stratedit
from unittransfer.maptga import TgaInfo, encode
from unittransfer.mod import Mod

fails = 0


def ok(what, cond, more=""):
    global fails
    print(("ok   " if cond else "FAIL ") + what + (f"  {more}" if not cond else ""))
    fails += 0 if cond else 1


W, H = 60, 40
A, B, C, SEA, NEW = (10, 20, 30), (40, 50, 60), (70, 80, 90), (0, 90, 200), (200, 10, 90)
TOWN, PORT = (0, 0, 0), (255, 255, 255)
ROCK, GRASS, WATER = (64, 64, 64), (96, 160, 64), (196, 0, 0)

TERRAIN = (f"dimensions\n{{\n\twidth  {W}\n\theight  {H}\n}}\nheights\n{{\n\tmin_sea_height  -100.0\n\tmax_land_height  1000.0\n}}\n"
           "roughness\n{\n\tmin  50.0\n\tmax  200.0\n}\nfractal\n{\n\tmultiplier  0.5\n}\nlattitude\n{\n\tmin  22.0\n\tmax  56.0\n}\n")


def record(name, rgb):
    return (f"{name}_Province\r\n\t{name}town\r\n\tslave\r\n\tbrigands\r\n\t{rgb[0]} {rgb[1]} {rgb[2]}\r\n"
            "\tgold\r\n\t5\r\n\t4\r\n\treligions { catholic 100 }\r\n\r\n")


def shore(x):
    """The first row of sea: a coast in steps, four tiles down for every eight across."""
    return 28 + 4 * ((x // 8) % 2)


reg = np.zeros((H, W, 3), "u1")
reg[:, :25], reg[:, 25:45], reg[:, 45:] = A, B, C
gro = np.full((2 * H + 1, 2 * W + 1, 3), GRASS, "u1")
hei = np.full((2 * H + 1, 2 * W + 1, 3), 60, "u1")
for x in range(W):
    reg[shore(x):, x] = SEA
for x in range(2 * W + 1):
    top = 2 * shore(min(W - 1, x // 2))
    hei[top:, x], gro[top:, x] = (0, 0, 200), WATER
# a wall down A: its east strip lies open to B only
gro[:2 * 24, 2 * 20:2 * 22] = ROCK
gro[2 * 23:2 * 25, 2 * 20:2 * 25 + 1] = ROCK
# a rock standing alone in that strip, and off the coast an islet behind a one-tile channel
gro[2 * 5:2 * 5 + 3, 2 * 23:2 * 23 + 3] = ROCK
for y0, y1, x0, x1, c in ((34, 36, 11, 15, C), (33, 34, 2, 12, SEA)):
    reg[y0:y1, x0:x1] = c
hei[2 * 34:2 * 36, 2 * 11:2 * 15], gro[2 * 34:2 * 36, 2 * 11:2 * 15] = 60, GRASS
reg[32:34, 8:16], hei[2 * 32:2 * 33 + 1, 2 * 8:2 * 16], gro[2 * 32:2 * 33 + 1, 2 * 8:2 * 16] = SEA, (0, 0, 200), WATER
reg[10, 8], reg[10, 35], reg[10, 52] = TOWN, TOWN, TOWN
reg[shore(38) - 1, 38] = PORT
fea = np.zeros((H, W, 3), "u1")

tmp = Path(tempfile.mkdtemp(prefix="ut_p139_"))


def tga(path, a):
    info = TgaInfo(image_type=2, width=a.shape[1], height=a.shape[0], depth=24, descriptor=0)
    path.write_bytes(encode(Image.fromarray(a, "RGB"), info))


def a_map(root):
    base = root / "data" / campmap.BASE_REL
    base.mkdir(parents=True)
    (base / "descr_terrain.txt").write_text(TERRAIN, "latin-1")
    (base / "descr_regions.txt").write_bytes("".join(record(n, c) for n, c in (("A", A), ("B", B), ("C", C))).encode())
    for name, a in (("regions", reg), ("heights", hei), ("ground_types", gro), ("climates", gro), ("features", fea)):
        tga(base / f"map_{name}.tga", a)
    camp = root / "data" / campstrat.CAMPAIGN_DIR_REL / "imperial_campaign"
    camp.mkdir(parents=True)
    (camp / "descr_strat.txt").write_text(
        "campaign\t\timperial_campaign\r\nplayable\r\n\tengland\r\nend\r\n\r\nfaction\tengland, balanced smith\r\n"
        f"character\tJohn, named character, male, age 30, x 30, y {H - 1 - (shore(30) - 1)}\r\n", "latin-1")
    return Mod(root)


def px(sess):
    return mh._tiles(sess.cm, "regions")


def one_piece(mask):
    return len(mh._pieces(mask, mh.NB4)) == 1


try:
    mod = a_map(tmp / "m")
    k = {n: campmap.key(c) for n, c in (("A", A), ("B", B), ("C", C), ("SEA", SEA), ("NEW", NEW), ("TOWN", TOWN), ("PORT", PORT))}

    # --- (a) land a town cannot reach
    sess = campaint.PaintSession(mod, campmap.CampaignMap(mod))
    before = px(sess).copy()
    got = mh.unreachable(sess)["pieces"]
    ok("the walled strip is found, and who lies open to it", len(got) == 1 and got[0]["region"] == "A_Province"
       and got[0]["to"] == "B_Province" and got[0]["tiles"] == 3 * 23 - 1, got)
    x, y = got[0]["at"]
    ok("its place is a tile of it", before[y, x] == k["A"] and x >= 22)
    out = mh.give_away(sess, {"pieces": [[x, y]]})
    now = px(sess)
    ok("it becomes the neighbour's, the rock in it too", (now[:23, 22:25] == k["B"]).all())
    ok("each province stays in one piece", one_piece((now == k["A"]) | (now == k["TOWN"]) & (np.arange(W) < 20)))
    ok("nothing is left to find", mh.unreachable(sess)["pieces"] == [])
    ok("the page is told each tile's new colour", {r["rgb"] for r in out["changed"]["regions"]["runs"]} == {k["B"]}, out["changed"])
    campaint.undo_stroke(sess)
    ok("one undo takes it back", (px(sess) == before).all())
    campaint.redo_stroke(sess)
    ok("and one redo does it again", (px(sess) == now).all())
    try:
        mh.give_away(sess, {"pieces": [[1, 1]]})
        ok("a tile of no such piece is refused", False)
    except campmap.MapError:
        ok("a tile of no such piece is refused", True)

    # --- (b) a province out of its neighbours
    sess = campaint.PaintSession(mod, campmap.CampaignMap(mod))
    try:
        mh.carve(sess, {"at": [42, 18]})
        ok("no carving without the record", False)
    except campmap.MapError:
        ok("no carving without the record", True)
    sess.new_region = {"name": "New_Province", "settlement": "Newtown", "rgb": list(NEW), "key": k["NEW"], "port": True}
    out = mh.carve(sess, {"at": [44, 20]})
    now = px(sess)
    mine = now == k["NEW"]
    c = out["carved"]
    town = c["town"]
    ok("the town stands on its own land", now[town[1], town[0]] == k["TOWN"] and mine[town[1] - 1:town[1] + 2, town[0] - 1:town[0] + 2].sum() == 8, c)
    was = [int((before == k[n]).sum()) for n in "BC"]
    ok("it gets a fair share", 0.5 * min(was) < mine.sum() <= 0.9 * np.mean(was), (int(mine.sum()), was, c))
    ports = [tuple(p) for p in np.argwhere(now == k["PORT"])]
    ok("it has a port of its own on the coast, and the old one stands", len(ports) == 2 and (shore(38) - 1, 38) in ports, ports)
    full = mine.copy()
    full[town[1], town[0]] = True
    for p in ports:
        if p != (shore(38) - 1, 38):
            full[p] = True
    ok("in one piece", one_piece(full))
    for n, (sy, sx) in (("B", (10, 35)), ("C", (10, 52))):
        land = now == k[n]
        land[sy, sx], land[34:, :16] = True, False         # the islet was C's own before
        ok(f"{n} stays in one piece with its town", one_piece(land), n)
    near = now[shore(38) - 3:shore(38), 36:41]
    ok("the land round the old port stays its own", set(np.unique(near)) <= {k["B"], k["PORT"], k["SEA"]}, np.unique(near))
    ok("the wizard counts it", campaint.region_progress(sess.cm, sess.new_region)["tiles"] == int(mine.sum()))
    small = campaint.PaintSession(mod, campmap.CampaignMap(mod))
    small.new_region = dict(sess.new_region)
    mh.carve(small, {"at": [44, 20], "share": 0.5})
    ok("half the share is about half the land", 0.3 < (px(small) == k["NEW"]).sum() / mine.sum() < 0.7)

    # --- (c) a coast
    sess = campaint.PaintSession(mod, campmap.CampaignMap(mod))
    m0 = mh._Map(sess.cm)
    h0 = mh._packed(sess.cm.layer("heights"))
    out = mh.smooth_coast(sess, {"box": [2, 20, 57, 38], "strength": "medium"})
    m1 = mh._Map(sess.cm)

    def corners(sea):
        """Right angles in the shoreline: what a coast in steps is made of."""
        a = sea[:-1, :-1].astype(int) + sea[1:, :-1] + sea[:-1, 1:] + sea[1:, 1:]
        return int(((a == 1) | (a == 3)).sum())
    ok("land and sea both changed", out["coast"]["land"] > 5 and out["coast"]["sea"] > 5, out["coast"])
    col = [int(np.argmax(m1.sea[:, x])) for x in range(16, 52)]
    ok("no step of four tiles is left", max(abs(a - b) for a, b in zip(col, col[1:])) <= 3, col)
    ok("still one sea, one land and one islet", [len(mh._pieces(m.sea, mh.NB4)) for m in (m0, m1)] == [1, 1]
       and [len(mh._pieces(~m.sea)) for m in (m0, m1)] == [2, 2], [len(mh._pieces(~m.sea)) for m in (m0, m1)])
    ok("the provinces' colours follow the water", not (m1.land & m1.sea).any() and not ((m1.key == k["SEA"]) & ~m1.sea).any(),
       (int((m1.land & m1.sea).sum()), int(((m1.key == k["SEA"]) & ~m1.sea).sum())))
    ok("the port stands on its land", (m1.key[shore(38) - 4:shore(38) + 3, 35:42] == m0.key[shore(38) - 4:shore(38) + 3, 35:42]).all())
    jy, jx = shore(30) - 1, 30
    ok("so does the general", not m1.sea[jy, jx])
    h1 = mh._packed(sess.cm.layer("heights"))
    ok("nothing outside the part changes", (h1[:40] == h0[:40]).all())
    sea_ground = np.isin(mh._packed(sess.cm.layer("ground_types")), [campmap.key(WATER)])
    ok("the ground goes with it", (sea_ground == ((h1 >> 16) != (h1 & 255))).all())
    plan = campaint.plan_paint(sess)
    ok("the save plans the four layers", not plan.errors and set(plan.data) == {"regions", "heights", "ground_types", "climates"}, (plan.errors, set(plan.data)))
    campaint.undo_stroke(sess)
    ok("one undo puts every layer back", (mh._packed(sess.cm.layer("heights")) == h0).all() and (px(sess) == before).all())

    # --- (d) a mercenary pool by province
    text = ("; mercenaries\r\n\r\npool North England\t; the north\r\n\tregions A_Province B_Province C_Province\r\n"
            "\tunit Welsh Spearmen,\t\texp 1 cost 530 replenish 0.09 - 0.15 max 4 initial 2 religions { catholic }\t; hired\r\n"
            "\tunit Slingers\t\texp 0 cost 200 replenish 0.3 - 0.6 max 1 initial 1\r\n\r\npool Other\r\n\tregions D_Province\r\n"
            "\tunit Slingers\t\texp 0 cost 200 replenish 0.3 - 0.6 max 1 initial 1\r\n")
    mf = mercpools.parse_text(text)
    split, names = mercpools.split_pool(mf, "North England")
    s = mercpools.parse_text(split)
    ok("a pool for each province, in its place", [p.name for p in s.pools] == names + ["Other"] and names[0] == "North_England_A"
       and [p.regions for p in s.pools][:3] == [["A_Province"], ["B_Province"], ["C_Province"]], names)
    ok("the men it starts with are dealt out", [p.units[0].initial for p in s.pools[:3]] == [1, 1, 0] and [p.units[1].initial for p in s.pools[:3]] == [1, 0, 0])
    ok("and the stock and the rate shared", [(u.max, u.replenish) for u in s.pools[0].units] == [(1, (0.03, 0.05)), (1, (0.1, 0.2))],
       [(u.max, u.replenish) for u in s.pools[0].units])
    ok("the rest of a line stays", "religions { catholic }\t; hired" in split and split.startswith("; mercenaries\r\n\r\npool North_England_A\r\n"))
    ok("the other pool is not touched", split.endswith(text[text.index("pool Other"):]))
    whole, _n = mercpools.split_pool(mf, "North England", share=False)
    ok("or each gets the whole stock", whole.count("max 4 initial 2") == 3)
    camp = tmp / "m" / "data" / campstrat.CAMPAIGN_DIR_REL / "imperial_campaign"
    (camp / mercpools.MERCS_NAME).write_text(text, "latin-1", newline="")
    p = mercpools.plan(mod, {"action": "pool_split", "pool": "North England"})
    ok("the save plans it", not p.errors and p.text == split, p.errors)
    ok("and says that small pools grow", len(p.warnings) == 1, p.warnings)
    ok("one province is nothing to split", bool(mercpools.plan(mod, {"action": "pool_split", "pool": "Other"}).errors))

    # --- (e) starting buildings by size
    edb = buildings.parse_text("\n".join(
        f"building {line}\n{{\n    levels {' '.join(n for n, _m, _f in levels)}\n    {{\n" + "".join(
            f"        {n} city requires factions {{ {f}, }}\n        {{\n            capability\n            {{\n            }}\n"
            f"            material wooden\n            construction 1\n            cost 1\n            settlement_min {m}\n"
            "            upgrades\n            {\n            }\n        }\n" for n, m, f in levels)
        + "    }\n    plugins\n    {\n    }\n}\n" for line, levels in (
            ("walls", [("pal", "town", "all"), ("wood", "large_town", "all")]),
            ("farms", [("farm1", "village", "all"), ("farm2", "town", "west"), ("farm3", "city", "all")]),
            ("church", [("chapel", "town", "west")]), ("mosque", [("masjid", "town", "east")]),
            ("port", [("dock", "town", "all")]), ("mine", [("pit", "village", "all")]))))

    def town(region, level, *blds):
        return (f"settlement\r\n{{\r\n\tlevel {level}\r\n\tregion {region}\r\n\r\n\tyear_founded 0\r\n\tpopulation 800\r\n"
                "\tplan_set default_set\r\n\tfaction_creator england\r\n" + "".join(
                    f"\tbuilding\r\n\t{{\r\n\t\ttype {b}\r\n\t}}\r\n" for b in blds) + "}\r\n")
    strat = ("faction\tengland, balanced smith\r\n" + town("P1", "town", "walls pal", "farms farm2", "church chapel", "port dock")
             + town("P2", "town", "walls pal", "farms farm2", "church chapel", "mine pit") + town("P3", "town", "walls pal", "farms farm1")
             + town("New", "town") + town("Big", "large_town", "walls wood") + "faction\tegypt, balanced smith\r\n"
             + town("E1", "town", "walls pal", "farms farm3", "mosque masjid") + town("E2", "town", "walls pal", "farms farm2", "mosque masjid"))
    facts = SimpleNamespace(strat=campstrat.parse_strat(strat), strat_rel="descr_strat.txt", skipped=[], mod=SimpleNamespace(
        edb=edb, faction_cultures={"england": "west", "egypt": "east"}),
        cm=SimpleNamespace(index=SimpleNamespace(regions=[SimpleNamespace(name="P1", port=(1, 1))])))
    row = lambda who: {b["line"]: b["level"] for b in stratedit.typical_buildings(facts, "New", "city", "town", who)["buildings"]}
    west, east = row("england"), row("egypt")
    ok("what most towns of its size have", west.get("walls") == "pal" and west.get("farms") == "farm2", west)
    ok("a church where most who may build one did", west.get("church") == "chapel" and "mosque" not in west, west)
    ok("the other faith's town gets its own", east.get("mosque") == "masjid" and "church" not in east, east)
    ok("a level the owner may not build falls to one he may", east.get("farms") == "farm1", east)
    ok("no harbour without a port, no rarity", "port" not in west and "mine" not in west, west)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("FAILED" if fails else "all passed", fails or "")
sys.exit(1 if fails else 0)
