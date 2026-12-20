"""A spell's effects as data: damage, a wound and Fatigue, checked when
they load, applied when the spell lands, and undone by a Strike."""

from __future__ import annotations

import random

import pytest

from ars_magica_manager import fights
from ars_magica_manager.models import (
    ArtScore,
    Character,
    Combatant,
    Condition,
    Fight,
    FightSide,
    Modifier,
    Possession,
    Saga,
    Spell,
    SpellEffect,
    WoundState,
)
from ars_magica_manager.rules import body, options, spell_effects
from ars_magica_manager.rules import fight as rules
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
        {"kind": "damage", "amount": 10, "no_armour": "yes"},
        {"kind": "damage", "amount": 10, "no_soak": True, "no_armour": True},
        {"kind": "fatigue", "amount": 1, "no_armour": True},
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


def test_an_unknown_kind_is_named_before_its_armour():
    with pytest.raises(ValueError, match="Unknown spell effect"):
        SpellEffect.from_dict({"kind": "poison", "no_armour": True})


# -- resolving: the dice, before anything lands --


def landing(
    *,
    soak: int = 3,
    armour: int = 0,
    bonus: int = 0,
    size: int = 0,
    leaves: Condition | None = None,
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
        armour=armour,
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


def test_damage_armour_doesnt_stop_leaves_out_only_the_armour():
    # Soak 9 with armour 6 and a Form Bonus of 2: 3 + 2 + 5 = 10 against
    # 20 + 5 = 25: 15 through, a Heavy Wound (with armour, 9 through).
    land = landing(soak=9, armour=6, bonus=2)
    found = spell_effects.resolve(
        [SpellEffect("damage", amount=20, no_armour=True)], land
    )
    assert found == [Harm(wound="heavy", text="takes a Heavy Wound")]
    assert "Armour doesn't count (Soak -6)" in land.lines
    assert "Damage 25 against Soak 10: 15 through" in land.lines


def test_armour_counts_unless_the_effect_says_not():
    land = landing(soak=9, armour=6)
    spell_effects.resolve([SpellEffect("damage", amount=20)], land)
    assert "Damage 25 against Soak 14: 11 through" in land.lines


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
    assert (found[1].aid, found[1].text) == (9, "gets +9 to Recovery rolls")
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
    applied = spell_effects.apply(Harm(heal="medium"), holder, None)
    assert (holder.wounds.light, holder.wounds.heavy) == (1, 1)
    spell_effects.undo(applied, holder)
    assert holder.wounds.light == 2
    healed = spell_effects.apply(Harm(heal="incapacitating"), holder, None)
    assert holder.wounds.heavy == 0
    spell_effects.undo(healed, holder)
    assert holder.wounds.heavy == 1


def test_healing_with_nothing_to_heal_changes_nothing(holder):
    holder.wounds.heavy = 1
    applied = spell_effects.apply(Harm(heal="light"), holder, None)
    assert applied == {"wound": "", "fatigue": 0}
    assert holder.wounds.heavy == 1


def test_aid_to_recovery_takes_the_better_and_undoes(holder):
    holder.wounds.aid = 3
    applied = spell_effects.apply(Harm(aid=9), holder, None)
    assert holder.wounds.aid == 9
    spell_effects.undo(applied, holder)
    assert holder.wounds.aid == 3
    holder.wounds.aid = 12
    assert spell_effects.apply(Harm(aid=9), holder, None) == {"wound": "", "fatigue": 0}
    assert holder.wounds.aid == 12


def test_a_spells_aid_leaves_a_condition_for_its_duration(holder):
    # Purification of the Festering Wounds: +9 while it lasts (DE p. 332).
    land = landing(
        leaves=Condition("", spell_id="pfw", spell_name="Purification", duration="Moon")
    )
    [harm] = spell_effects.resolve([SpellEffect("healing", amount=9)], land)
    made = harm.condition
    assert made is not None
    assert (made.name, made.spell_id, made.duration) == (
        spell_effects.AID_CONDITION,
        "pfw",
        "Moon",
    )
    assert made.modifiers == [Modifier("magical_aid", amount=9)]
    holder.wounds.aid = 3
    applied = spell_effects.apply(harm, holder, None)
    assert holder.wounds.aid == 3  # the hand-entered aid stays as it was
    assert [c.name for c in holder.conditions] == [spell_effects.AID_CONDITION]
    spell_effects.undo(applied, holder)
    assert holder.conditions == []


def test_undoing_a_heal_gives_back_the_wound_as_it_was(holder):
    holder.wounds.heavy, holder.wounds.incapacitated, holder.wounds.crisis = 1, True, 2
    holder.wounds.states = [
        WoundState("heavy", bonus=3, first_aid=4),
        WoundState("incapacitating", source="disease", first_aid=1),
    ]
    applied = spell_effects.apply(Harm(heal="incapacitating"), holder, None)
    assert not holder.wounds.incapacitated and holder.wounds.crisis == 0
    spell_effects.undo(applied, holder)
    assert holder.wounds.incapacitated and holder.wounds.crisis == 2
    assert body.states(holder.wounds) == [
        WoundState("heavy", bonus=3, first_aid=4),
        WoundState("incapacitating", source="disease", first_aid=1),
    ]
    applied = spell_effects.apply(Harm(heal="heavy"), holder, None)
    spell_effects.undo(applied, holder)
    assert body.states(holder.wounds)[0] == WoundState("heavy", bonus=3, first_aid=4)


def test_undoing_incapacitating_heals_restores_each_wound_and_the_crisis(holder):
    wounds = holder.wounds
    kept = [
        WoundState("incapacitating", source="disease", first_aid=1),
        WoundState("incapacitating", source="injury"),
    ]
    body.set_states(wounds, kept)
    wounds.crisis = 2
    first = spell_effects.apply(Harm(heal="incapacitating"), holder, None)
    assert (wounds.incapacitating, wounds.crisis) == (1, 2)
    last = spell_effects.apply(Harm(heal="incapacitating"), holder, None)
    assert (wounds.incapacitating, wounds.crisis) == (0, 0)
    spell_effects.undo(last, holder)
    assert (wounds.incapacitating, wounds.crisis) == (1, 2)
    spell_effects.undo(first, holder)
    assert (wounds.incapacitating, wounds.crisis) == (2, 2)
    assert body.states(wounds) == kept


def test_a_healing_effect_loads_the_wound_sources_it_heals():
    loaded = SpellEffect.from_dict(
        {"kind": "healing", "wound": "light", "sources": ["injury", "deprivation"]}
    )
    assert loaded == SpellEffect(
        "healing", wound="light", sources=["injury", "deprivation"]
    )
    assert SpellEffect.from_dict({"kind": "healing", "wound": "light"}).sources == []


@pytest.mark.parametrize(
    "data",
    [
        {"kind": "healing", "wound": "light", "sources": ["fire"]},
        {"kind": "healing", "wound": "light", "sources": "injury"},
        {"kind": "healing", "wound": "light", "sources": ["injury", "injury"]},
        {"kind": "healing", "amount": 9, "sources": ["injury"]},
        {"kind": "damage", "amount": 5, "sources": ["injury"]},
    ],
)
def test_wound_sources_are_checked_at_load(data):
    with pytest.raises(ValueError):
        SpellEffect.from_dict(data)


def test_healing_names_its_sources_in_what_it_does():
    found = spell_effects.resolve(
        [SpellEffect("healing", wound="light", sources=["poison", "disease"])],
        landing(),
    )
    assert found == [
        Harm(
            heal="light",
            sources=("poison", "disease"),
            text="is healed of a Light Wound or less from poison or disease",
        )
    ]


def test_healing_heals_only_a_wound_of_its_sources(holder):
    holder.wounds.light = 2
    holder.wounds.states = [
        WoundState("light", source="injury"),
        WoundState("light", source="disease"),
    ]
    applied = spell_effects.apply(
        Harm(heal="light", sources=("poison", "disease")), holder, None
    )
    assert applied["healed"] == "light"
    assert body.states(holder.wounds) == [WoundState("light", source="injury")]
    spell_effects.undo(applied, holder)
    assert holder.wounds.light == 2


def test_healing_with_no_wound_of_its_sources_heals_nothing(holder):
    holder.wounds.light = 1
    holder.wounds.states = [WoundState("light", source="disease")]
    applied = spell_effects.apply(Harm(heal="light", sources=("injury",)), holder, None)
    assert applied == {"wound": "", "fatigue": 0}
    assert holder.wounds.light == 1


def test_healing_that_names_no_source_heals_a_wound_from_any(holder):
    holder.wounds.light = 1
    holder.wounds.states = [WoundState("light", source="poison")]
    applied = spell_effects.apply(Harm(heal="light"), holder, None)
    assert applied["healed"] == "light"
    assert holder.wounds.light == 0


def test_striking_aid_leaves_a_later_better_bonus(holder):
    holder.wounds.aid = 3
    first = spell_effects.apply(Harm(aid=9), holder, None)
    second = spell_effects.apply(Harm(aid=12), holder, None)
    spell_effects.undo(second, holder)
    assert holder.wounds.aid == 9
    spell_effects.undo(first, holder)
    assert holder.wounds.aid == 3
    first = spell_effects.apply(Harm(aid=9), holder, None)
    second = spell_effects.apply(Harm(aid=12), holder, None)
    spell_effects.undo(first, holder)
    assert holder.wounds.aid == 12  # the later spell's bonus still holds


def test_a_condition_lands_and_a_strike_ends_it(holder):
    made = Condition("Slowed", modifiers=[Modifier("combat_initiative", amount=-5)])
    applied = spell_effects.apply(Harm(condition=made), holder, None)
    assert [c.name for c in holder.conditions] == ["Slowed"]
    spell_effects.undo(applied, holder)
    assert holder.conditions == []


def _bear(round_: int) -> Condition:
    return Condition(
        "Bear's Fortitude",
        spell_id="bear",
        modifiers=[Modifier("soak", amount=3)],
        round=round_,
    )


def test_a_repeat_casting_refreshes_its_condition(holder):
    stone = Condition("Stone skin", spell_id="stone")
    holder.conditions = [_bear(1), stone]
    first = holder.conditions[0]
    applied = spell_effects.apply(Harm(condition=_bear(5)), holder, None)
    assert [(c.name, c.round) for c in holder.conditions] == [
        ("Bear's Fortitude", 5),
        ("Stone skin", 0),
    ]
    spell_effects.undo(applied, holder)
    assert holder.conditions == [first, stone]


def test_two_spells_conditions_stack(holder):
    holder.conditions = [Condition("Stone skin", spell_id="stone")]
    spell_effects.apply(Harm(condition=_bear(1)), holder, None)
    assert [c.name for c in holder.conditions] == ["Stone skin", "Bear's Fortitude"]


def test_a_spell_leaves_a_virtue_s_state_alone(holder):
    rage = Condition("Bear's Fortitude", spell_id="bear", virtue_id="riastradh")
    holder.conditions = [rage]
    spell_effects.apply(Harm(condition=_bear(1)), holder, None)
    assert holder.conditions[0] is rage
    assert len(holder.conditions) == 2


def test_undoing_a_casting_refreshed_since_gives_nothing_back(holder):
    a = spell_effects.apply(Harm(condition=_bear(1)), holder, None)
    b = spell_effects.apply(Harm(condition=_bear(2)), holder, None)
    spell_effects.apply(Harm(condition=_bear(3)), holder, None)
    spell_effects.undo(b, holder)
    spell_effects.undo(a, holder)
    assert [c.round for c in holder.conditions] == [3]


def test_undoing_a_refresh_that_has_ended_gives_nothing_back(holder):
    spell_effects.apply(Harm(condition=_bear(1)), holder, None)
    again = spell_effects.apply(Harm(condition=_bear(2)), holder, None)
    holder.conditions = []  # ended by the storyguide, or lapsed
    spell_effects.undo(again, holder)
    assert holder.conditions == []


def test_undoing_a_refresh_whose_first_casting_was_struck_ends_it(holder):
    first = spell_effects.apply(Harm(condition=_bear(1)), holder, None)
    again = spell_effects.apply(Harm(condition=_bear(2)), holder, None)
    spell_effects.undo(first, holder)
    spell_effects.undo(again, holder, {first["condition"]})
    assert holder.conditions == []


# -- applying and undoing, on a character and on a typed combatant --


@pytest.fixture(params=["character", "combatant"])
def holder(request) -> Character | Combatant:
    if request.param == "character":
        return Character(id="c", name="Hugo", type="grog")
    return Combatant("Brigand", id="brigand")


def test_a_wound_lands_and_a_strike_takes_it_back(holder):
    applied = spell_effects.apply(Harm(wound="heavy"), holder, None)
    assert holder.wounds.heavy == 1
    spell_effects.undo(applied, holder)
    assert holder.wounds.heavy == 0


def test_fatigue_lands_and_a_strike_restores_it(holder):
    holder.fatigue_level = "winded"
    applied = spell_effects.apply(Harm(fatigue=2), holder, None)
    assert holder.fatigue_level == "tired"
    spell_effects.undo(applied, holder)
    assert holder.fatigue_level == "winded"


def test_a_second_incapacitating_wound_lands_and_a_strike_takes_it_back(
    holder: Character | Combatant,
) -> None:
    holder.fatigue_level = "unconscious"
    spell_effects.apply(Harm(wound="incapacitating"), holder, None)
    applied = spell_effects.apply(Harm(wound="incapacitating", fatigue=3), holder, None)
    assert holder.wounds.incapacitating == 2
    assert applied == {"wound": "incapacitating", "fatigue": 0}
    spell_effects.undo(applied, holder)
    assert holder.wounds.incapacitating == 1
    assert holder.wounds.incapacitated and holder.fatigue_level == "unconscious"


def test_death_lands_and_is_undone(holder: Character | Combatant):
    applied = spell_effects.apply(Harm(wound="dead"), holder, None)
    assert holder.wounds.dead
    spell_effects.undo(applied, holder)
    assert not holder.wounds.dead


def _died(character: Character) -> list[tuple[int, str, str]]:
    return [(e.year, e.season, e.details) for e in character.diary if e.name == "Died"]


def test_a_spell_that_kills_writes_the_dated_entry_and_a_strike_takes_it_out():
    hugo = Character(id="c", name="Hugo", type="grog")
    applied = spell_effects.apply(Harm(wound="dead"), hugo, (1220, "Summer"))
    assert _died(hugo) == [(1220, "Summer", "Killed outright")]
    spell_effects.undo(applied, hugo)
    assert _died(hugo) == []


def test_a_fight_spell_that_kills_a_character_writes_the_entry():
    knight = Character(id="k", name="Knight", type="grog")
    target = Combatant("Knight", "character", "k", id="knight")
    saga, fight = cast_scene(target, ICY_GRIP, others=[knight])
    move = rules.Blow(rules.CAST, target.id, spell=ICY_GRIP.id, damage=60)
    rules.play(saga, fight, move, Scripted(5, 2, 6))
    assert _died(knight) == [
        (saga.current_year, saga.current_season, "Killed outright")
    ]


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
    others: list[Character] | None = None,
    **blow: object,
):
    """Marcus casts `spell` at `target`: Initiative 5 and 2, casting die 6
    (Perdo 10 + Corpus 10 + 6 = 26 against level 15), then 5s. `invented`:
    it is Marcus's own spell, not the saga's."""
    saga, fight = cast_scene(
        target, spell, confirm=confirm, invented=invented, others=others
    )
    move = rules.Blow(rules.CAST, target.id, spell=spell.id, **blow)  # type: ignore[arg-type]
    return rules.play(saga, fight, move, Scripted(5, 2, 6))


