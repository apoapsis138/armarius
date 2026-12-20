"""What an add/edit form asks for, independent of how it is drawn.

A form is a list of DialogField specs. The builders in the core
(forms/character.py) return them; the desktop (gui/forms.py) draws each
field and hands back what the user typed, and the functions here turn
that into the form's values: parsing numbers, checking required fields,
and deciding which fields are shown."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from dataclasses import field as dataclass_field
from typing import Any

from . import settings, viewing
from .markup import escape
from .models import Saga

#: The hint under every free-text field that is shown with markdown_text.
EMPHASIS_HINT = (
    "Formatting: **bold**, *italic*, ~~struck through~~; start a line with "
    "- for a bullet or 1. for a numbered list."
)


@dataclass
class DialogField:
    """One row of a form.

    `kind`: "text" (a stripped string), "secret" (text shown as dots: a
    passcode), "int" (a whole number; 0 while blank or half-typed, and
    required on save), "optint" (a
    whole number or blank -> None), "optfloat" (a number, decimals allowed,
    or blank -> None), "select" (one of `options` as (label,
    value) pairs; blank -> None when `allow_blank`; a stored value that isn't
    among them is offered as "... (not in the list)"), "check" (a boolean),
    "area" (multi-line text, trailing whitespace dropped), "picker" (a
    button showing `display(value)` that opens its chooser, `choose` or
    `items`, the core's command steps (commands.py), which the desktop
    draws; its result becomes the value; Delete clears it when
    `allow_blank`), "tiles" (one of `options`, as a "select", each drawn
    with its picture from `pictures`: the Roll form's dice), "toggle" (a
    boolean drawn above the rows rather than as one: the Advanced toggle
    with_advanced adds), "grid" (whole numbers in short-captioned boxes, four
    to a row: `options` are the (caption, key) pairs, `value` and the value
    read back {key: number}), "roster" (a list of people under headings, `value`
    a tuple of RosterSection, each row with a Show link: the value read back
    is the id of the one shown, and Show saves the form; else None) or "info"
    (read-only text, not returned).
    """

    key: str
    label: str
    kind: str
    value: object = None
    options: list[tuple[str, str]] = dataclass_field(default_factory=list)
    required: bool = False
    allow_blank: bool = False
    placeholder: str = ""
    hint: str = ""
    live_hint: Callable[[dict[str, Any]], str] | None = None
    live_info: Callable[[dict[str, Any]], str] | None = None
    #: The label from the form's current values, for a row named after
    #: another field's value (the Chimera's "Kept from the bear").
    live_label: Callable[[dict[str, Any]], str] | None = None
    #: A "select"'s option labels from the form's current values, for
    #: options that read another field: the same values, in the same order.
    live_options: Callable[[dict[str, Any]], list[tuple[str, str]]] | None = None
    #: A "picker" field's list (`items`): above the usual six, the desktop
    #: draws it wider. A list shows all its rows however many there are.
    rows: int = 6
    #: Shown only while this returns True for the form's current values;
    #: re-checked as the user edits. A hidden field is left out of the
    #: result and isn't checked.
    show_if: Callable[[dict[str, Any]], bool] | None = None
    #: How a "picker" field shows its value on the button.
    display: Callable[[Any], str] | None = None
    #: Suggested values for other fields when the user changes this one
    #: (the form's current values -> {key: value}; None blanks a
    #: number field). Never run as the form opens, so a record's own
    #: figures stay until its source field is changed; the user can still
    #: edit what it filled.
    fills: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    #: A "picker" field's chooser as command steps: the current value ->
    #: the first step (a commands.Command), whose last step's apply
    #: returns commands.Picked(the new value).
    choose: Callable[..., Any] | None = None
    #: The chooser also needs the form's other values (Secondary Insight's
    #: Arts depend on the Art studied): `choose(current, values)`.
    choose_with_values: bool = False
    #: A "picker" field holding a small list, edited entry by entry.
    items: ListEditor | None = None
    #: A "tiles" field's picture for each option's value, by name: an
    #: artwork icon ("d10"), or STRESS_DIE.
    pictures: dict[str, str] = dataclass_field(default_factory=dict)
    #: Run with the field's new value each time it changes (by the user,
    #: or set_value): a choice kept on this computer (the Advanced toggle).
    on_change: Callable[[Any], None] | None = None
    #: An Advanced row: shown, and counted, only while the form's Advanced
    #: toggle (with_advanced) is on, besides any `show_if`.
    advanced: bool = False
    #: An optional section: hidden until it holds a value or the user adds
    #: it (Add a section…); removing it blanks and hides it again. Hidden,
    #: it is still saved, blank.
    optional: bool = False
    #: Kind by option value, if a select lists more than one kind of record.
    #: Used when the select opens as a record picker.
    option_kinds: dict[str, str] = dataclass_field(default_factory=dict)
    #: An "info" field whose value's markup ([b]...[/]) is drawn; any other
    #: shows its text as typed.
    rich: bool = False

    def __post_init__(self) -> None:
        if self.optional and not can_empty(self):
            raise ValueError(
                f"{self.key}: only a field that can be emptied can be optional "
                "(text, a number, a tick, a list, or a select or chooser that "
                "allows blank)."
            )


def can_empty(spec: DialogField) -> bool:
    """Whether the user can leave the field empty: text, a number, a tick,
    a list, or a select or chooser that allows blank."""
    if spec.kind == "picker" and spec.items is not None:
        return True
    if spec.kind == "picker":
        return spec.choose is not None and spec.allow_blank
    if spec.kind == "select":
        return spec.allow_blank
    return spec.kind in _EMPTIABLE


#: Kinds of field the user can empty, so they may be optional sections.
_EMPTIABLE = ("text", "int", "optint", "optfloat", "area", "check")


#: The key of a form's Advanced toggle among its values, and the app
#: setting that keeps each form's last choice on this computer, by form.
ADVANCED = "advanced"
_ADVANCED_FORMS = "advanced_forms"


def advanced_on(form_id: str) -> bool:
    """Whether the form `form_id` last had its Advanced rows shown here."""
    kept = settings.load_settings().get(_ADVANCED_FORMS)
    return isinstance(kept, dict) and bool(kept.get(form_id))


def _remember_advanced(form_id: str, on: object) -> None:
    kept = settings.load_settings().get(_ADVANCED_FORMS)
    forms = dict(kept) if isinstance(kept, dict) else {}
    forms[form_id] = bool(on)
    settings.update_settings(**{_ADVANCED_FORMS: forms})


def with_advanced(fields: list[DialogField], form_id: str) -> list[DialogField]:
    """`fields` led by the Advanced toggle when any is an Advanced row,
    as this computer last left the form `form_id`; else `fields` as they
    are."""
    if not any(spec.advanced for spec in fields):
        return fields
    toggle = DialogField(
        ADVANCED,
        "Advanced",
        "toggle",
        advanced_on(form_id),
        on_change=lambda on: _remember_advanced(form_id, on),
    )
    return [toggle, *fields]


#: A "tiles" picture: the Chronicle's exploding stress die, drawn with its
#: double rim and no number.
STRESS_DIE = "stress die"


@dataclass(frozen=True)
class ListEditor:
    """How a list field's entries are shown and edited: `row` names an
    entry (plain text); `entry(item)` is the first step of editing `item`,
    or of adding one when it is None (a commands.Command whose last step's
    apply returns commands.Picked(the entry))."""

    row: Callable[[Any], str]
    entry: Callable[[Any], Any]
    #: The title of the list, where it is shown on its own.
    title: str = ""
    #: `entry` given the form's other values too, which the desktop calls
    #: in its place when there is one (who takes part in an Aegis starts on
    #: the covenant chosen): `entry_given_values(item, values)`.
    entry_given_values: Callable[[Any, dict[str, Any]], Any] | None = None


@dataclass(frozen=True)
class RosterRow:
    """One person in a "roster" field: a mark (PROBLEM_GLYPH, TODO_GLYPH or
    ""), their name and type ("" for none shown), what is said of them
    (markup) and the id its Show link gives the form ("" for no link)."""

    mark: str
    name: str
    type: str
    words: str
    show: str


@dataclass(frozen=True)
class RosterSection:
    """A "roster" field's heading (counted) and the people under it."""

    heading: str
    rows: tuple[RosterRow, ...]


