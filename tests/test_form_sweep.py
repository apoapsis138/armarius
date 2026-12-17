"""The guard that reruns every form a test builds with its fields emptied
(form_sweep.py)."""

from pathlib import Path
from typing import Any

import form_sweep
import pytest

from ars_magica_manager.commands import Form
from ars_magica_manager.form_spec import DialogField

pytestmark = pytest.mark.forms_not_swept


def _ignore(values: dict[str, Any]) -> None:
    return None


def _adds_level(values: dict[str, Any]) -> str:
    level = values["level"]
    bonus = values["bonus"]
    total = level + (bonus if bonus is not None else 0)
    return f"Total {total}"


def _level_form(live: Any = _adds_level) -> Form:
    return Form(
        "Planted",
        lambda: [
            DialogField("level", "Level", "int", 5),
            DialogField("bonus", "Bonus", "optint", 2),
            DialogField("name", "Name", "text", "Ash"),
        ],
        _ignore,
        live=live,
    )


def test_a_live_line_that_adds_an_emptied_optional_number_is_named() -> None:
    def adds_bonus(values: dict[str, Any]) -> str:
        return f"Total {values['level'] + values['bonus']}"

    problems = form_sweep.sweep(_level_form(adds_bonus))
    assert len(problems) == 2
    assert problems[0].startswith("'Planted' with Bonus emptied, live line: TypeError")
    assert problems[1].startswith(
        "'Planted' with every field emptied, live line: TypeError"
    )


def test_a_live_line_that_survives_every_emptied_field_passes() -> None:
    assert form_sweep.sweep(_level_form()) == []


