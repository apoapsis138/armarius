"""Buying what a character In Creation has, and finishing their creation, as
Commands (ADR 0052). Creation advises: what goes over its points is saved and
marked, and only a saga that enforces the rules holds a character back."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType

from ..catalog import Catalog, House, MythicCompanionKind
from ..records import CHARACTERISTICS, Character, Characteristic
from ..rules import (
    CHARACTER_CHECKS,
    NO_AURA,
    Check,
    Pick,
    RuleContext,
    check_characteristics,
    check_house,
    check_mythic_kind,
    check_raised_scores,
    choose_kind,
    is_on,
    is_unmet,
    join_house,
)
from ..seats import Viewer, as_seen, seen
from ..store import SagaReads, StoreError
from .command import Change, Command, RecordsRead, Refusal


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishEffect[S]:
    """One thing finishing does. `run` makes its changes with the writer's
    authority, whoever asked to finish, and reads the whole subject, which
    they may not, so it says nothing: if it refuses, they are told only that
    `step`, fixed words, couldn't be done. Finishing can come round again, so
    it guards itself against doubling."""

    step: str
    run: Callable[[Change, S], None]


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishSteps[S]:
    """What finishing the creation of an `S` does, in order: every check,
    then every effect."""

    #: Each says how its step stands, in one Check or several, or None if the
    #: subject hasn't got it.
    checks: tuple[Callable[[S], Check | tuple[Check, ...] | None], ...]
    effects: tuple[FinishEffect[S], ...] = ()

    def check(self, subject: S) -> tuple[Check, ...]:
        found: list[Check] = []
        for check in self.checks:
            stands = check(subject)
            found.extend((stands,) if isinstance(stands, Check) else stands or ())
        return tuple(found)


def run_finish[S](
    change: Change, steps: FinishSteps[S], *, shown: S, subject: Callable[[], S]
) -> None:
    """Run the checks over `shown`, what whoever is told of them may read,
    and the effects over what `subject` reads, read again for each so that it
    sees what the one before it wrote. Refusal, with the checks on its
    answer, if the saga enforces the rules and a "must" is unmet, or if an
    effect can't be done."""
    checks = steps.check(shown)
    change.checks.extend(checks)
    if is_on(change.saga.info(), "strict_creation") and is_unmet(checks):
        raise Refusal(
            "This saga enforces the creation rules, and some steps aren't done."
        )
    for effect in steps.effects:
        try:
            effect.run(change, subject())
        except (Refusal, StoreError) as error:
            raise Refusal(
                f"{effect.step} couldn't be done, so nothing was changed."
            ) from error


#: What finishing a character's creation does. A feature adds its check or
#: effect here, and the Command needs no change.
CHARACTER_STEPS: FinishSteps[RuleContext] = FinishSteps(checks=CHARACTER_CHECKS)


def read_character(
    saga: SagaReads, catalog: Catalog, read: RecordsRead, character_id: str
) -> RuleContext:
    """The character a Command names, for the rules. Refusal if they weren't
    among what it read."""
    if character_id not in read.versions:
        raise Refusal(f"{character_id!r} wasn't read before this step.")
    return RuleContext(
        saga=saga.info(),
        character=saga.get(Character, character_id).record,
        place=NO_AURA,
        catalog=catalog,
    )


def as_player_sees(context: RuleContext, saga: SagaReads) -> RuleContext:
    """`context` with only what whoever plays the character may read of them,
    for a check: its words go to its player, and are the same whoever asks."""
    player = Viewer(context.character.owner, "player")
    seen_character = as_seen(
        context.character,
        "player",
        lambda other: bool(other) and seen(player, saga, other) is not None,
    )
    return replace(context, character=seen_character.character)


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationCommand(Command):
    """A step of making one character, for as long as they are In Creation."""

    read: RecordsRead
    character_id: str

    def subject(self, saga: SagaReads, catalog: Catalog) -> RuleContext:
        """The character being made, for the rules. Refusal if they weren't
        read or are In Play."""
        context = read_character(saga, catalog, self.read, self.character_id)
        if context.character.play_state != "In Creation":
            name = context.character.name
            raise Refusal(f"{name} is In Play, so their creation is over.")
        return context


