"""Chosen, disabled and status things each look like what they are on the
desktop: a disabled button is faint, words and icon; the chosen filter
chip is filled; a status pill is a soft tint that can't be clicked; a
setting's value is drawn as a form's dropdown, under its title."""

from __future__ import annotations

import os
from collections.abc import Callable, Generator
from itertools import pairwise

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QWidget,
)
from support import everything_saga

from ars_magica_manager import ahead, players, saga_content, seat, storage
from ars_magica_manager.forms.scenes import scene_form
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.choices import choice_ink, ink_choices
from ars_magica_manager.gui.filter_bar import FilterBar
from ars_magica_manager.gui.forms import ChooseDialog, FieldsDialog, step_dialog
from ars_magica_manager.gui.style.pieces import TIER_BADGE, heading_ink, tier_badge
from ars_magica_manager.gui.style.sheet import style_sheet
from ars_magica_manager.gui.themes import PALETTES, Palette, murex
from ars_magica_manager.gui.widgets import (
    FILTER,
    STATUS,
    ClickableCard,
    ToggleSwitch,
    edit_button,
    pill,
)
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Covenant, Player, Saga
from ars_magica_manager.models.saga import Scene
from ars_magica_manager.rules import options as rule_options
from ars_magica_manager.sheets import character as cs
from ars_magica_manager.style import fonts
from ars_magica_manager.style import palettes as pal


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _on_paper(widget: QWidget, p: Palette) -> QFrame:
    """`widget` on a plain page of `p`'s paper colour, laid out and shown."""
    page = QFrame()
    page.setStyleSheet(f"QFrame {{ background:{p['background']}; }}")
    row = QHBoxLayout(page)
    row.addWidget(widget)
    page.show()
    QApplication.processEvents()
    return page


def _strongest(widget: QWidget, p: Palette) -> float:
    """The contrast against the page of the strongest ink `widget` draws."""
    page = widget.parentWidget()
    assert page is not None
    image = page.grab(widget.geometry()).toImage()
    return max(
        pal.contrast(image.pixelColor(x, y).name(), p["background"])
        for x in range(image.width())
        for y in range(image.height())
    )


def _chips(window: MainWindow) -> dict[str, QPushButton]:
    page = window.page()
    assert page is not None
    return {
        chip.text(): chip
        for chip in page.findChildren(QPushButton)
        if chip.objectName() == "chip" and chip.isVisibleTo(window)
    }


def _filled(chip: QPushButton, p: Palette) -> bool:
    """Whether `chip` is filled in heading ink: its inside, left of the
    words, is that ink."""
    page = chip.window()
    corner = chip.mapTo(page, chip.rect().topLeft())
    inside = page.grab().toImage().pixelColor(corner.x() + 5, corner.y() + 4)
    return pal.contrast(inside.name(), heading_ink(p)) < 1.2


def test_clicking_a_filter_chip_fills_it_and_empties_the_others(
    app: QApplication,
) -> None:
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 768)
    window.show()
    window.open_seasons()
    QApplication.processEvents()
    p = window.page().p  # type: ignore[union-attr]
    chips = _chips(window)
    assert set(ahead.SHOWS) <= set(chips)
    target = next(s for s in ahead.SHOWS if not _filled(chips[s], p))
    assert chips[target].cursor().shape() == Qt.CursorShape.PointingHandCursor
    chips[target].click()
    QApplication.processEvents()
    chips = _chips(window)
    filled = {show for show in ahead.SHOWS if _filled(chips[show], p)}
    assert filled == {target}
    window.close()


def test_a_filter_chip_says_it_is_chosen_only_while_it_is_drawn_so(
    app: QApplication,
) -> None:
    """Clicking a chip asks the page to choose it; until the page is drawn
    again it still says what it shows, as a refused change leaves it."""
    p = PALETTES[0]
    asked: list[str] = []
    chip = pill(FILTER, "Places", p["label"], p, on_click=lambda: asked.append("x"))
    chip.click()
    assert asked == ["x"]
    assert not chip.isChecked()
    chosen = pill(
        FILTER, "Everything", p["label"], p, on_click=lambda: None, chosen=True
    )
    chosen.click()
    assert chosen.isChecked()


@pytest.mark.parametrize("tier", ["Minor", "Major", "Free"])
def test_a_tier_badge_holds_its_word(app: QApplication, tier: str) -> None:
    badge = tier_badge(tier, PALETTES[0]["accent"], PALETTES[0])
    badge.setFixedSize(QSize(16777215, 16777215))
    badge.setMinimumSize(0, 0)
    assert badge.sizeHint().width() <= TIER_BADGE.width()


