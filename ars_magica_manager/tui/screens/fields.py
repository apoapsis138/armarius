"""The modal-dialog base and FieldsDialog, the Textual form that draws a
list of DialogField specs (form_spec.py)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, ClassVar, cast, overload

from textual import events
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import (
    Button,
    Checkbox,
    Input,
    Label,
    Select,
    Static,
    TextArea,
)
from textual.widgets.button import ButtonVariant

from ... import form_spec as fs
from ...commands import Picked
from ...form_spec import DialogField
from ...markup import escape
from .closing import OpenAwareScreen, while_open
from .help_context import HelpContext


class ModalDialog[ResultT](OpenAwareScreen[ResultT], ModalScreen[ResultT]):
    """Base of the app's modal dialogs: Escape (or a dialog's Cancel button
    calling action_cancel) dismisses with CANCEL_RESULT. Work that may
    outlive the dialog is marked @while_open (closing.py)."""

    BINDINGS: ClassVar[list[BindingType]] = [
        ("escape", "cancel", "Cancel"),
        # Help; a field being typed in takes the ? first.
        Binding("question_mark", "app.help", "Help", show=False),
    ]

    # Every dialog's box (its outer container has class "dialog-box") and
    # title ("dialog-title"); each dialog sets its own size and padding.
    # Their theme colours are in styles.py.
    DEFAULT_CSS = """
    ModalDialog .dialog-box {
        border: round $accent;
        background: $surface;
    }

    ModalDialog .dialog-title {
        width: 100%;
        text-style: bold;
    }
    """

    #: What the dialog dismisses with when cancelled.
    CANCEL_RESULT: ClassVar[Any] = None

    #: The dialog's own help page (help/*.md), if it has one; without one,
    #: Help shows the page of the screen it was opened from.
    help_id: str | None = None

    def action_cancel(self) -> None:
        self.dismiss(self.CANCEL_RESULT)

    def help_context(self) -> Any:
        """What Help opens on here (a screens.help_context.HelpContext), or None to
        show the screen below's."""
        if self.help_id is None:
            return None
        return HelpContext([self.help_id])

    def _select_value(self, selector: str) -> str | None:
        """The chosen value of the Select at `selector`, or None if blank."""
        value = self.query_one(selector, Select).value
        return value if isinstance(value, str) else None


