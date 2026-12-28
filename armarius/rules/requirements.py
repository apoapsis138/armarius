"""Whether a character holds what their type, and what they hold, says they
must and should, and only what may be held together (DE pp. 62-64).

Pattern: Interpreter over the conditions an entry of the catalog is written
with. No type, Virtue or Flaw is named here.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import replace
from itertools import combinations
from typing import Final

from ..catalog import (
    DE_BOOK,
    REALM_BLANK,
    Answer,
    AnyOf,
    Asked,
    BarsPositiveReputation,
    Citation,
    HasCharacteristic,
    HasScore,
    Holds,
    IsAged,
    IsOfHouse,
    JudgedAtTable,
    Modifier,
    Not,
    Part,
    Requirement,
    VirtueOrFlaw,
    WasAnswered,
)
from ..records import SupernaturalRealm, TakenEntry
from .characteristics import age, characteristic_total
from .context import RuleContext
from .creation import Check, Concern, Mark, left_empty
from .modifiers import (
    Standing,
    amounts_added,
    created_house,
    facts_in_force,
    given_reputations,
    held_entries,
    made_of,
    matches,
    saved_score,
    social_statuses,
    standing,
)
from .reputations import held_reputations
from .stage_abilities import meets
from .taking import as_created

#: A Virtue or Flaw, and what the character keeps of it.
type _Held = tuple[VirtueOrFlaw, TakenEntry]
type _Status = _Held

STATUS_CITATION = Citation(book=DE_BOOK, page=63, verified=True)

_MUST: Final[dict[Standing, Mark]] = {
    "met": "✔",
    "lacking": "○",
    "unknown": "☞",
    "broken": "✘",
}


#: What the realm of a Supernatural entry needs (DE p. 64), where the entry says
#: nothing of its own about realms and that isn't its usual one.
_REALM_NEEDS: Final[tuple[tuple[SupernaturalRealm, Requirement], ...]] = tuple(
    (
        realm,
        Requirement(
            condition=JudgedAtTable(),
            strength="should",
            if_chosen=Answer(blank=REALM_BLANK, value=realm),
            words=f"The {realm.capitalize()} realm needs the troupe's approval.",
            citation=Citation(book=DE_BOOK, page=64, verified=True),
        ),
    )
    for realm in ("divine", "infernal")
)


def _needs_of(entry: VirtueOrFlaw) -> tuple[Requirement, ...]:
    """All that `entry` asks, what its realm needs included."""
    if entry.own_realm or any(
        need.if_chosen and need.if_chosen.blank == REALM_BLANK
        for need in entry.requires
    ):
        return entry.requires
    theirs = (need for realm, need in _REALM_NEEDS if realm != entry.usual_realm)
    return (*entry.requires, *theirs)


def advice_on(
    context: RuleContext, entry: VirtueOrFlaw, held: TakenEntry, blank: str
) -> tuple[str, ...]:
    """What `entry` advises of the answer `held` has to that blank, while it
    isn't followed."""
    return tuple(
        need.words
        for need in _needs_of(entry)
        if need.strength == "should"
        and blank in (need.if_answered, need.if_chosen and need.if_chosen.blank)
        and entry.asks_of(need, held)
        and _stands(context, need, (entry, held))[0] != "met"
    )


def bars(context: RuleContext, need: Requirement) -> bool:
    """Whether `need` says an entry isn't for their type."""
    return need.bars_a_type and _stands(context, need)[0] != "met"


def check_requirements(context: RuleContext) -> tuple[Check, ...]:
    """How each thing their type asks of them stands, and then all that each
    Virtue and Flaw they hold asks. A "must" of their type is said met, and
    nothing an entry asks is. One they hold may not be held without what it
    needs, so that is marked as what it can't be held with is. What several
    come to alike is said once, about each of them."""
    created = as_created(context)
    found: dict[Check, dict[Concern, None]] = {}
    if allowed := context.allowance:
        found = {check: {} for check in _asked(created, allowed.requires)}
    for entry, taken in held_entries(created)[0]:
        needs = tuple(
            need
            for need in _needs_of(entry)
            if not (need.bars_a_type or need.allows_beside)
            and entry.asks_of(need, taken)
        )
        label = context.catalog.label(taken)
        step = f"What {label} requires"
        asked = _asked(created, needs, step, asking=(entry, taken))
        for check in (*asked, *_too_few(entry, taken, step)):
            found.setdefault(check, {})[Concern(taken.copy_id, check.words)] = None
    return tuple(replace(check, about=tuple(about)) for check, about in found.items())


def _too_few(entry: VirtueOrFlaw, taken: TakenEntry, step: str) -> Iterator[Check]:
    """A broken limit for each blank left short of its count, which no edit is
    refused for."""
    for blank in entry.asked_of(taken):
        given = sum(chosen.blank == blank.name for chosen in taken.choices)
        if blank.count and given < blank.count:
            words = f"They must choose {blank.how_many}."
            yield Check(step=step, mark="✘", words=words, citation=entry.citation)