def test_a_status_pill_is_a_soft_tint_with_no_hand_and_a_click_does_nothing(
    app: QApplication,
) -> None:
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 768)
    window.show()
    character = saga.characters[0]
    window.show_character(character.id)
    QApplication.processEvents()
    page = window.page()
    assert page is not None
    words = [w for w, _tone in cs.condition(character)]
    pills = [
        label
        for label in page.findChildren(QLabel)
        if label.text() in words and label.isVisibleTo(window)
    ]
    assert pills, words
    saved = storage.sagas_dir() / f"{saga.id}.json"
    before = saved.read_text(encoding="utf-8")
    for status in pills:
        assert status.cursor().shape() == Qt.CursorShape.ArrowCursor
        assert not isinstance(status, QAbstractButton)
        # Its edge is the tint, not a ruled border.
        image = window.grab().toImage()
        left = status.mapTo(window, status.rect().topLeft())
        edge = image.pixelColor(left.x() + 9, left.y()).name()
        inside = image.pixelColor(left.x() + 9, left.y() + 3).name()
        assert pal.contrast(edge, inside) < 1.15
        QTest.mouseClick(status, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
    assert saved.read_text(encoding="utf-8") == before
    window.close()


def test_a_status_pill_on_a_clickable_card_lets_the_click_through_with_its_hand(
    app: QApplication,
) -> None:
    """The arrow promises no click; on a card that opens, the click goes
    on to the card, so the pill shows the card's hand."""
    p = PALETTES[0]
    card = ClickableCard(p)
    opened: list[str] = []
    card.clicked = lambda: opened.append("open")
    inner = QWidget()
    QHBoxLayout(inner).addWidget(pill(STATUS, "In play", p["text-success"], p))
    card.column.addWidget(inner)
    card.show()
    QApplication.processEvents()
    (status,) = card.findChildren(QLabel)
    assert status.cursor().shape() == Qt.CursorShape.PointingHandCursor
    QTest.mouseClick(status, Qt.MouseButton.LeftButton)
    assert opened == ["open"]
    card.close()
    alone = _on_paper(pill(STATUS, "Fresh", p["label"], p), p)
    (status,) = alone.findChildren(QLabel)
    assert status.cursor().shape() == Qt.CursorShape.ArrowCursor
    alone.close()


def _switches(window: MainWindow) -> list[ToggleSwitch]:
    page = window.page()
    assert page is not None
    return [s for s in page.findChildren(ToggleSwitch) if s.isVisibleTo(window)]


def _reads_as_a_switch(switch: ToggleSwitch) -> None:
    """Drawn at full strength as it stands, not greyed out; no hand of its
    own (only its card's, as a click opens the card) and no Tab stop, as
    nothing changes it; a click goes on to its card."""
    assert switch.isEnabled() and switch.read_only
    assert not switch.testAttribute(Qt.WidgetAttribute.WA_SetCursor)
    assert switch.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert "storyguide" in switch.toolTip()
    before = switch.isChecked()
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert switch.isChecked() == before


def test_saga_settings_switches_read_as_switches_where_the_saga_cant_be_changed(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 768)
    window.show()
    window.open_saga(saga.id)
    monkeypatch.setattr(seat, "read_only", lambda part="": True)
    window.page().codex.open_chapter("Saga Settings")  # type: ignore[union-attr]
    window.redraw()
    window.page().codex.open_chapter("Saga Settings")  # type: ignore[union-attr]
    QApplication.processEvents()
    saved = storage.sagas_dir() / f"{saga.id}.json"
    before = saved.read_text(encoding="utf-8")
    cards = window.page().settings.cards  # type: ignore[union-attr]
    shown: list[str] = []
    card = cards[rule_options.CONFIRM_SPELL_EFFECTS]
    card.clicked = lambda: shown.append("clicked")
    (switch,) = card.findChildren(ToggleSwitch)
    _reads_as_a_switch(switch)
    assert shown == ["clicked"]
    assert saved.read_text(encoding="utf-8") == before
    window.close()


def test_on_a_players_seat_traditions_switches_read_as_switches(
    app: QApplication,
) -> None:
    window, ana = _seated_window()
    assert window.saga is not None
    saga_content.set_books_in_play(window.saga, [])  # the supplements out of play
    window.open_content()
    window.sit_as(ana)
    window.page().codex.open_chapter("Traditions")  # type: ignore[union-attr]
    QApplication.processEvents()
    switches = _switches(window)
    assert switches
    for switch in switches:
        if switch.isEnabled():
            _reads_as_a_switch(switch)
    # A greyed switch still says why it is greyed: its book is out of play.
    greyed = [s for s in switches if not s.isEnabled()]
    assert greyed
    assert all(s.toolTip().startswith("Put ") for s in greyed)
    window.sit_as(None)
    window.close()


def test_a_settings_value_is_a_dropdown_under_its_title(app: QApplication) -> None:
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 768)
    window.show()
    window.open_saga(saga.id)
    window.page().codex.open_chapter("Saga Settings")  # type: ignore[union-attr]
    QApplication.processEvents()
    cards = window.page().settings.cards  # type: ignore[union-attr]
    chosen = next(
        card
        for card in cards.values()
        for b in card.findChildren(QPushButton)
        if b.objectName() == "picker"
    )
    value = next(
        b for b in chosen.findChildren(QPushButton) if b.objectName() == "picker"
    )
    title = chosen.findChildren(QLabel)[0]
    assert value.cursor().shape() == Qt.CursorShape.PointingHandCursor
    # Below its title, which has the card's width to itself.
    assert value.geometry().top() >= title.geometry().bottom()
    assert title.width() > chosen.width() * 0.7
    window.close()