def list_field(
    key: str,
    label: str,
    items: list[Any],
    title: str,
    row: Callable[[Any], str],
    entry: Callable[[Any], Any],
    **extra: Any,
) -> DialogField:
    """A field holding a small list, edited entry by entry."""
    return DialogField(
        key,
        label,
        "picker",
        list(items),
        display=lambda chosen: "; ".join(row(item) for item in chosen) or "(none)",
        items=ListEditor(row, entry, title),
        **extra,
    )


def list_entry(editor: ListEditor, item: Any, values: dict[str, Any]) -> Any:
    """The first step of editing `item` in a list field (adding one when
    None), given the form's `values` when its entry reads them."""
    if editor.entry_given_values is not None:
        return editor.entry_given_values(item, values)
    return editor.entry(item)


class FieldError(ValueError):
    """A field's text doesn't parse; the message is shown under the form."""


def parse_int(spec: DialogField, raw: str) -> int | None:
    if not raw and spec.kind == "optint":
        return None
    try:
        return int(raw)
    except ValueError:
        raise FieldError(f"{spec.label} must be a whole number.") from None


def parse_float(spec: DialogField, raw: str) -> float | None:
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        raise FieldError(f"{spec.label} must be a number.") from None


def parse_grid(spec: DialogField, raw: dict[str, str]) -> dict[str, int]:
    values: dict[str, int] = {}
    for caption, key in spec.options:
        box = replace(spec, label=f"{spec.label}, {caption}", kind="int")
        number = parse_int(box, "0" if raw[key] == "" else raw[key])
        assert number is not None
        values[key] = number
    return values


