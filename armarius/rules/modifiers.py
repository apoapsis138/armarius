"""Data-driven `Modifier` Interpreter (ADR 0002).

Walks a character's saved catalog entries, resolves each against
`context.catalog`, evaluates any `when` condition against `context`, and
collects every matching `Modifier` as a provenance-bearing `Line`. Entries
missing from the catalog are reported in `unknown` rather than dropped.
`standing` reads every condition, those an entry requires included.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from ..catalog import (
    TARGETS,
    Ability,
    AggravatedByBotch,
    AmountModifier,
    AnyModifier,
    AnyOf,
    Armor,
    Asked,
    Closes,
    Condition,
    CreatedAsAnotherHouse,
    CreationChange,
    Fact,
    FactOfBlank,
    GivenReputation,
    HasFact,
    HasScore,
    HasState,
    HasTheGift,
    Holds,
    HoldsKindVirtue,
    HoldsShare,
    InCircumstance,
    IsOfHouse,
    IsOfType,
    MayEnter,
    Modifier,
    ModifierAim,
    MythicCompanionKind,
    Not,
    Opens,
    OtherPersonIs,
    Part,
    Ratio,
    Studying,
    TotalKind,
    Unstacked,
    UsesGear,
    VirtueOrFlaw,
    WasAnswered,
    Weapon,
    check_modifier_aim,
    check_target,
    folded,
)
from ..records import CHARACTERISTICS, AbilityKey, Chosen, TakenEntry, is_whole_number
from .breakdown import Breakdown, Line, RatioLine, entry_line
from .context import OtherPerson, RuleContext

#: How a condition stands: it is so; only something they have yet to take
#: would make it so; something the catalog lacks may make it so; or what they
#: are or hold keeps it from being so.
Standing = Literal["met", "lacking", "unknown", "broken"]


def matches(condition: Condition | Asked | None, context: RuleContext) -> bool:
    """Whether a catalog entry's `condition` is met."""
    return condition is None or standing(condition, context) == "met"


def standing(condition: Condition | Asked | Part, context: RuleContext) -> Standing:
    """How `condition` stands with the character, and with what the roller
    claims. ValueError for one that only what an entry requires asks."""
    match condition:
        case HasState(state=state):
            # It counts only while something they hold lets them be in it.
            entered = state in context.character.states
            allowed = entered and state in fact_targets(context, MayEnter)
            return "met" if allowed else "lacking"
        case InCircumstance(circumstance=circumstance):
            claimed = circumstance in context.claimed_circumstances
            return "met" if claimed else "lacking"
        case OtherPersonIs():
            other = context.other
            return "met" if other and _is_for(condition, other) else "lacking"
        case Studying(sources=sources, role=role, in_presence_of_art=present):
            study = context.study
            if study is None or study.role != role:
                return "lacking"
            if present and not study.in_presence_of_art:
                return "lacking"
            return "met" if not sources or study.source in sources else "lacking"
        case UsesGear():
            return "met" if _uses(condition, context) else "lacking"
        case IsOfType(type=wanted):
            return "met" if context.character.type == wanted else "broken"
        case IsOfHouse(house=house):
            theirs = context.character.house
            return "met" if theirs == house else "broken" if theirs else "lacking"
        case HasFact(fact=asked):
            # An entry the catalog lacks makes no fact so, for any rule.
            facts = (fact for *_, fact in facts_in_force(context, type(asked)))
            so = any(fact.says_as(asked, as_far=True) for fact in facts)
            return "met" if so else "lacking"
        case Holds():
            return _how_many(condition, context)
        case HoldsShare():
            return _is_share(condition, context)
        case HoldsKindVirtue():
            return _of_their_kind(context)
        case Not() | AnyOf():
            return made_of(condition, context, lambda part: standing(part, context))
        case HasScore() | WasAnswered():
            raise ValueError("only what an entry requires asks that")


def _uses(asked: UsesGear, context: RuleContext) -> bool:
    place = "in_hand" if asked.gear == "weapon" else "worn"
    shape = Weapon if asked.gear == "weapon" else Armor
    used = (
        (piece, context.catalog.get(piece.entry))
        for piece in context.character.gear
        if piece.place == place and piece.entry
    )
    return any(
        isinstance(entry, shape)
        and entry.is_made_as(piece)
        and entry.cost not in (None, asked.cost_other_than)
        for piece, entry in used
    )


