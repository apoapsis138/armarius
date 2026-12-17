"""form_spec: a form's values from what the user typed, with no screen
involved (any front-end draws the fields; these rules are shared)."""

from typing import Any

import pytest

from ars_magica_manager import form_spec as fs
from ars_magica_manager.catalog_filters import KIND
from ars_magica_manager.commands import Choose, Form, Picked, PickerKind, bar
from ars_magica_manager.filter_state import filter_values
from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.forms import cast_spell, laboratory, travel
from ars_magica_manager.models import Character, Covenant, Laboratory, Neighbour, Saga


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


def _with_optional_sections() -> list[DialogField]:
    return [
        DialogField("name", "Name", "text", "Keepers"),
        DialogField("culture", "Culture", "text", "", optional=True),
        DialogField("founded", "Year founded", "optint", 1004, optional=True),
        DialogField(
            "tribunals",
            "Favored Tribunals",
            "picker",
            [],
            items=fs.ListEditor(row=str, entry=_choose),
            optional=True,
        ),
        DialogField("hidden", "Hidden", "text", "", optional=True, advanced=True),
    ]


def test_an_optional_field_holding_a_value_opens_added():
    assert fs.opened_sections(_with_optional_sections()) == {"founded"}


def test_an_optional_field_is_shown_only_once_added():
    culture = _with_optional_sections()[1]

    assert not fs.shown(culture, {"culture": ""}, added=set())
    assert fs.shown(culture, {"culture": ""}, added={"culture"})


def test_a_reader_that_tracks_no_sections_shows_optional_fields():
    culture = _with_optional_sections()[1]

    assert fs.shown(culture, {"culture": ""})


def _choose(_value: object) -> None:
    return None


@pytest.mark.parametrize(
    ("kind", "extra"),
    [
        ("select", {"options": [("A", "a")]}),
        ("info", {}),
        ("picker", {}),
        ("picker", {"choose": _choose}),
        ("tiles", {}),
        ("toggle", {}),
        ("roster", {}),
    ],
    ids=[
        "select-no-blank",
        "info",
        "held-picker",
        "picker-no-blank",
        "tiles",
        "toggle",
        "roster",
    ],
)
def test_a_field_that_cannot_be_emptied_cannot_be_optional(
    kind: str, extra: dict[str, Any]
):
    with pytest.raises(ValueError, match="optional"):
        DialogField("k", "K", kind, None, optional=True, **extra)


def test_fields_that_can_be_emptied_may_be_optional():
    blank = {"allow_blank": True}
    cases: tuple[tuple[str, dict[str, Any]], ...] = (
        ("select", {"options": [("A", "a")], **blank}),
        ("check", {}),
        ("picker", {"choose": _choose, **blank}),
        ("area", {}),
        ("optint", {}),
    )
    made = [
        DialogField("k", "K", kind, None, optional=True, **extra)
        for kind, extra in cases
    ]

    assert all(spec.optional for spec in made)


def test_a_field_not_marked_optional_needs_no_adding():
    name = _with_optional_sections()[0]

    assert fs.shown(name, {"name": ""})


def test_the_sections_to_add_are_the_optional_fields_not_yet_added():
    fields = _with_optional_sections()

    addable = fs.addable(fields, {fs.ADVANCED: False}, added={"founded"})

    assert [spec.label for spec in addable] == ["Culture", "Favored Tribunals"]


def test_with_every_section_added_there_is_none_to_add():
    fields = _with_optional_sections()

    added = {"culture", "founded", "tribunals"}

    assert fs.addable(fields, {fs.ADVANCED: False}, added=added) == []


def test_an_optional_field_not_added_is_still_saved_blank():
    typed: dict[str, object] = {"name": "Keepers", "culture": "", "founded": ""}

    values = fs.result(_with_optional_sections()[:3], _reader(typed))

    assert values["culture"] == ""
    assert values["founded"] is None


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
    assert values["name"] == "" and values["count"] == 0
    assert "info" not in values


@pytest.mark.parametrize("raw", ["", "-", "two"])
def test_a_whole_number_being_typed_reads_as_0_and_an_optional_one_as_none(
    raw: str,
) -> None:
    typed: dict[str, object] = {"count": raw, "age": raw, "weight": raw}
    values = fs.current_values(_fields(), _reader(typed))
    assert (values["count"], values["age"], values["weight"]) == (0, None, None)


