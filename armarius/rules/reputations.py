"""Reputations, and whether someone has heard of the character (DE pp. 28-29)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..catalog import DE_BOOK, Catalog, Citation, CitedTable, EntryRef
from ..records import Character, NonBlankText, Reputation, check_int
from .breakdown import Breakdown, Line, entry_line
from .context import RuleContext
from .modifiers import held_entries
from .scores import score_from_xp, xp_for_score

REPUTATION_CITATION = Citation(book=DE_BOOK, page=28, verified=True)

#: Experience points for each point of a Reputation's score: it is treated as
#: an Ability (DE p. 386).
REPUTATION_STEP = 5


def reputation_score(held: Reputation) -> int:
    """The score its experience points have bought (DE p. 386)."""
    return score_from_xp(held.xp, REPUTATION_STEP)


def next_reputation_xp(held: Reputation) -> int:
    """The experience points its next score costs in all (DE p. 386)."""
    return xp_for_score(reputation_score(held) + 1, REPUTATION_STEP)


def reputation_at(score: int, *, content: str, type: str, bad: bool) -> Reputation:
    """A Reputation entered as a score, kept as the experience points it
    costs. ValueError for a score below 1, which nobody gains."""
    check_int(score, "Reputation score", minimum=1)
    return Reputation(
        content=content, type=type, bad=bad, xp=xp_for_score(score, REPUTATION_STEP)
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldReputation:
    """One of a character's Reputations and where it comes from."""

    content: str
    #: The catalog id of its type.
    type: str
    bad: bool
    #: Its type's steps; None for a type the catalog doesn't have.
    table: CitedTable | None
    #: The held Virtue or Flaw that gives it; None for one kept on the
    #: character.
    given_by: EntryRef | None
    #: Which copy of that entry it is, as saved; empty for one kept.
    given_copy: str
    #: What gives it, adding its score to a roll.
    line: Line


def held_reputations(context: RuleContext) -> tuple[HeldReputation, ...]:
    """Every Reputation the character has: those kept on them, then those
    their Virtues and Flaws give, which last as long as the entry does."""
    catalog = context.catalog
    kept = tuple(
        HeldReputation(
            content=held.content,
            type=held.type,
            bad=held.bad,
            table=catalog.table(held.type, measures="reputation_type"),
            given_by=None,
            given_copy="",
            line=Line(
                source_id="reputation",
                label=f"Reputation: {held.content}",
                amount=reputation_score(held),
                citation=REPUTATION_CITATION,
            ),
        )
        for held in context.character.reputations
    )
    given = tuple(
        HeldReputation(
            content=content,
            type=reputation.type,
            bad=reputation.bad,
            table=catalog.table(reputation.type, measures="reputation_type"),
            given_by=catalog.ref_of(taken),
            given_copy=taken.copy_id,
            line=entry_line(
                entry, f"{catalog.label(taken)}: {content}", reputation.score
            ),
        )
        for entry, taken in held_entries(context)[0]
        for reputation in entry.reputations(taken)
        if (content := catalog.answered(entry, taken, reputation.content)) is not None
    )
    return kept + given


def reputation_types(catalog: Catalog) -> tuple[CitedTable, ...]:
    """What a Reputation may be among, in the catalog's order (DE p. 28)."""
    return tuple(
        entry
        for entry in catalog.entries.values()
        if isinstance(entry, CitedTable) and entry.measures == "reputation_type"
    )


def replaced_by(context: RuleContext, held: Reputation) -> HeldReputation | None:
    """The bad Reputation that `held`, which is kept on them, is meant to
    replace (DE p. 386); None if they have no such one now."""
    if not held.replaces:
        return None
    named = (NonBlankText(held.replaces), held.replaces_type)
    return next(
        (
            each
            for each in held_reputations(context)
            if each.bad and (NonBlankText(each.content), each.type) == named
        ),
        None,
    )


def with_reputation(
    context: RuleContext, before: Reputation | None, after: Reputation | None
) -> Character:
    """The character with `after` kept in place of `before`: one gained if
    there is nothing before, and lost if there is nothing after. Another that
    is meant to replace `before` follows it to its new name and type, and
    replaces nothing once it is no longer a bad one, unless a Virtue or Flaw
    gives them one just like it."""
    now = after if after is not None and after.bad else None
    was = (before.content_key, before.type) if before and before.bad else None
    if was is not None and any(
        each.given_by is not None
        and each.bad
        and (NonBlankText(each.content), each.type) == was
        for each in held_reputations(context)
    ):
        was = None

    def following(other: Reputation) -> Reputation:
        if (
            was is None
            or not other.replaces
            or (NonBlankText(other.replaces), other.replaces_type) != was
        ):
            return other
        if now is not None and (now.content_key, now.type) == (
            other.content_key,
            other.type,
        ):
            return replace(other, replaces="", replaces_type="")
        return replace(
            other,
            replaces=now.content if now else "",
            replaces_type=now.type if now else "",
        )

    held = context.character.reputations
    kept = [after if each == before else following(each) for each in held]
    if before is None:
        kept.append(after)
    return replace(context.character, reputations=tuple(filter(None, kept)))


def rollable_type(held: HeldReputation) -> CitedTable:
    """The type a roll with the Reputation takes its Ease Factor from. ValueError
    for one the catalog doesn't have, or that the book gives no Ease Factors."""
    if held.table is None:
        raise ValueError(
            "That Reputation's type isn't one this app has, so it can't be rolled."
        )
    if not held.table.rows:
        raise ValueError(
            f"The book gives {held.table.name} no Ease Factors, so the storyguide "
            "says who has heard of it."
        )
    return held.table


def reputation_roll(
    context: RuleContext,
    *,
    content: str,
    type: str,
    given_by: EntryRef | None,
    step: int,
) -> tuple[Breakdown, Line]:
    """What is added to the die to see whether someone has heard of the
    character, and the Ease Factor `step` of the Reputation's type that the
    roll has to reach (DE p. 28). ValueError for a Reputation the character
    doesn't have, a type the catalog doesn't, or a step its type doesn't."""
    try:
        wanted = NonBlankText(content)
    except ValueError:
        raise ValueError(f"{context.character.name} has no such Reputation.") from None
    held = next(
        (
            h
            for h in held_reputations(context)
            if (NonBlankText(h.content), h.type, h.given_by) == (wanted, type, given_by)
        ),
        None,
    )
    if held is None:
        raise ValueError(f"{context.character.name} has no such Reputation.")
    table = rollable_type(held)
    row = table.lookup(step)
    if row is None:
        raise ValueError(f"A {table.name} has no distance at Ease Factor {step}.")
    return (
        Breakdown(total_kind="reputation", lines=(held.line,)),
        entry_line(table, f"Ease Factor ({row.text('distance')})", step),
    )
