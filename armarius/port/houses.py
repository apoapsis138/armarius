"""The forms for what a character is in the Order and among the Mythic: their
House (DE pp. 45-46), their status as a Mythic Companion (DE pp. 55-58), their
Wizard's Sigil and who holds their voting sigil (DE pp. 16, 224). The first two
say what each choice would give and take back before it is made."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace

from ..catalog import (
    Catalog,
    CreatedAsAnotherHouse,
    House,
    MagicalTradition,
    MythicCompanionKind,
    VirtueOrFlaw,
)
from ..commands import ChooseHouse, ChooseMythicKind, JoinHouse, Put, RecordsRead
from ..records import Character, Chosen, Grant, TakenEntry
from ..rules import (
    Check,
    Pick,
    RuleContext,
    belongs_to_tradition,
    check_house,
    choose_house_with_tradition,
    choose_kind,
    given_by_house,
    given_by_kind,
    is_free_from_kind,
    is_of_the_order,
    open_houses,
    open_kinds,
    other_house,
    remove_grants,
    with_copy_ids,
)
from ..seats import SeenCharacter, Viewer, as_seen, readable, seen
from ..store import SagaReads
from .biography import may_write
from .creation import Subject, called, character_read, how_they_stand, subject
from .description import ORIGIN, house_marked, house_summary
from .entry_choices import Asking, GivenFor, joined, listed_entry, tick_from
from .forms import Act, Answer, Asked, Choice, FormRequest, Question
from .sheet import Entry, Fact, SectionView, Summary
from .tradition_choices import (
    TraditionAnswers,
    ask_of_a_house,
    listed_tradition,
    without_gifts,
)
from .tradition_form import WriteTraditionForm

#: What a pick says for having none, which no catalog id or record id is.
NONE = "(none)"


@dataclass(frozen=True, slots=True, kw_only=True)
class EditHouseForm:
    """Which House they are in, and what they choose of what it gives."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog)
        if found is None or not may_choose_house(found.context):
            return None
        context = with_ids(found.context)
        character = context.character
        houses = {house.id: house for house in open_houses(context)}
        held_house = character.house
        unlisted = held_house if held_house and held_house not in houses else None
        extra: tuple[Entry, ...] = ()
        if unlisted is not None:
            known = catalog.known(unlisted)
            if isinstance(known, House):
                extra = (_listed_house(catalog, known, marked=True),)
            else:
                extra = (Entry(key=unlisted, cells=(unlisted,)),)
        listing = SectionView(
            key="Houses",
            title="Houses",
            columns=("Name",),
            entries=(
                Entry(key=NONE, cells=("(none selected)",)),
                *extra,
                *(_listed_house(catalog, house) for house in houses.values()),
            ),
        )
        before = given_for(character, lambda grant: grant.by_house)
        other = other_house(context)

        def answered(
            given: Mapping[str, Answer],
        ) -> tuple[Asking, ChooseHouse, TraditionAnswers]:
            asking = asking_of_a_house(context, given)
            now = held_house or NONE
            question = Question(
                key="house",
                label="House",
                kind="pick",
                now=now,
                listing=listing,
            )
            picked = asking.picked(question)
            if unlisted is not None and picked == unlisted:
                asking.wrong(
                    "Choose an available House, or (none selected) to leave it."
                )
            house = houses.get(picked)
            origin = (
                _asked_origin(asking, context, other.house, other.origin)
                if other and other.house == picked
                else None
            )
            giver = origin or house
            theirs = (
                ask_of_a_house(asking, context, giver, before(giver.id))
                if giver
                else TraditionAnswers()
            )
            return (
                asking,
                ChooseHouse(
                    actor=found.actor,
                    read=found.read,
                    character_id=character.id,
                    house=house.id if house else None,
                    picks=theirs.house_picks,
                    origin=origin.id if origin else None,
                    tradition_id=theirs.tradition.id if theirs.tradition else None,
                    tradition_name=theirs.name,
                    clear_tradition=theirs.none and belongs_to_tradition(character),
                    tradition_picks=theirs.required,
                    suggested=theirs.paid,
                ),
                theirs,
            )

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, chosen, theirs = answered(given)
            house = houses.get(chosen.house or "")
            origin = houses.get(chosen.origin or "")

            def says() -> Iterator[str]:
                after = choose_house_with_tradition(
                    context,
                    house,
                    chosen.picks,
                    origin,
                    tradition=listed_tradition(catalog, chosen.tradition_id),
                    tradition_name=chosen.tradition_name,
                    clear_tradition=chosen.clear_tradition,
                    tradition_picks=chosen.tradition_picks,
                    suggested=chosen.suggested,
                )
                yield from told(context, after)
                yield from told_of_paid(context, after)
                if chosen.tradition_id or chosen.tradition_name:
                    yield how_they_stand(replace(context, character=after))
                for check in still_to_come(replace(context, character=after)):
                    page = catalog.cite(check.citation)
                    yield f"{check.mark} {check.words.rstrip('.')} ({page})."

            asked = asked_with(asking, says)
            aside = (
                Act(
                    label="Write it in full",
                    form=WriteTraditionForm(
                        character_id=character.id,
                        name=theirs.name,
                        house_picks=theirs.house_picks,
                        with_house=JoinHouse(
                            house=house.id,
                            origin=origin.id if origin else None,
                        ),
                    ),
                )
                if viewer.role == "storyguide" and theirs.own and house is not None
                else None
            )
            asked = replace(asked, aside=aside)
            later = [each.label for each in asking.unanswered if each.key != "house"]
            if later and asking.unmade:
                return replace(asked, says=f"Next, choose: {', '.join(later)}.")
            return asked

        return FormRequest(
            title="Edit House",
            asks=asks,
            build=lambda answers: answered(answers)[1],
            tick=lambda given, key, value, others: tick_from(
                answered(given)[0], key, value, others
            ),
            confirm="Save",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class StatusVirtueForm:
    """Which kind of Mythic Companion they are, by the Virtue that says so,
    and what they choose of what it gives and requires."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog)
        kinds = {kind.id: kind for kind in open_kinds(found.context)} if found else {}
        if found is None or not kinds:
            return None
        context = with_ids(found.context)
        character = context.character
        before = given_for(character, lambda grant: grant.by_kind)
        # What a kind gives needs no room beside what the last one gave.
        without = remove_grants(character, lambda grant: grant.by_kind)
        now = character.mythic_kind or ""
        listing = SectionView(
            key="Statuses",
            title="Statuses",
            columns=("Name", "Sort"),
            entries=tuple(_listed_kind(catalog, kind) for kind in kinds.values()),
        )

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, ChooseMythicKind]:
            room = replace(context, character=without)
            asking = Asking(room, given, had=character.virtues_and_flaws)
            question = Question(
                key="kind",
                label="Status Virtue",
                kind="pick",
                now=now if now in kinds else "",
                listing=listing,
            )
            kind = kinds.get(asking.picked(question))
            picks = (
                asking.all_given(given_by_kind(kind), before(kind.id), kind.id)
                if kind
                else ()
            )
            return asking, ChooseMythicKind(
                actor=found.actor,
                read=found.read,
                character_id=character.id,
                kind=kind.id if kind else None,
                picks=picks,
            )

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, chosen = answered(given)
            kind = kinds.get(chosen.kind or "")
            asked = asked_with(
                asking,
                lambda: told(context, choose_kind(context, kind, chosen.picks), kind),
            )
            # The list is on its own, so it says what its box asks next.
            later = [each.label for each in asked.questions[1:]]
            if later and asking.unmade:
                return replace(asked, says=f"Next, choose: {', '.join(later)}.")
            return asked

        return FormRequest(
            title="Choose the Mythic Companion status Virtue",
            asks=asks,
            build=lambda answers: answered(answers)[1],
            tick=lambda given, key, value, others: tick_from(
                answered(given)[0], key, value, others
            ),
            confirm="Choose",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class HermeticBackgroundForm:
    """A magus's Wizard's Sigil and who holds a member's voting sigil."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = subject(saga, viewer, self.character_id, catalog, play_state=None)
            if found is None or not may_edit_background(found):
                return None
            character = found.character
            edits_sigil = may_edit_wizard_sigil(found)
            edits_voting = may_give_sigil(found)
            held = character.sigil_holder_id
            others: dict[str, tuple[str, int]] = {}
            if edits_voting:
                for each in readable(saga, Character, viewer):
                    read = character_read(saga, viewer, each.id, catalog)
                    # One who holds it already may keep it, whatever they now are.
                    if read and (
                        each.id == held
                        or (each.id != character.id and is_of_the_order(read[0].rules))
                    ):
                        others[each.id] = (
                            holder_called(read[0].seen, catalog),
                            read[1],
                        )
        named: dict[str, str] = {}
        choices: tuple[Choice, ...] = ()
        if edits_voting:
            by_name = sorted(others, key=lambda id: others[id][0].casefold())
            named = {NONE: "Self"} | {id: others[id][0] for id in by_name}
            choices = tuple(Choice(value=id, label=name) for id, name in named.items())

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, Put]:
            asking = Asking(found.context, given)
            sigil = (
                asking.long_words(
                    "wizard_sigil", "Wizard's Sigil", character.wizard_sigil
                )
                if edits_sigil
                else character.wizard_sigil
            )
            sigil_changed = sigil != character.wizard_sigil
            new_holder = character.sigil_holder_id
            voting_changed = False
            versions: dict[str, int] = {}
            if edits_voting:
                holder = asking.picked(
                    Question(
                        key="holder",
                        label="Voting Sigil held by",
                        kind="pick",
                        now=held or NONE,
                        choices=choices,
                        note="Only a member of the Order may hold it (DE p. 224).",
                    )
                )
                casts = holder == NONE
                new_holder = None if casts else holder
                voting_changed = holder != (held or NONE)
                versions = (
                    {id: others[id][1] for id in (held, holder) if id in others}
                    if voting_changed
                    else {}
                )
            who_name = called(found.seen)
            if sigil_changed and voting_changed:
                words = f"{who_name}'s Hermetic Background changed."
            elif sigil_changed:
                words = f"{who_name}'s Wizard's Sigil changed."
            elif voting_changed:
                whose = f"{who_name}'s voting sigil"
                if new_holder is None:
                    words = f"{who_name} casts their own voting sigil."
                else:
                    words = f"{named[new_holder]} holds {whose}."
            else:
                words = f"{who_name}'s Hermetic Background stays as it was."
            return asking, Put(
                actor=found.actor,
                read=RecordsRead({**found.read.versions, **versions}),
                record=replace(
                    character,
                    wizard_sigil=sigil,
                    sigil_holder_id=new_holder,
                ),
                words=words,
            )

        return FormRequest(
            title="Edit Hermetic Background",
            asks=lambda given: Asked(questions=tuple(answered(given)[0].questions)),
            build=lambda answers: answered(answers)[1],
            confirm="Save",
        )


