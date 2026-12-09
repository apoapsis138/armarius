"""Character Templates on New Character: the catalog of the
book's ready-to-play characters, filling a sheet from one, and the New
Character form's Template choice."""

import dataclasses

import pytest

from ars_magica_manager import catalog, creation
from ars_magica_manager import character_templates as ct
from ars_magica_manager.arts import ARTS
from ars_magica_manager.forms import creation as creation_forms
from ars_magica_manager.models import Saga
from ars_magica_manager.rules import clergy
from ars_magica_manager.rules import creation_access as access
from ars_magica_manager.rules.clergy import has_church_tab
from ars_magica_manager.rules.creation_characteristics import CHARACTERISTICS
from ars_magica_manager.rules.xp import score_from_xp

TEMPLATES = catalog.load_character_template_catalog()
NAMES = {"area": "Rhine", "second_area": "Alps", "language": "German"}


def test_the_book_has_six_grog_five_companion_and_twelve_magus_templates():
    counts = {kind: len(ct.templates_for(kind)) for kind in ("grog", "companion")}
    assert counts == {"grog": 6, "companion": 5}
    houses = {t.house for t in ct.templates_for("magus")}
    assert houses == set(catalog.load_house_catalog_by_id())
    assert ct.templates_for("mythic companion") == []


def test_new_character_describes_the_template_as_it_is_picked():
    saga = Saga(id="s", name="S", current_year=1220)
    covenant = creation.add_covenant(saga, "Fengheld", "")
    live = creation_forms.new_character_form(saga, covenant.id, "magus").live
    assert live is not None
    magus = ct.templates_for("magus")[0]
    house = catalog.load_house_catalog_by_id()[magus.house or ""].name
    words = live({"type": "magus", creation_forms.template_key("magus"): magus.id})
    assert words.startswith(f"[b]{magus.name}[/] (age {magus.age}, House {house})")
    assert "[b]Best Arts:[/]" in words
    grog = ct.templates_for("grog")[0]
    words = live({"type": "grog", creation_forms.template_key("grog"): grog.id})
    assert "[b]Best Abilities:[/]" in words
    assert "A template is a ready-to-play character" in live({"type": "grog"})
    assert not ct.any_for("covenfolk")
    assert live({"type": "covenfolk"}) == (
        "[dim]The book has no templates for this type.[/]"
    )


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda t: t.id)
def test_a_template_names_only_what_the_catalogs_hold(template):
    vfs = catalog.load_virtue_flaw_catalog_by_id()
    for vf in template.virtues_flaws:
        definition = vfs[vf["vf_id"]]
        assert set(vf["params"]) <= set(definition.parameters), vf
    for ability in template.abilities:
        assert access.ability_def(ability["name"]) is not None, ability
    assert set(template.arts) <= {art.lower() for art in ARTS}
    assert set(template.characteristics) == {key for key, _ in CHARACTERISTICS}
    spells = catalog.load_spell_catalog_by_id()
    for spell in template.spells:
        assert spell.get("spell_id", spell.get("version_of")) in spells, spell
    gear = {w.id for w in catalog.load_weapon_catalog()} | {
        a.id for a in catalog.load_armor_catalog()
    }
    for item in template.equipment:
        assert item["kind"] == "item" or item["gear_id"] in gear, item
    assert (template.house is not None) == (template.type == "magus")


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda t: t.id)
def test_using_a_template_fills_the_sheet_and_puts_it_in_play(template):
    saga = Saga(id="s", name="S", current_year=1220)
    character = creation.add_character(saga, "New", template.type, None)
    ct.apply(saga, character, template, NAMES)

    assert not character.in_creation
    assert character.background.year_born == 1220 - template.age
    for key, score in template.characteristics.items():
        assert getattr(character.characteristics, key) == score
    shown = {a.name: (score_from_xp(a.xp, 5), a.specialty) for a in character.abilities}
    for entry in template.abilities:
        name = entry["name"].format(**NAMES)
        assert shown[name] == (entry["score"], entry.get("specialty")), name
    assert not any("{" in a.name for a in character.abilities)
    for art, entry in template.arts.items():
        assert score_from_xp(character.arts[art].xp, 1) == entry["score"], art
    assert len(character.spells_known) == len(template.spells)
    assert len(character.virtues_flaws) == len(template.virtues_flaws)
    assert len(character.inventory) == len(template.equipment)
    assert character.hermetic.house == template.house
    assert template.name in character.description.biography


