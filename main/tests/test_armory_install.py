"""Armory assignment regressions using disposable synthetic mods only."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from unittransfer import armory, armtargets, armunit, cleaner, config, stringsbin, edu, modeldb, campstrat, stratchar
from unittransfer.mod import Mod
from unittransfer.transfer import undo


def entry(name):
    s = lambda v: f"{len(v)} {v}"
    return (f"{s(name)}\n1 1\n{s('unit_models/' + name + '.mesh')} 6400\n"
            f"0\n0\n1\n{s('none')}\n{s('MTW2_Spear')} {s('MTW2_Spear_Secondary')}\n"
            "0\n0\n-1\n0 0 0 0 0 0\n")


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ut_armassign_")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "mod"
        data = self.root / "data"
        (data / "unit_models").mkdir(parents=True)
        (data / "text").mkdir()
        (data / "export_descr_unit.txt").write_text(
            "type Guard\ndictionary guard\ncategory infantry\nclass heavy\n"
            "soldier old, 40, 0, 1\nofficer old\n"
            "armour_ug_levels 0, 1\narmour_ug_models old, old_t1\nownership england\n",
            encoding="latin-1")
        (data / "text/export_units.txt").write_text("{guard}Guard\n", encoding="utf-16")
        (data / "descr_sm_factions.txt").write_text("faction england\nculture northern_european\n")
        (data / "unit_models/battle_models.modeldb").write_text(
            f"{len(modeldb.ARCHIVE_MAGIC)} {modeldb.ARCHIVE_MAGIC} 3 0 0 0 0 4 0 0\n"
            + "5 blank " + " ".join(["0"] * 39) + "\n"
            + "\n".join(entry(n) for n in ("old", "old_t1", "fresh")), encoding=modeldb.ENCODING)
        cfg = Path(self.tmp.name) / "cfg"
        for key, value in {"CONFIG_DIR": cfg, "BACKUP_DIR": cfg / "backups",
                           "SETTINGS_PATH": cfg / "settings.json", "LOG_PATH": cfg / "transfers.json"}.items():
            p = patch.object(config, key, value)
            p.start()
            self.addCleanup(p.stop)

    def test_card_units_name_mount_model_and_engine(self):
        # 2026-11-24: the card maker draws a rider's mount and a crew's engine with them
        data = self.root / "data"
        with open(data / "export_descr_unit.txt", "a", encoding="latin-1") as f:
            f.write("\ntype Riders\ndictionary riders\ncategory cavalry\nclass light\n"
                    "soldier old, 20, 0, 1\nmount test horse\nownership england\n"
                    "\ntype Crew\ndictionary crew\ncategory siege\nclass missile\n"
                    "soldier old, 10, 0, 1\nengine ballista\nownership england\n")
        (data / "descr_mount.txt").write_text("type             test horse\nclass            horse\nmodel            Fresh\n")
        units = {u["type"]: u for u in armunit.card_units(Mod(self.root))}
        self.assertEqual(units["Guard"]["ug"], ["old", "old_t1"])
        self.assertEqual((units["Guard"]["mount"], units["Guard"]["engine"]), ("", ""))
        self.assertEqual(units["Riders"]["mount"], "fresh")
        self.assertEqual(units["Crew"]["engine"], "ballista")
        self.assertEqual(units["Guard"]["animal"], "")

    def test_card_units_name_the_handlers_animal_model(self):
        # 2026-12-04: a handler unit's animals (expanded_americas' Mercenary Wardogs).
        # The EDU says "animal wardogs"; the game reads it as the wardog class and
        # takes descr_animals' "type wardog" record, whose model is the battle entry.
        data = self.root / "data"
        with open(data / "export_descr_unit.txt", "a", encoding="latin-1") as f:
            f.write("\ntype Dogs\ndictionary dogs\ncategory handler\nclass heavy\n"
                    "soldier old, 10, 30, 1\nanimal wardogs\nownership england\n")
        (data / "descr_animals.txt").write_text(
            ";type\t\twardog\n;model\t\tcommented\n\ntype\t\twardog\nclass\t\twardog\n"
            "model\t\tFresh \nradius\t\t0.5\nheight\t\t2.6\nmass\t\t3\n")
        units = {u["type"]: u for u in armunit.card_units(Mod(self.root))}
        self.assertEqual(units["Dogs"]["animal"], "fresh")

    def request(self, **kw):
        return dict(choice="add", unit="Guard", entry="fresh", **kw)

    def test_soldier_updates_matching_base_tier_and_undo(self):
        path = self.root / "data/export_descr_unit.txt"
        before = path.read_bytes()
        p = armunit.plan_install(Mod(self.root), self.request())
        self.assertTrue(armunit.payload(p)["ok"])
        self.assertIn("armour_ug_models fresh, old_t1", p["steps"][0]["plan"].edu_block)
        result = armunit.apply_install(lambda _: Mod(self.root), "mod", self.request())
        self.assertEqual(Mod(self.root).edu.by_type()["Guard"].armour_ug_models, ["fresh", "old_t1"])
        undo(result["records"][0]["id"])
        self.assertEqual(path.read_bytes(), before)

    def test_existing_entry_slots(self):
        for slot, expected in (("officer#1", "officer fresh"), ("officer#2", "officer old"),
                               ("armour_ug_models#2", "armour_ug_models old, fresh"),
                               ("armour_ug_models#3", "armour_ug_models old, old_t1, fresh")):
            with self.subTest(slot=slot):
                p = armunit.plan_install(Mod(self.root), self.request(assign_to=slot))
                block = p["steps"][0]["plan"].edu_block
                self.assertIn(expected, block)
                self.assertIn("soldier old, 40, 0, 1", block)
                if slot == "officer#2":
                    self.assertEqual([v for k, v in edu.block_fields(block) if k.startswith("officer")], ["old", "fresh"])
                if slot.endswith("#3"):
                    self.assertIn("0, 1, 2", dict(edu.block_fields(block))["armour_ug_levels"])

    def test_baked_assignment_uses_editor_step(self):
        bake = Path(self.tmp.name) / "bake"
        bake.mkdir()
        (bake / "fresh.mesh").write_bytes(b"fixture")
        for slot in ("soldier", "officer#2", "armour_ug_models#3"):
            with self.subTest(slot=slot):
                req = dict(choice="add", unit="Guard", name="baked", clone_from="old",
                           bake_folder=str(bake), stem="fresh", assign_to=slot)
                p = armunit.plan_install(Mod(self.root), req)
                self.assertTrue(armunit.payload(p)["ok"], armunit.payload(p))
                block = p["steps"][0]["plan"].edu_block
                field = dict(edu.block_fields(block))
                self.assertIn("baked", field[slot if slot.startswith("officer#") else slot.split("#")[0]])
                if slot == "soldier":
                    self.assertEqual(field["armour_ug_models"], "baked, old_t1")
                if slot.endswith("#3"):
                    self.assertEqual(field["armour_ug_levels"], "0, 1, 2")

    def test_bow_weights_take_an_archer_skeleton(self):
        # 2026-11-25: a melee mesh made an archer exported on the melee skeleton,
        # so its bow weights named bones the game did not know and it broke
        data = self.root / "data"
        db = data / "unit_models/battle_models.modeldb"
        s = lambda v: f"{len(v)} {v}"
        text = db.read_text(encoding=modeldb.ENCODING).replace(" 3 0 0 0 0 4 0 0", " 3 0 0 0 0 5 0 0", 1)
        text += entry("bowmen").replace(s("MTW2_Spear") + " " + s("MTW2_Spear_Secondary"),
                                        s("MTW2_Bow_String") + " " + s("MTW2_Spear_Secondary"))
        db.write_text(text, encoding=modeldb.ENCODING)
        with open(data / "export_descr_unit.txt", "a", encoding="latin-1") as f:
            f.write("\ntype Bows\ndictionary bows\ncategory infantry\nclass missile\n"
                    "soldier bowmen, 40, 0, 1\nownership england\n")
        bake = Path(self.tmp.name) / "bake"
        bake.mkdir()
        (bake / "fresh.mesh").write_bytes(b"fixture")
        body = ["bone_pelvis", "bone_rhand"]
        bones = {"mtw2_spear": body, "mtw2_spear_secondary": body,
                 "mtw2_bow_string": body + ["bone_bowoffset", "bone_bowstring"]}
        packs = SimpleNamespace(skels=SimpleNamespace(first=lambda n: n.lower() in bones or None),
                                skeleton=lambda n: SimpleNamespace(bones=[SimpleNamespace(name=b) for b in bones[n.lower()]]))
        req = dict(choice="add", unit="Guard", name="baked", clone_from="old", bake_folder=str(bake), stem="fresh")
        with patch.object(armunit.animpack, "packs_for", lambda _d: (packs, "mod")):
            with patch.object(armunit, "weighted_bones", lambda _p: {"bone_pelvis", "bone_bowstring"}):
                p = armunit.plan_install(Mod(self.root), req)
                shown = armunit.payload(p)
                self.assertTrue(shown["ok"], shown)
                self.assertEqual(p["req"]["clone_from"], "bowmen")
                self.assertTrue(any("bowmen" in w for w in shown["steps"][-1]["warnings"]))
            with patch.object(armunit, "weighted_bones", lambda _p: {"bone_pelvis"}):
                p = armunit.plan_install(Mod(self.root), req)
                self.assertEqual(p["req"]["clone_from"], "old")

    def test_new_entry_plays_renamed_skeletons(self):
        bake = Path(self.tmp.name) / "bake"
        bake.mkdir()
        (bake / "fresh.mesh").write_bytes(b"fixture")
        req = dict(choice="skip", name="big", clone_from="old", bake_folder=str(bake), stem="fresh",
                   skeletons={"mtw2_spear": "MTW2_Spear_troll"})
        p = armunit.plan_install(Mod(self.root), req)
        self.assertTrue(armunit.payload(p)["ok"], armunit.payload(p))
        armunit.apply_install(lambda _: Mod(self.root), "mod", req)
        e = Mod(self.root).modeldb.by_name()["big"]
        self.assertEqual([(a.primary_skeleton, a.secondary_skeleton) for a in e.animations],
                         [("MTW2_Spear_troll", "MTW2_Spear_Secondary")])

    def test_baked_entry_overwrites_existing_only_when_asked(self):
        bake = Path(self.tmp.name) / "bake"
        bake.mkdir()
        (bake / "fresh.mesh").write_bytes(b"fixture")
        base = dict(name="fresh", clone_from="old", bake_folder=str(bake), stem="fresh")
        for choice in ("skip", "add"):
            with self.subTest(choice=choice, replace=False):
                p = armunit.plan_install(Mod(self.root), dict(base, choice=choice, unit="Guard"))
                self.assertFalse(armunit.payload(p)["ok"])
        db = self.root / "data/unit_models/battle_models.modeldb"
        before = db.read_bytes()
        req = dict(base, choice="add", unit="Guard", assign_to="armour_ug_models#3", replace=True)
        p = armunit.plan_install(Mod(self.root), req)
        self.assertTrue(armunit.payload(p)["ok"], armunit.payload(p))
        self.assertEqual(dict(edu.block_fields(p["steps"][0]["plan"].edu_block))["armour_ug_models"],
                         "old, old_t1, fresh")
        result = armunit.apply_install(lambda _: Mod(self.root), "mod", req)
        mod = Mod(self.root)
        self.assertEqual(sorted(mod.modeldb.by_name()), ["fresh", "old", "old_t1"])
        self.assertIn("_units/armory/fresh/fresh.mesh", mod.modeldb.by_name()["fresh"].raw)
        undo(result["records"][0]["id"])
        self.assertEqual(db.read_bytes(), before)

    def test_soldier_preserves_distinct_base_tier(self):
        mod = Mod(self.root)
        path = self.root / "data/export_descr_unit.txt"
        path.write_text(path.read_text().replace("armour_ug_models old,", "armour_ug_models old_t1,"))
        mod = Mod(self.root)
        p = armunit.plan_install(mod, self.request())
        self.assertIn("armour_ug_models old_t1, old_t1", p["steps"][0]["plan"].edu_block)

    def characters(self):
        path = self.root / "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
        path.parent.mkdir(parents=True)
        path.write_bytes((
            "campaign imperial_campaign\r\nplayable\r\nengland\r\nend\r\n"
            "faction england, balanced smith\r\ndenari 1000\r\n"
            "character William, named character, male, leader, age 50, x 10, y 20, battle_model old ; keep\r\n"
            "traits GoodCommander 1\r\nancillaries mentor\r\narmy\r\nunit Guard exp 1 armour 0 weapon_lvl 0\r\n\r\n"
            "character Henry, named character, male, heir, age 20, x 11, y 21\r\n\r\n"
            "character Robin, named character, male, age 25, x 12, y 22\r\n\r\n"
            "character Spy, spy, male, age 25, x 12, y 22\r\n"
        ).encode('latin-1'))
        return path

    def test_character_target_plan_apply_undo_preserves_other_values(self):
        path = self.characters()
        before = path.read_bytes()
        for kind, name in (("leader", "William"), ("heir", "Henry"), ("general", "Robin")):
            with self.subTest(kind=kind):
                mod = Mod(self.root)
                sf = campstrat.read_strat(mod, "imperial_campaign")
                node = stratchar.find_character(sf, "england", name)
                target = dict(kind=kind, campaign="imperial_campaign", faction="england", character=name, line=node.start+1)
                req = self.request(character_target=target)
                facts = lambda campaign: SimpleNamespace(mod=Mod(self.root), campaign=campaign)
                p = armunit.plan_install(mod, req, facts_of=facts)
                self.assertTrue(armunit.payload(p)["ok"], armunit.payload(p))
                self.assertEqual(p["steps"][-1]["kind"], "character")
                cp = p["steps"][-1]["plan"]
                self.assertIn("battle_model", cp.summary())
                result = armunit.apply_install(lambda _: Mod(self.root), "mod", req, facts_of=facts)
                after = campstrat.read_strat(Mod(self.root), "imperial_campaign")
                changed = stratchar.find_character(after, "england", name)
                expected = stratchar.read_spec(sf, node)
                expected.tail['battle_model'] = 'fresh'
                self.assertEqual(stratchar.read_spec(after, changed), expected)
                self.assertEqual(sf.lines[:node.start], after.lines[:changed.start])
                self.assertEqual(sf.lines[node.start+1:], after.lines[changed.start+1:])
                for rec in reversed(result['records']):
                    undo(rec['id'])
                self.assertEqual(path.read_bytes(), before)

    def test_character_target_rejects_stale_rank_and_missing_selection(self):
        self.characters()
        mod = Mod(self.root)
        facts = lambda campaign: SimpleNamespace(mod=mod, campaign=campaign)
        for target in (dict(kind='leader', campaign='imperial_campaign', faction='england', character='Robin'),
                       dict(kind='general', campaign='imperial_campaign', faction='england', character='Spy'),
                       dict(kind='heir', campaign='imperial_campaign', faction='england', character='Missing'),
                       dict(kind='leader')):
            with self.subTest(target=target), self.assertRaises(armunit.InstallError):
                armunit.plan_install(mod, self.request(character_target=target), facts_of=facts)

    def test_character_picker_lists_ranks_and_lines(self):
        self.characters()
        rows = armunit.character_targets(Mod(self.root))
        chars = rows[0]['factions'][0]['characters']
        self.assertEqual([c['name'] for c in chars], ['William', 'Henry', 'Robin'])
        self.assertEqual(chars[0]['rank'], 'leader')
        self.assertGreater(chars[0]['line'], 0)

    def test_new_unit_tier_is_assigned_to_duplicate(self):
        req = dict(choice='new', unit='Guard', new_type='New Guard', entry='fresh',
                   assign_to='armour_ug_models#3')
        p = armunit.plan_install(Mod(self.root), req)
        self.assertTrue(armunit.payload(p)['ok'], armunit.payload(p))
        result = armunit.apply_install(lambda _: Mod(self.root), 'mod', req)
        units = Mod(self.root).edu.by_type()
        self.assertEqual(units['New Guard'].armour_ug_models, ['old','old_t1','fresh'])
        self.assertEqual(units['Guard'].armour_ug_models, ['old','old_t1'])
        for rec in reversed(result['records']):
            undo(rec['id'])
        self.assertNotIn('New Guard', Mod(self.root).edu.by_type())

    def test_new_unit_has_its_name_in_the_compiled_text(self):
        # the game reads export_units.txt.strings.bin, not the .txt beside it
        made = self.root / 'data/text/export_units.txt.strings.bin'
        (self.root / 'data/text/export_units.txt').write_text('\u00ac\n{guard}Guard\n', encoding='utf-16')
        cleaner.refresh_strings_bin(self.root)
        was = made.read_bytes()
        result = armunit.apply_install(lambda _: Mod(self.root), 'mod', dict(
            choice='new', unit='Guard', new_type='New Guard', new_name='New Guard', entry='fresh',
            assign_to='armour_ug_models#3'))
        self.assertIn('New Guard', stringsbin.read(made).values)
        for rec in reversed(result['records']):
            undo(rec['id'])
        self.assertEqual(made.read_bytes(), was)

    def test_baked_entry_and_character_are_separate_undoable_steps(self):
        path = self.characters()
        before = path.read_bytes()
        bake = Path(self.tmp.name) / 'bake'
        bake.mkdir()
        (bake / 'baked.mesh').write_bytes(b'fixture')
        req = dict(choice='skip', name='baked', clone_from='old', bake_folder=str(bake), stem='baked',
                   character_target=dict(kind='leader', campaign='imperial_campaign', faction='england', character='William'))
        facts = lambda campaign: SimpleNamespace(mod=Mod(self.root), campaign=campaign)
        planned = armunit.plan_install(Mod(self.root), req, facts_of=facts)
        self.assertTrue(armunit.payload(planned)['ok'], armunit.payload(planned))
        self.assertEqual([s['kind'] for s in planned['steps']], ['bmdb','character'])
        result = armunit.apply_install(lambda _: Mod(self.root), 'mod', req, facts_of=facts)
        self.assertEqual(len(result['records']), 2)
        self.assertIn('baked', Mod(self.root).modeldb.by_name())
        self.assertIn('battle_model baked', path.read_text(encoding='latin-1'))
        undo(result['records'][1]['id'])
        self.assertEqual(path.read_bytes(), before)
        self.assertIn('baked', Mod(self.root).modeldb.by_name())
        undo(result['records'][0]['id'])
        self.assertNotIn('baked', Mod(self.root).modeldb.by_name())

    # 2026-12-04: models that are not in the EDU - a faction's generals and
    # captains (descr_character.txt) and mounts (descr_mount.txt)
    def descr_character(self):
        path = self.root / "data/descr_character.txt"
        path.write_bytes((
            "type named character\r\nactions moving_normal\r\n"
            "faction england\r\nstrat_model default\r\nbattle_model old ; keep me\r\n"
            "type general\r\nactions moving_normal\r\n"
            "faction scotland, england\r\nstrat_model captain\r\nbattle_model old\r\n").encode("latin-1"))
        return path

    def mounts(self):
        path = self.root / "data/descr_mount.txt"
        path.write_bytes(b"type             test horse\r\nclass            horse\r\nmodel            Fresh ; note\r\n"
                         b"radius 1\r\n\r\ntype             other\r\nclass            horse\r\nmodel            old\r\n")
        with open(self.root / "data/export_descr_unit.txt", "a", encoding="latin-1") as f:
            f.write("\ntype Riders\ndictionary riders\ncategory cavalry\nclass light\n"
                    "soldier old, 20, 0, 1\nmount test horse\nownership england\n")
        return path

    def test_rows_list_characters_and_mounts(self):
        self.descr_character(); self.characters(); self.mounts()
        mod = Mod(self.root)
        rows = armtargets.character_rows(mod)
        kinds = {(r["faction"], r["kind"], r["who"]): r for r in rows}
        self.assertEqual(kinds[("england", "general", "")]["entry"], "old")
        self.assertEqual(kinds[("england", "captain", "")]["shared"], ["scotland"])
        self.assertEqual(kinds[("england", "leader", "William")]["entry"], "old")
        self.assertEqual(armtargets.mount_rows(mod)[0], {"mount": "test horse", "class": "horse", "entry": "fresh"})
        cat = armory.catalogue(mod)
        self.assertTrue(any(r["kind"] == "captain" for r in cat["characters"]))
        self.assertEqual([m["mount"] for m in cat["mounts"]], ["test horse", "other"])

    def test_faction_general_and_captain_targets_plan_apply_undo(self):
        path = self.descr_character()
        before = path.read_bytes()
        for kind, warned in (("general", False), ("captain", True)):
            with self.subTest(kind=kind):
                req = self.request(faction_character_target=dict(faction="england", kind=kind))
                planned = armunit.plan_install(Mod(self.root), req)
                shown = armunit.payload(planned)
                self.assertTrue(shown["ok"], shown)
                self.assertEqual(shown["steps"][-1]["kind"], "faction_character")
                self.assertEqual(bool(shown["steps"][-1]["warnings"]), warned)
                result = armunit.apply_install(lambda _: Mod(self.root), "mod", req)
                text = path.read_bytes().decode("latin-1")
                if kind == "general":
                    self.assertIn("battle_model fresh ; keep me\r\n", text)
                else:
                    self.assertTrue(text.endswith("battle_model fresh\r\n"))
                for rec in reversed(result["records"]):
                    undo(rec["id"])
                self.assertEqual(path.read_bytes(), before)

    def test_faction_character_target_already_wearing_it_does_not_block(self):
        # 2026-12-14 (report R-20261212-DB9491): generals already on the entry
        # showed a red "nothing to change" and Write into the mod wrote nothing
        path = self.descr_character()
        before = path.read_bytes()
        req = dict(self.request(), entry="old", faction_character_target=dict(faction="england", kind="general"))
        shown = armunit.payload(armunit.plan_install(Mod(self.root), req))
        self.assertTrue(shown["ok"], shown)
        step = shown["steps"][-1]
        self.assertEqual(step["kind"], "faction_character")
        self.assertFalse(step["errors"])
        self.assertTrue(any("old" in ln for ln in step["lines"]), step)
        result = armunit.apply_install(lambda _: Mod(self.root), "mod", req)   # no refusal
        self.assertEqual(path.read_bytes(), before, "descr_character.txt is left as it is")
        for rec in reversed(result["records"]):
            undo(rec["id"])

    def test_faction_character_target_without_a_line_is_an_error(self):
        self.descr_character()
        planned = armunit.plan_install(Mod(self.root), self.request(
            faction_character_target=dict(faction="france", kind="general")))
        self.assertFalse(armunit.payload(planned)["ok"])

    def test_mount_repoint_and_new_plan_apply_undo(self):
        path = self.mounts()
        before = path.read_bytes()
        req = dict(self.request(), entry="old_t1", mount_target=dict(mount="test horse", action="repoint"))
        planned = armunit.plan_install(Mod(self.root), req)
        shown = armunit.payload(planned)
        self.assertTrue(shown["ok"], shown)
        self.assertIn("Riders", shown["steps"][-1]["warnings"][0])
        result = armunit.apply_install(lambda _: Mod(self.root), "mod", req)
        self.assertEqual(Mod(self.root).mounts["test horse"], "old_t1")
        self.assertIn(b"model            old_t1 ; note\r\nradius 1", path.read_bytes())
        self.assertEqual(Mod(self.root).mounts["other"], "old")
        for rec in reversed(result["records"]):
            undo(rec["id"])
        self.assertEqual(path.read_bytes(), before)

        req = dict(self.request(), entry="old_t1", mount_target=dict(mount="test horse", action="new", new_name="war horse"))
        result = armunit.apply_install(lambda _: Mod(self.root), "mod", req)
        mounts = Mod(self.root).mounts
        self.assertEqual((mounts["test horse"], mounts["war horse"]), ("fresh", "old_t1"))
        for rec in reversed(result["records"]):
            undo(rec["id"])
        self.assertEqual(path.read_bytes(), before)

        for bad in (dict(mount="nope", action="repoint"),
                    dict(mount="test horse", action="new", new_name="Other"),
                    dict(mount="test horse", action="new", new_name="")):
            with self.subTest(bad=bad):
                self.assertFalse(armunit.payload(armunit.plan_install(
                    Mod(self.root), dict(self.request(), entry="old_t1", mount_target=bad)))["ok"])


if __name__ == "__main__":
    unittest.main()