def check_raised_scores(context: RuleContext) -> tuple[Check, ...]:
    """Each Virtue or Flaw that raises a Characteristic their score in it is too
    low for, or already as high as it may raise it, as Great Characteristic is
    for +3 and stops at +5 (DE p. 83); each that lowers one, the other way about
    (DE p. 141); and each that lets it be no higher than it is (DE p. 148). A
    bonus that comes with one of its choices may add nothing, as Sidhe Blood's
    does to a Presence of +3 (DE p. 79), unless they chose the Characteristic,
    as for Magical Blood (DE p. 93)."""
    created = as_created(context)
    found: list[Check] = []
    capped: dict[str, list[tuple[VirtueOrFlaw, TakenEntry, Modifier]]] = {}

    def mark(entry: VirtueOrFlaw, taken: TakenEntry, words: str) -> None:
        label = context.catalog.label(taken)
        words = f"{label} {words}"
        found.append(
            Check(
                step=f"What {label} requires",
                mark="✘",
                words=words,
                citation=entry.citation,
                about=(Concern(taken.copy_id, words),),
            )
        )

    for entry, taken in held_entries(created)[0]:
        for modifier in entry.modifiers_of(taken, Modifier):
            aim = modifier.chosen
            chosen = context.catalog.aimed_at(entry, taken, aim) if aim else None
            name = chosen.value if chosen else modifier.target
            if modifier.total != "characteristic" or name is None:
                continue
            score = saved_score(created, name)
            least, most = modifier.least_score, modifier.most_score
            theirs = f"and their {name.capitalize()} is {_signed(score)}."
            if modifier.amount >= 0 and least is not None and score < least:
                words = f"is for a score of at least {_signed(least)}, {theirs}"
                mark(entry, taken, words)
            if modifier.amount <= 0 and most is not None and score > most:
                words = f"is for a score of at most {_signed(most)}, {theirs}"
                mark(entry, taken, words)
            if (
                modifier.amount
                and modifier.limit is not None
                and matches(modifier.when, created)
            ):
                capped.setdefault(name, []).append((entry, taken, modifier))
    for name, moving in capped.items():
        added = amounts_added([each[2] for each in moving], saved_score(created, name))
        for (entry, taken, modifier), amount in zip(moving, added, strict=True):
            comes_along = modifier.if_chosen is not None and not modifier.chosen
            if not amount and modifier.limit is not None and not comes_along:
                raises = modifier.amount > 0
                does, bound = ("raises", "more") if raises else ("lowers", "less")
                mark(
                    entry,
                    taken,
                    f"{does} a score to no {bound} than {_signed(modifier.limit)}, "
                    f"and their {name.capitalize()} is there without it.",
                )
    return tuple(found)


def _signed(score: int) -> str:
    return f"{score:+d}" if score else "0"


def check_social_statuses(context: RuleContext) -> Check | None:
    """Whether each two Social Statuses they hold may be held together, which
    the book lets no one do unless either says so (DE p. 63). None if they hold
    fewer. One the catalog lacks counts for nothing, and an entry that may be
    taken more than once may be held with itself."""
    held, _ = social_statuses(as_created(context))
    if len(held) < 2:
        return None
    pairs = [
        (one[1], other[1])
        for one, other in combinations(held, 2)
        if one[0].id != other[0].id and not _go_together(one, other, held)
    ]

    def apart(among: Iterable[tuple[TakenEntry, TakenEntry]]) -> str:
        named = [" and ".join(map(context.catalog.label, pair)) for pair in among]
        return f"Neither says it may be held with the other: {', '.join(named)}."

    return Check(
        step="Social Statuses together",
        mark="✘" if pairs else "✔",
        words=apart(pairs) if pairs else "",
        citation=STATUS_CITATION,
        about=tuple(
            Concern(taken.copy_id, apart(pair for pair in pairs if taken in pair))
            for taken in dict.fromkeys(taken for pair in pairs for taken in pair)
        ),
    )


def check_good_reputations(context: RuleContext) -> tuple[Check, ...]:
    """Each Virtue or Flaw that lets them have no good Reputation while another
    gives them one (DE pp. 134-135, 146). A Reputation the storyguide added is
    the storyguide's ruling, which `check_reputations` speaks of. One barred in a
    House alone may still be had, so each such, whoever gave it and whenever, is
    only advised on."""
    created = as_created(context)
    found: list[Check] = []
    for entry, taken, fact in facts_in_force(created, BarsPositiveReputation):
        mark: Mark = "✘"
        if fact.in_house is not None:
            mark = "☞"
            said = _unknown_in_house(context, fact.of_type, fact.in_house)
        else:
            said = _given_though_barred(created, taken, fact.of_type)
        found.extend(
            Check(
                step="Good Reputations",
                mark=mark,
                words=words,
                citation=entry.citation,
                about=(Concern(taken.copy_id, words),),
            )
            for words in said
        )
    return tuple(found)


