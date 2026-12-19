"""The More and New menus and Delete on the record, as a one-page-at-a-time
front-end offers them, without a front-end (forms/menu.py)."""

from __future__ import annotations

import random
from dataclasses import replace
from pathlib import Path
from typing import Any

from sagas import _saga_with_familiar, _sample_saga_with_covenant

from ars_magica_manager import commands, deeds, form_spec, seasons, storage, viewing
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.forms import creation as creation_forms
from ars_magica_manager.forms import importing as import_forms
from ars_magica_manager.forms import menu as menu_forms
from ars_magica_manager.forms import menu_steps
from ars_magica_manager.forms import page as page_forms
from ars_magica_manager.forms.more import available
from ars_magica_manager.models import (
    Book,
    Condition,
    IncomeSource,
    Inhabitant,
    KnownSpell,
    Player,
    Saga,
    Spell,
    VirtueFlawInstance,
    Wounds,
    WoundState,
)
from ars_magica_manager.rules import body


def _answer(form: commands.Form, typed: dict[str, Any]) -> dict[str, Any]:
    """`form`'s values with `typed` entered, checked as a front-end would."""
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | typed
    values = form_spec.result(fields, lambda f: raw[f.key])
    problem = form.validate(values) if form.validate else None
    assert problem is None, problem
    return values


def _labels(items) -> list[str]:
    return [item.label for item in items]


def _page(saga: Saga, kind: NodeKind, **ids: str) -> page_forms.Page:
    return page_forms.page_for(saga, kind, **ids)


def test_each_page_offers_what_applies_there():
    saga = _sample_saga_with_covenant()
    page = _page(saga, NodeKind.SAGA)
    assert _labels(menu_forms.more_items(page)) == [
        "Import",
        "Export Saga",
        "Export Pack",
        "Host for Players",
        "Pass Days",
        "Set Season",
        "Undo Last Season",
        "Run Downtime",
        "Previously On",
        "Hide from the Players",
    ]
    assert _labels(menu_forms.new_items(page)) == [
        "New Covenant",
        "New Character",
        "New Laboratory",
        "Bind Familiar",
        "New Tribunal",
        "New Neighbour",
        "New Story",
        "New Creature",
    ]
    assert menu_forms.deletes(page) is None

    saga.rule_options["cantations_in_play"] = False
    page = _page(saga, NodeKind.CHARACTER, character_id="char1")
    more = _labels(menu_forms.more_items(page))
    # Fatigue has its own button in Health; the device commands and the
    # Creation Worksheet aren't on the desktop yet.
    assert "Edit Fatigue" not in more
    assert more == [
        # A character with Arts casts a spell at the table (Known Spells).
        "Cast a Spell",
        "Lab Texts Read",
        # Join a tradition: the saga offers every tradition of its books.
        "Traditions",
        "Export",
        "Export as Markdown",
        "Interests",
        "Update from a File",
        "In Creation / In Play",
        "Demote",
        # Leandro has no player: the storyguide may hide him (viewing.py).
        "Hide from the Players",
        "Craft by Magic",
        # The Byzantine customs, with every book in play.
        "Hermetic Letter",
        "Invoke a Broken Oath",
        "Make Greek Fire",
        "A Mother's Curse",
        # A Gifted character's Turbulence (Apprentices).
        "Turbulence",
        # Art & Academe's scholars (anyone may study).
        "A Scholar's Career",
        # Any person may make an offer to Faerie (RoP: Faerie).
        "An Offer to Faerie",
        # A magus may cast in a lacuna (HoH: Societates).
        "Cast in a Lacuna",
        # Devotion and the saints, the mystic paths and God's aid are in
        # the Religion chapter's Faith section, not on the record.
    ]
    assert _labels(menu_forms.new_items(page)) == ["New Character", "Bind Familiar"]
    deleted = menu_forms.deletes(page)
    assert deleted is not None and deleted.name == "Leandro"

    page = _page(saga, NodeKind.COVENANT, covenant_id="cov1")
    assert _labels(menu_forms.more_items(page)) == [
        "Import",
        "Set Up Research Library",
        "Export",
        "Export as Markdown",
        "Interests",
        "Update from a File",
        "In Creation / In Play",
        "Demote",
        # Transforming Mythic Europe in play.
        "Shape the Land",
    ]
    assert _labels(menu_forms.new_items(page)) == [
        "New Character",
        "New Laboratory",
        "Bind Familiar",
    ]

    familiar = _page(_saga_with_familiar(), NodeKind.FAMILIAR, familiar_id="fam1")
    assert _labels(menu_forms.more_items(familiar)) == ["Export as Markdown"]
    assert menu_forms.new_items(familiar) == []
    deleted = menu_forms.deletes(familiar)
    assert deleted is not None and deleted.name == "Ashwing"