def test_a_form_picker_draws_a_dropdown_and_still_chooses_and_clears(
    app: QApplication, sheet: Callable[[Palette], None]
) -> None:
    p = pal.SCRIPTORUM
    sheet(p)
    ink_choices(app, p)
    saga = Saga("scene", "Scene", covenants=[Covenant("cov", "scene", "Durenmar")])

    def choose_place(dialog: QDialog) -> int:
        assert isinstance(dialog, ChooseDialog)
        dialog.choose("Durenmar")
        dialog.try_save()
        return dialog.result()

    form = step_dialog(scene_form(saga, Scene("scene", "A meeting")), p, None)
    assert isinstance(form, FieldsDialog)
    form.ask = choose_place
    form.show()
    form.save.setFocus()
    QTest.mouseMove(form.save, form.save.rect().center())
    app.processEvents()
    [picker] = [
        b for b in form.findChildren(QPushButton) if "somewhere else" in b.text()
    ]
    image = picker.grab().toImage()
    scale = image.devicePixelRatio()
    # The dotted rule alternates between ink and paper below the words.
    has_dots = False
    rule_rows = range(
        image.height() - round(6 * scale), image.height() - round(2 * scale)
    )
    rule_columns = range(round(10 * scale), round(90 * scale))
    for y in rule_rows:
        shades = [image.pixelColor(x, y).lightness() for x in rule_columns]
        has_dots |= sum(abs(a - b) >= 10 for a, b in pairwise(shades)) > 15
    assert has_dots
    # Halfway down the bookmark is a stroke in the theme's murex ink.
    ribbon = QColor(murex(p))
    edge = image.width()
    assert any(
        abs(image.pixelColor(x, image.height() // 2).hue() - ribbon.hue()) <= 5
        for x in range(edge - round(18 * scale), edge - round(5 * scale))
    )

    QTest.mouseClick(picker, Qt.MouseButton.LeftButton)
    assert picker.text() == "Durenmar"
    [clear] = [b for b in form.findChildren(QPushButton) if b.text() == "Clear"]
    QTest.mouseClick(clear, Qt.MouseButton.LeftButton)
    assert "somewhere else" in picker.text()
    form.save.click()
    assert form.result() == QDialog.DialogCode.Accepted
    assert form.values["where"] is None


def _seated_window() -> tuple[MainWindow, Player]:
    saga = everything_saga()
    ana = Player(id="ana", name="Ana", role=players.PLAYER)
    saga.players.append(ana)
    saga.characters[0].background.player_ids = ["ana"]
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1366, 768)
    window.show()
    return window, ana


def test_on_a_players_seat_a_books_state_and_a_settings_value_are_status_pills(
    app: QApplication,
) -> None:
    """A player may not change the saga, so what would change it is drawn
    as a status, not as a chip or dropdown that does nothing."""
    window, ana = _seated_window()
    window.open_content()
    window.sit_as(ana)
    QApplication.processEvents()
    page = window.page()
    assert page is not None
    # A filter bar's chips only narrow a list, which a player may do.
    bars = page.findChildren(FilterBar)
    assert not [
        b
        for b in page.findChildren(QPushButton)
        if b.objectName() == "chip" and not any(bar.isAncestorOf(b) for bar in bars)
    ]
    assert [label for label in page.findChildren(QLabel) if label.text() == "In play"]
    saga = window.saga
    assert saga is not None
    window.open_saga(saga.id)
    window.page().codex.open_chapter("Saga Settings")  # type: ignore[union-attr]
    window.sit_as(ana)
    QApplication.processEvents()
    page = window.page()
    assert page is not None
    assert not [b for b in page.findChildren(QPushButton) if b.objectName() == "picker"]
    window.close()


@pytest.mark.parametrize("theme", [0, 1])
def test_a_disabled_edit_button_is_faint_words_and_icon(
    app: QApplication, theme: int
) -> None:
    p = PALETTES[theme]
    app.setStyleSheet(style_sheet(p, fonts.SERIF))
    live = edit_button("Edit", p, lambda: None)
    dead = edit_button("Delete", p, lambda: None, "delete")
    dead.setEnabled(False)
    pages = [_on_paper(live, p), _on_paper(dead, p)]
    assert _strongest(live, p) >= pal.READABLE
    # Nothing it draws, icon included, stands out more than the faint ink.
    assert _strongest(dead, p) <= pal.FAINT + 0.2
    for page in pages:
        page.close()


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "p", [pal.SCRIPTORUM, pal.SCRIPTORUM_DARK], ids=["light", "dark"]
)
def test_a_switched_off_drop_downs_choice_is_in_the_disabled_ink(p: Palette) -> None:
    """A drop-down that can't be changed shows its choice in the faint ink
    of a disabled button, not the helper text's grey."""
    combo = QComboBox()
    combo.addItem("Hermetic Magic")
    assert choice_ink(combo, p) == p["foreground"]
    combo.setObjectName("quiet")
    assert choice_ink(combo, p) == p["label"]
    combo.setEnabled(False)
    assert choice_ink(combo, p) == p["disabled"]


