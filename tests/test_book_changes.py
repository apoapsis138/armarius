"""Tests for book and rule change warnings, backups, and work under way."""

from __future__ import annotations

import json

from ars_magica_manager import saga_content as sc
from ars_magica_manager import seasons, storage
from ars_magica_manager.models import (
    Ability,
    Book,
    Character,
    Characteristics,
    KnownSpell,
    Saga,
    SeasonPlan,
    Spell,
    VirtueFlawInstance,
    XpAllocation,
)
from ars_magica_manager.rules import activities, xp
from ars_magica_manager.rules import options as rule_options
from ars_magica_manager.rules.season_work import transforming


def _copy_lab_text_setup() -> tuple[Saga, Character, Book]:
    """A magus able to cast Copy by Magic on a Lab Text, with Finesse below
    the flawless threshold so Hazardous Laboratory Texts changes the outcome."""
    spells = [
        Spell(
            id=f"sp_{i}",
            name=name,
            technique="Rego",
            form="Animal",
            level=10,
        )
        for i, name in enumerate(transforming.tb.COPY_SPELLS)
    ]
    magus = Character(
        id="m1",
        name="Leandro",
        type="magus",
        characteristics=Characteristics(perception=1),
        virtues_flaws=[
            VirtueFlawInstance("vf_the_gift"),
            VirtueFlawInstance("vf_hermetic_magus"),
        ],
        abilities=[
            Ability("Latin", xp=xp.ability_xp(5)),
            Ability("Finesse", xp=xp.ability_xp(2)),
        ],
        spells_known=[KnownSpell(spell_id=s.id) for s in spells],
    )
    lab_text = Book(
        id="lt1",
        name="Lab Text of Pilum of Fire",
        type="Lab Text",
        owner_kind="character",
        owner_id="m1",
        spell_name="Pilum of Fire",
        level=20,
    )
    saga = Saga(
        id="saga_work",
        name="Work Saga",
        current_year=1223,
        current_season="Spring",
        books_in_play=["DE", "TME"],
        rule_options=rule_options.picked({}, rule_options.HAZARDOUS_LAB_TEXTS),
        characters=[magus],
        books=[lab_text],
        spells=spells,
    )
    return saga, magus, lab_text


def test_planned_season_keeps_its_rule_when_turned_off_disabled_or_clashed():
    saga, magus, lab_text = _copy_lab_text_setup()
    plan = SeasonPlan(
        character_id=magus.id,
        year=1223,
        season="Spring",
        activity=transforming.COPY_BY_MAGIC,
        book_id=lab_text.id,
        allocations=[XpAllocation("ability:Finesse", 2)],
    )
    seasons.set_plan(saga, plan)
    assert plan.rules_applied == [rule_options.HAZARDOUS_LAB_TEXTS]

    # Turn Hazardous off and No magical copying on: the plan keeps Hazardous
    # and is not blocked by No magical copying.
    saga.rule_options = rule_options.picked(
        saga.rule_options, rule_options.NO_MAGICAL_LAB_TEXTS
    )
    assert activities.problems(magus, plan, saga) == []
    out = activities.outcome(magus, plan, saga)
    assert any("Hazardous Laboratory Texts" in note for note in out.notes)

    # Now put both on (an undecided clash) AND disable TME: still finishes
    # under Hazardous, with no "Not applied" clash line.
    saga.rule_options = {
        rule_options.HAZARDOUS_LAB_TEXTS: True,
        rule_options.NO_MAGICAL_LAB_TEXTS: True,
    }
    sc.set_book_states(saga, {"TME": sc.OUT_OF_PLAY})
    out_clashed = activities.outcome(magus, plan, saga)
    assert any("Hazardous Laboratory Texts" in note for note in out_clashed.notes)
    assert not any("Not applied:" in note for note in out_clashed.notes)

    # Editing the plan while its rule is off keeps the rule it began with.
    edited = SeasonPlan(
        character_id=magus.id,
        year=1223,
        season="Spring",
        activity=transforming.COPY_BY_MAGIC,
        book_id=lab_text.id,
        details="Edited note",
    )
    seasons.set_plan(saga, edited)
    assert edited.rules_applied == [rule_options.HAZARDOUS_LAB_TEXTS]

    # Save / load round-trip preserves rules_applied.
    storage.save_saga(saga)
    reloaded = storage.load_saga(saga.id)
    assert reloaded.season_plans[0].rules_applied == [rule_options.HAZARDOUS_LAB_TEXTS]


