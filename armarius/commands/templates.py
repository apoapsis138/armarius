"""Making a character from one of the book's templates, as a Command. It says
which template and what fills its blanks, and the host copies the rest from the
catalog."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from ..catalog import CharacterTemplate
from ..records import Character
from ..rules import NO_AURA, RuleContext, made_from_template
from ..seats import put_back
from .command import Change, Command, RecordsRead, Refusal
from .creation import FinishCreation


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateFromTemplate(Command):
    """A new character, played by whoever asked, or by no one yet if a
    storyguide did. `start_in_play` finishes their creation too, with its
    checks."""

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
        if not self.name.strip():
            raise Refusal("Give them a name.")
        viewer = change.viewer
        new = Character(
            id="",
            name=self.name,
            owner="" if viewer.role == "storyguide" else viewer.id,
            play_state="In Creation",
            covenant_id=self.covenant_id,
        )
        context = RuleContext(
            saga=change.saga.info(),
            character=put_back(viewer, change.saga, new, self.read.versions),
            place=NO_AURA,
            catalog=change.catalog,
        )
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