def may_choose_house(context: RuleContext) -> bool:
    """Whether a House is theirs to choose, or they are in one to leave."""
    return context.character.house is not None or bool(open_houses(context))


def may_give_sigil(found: Subject) -> bool:
    return found.standing == "storyguide" and is_of_the_order(found.context)


def may_edit_wizard_sigil(found: Subject) -> bool:
    return found.character.type == "magus" and may_write(found, "wizard_sigil")


def may_edit_background(found: Subject) -> bool:
    return may_edit_wizard_sigil(found) or may_give_sigil(found)


def concept_acts(found: Subject) -> Iterator[Act]:
    """What the Concept step chooses for them."""
    if may_choose_house(found.context):
        yield Act(
            label="Edit House", form=EditHouseForm(character_id=found.character.id)
        )
    if open_kinds(found.context):
        form = StatusVirtueForm(character_id=found.character.id)
        yield Act(label="Choose status Virtue", form=form)


def holder_called(seen_character: SeenCharacter, catalog: Catalog) -> str:
    """How a voting sigil's holder is named: with their House when known."""
    name = called(seen_character)
    house = catalog.known(seen_character.character.house or "")
    if isinstance(house, House):
        return f"{name} ex {house.label()}"
    return name


def sigil_holder(
    saga: SagaReads, viewer: Viewer, seen_character: SeenCharacter, catalog: Catalog
) -> str:
    """How who holds their voting sigil is named; empty for none `viewer` may
    know of."""
    stored = seen(viewer, saga, seen_character.character.sigil_holder_id or "")
    holder = stored.record if stored else None
    if not isinstance(holder, Character):
        return ""
    projected = as_seen(holder, viewer.standing(holder), lambda _: False)
    return holder_called(projected, catalog)


