"""Harm by the book: the Stamina checks against poison,
disease and deprivation take the Wound and Fatigue Penalties (DE pp.
403-404, 406-407), deprivation worsens its one wound (DE p. 407), and Art
& Academe's lasting damage asks only after a crushing wound (pp. 43, 62)."""

from __future__ import annotations

import random

import pytest

from ars_magica_manager import health
from ars_magica_manager.help_text import HELP_DIR
from ars_magica_manager.models import (
    Character,
    Characteristics,
    FatigueLevel,
    Saga,
    Wounds,
    WoundState,
)
from ars_magica_manager.rules import body, harm, options


class Dice(random.Random):
    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, start: int, stop: int | None = None, step: int = 1) -> int:
        return self.faces.pop(0)


def _person(
    stamina: int, wounds: Wounds | None = None, fatigue: FatigueLevel = "fresh"
) -> Character:
    person = Character(
        id="p",
        name="Pia",
        type="companion",
        characteristics=Characteristics(stamina=stamina),
    )
    person.wounds = wounds or Wounds()
    person.fatigue_level = fatigue
    return person


def _saga(*books: str, **rule_options: bool) -> Saga:
    saga = Saga(id="s", name="S")
    saga.books_in_play = list(books)
    saga.rule_options = dict(rule_options)
    return saga


def test_a_poison_check_takes_the_wound_and_fatigue_penalties():
    """DE pp. 403-404: "Fatigued characters must apply the
    relevant penalty to all rolls"; DE p. 406, Adder bite Ease Factor 6.
    Stamina 3 + die 6 = 9 would resist; a Medium Wound (-3) and Weary (-1)
    leave 5, short of 6, and the bite's Light Wound lands."""
    pia = _person(3, Wounds(medium=1), "weary")
    done = harm.apply(_saga(), pia, harm.POISON, {"ease": 6, "wound": "light"}, Dice(6))
    assert done.lines[0].startswith("Stamina check 5 against 6")
    assert (pia.wounds.light, pia.wounds.medium) == (1, 1)
    fresh = _person(3)
    held = harm.apply(
        _saga(), fresh, harm.POISON, {"ease": 6, "wound": "light"}, Dice(6)
    )
    assert held.lines[0].startswith("Stamina check 9 against 6")
    assert fresh.wounds.light == 0


def test_a_disease_check_takes_the_wound_and_fatigue_penalties():
    """DE pp. 403-404, 406: a disease's Stamina check is a roll like any
    other. Stamina 3 + die 6 = 9; a Light Wound (-1) and Winded (0) leave 8,
    short of 9."""
    pia = _person(3, Wounds(light=1), "winded")
    done = harm.apply(
        _saga(), pia, harm.DISEASE, {"ease": 9, "wound": "medium"}, Dice(6)
    )
    assert done.lines[0].startswith("Stamina check 8 against 9")
    assert pia.wounds.medium == 1


def _air(periods: int) -> dict[str, object]:
    return {"kind": "air", "periods": periods}


def test_deprivation_worsens_its_one_wound_then_again():
    """DE p. 407: once unconscious, a failed check is a Light
    Wound, and "This wound gets one step worse for every subsequent failed
    check." Three failed periods of air leave one Heavy Wound, not a Light,
    a Medium and a Heavy."""
    pia = _person(0, fatigue="unconscious")
    harm.apply(_saga(), pia, harm.DEPRIVATION, _air(3), Dice(2, 2, 2))
    assert (pia.wounds.light, pia.wounds.medium, pia.wounds.heavy) == (0, 0, 1)
    assert [(s.severity, s.source) for s in pia.wounds.states] == [
        ("heavy", "deprivation")
    ]
    harm.apply(_saga(), pia, harm.DEPRIVATION, _air(1), Dice(2))
    assert (pia.wounds.light, pia.wounds.heavy) == (1, 1)


def test_deprivation_worsens_to_incapacitating_and_stays_there():
    """DE p. 407 names no step past Incapacitating, and an Incapacitated
    character dies only at a Recovery roll of 0 or less (DE p. 405): five
    failed periods of air leave the wound Incapacitating, the fifth saying
    it stays so."""
    pia = _person(0, fatigue="unconscious")
    done = harm.apply(_saga(), pia, harm.DEPRIVATION, _air(5), Dice(2, 2, 2, 2, 2))
    assert done.lines[-2].endswith("the wound worsens to Incapacitating.")
    assert done.lines[-1].endswith("the wound stays Incapacitating.")
    assert pia.wounds.incapacitated and not pia.wounds.dead
    assert (pia.wounds.light, pia.wounds.medium, pia.wounds.heavy) == (0, 0, 0)


