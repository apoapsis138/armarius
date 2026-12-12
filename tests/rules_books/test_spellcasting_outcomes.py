"""Rituals, Formulaic and Spontaneous casting, Fatigue and fast casting,
against the books."""

from dataclasses import replace

from ars_magica_manager import roll_record
from ars_magica_manager.models import Character, KnownSpell, Spell
from ars_magica_manager.rules import (
    casting,
    casting_virtues,
    lab_virtues,
    realms,
    rituals,
    table_cast,
)

from .cases import Case, Dice, creo_ignem, magus, table

LEARNED = {"Artes Liberales": 2, "Philosophiae": 1}
VULNERABLE = "vf_vulnerable_casting"
WITHSTAND = "vf_withstand_casting"

RITUAL_SCORES = [
    Case(
        "Artes Liberales and Philosophiae add to a Ritual",
        "DE p. 213",
        (magus(abilities={"Artes Liberales": 2, "Philosophiae": 3}), {"ritual": True}),
        25,
    ),
    Case(
        "Insight of the Realms adds the realm Lore",
        "Legends of Hermes p. 15",
        (
            magus(
                "vf_insight_of_the_realms",
                abilities={"Artes Liberales": 1, "Philosophiae": 3, "Magic Lore": 4},
            ),
            {"ritual": True, "aura": 1},
        ),
        28,
    ),
    Case(
        "an Unstructured Caster always adds Learning",
        "DE p. 149",
        (magus("vf_unstructured_caster", abilities=LEARNED), {}),
        23,
    ),
    Case(
        "Learning adds cast ceremonially",
        "DE p. 217",
        (magus(abilities=LEARNED), {"ceremonial": True}),
        23,
    ),
    Case(
        "props add to a ceremonial casting",
        "DE p. 218",
        (magus(abilities=LEARNED), {"ceremonial": True, "props": 8}),
        28,
    ),
    Case(
        "Ceremonial Spontaneous Magic adds Learning",
        "DE p. 122",
        (
            magus("vf_ceremonial_spontaneous_magic", abilities=LEARNED),
            {"spontaneous": True},
        ),
        23,
    ),
]


@table(RITUAL_SCORES)
def test_learning_adds_to_a_ritual_or_ceremonial_score(case: Case) -> None:
    caster, terms = case.inputs
    assert creo_ignem(caster, **terms) == case.expected


CEREMONIAL_ALLOWED = [
    Case(
        "no experience of either",
        "DE p. 217",
        magus(abilities={"Artes Liberales": 0}),
        False,
    ),
    Case("a point in one", "DE p. 217", magus(abilities={"Philosophiae": 1}), True),
]


@table(CEREMONIAL_ALLOWED)
def test_ceremonial_casting_needs_experience(case: Case) -> None:
    assert casting.can_ceremonial(case.inputs) is case.expected


RITUAL_PAWNS = [
    Case("a pawn a magnitude", "DE p. 213", (magus(), 25), 5),
    Case("a part magnitude rounds up", "DE p. 213", (magus(), 32), 7),
    Case(
        "Mercurian Magic halves it",
        "DE p. 98, p. 6",
        (magus("vf_mercurian_magic"), 25),
        2,
    ),
    Case(
        "Rigid Magic forbids Rituals", "DE p. 143", (magus("vf_rigid_magic"), 25), None
    ),
]


@table(RITUAL_PAWNS)
def test_the_pawns_a_ritual_takes(case: Case) -> None:
    caster, level = case.inputs
    assert rituals.ritual_pawns(caster, level) == case.expected


def test_ritual_vis_is_of_either_art_up_to_each_score() -> None:
    """DE p. 213: 7 pawns, Ig 4, Cr 3."""
    caster = magus(arts={"creo": 3, "ignem": 4})
    pool = {"creo": 10, "ignem": 10}
    taken = rituals.draw_vis(caster, "Creo", "Ignem", 35, pool, saga=None)
    assert taken == {"Ignem": 4, "Creo": 3}


def test_a_waster_of_vis_uses_a_quarter_more() -> None:
    """DE p. 152: 12 needed, 16 used."""
    assert lab_virtues.with_waste(12) == 16


RITUAL_OUTCOMES = [
    Case("reached", "DE p. 213", (30, 30), casting.Outcome(True, 1, long_term=True)),
    Case("short by 5", "DE p. 213", (25, 30), casting.Outcome(True, 2, long_term=True)),
    Case(
        "short by 10", "DE p. 213", (20, 30), casting.Outcome(True, 3, long_term=True)
    ),
    Case(
        "short by 15", "DE p. 213", (15, 30), casting.Outcome(False, 4, long_term=True)
    ),
    Case(
        "short by 16", "DE p. 213", (14, 30), casting.Outcome(False, 5, long_term=True)
    ),
]


