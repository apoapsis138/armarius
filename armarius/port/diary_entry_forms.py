"""Typing an entry in a character's Diary, editing it, Removing it and Putting it
Back, at the port: what is asked, and the one Command the answers become."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, NamedTuple, get_args

from ..catalog import Catalog
from ..commands import (
    AddDiaryEntry,
    EditDiaryEntry,
    PutBackDiaryEntry,
    RemoveDiaryEntry,
    as_typed,
    diary_is_full,
)
from ..diary_lines import (
    MOST_LONGER_TEXT,
    MOST_TYPED_IN_USE,
    MOST_TYPED_WORDS,
    Activity,
    TypedText,
)
from ..records import TROUPE, UNNAMED, SagaDate
from ..seats import SeenTyped, Viewer, seen_entries
from ..store import DiaryEntry, SagaReads
from .almanac import SmallCalendar, almanac, typed_date
from .forms import Act, Asked, Choice, FormRequest, Given, Question
from .move_forms import NO_SUCH_DAY, date_question
from .subject import Subject, subject

ACTIVITIES: Final[tuple[Activity, ...]] = get_args(Activity)
_NO_ACTIVITY: Final = Choice(value="none", label="(none)")


@dataclass(frozen=True, slots=True, kw_only=True)
class _Start:
    """What a form starts from, whatever is answered."""

    today: SagaDate
    calendar: SmallCalendar
    #: The entry to edit; None for a new one.
    was: DiaryEntry | None = None
    #: Who may read it, for the longer text to say.
    readers: str
    #: Why there is no room for it; empty if there is.
    full: str = ""


def _start(
    found: Subject,
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
    was: DiaryEntry | None = None,
) -> _Start:
    who, name = found.character, _named(found)
    used = saga.typed_in_use(who.id)
    return _Start(
        today=saga.info().date,
        calendar=almanac(saga, viewer, catalog).calendar(),
        was=was,
        readers=f"Every player and {name}'s storyguide"
        if who.owner == TROUPE
        else f"{name}'s player and storyguide",
        full=diary_is_full(name) if not was and used >= MOST_TYPED_IN_USE else "",
    )


def _named(found: Subject) -> str:
    return found.character.name or UNNAMED


def _asks(given: Given, start: _Start) -> Asked:
    was = start.was
    date, _ = date_question(
        "Date", given, was.date if was else start.today, start.calendar
    )
    choices = (_NO_ACTIVITY, *(Choice(value=a, label=a) for a in ACTIVITIES))
    questions = (
        date,
        Question(
            key="activity",
            label="Activity",
            kind="pick",
            now=(was and was.activity) or _NO_ACTIVITY.value,
            choices=choices,
        ),
        Question(
            key="words",
            label="Entry",
            kind="text",
            now=was.words if was else "",
            note=f"Up to {MOST_TYPED_WORDS} letters.",
        ),
        Question(
            key="longer_text",
            label="Longer text",
            kind="long_text",
            now=was.longer_text if was else "",
            note=f"Up to {MOST_LONGER_TEXT:,} letters. {start.readers} read this. "
            "Put secrets in a Secret.",
        ),
    )
    said = {each.key: given.get(each.key, each.now) for each in questions}
    try:
        _typed(said, start)
    except ValueError as wrong:
        return Asked(questions=questions, problem=start.full or str(wrong))
    return Asked(questions=questions, problem=start.full)


def _typed(given: Given, start: _Start) -> TypedText:
    """What was answered; ValueError, saying what is wrong, if it is no entry."""
    date, words = typed_date(str(given["date"])), str(given["words"])
    if date is None:
        raise ValueError(f"Date: {NO_SUCH_DAY}")
    if not words.strip():
        raise ValueError("Entry: say what happened.")
    said = given["activity"]
    activity: Activity | None = next((a for a in ACTIVITIES if a == said), None)
    if activity is None and said != _NO_ACTIVITY.value:
        raise ValueError("Activity: choose one.")
    return as_typed(
        date,
        words,
        activity,
        str(given["longer_text"]),
        today=start.today,
        was=start.was and start.was.date,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AddDiaryEntryForm:
    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = subject(saga, viewer, self.character_id, catalog, play_state=None)
            if found is None:
                return None
            start = _start(found, saga, viewer, catalog)

        def build(given: Given) -> AddDiaryEntry:
            typed = _typed(given, start)
            return AddDiaryEntry(
                actor=found.actor,
                character_id=self.character_id,
                date=typed.date,
                words=typed.words,
                activity=typed.activity,
                longer_text=typed.longer_text,
            )

        return FormRequest(
            title=f"Add a Diary Entry: {_named(found)}",
            asks=lambda given: _asks(given, start),
            build=build,
            confirm="Add",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class _EntryForm:
    character_id: str
    entry_id: str

    def _held(self, saga: SagaReads, viewer: Viewer, catalog: Catalog) -> _Held | None:
        """It as it is now, and what the viewer may do with it."""
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        entry = saga.typed_entry(self.character_id, self.entry_id)
        if found is None or entry is None or entry.typed is None:
            return None
        seen = next(iter(seen_entries(saga, viewer, (entry,))), None)
        if seen is None or seen.typed is None:
            return None
        return _Held(found, entry, entry.typed.version, seen.typed)


class _Held(NamedTuple):
    found: Subject
    entry: DiaryEntry
    version: int
    told: SeenTyped


@dataclass(frozen=True, slots=True, kw_only=True)
class EditDiaryEntryForm(_EntryForm):
    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            held = self._held(saga, viewer, catalog)
            if held is None or not held.told.may_edit:
                return None
            start = _start(held.found, saga, viewer, catalog, held.entry)

        def build(given: Given) -> EditDiaryEntry:
            typed = _typed(given, start)
            return EditDiaryEntry(
                actor=held.found.actor,
                character_id=self.character_id,
                entry_id=self.entry_id,
                version=held.version,
                date=typed.date,
                words=typed.words,
                activity=typed.activity,
                longer_text=typed.longer_text,
            )

        return FormRequest(
            title=f"Edit a Diary Entry: {_named(held.found)}",
            asks=lambda given: _asks(given, start),
            build=build,
            confirm="Save",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class MoveDiaryEntryForm(_EntryForm):
    """Removing an entry, or Putting one Back, made at once as the other undoes it."""

    back: bool = False

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            held = self._held(saga, viewer, catalog)
        if held is None:
            return None
        if not (held.told.may_put_back if self.back else held.told.may_remove):
            return None
        made = PutBackDiaryEntry if self.back else RemoveDiaryEntry
        command = made(
            actor=held.found.actor,
            character_id=self.character_id,
            entry_id=self.entry_id,
            version=held.version,
        )
        return FormRequest(
            title="Put the Entry Back" if self.back else "Remove the Entry",
            asks=lambda _: Asked(questions=()),
            build=lambda _: command,
        )


def entry_acts(character_id: str, typed: SeenTyped) -> tuple[Act, ...]:
    """What the viewer may do with an entry somebody typed."""
    acts: list[Act] = []
    if typed.may_edit:
        acts.append(
            Act(
                label="Edit",
                form=EditDiaryEntryForm(character_id=character_id, entry_id=typed.id),
            )
        )
    if typed.may_remove:
        acts.append(
            Act(
                label="Remove",
                form=MoveDiaryEntryForm(character_id=character_id, entry_id=typed.id),
                intent="take_off",
            )
        )
    if typed.may_put_back:
        acts.append(
            Act(
                label="Put Back",
                form=MoveDiaryEntryForm(
                    character_id=character_id, entry_id=typed.id, back=True
                ),
            )
        )
    return tuple(acts)
