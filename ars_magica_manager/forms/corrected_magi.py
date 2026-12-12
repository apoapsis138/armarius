"""The corrected magi offer, as a form: the saga's old copies under the
book each came from, a tick for each (none ticked), and Don't ask again.
Replace ticked swaps the ticked ones (corrected_magi.replace); Don't ask
again alone only answers the offer; Not now leaves the saga as it is, to
be asked again when it next opens."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .. import corrected_magi
from ..commands import Form, notes
from ..corrected_magi import Corrected
from ..form_spec import DialogField
from ..markup import escape
from ..models import Saga

TITLE = "Corrected magi from your content packs"
#: A magus's tick is keyed by this and the magus's id.
MAGUS_KEY = "magus-"
DONT_ASK = "dont-ask"
WARNING = (
    "These magi came from content packs that now build them by the "
    "creation rules. Replacing one swaps your saga's copy for the corrected "
    "magus: seasons played, XP spent, Warping, items and your own edits on "
    "that copy are not carried over. The old copy is kept, out of the "
    "covenant, as “Name (before correction)”. Replacing can't be undone."
)


def _fields(offered: Sequence[Corrected]) -> list[DialogField]:
    fields = [DialogField("warning", "", "info", WARNING)]
    book = None
    for corrected in offered:
        if corrected.book != book:
            book = corrected.book
            fields.append(
                DialogField(f"book-{len(fields)}", "", "info", f"[b]{escape(book)}[/]")
            )
        character = corrected.character
        fields.append(
            DialogField(MAGUS_KEY + character.id, character.name, "check", False)
        )
    fields.append(
        DialogField(DONT_ASK, "Don't ask again for this saga", "check", False)
    )
    return fields


def _ticked(offered: Sequence[Corrected], values: dict[str, Any]) -> list[Corrected]:
    return [o for o in offered if values.get(MAGUS_KEY + o.character.id)]


def offer_form(saga: Saga, offered: Sequence[Corrected]) -> Form:
    """The offer for `saga`'s `offered` copies (corrected_magi.offered)."""

    def live(values: dict[str, Any]) -> str:
        return (
            f"{len(_ticked(offered, values))} of {len(offered)} will be replaced. "
            "The rest keep the copy you have."
        )

    def apply(values: dict[str, Any]) -> list[str]:
        chosen = _ticked(offered, values)
        if chosen:
            corrected_magi.replace(saga, chosen)
        elif values.get(DONT_ASK):
            corrected_magi.decline(saga)
        return notes(
            f"Replaced {', '.join(escape(o.character.name) for o in chosen)}."
            if chosen
            else ""
        )

    return Form(
        TITLE,
        lambda: _fields(offered),
        apply,
        live=live,
        save_label="Replace ticked",
        cancel_label="Not now",
        help_id="import-pack",
    )
