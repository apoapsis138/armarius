"""What a character's Virtues cost and their Flaws pay for, and whether they
keep to what their type may start with (DE pp. 61-63).

Pattern: Specification reduced to plain functions. Each type's limits are a
catalog entry, so no type is named here. A type with no such entry has no
points and no checks. A kind of Mythic Companion whose own text gives points
has those in place of its type's (DE pp. 56, 58).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import (
    DE_BOOK,
    Citation,
    KindPoints,
    MythicCompanionKind,
    VirtueCategory,
    VirtueFlawAllowance,
    VirtueKind,
    VirtueOrFlaw,
    VirtueSize,
)
from ..records import Chosen, TakenEntry
from .access import check_closed_classes
from .breakdown import Breakdown, Line, entry_line
from .context import RuleContext
from .creation import (
    Check,
    Concern,
    CreationCheck,
    Mark,
    check_trait_limits,
    in_points,
    worst,
)
from .experience import creation_stages
from .grants import check_gifts, is_from_type
from .modifiers import collect_modifiers, entries_paid_for, held_entries
from .mythic_kinds import (
    is_free_from_kind,
    is_from_kind,
    kind_in_force,
    pays_what_is_required,
)
from .requirements import (
    bars,
    check_good_reputations,
    check_raised_scores,
    check_requirements,
    check_social_statuses,
)
from .taking import as_created, with_copy_ids

#: What one of each size costs, or pays for if it is a Flaw (DE p. 61).
SIZE_POINTS: Final[dict[VirtueSize, int]] = {"free": 0, "minor": 1, "major": 3}
_TAINTED_CITATION: Final = Citation(book=DE_BOOK, page=66, verified=True)


def flaw_points(context: RuleContext) -> Breakdown | None:
    """The points of Flaws they may still take, less than 0 if they have too
    many. None if nothing says how many their type may have."""
    terms = _terms(context)
    return terms and _left(context, "flaw", (terms.flaws,))


def virtue_points(context: RuleContext) -> Breakdown | None:
    """The points of Virtues their Flaws pay for and they have yet to spend,
    less than 0 if they have spent too many. None as `flaw_points`."""
    terms = _terms(context)
    return terms and _left(context, "virtue", terms.virtues)


def points_held(context: RuleContext, kind: VirtueKind) -> int:
    """What the Virtues or the Flaws they hold come to, whenever they gained
    them, less those given at no cost."""
    return sum(
        SIZE_POINTS[entry.size]
        for entry, taken in entries_paid_for(context)[0]
        if entry.kind == kind and not is_given_free(context, taken)
    )


def minor_flaws(context: RuleContext) -> tuple[int, int | None]:
    """How many Minor Flaws count against their type's limit, and the limit;
    None for no limit."""
    terms = _terms(context)
    counted = sum(entry.size == "minor" for entry, _ in _counted(context, "flaw"))
    return counted, terms.minor_flaws if terms else None


def check_flaws(context: RuleContext) -> Check | None:
    """Whether they have no more Flaws than their type may start with."""
    terms, budget = _terms(context), flaw_points(context)
    if terms is None or budget is None:
        return None
    left = budget.total
    minor, most = minor_flaws(context)
    broken: list[str] = []
    if left < 0:
        broken.append(f"{in_points(-left)} of Flaws too many.")
    if most is not None and minor > most:
        broken.append(f"{minor} Minor Flaws, and no more than {most} may be taken.")
    room = f"Room for {in_points(left)} more." if left else ""
    return _check(context, "Flaws", broken, room, terms.flaws.citation, budget)


def check_virtues(context: RuleContext) -> Check | None:
    """Whether their Flaws pay for their Virtues, and whether any could."""
    terms, budget = _terms(context), virtue_points(context)
    if terms is None or budget is None:
        return None
    left = budget.total
    spent = sum(line.amount for line in terms.virtues) - left
    beyond = spent - terms.most_virtues
    broken: list[str] = []
    if left < 0:
        broken.append(f"{in_points(-left)} of Virtues their Flaws don't pay for.")
    if beyond > 0:
        broken.append(f"{in_points(beyond)} more than any Flaws could pay for.")
    room = f"{in_points(left)} left to spend." if left else ""
    check = _check(context, "Virtues", broken, room, terms.flaws.citation, budget)
    if left <= 0:
        return check
    return replace(check, mark=worst((check.mark, "☞")), unspent=left)


def _is_barred(
    categories: tuple[VirtueCategory, ...], barred: tuple[VirtueCategory, ...]
) -> bool:
    """Whether any type it is of is barred. One that is General as well as
    Hermetic is open to whoever may take a General one (DE p. 86)."""
    if "general" in categories:
        barred = tuple(each for each in barred if each != "hermetic")
    return not set(categories).isdisjoint(barred)


def check_barred(context: RuleContext) -> Check | None:
    """Every size, category and entry barred to their type, whoever gave it."""
    allowed = context.allowance
    if allowed is None:
        return None
    created = as_created(context)
    held, _ = held_entries(created)
    barred = [
        taken
        for entry, taken in held
        if entry.size in allowed.barred_sizes
        or _is_barred(entry.categories(taken), allowed.barred_categories)
        or any(bars(created, need) for need in entry.requires)
    ]

    def not_theirs(among: Iterable[TakenEntry]) -> str:
        names = ", ".join(map(context.catalog.label, among))
        return f"Not for their type: {names}."

    return Check(
        step="Virtues and Flaws for their type",
        mark="✘" if barred else "✔",
        words=not_theirs(barred) if barred else "",
        citation=allowed.citation,
        about=tuple(Concern(each.copy_id, not_theirs((each,))) for each in barred),
    )


def check_tainted(context: RuleContext) -> tuple[Check, ...]:
    """Advice for each of their Virtues and their Flaws that more points of
    are Tainted than should be, which holds no one back (DE p. 66)."""
    allowed = context.allowance
    if allowed is None:
        return ()
    limits: tuple[tuple[VirtueKind, int | None], ...] = (
        ("flaw", allowed.tainted_flaw_points),
        ("virtue", allowed.tainted_virtue_points),
    )
    found: list[Check] = []
    for kind, most in limits:
        if most is None:
            continue
        entries = (entry for entry, _ in _counted(context, kind) if entry.tainted)
        points = sum(SIZE_POINTS[entry.size] for entry in entries)
        if points > most:
            what = f"Tainted {kind.capitalize()}s"
            words = f"{in_points(points)} of {what}, and no more than {most} should be."
            found.append(
                Check(step=what, mark="☞", words=words, citation=_TAINTED_CITATION)
            )
    return tuple(found)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Terms:
    """The points someone may have, before what they hold is counted."""

    #: The points of Flaws they may take.
    flaws: Line
    minor_flaws: int | None
    #: The points of Virtues they have, given the Flaws they hold.
    virtues: tuple[Line, ...]
    #: The most points of Virtues any Flaws could give them.
    most_virtues: int


def _terms(context: RuleContext) -> _Terms | None:
    """What their type allows, or their kind if its own text says. None if
    nothing says anything of their type."""
    allowed = context.allowance
    if allowed is None:
        return None
    kind = kind_in_force(context)
    if kind and kind.points:
        return _kind_terms(context, allowed, kind, kind.points)
    gained = _worth(context, "flaw") * allowed.virtue_points_per_flaw_point
    return _Terms(
        flaws=_most_flaws(allowed, allowed.flaw_points),
        minor_flaws=allowed.minor_flaws,
        virtues=(_paid(allowed, min(gained, allowed.virtue_points)),),
        most_virtues=allowed.virtue_points,
    )


def _kind_terms(
    context: RuleContext,
    allowed: VirtueFlawAllowance,
    kind: MythicCompanionKind,
    points: KindPoints,
) -> _Terms:
    """What the kind's own text allows. The Flaws it requires pay for the
    Virtues it requires, whatever those come to, and for those at no cost, which
    balance them; the rest pay at its rate (DE p. 56). A kind may instead say
    how many points of any Flaws pay for what it requires (DE p. 58)."""
    rate, most = points.virtue_points_per_flaw_point, points.further_flaws
    own_flaws = required = 0
    flaws = _worth(context, "flaw")
    balanced = True
    if points.flaws_owed:
        most += points.flaws_owed
    else:
        own_flaws = sum(SIZE_POINTS[flaw.size] for flaw in kind.required.flaws)
        named = (context.catalog.get(each.id) for each in kind.required.entries)
        virtues = (entry for entry in named if isinstance(entry, VirtueOrFlaw))
        required = sum(SIZE_POINTS[e.size] for e in virtues if e.kind == "virtue")
        balanced = pays_what_is_required(context, kind)
        flaws -= _worth(context, "flaw", kind) if balanced else 0
    free = Line(
        source_id=kind.id,
        label="Points of Virtues at no cost",
        amount=points.free_virtue_points if balanced else 0,
        citation=kind.citation,
    )
    paid = _paid(kind, (required if balanced else 0) + min(flaws, most) * rate)
    return _Terms(
        flaws=_most_flaws(kind, own_flaws + most),
        minor_flaws=allowed.minor_flaws,
        virtues=(free, paid) if free.amount else (paid,),
        most_virtues=points.free_virtue_points + required + most * rate,
    )


def _most_flaws(giver: VirtueFlawAllowance | MythicCompanionKind, most: int) -> Line:
    label = f"Points of Flaws a {giver.label()} may take"
    return entry_line(giver, label, most)


def _paid(giver: VirtueFlawAllowance | MythicCompanionKind, points: int) -> Line:
    return entry_line(giver, "Points of Virtues their Flaws pay for", points)


def is_given_free(context: RuleContext, taken: TakenEntry) -> bool:
    """Whether a House, their type, a kind or another Virtue or Flaw gave it at
    no cost, so that it is outside every limit on points and on Minor Flaws (DE
    p. 63)."""
    grant = taken.grant
    if grant is None:
        return False
    given = grant.by_house or bool(grant.by_copy)
    given = given or is_from_type(context.catalog, grant, context.character.type)
    return given or is_free_from_kind(context.catalog, kind_in_force(context), taken)


def _held(
    context: RuleContext, kind: VirtueKind
) -> Iterator[tuple[VirtueOrFlaw, TakenEntry]]:
    held, _ = entries_paid_for(as_created(context))
    return ((entry, taken) for entry, taken in held if entry.kind == kind)


def _counted(
    context: RuleContext, kind: VirtueKind
) -> Iterator[tuple[VirtueOrFlaw, TakenEntry]]:
    return (
        each for each in _held(context, kind) if not is_given_free(context, each[1])
    )


def _worth(
    context: RuleContext, kind: VirtueKind, of: MythicCompanionKind | None = None
) -> int:
    """The points that those of that kind which count come to: all of them, or
    only those that `of`, a kind of Mythic Companion, requires."""
    return sum(
        SIZE_POINTS[entry.size]
        for entry, taken in _counted(context, kind)
        if of is None or is_from_kind(of, taken)
    )


def _left(context: RuleContext, kind: VirtueKind, start: tuple[Line, ...]) -> Breakdown:
    """The points `start` gives, less what each Virtue or Flaw of that kind
    takes."""
    total_kind = "virtue_points" if kind == "virtue" else "flaw_points"
    modifiers, unknown = collect_modifiers(as_created(context), total_kind)
    held = (_line(context, *each) for each in _held(context, kind))
    return Breakdown(
        total_kind=total_kind, lines=(*start, *modifiers, *held), unknown=unknown
    )


def _line(context: RuleContext, entry: VirtueOrFlaw, taken: TakenEntry) -> Line:
    label, grant = context.catalog.label(taken), taken.grant
    if grant and is_given_free(context, taken):
        # A saved citation is never taken as verified.
        page = context.catalog.grant_citation(grant.by, grant.book, grant.page)
        given = f"{label} (free, {grant.reason})"
        return Line(source_id=entry.id, label=given, amount=0, citation=page)
    points = SIZE_POINTS[entry.size]
    return entry_line(entry, label if points else f"{label} (free)", -points)


def _check(
    context: RuleContext,
    step: str,
    broken: list[str],
    room: str,
    citation: Citation,
    budget: Breakdown,
) -> Check:
    """How a step with points stands. What the catalog lacks counts for
    nothing, so without a limit broken that is only advice."""
    uncounted = any(
        taken.id in budget.unknown and not is_given_free(context, taken)
        for taken in as_created(context).character.virtues_and_flaws
    )
    mark: Mark = "✘" if broken else "☞" if uncounted else "✔"
    words = broken or ([room] if room else [])
    if uncounted:
        words = [*words, "Something the catalog doesn't have isn't counted."]
    return Check(
        step=step, mark=mark, words=" ".join(words), citation=citation, budget=budget
    )


def check_closed_abilities(context: RuleContext) -> tuple[Check, ...]:
    """What they were made with that closes Abilities they never could learn."""
    # Each is asked about with that one copy left out, by an id of its own.
    created = as_created(replace(context, character=with_copy_ids(context.character)))
    return tuple(check_closed_classes(created, creation_stages(created)))


def check_virtues_and_flaws_fit(context: RuleContext) -> tuple[Check, ...]:
    """Each held Virtue or Flaw on an In Creation character whose saved
    choices, realm, or copy count no longer fit its entry in the catalog."""
    if context.character.play_state != "In Creation":
        return ()
    created = as_created(replace(context, character=with_copy_ids(context.character)))
    seen: dict[str, list[TakenEntry]] = {}
    found: list[Check] = []
    for taken in created.character.virtues_and_flaws:
        entry = created.catalog.get(taken.id)
        if not isinstance(entry, VirtueOrFlaw):
            continue
        label = created.catalog.label(taken)
        problems: list[str] = []
        as_chosen = created.catalog.as_chosen(taken)
        filled = {choice.blank for choice in as_chosen.choices}
        defaults = tuple(
            Chosen(blank=blank.name, value=blank.starts)
            for blank in entry.asked_of(as_chosen)
            if blank.starts and blank.name not in filled
        )
        effective = (
            replace(as_chosen, choices=(*as_chosen.choices, *defaults))
            if defaults
            else as_chosen
        )
        try:
            created.catalog.check_choices(effective)
        except ValueError as error:
            problems.append(str(error))
        try:
            entry.realm_for(taken.realm, effective)
        except ValueError as error:
            problems.append(str(error))
        earlier = seen.setdefault(entry.id, [])
        if not entry.has_room(effective, earlier):
            problems.append(f"{label} is held more times than the entry allows.")
        earlier.append(effective)
        if problems:
            words = " ".join(problems)
            found.append(
                Check(
                    step=f"Choices for {label}",
                    mark="✘",
                    words=words,
                    citation=entry.citation,
                    about=(Concern(taken.copy_id, words),),
                )
            )
    return tuple(found)


#: In the order the book makes a character.
VIRTUE_AND_FLAW_CHECKS: tuple[CreationCheck, ...] = (
    check_flaws,
    check_virtues,
    check_barred,
    check_virtues_and_flaws_fit,
    check_tainted,
    check_requirements,
    check_trait_limits,
    check_raised_scores,
    check_social_statuses,
    check_good_reputations,
    check_closed_abilities,
    check_gifts,
)
