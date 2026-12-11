"""Every way a character comes to know a General spell gives it a level
(DE pp. 313-314): character creation's typed level, a pack's printed
level, Known Spells' Add, Twilight comprehension and the templates each
make the character's own version at that level."""

from __future__ import annotations

from test_character_edit_forms import run

from ars_magica_manager import catalog, character_templates, creation
from ars_magica_manager import spells as spl
from ars_magica_manager.book_packs import builder
from ars_magica_manager.book_packs import templates as pack_templates
from ars_magica_manager.commands import Act, Choose, Form
from ars_magica_manager.forms import spell as spell_forms
from ars_magica_manager.forms import twilight
from ars_magica_manager.forms import worksheet as worksheet_forms
from ars_magica_manager.models import (
    ArtScore,
    Character,
    CharacterTemplateDef,
    Covenant,
    Saga,
    Spell,
)
from ars_magica_manager.rules import creation_magus, general_spells
from ars_magica_manager.rules.xp import art_xp

WIND = "spell_wind_of_mundane_silence"
WARD = "spell_circular_ward_against_demons"
MAINTAINING = "spell_maintaining_the_demanding_spell"


def _saga() -> Saga:
    magus = Character(id="m", name="Tiberius", type="magus", covenant_id="cov")
    magus.arts = {"perdo": ArtScore(xp=art_xp(10)), "vim": ArtScore(xp=art_xp(10))}
    return Saga(
        id="s",
        name="S",
        covenants=[Covenant("cov", "s", "Keep")],
        characters=[magus],
        spells=[Spell("bolt", "Bolt", "Creo", "Ignem", level=15)],
    )


def _known(saga: Saga, character: Character) -> list[tuple[str, int | None]]:
    """Each spell the character knows: its name and level."""
    found = []
    for k in character.spells_known:
        spell = catalog.find_spell(saga, k.spell_id)
        assert spell is not None
        found.append((spell.name, spell.level))
    return found


def _owns(character: Character, spell_id: str) -> bool:
    return any(s.id == spell_id for s in character.invented_spells)


# -- character creation --


def test_creation_learns_a_general_spell_as_its_own_version():
    saga = _saga()
    magus = saga.characters[0]
    step = worksheet_forms.learn_spell(saga, magus, creation_magus.SPELLS_STEP)
    run(step, WIND, {"level": "15"})
    assert _known(saga, magus) == [("Wind of Mundane Silence (15)", 15)]
    version_id = magus.spells_known[0].spell_id
    assert _owns(magus, version_id)
    # The step's record is of the version, at the level typed.
    [entry] = magus.creation_xp
    assert (entry.target, entry.xp) == (version_id, 15)


def test_creation_learns_a_spell_with_a_level_as_it_is():
    saga = _saga()
    magus = saga.characters[0]
    step = worksheet_forms.learn_spell(saga, magus, creation_magus.SPELLS_STEP)
    run(step, "bolt")
    assert _known(saga, magus) == [("Bolt", 15)]
    assert magus.invented_spells == []


def test_forgetting_a_creation_general_spell_drops_its_version():
    saga = _saga()
    magus = saga.characters[0]
    creation.learn_creation_spell(saga, magus, creation_magus.SPELLS_STEP, WIND, 15)
    [entry] = magus.creation_xp
    creation.forget_creation_spell(saga, magus, entry)
    assert magus.spells_known == [] and magus.invented_spells == []


ALREADY = "Tiberius knows Wind of Mundane Silence (15) already."


def test_creation_refuses_a_general_spell_at_a_level_already_known():
    saga = _saga()
    magus = saga.characters[0]
    run(
        worksheet_forms.learn_spell(saga, magus, creation_magus.SPELLS_STEP),
        WIND,
        {"level": "15"},
    )
    again = worksheet_forms.learn_spell(saga, magus, creation_magus.SPELLS_STEP)
    assert run(again, WIND, {"level": "15"}) == ("refused", ALREADY)
    assert len(magus.creation_xp) == 1


def test_creation_never_records_a_version_known_before():
    # Recorded, forgetting the step would take away a spell known before it.
    saga = _saga()
    magus = saga.characters[0]
    spl.learn_at_level(saga, magus, WIND, 15)
    creation.learn_creation_spell(saga, magus, creation_magus.SPELLS_STEP, WIND, 15)
    assert magus.creation_xp == []
    assert _known(saga, magus) == [("Wind of Mundane Silence (15)", 15)]


# -- Known Spells' Add --


