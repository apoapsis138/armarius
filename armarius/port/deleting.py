"""Deleting a character or a saga, at the port: what is said before it is done
for good."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import Catalog
from ..commands import (
    Delete,
    sigils_held,
    status_now,
    trained_by,
    undo_brings_back,
)
from ..records import UNNAMED, Character
from ..rules import joined, pawns_in_words
from ..seats import SeenCharacter, Viewer, can_read, seen
from ..store import SagaReads
from .creation import called
from .forms import Act, Asked, FormRequest
from .subject import run_by


def for_good(saga: SagaReads, viewer: Viewer, record_id: str) -> str:
    """How the words before a record is deleted end: whether anything `viewer`
    may do brings it back."""
    with saga.snapshot():
        comes_back = undo_brings_back(saga, record_id)
    if viewer.role == "storyguide" and comes_back:
        return (
            "Only Undo Advance brings them back, and it undoes everything else done "
            "since the date was last moved (see Help)."
        )
    return "This cannot be undone."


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
            ends = for_good(saga, viewer, who.id)
            filii = [
                each
                for each in trained_by(saga, who)
                if each.type == "magus" and can_read(viewer, each)
            ]
            books = _books(len(saga.books(character_id=who.id)))
            played = saga.played_seasons((who.id,))
            requests = _requests(saga, viewer, who)
        says = held or (
            "Their sheet goes with them: description, Abilities, Virtues and Flaws, "
            "Arts, spells, Secrets, notes, Goals and portrait.\n"
            f"{_vis(sum(lot.pawns for lot in who.raw_vis))}"
            f"{_keeping_their_parens(filii, who)}"
            f"{books}"
            f"{_past_seasons(len(played))}"
            f"{requests}"
            "The Diary keeps a line saying they were deleted.\n"
            f"{ends}"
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


def _keeping_their_parens(filii: list[Character], who: Character) -> str:
    """A line on what those `who` trained keep of them; empty for none."""
    if not filii:
        return ""
    names = joined(sorted(each.name or UNNAMED for each in filii))
    keep = "keeps" if len(filii) == 1 else "keep"
    what = "name and House" if who.house else "name"
    return f"{names} {keep} {who.name or UNNAMED}'s {what} as their Parens.\n"


def _vis(pawns: int) -> str:
    if not pawns:
        return ""
    return f"{pawns_in_words(pawns)} of raw vis {'goes' if pawns == 1 else 'go'} too.\n"


def _books(held: int) -> str:
    if not held:
        return ""
    theirs = "Their book is" if held == 1 else f"Their {held} books are"
    return f"{theirs} deleted too. Books they wrote that others hold are kept.\n"


def _past_seasons(played: int) -> str:
    if not played:
        return ""
    theirs = "past season goes" if played == 1 else "past seasons go"
    return f"Their {theirs} from the Seasons page too.\n"


def _requests(saga: SagaReads, viewer: Viewer, who: Character) -> str:
    """A line for what they asked to be taught, and one for what others wait for them
    to answer and `viewer` may read of."""
    asked = len(saga.teaching_requests(student_id=who.id))
    of_them = sum(
        seen(viewer, saga, each.record.id) is not None
        and status_now(saga, each.record) == "waiting"
        for each in saga.teaching_requests(teacher_id=who.id)
    )
    theirs = "teaching request goes" if asked == 1 else "teaching requests go"
    closed = (
        "A request that waits for their answer closes."
        if of_them == 1
        else "Requests that wait for their answer close."
    )
    return (f"Their {theirs} too.\n" if asked else "") + (
        f"{closed}\n" if of_them else ""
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
