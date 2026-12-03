"""A spell's effects as data: damage, a wound and Fatigue, checked when
they load, applied when the spell lands, and undone by a Strike."""

from __future__ import annotations

import random

import pytest

from ars_magica_manager.models import (
    ArtScore,
    Character,
    Combatant,
    Condition,
    Fight,
    FightSide,
    Modifier,
    Saga,
    Spell,
    SpellEffect,
    WoundState,
)
from ars_magica_manager.rules import fight as rules
from ars_magica_manager.rules import options, recovery, spell_effects
from ars_magica_manager.rules.spell_effects import Harm, Landing


def test_a_spell_has_no_effects_until_given_them():
    spell = Spell.from_dict(
        {"id": "s", "name": "S", "technique": "Creo", "form": "Ignem"}
    )
    assert spell.effects == []


def test_a_spell_loads_its_effects():
    spell = Spell.from_dict(
        {
            "id": "s",
            "name": "S",
            "technique": "Perdo",
            "form": "Corpus",
            "effects": [
                {"kind": "damage", "amount": 15, "no_soak": True},
                {"kind": "wound", "wound": "light"},
                {"kind": "fatigue", "amount": 2},
            ],
        }
    )
    assert spell.effects == [
        SpellEffect("damage", amount=15, no_soak=True),
        SpellEffect("wound", wound="light"),
        SpellEffect("fatigue", amount=2),
    ]


@pytest.mark.parametrize(
    "data",
    [
        {"kind": "poison"},
        {"kind": "damage", "amount": -5},
        {"kind": "damage", "amount": 10, "form": "Nonsense"},
        {"kind": "wound", "wound": "grievous"},
        {"kind": "wound"},
        {"kind": "fatigue", "amount": 0},
        {"kind": "damage", "amount": "ten"},
        {"kind": "fatigue", "amount": True},
        {"kind": "damage", "amount": 10, "no_soak": "yes"},
        {"kind": "wound", "wound": 3},
        {"kind": "healing"},
        {"kind": "healing", "wound": "dead"},
        {"kind": "healing", "wound": "light", "amount": 3},
        {"kind": "healing", "amount": -1},
        {"kind": "condition"},
        {"kind": "condition", "condition": 5},
        {"kind": "condition", "condition": "Slow", "modifiers": [{"applies_to": "x"}]},
    ],
)
def test_a_malformed_effect_fails_at_load(data):
    with pytest.raises(ValueError):
        SpellEffect.from_dict(data)


# -- resolving: the dice, before anything lands --


def landing(
    *, soak: int = 3, bonus: int = 0, size: int = 0, leaves: Condition | None = None
) -> Landing:
    """A landing whose every stress die shows 5, its rolls kept."""
    rolled: list[str] = []

    def roll(label: str, base: int, who: str) -> int:
        rolled.append(label)
        return base + 5

    return Landing(
        spell="Pilum of Fire",
        form="Ignem",
        target="Brigand",
        size=size,
        soak=soak,
        form_bonus=lambda form: bonus if form == "Ignem" else 0,
        roll=roll,
        lines=rolled,
        leaves=leaves or Condition(""),
    )


def test_damage_is_a_stress_die_plus_x_against_soak_form_bonus_and_a_die():
    # 15 + 5 = 20 against 3 + 2 + 5 = 10: 10 through, a Medium Wound at Size 0.
    found = spell_effects.resolve([SpellEffect("damage", amount=15)], landing(bonus=2))
    assert found == [Harm(wound="medium", text="takes a Medium Wound")]


def test_damage_with_no_soak_rolls_none():
    land = landing(soak=10)
    # 10 + 5 = 15 against nothing: a Heavy Wound.
    found = spell_effects.resolve(
        [SpellEffect("damage", amount=10, no_soak=True)], land
    )
    assert found == [Harm(wound="heavy", text="takes a Heavy Wound")]
    assert "Soak" not in land.lines  # no Soak die rolled
    assert "No Soak against it" in land.lines


def test_damage_that_soak_stops_does_nothing():
    found = spell_effects.resolve([SpellEffect("damage", amount=0)], landing(soak=3))
    assert found == []


def test_damage_against_another_form_gets_its_bonus():
    found = spell_effects.resolve(
        [SpellEffect("damage", amount=9, form="Corpus")], landing(bonus=9)
    )
    # 9 + 5 = 14 against 3 + 0 + 5 = 8: 6 through, Medium.
    assert found == [Harm(wound="medium", text="takes a Medium Wound")]


def test_a_named_wound_and_fatigue_need_no_dice():
    land = landing()
    found = spell_effects.resolve(
        [SpellEffect("wound", wound="light"), SpellEffect("fatigue", amount=2)], land
    )
    assert found == [
        Harm(wound="light", text="takes a Light Wound"),
        Harm(fatigue=2, text="loses 2 Fatigue levels"),
    ]
    assert land.lines == []


def test_every_kind_has_its_resolver():
    assert set(spell_effects.RESOLVERS) == {
        "damage",
        "wound",
        "fatigue",
        "healing",
        "condition",
    }