def cast_scene(
    target: Combatant,
    spell: Spell,
    *,
    confirm: bool = False,
    invented: bool = False,
    others: list[Character] | None = None,
) -> tuple[Saga, Fight]:
    """Marcus (Perdo 10, Corpus 10) in a fight with `target`, knowing
    `spell`."""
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
        characters=[magus, *(others or [])],
        spells=[] if invented else [spell],
        rule_options=options.normalized({options.CONFIRM_SPELL_EFFECTS: confirm}),
    )
    return saga, fight


MENDS = Spell(
    "mends",
    "Mending Touch",
    "Perdo",
    "Corpus",
    level=15,
    effects=[SpellEffect("healing", wound="light", sources=["injury"])],
)


def test_healing_that_finds_no_wound_it_reaches_says_so():
    harm = spell_effects.worded(Harm(heal="light", sources=("injury",)))
    assert spell_effects.told(harm, {"wound": "", "fatigue": 0}) == (
        "has no Light Wound or less from injury to heal"
    )
    healed: spell_effects.Applied = {"wound": "", "fatigue": 0, "healed": "light"}
    assert spell_effects.told(harm, healed) == harm.text


def test_a_spell_that_heals_nothing_says_so_when_it_lands():
    brigand = Combatant("Brigand", id="brigand")
    played = cast_at(brigand, MENDS, confirm=False)
    assert "Brigand has no Light Wound or less from injury to heal" in played.text
    assert "is healed" not in played.text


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