@table(RITUAL_OUTCOMES)
def test_the_ritual_table(case: Case) -> None:
    assert casting.ritual_outcome(*case.inputs) == case.expected


RITUAL_WOUNDS = [
    Case("one more", "DE p. 213", (2, 3), (2, "light")),
    Case("two more", "DE p. 213", (2, 4), (2, "medium")),
    Case("three more", "DE p. 213", (2, 5), (2, "heavy")),
    Case("four more", "DE p. 213", (2, 6), (2, "incapacitating")),
    Case("none more", "DE p. 213", (2, 2), (2, None)),
]


@table(RITUAL_WOUNDS)
def test_ritual_fatigue_past_unconsciousness_is_a_wound(case: Case) -> None:
    assert casting.ritual_fatigue(*case.inputs) == case.expected


def test_a_botched_ritual_totals_0_and_costs_the_fatigue_for_0() -> None:
    """DE p. 213, p. 227: level 30, the stress die and a botch die show 0."""
    cast = rituals.cast(
        None, magus(), "Creo", "Ignem", 30, paid_pawns=6, rng=Dice([0, 0])
    )
    assert (cast.total, cast.outcome.fatigue) == (0, 5)


def test_a_casting_tablet_score() -> None:
    """DE p. 263: Cr 10, Ig 8, Sta 2, aura 3."""
    spell = Spell(id="s", name="Spell", technique="Creo", form="Ignem", level=30)
    assert casting.tablet_casting_score(magus(), spell, aura=3).total == 23


TABLET_OUTCOMES = [
    Case("reached", "DE p. 263", (30, 30), casting.TabletOutcome(True, 1)),
    Case("short by 10", "DE p. 263", (20, 30), casting.TabletOutcome(True, 2)),
    Case("short by 20", "DE p. 263", (10, 30), casting.TabletOutcome(True, 3)),
    Case("short by 25", "DE p. 263", (5, 30), casting.TabletOutcome(True, 4, 1)),
    Case(
        "short by 35 fails with the magnitude in Warping",
        "DE p. 263",
        (5, 40),
        casting.TabletOutcome(False, 5, 8),
    ),
]


@table(TABLET_OUTCOMES)
def test_the_casting_tablet_table(case: Case) -> None:
    assert casting.tablet_outcome(*case.inputs) == case.expected


FORMULAIC_OUTCOMES = [
    Case("reached", "DE p. 213", (20, 20), casting.Outcome(True, 0)),
    Case("short by 10", "DE p. 213", (10, 20), casting.Outcome(True, 1)),
    Case("short by 11", "DE p. 213", (9, 20), casting.Outcome(False, 1)),
]


@table(FORMULAIC_OUTCOMES)
def test_the_formulaic_table(case: Case) -> None:
    assert casting.formulaic_outcome(*case.inputs) == case.expected


FATIGUE = [
    Case("Enfeebled adds a level", "DE p. 127", (1, ["vf_enfeebled"]), 2),
    Case("Withstand Casting spares one", "DE p. 116", (1, [WITHSTAND]), 1),
    Case("Withstand Casting takes one of three", "DE p. 116", (3, [WITHSTAND]), 2),
    Case("Vulnerable Casting adds a level", "DE p. 150", (1, [VULNERABLE]), 2),
    Case(
        "Vulnerable Casting adds nothing to none",
        "DE p. 116, p. 150",
        (0, [VULNERABLE]),
        0,
    ),
    Case(
        "Vulnerable Casting counts before Withstand Casting",
        "DE p. 116, p. 150",
        (1, [VULNERABLE, WITHSTAND]),
        1,
    ),
]


@table(FATIGUE)
def test_the_fatigue_a_spell_costs(case: Case) -> None:
    levels, ids = case.inputs
    found = casting.fatigue_levels(levels, magus(*ids).virtues_flaws, "formulaic")
    assert found == case.expected


def test_a_fatiguing_spontaneous_total() -> None:
    """DE p. 214: score 23, die 4."""
    assert casting.spontaneous_fatiguing(23, 4) == 13


def test_a_non_fatiguing_spontaneous_total() -> None:
    """DE p. 214: score 23."""
    assert casting.spontaneous_non_fatiguing(23) == 4


def _spontaneous(
    caster: Character, level: int, *, fatiguing: bool, calm: bool = False
) -> table_cast.Cast:
    c = table_cast.spontaneous(
        caster,
        "Creo",
        "Ignem",
        level,
        fatiguing=fatiguing,
        aura=0,
        aura_realm=realms.HERMETIC,
    )
    return table_cast.cast(None, replace(c, calm=calm), Dice())