def test_old_plan_without_rules_applied_reads_rule_in_force():
    saga, magus, lab_text = _copy_lab_text_setup()
    # A plan saved before this feature has rules_applied=None.
    old_plan = SeasonPlan(
        character_id=magus.id,
        year=1223,
        season="Spring",
        activity=transforming.COPY_BY_MAGIC,
        book_id=lab_text.id,
    )
    assert old_plan.rules_applied is None
    saga.season_plans.append(old_plan)

    saga.rule_options = rule_options.turned_off(
        saga.rule_options, rule_options.HAZARDOUS_LAB_TEXTS
    )
    out = activities.outcome(magus, old_plan, saga)
    assert not any("Hazardous Laboratory Texts" in note for note in out.notes)


def test_planned_book_writing_keeps_extended_quality_and_past_season_unchanged():
    author = Character(
        id="a1",
        name="Adelheid",
        type="companion",
        characteristics=Characteristics(communication=2),
        abilities=[
            Ability("Latin", xp=xp.ability_xp(5)),
            Ability("Artes Liberales", xp=xp.ability_xp(4)),
        ],
    )
    saga = Saga(
        id="saga_cov",
        name="Cov Saga",
        current_year=1223,
        current_season="Spring",
        books_in_play=["DE", "Covenants"],
        rule_options=rule_options.picked({}, rule_options.EXTENDED_BOOK_QUALITY),
        characters=[author],
    )
    plan = SeasonPlan(
        character_id=author.id,
        year=1223,
        season="Spring",
        activity="write_tractatus",
        allocations=[XpAllocation("ability:Artes Liberales")],
    )
    seasons.set_plan(saga, plan)
    assert plan.rules_applied == [rule_options.EXTENDED_BOOK_QUALITY]

    author.abilities.append(Ability("Magic Theory", xp=xp.ability_xp(4)))
    plan_mt = SeasonPlan(
        character_id=author.id,
        year=1223,
        season="Spring",
        activity="write_tractatus",
        allocations=[XpAllocation("ability:Magic Theory")],
    )
    seasons.set_plan(saga, plan_mt)
    sc.set_book_states(saga, {"Covenants": sc.OUT_OF_PLAY})
    out = activities.outcome(author, plan_mt, saga)
    book_effect = out.effect_of(activities.BookEffect)
    assert book_effect is not None and book_effect.work.made is not None
    # Extended author base for Magic Theory (magical subject): Com 2 + 3 = 5 (DE would be Com 2 + 6 = 8).
    assert book_effect.work.made.quality == 5

    # Advance the season, then toggle the rule back on: the past season's
    # diary entry and book are never worked out again.
    seasons.apply(saga, [out])
    diary_before = list(author.diary)
    book_quality_before = saga.books[-1].quality
    sc.set_book_states(saga, {"Covenants": sc.IN_PLAY})
    saga.rule_options = rule_options.turned_off(
        saga.rule_options, rule_options.EXTENDED_BOOK_QUALITY
    )
    assert author.diary == diary_before
    assert saga.books[-1].quality == book_quality_before


