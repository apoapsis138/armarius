"""Setting the level of a General spell a character knows at no level (DE
pp. 313-314): the character's own version at that level, and the rules
that refuse until it is set."""

from __future__ import annotations

from typing import Any

from test_character_edit_forms import run
from test_magic_combat import caster_fight, flambeau, typed

from ars_magica_manager import catalog
from ars_magica_manager import spells as spl
from ars_magica_manager.commands import Form
from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.forms import spell as spell_forms
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Book,
    Character,
    Covenant,
    ExperimentalEffect,
    KnownSpell,
    MasteryAbility,
    Saga,
    SeasonPlan,
    Spell,
)
from ars_magica_manager.rules import book_seasons as bs
from ars_magica_manager.rules import fight as rules
from ars_magica_manager.rules import general_spells
from ars_magica_manager.rules.xp import ability_xp, art_xp
from ars_magica_manager.sheets import character as cs


def _saga() -> Saga:
    magus = Character(id="m", name="Tiberius", type="magus", covenant_id="cov")
    magus.arts = {"creo": ArtScore(xp=art_xp(5)), "ignem": ArtScore(xp=art_xp(5))}
    magus.abilities = [
        Ability("Dead Language: Latin", xp=ability_xp(4)),
        Ability("Profession: Scribe", xp=ability_xp(1)),
    ]
    magus.spells_known = [
        KnownSpell(
            "ward",
            mastery_score=2,
            mastery_xp=15,
            mastery_abilities=[MasteryAbility("Fast Casting", 1, 5)],
        ),
        KnownSpell("bolt"),
    ]
    return Saga(
        id="s",
        name="S",
        covenants=[Covenant("cov", "s", "Keep")],
        characters=[magus],
        spells=[
            Spell("ward", "Ward against Fire", "Rego", "Ignem", source="ArM5"),
            Spell("bolt", "Bolt", "Creo", "Ignem", level=15),
        ],
    )


# -- the factory --


def test_setting_the_level_makes_the_characters_own_version():
    saga = _saga()
    magus = saga.characters[0]
    known = spl.set_known_level(saga, magus, magus.spells_known[0], 15)
    version = catalog.find_spell(saga, known.spell_id)
    assert version is not None and version in magus.invented_spells
    assert (version.name, version.level, version.source) == (
        "Ward against Fire (15)",
        15,
        "ArM5",
    )
    assert (version.technique, version.form) == ("Rego", "Ignem")
    # Mastery moves with it; the General spell itself is unchanged.
    assert (known.mastery_score, known.mastery_xp) == (2, 15)
    assert [a.name for a in known.mastery_abilities] == ["Fast Casting"]
    assert saga.spells[0].level is None


def test_the_lab_texts_own_copy_is_the_same_factory():
    saga = _saga()
    magus = saga.characters[0]
    model = Spell("x", "Bolt", "Creo", "Ignem", level=10, range="Voice")
    copy = spl.own_copy(saga, magus, model, "Invented")
    assert (copy.name, copy.level, copy.range, copy.source) == (
        "Bolt",
        10,
        "Voice",
        "Invented",
    )
    assert copy.id != "x" and copy in magus.invented_spells


# -- Known Spells' Edit --


def _level_field(form: object) -> DialogField | None:
    assert isinstance(form, Form)
    return next((f for f in form.fields() if f.key == "level"), None)


def test_edit_offers_a_level_only_for_a_general_spell_known_at_no_level():
    saga = _saga()
    magus = saga.characters[0]
    ops = spell_forms.known_spell_ops(saga, magus)
    assert ops.edit is not None
    assert _level_field(ops.edit(0)) is not None
    assert _level_field(ops.edit(1)) is None  # Bolt has its level


def test_edit_refuses_a_level_below_one():
    saga = _saga()
    magus = saga.characters[0]
    ops = spell_forms.known_spell_ops(saga, magus)
    assert ops.edit is not None
    assert run(ops.edit(0), {"level": "0"}) == (
        "refused",
        "A General spell's level is 1 or more.",
    )
    assert magus.spells_known[0].spell_id == "ward"


def test_edit_sets_the_level_and_it_is_then_locked():
    saga = _saga()
    magus = saga.characters[0]
    ops = spell_forms.known_spell_ops(saga, magus)
    assert ops.edit is not None
    run(ops.edit(0), {"level": "10", "mastery_score": "3"})
    known = magus.spells_known[0]
    version = catalog.find_spell(saga, known.spell_id)
    assert version is not None and version.name == "Ward against Fire (10)"
    assert known.mastery_score == 3
    assert _level_field(ops.edit(0)) is None
    # Left blank, the spell stays as it was.
    saga = _saga()
    magus = saga.characters[0]
    ops = spell_forms.known_spell_ops(saga, magus)
    assert ops.edit is not None
    run(ops.edit(0), {})
    assert magus.spells_known[0].spell_id == "ward" and not magus.invented_spells


