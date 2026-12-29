"""Print to PDF and Export as Markdown on a character's sheet, and Print the
Troupe on the saga's page: ask how, write the file, and say where it went.

Pattern: Strategy as plain functions: all ask, read and save the same way,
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
    from .open_saga import OpenSaga
    from .window import MainWindow

#: Reads something for a viewer from a saga and the catalog it is played by.
type _Read[Found] = Callable[[SagaReads, Viewer, Catalog], Found | None]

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
    if (opened := window.saga) is None:
        return
    form = PrintForm(character_id=sheet.id, kept=settings.load_settings().get(KEPT))
    title = f"Print {sheet.name} to PDF"
    box = _ask(window, opened, form.request)
    chosen = _where(
        window, opened, box, title, lambda _saga, _viewer, _catalog: sheet.name
    )
    if chosen is None:
        return
    options, path = chosen

    def pdf(doc: Document) -> tuple[bytes, str]:
        written, pages = print_documents(doc.title, [doc], options)
        said = f"{pages} page{'s' if pages != 1 else ''} saved to {path}."
        return written, said

    read = _one(sheet, options)
    _save(window, opened, read, path, "Print to PDF", pdf)


def print_troupe(window: MainWindow) -> None:
    """Ask how the sheets of everyone with a player are printed, then where the
    one PDF of them is saved."""
    if (opened := window.saga) is None:
        return

    def named(saga: SagaReads, *_: object) -> str:
        return f"{saga.info().name}: The Troupe"

    title, nobody = "Print the Troupe", "The troupe has no player characters to print."
    form = PrintTroupeForm(kept=settings.load_settings().get(KEPT))
    box = _ask(window, opened, form.request, (title, nobody))
    if (chosen := _where(window, opened, box, f"{title} to PDF", named)) is None:
        return
    options, path = chosen

    def read(
        saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> tuple[str, tuple[Document, ...]] | None:
        docs = printed_troupe(saga, viewer, catalog, options)
        return (named(saga), docs) if docs else None

    def pdf(found: tuple[str, tuple[Document, ...]]) -> tuple[bytes, str]:
        written, _ = print_documents(*found, options, bookmarks=True)
        count = len(found[1])
        said = f"{count} character{'s' if count != 1 else ''} saved to {path}."
        return written, said

    _save(window, opened, read, path, title, pdf, nobody)


def _where(
    window: MainWindow,
    opened: OpenSaga,
    box: FormWindow[PrintOptions, PrintOptions] | None,
    title: str,
    named: _Read[str],
) -> tuple[PrintOptions, Path] | None:
    """How `box` was told to print, kept for the next time, and the file then
    chosen, offered as what `named` reads; None if either was closed without an
    answer, or the saga was."""
    if box is None or box.outcome is None:
        return None
    if (name := _reading(window, opened, named)) is None:
        return None
    # The sheet prints all the same if the answers can't be kept.
    with suppress(OSError):
        answers = {key: now for key, now in box.answers.items() if key != "copy"}
        settings.update_settings(**{KEPT: answers})
    options = replace(box.outcome, dark=window.dark)
    path = where_to_save(window, title, f"{file_stem(name)}.pdf", "PDF files (*.pdf)")
    return (options, path) if path else None


def where_to_save(window: MainWindow, title: str, name: str, kinds: str) -> Path | None:
    """The file chosen to save to, offered as `name` in the exports folder; None
    if no file was."""
    start = paths.exports_dir() / name
    with suppress(OSError):  # any folder can be picked without it
        start.parent.mkdir(parents=True, exist_ok=True)
    chosen, _ = QFileDialog.getSaveFileName(window, title, str(start), kinds)
    return Path(chosen) if chosen else None


def export_markdown(window: MainWindow, sheet: SheetView) -> None:
    """Ask which copy of `sheet` to write as Markdown, and to which file."""
    if (opened := window.saga) is None:
        return
    kept = settings.load_settings().get(KEPT)
    folder = paths.exports_dir()
    form = MarkdownForm(character_id=sheet.id, folder=folder, kept=kept)
    box = _ask(window, opened, form.request)
    if box is None or (file := box.outcome) is None:
        return

    def markdown(doc: Document) -> tuple[bytes, str]:
        said = f"Exported {sheet.name} as Markdown to {file.path}."
        return markdown_sheet.render(doc).encode(), said

    read = _one(sheet, file.options)
    _save(window, opened, read, file.path, "Export as Markdown", markdown)


def _reading[Found](
    window: MainWindow, opened: OpenSaga, read: _Read[Found]
) -> Found | None:
    """What `read` finds in one snapshot of `opened`, the catalog it is played
    by included; None once that saga is closed."""
    if window.saga is not opened:
        return None

    def whole() -> Found | None:
        with opened.reader.snapshot():
            return read(opened.reader, window.viewer, window.loaded_catalog())

    return window.reading(whole)


def _ask[Built](
    window: MainWindow,
    opened: OpenSaga,
    request: _Read[FormRequest[Built]],
    nothing: tuple[str, str] | None = None,
) -> FormWindow[Built, Built] | None:
    """Show the box of a form of the saga `opened` and give it back when the
    user is done with it. With no form to ask, show the notice `nothing`, a
    title and words, if there is one, and give None."""

    def make() -> FormRequest[Built] | None:
        return _reading(window, opened, request)

    if (form := make()) is None:
        if nothing and window.saga is opened:
            window.tell(*nothing)
        return None
    box = FormWindow[Built, Built](
        form, make, lambda built: built, window.palette_, window, window.ask
    )
    window.ask(box)
    return box


def _one(sheet: SheetView, options: PrintOptions) -> _Read[Document]:
    """Reads `sheet` as it is printed; nothing once it is gone."""
    return lambda saga, viewer, catalog: printed_sheet(
        saga, viewer, sheet.id, catalog, options
    )


def _save[Found](
    window: MainWindow,
    opened: OpenSaga,
    read: _Read[Found],
    path: Path,
    title: str,
    write: Callable[[Found], tuple[bytes, str]],
    nothing: str = "",
) -> None:
    """Have `write` make the file at `path` of what `read` finds now, and say
    what came of it under `title`; `nothing`, if it finds none."""
    if (found := _reading(window, opened, read)) is None:
        if nothing and window.saga is opened:
            window.tell(title, nothing)
        return
    write_and_tell(window, title, path, *write(found))


def write_and_tell(
    window: MainWindow, title: str, path: Path, data: bytes, said: str
) -> None:
    """Write `data` as the file at `path`, whole or not at all, and say `said`
    under `title`, or why it couldn't be written."""
    try:
        settings.write_whole(path, data)
    except OSError as error:
        said = f"Couldn't write {path.name}: {error.strerror or error}"
    window.tell(title, said)
