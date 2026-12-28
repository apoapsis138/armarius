"""Year-by-year stepping, lab seasons, and vis allowance in the pinned strip
on a Creation Worksheet step (After Apprenticeship).

Pattern: Composite (assembles the picker, lab spinbox, vis line, and
`PointsStrip` into the pinned strip) talking to the window Mediator via
`TableActions`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import partial

from PySide6.QtCore import (
    QModelIndex,
    QPersistentModelIndex,
    QPointF,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from ..port import Edit, Meter, YearStripView
from ..rules import Mark
from .choices import CHOSEN_WASH, HOVER_WASH, MARGIN, ROW_HEIGHT, OwnRows, choice_ink
from .markup_html import MARK_COLOURS
from .places import at
from .plain_text import set_plain_tooltip
from .points_strip import PointsStrip
from .step_edits import TableActions
from .step_lab_years import LabBoxBinder
from .style.paper import shade
from .style.pieces import serif, text
from .style.tokens import HEADING, HINT, LABEL, VALUE, XS, M, S
from .themes import Palette, murex

#: Minimum width of the closed year drop-down, and of its open slip.
_COMBO_WIDTH, _SLIP_WIDTH = 190, 310
_LAB_SPIN_WIDTH = 54
_ARROW_SIZE = 28


def _row_wash(colour: str, left: float, right: float, alpha: int) -> QLinearGradient:
    gradient = QLinearGradient(left, 0, right, 0)
    gradient.setColorAt(0, shade(colour, alpha))
    gradient.setColorAt(1, shade(colour, 0))
    return gradient


class _YearSlipDelegate(QStyledItemDelegate):
    """Ruled slip rows for the year picker, with colour-coded marks."""

    def __init__(self, combo: QComboBox, p: Palette) -> None:
        super().__init__(combo)
        self._combo, self._p = combo, p

    def sizeHint(
        self,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> QSize:
        hint = super().sizeHint(option, index)
        return QSize(hint.width() + MARGIN + 36, max(hint.height(), ROW_HEIGHT))

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        p = self._p
        purple = murex(p)
        row = QRectF(option.rect)
        state = option.state
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        margin = row.left() + MARGIN
        chosen = index.row() == self._combo.currentIndex()
        under = bool(
            state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver)
        )
        if chosen or under:
            band = QRectF(margin, row.top(), row.right() - 4 - margin, row.height())
            alpha = CHOSEN_WASH if chosen else HOVER_WASH
            painter.fillRect(band, _row_wash(purple, band.left(), band.right(), alpha))
        painter.setPen(QPen(QColor(purple), 0.9))
        painter.drawLine(QPointF(margin, row.top()), QPointF(margin, row.bottom() + 1))

        raw_mark = index.data(Qt.ItemDataRole.UserRole)
        mark: Mark = raw_mark if raw_mark in MARK_COLOURS else "☞"
        label = str(index.data(Qt.ItemDataRole.DisplayRole) or "")

        painter.setFont(serif(VALUE, symbols=True))
        painter.setPen(QColor(p[MARK_COLOURS[mark]]))
        mark_rect = QRectF(margin + 8, row.top(), 20, row.height())
        painter.drawText(
            mark_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignCenter,
            mark,
        )

        font = QFont(option.font)
        font.setItalic(False)
        painter.setFont(font)
        painter.setPen(QColor(p["text-error"] if mark == "✘" else p["foreground"]))
        painter.drawText(
            row.adjusted(MARGIN + 32, 0, -8, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            label,
        )
        painter.restore()


class _YearCombo(OwnRows):
    """Drop-down drawing the short closed label over a ruled slip with marks."""

    def __init__(self, closed_labels: tuple[str, ...], p: Palette) -> None:
        super().__init__()
        self._closed, self._p = closed_labels, p

    def paint_choice_row(self, painter: QPainter, room: QRectF) -> None:
        idx = self.currentIndex()
        closed = self._closed[idx] if 0 <= idx < len(self._closed) else ""
        font = serif(VALUE)
        painter.setFont(font)
        painter.setPen(QColor(choice_ink(self, self._p)))
        words = QFontMetricsF(font).elidedText(
            closed, Qt.TextElideMode.ElideRight, room.width() - 4
        )
        painter.drawText(
            room.adjusted(4, 0, 0, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            words,
        )


class YearStrip(QWidget):
    """Two-row pinned strip for year-by-year After Apprenticeship."""

    def __init__(
        self,
        step_key: str,
        view: YearStripView,
        p: Palette,
        *,
        has_bars: bool,
        actions: TableActions,
    ) -> None:
        super().__init__()
        self.view = view
        self._actions = actions
        self._binder = LabBoxBinder(
            self, view.stage_id, actions.save_lab, actions.on_refused
        )

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(M)

        picker = QHBoxLayout()
        picker.setContentsMargins(0, 0, 0, 0)
        picker.setSpacing(XS)
        self.prev_button = self._arrow(
            "‹",
            "Previous year",
            enabled=view.can_prev,
            step_key=step_key,
            name="prev_year",
            on_click=partial(self._pick_index, view.selected_index - 1),
        )
        self.combo = at(
            _YearCombo(tuple(c.closed_label for c in view.choices), p),
            step_key,
            "year_picker",
        )
        self.combo.setAccessibleName("Year")
        self.combo.setItemDelegate(_YearSlipDelegate(self.combo, p))
        for choice in view.choices:
            self.combo.addItem(choice.list_label, choice.mark)
        self.combo.setCurrentIndex(view.selected_index)
        self.combo.setMinimumWidth(_COMBO_WIDTH)
        self.combo.view().setMinimumWidth(_SLIP_WIDTH)
        self.combo.activated.connect(self._pick_index)
        self.next_button = self._arrow(
            "›",
            "Next year",
            enabled=view.can_next,
            step_key=step_key,
            name="next_year",
            on_click=partial(self._pick_index, view.selected_index + 1),
        )
        picker.addWidget(self.prev_button)
        picker.addWidget(self.combo)
        picker.addWidget(self.next_button)
        top.addLayout(picker)
        top.addStretch(1)

        self.lab_spin: QSpinBox | None = None
        self.vis_label: QLabel | None = None
        self._lab_hint: QLabel | None = None
        self._base_meters: tuple[Meter, ...] = ()
        self._live_lab = view.lab_seasons
        if view.vis_pawns is not None or view.lab_editable or view.lab_seasons > 0:
            top.addLayout(self._build_lab_row(step_key, view, p, has_bars=has_bars))

        self.points = PointsStrip(p, has_bars=has_bars)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, XS, 0, 0)
        column.setSpacing(S)
        column.addLayout(top)
        column.addWidget(self.points)

    def _build_lab_row(
        self, step_key: str, view: YearStripView, p: Palette, *, has_bars: bool
    ) -> QHBoxLayout:
        lab_row = QHBoxLayout()
        lab_row.setContentsMargins(0, 0, 0, 0)
        lab_row.setSpacing(S)
        lab_row.addWidget(text("Lab seasons", p["label"], serif(LABEL, caps=True)))
        spin = at(QSpinBox(), step_key, "lab_seasons")
        spin.setRange(0, view.lab_max)
        spin.setValue(view.lab_seasons)
        spin.setEnabled(view.lab_editable)
        spin.setFixedWidth(_LAB_SPIN_WIDTH)
        spin.setAccessibleName("Lab seasons")
        draft = (
            self._actions.lab_drafts.get((view.stage_id, view.selected_age))
            if view.selected_age is not None
            else None
        )
        if view.selected_age is not None and view.lab_editable:
            self._binder.watch(
                spin,
                view.selected_age,
                view.lab_seasons,
                draft=draft,
                on_live=self._on_lab_live,
            )
            if (
                draft is not None
                and draft.over == view.lab_seasons
                and 0 <= draft.now <= view.lab_max
            ):
                self._live_lab = draft.now
        self.lab_spin = spin
        lab_row.addWidget(spin)
        hint = text("", p["label"], serif(HINT, italic=True))
        self._lab_hint = hint
        lab_row.addWidget(hint)
        self._update_lab_hint(self._live_lab)
        if view.vis_text:
            lab_row.addSpacing(S if not has_bars else M)
            vis = text(
                view.vis_text if has_bars else view.vis_short,
                p["foreground"],
                serif(VALUE),
            )
            set_plain_tooltip(vis, view.vis_tooltip)
            self.vis_label = vis
            lab_row.addWidget(vis)
        return lab_row

    def _cost_for(self, seasons: int) -> int:
        if 0 <= seasons < len(self.view.lab_costs):
            return self.view.lab_costs[seasons]
        return self.view.lab_taken if seasons == self.view.lab_seasons else 0

    def _update_lab_hint(self, seasons: int) -> None:
        if self._lab_hint is None:
            return
        taken = self._cost_for(seasons)
        self._lab_hint.setText(f"(−{taken} pts)" if taken > 0 else "")
        self._lab_hint.setVisible(taken > 0)

    def _adjusted(self, meters: tuple[Meter, ...]) -> tuple[Meter, ...]:
        delta = self.view.lab_taken - self._cost_for(self._live_lab)
        if not delta or not meters:
            return meters
        first, *rest = meters
        return (replace(first, total=first.total + delta), *rest)

    def _on_lab_live(self, seasons: int) -> None:
        self._live_lab = seasons
        self._update_lab_hint(seasons)
        if self._base_meters:
            self.points.show_meters(self._adjusted(self._base_meters))

    def _arrow(
        self,
        symbol: str,
        label: str,
        *,
        enabled: bool,
        step_key: str,
        name: str,
        on_click: Callable[[], None],
    ) -> QPushButton:
        btn = at(QPushButton(symbol), step_key, name)
        btn.setFixedSize(_ARROW_SIZE, _ARROW_SIZE)
        btn.setEnabled(enabled)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFont(serif(HEADING))
        btn.setAccessibleName(label)
        set_plain_tooltip(btn, label)
        btn.clicked.connect(lambda _checked=False: on_click())
        return btn

    def _pick_index(self, index: int) -> None:
        if not 0 <= index < len(self.view.choices):
            return
        age = self.view.choices[index].age
        if age == self.view.selected_age:
            return
        if not self._actions.choose_year(self.view.stage_id, age):
            self.combo.blockSignals(True)
            self.combo.setCurrentIndex(self.view.selected_index)
            self.combo.blockSignals(False)

    def show_meters(self, meters: tuple[Meter, ...]) -> None:
        self._base_meters = meters
        self.points.show_meters(self._adjusted(meters))

    def transient_lab_edits(self) -> dict[tuple[str, int], Edit[int]]:
        return self._binder.transient_edits()

    def show_bars(self, has_bars: bool) -> None:
        self.points.show_bars(has_bars)
        if self.vis_label is not None:
            self.vis_label.setText(
                self.view.vis_text if has_bars else self.view.vis_short
            )

    def flush_lab(self) -> bool:
        return self._binder.flush_all()

    def detach(self) -> None:
        self._binder.detach()


def flush_year_labs(widget: QWidget) -> bool:
    """Commit any open lab-seasons edit inside `widget`; False if refused."""
    from .step_lab_years import LabYearsSection

    if (years := widget.findChild(YearStrip)) is not None and not years.flush_lab():
        return False
    return not (
        (labs := widget.findChild(LabYearsSection)) is not None and not labs.flush_lab()
    )


def transient_year_labs(widget: QWidget | None) -> dict[tuple[str, int], Edit[int]]:
    """Unsaved lab-seasons edits inside `widget`."""
    from .step_lab_years import LabYearsSection

    if widget is None:
        return {}
    drafts: dict[tuple[str, int], Edit[int]] = {}
    if (years := widget.findChild(YearStrip)) is not None:
        drafts |= years.transient_lab_edits()
    if (labs := widget.findChild(LabYearsSection)) is not None:
        drafts |= labs.transient_lab_edits()
    return drafts


def detach_year_labs(widget: QWidget) -> None:
    """Disable teardown focus saves on all lab-seasons boxes inside `widget`."""
    from .step_lab_years import LabYearsSection

    for years in widget.findChildren(YearStrip):
        years.detach()
    for labs in widget.findChildren(LabYearsSection):
        labs.detach()