def _offers_add_a_stop(saga: Saga) -> bool:
    """Whether More on the covenant's top panel offers Add a Stop."""
    page = _page(saga, NodeKind.COVENANT, covenant_id="cov1")
    return available("add_stop", replace(page, section="section-cov-info"))


def test_only_a_mobile_covenant_is_offered_add_a_stop():
    saga = _sample_saga_with_covenant()
    assert not _offers_add_a_stop(saga)
    saga.covenants[0].boons_hooks.append(
        VirtueFlawInstance("covbh_hook_minor_erratically_mobile")
    )
    assert _offers_add_a_stop(saga)
    # A sketch names its Mobile Hook in What Matters.
    saga.covenants[0].boons_hooks.clear()
    saga.covenants[0].what_matters = "Constantly Mobile: it sails the Baltic."
    assert _offers_add_a_stop(saga)


def test_a_companion_has_no_hermetic_commands():
    saga = _sample_saga_with_covenant()
    saga.characters[0].type = "companion"
    page = _page(saga, NodeKind.CHARACTER, character_id="char1")
    assert "Lab Texts Read" not in _labels(menu_forms.more_items(page))
    assert "Bind Familiar" not in _labels(menu_forms.new_items(page))


def test_deleting_a_covenant_says_what_happens_and_cancelling_keeps_it():
    saga = _sample_saga_with_covenant()
    page = _page(saga, NodeKind.COVENANT, covenant_id="cov1")
    step = menu_forms.command(page, menu_forms.DELETE_RECORD)
    assert isinstance(step, commands.Confirm)
    assert step.question.startswith("Delete Test Covenant?\n\n")
    assert "1 character becomes unassigned." in step.question
    assert saga.covenants  # nothing yet: only Yes deletes
    step.apply()
    assert saga.covenants == []
    assert saga.characters[0].covenant_id is None


def test_deleting_a_familiar_breaks_the_bond():
    saga = _saga_with_familiar()
    page = _page(saga, NodeKind.FAMILIAR, familiar_id="fam1")
    step = menu_forms.command(page, menu_forms.DELETE_RECORD)
    assert isinstance(step, commands.Confirm)
    assert "The bond with Leandro is broken." in step.question
    step.apply()
    assert saga.familiars == []


def test_moving_a_record_to_play_asks_first():
    saga = _sample_saga_with_covenant()
    character = saga.characters[0]
    character.in_creation = True
    page = _page(saga, NodeKind.CHARACTER, character_id="char1")
    step = menu_forms.command(page, "toggle_mode")
    assert isinstance(step, commands.Confirm)
    # The header button asks the worksheet's Move to In Play question.
    assert step.title == "Move Leandro to In Play?"
    step.apply()
    assert not character.in_creation
    step = menu_forms.command(page, "toggle_mode")
    assert isinstance(step, commands.Confirm)
    assert "back to In Creation" in step.question