def test_xp_toward_the_next_score_and_aging_are_kept():
    """The Grizzled Veteran: Decrepitude 1 (2), Aging Points in three
    Characteristics; the Tremere's Aquam 8 (3)."""
    saga = Saga(id="s", name="S", current_year=1220)
    veteran = creation.add_character(saga, "Vet", "grog", None)
    ct.apply(saga, veteran, ct.find("tpl_grizzled_veteran"), NAMES)
    assert veteran.aging.decrepitude == 1
    assert veteran.aging.decrepitude_points == 5 + 2
    assert veteran.aging.aging_points == {"stamina": 1, "dexterity": 2, "quickness": 2}

    tremere = creation.add_character(saga, "Tre", "magus", None)
    ct.apply(saga, tremere, ct.find("tpl_tremere"), NAMES)
    assert tremere.arts["aquam"].xp == 36 + 3


def test_the_priest_template_is_ordained_a_priest():
    """Social Status Priest is "ordained a priest" (DE p. 104; The Church
    p. 26), so the sheet starts at that grade, a major order."""
    saga = Saga(id="s", name="S", current_year=1220)
    priest = creation.add_character(saga, "Father", "companion", None)
    ct.apply(saga, priest, ct.find("tpl_priest"), NAMES)
    assert priest.church.grade == "Priest"
    assert has_church_tab(priest)


def test_every_template_with_social_status_priest_starts_as_a_priest():
    """Pack templates too (Father Joseph, the cloistered Monk...)."""
    saga = Saga(id="s", name="S", current_year=1220)
    priests = [
        t
        for t in [*TEMPLATES, *catalog.load_pack_template_catalog()]
        if any(vf["vf_id"] == "vf_priest" for vf in t.virtues_flaws)
    ]
    assert len(priests) > 1
    for template in priests:
        character = creation.add_character(saga, "P", template.type, None)
        ct.apply(saga, character, template, NAMES)
        assert character.church.grade == clergy.PRIEST, template.id


def test_a_template_without_orders_leaves_the_character_a_layman():
    saga = Saga(id="s", name="S", current_year=1220)
    veteran = creation.add_character(saga, "Vet", "grog", None)
    ct.apply(saga, veteran, ct.find("tpl_grizzled_veteran"), NAMES)
    assert veteran.church.grade == ""


def test_a_version_the_spell_catalog_lacks_is_added_to_the_saga_once():
    saga = Saga(id="s", name="S", current_year=1220)
    for name in ("One", "Two"):
        character = creation.add_character(saga, name, "magus", None)
        ct.apply(saga, character, ct.find("tpl_criamon"), NAMES)
    assert [s.name for s in saga.spells] == ["Unravelling the Fabric of Imaginem"]
    unravelling = saga.spells[0]
    assert (unravelling.technique, unravelling.form, unravelling.level) == (
        "Perdo",
        "Vim",
        20,
    )


def test_the_criamon_knows_the_catalog_s_piercing_the_magical_veil():
    """DE p. 38 gives the Criamon Piercing the Magical Veil, one of the
    related spells DE p. 367 names, which the catalog now holds."""
    saga = Saga(id="s", name="S", current_year=1220)
    criamon = creation.add_character(saga, "Cri", "magus", None)
    ct.apply(saga, criamon, ct.find("tpl_criamon"), NAMES)
    known = {k.spell_id for k in criamon.spells_known}
    assert "spell_piercing_the_magical_veil_invi" in known
    assert "Piercing the Magical Veil" not in {s.name for s in saga.spells}


def test_armor_and_weapons_take_the_books_figures():
    saga = Saga(id="s", name="S", current_year=1220)
    knight = creation.add_character(saga, "Sir", "companion", None)
    ct.apply(saga, knight, ct.find("tpl_knight"), NAMES)
    armor = next(item for item in knight.inventory if item.kind == "armor")
    assert (armor.name, armor.armor_protection) == ("Full Chain Mail", 9)
    sword = next(item for item in knight.inventory if item.name == "Great Sword")
    assert sword.gear_id == "weapon_great_sword"


# -- the New Character form --


def test_a_pack_template_asks_for_the_names_it_leaves_blank():
    ability = [
        {"name": "Living Language: (Local)", "score": 5},
        {"name": "Area Lore: (Local)", "score": 2},
        {"name": "Living Language: (Local)", "score": 5},
    ]
    template = dataclasses.replace(ct.templates_for("magus")[0], abilities=ability)
    assert ct.blanks(template) == ["living_language_local", "area_lore_local"]
    filled = {"living_language_local": "Saxon", "area_lore_local": "Wessex"}
    assert ct._fill("Area Lore: (Local)", filled) == "Area Lore: Wessex"
    assert ct._fill("Area Lore: (Local)", {}) == "Area Lore: (Local)"
