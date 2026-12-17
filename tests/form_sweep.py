"""The guard that every form a test builds survives emptied fields."""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable
from functools import partial
from typing import Any

import pytest

from ars_magica_manager import form_spec
from ars_magica_manager.commands import Form
from ars_magica_manager.form_spec import DialogField

#: The marker a test of this guard carries: its forms crash on purpose.
NOT_SWEPT = "forms_not_swept"

#: The one file whose tests may carry NOT_SWEPT.
GUARD_TESTS = "test_form_sweep.py"

_CANNOT_EMPTY = object()

_TEXT_KINDS = ("int", "optint", "optfloat", "text", "secret")


def _text(value: object) -> str:
    return "" if value is None else str(value)


def _as_opened(spec: DialogField) -> Any:
    if spec.kind == "grid":
        boxes: dict[str, object] = spec.value if isinstance(spec.value, dict) else {}
        return {key: _text(boxes.get(key)) for _, key in spec.options}
    if spec.kind in _TEXT_KINDS:
        return _text(spec.value).strip()
    if spec.kind == "area":
        return _text(spec.value).rstrip()
    if spec.kind == "select":
        return form_spec.select_choices(spec)[1]
    if spec.kind == "tiles":
        options, chosen = form_spec.select_choices(spec)
        return chosen if chosen is not None or not options else options[0][1]
    if spec.kind in ("check", "toggle"):
        return bool(spec.value)
    if spec.kind == "picker" and spec.items is not None:
        return list(spec.value) if isinstance(spec.value, list | tuple) else []
    if spec.kind == "picker" and spec.choose is not None:
        return form_spec.picker_value(spec, spec.value)
    if spec.kind == "roster":
        return None
    return spec.value


def _emptied(spec: DialogField) -> Any:
    if spec.kind == "grid":
        return {key: "" for _, key in spec.options}
    if spec.kind in (*_TEXT_KINDS, "area"):
        return ""
    if spec.kind in ("check", "toggle"):
        return False
    if spec.kind == "picker" and spec.items is not None:
        return []
    if spec.kind in ("select", "picker") and form_spec.can_empty(spec):
        return None
    return _CANNOT_EMPTY


def _fails(run: Callable[[], object], where: str) -> list[str]:
    try:
        run()
    except Exception as error:  # noqa: BLE001 - any crash is what the guard reports
        return [f"{where}: {type(error).__name__}: {error}"]
    return []


def _while_typing(
    form: Form, drawn: list[DialogField]
) -> list[tuple[str, Callable[[dict[str, Any]], object]]]:
    """What the desktop runs on the values each time a field changes."""
    run: list[tuple[str, Callable[[dict[str, Any]], object]]] = [
        (name, function)
        for name, function in (
            ("live line", form.live),
            ("live title", form.live_title),
            ("picture", form.picture),
        )
        if function is not None
    ]
    for spec in drawn:
        if spec.fills is not None:
            run.append((f"{spec.label}'s fills", spec.fills))
        if spec.show_if is not None:
            run.append((f"{spec.label}'s show_if", spec.show_if))
    return run


Running = list[tuple[str, Callable[[dict[str, Any]], object]]]


def _crashes(
    fields: list[DialogField], running: Running, raw: dict[str, Any], where: str
) -> list[str]:
    values: dict[str, Any] = {}

    def read() -> None:
        values.update(form_spec.current_values(fields, lambda spec: raw[spec.key]))

    found = _fails(read, where)
    if found:
        return found
    for name, function in running:
        found += _fails(partial(function, values), f"{where}, {name}")
    return found


def sweep(form: Form) -> list[str]:
    """What crashes in what the form runs while the user types (its live
    line and title, picture, fills and show_if) with its fields emptied,
    one line each: the form, the field emptied, what ran, the error."""
    return _sweep(form, form.dialog_fields())