SLOW = SpellEffect(
    "condition",
    condition="Slowed",
    modifiers=[Modifier("combat_initiative", amount=-5)],
)


def test_healing_and_a_condition_load():
    loaded = [
        SpellEffect.from_dict({"kind": "healing", "wound": "medium"}),
        SpellEffect.from_dict({"kind": "healing", "amount": 9}),
        SpellEffect.from_dict(
            {
                "kind": "condition",
                "condition": "Slowed",
                "modifiers": [{"applies_to": "combat_initiative", "amount": -5}],
            }
        ),
    ]
    assert loaded == [
        SpellEffect("healing", wound="medium"),
        SpellEffect("healing", amount=9),
        SLOW,
    ]


def test_healing_and_a_condition_need_no_dice():
    land = landing(leaves=Condition("", spell_id="slow", duration="Diameter", round=2))
    found = spell_effects.resolve(
        [
            SpellEffect("healing", wound="medium"),
            SpellEffect("healing", amount=9),
            SLOW,
        ],
        land,
    )
    assert land.lines == []
    assert found[0] == Harm(heal="medium", text="is healed of a Medium Wound or less")
    assert found[1] == Harm(aid=9, text="gets +9 to Recovery rolls")
    made = found[2].condition
    assert made is not None and found[2].text == "is Slowed"
    assert (made.name, made.spell_id, made.duration, made.round) == (
        "Slowed",
        "slow",
        "Diameter",
        2,
    )
    assert made.modifiers == SLOW.modifiers


def test_a_healing_spell_heals_its_wound_or_the_worst_lesser_one(holder):
    holder.wounds.light, holder.wounds.heavy = 2, 1
    # Medium heals a Light Wound when there is no Medium one (DE p. 331).
    applied = spell_effects.apply(Harm(heal="medium"), holder)
    assert (holder.wounds.light, holder.wounds.heavy) == (1, 1)
    spell_effects.undo(applied, holder)
    assert holder.wounds.light == 2
    healed = spell_effects.apply(Harm(heal="incapacitating"), holder)
    assert holder.wounds.heavy == 0
    spell_effects.undo(healed, holder)
    assert holder.wounds.heavy == 1


def test_healing_with_nothing_to_heal_changes_nothing(holder):
    holder.wounds.heavy = 1
    applied = spell_effects.apply(Harm(heal="light"), holder)
    assert applied == {"wound": "", "fatigue": 0}
    assert holder.wounds.heavy == 1


def test_aid_to_recovery_takes_the_better_and_undoes(holder):
    holder.wounds.aid = 3
    applied = spell_effects.apply(Harm(aid=9), holder)
    assert holder.wounds.aid == 9
    spell_effects.undo(applied, holder)
    assert holder.wounds.aid == 3
    holder.wounds.aid = 12
    assert spell_effects.apply(Harm(aid=9), holder) == {"wound": "", "fatigue": 0}
    assert holder.wounds.aid == 12


def test_undoing_a_heal_gives_back_the_wound_as_it_was(holder):
    holder.wounds.heavy, holder.wounds.incapacitated, holder.wounds.crisis = 1, True, 2
    holder.wounds.states = [
        WoundState("heavy", bonus=3, first_aid=4),
        WoundState("incapacitating", source="disease", first_aid=1),
    ]
    applied = spell_effects.apply(Harm(heal="incapacitating"), holder)
    assert not holder.wounds.incapacitated and holder.wounds.crisis == 0
    spell_effects.undo(applied, holder)
    assert holder.wounds.incapacitated and holder.wounds.crisis == 2
    assert recovery.states(holder.wounds) == [
        WoundState("heavy", bonus=3, first_aid=4),
        WoundState("incapacitating", source="disease", first_aid=1),
    ]
    applied = spell_effects.apply(Harm(heal="heavy"), holder)
    spell_effects.undo(applied, holder)
    assert recovery.states(holder.wounds)[0] == WoundState(
        "heavy", bonus=3, first_aid=4
    )


def test_striking_aid_leaves_a_later_better_bonus(holder):
    holder.wounds.aid = 3
    first = spell_effects.apply(Harm(aid=9), holder)
    second = spell_effects.apply(Harm(aid=12), holder)
    spell_effects.undo(second, holder)
    assert holder.wounds.aid == 9
    spell_effects.undo(first, holder)
    assert holder.wounds.aid == 3
    first = spell_effects.apply(Harm(aid=9), holder)
    second = spell_effects.apply(Harm(aid=12), holder)
    spell_effects.undo(first, holder)
    assert holder.wounds.aid == 12  # the later spell's bonus still holds


def test_a_condition_lands_and_a_strike_ends_it(holder):
    made = Condition("Slowed", modifiers=[Modifier("combat_initiative", amount=-5)])
    applied = spell_effects.apply(Harm(condition=made), holder)
    assert [c.name for c in holder.conditions] == ["Slowed"]
    spell_effects.undo(applied, holder)
    assert holder.conditions == []


# -- applying and undoing, on a character and on a typed combatant --


