"""The corrected magi offer, in two steps. First a question: convert
every old copy (corrected_magi.replace), Pick who to convert, Don't ask
again (corrected_magi.decline), or Cancel, which leaves the saga as it is
to be asked again when it next opens. Pick opens a form listing the old
copies under the book each came from, each book with Select all, none
ticked; Convert selected converts the ticked ones."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .. import corrected_magi
from ..commands import Answer, Confirm, Form, Then, notes
from ..corrected_magi import Corrected
from ..form_spec import DialogField
from ..markup import escape
from ..models import Saga

TITLE = "Newer versions of the NPCs in your saga pack"
#: A magus's tick is keyed by this and the magus's id.
MAGUS_KEY = "magus-"
#: A book's Select all is keyed by this and the book's place in the list.
SELECT_KEY = "select-"
WARNING = (
    "These magi, companions and grogs have new versions in your content "
    "packs, built and validated by the rules.\n\n"
    "Converting a character replaces your saga's copy with the new version. "
    "These won't carry over from your copy: seasons played, XP spent, "
    "Warping, items, your own edits.\n\n"
    "Your old copy is kept as “Name (before correction)” and becomes "
    "unassigned.\n\n"
    "You can't undo a conversion."
)


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _books(offered: Sequence[Corrected]) -> dict[str, list[Corrected]]:
    books: dict[str, list[Corrected]] = {}
    for corrected in offered:
        books.setdefault(corrected.book, []).append(corrected)
    return books


def _fields(offered: Sequence[Corrected]) -> list[DialogField]:
    fields: list[DialogField] = []
    for place, (book, magi) in enumerate(_books(offered).items()):
        keys = [MAGUS_KEY + o.character.id for o in magi]
        select = SELECT_KEY + str(place)
        fields.append(DialogField(f"book-{place}", "", "info", f"[b]{escape(book)}[/]"))
        fields.append(
            DialogField(
                select,
                "[b]Select all[/]",
                "check",
                False,
                fills=lambda values, select=select, keys=keys: dict.fromkeys(
                    keys, bool(values.get(select))
                ),
            )
        )
        fields.extend(
            DialogField(key, o.character.name, "check", False)
            for key, o in zip(keys, magi, strict=True)
        )
    return fields


def _ticked(offered: Sequence[Corrected], values: dict[str, Any]) -> list[Corrected]:
    return [o for o in offered if values.get(MAGUS_KEY + o.character.id)]


def _convert(saga: Saga, chosen: Sequence[Corrected]) -> Then:
    """Convert `chosen`, then ask whether to keep the old copies."""
    old = corrected_magi.replace(saga, chosen)
    count = _plural(len(old), "old copy").replace("copys", "copies")
    converted = f"Converted {_plural(len(chosen), 'NPC')}."

    def delete() -> list[str]:
        corrected_magi.drop(saga, old)
        return notes(f"{converted} Deleted the {count}.")

    def keep() -> list[str]:
        return notes(f"{converted} Kept the {count} under Unassigned Characters.")

    them = "it" if len(old) == 1 else "them"
    return Then(
        Confirm(
            f"Keep the {count}? {'It is' if len(old) == 1 else 'They are'} kept "
            f"as “Name (before correction)”, unassigned. You can delete {them} "
            "now, or keep them to compare.",
            delete,
            yes_label=f"Delete {them}",
            title=TITLE,
            others=(Answer(f"Keep {them}", keep, safe=True),),
            default=f"Keep {them}",
        )
    )


def pick_form(saga: Saga, offered: Sequence[Corrected]) -> Form:
    """The second step: tick which of `offered` to convert."""

    def live(values: dict[str, Any]) -> str:
        return (
            f"{len(_ticked(offered, values))} of {len(offered)} will be "
            "converted. The rest keep the copy you have."
        )

    def apply(values: dict[str, Any]) -> Then | list[str]:
        chosen = _ticked(offered, values)
        return _convert(saga, chosen) if chosen else []

    return Form(
        TITLE,
        lambda: _fields(offered),
        apply,
        live=live,
        save_label="Convert selected",
        cancel_label="Not now",
        help_id="import-pack",
    )


def offer(saga: Saga, offered: Sequence[Corrected]) -> Confirm:
    """The offer for `saga`'s `offered` copies (corrected_magi.offered)."""

    def convert_all() -> Then:
        return _convert(saga, offered)

    def dont_ask() -> list[str]:
        corrected_magi.decline(saga)
        return []

    one = len(offered) == 1
    count = "There is 1 NPC" if one else f"There are {len(offered)} NPCs"
    question = (
        f"{WARNING}\n\n{count} from "
        f"{_plural(len(_books(offered)), 'book')} that {'isn' if one else 'aren'}'t current. "
        "Do you want to convert all, or pick who to convert?"
    )
    return Confirm(
        question,
        convert_all,
        yes_label="Convert all",
        title=TITLE,
        others=(
            Answer("Don't ask again", dont_ask, safe=True),
            Answer("Pick who to convert", lambda: pick_form(saga, offered)),
        ),
    )