def _botched_formulaic(level: int) -> table_cast.Cast:
    """A Formulaic spell of `level` whose stress die and botch die show 0."""
    spell = Spell(id="s", name="Spell", technique="Creo", form="Ignem", level=level)
    c = table_cast.formulaic(magus(), spell, None, aura=0, aura_realm=realms.HERMETIC)
    return table_cast.cast(None, c, Dice([0, 0]))


BOTCHED_FORMULAIC = [
    # A botch totals 0 (DE p. 227), read against the level as any total
    # (DE p. 213): (took effect, total, Fatigue levels, botch zeros).
    Case("a botch 5 short still casts", "DE p. 213, p. 227", 5, (True, 0, 1, 1)),
    Case("a botch 10 short still casts", "DE p. 213, p. 227", 10, (True, 0, 1, 1)),
    Case("a botch 11 short fails", "DE p. 213, p. 227", 11, (False, 0, 1, 1)),
]


@table(BOTCHED_FORMULAIC)
def test_a_botched_formulaic_spell_reads_0_against_its_level(case: Case) -> None:
    done = _botched_formulaic(case.inputs)
    found = (done.took_effect, done.total, done.fatigue, done.botch_zeros)
    assert found == case.expected


def test_a_botch_says_the_storyguide_decides_what_the_spell_does() -> None:
    """DE p. 227: in general the spell still goes off, as the storyguide
    decides, so no Penetration or effects of its own are rolled."""
    spell = Spell(id="s", name="Spell", technique="Creo", form="Ignem", level=5)
    c = table_cast.formulaic(
        magus(),
        spell,
        None,
        aura=0,
        aura_realm=realms.HERMETIC,
        target=table_cast.Target("Foe", resistance=0),
    )
    done = table_cast.cast(None, c, Dice([0, 0]))
    assert done.said == (
        "Magus casts Spell: 0 against level 5. "
        "Botched: the storyguide decides what the spell does."
    )
    assert done.harms == []
    assert not any("Penetration" in line for line in done.lines)
    # The working says the target is left to the storyguide too.
    assert done.lines[-1] == (
        "Botched: what Spell does to Foe is the storyguide's (DE p. 227)."
    )


def test_a_botched_spell_cast_short_says_so_on_its_roll_card() -> None:
    """DE p. 213, p. 227: the card says the botch and that its 0 still cast
    the spell, 5 short."""
    assert _botched_formulaic(5).roll.verdict == (  # type: ignore[union-attr]
        "Botch: 1 zero on 1 botch die; Cast short by 5: costs 1 Fatigue level"
    )


def test_a_botched_fatiguing_spontaneous_spell_reads_0_against_its_level() -> None:
    """DE p. 214, p. 227: a total of 0 is short of level 5, for its level
    of Fatigue all the same."""
    c = table_cast.spontaneous(
        magus(), "Creo", "Ignem", 5, fatiguing=True, aura=0, aura_realm=realms.HERMETIC
    )
    done = table_cast.cast(None, c, Dice([0, 0]))
    found = (done.took_effect, done.total, done.fatigue, done.botch_zeros)
    assert found == (False, 0, 1, 1)
    assert done.said.endswith(roll_record.BOTCHED)


def test_a_fatiguing_spontaneous_spell_costs_a_level() -> None:
    """DE p. 214."""
    assert _spontaneous(magus(), 5, fatiguing=True).fatigue == 1


def _formulaic(
    *,
    calm: bool,
    mastery: int = 0,
    faces: tuple[int, ...],
    realm: str = realms.HERMETIC,
) -> table_cast.Cast:
    """A level 5 Creo Ignem spell cast at the table on `faces`, in an aura
    of 3 of `realm`."""
    spell = Spell(id="s", name="Spell", technique="Creo", form="Ignem", level=5)
    c = table_cast.formulaic(
        magus(),
        spell,
        KnownSpell("s", mastery_score=mastery),
        aura=3,
        aura_realm=realm,
        calm=calm,
    )
    return table_cast.cast(None, c, Dice(faces))


#: A 1 then a 3: a simple die reads 1, a stress die rolls again and doubles
#: to 6. A 0 then a 0: a simple die reads 10, a stress die with a botch die
#: botches, and one with none reads 0.
DIE_BY_SITUATION = [
    Case("calm: a simple die", "DE p. 213", ({"calm": True}, (1, 3)), (False, 1)),
    Case("calm: a 0 is a 10", "DE p. 213", ({"calm": True}, (0, 0)), (False, 10)),
    Case(
        "under pressure: a stress die",
        "DE p. 213",
        ({"calm": False}, (1, 3)),
        (True, 6),
    ),
    Case(
        "under pressure: it may botch",
        "DE p. 213",
        ({"calm": False, "realm": realms.INFERNAL}, (0, 0)),
        (True, None),
    ),
    Case(
        "mastered and calm: still a stress die",
        "DE pp. 213, 225",
        ({"calm": True, "mastery": 1}, (1, 3)),
        (True, 6),
    ),
    Case(
        "mastered and calm: no botch dice, even in a non-Magic aura",
        "DE pp. 213, 225",
        ({"calm": True, "mastery": 1, "realm": realms.INFERNAL}, (0, 0)),
        (True, 0),
    ),
    Case(
        "mastered under pressure: its botch dice",
        "DE p. 225",
        ({"calm": False, "mastery": 1, "realm": realms.INFERNAL}, (0, 0)),
        (True, None),
    ),
]