@dataclass(frozen=True, slots=True, kw_only=True)
class BuyCharacteristics(CreationCommand):
    """Have each Characteristic named at its score, whatever it was. A lower
    score gives its points back, and what the points don't cover is saved and
    marked."""

    scores: Mapping[Characteristic, int]

    def __post_init__(self) -> None:
        object.__setattr__(self, "scores", MappingProxyType(dict(self.scores)))

    def apply(self, change: Change) -> str:
        if not self.scores or not set(self.scores) <= set(CHARACTERISTICS):
            raise Refusal("That isn't a Characteristic.")
        context = self.subject(change.saga, change.catalog)
        try:
            character = replace(context.character, **self.scores)
        except ValueError as error:
            raise Refusal(str(error)) from error
        if character != context.character:
            change.write.put(character)
        shown = as_player_sees(replace(context, character=character), change.saga)
        change.checks.append(check_characteristics(shown))
        change.checks.extend(check_raised_scores(shown))
        bought = [
            f"{name.capitalize()} {f'{score:+d}' if score else '0'}"
            for name, score in self.scores.items()
            if score != getattr(context.character, name)
        ]
        were = "was" if len(bought) == 1 else "were"
        return f"{', '.join(bought)} {were} bought for {character.name}."


@dataclass(frozen=True, slots=True, kw_only=True)
class ChooseHouse(CreationCommand):
    """Put a character in a House, or in none, with what it gives them in
    place of what the one before did. A choice left unanswered, or answered
    with a Virtue or Flaw it doesn't allow, is saved and marked."""

    #: The House's catalog id; None to be in none.
    house: str | None
    picks: tuple[Pick, ...] = ()
    #: The catalog id of the House they were created in, for one whom a Virtue
    #: makes of another. `picks` then answer what that one gives.
    origin: str | None = None

    def apply(self, change: Change) -> str:
        context = self.subject(change.saga, change.catalog)

        def named(house_id: str | None) -> House | None:
            if house_id is None:
                return None
            house = change.catalog.get(house_id)
            if not isinstance(house, House):
                raise Refusal("The catalog has no such House.")
            return house

        house = named(self.house)
        try:
            character = join_house(context, house, self.picks, named(self.origin))
        except ValueError as error:
            raise Refusal(str(error)) from error
        if character != context.character:
            change.write.put(character)
        check = check_house(
            as_player_sees(replace(context, character=character), change.saga)
        )
        if check:
            change.checks.append(check)
        # A House's gift can put them in another House, so the saved one is named.
        joined = named(character.house)
        chosen = f"House {joined.label()}" if joined else "No House"
        return f"{chosen} was chosen for {character.name}."


@dataclass(frozen=True, slots=True, kw_only=True)
class ChooseMythicKind(CreationCommand):
    """Make a character one kind of Mythic Companion, or none, with what it
    gives and requires in place of what the one before did. A choice left
    unanswered, or answered with a Virtue or Flaw it doesn't allow, is saved
    and marked."""

    #: The kind's catalog id; None to be of none.
    kind: str | None
    picks: tuple[Pick, ...] = ()

    def apply(self, change: Change) -> str:
        context = self.subject(change.saga, change.catalog)
        kind = None
        if self.kind is not None:
            kind = change.catalog.get(self.kind)
            if not isinstance(kind, MythicCompanionKind):
                raise Refusal("The catalog has no such kind of Mythic Companion.")
        try:
            character = choose_kind(context, kind, self.picks)
        except ValueError as error:
            raise Refusal(str(error)) from error
        if character != context.character:
            change.write.put(character)
        now = replace(context, character=character)
        checks = check_mythic_kind(as_player_sees(now, change.saga))
        change.checks.extend(checks or ())
        chosen = kind.label() if kind else "No kind of Mythic Companion"
        return f"{chosen} was chosen for {character.name}."


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishCreation(CreationCommand):
    """Move a character In Play. The answer carries how every step stood."""

    steps: FinishSteps[RuleContext] = CHARACTER_STEPS

    def checklist(self, saga: SagaReads, catalog: Catalog) -> tuple[Check, ...]:
        """How every step stands, for a caller that has already asked
        `checks.refusal`. Refusal if there is no creation to finish."""
        return self.steps.check(as_player_sees(self.subject(saga, catalog), saga))

    def apply(self, change: Change) -> str:
        run_finish(
            change,
            self.steps,
            shown=as_player_sees(
                self.subject(change.saga, change.catalog), change.saga
            ),
            subject=lambda: self.subject(change.saga, change.catalog),
        )
        character = self.subject(change.saga, change.catalog).character
        change.write.put(replace(character, play_state="In Play"))
        return f"The creation of {character.name} was finished."
