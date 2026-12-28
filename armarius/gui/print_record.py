"""Print to PDF and Export as Markdown on a character's sheet: ask how, write
the file, and say where it went.

Pattern: Strategy as plain functions: both ask, read and save the same way,
and each hands `_save` what writes its own kind of file.
"""

from __future__ import annotations

from collections.abc import Callable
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
    SheetView,
    file_stem,
    printed_sheet,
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
    kept = settings.load_settings().get(KEPT)
    box = _ask(window, PrintForm(character_id=sheet.id, kept=kept).request)
    if box is None or box.outcome is None:
        return
    # The sheet prints all the same if the answers can't be kept.
    with suppress(OSError):
        answers = {key: now for key, now in box.answers.items() if key != "copy"}
        settings.update_settings(**{KEPT: answers})
    options = replace(box.outcome, dark=window.dark)
    title = f"Print {sheet.name} to PDF"
    start = paths.exports_dir() / f"{file_stem(sheet.name)}.pdf"
    with suppress(OSError):  # any folder can be picked without it
        start.parent.mkdir(parents=True, exist_ok=True)
    kinds = "PDF files (*.pdf)"
    chosen, _ = QFileDialog.getSaveFileName(window, title, str(start), kinds)
    if not chosen:
        return
    path = Path(chosen)

    def pdf(doc: Document) -> tuple[bytes, str]:
        written, pages = print_documents(doc.title, [doc], options)
        said = f"{pages} page{'s' if pages != 1 else ''} saved to {path}."
        return written, said

    _save(window, sheet, options, path, "Print to PDF", pdf)


def export_markdown(window: MainWindow, sheet: SheetView) -> None:
    """Ask which copy of `sheet` to write as Markdown, and to which file."""
    kept = settings.load_settings().get(KEPT)
    folder = paths.exports_dir()
    form = MarkdownForm(character_id=sheet.id, folder=folder, kept=kept)
    box = _ask(window, form.request)
    if box is None or (file := box.outcome) is None:
        return

    def markdown(doc: Document) -> tuple[bytes, str]:
        said = f"Exported {sheet.name} as Markdown to {file.path}."
        return markdown_sheet.render(doc).encode(), said

    _save(window, sheet, file.options, file.path, "Export as Markdown", markdown)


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


def _save(
    window: MainWindow,
    sheet: SheetView,
    options: PrintOptions,
    path: Path,
    title: str,
    write: Callable[[Document], tuple[bytes, str]],
) -> None:
    """Have `write` make the file at `path` of `sheet` as it now is, and say
    what came of it under `title`."""
    if (saga := window.saga) is None:
        return
    on = saga.reader, window.viewer, sheet.id
    doc = window.reading(lambda: printed_sheet(*on, window.loaded_catalog(), options))
    if doc is None:
        return
    data, said = write(doc)
    try:
        settings.write_whole(path, data)
    except OSError as error:
        said = f"Couldn't write {path.name}: {error.strerror or error}"
    window.tell(title, said)
