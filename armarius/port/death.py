"""A character's death, as the sheet shows it: the window that marks it, what is
written over them, and taking it back (DE pp. 403-405)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import partial
from types import MappingProxyType
from typing import Final

from ..catalog import Catalog
from ..commands import Applied, SetEpitaph, TakeBackDeath
from ..records import (
    MOST_EPITAPH,
    CalendarEntry,
    Character,
    SagaDate,
    WoundCause,
)
from ..rules import is_dead
from ..seats import Viewer, readable
from ..store import SagaReads
from .almanac import full_date, happenings_on
from .creation import called, text
from .forms import Act, ActForm, ActRequest, Answer, Asked, FormRequest, Question
from .sheet import Entry, Section, SectionView, SeenContext
from .subject import Subject, run_by, subject

CAUSES: Final[Mapping[WoundCause, str]] = MappingProxyType(
    {"injury": "Injury", "disease": "Disease", "poison": "Poison"}
)


def cause_of_death(character: Character) -> str:
    """Such as "Injury, 23 past Soak"."""
    assert character.death_cause is not None
    past = character.death_past_soak
    named = CAUSES[character.death_cause]
    return f"{named}, {past} past Soak" if past else named


def events_on(
    saga: SagaReads, viewer: Viewer, day: SagaDate, catalog: Catalog
) -> tuple[str, ...]:
    """What fell on `day`, by name. A Calendar entry the players don't know of is
    never told, as whoever reads of a death may show it to them."""
    known = tuple(e for e in readable(saga, CalendarEntry, viewer) if e.known)
    return tuple(each.name for each in happenings_on(day, known, catalog.events))


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeBackDeathForm:
    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = run_by(saga, viewer, self.character_id, catalog)
        if found is None or not is_dead(found.character):
            return None
        loses = "Their epitaph is lost." if found.character.epitaph else ""
        command = TakeBackDeath(
            actor=found.actor, read=found.read, character_id=self.character_id
        )
        return FormRequest(
            title="Take back the death?",
            asks=lambda _: Asked(questions=(), says=loses),
            build=lambda _: command,
            confirm="Take Back",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class EpitaphForm:
    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = _dead(saga, viewer, self.character_id, catalog)
        return found and _epitaph(found, f"Epitaph: {called(found.seen)}", Asked)


@dataclass(frozen=True, slots=True, kw_only=True)
class DeathWindow:
    """What marks a death once it has come, or what follows it where there is
    none to mark."""

    character_id: str
    #: What to ask once it is closed, either way.
    then: ActForm | None = None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> ActRequest | None:
        with saga.snapshot():
            found = _dead(saga, viewer, self.character_id, catalog)
            if found is None or (died := found.character.dead_on) is None:
                after = self.then
                return after.request(saga, viewer, catalog) if after else None
            events = events_on(saga, viewer, died, catalog)
        when = ", ".join((full_date(died), *events))
        back = TakeBackDeathForm(character_id=self.character_id)

        def then(_: Applied) -> ActForm | None:
            return self.then

        made = _epitaph(
            found,
            f"{called(found.seen)} Has Died",
            partial(
                Asked,
                intro=f"{when}.\n{cause_of_death(found.character)}.",
                aside=Act(label="Take Back the Death", form=back)
                if found.standing == "storyguide"
                else None,
            ),
        )
        return replace(made, cancel="", then=then, left=self.then)


def _dead(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> Subject | None:
    found = subject(saga, viewer, character_id, catalog, "In Play")
    return found if found and is_dead(found.character) else None


def _epitaph(found: Subject, title: str, asked: Callable[..., Asked]) -> FormRequest:
    who = found.character

    def asks(given: Mapping[str, Answer]) -> Asked:
        words = text(given, "epitaph") if "epitaph" in given else who.epitaph
        question = Question(
            key="epitaph",
            label="Epitaph",
            kind="text",
            now=words,
            note="It can be left empty and written later, on the sheet.",
        )
        long = len(words.strip()) > MOST_EPITAPH
        problem = f"An epitaph is at most {MOST_EPITAPH} characters." if long else ""
        return asked(questions=(question,), problem=problem)

    return FormRequest(
        title=title,
        asks=asks,
        build=lambda given: SetEpitaph(
            actor=found.actor,
            read=found.read,
            character_id=who.id,
            text=text(given, "epitaph"),
        ),
        confirm="Save",
    )


def _death(context: SeenContext) -> tuple[Entry, ...]:
    who = context.character
    assert who.dead_on is not None
    when = f"{full_date(who.dead_on)}, {'night' if who.dead_on.night else 'day'}"
    facts = (("Epitaph", who.epitaph), ("Died", when), ("Cause", cause_of_death(who)))
    return tuple(Entry(key=name, cells=(name, said)) for name, said in facts if said)


def with_death(
    found: Subject, listed: SectionView, events: tuple[str, ...]
) -> SectionView:
    """The death with what fell on its day, and what may be done about it."""
    who = found.character
    if events:
        fell = Entry(key="Event", cells=("Event", ", ".join(events)))
        *before, cause = listed.entries
        listed = replace(listed, entries=(*before, fell, cause))
    if found.standing == "anyone":
        return listed
    acts = [Act(label="Edit Epitaph", form=EpitaphForm(character_id=who.id))]
    if found.standing == "storyguide":
        back = TakeBackDeathForm(character_id=who.id)
        acts.append(Act(label="Take Back the Death", form=back))
    return replace(listed, acts=tuple(acts))


DEATH: Final = Section(
    title="Death",
    columns=("Fact", "Value"),
    reads=("play_state", "dead_on", "death_cause", "death_past_soak", "epitaph"),
    entries=_death,
    given=lambda context: (
        context.character.play_state == "In Play" and is_dead(context.character)
    ),
)