def test_impact_names_holders_and_backs_up_only_on_go_ahead():
    from ars_magica_manager.commands import Act, Confirm, drive
    from ars_magica_manager.forms import saga_content as scf

    # Nothing affected: returns Act, makes no backup.
    empty = Saga(id="saga_empty", name="Empty", books_in_play=["DE", "Covenants"])
    cmd = scf.set_book_state(empty, "Covenants", sc.OUT_OF_PLAY)
    assert isinstance(cmd, Act)
    drive(cmd, lambda _q: None)
    assert sc.book_state(empty, "Covenants") == sc.OUT_OF_PLAY
    assert not storage.rule_change_backup_path(empty.id).exists()

    # Characters holding content from a book leaving play: warns with their names.
    holder = Character(
        id="c1",
        name="Ottokar of Verditius",
        type="magus",
        virtues_flaws=[VirtueFlawInstance("vf_verditius_elder_runes")],
    )
    saga = Saga(
        id="saga_hold",
        name="Hold Saga",
        books_in_play=["DE", "HoH:MC"],
        characters=[holder],
    )
    cmd = scf.set_book_state(saga, "HoH:MC", sc.OUT_OF_PLAY)
    assert isinstance(cmd, Confirm)
    assert cmd.yes_label == "Go ahead"
    assert "Ottokar of Verditius" in cmd.question
    assert "Verditius Elder Runes" in cmd.question
    assert sc.book_state(saga, "HoH:MC") == sc.IN_PLAY
    assert not storage.rule_change_backup_path(saga.id).exists()

    # Go ahead backs up the saga BEFORE changing it, then applies.
    drive(cmd, lambda _q: True)
    assert sc.book_state(saga, "HoH:MC") == sc.OUT_OF_PLAY
    backup = storage.rule_change_backup_path(saga.id)
    assert backup.exists()
    saved_before = json.loads(backup.read_text(encoding="utf-8"))
    assert "HoH:MC" in saved_before["books_in_play"]


def test_impact_names_work_under_way_and_auto_turned_off_rules():
    from ars_magica_manager.commands import Confirm
    from ars_magica_manager.forms import saga_content as scf

    work_saga, magus, lab_text = _copy_lab_text_setup()
    plan = SeasonPlan(
        character_id=magus.id,
        year=1223,
        season="Spring",
        activity=transforming.COPY_BY_MAGIC,
        book_id=lab_text.id,
        allocations=[XpAllocation("ability:Finesse", 2)],
    )
    seasons.set_plan(work_saga, plan)

    toggle_cmd = scf.toggle_rule(work_saga, rule_options.NO_MAGICAL_LAB_TEXTS)
    assert isinstance(toggle_cmd, Confirm)
    assert "Hazardous Laboratory Texts" in toggle_cmd.question
    assert "TME p. 103" in toggle_cmd.question
    assert "Leandro" in toggle_cmd.question
    assert "Copy books by magic" in toggle_cmd.question


def test_impact_names_clashes_starting_and_ending_and_rechecks_if_saga_changed():
    from ars_magica_manager import book_changes
    from ars_magica_manager.commands import Confirm, drive
    from ars_magica_manager.forms import saga_content as scf

    clash_saga = Saga(
        id="saga_clash",
        name="Clash Saga",
        books_in_play=["DE"],
        rule_options={
            rule_options.HAZARDOUS_LAB_TEXTS: True,
            rule_options.NO_MAGICAL_LAB_TEXTS: True,
        },
    )
    start_cmd = scf.set_book_state(clash_saga, "TME", sc.IN_PLAY)
    assert isinstance(start_cmd, Confirm)
    assert "Hazardous Laboratory Texts (TME p. 103)" in start_cmd.question
    assert "No magical copying of Lab Texts (TME p. 104)" in start_cmd.question
    assert "Transforming Mythic Europe's page" in start_cmd.question
    drive(start_cmd, lambda _q: True)
    assert len(rule_options.clashes(clash_saga)) == 1

    end_cmd = scf.toggle_rule(clash_saga, rule_options.HAZARDOUS_LAB_TEXTS)
    assert isinstance(end_cmd, Confirm)
    assert "No magical copying of Lab Texts (TME p. 104)" in end_cmd.question
    assert "clash ends" in end_cmd.question.lower()
    drive(end_cmd, lambda _q: True)
    assert rule_options.clashes(clash_saga) == ()
    assert rule_options.is_on(clash_saga, rule_options.NO_MAGICAL_LAB_TEXTS)

    holder = Character(
        id="c1",
        name="Ottokar of Verditius",
        type="magus",
        virtues_flaws=[VirtueFlawInstance("vf_verditius_elder_runes")],
    )
    recheck_saga = Saga(
        id="saga_recheck",
        name="Recheck Saga",
        books_in_play=["DE", "HoH:MC"],
        characters=[holder],
    )
    recheck_cmd = scf.set_book_state(recheck_saga, "HoH:MC", sc.OUT_OF_PLAY)
    assert isinstance(recheck_cmd, Confirm)
    recheck_saga.characters.append(
        Character(
            id="c2",
            name="Hephaestina",
            type="magus",
            virtues_flaws=[VirtueFlawInstance("vf_verditius_elder_runes")],
        )
    )
    next_step = recheck_cmd.apply()
    assert isinstance(next_step, Confirm)
    assert "Hephaestina" in next_step.question
    assert sc.book_state(recheck_saga, "HoH:MC") == sc.IN_PLAY
    assert book_changes.holders_of(recheck_saga, "HoH:MC")


