"""Adding, editing and removing a character's Goals, as Commands (ADR 0048). No
answer someone else may read tells of a Goal."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, replace

from ..catalog import Ability
from ..records import UNNAMED, Character, Goal, PlanSubject
from ..rules import NO_AURA, RuleContext, blank_problem, goal_aim
from .command import Change, Command, RecordsRead, Refusal, refuse_others_read


@dataclass(frozen=True, slots=True, kw_only=True)
class _SayGoal(Command):
    """All that is said of a Goal, each time in full."""

    read: RecordsRead
    character_id: str
    words: str
    #: Whether everyone who reads the character may read it.
    shared: bool = False
    subject: PlanSubject | None = None
    target_score: int | None = None
    target_year: int | None = None

    def said(self, goal_id: str) -> Goal:
        try:
            return Goal(
                id=goal_id,
                words=" ".join(self.words.split()),
                shared=self.shared,
                subject=self.subject,
                target_score=self.target_score,
                target_year=self.target_year,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error


@dataclass(frozen=True, slots=True, kw_only=True)
class AddGoal(_SayGoal):
    """Give a character a Goal."""

    def apply(self, change: Change) -> str:
        who = _read_alone(change, self.read, self.character_id)
        new = self.said(secrets.token_hex(16))
        _refuse_unknown(new.subject, None, change)
        _keep(change, who, (*who.goals, new))
        told = " It is shared with the troupe." if new.shared else ""
        return (
            f"{who.name or UNNAMED} has a new Goal, {_named(new, who, change)}.{told}"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class EditGoal(_SayGoal):
    """Say again what one of a character's Goals is."""

    goal_id: str

    def apply(self, change: Change) -> str:
        who = _read_alone(change, self.read, self.character_id)
        old = held_goal(who, self.goal_id)
        new = self.said(old.id)
        _refuse_unknown(new.subject, old.subject, change)
        _keep(change, who, tuple(new if x == old else x for x in who.goals))
        was, now = _named(old, who, change), _named(new, who, change)
        owner = f"{who.name or UNNAMED}'s Goal {was}"
        told = "is now" if new.shared else "is no longer"
        told = f"{told} shared with the troupe."
        if was != now:
            also = f" It {told}" if new.shared != old.shared else ""
            return f"{owner} became {now}.{also}"
        return f"{owner} {told if new.shared != old.shared else 'stayed as it was.'}"


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveGoal(Command):
    """Take a Goal off a character. What was planned toward it stays."""

    read: RecordsRead
    character_id: str
    goal_id: str

    def apply(self, change: Change) -> str:
        who = _read_alone(change, self.read, self.character_id)
        old = held_goal(who, self.goal_id)
        _keep(change, who, tuple(each for each in who.goals if each != old))
        name = who.name or UNNAMED
        return f"{name} no longer has the Goal {_named(old, who, change)}."


def held_goal(who: Character, goal_id: str) -> Goal:
    for goal in who.goals:
        if goal.id == goal_id:
            return goal
    raise Refusal("The character no longer has that Goal.")


def _read_alone(change: Change, read: RecordsRead, character_id: str) -> Character:
    refuse_others_read(character_id, read, "A change to a Goal")
    return change.saga.get(Character, character_id).record


def _keep(change: Change, who: Character, goals: tuple[Goal, ...]) -> None:
    try:
        change.write.put(replace(who, goals=goals))
    except ValueError as error:
        raise Refusal(str(error)) from error


def _refuse_unknown(
    subject: PlanSubject | None, old: PlanSubject | None, change: Change
) -> None:
    """An Ability the Goal is for already may stay, its source gone or out of
    play."""
    if subject is None or subject.ability_id is None or subject == old:
        return
    ability = change.catalog.get(subject.ability_id)
    if not isinstance(ability, Ability):
        raise Refusal("The catalog has no such Ability.")
    if why := blank_problem(ability, subject.detail):
        raise Refusal(why)


def _named(goal: Goal, who: Character, change: Change) -> str:
    """As "Master Creo (Creo 15 by 1230)"."""
    context = RuleContext(
        saga=change.saga.info(), character=who, aura=NO_AURA, catalog=change.catalog
    )
    aim = goal_aim(context, goal)
    return f"{goal.words} ({aim})" if aim else goal.words