@pytest.fixture
def sheet(app: QApplication) -> Generator[Callable[[Palette], None]]:
    """Sets the app's style sheet for one palette, and puts back the one
    it had afterwards."""
    before = app.styleSheet()
    yield lambda p: app.setStyleSheet(style_sheet(p, fonts.SERIF))
    app.setStyleSheet(before)


@pytest.mark.parametrize(
    "p", [pal.SCRIPTORUM, pal.SCRIPTORUM_DARK], ids=["light", "dark"]
)
def test_a_switched_off_input_writes_in_the_disabled_ink(
    sheet: Callable[[Palette], None], p: Palette
) -> None:
    """A check box, radio button, line, text box or spin box that can't be
    changed writes its words in the disabled ink, and in the foreground
    while it can."""
    sheet(p)
    makers = (
        lambda: QCheckBox("Check for updates"),
        lambda: QRadioButton("Light"),
        lambda: QLineEdit("Words"),
        lambda: QPlainTextEdit("Words"),
        QSpinBox,
    )
    for make in makers:
        live, dead = make(), make()
        dead.setEnabled(False)
        pages = [_on_paper(live, p), _on_paper(dead, p)]
        try:
            for widget, group, ink in (
                (live, QPalette.ColorGroup.Active, p["foreground"]),
                (dead, QPalette.ColorGroup.Disabled, p["disabled"]),
            ):
                for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text):
                    drawn = widget.palette().color(group, role).name().upper()
                    assert drawn == ink.upper(), (type(widget).__name__, role, drawn)
        finally:
            for page in pages:
                page.close()


@pytest.mark.parametrize(
    "p", [pal.SCRIPTORUM, pal.SCRIPTORUM_DARK], ids=["light", "dark"]
)
def test_a_switched_off_check_box_is_faint_square_and_all(
    sheet: Callable[[Palette], None], p: Palette
) -> None:
    """Nothing a switched-off check box draws, its square's edge included,
    stands out more than the faint ink."""
    sheet(p)
    box = QCheckBox("Check for updates")
    box.setEnabled(False)
    page = _on_paper(box, p)
    try:
        assert _strongest(box, p) <= pal.FAINT + 0.2
    finally:
        page.close()


def test_a_dialogs_disabled_default_button_is_faint_too(app: QApplication) -> None:
    """A dialog's default button is drawn in heading ink, but not while it
    can't be clicked."""
    p = PALETTES[0]
    app.setStyleSheet(style_sheet(p, fonts.SERIF))
    dialog = QDialog()
    dialog.setStyleSheet(f"QDialog {{ background:{p['background']}; }}")
    row = QHBoxLayout(dialog)
    done = QPushButton("Save")
    done.setDefault(True)
    done.setEnabled(False)
    row.addWidget(done)
    dialog.show()
    QApplication.processEvents()
    assert _strongest(done, p) <= pal.FAINT + 0.2
    dialog.close()