def test_add_asks_the_level_of_a_general_spell():
    saga = _saga()
    magus = saga.characters[0]
    ops = spell_forms.known_spell_ops(saga, magus)
    assert ops.add is not None
    step = ops.add()
    assert isinstance(step, Choose)
    asked = step.apply(WIND)
    assert isinstance(asked, Form)
    assert [f.key for f in asked.fields()] == ["level"]
    assert run(asked, {"level": "0"}) == (
        "refused",
        "A General spell's level is 1 or more.",
    )
    run(asked, {"level": "25"})
    assert _known(saga, magus) == [("Wind of Mundane Silence (25)", 25)]
    assert _owns(magus, magus.spells_known[0].spell_id)


def test_add_needs_a_level_for_a_general_spell():
    saga = _saga()
    magus = saga.characters[0]
    ops = spell_forms.known_spell_ops(saga, magus)
    assert ops.add is not None
    assert run(ops.add(), WIND, {"level": ""}) == (
        "refused",
        "A General spell's level is 1 or more.",
    )
    assert magus.spells_known == []


def test_add_refuses_a_general_spell_at_a_level_already_known():
    saga = _saga()
    magus = saga.characters[0]
    spl.learn_at_level(saga, magus, WIND, 15)
    ops = spell_forms.known_spell_ops(saga, magus)
    assert ops.add is not None
    assert run(ops.add(), WIND, {"level": "15"}) == ("refused", ALREADY)
    assert len(magus.spells_known) == 1


def test_edit_refuses_a_level_already_known():
    saga = _saga()
    magus = saga.characters[0]
    spl.learn(saga, magus, WIND)  # known from before, at no level
    spl.learn_at_level(saga, magus, WIND, 15)
    ops = spell_forms.known_spell_ops(saga, magus)
    assert run(ops.edit(0), {"level": "15"}) == ("refused", ALREADY)
    assert len(magus.invented_spells) == 1


def test_add_learns_a_spell_with_a_level_at_once():
    saga = _saga()
    magus = saga.characters[0]
    ops = spell_forms.known_spell_ops(saga, magus)
    assert ops.add is not None
    assert run(ops.add(), "bolt") is None
    assert _known(saga, magus) == [("Bolt", 15)]


# -- Twilight comprehension --


def _comprehended(spell_id: str, **more: object) -> dict[str, object]:
    return {
        "comprehended": True,
        "points": 3,
        "effect": twilight.SPELL,
        "spell": spell_id,
        **more,
    }


def test_twilight_asks_the_level_only_for_a_general_spell():
    saga = _saga()
    magus = saga.characters[0]
    [field] = [f for f in twilight.fields(saga, magus) if f.key == "spell_level"]
    assert field.show_if is not None
    assert field.show_if(_comprehended(WIND))
    assert not field.show_if(_comprehended("spell_pilum_of_fire"))
    assert not field.show_if({**_comprehended(WIND), "comprehended": False})


def test_twilight_refuses_a_general_spell_without_a_level():
    assert twilight.problem(_comprehended(WIND)) == (
        "Type the level Wind of Mundane Silence is learned at."
    )


def test_twilight_checks_the_general_spells_level_against_the_points():
    assert twilight.problem(_comprehended(WIND, spell_level=20)) == (
        "The spell should be of 3 magnitudes; Wind of Mundane Silence at "
        "level 20 is of 4."
    )
    assert twilight.problem(_comprehended(WIND, spell_level=15)) is None


def test_twilight_comprehension_learns_its_own_version():
    saga = _saga()
    magus = saga.characters[0]
    told = twilight.apply(saga, magus, _comprehended(WIND, spell_level=15))
    assert _known(saga, magus) == [("Wind of Mundane Silence (15)", 15)]
    assert _owns(magus, magus.spells_known[0].spell_id)
    assert "Wind of Mundane Silence (15) learned." in " ".join(told)


def test_twilight_refuses_a_spell_already_known():
    saga = _saga()
    magus = saga.characters[0]
    spl.learn_at_level(saga, magus, WIND, 15)
    form = twilight.resolve_twilight_form(saga, magus)
    assert form.validate is not None
    assert form.validate(_comprehended(WIND, spell_level=15)) == ALREADY
    assert form.validate(_comprehended(WIND, spell_level=10, points=2)) is None


def test_twilight_names_a_general_spell_by_its_level_not_none():
    saga = _saga()
    [field] = [f for f in twilight.fields(saga, saga.characters[0]) if f.key == "spell"]
    label = {v: k for k, v in field.options}[WIND]
    assert "None" not in label and "General" in label


