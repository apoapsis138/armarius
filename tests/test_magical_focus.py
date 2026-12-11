"""A known spell within the Magical Focus (DE p. 94): the lowest Art
actually in its Casting Total, requisites included, counts twice."""

import pytest

from ars_magica_manager import casting_text, catalog, creation
from ars_magica_manager import character_templates as ct
from ars_magica_manager.book_packs import templates as pack_templates
from ars_magica_manager.casting_text import (
    known_spell_casting_lines,
    known_spell_score,
)
from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.forms import cast_spell
from ars_magica_manager.forms import spell as spell_form
from ars_magica_manager.models import (
    ArtScore,
    Character,
    Characteristics,
    Combatant,
    Covenant,
    Fight,
    FightSide,
    FocusAnswer,
    KnownSpell,
    Saga,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import casting, casting_virtues, magical_focus, table_cast
from ars_magica_manager.rules import fight as fight_rules
from ars_magica_manager.rules.xp import art_xp

NAMES = {"area": "Rhine", "second_area": "Alps", "language": "German"}


def _focused(*vf_ids: str) -> Character:
    """DE p. 94's example magus: Muto 14, Animal 18, Ignem 10."""
    return Character(
        id="m",
        name="Magus",
        type="magus",
        covenant_id="c",
        characteristics=Characteristics(),
        arts={
            "muto": ArtScore(xp=art_xp(14)),
            "animal": ArtScore(xp=art_xp(18)),
            "ignem": ArtScore(xp=art_xp(10)),
        },
        virtues_flaws=[VirtueFlawInstance(vf_id=v) for v in vf_ids],
    )


def test_a_requisite_can_be_the_art_counted_twice():
    score = casting.casting_score(
        _focused("vf_major_magical_focus"),
        "Muto",
        "Animal",
        requisites=["Ignem"],
        focus=True,
    )
    assert score.total == 34
    focus = next(ln for ln in score.lines if ln.label.startswith("Magical Focus"))
    assert (focus.label, focus.amount) == ("Magical Focus (Ignem again)", 10)
    assert focus.source == casting.FOCUS_SOURCE


def test_without_a_requisite_the_lower_art_counts_twice():
    score = casting.casting_score(
        _focused("vf_minor_magical_focus"), "Muto", "Animal", focus=True
    )
    assert score.total == 46


@pytest.mark.parametrize(
    "vf_id",
    [
        "vf_major_magical_focus",
        "vf_major_magical_focus_sign_planet",
        "vf_minor_magical_focus",
        "vf_minor_magical_focus_house",
        "vf_mythic_blood",
    ],
)
def test_any_focus_counts_mythic_blood_s_too(vf_id: str):
    assert casting_virtues.has_focus(_focused(vf_id))


def test_without_a_focus_the_tick_adds_nothing():
    magus = _focused()
    assert not casting_virtues.has_focus(magus)
    assert casting.casting_score(magus, "Muto", "Animal", focus=True).total == 32


def test_a_deficient_art_still_halves_after_the_die():
    magus = _focused("vf_major_magical_focus")
    magus.virtues_flaws.append(
        VirtueFlawInstance(vf_id="vf_deficient_form", params={"form": "animal"})
    )
    score = casting.casting_score(magus, "Muto", "Animal", focus=True)
    assert score.total == 46
    assert casting.casting_total(score, 4) == 25


#: DE p. 38's Ex Miscellanea magus: each spell's printed Casting Total
#: before the die, five within his Focus (stone) and two outside it.
EX_MISCELLANEA = {
    "spell_wall_of_protecting_stone": (True, 35),
    "spell_the_crystal_dart": (True, 27),
    "spell_rock_of_viscid_clay": (True, 27),
    "spell_earth_that_breaks_no_more": (True, 27),
    "spell_the_earth_s_carbuncle": (True, 27),
    "spell_obliteration_of_the_metallic_barrier": (False, 22),
    "spell_hands_of_the_grasping_earth": (False, 23),
}


def test_the_ex_miscellanea_template_gives_the_books_totals():
    saga = Saga(id="s", name="S", current_year=1220)
    magus = creation.add_character(saga, "Ex", "magus", None)
    template = ct.find("tpl_ex_miscellanea")
    assert template is not None
    ct.apply(saga, magus, template, NAMES)
    found = {}
    for known in magus.spells_known:
        spell = catalog.find_spell(saga, known.spell_id)
        assert spell is not None
        score = known_spell_score(saga, magus, known, spell)
        found[known.spell_id] = (known.focus == "always", int(score.total))
    assert found == EX_MISCELLANEA


BLAST = Spell("blast", "Blast", "Muto", "Animal", level=15, requisites=["Ignem"])


def _fighting_saga() -> tuple[Saga, Character]:
    magus = _focused("vf_major_magical_focus")
    magus.spells_known = [KnownSpell("blast", focus="always")]
    fight = Fight(
        "Test",
        sides=[
            FightSide(
                "Ours", combatants=[Combatant("Magus", "character", "m", id="magus")]
            ),
            FightSide("Theirs", combatants=[Combatant("Bear", id="bear", soak=0)]),
        ],
    )
    saga = Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="c", saga_id="s", name="Keep")],
        characters=[magus],
        spells=[BLAST],
        fights=[fight],
    )
    return saga, magus