def test_a_grid_box_being_typed_reads_as_0_and_its_other_boxes_keep_theirs() -> None:
    grid = DialogField("arts", "Arts", "grid", options=[("Cr", "cr"), ("Mu", "mu")])
    typed: dict[str, object] = {"arts": {"cr": "-", "mu": "3"}}
    values = fs.current_values([grid], _reader(typed))
    assert values["arts"] == {"cr": 0, "mu": 3}


def test_save_still_refuses_a_blank_whole_number() -> None:
    with pytest.raises(fs.FieldError, match="Count must be a whole number."):
        fs.result(_fields(), _reader({"name": "Ash", "count": ""}))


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


def test_forms_have_no_dropdowns_over_fifteen_options():
    caster = Character(id="caster", name="Caster", type="magus")
    saga = Saga(
        id="saga",
        name="Saga",
        characters=[
            caster,
            *(
                Character(id=f"grog-{i}", name=f"Grog {i}", type="grog")
                for i in range(16)
            ),
        ],
        covenants=[Covenant(id="c", name="The covenant", saga_id="saga")],
        neighbours=[
            Neighbour(f"town-{i}", f"Town {i}", kind="town") for i in range(16)
        ],
    )
    feature = laboratory.feature_ops(saga, Laboratory("lab", None, "Lab")).add
    assert feature is not None
    forms = [cast_spell.cast_form(saga, caster), feature(), travel.travel(saga)]
    too_long = []
    for form in forms:
        assert isinstance(form, Form)
        for spec in form.dialog_fields():
            if spec.kind == "select":
                options, _ = fs.select_choices(spec)
                size = len(options) + spec.allow_blank
                if size > 15:
                    too_long.append(f"{form.title} / {spec.label}: {size}")
    assert not too_long


def test_a_long_cast_target_list_filters_by_character_kind():
    caster = Character("caster", "Caster", "magus")
    saga = Saga(
        "s",
        "Saga",
        characters=[
            caster,
            *(Character(f"grog-{i}", f"Grog {i}", "grog") for i in range(16)),
        ],
    )
    target = next(
        spec
        for spec in cast_spell.cast_form(saga, caster).dialog_fields()
        if spec.key == "target"
    )
    step = fs.first_choice(target, target.value, {})
    choices = step.choices()
    assert [facet.name for facet in bar(step, choices)] == [KIND]
    assert filter_values(choices, KIND) == ["Magi", "Grogs"]


def test_fifteen_options_stay_a_dropdown_and_a_sixteenth_opens_a_picker():
    options = fs.pairs(f"Option {i}" for i in range(15))
    form = Form(
        "Edit",
        lambda: [DialogField("option", "Option", "select", options=options)],
        lambda values: values,
    )
    assert form.dialog_fields()[0].kind == "select"

    options.append(("Sixteenth", "16"))
    [spec] = form.dialog_fields()
    assert spec.kind == "picker"
    assert spec.value is None
    assert fs.picker_value(spec, spec.value) == "Option 0"
    step = fs.first_choice(spec, spec.value, {})
    assert isinstance(step, Choose)
    assert step.kind is PickerKind.RECORD
    assert [(choice.label, choice.value) for choice in step.choices()] == options
    assert step.apply("16") == Picked("16")
    assert fs.first_choice(spec, "16", {}).apply("16") is None


def test_long_select_keeps_blank_and_unlisted_values():
    options = fs.pairs(f"Option {i}" for i in range(15))

    def form_with(stored: str | None) -> Form:
        return Form(
            "Edit",
            lambda: [
                DialogField(
                    "option",
                    "Option",
                    "select",
                    stored,
                    options=options,
                    allow_blank=True,
                    placeholder="No option",
                )
            ],
            lambda values: values,
        )

    [blank] = form_with(None).dialog_fields()
    assert blank.kind == "picker"
    assert blank.value is None
    assert blank.allow_blank and blank.placeholder == "No option"

    [legacy] = form_with("Old option").dialog_fields()
    assert legacy.value == "Old option"
    assert legacy.display is not None
    assert legacy.display(legacy.value) == "Old option (not in the list)"
    step = fs.first_choice(legacy, legacy.value, {})
    assert step.choices()[-1].value == "Old option"
