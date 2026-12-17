"""The guard that every form a test builds survives emptied fields.

While a test runs, `watching` records each commands.Form it builds (a
Decorator around Form's constructor, so no form has to say it is checked).
When the test ends, before its teardown, conftest hands those forms to
`problems`: each form's live line and fields' fills run again as the
desktop runs them while the user types (form_spec.current_values), first
with each field emptied in turn, then with every field emptied at once. An
exception fails the test that built the form, naming the form and the
field. A form is swept once per test worker, matched by its live and fills
functions, so the suite pays for each kind of form once.

Emptied is what the user can leave a field as: a number box blank, a
select or chooser that allows blank set to None, a list cleared, a tick
box unticked, text "". A select, chooser or tiles field with no blank, and
a roster, keep the value they opened with.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable
from contextlib import contextmanager
from typing import Any

from ars_magica_manager import form_spec
from ars_magica_manager.commands import Form
from ars_magica_manager.form_spec import DialogField

#: A field the user can't empty.
_KEPT = object()

#: Kinds whose widget holds typed text.
_TYPED = ("int", "optint", "optfloat", "text", "secret")


def _text(value: object) -> str:
    return "" if value is None else str(value)


def _as_opened(spec: DialogField) -> Any:
    """What the field's widget holds as the form opens (FieldsDialog.read)."""
    if spec.kind == "grid":
        boxes: dict[str, object] = spec.value if isinstance(spec.value, dict) else {}
        return {key: _text(boxes.get(key)) for _, key in spec.options}
    if spec.kind in _TYPED:
        return _text(spec.value).strip()
    if spec.kind == "area":
        return _text(spec.value).rstrip()
    if spec.kind == "select":
        return form_spec.select_choices(spec)[1]
    if spec.kind in ("check", "toggle"):
        return bool(spec.value)
    if spec.kind == "picker":
        return form_spec.picker_value(spec, spec.value)
    return spec.value


def _emptied(spec: DialogField) -> Any:
    """What the field's widget holds once the user empties it, or _KEPT."""
    if spec.kind == "grid":
        return {key: "" for _, key in spec.options}
    if spec.kind in (*_TYPED, "area"):
        return ""
    if spec.kind in ("check", "toggle"):
        return False
    if spec.kind == "picker" and spec.items is not None:
        return []
    if spec.kind in ("select", "picker") and spec.allow_blank:
        return None
    return _KEPT


def _fails(run: Callable[[], object], where: str) -> list[str]:
    try:
        run()
    except Exception as error:  # noqa: BLE001 - any crash is what the guard reports
        return [f"{where}: {type(error).__name__}: {error}"]
    return []


def _run(
    form: Form, fields: list[DialogField], raw: dict[str, Any], where: str
) -> list[str]:
    values = form_spec.current_values(fields, lambda spec: raw[spec.key])
    found: list[str] = []
    if form.live is not None:
        live = form.live
        found += _fails(lambda: live(values), where)
    for spec in fields:
        if spec.fills is not None:
            found += _fails(
                lambda fills=spec.fills: fills(values), f"{where}, {spec.label}'s fills"
            )
    return found


def sweep(form: Form) -> list[str]:
    """What crashes in the form's live line and fills with its fields
    emptied, one line each: the form, the field emptied, the error."""
    return _sweep(form, form.dialog_fields())


def _sweep(form: Form, drawn: list[DialogField]) -> list[str]:
    fields = [spec for spec in drawn if spec.kind != "info"]
    opened = {spec.key: _as_opened(spec) for spec in fields}
    emptied = {spec.key: _emptied(spec) for spec in fields}
    every = {
        key: opened[key] if value is _KEPT else value for key, value in emptied.items()
    }
    found: list[str] = []
    for spec in fields:
        empty = emptied[spec.key]
        if empty is _KEPT or empty == opened[spec.key]:
            continue
        raw = {**opened, spec.key: empty}
        found += _run(form, fields, raw, f"{form.title!r} with {spec.label} emptied")
    found += _run(form, fields, every, f"{form.title!r} with every field emptied")
    return found


def _identity(function: object) -> object:
    """A function's code, which every form built by the same builder shares."""
    function = getattr(function, "__func__", function)
    while hasattr(function, "func"):  # a functools.partial
        function = function.func  # type: ignore[attr-defined]
    code = getattr(function, "__code__", None)
    if code is None:
        return function
    return (code.co_filename, code.co_firstlineno, code.co_name)


def _unswept(form: Form, fields: list[DialogField], seen: set[object]) -> bool:
    functions: list[object] = [form.live] if form.live is not None else []
    functions += [spec.fills for spec in fields if spec.fills is not None]
    new = {_identity(function) for function in functions} - seen
    seen |= new
    return bool(new)


def unswept(form: Form, seen: set[object]) -> bool:
    """Whether the form has a live line or fills not swept yet on this
    worker; marks them swept."""
    return _unswept(form, form.dialog_fields(), seen)


def problems(built: Iterable[Form], seen: set[object]) -> list[str]:
    """What crashes in the forms `built` not swept yet (see sweep). A form
    whose fields can no longer be built (the test went on to delete or
    change the record it edits) is left for another test to sweep: the
    desktop builds them once, as the form opens."""
    found: list[str] = []
    for form in built:
        builder = ("built", _identity(form.fields), _identity(form.live))
        if builder in seen:
            continue  # swept already: no need to build its fields again
        try:
            fields = form.dialog_fields()
        except LookupError, ValueError:
            continue
        seen.add(builder)
        if _unswept(form, fields, seen):
            found += _sweep(form, fields)
    return found


@contextmanager
def watching() -> Generator[list[Form]]:
    """Record each Form built until the block ends, in the list given."""
    real = Form.__init__
    built: list[Form] = []

    def spied(self: Form, *args: Any, **kwargs: Any) -> None:
        real(self, *args, **kwargs)
        built.append(self)

    Form.__init__ = spied
    try:
        yield built
    finally:
        Form.__init__ = real