def test_setting_the_date():
    saga = _sample_saga_with_covenant()
    saga.season_day = 12
    form = menu_forms.command(_page(saga, NodeKind.SAGA), "set_date")
    assert isinstance(form, commands.Form)
    unchanged = _answer(form, {})
    assert form.apply(unchanged) is None
    assert saga.season_day == 12
    result = form.apply(_answer(form, {"season": "Winter", "year": "1230"}))
    assert (saga.current_season, saga.current_year) == ("Winter", 1230)
    assert saga.season_day == 0
    assert form.title == "Set Season"
    assert result == ["Season set to Winter 1230."]


def test_pass_days_and_advance_season_share_the_remaining_recovery_time() -> None:
    saga = _sample_saga_with_covenant()
    saga.season_day = 85
    patient = saga.characters[0]
    patient.wounds = Wounds(heavy=1, states=[WoundState("heavy", bonus=30, days=85)])
    form = menu_forms.command(_page(saga, NodeKind.SAGA), "pass_days")
    assert isinstance(form, commands.Form)
    assert form.validate is not None and form.validate({"days": 7})
    assert saga.season_day == 85
    form.apply(_answer(form, {"days": "5"}))
    assert saga.season_day == 90
    assert body.states(patient.wounds)[0].days == 90

    seasons.finish_season(saga, [], {}, random.Random(4))

    assert saga.season_day == 0
    [state] = body.states(patient.wounds)
    assert (state.severity, state.days) == ("medium", 0)
    assert "Day 91: Heavy wound improves" in patient.diary[-1].details


def test_day_91_refuses_more_days_and_still_ends_short_conditions() -> None:
    saga = _sample_saga_with_covenant()
    saga.season_day = 91
    patient = saga.characters[0]
    patient.wounds = Wounds(heavy=1, states=[WoundState("heavy", days=90.5)])
    ring = Condition("Ward", duration="Ring")
    patient.conditions = [Condition("Brief spell", duration="Diameter"), ring]

    refused = menu_forms.command(_page(saga, NodeKind.SAGA), "pass_days")
    assert isinstance(refused, commands.Refuse) and "Advance Season" in refused.why
    seasons.finish_season(saga, [], {}, random.Random(4))

    assert saga.season_day == 0 and saga.current_season == "Summer"
    assert body.states(patient.wounds)[0].days == 90.5
    assert patient.conditions == [ring]


def test_recovery_clock_round_trips_with_an_older_saga() -> None:
    saga = storage.saga_from_data(
        {
            "id": "old-clock",
            "name": "Old Saga",
            "characters": [
                {
                    "id": "grog",
                    "name": "Grog",
                    "type": "grog",
                    "wounds": {
                        "light": 1,
                        "states": [{"severity": "light"}],
                        "diseases": [{"name": "Ague"}],
                    },
                    "conditions": [{"name": "Ward", "duration": "Moon"}],
                }
            ],
        }
    )
    patient = saga.characters[0]
    [wound] = patient.wounds.states
    [disease] = patient.wounds.diseases
    [ward] = patient.conditions
    assert (saga.season_day, wound.days, disease.days, ward.days) == (0, 0, 0, 0)
    assert patient.wounds.deprived_fatigue == 0

    seasons.pass_days(saga, 3, random.Random(4))
    storage.save_saga(saga)
    loaded = storage.load_saga(saga.id)
    wounds = loaded.characters[0].wounds
    assert (
        loaded.season_day,
        wounds.states[0].days,
        wounds.diseases[0].days,
        loaded.characters[0].conditions[0].days,
    ) == (3, 3, 3, 3)


def test_player_cannot_run_pass_days() -> None:
    saga = _sample_saga_with_covenant()
    viewing.use(viewing.viewer_for(Player(id="p", name="Player"), hosts=False), saga)
    try:
        page = _page(saga, NodeKind.SAGA)
        assert "Pass Days" not in _labels(menu_forms.placed(page, "Seasons"))
        assert isinstance(menu_forms.command(page, "pass_days"), commands.Refuse)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)


