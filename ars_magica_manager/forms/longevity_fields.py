"""The fields that say how a Longevity Ritual is paid: the Vis select,
which pays whatever the rest doesn't, and the "Also paid in" list of
other Arts' pawns (rules.longevity_payment). The Lab Work form and the
form that performs a ritual again both use them."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from ..arts import Art, is_art
from ..commands import Form, picked
from ..form_spec import DialogField, ListEditor
from ..markup import plural
from ..models import Saga
from ..rules import longevity_payment

#: One entry of the list: an Art and its pawns.
Entry = tuple[str, int]


def _arts(saga: Saga) -> list[tuple[str, str]]:
    return [(art, art) for art in longevity_payment.vis_arts(saga)]


def vis_field(
    saga: Saga,
    key: str,
    value: str,
    show_if: Callable[[dict[str, Any]], bool] | None = None,
) -> DialogField:
    """The Vis select: the Art that pays the rest."""
    arts = longevity_payment.vis_arts(saga)
    return DialogField(
        key,
        "Vis",
        "select",
        value if value in arts else "Creo",
        options=_arts(saga),
        show_if=show_if,
        hint="Pays whatever the other vis below doesn't.",
    )


def row(entry: Entry) -> str:
    art, pawns = entry
    return f"{plural(pawns, 'pawn')} of {art}"


def entry_form(saga: Saga, entry: Entry | None) -> Form:
    """Adding or changing one Art's pawns."""
    art, pawns = entry if entry is not None else ("Vim", 1)

    def fields() -> list[DialogField]:
        return [
            DialogField("art", "Vis", "select", art, options=_arts(saga)),
            DialogField("pawns", "Pawns", "int", pawns),
        ]

    def problem(values: dict[str, Any]) -> str | None:
        return "Pawns must be at least 1." if (values.get("pawns") or 0) < 1 else None

    return Form(
        "Also paid in",
        fields,
        picked(lambda values: (values["art"], values["pawns"])),
        validate=problem,
        save_label="Add" if entry is None else "Save",
    )


def mix_field(
    saga: Saga,
    mix: Mapping[Art, int],
    show_if: Callable[[dict[str, Any]], bool] | None = None,
) -> DialogField:
    """The "Also paid in" list: pawns of Arts besides the Vis select's."""
    return DialogField(
        "vis_mix",
        "Also paid in",
        "picker",
        [(art, n) for art, n in mix.items()],
        display=lambda chosen: "; ".join(row(e) for e in chosen) or "(none)",
        items=ListEditor(row, lambda e: entry_form(saga, e), "Also paid in"),
        show_if=show_if,
        hint="Creo, Corpus or Vim, or with the saga setting on, troupe-approved "
        "substitutes (DE p. 261).",
    )


def mix_of(value: Any) -> dict[Art, int]:
    """The list's entries as Art -> pawns (an Art twice is added up)."""
    mix: dict[Art, int] = {}
    for art, pawns in value or []:
        if is_art(art):
            mix[art] = mix.get(art, 0) + pawns
    return mix