def _is_for(condition: OtherPersonIs, other: OtherPerson) -> bool:
    kind, house = condition.is_a, condition.of_house
    if kind and not other.is_a(kind, condition.or_trained_in):
        return False
    if house and not other.is_of_house(house):
        return False
    return not (condition.parma_protects and other.kept_by_parma)


def made_of(
    condition: Not | AnyOf, context: RuleContext, how: Callable[[Part | Not], Standing]
) -> Standing:
    """How a condition made of others stands, where `how` says how each does."""
    match condition:
        case Not(condition=Holds(entry=str(barred))) if barred not in context.catalog:
            # Nothing can say what one the catalog lacks may not be held with.
            return "met"
        case Not(condition=negated):
            # Nor can it say what one is of the sort that may not be.
            return "broken" if how(negated) == "met" else "met"
        case AnyOf(conditions=conditions):
            each = {how(part) for part in conditions}
            order: tuple[Standing, ...] = ("met", "unknown", "broken", "lacking")
            return next(stands for stands in order if stands in each)


def _is_share(asked: HoldsShare, context: RuleContext) -> Standing:
    """How it stands. Any the catalog lacks may be of that entry's kind."""
    held, unknown = held_entries(context)
    if asked.entry in unknown:
        return "unknown"
    copies = [entry for entry, _ in held if entry.id == asked.entry]
    kinds = {entry.kind for entry in copies}
    of_its_kind = sum(entry.kind in kinds for entry, _ in held)
    if len(copies) * asked.share <= of_its_kind:
        return "met"
    unread = sum(t.id in unknown for t in context.character.virtues_and_flaws)
    may_be_met = len(copies) * asked.share <= of_its_kind + unread
    return "unknown" if may_be_met else "broken"


def _how_many(asked: Holds, context: RuleContext) -> Standing:
    held, unknown = held_entries(context)
    count = sum(entry.is_of(asked, taken) for entry, taken in held)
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


def given_reputations(
    context: RuleContext,
) -> Iterator[tuple[VirtueOrFlaw, TakenEntry, GivenReputation]]:
    """Each Reputation that a Virtue or Flaw they hold gives them now, after
    which of them does."""
    for entry, taken in held_entries(context)[0]:
        for given in entry.reputations(taken):
            if matches(given.when, context):
                yield entry, taken, given


def declared_circumstances(context: RuleContext) -> frozenset[str]:
    """Every circumstance the held Virtues and Flaws name, for any total."""
    return frozenset(
        modifier.circumstance
        for entry, taken in held_entries(context)[0]
        for modifier in entry.modifiers_of(taken, AnyModifier)
        if modifier.circumstance
    )


def facts_in_force[F: Fact](
    context: RuleContext, shape: type[F]
) -> Iterator[tuple[VirtueOrFlaw, TakenEntry, F]]:
    """Each fact of that shape that a Virtue or Flaw they hold makes so now,
    after which of them does. One about what fills a blank is a fact for each
    of its answers, but one about all else is a single fact. One that opens the
    kind of an Ability they chose names that kind."""
    for entry, taken in held_entries(context)[0]:
        for fact in entry.facts_of(shape):
            if not entry.was_chosen(fact.if_chosen, taken):
                continue
            if not matches(fact.when, context):
                continue
            if isinstance(fact, Opens):
                yield entry, taken, entry.opened(fact, taken)
                continue
            all_else = isinstance(fact, Closes) and fact.all_but_chosen
            if all_else or not isinstance(fact, FactOfBlank) or not fact.chosen:
                yield entry, taken, fact
                continue
            for each in context.catalog.all_aimed_at(entry, taken, fact.chosen):
                named = replace(fact, chosen="", target=each.value, detail=each.detail)
                yield entry, taken, named


def fact_targets(
    context: RuleContext, shape: type[MayEnter | Opens | Closes]
) -> frozenset[str]:
    """What the facts of that shape that are so of them name."""
    targets = (fact.target for *_, fact in facts_in_force(context, shape))
    return frozenset(target for target in targets if target is not None)