def test_a_fill_that_divides_by_an_emptied_number_is_named() -> None:
    def per_level(values: dict[str, Any]) -> dict[str, Any]:
        return {"bonus": 10 // values["level"]}

    form = Form(
        "Filled",
        lambda: [DialogField("level", "Level", "int", 5, fills=per_level)],
        _ignore,
    )
    problems = form_sweep.sweep(form)
    assert problems and problems[0].startswith(
        "'Filled' with Level emptied, Level's fills: ZeroDivisionError"
    )


def _first_words(problems: list[str]) -> list[str]:
    return [line.split(":")[0] for line in problems]


def test_an_unticked_box_and_an_emptied_text_are_swept() -> None:
    def needs_both(values: dict[str, Any]) -> str:
        return str(1 // int(values["loud"])) + values["name"][0]

    form = Form(
        "Ticked",
        lambda: [
            DialogField("loud", "Loud", "check", True),
            DialogField("name", "Name", "text", "Ash"),
        ],
        _ignore,
        live=needs_both,
    )
    assert _first_words(form_sweep.sweep(form)) == [
        "'Ticked' with Loud emptied, live line",
        "'Ticked' with Name emptied, live line",
        "'Ticked' with every field emptied, live line",
    ]


def test_a_blank_select_is_swept() -> None:
    def needs_both(values: dict[str, Any]) -> str:
        return values["house"].upper() + ("!" if values["loud"] else "")

    form = Form(
        "Chosen",
        lambda: [
            DialogField(
                "house",
                "House",
                "select",
                "Bonisagus",
                options=[("B", "Bonisagus")],
                allow_blank=True,
            ),
            DialogField("loud", "Loud", "check", True),
        ],
        _ignore,
        live=needs_both,
    )
    assert _first_words(form_sweep.sweep(form)) == [
        "'Chosen' with House emptied, live line",
        "'Chosen' with every field emptied, live line",
    ]


def test_a_select_or_chooser_that_cannot_be_blank_keeps_its_choice() -> None:
    def needs_both(values: dict[str, Any]) -> str:
        return values["house"].upper() + values["held"].upper() + values["name"]

    form = Form(
        "Fixed",
        lambda: [
            DialogField(
                "house", "House", "select", "Bonisagus", options=[("B", "Bonisagus")]
            ),
            DialogField("held", "Held", "picker", "kept", allow_blank=True),
            DialogField("name", "Name", "text", "Ash"),
        ],
        _ignore,
        live=needs_both,
    )
    assert form_sweep.sweep(form) == []


def test_a_title_picture_and_show_if_run_on_the_emptied_fields_too() -> None:
    def half(values: dict[str, Any]) -> str:
        return str(10 // values["level"])

    form = Form(
        "Shown",
        lambda: [
            DialogField("level", "Level", "int", 5),
            DialogField("note", "Note", "text", "", show_if=lambda v: 1 // v["level"]),
        ],
        _ignore,
        live_title=half,
        picture=half,
    )
    assert _first_words(form_sweep.sweep(form)) == [
        "'Shown' with Level emptied, live title",
        "'Shown' with Level emptied, picture",
        "'Shown' with Level emptied, Note's show_if",
        "'Shown' with every field emptied, live title",
        "'Shown' with every field emptied, picture",
        "'Shown' with every field emptied, Note's show_if",
    ]


def test_a_grid_is_emptied() -> None:
    def creo(values: dict[str, Any]) -> str:
        return f"Cr {10 // values['arts']['cr']}"

    form = Form(
        "Grid",
        lambda: [
            DialogField(
                "arts",
                "Arts",
                "grid",
                {"cr": 5, "mu": 3},
                options=[("Cr", "cr"), ("Mu", "mu")],
            )
        ],
        _ignore,
        live=creo,
    )
    assert _first_words(form_sweep.sweep(form)) == [
        "'Grid' with Arts emptied, live line",
        "'Grid' with every field emptied, live line",
    ]


def _adds_bonus(values: dict[str, Any]) -> str:
    return f"Total {values['level'] + values['bonus']}"


def test_one_kind_of_form_is_swept_once() -> None:
    seen: set[object] = set()
    first = form_sweep.problems([_level_form(_adds_bonus)], seen)
    again = form_sweep.problems([_level_form(_adds_bonus)], seen)
    assert (len(first), again) == (2, [])


def test_one_builder_with_other_fields_is_another_kind_of_form() -> None:
    def step(fields: list[DialogField]) -> Form:
        return Form("Step", lambda: fields, _ignore, live=_adds_bonus)

    level = DialogField("level", "Level", "int", 5)
    seen: set[object] = set()
    first = form_sweep.problems(
        [step([level, DialogField("bonus", "Bonus", "int", 1)])], seen
    )
    second = form_sweep.problems(
        [step([level, DialogField("bonus", "Bonus", "optint", 1)])], seen
    )
    assert (first, len(second)) == ([], 2)


def test_a_form_that_runs_nothing_while_typing_is_never_swept() -> None:
    bare = Form("Bare", lambda: [DialogField("name", "Name", "text", "")], _ignore)
    seen: set[object] = set()
    assert form_sweep.problems([bare], seen) == [] and seen == set()


@pytest.mark.parametrize("gone", [KeyError("creo"), AttributeError("no name")])
def test_a_form_whose_record_the_test_deleted_is_left_for_another_test(
    gone: Exception,
) -> None:
    def edits_gone_record() -> list[DialogField]:
        raise gone

    form = Form("Gone", edits_gone_record, _ignore, live=_adds_level)
    seen: set[object] = set()
    assert form_sweep.problems([form], seen) == [] and seen == set()


class _Item:
    def __init__(self, file: str, marked: bool = False) -> None:
        self.path = Path(file)
        self.marked = marked

    def get_closest_marker(self, name: str) -> object:
        return name if self.marked and name == form_sweep.NOT_SWEPT else None


def _call(guard: form_sweep.Guard, item: _Item) -> object:
    run = guard.pytest_runtest_call(item)  # type: ignore[arg-type]
    next(run)
    try:
        run.send("passed")
    except StopIteration as done:
        return done.value
    raise AssertionError("the hook went on past the test's outcome")


def test_the_guard_fails_the_test_that_built_a_crashing_form(
    request: pytest.FixtureRequest,
) -> None:
    guard = form_sweep.Guard()
    guard.pytest_configure(request.config)
    try:
        guard.pytest_runtest_setup()
        _level_form(_adds_bonus)
    finally:
        guard.pytest_unconfigure()
    _level_form(_adds_bonus)
    assert len(guard.built) == 1
    with pytest.raises(pytest.fail.Exception, match="with Bonus emptied, live line"):
        _call(guard, _Item("test_vis.py"))


def test_a_test_with_no_crashing_form_keeps_its_outcome() -> None:
    guard = form_sweep.Guard()
    guard.built.append(_level_form())
    assert _call(guard, _Item("test_vis.py")) == "passed"


def test_only_the_guard_s_own_tests_may_go_unswept() -> None:
    guard = form_sweep.Guard()
    guard.built.append(_level_form(_adds_bonus))
    assert _call(guard, _Item(form_sweep.GUARD_TESTS, marked=True)) == "passed"
    with pytest.raises(pytest.fail.Exception, match="Only test_form_sweep.py may"):
        _call(guard, _Item("test_vis.py", marked=True))