#: Field kinds whose entered text becomes a number. Every other kind's value
#: is what its widget holds.
PARSERS: dict[str, Callable[[DialogField, Any], Any]] = {
    "grid": parse_grid,
    "int": parse_int,
    "optint": parse_int,
    "optfloat": parse_float,
}


def parsed(spec: DialogField, raw: Any) -> Any:
    """A field's value from what its widget holds, parsed; raises
    FieldError if it doesn't parse or is required and empty."""
    value = raw
    parse = PARSERS.get(spec.kind)
    if parse is not None:
        value = parse(spec, raw)
    if spec.required and value in (None, ""):
        raise FieldError(f"{spec.label} is required.")
    return value


def _int_as_typed(spec: DialogField, raw: str) -> int | None:
    try:
        return parse_int(spec, raw)
    except FieldError:
        return 0


def _grid_as_typed(spec: DialogField, raw: dict[str, str]) -> dict[str, int]:
    box = replace(spec, kind="int")
    return {key: _int_as_typed(box, raw[key] or "0") or 0 for _, key in spec.options}


#: How the whole-number kinds read while being typed: a box that doesn't
#: parse (yet) is 0, so a live line or fill can add it up.
_AS_TYPED: dict[str, Callable[[DialogField, Any], Any]] = {
    "grid": _grid_as_typed,
    "int": _int_as_typed,
}


def lenient(spec: DialogField, raw: Any) -> Any:
    """A field's value as it stands while the user is still typing: a
    whole number ("int", or a grid's box) that doesn't parse (yet) is 0,
    any other number None, and nothing is required."""
    as_typed = _AS_TYPED.get(spec.kind)
    if as_typed is not None:
        return as_typed(spec, raw)
    parse = PARSERS.get(spec.kind)
    if parse is None:
        return raw
    try:
        return parse(spec, raw)
    except FieldError:
        return None


def current_values(
    fields: Iterable[DialogField], read: Callable[[DialogField], Any]
) -> dict[str, Any]:
    """Every non-info field's value as it stands (see lenient), given
    `read`, which returns what a field's widget holds."""
    return {
        spec.key: lenient(spec, read(spec)) for spec in fields if spec.kind != "info"
    }


def first_choice(spec: DialogField, current: Any, values: dict[str, Any]) -> Any:
    """A picker field's first step for its value `current`, given the
    form's `values` when its chooser asks for them."""
    assert spec.choose is not None
    if spec.choose_with_values:
        return spec.choose(current, values)
    return spec.choose(current)


def _counted(spec: DialogField, values: dict[str, Any]) -> bool:
    if spec.advanced and not values.get(ADVANCED):
        return False
    return spec.show_if is None or bool(spec.show_if(values))


def shown(
    spec: DialogField,
    values: dict[str, Any],
    added: Collection[str] | None = None,
) -> bool:
    """Whether a field is shown for the form's current values; an optional
    one only once among the sections `added`, when the caller keeps them
    (None: every optional field counts as shown)."""
    if spec.optional and added is not None and spec.key not in added:
        return False
    return _counted(spec, values)


def _blank(value: Any) -> bool:
    return value is None or value is False or value == "" or value == []


def opened_sections(fields: Iterable[DialogField]) -> set[str]:
    """The optional fields that open already added: those holding a value."""
    return {spec.key for spec in fields if spec.optional and not _blank(spec.value)}


def addable(
    fields: Iterable[DialogField], values: dict[str, Any], added: Collection[str]
) -> list[DialogField]:
    """The optional sections Add a section… offers: those that count for
    the form's `values` and aren't among `added` yet, in form order."""
    return [
        spec
        for spec in fields
        if spec.optional and spec.key not in added and _counted(spec, values)
    ]


def result(
    fields: Iterable[DialogField], read: Callable[[DialogField], Any]
) -> dict[str, Any]:
    """The finished form: {key: value} for every counted, non-info field,
    given `read` (see current_values); an optional section not added is
    there, blank. Raises FieldError on the first field that doesn't parse
    or is required and empty."""
    fields = list(fields)
    current = current_values(fields, read)
    return {
        spec.key: parsed(spec, read(spec))
        for spec in fields
        if spec.kind != "info" and _counted(spec, current)
    }


