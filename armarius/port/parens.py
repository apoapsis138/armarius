"""Who trained a magus, and whom they trained in turn (DE p. 6): what the
sheet and the Worksheet say of it, and what is asked to change it.

Filii are never saved: they are the magi whose Parens is this one, read anew
each time and only as far as the viewer may know of them.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import Catalog, House
from ..commands import EditHermeticBackground, Parens, RecordsRead
from ..records import MAX_CHOICE_LENGTH, Character, one_line
from ..rules import ex_house, of_house
from ..seats import SeenCharacter, Viewer, named_parens, readable, seen
from ..store import SagaReads
from .biography import may_write
from .creation import called
from .entry_choices import Asking
from .forms import Answer, Asked, Choice, FormRequest, Question
from .sheet import Entry, Fact, Group, SectionView, SeenContext
from .subject import Subject, character_read, subject
from .tradition_choices import NONE

PARENS: Final = "Parens"
FILII: Final = "Filii"
#: The choice of a parens who is no character of the saga's.
_TYPED: Final = "(typed)"

#: Characters as the viewer read them, with the version of each, by id.
type People = Mapping[str, tuple[SeenContext, int]]


def people_read(
    saga: SagaReads, viewer: Viewer, ids: Iterable[str], catalog: Catalog
) -> People:
    with saga.snapshot():
        found = {each: character_read(saga, viewer, each, catalog) for each in ids}
    return {each: read for each, read in found.items() if read is not None}


def may_edit_lineage(found: Subject) -> bool:
    """Whether whoever asked may say who trained them and what their Wizard's
    Sigil is."""
    return found.character.type == "magus" and may_write(found, "wizard_sigil")


@dataclass(frozen=True, slots=True, kw_only=True)
class ParensQuestions:
    """What is asked of who trained a magus. Their storyguide picks one of the
    saga's magi, or else names somebody, as their player does."""

    who: Character
    people: People
    catalog: Catalog
    #: Whether whoever is asked may pick one of the saga's magi.
    links: bool

    @classmethod
    def of(cls, found: Subject, people: People, catalog: Catalog) -> ParensQuestions:
        links = found.standing == "storyguide"
        return cls(who=found.character, people=people, catalog=catalog, links=links)

    def _start(self) -> Parens:
        """The name and House to start from: for a player whose magus has a
        parens in the saga, that one's."""
        held = self.people.get(self.who.parens_id or "")
        if held and not self.links:
            named = replace(self.who, **named_parens(held[0].character))
        else:
            named = self.who
        return Parens(name=named.parens_name, house=named.parens_house)

    def answered(self, asking: Asking) -> tuple[Parens | None, dict[str, int]]:
        """Ask it: the parens to keep, or None if that is who it was, and the
        versions of the magi that turns on."""
        held, linked = self.who.parens_id, None
        if self.links:
            picked = asking.pick("parens", PARENS, self._magi(), held or _TYPED)
            linked = None if picked in ("", _TYPED) else picked
        if linked is not None:
            parens = Parens(character_id=linked)
            same = linked == held
        else:
            start = self._start()
            parens = self._named(asking, start)
            same = parens == start and not (self.links and held)
        if same:
            return None, {}
        turns_on = (each for each in (held, linked) if each in self.people)
        return parens, {each: self.people[each][1] for each in turns_on if each}

    def _magi(self) -> dict[str, str]:
        named = {
            id: called(read.seen)
            for id, (read, _) in self.people.items()
            # One who is their parens already may stay so, whatever they now are.
            if id == self.who.parens_id
            or (id != self.who.id and read.character.type == "magus")
        }
        by_name = sorted(named, key=lambda id: named[id].casefold())
        return {_TYPED: "Not in this saga: type below"} | {
            id: named[id] for id in by_name
        }

    def _named(self, asking: Asking, start: Parens) -> Parens:
        name = one_line(asking.words("parens_name", "Parens's name", start.name))
        houses = {
            each.id: each.label()
            for each in self.catalog.entries.values()
            if isinstance(each, House)
        }
        if start.house and start.house not in houses:
            known = self.catalog.known(start.house)
            houses[start.house] = known.label() if known else start.house
        by_name = sorted(houses, key=lambda id: houses[id].casefold())
        picked = asking.picked(
            Question(
                key="parens_house",
                label="Parens's House",
                kind="pick",
                now=start.house or NONE,
                choices=(
                    Choice(value=NONE, label=NONE),
                    *(Choice(value=id, label=houses[id]) for id in by_name),
                ),
                runs_on=True,
            )
        )
        house = None if picked in ("", NONE) else picked
        if len(name) > MAX_CHOICE_LENGTH and name != start.name:
            asking.wrong("The parens's name is too long.")
        if house and not name:
            asking.wrong("Type the parens's name, or choose no House.")
        return Parens(name=name, house=house)


