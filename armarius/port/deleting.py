"""Deleting a character or a saga, at the port: what is said before it is done
for good."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import Catalog
from ..commands import Delete, sigils_held, undo_brings_back
from ..seats import SeenCharacter, Viewer
from ..store import SagaReads
from .creation import called, run_by
from .forms import Act, Asked, FormRequest


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteCharacterForm:
    """Whether to delete a character, or what keeps them."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = run_by(saga, viewer, self.character_id, catalog)
            if found is None:
                return None
            who = found.character
            held = sigils_held(saga, viewer, who)
            undone = undo_brings_back(saga, who.id)
        says = held or (
            "Their sheet goes with them: description, Abilities, Virtues and Flaws, "
            "Arts, spells, Secrets, notes and portrait.\n"
            "The Diary keeps a line saying they were deleted.\n"
            + (
                "Only undoing the whole season brings them back (see Help)."
                if undone
                else "This cannot be undone."
            )
        )
        command = Delete(actor=found.actor, read=found.read, character_id=who.id)
        return FormRequest(
            title=f"Delete {called(found.seen)}?",
            # As a problem, so that a sigil given back while this is open doesn't
            # turn it into a yes to what it never said.
            asks=lambda _: Asked(questions=(), says=says, problem=held),
            build=lambda _: command,
            confirm="Delete",
        )


def delete_act(seen_character: SeenCharacter) -> Act | None:
    """What deletes them, for whoever runs them."""
    if seen_character.standing != "storyguide":
        return None
    form = DeleteCharacterForm(character_id=seen_character.character.id)
    return Act(label=f"Delete {called(seen_character)}", form=form)


def delete_saga_form(name: str) -> FormRequest[None]:
    """Whether to delete the saga called `name`, which no writer has open to
    ask it of."""
    says = (
        "Its file and pictures go to the Recycle Bin. Restore them from there to "
        "get the saga back."
    )
    return FormRequest(
        title=f"Delete the saga {name}?",
        asks=lambda _: Asked(questions=(), says=says),
        build=lambda _: None,
        confirm="Delete",
    )