def _sweep(form: Form, drawn: list[DialogField]) -> list[str]:
    running = _while_typing(form, drawn)
    fields = [spec for spec in drawn if spec.kind != "info"]
    opened = {spec.key: _as_opened(spec) for spec in fields}
    emptied = {spec.key: _emptied(spec) for spec in fields}
    all_emptied = {
        key: opened[key] if value is _CANNOT_EMPTY else value
        for key, value in emptied.items()
    }
    found: list[str] = []
    for spec in fields:
        empty = emptied[spec.key]
        if empty is _CANNOT_EMPTY or empty == opened[spec.key]:
            continue
        raw = {**opened, spec.key: empty}
        found += _crashes(
            fields, running, raw, f"{form.title!r} with {spec.label} emptied"
        )
    found += _crashes(
        fields, running, all_emptied, f"{form.title!r} with every field emptied"
    )
    return found


def _code_key(function: object) -> object:
    function = getattr(function, "__func__", function)
    while isinstance(function, partial):
        function = function.func
    code = getattr(function, "__code__", None)
    if code is None:
        return function
    return (code.co_filename, code.co_firstlineno, code.co_name)


def _kind_of_form(form: Form, fields: list[DialogField], running: Running) -> object:
    return (
        _code_key(form.fields),
        tuple(sorted((name, repr(_code_key(function))) for name, function in running)),
        tuple((spec.key, spec.kind) for spec in fields),
    )


def _drawn(form: Form) -> tuple[list[DialogField], Running] | None:
    try:
        fields = form.dialog_fields()
        return fields, _while_typing(form, fields)
    except Exception:  # noqa: BLE001 - a record the test removed fails any way
        return None


def problems(built: Iterable[Form], seen: set[object]) -> list[str]:
    """What crashes in the forms `built` (see sweep), each kind of form
    swept once while its kind is not in `seen`, which it joins. A kind is
    the code of the form's fields builder and of what it runs while the
    user types, and its fields' keys and kinds: one builder's forms with
    other fields, such as a Tribunal's steps, are other kinds. A form that
    runs nothing while the user types is skipped, and so is one whose
    fields can no longer be built because the test went on to delete or
    change the record it edits (the desktop builds them once, as the form
    opens)."""
    found: list[str] = []
    for form in built:
        drawn = _drawn(form)
        if drawn is None:
            continue
        fields, running = drawn
        kind = _kind_of_form(form, fields, running)
        if not running or kind in seen:
            continue
        seen.add(kind)
        found += _sweep(form, fields)
    return found


class Guard:
    """The pytest plugin: records each Form built from a test's setup to
    the end of its call (a Decorator around Form's constructor, so no form
    says it is checked), and sweeps them then, before teardown, while the
    test's saga is still there. Each kind of form is swept once per test
    worker, by the first test to build it: a crash fails that test, which
    can differ from run to run as the tests are shared out."""

    def __init__(self) -> None:
        self.built: list[Form] = []
        self.seen: set[object] = set()
        self._real = Form.__init__

    def pytest_configure(self, config: pytest.Config) -> None:
        config.addinivalue_line(
            "markers", f"{NOT_SWEPT}: a test of the emptied-field guard"
        )
        real, built = self._real, self.built

        def spied(self: Form, *args: Any, **kwargs: Any) -> None:
            real(self, *args, **kwargs)
            built.append(self)

        Form.__init__ = spied

    def pytest_unconfigure(self) -> None:
        Form.__init__ = self._real

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_setup(self) -> None:
        self.built.clear()

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_call(self, item: pytest.Item) -> Generator[None, object, object]:
        outcome = yield
        if item.get_closest_marker(NOT_SWEPT):
            if item.path.name != GUARD_TESTS:
                pytest.fail(f"Only {GUARD_TESTS} may carry {NOT_SWEPT}.", pytrace=False)
            return outcome
        crashes = problems(self.built, self.seen)
        self.built.clear()
        if crashes:
            pytest.fail(
                "A form crashes on an emptied field, as the user typing could "
                "leave it:\n" + "\n".join(crashes),
                pytrace=False,
            )
        return outcome
