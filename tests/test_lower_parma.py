"""A target magus lowers their Parma to receive a spell: concentrating,
they suppress their Parma and their Form resistance, so a friendly spell
needn't penetrate either; an unconscious magus can't, and keeps their full
Magic Resistance even against helpful magic (DE p. 221; DE p. 169)."""

from __future__ import annotations

import random
from typing import Any

from ars_magica_manager.forms import cast_ritual, cast_spell, spell_target
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Covenant,
    KnownSpell,
    Saga,
    Spell,
    SpellEffect,
)
from ars_magica_manager.rules import options, spell_effects, table_cast
from ars_magica_manager.rules.xp import ability_xp, art_xp


class _Dice(random.Random):
    """A Random whose d10s come out as given."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return self.faces.pop(0) if self.faces else 5


#: A Touch spell that gives its target a condition.
BEAR = Spell(
    "bear",
    "Gift of the Bear",
    "Muto",
    "Corpus",
    level=25,
    range="Touch",
    duration="Sun",
    target="Individual",
    effects=[SpellEffect(spell_effects.CONDITION, condition="Bear's Fortitude")],
)
#: The Chirurgeon's Healing Touch (DE p. 332).
HEAL = Spell(
    "heal",
    "The Chirurgeon's Healing Touch",
    "Creo",
    "Corpus",
    level=20,
    range="Touch",
    duration="Momentary",
    target="Individual",
    ritual=True,
    effects=[
        SpellEffect(
            spell_effects.HEALING, wound="light", sources=["injury", "deprivation"]
        )
    ],
)


def _saga() -> tuple[Saga, Character, Character]:
    medica = Character(
        id="m",
        name="Medica",
        type="magus",
        covenant_id="c",
        characteristics=Characteristics(stamina=2),
        arts={
            "creo": ArtScore(xp=art_xp(10)),
            "muto": ArtScore(xp=art_xp(15)),
            "corpus": ArtScore(xp=art_xp(10)),
        },
        abilities=[Ability("Parma Magica", xp=ability_xp(2))],
        spells_known=[KnownSpell("bear"), KnownSpell("heal")],
        raw_vis={"creo": 10, "corpus": 10},
    )
    aurelia = Character(
        id="o",
        name="Aurelia",
        type="magus",
        covenant_id="c",
        arts={"corpus": ArtScore(xp=art_xp(10))},
        abilities=[Ability("Parma Magica", xp=ability_xp(5))],
    )
    aurelia.wounds.light = 1
    grog = Character(id="g", name="Bertrand", type="grog")
    saga = Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="c", saga_id="s", name="Keep", aura=0)],
        characters=[medica, aurelia, grog],
        spells=[BEAR, HEAL],
        rule_options={options.CONFIRM_SPELL_EFFECTS: False},
    )
    return saga, medica, aurelia


def _spell_values(saga: Saga, magus: Character, **kw: Any) -> dict[str, Any]:
    values = {f.key: f.value for f in cast_spell.fields(saga, magus, spell_id="bear")}
    return values | {cast_spell.spell_key(magus): "bear", "aura": 0} | kw


def _ritual_values(saga: Saga, magus: Character, **kw: Any) -> dict[str, Any]:
    values = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    return values | {cast_ritual.spell_key(magus): "heal", "aura": 0} | kw


def _said(result: Any) -> str:
    assert isinstance(result, list)
    return " ".join(result)


def test_a_spell_at_a_magus_who_keeps_their_parma_must_penetrate_it():
    saga, medica, aurelia = _saga()
    said = _said(
        cast_spell.cast(saga, _spell_values(saga, medica, target="o"), _Dice(9))
    )
    assert "Aurelia resists" in said
    assert aurelia.conditions == []


def test_a_magus_who_lowers_their_parma_receives_the_spell():
    saga, medica, aurelia = _saga()
    values = _spell_values(saga, medica, target="o", lowered=True)
    said = _said(cast_spell.cast(saga, values, _Dice(9)))
    assert "resists" not in said
    assert "Aurelia lowers their Parma" in said
    assert "DE p. 221" in said
    assert [c.name for c in aurelia.conditions] == ["Bear's Fortitude"]


def test_the_live_line_counts_no_resistance_once_lowered():
    saga, medica, _aurelia = _saga()
    line = cast_spell.live(saga, _spell_values(saga, medica, target="o", lowered=True))
    assert "Aurelia's no Magic Resistance" in line


def test_a_lowered_parma_leaves_no_magic_resistance_against_anything():
    # Even a faithful magus's: suppressing "leaves him with no Magic
    # Resistance against anything" (DE p. 221).
    saga, medica, aurelia = _saga()
    aurelia.background.true_faith_score = 5  # Magic Resistance 50
    kept = _said(
        cast_spell.cast(saga, _spell_values(saga, medica, target="o"), _Dice(9))
    )
    assert "Aurelia resists" in kept
    values = _spell_values(saga, medica, target="o", lowered=True)
    said = _said(cast_spell.cast(saga, values, _Dice(9)))
    assert "resists" not in said
    assert [c.name for c in aurelia.conditions] == ["Bear's Fortitude"]


def test_the_rule_and_its_words_are_one_check():
    saga, _medica, aurelia = _saga()
    assert table_cast.why_not_lowered(aurelia) is None
    aurelia.fatigue_level = "unconscious"
    assert table_cast.why_not_lowered(aurelia) == table_cast.UNCONSCIOUS_CAN_T_LOWER
    grog = saga.character("g")
    assert not table_cast.may_lower(grog)


def test_a_ritual_at_a_magus_who_lowers_their_parma_heals_them():
    saga, medica, aurelia = _saga()
    values = _ritual_values(saga, medica, target="o", lowered=True)
    said = _said(cast_ritual.cast(saga, values, _Dice(5)))
    assert "Aurelia is healed of a Light Wound" in said
    assert aurelia.wounds.light == 0


def test_an_unconscious_magus_can_t_lower_their_parma():
    saga, medica, aurelia = _saga()
    aurelia.fatigue_level = "unconscious"
    why = cast_spell.problem(
        saga, _spell_values(saga, medica, target="o", lowered=True)
    )
    assert why is not None and "unconscious" in why.lower() and "DE p. 221" in why


def test_lowering_is_offered_only_for_a_target_with_a_parma():
    saga, medica, _aurelia = _saga()
    for form in (cast_spell.fields(saga, medica), cast_ritual.fields(saga, medica)):
        lowered = next(f for f in form if f.key == "lowered")
        assert lowered.show_if is not None
        base = _spell_values(saga, medica) | _ritual_values(saga, medica)
        assert lowered.show_if(base | {"target": "o"})
        for other in ("", "g", spell_target.OTHER):
            assert not lowered.show_if(base | {"target": other})


def test_a_lowered_check_left_on_counts_for_nothing_at_a_grog():
    # Left ticked after choosing a magus, then a grog: nothing to lower.
    saga, medica, _aurelia = _saga()
    values = _spell_values(saga, medica, target="g", lowered=True)
    assert cast_spell.problem(saga, values) is None
    said = _said(cast_spell.cast(saga, values, _Dice(9)))
    assert "lowers their Parma" not in said