def test_pass_days_respects_every_die_entered() -> None:
    saga = _sample_saga_with_covenant()
    saga.who_rolls = "every"
    saga.characters[0].wounds = Wounds(light=1)
    form = menu_forms.command(_page(saga, NodeKind.SAGA), "pass_days")
    assert isinstance(form, commands.Form)

    table = form.apply(_answer(form, {"days": "7"}))

    assert isinstance(table, commands.Form)
    assert table.help_id == "advance-season-dice"
    assert saga.season_day == 0 and saga.characters[0].wounds.light == 1


def test_editing_the_saga_keeps_its_rule_options_apart():
    saga = _sample_saga_with_covenant()
    form = creation_forms.edit_saga_form(saga)
    form.apply(_answer(form, {"name": "Renamed"}))
    assert saga.name == "Renamed"
    assert not any(
        key.startswith(creation_forms.RULE_OPTION_PREFIX) for key in vars(saga)
    )


def test_new_records_are_added_only_once_every_step_is_answered():
    saga = _sample_saga_with_covenant()
    page = _page(saga, NodeKind.COVENANT, covenant_id="cov1")
    form = menu_forms.command(page, "create_character")
    assert isinstance(form, commands.Form)
    assert form.title == "Create a New Character"
    assert next(f for f in form.fields() if f.key == "covenant_id").value == "cov1"
    values = _answer(
        form,
        {"name": "Agnes", "type": "magus", "template_magus": "tpl_bonisagus"},
    )
    blanks = form.apply(values)
    # The template's blanks are asked next; nothing is made until then.
    assert isinstance(blanks, commands.Form)
    assert [f.key for f in blanks.fields()] == ["language"]
    assert [c.name for c in saga.characters] == ["Leandro"]
    blanks.apply(_answer(blanks, {"language": "German"}))
    agnes = saga.characters[-1]
    assert (agnes.name, agnes.covenant_id) == ("Agnes", "cov1")

    form = menu_forms.command(page, "create_laboratory")
    assert isinstance(form, commands.Form)
    form.apply(_answer(form, {"name": "Tower", "size": "2"}))
    assert saga.laboratories[-1].name == "Tower"

    form = menu_forms.command(_page(saga, NodeKind.SAGA), "create_covenant")
    assert isinstance(form, commands.Form)
    form.apply(_answer(form, {"name": "Fengheld"}))
    assert saga.covenants[-1].in_creation


def test_binding_a_familiar_starts_with_the_magus_on_show():
    saga = _sample_saga_with_covenant()
    page = _page(saga, NodeKind.CHARACTER, character_id="char1")
    form = menu_forms.command(page, "create_familiar")
    assert isinstance(form, commands.Form)
    assert next(f for f in form.fields() if f.key == "character_id").value == "char1"
    form.apply(_answer(form, {"name": "Ashwing"}))
    assert [(f.name, f.character_id) for f in saga.familiars] == [("Ashwing", "char1")]


def test_restoring_a_departed_magus():
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    covenant.inhabitants.append(
        Inhabitant(id="i1", kind="magus", character_id="char1", departed=True)
    )
    page = _page(saga, NodeKind.COVENANT, covenant_id="cov1")
    assert "Restore" in _labels(menu_forms.more_items(page))
    step = menu_forms.command(page, "restore")
    assert isinstance(step, commands.Choose)
    assert step.title == "Restore which Magus?"
    [choice] = step.choices()
    assert choice.label == "Leandro"
    step.apply(choice.value)
    assert not covenant.inhabitants[0].departed
    assert "Restore" not in _labels(menu_forms.more_items(page))


def test_improving_income_confirms_before_it_changes():
    saga = _sample_saga_with_covenant()
    source = IncomeSource(id="mill", name="Mill", income=10)
    saga.covenants[0].economics.income_sources.append(source)
    page = _page(saga, NodeKind.COVENANT, covenant_id="cov1")
    assert "Improve Income" in _labels(menu_forms.more_items(page))
    form = menu_forms.command(page, "improve")
    assert isinstance(form, commands.Form)
    assert form.title == "Improve Mill"
    effect = next(f for f in form.fields() if f.key == "effect").options[-1][1]
    confirm = form.apply(_answer(form, {"effect": effect}))
    assert isinstance(confirm, commands.Confirm)
    assert source.income == 10
    assert confirm.question.startswith("Update Mill's income from 10 to ")
    confirm.apply()
    assert source.note


