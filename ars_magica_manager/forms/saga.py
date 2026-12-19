"""Managing the sagas themselves, as the core's command steps
(commands.py), for the list of sagas the desktop opens on: a new saga,
deleting one, and the folder the saves are kept in.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import (
    crash_log,
    creation,
    hosting,
    packs,
    paths,
    saved_settings,
    storage,
    tutorials,
)
from ..commands import ALTERNATIVE, Confirm, Form, Picked, notes
from ..form_spec import DialogField
from ..markup import escape
from ..models import Saga
from . import creation as creation_forms


def create_saga(values: dict[str, Any]) -> Saga:
    """The saga the Create a New Saga form describes, started from its
    pack if it names one, and saved."""
    saga = creation.new_saga(
        values["name"],
        values["storyguide"],
        values["description"],
        values["year"],
        values["season"],
    )
    saved_settings.load(saga)
    if values.get("pack"):
        packs.start_from(saga, Path(values["pack"]), packs.start_choices(values))
    storage.save_saga(saga)
    return saga


@dataclass(frozen=True)
class MadeSaga:
    """What Create a New Saga ends with: the new saga's id, and whether
    it was Set up rather than Started."""

    saga_id: str
    set_up: bool


def new_saga_form() -> Form:
    """Create a New Saga: its name, storyguide, starting date and
    premise, and the pack it starts from, if any. Start and Set up both
    save it at once, ending with a MadeSaga."""

    def apply(values: dict[str, Any]) -> Picked:
        made = create_saga(values)
        return Picked(MadeSaga(made.id, bool(values.get(ALTERNATIVE))))

    return Form(
        "Create a New Saga",
        lambda: creation_forms.saga_fields(None),
        apply,
        save_label="Start",
        alternative="Set up",
    )


def tutorial_form() -> Form:
    """Start a Tutorial: one of the walkthrough guides' starting sagas,
    copied in as a saga of the user's own; ends with its id."""
    found = {str(t.number): t for t in tutorials.listed()}

    def fields() -> list[DialogField]:
        first = next(iter(found), "")
        return [
            DialogField(
                "tutorial",
                "Tutorial",
                "select",
                first,
                [(t.label, key) for key, t in found.items()],
                required=True,
            )
        ]

    def live(values: dict[str, Any]) -> str:
        chosen = found.get(str(values.get("tutorial") or ""))
        if chosen is None:
            return ""
        return (
            f"A fresh copy of {escape(chosen.title)} joins your sagas, at the "
            f"point where guide {chosen.number} of The Walkthroughs begins. "
            "Start it again any time for a clean copy. The guides are the "
            f"book {escape(tutorials.GUIDE_BOOK.name)}, in the app's "
            "data/tutorials folder."
        )

    def apply(values: dict[str, Any]) -> Picked:
        return Picked(tutorials.start(found[str(values["tutorial"])]).id)

    return Form(
        "Start a Tutorial",
        fields,
        apply,
        live=live,
        save_label="Start",
        help_id="guide-tutorials",
    )


def delete_saga(saga_id: str, name: str) -> Confirm:
    """Delete a saga's file, after a question that says it is for good."""
    return Confirm(
        f"Delete the saga {escape(name)}?\n\n"
        "Everything in it (covenants, characters, laboratories, library) is "
        "deleted for good. This cannot be undone.",
        lambda: storage.delete_saga(saga_id),
        yes_label="Delete",
    )


def save_folder_problem(folder: Path | None, current: Path) -> str | None:
    """Why `folder` can't be the save folder, or None."""
    if folder is None:
        return "Choose a folder."
    if folder.resolve() == current.resolve():
        return "That is already the save folder."
    if not paths.writable(folder):
        return (
            f"The app can't save in {escape(str(folder))}: a system setting "
            "or the folder's permissions stop it. Choose another folder."
        )
    return None


def _about_crash_log(note: str) -> bool:
    """Whether a note of paths.move_user_data() is about the crash log."""
    return any(
        note == f"{verb} {paths.CRASH_LOG}"
        or note.startswith(f"{verb} {paths.CRASH_LOG}:")
        for verb in ("Moved", "Left", "Couldn't move")
    )


def use_save_folder(old: Path, folder: Path, move: bool) -> list[str]:
    """Keep the saves in `folder` from now on, moving them there from
    `old` if `move`: what it did, as notes. The folder is remembered
    before anything moves, so a folder that can't be remembered strands
    nothing. The crash log moves too, unsaid: it isn't one of the saves."""
    with crash_log.paused():
        paths.remember_data_dir(folder)
        moved_notes = paths.move_user_data(old, folder) if move else []
    moved_notes = [note for note in moved_notes if not _about_crash_log(note)]
    moved = sum(1 for note in moved_notes if note.startswith("Moved"))
    left = [note for note in moved_notes if not note.startswith("Moved")]
    return notes(
        f"The saves are kept in {escape(str(folder))}.",
        f"Moved {moved} file(s)." if move else "Nothing moved.",
        *(escape(note) for note in left),
    )


def save_folder_form(current: Path, folder: Path) -> Form:
    """Change save folder, once the new `folder` is chosen (in the
    desktop's own folder window): whether to move the saves there."""
    return Form(
        "Change save folder",
        lambda: [
            DialogField(
                "now",
                "Now",
                "info",
                f"{current} ({paths.source_text()})",
            ),
            DialogField("new", "New folder", "info", str(folder)),
            DialogField(
                "move",
                "Move the saves there",
                "check",
                True,
                hint="The sagas with their backups and Chronicles, exports, "
                "pictures, settings and Remote seats; a file already in the "
                "new folder is never overwritten.",
            ),
        ],
        lambda values: use_save_folder(current, folder, bool(values["move"])),
        validate=lambda _values: save_folder_problem(folder, current),
        save_label="Use this folder",
    )


def save_folder_refused() -> str | None:
    """Why the save folder can't be changed in the app (it is set by the
    environment), or None."""
    if paths.source() == "env":
        return (
            f"The save folder is set by {paths.env_var()}: unset it to choose one here."
        )
    if hosting.HOST.running:
        # The host reads and writes the saga and its Remote seat files in
        # the folder it started with. Only a host this copy of the app
        # started is known here, as for Host for Players itself.
        return "The saga is hosted for players: Stop Hosting first."
    return None