def states_offered(context: RuleContext) -> dict[str, VirtueOrFlaw]:
    """Each state they may be in, with the Virtue or Flaw that lets them."""
    return {fact.target: entry for entry, _, fact in facts_in_force(context, MayEnter)}


def has_the_gift(context: RuleContext) -> bool:
    """Whether a Virtue they hold gives them The Gift (DE p. 83)."""
    return any(True for _ in facts_in_force(context, HasTheGift))


def is_opened(context: RuleContext, entry_id: str) -> bool:
    """Whether a Virtue or Flaw they hold opens that entry to them, as Redcap
    does House Mercere (DE p. 105)."""
    return entry_id in fact_targets(context, Opens)


@dataclass(frozen=True, slots=True, kw_only=True)
class OtherHouse:
    """What says they were created by the rules for a House but their own."""

    held: TakenEntry
    #: The House they are of by it, and the blank that names the other.
    house: str
    blank: str
    #: The House they were created in; empty until it is named.
    origin: str
    #: What to say until then.
    unnamed: str


def other_houses(context: RuleContext) -> Iterator[OtherHouse]:
    """Each thing they hold that makes them of one House and created in another,
    as Guest of House Criamon does (DE p. 84)."""
    for entry, held, fact in facts_in_force(context, CreatedAsAnotherHouse):
        [blank] = (each for each in entry.blanks if each.name == fact.chosen)
        chosen = entry.answer(held, fact.chosen)
        yield OtherHouse(
            held=held,
            house=fact.house,
            blank=fact.chosen,
            origin=chosen.value if chosen else "",
            unnamed=blank.or_none,
        )


def other_house(context: RuleContext) -> OtherHouse | None:
    """The first of `other_houses`, as `join_house` and `settle_house` let
    nobody take a second."""
    return next(other_houses(context), None)


def created_house(context: RuleContext) -> str | None:
    """The id of the House whose rules they are created by, which is their own
    unless what they hold names another."""
    own, other = context.character.house, other_house(context)
    return other.origin if other and other.origin and other.house == own else own


def _matches_target(
    modifier: AmountModifier,
    total_kind: TotalKind,
    target: str | None,
    detail: str,
    chosen: Iterable[Chosen],
) -> bool:
    """`chosen` is each answer to the blank a `Modifier` is aimed by. While it
    has none, it changes nothing."""
    if modifier.total != total_kind:
        return False
    spec = TARGETS.get(total_kind)
    if modifier.chosen:
        if spec is not None and spec.entry_kind is Ability and target is not None:
            key = AbilityKey(target, detail)
            return any(AbilityKey(each.value, each.detail) == key for each in chosen)
        asked = (target, folded(detail))
        return any((each.value, folded(each.detail)) == asked for each in chosen)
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


def amounts_added(modifiers: Sequence[AmountModifier], score: int) -> list[int]:
    """What each adds to that saved score. One with a limit adds or takes what
    there is room for, the nearest limit first, so the order they were taken in
    changes no total. What raises a score and what lowers it count from the
    saved one apart."""
    added = [modifier.amount for modifier in modifiers]
    limits = sorted(
        (limit, at)
        for at, modifier in enumerate(modifiers)
        if (limit := modifier.limit) is not None
    )
    raised = lowered = score
    for limit, at in limits:
        if added[at] > 0:
            added[at] = max(0, min(added[at], limit - raised))
            raised += added[at]
    for limit, at in reversed(limits):
        if added[at] < 0:
            added[at] = min(0, max(added[at], limit - lowered))
            lowered += added[at]
    return added


def held_down(
    context: RuleContext, characteristic: str, lines: Iterable[Line]
) -> tuple[Line, ...]:
    """What brings the `lines` of that Characteristic down to the most that an
    entry they hold lets it be, if they come to more. What counts for one roll,
    as a roller claims or for whom it is with, isn't held down."""
    lasting = (x for x in lines if not (x.circumstance or x.for_other_person))
    reached = sum(line.amount for line in lasting)
    ceilings = [
        (most, at, entry, taken)
        for at, (entry, taken) in enumerate(held_entries(context)[0])
        for modifier in entry.modifiers_of(taken, Modifier)
        if modifier.target == characteristic
        and modifier.amount == 0
        and (most := modifier.limit) is not None
    ]
    if not ceilings:
        return ()
    most, _, entry, taken = min(ceilings, key=lambda each: each[:2])
    if reached <= most:
        return ()
    return (entry_line(entry, context.catalog.label(taken), most - reached),)