ICY_GRIP = Spell(
    id="grip",
    name="Wizard's Icy Grip",
    technique="Perdo",
    form="Corpus",
    level=15,
    effects=[SpellEffect("damage", amount=20, no_armour=True)],
)


def test_armour_doesnt_count_against_a_spell_in_a_fight():
    mail = Possession(id="a", kind="armor", name="Chain", armor_protection=6, load=6)
    knight = Character(id="k", name="Knight", type="grog", inventory=[mail])
    target = Combatant("Knight", "character", "k", id="knight")
    # Damage 20 + 5 against Soak 0 (the Chain left out) + 5: 20 through.
    played = cast_at(target, ICY_GRIP, confirm=False, damage=20, others=[knight])
    assert "Armour doesn't count (Soak -6)" in played.lines
    assert "Damage 25 against Soak 5: 20 through" in played.lines
    assert "Knight takes an Incapacitating Wound" in played.text


def test_a_soak_condition_still_counts_when_armour_doesnt():
    mail = Possession(id="a", kind="armor", name="Chain", armor_protection=6, load=6)
    stone = Condition("Stone skin", modifiers=[Modifier("soak", amount=3)])
    knight = Character(
        id="k", name="Knight", type="grog", inventory=[mail], conditions=[stone]
    )
    target = Combatant("Knight", "character", "k", id="knight")
    # Damage 20 + 5 against Soak 3 (the Condition, not the Chain) + 5.
    played = cast_at(target, ICY_GRIP, confirm=False, damage=20, others=[knight])
    assert "Damage 25 against Soak 8: 17 through" in played.lines


