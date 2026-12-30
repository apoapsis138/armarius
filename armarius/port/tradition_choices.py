"""What choosing a magical tradition asks, as a form's questions: which one,
and then what theirs gives and requires, or a name of their own (DE pp. 46 and
243-246). Edit House and Choose Tradition both ask it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import (
    Catalog,
    EntryRef,
    Grants,
    House,
    MagicalTradition,
    VirtueOrFlaw,
)
from ..records import Character, TakenEntry
from ..rules import (
    Pick,
    RuleContext,
    character_tradition,
    given_by_house,
    gives_a_tradition,
    limit_reached,
    offered_traditions,
    remove_grants,
    similar_entries,
)
from .description import tradition_marked, tradition_summary
from .entry_choices import Asking, GivenFor, by_name, listed_entry, tick_from
from .forms import Answer, Asked, FormRequest, Question, Ticked
from .sheet import Entry, Fact, SectionView, Summary

#: What a question or pick says for having none, and for one of their own. No
#: catalog id or record id has brackets.
NONE, OWN = "(none)", "(own)"
_OWN_WORDS: Final = "A tradition of my own…"


@dataclass(frozen=True, slots=True, kw_only=True)
class TraditionAnswers:
    """What was answered of a tradition: one that is listed, or the name of
    one of their own, or neither for none."""

    tradition: MagicalTradition | None = None
    name: str = ""
    #: Whether they chose to have none, which one no longer available also
    #: comes to without this.
    none: bool = False
    #: Whether they chose 'A tradition of my own…'.
    own: bool = False
    house_picks: tuple[Pick, ...] = ()
    required: tuple[Pick, ...] = ()
    #: What they take of it beside that, and pay for.
    paid: tuple[Pick, ...] = ()


def ask_which(asking: Asking, context: RuleContext) -> TraditionAnswers:
    """Ask which tradition is theirs, and the name of one of their own."""
    character, catalog = context.character, context.catalog
    offered = {each.id: each for each in offered_traditions(context)}
    if (mine := character_tradition(context)) and mine.id not in offered:
        offered[mine.id] = mine
    listed = sorted(offered.values(), key=MagicalTradition.label)
    held = character.tradition_id
    unlisted = held if held and held not in offered else ""
    entries = (
        Entry(key=NONE, cells=(NONE,)),
        *((_out_of_play(catalog, unlisted),) if unlisted else ()),
        *(_listed(catalog, each) for each in listed),
        Entry(
            key=OWN,
            cells=(_OWN_WORDS,),
            details=Summary(
                title=_OWN_WORDS,
                description="Type its name. It is this character's alone.",
            ),
        ),
    )
    picked = asking.picked(
        Question(
            key="tradition",
            label="Tradition",
            kind="pick",
            now=held or (OWN if character.tradition_name else NONE),
            listing=SectionView(
                key="Traditions",
                title="Traditions",
                columns=("Name",),
                entries=entries,
            ),
            opens="Choose the tradition",
            example="(choose the tradition...)",
        )
    )
    name = ""
    if picked == OWN:
        now = character.tradition_name
        name = asking.words("tradition_name", "Name", now, "Name the tradition.")
    return TraditionAnswers(
        tradition=offered.get(picked),
        name=name,
        none=picked == NONE,
        own=picked == OWN,
    )


def without_gifts(character: Character) -> Character:
    """Them without what their House gave, or what their tradition had them
    take."""
    return remove_grants(character, lambda grant: grant.by_house or grant.by_tradition)


def listed_tradition(
    catalog: Catalog, tradition_id: str | None
) -> MagicalTradition | None:
    found = catalog.get(tradition_id or "")
    return found if isinstance(found, MagicalTradition) else None


def ask_of_a_house(
    asking: Asking, context: RuleContext, giver: House, before: GivenFor
) -> TraditionAnswers:
    """Ask what `giver` has them choose, starting from what it gave them
    `before`. A House with traditions first asks which is theirs, and then only
    what that one leaves open: the House's picks, what it requires, and what
    it suggests."""
    gifts = given_by_house(context, giver)
    which = (
        ask_which(asking, context)
        if gives_a_tradition(context, giver)
        else TraditionAnswers()
    )
    tradition = which.tradition
    if tradition is None or not tradition.house_gifts:
        picks = asking.all_given(gifts, before, giver.id)
    else:
        picks = _ask_swaps(asking, tradition, gifts, before)
    if tradition is None:
        return replace(which, house_picks=picks)
    required = _ask_required(asking, context, tradition)
    return replace(
        which,
        house_picks=picks,
        required=required,
        paid=ask_paid(
            asking,
            _once_joined(context, gifts, tradition, (*picks, *required)),
            tradition.suggested,
            label="Suggested",
            key=f"{tradition.id}+suggested",
        ),
    )


def _once_joined(
    context: RuleContext,
    gifts: Iterable[Grants],
    tradition: MagicalTradition,
    picks: Sequence[Pick],
) -> RuleContext:
    """`context` with what the House and `tradition` bring in place of what the
    last ones brought, as far as it is chosen."""
    without = without_gifts(context.character)
    held = {context.catalog.ref_of(taken) for taken in without.virtues_and_flaws}
    chosen = {pick.choice for pick in picks}
    brought = (
        *(ref for each in gifts for ref in each.entries),
        *(each.entry for each in tradition.house_gifts if each.slot not in chosen),
        *tradition.required.entries,
        *(pick.entry for pick in picks if pick.choice),
    )
    taken = tuple(
        TakenEntry(id=ref.id, choices=ref.choices)
        for ref in dict.fromkeys(brought)
        if ref not in held
    )
    now = replace(without, virtues_and_flaws=(*without.virtues_and_flaws, *taken))
    return replace(context, character=now)


def _ask_swaps(
    asking: Asking,
    tradition: MagicalTradition,
    gifts: Sequence[Grants],
    before: GivenFor,
) -> tuple[Pick, ...]:
    """Ask what takes the place of each free entry that a similar one may
    (DE p. 245). The rest come by themselves. What another tradition had there
    is no answer to what this one gives."""
    catalog = asking.context.catalog
    same = asking.context.character.tradition_id == tradition.id
    names = {choice.key: choice.name for each in gifts for choice in each.choices}
    made: list[Pick] = []
    for gift in tradition.house_gifts:
        if not gift.or_similar:
            continue
        held = next(map(catalog.as_chosen, before(gift.slot)), None) if same else None
        page = catalog.cite(tradition.citation)
        ref = asking.one_or_similar(
            f"{tradition.id}+{gift.slot}",
            names[gift.slot],
            gift.entry,
            similar_entries(catalog, gift),
            held,
            f"The book gives {catalog.label(gift.entry)} or a similar Virtue. "
            f"Change it only for {gift.or_similar} ({page}).",
        )
        if ref:
            made.append(Pick(choice=gift.slot, entry=ref))
    return tuple(made)


def _ask_required(
    asking: Asking, context: RuleContext, tradition: MagicalTradition
) -> tuple[Pick, ...]:
    """Ask what `tradition` leaves open of all it requires, starting from what
    they hold of it."""
    held = context.character.virtues_and_flaws

    def before(choice: str) -> tuple[TakenEntry, ...]:
        return tuple(
            each
            for each in held
            if each.grant
            and each.grant.by_tradition
            and (each.grant.by, each.grant.choice) == (tradition.id, choice)
        )

    made: list[Pick] = []
    rest: list[Grants] = []
    for slot in tradition.required.slots:
        entry = context.catalog.get(slot.entry or "")
        if not isinstance(entry, VirtueOrFlaw) or entry.grants.choices:
            rest.append(Grants(slots=(slot,)))
            continue
        own = (each for each in held if each.id == entry.id and not each.grant)
        had = map(context.catalog.as_chosen, (*before(slot.key), *own))
        was = next(had, None)
        ref = asking.only_entry(slot, entry, was, f"{tradition.id}+{slot.key}:")
        if ref:
            made.append(Pick(choice=slot.key, entry=ref))
    required = tradition.required
    rest.append(Grants(picks=required.picks, flaws=required.flaws))
    choices = (choice for each in rest for choice in each.choices)
    return (*made, *asking.gifts(choices, before, tradition.id))


def _tiers_together(
    entries: Mapping[str, tuple[VirtueOrFlaw, EntryRef]],
) -> list[str]:
    """The keys in the order offered, but for the tiers of one name, which sit
    together."""
    places: dict[str, int] = {}
    for entry, _ in entries.values():
        places.setdefault(by_name(entry)[0], len(places))

    def place(at: str) -> tuple[int, tuple[str, int, str]]:
        order = by_name(entries[at][0])
        return places[order[0]], order

    return sorted(entries, key=place)


def ask_paid(
    asking: Asking,
    context: RuleContext,
    offered: Iterable[EntryRef],
    *,
    label: str,
    key: str,
) -> tuple[Pick, ...]:
    """Ask which of the entries `offered` they take and pay for: any, or none.
    Nothing is asked if there is room for none of them."""
    catalog = context.catalog
    entries: dict[str, tuple[VirtueOrFlaw, EntryRef]] = {}
    for ref in offered:
        entry = catalog.get(ref.id)
        if isinstance(entry, VirtueOrFlaw) and not limit_reached(context, ref):
            entries[repr(ref) if ref.choices or ref.detail else ref.id] = entry, ref
    if not entries:
        return ()

    def listed(at: str) -> Entry:
        entry, ref = entries[at]
        shown = listed_entry(entry, catalog)
        name, alone = shown.cells[0], shown.alone
        if at != ref.id:
            name, alone = catalog.label(ref, tiered=False), catalog.label(ref)
        return replace(shown, key=at, cells=(name, *shown.cells[1:]), alone=alone)

    def taking(at: str, given: Mapping[str, Answer]) -> tuple[Asking, Pick | None]:
        entry, ref = entries[at]
        sub = Asking(context, given)
        whole = ref if _is_filled(entry, ref) else sub.entry(entry, ref)
        gives = sub.gifts(entry.grants.choices)
        if whole is None or sub.problem or sub.unmade:
            return sub, None
        return sub, Pick(choice="", entry=whole, gives=gives)

    def ticking(at: str, _others: tuple[Ticked, ...]) -> FormRequest[Ticked]:
        if at not in entries:
            raise ValueError(f"{label} has no {at}.")

        def asks(given: Mapping[str, Answer]) -> Asked:
            return taking(at, given)[0].asked()

        return FormRequest(
            title=listed(at).alone,
            asks=asks,
            build=lambda answers: Ticked(value=at, answers=tuple(answers.items())),
            tick=lambda given, key, value, others: tick_from(
                taking(at, given)[0], key, value, others
            ),
            confirm="Tick it",
        )

    answer = asking.given.get(key, ())
    ticked: dict[Ticked, Pick] = {}
    for each in answer if isinstance(answer, tuple) else ():
        if each.value in entries and (
            pick := taking(each.value, dict(each.answers))[1]
        ):
            ticked[each] = pick
    asking.ticks[key] = ticking
    asking.questions.append(
        Question(
            key=key,
            label=label,
            kind="several",
            now=tuple(ticked),
            listing=SectionView(
                key="Offered",
                title="Offered",
                columns=("Name", "Sort"),
                entries=tuple(map(listed, _tiers_together(entries))),
            ),
            opens=label,
            example="(choose any...)",
            ticked=", ".join(catalog.label(each.entry) for each in ticked.values()),
            may_be_empty=True,
        )
    )
    return tuple(ticked.values())


def _is_filled(entry: VirtueOrFlaw, ref: EntryRef) -> bool:
    """Whether `ref` answers all that `entry` asks, even what may go unanswered."""
    answered = {chosen.blank for chosen in ref.choices}
    return all(blank.name in answered for blank in entry.asked_of(ref))


def _listed(catalog: Catalog, tradition: MagicalTradition) -> Entry:
    details = tradition_summary(tradition, catalog)
    source = Fact(label="Source", value=catalog.cite(tradition.citation))
    return Entry(
        key=tradition.id,
        cells=(tradition.label(),),
        citation=tradition.citation,
        details=replace(details, facts=(*details.facts, source)),
    )


def _out_of_play(catalog: Catalog, tradition_id: str) -> Entry:
    """The tradition they have, whose source isn't in play or is gone."""
    known = catalog.known(tradition_id)
    if not isinstance(known, MagicalTradition):
        return Entry(key=tradition_id, cells=(tradition_id,))
    marked = tradition_marked(known, catalog)
    return replace(_listed(catalog, known), cells=(marked,))
