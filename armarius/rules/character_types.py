"""What a character's type gives them, and what goes when the type of an
unfinished one changes (DE p. 63).

Pattern: Strategy reduced to a catalog entry. What a type gives is on its
`VirtueFlawAllowance`, given and taken back as a House's gifts are.
"""

from __future__ import annotations

from dataclasses import replace

from ..catalog import CreationStage, VirtueFlawAllowance
from ..records import Character, Grant
from .context import RuleContext
from .experience import refund_xp
from .grants import Gift, give, is_from_type
from .stage_years import is_open_to


def with_type_gifts(context: RuleContext) -> Character:
    """The character with what their type gives, in place of what any type gave
    them before. A copy they took themselves becomes the type's."""
    return give(
        context,
        _gifts(context.allowance),
        (),
        lambda grant: is_from_type(context.catalog, grant),
    )


def as_new_type(context: RuleContext) -> Character:
    """The character as `with_type_gifts` has them once their type has changed,
    without the lines of each step that isn't open to them, or what those
    bought. What the other lines paid for stays, and so does a line of a step
    the catalog has lost, as nothing says whose the step was."""
    character = with_type_gifts(context)
    now = replace(context, character=character)
    ledger = character.creation_ledger
    for line in reversed(range(len(ledger))):
        stage = now.budget(ledger[line].budget)
        if stage and not is_open_to(now, stage):
            character = refund_xp(character, line, keep_paid=True)
    return character


def steps_emptied(before: RuleContext, after: Character) -> tuple[CreationStage, ...]:
    """Each step that has something entered on it before and nothing after, in
    the order the steps are taken in."""
    left = {line.budget for line in after.creation_ledger}
    had = dict.fromkeys(line.budget for line in before.character.creation_ledger)
    order = dict.fromkeys(stage.id for stage in before.catalog.creation_stages)
    found = (before.budget(each) for each in {**order, **had} if each in had)
    return tuple(stage for stage in found if stage and stage.id not in left)


def _gifts(allowed: VirtueFlawAllowance | None) -> tuple[Gift, ...]:
    if allowed is None:
        return ()
    mark = Grant(
        by=allowed.id,
        reason=allowed.label(),
        book=allowed.citation.book,
        page=allowed.citation.page,
    )
    return (Gift(grants=allowed.grants, mark=mark),)
