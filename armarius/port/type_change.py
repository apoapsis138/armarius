"""What a form says before a character is made of a type or changed to one,
worked out by the rules that then do it (`rules/character_types.py`)."""

from __future__ import annotations

from dataclasses import replace

from ..catalog import Catalog
from ..records import CharacterType
from ..rules import RuleContext, as_new_type, steps_emptied, with_copy_ids
from .entry_choices import joined


def begins_with(catalog: Catalog, kind: CharacterType, label: str) -> str:
    """What one of the type is given at the start; empty if nothing is."""
    allowed = catalog.allowance_for(kind)
    if allowed is None or not allowed.grants.entries:
        return ""
    given = joined([catalog.label(each) for each in allowed.grants.entries])
    return f"A {label.lower()} begins play with {given}."


def removed_by(context: RuleContext, to: CharacterType, label: str) -> str:
    """What a character In Creation loses if their type, called `label`, is
    changed `to` another; empty if nothing goes."""
    before = replace(context, character=with_copy_ids(context.character))
    after = as_new_type(replace(before, character=replace(before.character, type=to)))
    kept = {each.copy_id for each in after.virtues_and_flaws}
    lost = [
        context.catalog.label(each)
        for each in before.character.virtues_and_flaws
        if each.copy_id not in kept
    ]
    steps = [stage.label() for stage in steps_emptied(before, after)]
    entered = f"everything entered on {joined(steps)}" if steps else ""
    if not (lost or steps):
        return ""
    if len(lost) > 1 and steps:
        said = f"{', '.join(lost)}, and {entered}"
    else:
        said = joined([*lost, *([entered] if entered else [])])
    return f"☞ Changing from {label} removes {said}."
