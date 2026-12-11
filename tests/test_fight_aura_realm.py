"""A fight's aura takes its realm: the realm chosen on Edit a Fight, else
the playing Scene's, else Magic. Each power in it takes the Realm
Interaction Table's modifier and a botch die a point of a foreign aura
(DE pp. 410-411)."""

import dataclasses
import random

from ars_magica_manager import catalog, fights, shapes
from ars_magica_manager.models import (
    ArtScore,
    Character,
    Combatant,
    Creature,
    Familiar,
    Fight,
    FightSide,
    Saga,
)
from ars_magica_manager.rules import fight as rules
from ars_magica_manager.rules import realms


class Scripted(random.Random):
    """A d10 that throws the faces given, in order (then 5s)."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


def _pilum() -> str:
    found = catalog.find_spell_by_name(Saga(id="x", name="x"), "Pilum of Fire")
    assert found is not None
    return found.id


def _in_a_fight(aura: int, realm: str) -> tuple[Saga, Fight]:
    """Marcus (Creo and Ignem 10) against a Giant, in an aura of `realm`
    chosen for the fight."""
    magus = Character(id="m", name="Marcus", type="magus")
    magus.arts = {"creo": ArtScore(xp=55), "ignem": ArtScore(xp=55)}
    fight = Fight(
        "Below the Mäuseturm",
        sides=[
            FightSide(
                "Ours", combatants=[Combatant("Marcus", "character", "m", id="marcus")]
            ),
            FightSide("Theirs", combatants=[Combatant("Giant", id="giant")]),
        ],
        aura=aura,
        own_aura_realm=realm,
    )
    return Saga(id="s", name="S", fights=[fight], characters=[magus]), fight


def _score(aura: int, realm: str) -> int:
    saga, fight = _in_a_fight(aura, realm)
    every = rules.units(saga, fight)
    blow = rules.Blow(rules.CAST, "giant", spell=_pilum())
    odds = rules.spell_odds(saga, fight, every["marcus"], every["giant"], blow)
    assert odds is not None and odds.score is not None
    return odds.score


def test_a_realm_chosen_for_the_fight_wins_over_the_scenes() -> None:
    fight = Fight("Below the Mäuseturm", own_aura_realm="Infernal")
    fight.aura_realm = "Faerie"

    assert rules.aura_realm(fight) == "Infernal"


def test_with_none_chosen_the_scenes_realm_then_magic_holds() -> None:
    fight = Fight("The ford")
    assert rules.aura_realm(fight) == "Magic"
    fight.aura_realm = "Faerie"
    assert rules.aura_realm(fight) == "Faerie"


def test_a_divine_aura_takes_three_times_its_rating_from_hermetic_casting() -> None:
    # DE p. 411: Divine aura, Magic power: - (3 x aura).
    assert _score(4, "Divine") == _score(0, "Magic") - 12


def test_a_spell_cast_in_a_foreign_aura_rolls_a_botch_die_a_point() -> None:
    # Initiative 5 and 2; the casting die 0; then the botch dice. In an
    # Infernal aura of 3 there are 1 + 3 of them, and the fourth shows 0.
    saga, fight = _in_a_fight(3, "Infernal")
    blow = rules.Blow(rules.CAST, "giant", spell=_pilum())

    played = rules.play(saga, fight, blow, Scripted(5, 2, 0, 1, 1, 1, 0))

    assert "Casting: a botch (1 on the botch dice)" in played.lines


def _field(saga: Saga, fight: Fight, key: str):
    return next(f for f in fights.fields(saga, fight) if f.key == key)


def test_edit_a_fight_asks_the_auras_realm_under_the_aura() -> None:
    saga, fight = _in_a_fight(3, "")

    keys = [f.key for f in fights.fields(saga, fight)]
    realm = _field(saga, fight, "own_aura_realm")

    assert _field(saga, fight, "aura").label == "Aura"
    assert keys.index("own_aura_realm") == keys.index("aura") + 1
    assert realm.value == ""
    assert realm.options[0] == ("The Scene's, else Magic", "")
    assert [value for _label, value in realm.options[1:]] == list(
        realms.aura_realms(saga)
    )


def test_edit_a_fight_saves_the_realm_chosen() -> None:
    saga, fight = _in_a_fight(3, "")
    values = {f.key: f.value for f in fights.fields(saga, fight)}

    fights.write(fight, {**values, "own_aura_realm": "Divine"})

    assert fight.own_aura_realm == "Divine"
    assert _field(saga, fight, "own_aura_realm").value == "Divine"


def test_an_older_fight_reads_as_no_realm_chosen() -> None:
    _saga, fight = _in_a_fight(3, "")
    saved = dataclasses.asdict(fight)
    del saved["own_aura_realm"]

    assert Fight.from_dict(saved).own_aura_realm == ""


def test_a_spell_cast_in_a_magic_aura_rolls_no_more_botch_dice() -> None:
    saga, fight = _in_a_fight(3, "Magic")
    blow = rules.Blow(rules.CAST, "giant", spell=_pilum())

    played = rules.play(saga, fight, blow, Scripted(5, 2, 0, 1, 0))

    assert not any(line.startswith("Casting: a botch") for line in played.lines)


def test_a_familiars_golden_cord_takes_botch_dice_off_a_fights_spell() -> None:
    # DE pp. 227, 267: 1 + 3 for the Infernal aura, less a Golden Cord of 2.
    # The third botch die would show 0, but only two are rolled.
    saga, fight = _in_a_fight(3, "Infernal")
    saga.familiars = [Familiar(id="f", name="Cat", character_id="m", golden_cord=2)]
    blow = rules.Blow(rules.CAST, "giant", spell=_pilum())

    played = rules.play(saga, fight, blow, Scripted(5, 2, 0, 1, 1, 0))

    assert not any(line.startswith("Casting: a botch") for line in played.lines)


def test_a_faerie_creatures_resistance_takes_the_realm_chosen() -> None:
    # DE p. 412: Faerie Might 20 in a Divine aura of 2 resists at 12.
    saga, fight = _in_a_fight(2, "Divine")
    saga.creatures = [Creature(id="fae", name="Fae", realm="Faerie", might=20)]
    fight.sides[1].combatants = [
        Combatant("Fae", rules.CREATURE_FIGHTER, "fae", id="fae")
    ]
    every = rules.units(saga, fight)

    assert rules.resistance_of(saga, fight, every["fae"].vanguard, "Ignem") == 12


def test_a_misspelt_realm_in_a_saved_fight_is_reset_at_load() -> None:
    _saga, fight = _in_a_fight(3, "")
    saved = {**dataclasses.asdict(fight), "own_aura_realm": "Divien"}
    read = Fight.from_dict(saved)

    resets = shapes.check_built(read, strict=False)

    assert read.own_aura_realm == "" and len(resets) == 1