def _one_of_unlike_copies[M: AnyModifier](
    found: Sequence[tuple[VirtueOrFlaw, TakenEntry, M]],
) -> list[tuple[VirtueOrFlaw, TakenEntry, M]]:
    """`found` with each claimed Modifier of an entry counted for one choice
    alone, the one most copies have: a roll is made in one of the lands, or
    tempted by one of the sins, that unlike copies are for (DE pp. 70, 115).
    Nothing says which, so that copy is named with no choice."""
    choices: dict[tuple[str, M], list[list[TakenEntry]]] = {}
    for entry, taken, modifier in found:
        if modifier.circumstance:
            groups = choices.setdefault((entry.id, modifier), [])
            for alike in groups:
                if entry.are_alike(alike[0], taken):
                    alike.append(taken)
                    break
            else:
                groups.append([taken])
    kept: list[tuple[VirtueOrFlaw, TakenEntry, M]] = []
    for entry, taken, modifier in found:
        groups = choices.get((entry.id, modifier), [])
        if len(groups) < 2:
            kept.append((entry, taken, modifier))
        elif any(taken is each for each in max(groups, key=len)):
            kept.append((entry, replace(taken, choices=()), modifier))
    return kept


def _stacked(found: Sequence[tuple[AmountModifier, Line]]) -> tuple[Line, ...]:
    """The line of each that counts once those that don't add up are compared:
    the best of each set only one of which does (DE p. 104), and then either the
    best that adds to no other bonus or all the others, whichever is more (DE
    p. 109). A claimed one that is passed over keeps a line that adds nothing,
    so whoever claimed it sees why."""
    sets: dict[str, list[int]] = {}
    for at, (modifier, _) in enumerate(found):
        if isinstance(modifier, Unstacked):
            sets.setdefault(modifier.among, []).append(at)
    best = {
        among: max(
            members,
            # Of two alike, the one that needs no claim.
            key=lambda at: (found[at][1].amount, not found[at][1].circumstance),
        )
        for among, members in sets.items()
    }
    passed = {at for members in sets.values() for at in members} - {*best.values()}
    if (alone := best.get("")) is not None:
        others = {
            at
            for at, (_, line) in enumerate(found)
            if at != alone and at not in passed and line.amount > 0
        }
        together = sum(found[at][1].amount for at in others)
        passed |= others if found[alone][1].amount > together else {alone}
    return tuple(
        replace(line, label=f"{line.label}, with a better one", amount=0)
        if at in passed
        else line
        for at, (_, line) in enumerate(found)
        if at not in passed or line.circumstance
    )


