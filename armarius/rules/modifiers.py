"""Data-driven `Modifier` Interpreter (ADR 0002).

Walks a character's saved catalog entries, resolves each against
`context.catalog`, evaluates any `when` condition against `context`, and
collects every matching `Modifier` as a provenance-bearing `Line`. Entries
missing from the catalog are reported in `unknown` rather than dropped.
`standing` reads every condition, those an entry requires included.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import replace
from typing import Literal

from ..catalog import (
    TARGETS,
    AnyOf,
    Asked,
    Condition,
    Fact,
    FactName,
    HasFact,
    HasState,
    Holds,
    HoldsKindVirtue,
    InCircumstance,
    IsOfHouse,
    IsOfType,
    Modifier,
    ModifierAim,
    MythicCompanionKind,
    Not,
    TotalKind,
    VirtueOrFlaw,
    check_modifier_aim,
    check_target,
    folded,
)
from ..records import CHARACTERISTICS, AbilityKey, Chosen, TakenEntry, is_whole_number
from .breakdown import Line, entry_line
from .context import RuleContext

#: How a condition stands: it is so; only something they have yet to take
#: would make it so; something the catalog lacks may make it so; or what they
#: are or hold keeps it from being so.
Standing = Literal["met", "lacking", "unknown", "broken"]


def matches(condition: Condition | Asked | None, context: RuleContext) -> bool:
    """Whether a catalog entry's `condition` is met."""
    return condition is None or standing(condition, context) == "met"


def standing(condition: Condition | Asked, context: RuleContext) -> Standing:
    """How `condition` stands with the character, and with what the roller
    claims."""
    match condition:
        case HasState(state=state):
            # It counts only while something they hold lets them be in it.
            entered = state in context.character.states
            allowed = entered and state in fact_targets(context, "may_enter")
            return "met" if allowed else "lacking"
        case InCircumstance(circumstance=circumstance):
            claimed = circumstance in context.claimed_circumstances
            return "met" if claimed else "lacking"
        case IsOfType(type=type):
            return "met" if context.character.type == type else "broken"
        case IsOfHouse(house=house):
            theirs = context.character.house
            return "met" if theirs == house else "broken" if theirs else "lacking"
        case HasFact(fact=asked):
            # An entry the catalog lacks makes no fact so, for any rule.
            facts = (fact for *_, fact in facts_in_force(context, asked.name))
            so = any(
                fact.said == asked.said
                and fact.creation_only == asked.creation_only
                and fact.most_score == asked.most_score
                for fact in facts
            )
            return "met" if so else "lacking"
        case Holds():
            return _how_many(condition, context)
        case HoldsKindVirtue():
            return _of_their_kind(context)
        case Not(condition=Holds(entry=str(barred))) if barred not in context.catalog:
            # Nothing can say what one the catalog lacks may not be held with.
            return "met"
        case Not(condition=negated):
            # Nor can it say what one is of the sort that may not be.
            return "broken" if standing(negated, context) == "met" else "met"
        case AnyOf(conditions=conditions):
            each = {standing(part, context) for part in conditions}
            order: tuple[Standing, ...] = ("met", "unknown", "broken", "lacking")
            return next(stands for stands in order if stands in each)


def _how_many(asked: Holds, context: RuleContext) -> Standing:
    held, unknown = held_entries(context)
    count = sum(asked.is_of(entry, taken) for entry, taken in held)
    if asked.entry in unknown:
        # One the catalog has yet to have is still known by its id, and by
        # what was chosen for it.
        chosen = asked.if_chosen
        count = sum(
            taken.id == asked.entry and (chosen is None or chosen.was_given(taken))
            for taken in context.character.virtues_and_flaws
        )
    if asked.most is not None and count > asked.most:
        return "broken"
    if count >= asked.least:
        return "met"
    return "unknown" if unknown and not asked.entry else "lacking"


def _of_their_kind(context: RuleContext) -> Standing:
    chosen = context.character.mythic_kind
    kind = context.catalog.get(chosen or "")
    if not isinstance(kind, MythicCompanionKind):
        return "unknown" if chosen else "lacking"
    held = {taken.id for taken in context.character.virtues_and_flaws}
    return "met" if kind.type_virtue in held else "lacking"