def select_choices(spec: DialogField) -> tuple[list[tuple[str, str]], str | None]:
    """A "select" field's options and the value chosen as the form opens
    (None: blank). A stored value the list no longer offers (a House gone
    from the catalog) is added as "... (not in the list)", so saving keeps
    it unless it's changed."""
    options = list(spec.options)
    values = [value for _, value in options]
    stored = spec.value
    if isinstance(stored, str) and stored and stored not in values:
        options.append((f"{escape(stored)} (not in the list)", stored))
        values.append(stored)
    if isinstance(stored, str) and stored in values:
        return options, stored
    if spec.allow_blank or not values:
        return options, None
    return options, values[0]


def picker_value(spec: DialogField, value: Any) -> Any:
    """An option-backed picker follows the same fallback as a dropdown."""
    if not spec.options or any(option == value for _, option in spec.options):
        return value
    return None if spec.allow_blank else spec.options[0][1]


# -- what form builders share --


def year_born_field(value: int | None) -> DialogField:
    """Year Born is never required: blank means Unknown."""
    return DialogField("year_born", "Year Born", "optint", value, placeholder="Unknown")


FOCUS_TICK_LABEL = "Within my Focus"
FOCUS_TICK_HINT = (
    "The spell is within the caster's Magical Focus: its lowest Art counts "
    "again in the Casting Score (DE p. 94)."
)


def focus_tick(
    show_if: Callable[[dict[str, Any]], bool],
    *,
    key: str = "in_focus",
    label: str = FOCUS_TICK_LABEL,
) -> DialogField:
    """The "Within my Focus" tick a cast offers a caster with a Magical
    Focus (DE p. 94): every cast place builds it here, so its words are
    one. It shows while `show_if` says the cast asks: a Spontaneous spell,
    or a known spell whose answer depends on the target. A form asking
    more than one caster gives each tick its own `key` and `label`."""
    return DialogField(
        key,
        label,
        "check",
        False,
        hint=FOCUS_TICK_HINT,
        show_if=show_if,
    )


CALM_TICK_HINT = "No pressure: a simple die and no botch (DE p. 213)."
RITUAL_CALM_TICK_HINT = (
    "Untick when cast under stress. A mastered Ritual cast calmly has no "
    "botch dice (DE p. 213)."
)


def calm_tick(
    show_if: Callable[[dict[str, Any]], bool],
    *,
    ritual: bool = False,
    key: str = "calm",
) -> DialogField:
    """The "Cast calmly" tick a cast offers: every cast builds it here, so
    its words are one (DE p. 213). A Formulaic spell's starts unticked; a
    Ritual's starts ticked, as a Ritual is seldom cast in haste, and says
    that it keeps its stress die. A form offering both gives each its own
    `key`."""
    return DialogField(
        key,
        "Cast calmly",
        "check",
        ritual,
        hint=RITUAL_CALM_TICK_HINT if ritual else CALM_TICK_HINT,
        show_if=show_if,
    )


def pairs(values: Iterable[str]) -> list[tuple[str, str]]:
    """Select options whose label is the value itself."""
    return [(value, value) for value in values]


def covenant_options(saga: Saga, keep: str | None = None) -> list[tuple[str, str]]:
    """Select options for choosing one of the saga's covenants that the
    reader knows of (and `keep`, the one a form already holds)."""
    return [(escape(c.name), c.id) for c in viewing.shown(saga.covenants, keep=keep)]


def description_field(value: str) -> DialogField:
    """The multi-line Description field most forms end with."""
    return DialogField("description", "Description", "area", value, hint=EMPHASIS_HINT)


def attr(record: object | None, attribute: str, default: Any) -> Any:
    """`record.attribute`, or `default` when there's no record yet (a form
    opened to add one)."""
    return getattr(record, attribute) if record is not None else default


#: What a form reads only for some choices of one field (the season forms'
#: activity): pairs of the choices and a reader taking the form's values
#: to the fields it sets.
ChoiceReads = Sequence[
    tuple[Collection[str], Callable[[dict[str, Any]], dict[str, Any]]]
]


def read_for_choice(
    choice: str, values: dict[str, Any], reads: ChoiceReads
) -> dict[str, Any]:
    """The fields `reads` take from `values` for `choice`: each reader's
    whose choices include it, a later reader's winning a field both set."""
    fields: dict[str, Any] = {}
    for choices, read in reads:
        if choice in choices:
            fields.update(read(values))
    return fields
