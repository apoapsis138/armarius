"""Small wording slips the UI review found, fixed in the core both
front-ends draw: "an" before a vowel in an Add title, "1 point" not
"1 points", and a templated Ability named as the book does (the Seasons
log's dash is test_seasons')."""

from __future__ import annotations

from ars_magica_manager import catalog, health
from ars_magica_manager.commands import Choose, Form
from ars_magica_manager.forms import ability as ability_forms
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.forms import familiar as familiar_forms
from ars_magica_manager.forms import library as library_forms
from ars_magica_manager.forms import possession as possession_forms
from ars_magica_manager.markup import plural
from ars_magica_manager.models import Character, Saga
from ars_magica_manager.rules import aging as aging_rules
from ars_magica_manager.seasons import character_effects as effects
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