def held_entries(
    context: RuleContext,
) -> tuple[list[tuple[VirtueOrFlaw, TakenEntry]], tuple[str, ...]]:
    """Each Virtue and Flaw that counts, with what the character keeps of it,
    its answers read as `Catalog.as_chosen` has them, and the ids the catalog
    has no Virtue or Flaw for. One of a source that is out of play is neither.

    A copy past what the entry may be taken, in all or with one choice, doesn't
    count even if the character record has it (DE p. 63).
    """
    held, unknown = entries_paid_for(context)
    playing = context.catalog.entries
    return [each for each in held if each[0].id in playing], unknown


def entries_paid_for(
    context: RuleContext,
) -> tuple[list[tuple[VirtueOrFlaw, TakenEntry]], tuple[str, ...]]:
    """As `held_entries`, with those of a source that is out of play as well:
    they do nothing, and still cost or give their points."""
    held: list[tuple[VirtueOrFlaw, TakenEntry]] = []
    unknown: dict[str, None] = {}
    counted: dict[str, list[TakenEntry]] = {}
    for saved in context.character.virtues_and_flaws:
        taken = context.catalog.as_chosen(saved)
        entry = context.catalog.known(taken.id)
        if not isinstance(entry, VirtueOrFlaw):
            unknown[taken.id] = None
        elif entry.has_room(taken, counted.setdefault(entry.id, [])):
            counted[entry.id].append(taken)
            held.append((entry, taken))
    return held, tuple(unknown)


def social_statuses(
    context: RuleContext,
) -> tuple[tuple[tuple[VirtueOrFlaw, TakenEntry], ...], tuple[str, ...]]:
    """The Social Status entries held, which alone give a rank (DE pp. 45,
    47), as `held_entries` has them, and the ids the catalog doesn't have, any
    of which may be one."""
    held, unknown = held_entries(context)
    return tuple(
        (entry, taken)
        for entry, taken in held
        if "social_status" in entry.categories(taken)
    ), unknown


def declared_circumstances(context: RuleContext) -> frozenset[str]:
    """Every circumstance the held Virtues and Flaws name, for any total."""
    return frozenset(
        modifier.circumstance
        for entry, taken in held_entries(context)[0]
        for modifier in entry.modifiers_of(taken)
        if modifier.circumstance
    )


def facts_in_force(
    context: RuleContext, name: FactName
) -> Iterator[tuple[VirtueOrFlaw, TakenEntry, Fact]]:
    """Each fact called `name` that a Virtue or Flaw they hold makes so now,
    after which of them does."""
    for entry, taken in held_entries(context)[0]:
        for fact in entry.facts_named(name):
            if entry.was_chosen(fact.if_chosen, taken) and matches(fact.when, context):
                yield entry, taken, fact


def fact_targets(context: RuleContext, name: FactName) -> frozenset[str]:
    """What the facts called `name` that are so of them name."""
    targets = (fact.target for *_, fact in facts_in_force(context, name))
    return frozenset(target for target in targets if target is not None)


def has_the_gift(context: RuleContext) -> bool:
    """Whether a Virtue they hold gives them The Gift (DE p. 83)."""
    return any(True for _ in facts_in_force(context, "has_the_gift"))


def is_opened(context: RuleContext, entry_id: str) -> bool:
    """Whether a Virtue or Flaw they hold opens that entry to them, as Redcap
    does House Mercere (DE p. 105)."""
    return entry_id in fact_targets(context, "opens")


def _matches_target(
    modifier: Modifier,
    total_kind: TotalKind,
    target: str | None,
    detail: str,
    chosen: Chosen | None,
) -> bool:
    """`chosen` is what fills the blank a `Modifier` is aimed by. While nothing
    does, it changes nothing."""
    if modifier.total != total_kind:
        return False
    if modifier.chosen:
        if chosen is None:
            return False
        if total_kind == "ability" and target is not None:
            return AbilityKey(chosen.value, chosen.detail) == AbilityKey(target, detail)
        return (chosen.value, folded(chosen.detail)) == (target, folded(detail))
    spec = TARGETS.get(total_kind)
    if spec is not None and not spec.required:
        if modifier.target is None:
            return True
        if modifier.target != target or target is None:
            return False
        return AbilityKey(modifier.target, modifier.detail).matches(
            AbilityKey(target, detail)
        )
    return modifier.target == target


def saved_score(context: RuleContext, characteristic: str | None) -> int:
    """Their score in that Characteristic before anything changes it."""
    if characteristic not in CHARACTERISTICS:
        raise ValueError("That is no Characteristic.")
    return getattr(context.character, characteristic)