def test_an_invented_spell_is_shared_from_its_edit_not_from_more():
    # Edit's Shared tick shares it (test_share_spell); More has no entry.
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    spell = Spell(id="own1", name="My Flame", technique="Creo", form="Ignem", level=5)
    magus.invented_spells.append(spell)
    magus.spells_known.append(KnownSpell(spell_id="own1"))
    page = _page(saga, NodeKind.CHARACTER, character_id="char1")
    assert "Share Spell" not in _labels(menu_forms.more_items(page))
    placed = menu_forms.placed(page, "Known Spells")
    assert "share_spell" not in [item.action for item in placed]


def test_performing_a_ritual_on_the_chosen_text_skips_the_choice():
    saga = _sample_saga_with_covenant()
    lab = saga.laboratories[0]
    magus = saga.characters[0]
    lab.owner_id = magus.id
    saga.books += [
        Book(
            id=f"ritual{number}",
            name=f"Longevity {number}",
            type="Lab Text",
            text_kind="Longevity Ritual",
            technique="Creo",
            form="Corpus",
            level=20,
            ritual_subject=f"Subject {number}",
            owner_kind="laboratory",
            owner_id=lab.id,
        )
        for number in (1, 2)
    ]
    assert [b.id for b in menu_steps.ritual_texts(saga, lab)] == ["ritual1", "ritual2"]
    assert isinstance(menu_steps.perform_ritual(saga, lab), commands.Choose)
    chosen = menu_steps.perform_ritual(saga, lab, "ritual2")
    assert isinstance(chosen, commands.Form)
    # The form is for the text chosen: its first field names it.
    assert chosen.fields()[0].value == "Longevity 2"


def test_lab_texts_read_adds_and_forgets_an_author():
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    page = _page(saga, NodeKind.CHARACTER, character_id="char1")
    form = menu_forms.command(page, "lab_text_access")
    assert isinstance(form, commands.Form)
    assert form.title == "Lab Texts Leandro reads"
    form.apply(_answer(form, {"name": "Tiberius", "level": "10", "via": "taught"}))
    assert magus.lab_text_access["Tiberius"].level == 10
    form = menu_forms.command(page, "lab_text_access")
    assert isinstance(form, commands.Form)
    values = {f.key: f.value for f in form.fields()} | {"name": "Tiberius"}
    assert form.validate is not None
    assert form.validate(values | {"level": -1}) == "Level can't be negative."
    form.apply(_answer(form, {"name": "Tiberius", "level": "0"}))
    assert "Tiberius" not in magus.lab_text_access


def test_exporting_and_importing_a_character(tmp_path: Path):
    saga = _sample_saga_with_covenant()
    page = _page(saga, NodeKind.CHARACTER, character_id="char1")
    form = menu_forms.command(page, "export_record")
    assert isinstance(form, commands.Form)
    target = tmp_path / "leandro"
    result = form.apply(_answer(form, {"file": str(target)}))
    written = tmp_path / "leandro.amm.json"
    assert result == [f"Exported Leandro to {written}."]
    assert written.is_file()

    other = Saga(id="other", name="Other", storyguide="Sam")
    choose = menu_forms.command(_page(other, NodeKind.SAGA), "import_data")
    assert isinstance(choose, commands.Choose)
    assert [c.label for c in choose.choices()] == [
        "Books",
        "Spells",
        "Characters",
        "Covenants",
        "Laboratories",
        "A Whole Saga",
        "A Content Pack",
        "A Mystery Cult",
    ]
    wrong = choose.apply("covenants")
    assert isinstance(wrong, commands.ChooseFile)
    refused = wrong.apply(written)
    assert isinstance(refused, commands.Refuse)
    assert "it holds a character, not a covenant" in refused.why
    pick = choose.apply("characters")
    assert isinstance(pick, commands.ChooseFile)
    assert (pick.title, pick.suffix) == ("Import a character", ".json")
    confirm = pick.apply(written)
    assert isinstance(confirm, commands.Confirm)
    assert other.characters == []
    assert confirm.apply() == ["Imported Leandro (character)."]
    assert [c.name for c in other.characters] == ["Leandro"]


