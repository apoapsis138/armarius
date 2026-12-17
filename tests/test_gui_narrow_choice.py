from __future__ import annotations

import ast
import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QtMsgType, qInstallMessageHandler
from PySide6.QtWidgets import QApplication, QComboBox, QVBoxLayout, QWidget

from ars_magica_manager import gui
from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.gui.choices import ink_choices
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import filter_choice, narrow_choice

PRECISE = "Failed to create a precise timer"
LONG_TITLE = "A book whose whole title runs on " * 3


@pytest.fixture(scope="module")
def app() -> QApplication:
    found = QApplication.instance()
    return found if isinstance(found, QApplication) else QApplication([])


@pytest.fixture
def qt_messages(app: QApplication) -> Iterator[list[str]]:
    del app
    said: list[str] = []

    def heard(kind: QtMsgType, where: object, message: str) -> None:
        del kind, where
        said.append(message)

    earlier = qInstallMessageHandler(heard)
    yield said
    qInstallMessageHandler(earlier)


def _qt_policy_reference(chars: int, items: list[str]) -> QComboBox:
    box = QComboBox()
    box.addItems(items)
    box.setSizeAdjustPolicy(
        QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
    )
    box.setMinimumContentsLength(chars)
    return box


def _styled(box: QComboBox) -> None:
    box.setStyleSheet("QComboBox { padding: 6px 18px; }")


def _scaled(box: QComboBox) -> None:
    font = box.font()
    font.setPointSizeF(font.pointSizeF() * 1.75)
    box.setFont(font)


def _as_is(box: QComboBox) -> None:
    del box


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("dress", [_as_is, _styled, _scaled])
@pytest.mark.parametrize(
    ("chars", "items"),
    [
        (16, ["Creo", "Intellego"]),
        (16, [LONG_TITLE]),
        (13, ["Any Technique", "Creo"]),
        (1, ["Yourself"]),
        (0, ["Yourself", "Murion of Bonisagus"]),
    ],
)
def test_a_narrow_choice_is_as_wide_as_qts_policy_made_it(
    chars: int, items: list[str], dress: Callable[[QComboBox], None]
) -> None:
    narrow = narrow_choice(chars)
    narrow.addItems(items)
    dress(narrow)
    policy = _qt_policy_reference(chars, items)
    dress(policy)
    assert (narrow.sizeHint(), narrow.minimumSizeHint()) == (
        policy.sizeHint(),
        policy.minimumSizeHint(),
    )


@pytest.mark.usefixtures("app")
def test_a_narrow_choice_widens_in_its_layout_when_given_more_letters() -> None:
    holder = QWidget()
    box = narrow_choice(4)
    QVBoxLayout(holder).addWidget(box)
    holder.show()
    QApplication.processEvents()
    before = box.width()
    box.setMinimumContentsLength(30)
    QApplication.processEvents()
    assert box.width() > before
    holder.close()


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(("whole_list", "widened"), [(True, True), (False, False)])
def test_only_a_whole_list_choice_opens_wider_than_its_box(
    whole_list: bool, widened: bool
) -> None:
    box = narrow_choice(4, whole_list=whole_list)
    box.addItems([LONG_TITLE])
    box.showPopup()
    assert (box.view().minimumWidth() > 0) is widened
    box.hidePopup()


@pytest.mark.parametrize("whole_list", [True, False])
def test_a_narrow_choice_is_inked_with_its_purple_bookmark(
    app: QApplication, whole_list: bool
) -> None:
    ink_choices(app, PALETTES[0])
    box = narrow_choice(16, whole_list=whole_list)
    box.addItems(["Creo"])
    box.show()
    QApplication.processEvents()
    closed = box.grab().toImage()
    ribbon = closed.pixelColor(closed.width() - 12, closed.height() // 2)
    assert ribbon.blue() > ribbon.green() + 40
    box.close()


def _form_select(option: str) -> QComboBox:
    field = DialogField("pick", "Pick", "select", "a", options=[(option, "a")])
    dialog = FieldsDialog("One Choice", [field], PALETTES[0])
    box = dialog.findChild(QComboBox)
    assert box is not None
    return box


@pytest.mark.usefixtures("app")
def test_a_long_choice_does_not_widen_a_form() -> None:
    assert _form_select(LONG_TITLE).sizeHint() == _form_select("Creo").sizeHint()


@pytest.mark.usefixtures("app")
def test_a_long_value_does_not_widen_a_filter() -> None:
    long = filter_choice("Any Book", [(LONG_TITLE, 1)])
    short = filter_choice("Any Book", [("Tome", 1)])
    assert long.sizeHint() == short.sizeHint()


def _timer_policy_lines(source: str) -> list[int]:
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Attribute):
            continue
        if node.attr == "AdjustToMinimumContentsLengthWithIcon" or (
            node.attr == "AdjustToContents"
            and isinstance(node.value, ast.Attribute)
            and isinstance(node.value.value, ast.Name)
            and node.value.value.id == "QComboBox"
        ):
            found.append(node.lineno)
    return sorted(found)


@pytest.mark.parametrize(
    ("source", "caught"),
    [
        (
            "box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)\n",
            True,
        ),
        ("policy = SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon\n", True),
        (
            "area.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)\n",
            False,
        ),
        ('"""Without AdjustToContents, as Qt would."""\n', False),
        ("box = narrow_choice(16)\n", False),
    ],
)
def test_the_guard_catches_a_timer_policy(source: str, caught: bool) -> None:
    assert bool(_timer_policy_lines(source)) is caught


def test_no_desktop_drop_down_sets_a_timer_policy() -> None:
    package = Path(gui.__file__).parent
    found = [
        f"{path.relative_to(package).as_posix()}:{line}"
        for path in sorted(package.rglob("*.py"))
        for line in _timer_policy_lines(path.read_text(encoding="utf-8"))
    ]
    assert found == [], (
        "These drop-downs set a size policy that asks Windows for a precise "
        f"timer; make them with narrow_choice() (gui/widgets.py): {', '.join(found)}"
    )


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' precise-timer limit")
def test_a_form_of_thirty_drop_downs_asks_for_no_precise_timers(
    qt_messages: list[str],
) -> None:
    options = [(f"Choice {n}", str(n)) for n in range(6)]
    fields = [
        DialogField(f"pick{n}", f"Pick {n}", "select", "2", options=options)
        for n in range(30)
    ]
    dialog = FieldsDialog("Many Choices", fields, PALETTES[0])
    said = [m for m in qt_messages if PRECISE in m]
    dialog.deleteLater()
    assert said == []
