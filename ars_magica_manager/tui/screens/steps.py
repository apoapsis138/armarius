"""Running the core's command steps (commands.py) in the terminal: a Form
as a FieldsDialog, a Choose as a searchable list (`ChooseScreen`, F3
listing what isn't offered too) or, for a menu, a short numbered list
(MenuScreen), a Confirm as a ConfirmScreen, a ChooseFile as the
list of files (CsvFilePickerScreen); an Act runs at once and a Refuse is shown as a warning. The desktop runs the same
steps in its own dialogs (gui/forms.py), so a button whose steps live in
the core behaves the same in both."""

from __future__ import annotations

from collections.abc import Callable, Collection
from pathlib import Path
from typing import Any, ClassVar

from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.screen import Screen
from textual.widgets import Input, Static

from ... import hosting
from ...commands import (
    RECENT,
    Choice,
    Choose,
    ChooseFile,
    Empty,
    Finished,
    Form,
    Go,
    Other,
    Outcome,
    PickerKind,
    PickerMemory,
    Question,
    Refuse,
    Then,
    bar,
    counted,
    heading,
    in_headings,
    name_first,
    passes,
    picker_memory,
    remembered,
    restored,
    steps,
    waiting,
)
from ..heraldry import beside
from .fields import FieldsDialog
from .filter_row import FilterRow
from .handout_reading import HandoutReading
from .pickers import CsvFilePickerScreen, SearchablePickerScreen
from .prompts import ConfirmScreen, MenuScreen, terminal_fields


