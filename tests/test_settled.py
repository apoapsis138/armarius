"""A form with fields settled before it opens: they aren't shown, and what
reads the values still sees them."""

from __future__ import annotations

from typing import Any

from ars_magica_manager.commands import Form
from ars_magica_manager.form_spec import DialogField, first_choice
from ars_magica_manager.forms.settled import settled


def _form(seen: list[dict[str, Any]]) -> Form:
    def choose(current: Any, values: dict[str, Any]) -> Any:
        seen.append(values)
        return current

    return Form(
        "Study",
        lambda: [
            DialogField("art", "Art", "text", "Ignem"),
            DialogField(
                "insight",
                "Insight",
                "picker",
                "",
                choose=choose,
                choose_with_values=True,
            ),
        ],
        lambda _values: None,
    )


def test_a_settled_field_is_not_shown():
    form = settled(_form([]), {"art": "Creo"})
    assert [f.key for f in form.fields()] == ["insight"]


def test_a_chooser_that_reads_the_values_sees_the_settled_ones():
    seen: list[dict[str, Any]] = []
    form = settled(_form(seen), {"art": "Creo"})
    (insight,) = form.fields()
    first_choice(insight, "", {"insight": ""})
    assert seen == [{"insight": "", "art": "Creo"}]
