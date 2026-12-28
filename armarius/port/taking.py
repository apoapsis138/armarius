"""The forms that change which Virtues and Flaws a character holds (DE pp.
61-63): several added at once, one chosen differently, and one taken off."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import (
    Catalog,
    CreatedAsAnotherHouse,
    EntryRef,
    Held,
    VirtueKind,
    VirtueOrFlaw,
)
from ..commands import ChangeVirtuesAndFlaws, DropVirtueOrFlaw, Take
from ..records import PlayState, TakenEntry
from ..rules import (
    RuleContext,
    as_created,
    drop_entry,
    held_copy,
    limit_reached,
    other_house,
    points_held,
)
from ..seats import SeenCharacter, Viewer
from ..store import SagaReads
from .creation import Subject, checks_of, subject
from .description import house_fact
from .entry_choices import Asking, given_by_copy, listing, tick_from, unfilled
from .forms import Act, Answer, Asked, FormRequest, Question, Ticked
from .houses import ORIGIN, origin_asked, told

SIDES: Final[Mapping[VirtueKind, str]] = {"virtue": "Virtues", "flaw": "Flaws"}


def may_take(seen_character: SeenCharacter) -> bool:
    """Whoever runs or plays a character In Creation, and only their
    storyguide once they are In Play."""
    return seen_character.standing == "storyguide" or (
        seen_character.standing != "anyone"
        and seen_character.character.play_state == "In Creation"
    )


def taker(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> Subject | None:
    found = subject(saga, viewer, character_id, catalog, play_state=None)
    if found is None or not may_take(found.seen):
        return None
    return found


def changing(
    found: Subject, *takes: Take, drops: tuple[str, ...] = ()
) -> ChangeVirtuesAndFlaws:
    return ChangeVirtuesAndFlaws(
        actor=found.actor,
        read=found.read,
        character_id=found.character.id,
        drops=drops,
        takes=takes,
    )


def asked_of(
    context: RuleContext,
    entry: VirtueOrFlaw,
    given: Mapping[str, Answer],
    held: TakenEntry | None = None,
    had: tuple[TakenEntry, ...] = (),
    under: str = "",
) -> tuple[Asking, Take | None]:
    """What taking `entry` asks, starting from how it is `held` and what that
    copy gave of all they `had`, and what the answers take; None until every
    question has one. Every question's key starts with `under`."""
    asking = Asking(context, given, had=had)
    ref, whole = asking.filled(entry, held, under)
    gave = given_by_copy(had, held)
    picks = asking.gifts(
        entry.grants.choices,
        lambda key: tuple(t for t in gave if t.grant and t.grant.choice == key),
        under,
    )
    realm = asking.realm(entry, ref, held, under)
    outright = asking.outright(entry, ref, realm, held, under)
    for fact in entry.facts_of(CreatedAsAnotherHouse):
        if held:
            # Edit House changes it, with what that House gives.
            kept = entry.answer(context.catalog.as_chosen(held), fact.chosen)
            ref = replace(ref, choices=(*ref.choices, *([kept] if kept else ())))
            continue
        of_house, origin, chosen = origin_asked(context, fact, given, under)
        asking.take_in(of_house)
        asking.wrong(of_house.problem)
        ref = replace(ref, choices=(*ref.choices, *([origin] if origin else ())))
        picks = (*picks, *chosen)
    if not whole or asking.problem or asking.unmade:
        return asking, None
    return asking, Take(
        entry=ref,
        picks=(*outright, *picks),
        realm=realm,
        instead_of=held.copy_id if held else "",
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AddVirtuesForm:
    """Which Virtues, or which Flaws, to take, several at once."""

    character_id: str
    kind: VirtueKind
    #: The state they are in as it is asked, which says how what they take
    #: counts. Once they are in the other, it asks nothing.
    play_state: PlayState

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = taker(saga, viewer, self.character_id, catalog)
        if found is None or found.character.play_state != self.play_state:
            return None
        side = SIDES[self.kind]
        offered = {
            entry.id: entry
            for entry in with_room(found.context)
            if entry.kind == self.kind
        }
        listed = listing(offered.values(), side)

        def taken(given: Mapping[str, Answer]) -> _Taken:
            answer = given.get("entries", ())
            ticked = answer if isinstance(answer, tuple) else ()
            return _taken(found, offered, ticked)

        def asks(given: Mapping[str, Answer]) -> Asked:
            now = taken(given)
            names = ", ".join(catalog.label(take.entry) for take in now.takes)
            question = Question(
                key="entries",
                label=side,
                kind="several",
                now=now.ticks,
                listing=listed,
                again=frozenset(
                    each.value
                    for each in now.ticks
                    if _has_room(now.then, offered[each.value])
                ),
            )
            return Asked(
                questions=(question,),
                says=_standing(
                    now.then,
                    names or "Tick the entries to add.",
                    *_moved(found.context, now.then),
                ),
                confirm=f"Add {len(now.takes)}",
            )

        return FormRequest(
            title=f"Add {side}",
            asks=asks,
            build=lambda answers: changing(found, *taken(answers).takes),
            tick=lambda _given, _key, value, others: _ticking(
                found, offered[value], _taken(found, offered, others).then
            ),
        )


def with_room(context: RuleContext) -> Iterator[VirtueOrFlaw]:
    """Each Virtue and Flaw they may take one more of."""
    for entry in context.catalog.entries.values():
        if isinstance(entry, VirtueOrFlaw) and _has_room(context, entry):
            yield entry


def _has_room(context: RuleContext, entry: VirtueOrFlaw) -> bool:
    return not limit_reached(context, EntryRef(id=entry.id))


@dataclass(frozen=True, slots=True, kw_only=True)
class _Taken:
    """What may be taken together of what was ticked."""

    ticks: tuple[Ticked, ...]
    takes: tuple[Take, ...]
    #: The character with all of it.
    then: RuleContext


def _taken(
    found: Subject, offered: Mapping[str, VirtueOrFlaw], ticked: tuple[Ticked, ...]
) -> _Taken:
    """What may be taken of what is `ticked`, each beside those before it. One
    no longer among those `offered`, or that can't be taken as it was
    answered, is let go of."""
    ticks: list[Ticked] = []
    takes: list[Take] = []
    then = found.context
    for each in ticked:
        if (entry := offered.get(each.value)) is None:
            continue
        take = asked_of(then, entry, dict(each.answers))[1]
        if take is None:
            continue
        try:
            character = changing(found, take).changed(then)
        except ValueError:
            continue
        then = replace(then, character=character)
        ticks.append(each)
        takes.append(take)
    return _Taken(ticks=tuple(ticks), takes=tuple(takes), then=then)


def _moved(context: RuleContext, then: RuleContext) -> Iterator[str]:
    """Which House what they take makes them of, if it does."""
    house, origin = then.character.house, _origin(then)
    if (house, origin) == (context.character.house, _origin(context)):
        return
    facts = {"House": house} | ({ORIGIN: origin} if origin else {})
    yield " ".join(
        f"{label}: {house_fact(then.catalog, id, empty='(none)').value}."
        for label, id in facts.items()
    )


def _origin(context: RuleContext) -> str:
    other = other_house(context)
    return other.origin if other else ""


def _standing(context: RuleContext, *first: str) -> str:
    """How their Virtues and Flaws stand, under the `first` lines: their points,
    and what the creation rules say while those apply. Once they are In Play,
    what was gained since counts here as it does on the sheet."""
    making = context.character.play_state == "In Creation"
    counted = as_created(context) if making else context
    points = ", ".join(
        f"{points_held(counted, kind)} in {side}" for kind, side in SIDES.items()
    )
    checks = (
        f"{check.mark} {check.step}: {check.words}"
        for check in (checks_of(context, "virtues") if making else ())
        if check.mark in ("✘", "☞")
    )
    return "\n".join((*first, points, *checks))


def _ticking(
    found: Subject, entry: VirtueOrFlaw, context: RuleContext
) -> FormRequest[Ticked]:
    """What taking `entry` asks, beside what is about to be taken in
    `context`."""

    def asks(given: Mapping[str, Answer]) -> Asked:
        asking, take = asked_of(context, entry, given)
        if take is None:
            return asking.asked()
        try:
            after = changing(found, take).changed(context)
        except ValueError as error:
            return asking.asked(str(error))
        if entry.facts_of(CreatedAsAnotherHouse):
            asking.says += told(context, after)
        return asking.asked()

    return FormRequest(
        title=unfilled(entry),
        asks=asks,
        build=lambda answers: Ticked(value=entry.id, answers=tuple(answers.items())),
        tick=lambda given, key, value, others: tick_from(
            asked_of(context, entry, given)[0], key, value, others
        ),
        confirm="Tick it",
    )


def refusal(context: RuleContext, change: ChangeVirtuesAndFlaws) -> str:
    """Why `change` can't be made; empty if it can."""
    try:
        change.changed(context)
    except ValueError as error:
        return str(error)
    return ""


def own_entry(found: Subject, copy_id: str) -> tuple[VirtueOrFlaw, TakenEntry] | None:
    """The copy with that id and what it is, if they took it themselves: only
    the giver changes what it gave."""
    held = held_copy(found.character, copy_id)
    entry = found.context.catalog.get(held.id) if held else None
    if held is None or not isinstance(entry, VirtueOrFlaw) or _is_given(held):
        return None
    return entry, held


def _may_drop(found: Subject, copy_id: str) -> TakenEntry | None:
    """The copy with that id, if they may take it off: their own, whether or not
    its source is in play."""
    held = held_copy(found.character, copy_id)
    if held is None or _is_given(held):
        return None
    out = found.context.catalog.set_aside(held.id)
    return held if out or own_entry(found, copy_id) else None


def _is_given(held: TakenEntry) -> bool:
    return bool(held.grant and held.grant.by)


@dataclass(frozen=True, slots=True, kw_only=True)
class EditVirtueForm:
    """What a Virtue or Flaw they hold asked as it was taken, asked again."""

    character_id: str
    copy_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = taker(saga, viewer, self.character_id, catalog)
        own = own_entry(found, self.copy_id) if found else None
        if found is None or own is None or not _asks(catalog, own[0]):
            return None
        entry, held = own[0], catalog.as_chosen(own[1])
        character = found.character
        had = character.virtues_and_flaws
        # Its answers are picked from what there is room for without it.
        without = replace(found.context, character=drop_entry(character, self.copy_id))

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, take = asked_of(without, entry, given, held, had)
            return asking.asked(
                refusal(found.context, changing(found, take)) if take else ""
            )

        def build(answers: Mapping[str, Answer]) -> ChangeVirtuesAndFlaws:
            _, take = asked_of(without, entry, answers, held, had)
            assert take is not None  # `asks` found nothing wrong with them
            return changing(found, take)

        return FormRequest(
            title=f"Change {catalog.label(held)}",
            asks=asks,
            build=build,
            tick=lambda given, key, value, others: tick_from(
                asked_of(without, entry, given, held, had)[0], key, value, others
            ),
        )


def _asks(catalog: Catalog, entry: VirtueOrFlaw) -> bool:
    """Whether it asks anything to be changed on its own. Which House they were
    created in is changed with their House."""
    asks = any(blank.kind != "house" for blank in entry.asks)
    if asks or entry.grants.choices:
        return True
    refs = (EntryRef(id=entry.id), *entry.grants.entries)
    return any(
        isinstance(each := catalog.get(ref.id), VirtueOrFlaw)
        and each.asks_its_realm(ref)
        for ref in refs
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteVirtueForm:
    """Whether to take a Virtue or Flaw off, with all it gave them."""

    character_id: str
    copy_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = taker(saga, viewer, self.character_id, catalog)
        own = _may_drop(found, self.copy_id) if found else None
        if found is None or own is None:
            return None
        character = found.character
        command = DropVirtueOrFlaw(
            actor=found.actor,
            read=found.read,
            character_id=character.id,
            copy_id=self.copy_id,
        )
        after = command.changed(found.context)
        left = {each.copy_id for each in after.virtues_and_flaws}
        lost = " and ".join(
            sized(catalog, each)
            for each in character.virtues_and_flaws
            if each.copy_id not in left
        )
        says = f"{character.name} loses {lost}."
        if after.house != character.house:
            back = house_fact(catalog, after.house).value
            says += f"\nTheir House goes back to {back}."
        return FormRequest(
            title=f"Delete {catalog.label(own)}?",
            asks=lambda _: Asked(questions=(), says=says),
            build=lambda _: command,
            confirm="Delete",
        )


def sized(catalog: Catalog, held: Held) -> str:
    """As "Tough (Minor Virtue)"."""
    entry, label = catalog.known(held.id), catalog.label(held)
    if not isinstance(entry, VirtueOrFlaw):
        return label
    return f"{label} ({entry.size.capitalize()} {entry.kind.capitalize()})"


def entry_acts(found: Subject, held: TakenEntry, edit: str = "Edit") -> tuple[Act, ...]:
    """What may be done with a copy they hold, by one who may take, `edit`
    being what choosing it differently is called."""
    if not (_may_drop(found, held.copy_id) and may_take(found.seen)):
        return ()
    own = own_entry(found, held.copy_id)
    ids = {"character_id": found.character.id, "copy_id": held.copy_id}
    name = found.context.catalog.label(held)
    delete = Act(
        label="Delete",
        form=DeleteVirtueForm(**ids),
        in_full=f"Delete {name}",
        intent="take_off",
    )
    if own is None or not _asks(found.context.catalog, own[0]):
        return (delete,)
    change = Act(label=edit, form=EditVirtueForm(**ids), in_full=f"Edit {name}")
    return change, delete
