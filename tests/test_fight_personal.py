"""A Personal spell in a fight: aimed at its caster, whose own Magic
Resistance doesn't stop it (DE p. 221; Errata p. 26), and refused at
anyone else (DE p. 303). The dice are scripted."""

import random

from ars_magica_manager import catalog, chronicle, fight_turns, fights
from ars_magica_manager.forms import action_card
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Combatant,
    Fight,
    FightSide,
    KnownSpell,
    Saga,
)
from ars_magica_manager.rules import fight as rules
from ars_magica_manager.rules import penetration
from ars_magica_manager.rules.xp import ability_xp

FORTITUDE = "Gift of the Bear's Fortitude"


class Scripted(random.Random):
    """A d10 that throws the faces given, in order (then 5s)."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


def spell_id(name: str) -> str:
    found = catalog.find_spell_by_name(Saga(id="x", name="x"), name)
    assert found is not None
    return found.id


def setting() -> tuple[Saga, Fight]:
    """Marcus, a magus with a strong Parma who knows the Fortitude, against
    a giant."""
    magus = Character(id="m", name="Marcus", type="magus")
    for art in ("muto", "corpus", "vim"):
        magus.arts[art] = ArtScore(xp=55)
    magus.abilities = [Ability("Parma Magica", xp=ability_xp(5))]
    magus.spells_known = [
        KnownSpell(spell_id(FORTITUDE)),
        KnownSpell(spell_id("Pilum of Fire")),
    ]
    fight = Fight(
        "Test fray",
        sides=[
            FightSide(
                "Ours", combatants=[Combatant("Marcus", "character", "m", id="marcus")]
            ),
            FightSide("Theirs", combatants=[Combatant("Giant", id="giant")]),
        ],
    )
    return Saga(id="s", name="S", fights=[fight], characters=[magus]), fight


def test_a_personal_spell_at_its_caster_skips_their_own_parma():
    saga, fight = setting()
    blow = rules.Blow(rules.CAST, "marcus", spell=spell_id(FORTITUDE))
    played = rules.play(saga, fight, blow, Scripted(5, 2, 9))
    assert played.target == "marcus"
    assert not any(line.startswith("Penetration") for line in played.lines)
    assert penetration.own_resistance_note(FORTITUDE, saga.characters[0]) in (
        played.lines
    )
    assert "resists" not in played.text
    assert "Marcus" in played.text
    assert "marcus" not in fight.attacked_by


def test_a_personal_spell_at_a_foe_is_refused():
    saga, fight = setting()
    blow = rules.Blow(rules.CAST, "giant", spell=spell_id(FORTITUDE))
    played = rules.play(saga, fight, blow, Scripted(5, 2, 9))
    assert played.text == penetration.ONLY_ITS_CASTER


def test_a_personal_spell_with_no_target_is_aimed_at_its_caster():
    saga, fight = setting()
    blow = rules.Blow(rules.CAST, "", spell=spell_id(FORTITUDE))
    played = rules.play(saga, fight, blow, Scripted(5, 2, 9))
    assert played.target == "marcus"
    assert "resists" not in played.text


def test_a_spell_of_another_range_at_its_caster_goes_at_a_foe():
    saga, fight = setting()
    blow = rules.Blow(rules.CAST, "marcus", spell=spell_id("Pilum of Fire"))
    played = rules.play(saga, fight, blow, Scripted(5, 2, 9))
    assert played.target == "giant"


def in_turn(fight: Fight) -> None:
    fight.round = 1
    fight.order = ["marcus", "giant"]


def test_next_blow_offers_the_caster_and_a_personal_spell_aims_there():
    saga, fight = setting()
    in_turn(fight)
    fields = {f.key: f for f in fights.blow_fields(saga, fight)}
    against = fields["target"]
    assert ("Marcus (the caster)", "marcus") in against.options
    spell = fields["spell"]
    assert spell.fills is not None
    chosen = {"action": rules.CAST, "spell": spell_id(FORTITUDE)}
    assert spell.fills(chosen)["target"] == "marcus"


def test_leaving_the_personal_spell_aims_back_at_the_foe():
    saga, fight = setting()
    in_turn(fight)
    fields = {f.key: f for f in fights.blow_fields(saga, fight)}
    fills = fields["spell"].fills
    assert fills is not None
    pilum = {"action": rules.CAST, "spell": spell_id("Pilum of Fire")}
    assert fills({**pilum, "target": "marcus"})["target"] == "giant"
    assert fills({"action": rules.ATTACK, "target": "marcus"})["target"] == "giant"
    # A foe already chosen stays chosen.
    assert "target" not in fills({"action": rules.ATTACK, "target": "giant"})


def test_the_inspector_says_the_caster_s_own_parma_doesn_t_stop_it():
    saga, fight = setting()
    in_turn(fight)
    text = fights.blow_live(
        saga,
        fight,
        {"action": rules.CAST, "target": "marcus", "spell": spell_id(FORTITUDE)},
    )
    assert "own Magic Resistance doesn't stop it" in text
    assert "Penetration" not in text


def test_the_seat_card_offers_the_caster_too():
    _, fight = setting()
    entry = chronicle.Entry(
        1,
        "",
        chronicle.TURN,
        "",
        chronicle.table(),
        body={
            "fight_id": fight.id,
            "unit_id": "marcus",
            "unit": "Marcus",
            "actions": [rules.ATTACK, rules.CAST],
            "foes": [["Giant", "giant"]],
            "personal": [spell_id(FORTITUDE)],
            "spells": [["Fortitude", spell_id(FORTITUDE)]],
            "effects": [],
            "damage": {},
        },
    )
    form = action_card.action_form(entry, lambda call: None)
    fields = {f.key: f for f in form.fields()}
    assert ("Marcus (the caster)", "marcus") in fields["target"].options


def test_a_seat_may_aim_only_a_personal_spell_at_its_own_unit():
    saga, fight = setting()
    in_turn(fight)
    who = rules.units(saga, fight)["marcus"]
    cast = rules.Blow(rules.CAST, "marcus", spell=spell_id(FORTITUDE))
    assert fight_turns.why_not_blow(saga, fight, who, cast) is None
    pilum = rules.Blow(rules.CAST, "marcus", spell=spell_id("Pilum of Fire"))
    assert fight_turns.why_not_blow(saga, fight, who, pilum) is not None
    strike = rules.Blow(rules.ATTACK, "marcus")
    assert fight_turns.why_not_blow(saga, fight, who, strike) is not None


def test_an_attack_at_oneself_still_goes_at_a_foe():
    saga, fight = setting()
    played = rules.play(saga, fight, rules.Blow(rules.ATTACK, "marcus"), Scripted(5, 2))
    assert played.target == "giant"
