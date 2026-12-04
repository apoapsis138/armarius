"""form_spec: a form's values from what the user typed, with no screen
involved (any front-end draws the fields; these rules are shared)."""

import pytest

from ars_magica_manager import form_spec as fs
from ars_magica_manager.form_spec import DialogField


def _fields() -> list[DialogField]:
    return [
        DialogField("info", "Info", "info", "read only"),
        DialogField("name", "Name", "text", required=True),
        DialogField("count", "Count", "int"),
        DialogField("age", "Age", "optint"),
        DialogField("weight", "Weight", "optfloat"),
        DialogField(
            "note", "Note", "text", show_if=lambda values: values.get("count") == 2
        ),
    ]


def _reader(typed: dict[str, object]):
    return lambda spec: typed.get(spec.key, "")


def _with_an_advanced_row() -> list[DialogField]:
    return [
        DialogField("name", "Name", "text"),
        DialogField("note", "Note", "text", advanced=True),
    ]


def test_a_form_with_an_advanced_row_is_led_by_the_advanced_toggle():
    fields = fs.with_advanced(_with_an_advanced_row(), "a-form")

    toggle = fields[0]
    assert (toggle.key, toggle.label, toggle.kind) == (
        fs.ADVANCED,
        "Advanced",
        "toggle",
    )
    assert toggle.value is False
    assert [f.key for f in fields[1:]] == ["name", "note"]


def test_a_form_with_no_advanced_row_has_no_toggle():
    plain = [DialogField("name", "Name", "text")]

    assert fs.with_advanced(plain, "a-form") == plain


def test_an_advanced_row_shows_and_counts_only_with_advanced_on():
    note = _with_an_advanced_row()[1]
    typed: dict[str, object] = {"name": "Ash", "note": "x"}

    assert not fs.shown(note, {fs.ADVANCED: False})
    assert fs.shown(note, {fs.ADVANCED: True})
    assert "note" not in fs.result(_with_an_advanced_row(), _reader(typed))


def test_each_form_remembers_its_own_advanced_choice():
    toggle = fs.with_advanced(_with_an_advanced_row(), "one-form")[0]
    assert toggle.on_change is not None

    toggle.on_change(True)

    assert fs.with_advanced(_with_an_advanced_row(), "one-form")[0].value is True
    assert fs.with_advanced(_with_an_advanced_row(), "another-form")[0].value is False


def test_result_parses_numbers_and_leaves_out_info_and_hidden_fields():
    typed = {"name": "Ash", "count": "3", "age": "", "weight": "1.5", "note": "x"}
    assert fs.result(_fields(), _reader(typed)) == {
        "name": "Ash",
        "count": 3,
        "age": None,
        "weight": 1.5,
    }


def test_a_field_shown_by_another_is_returned():
    typed = {"name": "Ash", "count": "2", "note": "x"}
    assert fs.result(_fields(), _reader(typed))["note"] == "x"


@pytest.mark.parametrize(
    ("typed", "message"),
    [
        ({"name": "", "count": "1"}, "Name is required."),
        ({"name": "Ash", "count": "lots"}, "Count must be a whole number."),
        ({"name": "Ash", "count": "1", "weight": "heavy"}, "Weight must be a number."),
    ],
)
def test_result_names_the_first_problem(typed, message):
    with pytest.raises(fs.FieldError, match=message):
        fs.result(_fields(), _reader(typed))


def test_current_values_are_lenient():
    typed = {"name": "", "count": "lots"}
    values = fs.current_values(_fields(), _reader(typed))
    assert values["name"] == "" and values["count"] is None
    assert "info" not in values


def test_select_keeps_a_stored_value_the_list_no_longer_offers():
    spec = DialogField(
        "house", "House", "select", "Diedne", options=[("Tytalus", "Tytalus")]
    )
    options, chosen = fs.select_choices(spec)
    assert options[-1] == ("Diedne (not in the list)", "Diedne")
    assert chosen == "Diedne"


@pytest.mark.parametrize(("allow_blank", "chosen"), [(True, None), (False, "a")])
def test_select_without_a_value_is_blank_or_first(allow_blank, chosen):
    spec = DialogField(
        "x",
        "X",
        "select",
        None,
        options=[("A", "a"), ("B", "b")],
        allow_blank=allow_blank,
    )
    assert fs.select_choices(spec)[1] == chosen
