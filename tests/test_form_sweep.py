"""The guard that reruns every form a test builds with its fields emptied
(form_sweep.py)."""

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
    assert problems[0].startswith("'Planted' with Bonus emptied: TypeError")
    assert problems[1].startswith("'Planted' with every field emptied: TypeError")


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


def test_a_blank_select_and_an_unticked_box_are_swept() -> None:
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
    problems = form_sweep.sweep(form)
    assert problems[0].startswith("'Chosen' with House emptied: AttributeError")
    assert len(problems) == 2  # the unticked box alone is harmless


def test_a_select_that_cannot_be_blank_keeps_its_choice() -> None:
    def needs_house(values: dict[str, Any]) -> str:
        return values["house"].upper()

    form = Form(
        "Fixed",
        lambda: [
            DialogField(
                "house", "House", "select", "Bonisagus", options=[("B", "Bonisagus")]
            )
        ],
        _ignore,
        live=needs_house,
    )
    assert form_sweep.sweep(form) == []


def test_a_grid_is_emptied_box_by_box() -> None:
    def creo(values: dict[str, Any]) -> str:
        return f"Cr {values['arts']['cr'] * 2}"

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
    assert form_sweep.sweep(form) == []


def test_a_form_is_swept_once_per_live_function() -> None:
    seen: set[object] = set()
    first = form_sweep.unswept(_level_form(), seen)
    second = form_sweep.unswept(_level_form(), seen)
    assert (first, second) == (True, False)


def test_a_form_with_no_live_line_and_no_fills_is_never_swept() -> None:
    bare = Form("Bare", lambda: [DialogField("name", "Name", "text", "")], _ignore)
    assert form_sweep.unswept(bare, set()) is False


def test_a_form_whose_record_the_test_deleted_is_left_for_another_test() -> None:
    pool: dict[str, int] = {}

    def edits_gone_record() -> list[DialogField]:
        return [DialogField("amount", "Amount", "int", pool["creo"])]

    gone = Form("Gone", edits_gone_record, _ignore, live=_adds_level)
    seen: set[object] = set()
    assert form_sweep.problems([gone], seen) == [] and seen == set()


def test_problems_names_each_crash_of_the_forms_built_once() -> None:
    def adds_bonus(values: dict[str, Any]) -> str:
        return f"Total {values['level'] + values['bonus']}"

    seen: set[object] = set()
    forms = [_level_form(adds_bonus), _level_form(adds_bonus)]
    assert len(form_sweep.problems(forms, seen)) == 2


def test_the_spy_records_every_form_built_while_it_watches() -> None:
    with form_sweep.watching() as built:
        form = _level_form()
    after = _level_form()
    assert built == [form] and after not in built
