"""Cloning a faction: the nine files, against the real mods, writing nothing.

Run:  python -m tests.test_factionclone

Every cloner is measured on the mod's own bytes and the result is thrown away -
the plan is computed but never applied, so this reads the mods and leaves them
exactly as it found them.

The four things worth proving, because each one was a real bug first:

* **every cloner actually fires.** Three of the nine silently did nothing until
  the CRLF handling went in: the game files are CRLF, ``$`` sits after the
  carriage return, and a pattern ending ``[ \\t]*$`` therefore never reaches the
  end of a line. A cloner that changes nothing and reports no error is the worst
  failure this module could have, so the test asserts a non-zero count per file
  rather than merely "it did not crash".
* **the line endings survive.** The two cloners that *did* fire ate the ``\\r``
  and left the file half CRLF and half LF.
* **the clone is bounded.** ``descr_names.txt`` once cloned 10,000 lines - every
  faction from the donor to the end of the file - because the section-end
  pattern never matched. So the added line count is compared against the
  donor's own section, not just checked for being positive.
* **nothing else moves.** Removing the clone's own added lines has to give back
  the original file, character for character. That is the strongest statement
  available here and it catches any cloner that edits a line it should only
  have read.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests._realmod import pick                                    # noqa: E402
from unittransfer import factionclone as fc                        # noqa: E402
from unittransfer import factions as fa                            # noqa: E402
from unittransfer import keyblock as kb                            # noqa: E402
from unittransfer.mod import Mod                                   # noqa: E402

ok = []

#: which cloner each file gets, so the test can judge it by the right rule
JOB_HOW = {j.rel: j.how for j in fc.JOBS}


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")
    return bool(cond)


root = pick("Third_Age_Reforged", "Divide_and_Conquer_EUR",
            need="unit_models/battle_models.modeldb")
mod = Mod(root)
print(f"=== {mod.name} ===")

roster = fa.parse_file(fa.path_for(mod))
slots = [fa.slot_of(r.name) for r in roster.records]
# a donor the mod really leans on, so the counts are worth reading
DONOR = next((s for s in ("sicily", "milan", "england", "france") if s in slots),
             next(s for s in slots if s != "slave"))
NEW = "tk_clone_probe"
check(f"picked a donor that is in the roster ({DONOR})", DONOR in slots)
check(f"the probe name is not already taken ({NEW})", NEW not in slots)


# ---------------------------------------------------------------------------
# the plan over the real mod

# a mod holding all of the engine's faction slots cannot take a clone. That is
# checked, and the rest then runs as an M2EX mod, which has no such ceiling
full = len(roster.records) >= fa.FACTION_LIMIT
if full:
    mod.m2ex = False
    check("a full roster refuses a clone",
          bool(fc.plan(mod, {"source": DONOR, "new": NEW}).errors))
    mod.m2ex = True
    print(f"     {len(slots)} factions: the rest runs as if marked M2EX")

plan = fc.plan(mod, {"source": DONOR, "new": NEW})
check("the plan has no errors", not plan.errors)
check("the plan would write something", plan.touched())

written = {e.rel: e for e in plan.written()}
print(f"  {len(written)} file(s) planned, "
      f"{sum(a.files for a in plan.assets)} art file(s)")

# the roster is the one file that is not optional
check("the roster is always written", fa.REL in written)

for edit in plan.edits:
    if edit.skipped and "no such file" in edit.skipped:
        print(f"  [--] {edit.rel}: not in this mod")
        continue
    check(f"{edit.rel}: cloned {edit.count} time(s), not silently zero",
          edit.count > 0 and bool(edit.text or edit.data))


# ---------------------------------------------------------------------------
# line endings, and that nothing but the clone moved

for rel, edit in written.items():
    path = Path(mod.data) / rel
    if edit.data:
        # 91: a sprite sheet, bytes not text - every sprite where it was, and
        # one more, the new faction's shield
        from unittransfer import spritesheet as ss
        was, now = ss.parse(path.read_bytes()), ss.parse(edit.data)
        check(f"{rel}: every sprite kept its position, and one was added "
              f"({now.names()[-1]})", now.names()[:-1] == was.names()
              and now.names()[-1].endswith("_" + NEW.upper()))
        continue
    before = kb.read_text(path, edit.encoding)
    after = edit.text
    if rel.endswith(".modeldb"):
        # rebuilt by its own writer; the line-ending rules below do not apply
        check(f"{rel}: grew rather than shrank", len(after) > len(before))
        continue
    want = kb.newline_of(before)
    other = "\n" if want == "\r\n" else "\r\n"
    # count the endings the file did NOT use before, and after
    was = before.count(other) - (before.count("\r\n") if other == "\n" else 0)
    now = after.count(other) - (after.count("\r\n") if other == "\n" else 0)
    check(f"{rel}: no line ending changed kind ({was} odd ones before, {now} after)",
          now <= was)

    # Two shapes of clone, and they have to be judged differently.
    #
    # Most files gain WHOLE LINES and no existing line may move - take the new
    # ones out and the original comes back exactly.
    #
    # `ownership` and `descr_character`'s `faction` are the exception by design:
    # the block underneath is shared by everyone named on the line, so the clone
    # JOINS the line. There the rule is that every rewritten line is the old one
    # with nothing but the clone appended - no faction dropped, none reordered.
    import difflib
    b, a = before.split(want), after.split(want)
    ops = difflib.SequenceMatcher(None, b, a, autojunk=False).get_opcodes()
    how = JOB_HOW.get(rel)
    joins = how in ("list", "braced_list")
    lost = [o for o in ops if o[0] == "delete"]
    edited = [o for o in ops if o[0] == "replace"]
    if how == "braced_list":
        # `requires factions { sicily, }` gains the clone INSIDE the braces, so
        # the test is the reverse operation: take the clone back out and the line
        # has to be the one that was there, character for character. That also
        # pins the trailing-comma style, which the two real files disagree on.
        bad = []
        for _, i1, i2, j1, j2 in edited:
            for old, mew in zip(b[i1:i2], a[j1:j2]):
                if not any(mew.replace(form, "", 1) == old
                           for form in (", " + NEW, " " + NEW + ",")):
                    bad.append(old)
        check(f"{rel}: {sum(o[2] - o[1] for o in edited)} clause(s) joined, each "
              f"the old line with `{NEW}` slipped into the braces",
              not lost and not bad and edited)
        continue
    if not joins:
        kept = [ln for tag, i1, i2, _, _ in ops if tag == "equal" for ln in b[i1:i2]]
        check(f"{rel}: only added lines - nothing removed or rewritten "
              f"({len(a) - len(b)} added)", not lost and not edited and kept == b)
        continue
    bad = []
    for _, i1, i2, j1, j2 in edited:
        for old, mew in zip(b[i1:i2], a[j1:j2]):
            # drop the keyword before reading the list, or the first faction
            # comes back as "ownership         sicily"
            # (an EDU `era 0 poland` line has its number to drop as well)
            drop = 2 if mew.split(None, 1)[0].lower() == "era" else 1
            value = mew.split(";")[0].split(None, drop)[drop]
            names = [t.strip().lower() for t in value.split(",")]
            # the cloner's own rule: the tight `a,b` form only when the line
            # itself demonstrates it, since a one-name line has no style to copy
            value_before = old.split(";")[0].split(None, drop)[drop]
            sep = "," if ("," in value_before and ", " not in value_before) else ", "
            if mew != old.rstrip() + sep + NEW \
                    or names[-1] != NEW or DONOR not in names:
                bad.append(old)
    check(f"{rel}: {sum(o[2] - o[1] for o in edited)} line(s) joined, each the "
          f"old line plus `{NEW}` and nothing else", not lost and not bad)


# ---------------------------------------------------------------------------
# the clone is bounded: descr_names copies one section, not the rest of the file

names_rel = "descr_names.txt"
if names_rel in written:
    path = Path(mod.data) / names_rel
    text = kb.to_newline(kb.read_text(path, fc.ENCODING), "\n")
    after = kb.to_newline(written[names_rel].text, "\n")
    grew = len(after.splitlines()) - len(text.splitlines())
    head = f"faction: {DONOR}"
    if head in text:
        own = text.split(head, 1)[1].split("faction:")[0].count("\n")
        check(f"{names_rel}: added {grew} lines, which is the donor's own "
              f"section ({own}) and not the rest of the file", abs(grew - own) <= 2)


# ---------------------------------------------------------------------------
# the modeldb stays parseable, and the clone really got skins

if "unit_models/battle_models.modeldb" in written:
    from unittransfer import modeldb as mdb
    db = mdb.parse_text(written["unit_models/battle_models.modeldb"].text)
    have = [e for e in db.entries
            if any(t.faction.lower() == NEW for t in e.main_textures)]
    donor = [e for e in db.entries
             if any(t.faction.lower() == DONOR for t in e.main_textures)]
    check(f"the modeldb still parses after the clone ({len(db.entries)} entries)",
          len(db.entries) > 100)
    check(f"the clone has a skin in every entry the donor does "
          f"({len(have)} vs {len(donor)})", len(have) == len(donor) and have)
    # and the skin it got is the donor's, not whichever record came first
    same = 0
    for e in have:
        by = {t.faction.lower(): t for t in e.main_textures}
        if by[NEW].texture == by[DONOR].texture:
            same += 1
    check(f"every cloned skin points at the donor's own texture ({same}/{len(have)})",
          same == len(have))


# ---------------------------------------------------------------------------
# the text keys: the whole EMT_ family, not just the bare name

exp_rel = "text/expanded.txt"
if exp_rel in written:
    added = written[exp_rel].count
    check(f"{exp_rel}: cloned the whole key family, not just the name "
          f"({added} keys)", added > 5)
    body = written[exp_rel].text
    check(f"{exp_rel}: the faction's own name key is there",
          "{" + NEW.upper() + "}" in body)
    check(f"{exp_rel}: an EMT_ key came with it",
          f"EMT_{NEW.upper()}_" in body)


# ---------------------------------------------------------------------------
# what it refuses, which is as much of the contract as what it writes

for body, why in (
        ({"source": DONOR, "new": DONOR}, "cloning onto itself"),
        ({"source": DONOR, "new": slots[0]}, "a name already in the roster"),
        ({"source": DONOR, "new": "Not A Slot"}, "spaces and capitals"),
        ({"source": DONOR, "new": "9lives"}, "starting with a digit"),
        ({"source": DONOR, "new": ""}, "an empty name"),
        ({"source": "no_such_faction", "new": NEW}, "a donor that does not exist")):
    p = fc.plan(mod, body)
    check(f"refuses {why}", bool(p.errors) and not p.touched())

# the donor's slot must never be confused with a longer one containing it
check("a slot is matched whole, so `sicily` never matches `sicily_clone`",
      fc.clone_list_lines("ownership sicily_clone\n", "sicily", "x", "ownership")[1] == 0)
edu = ("type x\nownership        sicily, milan\nera 0            sicily, milan\n"
       "era 1\t\tsicily\nera 2            milan\n")
got, n = fc.clone_list_lines(edu, "sicily", "naples", ("ownership", "era"))
check("the EDU's `era <n>` lines are joined as `ownership` is, and an era the "
      "donor is not in is left alone (Mylae's era fix)",
      n == 3 and "era 0            sicily, milan, naples\n" in got
      and "era 1\t\tsicily, naples\n" in got and "era 2            milan\n" in got)
check("`era` with no number is not an era line",
      fc.clone_list_lines("era sicily\n", "sicily", "x", ("ownership", "era"))[1] == 0)
check("...but it IS matched inside a text key, where `_` separates words",
      fc.clone_expanded("{EMT_SICILY_SPY}\tSpy\n", "sicily", "x")[1] == 1)

# a re-run must not double anything
again = fc.plan(mod, {"source": DONOR, "new": NEW})
check("planning twice gives the same answer (nothing is stateful)",
      [e.count for e in again.edits] == [e.count for e in plan.edits])

check("the campaign gap is reported rather than guessed at",
      any("descr_strat" in n for n in plan.notes))

# The EDB clauses are what let a faction build and recruit, so a clone that
# misses them is a faction that can do neither - worth its own check rather than
# being one row among thirteen.
edb = written.get("export_descr_buildings.txt")
if edb:
    check(f"the clone joined the donor's `requires factions` clauses "
          f"({edb.count})", edb.count > 0)
    check("and every one of them still names the donor too",
          edb.text.count("{ " + DONOR + ", " + NEW) + edb.text.count(DONOR + ", " + NEW)
          >= edb.count)

# What is NOT cloned has to be named, or it is a silent gap rather than a
# reported one - the whole difference this module claims to make.
check(f"the files that name the donor as a judgement are listed "
      f"({len(plan.review)})",
      all(set(r) == {"rel", "hits"} and r["hits"] > 0 for r in plan.review))
check("none of them is a file the cloner also writes",
      not ({r["rel"] for r in plan.review} & set(written)))
if plan.review:
    # The division of labour: `review` carries the files, a note explains why
    # they are left out. The note must NOT re-list them - the dialog draws both
    # and saying it twice reads as noise.
    check("a note explains why they are left out",
          any("decision rather than a list" in n for n in plan.notes))
    check("...without re-listing what `review` already carries",
          not any(r["rel"] in n for n in plan.notes for r in plan.review))

# ---------------------------------------------------------------------------
# 42 - the art the clone does NOT get, and whether the report is honest
#
# A beta user reported a clone coming out with no faction symbols. The copier is
# not at fault and that was measured: `_asset_hits` finds every symbol file in
# every folder for all 31 Divide and Conquer slots. The clone simply gets what
# the donor has, and the donor does not always have one - so what was missing
# was not a copy, it was a sentence.
#
# The strongest thing this suite can say about that sentence is that it is
# EXACT: a place is reported empty if and only if nothing landed in it. Both
# directions are checked, because either one failing on its own is worse than
# no report at all - a false gap sends a person off to draw art they already
# have, and a missed gap is the bug the report exists to end.

gaps = plan.art
places = {pl.rel: pl for pl in fc.ART_PLACES}
check(f"every gap names a place the module knows ({len(gaps)} of {len(places)})",
      all(g["rel"] in places for g in gaps))
check("every gap carries one of the four reasons, and a sentence saying it",
      all(g["reason"] in ("donor", "exists", "rival", "absent") and g["what"]
          for g in gaps))

# the two directions
landed = {pl.rel for pl in fc.ART_PLACES
          for a in plan.assets if a.dst == pl.rel or a.dst.startswith(pl.rel + "/")}
check("no place is reported empty that the clone actually got art in",
      not ({g["rel"] for g in gaps} & landed))
check("no place the clone got nothing in is left unreported",
      not ({pl.rel for pl in fc.ART_PLACES} - landed - {g["rel"] for g in gaps}))

# the reason has to be a fact about the mod, not a guess
for g in gaps:
    base = Path(mod.data) / g["rel"]
    if g["reason"] == "absent":
        check(f"{g['rel']}: reported absent, and really is not in this mod",
              not base.is_dir())
    elif g["reason"] == "donor":
        hits = [x for x in (base.iterdir() if base.is_dir() else [])
                if re.search(fc._key_tok(DONOR), x.name, re.I)]
        check(f"{g['rel']}: reported as the donor having none, and `{DONOR}` "
              f"really has none there", base.is_dir() and not hits)

if gaps:
    # Same division of labour as `review` above: the rows carry the places and
    # the reasons, the warning is the headline. It must NOT re-list the labels.
    warn = [w for w in plan.warnings if "places a faction's art" in w]
    check("one warning is the headline for all of them", len(warn) == 1)
    check("...without re-listing what the rows already carry",
          not any(g["label"] in warn[0] for g in gaps))
    check("the warning names the new faction, since that is what will be blank",
          NEW in warn[0])
else:
    print(f"  [--] {DONOR} has art in all {len(places)} places in this mod")

# The old whole-scan warning is not the answer and this says why: it fires only
# when the scan comes back completely empty, which on a real mod it never does.
check("the whole-scan warning did not fire, because banners and unit cards "
      "are always found - which is the hole 42 filled",
      bool(plan.assets))

# the plan's payload is what the dialog draws, so the rows have to reach it
check("the gaps reach the dialog's payload under `art_gaps`",
      plan.payload().get("art_gaps") == gaps)


# the review scan is cached, so the dialog re-planning on every keystroke does
# not re-read a dozen multi-megabyte files each time
first = fc.review_mentions(mod, DONOR)
check("the review scan is cached rather than repeated",
      fc.review_mentions(mod, DONOR) is first)

# ---------------------------------------------------------------------------
print("\n91c: the two campaign files the clone used to leave to the modder")
WIN = ("scripts\nhold_regions\ntake_regions 180\n\n"
       "sicily\nhold_regions Anorien_Province Umbar_Province ; the capital\ntake_regions 50\n"
       "outlive england spain\nshort_campaign hold_regions Anorien_Province\ntake_regions 35\n\n"
       "milan\nhold_regions Kings-Land_Province\ntake_regions 50\n")
out, n = fc.clone_win_conditions(WIN, "sicily", "arnor")
blk = out.split("\n\n")
arnor = next(b for b in blk if b.startswith("arnor"))
check("victory conditions: the donor's block, under the new name, after the donor's",
      n == 1 and out.index("\nsicily") < out.index("\narnor") < out.index("\nmilan"))
check("  its hold_regions left empty, both of them: those provinces are the donor's",
      "hold_regions\n" in arnor + "\n" and "Anorien" not in arnor
      and "short_campaign hold_regions\n" in arnor + "\n")
check("  take_regions and outlive copied as they are",
      "take_regions 50" in arnor and "outlive england spain" in arnor
      and "take_regions 35" in arnor)
check("  every other block byte for byte", out.replace("\n" + arnor + "\n", "", 1) == WIN)
check("  a second clone of the same name adds nothing",
      fc.clone_win_conditions(out, "sicily", "arnor") == (out, 0))
check("  a donor with no block adds nothing",
      fc.clone_win_conditions(WIN, "gondor", "arnor") == (WIN, 0))

DESC = ("\ufeff\u00ac campaign descriptions\n"
        "{IMPERIAL_CAMPAIGN_SICILY_TITLE}Gondor\n"
        "{IMPERIAL_CAMPAIGN_SICILY_DESCR}Leader: Denethor\\n\\nThe south.\n"
        "{FELLOWSHIP_CAMPAIGN_SICILY_TITLE}Gondor\n"
        "{IMPERIAL_CAMPAIGN_MILAN_TITLE}Rohan\n")
out, n = fc.clone_campaign_descriptions(DESC, "sicily", "arnor", "Arnor")
check("campaign descriptions: a title and description for each campaign the donor has",
      n == 3 and "{IMPERIAL_CAMPAIGN_ARNOR_TITLE}Arnor" in out
      and "{FELLOWSHIP_CAMPAIGN_ARNOR_TITLE}Arnor" in out)
check("  the title is the clone's name, the description the donor's text to start from",
      "{IMPERIAL_CAMPAIGN_ARNOR_DESCR}Leader: Denethor\\n\\nThe south." in out)
check("  and the donor's own keys are untouched",
      out.startswith(DESC.rstrip("\n")))
check("  with no name given, the title is the donor's",
      "{IMPERIAL_CAMPAIGN_ARNOR_TITLE}Gondor" in fc.clone_campaign_descriptions(
          DESC, "sicily", "arnor")[0])

jobs = fc.campaign_jobs(mod)
wins = [j for j in jobs if j.how == "wincond"]
check(f"{mod.name}: a victory-conditions job for each campaign that has the file ({len(wins)})",
      wins and all((Path(mod.data) / j.rel).is_file() for j in wins))
p91 = fc.plan(mod, {"source": DONOR, "new": NEW, "label": "Probe"})
w91 = {e.rel: e for e in p91.written()}
check(f"  the real plan writes them: {sorted(r for r in w91 if 'win_cond' in r or 'campaign_desc' in r)}",
      any(r.endswith("descr_win_conditions.txt") for r in w91)
      and "text/campaign_descriptions.txt" in w91)
check("  and says what it left for the modder: the provinces, the text",
      any("hold_regions list was left empty" in x for x in p91.notes)
      and any("yours to rewrite" in x for x in p91.notes))
check("  descr_win_conditions.txt is no longer only reported for review",
      "descr_win_conditions.txt" not in fc.REVIEW_FILES)

# written for real, on a copy holding the roster and the two campaign files,
# with a config of its own so the undo log is not the user's
import shutil as _sh
from tests import _tmp
from unittransfer import config as _cfg, stringsbin as _sb, transfer as _tr
_c = Path(_tmp.mkdtemp(prefix="ut_cfg91c_"))
_cfg.CONFIG_DIR = _c; _cfg.BACKUP_DIR = _c / "backups"
_cfg.SETTINGS_PATH = _c / "settings.json"; _cfg.LOG_PATH = _c / "transfers.json"
w91 = Path(_tmp.mkdtemp(prefix="ut_fc91c_")) / "Probe"
for rel in [fa.REL, "text/campaign_descriptions.txt", "text/campaign_descriptions.txt.strings.bin"] + [
        j.rel for j in wins] + [j.rel.replace("descr_win_conditions.txt", "descr_strat.txt")
                                for j in wins]:
    (w91 / "data" / rel).parent.mkdir(parents=True, exist_ok=True)
    if (Path(mod.data) / rel).is_file():
        _sh.copy2(Path(mod.data) / rel, w91 / "data" / rel)
m91 = Mod(w91)
if full:
    m91.m2ex = True
p91 = fc.plan(m91, {"source": DONOR, "new": NEW, "label": "Probe", "art": False})
before = {j.rel: (w91 / "data" / j.rel).read_bytes() for j in wins}
res = fc.apply(p91)
cd = _sb.read(w91 / "data" / "text" / "campaign_descriptions.txt.strings.bin")
check("applied: the compiled descriptions hold the new title, so the game reads it",
      any(t.endswith(f"_{NEW.upper()}_TITLE") and v == "Probe" for t, v in cd.rows()))
check("  and every campaign's victory conditions has the new block",
      all(f"\n{NEW}\n" in kb.read_text(w91 / "data" / j.rel, fc.ENCODING).replace("\r\n", "\n")
          for j in wins))
_tr.undo(res["id"])
check("  one Undo puts every one of them back byte for byte",
      all((w91 / "data" / r).read_bytes() == b for r, b in before.items()))
_sh.rmtree(w91.parent, ignore_errors=True); _sh.rmtree(_c, ignore_errors=True)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