class ConfirmScreen(ModalDialog[bool]):
    """A Yes/No confirmation, e.g. before deleting something. Dismisses with
    True for Yes, False for No / Escape. No is focused by default so a stray
    Enter can't delete; `y` and `n` answer directly. `message` is shown as
    markup, so escape any user text in it."""

    BINDINGS: ClassVar[list[BindingType]] = [
        ("n", "no", "No"),
        ("y", "yes", "Yes"),
    ]

    DEFAULT_CSS = """
    ConfirmScreen {
        align: center middle;
    }

    #confirm-dialog {
        width: 60;
        height: auto;
        padding: 1 2;
    }

    #confirm-scroll {
        height: auto;
        max-height: 75vh;
    }

    #confirm-message {
        height: auto;
        margin-bottom: 1;
    }

    #confirm-buttons {
        width: 100%;
        height: auto;
    }

    /* More answers than Yes and No: wider, each button only as wide as
       its words, so all of them fit at 80 columns. */
    #confirm-dialog.many-answers {
        width: 76;
        max-width: 100%;
    }

    #confirm-dialog.many-answers Button {
        width: auto;
        min-width: 8;
        margin-right: 1;
    }
    """

    def __init__(
        self,
        message: str,
        *,
        yes_label: str = "Yes",
        yes_variant: ButtonVariant = "error",
        safe_answer: bool = False,
        other_labels: Sequence[str] = (),
        default_index: int | None = None,
    ) -> None:
        """`safe_answer` is the answer a stray key should give: False (No) for
        the usual "Delete X?"; True when No is the risky choice, which also
        focuses Yes and makes Escape answer Yes. With `other_labels`, more
        answers, each on its own button between Cancel (No's place) and Yes,
        as on the desktop: one dismisses with True, `chosen_other` its place
        among them. `default_index` is the answer focused, so Enter takes
        it (commands.Confirm.default_index: 0 Yes, then the others); Escape
        still answers No."""
        super().__init__()
        self.message = message
        self.yes_label = yes_label
        self.yes_variant: ButtonVariant = yes_variant
        self.safe_answer = safe_answer
        self.other_labels = tuple(other_labels)
        self.default_index = default_index
        self.chosen_other: int | None = None

    def compose(self) -> ComposeResult:
        many = " many-answers" if self.other_labels else ""
        with Vertical(id="confirm-dialog", classes=f"dialog-box{many}"):
            with VerticalScroll(id="confirm-scroll"):
                yield Static(self.message, id="confirm-message")
            with Horizontal(id="confirm-buttons"):
                if self.other_labels:
                    # As on the desktop: Cancel, the others, then the main
                    # answer on the right.
                    yield Button("Cancel", id="btn-no")
                    for index, label in enumerate(self.other_labels):
                        yield Button(label, id=f"btn-other-{index}")
                    yield Button(self.yes_label, id="btn-yes", variant=self.yes_variant)
                else:
                    yield Button(self.yes_label, id="btn-yes", variant=self.yes_variant)
                    yield Button("No", id="btn-no")

    def on_mount(self) -> None:
        # A query, not query_one: the screen may already have been closed
        # (and emptied) by the time its Mount is handled.
        focused = "#btn-yes" if self.safe_answer else "#btn-no"
        if self.default_index == 0:
            focused = "#btn-yes"
        elif self.default_index is not None:
            focused = f"#btn-other-{self.default_index - 1}"
        for button in self.query(focused):
            button.focus()

    def action_cancel(self) -> None:
        """Escape: the answer a stray key should give."""
        self.dismiss(self.safe_answer)

    def action_escape(self) -> None:
        self.action_cancel()

    def action_yes(self) -> None:
        self.dismiss(True)

    def action_no(self) -> None:
        self.dismiss(False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        pressed = event.button.id or ""
        if pressed.startswith("btn-other-"):
            self.chosen_other = int(pressed.removeprefix("btn-other-"))
        self.dismiss(pressed != "btn-no")


class FieldsDialog[ResultT = dict[str, Any]](ModalDialog[ResultT | None]):
    """A config-driven form: one compact row per DialogField, scrolling if the
    terminal is short (Save/Cancel stay put). Dismisses with {key: value} for
    every non-info field, or None if cancelled. `validate` gets the finished
    dict and returns an error message, or None if it's fine. `save_label`
    names the button that completes it ("Save", "Create"...). With `build`,
    it dismisses with `build(values)` instead (e.g. a finished record). With
    `confirm`, saving first opens the screen it returns for the values (a
    ConfirmScreen) and the form stays open unless that answers yes.

    Fields can depend on each other while the form is open: a field's
    `show_if` shows/hides it, and `live` (markup, from the current values)
    fills a line above the error, both refreshed on every change; a
    field's `fills` suggests other fields' values when the user changes
    it."""

    DEFAULT_CSS = """
    FieldsDialog {
        align: center middle;
    }

    #fields-dialog {
        width: 84;
        max-width: 100%;
        height: auto;
        max-height: 100%;
        padding: 1 2;
    }

    #fields-scroll {
        height: auto;
    }

    .fd-field {
        width: 100%;
        height: auto;
    }

    .fd-row {
        width: 100%;
        height: 1;
    }

    .fd-label {
        width: 30;
    }

    .fd-row Input, .fd-row Select, .fd-row .fd-picker {
        width: 1fr;
    }

    .fd-row .fd-picker {
        content-align: left middle;
        text-align: left;
    }

    /* A number needs a few columns, not the row: a short well breaks up a
       long form's run of fields. */
    .fd-row Input.fd-number {
        width: 10;
    }

    .fd-value {
        width: 1fr;
        color: $text-muted;
    }

    .fd-note {
        height: auto;
    }

    .fd-area-label {
        margin-top: 1;
    }

    .fd-area {
        height: 6;
    }

    .fd-hint {
        color: $text-muted;
        height: auto;
    }

    /* A field's hint sits under the field, past its label (.fd-label). */
    .fd-row-hint {
        padding-left: 30;
    }

    #fields-live {
        height: auto;
        margin-top: 1;
    }

    #fields-live.inspector {
        border: round $primary-darken-1;
        border-title-color: $text-muted;
        padding: 0 1;
    }

    #fields-error {
        color: $error;
        height: auto;
    }

    #fields-buttons {
        width: 100%;
        height: auto;
        margin-top: 1;
    }
    """

    # Without `build` the dialog dismisses with its values dict, so it can
    # only be a FieldsDialog[dict[str, Any]]; with `build`, whatever that
    # returns. (The overloads let pyright catch a FieldsDialog[Record] that
    # forgot its `build`.)
    @overload
    def __init__(
        self: FieldsDialog[dict[str, Any]],
        title: str,
        fields: list[DialogField],
        *,
        validate: Callable[[dict[str, Any]], str | None] | None = None,
        live: Callable[[dict[str, Any]], str] | None = None,
        save_label: str = "Save",
        build: None = None,
        confirm: Callable[[dict[str, Any]], Screen[bool]] | None = None,
        inspector: str = "",
        cancel_label: str = "Cancel",
        preview: Callable[[dict[str, Any]], Screen[None]] | None = None,
    ) -> None: ...

    @overload
    def __init__(
        self,
        title: str,
        fields: list[DialogField],
        *,
        validate: Callable[[dict[str, Any]], str | None] | None = None,
        live: Callable[[dict[str, Any]], str] | None = None,
        save_label: str = "Save",
        build: Callable[[dict[str, Any]], ResultT],
        confirm: Callable[[dict[str, Any]], Screen[bool]] | None = None,
        inspector: str = "",
        cancel_label: str = "Cancel",
        preview: Callable[[dict[str, Any]], Screen[None]] | None = None,
    ) -> None: ...

    def __init__(
        self,
        title: str,
        fields: list[DialogField],
        *,
        validate: Callable[[dict[str, Any]], str | None] | None = None,
        live: Callable[[dict[str, Any]], str] | None = None,
        save_label: str = "Save",
        build: Callable[[dict[str, Any]], ResultT] | None = None,
        confirm: Callable[[dict[str, Any]], Screen[bool]] | None = None,
        inspector: str = "",
        cancel_label: str = "Cancel",
        preview: Callable[[dict[str, Any]], Screen[None]] | None = None,
    ) -> None:
        super().__init__()
        self.title_text = title
        #: The screen the Preview button opens for the values as they
        #: stand, if the form has one; nothing is saved.
        self.preview = preview
        self.fields = fields
        self.validate = validate
        self.live = live
        self.save_label = save_label
        self.build = build
        self.confirm = confirm
        self.inspector = inspector
        self.cancel_label = cancel_label
        self._picked: dict[str, Any] = {}  # "picker" fields' current values
        # The value each `fills` field last filled from (or opened with).
        self._filled_from: dict[str, Any] = {}

    def compose(self) -> ComposeResult:
        with Vertical(id="fields-dialog", classes="dialog-box"):
            yield Label(self.title_text, id="fields-title", classes="dialog-title")
            # The scroll itself never takes focus, so the first field has it
            # as the form opens and typing goes there (found
            # signing in over SSH, where the first letters went nowhere).
            with VerticalScroll(id="fields-scroll", can_focus=False):
                for spec in self.fields:
                    with Vertical(classes="fd-field", id=f"fdw-{spec.key}"):
                        yield from self._widgets(spec)
            if self.live is not None:
                live = Static("", id="fields-live")
                if self.inspector:
                    live.add_class("inspector")
                    live.border_title = self.inspector
                yield live
            yield Static("", id="fields-error")
            with Horizontal(id="fields-buttons"):
                yield Button(self.save_label, id="btn-save", variant="success")
                yield Button(self.cancel_label, id="btn-cancel")
                if self.preview is not None:
                    yield Button("Preview", id="btn-preview")

    def _widgets(self, spec: DialogField) -> ComposeResult:
        widget_id = f"fld-{spec.key}"
        if spec.kind == "area":
            yield Label(spec.label, classes="fd-area-label")
            yield TextArea(str(spec.value or ""), id=widget_id, classes="fd-area")
            if spec.hint:
                yield Static(spec.hint, classes="fd-hint")
            return
        if spec.kind == "info" and not spec.label:
            # A note of its own spans the form and wraps.
            yield Static(escape(str(spec.value)), classes="fd-value fd-note")
            if spec.hint:
                yield Static(spec.hint, classes="fd-hint")
            return
        with Horizontal(classes="fd-row"):
            yield Label(spec.label, classes="fd-label")
            if spec.kind in ("text", "secret"):
                yield Input(
                    value=str(spec.value or ""),
                    placeholder=spec.placeholder,
                    password=spec.kind == "secret",
                    id=widget_id,
                    compact=True,
                )
            elif spec.kind in ("int", "optint"):
                yield Input(
                    value="" if spec.value is None else str(spec.value),
                    placeholder=spec.placeholder,
                    type="integer",
                    id=widget_id,
                    classes="fd-number",
                    compact=True,
                )
            elif spec.kind == "optfloat":
                yield Input(
                    value="" if spec.value is None else str(spec.value),
                    placeholder=spec.placeholder,
                    type="number",
                    id=widget_id,
                    classes="fd-number",
                    compact=True,
                )
            elif spec.kind == "select":
                options, chosen = fs.select_choices(spec)
                current = Select.NULL if chosen is None else chosen
                yield Select(
                    options,
                    value=current,
                    allow_blank=spec.allow_blank,
                    prompt=spec.placeholder or "(none)",
                    id=widget_id,
                    compact=True,
                )
            elif spec.kind == "check":
                yield Checkbox("", value=bool(spec.value), id=widget_id, compact=True)
            elif spec.kind == "picker":
                self._picked[spec.key] = spec.value
                yield Button(
                    self._picker_label(spec),
                    id=widget_id,
                    compact=True,
                    classes="fd-picker",
                )
            else:  # info
                yield Static(escape(str(spec.value)), classes="fd-value")
        if spec.hint:
            yield Static(spec.hint, classes="fd-hint fd-row-hint")

    def on_mount(self) -> None:
        self._fit()
        values = self.current_values()
        self._filled_from = {f.key: values.get(f.key) for f in self.fields if f.fills}
        self._react()
        self._opened_with = self.current_values()

    def on_resize(self) -> None:
        self._refit()

    def _fit(self) -> None:
        """Cap the scrolling region so the title, live and error lines and
        the buttons always stay on screen, however short the terminal is."""
        reserved = 11
        if self.live is not None:
            # Its margin, and however many rows it wraps to (its border
            # included, as an inspector).
            live = self.query_one("#fields-live")
            reserved += 1 + max(1, live.outer_size.height)
        self.query_one("#fields-scroll").styles.max_height = max(
            4, self.size.height - reserved
        )

    @while_open
    def _refit(self) -> None:
        """_fit again once the live line has rewrapped -- unless the form
        has been closed in the meantime."""
        self._fit()

    def _read(self, spec: DialogField) -> Any:
        """A (non-info) field's value as its widget holds it: stripped text
        for text, number and area fields, None for a blank select."""
        if spec.kind == "picker":
            return self._picked.get(spec.key)
        widget_id = f"#fld-{spec.key}"
        if spec.kind == "select":
            value = self.query_one(widget_id, Select).value
            return value if isinstance(value, str) else None
        if spec.kind == "check":
            return self.query_one(widget_id, Checkbox).value
        if spec.kind == "area":
            # Only the end: an indented first line (a Markdown list) stays.
            return self.query_one(widget_id, TextArea).text.rstrip()
        return self.query_one(widget_id, Input).value.strip()  # text, numbers

    def current_values(self) -> dict[str, Any]:
        """Every non-info field's value as it stands, leniently: a number
        that doesn't parse (yet) is None; nothing is validated."""
        return fs.current_values(self.fields, self._read)

    def _picker_label(self, spec: DialogField) -> str:
        value = self._picked.get(spec.key)
        if value in (None, ""):
            return escape(spec.placeholder or "(choose...)")
        return escape(spec.display(value) if spec.display else str(value))

    def _open_picker(self, spec: DialogField) -> None:
        def handle_choice(choice: Any) -> None:
            if choice is None:
                return
            self._picked[spec.key] = choice
            self.query_one(f"#fld-{spec.key}", Button).label = self._picker_label(spec)
            self._react()

        if spec.picker is not None:
            self.app.push_screen(spec.picker(self._picked.get(spec.key)), handle_choice)
        elif spec.choose is not None:
            # The core's own steps, when the terminal has no screen of its
            # own for this field.
            # cycle: steps builds on FieldsDialog.
            from .steps import run_steps

            run_steps(
                self.app,
                fs.first_choice(
                    spec, self._picked.get(spec.key), self.current_values()
                ),
                lambda end: handle_choice(
                    end.value if isinstance(end, Picked) else None
                ),
            )

    def _write(self, spec: DialogField, value: Any) -> None:
        """Put `value` in a field's widget (a select's only if it's one of
        its options)."""
        widget_id = f"#fld-{spec.key}"
        if spec.kind == "select":
            select = self.query_one(widget_id, Select)
            if value is None and spec.allow_blank:
                select.clear()
            elif any(option == value for _, option in spec.options):
                select.value = value
        elif spec.kind == "check":
            self.query_one(widget_id, Checkbox).value = bool(value)
        elif spec.kind == "area":
            self.query_one(widget_id, TextArea).text = (
                "" if value is None else str(value)
            )
        elif spec.kind in ("text", "secret", "int", "optint", "optfloat"):
            self.query_one(widget_id, Input).value = "" if value is None else str(value)

    def _fill(self) -> None:
        """Run the `fills` of each field the user has changed since it last
        filled (or since the form opened)."""
        for spec in self.fields:
            if spec.fills is None:
                continue
            values = self.current_values()
            if values.get(spec.key) == self._filled_from.get(spec.key):
                continue
            self._filled_from[spec.key] = values.get(spec.key)
            by_key = {f.key: f for f in self.fields}
            for key, value in spec.fills(values).items():
                if key in by_key:
                    self._write(by_key[key], value)

    def _react(self) -> None:
        """Show/hide fields and refresh the live line for the current values."""
        if self._filled_from:
            self._fill()
        if self.live is None and not any(f.show_if for f in self.fields):
            return
        values = self.current_values()
        for spec in self.fields:
            if spec.show_if is not None:
                self.query_one(f"#fdw-{spec.key}").display = fs.shown(spec, values)
        if self.live is not None:
            self.query_one("#fields-live", Static).update(self.live(values))
            self.call_after_refresh(self._refit)

    def on_select_changed(self, event: Select.Changed) -> None:
        self._react()

    def on_input_changed(self, event: Input.Changed) -> None:
        self._react()

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        # A many-line field feeds the live line and inspector as a
        # one-line field does.
        self._react()

    def on_checkbox_changed(self, event: Checkbox.Changed) -> None:
        self._react()

    def on_key(self, event: events.Key) -> None:
        """Delete or Backspace on a "picker" field that may be blank clears
        it."""
        if event.key not in ("delete", "backspace"):
            return
        focused = self.focused
        if not isinstance(focused, Button) or not focused.has_class("fd-picker"):
            return
        key = (focused.id or "").removeprefix("fld-")
        spec = next((f for f in self.fields if f.key == key), None)
        if spec is None or not spec.allow_blank:
            return
        event.stop()
        self._picked[key] = None
        focused.label = self._picker_label(spec)
        self._react()

    def action_cancel(self) -> None:
        """Cancel, or ask first if that would lose changes (a calculator's
        Close has none to lose)."""
        unsaved = (
            self.cancel_label == "Cancel" and self.current_values() != self._opened_with
        )
        if not unsaved:
            super().action_cancel()
            return

        def answered(leave: bool | None) -> None:
            if leave:
                super(FieldsDialog, self).action_cancel()

        self.app.push_screen(
            ConfirmScreen(
                "Leave without saving? Your changes won't be kept.",
                yes_label="Discard Changes",
            ),
            answered,
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.action_cancel()
        elif event.button.id == "btn-save":
            self._save()
        elif event.button.id == "btn-preview" and self.preview is not None:
            event.stop()
            self.app.push_screen(self.preview(self.current_values()))
        else:
            key = (event.button.id or "").removeprefix("fld-")
            spec = next(
                (f for f in self.fields if f.key == key and f.kind == "picker"), None
            )
            if spec is not None and (
                spec.picker is not None or spec.choose is not None
            ):
                event.stop()
                self._open_picker(spec)

    def _save(self) -> None:
        error = self.query_one("#fields-error", Static)
        try:
            result = fs.result(self.fields, self._read)
        except fs.FieldError as problem:
            error.update(str(problem))
            return
        problem = self.validate(result) if self.validate else None
        if problem:
            error.update(problem)
            return
        # Without `build`, ResultT is the dict itself (see the overloads).
        value = self.build(result) if self.build else cast(ResultT, result)
        if self.confirm is None:
            self.dismiss(value)
            return

        def answered(confirmed: bool | None) -> None:
            if confirmed:
                self.dismiss(value)

        self.app.push_screen(self.confirm(result), answered)
