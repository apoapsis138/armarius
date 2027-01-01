"""Fatigue, as Commands: the roll that costs it, rest, the marks a passing day
goes by, and what falls due (DE pp. 403-404, 408)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import ClassVar, Literal

from ..calendarium import in_words
from ..catalog import Catalog
from ..records import Character, SagaDate
from ..rules import (
    NO_AURA,
    Breakdown,
    Line,
    Passing,
    Roll,
    RuleContext,
    after_date_set,
    after_passing,
    counting_from,
    done_with_reserves,
    drawing_on_reserves,
    fatigue_cost,
    fatigue_level,
    fatigue_roll,
    is_dead,
    is_incapacitated,
    is_sick_unless_on_foot,
    is_unconscious,
    is_weakened_by_circumstances,
    lose_fatigue,
    next_fatigue,
    passes_with_time,
    regain_fatigue,
    rested,
    set_fatigue,
    settled,
)
from ..store import SagaReads
from .character_command import CharacterCommand
from .command import Change, Command, RecordsRead, Refusal, RollEvent
from .due import Due, Outcome, Working
from .rolling import StressRoll


@dataclass(frozen=True, slots=True, kw_only=True)
class FatigueRoll(StressRoll):
    """Roll to keep from tiring, and lose what a failure or a botch costs in
    the same transaction (DE p. 403)."""

    writes: ClassVar[bool] = True
    action: ClassVar[str] = "the Fatigue roll was made"

    def terms(self, context: RuleContext) -> tuple[Breakdown, Line]:
        if why := _cant_tire(context.character):
            raise Refusal(why)
        if context.other is not None:
            raise Refusal("A Fatigue roll is made with nobody.")
        return fatigue_roll(context)

    def settle(self, change: Change, character: Character, made: Roll) -> str:
        lost = _cost(made)
        if not lost:
            # Nothing is saved, so whoever asked alone is told of it.
            return super().settle(change, character, made)
        after = lose_fatigue(character, change.saga.info().date, short_term=lost)
        change.write.put(after)
        rolled = f"{after.name} made a Fatigue roll and lost {_levels(lost)}."
        return f"{rolled} {fatigue_words(after)}"

    def reconsidered(
        self, change: Change, character: Character, held: RollEvent, amended: Roll
    ) -> tuple[Character, str]:
        """Gives back what a roll that succeeds after all had cost."""
        spared = _cost(held.roll) - _cost(amended)
        now = change.saga.info().date
        return regain_fatigue(character, now, short_term=spared), ""


def _cost(made: Roll) -> int:
    outcome = made.outcome
    return fatigue_cost(met=outcome is None or outcome.met, botched=made.botched)


@dataclass(frozen=True, slots=True, kw_only=True)
class DrawOnReserves(CharacterCommand):
    """Draw on a character's Reserves of Strength, which they may do once a day
    (DE p. 106)."""

    def changed(self, context: RuleContext) -> Character:
        character = context.character
        if why := _cant_tire(character):
            raise ValueError(why)
        if is_dead(character):
            raise ValueError(f"{character.name} is dead.")
        if is_incapacitated(character):
            raise ValueError(f"{character.name} is Incapacitated and can't act.")
        if is_unconscious(character):
            raise ValueError(f"{character.name} is Unconscious and can't act.")
        return drawing_on_reserves(context)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        return f"{after.character.name} drew on their Reserves of Strength."


@dataclass(frozen=True, slots=True, kw_only=True)
class StopDrawingOnReserves(FatigueRoll):
    """Stop drawing on a character's Reserves of Strength, and make the two
    Fatigue rolls that costs (DE p. 106), whatever state they are in by then."""

    is_action: ClassVar[bool] = False
    throws: ClassVar[int] = 2

    def terms(self, context: RuleContext) -> tuple[Breakdown, Line]:
        terms = super().terms(context)
        if not context.character.reserves_on:
            name = context.character.name
            raise Refusal(f"{name} isn't drawing on their Reserves of Strength.")
        return terms

    def settle(self, change: Change, character: Character, made: Roll) -> str:
        if not _cost(made):
            return f"{character.name} made a Fatigue roll and lost none."
        return super().settle(change, character, made)

    def apply(self, change: Change) -> str:
        told = super().apply(change)
        tired = change.saga.get(Character, self.character_id).record
        change.write.put(done_with_reserves(tired, change.saga.info().date))
        return f"{tired.name} stopped drawing on their Reserves of Strength. {told}"

    def reconsidered(
        self, change: Change, character: Character, held: RollEvent, amended: Roll
    ) -> tuple[Character, str]:
        """Judges again any throw after this one too, from the same dice at the
        Fatigue it would then have been thrown at."""
        character, told = super().reconsidered(change, character, held, amended)
        now = change.saga.info().date
        spared = _cost(held.roll) - _cost(amended)
        throws = change.latest_rolls.get(self.character_id, ())
        later = throws[[each.id for each in throws].index(held.id) + 1 :]
        for each in later:
            thrower = regain_fatigue(each.character, now, short_term=spared)
            context = self.judged_in(change.saga, change.catalog, thrower, NO_AURA)
            breakdown, target = self.all_terms(context)
            again = replace(each.roll, breakdown=breakdown, target=target)
            back = _cost(each.roll) - _cost(again)
            character = regain_fatigue(character, now, short_term=back)
            spared += back
            if again != each.roll:
                change.rolls.append(
                    replace(each, character=thrower, roll=again, shown=again)
                )
        return character, told


@dataclass(frozen=True, slots=True)
class FatigueLost:
    """How many levels of each kind are lost, as set by hand."""

    short_term: int
    long_term: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Rest(Command):
    """Give a character one Short-Term level back, or all of them, or set by
    hand how many of each kind they have lost."""

    read: RecordsRead
    character_id: str
    to: Literal["one", "all"] | FatigueLost

    def apply(self, change: Change) -> str:
        character = _read(change, self.read, self.character_id)
        now = change.saga.info().date
        try:
            if isinstance(self.to, FatigueLost):
                after = set_fatigue(
                    character,
                    now,
                    short_term=self.to.short_term,
                    long_term=self.to.long_term,
                )
                done = "'s Fatigue was set by hand"
            else:
                after = rested(character, now, all_of_it=self.to == "all")
                done = " rested"
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.write.put(after)
        return f"{after.name}{done}. {fatigue_words(after)}"


@dataclass(frozen=True, slots=True, kw_only=True)
class RestEveryone(Command):
    """Give every character In Play all their Short-Term levels back. It names
    none of them, so it passes over whoever rest gives nothing. Its answer says
    only that everyone rested; each who did has a Diary entry of their own."""

    read: RecordsRead = field(init=False, default=RecordsRead({}))

    def apply(self, change: Change) -> str:
        info = change.saga.info()
        now = info.date
        # Saved whoever was tired, so whether it was doesn't tell the asker that
        # someone they can't read had been.
        change.write.set_info(info)
        for stored in change.saga.find(Character):
            character = stored.record
            # Rest gives nothing to one who only draws on their Reserves.
            if not (character.short_term_fatigue and passes_with_time(character)):
                continue
            after = rested(character, now, all_of_it=True)
            change.write.put(after)
            change.enter(f"{after.name} rested. {fatigue_words(after)}", ())
        return "Everyone rested."


@dataclass(frozen=True, slots=True, kw_only=True)
class SetFatigueMarks(Command):
    """Set what a passing day does to a character's Fatigue, all of it at once.
    Each mark stays until it is set otherwise, and changes nothing of a night or
    day already passed."""

    read: RecordsRead
    character_id: str
    not_resting: bool
    travelling_hard: bool
    travelling_on_foot: bool
    baneful_circumstances: bool

    def apply(self, change: Change) -> str:
        character = _read(change, self.read, self.character_id)
        context = _context(change.saga, change.catalog, character)
        # A mark can always be taken off, whatever they hold by then.
        if (
            self.baneful_circumstances
            and not character.baneful_circumstances
            and not is_weakened_by_circumstances(context)
        ):
            raise Refusal(f"{character.name} has no Baneful Circumstances.")
        if (
            self.travelling_on_foot
            and not character.travelling_on_foot
            and not is_sick_unless_on_foot(context)
        ):
            raise Refusal(f"Travelling on foot changes nothing for {character.name}.")
        now = change.saga.info().date
        character = pass_waiting_days(change, character)
        try:
            marked = replace(
                character,
                not_resting=self.not_resting,
                travelling_hard=self.travelling_hard,
                travelling_on_foot=self.travelling_on_foot,
                baneful_circumstances=self.baneful_circumstances,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.write.put(counting_from(marked, now))
        return f"How {character.name}'s days pass was changed: {_marks(marked)}."


def pass_waiting_days(change: Change, character: Character) -> Character:
    """Save what each night and day of travel that already passed did to the
    character's Fatigue, with a Diary entry for each; the character after."""
    context = _context(change.saga, change.catalog, character)
    for due, after in settled(context, change.saga.info().date):
        change.write.put(after)
        change.enter(_passed(character, after, due.passing), ())
        character = after
    return character


