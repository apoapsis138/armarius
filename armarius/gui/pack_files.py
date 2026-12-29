"""Content packs in and out of a saga, from its Saga Content page: choose the
folder or the file, and say what came of it."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtWidgets import QFileDialog

from .. import port
from ..catalog import ReadPack, SharedPack, read_pack, read_pack_file
from ..port import Act, ExportedPack, FormRequest, Told
from .form_window import FormWindow
from .print_record import where_to_save, write_and_tell

if TYPE_CHECKING:
    from .window import MainWindow

EXPORT = "Export Pack"
_KINDS = "Content packs (*.json)"


class PackActs(NamedTuple):
    """What the page's buttons for Content packs do."""

    import_file: Callable[[], object]
    import_folder: Callable[[], object]
    #: Shares the source with that id.
    export: Callable[[str], object]


def pack_acts(window: MainWindow) -> PackActs:
    return PackActs(
        partial(import_file, window),
        partial(import_folder, window),
        partial(export_pack, window),
    )


def import_file(window: MainWindow) -> None:
    """Ask which file a Content pack is, and copy it into the saga."""
    title = "Choose the Content Pack File"
    chosen, _ = QFileDialog.getOpenFileName(window, title, "", _KINDS)
    _bring_in(window, chosen, read_pack_file)


def import_folder(window: MainWindow) -> None:
    """Ask which folder a Content pack is in, and copy it into the saga."""
    title = "Choose the Content Pack's Folder"
    chosen = QFileDialog.getExistingDirectory(window, title)
    _bring_in(window, chosen, read_pack)


def _bring_in(
    window: MainWindow, chosen: str, read: Callable[[Path], ReadPack | SharedPack]
) -> None:
    if not chosen or window.saga is None:
        return
    saga, played_by, viewer = (
        window.saga.reader,
        window.loaded_catalog,
        window.viewer,
    )
    found = window.reading(
        lambda: port.bring_in(Path(chosen), saga, viewer, played_by, read)
    )
    if isinstance(found, Act):
        window.changes.ask_act(found)
    elif found is not None:
        window.tell(found.title, found.words)


def export_pack(window: MainWindow, source_id: str) -> None:
    """Say what sharing the source shares, then ask where its file goes."""
    if (opened := window.saga) is None:
        return

    def read() -> FormRequest[ExportedPack] | Told | None:
        with opened.reader.snapshot():
            catalog = window.loaded_catalog()
            return port.pack_export(opened.reader, window.viewer, catalog, source_id)

    form = window.reading(read)
    if isinstance(form, Told):
        window.tell(form.title, form.words)
        return
    if form is None:
        return
    box = FormWindow[ExportedPack, ExportedPack](
        form, lambda: form, lambda made: made, window.palette_, window, window.ask
    )
    window.ask(box)
    if (made := box.outcome) is None or window.saga is not opened:
        return
    name = f"{port.file_stem(made.title)}.json"
    if path := where_to_save(window, EXPORT, name, _KINDS):
        said = f"{made.title} saved to {path}."
        write_and_tell(window, EXPORT, path, made.text.encode(), said)