def with_sigil(found: Subject, listed: SectionView, holder: str) -> SectionView:
    """The Hermetic Background `listed`, with who holds their voting sigil and
    whoever may change the section. Before one who doesn't run them, a sigil
    they can't name the holder of is left out: it may be held by someone they
    don't know of, and saying which would tell them so."""
    if not is_of_the_order(found.context):
        return listed
    runs = may_give_sigil(found)
    entries = listed.entries
    if holder or runs:
        entry = Entry(
            key="Voting Sigil held by",
            cells=("Voting Sigil held by", holder or "Self"),
        )
        facts = tuple(e for e in entries if not e.group)
        grouped = tuple(e for e in entries if e.group)
        entries = (*facts, entry, *grouped)
    form = HermeticBackgroundForm(character_id=found.character.id)
    edit = Act(label="Edit", form=form, in_full="Edit Hermetic Background")
    acts = (edit,) if may_edit_background(found) else ()
    return replace(listed, entries=entries, acts=acts)


def still_to_come(context: RuleContext) -> Iterator[Check]:
    """What their House gives them that isn't on their sheet yet, as Merinita's
    Warping Point (DE p. 46)."""
    check = check_house(context)
    for line in check.pending if check else ():
        house = context.catalog.get(line.source_id)
        if isinstance(house, House) and (warping := house.warping):
            one = warping.points == 1
            what = (
                "A Warping Point is" if one else f"{warping.points} Warping Points are"
            )
            words = f"{what} still to come, {warping.condition}."
            yield Check(step="House", mark="☞", words=words, citation=line.citation)


