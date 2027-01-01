"""The forms for what the troupe has written of a character: their
Biographical Detail, and the notes only their player and storyguide read."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final, get_args

from ..catalog import Catalog
from ..commands import Put
from ..records import Character, Handedness
from ..rules import (
    age,
    check_abandoned_age,
    check_apprenticeship,
    has_apprenticeship,
    is_abandoned_apprentice,
)
from ..seats import FIELDS, Viewer
from ..seats.fields import reaches
from ..store import SagaReads
from .creation import called, text
from .entry_choices import Asking
from .forms import NO_AGE, Act, Answer, Asked, FormRequest, Question
from .sheet import SectionView
from .subject import Subject, subject

#: The religions offered, as the sheet writes them. One written otherwise
#: stays theirs until another is picked.
RELIGIONS: Final = ("Christian", "Muslim", "Jewish", "Mazdean", "Pagan", "Other")
#: The pick for no religion, which none can be written as: it ends in a space.
_NO_RELIGION: Final = "none "
FORMATTING: Final = (
    "Formatting: **bold**, *italic*, ~~struck through~~; start a line with - for "
    "a bullet or 1. for a numbered list."
)


def written(value: float | None) -> str:
    """A number as a line of words holds it; empty for none."""
    if value is None:
        return ""
    return str(int(value)) if value == int(value) else str(value)


def whole_number(
    asking: Asking,
    key: str,
    label: str,
    now: int | None,
    example: str = "",
    *,
    note: str = "",
    called: str = "",
) -> int | None:
    """Ask for a whole number that may be left unsaid, `called` that in what is
    wrong with it if its label won't do."""
    said = asking.words(key, label, written(now), example=example, note=note)
    if said == written(now):
        return now
    try:
        return int(said) if said else None
    except ValueError:
        asking.wrong(f"{called or label} is a whole number, or nothing.")
        return now


@dataclass(frozen=True, slots=True, kw_only=True)
class AgeAsked:
    """The question of someone's age, and what its answer comes to."""

    question: Question
    year_of_birth: int | None
    #: What is wrong with the answer; empty if nothing is.
    problem: str


def ask_age(
    given: Mapping[str, Answer],
    year: int,
    *,
    born: int | None = None,
    now: int | None = None,
    example: str = "Unknown",
) -> AgeAsked:
    """Ask which age they reach in the saga's `year`, starting from the age `now`
    that the year of birth `born` gives. The answer is the year of birth an age
    gives, so it means the same when it is asked again in another year."""

    starts, shown, wrong = written(born), written(now), False
    answer = text(given, "age", starts)
    # A year still to come may stay, but no age gives one.
    if answer != starts:
        is_year = re.fullmatch(r"-?[0-9]+", answer)
        shown = str(year - int(answer)) if is_year else answer.removeprefix(NO_AGE)
        wrong = bool(answer) and not (is_year and int(answer) <= year)
        born = int(answer) if is_year and not wrong else None
    return AgeAsked(
        question=Question(
            key="age",
            label="Age",
            kind="short_text",
            now=starts,
            example=example,
            beside="" if born is None else f"born {born}",
            shown=shown,
            age_year=year,
        ),
        year_of_birth=born,
        problem="Age is a whole number, or nothing." if wrong else "",
    )


def _born(found: Subject, asking: Asking) -> int | None:
    """Ask their age, which may not start an apprenticeship in the future."""
    who, rules = found.character, found.context
    asked = ask_age(asking.given, rules.year, born=who.year_of_birth, now=age(rules))
    asking.questions.append(asked.question)
    asking.wrong(asked.problem)
    if asked.year_of_birth != who.year_of_birth:
        _refuse_bad_ages(found, asking, replace(who, year_of_birth=asked.year_of_birth))
    return asked.year_of_birth


def _measure(asking: Asking, key: str, label: str, now: float | None) -> float | None:
    said = asking.words(key, label, written(now))
    if said == written(now):
        return now
    if not said:
        return None
    try:
        made = float(said)
    except ValueError:
        made = -1.0
    if made >= 0 and math.isfinite(made):
        return made
    asking.wrong(f"{label} is a number that isn't negative, or nothing.")
    return now


def may_write(found: Subject, name: str) -> bool:
    """Whether whoever asked may change that field of theirs by an edit."""
    field = FIELDS[Character].fields[name]
    if not reaches(found.standing, field.change):
        return False
    runs = found.standing == "storyguide"
    return runs or not field.is_closed(found.character)