@pytest.fixture(params=["character", "combatant"])
def holder(request) -> Character | Combatant:
    if request.param == "character":
        return Character(id="c", name="Hugo", type="grog")
    return Combatant("Brigand", id="brigand")


def test_a_wound_lands_and_a_strike_takes_it_back(holder):
    applied = spell_effects.apply(Harm(wound="heavy"), holder)
    assert holder.wounds.heavy == 1
    spell_effects.undo(applied, holder)
    assert holder.wounds.heavy == 0


def test_fatigue_lands_and_a_strike_restores_it(holder):
    holder.fatigue_level = "winded"
    applied = spell_effects.apply(Harm(fatigue=2), holder)
    assert holder.fatigue_level == "tired"
    spell_effects.undo(applied, holder)
    assert holder.fatigue_level == "winded"


def test_only_what_changed_is_undone(holder):
    holder.fatigue_level = "unconscious"
    holder.wounds.incapacitated = True
    applied = spell_effects.apply(Harm(wound="incapacitating", fatigue=3), holder)
    assert applied == {"wound": "", "fatigue": 0}
    spell_effects.undo(applied, holder)
    assert holder.wounds.incapacitated and holder.fatigue_level == "unconscious"


def test_death_lands_and_is_undone(holder: Character | Combatant):
    applied = spell_effects.apply(Harm(wound="dead"), holder)
    assert holder.wounds.dead
    spell_effects.undo(applied, holder)
    assert not holder.wounds.dead


# -- in a fight --


class Scripted(random.Random):
    """A d10 that throws the faces given, in order (then 5s)."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


WEEPS = Spell(
    id="weeps",
    name="The Wound that Weeps",
    technique="Perdo",
    form="Corpus",
    level=15,
    effects=[SpellEffect("wound", wound="light")],
)
DECAY = Spell(
    id="decay",
    name="Wither the Flesh",
    technique="Perdo",
    form="Corpus",
    level=15,
    effects=[SpellEffect("damage", amount=10, no_soak=True)],
)


def cast_at(
    target: Combatant,
    spell: Spell,
    *,
    confirm: bool,
    invented: bool = False,
    **blow: object,
):
    """Marcus casts `spell` at `target`: Initiative 5 and 2, casting die 6
    (Perdo 10 + Corpus 10 + 6 = 26 against level 15), then 5s. `invented`:
    it is Marcus's own spell, not the saga's."""
    magus = Character(
        id="m", name="Marcus", type="magus", invented_spells=[spell] if invented else []
    )
    magus.arts["perdo"] = ArtScore(xp=55)
    magus.arts["corpus"] = ArtScore(xp=55)
    fight = Fight(
        "Fray",
        sides=[
            FightSide(
                "Ours",
                combatants=[Combatant("Marcus", "character", "m", id="marcus", init=9)],
            ),
            FightSide("Theirs", combatants=[target]),
        ],
    )
    saga = Saga(
        id="s",
        name="S",
        fights=[fight],
        characters=[magus],
        spells=[] if invented else [spell],
        rule_options=options.normalized({options.CONFIRM_SPELL_EFFECTS: confirm}),
    )
    move = rules.Blow(rules.CAST, target.id, spell=spell.id, **blow)  # type: ignore[arg-type]
    return rules.play(saga, fight, move, Scripted(5, 2, 6))


def test_a_spell_that_penetrates_offers_its_effects_to_the_storyguide():
    brigand = Combatant("Brigand", id="brigand")
    played = cast_at(brigand, WEEPS, confirm=True)
    assert played.pending == [Harm(wound="light", text="takes a Light Wound")]
    assert played.victim == "brigand"
    assert brigand.wounds.light == 0
    assert "for the storyguide" in played.text


def test_with_the_house_rule_off_the_effects_land_at_once():
    brigand = Combatant("Brigand", id="brigand")
    played = cast_at(brigand, WEEPS, confirm=False)
    assert brigand.wounds.light == 1
    assert played.pending == []
    assert played.applied == [{"wound": "light", "fatigue": 0}]
    assert "Brigand takes a Light Wound" in played.text


def test_a_magus_s_own_spell_does_what_its_effects_say():
    brigand = Combatant("Brigand", id="brigand")
    own = Spell(
        id="own-weeps",
        name="Marcus's Weeping Cut",
        technique="Perdo",
        form="Corpus",
        level=15,
        effects=[SpellEffect("wound", wound="light")],
    )
    cast_at(brigand, own, confirm=False, invented=True)
    assert brigand.wounds.light == 1


def test_a_spell_that_doesnt_penetrate_does_nothing():
    brigand = Combatant("Brigand", id="brigand", resistance=50)
    played = cast_at(brigand, WEEPS, confirm=False)
    assert "resists" in played.text
    assert brigand.wounds.light == 0 and played.applied == []


def test_the_blows_damage_takes_the_spells_no_soak():
    brigand = Combatant("Brigand", id="brigand", soak=5)
    # Damage 10 + 5 against no Soak: 15 through, a Heavy Wound.
    played = cast_at(brigand, DECAY, confirm=False, damage=10)
    assert brigand.wounds.heavy == 1
    assert "No Soak against it" in played.lines
