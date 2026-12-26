"""Reputations, and whether someone has heard of the character (DE pp. 28-29)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..catalog import DE_BOOK, Catalog, Citation, CitedTable, EntryRef
from ..records import Character, Reputation, check_int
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
            content=(content := catalog.filled(entry, taken, reputation.content)),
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
        for reputation in entry.grants.reputations
    )
    return kept + given


def reputation_types(catalog: Catalog) -> tuple[CitedTable, ...]:
    """What a Reputation may be among, in the catalog's order (DE p. 28)."""
    return tuple(
        entry
        for entry in catalog.entries.values()
        if isinstance(entry, CitedTable) and entry.measures == "reputation_type"
    )


def with_reputation(
    context: RuleContext, before: Reputation | None, after: Reputation | None
) -> Character:
    """The character with `after` kept in place of `before`: one gained if
    there is nothing before, and lost if there is nothing after. Another that
    is meant to replace `before` (DE p. 386) follows it to its new name, and
    replaces nothing once it is no longer a bad one."""
    character = context.character
    kept = [after if held == before else held for held in character.reputations]
    if before is None:
        kept.append(after)
    changed = replace(character, reputations=tuple(filter(None, kept)))
    if before is None:
        return changed
    now = held_reputations(replace(context, character=changed))
    if any(each.bad and each.content == before.content for each in now):
        return changed
    name = after.content if after is not None and after.bad else ""
    return replace(
        changed,
        reputations=tuple(
            replace(held, replaces=name) if held.replaces == before.content else held
            for held in changed.reputations
        ),
    )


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
    held = next(
        (
            h
            for h in held_reputations(context)
            if (h.content, h.type, h.given_by) == (content, type, given_by)
        ),
        None,
    )
    if held is None:
        raise ValueError(f"{context.character.name} has no such Reputation.")
    if held.table is None:
        raise ValueError(
            "That Reputation's type isn't one this app has, so it can't be rolled."
        )
    row = held.table.lookup(step)
    if row is None:
        raise ValueError(f"A {held.table.name} has no distance at Ease Factor {step}.")
    return (
        Breakdown(total_kind="reputation", lines=(held.line,)),
        entry_line(held.table, f"Ease Factor ({row.text('distance')})", step),
    )