def fatigue_due(saga: SagaReads, last: SagaDate, _: Catalog) -> Due | None:
    """The first night or day of hard travel to be counted for anyone by
    `last`."""
    found: list[tuple[SagaDate, str, Passing]] = [
        (due.when, stored.record.id, due.passing)
        for stored in saga.find(Character)
        if (due := next_fatigue(stored.record)) is not None and due.when <= last
    ]
    return _passing_due(*min(found)) if found else None


def short_term_due(saga: SagaReads, last: SagaDate, _: Catalog) -> Due | None:
    """The first character whose Short-Term levels, or use of their Reserves of
    Strength, any passing of time ends, however short. That is due at once."""
    now = saga.info().date
    found = [
        stored.record.id
        for stored in saga.find(Character)
        if passes_with_time(stored.record)
    ]
    return _passing_due(now, min(found), "short-term") if found else None


def _passing_due(when: SagaDate, character_id: str, passing: Passing) -> Due:
    def pass_time(working: Working) -> Outcome:
        before = working.saga.get(Character, character_id).record
        context = _context(working.saga, working.catalog, before)
        after = after_passing(context, passing, when)
        working.put(after)
        fell = is_unconscious(after) and not is_unconscious(before)
        return Outcome(_passed(before, after, passing), stops=fell)

    return Due(when=when, record_id=character_id, thing=passing, work=pass_time)


