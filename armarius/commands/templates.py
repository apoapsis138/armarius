"""Making a character with more than a name, as Commands: from one of the
book's templates, which the host copies from the catalog, or with a kind of
Mythic Companion and Virtues and Flaws of the player's choosing."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from ..catalog import CharacterTemplate, MythicCompanionKind
from ..records import Character, CharacterType
from ..rules import (
    NO_AURA,
    Pick,
    RuleContext,
    check_mythic_kind,
    choose_kind,
    made_from_template,
    take_and_settle_house,
    with_least_abilities,
    with_type_gifts,
)
from ..seats import put_back
from .character_command import as_player_sees, run_checks
from .command import Change, Command, RecordsRead, Refusal
from .creation import FinishCreation
from .taking import MOST_CHANGES, TAKEN_CHECKS, Take


def _made_for(
    change: Change, name: str, covenant_id: str | None, read: RecordsRead
) -> RuleContext:
    """Someone new with nothing but a name and a covenant, played by whoever
    asked, or by no one yet if a storyguide did. Refusal without a name."""
    if not name.strip():
        raise Refusal("Give them a name.")
    viewer = change.viewer
    new = Character(
        id="",
        name=name,
        owner="" if viewer.role == "storyguide" else viewer.id,
        play_state="In Creation",
        covenant_id=covenant_id,
    )
    return RuleContext(
        saga=change.saga.info(),
        character=put_back(viewer, change.saga, new, read.versions),
        aura=NO_AURA,
        catalog=change.catalog,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateFromTemplate(Command):
    """A new character, played by whoever asked, or by no one yet if a
    storyguide did. `start_in_play` finishes their creation too, with its
    checks."""

    line_kind = "change"
    template_id: str
    name: str
    covenant_id: str | None = None
    #: What fills each blank the template leaves open, by its key.
    answers: Mapping[str, str]
    start_in_play: bool
    read: RecordsRead = field(default_factory=lambda: RecordsRead({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "answers", MappingProxyType(dict(self.answers)))

    def apply(self, change: Change) -> str:
        template = change.catalog.get(self.template_id)
        if not isinstance(template, CharacterTemplate):
            raise Refusal("The book has no such template.")
        context = _made_for(change, self.name, self.covenant_id, self.read)
        try:
            made = made_from_template(context, template, self.answers)
        except ValueError as error:
            raise Refusal(str(error)) from error
        made_id = change.write.create(made)
        if self.start_in_play:
            FinishCreation(
                actor=self.actor, read=RecordsRead({made_id: 0}), character_id=made_id
            ).apply(change)
        return f"{self.name} was made from the {template.name} template."


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateAndTake(Command):
    """A new character In Creation, played by whoever asked, or by no one yet if
    a storyguide did, with what they are to have chosen first. What breaks a
    limit of creation is saved and marked, as it is when taken by hand."""

    line_kind = "change"
    type: CharacterType
    name: str
    covenant_id: str | None = None
    #: The kind of Mythic Companion's catalog id, and what answers its choices.
    kind: str | None = None
    picks: tuple[Pick, ...] = ()
    #: Each one more, and none in place of another.
    takes: tuple[Take, ...] = ()
    #: Which one each Ability is that the kind asks a least score in without
    #: saying, by its id, to have all those scores paid for; None to have none.
    least: Mapping[str, str] | None = None
    read: RecordsRead = field(default_factory=lambda: RecordsRead({}))

    def __post_init__(self) -> None:
        if self.least is not None:
            object.__setattr__(self, "least", MappingProxyType(dict(self.least)))

    def changed(self, context: RuleContext) -> Character:
        """The context's character, new and with nothing chosen, as this makes
        them. ValueError if any of it can't be done."""
        if len(self.takes) > MOST_CHANGES:
            raise ValueError(f"One change takes and drops at most {MOST_CHANGES}.")
        if any(take.instead_of for take in self.takes):
            raise ValueError("Someone new has nothing to choose differently.")
        character = replace(context.character, type=self.type)
        now = replace(context, character=character)
        now = replace(now, character=with_type_gifts(now))
        kind = None
        if self.kind is not None:
            kind = context.catalog.get(self.kind)
            if not isinstance(kind, MythicCompanionKind):
                raise ValueError("The catalog has no such kind of Mythic Companion.")
            now = replace(now, character=choose_kind(now, kind, self.picks))
        elif self.picks:
            raise ValueError("Only a kind of Mythic Companion offers those.")
        for take in self.takes:
            taken = take_and_settle_house(now, take.entry, take.picks, realm=take.realm)
            now = replace(now, character=taken)
        if self.least is None:
            return now.character
        if kind is None:
            raise ValueError("Only a kind of Mythic Companion asks for least scores.")
        return with_least_abilities(now, kind, self.least)

    def apply(self, change: Change) -> str:
        context = _made_for(change, self.name, self.covenant_id, self.read)
        try:
            made = self.changed(context)
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.write.create(made)
        then = replace(context, character=made)
        shown = as_player_sees(then, change.saga)
        change.checks.extend(run_checks(TAKEN_CHECKS, shown))
        if self.kind is not None:
            change.checks.extend(run_checks((check_mythic_kind,), shown))
        return f"{self.name} was made."