def test_the_inspector_leaves_out_armour_before_the_cast():
    mail = Possession(id="a", kind="armor", name="Chain", armor_protection=6, load=6)
    knight = Character(id="k", name="Knight", type="grog", inventory=[mail])
    target = Combatant("Knight", "character", "k", id="knight")
    saga, fight = cast_scene(target, ICY_GRIP, others=[knight])
    fight.order, fight.round = ["marcus", "knight"], 1
    values = {
        "action": rules.CAST,
        "target": "knight",
        "spell": ICY_GRIP.id,
        "spell_damage": 20,
    }
    text = fights.blow_live(saga, fight, values)
    assert (
        "Damage +20 + stress die against Soak +0 (armour doesn't count) + stress die."
    ) in text
    saga.spells = [DECAY]
    text = fights.blow_live(saga, fight, values | {"spell": DECAY.id})
    assert "Damage +20 + stress die against no Soak." in text


def test_effects_waiting_for_the_confirm_are_said_so_however_the_sentence_runs():
    harms = [spell_effects.worded(Harm(fatigue=1))]
    landing = f"It takes Bo: {spell_effects.said_of('Bo', harms)}. Then more."
    assert spell_effects.told_waiting(landing, "Bo", harms) == (
        "It takes Bo: Bo loses 1 Fatigue level, for the storyguide to confirm. "
        "Then more."
    )
    # Worded otherwise, it's told after, never left saying they landed.
    assert spell_effects.told_waiting("Bo tires.", "Bo", harms) == (
        "Bo tires. Its effects are for the storyguide to confirm."
    )


def test_once_confirmed_the_waiting_words_give_way_to_what_landed():
    harms = [spell_effects.worded(Harm(fatigue=1))]
    landing = f"It takes Bo: {spell_effects.said_of('Bo', harms)}. Then more."
    waiting = spell_effects.told_waiting(landing, "Bo", harms)
    assert spell_effects.told_confirmed(waiting, "Bo", harms, "Bo tires.") == (
        "It takes Bo: Bo tires. Then more."
    )
    waiting = spell_effects.told_waiting("Bo tires.", "Bo", harms)
    # Worded otherwise, its words stay, told what was confirmed after them.
    assert spell_effects.told_confirmed(
        waiting, "Bo", harms, "no effects land on Bo."
    ) == ("Bo tires. The storyguide confirmed: no effects land on Bo.")