def test_disabled_and_content_only_book_cards_show_still_held():
    from ars_magica_manager.sheets import saga_content as scs

    holder = Character(
        id="c1",
        name="Ottokar of Verditius",
        type="magus",
        virtues_flaws=[VirtueFlawInstance("vf_verditius_elder_runes")],
    )
    saga = Saga(
        id="saga_card",
        name="Card Saga",
        books_in_play=["DE", "HoH:MC", "Covenants"],
        characters=[holder],
    )
    # In play: no still-held line on card or in Inspector.
    in_play_card = next(c for c in scs.book_cards(saga) if c.book == "HoH:MC")
    assert in_play_card.still_held == ""
    assert "Still held" not in scs.book_text(saga, "HoH:MC")

    # Content only: shows count on card and full breakdown in Inspector.
    sc.set_book_states(saga, {"HoH:MC": sc.CONTENT_ONLY})
    co_card = next(c for c in scs.book_cards(saga) if c.book == "HoH:MC")
    assert co_card.still_held == "Still held by 1 character"
    inspector = scs.book_text(saga, "HoH:MC")
    assert "Still held" in inspector
    assert "Ottokar of Verditius" in inspector
    assert "Verditius Elder Runes" in inspector

    # Disabled: same count on card and full breakdown in Inspector.
    sc.set_book_states(saga, {"HoH:MC": sc.OUT_OF_PLAY, "Covenants": sc.OUT_OF_PLAY})
    off_card = next(c for c in scs.book_cards(saga) if c.book == "HoH:MC")
    assert off_card.still_held == "Still held by 1 character"
    assert "Ottokar of Verditius" in scs.book_text(saga, "HoH:MC")

    # Disabled book with no holders: no still-held line.
    cov_card = next(c for c in scs.book_cards(saga) if c.book == "Covenants")
    assert cov_card.still_held == ""
    assert "Still held" not in scs.book_text(saga, "Covenants")


