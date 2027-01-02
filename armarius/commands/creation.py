"""Buying what a character In Creation has, and finishing their creation, as
Commands (ADR 0052). Creation advises: what goes over its points is saved and
marked, and only a saga that enforces the rules holds a character back."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType

from ..catalog import Catalog, House, MagicalTradition, MythicCompanionKind
from ..records import CHARACTERISTICS, Character, Characteristic
from ..rules import (
    CHARACTER_CHECKS,
    Check,
    Pick,
    RuleContext,
    check_characteristics,
    check_house,
    check_mythic_kind,
    check_raised_scores,
    check_tradition,
    choose_house_with_tradition,
    choose_kind,
    choose_tradition,
    counting_from,
    has_tradition_house,
    is_on,
    is_unmet,
)
from ..store import SagaReads, StoreError
from .character_command import (
    CharacterCommand,
    ChecksOf,
    as_player_sees,
    read_character,
    run_checks,
)
from .command import Change, Command, RecordsRead, Refusal
from .creation_replay import make_history, with_seasons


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

    checks: ChecksOf[S]
    effects: tuple[FinishEffect[S], ...] = ()

    def check(self, subject: S) -> tuple[Check, ...]:
        return run_checks(self.checks, subject)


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
CHARACTER_STEPS: FinishSteps[RuleContext] = FinishSteps(
    checks=CHARACTER_CHECKS,
    effects=(FinishEffect(step="Ending their seasons before play", run=make_history),),
)


def being_made(
    saga: SagaReads, catalog: Catalog, read: RecordsRead, character_id: str
) -> RuleContext:
    """The character being made, for the rules. Refusal if they weren't read
    or are In Play."""
    context = read_character(saga, catalog, read, character_id)
    if context.character.play_state != "In Creation":
        name = context.character.name
        raise Refusal(f"{name} is In Play, so their creation is over.")
    return context


def _entry[T](
    catalog: Catalog, entry_id: str | None, sort: type[T], called: str
) -> T | None:
    """The catalog's entry of that sort with that id, or None for no id.
    ValueError, by what the sort is `called`, if there is no such entry."""
    if entry_id is None:
        return None
    entry = catalog.get(entry_id)
    if not isinstance(entry, sort):
        raise ValueError(f"The catalog has no such {called}.")
    return entry


def _house(catalog: Catalog, house_id: str | None) -> House | None:
    return _entry(catalog, house_id, House, "House")


def _tradition(catalog: Catalog, tradition_id: str | None) -> MagicalTradition | None:
    return _entry(catalog, tradition_id, MagicalTradition, "magical tradition")


def _kind(catalog: Catalog, kind_id: str | None) -> MythicCompanionKind | None:
    return _entry(catalog, kind_id, MythicCompanionKind, "kind of Mythic Companion")


def _check_tradition_house(context: RuleContext) -> Check | None:
    return check_house(context) if has_tradition_house(context) else None


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationCommand(CharacterCommand):
    """A step of making one character, for as long as they are In Creation."""

    line_kind = "creation"

    def subject(self, saga: SagaReads, catalog: Catalog) -> RuleContext:
        return being_made(saga, catalog, self.read, self.character_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class BuyCharacteristics(CreationCommand):
    """Have each Characteristic named at its score, whatever it was. A lower
    score gives its points back, and what the points don't cover is saved and
    marked."""

    checks = (check_characteristics, check_raised_scores)

    scores: Mapping[Characteristic, int]

    def __post_init__(self) -> None:
        object.__setattr__(self, "scores", MappingProxyType(dict(self.scores)))

    def changed(self, context: RuleContext) -> Character:
        if not self.scores or not set(self.scores) <= set(CHARACTERISTICS):
            raise ValueError("That isn't a Characteristic.")
        return replace(context.character, **self.scores)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        bought = [
            f"{name.capitalize()} {f'{score:+d}' if score else '0'}"
            for name, score in self.scores.items()
            if score != getattr(before.character, name)
        ]
        were = "was" if len(bought) == 1 else "were"
        return f"{', '.join(bought)} {were} bought for {after.character.name}."


@dataclass(frozen=True, slots=True, kw_only=True)
class ChooseHouse(CreationCommand):
    """Put a character in a House, or in none, with what it gives them in
    place of what the one before did. A choice left unanswered, or answered
    with a Virtue or Flaw it doesn't allow, is saved and marked. For a House
    that declares traditions (or a Guest of House Criamon whose House of Origin
    does), a listed or quick tradition may be chosen in the same change."""

    checks = (check_house, check_tradition)

    #: The House's catalog id; None to be in none.
    house: str | None
    picks: tuple[Pick, ...] = ()
    #: The catalog id of the House they were created in, for one whom a Virtue
    #: makes of another. `picks` then answer what that one gives.
    origin: str | None = None
    #: Optional listed magical tradition catalog id; mutually exclusive with
    #: `tradition_name`.
    tradition_id: str | None = None
    #: Optional quick tradition typed name; mutually exclusive with
    #: `tradition_id`.
    tradition_name: str = ""
    #: True to leave the character's current tradition when choosing a House
    #: that declares traditions; False with neither id nor name leaves
    #: tradition membership unchanged.
    clear_tradition: bool = False
    #: Picks answering the chosen tradition's required choices or realms.
    tradition_picks: tuple[Pick, ...] = ()
    #: Optional paid Virtues or Flaws offered by the chosen tradition.
    suggested: tuple[Pick, ...] = ()

    def changed(self, context: RuleContext) -> Character:
        catalog = context.catalog
        tradition = _tradition(catalog, self.tradition_id)
        character = choose_house_with_tradition(
            context,
            _house(catalog, self.house),
            self.picks,
            _house(catalog, self.origin),
            tradition=tradition,
            tradition_name=self.tradition_name,
            clear_tradition=self.clear_tradition,
            tradition_picks=self.tradition_picks,
            suggested=self.suggested,
        )
        # A House's gift can put them in another House.
        _house(catalog, character.house)
        return character

    def said(self, before: RuleContext, after: RuleContext) -> str:
        joined = _house(after.catalog, after.character.house)
        chosen = f"House {joined.label()}" if joined else "No House"
        return f"{chosen} was chosen for {after.character.name}."


@dataclass(frozen=True, slots=True, kw_only=True)
class ChooseTradition(CharacterCommand):
    """Join, change, or leave a magical tradition. Works In Creation (applying
    House and required entries for members with House Ex Miscellanea's benefits
    and optional paid suggested entries) and In Play (storyguide-only, changing
    membership alone)."""

    line_kind = "creation"
    checks = (check_tradition, _check_tradition_house)

    tradition_id: str | None = None
    tradition_name: str = ""
    #: Picks answering the tradition's required choices or realms.
    picks: tuple[Pick, ...] = ()
    #: House slot picks: `'or similar'` overrides, or manual picks when leaving
    #: or choosing a quick tradition.
    house_picks: tuple[Pick, ...] = ()
    suggested: tuple[Pick, ...] = ()

    def changed(self, context: RuleContext) -> Character:
        return choose_tradition(
            context,
            _tradition(context.catalog, self.tradition_id),
            tradition_name=self.tradition_name,
            picks=self.picks,
            house_picks=self.house_picks,
            suggested=self.suggested,
        )

    def said(self, before: RuleContext, after: RuleContext) -> str:
        name = after.character.name
        listed = _tradition(after.catalog, self.tradition_id)
        chosen = listed.label() if listed else self.tradition_name
        if chosen:
            return f"{chosen} was chosen as {name}'s tradition."
        return f"{name} left their tradition."


@dataclass(frozen=True, slots=True, kw_only=True)
class ChooseMythicKind(CreationCommand):
    """Make a character one kind of Mythic Companion, or none, with what it
    gives and requires in place of what the one before did. A choice left
    unanswered, or answered with a Virtue or Flaw it doesn't allow, is saved
    and marked."""

    checks = (check_mythic_kind,)

    #: The kind's catalog id; None to be of none.
    kind: str | None
    picks: tuple[Pick, ...] = ()

    def changed(self, context: RuleContext) -> Character:
        return choose_kind(context, _kind(context.catalog, self.kind), self.picks)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        kind = _kind(after.catalog, self.kind)
        chosen = kind.label() if kind else "No kind of Mythic Companion"
        return f"{chosen} was chosen for {after.character.name}."


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishCreation(Command):
    """Move a character In Play. The answer carries how every step stood."""

    line_kind = "play"
    read: RecordsRead
    character_id: str
    steps: FinishSteps[RuleContext] = CHARACTER_STEPS

    def subject(self, saga: SagaReads, catalog: Catalog) -> RuleContext:
        return being_made(saga, catalog, self.read, self.character_id)

    def checklist(self, saga: SagaReads, catalog: Catalog) -> tuple[Check, ...]:
        """How every step stands, for a caller that has already asked
        `checks.refusal`. Refusal if there is no creation to finish."""
        return self.steps.check(self._shown(saga, catalog))

    def _shown(self, saga: SagaReads, catalog: Catalog) -> RuleContext:
        made = self.subject(saga, catalog)
        return with_seasons(saga, as_player_sees(made, saga), made.character)

    def apply(self, change: Change) -> str:
        run_finish(
            change,
            self.steps,
            shown=self._shown(change.saga, change.catalog),
            subject=lambda: self.subject(change.saga, change.catalog),
        )
        character = self.subject(change.saga, change.catalog).character
        # Their nights in play begin with the next.
        now = change.saga.info().date
        change.write.put(counting_from(replace(character, play_state="In Play"), now))
        return f"The creation of {character.name} was finished."
