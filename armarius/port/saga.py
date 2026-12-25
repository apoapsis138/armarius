"""A saga's own page as one viewer may have it: the characters and covenants
they may know of, each in brief.

Pattern: Read Model, as the character sheet's is (`views.py`): worked out
afresh for one viewer, and nothing in it says that something was left out.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import Catalog
from ..records import Character, Covenant, SagaInfo
from ..rules import NO_AURA, RuleContext, age
from ..seats import Viewer, as_seen, readable
from ..store import SagaReads
from .views import UNNAMED, Fact, Summary, what_they_are


@dataclass(frozen=True, slots=True, kw_only=True)
class NamedView:
    """A record a page only names."""

    id: str
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class PersonView(NamedView):
    """A character in brief."""

    subtitle: str
    detail: str = ""
    #: A magus's House, by catalog id; empty for none.
    house: str = ""
    #: Their portrait, a kept Picture's name; empty for none.
    portrait: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaView:
    name: str
    #: Who runs it, if that is said, and the season it has reached.
    subtitle: str
    description: str
    summary: Summary
    #: Every character the viewer may know of, by name.
    people: tuple[PersonView, ...]
    #: Those of them in no covenant the viewer may know of.
    unassigned: tuple[PersonView, ...]
    covenants: tuple[NamedView, ...]


def saga_view(saga: SagaReads, viewer: Viewer, catalog: Catalog) -> SagaView:
    """The saga's own page as `viewer` may have it."""
    with saga.snapshot():
        info = saga.info()
        covenants = readable(saga, Covenant, viewer)
        characters = readable(saga, Character, viewer)
    known = {record.id for record in (*covenants, *characters)}
    read = _by_name(characters, viewer, known)
    people = tuple(_person(each, info, catalog) for each in read)
    named = _by_name(covenants, viewer, known)
    subtitle = f"{info.season} {info.year}"
    if info.storyguide:
        subtitle = f"Storyguide {info.storyguide}  ·  {subtitle}"
    return SagaView(
        name=info.name,
        subtitle=subtitle,
        description=info.description,
        summary=Summary(
            title=info.name,
            subtitle=subtitle,
            facts=(
                Fact(label="Covenants", value=str(len(named))),
                Fact(label="Characters", value=str(len(people))),
            ),
        ),
        people=people,
        unassigned=tuple(
            person
            for person, each in zip(people, read, strict=True)
            if not each.covenant_id
        ),
        covenants=tuple(
            NamedView(id=each.id, name=each.name or UNNAMED) for each in named
        ),
    )


def _by_name[R: (Character, Covenant)](
    records: list[R], viewer: Viewer, known: set[str]
) -> list[R]:
    """What `viewer` may read of `records`, by name; two of one name stay in
    one order, whichever was read first."""
    read = [
        as_seen(each, viewer.standing(each), known.__contains__) for each in records
    ]
    return sorted(read, key=lambda each: (each.name.casefold(), each.id))


def _person(character: Character, info: SagaInfo, catalog: Catalog) -> PersonView:
    years = age(
        RuleContext(saga=info, character=character, place=NO_AURA, catalog=catalog)
    )
    return PersonView(
        id=character.id,
        name=character.name or UNNAMED,
        subtitle=what_they_are(character, catalog),
        detail="" if years is None else f"Age {years}",
        house=character.house or "" if character.type == "magus" else "",
        portrait=character.portrait or "",
    )
