"""What the panel's "Copy changes" and "Save pictures" ask for: the changes as
a list to build from, and the app before and after them."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from itertools import count
from pathlib import Path
from typing import Protocol

from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QFileDialog

from armarius.gui.window import MainWindow
from armarius.seats import TABLE

from .address import screen_of, screen_words
from .change_list import AnyChange, ChangeList, Look, SharedChange
from .panel import MODES, TweakerPanel, changes_words

#: Qt's WebP writer keeps every pixel as it is only at this quality.
_LOSSLESS = 100
#: The longest a screen is named in a file's name.
_NAME_ROOM = 60


class Holder(Protocol):
    """Who has the app's window and the changes to it."""

    @property
    def window(self) -> MainWindow: ...

    @property
    def changes(self) -> ChangeList: ...

    def look_again(self) -> None: ...

    def pictures(self) -> tuple[QPixmap, QPixmap]:
        """The app's window without the changes and with them."""
        ...

    def with_changes[T](self, read: Callable[[], T]) -> T:
        """What `read` gives while the app shows the changes."""
        ...


class Handover:
    def __init__(self, panel: TweakerPanel, holder: Holder) -> None:
        self._panel, self._holder = panel, holder
        #: Asks for the folder to save in; None where none is chosen.
        self.choose_folder: Callable[[], Path | None] = self._ask_folder
        #: The changes as they were last copied or saved.
        self._handed: tuple[AnyChange, ...] = ()
        #: What became of the last list or pictures asked for.
        self._said = ""
        panel.copy_changes.clicked.connect(self._copy)
        panel.save_pictures.clicked.connect(self._save)

    @property
    def copied(self) -> bool:
        """Whether the changes, if any, are just as they were handed over."""
        changes = self._holder.changes.changes
        return bool(changes) and changes == self._handed

    def forget(self) -> None:
        """Say nothing of what was asked for."""
        self._said = ""

    def show(self) -> None:
        self._panel.show_handover(self._said)

    def _copy(self) -> None:
        if self._has_changes("copy"):
            QApplication.clipboard().setText(self._holder.with_changes(self._listing))
            self._hand_over("")

    def _save(self) -> None:
        if not self._has_changes("save"):
            return
        if (folder := self.choose_folder()) is None:
            return
        before, after = self._holder.pictures()
        words = self._holder.with_changes(self._listing)
        try:
            stem = _claim(folder, self._holder.window)
            _write(folder, stem, before, after, words)
        except OSError:
            self._say("Nothing was saved: the folder can't be written to.")
            return
        self._hand_over(f"Saved 2 pictures and the list as “{stem}”.")

    def _has_changes(self, to: str) -> bool:
        """Whether there are changes; if not, it says there are none `to` copy
        or save."""
        self._holder.look_again()
        if not self._holder.changes.changes:
            self._say(f"There are no changes to {to}.")
            return False
        return True

    def _hand_over(self, said: str) -> None:
        self._handed = self._holder.changes.changes
        self._say(said)

    def _say(self, said: str) -> None:
        self._said = said
        self._holder.look_again()

    def _listing(self) -> str:
        window = self._holder.window
        mode, size = MODES[window.dark].lower(), window.size()
        viewer = "a player" if window.viewer == TABLE else "the Storyguide"
        tried = (
            f"Tried in {window.theme.name}, {mode},"
            f" {size.width()} × {size.height()}, as {viewer}"
        )
        return listing(self._holder.changes.told, tried)

    def _ask_folder(self) -> Path | None:
        title = "Choose the Folder to Save In"
        chosen = QFileDialog.getExistingDirectory(self._panel, title)
        return Path(chosen) if chosen else None


def _claim(folder: Path, window: MainWindow) -> str:
    """The name for the files of one save in `folder`, which no other save can
    take: the empty list is there from now on."""
    while True:
        stem = _stem(folder, window)
        try:
            _list_in(folder, stem).touch(exist_ok=False)
        except FileExistsError:
            continue
        return stem


def _list_in(folder: Path, stem: str) -> Path:
    return folder / f"{stem}-changes.txt"


def _stem(folder: Path, window: MainWindow) -> str:
    """What the files saved in `folder` are named, before what each is: the
    first number no file there starts with, the screen and the mode."""
    taken = [each.name for each in folder.iterdir()]
    numbers = (f"{number:02}-" for number in count(1))
    number = next(n for n in numbers if not any(name.startswith(n) for name in taken))
    _, *crumbs, chapter = screen_of(window)
    screen = f"{crumbs[-1]} {chapter or ''}".lower()
    named = re.sub(r"[\W_]+", "-", screen)[:_NAME_ROOM].strip("-")
    return f"{number}{named}-{MODES[window.dark].lower()}"


def _write(
    folder: Path, stem: str, before: QPixmap, after: QPixmap, words: str
) -> None:
    """Save both pictures and the list as the claimed `stem`, or raise OSError
    and leave none."""
    pictures = {"1-before": before, "2-after": after}
    paths = {folder / f"{stem}-{what}.webp": shot for what, shot in pictures.items()}
    changes = _list_in(folder, stem)
    try:
        for path, shot in paths.items():
            if not shot.save(str(path), "webp", _LOSSLESS):
                raise OSError(f"could not save {path}")
        changes.write_text(words, encoding="utf-8")
    except OSError:
        for path in (*paths, changes):
            path.unlink(missing_ok=True)
        raise


def listing(told: Sequence[tuple[AnyChange, bool]], tried: str) -> str:
    """The changes, each with whether it was applied, under the screens they
    are on and in the order they were made; `tried` says how the app was shown."""
    shared: list[str] = []
    screens: dict[str, list[str]] = {}
    for change, applied in told:
        if isinstance(change, SharedChange):
            shared.append(_line(change.describe(), applied=applied))
            continue
        target = change.target
        thing = f"{target.title}, in “{target.room}”" if target.room else target.title
        reach = ""
        if isinstance(change, Look):
            reach = "  (this one only)" if target.only else "  (all alike)"
        line = _line(f"{thing}: {change.done}{reach}", applied=applied)
        screens.setdefault(screen_words(target.chosen.screen), []).append(line)
    groups = ({"Whole app": shared} if shared else {}) | screens
    head = f"UI tweaker: {changes_words(len(told))}\n{tried}\n"
    return "\n".join(
        [head, *("\n".join([name, *each, ""]) for name, each in groups.items())]
    )


def _line(words: str, *, applied: bool) -> str:
    # One change is one line, whatever the thing reads.
    words = " ".join(words.splitlines())
    return f"- {words}" if applied else f"- {words}  [not applied]"