def test_large_library_and_casting_tablet_plans_keep_their_rules_and_warn():
    from ars_magica_manager.commands import Confirm
    from ars_magica_manager.forms import saga_content as scf
    from ars_magica_manager.models import Covenant

    # Casting Tablet copied by magic uses Hazardous Laboratory Texts.
    saga, magus, lab_text = _copy_lab_text_setup()
    lab_text.type = "Casting Tablet"
    plan = SeasonPlan(
        character_id=magus.id,
        year=1223,
        season="Spring",
        activity=transforming.COPY_BY_MAGIC,
        book_id=lab_text.id,
        allocations=[XpAllocation("ability:Finesse", 2)],
    )
    seasons.set_plan(saga, plan)
    assert plan.rules_applied == [rule_options.HAZARDOUS_LAB_TEXTS]
    warn = scf.set_book_state(saga, "TME", sc.CONTENT_ONLY)
    assert isinstance(warn, Confirm)
    assert "Copy books by magic" in warn.question
    assert "Characters with content" not in warn.question

    # Large Library reading stores "library:<subject>" in plan.book_id.
    cov = Covenant(id="cov1", saga_id="saga_lib", name="Rabenstein")
    magus.covenant_id = cov.id
    summa = Book(
        id="b_latin",
        name="On Latin",
        type="Ability Summa",
        ability="Latin",
        level=6,
        quality=10,
        owner_kind="covenant",
        owner_id=cov.id,
    )
    lib_saga = Saga(
        id="saga_lib",
        name="Lib Saga",
        current_year=1223,
        current_season="Spring",
        books_in_play=["DE", "TME"],
        rule_options={
            rule_options.LARGE_LIBRARY: True,
            rule_options.HAZARDOUS_LAB_TEXTS: False,
            rule_options.NO_MAGICAL_LAB_TEXTS: False,
        },
        covenants=[cov],
        characters=[magus],
        books=[summa],
    )
    read_plan = SeasonPlan(
        character_id=magus.id,
        year=1223,
        season="Spring",
        activity="read",
        book_id="library:ability:Latin",
    )
    seasons.set_plan(lib_saga, read_plan)
    assert read_plan.rules_applied == [rule_options.LARGE_LIBRARY]
    lib_warn = scf.toggle_rule(lib_saga, rule_options.LARGE_LIBRARY)
    assert isinstance(lib_warn, Confirm)
    assert "Rules for a Large Library" in lib_warn.question
    # Disabling TME still lets the planned Large Library season pass problems().
    sc.set_book_states(lib_saga, {"TME": sc.OUT_OF_PLAY})
    assert activities.problems(magus, read_plan, lib_saga) == []


def test_recheck_applies_immediately_when_saga_changes_to_unaffected():
    from ars_magica_manager.commands import Confirm
    from ars_magica_manager.forms import saga_content as scf

    holder = Character(
        id="c1",
        name="Ottokar",
        type="magus",
        virtues_flaws=[VirtueFlawInstance("vf_verditius_elder_runes")],
    )
    saga = Saga(
        id="saga_clear",
        name="Clear Saga",
        books_in_play=["DE", "HoH:MC"],
        characters=[holder],
    )
    cmd = scf.set_book_state(saga, "HoH:MC", sc.OUT_OF_PLAY)
    assert isinstance(cmd, Confirm)
    # Remove the Virtue while the warning is open: Go ahead applies without re-prompting.
    holder.virtues_flaws.clear()
    assert cmd.apply() is None
    assert sc.book_state(saga, "HoH:MC") == sc.OUT_OF_PLAY


def test_rule_change_backup_is_separate_from_season_backups():
    saga = Saga(id="saga_backup", name="Backup Saga", books_in_play=["DE", "TME"])
    storage.save_saga(saga)

    # Take a normal season backup + after-copy pair.
    season_before = storage.backup_saga(saga)
    season_after = storage.remember_after(saga)
    before_text = season_before.read_text(encoding="utf-8")
    after_text = season_after.read_text(encoding="utf-8")

    # Taking a rule-change backup writes its own copy beside them without
    # rotating or overwriting the season pair.
    saga.books_in_play = ["DE", "TME", "Covenants"]
    copy = storage.backup_before_rule_change(saga)

    assert copy.exists()
    assert copy.parent == season_before.parent
    assert copy != season_before
    assert copy != season_after
    assert not storage.backup_path(saga.id, 1).exists()
    assert season_before.read_text(encoding="utf-8") == before_text
    assert season_after.read_text(encoding="utf-8") == after_text
    saved = json.loads(copy.read_text(encoding="utf-8"))
    assert saved["books_in_play"] == ["DE", "TME", "Covenants"]
    assert storage.list_sagas() == ["saga_backup"]