def amounts_added(modifiers: Sequence[Modifier], score: int) -> list[int]:
    """What each adds to that saved score. One with a most adds what there is
    room for, the lowest most first, so the order they were taken in changes no
    total."""
    added = [modifier.amount for modifier in modifiers]
    mosts = [(m.most_score, at) for at, m in enumerate(modifiers)]
    for most, at in sorted((most, at) for most, at in mosts if most is not None):
        added[at] = max(0, min(added[at], most - score))
        score += added[at]
    return added


def _one_of_unlike_copies(
    found: Sequence[tuple[VirtueOrFlaw, TakenEntry, Modifier]],
) -> list[tuple[VirtueOrFlaw, TakenEntry, Modifier]]:
    """`found` with each claimed Modifier of an entry counted for one choice
    alone, the one most copies have: a roll is made in one of the lands, or
    tempted by one of the sins, that unlike copies are for (DE pp. 70, 115).
    Nothing says which, so that copy is named with no choice."""
    choices: dict[tuple[str, Modifier], list[list[TakenEntry]]] = {}
    for entry, taken, modifier in found:
        if modifier.circumstance:
            groups = choices.setdefault((entry.id, modifier), [])
            for alike in groups:
                if entry.are_alike(alike[0], taken):
                    alike.append(taken)
                    break
            else:
                groups.append([taken])
    kept: list[tuple[VirtueOrFlaw, TakenEntry, Modifier]] = []
    for entry, taken, modifier in found:
        groups = choices.get((entry.id, modifier), [])
        if len(groups) < 2:
            kept.append((entry, taken, modifier))
        elif any(taken is each for each in max(groups, key=len)):
            kept.append((entry, replace(taken, choices=()), modifier))
    return kept


def collect_modifiers(
    context: RuleContext,
    total_kind: TotalKind,
    target: str | None = None,
    *,
    detail: str = "",
    affects: ModifierAim = "total",
) -> tuple[tuple[Line, ...], tuple[str, ...]]:
    """Matching modifier `Line`s for `total_kind` (and optional `target`,
    `detail` and `affects`), and any unknown entry ids. ValueError for a target,
    detail or aim it doesn't have. One with no room left to raise a score has no
    line."""
    check_target(total_kind, target, detail)
    check_modifier_aim(total_kind, affects)
    held, unknown = held_entries(context)
    found: list[tuple[VirtueOrFlaw, TakenEntry, Modifier]] = []
    for entry, taken in held:
        for modifier in entry.modifiers_of(taken):
            aim = modifier.chosen
            chosen = context.catalog.aimed_at(entry, taken, aim) if aim else None
            if (
                modifier.affects == affects
                and _matches_target(modifier, total_kind, target, detail, chosen)
                and matches(modifier.when, context)
            ):
                found.append((entry, taken, modifier))
    found = _one_of_unlike_copies(found)
    score = saved_score(context, target) if total_kind == "characteristic" else 0
    lines: list[Line] = []
    for (entry, taken, modifier), amount in zip(
        found, amounts_added([each[2] for each in found], score), strict=True
    ):
        ranged = modifier.amount_to is not None
        if ranged:
            amount = context.picked_amounts.get(entry.id, amount)
        if amount or modifier.most_score is None:
            line = entry_line(entry, context.catalog.label(taken), amount)
            lines.append(
                replace(
                    line,
                    circumstance=modifier.circumstance,
                    floor=modifier.floor,
                    picked_from=modifier.amounts if ranged else None,
                )
            )
    return tuple(lines), unknown


def check_picked(picked: Mapping[str, int], lines: Iterable[Line]) -> None:
    """ValueError unless the storyguide `picked` an amount, by entry id, for each
    of a roll's `lines` that the book prints as a range, within it, and for
    nothing else."""
    ranged = {line.source_id: line for line in lines if line.picked_from}
    if picked.keys() - ranged.keys():
        raise ValueError("An amount picked for this roll changes nothing on it.")
    for entry_id, line in ranged.items():
        amounts = line.picked_from
        amount = picked.get(entry_id)
        if amounts and not (is_whole_number(amount) and amount in amounts):
            least, most = sorted((amounts[0], amounts[-1]), key=abs)
            raise ValueError(
                f"The storyguide picks what {line.label} adds, from {least:+} to"
                f" {most:+}."
            )
