"""Who tends a character's wounds, as one viewer may know of them: each by name,
with the score they tend with."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from ..catalog import Catalog
from ..records import AbilityKey, Character, Medic, Wound, WoundCause
from ..rules import (
    RuleContext,
    ability_held,
    ability_score_total,
    halved_outside_specialty,
    medic_for,
    specialty_in_use,
)
from ..seats import Viewer
from ..store import SagaReads
from .sheet import SeenContext
from .subject import character_read

#: The characters who tend someone, by id, each as the viewer may read them.
type Medics = Mapping[str, SeenContext]


def medics_of(
    saga: SagaReads,
    viewer: Viewer,
    character: Character,
    catalog: Catalog,
    *,
    for_players: bool = False,
) -> Medics:
    """Whoever of the saga tends them, as `viewer` may read each. One they may
    not read is absent, as is one since deleted."""
    found: dict[str, SeenContext] = {}
    with saga.snapshot():
        for medic in (character.chirurgeon, character.physician):
            if medic is None or medic.character_id is None:
                continue
            who = character_read(
                saga, viewer, medic.character_id, catalog, for_players=for_players
            )
            if who is not None:
                found[medic.character_id] = who[0]
    return found


def medic_named(
    medic: Medic | None, cause: WoundCause, medics: Medics, catalog: Catalog
) -> str:
    """Such as "Alys (Chirurgy 3)"; empty for nobody the viewer may know of."""
    if medic is None:
        return ""
    if medic.character_id is None:
        return tending_as(medic.name, medic.score, cause, catalog)
    who = medics.get(medic.character_id)
    if who is None:
        return ""
    return tending_as(who.character.name, tends_with(who.rules, cause), cause, catalog)


def tends_with(context: RuleContext, cause: WoundCause) -> int:
    """Their score in the Ability a wound of that cause is tended with; 0 for one
    who never learned it."""
    ability = context.catalog.tends(cause)
    if not ability or not ability_held(context.character, ability.id, "").xp:
        return 0
    return ability_score_total(context, ability).total


def is_specialist(context: RuleContext, cause: WoundCause) -> bool:
    """Whether it matters to what they add that their specialization fits."""
    ability = context.catalog.tends(cause)
    if ability is None:
        return False
    if specialty_in_use(context, ability_held(context.character, ability.id, "")):
        return True
    score, key = tends_with(context, cause), AbilityKey(ability.id, "")
    return halved_outside_specialty(context, key, score) is not None


def tending_as(name: str, score: int, cause: WoundCause, catalog: Catalog) -> str:
    ability = catalog.tends(cause)
    return f"{name} ({ability.name} {score})" if ability else name


def with_medic(context: RuleContext, wound: Wound, medics: Medics) -> RuleContext:
    """`context` for a roll to recover from `wound`, with who tends it."""
    medic = medic_for(context.character, wound.cause)
    who = medics.get(medic.character_id or "") if medic else None
    return replace(context, medic=who.character if who else None)