def _aggravated[M: AmountModifier](
    context: RuleContext, entry: VirtueOrFlaw, modifier: M
) -> M:
    """`modifier`, as much as the entry says it is while it is aggravated (DE p.
    135)."""
    character = context.character
    injury = character.lingering_injury_aggravated
    if injury is None or character.play_state == "In Creation":
        return modifier
    for fact in entry.facts_of(AggravatedByBotch):
        if modifier.circumstance == fact.circumstance:
            return replace(modifier, amount=fact.amount)
    return modifier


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
    detail or aim it doesn't have. One with no room left to change a score, or
    that only holds it down, has no line."""
    check_target(total_kind, target, detail)
    check_modifier_aim(total_kind, affects)
    held, unknown = held_entries(context)
    found: list[tuple[VirtueOrFlaw, TakenEntry, AmountModifier]] = []
    for entry, taken in held:
        for modifier in entry.modifiers_of(taken, AmountModifier):
            chosen = context.catalog.all_aimed_at(entry, taken, modifier.chosen)
            if (
                modifier.affects == affects
                and _matches_target(modifier, total_kind, target, detail, chosen)
                and matches(modifier.when, context)
            ):
                found.append((entry, taken, _aggravated(context, entry, modifier)))
    found = _one_of_unlike_copies(found)
    score = saved_score(context, target) if total_kind == "characteristic" else 0
    lines: list[tuple[AmountModifier, Line]] = []
    for (entry, taken, modifier), amount in zip(
        found, amounts_added([each[2] for each in found], score), strict=True
    ):
        picked_from: range | None = None
        if isinstance(modifier, Modifier) and modifier.amount_to is not None:
            picked_from = modifier.amounts
            amount = context.picked_amounts.get(entry.id, amount)
        if amount or modifier.limit is None:
            line = replace(
                entry_line(entry, context.catalog.label(taken), amount),
                circumstance=modifier.circumstance,
                floor=modifier.floor if isinstance(modifier, Modifier) else 0,
                picked_from=picked_from,
                for_other_person=isinstance(modifier.when, OtherPersonIs),
            )
            lines.append((modifier, line))
    return _stacked(lines), unknown


def penalty_total(
    context: RuleContext,
    kind: Literal["fatigue_penalty", "wound_penalty"],
    lines: tuple[Line, ...],
) -> Breakdown:
    """The penalty `lines` add up to, with what they hold changing it once. That
    changes a penalty there already is, and never makes it a bonus (DE pp. 78,
    135)."""
    penalty = sum(line.amount for line in lines)
    if not penalty:
        return Breakdown(total_kind=kind, lines=())
    changes, unknown = collect_modifiers(context, kind)
    over = max(0, penalty + sum(line.amount for line in changes))
    held: list[Line] = []
    for line in changes:
        cut = min(over, max(0, line.amount))
        over -= cut
        held.append(replace(line, amount=line.amount - cut))
    return Breakdown(total_kind=kind, lines=(*lines, *held), unknown=unknown)


def names_ability(
    context: RuleContext,
    entry: VirtueOrFlaw,
    taken: TakenEntry,
    rule: Ratio | CreationChange,
    ability: AbilityKey,
) -> bool:
    """Whether `rule`, one of the entry's, names that Ability as it was `taken`:
    by a blank, or as one of its groups."""
    if not rule.chosen:
        return ability.ability_id in context.catalog.grouped(*rule.ability_groups)
    named = context.catalog.all_aimed_at(entry, taken, rule.chosen)
    return any(AbilityKey(each.value, each.detail) == ability for each in named)


def names_art(
    context: RuleContext,
    entry: VirtueOrFlaw,
    taken: TakenEntry,
    rule: Ratio | CreationChange,
    arts: Collection[str],
) -> bool:
    """As `names_ability`, for any of some Arts."""
    named = context.catalog.all_aimed_at(entry, taken, rule.chosen)
    return any(each.value in arts for each in named)


def collect_ratios(
    context: RuleContext,
    total_kind: TotalKind,
    arts: Collection[str] = (),
    ability: AbilityKey | None = None,
) -> tuple[RatioLine, ...]:
    """Each ratio that what they hold changes that whole total by, if `arts` are
    those it adds, or the one studied, and `ability` the one studied. While a
    blank has no answer, a ratio that names it changes nothing."""

    def adds(entry: VirtueOrFlaw, taken: TakenEntry, ratio: Ratio) -> bool:
        if not (ratio.chosen or ratio.ability_groups):
            return True
        if ratio.chosen and not any(
            context.catalog.all_aimed_at(entry, taken, ratio.chosen)
        ):
            return False
        of_it = (ability and names_ability(context, entry, taken, ratio, ability)) or (
            names_art(context, entry, taken, ratio, arts)
        )
        return bool(of_it) != ratio.all_but

    found = [
        (entry, taken, ratio)
        for entry, taken in held_entries(context)[0]
        for ratio in entry.modifiers_of(taken, Ratio)
        if ratio.total == total_kind
        and matches(ratio.when, context)
        and adds(entry, taken, ratio)
    ]
    return tuple(
        RatioLine(
            source_id=entry.id,
            label=context.catalog.label(taken),
            change=ratio.change,
            part=ratio.part,
            citation=entry.citation,
            circumstance=ratio.circumstance,
        )
        for entry, taken, ratio in _one_of_unlike_copies(found)
    )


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
