"""A Personal spell and its caster's own Magic Resistance: a spell of
Personal Range needn't overcome it, a spell of any other Range cast on
themselves must (DE p. 221; Errata p. 26), and a Personal spell affects
only its caster (DE p. 303)."""

from __future__ import annotations

import random
from typing import Any

from ars_magica_manager.forms import cast_spell
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Combatant,
    Covenant,
    Fight,
    FightSide,
    KnownSpell,
    Saga,
    Spell,
    SpellEffect,
)
from ars_magica_manager.rules import fight, options, penetration, spell_effects
from ars_magica_manager.rules.xp import ability_xp, art_xp


class _Dice(random.Random):
    """A Random whose d10s come out as given."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return self.faces.pop(0) if self.faces else 5


def _spell(spell_id: str, range_: str) -> Spell:
    return Spell(
        spell_id,
        f"Gift of the Bear ({range_})",
        "Muto",
        "Corpus",
        level=25,
        range=range_,
        duration="Sun",
        target="Individual",
        effects=[SpellEffect(spell_effects.CONDITION, condition="Bear's Fortitude")],
    )


PERSONAL = _spell("bear", "Personal")
TOUCH = _spell("touch", "Touch")


def _saga() -> tuple[Saga, Character]:
    magus = Character(
        id="m",
        name="Medica",
        type="magus",
        covenant_id="c",
        characteristics=Characteristics(stamina=2),
        arts={"muto": ArtScore(xp=art_xp(15)), "corpus": ArtScore(xp=art_xp(10))},
        abilities=[Ability("Parma Magica", xp=ability_xp(2))],
        spells_known=[KnownSpell("bear"), KnownSpell("touch")],
    )
    grog = Character(id="g", name="Bertrand", type="grog")
    saga = Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="c", saga_id="s", name="Keep", aura=0)],
        characters=[magus, grog],
        spells=[PERSONAL, TOUCH],
        rule_options={options.CONFIRM_SPELL_EFFECTS: False},
    )
    return saga, magus


def _values(saga: Saga, magus: Character, spell: str, **kw: Any) -> dict[str, Any]:
    values = {f.key: f.value for f in cast_spell.fields(saga, magus, spell_id=spell)}
    return values | {cast_spell.spell_key(magus): spell, "aura": 0} | kw


def _cast(saga: Saga, values: dict[str, Any]) -> str:
    said = cast_spell.cast(saga, values, _Dice(9))
    assert isinstance(said, list)
    return " ".join(said)


def test_a_personal_spell_on_its_caster_is_not_resisted_by_their_own_parma():
    saga, magus = _saga()
    said = _cast(saga, _values(saga, magus, "bear", target="m"))
    assert "resists" not in said
    assert "own Magic Resistance doesn't stop it" in said
    assert [c.name for c in magus.conditions] == ["Bear's Fortitude"]


def test_a_spell_of_another_range_cast_on_its_caster_must_penetrate_their_parma():
    saga, magus = _saga()
    said = _cast(saga, _values(saga, magus, "touch", target="m"))
    assert "Medica resists" in said
    assert magus.conditions == []


def test_the_live_line_says_a_personal_spell_skips_its_caster_s_resistance():
    saga, magus = _saga()
    line = cast_spell.live(saga, _values(saga, magus, "bear", target="m"))
    assert "own Magic Resistance doesn't stop it" in line
    assert "Penetration bonus" not in line


def test_a_personal_spell_at_anyone_else_is_refused():
    saga, magus = _saga()
    for target in ("g", cast_spell.OTHER):
        why = cast_spell.problem(saga, _values(saga, magus, "bear", target=target))
        assert why is not None and "affects only its caster" in why


def test_a_personal_spell_starts_aimed_at_its_caster():
    saga, magus = _saga()
    fields = {f.key: f for f in cast_spell.fields(saga, magus, spell_id="bear")}
    assert fields["target"].value == "m"
    # Choosing a Personal spell aims it at the caster.
    spell = fields[cast_spell.spell_key(magus)]
    assert spell.fills is not None
    assert spell.fills({"caster": "m", spell.key: "bear", "target": "g"}) == {
        "target": "m"
    }
    assert spell.fills({"caster": "m", spell.key: "touch", "target": "g"}) == {}


def test_the_rule_is_one_predicate_on_range_and_target():
    saga, magus = _saga()
    grog = saga.character("g")
    assert penetration.personal_on_caster("Personal", magus, magus)
    assert not penetration.personal_on_caster("Personal", magus, grog)
    assert not penetration.personal_on_caster("Touch", magus, magus)
    assert not penetration.personal_on_caster("Personal", magus, None)


# -- in a fight --


def _fight(magus: Character) -> tuple[Saga, Fight, dict[str, fight.Unit]]:
    battle = Fight(
        "Fray",
        sides=[
            FightSide(
                "Ours", combatants=[Combatant("Medica", "character", "m", id="me")]
            ),
            FightSide("Theirs", combatants=[Combatant("Brute", id="brute")]),
        ],
    )
    saga = Saga(
        id="s",
        name="S",
        fights=[battle],
        characters=[magus],
        spells=[PERSONAL, TOUCH],
    )
    return saga, battle, fight.units(saga, battle)


def test_in_a_fight_a_personal_spell_on_its_caster_skips_their_parma():
    _s, magus = _saga()
    saga, battle, every = _fight(magus)
    blow = fight.Blow(fight.CAST, "me", spell="bear")
    odds = fight.spell_odds(saga, battle, every["me"], every["me"], blow)
    assert odds is not None and not odds.blocked
    assert odds.resistance == 0
    assert any("own Magic Resistance doesn't stop it" in note for note in odds.notes)
    touch = fight.Blow(fight.CAST, "me", spell="touch")
    odds = fight.spell_odds(saga, battle, every["me"], every["me"], touch)
    assert odds is not None and odds.resistance > 0


def test_in_a_fight_a_personal_spell_can_t_be_cast_at_a_foe():
    _s, magus = _saga()
    saga, battle, every = _fight(magus)
    blow = fight.Blow(fight.CAST, "brute", spell="bear")
    odds = fight.spell_odds(saga, battle, every["me"], every["brute"], blow)
    assert odds is not None and "affects only its caster" in odds.blocked