def _given_though_barred(
    context: RuleContext, bars: TakenEntry, of_type: str | None
) -> list[str]:
    """What to say of the good Reputations given them, of that type if it's said,
    that `bars` lets no one have; nothing if there are none."""
    giving = dict.fromkeys(
        context.catalog.label(taken)
        for _, taken, given in given_reputations(context)
        if not given.bad and of_type in (None, given.type)
    )
    if not giving:
        return []
    table = context.catalog.known(of_type) if of_type else None
    return [
        f"{context.catalog.label(bars)} lets no one have a good "
        f"{table.name if table else 'Reputation'}, "
        f"as they have from {', '.join(giving)}."
    ]


def _unknown_in_house(
    context: RuleContext, of_type: str | None, house_id: str
) -> list[str]:
    """What to say of each good Reputation of that type that the House can't know."""
    house = context.catalog.known(house_id)
    name = house.name if house else house_id
    return [
        f"They can't develop a good Reputation in House {name}, so "
        f"{held.content} can't be known there."
        for held in held_reputations(context)
        if held.type == of_type and not held.bad
    ]


def _go_together(one: _Status, other: _Status, held: Iterable[_Status]) -> bool:
    """Whether either may be held with the other, or lets a class of status be
    held with it and the other goes with one of that class they hold, as what
    goes with a status goes with the Paid Rights to it (DE p. 100)."""
    return any(
        _lets(first, second)
        or any(
            _lets(first, third, by_class=True)
            and (_lets(third, second) or _lets(second, third))
            for third in held
        )
        for first, second in ((one, other), (other, one))
    )


def _lets(one: _Status, other: _Status, *, by_class: bool = False) -> bool:
    """Whether `one` says the other may be held with it, for its class alone if
    `by_class`."""
    return any(
        need.allows_beside
        and other[0].is_of(need.condition, other[1])
        and (need.condition.status_class is not None or not by_class)
        for need in one[0].requires
        if isinstance(need.condition, Holds)
    )


def _asked(
    context: RuleContext,
    needs: tuple[Requirement, ...],
    entry_step: str = "",
    asking: _Held | None = None,
) -> list[Check]:
    return [
        check
        for need in needs
        if (check := _check(context, need, entry_step, asking)) is not None
    ]


def _part_stands(
    context: RuleContext, asked: Asked | Part, asking: _Held | None
) -> Standing:
    """As `standing`, of what the entry `asking` alone may ask as well: a score,
    which is what its experience comes to, and an answer of its own."""
    match asked:
        case HasScore(any_of=scores):
            return "met" if any(meets(context, need) for need in scores) else "lacking"
        case WasAnswered(answer=answer):
            given = asking is not None and asking[0].was_chosen(answer, asking[1])
            return "met" if given else "broken"
        case Not() | AnyOf():
            return made_of(
                asked, context, lambda part: _part_stands(context, part, asking)
            )
        case IsOfHouse():
            made = replace(context.character, house=created_house(context))
            return standing(asked, replace(context, character=made))
        case _:
            return standing(asked, context)


def _stands(
    context: RuleContext, need: Requirement, asking: _Held | None = None
) -> tuple[Standing, str]:
    """How what `need` asks stands, and what to say beside its own words while
    it isn't so. A Characteristic is what it counts as."""
    match need.condition:
        case IsAged(least=least, most=most, less=less):
            years = age(context)
            if years is None:
                return "unknown", " Their age isn't known."
            said = f" They are {years}."
            if least is not None and less:
                least -= characteristic_total(context, less).total
                said = f" For them that is {least}, and they are {years}."
            young = least is not None and years < least
            old = most is not None and years > most
            return "broken" if young or old else "met", said
        case HasCharacteristic(characteristic=name, least=least):
            has = characteristic_total(context, name).total
            said = f" It is {_signed(has)}."
            return "met" if has >= least else "broken", said
        case JudgedAtTable():
            # The troupe has judged it by the time they let them into play.
            over = context.character.play_state == "In Play"
            return "met" if over else "lacking", ""
        case condition:
            stands = _part_stands(context, condition, asking)
            unsaid = " Something the catalog doesn't have may be what is asked for."
            return stands, unsaid if stands == "unknown" else ""


def _check(
    context: RuleContext, need: Requirement, entry_step: str, asking: _Held | None
) -> Check | None:
    stands, beside = _stands(context, need, asking)
    if stands == "met" and (entry_step or need.strength == "should"):
        return None
    words = "" if stands == "met" else need.words + beside
    mark = _MUST[stands]
    if stands == "lacking":
        # What a giver gave them doesn't mean anyone has got to the step.
        chosen = any(t.grant is None for t in context.character.virtues_and_flaws)
        mark = left_empty(begun=bool(entry_step) or chosen)
    if need.strength == "should":
        mark = "☞"
    step = entry_step or need.name
    return Check(step=step, mark=mark, words=words, citation=need.citation)
