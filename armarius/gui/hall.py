"""The grand hall on the desktop: the meeting's seats, each a small
shield with its magus's House, gold For, crimson Against and a dashed
outline while undecided, in one block for each covenant; the Praeco and
the case's two speakers on the floor; and the tally bar under it. The
Hall draws, hit-tests and turns its shields over from the placed seats
the layout its Tribunal's Hall names returns (hall.layout), with that
Hall's details under them. Calling the vote fills the hall bloc
by bloc. The opening card plays once over the page as a meeting opens: a
one-shot presentation, keeping nothing."""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import (
    QEvent,
    QObject,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QFont,
    QFontMetricsF,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPaintEvent,
    QPen,
    QPixmap,
    QRadialGradient,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import artwork, hall, meeting
from ..blocs import ABSTAIN
from ..markup import plural
from ..models import Case, Covenant, Saga, Tribunal
from ..style.palettes import words_on
from . import motion, pictures, shields
from .style.tokens import HINT, LABEL, VALUE, XS, S
from .themes import Palette, opening_card
from .widgets import edit_button, serif, text

#: How long the Praeco takes over each covenant when calling the vote,
#: and how long each arms takes to be hung on the opening card (ms).
CALL_STEP = 450
HANG_STEP = 160
#: How long the opening card takes to fade in (ms).
FADE_MS = 600
#: How long a shield takes to turn over when its vote changes (ms).
FLIP_MS = motion.SLOW

#: The widest the hall is drawn (px): wider, it stands centred.
WIDEST_PX = 1100
#: The narrowest the hall is drawn to fit the page's height (px): on a
#: page shorter still, the page scrolls.
NARROWEST_PX = 320
#: The tally bar's ends, as shares of the hall's width, and the height of
#: the counts under it (px).
BAR_LEFT, BAR_RIGHT = 0.1, 0.9
#: Narrower than this (px), the tally bar takes the hall's whole width, so
#: the words between the counts keep their room.
BAR_FULL_PX = 640
COUNTS_TALL = 36
#: The counts' largest and least size in the display face (pt).
COUNTS_SIZE, COUNTS_LEAST = 20, 12

#: How each covenant's seats were last drawn (their sides, by covenant
#: id), for each saga, Tribunal and case. The Meeting page builds a new
#: Hall whenever it is drawn again, so this outlives each Hall: a seat
#: whose vote has changed since turns over in the next. It holds one
#: entry for each case shown in this run of the app.
SEEN: dict[tuple[str, str, str], dict[str, tuple[str, ...]]] = {}

#: The roll calls played in this run of the app, by saga, Tribunal and
#: the meeting's year and season: a roll call plays once, not again each
#: time the page is drawn.
ROLLED: set[tuple[str, str, str]] = set()
#: As the roll is called, how long a covenant's wedge takes to fill, and
#: then to pulse (ms): about half a second a covenant.
FILL_MS = motion.SLOW
PULSE_MS = motion.SLOW
#: How much larger a wedge's seats swell at the height of its pulse.
PULSE_SWELL = 0.15
#: How faint a seat out of the vote is drawn.
OUT_OPACITY = 0.35
#: The roll call's caption under the hall: its arms' width and its two
#: lines' height (px).
CAPTION_ARMS = 22
CAPTION_TALL = 46

#: What was last chosen in each Tribunal's Hall, by saga and Tribunal: a
#: covenant's id and a seat's place in its wedge (None: the wedge). The
#: Meeting page is drawn again after every change, and shows it again.
CHOSEN: dict[tuple[str, str], tuple[str, int | None]] = {}


def _display(size: float) -> QFont:
    font = QFont(pictures.DISPLAY)
    font.setPointSizeF(size)
    return font


def _side_colours(p: Palette) -> dict[str, QColor]:
    return {
        meeting.FOR: QColor(p["vote-for"]),
        meeting.AGAINST: QColor(p["vote-against"]),
        meeting.UNDECIDED: QColor(p["vote-undecided"]),
    }


def _edge_colours(p: Palette) -> dict[str, QColor]:
    """The edge a decided seat or speaker's disc is drawn with: it, not
    the fill, stands out from the page."""
    return {
        meeting.FOR: QColor(p["vote-for-edge"]),
        meeting.AGAINST: QColor(p["vote-against-edge"]),
    }


def _jar_path(box: QRectF) -> QPainterPath:
    """A storage jar filling `box`: lip, neck, shoulders, belly and foot."""
    x, y, w, h = box.x(), box.y(), box.width(), box.height()
    cx = x + w / 2
    lip, neck, foot = w * 0.24, w * 0.17, w * 0.16
    path = QPainterPath(QPointF(cx - lip, y))
    path.lineTo(cx + lip, y)
    path.lineTo(cx + lip, y + h * 0.06)
    path.lineTo(cx + neck, y + h * 0.1)
    path.cubicTo(
        cx + w * 0.66,
        y + h * 0.16,
        cx + w * 0.58,
        y + h * 0.74,
        cx + foot,
        y + h * 0.94,
    )
    path.lineTo(cx + foot, y + h)
    path.lineTo(cx - foot, y + h)
    path.lineTo(cx - foot, y + h * 0.94)
    path.cubicTo(
        cx - w * 0.58, y + h * 0.74, cx - w * 0.66, y + h * 0.16, cx - neck, y + h * 0.1
    )
    path.lineTo(cx - lip, y + h * 0.06)
    path.closeSubpath()
    return path


def _paint_drum(painter: QPainter, box: QRectF, panel: QColor) -> None:
    """A pillar's drum filling `box`, the column's top seen from above."""
    rad = box.width() / 2
    painter.setBrush(panel)
    painter.drawEllipse(box.center(), rad, rad)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(box.center(), rad * 0.5, rad * 0.5)


class GrandHall(QWidget):
    """The hall for `case` (None: the meeting's seats, every vote yet
    undecided). `on_choose` is given the block and seat a click chose (the
    seat None for a block; both None for the floor). While the roll is
    called (`rolling`) the caption under the hall follows it, and a click
    on a seat gives `on_mark` the block and seat instead, to mark its
    magus absent or present."""

    def __init__(
        self,
        saga: Saga,
        tribunal: Tribunal,
        case: Case | None,
        p: Palette,
        rolling: bool = False,
    ) -> None:
        super().__init__()
        self.saga, self.tribunal, self.case, self.p = saga, tribunal, case, p
        self.record = meeting.record(saga, tribunal)
        self.on_choose: Callable[[hall.Bench | None, hall.Seat | None], None] | None = (
            None
        )
        self.on_mark: Callable[[hall.Bench, hall.Seat], None] | None = None
        #: A second click on the seat or wedge already chosen, once the roll
        #: is called: the seat turns the other way, the wedge's sides are
        #: set at once (vote_fixes).
        self.on_again: Callable[[hall.Bench, hall.Seat | None], None] | None = None
        #: A click on an officer's disc while the roll is called, to mark
        #: them absent or present (an officer answers with their covenant).
        self.on_mark_officer: Callable[[hall.Speaker], None] | None = None
        #: The roll call: whether it is being called, and while it plays
        #: the covenant answering (None: every one has), how far its wedge
        #: has filled and how far through its pulse (0 to 1).
        self.rolling = rolling
        self.rolled: int | None = None
        self.fill, self.pulse = 1.0, 0.0
        #: The speaker on the floor whose attack in the debate just cost
        #: the other side levels (FOR or AGAINST), and how far through
        #: their disc's pulse (0 to 1).
        self.speaking: str | None = None
        self.speech = 0.0
        self._roll_due = rolling
        self.skip = edit_button("Skip", p, self.skip_roll_call, "season")
        self.skip.setParent(self)
        self.skip.setToolTip("Skip the roll call")
        self.skip.hide()
        #: How many covenants the Praeco has called (None: all of them).
        self.called: int | None = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._call_next)
        #: The seats turning over, each with the side it showed before,
        #: and how far they have turned (0 to 1).
        self.flipping: dict[tuple[int, int], str] = {}
        self.flip = 1.0
        self._symbols: dict[tuple[str, str, int, float], QPixmap] = {}
        self._shields: (
            tuple[float, tuple[QPainterPath, QPainterPath, QPainterPath]] | None
        ) = None
        self._edges = _edge_colours(p)
        #: The ink a House's symbol takes on each side's fill.
        self._inks = {
            side: words_on(colour.name(), p)
            for side, colour in _side_colours(p).items()
        }
        #: The most height the Hall and what is under it may take (px):
        #: the page's view, once it is in one, so the tally shows with the
        #: seats without scrolling. None: as tall as its width makes it.
        self._room: int | None = None
        self._view: QWidget | None = None
        self.setMouseTracking(True)
        self.setAccessibleName("The Hall")
        self._refresh()

    # -- what is drawn --

    def _refresh(self) -> None:
        """Work out the benches and where their seats sit, and turn over
        any seat whose side has changed since it was last drawn."""
        self._benches = hall.benches(
            self.saga, self.tribunal, self.record, self.case, self.called
        )
        self._layout = hall.layout(
            hall.plan_of(self.tribunal), [len(b.seats) for b in self._benches]
        )
        self._speakers = {
            s.role: s
            for s in hall.speakers(self.saga, self.tribunal, self.record, self.case)
        }
        # A name-one ballot's jar on the floor, with what it holds.
        self._jar = hall.jar_step(self.tribunal, self.record)
        self._sherds = self._jar.sherds(self.record) if self._jar else None
        # While the vote is called the hall fills covenant by covenant:
        # nothing has changed its vote, so nothing turns over.
        if self.called is None:
            self._turn_changed()
        self.update()

    def _turn_changed(self) -> None:
        """Turn over each seat whose covenant's vote has changed since the
        Hall was last drawn (a covenant whose seats changed in number is
        drawn afresh)."""
        key = (
            self.saga.id,
            self.tribunal.id,
            self.case.id if self.case is not None else "",
        )
        before = SEEN.get(key, {})
        now = {b.covenant.id: tuple(s.side for s in b.seats) for b in self._benches}
        SEEN[key] = now
        changed: dict[tuple[int, int], str] = {}
        for group, bench in enumerate(self._benches):
            was = before.get(bench.covenant.id)
            sides = now[bench.covenant.id]
            if was is None or len(was) != len(sides):
                continue
            changed |= {
                (group, index): old
                for index, (old, side) in enumerate(zip(was, sides))
                if old != side
            }
        if changed:
            self.flipping = changed
            motion.tween(self, self._turn, FLIP_MS, name="flip", done=self._turned)

    def _turn(self, value: float) -> None:
        self.flip = value
        self.update()

    def _turned(self) -> None:
        self.flipping = {}
        self.flip = 1.0
        self.update()

    def hold_flips(self) -> None:
        """Keep the seats turning over on their old side until
        let_flips_go: a debate's rows come in first."""
        running = self.findChild(
            QVariantAnimation, "flip", Qt.FindChildOption.FindDirectChildrenOnly
        )
        if running is not None:
            running.setObjectName("")
            running.stop()
        if self.flipping:
            self.flip = 0.0
            self.update()

    def let_flips_go(self) -> None:
        """Turn over the seats hold_flips kept."""
        if self.flipping:
            motion.tween(self, self._turn, FLIP_MS, name="flip", done=self._turned)

    def pulse_speaker(self, role: str) -> None:
        """Swell the disc of the speaker `role` (FOR or AGAINST) and let it
        settle, as the roll call's seats do, when their attack costs the
        other side levels; with no motion, nothing moves."""
        self.speaking = role
        motion.tween(self, self._speaking, PULSE_MS, name="speaker", done=self._spoken)

    def _speaking(self, value: float) -> None:
        self.speech = value
        self.update()

    def _spoken(self) -> None:
        self.speaking, self.speech = None, 0.0
        self.update()

    def benches(self) -> list[hall.Bench]:
        return self._benches

    def seat_layout(self) -> hall.Layout:
        """Where every seat and figure sits, in hall units."""
        return self._layout

    # -- size and place --

    def _scale(self) -> float:
        return self._fitted(self.width())

    def _fitted(self, width: int) -> float:
        """How wide the hall is drawn in `width` px: no wider than
        WIDEST_PX, and no taller with what is under it than the page's
        view, down to NARROWEST_PX."""
        scale = float(min(width, WIDEST_PX))
        if self._room is None:
            return scale
        for _ in range(2):  # what is under the hall grows a little with it
            tall = (self._room - self._under(scale)) / self._layout.height
            scale = min(scale, max(tall, float(NARROWEST_PX)))
        return min(scale, float(width))

    def _left(self) -> float:
        return (self.width() - self._scale()) / 2

    def at(self, point: hall.Point) -> QPointF:
        """Where a point in hall units is on the widget."""
        scale = self._scale()
        return QPointF(self._left() + point[0] * scale, point[1] * scale)

    def _hall_point(self, x: float, y: float) -> hall.Point:
        scale = self._scale()
        return ((x - self._left()) / scale, y / scale)

    @staticmethod
    def _bar_tall(scale: float) -> float:
        """The tally bar's height in a hall `scale` px wide."""
        return max(12.0, round(scale * 0.022))

    def _under(self, scale: float) -> float:
        """The height of what is drawn under the seats: the tally bar and
        its counts with a case in hand, the roll call's caption and Skip
        while the roll is called, else the line of words."""
        if self.rolling:
            return S + CAPTION_TALL + XS + self.skip.sizeHint().height() + S
        if not self._voting():
            return S + 24 + S
        return S + self._bar_tall(scale) + XS + COUNTS_TALL + S

    def sizeHint(self) -> QSize:
        return QSize(760, self.heightForWidth(760))

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        scale = self._fitted(width)
        return math.ceil(scale * self._layout.height + self._under(scale))

    def _watch_the_view(self) -> None:
        """Fit the hall to the scrolling page it is shown in, and again
        whenever that page's view changes height."""
        parent = self.parentWidget()
        while parent is not None and not isinstance(parent, QScrollArea):
            parent = parent.parentWidget()
        view = parent.viewport() if parent is not None else None
        if view is self._view:
            return
        if self._view is not None:
            self._view.removeEventFilter(self)
        self._view = view
        if view is not None:
            view.installEventFilter(self)
            self._fit_to(view.height())

    def _fit_to(self, height: int) -> None:
        room = max(0, height - S)
        if room != self._room:
            self._room = room
            self.updateGeometry()
            self.update()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        view = self._view
        if view is not None and watched is view and event.type() == QEvent.Type.Resize:
            self._fit_to(view.height())
        return super().eventFilter(watched, event)

    # -- calling the vote --

    def call_the_vote(self) -> None:
        """Call the covenants one by one, the hall filling as each votes."""
        self.called = 0
        self._refresh()
        self.timer.start(CALL_STEP)

    def _call_next(self) -> None:
        members = len(self._benches)
        if self.called is None or self.called >= members:
            self.timer.stop()
            self.called = None
        else:
            self.called += 1
        self._refresh()

    def _tally(self) -> tuple[int, int, int]:
        """For, against and the rest: under a secret ballot, the counts
        kept once the vote is held, since no seat shows its side."""
        return hall.shown_tally(self.tribunal, self.record, self.case, self._benches)

    def _magi(self) -> int:
        """The magi in the hall, each writing one sherd."""
        return sum(b.in_person for b in self._benches)

    def _voting(self) -> bool:
        """Whether a case's tally is drawn under the Hall: not while a
        name-one ballot's jar stands on the floor."""
        return self.case is not None and self._jar is None

    def calling(self) -> str:
        """What the Praeco is doing, under the tally bar."""
        benches = self._benches
        if self.called is None or self.called >= len(benches):
            if self._jar is not None:
                return (
                    f"{self._jar.title} · {self._sherds or 0} of "
                    f"{self._magi()} sealed sherds in the jar"
                )
            votes = self._tally()
            if self.case is None:
                return f"{sum(votes)} votes in the hall"
            return hall.tally_words(votes)
        now = benches[self.called].covenant.name
        left = benches[self.called :]
        to_come = sum(len(hall.votes_in(b)) for b in left)
        return (
            f"Calling {now} · {plural(len(left), 'covenant')}, "
            f"{plural(to_come, 'vote')} to come"
        )

    # -- the roll call --

    def _roll_key(self) -> tuple[str, str, str]:
        when = f"{self.record.get('year', '')} {self.record.get('season', '')}"
        return self.saga.id, self.tribunal.id, when

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._watch_the_view()
        if self._roll_due:
            self.play_roll_call()

    def play_roll_call(self) -> None:
        """The Praeco calls each covenant in turn, its wedge filling and
        then pulsing as it answers; once a meeting (a Hall drawn again
        after a change shows the roll called), and at once with movement
        off."""
        self._roll_due = False
        key = self._roll_key()
        if key in ROLLED or not motion.moving() or not self._benches:
            ROLLED.add(key)
            self._rolled_all()
            return
        ROLLED.add(key)
        self.rolled = 0
        self.skip.show()
        self._answer()

    def _answer(self) -> None:
        motion.tween(self, self._filling, FILL_MS, name="roll", done=self._swell)

    def _filling(self, value: float) -> None:
        self.fill, self.pulse = value, 0.0
        self.update()

    def _swell(self) -> None:
        motion.tween(self, self._pulsing, PULSE_MS, name="roll", done=self._answered)

    def _pulsing(self, value: float) -> None:
        self.pulse = value
        self.update()

    def _answered(self) -> None:
        if self.rolled is None:
            return
        self.rolled += 1
        if self.rolled >= len(self._benches):
            self._rolled_all()
        else:
            self._answer()

    def skip_roll_call(self) -> None:
        """Every covenant answers at once."""
        running = self.findChild(
            QVariantAnimation, "roll", Qt.FindChildOption.FindDirectChildrenOnly
        )
        if running is not None:
            running.setObjectName("")
            running.stop()
        self._rolled_all()

    def _rolled_all(self) -> None:
        self.rolled = None
        self.fill, self.pulse = 1.0, 0.0
        self.skip.hide()
        self.update()

    def caption(self) -> tuple[str, str] | None:
        """The roll call's caption: the covenant answering (the last, once
        all have) and the hall so far; None when the roll isn't called."""
        if not self.rolling or not self._benches:
            return None
        return hall.roll_caption(self._benches, self._answering())

    def _answering(self) -> int:
        """The covenant answering the roll: the last, once all have."""
        return self.rolled if self.rolled is not None else len(self._benches) - 1

    def _called(self, group: int | None) -> int | None:
        """`group`, if it has answered the roll (its seats are drawn)."""
        if group is None or (self.rolled is not None and group > self.rolled):
            return None
        return group

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        hint = self.skip.sizeHint()
        top = self._scale() * self._layout.height + S + CAPTION_TALL + XS
        self.skip.setGeometry(
            round((self.width() - hint.width()) / 2),
            round(top),
            hint.width(),
            hint.height(),
        )

    # -- the pointer --

    def _group_under(self, x: float, y: float) -> int | None:
        return hall.group_at(self._layout, *self._hall_point(x, y))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        here = event.position()
        group = self._called(self._group_under(here.x(), here.y()))
        self.setToolTip(self._benches[group].covenant.name if group is not None else "")
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self.on_choose is None:
            super().mousePressEvent(event)
            return
        x, y = self._hall_point(event.position().x(), event.position().y())
        officer = self._officer_at(x, y)
        if officer is not None and self.on_mark_officer is not None:
            self.on_mark_officer(officer)
            return
        placed = hall.seat_at(self._layout, x, y)
        if placed is not None and self._called(placed.group) is None:
            placed = None
        key = (self.saga.id, self.tribunal.id)
        before = CHOSEN.get(key)
        if placed is not None:
            bench = self._benches[placed.group]
            seat = bench.seats[placed.seat]
            CHOSEN[key] = (bench.covenant.id, placed.seat)
            marks = self.rolling and not seat.proxy and self.on_mark is not None
            if marks and isinstance(bench.covenant, Covenant):
                assert self.on_mark is not None
                self.on_mark(bench, seat)
            elif self._again(before, CHOSEN[key]):
                assert self.on_again is not None
                self.on_again(bench, seat)
            else:
                self.on_choose(bench, seat)
            return
        group = self._called(hall.group_at(self._layout, x, y))
        if group is not None:
            CHOSEN[key] = (self._benches[group].covenant.id, None)
            if self._again(before, CHOSEN[key]):
                assert self.on_again is not None
                self.on_again(self._benches[group], None)
            else:
                self.on_choose(self._benches[group], None)
        else:
            CHOSEN.pop(key, None)
            self.on_choose(None, None)

    def _again(
        self, before: tuple[str, int | None] | None, now: tuple[str, int | None]
    ) -> bool:
        """Whether a click chose again what was chosen, with a case to vote
        on and the roll called."""
        return (
            before == now
            and self.on_again is not None
            and self.case is not None
            and not self.rolling
        )

    def _officer_at(self, x: float, y: float) -> hall.Speaker | None:
        """The officer whose disc is at (x, y) in hall units, while the
        roll is called and they answer it."""
        if not self.rolling:
            return None
        figure = hall.figure_at(self._layout, x, y)
        if figure is None or figure.role not in hall.OFFICERS:
            return None
        speaker = self._speakers.get(figure.role)
        return speaker if speaker is not None and speaker.magus_id else None

    def chosen(self) -> tuple[hall.Bench, hall.Seat | None] | None:
        """The wedge (and seat) last chosen in this Tribunal's Hall, if it
        is still there."""
        found = CHOSEN.get((self.saga.id, self.tribunal.id))
        if found is None:
            return None
        covenant_id, place = found
        for bench in self._benches:
            if bench.covenant.id != covenant_id:
                continue
            if place is None:
                return bench, None
            if place < len(bench.seats):
                return bench, bench.seats[place]
        return None

    # -- drawing --

    def _symbol(self, house_id: str | None, colour: str, px: int) -> QPixmap | None:
        """The House's symbol, `px` square in `colour`, drawn once for
        each screen's pixel ratio."""
        path = artwork.house_symbol(house_id)
        if path is None or px < 6:
            return None
        ratio = self.devicePixelRatioF() or 1.0
        key = (str(path), colour, px, ratio)
        found = self._symbols.get(key)
        if found is None:
            found = pictures.pixmap(path, colour, px, ratio)
            self._symbols[key] = found
        return found

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale = self._scale()
        self._paint_details(painter, scale)
        self._paint_dividers(painter)
        colours = _side_colours(self.p)
        for placed in self._layout.seats:
            # A covenant not yet called to the roll has no one seated.
            if self.rolled is None or placed.group <= self.rolled:
                self._paint_seat(painter, placed, scale, colours)
        for figure in self._layout.figures:
            speaker = self._speakers.get(figure.role)
            if speaker is not None:
                self._paint_figure(painter, figure, speaker, scale)
        floor = scale * self._layout.height
        caption = self.caption()
        if caption is not None:
            self._paint_caption(painter, floor, caption)
        elif self._voting():
            self._paint_tally(painter, floor)
        else:
            painter.setPen(QColor(self.p["label"]))
            painter.setFont(serif(HINT, italic=True))
            painter.drawText(
                QRectF(self._left(), floor + S, scale, 24),
                Qt.AlignmentFlag.AlignCenter,
                self.calling(),
            )
        painter.end()

    def _box(self, box: hall.Box, scale: float) -> QRectF:
        """Where a box in hall units is on the widget, `scale` px wide."""
        left, top, wide, tall = box
        return QRectF(
            self.at((left, top)), QSize(round(wide * scale), round(tall * scale))
        )

    def _paint_details(self, painter: QPainter, scale: float) -> None:
        """What the Hall draws besides its seats, under them: outlines in
        the rule's colour, the tables filled in the panel's, the banners
        in the gilt mark's."""
        p = self.p
        rule, panel = QColor(p["rule"]), QColor(p["panel"])
        thin = max(1.0, scale / 700)

        def corner(box: QRectF) -> float:
            return min(box.width(), box.height()) * 0.18

        def arch(box: QRectF, _words: str) -> None:
            path = QPainterPath(box.bottomLeft())
            path.arcTo(
                QRectF(box.left(), box.top(), box.width(), box.width()), 180, -180
            )
            path.lineTo(box.bottomRight())
            painter.setPen(QPen(rule, 2 * thin))
            painter.drawPath(path)

        def rounded(box: QRectF, _words: str) -> None:
            painter.drawRoundedRect(box, corner(box), corner(box))

        def table(box: QRectF, _words: str) -> None:
            painter.setBrush(panel)
            painter.drawRoundedRect(box, corner(box), corner(box))

        def throne(box: QRectF, _words: str) -> None:
            painter.setPen(QPen(QColor(p["heading"]), thin))
            painter.drawRoundedRect(box, corner(box), corner(box))

        def cave(box: QRectF, _words: str) -> None:
            painter.setPen(QPen(rule, 2 * thin))
            painter.drawRoundedRect(box, scale * 0.05, scale * 0.05)

        def wall(box: QRectF, _words: str) -> None:
            painter.fillRect(box, rule)

        def bank(box: QRectF, _words: str) -> None:
            # Ends rounded by half its height: a circle when its box is
            # square, round at either end and straight between when long.
            painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)

        def rampart(box: QRectF, words: str) -> None:
            painter.setPen(QPen(rule, max(3.0, scale / 110)))
            bank(box, words)

        def stone(box: QRectF, _words: str) -> None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(rule)
            painter.drawRoundedRect(box, box.width() / 2, box.width() / 2)

        def banner(box: QRectF, _words: str) -> None:
            # A swallowtail pennant, its tails pointing down.
            pennant = QPainterPath(box.topLeft())
            pennant.lineTo(box.topRight())
            pennant.lineTo(box.bottomRight())
            pennant.lineTo(box.center().x(), box.bottom() - box.height() * 0.3)
            pennant.lineTo(box.bottomLeft())
            pennant.closeSubpath()
            painter.fillPath(pennant, QColor(p["mark"]))

        def label(box: QRectF, words: str) -> None:
            self._words(painter, box, words, serif(HINT, caps=True), p["label"])

        #: How each kind of detail is drawn.
        painters: dict[str, Callable[[QRectF, str], None]] = {
            hall.ARCH: arch,
            hall.DAIS: rounded,
            hall.PLATFORM: rounded,
            hall.TABLE: table,
            hall.THRONE: throne,
            hall.CAVE: cave,
            hall.WALL: wall,
            hall.BANK: bank,
            hall.RAMPART: rampart,
            hall.STONE: stone,
            hall.BANNER: banner,
            hall.LABEL: label,
            hall.PILLAR: lambda box, _words: _paint_drum(painter, box, panel),
            hall.JAR: lambda box, _words: self._paint_jar(painter, box, thin),
        }
        painter.save()
        for detail in self._layout.details:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(rule, thin))
            painters[detail.kind](self._box(detail.box, scale), detail.words)
        painter.restore()

    def _paint_jar(self, painter: QPainter, box: QRectF, thin: float) -> None:
        """The sherd jar, filled as far as the sherds cast so far reach
        of the magi in the hall, a sealed sherd dropping in over its lip;
        nothing while no name-one ballot is in hand."""
        if self._sherds is None:
            return
        p = self.p
        heading, mark = QColor(p["heading"]), QColor(p["mark"])
        path = _jar_path(box)
        painter.setPen(QPen(heading, 1.5 * thin))
        painter.setBrush(QColor(p["panel"]))
        painter.drawPath(path)
        magi = self._magi()
        share = min(1.0, (self._sherds or 0) / magi) if magi else 0.0
        painter.save()
        painter.setClipPath(path)
        level = box.bottom() - box.height() * 0.85 * share
        painter.fillRect(
            QRectF(box.left(), level, box.width(), box.bottom() - level), mark
        )
        painter.restore()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        s = box.width() * 0.18
        top = box.top() - 0.4 * s
        mid = box.center().x() + box.width() * 0.55
        drop = QPainterPath(QPointF(mid - s, top))
        drop.lineTo(mid + s * 0.9, top - s * 0.4)
        drop.lineTo(mid + s * 0.5, top + s * 1.1)
        drop.lineTo(mid - s * 0.6, top + s * 0.9)
        drop.closeSubpath()
        painter.fillPath(drop, mark)
        painter.setPen(QPen(heading, thin))
        painter.drawPath(drop)

    def _paint_dividers(self, painter: QPainter) -> None:
        pen = QPen(QColor(self.p["rule"]), 1.0, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        for start, end in self._layout.dividers:
            painter.drawLine(self.at(start), self.at(end))

    def _paint_seat(
        self,
        painter: QPainter,
        placed: hall.Placed,
        scale: float,
        colours: dict[str, QColor],
    ) -> None:
        bench = self._benches[placed.group]
        seat = bench.seats[placed.seat]
        key = (placed.group, placed.seat)
        side = seat.side if bench.called else meeting.UNDECIDED
        turning = key in self.flipping and self.flip < 1.0
        if turning and self.flip < 0.5:
            side = self.flipping[key]
        if side == ABSTAIN:
            # An abstaining seat is drawn as an undecided one: neither way.
            side = meeting.UNDECIDED
        size = placed.size * scale
        centre = self.at(placed.point)
        painter.save()
        painter.translate(centre)
        shown = OUT_OPACITY if seat.out else 1.0
        if placed.group == self.rolled:
            # Answering the roll: its wedge fills in, then swells and settles.
            shown *= self.fill
            swell = 1.0 + PULSE_SWELL * math.sin(math.pi * self.pulse)
            painter.scale(swell, swell)
        painter.setOpacity(shown)
        if turning:
            # Turned edge-on half-way, the shield shows its new side after.
            painter.scale(max(0.05, abs(math.cos(math.pi * self.flip))), 1.0)
        outline, dashed, edge = self._shield(size)
        if side == meeting.UNDECIDED:
            painter.fillPath(dashed, colours[side])
            ink = self.p["vote-undecided"]
        else:
            painter.fillPath(outline, colours[side])
            painter.fillPath(edge, self._edges[side])
            ink = self._inks[side]
        mark = int(size * 0.6)
        symbol = self._symbol(seat.house_id, ink, mark) if size >= 12 else None
        if symbol is not None:
            top = -size * hall.SHIELD_HEIGHT / 2
            painter.drawPixmap(QPointF(-mark / 2, top + size * 0.2), symbol)
        painter.restore()

    def _shield(self, size: float) -> tuple[QPainterPath, QPainterPath, QPainterPath]:
        """A seat's shield `size` wide centred on the origin: its outline,
        its dashed edge (undecided) and its solid edge, worked out once."""
        if self._shields is None or self._shields[0] != size:
            outline = shields.shield_path(QRectF(*hall.seat_box(0.0, 0.0, size)))
            dashed = QPainterPathStroker()
            dashed.setWidth(max(1.0, size / 14))
            dashed.setDashPattern(Qt.PenStyle.DashLine)
            solid = QPainterPathStroker()
            solid.setWidth(max(1.0, size / 16))
            self._shields = (
                size,
                (outline, dashed.createStroke(outline), solid.createStroke(outline)),
            )
        return self._shields[1]

    def _paint_figure(
        self,
        painter: QPainter,
        figure: hall.Figure,
        speaker: hall.Speaker,
        scale: float,
    ) -> None:
        p = self.p
        centre = self.at(figure.point)
        radius = figure.radius * scale
        painter.save()
        if figure.role == self.speaking:
            # A speaker's attack has told: their disc swells and settles.
            swell = 1.0 + PULSE_SWELL * math.sin(math.pi * self.speech)
            painter.translate(centre)
            painter.scale(swell, swell)
            painter.translate(-centre)
        # An officer marked absent from the roll is faded, as a seat is.
        painter.setOpacity(OUT_OPACITY if speaker.out else 1.0)
        if figure.role in hall.OFFICERS:
            # An officer of the Tribunal: parchment, ringed in its heading.
            fill, ring, ink = QColor(p["panel"]), QColor(p["heading"]), p["heading"]
        else:
            fill = _side_colours(p)[figure.role]
            ring = self._edges[figure.role]
            ink = words_on(fill.name(), p)
        painter.setPen(QPen(ring, max(1.5, radius / 14)))
        painter.setBrush(fill)
        painter.drawEllipse(centre, radius, radius)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(ink), max(1.0, radius / 22)))
        painter.drawEllipse(centre, radius * 0.8, radius * 0.8)
        mark = int(radius * 1.05)
        symbol = self._symbol(speaker.house_id, ink, mark)
        if symbol is not None:
            painter.drawPixmap(
                QPointF(centre.x() - mark / 2, centre.y() - mark / 2), symbol
            )
        box = self._box(figure.label, scale)
        if figure.role in hall.OFFICERS:
            self._words(
                painter, box, speaker.name, serif(LABEL, caps=True), p["heading"]
            )
        painter.restore()
        if figure.role in hall.OFFICERS:
            return
        half = box.height() / 2
        name_box = QRectF(box.left(), box.top(), box.width(), half)
        words_box = QRectF(box.left(), box.top() + half, box.width(), half)
        self._words(
            painter, name_box, speaker.name, serif(VALUE, italic=True), p["heading"]
        )
        self._words(
            painter, words_box, speaker.words, serif(HINT, caps=True), p["label"]
        )

    def _words(
        self, painter: QPainter, box: QRectF, words: str, font: QFont, colour: str
    ) -> None:
        """`words` centred in `box`, cut short to fit its width."""
        painter.setFont(font)
        painter.setPen(QColor(colour))
        fitted = QFontMetricsF(font).elidedText(
            words, Qt.TextElideMode.ElideRight, box.width()
        )
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, fitted)

    def _paint_caption(
        self, painter: QPainter, floor: float, caption: tuple[str, str]
    ) -> None:
        """The roll call's caption under the hall: the covenant answering
        with its arms, and the hall so far under it."""
        p = self.p
        answers, counts = caption
        scale = self._scale()
        bench = self._benches[self._answering()]
        top = floor + S
        half = CAPTION_TALL / 2
        font = serif(VALUE, italic=True)
        wide = QFontMetricsF(font).horizontalAdvance(answers)
        arms_wide = CAPTION_ARMS + S if bench.arms is not None else 0
        left = self._left() + (scale - wide - arms_wide) / 2
        if bench.arms is not None:
            tall = CAPTION_ARMS * shields.HEIGHT
            shields.paint(
                painter,
                bench.arms,
                QRectF(left, top + (half - tall) / 2, CAPTION_ARMS, tall),
                p["heading"],
            )
        painter.setFont(font)
        painter.setPen(QColor(p["heading"]))
        painter.drawText(
            QRectF(left + arms_wide, top, wide + 1, half),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            answers,
        )
        self._words(
            painter,
            QRectF(self._left(), top + half, scale, half),
            counts,
            serif(HINT, italic=True),
            p["label"],
        )

    def _paint_tally(self, painter: QPainter, floor: float) -> None:
        """The tally bar: For filling from its left, Against from its
        right, the undecided between, a mark half-way; the counts under
        its ends and what is left to decide between them."""
        p = self.p
        scale = self._scale()
        yes, no, undecided = self._tally()
        total = max(1, yes + no + undecided)
        left, wide = self._bar_span(scale)
        top = floor + S
        tall = self._bar_tall(scale)
        bar = QRectF(left, top, wide, tall)
        painter.fillRect(bar, QColor(p["panel"]))
        colours = _side_colours(p)
        painter.fillRect(
            QRectF(left, top, wide * yes / total, tall), colours[meeting.FOR]
        )
        against = wide * no / total
        painter.fillRect(
            QRectF(left + wide - against, top, against, tall), colours[meeting.AGAINST]
        )
        painter.setPen(QPen(QColor(p["mark"]), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(bar)
        middle = left + wide / 2
        painter.setPen(QPen(QColor(p["heading"]), 2.0))
        painter.drawLine(QPointF(middle, top - XS), QPointF(middle, top + tall + XS))
        counts = QRectF(left, top + tall + XS, wide, COUNTS_TALL)
        painter.setPen(QColor(p["heading"]))
        font = self._counts_font(scale)
        painter.setFont(font)
        for_words, against_words = self._counts_words()
        painter.drawText(
            counts,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            for_words,
        )
        painter.drawText(
            counts,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            against_words,
        )
        self._words(
            painter,
            self.tally_words_box(),
            self.calling(),
            serif(HINT, italic=True),
            p["label"],
        )

    def _bar_span(self, scale: float) -> tuple[float, float]:
        """Where the tally bar starts across the widget, and its width."""
        if scale < BAR_FULL_PX:
            return self._left(), scale
        return self._left() + BAR_LEFT * scale, (BAR_RIGHT - BAR_LEFT) * scale

    @staticmethod
    def _counts_font(scale: float) -> QFont:
        return _display(max(COUNTS_LEAST, min(COUNTS_SIZE, scale / 40)))

    def _counts_words(self) -> tuple[str, str]:
        yes, no, _undecided = self._tally()
        return f"{yes} For", f"Against {no}"

    def tally_words_box(self) -> QRectF:
        """Where the words between the tally's counts go: what is left to
        decide fills the room between them."""
        scale = self._scale()
        left, wide = self._bar_span(scale)
        top = scale * self._layout.height + S + self._bar_tall(scale) + XS
        metrics = QFontMetricsF(self._counts_font(scale))
        count_wide = max(metrics.horizontalAdvance(w) for w in self._counts_words())
        count_wide += S
        return QRectF(
            left + count_wide, top, max(0.0, wide - 2 * count_wide), COUNTS_TALL
        )


# ------------------------------------------------------- the opening card


class OpeningCard(QWidget):
    """Over the whole window as a meeting opens: the year, the Tribunal's
    name, where it is opened, each covenant's arms hung in turn and the
    hall's numbers. Enter the Hall, a click or any key closes it, and
    `then` (the meeting's next step) runs."""

    def __init__(
        self,
        window: QWidget,
        card: hall.OpeningCard,
        p: Palette,
        then: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(window)
        self.card, self.p, self.then = card, p, then
        self._opacity = 0.0
        self.hung = 0
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setGeometry(window.rect())
        column = QVBoxLayout(self)
        column.addStretch(2)
        c = self.colours = opening_card(p)
        for words, colour, font in (
            (card.anno, c["gold"], serif(15, caps=True)),
            (card.title, c["gold"], _display(44)),
            (card.opened, c["parchment"], serif(19, italic=True)),
        ):
            label = text(words, colour, font, wrap=True)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addWidget(label)
        column.addSpacing(16)
        self.shields = QWidget()
        self.shields.setMinimumHeight(64)
        column.addWidget(self.shields)
        numbers = text(card.numbers, c["numbers"], serif(12.5, caps=True), wrap=True)
        numbers.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(numbers)
        column.addStretch(3)
        row = QHBoxLayout()
        row.addStretch(1)
        enter = QPushButton("Enter the Hall")
        enter.setObjectName("enterHall")
        enter.setCursor(Qt.CursorShape.PointingHandCursor)
        enter.setStyleSheet(
            f"QPushButton#enterHall{{background:{c['button']};color:{c['button-text']};"
            f"border:1px solid {c['gold']};border-radius:4px;padding:10px 46px;"
            "font-size:15px;}"
        )
        enter.clicked.connect(self.close)
        row.addWidget(enter)
        row.addStretch(1)
        column.addLayout(row)
        column.addSpacing(48)
        self.hanging = QTimer(self)
        self.hanging.timeout.connect(self._hang_next)

    def _fade(self, value: float) -> None:
        self._opacity = value
        self.update()

    def play(self) -> None:
        """Fade the card in and hang the arms one by one; with no motion,
        all at once."""
        self.raise_()
        self.show()
        self.setFocus()
        motion.tween(self, self._fade, FADE_MS, name="fade")
        if motion.moving():
            self.hanging.start(HANG_STEP)
        else:
            self.hung = len(self.card.arms)
            self.update()

    def _hang_next(self) -> None:
        self.hung += 1
        if self.hung >= len(self.card.arms):
            self.hanging.stop()
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._opacity)
        vignette = QRadialGradient(
            QPointF(self.width() / 2, self.height() / 2),
            max(self.width(), self.height()) * 0.7,
        )
        middle, edge = QColor(self.colours["dark"]), QColor(self.colours["darker"])
        middle.setAlpha(225)
        edge.setAlpha(250)
        vignette.setColorAt(0, middle)
        vignette.setColorAt(1, edge)
        painter.fillRect(self.rect(), vignette)
        hung = self.card.arms[: self.hung]
        if hung:
            size = 40.0
            gap = 20.0
            row_width = len(self.card.arms) * (size + gap) - gap
            top = self.shields.geometry().top() + 6
            left = (self.width() - row_width) / 2
            for i, (_name, found) in enumerate(hung):
                shields.paint(
                    painter,
                    found,
                    QRectF(left + i * (size + gap), top, size, size * shields.HEIGHT),
                    self.colours["button"],
                )
        painter.end()

    def closeEvent(self, event: QCloseEvent) -> None:
        then, self.then = self.then, None
        if then is not None:
            QTimer.singleShot(0, then)
        super().closeEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        self.close()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.close()
