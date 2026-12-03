"""Who takes part in an Aegis of the Hearth: one list, for Cast a Ritual's
"Who takes part" and Edit Aegis's Participants. Any of the saga's
characters, with filters beside Kind: Covenant, starting on the covenant
the Aegis protects, and In this Scene, offered while a Scene plays and not
where who is present isn't known (a player's copy of the saga).

Rules: anyone who takes part in the ritual is a native of the Aegis, and
entirely mundane people can; at most covenants only the magi do (SOURCE).
So the filters only narrow the list: nobody is barred.

Pattern: table-driven, more facets on the record picker."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .. import scene_aura
from ..catalog_filters import KIND, Facet, Tick
from ..commands import Choice, Choose, Picked, PickerKind
from ..form_spec import ListEditor
from ..markup import escape
from ..models import Character, Saga
from ..references import kind_word
from .travel import traveller_name

SOURCE = "Ars Magica Definitive Edition, Aegis of the Hearth, p. 371"

#: The filter on each character's covenant.
COVENANT = "Covenant"
#: The filter on who is present in the Scene playing.
IN_SCENE = "In this Scene"
#: An In this Scene facet's value for one present ("" for one who isn't).
PRESENT = "present"


def _choice(saga: Saga, character: Character, present: set[str] | None) -> Choice:
    covenant = saga.covenant(character.covenant_id or "")
    here = PRESENT if present is not None and character.id in present else ""
    return Choice(
        escape(character.name),
        character.id,
        facets=(
            (KIND, kind_word(character)),
            (COVENANT, covenant.id if covenant is not None else ""),
            (IN_SCENE, here),
        ),
        facet_labels=((COVENANT, covenant.id, covenant.name),)
        if covenant is not None
        else (),
    )


def _in_scene_starts_on(saga: Saga, present: set[str], covenant: str | None) -> bool:
    """In this Scene starts ticked only when it would list someone: one
    present, of the covenant the list starts on if it names one."""
    return any(
        c.id in present and (not covenant or c.covenant_id == covenant)
        for c in saga.characters
        if c.name
    )


def participant_list(
    saga: Saga,
    title: str,
    *,
    picker: str,
    covenant_of: Callable[[dict[str, Any]], str | None],
) -> ListEditor:
    """The list of those who take part, each by name. Its chooser, given
    the form's values, starts its Covenant filter on `covenant_of(values)`
    (on any when that names none, whatever an earlier picker remembered),
    and In this Scene on while a Scene plays and someone it would list is
    present."""

    def choose(_current: Any, values: dict[str, Any]) -> Choose:
        present = scene_aura.present_now(saga)
        covenant = covenant_of(values) or None
        starts_on: dict[str, Any] = {COVENANT: covenant}
        filters: tuple[str | Facet | Tick, ...] = (
            KIND,
            Facet(COVENANT, alphabetical=True),
        )
        if present is not None:
            filters = (*filters, Tick(IN_SCENE))
            starts_on[IN_SCENE] = _in_scene_starts_on(saga, present, covenant)
        return Choose(
            title,
            lambda: [
                _choice(saga, c, present)
                for c in sorted(saga.characters, key=lambda c: c.name)
                if c.name
            ],
            Picked,
            empty="The saga has no characters.",
            kind=PickerKind.RECORD,
            picker=picker,
            filters=filters,
            starts_on=starts_on,
        )

    return ListEditor(
        traveller_name(saga),
        lambda item: choose(item, {}),
        title,
        entry_given_values=choose,
    )