class ChooseScreen(SearchablePickerScreen[int, int | None]):
    """A core Choose: its choices, searchable, with the highlighted one's
    details under the list; F3 lists the ones not offered too (each marked
    with why), and F4 reads the highlighted one in full (Choice.read). A
    Choose with filters gets a drop-down for each above the list (F2 steps
    through the first), the list headed by each entry's
    value of the first, and its recent entries first while nothing narrows
    it. Dismisses with the chosen entry's index into its entries, or None
    (`value_of` gives the value)."""

    LIST_VIEW_ID: ClassVar[str] = "choose-list"
    DETAILS_HEIGHT: ClassVar[int] = 10

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("f2", "next_filter_value", "Next filter value", show=False),
        # Named in the preview of an entry that has a page to read (a
        # picker has no Footer), so moving the highlight rebuilds no keys.
        Binding("f4", "read_in_full", "Read in full", show=False),
    ]

    #: The line a readable entry's preview ends with.
    READ_HINT: ClassVar[str] = "[dim]F4: Read in full shows all of it.[/]"

    def __init__(
        self,
        step: Choose,
        choices: list[Choice],
        *,
        memory: PickerMemory | None = None,
    ) -> None:
        super().__init__(
            step.title,
            empty_message=step.empty,
            things=step.things,
            search_hint=step.search_hint,
        )
        self.step = step
        self.choices = choices
        self.others = step.others() if step.others is not None else []
        self.recent = step.recent() if step.recent is not None else []
        self._narrowed = bool(self.others)
        #: The filters offered, from the step's declaration (commands.bar).
        self.filters = bar(step, choices, self.others)
        #: The app's memory of each picker's filters, which this one opens
        #: with and keeps its own in under its id (commands.PickerMemory);
        #: none for a picker that declares no id.
        self.memory = memory if step.picker else None
        kept = self.memory.get(step.picker) if self.memory is not None else None
        had = restored(self.filters, kept, choices, self.others)
        #: The values remembered that only F3's entries offer
        #: (commands.waiting), chosen once F3 lists them.
        self._waiting = waiting(self.filters, had, choices)
        #: The filter row over the list (filter_row), when it has filters.
        self.row = FilterRow(
            self.filters,
            choices,
            prefix="choose",
            chosen=had | dict.fromkeys(self._waiting),
        )

    def _remember(self, forgotten: Collection[str] = ()) -> None:
        """Keep the filters chosen in the app's memory, for the next time
        this picker opens; one left off the row, or waiting for F3, keeps
        what it had (commands.remembered), unless `forgotten` (a value
        waiting for F3 that Clear filters let go)."""
        # A value waiting for F3 goes once another is chosen.
        self._waiting = {
            n: v for n, v in self._waiting.items() if self.chosen[n] is None
        }
        if self.memory is not None and self.filters:
            picker = self.step.picker
            self.memory[picker] = remembered(
                self.memory.get(picker),
                self.chosen,
                (self.row.shown() - set(self._waiting)) | set(forgotten),
            )

    @property
    def chosen(self) -> dict[str, Any]:
        """What each filter wants, by name (its blank: any)."""
        return self.row.chosen

    def _all(self) -> list[Choice]:
        return [*self.choices, *self.others, *self.recent]

    def _is_recent(self, entry: int) -> bool:
        return entry >= len(self.choices) + len(self.others)

    def _load_entries(self) -> list[int]:
        return list(range(len(self._all())))

    def _in_play(self, entry: int) -> bool:
        # The others are marked already (commands.not_offered).
        return True

    def _adds_more(self) -> bool:
        return bool(self.others)

    def _filtering(self) -> bool:
        return self.row.narrowed()

    def _listed(self) -> list[Choice]:
        """The entries listed: the offered, and with F3 the others too."""
        return [*self.choices, *(self.others if self._show_other_books else [])]

    def _candidates(self) -> list[int]:
        self._other_books = len(self.others)
        listed = self._listed()
        found = [
            entry
            for entry in in_headings(
                self.step, listed, len(self.choices), filters=self.filters
            )
            if passes(listed[entry], self.chosen, self.filters)
        ]
        if self._filtering():
            return found
        return [entry for entry in self._entries if self._is_recent(entry)] + found

    def _match(self, entries: list[int], needle: str) -> list[int]:
        """Those the search matches, and the action entries whatever is
        typed; the ones whose name has each word first under each heading
        (name_first, as the desktop ranks)."""
        every = self._all()
        kept = [entry for entry in entries if not self._is_recent(entry)]
        typed = set(super()._match(kept, needle))
        found = [entry for entry in kept if entry in typed or every[entry].action]
        offered = len(self.choices)
        order = name_first(
            [every[e] for e in found],
            needle.split(),
            [heading(self.step, every[e], e < offered) for e in found],
        )
        return [found[i] for i in order]

    def _filled(self, shown: list[int]) -> None:
        if self.filters:
            every = self._all()
            self.row.show_count(
                counted([every[e] for e in shown if not self._is_recent(e)]),
                counted(self._listed()),
            )

    def action_toggle_other_books(self) -> None:
        super().action_toggle_other_books()
        if self.filters and self.row.offer(self._listed()):
            self._remember()
            self.run_worker(self._refilter(), exclusive=True, group="picker-books")
        if self._show_other_books and self._waiting:
            # The values remembered that only these entries offer.
            wanted, self._waiting = self._waiting, {}
            self.row.choose(wanted)

    def _heading(self, entry: int) -> str:
        if self._is_recent(entry):
            return RECENT
        return heading(self.step, self._all()[entry], entry < len(self.choices))

    def _compose_filters(self) -> ComposeResult:
        if self.filters:
            yield self.row

    def _has_filters(self) -> bool:
        return bool(self.filters and self.row.shown())

    async def _refilter(self) -> None:
        await self._render_list(self.query_one("#picker-search", Input).value)

    def action_next_filter_value(self) -> None:
        """The first filter's next value, after the last back to any."""
        if self.filters:
            self.row.next_value()

    async def on_filter_row_changed(self, event: FilterRow.Changed) -> None:
        event.stop()
        # Clear filters lets go of a value waiting for F3 too.
        forgotten = set(self._waiting) if event.cleared else set()
        if event.cleared:
            self._waiting = {}
        self._remember(forgotten)
        await self._refilter()

    def _update_books_note(self) -> None:
        if not self._narrowed:
            return
        shown = "listed (F3 hides them)" if self._show_other_books else "hidden"
        hint = "" if self._show_other_books else " (F3 shows them)"
        self.query_one("#picker-books", Static).update(
            f"{len(self.others)} not offered here {shown}{hint}"
        )

    def _search_text(self, entry: int) -> str:
        choice = self._all()[entry]
        return f"{choice.label} {choice.search}"

    def _label_for(self, entry: int) -> str:
        choice = self._all()[entry]
        return f"[i]{choice.label}[/]" if choice.action else choice.label

    def _is_action(self, entry: int) -> bool:
        return self._all()[entry].action

    def _item_id(self, entry: int) -> str:
        return f"choice-{entry}"

    def _details(self, entry: int) -> str:
        choice = self._all()[entry]
        if choice.read is None:
            return choice.detail
        return f"{choice.detail}\n\n{self.READ_HINT}"

    def _on_entry_selected(self, entry: int) -> None:
        self.dismiss(entry)

    def action_read_in_full(self) -> None:
        """The highlighted entry's page, full screen over the picker (a
        long catalog entry); Esc comes back to the list as it was. An
        entry with nothing to read does nothing."""
        option = self._option_list().highlighted_option
        entry = self._by_item_id.get(option.id) if option and option.id else None
        read = self._all()[entry].read if entry is not None else None
        if read is not None:
            reading = read()
            self.app.push_screen(HandoutReading(reading.laid, reading.help_id))

    def value_of(self, index: int) -> Any:
        return self._all()[index].value


