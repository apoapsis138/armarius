"""Small wording slips the UI review found, fixed in the core both
front-ends draw: "an" before a vowel in an Add title, "1 point" not
"1 points", and a templated Ability named as the book does (the Seasons
log's dash is test_seasons')."""

from __future__ import annotations

from ars_magica_manager import catalog, dice_text, economics, faith, health
from ars_magica_manager.commands import Choose, Form
from ars_magica_manager.forms import ability as ability_forms
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.forms import familiar as familiar_forms
from ars_magica_manager.forms import inhabitant as inhabitant_forms
from ars_magica_manager.forms import lab_item as lab_item_forms
from ars_magica_manager.forms import library as library_forms
from ars_magica_manager.forms import possession as possession_forms
from ars_magica_manager.markup import plural
from ars_magica_manager.models import Character, Saga
from ars_magica_manager.rules import aging as aging_rules
from ars_magica_manager.rules import divine_build, tme_books
from ars_magica_manager.seasons import character_effects as effects
from ars_magica_manager.sheets import character as character_sheet
from ars_magica_manager.sheets import laboratory as lab_sheet


def test_an_add_title_takes_an_before_a_vowel():
    assert possession_forms.form_title("armor", None) == "Add an Armor"
    assert possession_forms.form_title("item", None) == "Add an Item"
    assert possession_forms.form_title("weapon", None) == "Add a Weapon"


def test_personal_gear_asks_for_an_armor():
    ops = character_forms.inventory_ops(Character(id="c1", name="Ash", type="grog"))
    assert ops.add is not None
    add = ops.add()
    assert isinstance(add, Choose)
    form = add.apply("armor")
    assert isinstance(form, Form) and form.title == "Add an Armor"


def test_plural_says_one_point_and_keeps_halves():
    assert plural(1, "point") == "1 point"
    assert plural(1.0, "point") == "1 point"
    assert plural(0, "point") == "0 points"
    assert plural(2.5, "point") == "2.5 points"
    assert plural(3.0, "point") == "3 points"


def test_plural_writes_large_and_long_numbers_out_plainly():
    assert plural(1_500_000.0, "pound") == "1500000 pounds"
    assert plural(1_234_567.5, "pound") == "1234567.5 pounds"
    assert plural(2 / 3, "pound") == "0.67 pounds"
    assert plural(1.001, "pound") == "1 pound"
    assert plural(-0.001, "point") == "0 points"


def test_a_wound_takes_an_before_a_vowel():
    assert health._wound_label("incapacitating") == "an Incapacitating Wound"
    assert health._wound_label("light") == "a Light Wound"


def test_an_aging_summary_counts_its_points():
    one = aging_rules.AgingResult("c1", 13, 9, apparent=True, points={"strength": 1})
    assert effects._aging_summary(one) == "apparent age +1, 1 Aging Point"
    two = aging_rules.AgingResult("c1", 13, 9, apparent=True, any_points=2)
    assert effects._aging_summary(two) == "apparent age +1, 2 Aging Points"


def test_a_laboratory_characteristics_details_say_entered():
    row = lab_sheet.Characteristic("safety", "Safety", 1, 0, 0, ())
    text = lab_sheet.characteristic_text(row)
    assert "Entered:" in text and "Typed" not in text


def _area_lore():
    return next(e for e in catalog.load_ability_catalog() if e.id == "ab_area_lore")


def test_a_templated_ability_reads_without_its_braces():
    entry = _area_lore()
    assert ability_forms.ability_choice(entry).label.startswith(
        "Area Lore: (Region)  \\[General]"
    )
    assert "{" not in familiar_forms._ability_label(entry)


def test_a_books_ability_list_reads_without_its_braces():
    saga = Saga(id="s", name="S")
    fields = {f.key: f for f in library_forms.book_fields(saga, None, "")}
    labels = dict(fields["ability"].options)
    assert labels["Area Lore: (Region)"] == "Area Lore: {region}"
    assert "{" not in fields["ability_detail"].placeholder


def test_an_unknown_age_says_so_with_a_dash():
    ash = Character(id="c1", name="Ash", type="grog")
    text = character_sheet.info_left_text(Saga(id="s", name="S"), ash)
    assert "(unknown — set Year Born)" in text and " -- " not in text


def test_a_new_inhabitant_reads_with_a_dash():
    assert inhabitant_forms.NEW_PERSON == "(New person — not from a character sheet)"
    assert inhabitant_forms.NEW_ANIMAL == "(New animal — not from a character sheet)"


def test_a_die_entered_by_hand_says_entered():
    assert dice_text.typed(7) == "Die 7 (entered)"
    assert dice_text.typed(0, botched=True) == "Die 0 (entered), a botch"


def test_a_magic_item_names_its_points_fields_first():
    labels = [f.label for f in lab_item_forms.points_fields(10, None)]
    assert "Points for Specialization 1" in labels
    assert "Points for Characteristic 1" in labels
    assert not any(label.endswith(" points") for label in labels)


def test_one_faith_point_won_is_singular():
    character = Character(id="c1", name="Ash", type="grog")
    saga = Saga(id="s", name="S", characters=[character])
    assert "1 Faith Point." in faith.gain_in_play(saga, character, 0, 1)


def test_a_cherubs_power_costs_one_point():
    one = divine_build.AngelicPower("Word", (1,), 0, "Mentem")
    assert one.cost_text() == "1 point"
    more = divine_build.AngelicPower("Word", (1,), 0, "Mentem", more=True)
    assert more.cost_text() == "1 or more points"
    assert divine_build.AngelicPower("Word", (1, 3), 0, "Mentem").cost_text() == (
        "1 or 3 points"
    )


def test_the_magic_savings_rule_says_entered():
    assert economics.MAGIC_RULE.endswith("and any entered")


def test_the_magic_savings_working_says_entered():
    found = tme_books.magic_savings(
        5,
        [],
        0,
        points=0,
        grain=0,
        care="",
        share="",
        provisions_room=0.0,
    )
    assert tme_books.breakdown_text(found) == "entered 5"
