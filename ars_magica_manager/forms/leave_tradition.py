"""Leaving a tradition: a tick for each Virtue and Flaw it gave that the
character holds, ticked unless the tradition only suggested it, and the
ticked ones come off the sheet.
Choose a tradition (worksheet) and the Traditions form (sheet) both
leave through it, before the new traditions are joined.

What to take back is worked out from the catalog
(creation_tradition.leave_list), so nothing new is saved.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .. import catalog
from ..commands import Form, notes
from ..form_spec import DialogField
from ..markup import escape
from ..models import Character
from ..rules import creation_tradition as ct

#: A leave list's tick for a Virtue or Flaw is keyed by this and its id.
LEAVE_KEY = "leave-"


def _names(tradition_ids: list[str]) -> str:
    by_id = catalog.load_tradition_catalog_by_id()
    found = [by_id[i].name if i in by_id else i for i in tradition_ids]
    return f"{', '.join(found[:-1])} and {found[-1]}" if len(found) > 1 else found[0]


def leave_fields(
    character: Character, left: list[str], kept: list[str]
) -> list[DialogField]:
    """The leave list: a line naming what is left, then a tick for each
    Virtue and Flaw leaving offers to take back, ticked unless the
    tradition only suggested it."""
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    held = {vf.vf_id: vf for vf in character.virtues_flaws}
    suggested = ct.only_suggested(character, left)
    return [
        DialogField(
            "intro",
            "",
            "info",
            f"Leaving {escape(_names(left))}. "
            "Select which Virtues/Flaws are removed (if any)",
        ),
        *(
            DialogField(
                LEAVE_KEY + vf_id,
                catalog.describe_virtue_flaw(held[vf_id], by_id),
                "check",
                vf_id not in suggested,
            )
            for vf_id in ct.leave_list(character, left, kept)
        ),
    ]


def _remove(character: Character, values: dict[str, Any]) -> list[str]:
    """Take one instance of each ticked Virtue or Flaw off the sheet; the
    names taken."""
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    removed: list[str] = []
    for key, ticked in values.items():
        if not (key.startswith(LEAVE_KEY) and ticked):
            continue
        vf_id = key.removeprefix(LEAVE_KEY)
        found = [i for i, vf in enumerate(character.virtues_flaws) if vf.vf_id == vf_id]
        if found:
            vf = character.virtues_flaws.pop(found[-1])
            removed.append(catalog.describe_virtue_flaw(vf, by_id))
    return removed


def leave_then(
    character: Character, chosen: list[str], change: Callable[[], list[str]]
) -> Form | list[str]:
    """Leave the character's traditions not in `chosen`, then `change`
    (which sets the traditions and joins any new one, returning its
    notes): through the leave list when leaving has anything to take back,
    at once otherwise. Cancelling the list changes nothing."""
    left = [i for i in character.traditions if i not in chosen]
    if not ct.leave_list(character, left, chosen):
        return change()

    def apply(values: dict[str, Any]) -> list[str]:
        removed = _remove(character, values)
        told = change()
        return notes(
            f"Removed: {', '.join(escape(r) for r in removed)}." if removed else "",
            *told,
        )

    return Form(
        f"Leave {escape(_names(left))}",
        lambda: leave_fields(character, left, chosen),
        apply,
        save_label="Leave",
        help_id="tradition-chapter",
    )