def test_importing_books_asks_about_each_duplicate(tmp_path: Path):
    saga = _sample_saga_with_covenant()
    csv = tmp_path / "books.csv"
    csv.write_text(
        "name,type,ability,quality,level\n"
        "On the Theory of Magic,Ability Summa,Magic Theory,5,3\n"
        "New Book,Ability Summa,Magic Theory,5,3\n"
        "On the Theory of Magic,Ability Summa,Magic Theory,5,3\n",
        encoding="utf-8",
    )
    page = _page(saga, NodeKind.COVENANT, covenant_id="cov1")
    pick = menu_forms.command(page, "import_data")
    assert isinstance(pick, commands.ChooseFile)
    assert pick.title == "Import books into Test Covenant's library"
    confirm = pick.apply(csv)
    assert isinstance(confirm, commands.Confirm)
    ask = confirm.apply()
    # A question with four answers, the safe one first: not a menu, which
    # a click away would close.
    assert isinstance(ask, commands.Confirm)
    assert ask.question.startswith("A book named On the Theory of Magic is already")
    assert ask.labels == ("Skip", "Skip All", "Duplicate", "Duplicate All")
    assert ask.default == "Skip"  # Enter skips; Cancel drops the import
    assert len(saga.books) == 2  # nothing until every question is answered
    done = commands.drive(ask, lambda q: q.reply("Skip All"))
    assert isinstance(done, commands.Finished)
    assert done.end == [
        "Imported 1 book into Test Covenant's library; skipped 2 duplicates."
    ]
    assert [b.name for b in saga.books][-1] == "New Book"
    assert page.covenant is saga.covenants[0]


def test_spells_come_after_the_csv_help_which_can_save_an_example(tmp_path: Path):
    saga = _sample_saga_with_covenant()
    help_form = import_forms.spell_import_help(saga, tmp_path)
    assert help_form.save_label == "Choose CSV File"
    assert help_form.live is not None
    assert "Columns, in any order" in help_form.live({})
    saved = help_form.apply(_answer(help_form, {"example": True}))
    assert saved == [
        f"Saved spells_example.csv in {tmp_path}. Edit it, then import it."
    ]
    assert (tmp_path / "spells_example.csv").is_file()
    pick = help_form.apply(_answer(help_form, {}))
    assert isinstance(pick, commands.ChooseFile)
    assert pick.suffix == ".csv"
    refused = pick.apply(tmp_path / "none.csv")
    assert isinstance(refused, commands.Refuse)
    assert refused.why.startswith("Couldn't read none.csv")


def test_a_ritual_needs_the_laboratory_to_have_an_owner():
    saga = _sample_saga_with_covenant()
    lab = saga.laboratories[0]
    lab.owner_id = None
    assert isinstance(
        menu_steps.perform_ritual(saga, lab), commands.Refuse
    )  # no texts, and no owner


