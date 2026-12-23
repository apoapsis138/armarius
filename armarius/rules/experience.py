"""The experience a character is made with (DE pp. 48-49), and the ledger that
says which creation budget paid for what.

Pattern: Strategy reduced to a catalog entry. Each budget is a
`CreationStage`, and one function works out any of them, so a pack that adds a
stage adds a budget.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from ..catalog import DE_BOOK, Ability, Citation, CreationStage
from ..records import AbilityXp, Character, CreationSpend
from .breakdown import Breakdown, Line
from .characteristics import age
from .context import RuleContext
from .creation import Check, Mark, worst
from .modifiers import collect_modifiers

LATER_LIFE_CITATION = Citation(book=DE_BOOK, page=49, verified=True)


def spend_xp(character: Character, spend: CreationSpend) -> Character:
    """The character with the experience in their Ability, and the line that
    says what paid for it last in their ledger."""
    held = _held(character, spend) or AbilityXp(
        id=spend.target, detail=spend.detail, xp=0
    )
    return replace(
        _with(character, replace(held, xp=held.xp + spend.amount)),
        creation_ledger=(*character.creation_ledger, spend),
    )


def refund_xp(character: Character, line: int) -> Character:
    """The character without that line of their ledger, counted from 0, or
    what it bought. What a storyguide has since taken away by hand isn't taken
    twice, and what was given for free stays. ValueError for no such line."""
    ledger = character.creation_ledger
    if type(line) is not int or not 0 <= line < len(ledger):
        raise ValueError("The creation ledger has no such line.")
    spend = ledger[line]
    character = replace(character, creation_ledger=ledger[:line] + ledger[line + 1 :])
    held = _held(character, spend)
    if held is None:
        return character
    left = max(held.xp - spend.amount, held.granted_xp)
    return _with(character, replace(held, xp=left))


def creation_stages(context: RuleContext) -> tuple[CreationStage, ...]:
    """Every creation budget there is, in the catalog's order."""
    entries = context.catalog.entries.values()
    return tuple(entry for entry in entries if isinstance(entry, CreationStage))


def yearly_xp(context: RuleContext, stage: CreationStage) -> Breakdown:
    """The experience the stage gives for each year it counts (DE p. 49)."""
    modifiers, unknown = collect_modifiers(context, "creation_yearly_xp", stage.id)
    each_year = Line(
        source_id=stage.id,
        label=stage.label(),
        amount=stage.yearly_xp,
        citation=stage.citation,
    )
    return Breakdown(
        total_kind="creation_yearly_xp",
        lines=((each_year,) if stage.yearly_xp else ()) + modifiers,
        unknown=unknown,
    )


def experience_left(context: RuleContext, stage: CreationStage) -> Breakdown:
    """The experience points left of the stage's, less than 0 if too many are
    spent. The years it gives them for are counted from the character's age,
    and none are while that isn't known."""
    modifiers, unknown = collect_modifiers(context, "creation_xp", stage.id)
    lines: list[Line] = []
    if stage.xp:
        lines.append(
            Line(
                source_id=stage.id,
                label="Experience to spend",
                amount=stage.xp,
                citation=stage.citation,
            )
        )
    notes: tuple[str, ...] = ()
    if yearly := yearly_xp(context, stage).lines:
        reached = age(context)
        years = 0 if reached is None else max(0, reached - stage.after_age)
        if reached is None:
            notes = (
                f"Their age isn't known, so no year after {stage.after_age} is "
                "counted. Their year of birth gives it.",
            )
        elif years:
            lines.extend(
                replace(
                    line,
                    label=f"{line.label}, {line.amount:+d} for each of "
                    f"{_count(years, 'year')}",
                    amount=line.amount * years,
                )
                for line in yearly
            )
    lines.extend(modifiers)
    lines.extend(
        Line(
            source_id=ability.id if ability else stage.id,
            label=_label(context, spend.target, spend.detail),
            amount=-spend.amount,
            citation=stage.citation,
        )
        for spend in _spends(context, stage.id)
        for ability in (_ability(context, spend.target),)
    )
    return Breakdown(
        total_kind="creation_xp", lines=tuple(lines), unknown=unknown, notes=notes
    )


def check_experience(context: RuleContext) -> tuple[Check, ...]:
    """How every creation budget stands, and what no budget accounts for."""
    checks = [_check_stage(context, stage) for stage in creation_stages(context)]
    if by_hand := _check_by_hand(context):
        checks.append(by_hand)
    return tuple(checks)


def _check_stage(context: RuleContext, stage: CreationStage) -> Check:
    budget = experience_left(context, stage)
    left = budget.total
    points = _count(abs(left), "experience point")
    parts: list[tuple[Mark, str]] = [("☞", note) for note in budget.notes]
    if left < 0:
        parts.append(("✘", f"{points} too many spent."))
    else:
        parts.append(
            ("✔", f"{points} left to spend." if left else "Every point is spent.")
        )
    return Check(
        step=stage.label(),
        mark=worst(mark for mark, _ in parts),
        words=" ".join(words for _, words in parts),
        citation=stage.citation,
        budget=budget,
    )


def _check_by_hand(context: RuleContext) -> Check | None:
    """Advice about each Ability whose experience isn't what was given for
    free and what the ledger paid for, as a storyguide's edit leaves it, and
    about what a budget the catalog has lost paid for. None if there is
    nothing to say."""
    character = context.character
    unpaid = {(a.id, a.detail): a.xp - a.granted_xp for a in character.abilities}
    lost = 0
    for spend in character.creation_ledger:
        key = (spend.target, spend.detail)
        unpaid[key] = unpaid.get(key, 0) - spend.amount
        if not isinstance(context.catalog.get(spend.budget), CreationStage):
            lost += spend.amount
    words = [
        f"{_label(context, target, detail)}: "
        f"{_count(abs(xp), 'experience point')} "
        + ("from no step." if xp > 0 else "fewer than its steps paid for.")
        for (target, detail), xp in unpaid.items()
        if xp
    ]
    if lost:
        words.append(
            f"The catalog has no entry for the step that gave "
            f"{_count(lost, 'experience point')}."
        )
    if not words:
        return None
    return Check(
        step="Experience by hand",
        mark="☞",
        words=" ".join(words),
        citation=LATER_LIFE_CITATION,
    )


def _spends(context: RuleContext, stage_id: str) -> Iterator[CreationSpend]:
    return (
        spend for spend in context.character.creation_ledger if spend.budget == stage_id
    )


def _ability(context: RuleContext, target: str) -> Ability | None:
    entry = context.catalog.get(target)
    return entry if isinstance(entry, Ability) else None


def _label(context: RuleContext, target: str, detail: str) -> str:
    ability = _ability(context, target)
    return ability.label(detail) if ability else "An Ability the catalog doesn't have"


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def _held(character: Character, spend: CreationSpend) -> AbilityXp | None:
    key = (spend.target, spend.detail)
    return next((a for a in character.abilities if (a.id, a.detail) == key), None)


def _with(character: Character, ability: AbilityXp) -> Character:
    """The character with `ability` in place of what they had in it, or last;
    one with no experience left is gone."""
    key = (ability.id, ability.detail)
    kept = (ability,) if ability.xp else ()
    abilities: list[AbilityXp] = []
    found = False
    for held in character.abilities:
        if (held.id, held.detail) == key:
            abilities.extend(kept)
            found = True
        else:
            abilities.append(held)
    return replace(character, abilities=(*abilities, *(() if found else kept)))