def origin_asked(
    context: RuleContext,
    fact: CreatedAsAnotherHouse,
    given: Mapping[str, Answer],
    under: str,
) -> tuple[Asking, Chosen | None, tuple[Pick, ...]]:
    """What taking the Virtue with `fact` asks: which House they were created
    in, and what that one has them choose. Nothing of someone in another House,
    who was created in that, of someone who may join none, or once they are In
    Play. Every question's key starts with `under`."""
    asking = asking_of_a_house(context, given)
    joins = any(house.id == fact.house for house in open_houses(context))
    making = context.character.play_state == "In Creation"
    if not (joins and making) or context.character.house not in (None, fact.house):
        return asking, None, ()
    origin = _asked_origin(asking, context, fact.house, under=under)
    if origin is None:
        return asking, None, ()
    before = given_for(context.character, lambda grant: grant.by_house)
    gifts = given_by_house(context, origin)
    picks = asking.all_given(gifts, before(origin.id), f"{under}{origin.id}")
    return asking, Chosen(blank=fact.chosen, value=origin.id), picks


def _asked_origin(
    asking: Asking, context: RuleContext, house: str, now: str = "", under: str = ""
) -> House | None:
    """Ask in which House one of `house` was created; None while in no other."""
    others = {each.id: each for each in open_houses(context) if each.id != house}
    names = {NONE: "(none selected)"} | {id: h.label() for id, h in others.items()}
    return others.get(asking.pick(f"{under}origin", ORIGIN, names, now or NONE))