def test_places_sets_out_where_each_action_is_offered():
    saga = _sample_saga_with_covenant()
    page = _page(saga, NodeKind.SAGA)
    assert {
        spot: _labels(menu_forms.placed(page, spot))
        for spot in (
            "Covenants",
            "Unassigned Characters",
            "Unassigned Laboratories",
            "Seasons",
            "Saga Settings",
            "Saga Management",
        )
    } == {
        "Covenants": ["New Covenant"],
        "Unassigned Characters": ["New Character"],
        "Unassigned Laboratories": ["New Laboratory"],
        "Seasons": [
            "Pass Days",
            "Set Season",
            "Undo Last Season",
            "Run Downtime",
            "Previously On",
        ],
        "Saga Settings": ["Edit Saga"],
        "Saga Management": [
            "Import",
            "Export Saga",
            "Export Pack",
            "Host for Players",
        ],
    }
    covenant = _page(saga, NodeKind.COVENANT, covenant_id="cov1")
    assert _labels(menu_forms.placed(covenant, "People")) == ["New Character"]
    assert _labels(menu_forms.placed(covenant, "Laboratories")) == ["New Laboratory"]
    # A covenant's Import brings books into its library.
    assert "Import" in _labels(menu_forms.placed(covenant, "Library"))
    # A familiar is bound on the magus, in a card where it would be shown.
    magus = _page(saga, NodeKind.CHARACTER, character_id="char1")
    assert _labels(menu_forms.placed(magus, "Familiar")) == ["Bind Familiar"]


def test_a_familiar_is_bound_on_the_magus_or_in_their_laboratory():
    saga = _sample_saga_with_covenant()
    magus = _page(saga, NodeKind.CHARACTER, character_id="char1")
    lab = _page(saga, NodeKind.LABORATORY, laboratory_id="lab1")
    assert _labels(menu_forms.placed(lab, deeds.SEASON_WORK)) == ["Bind Familiar"]
    step = menu_forms.command(lab, "create_familiar")
    assert isinstance(step, commands.Form)
    chosen = {f.key: f.value for f in step.fields()}
    assert chosen["character_id"] == "char1"
    # Not once they have one, nor for a companion or a lab with no owner.
    bound = _saga_with_familiar()
    page = _page(bound, NodeKind.CHARACTER, character_id="char1")
    assert menu_forms.placed(page, "Familiar") == []
    saga.characters[0].type = "companion"
    assert menu_forms.placed(magus, "Familiar") == []
    saga.characters[0].type = "magus"
    saga.laboratories[0].owner_id = None
    assert menu_forms.placed(lab, deeds.SEASON_WORK) == []


def test_every_new_and_more_action_has_a_place_on_the_page():
    """The desktop has no New or More menu: each action is set out on the
    page, offered by the record's own page, or is a section's button."""
    for item in (*menu_forms.NEW_MENU, *menu_forms.MORE_MENU):
        assert (
            item.action in menu_forms.PLACES
            or item.action in menu_forms.ON_THE_PAGE
            or item.action in menu_forms.NOT_ON_PAGES
        ), item.label


def test_give_silver_is_on_personal_gear_and_wealth():
    for kind, spot in (
        (NodeKind.CHARACTER, "Personal Gear"),
        (NodeKind.COVENANT, "Wealth"),
    ):
        assert menu_forms.lives_at("give_silver", kind, spot)
    assert menu_forms.lives_at("research_bonuses", NodeKind.COVENANT, "Library")


def test_the_actions_moved_to_their_sections_leave_more():
    assert menu_forms.lives_at(
        "lab_text_access", NodeKind.CHARACTER, "Hermetic Background"
    )
    assert menu_forms.lives_at("improve", NodeKind.COVENANT, "Income")
    assert menu_forms.lives_at("perform_ritual", NodeKind.LABORATORY, deeds.SEASON_WORK)
    # Restore has no place: Add on the Magi and Companions brings them back.
    assert menu_forms.PLACES["restore"] == ()


def test_every_placed_action_is_in_a_menu_and_has_a_command():
    actions = {item.action for item in (*menu_forms.NEW_MENU, *menu_forms.MORE_MENU)}
    for action in menu_forms.PLACES:
        assert action in actions | {menu_forms.EDIT_SAGA.action}
    saga = _sample_saga_with_covenant()
    page = _page(saga, NodeKind.SAGA)
    assert isinstance(
        menu_forms.command(page, menu_forms.EDIT_SAGA.action), commands.Form
    )
