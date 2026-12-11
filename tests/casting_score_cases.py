"""A spread of magi, spells and auras for the Casting Scores of
tests/test_roll_engine.py."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Condition,
    Modifier,
    Possession,
    VirtueFlawInstance,
)
from ars_magica_manager.rules.xp import ability_xp, art_xp


def magus(
    *virtues: VirtueFlawInstance, conditions: list[Condition] | None = None
) -> Character:
    return Character(
        id="m",
        name="Magus",
        type="magus",
        characteristics=Characteristics(stamina=2, strength=-1),
        arts={
            "creo": ArtScore(xp=art_xp(10)),
            "ignem": ArtScore(xp=art_xp(8)),
            "rego": ArtScore(xp=art_xp(4)),
            "auram": ArtScore(xp=art_xp(6)),
        },
        abilities=[
            Ability("Artes Liberales", xp=ability_xp(2)),
            Ability("Philosophiae", xp=ability_xp(1)),
        ],
        virtues_flaws=list(virtues),
        conditions=list(conditions or []),
    )


def vf(vf_id: str, **params: str) -> VirtueFlawInstance:
    return VirtueFlawInstance(vf_id=vf_id, params=dict(params))


def on_art(art: str, amount: int) -> Condition:
    return Condition(
        f"{art} {amount:+d}",
        modifiers=[Modifier("art_score_effective", amount=amount, target=art)],
    )


def _laden() -> Character:
    who = magus()
    who.inventory = [Possession(id="a", kind="armor", name="Chain", load=6)]
    return who


CASES: dict[str, Callable[[], tuple[Character, str, str, dict[str, Any]]]] = {
    "plain": lambda: (magus(), "Creo", "Ignem", {"aura": 3}),
    "puissant": lambda: (magus(vf("vf_puissant_art", art="Creo")), "Creo", "Ignem", {}),
    "focus": lambda: (
        magus(vf("vf_minor_magical_focus")),
        "Creo",
        "Ignem",
        {"focus": True},
    ),
    "deficient": lambda: (
        magus(vf("vf_deficient_form", form="ignem")),
        "Creo",
        "Ignem",
        {"aura": 2},
    ),
    "deficient requisite": lambda: (
        magus(vf("vf_deficient_form", form="auram")),
        "Creo",
        "Ignem",
        {"requisites": ["Auram"]},
    ),
    "condition": lambda: (
        magus(conditions=[on_art("Creo", -2)]),
        "Creo",
        "Ignem",
        {"aura": 1},
    ),
    "puissant and condition": lambda: (
        magus(vf("vf_puissant_art", art="Ignem"), conditions=[on_art("Ignem", 3)]),
        "Creo",
        "Ignem",
        {},
    ),
    "aligned aura": lambda: (
        magus(),
        "Creo",
        "Ignem",
        {"aura": 4, "aura_realm": "Magic", "aura_kind": "Ignem"},
    ),
    "aligned with a requisite": lambda: (
        magus(),
        "Creo",
        "Ignem",
        {
            "aura": 4,
            "aura_realm": "Magic",
            "aura_kind": "Auram",
            "requisites": ["Auram"],
        },
    ),
    "unaligned aura": lambda: (
        magus(),
        "Creo",
        "Ignem",
        {"aura": 4, "aura_realm": "Magic", "aura_kind": "Aquam"},
    ),
    "divine aura": lambda: (
        magus(),
        "Creo",
        "Ignem",
        {"aura": 3, "aura_realm": "Divine"},
    ),
    "infernal aura": lambda: (
        magus(),
        "Rego",
        "Ignem",
        {"aura": 2, "aura_realm": "Infernal"},
    ),
    "ritual": lambda: (magus(), "Rego", "Ignem", {"ritual": True, "vis_pawns": 2}),
    "ceremonial": lambda: (
        magus(),
        "Creo",
        "Ignem",
        {"ceremonial": True, "props": 7, "spontaneous": True},
    ),
    "fast": lambda: (magus(), "Creo", "Ignem", {"fast": True, "vis_pawns": 3}),
    "vis": lambda: (
        magus(),
        "Creo",
        "Ignem",
        {"vis_pawns": 5, "sordida_pawns": 1, "dedicated_pawns": 2},
    ),
    "words and gestures": lambda: (
        _laden(),
        "Creo",
        "Ignem",
        {
            "words": "Quiet",
            "gestures": "Exaggerated",
            "mastery": 2,
            "mastery_abilities": {"quiet casting": 1},
            "talisman": 3,
        },
    ),
    "afflicted tongue": lambda: (
        magus(vf("vf_afflicted_tongue")),
        "Creo",
        "Ignem",
        {"words": "Loud"},
    ),
    "mute": lambda: (magus(vf("vf_mute")), "Creo", "Ignem", {"words": "Firm"}),
    "ritual unspoken": lambda: (
        magus(),
        "Rego",
        "Ignem",
        {"ritual": True, "words": "None", "gestures": "None"},
    ),
    "method caster": lambda: (
        magus(vf("vf_method_caster"), vf("vf_poor_formulaic_magic")),
        "Creo",
        "Ignem",
        {},
    ),
    "spontaneous": lambda: (
        magus(vf("vf_difficult_spontaneous_magic")),
        "Creo",
        "Ignem",
        {"spontaneous": True, "aura": 3},
    ),
}
