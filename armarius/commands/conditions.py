"""Changing a character's Conditions, one at a time or all at once, as Commands,
and clearing each once the date passes its last day."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, replace

from ..calendarium import days_later
from ..catalog import Catalog
from ..diary_lines import DiaryLine
from ..records import UNNAMED, Character, Condition, SagaDate
from ..rules import NO_AURA, RuleContext, has_days, is_dead, states_offered
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal, refuse_others_read
from .due import Due, Outcome, Working
from .fatigue import FatigueMarks, drawing_while_fit, marked


@dataclass(frozen=True, slots=True, kw_only=True)
class AddCondition(Command):
    """Give a character a Condition."""

    line_kind = "condition"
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

    line_kind = "condition"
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
        return _changed(who.name or UNNAMED, old, new)


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteCondition(Command):
    """Take one of a character's Conditions away before its time."""

    line_kind = "condition"
    read: RecordsRead
    character_id: str
    condition_id: str

    def apply(self, change: Change) -> str:
        who = _in_play(change, self.read, self.character_id)
        old = _held(who, self.condition_id)
        _keep(change, who, tuple(x for x in who.conditions if x != old))
        return f"{who.name or UNNAMED}'s Condition {old.name} was removed."


@dataclass(frozen=True, slots=True, kw_only=True)
class OwnCondition:
    """One of a character's own Conditions as it is to be kept."""

    #: The one it is of theirs already; None for a new one.
    id: str | None = None
    name: str
    note: str = ""
    last_day: SagaDate | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class EveryCondition:
    """All that can be switched on and off of a character, with every Condition
    of their own, as they are to be."""

    marks: FatigueMarks
    #: What their Virtues and Flaws let them be in, by its catalog name.
    states: tuple[str, ...] = ()
    reserves_on: bool = False
    own: tuple[OwnCondition, ...] = ()

    @classmethod
    def of(cls, who: Character) -> EveryCondition:
        return cls(
            marks=FatigueMarks.of(who),
            states=who.states,
            reserves_on=who.reserves_on,
            own=tuple(
                OwnCondition(id=x.id, name=x.name, note=x.note, last_day=x.last_day)
                for x in who.conditions
            ),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SetConditions(Command):
    """Leave every Condition of a character as said, all in one change. It can
    begin drawing on Reserves of Strength, and not stop, which costs two
    rolls."""

    line_kind = "condition"
    read: RecordsRead
    character_id: str
    conditions: EveryCondition

    def apply(self, change: Change) -> str:
        who = _in_play(change, self.read, self.character_id)
        return save_conditions(change, who, self.conditions)


def save_conditions(change: Change, who: Character, asked: EveryCondition) -> str:
    """Save `who` with what differs in `asked`; the Diary's words for it."""
    name = who.name or UNNAMED
    if is_dead(who):
        raise Refusal(f"{name} is dead.")
    if who.reserves_on and not asked.reserves_on:
        raise Refusal("Switching Reserves of Strength off takes two Fatigue rolls.")
    told: list[str] = []
    after = who
    if asked.marks != FatigueMarks.of(who):
        after, words = marked(change, who, asked.marks)
        told.append(words)
    context = RuleContext(
        saga=change.saga.info(), character=after, aura=NO_AURA, catalog=change.catalog
    )
    offered = states_offered(context)
    entered = sorted({*asked.states} - {*who.states})
    if not offered.keys() >= {*entered}:
        raise Refusal("Nothing they hold lets them be in that state.")
    told += [f"{name}'s {offered[each].name} was switched on." for each in entered]
    for each in sorted({*who.states} - {*asked.states}):
        entry = offered.get(each)
        told.append(f"{name}'s {entry.name if entry else each} was switched off.")
    own = tuple(
        _condition(
            secrets.token_hex(16) if each.id is None else _held(who, each.id).id,
            each.name,
            each.note,
            each.last_day,
        )
        for each in asked.own
    )
    told += _own_changes(name, who.conditions, own)
    try:
        after = replace(after, states=asked.states, conditions=own)
        if asked.reserves_on and not who.reserves_on:
            after = drawing_while_fit(replace(context, character=after))
            told.append(f"{name} drew on their Reserves of Strength.")
    except ValueError as error:
        raise Refusal(str(error)) from error
    change.write.put(after)
    return " ".join(told) or f"{name}'s Conditions were left as they were."


def _own_changes(
    name: str, before: tuple[Condition, ...], after: tuple[Condition, ...]
) -> list[str]:
    was, kept = {x.id: x for x in before}, {x.id for x in after}
    told = [
        f"{name}'s Condition {x.name} was removed." for x in before if x.id not in kept
    ]
    for each in after:
        old = was.get(each.id)
        if old is None:
            told.append(f"{name} gained the Condition {each.name}.")
        elif old != each:
            told.append(_changed(name, old, each))
    return told


def _changed(name: str, old: Condition, new: Condition) -> str:
    renamed = "" if new.name == old.name else f", and is called {new.name}"
    return f"{name}'s Condition {old.name} was changed{renamed}."


def _in_play(change: Change, read: RecordsRead, character_id: str) -> Character:
    refuse_others_read(character_id, read, "A Condition's change")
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


def condition_clears_on(held: Condition) -> SagaDate | None:
    """The morning after its last day; None if it never clears by itself."""
    if held.last_day is None:
        return None
    try:
        return days_later(held.last_day, 1)
    except ValueError:
        # The calendar has no day after its last.
        return None


def conditions_due(saga: SagaReads, last: SagaDate, _: Catalog) -> Due | None:
    """The first character with a Condition whose last day has passed by
    `last`. All of theirs that have clear together."""
    now = saga.info().date
    found = [
        (max(now, min(mornings)), stored.record.id)
        for stored in saga.find(Character)
        if has_days(stored.record)
        and (
            mornings := [
                morning
                for held in stored.record.conditions
                if (morning := condition_clears_on(held)) is not None
                and morning <= last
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
            morning = condition_clears_on(held)
            if morning is not None and morning <= now:
                cleared.append(held.name)
            else:
                kept.append(held)
        working.put(replace(who, conditions=tuple(kept)))
        *others, final = cleared
        names = f"{', '.join(others)} and {final}" if others else final
        plural = "s" if others else ""
        name = who.name or UNNAMED
        words = f"{name} no longer has the Condition{plural} {names}."
        return Outcome(DiaryLine(words, "condition"))

    return Due(when=when, record_id=character_id, work=clear)