@dataclass(frozen=True, slots=True, kw_only=True)
class BiographyForm:
    """Everything their Biographical Detail says."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        if found is None:
            return None
        who = found.character
        faiths = {_NO_RELIGION: "(not set: counts as Christian)"}
        faiths |= {name: name for name in (*RELIGIONS, who.religion) if name}
        hands: dict[str, Handedness] = {hand: hand for hand in get_args(Handedness)}

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, Character]:
            asking = Asking(found.context, given)
            player = asking.words("player_name", "Player", who.player_name)
            birth_name = asking.words("birth_name", "Birth Name", who.birth_name)
            born = who.year_of_birth
            if may_write(found, "year_of_birth"):
                born = _born(found, asking)
            race = asking.words(
                "race_nationality", "Race/Nationality", who.race_nationality
            )
            origin = asking.words(
                "place_of_origin", "Place of Origin", who.place_of_origin
            )
            faith = asking.pick(
                "religion", "Religion", faiths, who.religion or _NO_RELIGION
            )
            title = asking.words(
                "title_profession", "Title/Profession", who.title_profession
            )
            height = _measure(asking, "height", "Height", who.height)
            weight = _measure(asking, "weight", "Weight", who.weight)
            hair = asking.words("hair", "Hair", who.hair)
            eyes = asking.words("eyes", "Eyes", who.eyes)
            hand = asking.pick(
                "handedness",
                "Handedness",
                {each: each.capitalize() for each in hands},
                who.handedness,
            )
            appearance = asking.words(
                "appearance", "Physical Description", who.appearance
            )
            biography = asking.long_words(
                "biography", "Biography", who.biography, FORMATTING
            )
            return asking, replace(
                who,
                player_name=player,
                birth_name=birth_name,
                year_of_birth=born,
                race_nationality=race,
                place_of_origin=origin,
                religion="" if faith == _NO_RELIGION else faith,
                title_profession=title,
                height=height,
                weight=weight,
                hair=hair,
                eyes=eyes,
                handedness=hands.get(hand, who.handedness),
                appearance=appearance,
                biography=biography,
            )

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _ = answered(given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        def build(answers: Mapping[str, Answer]) -> Put:
            return _keeping(found, answered(answers)[1], "Biographical Detail")

        return FormRequest(
            title="Edit Biographical Detail", asks=asks, build=build, confirm="Save"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AgeForm:
    """The age of one In Creation, by itself."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, "In Creation")
        if found is None or not may_write(found, "year_of_birth"):
            return None

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, Character]:
            asking = Asking(found.context, given)
            made = replace(found.character, year_of_birth=_born(found, asking))
            return asking, made

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _ = answered(given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        return FormRequest(
            title="Edit Age",
            asks=asks,
            build=lambda answers: _keeping(found, answered(answers)[1], "Age"),
            confirm="Save",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ApprenticeshipAgeForm:
    """The age they began their apprenticeship at, asked only of one with a
    creation stage that turns on it."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, "In Creation")
        if (
            found is None
            or not may_write(found, "apprenticed_at")
            or not has_apprenticeship(found.context)
        ):
            return None
        who = found.character

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, Character]:
            asking = Asking(found.context, given)
            label = "Age of Apprenticeship"
            begun = whole_number(
                asking, "apprenticed_at", label, who.apprenticed_at, "Unknown"
            )
            if begun is not None and begun < 0:
                asking.wrong(f"{label} is a whole number, or nothing.")
                begun = who.apprenticed_at
            made = replace(who, apprenticed_at=begun)
            if begun != who.apprenticed_at:
                _refuse_bad_ages(found, asking, made)
            return asking, made

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _ = answered(given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        return FormRequest(
            title="Edit Age of Apprenticeship",
            asks=asks,
            build=lambda answers: _keeping(
                found, answered(answers)[1], "Age of Apprenticeship"
            ),
            confirm="Save",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AbandonedAgeForm:
    """The age an abandoned apprentice was abandoned at, asked only while
    an abandoned apprenticeship stage is open."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, "In Creation")
        if (
            found is None
            or not may_write(found, "abandoned_at")
            or not is_abandoned_apprentice(found.context)
        ):
            return None
        who = found.character

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, Character]:
            asking = Asking(found.context, given)
            label = "Age Abandoned At"
            abandoned = whole_number(
                asking, "abandoned_at", label, who.abandoned_at, "Unknown"
            )
            if abandoned is not None and abandoned < 0:
                asking.wrong(f"{label} is a whole number, or nothing.")
                abandoned = who.abandoned_at
            made = replace(who, abandoned_at=abandoned)
            if abandoned != who.abandoned_at:
                _refuse_bad_ages(found, asking, made)
            return asking, made

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _ = answered(given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        return FormRequest(
            title="Edit Age Abandoned At",
            asks=asks,
            build=lambda answers: _keeping(
                found, answered(answers)[1], "Age Abandoned At"
            ),
            confirm="Save",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class NotesForm:
    """The notes kept from everyone but their player and storyguide."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        if found is None:
            return None
        who = found.character

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, Character]:
            asking = Asking(found.context, given)
            notes = asking.long_words(
                "private_notes",
                "Notes",
                who.private_notes,
                "Only the character's player and storyguide read these.",
            )
            return asking, replace(who, private_notes=notes)

        return FormRequest(
            title=f"Private notes of {called(found.seen)}",
            asks=lambda given: Asked(questions=tuple(answered(given)[0].questions)),
            build=lambda answers: _keeping(found, answered(answers)[1], "notes"),
            confirm="Save",
        )


def _refuse_bad_ages(found: Subject, asking: Asking, made: Character) -> None:
    rules = replace(found.context, character=made)
    if check := check_apprenticeship(rules):
        asking.wrong(check.words)
    if check := check_abandoned_age(rules):
        asking.wrong(check.words)


def _keeping(found: Subject, made: Character, what: str) -> Put:
    words = f"{called(found.seen)}'s {what} changed."
    return Put(actor=found.actor, read=found.read, record=made, words=words)


def with_biography_act(found: Subject, listed: SectionView) -> SectionView:
    form = BiographyForm(character_id=found.character.id)
    edit = Act(label="Edit", form=form, in_full="Edit Biographical Detail")
    return replace(listed, acts=(edit,)) if found.standing != "anyone" else listed


def with_notes_act(found: Subject, listed: SectionView) -> SectionView:
    form = NotesForm(character_id=found.character.id)
    edit = Act(label="Edit", form=form, in_full="Edit Notes")
    return replace(listed, acts=(edit,)) if found.standing != "anyone" else listed
