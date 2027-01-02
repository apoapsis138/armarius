"""What the desktop's tests share: its window over a folder of sagas, the
records a saga is made of and what a page says. A file imports a fixture by its
`_fixture` name, with every fixture it takes."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from pathlib import Path

import pytest
from conftest import INFO, new_saga

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QAbstractItemModel, QModelIndex, QPoint, Qt, QTimer
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QTableView,
    QTreeView,
    QWidget,
)

from armarius.commands import SingleWriter
from armarius.commands.writer import Request, Result
from armarius.gui import pictures, waiting
from armarius.gui.form_window import FormWindow
from armarius.gui.pack_files import PackActs
from armarius.gui.widgets import Codex, codex_of
from armarius.gui.widgets.rows import XP_BAR
from armarius.gui.window import MainWindow
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Covenant,
    Record,
    SagaInfo,
    TakenEntry,
)

RECORDS = (
    Covenant(id="cov-1", name="Durenmar"),
    Character(id="char-1", name="Aodhan", concept="Theorist"),
    Character(id="char-2", name="Brigit"),
)
#: For a Saga Content page whose pack buttons go nowhere.
NO_PACKS = PackActs(
    lambda: None, lambda: None, lambda: None, lambda: None, lambda _source: None
)
#: How long a test waits for the single writer (s).
WAIT = 5
#: Creo 5, Ignem 10 and Stamina 1: a Casting Score of 16 (DE p. 213).
FLAMMA = Character(
    id="ch-flamma",
    name="Flamma",
    type="magus",
    concept="Fire maga",
    stamina=1,
    arts=(ArtXp(art="creo", xp=15), ArtXp(art="ignem", xp=55)),
    abilities=(AbilityXp(id="ab_awareness", xp=30, specialty="searching"),),
    spells=(TakenEntry(id="spell_pilum_of_fire"), TakenEntry(id="spell_ember")),
    virtues_and_flaws=(TakenEntry(id="vf_tough"), TakenEntry(id="vf_ash_born")),
)


@pytest.fixture(name="app", scope="session")
def app_fixture() -> QApplication:
    found = QApplication.instance()
    made = found if isinstance(found, QApplication) else QApplication([])
    pictures.register_fonts()
    return made


@pytest.fixture(name="sagas")
def sagas_fixture(tmp_path: Path) -> Path:
    """The save folder, in the test's own data folder."""
    folder = tmp_path / "sagas"
    folder.mkdir()
    return folder


@pytest.fixture(name="window")
def window_fixture(
    app: QApplication, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[MainWindow]:
    # Qt only prints what is raised in a slot, such as a check on an open box.
    raised: list[BaseException] = []

    def keep(_: object, error: BaseException, __: object) -> None:
        raised.append(error)

    monkeypatch.setattr("sys.excepthook", keep)
    made = MainWindow()
    made.show()
    made.activateWindow()
    assert QTest.qWaitForWindowActive(made)  # or its keys do nothing
    yield made
    made.close()
    if raised:
        raise raised[0]


def saga(
    folder: Path, info: SagaInfo = INFO, records: tuple[Record, ...] = RECORDS
) -> Path:
    return new_saga(folder, *records, info=info)


def words(widget: QWidget | None) -> list[str]:
    """What each of `widget`'s labels, then each cell of its tables, says, empty
    ones left out."""
    assert widget is not None
    said = [label.text() for label in widget.findChildren(QLabel)]
    for view in tables(widget):
        model = view.model()
        across = Qt.Orientation.Horizontal
        said += [
            str(model.headerData(column, across) or "")
            for column in range(model.columnCount())
        ]
        for cell in _cells(model, QModelIndex()):
            bar = cell.data(XP_BAR)
            said.append(bar[1] if isinstance(bar, tuple) else str(cell.data() or ""))
    return [each for each in said if each]


def tables(widget: QWidget) -> list[QTableView | QTreeView]:
    return [*widget.findChildren(QTableView), *widget.findChildren(QTreeView)]


def _cells(model: QAbstractItemModel, parent: QModelIndex) -> Iterator[QModelIndex]:
    """Every cell under `parent`, row by row."""
    for row in range(model.rowCount(parent)):
        for column in range(model.columnCount(parent)):
            yield model.index(row, column, parent)
        yield from _cells(model, model.index(row, 0, parent))


def click_row(widget: QWidget | None, name: str) -> None:
    """Click the cell saying `name` in one of `widget`'s tables."""
    assert widget is not None
    for view in tables(widget):
        for cell in _cells(view.model(), QModelIndex()):
            if cell.data() == name:
                view.scrollTo(cell)
                place = view.visualRect(cell).center()
                QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=place)
                return
    raise AssertionError(f"no row says {name!r}")


def row_menu(within: QWidget | None, name: str) -> QMenu | None:
    """Right-click the row saying `name`, or whose card or bar is called it:
    the menu that opens, if any. Close it when done."""
    assert within is not None
    for view in tables(within):
        for cell in _cells(view.model(), QModelIndex()):
            if cell.data() == name:
                _right_click(view.viewport(), view.visualRect(cell).center())
                return _popup()
    custom = Qt.ContextMenuPolicy.CustomContextMenu
    for widget in within.findChildren(QWidget):
        said = widget.accessibleName()
        if widget.contextMenuPolicy() == custom and (
            said == name or said.startswith((f"{name}:", f"{name}."))
        ):
            _right_click(widget, widget.rect().center())
            return _popup()
    raise AssertionError(f"no row is called {name!r} or has a menu")


def _right_click(widget: QWidget, at: QPoint) -> None:
    where = widget.mapToGlobal(at)
    event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, at, where)
    QApplication.sendEvent(widget, event)


