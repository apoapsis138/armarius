"""A known spell's Magical Focus answer is Always, Never or Depends on the
target (DE p. 94: a focus covers a field, so a spell may be within it on one
cast and not the next); one resolver decides whether a cast counts it."""

from dataclasses import asdict

import pytest

from ars_magica_manager import character_templates, spells, storage
from ars_magica_manager.forms import cast_spell
from ars_magica_manager.models import (
    ArtScore,
    Character,
    Characteristics,
    FocusAnswer,
    KnownSpell,
    Saga,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import magical_focus
from tests.test_magical_focus import _cast_values, _fighting_saga


@pytest.mark.parametrize(("old", "answer"), [(True, "always"), (False, "never")])
def test_an_old_tick_loads_as_always_or_never(old: bool, answer: str):
    known = KnownSpell.from_dict({"spell_id": "x", "in_focus": old})
    assert known.focus == answer


def test_a_known_spell_saves_its_answer_and_not_the_old_tick():
    saved = asdict(KnownSpell("x", focus="depends"))
    assert saved["focus"] == "depends" and "in_focus" not in saved
    assert KnownSpell.from_dict(saved).focus == "depends"
    assert KnownSpell.from_dict({"spell_id": "x"}).focus == "never"


@pytest.mark.parametrize(
    ("answer", "ticked", "counts"),
    [
        ("always", False, True),
        ("always", True, True),
        ("never", False, False),
        ("never", True, False),
        ("depends", False, False),
        ("depends", True, True),
        (None, False, False),
        (None, True, True),
    ],
)
def test_a_cast_counts_the_focus_by_its_answer_or_its_tick(
    answer: FocusAnswer | None, ticked: bool, counts: bool
):
    """None is a Spontaneous spell, which has no answer: its tick decides."""
    known = None if answer is None else KnownSpell("x", focus=answer)
    assert magical_focus.counts(known, ticked) is counts


def test_a_cast_with_no_tick_counts_a_depends_spell_outside_the_focus():
    assert not magical_focus.counts(KnownSpell("x", focus="depends"))
    assert magical_focus.counts(KnownSpell("x", focus="always"))


def _magus(
    arts: str | None = "Animal", vf_id: str = "vf_minor_magical_focus"
) -> Character:
    params = {"focus": "Birds"} | ({"arts": arts} if arts is not None else {})
    return Character(
        id="m",
        name="Magus",
        type="magus",
        covenant_id="c",
        characteristics=Characteristics(),
        arts={"muto": ArtScore(xp=30)},
        virtues_flaws=[VirtueFlawInstance(vf_id, params=params)],
    )


SHAPE = Spell("shape", "Shape of the Woodland Bird", "Muto", "Animal", level=15)
FLAME = Spell(
    "flame", "Bird to Flame", "Muto", "Corpus", level=15, requisites=["Animal"]
)
PILUM = Spell("pilum", "Pilum of Fire", "Creo", "Ignem", level=20)
WARD = Spell("ward", "Purification of the Festering Wounds", "Creo", "Corpus", level=20)


@pytest.mark.parametrize(
    ("arts", "spell", "answer"),
    [
        ("Animal", SHAPE, "depends"),
        ("Animal", FLAME, "depends"),
        ("Animal", PILUM, "never"),
        ("Muto", PILUM, "never"),
        ("Creo", PILUM, "depends"),
        ("Muto, Animal", FLAME, "depends"),
        ("Creo, Ignem", WARD, "never"),
        ("", PILUM, "depends"),
        (None, PILUM, "depends"),
        ("Animl", PILUM, "depends"),
    ],
)
def test_a_new_spell_starts_at_depends_when_its_arts_touch_the_focus(
    arts: str | None, spell: Spell, answer: str
):
    """Blank or unreadable Arts can't rule a spell out, so it is asked."""
    assert magical_focus.starting_answer(_magus(arts), spell) == answer


def test_without_a_focus_a_new_spell_is_never_within_it():
    magus = _magus()
    magus.virtues_flaws.clear()
    assert magical_focus.starting_answer(magus, SHAPE) == "never"


def test_mythic_blood_s_focus_records_no_arts_so_asks():
    assert magical_focus.starting_answer(_magus(None, "vf_mythic_blood"), PILUM) == (
        "depends"
    )


def test_learning_a_spell_gives_it_its_starting_answer():
    magus = _magus()
    saga = Saga(id="s", name="S", characters=[magus], spells=[SHAPE, PILUM])
    assert spells.learn(saga, magus, "shape") and spells.learn(saga, magus, "pilum")
    assert [k.focus for k in magus.spells_known] == ["depends", "never"]


def _blast(focus: FocusAnswer, **values: object) -> tuple[Saga, dict[str, object]]:
    """DE p. 94's magus casting Blast (MuAn, Ignem requisite) with Cast a
    Spell, its Focus answer `focus`."""
    saga, magus = _fighting_saga()
    magus.spells_known[0].focus = focus
    return saga, _cast_values(saga, magus, how=cast_spell.FORMULAIC, **values)


def _total(saga: Saga, values: dict[str, object]) -> int:
    return int(cast_spell.casting(saga, values).score.total)


def test_cast_a_spell_counts_a_depends_spell_s_focus_only_when_ticked():
    """Ignem 10 is its lowest applicable Art, counted again (DE p. 94)."""
    saga, plain = _blast("depends")
    assert _total(saga, plain | {"in_focus": True}) - _total(saga, plain) == 10


@pytest.mark.parametrize(("focus", "counted"), [("always", 10), ("never", 0)])
def test_cast_a_spell_ignores_the_tick_on_an_always_or_never_spell(
    focus: FocusAnswer, counted: int
):
    saga, plain = _blast(focus)
    other, depends = _blast("depends")
    assert _total(saga, plain | {"in_focus": True}) == _total(saga, plain)
    assert _total(saga, plain) - _total(other, depends) == counted


def _tick_shown(saga: Saga, values: dict[str, object]) -> bool:
    caster = saga.character(str(values["caster"]))
    assert caster is not None
    [tick] = [f for f in cast_spell.fields(saga, caster) if f.key == "in_focus"]
    assert tick.show_if is not None
    return tick.show_if(values)


@pytest.mark.parametrize(
    ("focus", "shown"), [("depends", True), ("always", False), ("never", False)]
)
def test_cast_a_spell_shows_the_tick_for_a_depends_spell(
    focus: FocusAnswer, shown: bool
):
    saga, values = _blast(focus)
    assert _tick_shown(saga, values) is shown
    assert _tick_shown(saga, values | {"how": cast_spell.SPONTANEOUS})


@pytest.mark.parametrize("key", ["how", "spell_m"])
def test_cast_a_spell_s_tick_clears_when_the_spell_changes(key: str):
    """Whether a spell is within the Focus is each cast's own answer."""
    saga, values = _blast("depends", in_focus=True)
    caster = saga.character(str(values["caster"]))
    assert caster is not None
    [field] = [f for f in cast_spell.fields(saga, caster) if f.key == key]
    assert field.fills is not None
    assert field.fills(values)["in_focus"] is False


def test_cast_a_spell_s_tick_sits_below_the_target():
    saga, values = _blast("depends")
    caster = saga.character(str(values["caster"]))
    assert caster is not None
    keys = [f.key for f in cast_spell.fields(saga, caster)]
    assert keys.index("in_focus") == keys.index("target") + 1


@pytest.mark.parametrize(
    ("entry", "answer"),
    [
        ({"in_focus": True}, "always"),
        ({"in_focus": False}, "never"),
        ({"focus": "depends"}, "depends"),
        ({"focus": "Allways"}, "depends"),
        ({}, "depends"),
    ],
)
def test_a_template_s_spell_reads_the_old_tick_or_the_answer(
    entry: dict[str, object], answer: str
):
    """A spell the template gives no answer starts as a learnt one does:
    Shape of the Woodland Bird touches the magus's Animal focus."""
    magus = _magus()
    saga = Saga(id="s", name="S", characters=[magus], spells=[SHAPE])
    known = character_templates._known_spell(
        saga, magus, {"spell_id": "shape", **entry}
    )
    assert known.focus == answer


def test_an_old_saga_opens_with_its_ticks_as_answers_and_nothing_reset():
    magus = _magus()
    magus.spells_known = [KnownSpell("shape", focus="always"), KnownSpell("pilum")]
    saga = Saga(id="s", name="S", characters=[magus], spells=[SHAPE, PILUM])
    data = storage.checked(saga)
    for known in data["characters"][0]["spells_known"]:
        known["in_focus"] = known.pop("focus") == "always"
    opened, resets = storage.opened_from_data(data)
    assert resets == []
    assert [k.focus for k in opened.characters[0].spells_known] == ["always", "never"]
