"""A form with some of its fields settled before it opens: they aren't
shown, and every part of the form that reads the values (apply, validate,
live, the live title, a field's show_if, fills, chooser and list entry,
the picture and the preview) sees them all the same. Cast from a Known
Spells row settles the caster and the spell, so only what's left to
decide shows."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping
from typing import Any

from ..commands import Form
from ..form_spec import DialogField, ListEditor

Values = dict[str, Any]


def settled(form: Form, fixed: Mapping[str, Any]) -> Form:
    """`form` with the fields `fixed` names left out and their values
    `fixed`'s."""
    given = dict(fixed)

    def seen(values: Values) -> Values:
        return {**values, **given}

    def seeing(call: Callable[[Values], Any] | None) -> Callable[[Values], Any] | None:
        return None if call is None else lambda values: call(seen(values))

    def fills(
        call: Callable[[Values], Values] | None,
    ) -> Callable[[Values], Values] | None:
        if call is None:
            return None
        return lambda values: {
            key: value for key, value in call(seen(values)).items() if key not in given
        }

    def choose(field: DialogField) -> Callable[..., Any] | None:
        call = field.choose
        if call is None or not field.choose_with_values:
            return call
        return lambda current, values: call(current, seen(values))

    def items(field: DialogField) -> ListEditor | None:
        editor = field.items
        if editor is None or editor.entry_given_values is None:
            return editor
        entry = editor.entry_given_values
        return dataclasses.replace(
            editor,
            entry=lambda item: entry(item, seen({})),
            entry_given_values=lambda item, values: entry(item, seen(values)),
        )

    def fields() -> list[DialogField]:
        return [
            dataclasses.replace(
                field,
                show_if=seeing(field.show_if),
                fills=fills(field.fills),
                choose=choose(field),
                items=items(field),
            )
            for field in form.fields()
            if field.key not in given
        ]

    return dataclasses.replace(
        form,
        fields=fields,
        apply=lambda values: form.apply(seen(values)),
        validate=seeing(form.validate),
        live=seeing(form.live),
        live_title=seeing(form.live_title),
        picture=seeing(form.picture),
        preview=seeing(form.preview),
    )