def asking_of_a_house(context: RuleContext, given: Mapping[str, Answer]) -> Asking:
    """What asks for a House's gifts and what a tradition requires, which need
    no room beside what the last ones brought, or beside a copy they paid for,
    which becomes the House's."""
    character = context.character
    without = without_gifts(character)
    rest = tuple(held for held in without.virtues_and_flaws if held.grant)
    room = replace(context, character=replace(without, virtues_and_flaws=rest))
    return Asking(room, given, had=character.virtues_and_flaws)


def with_ids(context: RuleContext) -> RuleContext:
    """`context` with each copy they hold known by an id, to be told from what
    a choice would bring."""
    return replace(context, character=with_copy_ids(context.character))


def given_for(
    character: Character, among: Callable[[Grant], bool]
) -> Callable[[str], GivenFor]:
    """What the giver with an id gave them already in answer to a choice."""

    def given_by(giver: str) -> GivenFor:
        def answer(choice: str) -> tuple[TakenEntry, ...]:
            return tuple(
                held
                for held in character.virtues_and_flaws
                if (grant := held.grant)
                and among(grant)
                and (grant.by, grant.choice) == (giver, choice)
            )

        return answer

    return given_by


def asked_with(asking: Asking, says: Callable[[], Iterable[str]]) -> Asked:
    """The questions, with what the answers would do once each has one."""
    lines: tuple[str, ...] = ()
    problem = asking.problem
    if not problem and not asking.unmade:
        try:
            lines = tuple(says())
        except ValueError as error:
            problem = str(error)
    return Asked(
        questions=tuple(asking.questions),
        says="\n".join((*asking.says, *lines)),
        problem=problem,
        advice="\n".join(asking.advice),
    )


def told(
    context: RuleContext, after: Character, kind: MythicCompanionKind | None = None
) -> Iterator[str]:
    """What becoming `after` gives them and takes back. What `kind` or a
    tradition requires of them isn't free."""
    catalog = context.catalog
    had = {held.copy_id: held for held in context.character.virtues_and_flaws}
    has = {held.copy_id: held for held in after.virtues_and_flaws}
    new = [held for id, held in has.items() if id not in had and held.grant]
    by_tradition = [held for held in new if _is_by_tradition(held)]
    asked = [
        held
        for held in new
        if kind
        and held.grant
        and held.grant.by_kind
        and not is_free_from_kind(catalog, kind, held)
    ]
    free = [held for held in new if held not in (*by_tradition, *asked)]
    giver = "their status" if kind else "the House"
    before, now = _abilities(context, context.character), _abilities(context, after)
    abilities = [name for key, name in now.items() if key not in before]
    if free:
        also = f", and {_the_abilities(abilities)}" if abilities else ""
        yield f"They gain {_named(catalog, free)}, free from {giver}{also}."
    elif abilities:
        yield f"They gain {_the_abilities(abilities)}."
    if asked and kind:
        names = _named(catalog, asked)
        yield f"They gain {names}, which every {kind.label()} must have."
    if by_tradition:
        names, whose = _named(catalog, by_tradition), _tradition(catalog, by_tradition)
        yield f"They gain {names}, which {whose} must have, at the normal cost."
    paid = [
        catalog.label(held)
        for id, held in had.items()
        if not held.grant and (id not in has or has[id].grant)
    ]
    if paid:
        are, its = ("is", "its") if len(paid) == 1 else ("are", "their")
        yield f"{joined(paid)} {are} given by {giver} now, so {its} points come back."
    yield from _taken_back(context, had, after, before)