# -- the pack builder --


def test_a_pack_magus_knows_a_general_spell_at_its_printed_level():
    b = builder.Builder("Test", source="ArM5")
    magus = Character(id="x", name="Xenia", type="magus")
    b.saga.characters.append(magus)
    b.stats(
        magus,
        {
            "spells": [
                ("Wind of Mundane Silence", "PeVi", 20, 1),
                ("Circular Ward Against Demons", "ReVi", None, 0),
            ]
        },
    )
    assert _known(b.saga, magus) == [
        ("Wind of Mundane Silence (20)", 20),
        ("Circular Ward Against Demons", None),
    ]
    assert _owns(magus, magus.spells_known[0].spell_id)
    assert magus.spells_known[0].mastery_score == 1


def test_the_pack_template_keeps_a_general_spell_and_its_level():
    b = builder.Builder("Test", source="ArM5")
    magus = Character(id="x", name="Xenia", type="magus")
    b.saga.characters.append(magus)
    b.stats(magus, {"spells": [("Wind of Mundane Silence", "PeVi", 20, 1)]})
    entry = pack_templates.template_of(magus, b.saga)
    assert entry["spells"] == [{"mastery": 1, "spell_id": WIND, "level": 20}]


# -- the templates --


def _from_template(template: CharacterTemplateDef) -> tuple[Saga, Character]:
    saga = _saga()
    character = Character(id="t", name="T", type="magus")
    saga.characters.append(character)
    character_templates.apply(saga, character, template)
    return saga, character


def test_the_criamon_template_knows_its_general_spells_at_level_20():
    template = character_templates.find("tpl_criamon")
    assert template is not None
    saga, character = _from_template(template)
    known = _known(saga, character)
    assert ("Wind of Mundane Silence (20)", 20) in known
    assert ("Circular Ward Against Demons (20)", 20) in known
    assert not any(level is None for _, level in known)


def test_a_template_level_on_a_spell_that_has_one_is_left_alone():
    saga = _saga()
    character = Character(id="t", name="T", type="magus")
    entry = {"spell_id": "spell_pilum_of_fire", "level": 20}
    known = character_templates._known_spell(saga, character, entry)
    assert known.spell_id == "spell_pilum_of_fire"
    assert character.invented_spells == []


def test_galerius_knows_maintaining_the_demanding_spell_at_level_20():
    template = character_templates.find("ant_galerius_of_house_guernicus")
    assert template is not None
    saga, character = _from_template(template)
    known = _known(saga, character)
    assert ("Maintaining the Demanding Spell (20)", 20) in known
    assert not any(level is None for _, level in known)
    version = next(
        k
        for k in character.spells_known
        if general_spells.general_of(saga, catalog.find_spell(saga, k.spell_id))
    )
    assert _owns(character, version.spell_id)


def test_worksheet_picker_starts_within_the_creation_lab_total():
    saga = _saga()
    magus = saga.characters[0]
    step = worksheet_forms.learn_spell(saga, magus, creation_magus.SPELLS_STEP)
    assert step.starts_on == {"Within their Lab Total": True}
    entries = {choice.value: dict(choice.facets) for choice in step.choices()}
    assert not entries["bolt"].get("Within their Lab Total")
    assert entries[WIND]["Within their Lab Total"]


def test_one_step_save_trades_a_spell_for_a_general_spell_using_gild_points():
    from ars_magica_manager import step_abilities as sa
    from ars_magica_manager.models import VirtueFlawInstance
    from ars_magica_manager.rules.creation_access import GILD_POOL
    from ars_magica_manager.worksheet_feedback import meters

    saga = _saga()
    magus = saga.characters[0]
    magus.virtues_flaws.append(VirtueFlawInstance("vf_gild_trained"))
    creation.learn_creation_spell(saga, magus, creation_magus.SPELLS_STEP, "bolt", 15)
    changes = sa.SpellChanges(added=[(WIND, 10, True)], removed={"bolt"})
    command = sa.save_command(
        magus, "apprenticeship", {"Creo": 5}, {}, saga=saga, spells=changes
    )
    assert isinstance(command, Act)
    command.apply()
    assert _known(saga, magus) == [("Wind of Mundane Silence (10)", 10)]
    assert [(m.spent, m.total) for m in meters(saga, magus, "apprenticeship")] == [
        (5, 240),
        (0, 120),
        (10, 60),
    ]
    assert magus.creation_xp[-1].note == GILD_POOL
    magus.virtues_flaws.clear()
    assert meters(saga, magus, "apprenticeship")[1].spent == 10
