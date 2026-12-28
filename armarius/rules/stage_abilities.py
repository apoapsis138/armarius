"""The Abilities a creation stage asks for and those its book advises (DE
pp. 49-50)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from ..catalog import Ability, Citation, CreationStage, ScoreOf, StageAdvice
from ..records import AbilityKey, AbilityXp
from .abilities import ABILITY_STEP
from .context import RuleContext
from .counted_xp import ability_score, counted_when_spent, counted_xp
from .creation import Check, Mark, left_empty
from .ledger import (
    BEFORE_LATER,
    as_they_were,
    count,
    is_begun,
    label_of,
    listed,
    spends_from,
)
from .scores import score_from_xp, xp_for_score
from .stage_years import shared_apprenticeship


def check_stage_abilities(
    context: RuleContext, stage: CreationStage
) -> Iterator[Check]:
    """Whether they have the least the stage asks for, and what it advises.
    Nothing that adds to a score in use counts, nor what the years after the
    stage bought, and too much of an Ability is only what the stage's own
    experience bought. A prorated apprentice skips a magus's minimums and
    advice; an abandoned apprentice who knows Parma Magica receives advice
    citing DE p. 119."""
    if (shared := shared_apprenticeship(context, stage)) is not None:
        if stage.years:
            known = {held.id for held in context.character.abilities if held.xp}
            for advice in shared.entry.advise_if_known:
                ability = context.catalog.get(advice.ability)
                if advice.ability in known and isinstance(ability, Ability):
                    yield Check(
                        step=ability.name,
                        mark="☞",
                        words=advice.words,
                        citation=shared.entry.citation,
                    )
        return
    character = as_they_were(context, stage, None)
    when = BEFORE_LATER if character != context.character else ""
    then = replace(context, character=character)
    if stage.minimums:
        step = f"{stage.label()}: least Abilities"
        begun = is_begun(character, stage.id)
        yield check_minimums(
            then, step, stage.minimums, stage.citation, when, begun=begun
        )
    if stage.advice:
        yield _check_advice(then, stage, stage.advice, when)


def check_minimums(
    context: RuleContext,
    step: str,
    needs: tuple[ScoreOf, ...],
    citation: Citation,
    when: str = "",
    *,
    begun: bool,
) -> Check:
    """Whether they have at least the score of each, nothing that adds to a
    score in use counted. `when` ends the words, for a check of an earlier
    time than now. One still missing breaks the rule once what asks for it is
    `begun`."""
    missing = [need for need in needs if not meets(context, need)]
    mark: Mark = "✔"
    words = ""
    if missing:
        mark = left_empty(begun=begun)
        words = f"They must have at least {_scores(context, missing)}{when}."
    return Check(step=step, mark=mark, words=words, citation=citation)


def _check_advice(
    context: RuleContext, stage: CreationStage, advice: StageAdvice, when: str
) -> Check:
    words: list[str] = []
    if missing := [n for n in advice.recommended if not meets(context, n)]:
        cost = sum(xp_for_score(n.score, ABILITY_STEP) for n in advice.recommended)
        words.append(
            f"Recommended, for {count(cost, 'experience point')} in all: "
            f"{_scores(context, advice.recommended)}. "
            f"Not reached: {_scores(context, missing)}{when}."
        )
    if high := [n for n in advice.seldom_above if _bought(context, stage, n) > n.score]:
        words.append(f"Very few begin with more than {_scores(context, high)}.")
    return Check(
        step=f"{stage.label()}: advice",
        mark="☞" if words else "✔",
        words=" ".join(words),
        citation=advice.citation,
    )


def _held(context: RuleContext, need: ScoreOf) -> AbilityXp:
    """What they have in it, the kind of it compared in any case. Where the
    need names no kind, as a Local Area Lore doesn't, their best of any."""
    wanted = AbilityKey(need.id, need.detail)
    alike = (held for held in context.character.abilities if wanted.matches(held.key))
    none = AbilityXp(id=need.id, detail=need.detail, xp=0)
    return max(alike, key=lambda held: counted_xp(context, held), default=none)


def knows_any(context: RuleContext, needs: tuple[ScoreOf, ...]) -> bool:
    """Whether they have any experience in one of these, given or spent."""
    return any(_held(context, need).xp for need in needs)


def meets(context: RuleContext, need: ScoreOf) -> bool:
    """Whether their score in it is enough, with nothing that adds to a score in
    use counted."""
    return ability_score(context, _held(context, need)) >= need.score


def _bought(context: RuleContext, stage: CreationStage, of: ScoreOf) -> int:
    """The score the stage's own experience comes to in it."""
    key = AbilityKey(of.id, of.detail)
    spent = [
        spend
        for spend in spends_from(context, stage.id)
        if spend.buys == "abilities" and spend.ability_key == key
    ]
    return score_from_xp(counted_when_spent(context, key, spent), ABILITY_STEP)


def _scores(context: RuleContext, needs: list[ScoreOf] | tuple[ScoreOf, ...]) -> str:
    return listed(
        f"{label_of(context, 'abilities', n.id, n.detail)} {n.score}" for n in needs
    )