@table(DIE_BY_SITUATION)
def test_the_die_a_formulaic_spell_rolls(case: Case) -> None:
    terms, faces = case.inputs
    done = _formulaic(faces=faces, **terms)
    assert done.roll is not None and done.roll.die is not None
    stress, value = case.expected
    assert done.roll.die.stress is stress
    assert (None if done.roll.die.botched else done.roll.die.value) == value


def test_a_mastered_spell_cast_calmly_has_no_botch_dice() -> None:
    """DE p. 225: none, even in a non-Magic aura or when using vis."""
    terms = {"mastery": 1, "aura": 3, "aura_realm": realms.INFERNAL, "vis_pawns": 2}
    assert casting.botch_dice(calm=True, **terms) == 0
    assert casting.botch_dice(calm=False, **terms) > 0


def test_a_ritual_takes_a_stress_die_however_calm() -> None:
    """DE p. 213: a Ritual's Casting Total takes a stress die, always."""
    assert casting.takes_simple_die(calm=True, mastery=0)
    assert not casting.takes_simple_die(calm=True, mastery=0, ritual=True)


def test_a_calm_spontaneous_spell_still_rolls_stress() -> None:
    """DE p. 214: a fatiguing Spontaneous spell rolls a stress die, however
    calm the magus."""
    done = _spontaneous(magus(), 5, fatiguing=True, calm=True)
    assert done.roll is not None and done.roll.die is not None
    assert done.roll.die.stress


def test_a_spontaneous_spell_short_of_its_level_fails() -> None:
    """DE p. 214: score 45 / 5 is 9, against level 10."""
    caster = magus(arts={"creo": 25, "ignem": 18})
    assert not _spontaneous(caster, 10, fatiguing=False).took_effect


def test_score_terms_are_divided_with_the_score() -> None:
    """DE p. 214: Quiet words, (23 - 5) / 5."""
    caster = magus(arts={"creo": 13, "ignem": 8})
    score = casting.casting_score(
        caster, "Creo", "Ignem", spontaneous=True, words="Quiet"
    )
    assert casting.spontaneous_total(score) == 3


SPONTANEOUS_MODES = [
    Case(
        "both Flaws leave none",
        "DE p. 126, p. 153",
        ("vf_weak_spontaneous_magic", "vf_difficult_spontaneous_magic"),
        (casting.NO_SPONTANEOUS, None),
    ),
    Case(
        "Weak Spontaneous Magic leaves the non-fatiguing kind",
        "DE p. 153",
        ("vf_weak_spontaneous_magic",),
        (casting.WEAK, 4),
    ),
    Case(
        "Difficult Spontaneous Magic leaves the fatiguing kind",
        "DE p. 126",
        ("vf_difficult_spontaneous_magic",),
        (casting.DIFFICULT, None),
    ),
]


@table(SPONTANEOUS_MODES)
def test_which_spontaneous_magic_a_flaw_leaves(case: Case) -> None:
    """A score of 23: / 5 is 4."""
    caster = magus(*case.inputs)
    score = casting.casting_score(caster, "Creo", "Ignem", aura=3, spontaneous=True)
    found = (
        casting.spontaneous_mode(caster),
        casting.non_fatiguing_level(caster, score),
    )
    assert found == case.expected


def test_life_linked_magic_costs_a_level_a_five_short() -> None:
    """DE p. 91: short by 7."""
    assert casting_virtues.life_linked_cost(10, 3) == 2


QUICK_FINESSE = {"Finesse": 3}

FAST_SPEEDS = [
    Case(
        "Quickness plus Finesse",
        "DE p. 217, p. 404",
        (magus(quickness=1, abilities=QUICK_FINESSE), 0),
        4,
    ),
    Case(
        "Fast Caster adds 3",
        "DE p. 80",
        (magus("vf_fast_caster", quickness=1, abilities=QUICK_FINESSE), 0),
        7,
    ),
    Case(
        "Quick Casting Mastery adds its score",
        "DE p. 226",
        (magus(quickness=1, abilities=QUICK_FINESSE), 2),
        6,
    ),
]


@table(FAST_SPEEDS)
def test_fast_casting_speed(case: Case) -> None:
    caster, quick = case.inputs
    assert casting.fast_casting_speed(caster, quick) == case.expected
