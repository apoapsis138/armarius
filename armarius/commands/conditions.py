"""Adding, editing and deleting a character's Conditions, as Commands, and
clearing each once the date passes its last day."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, replace

from ..calendarium import days_later
from ..records import UNNAMED, Character, Condition, SagaDate
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal
from .due import Due, Outcome, Working
from .edits import refuse_unread


@dataclass(frozen=True, slots=True, kw_only=True)
class AddCondition(Command):
    """Give a character a Condition."""

    read: RecordsRead
    character_id: str
    name: str
    note: str = ""
    last_day: SagaDate | None = None

    def apply(self, change: Change) -> str:
        who = _in_play(change, self.read, self.character_id)
        new = _condition(secrets.token_hex(16), self.name, self.note, self.last_day)
        _keep(change, who, (*who.conditions, new))
        return f"{who.name or UNNAMED} gained the Condition {new.name}."


@dataclass(frozen=True, slots=True, kw_only=True)
class EditCondition(Command):
    """Give one of a character's Conditions this name, note and last day."""

    read: RecordsRead
    character_id: str
    condition_id: str
    name: str
    note: str = ""
    last_day: SagaDate | None = None

    def apply(self, change: Change) -> str:
        who = _in_play(change, self.read, self.character_id)
        old = _held(who, self.condition_id)
        new = _condition(old.id, self.name, self.note, self.last_day)
        _keep(change, who, tuple(new if x == old else x for x in who.conditions))
        renamed = "" if new.name == old.name else f", and is called {new.name}"
        name = who.name or UNNAMED
        return f"{name}'s Condition {old.name} was changed{renamed}."


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteCondition(Command):
    """Take one of a character's Conditions away before its time."""

    read: RecordsRead
    character_id: str
    condition_id: str

    def apply(self, change: Change) -> str:
        who = _in_play(change, self.read, self.character_id)
        old = _held(who, self.condition_id)
        _keep(change, who, tuple(x for x in who.conditions if x != old))
        return f"{who.name or UNNAMED}'s Condition {old.name} was removed."


def _in_play(change: Change, read: RecordsRead, character_id: str) -> Character:
    refuse_unread(character_id, read)
    if len(read.versions) > 1:
        # The Diary line is read by whoever runs every record that was read.
        raise Refusal("A Condition's change reads its own character and nobody else.")
    who = change.saga.get(Character, character_id).record
    if who.play_state == "In Creation":
        raise Refusal("A character In Creation has no Conditions yet.")
    return who


def _held(who: Character, condition_id: str) -> Condition:
    for held in who.conditions:
        if held.id == condition_id:
            return held
    raise Refusal("The character no longer has that Condition.")


def _condition(
    condition_id: str, name: str, note: str, last_day: SagaDate | None
) -> Condition:
    try:
        return Condition(
            id=condition_id,
            name=" ".join(name.split()),
            note=note.strip(),
            last_day=last_day,
        )
    except ValueError as error:
        raise Refusal(str(error)) from error


def _keep(change: Change, who: Character, conditions: tuple[Condition, ...]) -> None:
    try:
        after = replace(who, conditions=conditions)
    except ValueError as error:
        raise Refusal(str(error)) from error
    change.write.put(after)


def _clears_on(held: Condition) -> SagaDate | None:
    """The morning after its last day; None if it never clears by itself."""
    if held.last_day is None:
        return None
    try:
        return days_later(held.last_day, 1)
    except ValueError:
        # The calendar has no day after its last.
        return None


def conditions_due(saga: SagaReads, last: SagaDate) -> Due | None:
    """The first character with a Condition whose last day has passed by
    `last`. All of theirs that have clear together."""
    now = saga.info().date
    found = [
        (max(now, min(mornings)), stored.record.id)
        for stored in saga.find(Character)
        if stored.record.play_state == "In Play"
        and (
            mornings := [
                morning
                for held in stored.record.conditions
                if (morning := _clears_on(held)) is not None and morning <= last
            ]
        )
    ]
    if not found:
        return None
    when, character_id = min(found)

    def clear(working: Working) -> Outcome:
        now = working.saga.info().date
        who = working.saga.get(Character, character_id).record
        kept: list[Condition] = []
        cleared: list[str] = []
        for held in who.conditions:
            morning = _clears_on(held)
            if morning is not None and morning <= now:
                cleared.append(held.name)
            else:
                kept.append(held)
        working.put(replace(who, conditions=tuple(kept)))
        *others, final = cleared
        names = f"{', '.join(others)} and {final}" if others else final
        plural = "s" if others else ""
        name = who.name or UNNAMED
        return Outcome(f"{name} no longer has the Condition{plural} {names}.")

    return Due(when=when, record_id=character_id, work=clear)
