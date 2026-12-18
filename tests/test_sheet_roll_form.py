"""Roll from the sheet as a More command (forms/sheet_roll.py, through the
More registry of ADR 0006, so the terminal and the desktop do the same):
offered on a character's Abilities and Characteristics while a Session
is Under way and the Virtual Tabletop (Preview) is on, and sending what
to roll, never a number from the sheet."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from ars_magica_manager import (
    chronicle,
    commands,
    form_spec,
    viewing,
    virtual_tabletop,
)
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.forms import free_roll, more, sheet_roll
from ars_magica_manager.forms import menu as menu_forms
from ars_magica_manager.forms import page as page_forms
from ars_magica_manager.models import (
    Ability,
    AnimalForm,
    Casting,
    Character,
    Characteristics,
    Saga,
    Session,
    Wounds,
)

HOST = viewing.HOST


def _saga() -> tuple[Saga, Character]:
    saga = Saga(id="fengheld", name="Fengheld")
    aelfric = Character(id="aelfric", name="Aelfric", type="companion")
    aelfric.characteristics = Characteristics(strength=1, dexterity=2)
    aelfric.abilities = [
        Ability("Athletics", xp=30, specialty="climbing"),
        Ability("Brawl", xp=15),
    ]
    saga.characters = [aelfric]
    saga.sessions = [
        Session("s1", castings=[Casting(player_id="ana", character_id="aelfric")])
    ]
    return saga, aelfric


def _page(
    saga: Saga, character: Character, section: str, row: int | None = None
) -> page_forms.Page:
    return page_forms.Page(
        saga,
        NodeKind.CHARACTER,
        character=character,
        section=section,
        rows=page_forms.row_in(section, row),
    )


def _offered(saga: Saga, character: Character, section: str) -> bool:
    return more.available("sheet_roll", _page(saga, character, section))


@pytest.fixture
def preview() -> None:
    virtual_tabletop.set_on(True)


def _begin(saga: Saga) -> chronicle.Chronicle:
    return chronicle.begin(saga, saga.sessions[0], by=HOST)


def test_roll_is_not_offered_with_the_preview_off() -> None:
    saga, aelfric = _saga()
    _begin(saga)

    assert not _offered(saga, aelfric, sheet_roll.ABILITIES)


@pytest.mark.usefixtures("preview")
def test_roll_is_offered_on_abilities_and_characteristics_while_under_way() -> None:
    saga, aelfric = _saga()
    assert not _offered(saga, aelfric, sheet_roll.ABILITIES)

    _begin(saga)

    assert _offered(saga, aelfric, sheet_roll.ABILITIES)
    assert _offered(saga, aelfric, sheet_roll.CHARACTERISTICS)
    assert not _offered(saga, aelfric, "section-personality-traits")


@pytest.mark.usefixtures("preview")
def test_a_page_sets_roll_out_at_abilities_and_characteristics_while_under_way():
    saga, _aelfric = _saga()
    page = page_forms.page_for(saga, NodeKind.CHARACTER, character_id="aelfric")

    def placed(spot: str) -> list[str]:
        return [i.action for i in menu_forms.placed(page, spot)]

    assert "sheet_roll" not in placed("Abilities")
    _begin(saga)
    assert "sheet_roll" in placed("Abilities")
    assert placed("Characteristics") == ["sheet_roll"]


@pytest.mark.usefixtures("preview")
def test_an_incapacitated_character_is_offered_roll_and_told_why_not() -> None:
    saga, aelfric = _saga()
    _begin(saga)
    aelfric.wounds = Wounds(incapacitated=True)

    assert _offered(saga, aelfric, sheet_roll.ABILITIES)
    step = menu_forms._COMMANDS["sheet_roll"](
        _page(saga, aelfric, sheet_roll.ABILITIES)
    )
    assert isinstance(step, commands.Refuse)
    assert "Incapacitated" in step.why


@pytest.mark.usefixtures("preview")
def test_the_chosen_row_is_what_the_card_rolls() -> None:
    saga, aelfric = _saga()
    _begin(saga)

    step = menu_forms._COMMANDS["sheet_roll"](
        _page(saga, aelfric, sheet_roll.ABILITIES, row=1)
    )
    assert isinstance(step, commands.Form)
    values = {f.key: f.value for f in step.fields()}
    assert values["ability"] == "Brawl"

    step = menu_forms._COMMANDS["sheet_roll"](
        _page(saga, aelfric, sheet_roll.CHARACTERISTICS, row=6)
    )
    assert isinstance(step, commands.Form)
    values = {f.key: f.value for f in step.fields()}
    assert values["characteristic"] == "Dexterity"
    assert values["ability"] == ""


@pytest.mark.usefixtures("preview")
def test_the_abilities_are_the_characteristic_alone_untrained_then_trained() -> None:
    saga, aelfric = _saga()
    _begin(saga)

    options = _fields(_form(saga, aelfric))["ability"].options

    assert options == [
        ("Characteristic only", ""),
        ("Untrained…", sheet_roll.UNTRAINED),
        ("Athletics 3", "Athletics"),
        ("Brawl 2", "Brawl"),
    ]


@pytest.mark.usefixtures("preview")
def test_untrained_offers_the_abilities_without_a_score_but_not_asterisked_ones():
    saga, aelfric = _saga()
    _begin(saga)
    untrained = _fields(_form(saga, aelfric))["untrained"]

    offered = [value for _label, value in untrained.options]

    assert "Stealth" in offered
    assert "Athletics" not in offered
    assert "Magic Theory" not in offered
    assert "Second Sight" not in offered
    assert untrained.show_if is not None
    assert untrained.show_if({"ability": sheet_roll.UNTRAINED})
    assert not untrained.show_if({"ability": "Athletics"})


@pytest.mark.usefixtures("preview")
def test_untrained_offers_craft_and_profession_named_in_a_box() -> None:
    # Anyone may try a Craft or Profession with no score (DE p. 157,
    # p. 159); the box below names which one.
    saga, aelfric = _saga()
    _begin(saga)
    fields = _fields(_form(saga, aelfric))

    offered = {value: label for label, value in fields["untrained"].options}
    craft, profession = fields["craft_type"], fields["profession_type"]

    assert offered["Craft"] == "Craft (name it below)"
    assert offered["Profession"] == "Profession (name it below)"
    assert craft.label == "Which craft"
    assert profession.label == "Which profession"
    assert craft.show_if is not None and profession.show_if is not None
    assert craft.show_if({"ability": sheet_roll.UNTRAINED, "untrained": "Craft"})
    assert not craft.show_if(
        {"ability": sheet_roll.UNTRAINED, "untrained": "Profession"}
    )
    assert profession.show_if(
        {"ability": sheet_roll.UNTRAINED, "untrained": "Profession"}
    )
    assert not craft.show_if({"ability": "Craft", "untrained": "Craft"})


@pytest.mark.usefixtures("preview")
def test_an_untrained_craft_is_rolled_by_the_name_given_with_no_score() -> None:
    saga, aelfric = _saga()
    book = _begin(saga)
    step = _form(saga, aelfric)

    step.apply(
        {
            "characteristic": "Dexterity",
            "ability": sheet_roll.UNTRAINED,
            "untrained": "Craft",
            "craft_type": " Blacksmith ",
            "die": "simple",
        }
    )

    assert chronicle.terms_of(_the_roll_entry(book).body)[1] == (
        "Craft: Blacksmith (no score)",
        0,
    )


@pytest.mark.usefixtures("preview")
def test_the_roll_waits_for_the_craft_to_be_named() -> None:
    saga, aelfric = _saga()
    _begin(saga)
    unnamed: dict[str, object] = {
        "ability": sheet_roll.UNTRAINED,
        "untrained": "Craft",
    }

    assert _the_roll(saga, aelfric, unnamed) == ""
    assert _the_roll(saga, aelfric, unnamed | {"craft_type": "Smith"}).endswith(
        "Craft: Smith (no score) +0, three more botch dice."
    )


@pytest.mark.usefixtures("preview")
def test_a_named_craft_the_character_holds_rolls_its_score_whatever_the_case():
    saga, aelfric = _saga()
    aelfric.abilities.append(Ability("Craft: Blacksmith", xp=50))
    _begin(saga)

    rolled = _the_roll(
        saga,
        aelfric,
        {
            "ability": sheet_roll.UNTRAINED,
            "untrained": "Craft",
            "craft_type": "blacksmith",
        },
    )

    assert "Craft: Blacksmith +4" in rolled
    assert "botch" not in rolled


def test_the_untrained_list_is_in_order_of_the_abilitys_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entries = [SimpleNamespace(name=name, parameters=()) for name in ("A&B", "A B")]
    monkeypatch.setattr(sheet_roll.catalog, "load_ability_catalog", lambda: entries)
    monkeypatch.setattr(sheet_roll.scores, "needs_experience", lambda _name: False)
    _, aelfric = _saga()

    names = [value for _label, value in sheet_roll.untrained_options(aelfric)]

    assert names[:2] == ["A B", "A&B"]


@pytest.mark.usefixtures("preview")
def test_an_untrained_profession_with_no_name_given_is_refused() -> None:
    saga, aelfric = _saga()
    _begin(saga)
    step = _form(saga, aelfric)
    assert step.validate is not None

    why = step.validate(
        {
            "characteristic": "Intelligence",
            "ability": sheet_roll.UNTRAINED,
            "untrained": "Profession",
            "profession_type": "  ",
        }
    )

    assert why == "Name the profession."


@pytest.mark.usefixtures("preview")
def test_each_specialty_shows_only_while_its_ability_is_chosen() -> None:
    saga, aelfric = _saga()
    _begin(saga)
    fields = _fields(_form(saga, aelfric))

    climbing = fields["specialty_Athletics"]

    assert climbing.label == "Specialty: climbing (+1)"
    assert climbing.kind == "check"
    assert climbing.show_if is not None
    assert climbing.show_if({"ability": "Athletics"})
    assert not climbing.show_if({"ability": "Brawl"})
    assert "specialty_Brawl" not in fields
    assert "specialty" not in fields


@pytest.mark.usefixtures("preview")
def test_an_untrained_ability_is_rolled_with_no_score() -> None:
    saga, aelfric = _saga()
    book = _begin(saga)
    step = _form(saga, aelfric)

    step.apply(
        {
            "characteristic": "Dexterity",
            "ability": sheet_roll.UNTRAINED,
            "untrained": "Stealth",
            "die": "simple",
        }
    )

    assert chronicle.terms_of(_the_roll_entry(book).body)[1] == (
        "Stealth (no score)",
        0,
    )


@pytest.mark.usefixtures("preview")
def test_untrained_with_no_ability_chosen_is_refused() -> None:
    saga, aelfric = _saga()
    _begin(saga)
    step = _form(saga, aelfric)
    assert step.validate is not None

    why = step.validate(
        {"characteristic": "Dexterity", "ability": sheet_roll.UNTRAINED}
    )

    assert why == "Choose the untrained Ability."


@pytest.mark.usefixtures("preview")
def test_the_card_rolls_at_the_host_with_the_sheets_scores() -> None:
    saga, aelfric = _saga()
    book = _begin(saga)
    step = menu_forms._COMMANDS["sheet_roll"](
        _page(saga, aelfric, sheet_roll.ABILITIES, row=0)
    )
    assert isinstance(step, commands.Form)

    assert (
        step.apply(
            {
                form_spec.ADVANCED: True,
                "characteristic": "Strength",
                "ability": "Athletics",
                "specialty_Athletics": True,
                "die": "simple",
                "modifier": 0,
                "for_what": "Climb",
                "visibility": chronicle.PUBLIC,
            }
        )
        == []
    )

    roll = book.entries[-1]
    assert roll.kind == chronicle.ROLL
    assert chronicle.terms_of(roll.body) == [
        ("Strength", 1),
        ("Athletics", 3),
        ("Specialty (climbing)", 1),
    ]


@pytest.mark.usefixtures("preview")
def test_the_characteristic_last_rolled_with_an_ability_is_chosen_again() -> None:
    saga, _aelfric = _saga()
    book = _begin(saga)
    request = chronicle.RollRequest(
        character_id="aelfric", sheet=chronicle.SheetRoll("Strength", "Athletics")
    )
    chronicle.free_roll(book, saga, saga.sessions[0], request, by=HOST)

    assert sheet_roll.last_characteristic(book, "aelfric", "Athletics") == "Strength"
    assert sheet_roll.last_characteristic(book, "aelfric", "Brawl") == "Intelligence"


@pytest.mark.usefixtures("preview")
def test_an_animals_last_characteristic_is_its_intelligence_not_the_label() -> None:
    saga, aelfric = _saga()
    aelfric.animal = AnimalForm("clawed", "Dog", "Dog")
    book = _begin(saga)
    for characteristic in ("Strength", "Intelligence"):
        request = chronicle.RollRequest(
            character_id="aelfric",
            sheet=chronicle.SheetRoll(characteristic, "Athletics"),
        )
        chronicle.free_roll(book, saga, saga.sessions[0], request, by=HOST)

    assert (
        sheet_roll.last_characteristic(book, "aelfric", "Athletics") == "Intelligence"
    )


@pytest.mark.usefixtures("preview")
def test_an_animals_older_roll_with_no_saved_characteristic_is_read_by_its_label():
    saga, aelfric = _saga()
    aelfric.animal = AnimalForm("clawed", "Dog", "Dog")
    book = _begin(saga)
    for characteristic in ("Strength", "Intelligence"):
        request = chronicle.RollRequest(
            character_id="aelfric",
            sheet=chronicle.SheetRoll(characteristic, "Athletics"),
        )
        roll = chronicle.free_roll(book, saga, saga.sessions[0], request, by=HOST)
        # As an older version wrote it: the book's name as the label.
        del roll.body["characteristic"]
        roll.body["terms"][0][0] = characteristic

    assert (
        sheet_roll.last_characteristic(book, "aelfric", "Athletics") == "Intelligence"
    )


def _the_roll_entry(book: chronicle.Chronicle) -> chronicle.Entry:
    """The last roll in `book` (the storyguide's Blind roll is followed by
    the notice the players see)."""
    return next(e for e in reversed(book.entries) if e.kind == chronicle.ROLL)


def _form(saga: Saga, character: Character, **given: str) -> commands.Form:
    step = sheet_roll.roll_form(saga, character, **given)
    assert isinstance(step, commands.Form)
    return step


def _fields(step: commands.Form) -> dict[str, DialogField]:
    return {f.key: f for f in step.fields()}


@pytest.mark.usefixtures("preview")
def test_the_characteristics_show_their_scores_as_the_sheet_writes_them() -> None:
    saga, aelfric = _saga()
    _begin(saga)

    options = _fields(_form(saga, aelfric))["characteristic"].options

    assert options[:3] == [
        ("Intelligence 0", "Intelligence"),
        ("Perception 0", "Perception"),
        ("Strength +1", "Strength"),
    ]


@pytest.mark.usefixtures("preview")
def test_an_animal_rolls_cunning() -> None:
    saga, aelfric = _saga()
    aelfric.animal = AnimalForm("clawed", "Dog", "Dog")
    _begin(saga)

    options = _fields(_form(saga, aelfric))["characteristic"].options

    assert options[0] == ("Cunning 0", "Intelligence")


@pytest.mark.usefixtures("preview")
def test_an_animals_roll_says_cunning_on_its_card_and_diary_line() -> None:
    # Cunning stands wherever Intelligence is called for (DE p. 436).
    saga, aelfric = _saga()
    aelfric.animal = AnimalForm("clawed", "Dog", "Dog")
    book = _begin(saga)
    request = chronicle.RollRequest(
        character_id="aelfric", sheet=chronicle.SheetRoll("Intelligence", "Brawl")
    )

    roll = chronicle.free_roll(book, saga, saga.sessions[0], request, by=HOST)

    assert chronicle.terms_of(roll.body)[0] == ("Cunning", 0)
    assert "Cunning +0" in chronicle.line(roll, {})
    assert "Intelligence" not in chronicle.line(roll, {})


ADVANCED_ONLY = ("modifier", "for_what", "visibility")


@pytest.mark.usefixtures("preview")
def test_quick_hides_other_modifiers_for_and_who_sees_it() -> None:
    saga, aelfric = _saga()
    _begin(saga)
    fields = _fields(_form(saga, aelfric))

    assert form_spec.ADVANCED not in fields  # the form's window adds it
    assert [key for key, f in fields.items() if f.advanced] == list(ADVANCED_ONLY)
    for key in ("characteristic", "ability", "die", "ease_factor"):
        assert form_spec.shown(fields[key], {form_spec.ADVANCED: False}), key


@pytest.mark.usefixtures("preview")
def test_a_hidden_modifier_does_not_count() -> None:
    saga, aelfric = _saga()
    book = _begin(saga)
    step = _form(saga, aelfric)
    typed = {"characteristic": "Strength", "modifier": "5", "advanced": False}

    values = form_spec.result(step.fields(), lambda f: typed.get(f.key, f.value))
    step.apply(values)

    assert chronicle.terms_of(_the_roll_entry(book).body) == [("Strength", 1)]


@pytest.mark.usefixtures("preview")
def test_a_players_roll_is_public_and_the_die_stress_to_start_with() -> None:
    saga, aelfric = _saga()
    _begin(saga)
    saga.sessions[0].castings.append(Casting(player_id=HOST, character_id="aelfric"))
    fields = _fields(_form(saga, aelfric))

    assert fields["visibility"].value == chronicle.PUBLIC
    assert fields["die"].value == free_roll.STRESS


@pytest.mark.usefixtures("preview")
def test_the_storyguides_quick_roll_for_anothers_character_stays_blind() -> None:
    # Quick hides Who sees it; the storyguide's roll still starts Blind
    # (table_rules.default_visibility), so the players don't see it.
    saga, aelfric = _saga()
    book = _begin(saga)
    step = _form(saga, aelfric)
    assert _fields(step)["visibility"].value == chronicle.BLIND
    typed = {"characteristic": "Strength", "advanced": False}

    step.apply(form_spec.result(step.fields(), lambda f: typed.get(f.key, f.value)))

    session = saga.sessions[0]
    assert "roll" not in [e.kind for e in book.seen_by("ana", session)]
    assert "roll" in [e.kind for e in book.seen_by(HOST, session)]


def _the_roll(saga: Saga, character: Character, values: dict[str, object]) -> str:
    step = _form(saga, character)
    assert step.inspector == "The roll"
    assert step.live is not None
    return step.live({"characteristic": "Intelligence", "die": "stress", **values})


@pytest.mark.usefixtures("preview")
def test_the_roll_adds_up_the_sheet_against_the_ease_factor() -> None:
    saga, aelfric = _saga()
    _begin(saga)

    said = _the_roll(
        saga,
        aelfric,
        {
            "characteristic": "Strength",
            "ability": "Athletics",
            "specialty_Athletics": True,
            "ease_factor": 9,
        },
    )

    assert said == (
        "[b]Stress die +5[/] against Ease Factor 9: "
        "Strength +1, Athletics +3, Specialty (climbing) +1."
    )


@pytest.mark.usefixtures("preview")
def test_the_roll_counts_other_modifiers_only_in_advanced() -> None:
    saga, aelfric = _saga()
    _begin(saga)

    quick = _the_roll(saga, aelfric, {"modifier": 2, "die": "simple"})
    advanced = _the_roll(saga, aelfric, {"modifier": 2, "advanced": True})

    assert quick == "[b]Simple die +0[/]: Intelligence +0."
    assert advanced == "[b]Stress die +2[/]: Intelligence +0, Modifier +2."


@pytest.mark.usefixtures("preview")
def test_the_roll_says_an_untrained_abilitys_botch_dice_and_an_animals_cunning():
    saga, aelfric = _saga()
    aelfric.animal = AnimalForm("clawed", "Dog", "Dog")
    _begin(saga)

    said = _the_roll(
        saga, aelfric, {"ability": sheet_roll.UNTRAINED, "untrained": "Stealth"}
    )

    assert said == (
        "[b]Stress die +0[/]: Cunning +0, Stealth (no score) +0, three more botch dice."
    )


def test_rolling_saves_nothing_of_the_saga() -> None:
    assert more.REFRESH["sheet_roll"].saves is False
