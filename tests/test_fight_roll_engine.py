"""A fight's blows and botch dice on the roll engine (ADR 0044): each
of Attack, Defence, Damage and Soak is a roll kind run over the fight, and
the inspector's terms are its Breakdown's."""

from __future__ import annotations

from ars_magica_manager.models import Combatant, Fight, FightGroup, FightSide, Saga
from ars_magica_manager.rules import fight, roll_engine


def typed(name: str, **figures: object) -> Combatant:
    return Combatant(name, id=name.lower(), **figures)  # type: ignore[arg-type]


def fray(first: list[Combatant], second: list[Combatant]) -> tuple[Saga, Fight]:
    found = Fight(
        "Test fray",
        sides=[
            FightSide("Ours", combatants=first),
            FightSide("Theirs", combatants=second),
        ],
    )
    return Saga(id="s", name="S", fights=[found]), found


def test_an_exerted_mounted_blow_s_terms_are_its_roll_kinds_breakdowns() -> None:
    """A mounted knight's Exertion: Attack 6, +2 Ride, +3 its Ability
    (DE p. 397; Lords of Men pp. 126-127); the foe's Defence 4, mounted +1;
    Damage 7 against Soak 3."""
    knight = typed("Knight", attack=6, damage=7, ability=3, mounted=True, ride=2)
    foe = typed("Foe", defence=4, soak=3, mounted=True, ride=1)
    saga, found = fray([knight], [foe])
    every = fight.units(saga, found)
    who, target = every["knight"], every["foe"]

    chances = fight.odds(saga, found, who, target, fight.EXERTION)

    swing = fight.Swing.of(who, target, fight.EXERTION)
    field = fight.Fray(saga, found)
    for part, kind in (
        ("attack", fight.ATTACK_ROLL),
        ("defence", fight.DEFENCE_ROLL),
        ("damage", fight.DAMAGE_ROLL),
        ("soak", fight.SOAK_ROLL),
    ):
        made = roll_engine.to_terms(roll_engine.run(kind, field, swing))
        assert [(t.label, t.amount) for t in getattr(chances, part)] == list(made)
    assert [(t.label, t.amount) for t in chances.attack] == [
        ("Attack", 6),
        ("Mounted", 2),
        (fight.EXERTION, 3),
    ]
    assert [(t.label, t.amount) for t in chances.defence] == [
        ("Defence", 4),
        ("Mounted", 1),
    ]
    assert chances.total("damage") == 7
    assert chances.total("soak") == 3


def test_a_combat_roll_s_botch_dice_come_from_its_botch_kind() -> None:
    """One botch die, and one more for each invisible member of a group
    (HoH:S p. 33, with the Errata's "untrained")."""
    members = [
        typed("A"),
        typed("B", invisible="clear"),
        typed("C", invisible="faint"),
    ]
    saga, found = fray(members, [typed("Foe")])
    found.sides[0].groups = [FightGroup("Band", ["a", "b", "c"], id="band")]
    every = fight.units(saga, found)

    assert roll_engine.count_dice(fight.BOTCH_DICE, None, None) == 1
    assert roll_engine.count_dice(fight.BOTCH_DICE, None, every["foe"]) == 1
    assert roll_engine.count_dice(fight.BOTCH_DICE, None, every["band"]) == 3
    assert fight.group_dice(every["band"]) == 3