def test_deprivation_can_worsen_to_a_second_incapacitating_wound() -> None:
    """Repeated deprivation worsens its own wound (DE pp. 405, 407)."""
    pia = _person(0, Wounds(incapacitated=True), "unconscious")
    done = harm.apply(_saga(), pia, harm.DEPRIVATION, _air(4), Dice(2, 2, 2, 2))
    assert (pia.wounds.heavy, pia.wounds.incapacitating) == (0, 2)
    assert done.lines[-1].endswith("the wound worsens to Incapacitating.")
    assert {state.source for state in body.states(pia.wounds)} == {
        "injury",
        "deprivation",
    }


def test_a_deprivation_check_takes_the_penalties():
    """DE pp. 403-404, 407: Stamina 3 + die 2 = 5 would meet the
    first period's 3; a Medium Wound's -3 leaves 2, and a Fatigue level is
    lost."""
    pia = _person(3, Wounds(medium=1))
    food = {"kind": "food", "periods": 1}
    done = harm.apply(_saga(), pia, harm.DEPRIVATION, food, Dice(2))
    assert done.lines[0].startswith("Period 1: 2 against 3")
    assert pia.fatigue_level == "winded"


def test_a_wound_is_handed_over_with_its_size_source_and_crushing():
    """The handover: the path that deals a wound says its
    size, its source and whether it crushed (True, False or unknown)."""
    wounds = Wounds()
    body.add_wound(wounds, body.Dealt("heavy", "poison", crushing=False))
    body.add_wound(wounds, body.Dealt("light", "injury", crushing=None))
    assert [(s.severity, s.source) for s in body.states(wounds)] == [
        ("light", "injury"),
        ("heavy", "poison"),
    ]


def test_a_wound_recovery_worsens_is_handed_over_as_recovery_not_crushing():
    """A wound worsened to Incapacitating by a Recovery roll is not "dealt"
    by a crushing blow (A&A p. 43)."""
    state = WoundState("heavy")
    assert body.worsen_wound(state) == body.Dealt(
        "incapacitating", "recovery", crushing=False
    )
    assert state.severity == "incapacitating"


LASTING = options.ART_ACADEME_LASTING_DAMAGE


def test_lasting_damage_is_an_optional_rule_that_starts_off():
    """A&A p. 43: off by default, even with
    Art & Academe in play; on only while chosen and the book is in play."""
    assert not options.is_on(_saga("A&A"), LASTING)
    assert options.is_on(_saga("A&A", **{LASTING: True}), LASTING)
    assert not options.is_on(_saga(**{LASTING: True}), LASTING)
    assert LASTING not in options.older_choices(_saga("A&A"))


