"""How high an Ability may be as a character is made (DE p. 48), and what the
entries they hold change of that and of the experience they are made with (DE
pp. 69, 98, 131, 143).

Pattern: Interpreter over the `CreationRules` an entry of the catalog is
written with. No Virtue or Flaw is named here.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

from ..catalog import (
    AbilityCap,
    CreationStage,
    GivenStage,
    Modifier,
    VirtueOrFlaw,
    XpIncrease,
)
from ..records import AbilityKey, TakenEntry
from .breakdown import Breakdown, Line, entry_line
from .characteristics import age
from .context import RuleContext
from .counted_xp import is_about
from .ledger import spends_from
from .modifiers import collect_modifiers, held_entries
from .scores import multiplied, round_up
from .taking import as_created

#: The age the usual guidelines go to for everyone, however the rest of their life
#: is planned (DE p. 55).
END_OF_CHILDHOOD: Final = 5

type _Change = tuple[VirtueOrFlaw, TakenEntry, AbilityCap]


def creation_ability_cap(
    context: RuleContext, ability: str | None = None, detail: str = ""
) -> Breakdown | None:
    """The highest score that kind of the Ability may have while the character
    is being made (DE p. 48), which nothing limits once they are played, or any
    that nothing they hold names if it is None. None while nothing limits it,
    or nothing but their age, which isn't known.

    What an entry prints for an Ability takes the place of all the rest. Else
    what is added to the most for their age comes first, then each halving, and
    last the least that any lets every Ability be."""
    return _cap(as_created(context), ability, detail)


@dataclass(frozen=True, slots=True, kw_only=True)
class Affinity:
    """What an Affinity with one Ability gives it (DE p. 69)."""

    #: The part as much again that experience spent on it counts for.
    part: Fraction
    #: How much higher its limit is than without the Affinity.
    higher: int


def affinity_with(
    context: RuleContext, ability: str, detail: str = ""
) -> Affinity | None:
    """The Affinity they are made with in that kind of the Ability, if any."""
    context, key = as_created(context), AbilityKey(ability, detail)
    held = [
        (entry.id, increase.part)
        for entry, taken in held_entries(context)[0]
        for increase in _affinities(entry)
        if is_about(context, entry, taken, increase, key)
    ]
    if not held:
        return None
    cap = _cap(context, ability, detail)
    without = _cap(context, ability, detail, {id for id, _ in held})
    higher = cap.total - without.total if cap and without else 0
    return Affinity(part=held[0][1], higher=higher)


def affinity_raises(context: RuleContext) -> int:
    """How much an Affinity, held or not, adds to the limit of its Ability."""
    return next(
        (
            change.amount
            for entry in context.catalog.entries.values()
            if isinstance(entry, VirtueOrFlaw) and _affinities(entry)
            for change in entry.modifiers
            if isinstance(change, Modifier)
            and change.total == "creation_ability_cap"
            and change.chosen
        ),
        0,
    )


def _affinities(entry: VirtueOrFlaw) -> list[XpIncrease]:
    """What makes the entry an Affinity: more for experience in the one thing
    chosen for it."""
    return [each for each in entry.creation.xp_increases if each.chosen]


def _cap(
    context: RuleContext,
    ability: str | None,
    detail: str,
    leaving_out: Collection[str] = (),
) -> Breakdown | None:
    """`creation_ability_cap`, without what the entries with the ids in
    `leaving_out` add to the most for their age."""
    key = None if ability is None else AbilityKey(ability, detail)
    changes = _changes(context, key)
    printed = [
        (cap.most, _line(context, entry, taken, cap.most))
        for entry, taken, cap in changes
        if cap.most is not None and cap.names_some
    ]
    bounds = [
        (cap.most, entry, taken)
        for entry, taken, cap in changes
        if cap.most is not None and not cap.names_some
    ]
    added, unknown = collect_modifiers(
        context, "creation_ability_cap", ability, detail=detail
    )
    lines: list[Line] = []
    if printed:
        lines.append(min(printed, key=lambda each: each[0])[1])
        bounds = []
    elif not any(cap.lifted for *_, cap in changes) and (by_age := _by_age(context)):
        lines += (by_age, *(x for x in added if x.source_id not in leaving_out))
        for entry, taken, cap in changes:
            if cap.halved:
                total = _sum(lines)
                half = _half(total, up=cap.halved == "up")
                lines.append(_line(context, entry, taken, half - total))
    if not lines and not bounds:
        return None
    if bounds:
        most, entry, taken = min(bounds, key=lambda each: each[0])
        if not lines:
            lines.append(_line(context, entry, taken, most))
        elif (total := _sum(lines)) > most:
            lines.append(_line(context, entry, taken, most - total))
    return Breakdown(
        total_kind="creation_ability_cap", lines=tuple(lines), unknown=unknown
    )


def is_limited_by_age(context: RuleContext) -> bool:
    """Whether their age limits the Abilities that nothing they hold names."""
    return not _has_no_early_limit(context) and not any(
        cap.lifted for *_, cap in _changes(as_created(context), None)
    )


def _has_no_early_limit(context: RuleContext) -> bool:
    """Whether every year an age limits Abilities in is planned season by season,
    which lifts the limit (DE p. 55)."""
    start = context.character.seasons_start_age
    return start is not None and start <= END_OF_CHILDHOOD


def halvings(
    context: RuleContext, stage: CreationStage, lines: Iterable[Line]
) -> tuple[Line, ...]:
    """What is taken from `lines`, points the stage gives, by each entry that
    halves the experience anyone is made with, rounded down in turn. What a
    Virtue or Flaw gives to spend, and levels of spells, are no part of it."""
    if isinstance(stage, GivenStage) or stage.buys == ("spells",):
        return ()
    total, taken_off = _sum(lines), list[Line]()
    for entry, taken in held_entries(as_created(context))[0]:
        if entry.creation.halves_xp and total > 0:
            half = _half(total)
            taken_off.append(_line(context, entry, taken, half - total))
            total = half
    return tuple(taken_off)


def _changes(context: RuleContext, key: AbilityKey | None) -> list[_Change]:
    """Each change to the limit of that Ability, or of one that none names."""
    return [
        (entry, taken, cap)
        for entry, taken in held_entries(context)[0]
        for cap in entry.creation.ability_caps
        if not cap.names_some
        or (
            key is not None
            and is_about(context, entry, taken, cap, key)
            and not _was_from(context, cap.apart_from, key)
        )
    ]


def _was_from(context: RuleContext, stage: str | None, key: AbilityKey) -> bool:
    """Whether they spent any of that stage's experience on the Ability."""
    return stage is not None and any(
        spend.buys == "abilities" and spend.ability_key == key
        for spend in spends_from(context, stage)
    )


def _by_age(context: RuleContext) -> Line | None:
    """The limit at their age, or at the one they begin to be planned season by
    season at, as it is only on what came before (DE p. 55)."""
    table = context.catalog.table_for("creation_ability_cap")
    reached, start = age(context), context.character.seasons_start_age
    if _has_no_early_limit(context):
        return None
    if reached is not None and start is not None:
        reached = min(reached, start)
    row = None if table is None or reached is None else table.lookup(reached)
    if table is None or row is None:
        return None
    return entry_line(table, f"At age {reached}", row.number("cap"))


def _half(total: int, *, up: bool = False) -> int:
    half = Fraction(1, 2)
    return round_up(total * half) if up else multiplied(total, half)


def _sum(lines: Iterable[Line]) -> int:
    return sum(line.amount for line in lines)


def _line(
    context: RuleContext, entry: VirtueOrFlaw, taken: TakenEntry, amount: int
) -> Line:
    return entry_line(entry, context.catalog.label(taken), amount)
