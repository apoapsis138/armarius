"""What a season away from the aura they are bound to does to someone Bound to
(Realm) (DE pp. 120-121)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import SeasonYear, next_season, season_of
from ..catalog import DE_BOOK, BoundToAura, Citation
from ..records import MOST_WOUNDS, BoundCheck, Character, SagaDate
from .breakdown import Breakdown, Line
from .characteristics import characteristic_total, size_total
from .context import RuleContext
from .modifiers import facts_in_force
from .sway import Sway
from .wounds import wounded

SICKENS_CITATION = Citation(book=DE_BOOK, page=121, verified=True)

#: The weakest aura of their realm that keeps them well (DE p. 120).
AURA_NEEDED: Final = 5
EASE_FACTOR: Final = 9


@dataclass(frozen=True, slots=True, kw_only=True)
class Bond:
    """One realm they are bound to."""

    realm: str
    #: What the Flaw is called with its realm, such as Bound to Faerie.
    label: str

    def is_met_by(self, usual: Sway) -> bool:
        """Their realm has to hold sway there. Another's that does outweighs
        theirs, however strong theirs is."""
        return usual.realm == self.realm and usual.rating >= AURA_NEEDED


def bonds_of(context: RuleContext) -> tuple[Bond, ...]:
    return tuple(
        Bond(realm=chosen.value, label=context.catalog.label(taken))
        for entry, taken, fact in facts_in_force(context, BoundToAura)
        if (chosen := entry.answer(taken, fact.chosen)) is not None
    )


def is_checked(character: Character, now: SagaDate) -> bool:
    """Whether the season `now` is in is rolled for already."""
    last = character.last_bound_check
    return last is not None and SeasonYear(last.season, last.year) == season_of(now)


def bound_roll(context: RuleContext) -> tuple[Breakdown, Line]:
    """What is added to the die to stay well, and what it has to reach."""
    stamina = characteristic_total(context, "stamina", SICKENS_CITATION)
    target = Line(
        source_id="ease_factor",
        label=f"Ease Factor, {EASE_FACTOR} less Size",
        amount=EASE_FACTOR - size_total(context).total,
        citation=SICKENS_CITATION,
    )
    return replace(stamina, total_kind="bound_to_realm", notes=()), target


def after_bound_roll(context: RuleContext, *, failed: bool) -> Character:
    """The character once this season's roll is made. Failing it costs a Heavy
    Wound, or an Incapacitating one if they failed last season's too. Someone
    with as many wounds as a saga keeps takes no more."""
    character, now = context.character, context.saga.date
    season, last = season_of(now), character.last_bound_check
    checked = replace(
        character,
        last_bound_check=BoundCheck(
            season=season.season, year=season.year, failed=failed
        ),
    )
    if not failed or len(character.wounds) >= MOST_WOUNDS:
        return checked
    again = (
        last is not None
        and last.failed
        and next_season(SeasonYear(last.season, last.year)) == season
    )
    return wounded(checked, now, "Incapacitating" if again else "Heavy", "disease")