def run_steps(
    app: App[Any],
    step: object,
    done: Callable[[object], None],
    notify: Callable[[str, str], None] | None = None,
    opened: Callable[[Any], None] | None = None,
) -> None:
    """Show `step` and each step it leads to (commands.steps); once the
    last is answered, `done(what it ended with)`: a list of notes, a
    commands.Picked value, or None. A commands.Then calls `done(None)` and
    goes on to its step. Cancelling any step stops there (`done` isn't
    called); a Refuse or an empty list is told with `notify(title, why)` (a
    warning by default) and stops too, as it changed nothing; a Go calls
    `opened(ref)` (nothing, by default). Only a run that changed the saga
    calls `done` (commands.saves)."""

    def warn(title: str, why: str) -> None:
        if notify is not None:
            notify(title, why)
        else:
            app.notify(why, title=title, severity="warning")

    session = steps(step)

    def resume(given: object) -> None:
        try:
            question = session.send(given)
        except StopIteration as stop:
            outcome: Outcome = stop.value
            if isinstance(outcome, Refuse | Empty):
                warn(
                    outcome.title,
                    outcome.why,
                )
            elif isinstance(outcome, Go):
                if opened is not None:
                    opened(outcome.ref)
            elif isinstance(outcome, Then):
                # The steps so far are kept (saved and redrawn), then the next.
                done(None)
                run_steps(app, outcome.step, done, notify, opened)
            elif isinstance(outcome, Finished):
                done(outcome.end)
            return
        _show(app, question, resume)

    resume(None)


def _show(app: App[Any], step: Question, answer: Callable[[object], None]) -> None:
    """Push the screen that asks `step`; its answer goes to `answer`, and
    backing out sends nothing (the run is dropped)."""
    if isinstance(step, Form) and step.reading is not None:
        # A shown written Handout's copy, read under its Stationery's name:
        # closing it answers with no values.
        reading = HandoutReading(step.reading.laid, step.reading.help_id)
        app.push_screen(reading, lambda _closed: answer({}))
    elif isinstance(step, Form):
        form = step

        def handle_values(values: dict[str, Any] | None) -> None:
            if values is not None:
                answer(values)

        dialog = FieldsDialog(
            form.title,
            terminal_fields(form.fields()),
            validate=form.validate,
            live=_with_picture(form),
            inspector=form.inspector,
            save_label=form.save_label,
            cancel_label=form.cancel_label,
            preview=_reading(form),
        )
        dialog.help_id = form.help_id or None
        app.push_screen(dialog, handle_values)
    elif isinstance(step, Choose) and step.kind is PickerKind.MENU:
        _show_menu(app, step, answer)
    elif isinstance(step, Choose):
        choose = step
        screen = ChooseScreen(choose, choose.choices(), memory=picker_memory(app))
        screen.help_id = choose.help_id or None

        def handle_index(index: int | None) -> None:
            if index is not None:
                answer(screen.value_of(index))

        app.push_screen(screen, handle_index)
    elif isinstance(step, ChooseFile):

        def handle_path(path: Path | None) -> None:
            if path is not None:
                answer(path)

        app.push_screen(
            CsvFilePickerScreen(
                step.title,
                step.start,
                suffix=step.suffixes,
                # A hosted copy browses only the exports folder.
                confined=hosting.confined_chooser(),
            ),
            handle_path,
        )
    else:
        deletes = step.yes_label.startswith(("Delete", "Remove"))
        question = ConfirmScreen(
            step.question,
            yes_label=step.yes_label,
            yes_variant="error" if deletes else "primary",
            other_labels=step.labels[1:],
            default_index=step.default_index,
        )

        def handle_confirmed(confirmed: bool | None) -> None:
            if confirmed:
                other = question.chosen_other
                answer(True if other is None else Other(other))

        app.push_screen(question, handle_confirmed)


#: What picks each entry of a menu, in order.
MENU_LETTERS = "123456789abcdefghijklmnopqrstuvwxyz"


def _show_menu(app: App[Any], step: Choose, answer: Callable[[object], None]) -> None:
    """A menu (commands.PickerKind.MENU) as a short list, each entry
    picked by its number or letter, the highlighted one's detail under
    it. A menu is a short fixed set: a list that can grow long is a
    record picker instead."""
    choices = step.choices()
    if len(choices) > len(MENU_LETTERS):
        raise ValueError(f"{step.title!r}: too long for a menu; ask a record picker")
    # The title, labels and details are markup already, as a list's are.
    menu = MenuScreen(
        step.title,
        [
            (letter, str(index), choice.label)
            for index, (letter, choice) in enumerate(zip(MENU_LETTERS, choices))
        ],
        {str(index): choice.detail for index, choice in enumerate(choices)},
    )
    menu.help_id = step.help_id or None

    def handle_entry(key: str | None) -> None:
        if key is not None:
            answer(choices[int(key)].value)

    app.push_screen(menu, handle_entry)


def _reading(form: Form) -> Callable[[dict[str, Any]], Screen[None]] | None:
    """The screen a form's Preview opens: what the values make, read as
    the terminal shows a Handout (its text under its Stationery's name)."""
    preview = form.preview
    if preview is None:
        return None
    return lambda values: HandoutReading(preview(values).laid)


def _with_picture(form: Form) -> Callable[[dict[str, Any]], str] | None:
    """The form's live line, with its picture (a shield) drawn beside it in
    half-blocks."""
    live, picture = form.live, form.picture
    if picture is None:
        return live
    return lambda values: beside(picture(values), live(values) if live else "")