def told_of_paid(context: RuleContext, after: Character) -> Iterator[str]:
    """What they take beside what they are given, in becoming `after`."""
    had = {held.copy_id for held in context.character.virtues_and_flaws}
    paid = [
        held
        for held in after.virtues_and_flaws
        if held.copy_id not in had and not held.grant
    ]
    if paid:
        yield f"They gain {_named(context.catalog, paid)}, at the normal cost."


def _taken_back(
    context: RuleContext,
    had: Mapping[str, TakenEntry],
    after: Character,
    before: Mapping[tuple[str, str], str],
) -> Iterator[str]:
    """What goes of what was given or required, by whom, then the Abilities of
    those they had `before` that go with it."""
    catalog = context.catalog
    has = {held.copy_id for held in after.virtues_and_flaws}
    gone = [held for id, held in had.items() if held.grant and id not in has]
    kept = {(held.id, held.detail) for held in after.abilities}
    lost = [name for key, name in before.items() if key not in kept]
    required = [held for held in gone if _is_by_tradition(held)]
    given = [held for held in gone if held not in required]
    lines: list[str] = []
    if given:
        gave = next((_giver(catalog, held) for held in given), "")
        lines.append(f"{_goes(catalog, given)}{gave}")
    if required:
        them = "it" if len(required) == 1 else "them"
        whose = _tradition(catalog, required)
        lines.append(f"{_goes(catalog, required)}, as {whose} required {them}")
    if lines and lost:
        do = "does" if len(lost) == 1 else "do"
        lines[-1] += f", and so {do} {_the_abilities(lost)}"
    elif lost:
        lines.append(f"They lose {_the_abilities(lost)}")
    yield from (f"{line}." for line in lines)


def _is_by_tradition(held: TakenEntry) -> bool:
    return bool(held.grant and held.grant.by_tradition)


def _tradition(catalog: Catalog, required: Iterable[TakenEntry]) -> str:
    """The name of the tradition that `required` them."""
    by = next((held.grant.by for held in required if held.grant), "")
    known = catalog.known(by)
    return known.label() if isinstance(known, MagicalTradition) else "their tradition"


def _named(catalog: Catalog, held: Iterable[TakenEntry]) -> str:
    return joined([catalog.label(each) for each in held])


def _goes(catalog: Catalog, held: Sequence[TakenEntry]) -> str:
    return f"{_named(catalog, held)} {'goes' if len(held) == 1 else 'go'}"


def _the_abilities(names: Sequence[str]) -> str:
    """As "the Ability Swim" or "the Abilities Bows and Swim"."""
    return f"the {'Ability' if len(names) == 1 else 'Abilities'} {joined(names)}"


def _giver(catalog: Catalog, held: TakenEntry) -> str:
    giver = catalog.known(held.grant.by) if held.grant else None
    if isinstance(giver, House):
        return f", as House {giver.label()} gave it"
    return f", as {giver.label()} gave it" if giver else ""


def _abilities(
    context: RuleContext, character: Character
) -> dict[tuple[str, str], str]:
    """The Abilities given to them that the catalog has, by id and detail."""
    return {
        (held.id, held.detail): context.catalog.label(held)
        for held in character.abilities
        if held.grants and held.id in context.catalog
    }


def _listed_house(catalog: Catalog, house: House, *, marked: bool = False) -> Entry:
    label = house_marked(house, catalog) if marked else house.label()
    details = house_summary(house, catalog)
    source = Fact(label="Source", value=catalog.cite(house.text_citation))
    return Entry(
        key=house.id,
        cells=(label,),
        citation=house.text_citation,
        details=replace(details, facts=(*details.facts, source)),
    )


def _listed_kind(catalog: Catalog, kind: MythicCompanionKind) -> Entry:
    """The kind by the Virtue that says they are of it."""
    virtue = catalog.get(kind.type_virtue)
    if isinstance(virtue, VirtueOrFlaw):
        return replace(listed_entry(virtue, catalog), key=kind.id)
    name = kind.label()
    facts = (Fact(label="Name", value=name),)
    return Entry(key=kind.id, cells=(name,), details=Summary(title=name, facts=facts))