def _popup() -> QMenu | None:
    menu = QApplication.activePopupWidget()
    assert menu is None or isinstance(menu, QMenu)
    return menu


def menu_of(within: QWidget | None, name: str) -> list[str]:
    """What the row's menu lists, "---" for a line; none if none opens."""
    menu = row_menu(within, name)
    if menu is None:
        return []
    listed = ["---" if a.isSeparator() else a.text() for a in menu.actions()]
    menu.close()
    return listed


def pick_in_menu(within: QWidget | None, name: str, choice: str) -> None:
    menu = row_menu(within, name)
    assert menu is not None
    (action,) = [a for a in menu.actions() if a.text() == choice]
    menu.close()
    action.trigger()
    QApplication.processEvents()


def click_rail(codex: Codex, name: str) -> None:
    row = codex.chapters().index(name)
    rect = codex.rail.visualItemRect(codex.rail.item(row))
    QTest.mouseClick(
        codex.rail.viewport(), Qt.MouseButton.LeftButton, pos=rect.center()
    )


def open_chapter(window: MainWindow, name: str) -> None:
    """Turn the page on show to its chapter `name`."""
    codex = codex_of(window.page())
    assert codex is not None
    click_rail(codex, name)


def rows(box: FormWindow) -> dict[str, QWidget]:
    """The box's fields, by what their labels say."""
    found: dict[str, QWidget] = {}
    for at in range(box.grid.rowCount()):
        item = box.grid.itemAtPosition(at, 0)
        label = None if item is None else item.widget()
        if isinstance(label, QLabel):
            found[label.text().replace("&", "")] = label.buddy()
    return found


def pick(box: FormWindow, label: str, value: str) -> None:
    field = rows(box)[label]
    assert isinstance(field, QComboBox)
    at = field.findData(value)
    assert at >= 0, value
    field.setCurrentIndex(at)


def typed(box: FormWindow, label: str, words: str) -> None:
    field = rows(box)[label]
    assert isinstance(field, QLineEdit)
    field.selectAll()
    QTest.keyClicks(field, words)


def press(box: FormWindow, button: str) -> None:
    found = [b for b in box.findChildren(QPushButton) if b.text() == button]
    QTest.mouseClick(found[0], Qt.MouseButton.LeftButton)


def buttons_of(within: QWidget, section: str = "") -> dict[str, list[QPushButton]]:
    """The buttons of the section with that key, or of all, by what they say."""
    found: dict[str, list[QPushButton]] = {}
    for each in within.findChildren(QPushButton):
        if not section or str(each.property("place")).startswith(f"('{section}'"):
            found.setdefault(each.text().strip(), []).append(each)
    return found


def button_of(within: QWidget, label: str, section: str = "") -> QPushButton:
    (button,) = buttons_of(within, section).get(label, [])
    return button


def press_on(within: QWidget, label: str, section: str = "") -> None:
    button = button_of(within, label, section)
    assert button.isEnabled()
    button.click()
    QApplication.processEvents()  # the page is drawn again once it is saved


def wait_until(check: Callable[[], bool], timeout_ms: int = 3000) -> bool:
    for _ in range(timeout_ms // 20):
        QApplication.processEvents()
        if check():
            return True
        QTest.qWait(20)
    return check()


def answers(window: MainWindow, *drives: Callable[[QDialog], None]) -> list[str]:
    """Have each box shown next driven by the next of `drives`; what each is
    titled, as it is shown."""
    titles: list[str] = []
    waiting = list(drives)

    def answer(box: QDialog) -> int:
        titles.append(box.windowTitle())
        box.show()
        waiting.pop(0)(box)
        box.close()
        return box.result()

    window.ask = answer
    return titles


def slow_saves(monkeypatch: pytest.MonkeyPatch) -> None:
    """Have the window handle events for a while before each change is saved, and
    again before it is answered, as on a busy computer."""
    at_once = SingleWriter.submit

    def submit(writer: SingleWriter, made: Request) -> Future[Result]:
        answer = Future[Result]()

        def save() -> None:
            saved = at_once(writer, made).result(WAIT)
            QTimer.singleShot(50, lambda: answer.set_result(saved))

        QTimer.singleShot(50, save)
        return answer

    monkeypatch.setattr(waiting, "AT_ONCE", 0)
    monkeypatch.setattr(SingleWriter, "submit", submit)


def listed_in(box: QDialog) -> dict[str, QListWidgetItem]:
    """What a picker lists now, by its name alone."""
    listed = box.findChild(QListWidget, "chooseList")
    assert listed is not None
    rows = [listed.item(row) for row in range(listed.count())]
    items = [row for row in rows if row.data(Qt.ItemDataRole.UserRole)]
    return {item.text().split("  ")[0]: item for item in items}


def picks_in_a_list(window: MainWindow, box: QDialog, label: str, name: str) -> str:
    """Pick `name` in the list the field `label` opens: what that is titled."""
    assert isinstance(box, FormWindow)
    before = window.ask
    field = rows(box)[label]
    assert isinstance(field, QPushButton)

    def choose(chooser: QDialog) -> None:
        assert isinstance(chooser, FormWindow)
        listed = chooser.findChild(QListWidget)
        assert listed is not None
        listed.setCurrentItem(listed_in(chooser)[name])
        press(chooser, "Choose")

    # A box asks through the window it was opened from.
    box.ask = lambda each: (
        each.show(),
        choose(each),
        titles.append(each.windowTitle()),
    )
    titles: list[str] = []
    field.click()
    # A field may say more of it than its list does: "Awareness (score 1)".
    assert field.text().startswith(name) and window.ask is before
    return titles[0]