@dataclass(frozen=True, slots=True, kw_only=True)
class ChooseParensForm:
    """Who trained a magus still being made."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = subject(saga, viewer, self.character_id, catalog, "In Creation")
            if found is None or not may_edit_lineage(found):
                return None
            people = people_read(
                saga, viewer, whom_to_read(saga, viewer, found), catalog
            )
        questions = ParensQuestions.of(found, people, catalog)

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking = Asking(found.context, given)
            questions.answered(asking)
            return asking.asked()

        def build(given: Mapping[str, Answer]) -> EditHermeticBackground:
            parens, versions = questions.answered(Asking(found.context, given))
            return EditHermeticBackground(
                actor=found.actor,
                read=RecordsRead({**found.read.versions, **versions}),
                character_id=found.character.id,
                parens=parens,
            )

        return FormRequest(
            title="Choose Parens", asks=asks, build=build, confirm="Save"
        )


def whom_to_read(saga: SagaReads, viewer: Viewer, found: Subject) -> list[str]:
    """Whose versions a form about `found`'s background may turn on: everyone
    its storyguide may pick from, and for a player their parens alone."""
    if found.standing == "storyguide":
        return [each.id for each in readable(saga, Character, viewer)]
    return [found.character.parens_id] if found.character.parens_id else []


def parens_fact(
    saga: SagaReads,
    viewer: Viewer,
    seen_character: SeenCharacter,
    catalog: Catalog,
    *,
    in_full: bool = False,
) -> Fact | None:
    """Who trained them: a link to one `viewer` can read, or `in_full` their
    name and House, or else what is told of one they can't. None for anyone but a
    magus, and before someone who isn't told whether they have one."""
    who = seen_character.character
    if who.type != "magus":
        return None
    found = character_read(saga, viewer, who.parens_id or "", catalog)
    if found is not None:
        them, name = found[0].character, called(found[0].seen)
        if in_full:
            return Fact(label=PARENS, value=ex_house(name, them.house, catalog))
        return Fact(label=PARENS, value=name, opens=them.id)
    said = who.parens_name and ex_house(who.parens_name, who.parens_house, catalog)
    if not said and seen_character.standing == "anyone":
        return None
    return Fact(label=PARENS, value=said)


def parens_told(
    saga: SagaReads, viewer: Viewer, who: Character, catalog: Catalog
) -> str:
    """Who trained `who`, whom `viewer` runs or plays and has read, in a sentence:
    "Severinus of House Bonisagus". Empty if nobody is said to have."""
    held = seen(viewer, saga, who.parens_id) if who.parens_id else None
    if held and isinstance(held.record, Character):
        who = replace(who, **named_parens(held.record))
    return who.parens_name and of_house(who.parens_name, who.parens_house, catalog)


def filii(
    saga: SagaReads, viewer: Viewer, parens: Character, catalog: Catalog
) -> tuple[Entry, ...]:
    """Those a magus trained that `viewer` may know of, by name. Nothing says
    whether there are others."""
    if parens.type != "magus":
        return ()
    with saga.snapshot():
        ids = [
            each.id
            for each in readable(saga, Character, viewer)
            if each.parens_id == parens.id and each.type == "magus"
        ]
        people = people_read(saga, viewer, ids, catalog)
    read = [found for found, _ in people.values()]
    read.sort(key=lambda each: called(each.seen).casefold())
    return tuple(
        Entry(
            key=each.character.id,
            cells=(_house_of(each.character, catalog), called(each.seen)),
            group=FILII,
            opens=each.character.id,
        )
        for each in read
    )


def _house_of(character: Character, catalog: Catalog) -> str:
    house = catalog.known(character.house or "")
    return f"House {house.label()}" if isinstance(house, House) else "No House"


def with_lineage(
    listed: SectionView, parens: Fact | None, trained: tuple[Entry, ...]
) -> SectionView:
    """The Hermetic Background `listed`, with their Parens before the age their
    apprenticeship began, and their filii last."""
    entries: list[Entry] = []
    for entry in listed.entries:
        if parens is not None and entry.key == "Age of Apprenticeship":
            told = (parens.label, parens.value)
            entries.append(Entry(key=PARENS, cells=told, opens=parens.opens))
        entries.append(entry)
    groups = (
        (*listed.groups, Group(key=FILII, title=FILII, short=True)) if trained else None
    )
    return replace(listed, entries=(*entries, *trained), groups=groups or listed.groups)
