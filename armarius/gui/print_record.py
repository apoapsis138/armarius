"""Print to PDF and Export as Markdown on a character's sheet, and Print the
Troupe on the saga's page: ask how, write the file, and say where it went.

Pattern: Strategy as plain functions: all ask, read and save the same way,
and each hands `_save` what writes its own kind of file.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QFileDialog

from .. import markdown_sheet, paths, settings
from ..catalog import Catalog
from ..port import (
    FormRequest,
    MarkdownForm,
    PrintForm,
    PrintTroupeForm,
    SheetView,
    file_stem,
    printed_sheet,
    printed_troupe,
)
from ..print_layout import Document, PrintOptions
from ..seats import Viewer
from ..store import SagaReads
from .form_window import FormWindow
from .print_sheet import print_documents

if TYPE_CHECKING:
    from .window import MainWindow

#: The settings key for the answers given the last time a sheet was printed.
KEPT = "print_options"


def exports(window: MainWindow) -> dict[str, Callable[[SheetView], None]]:
    """What writes a sheet to a file, by the Manage button that does."""
    return {
        "Export as Markdown": partial(export_markdown, window),
        "Print to PDF": partial(print_to_pdf, window),
    }


def print_to_pdf(window: MainWindow, sheet: SheetView) -> None:
    """Ask how `sheet` is printed, then where its PDF is saved."""
    form = PrintForm(character_id=sheet.id, kept=settings.load_settings().get(KEPT))
    title = f"Print {sheet.name} to PDF"
    if (chosen := _ask_print(window, form.request, title, sheet.name)) is None:
        return
    options, path = chosen

    def pdf(docs: Sequence[Document]) -> tuple[bytes, str]:
        written, pages = print_documents(docs[0].title, docs, options)
        said = f"{pages} page{'s' if pages != 1 else ''} saved to {path}."
        return written, said

    _save(window, _one(window, sheet, options), path, "Print to PDF", pdf)


def print_troupe(window: MainWindow) -> None:
    """Ask how the sheets of everyone with a player are printed, then where the
    one PDF of them is saved."""
    if (saga := window.saga) is None:
        return
    form = PrintTroupeForm(kept=settings.load_settings().get(KEPT))
    name = f"{saga.reader.info().name}: The Troupe"
    title = "Print the Troupe to PDF"
    if (chosen := _ask_print(window, form.request, title, name)) is None:
        return
    options, path = chosen

    def read(reader: SagaReads) -> Sequence[Document]:
        return printed_troupe(reader, window.viewer, window.loaded_catalog(), options)

    def pdf(docs: Sequence[Document]) -> tuple[bytes, str]:
        written, _ = print_documents(name, docs, options, bookmarks=True)
        count = f"{len(docs)} character{'s' if len(docs) != 1 else ''}"
        return written, f"{count} saved to {path}."

    none = "The troupe has no player characters to print."
    _save(window, read, path, "Print the Troupe", pdf, none)


def _ask_print(
    window: MainWindow,
    request: Callable[[SagaReads, Viewer, Catalog], FormRequest[PrintOptions] | None],
    title: str,
    name: str,
) -> tuple[PrintOptions, Path] | None:
    """How to print, kept for the next time, then the file to save, offered as
    `name`; None if either is closed without an answer."""
    box = _ask(window, request)
    if box is None or box.outcome is None:
        return None
    # The sheet prints all the same if the answers can't be kept.
    with suppress(OSError):
        answers = {key: now for key, now in box.answers.items() if key != "copy"}
        settings.update_settings(**{KEPT: answers})
    options = replace(box.outcome, dark=window.dark)
    start = paths.exports_dir() / f"{file_stem(name)}.pdf"
    with suppress(OSError):  # any folder can be picked without it
        start.parent.mkdir(parents=True, exist_ok=True)
    kinds = "PDF files (*.pdf)"
    chosen, _ = QFileDialog.getSaveFileName(window, title, str(start), kinds)
    return (options, Path(chosen)) if chosen else None


def export_markdown(window: MainWindow, sheet: SheetView) -> None:
    """Ask which copy of `sheet` to write as Markdown, and to which file."""
    kept = settings.load_settings().get(KEPT)
    folder = paths.exports_dir()
    form = MarkdownForm(character_id=sheet.id, folder=folder, kept=kept)
    box = _ask(window, form.request)
    if box is None or (file := box.outcome) is None:
        return

    def markdown(docs: Sequence[Document]) -> tuple[bytes, str]:
        said = f"Exported {sheet.name} as Markdown to {file.path}."
        return markdown_sheet.render(docs[0]).encode(), said

    read = _one(window, sheet, file.options)
    _save(window, read, file.path, "Export as Markdown", markdown)


def _ask[Built](
    window: MainWindow,
    request: Callable[[SagaReads, Viewer, Catalog], FormRequest[Built] | None],
) -> FormWindow[Built, Built] | None:
    """The box of a form of the open saga, once it is closed; None if there is
    no form to ask."""
    if (saga := window.saga) is None:
        return None

    def make() -> FormRequest[Built] | None:
        return window.reading(
            lambda: request(saga.reader, window.viewer, window.loaded_catalog())
        )

    if (form := make()) is None:
        return None
    box = FormWindow[Built, Built](
        form, make, lambda built: built, window.palette_, window, window.ask
    )
    window.ask(box)
    return box


def _one(
    window: MainWindow, sheet: SheetView, options: PrintOptions
) -> Callable[[SagaReads], Sequence[Document]]:
    """Reads `sheet` as it is printed; nothing once it is gone."""

    def read(reader: SagaReads) -> Sequence[Document]:
        on = reader, window.viewer, sheet.id, window.loaded_catalog()
        doc = printed_sheet(*on, options)
        return () if doc is None else (doc,)

    return read


def _save(
    window: MainWindow,
    read: Callable[[SagaReads], Sequence[Document]],
    path: Path,
    title: str,
    write: Callable[[Sequence[Document]], tuple[bytes, str]],
    none: str = "",
) -> None:
    """Have `write` make the file at `path` of what `read` finds, and say what
    came of it under `title`; `none` if it finds nothing."""
    if (saga := window.saga) is None:
        return
    docs = window.reading(lambda: read(saga.reader))
    if not docs:
        if docs is not None and none:
            window.tell(title, none)
        return
    data, said = write(docs)
    try:
        settings.write_whole(path, data)
    except OSError as error:
        said = f"Couldn't write {path.name}: {error.strerror or error}"
    window.tell(title, said)