def _incapacitating(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(harm, "damage", lambda *_a, **_k: (30, 5, "incapacitating"))


def test_a_crushing_incapacitating_wound_rolls_stamina_less_the_penalties(
    monkeypatch: pytest.MonkeyPatch,
):
    """A&A p. 43: "When an Incapacitating wound is dealt, the
    player should immediately make a Stamina roll, against an Ease Factor
    of 6", with the Wound Penalty (DE pp. 403-404). Stamina 3 + die 5 = 8
    would hold; a Medium Wound's -3 leaves 5, and a limb fits Lame (p. 62)."""
    _incapacitating(monkeypatch)
    pia = _person(3, Wounds(medium=1))
    hit = {"location": "limbs", "crushing": True}
    done = harm.apply(_saga("A&A", **{LASTING: True}), pia, harm.INJURY, hit, Dice(5))
    assert "lasting damage: 5 against 6" in done.lines[-1]
    assert "Lame" in done.lines[-1]


def test_the_lasting_damage_roll_takes_the_fatigue_penalty(
    monkeypatch: pytest.MonkeyPatch,
):
    """DE pp. 403-404: Fatigue's penalty applies "to all rolls". Stamina 3 +
    die 5 = 8; Tired's -3 leaves 5, short of A&A p. 43's 6."""
    _incapacitating(monkeypatch)
    pia = _person(3, fatigue="tired")
    hit = {"location": "torso", "crushing": True}
    done = harm.apply(_saga("A&A", **{LASTING: True}), pia, harm.INJURY, hit, Dice(5))
    assert "lasting damage: 5 against 6" in done.lines[-1]


def test_each_crushing_incapacitating_wound_asks_its_own_stamina_roll():
    saga = _saga("A&A", **{LASTING: True})
    pia = _person(1)
    hit = {"bonus": 16, "location": "limbs", "crushing": True}
    rng = Dice(5, 3, 5, 5, 3, 4)
    first = harm.apply(saga, pia, harm.INJURY, hit, rng)
    second = harm.apply(saga, pia, harm.INJURY, hit, rng)
    assert "lasting damage: 6 against 6" in first.lines[-1]
    assert "no lasting complication" in first.lines[-1]
    assert "lasting damage: 5 against 6" in second.lines[-1]
    assert "a Minor Flaw" in second.lines[-1]
    assert pia.wounds.incapacitating == 2
    assert rng.faces == []


def test_no_lasting_damage_roll_without_a_crushing_wound_or_the_option(
    monkeypatch: pytest.MonkeyPatch,
):
    """A&A p. 43: not for a wound that isn't crushing, nor one a path can't
    tell (a Fight's blow, a spell), nor with the option off."""
    _incapacitating(monkeypatch)
    on = _saga("A&A", **{LASTING: True})
    for saga, hit in (
        (on, {"location": "head", "crushing": False}),
        (on, {"location": "head"}),
        (_saga("A&A"), {"location": "head", "crushing": True}),
    ):
        done = harm.apply(saga, _person(3), harm.INJURY, hit, Dice(5))
        assert not any("lasting" in line for line in done.lines)


def test_the_crushing_box_alone_decides_whatever_the_table_row(
    monkeypatch: pytest.MonkeyPatch,
):
    """A&A p. 43 asks after "Crushing Damage"; the storyguide's tick says
    so, not the table row the hit came from (DE p. 407)."""
    _incapacitating(monkeypatch)
    on = _saga("A&A", **{LASTING: True})
    house = {"preset": "Inside a collapsing wooden house", "location": "limbs"}
    done = harm.apply(on, _person(3), harm.INJURY, house, Dice(5))
    assert not any("lasting" in line for line in done.lines)
    fire = {"preset": "Wood fire", "location": "limbs", "crushing": True}
    done = harm.apply(on, _person(3), harm.INJURY, fire, Dice(5))
    assert "lasting damage: 8 against 6" in done.lines[-1]


def test_take_harm_asks_where_and_whether_crushing_with_the_option():
    on = [f.key for f in health.harm_fields(_saga("A&A", **{LASTING: True}))]
    assert on.index("crushing") == on.index("location") + 1
    for saga in (_saga("A&A"), _saga(**{LASTING: True})):
        off = [f.key for f in health.harm_fields(saga)]
        assert "crushing" not in off and "location" not in off


def test_help_says_what_changed_in_the_books_words():
    page = " ".join((HELP_DIR / "character.md").read_text(encoding="utf-8").split())
    assert '"this wound gets one step worse for every subsequent failed check"' in page
    assert 'apply "to all rolls" (pp. 403-404), and so does each Deprivation' in page
    assert "**Art & Academe: lasting damage** on" in page
    assert "whether it was **Crushing damage**" in page


def test_resisted_debilitation_ignores_unapplied_wound_value():
    person = _person(stamina=2)
    done = harm.apply(
        None,
        person,
        harm.POISON,
        {"ease": 5, "wound": "moderate"},
        Dice(6),
    )
    assert done.wounds == []
    assert any("Resisted" in line for line in done.lines)


def test_bruise_recovery_botch_dice_follow_the_medicine_option():
    # Art & Academe's Recovery Modifier botch dice (p. 54) count only when
    # the medicine option is on; with it off, a bruise's Recovery roll takes
    # the Definitive Edition's single botch die (DE p. 405; LoM p. 131).
    off_saga = _saga("LoM", bruises=True)
    on_saga = _saga("LoM", "A&A", bruises=True, **{options.ART_ACADEME_MEDICINE: True})

    def rolled_botch_dice(saga: Saga) -> int:
        person = _person(
            stamina=0, wounds=Wounds(bruises={"light": 1}, conditions=["active"])
        )
        seen: list[int] = []

        class Spy(Dice):
            def rolling(self, label: str) -> None:
                pass

            def throwing(self, throw: object) -> None:
                pass

            def taking_botch_dice(self, count: int) -> None:
                seen.append(count)

            def die_made(self, die: object) -> None:
                pass

        harm.roll_bruises(saga, person, Spy(5))
        return seen[0]

    assert rolled_botch_dice(off_saga) == 1
    assert rolled_botch_dice(on_saga) == 2