def fatigue_once_date_set(change: Change, was: SagaDate) -> None:
    """What a date set by hand from `was`, earlier or later, does to everyone's
    Fatigue: it clears what is Short-Term, ends any use of Reserves of Strength
    and the sleep rolled for tonight, and begins their nights and days again
    from the new date. Nothing in between is worked out."""
    now = change.saga.info().date
    for stored in change.saga.find(Character):
        before = stored.record
        after = after_date_set(before, was, now)
        if after == before:
            continue
        words = f"{after.name}'s rest and travel count again from {in_words(now)}."
        if passes_with_time(before):
            words = _passed(before, after, "short-term")
        change.write.put(after)
        change.enter(words, ())


def _read(change: Change, read: RecordsRead, character_id: str) -> Character:
    if character_id not in read.versions:
        raise Refusal(f"{character_id!r} wasn't read before its Fatigue changed.")
    character = change.saga.get(Character, character_id).record
    if why := _cant_tire(character):
        raise Refusal(why)
    if is_dead(character):
        raise Refusal(f"{character.name} is dead.")
    return character


def _cant_tire(character: Character) -> str:
    """Why nothing tires them yet, or nothing."""
    if character.play_state == "In Creation":
        return f"{character.name} is still In Creation and can't tire."
    return ""


def _passed(before: Character, after: Character, passing: Passing) -> str:
    match passing:
        case "short-term":
            done: list[str] = []
            if before.short_term_fatigue:
                done.append(f"{after.name}'s Short-Term Fatigue passed.")
            if before.reserves_on:
                done.append(f"{after.name} no longer draws on Reserves of Strength.")
            return f"{' '.join(done)} {fatigue_words(after)}"
        case "rest":
            said = _slept(before, after)
        case "travel":
            said = "travelled hard all day"
    return f"{after.name} {said}. {fatigue_words(after)}"


def _slept(before: Character, after: Character) -> str:
    if before.night_terrors_sleeping_until is not None:
        return "woke from a deep, dreamless sleep"
    if after.night_terrors_sleeping_until is not None:
        return "slept poorly, and falls into a deep, dreamless sleep"
    if before.tonights_sleep == "bad":
        return "slept poorly"
    return "slept soundly" if before.tonights_sleep else "rested for the night"


def _levels(count: int) -> str:
    return f"{count} Fatigue level{'' if count == 1 else 's'}"


def fatigue_words(character: Character) -> str:
    """Where they are on the six levels, for the Diary."""
    return f"They are {fatigue_level(character).name}."


def _marks(character: Character) -> str:
    said = {
        "not resting": character.not_resting,
        "travelling hard": character.travelling_hard,
        "on foot": character.travelling_on_foot,
        "Baneful Circumstances apply": character.baneful_circumstances,
    }
    return ", ".join(words for words, so in said.items() if so) or "nothing marked"


def _context(saga: SagaReads, catalog: Catalog, character: Character) -> RuleContext:
    return RuleContext(
        saga=saga.info(), character=character, aura=NO_AURA, catalog=catalog
    )