# -- the sheet --


def test_the_sheet_marks_a_general_spell_known_at_no_level():
    saga = _saga()
    rows = cs.spell_table(saga, saga.characters[0])
    assert [r.level_text for r in rows] == [general_spells.LEVEL_NOT_SET, "15"]


# -- the refusals --


def test_casting_it_in_a_fight_is_refused_until_its_level_is_set():
    magus = flambeau(rego=55, ignem=55)
    saga, fight = caster_fight(typed("Giant"), magus)
    saga.spells = [Spell("ward", "Ward against Fire", "Rego", "Ignem")]
    magus.spells_known = [KnownSpell("ward")]
    every = rules.units(saga, fight)
    blow = rules.Blow(rules.CAST, "giant", spell="ward")
    odds = rules.spell_odds(saga, fight, every["marcus"], every["giant"], blow)
    assert odds is not None
    assert odds.blocked == general_spells.not_set_reason("Ward against Fire")


def test_writing_a_casting_tablet_is_refused_until_its_level_is_set():
    saga = _saga()
    magus = saga.characters[0]
    plan = SeasonPlan("m", 1220, "Spring", bs.WRITE_TABLET, spell_id="ward")
    found, work = bs.work(saga, magus, plan)
    assert found == [general_spells.not_set_reason("Ward against Fire")]
    assert work is None


def _general_book(kind: str, **kw: Any) -> Book:
    return Book(
        "gen",
        f"{kind}: Ward against Fire",
        kind,
        spell_id="ward",
        owner_kind="covenant",
        owner_id="cov",
        **kw,
    )


def test_copying_a_text_of_a_general_spell_at_no_level_is_refused():
    for kind in ("Lab Text", "Casting Tablet"):
        saga = _saga()
        saga.books = [_general_book(kind)]
        plan = SeasonPlan("m", 1220, "Spring", bs.COPY_TEXTS, book_id="gen")
        found, work = bs.work(saga, saga.characters[0], plan)
        assert found == [
            general_spells.text_not_set_reason(f"{kind}: Ward against Fire")
        ]
        assert work is None
    # With the text's own level it is copied at that level.
    saga = _saga()
    saga.books = [_general_book("Lab Text", level=15)]
    plan = SeasonPlan("m", 1220, "Spring", bs.COPY_TEXTS, book_id="gen")
    found, work = bs.work(saga, saga.characters[0], plan)
    assert found == [] and work is not None and work.copies == 4  # 60 / 15


def test_rewriting_a_text_of_a_general_spell_at_no_level_is_refused():
    saga = _saga()
    saga.books = [_general_book("Lab Text", raw=True, author_id="m")]
    plan = SeasonPlan("m", 1220, "Spring", bs.REWRITE_TEXTS)
    found, work = bs.work(saga, saga.characters[0], plan)
    assert found == [general_spells.text_not_set_reason("Lab Text: Ward against Fire")]
    assert work is None


def test_rewriting_passes_over_a_general_text_at_no_level():
    saga = _saga()
    saga.books = [
        _general_book("Lab Text", raw=True, author_id="m", year_published=1200),
        Book(
            "bolt-text",
            "Lab Text: Bolt",
            "Lab Text",
            raw=True,
            author_id="m",
            spell_id="bolt",
            year_published=1210,
        ),
    ]
    plan = SeasonPlan("m", 1220, "Spring", bs.REWRITE_TEXTS)
    found, work = bs.work(saga, saga.characters[0], plan)
    assert found == [] and work is not None and work.rewritten == ["bolt-text"]


def test_the_version_keeps_the_general_spells_effects_and_page():
    saga = _saga()
    magus = saga.characters[0]
    saga.spells[0].page = "158"
    saga.spells[0].experimental_effects = [ExperimentalEffect(description="Glows")]
    known = spl.set_known_level(saga, magus, magus.spells_known[0], 15)
    version = catalog.find_spell(saga, known.spell_id)
    assert version is not None and version.page == "158"
    assert [e.description for e in version.experimental_effects] == ["Glows"]
    assert version.experimental_effects[0] is not saga.spells[0].experimental_effects[0]


def test_cast_a_spell_lists_a_version_and_an_unset_spell_plainly():
    saga = _saga()
    magus = saga.characters[0]
    magus.spells_known[0] = spl.set_known_level(saga, magus, magus.spells_known[0], 15)
    magus.spells_known.append(KnownSpell("ward"))
    labels = [label for label, _ in rules.spells_of(saga, magus)]
    assert labels == [
        "Ward against Fire (15)",
        "Bolt (15)",
        f"Ward against Fire ({general_spells.LEVEL_NOT_SET})",
    ]


def test_a_teacher_at_no_level_is_named():
    assert general_spells.not_set_reason("Ward", "Valeria") == (
        "Valeria knows Ward, a General spell, at no level: set its level first "
        "(Known Spells, Edit)."
    )
