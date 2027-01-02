"""Wounds and death, as Commands (DE pp. 75, 404-405)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..records import (
    MOST_DAMAGE,
    MOST_WOUNDS,
    UNNAMED,
    Character,
    WoundCause,
    WoundLevel,
    is_whole_number,
)
from ..rules import (
    NO_AURA,
    RuleContext,
    aggravated,
    brought_back,
    cant_die,
    has_death_prophecy,
    healing,
    is_dead,
    killed,
    size_total,
    soak_total,
    with_wounds,
    wound_dealt,
    wounded,
)
from .character_command import CharacterCommand
from .command import Change, Command, RecordsRead, Refusal, refuse_others_read


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordWound(Command):
    """Give a character a wound, or what a Damage Total does to them once their
    Soak is taken off: nothing, a wound or their death (DE p. 404)."""

    line_kind = "wound"
    read: RecordsRead
    character_id: str
    cause: WoundCause
    #: The wound's level, or the Damage Total.
    harm: WoundLevel | int

    def apply(self, change: Change) -> str:
        character = _read(change, self.read, self.character_id)
        if why := _dead(character):
            raise Refusal(why)
        now = change.saga.info().date
        if isinstance(self.harm, str):
            _refuse_one_too_many(character)
            change.write.put(wounded(character, now, self.harm, self.cause))
            return f"{_took(character, self.harm, self.cause)}."
        if not is_whole_number(self.harm) or not 0 <= self.harm <= MOST_DAMAGE:
            raise Refusal(f"A Damage Total is from 0 to {MOST_DAMAGE}.")
        context = _context(change, character)
        soak = soak_total(context).total
        past = self.harm - soak
        sum_ = f"{self.harm} less Soak {soak} is {past}."
        dealt = wound_dealt(past, size_total(context).total)
        if dealt is None:
            return f"{_name(character)} wasn't wounded."
        # Death included, so that it can always be taken back as one more wound.
        _refuse_one_too_many(character)
        if dealt != "Dead":
            change.write.put(wounded(character, now, dealt, self.cause))
            return f"{_took(character, dealt, self.cause)}: {sum_}"
        if cant_die(context):
            change.write.put(wounded(character, now, "Incapacitating", self.cause))
            # The sum would show that it should have killed them, and so why not.
            change.for_storyguide.append(
                f"{_name(character)}: {sum_} Their Death Prophecy isn't met, so"
                " they live."
            )
            return f"{_took(character, 'Incapacitating', self.cause)}."
        change.write.put(killed(character, now, self.cause, past))
        return f"{_name(character)} died of {self.cause}: {sum_}"


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveWound(Command):
    """Take a wound away with no roll, or how a Lingering Injury was aggravated."""

    line_kind = "wound"
    read: RecordsRead
    character_id: str
    wound_id: str

    def apply(self, change: Change) -> str:
        character = _read(change, self.read, self.character_id)
        gone = next(
            (each for each in healing(character) if each.id == self.wound_id), None
        )
        if gone is None:
            raise Refusal(f"{_name(character)} has no such wound.")
        if gone is character.lingering_injury_aggravated:
            change.write.put(replace(character, lingering_injury_aggravated=None))
            return f"{_name(character)}'s injury is no longer aggravated."
        left = tuple(each for each in character.wounds if each is not gone)
        change.write.put(with_wounds(character, left))
        return f"{_name(character)}'s {gone.level} Wound was removed."


@dataclass(frozen=True, slots=True, kw_only=True)
class AggravateLingeringInjury(CharacterCommand):
    """Say that a botch aggravated a character's Lingering Injury (DE p. 135),
    for one the app didn't see made."""

    line_kind = "wound"
    called = "A change to wounds or death"

    def changed(self, context: RuleContext) -> Character:
        character = context.character
        if why := _in_creation(character) or _dead(character):
            raise ValueError(why)
        return aggravated(context)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        return f"{_name(after.character)}'s injury was aggravated."


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeBackDeath(Command):
    """Bring a dead character back, Incapacitated by what killed them."""

    line_kind = "wound"
    read: RecordsRead
    character_id: str

    def apply(self, change: Change) -> str:
        character = _read(change, self.read, self.character_id)
        try:
            alive = brought_back(character, change.saga.info().date)
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.write.put(alive)
        return f"{_name(alive)}'s death was taken back. They are Incapacitated."


@dataclass(frozen=True, slots=True, kw_only=True)
class SetDeathProphecyMet(Command):
    """Say whether the condition put on a character's death has been met, so
    that they can be killed (DE p. 75)."""

    line_kind = "prophecy"
    read: RecordsRead
    character_id: str
    met: bool

    def apply(self, change: Change) -> str:
        character = _read(change, self.read, self.character_id)
        # It can always be taken back, whatever they hold by then.
        if self.met and not has_death_prophecy(_context(change, character)):
            raise Refusal(f"{_name(character)} has no Death Prophecy.")
        change.write.put(replace(character, death_prophecy_met=self.met))
        said = "met" if self.met else "not met"
        return f"{_name(character)}'s Death Prophecy was marked {said}."


@dataclass(frozen=True, slots=True, kw_only=True)
class SetEpitaph(Command):
    """Write what stands over a dead character, or take it away."""

    line_kind = "wound"
    read: RecordsRead
    character_id: str
    text: str

    def apply(self, change: Change) -> str:
        character = _read(change, self.read, self.character_id)
        if not is_dead(character):
            raise Refusal("Only the dead have an epitaph.")
        try:
            after = replace(character, epitaph=self.text.strip())
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.write.put(after)
        return (
            f"{_name(after)}'s epitaph was {'written' if after.epitaph else 'removed'}."
        )


def _read(change: Change, read: RecordsRead, character_id: str) -> Character:
    refuse_others_read(character_id, read, "A change to wounds or death")
    character = change.saga.get(Character, character_id).record
    if why := _in_creation(character):
        raise Refusal(why)
    return character


def _in_creation(character: Character) -> str:
    """The words that refuse to hurt someone In Creation, or none."""
    if character.play_state == "In Creation":
        return f"{_name(character)} is still In Creation and can't be hurt."
    return ""


def _name(character: Character) -> str:
    return character.name or UNNAMED


def _dead(character: Character) -> str:
    """The words that refuse to hurt the dead, or none."""
    return f"{_name(character)} is dead." if is_dead(character) else ""


def _refuse_one_too_many(character: Character) -> None:
    if len(character.wounds) >= MOST_WOUNDS:
        raise Refusal(f"{_name(character)} has {MOST_WOUNDS} wounds, the most kept.")


def _took(character: Character, level: WoundLevel, cause: WoundCause) -> str:
    article = "an" if level == "Incapacitating" else "a"
    return f"{_name(character)} took {article} {level} Wound from {cause}"


def _context(change: Change, character: Character) -> RuleContext:
    return RuleContext(
        saga=change.saga.info(),
        character=character,
        aura=NO_AURA,
        catalog=change.catalog,
    )