def test_every_known_spell_total_reads_the_tick():
    saga, magus = _fighting_saga()
    known = magus.spells_known[0]
    sheet = known_spell_score(saga, magus, known, BLAST)
    assert sheet.total == 34
    fight = saga.fights[0]
    every = fight_rules.units(saga, fight)
    blow = fight_rules.Blow(fight_rules.CAST, "bear", spell="blast")
    odds = fight_rules.spell_odds(saga, fight, every["magus"], every["bear"], blow)
    assert odds is not None and odds.breakdown is not None
    assert odds.breakdown.total == sheet.total
    cast = table_cast.formulaic(magus, BLAST, known, aura=0, aura_realm="Magic")
    assert cast.score.total == sheet.total
    lines = known_spell_casting_lines(saga, magus, known, BLAST)
    assert "Magical Focus (Ignem again) +10" in lines[0]


RULE = (
    ": when you cast a spell or generate a Lab Total within your focus, add the "
    "lowest applicable Art score twice; with requisites, the lowest applicable "
    "score may be a requisite's"
)


def _with(vf_id: str, **params: str) -> Character:
    magus = _focused()
    magus.virtues_flaws = [VirtueFlawInstance(vf_id, params=params)]
    return magus


def test_the_focus_line_names_the_virtue_and_its_focus():
    minor = _with("vf_minor_magical_focus", focus="Birds", arts="Animal")
    assert magical_focus.summary(minor) == (
        f"Minor Magical Focus (Birds){RULE} (DE p. 99)."
    )
    major = _with("vf_major_magical_focus", focus="Weather")
    assert magical_focus.summary(major) == (
        f"Major Magical Focus (Weather){RULE} (DE p. 94)."
    )


def test_the_focus_line_reads_a_house_sign_or_mythic_blood():
    house = _with("vf_minor_magical_focus_house", house="Third House")
    assert magical_focus.summary(house).startswith("Minor Magical Focus (Third House):")
    sign = _with("vf_major_magical_focus_sign_planet", sign="Mars")
    assert magical_focus.summary(sign).startswith("Major Magical Focus (Mars):")
    blood = _with("vf_mythic_blood")
    assert magical_focus.summary(blood).startswith(
        "Minor Magical Focus (Mythic Blood):"
    )
    assert magical_focus.summary(_focused()) == ""


def test_the_hermetic_tab_shows_the_focus_line_not_a_reminder():
    magus = _with("vf_minor_magical_focus", focus="Birds")
    assert not any("Magical Focus" in r for r in casting_virtues.reminders(magus))
    lines = casting_text.casting_virtue_lines(magus)
    assert lines[0] == f"Minor Magical Focus (Birds){RULE} (DE p. 99)."


