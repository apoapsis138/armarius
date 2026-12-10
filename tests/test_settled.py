"""A form with fields settled before it opens: they aren't shown, and what
reads the values still sees them."""

from __future__ import annotations

from typing import Any

from ars_magica_manager.commands import Form
from ars_magica_manager.form_spec import (
    DialogField,
    ListEditor,
    first_choice,
    list_entry,
)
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


def test_a_list_entry_that_reads_the_values_sees_the_settled_ones():
    seen: list[dict[str, Any]] = []

    def entry(item: Any, values: dict[str, Any]) -> Any:
        seen.append(values)
        return item

    form = settled(
        Form(
            "Study",
            lambda: [
                DialogField("art", "Art", "text", "Ignem"),
                DialogField(
                    "helpers",
                    "Helpers",
                    "picker",
                    [],
                    items=ListEditor(
                        str,
                        lambda item: entry(item, {}),
                        entry_given_values=entry,
                    ),
                ),
            ],
            lambda _values: None,
        ),
        {"art": "Creo"},
    )
    (helpers,) = form.fields()
    assert helpers.items is not None
    list_entry(helpers.items, None, {"helpers": []})
    assert seen == [{"helpers": [], "art": "Creo"}]


def test_a_settled_field_is_not_shown():
    form = settled(_form([]), {"art": "Creo"})
    assert [f.key for f in form.fields()] == ["insight"]


def test_a_live_title_sees_the_settled_values():
    form = settled(
        Form(
            "Study",
            lambda: [DialogField("art", "Art", "text", "Ignem")],
            lambda _values: None,
            live_title=lambda values: f"Study {values['art']}",
        ),
        {"art": "Creo"},
    )
    assert form.live_title is not None and form.live_title({}) == "Study Creo"


def test_a_chooser_that_reads_the_values_sees_the_settled_ones():
    seen: list[dict[str, Any]] = []
    form = settled(_form(seen), {"art": "Creo"})
    (insight,) = form.fields()
    first_choice(insight, "", {"insight": ""})
    assert seen == [{"insight": "", "art": "Creo"}]