def test_the_answer_is_offered_only_with_a_focus():
    known = KnownSpell("blast", focus="depends")
    assert spell_form.focus_fields(_focused(), known) == []
    [row] = spell_form.focus_fields(_focused("vf_mythic_blood"), known)
    assert (row.key, row.kind, row.value) == ("focus", "select", "depends")
    assert row.options == [
        ("Always", "always"),
        ("Never", "never"),
        ("Depends on the target", "depends"),
    ]
    edited = spell_form.known_spell_from(
        known, {"mastery_score": 0, "mastery_xp": 0, "focus": "always"}
    )
    assert edited.focus == "always"


@pytest.mark.parametrize("focus", ["always", "depends"])
def test_a_template_made_from_a_character_keeps_the_answer(focus: FocusAnswer):
    magus = _focused("vf_major_magical_focus")
    saga = Saga(id="s", name="S")
    kept = pack_templates._spell(KnownSpell("blast", focus=focus), magus, saga)
    plain = pack_templates._spell(KnownSpell("blast"), magus, saga)
    assert kept["focus"] == focus
    assert "focus" not in plain and "in_focus" not in kept


def _spontaneous(magus: Character, *, focus: bool) -> table_cast.Casting:
    return table_cast.spontaneous(
        magus,
        "Muto",
        "Animal",
        10,
        fatiguing=True,
        aura=0,
        aura_realm="Magic",
        focus=focus,
    )


def test_a_spontaneous_cast_within_the_focus_counts_it_before_the_die():
    magus = _focused("vf_major_magical_focus")
    plain = _spontaneous(magus, focus=False).score
    ticked = _spontaneous(magus, focus=True).score
    assert (plain.total, ticked.total) == (32, 46)
    assert casting.within_focus(ticked) and not casting.within_focus(plain)
    assert casting.spontaneous_total(ticked, 4) == 25
    assert casting.spontaneous_total(ticked) == 9


def test_a_spontaneous_cast_with_a_deficient_art_halves_the_focus_too():
    magus = _focused("vf_major_magical_focus")
    magus.virtues_flaws.append(
        VirtueFlawInstance(vf_id="vf_deficient_form", params={"form": "animal"})
    )
    ticked = _spontaneous(magus, focus=True).score
    assert casting.spontaneous_total(ticked, 4) == 12


def _cast_values(saga: Saga, magus: Character, **kw: object) -> dict[str, object]:
    values: dict[str, object] = {f.key: f.value for f in cast_spell.fields(saga, magus)}
    values.update(how=cast_spell.SPONTANEOUS, technique="Muto", form="Animal")
    values.update(kw)
    return values


def _with_apprentice(saga: Saga) -> Character:
    """A second caster, with Arts and no Focus."""
    other = _focused()
    other.id, other.name = "a", "Apprentice"
    saga.characters.append(other)
    return other


def _tick(fields: list[DialogField]) -> DialogField:
    [tick] = [f for f in fields if f.key == "in_focus"]
    return tick


def test_the_cast_form_offers_the_focus_tick_only_with_a_focus():
    saga, magus = _fighting_saga()
    other = _with_apprentice(saga)
    tick = _tick(cast_spell.fields(saga, magus))
    assert (tick.kind, tick.value, tick.label) == ("check", False, "Within my Focus")
    assert tick.show_if is not None
    assert tick.show_if(_cast_values(saga, magus))
    assert not tick.show_if(_cast_values(saga, magus, how=cast_spell.FORMULAIC))
    assert not tick.show_if(_cast_values(saga, magus, caster=other.id))
    magus.virtues_flaws.clear()
    assert all(f.key != "in_focus" for f in cast_spell.fields(saga, magus))


def test_changing_the_caster_clears_the_tick():
    saga, magus = _fighting_saga()
    _with_apprentice(saga)
    caster = next(f for f in cast_spell.fields(saga, magus) if f.key == "caster")
    assert caster.fills is not None
    filled = caster.fills(_cast_values(saga, magus, in_focus=True, caster="a"))
    assert filled["in_focus"] is False


def test_the_cast_form_s_tick_counts_the_focus():
    saga, magus = _fighting_saga()
    plain = cast_spell.casting(saga, _cast_values(saga, magus))
    ticked = cast_spell.casting(saga, _cast_values(saga, magus, in_focus=True))
    assert (plain.score.total, ticked.score.total) == (32, 46)
