"""The Chronicle pane (the Virtual Tabletop preview): docked on the right
of the saga window while a Session is Under way, it shows the Chronicle as
whoever sits here may see it, on a gilt leaf like the Inspector's, in the
theme's own frame. Each roll is a card: who rolled (the character, and its
player in smaller type), what for, the dice as ten-sided dice with their
faces, and the outcome, set largest. At its foot (chronicle_foot) are
Speaking as and the die over the Chronicle line (chronicle_commands parses
what is typed).

The Session's storyguide strikes a roll with the Strike beside its dice,
or Strike on the dice's menu. A struck roll keeps its card, quietly:
the card faded, a fine rule struck through its dice and its total, and
"Struck" with the reason beneath in small italic.

Collapsed, it is a thin strip on the right edge, its name running up it
and a count of entries come since; a click opens it again. It folds as
every sheet's Inspector does (fold.FoldingPane). A Blind result or a line
for you pulses the strip once (not with Reduce motion), and it never opens
by itself. Whether it is open or collapsed is remembered.

Pattern: Observer. The pane subscribes to the Chronicle (Chronicle.subscribe)
and is told of each new entry, as a Remote seat's event connection is; it
reads every entry through the core's audience filter."""

from __future__ import annotations

import html
from collections.abc import Callable, Sequence
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QAction,
    QColor,
    QContextMenuEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QScrollArea,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import (
    at_table,
    cast_posts,
    chronicle,
    chronicle_commands,
    dice_text,
    fight_turns,
    fights,
    host_table,
    paths,
    picture_files,
    references,
    roll_record,
    settings,
    shows,
    table_rules,
)
from ..commands import Command, Refuse
from ..forms import action_card, free_roll, roll_request, scene_verbs
from ..forms import message as message_forms
from ..forms import now_playing as now_verbs
from ..forms import show as show_forms
from ..handout_layout import Reading
from ..markup import escape
from ..models import Saga, Session
from ..picture_files import PictureSource
from ..rules import dice as dice_rules
from . import handout_copy, pictures, sounds
from .chronicle_foot import LINK_RECORD, ROLL_REQUEST, ChronicleFoot
from .drawn_die import Die, number_font
from .figures import linked_value
from .fold import FoldingPane
from .forms import delete_once_closed, offer_pdf
from .handout_page import HandoutWindow
from .style import gilding
from .style.frame import CLOSE
from .style.ornaments import ShortRule
from .style.pieces import heading as heading_font
from .style.pieces import heading_ink, own_sheet
from .style.tokens import DATA, HEADING, HINT, LABEL, VALUE, XL, XS, S
from .style.window_frame import Window
from .themes import Palette
from .widgets import FlowLayout, serif, text

#: The setting that remembers a collapsed pane.
COLLAPSED = "chronicle_pane_collapsed"
#: The setting that keeps each saga's last Speaking as choice.
SPEAKING_AS = "chronicle_speaking_as"
WIDTH = 340
#: A die's side, and a botch die's, in pixels.
DIE = 44
BOTCH_DIE = 34
#: More botch dice than this go on a line of their own.
MOST_ON_A_LINE = 4


def _kept_speakers() -> dict[str, str]:
    """Each saga's last Speaking as choice on this computer, by saga id."""
    kept = settings.load_settings().get(SPEAKING_AS)
    if not isinstance(kept, dict):
        return {}
    return {str(k): str(v) for k, v in kept.items()}  # pyright: ignore[reportUnknownVariableType]


def kept_speaker(saga_id: str) -> str | None:
    """The last Speaking as chosen in saga `saga_id` here (None: none)."""
    return _kept_speakers().get(saga_id)


def keep_speaker(saga_id: str, speaker: str) -> None:
    settings.update_settings(**{SPEAKING_AS: _kept_speakers() | {saga_id: speaker}})


# -- a roll's body, read --


def _whole(body: dict[str, object], key: str) -> int:
    """A whole number of a roll's body (the app wrote it; 0 if not)."""
    value = body.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _wholes(body: dict[str, object], key: str) -> list[int]:
    value = body.get(key)
    if not isinstance(value, list):
        return []
    return [v for v in value if isinstance(v, int) and not isinstance(v, bool)]


# -- the dice --


def margin_mark(name: str, label: str, tip: str, p: Palette, hover: str) -> QToolButton:
    """A quiet word in a card's margin that acts when clicked (Strike,
    Confidence): italic, unframed, underlined in `hover` under the pointer."""
    mark = QToolButton()
    mark.setObjectName(name)
    mark.setText(label)
    mark.setToolTip(tip)
    mark.setAutoRaise(True)
    mark.setCursor(Qt.CursorShape.PointingHandCursor)
    mark.setFont(serif(HINT, italic=True))
    mark.setStyleSheet(
        f"QToolButton#{name} {{ color:{p['label']}; border:none;"
        " background:transparent; padding:0 2px; }"
        f" QToolButton#{name}:hover {{ color:{hover};"
        " text-decoration:underline; }"
    )
    return mark


def _dice_of(
    body: dict[str, object], *, form: bool
) -> list[tuple[list[int], bool, list[int]]]:
    """A roll's dice to draw, each as its faces thrown, whether a stress
    die, and its botch dice: a sheet or Free roll's one die; a form roll's
    (`form`) whole dice (a face drawn outside the die helpers on its own),
    or, written before whole dice were kept, every face as drawn."""
    if not form:
        stress = bool(body.get("stress"))
        faces = _wholes(body, "faces") if stress else [_whole(body, "die")]
        return [(faces, stress, _wholes(body, "botch_faces"))]
    kept = body.get("dice")
    if not isinstance(kept, list):
        return [(_wholes(body, "faces"), False, [])]
    found: list[tuple[list[int], bool, list[int]]] = []
    for die in kept:
        if not isinstance(die, dict):
            continue
        if "face" in die:
            found.append(([_whole(die, "face")], False, []))
            continue
        whole = dice_text.whole_die(die)
        if whole.stress:
            found.append((list(whole.faces), True, list(whole.botch_faces)))
        else:  # a simple die, or botch dice rolled on their own
            shown = [whole.value] if whole.faces else []
            found.append((shown, False, list(whole.botch_faces)))
    return found


class DiceRow(QWidget):
    """A roll's dice: the die's throws, then any botch dice. A struck
    roll's are faded and struck through. `strike` (the Session's
    storyguide only) is a Strike beside them, and on the dice's menu;
    `spend` (whoever may spend Confidence on it) a Confidence beside them,
    and on the menu too."""

    def __init__(
        self,
        body: dict[str, object],
        p: Palette,
        struck: bool,
        strike: Callable[[], None] | None,
        spend: Callable[[], None] | None = None,
        *,
        form: bool = False,
    ) -> None:
        super().__init__()
        self.p, self.struck, self._strike = p, struck, strike
        self._spend = spend
        self.setObjectName("dice")
        rows = QVBoxLayout(self)
        rows.setContentsMargins(0, XS, 0, XS)
        rows.setSpacing(XS)
        row = QHBoxLayout()
        row.setSpacing(XS)
        rows.addLayout(row)
        for index, (faces, stress, botch) in enumerate(_dice_of(body, form=form)):
            if index:
                row.addSpacing(10)
            row = self._draw_die(rows, row, faces, stress, botch)
        row.addStretch(1)
        #: Strike, for the Session's storyguide on a roll still counting, and
        #: Confidence, for whoever may spend it: quiet words in the margin,
        #: not framed buttons.
        self.confidence_mark = margin_mark(
            "confidence",
            "Confidence",
            "Spend Confidence: +3 a point",
            p,
            p["foreground"],
        )
        self.confidence_mark.clicked.connect(self.spend)
        self.confidence_mark.setVisible(self.can_spend)
        row.addWidget(self.confidence_mark, 0, Qt.AlignmentFlag.AlignBottom)
        self.strike_mark = margin_mark(
            "strike",
            "Strike",
            "Strike this roll from the count, with a reason",
            p,
            p["text-error"],
        )
        self.strike_mark.clicked.connect(self.strike)
        self.strike_mark.setVisible(self.can_strike)
        row.addWidget(self.strike_mark, 0, Qt.AlignmentFlag.AlignBottom)

    def _draw_die(
        self,
        rows: QVBoxLayout,
        row: QHBoxLayout,
        faces: list[int],
        stress: bool,
        botch: list[int],
    ) -> QHBoxLayout:
        """One die's throws on `row`, each doubling marked, then its botch
        dice (on a line of their own when there are many): the row the
        next die goes on."""
        p, struck = self.p, self.struck
        for index, face in enumerate(faces):
            shown = face if index == 0 or face or not stress else 10
            zero = stress and index == 0 and shown == 0
            exploded = stress and index < len(faces) - 1 and face == 1
            colour = (
                p["dim"] if struck else (p["text-error"] if zero else p["foreground"])
            )
            row.addWidget(
                Die(
                    shown,
                    colour,
                    DIE,
                    "die",
                    marked=zero,
                    doubled=exploded,
                    paper=p["background"],
                )
            )
            if exploded:
                # The chain, left to right: what the next die is multiplied by.
                times = text(f"×{2 ** (index + 1)}", p["label"], number_font(DATA.size))
                times.setObjectName("doubled")
                times.setToolTip("A 1: roll again and double")
                row.addWidget(times)
        if not botch:
            return row
        row.addSpacing(8)
        if len(botch) > MOST_ON_A_LINE:
            row.addStretch(1)
            row = QHBoxLayout()
            row.setSpacing(XS)
            rows.addLayout(row)
        for face in botch:
            colour = p["text-error"] if face == 0 else p["foreground"]
            row.addWidget(
                Die(
                    face,
                    p["dim"] if struck else colour,
                    BOTCH_DIE,
                    "botch",
                    marked=face == 0,
                    paper=p["background"],
                )
            )
        return row

    @property
    def can_strike(self) -> bool:
        return self._strike is not None and not self.struck

    @property
    def can_spend(self) -> bool:
        return self._spend is not None and not self.struck

    def strike(self) -> None:
        if self._strike is not None and not self.struck:
            self._strike()

    def spend(self) -> None:
        if self._spend is not None and not self.struck:
            self._spend()

    def menu(self) -> QMenu:
        """The dice's menu: Spend Confidence, for whoever may; Strike this
        roll, for the Session's storyguide."""
        found = QMenu(self)
        if self._spend is not None:
            confidence = found.addAction("Spend Confidence…")
            confidence.setEnabled(self.can_spend)
            confidence.triggered.connect(self.spend)
        action = found.addAction("Strike this roll…")
        action.setEnabled(self.can_strike)
        action.triggered.connect(self.strike)
        return found

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        if self.can_strike or self.can_spend:
            self.menu().exec(event.globalPos())

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if not self.struck:
            return
        # A fine red rule through the dice, as a scribe strikes a line.
        dice = [w for w in self.findChildren(Die) if w.isVisible()]
        if not dice:
            return
        left = min(d.geometry().left() for d in dice) - 3
        right = max(d.geometry().right() for d in dice) + 3
        middle = dice[0].geometry().center().y()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(self.p["label"]), 1.2))
        painter.drawLine(QPointF(left, middle), QPointF(right, middle))
        painter.end()


# -- the cards --


class Card(QFrame):
    """One entry of the feed. `line` is the Chronicle's own line for it."""

    def __init__(self, line: str, p: Palette) -> None:
        super().__init__()
        self.line = line
        self.setObjectName("chronicle-card")
        self.setStyleSheet(
            f"QFrame#chronicle-card {{ border:none;"
            f" border-bottom:1px solid {p['rule']}; background:transparent; }}"
        )
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(XS, S, XS, S)
        self.column.setSpacing(XS)


def note_card(
    line: str,
    p: Palette,
    strike: Callable[[], None] | None = None,
    confirm: Callable[[], None] | None = None,
    undefended: bool = False,
) -> Card:
    """A card for an entry that isn't a roll: one line, in italic. A
    spell's blow may be struck (`strike`, the Session's storyguide only,
    a quiet word in the margin); its line then says why. Its effects still
    waiting may be confirmed (`confirm`, theirs too), as may the harm of a
    blow on one who cannot be harmed by mundane means (`undefended`)."""
    card = Card(line, p)
    words = text(line, p["label"], serif(HINT, italic=True), wrap=True)
    if strike is None and confirm is None:
        card.column.addWidget(words)
        return card
    row = QHBoxLayout()
    row.setSpacing(S)
    row.addWidget(words, 1)
    if confirm is not None:
        confirms = margin_mark(
            "confirm-effects",
            "Confirm",
            (
                "Say whether this blow harms one who cannot be harmed by mundane means"
                if undefended
                else "Say which of the spell's effects land"
            ),
            p,
            p["foreground"],
        )
        confirms.clicked.connect(lambda _checked=False: confirm())
        row.addWidget(confirms, 0, Qt.AlignmentFlag.AlignBottom)
    if strike is not None:
        mark = margin_mark(
            "strike",
            "Strike",
            "Strike this blow from the count, with a reason: its spell's "
            "effects are taken back",
            p,
            p["text-error"],
        )
        mark.clicked.connect(strike)
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignBottom)
    card.column.addLayout(row)
    return card


def mythic_feat_card(entry: chronicle.Entry, line: str, p: Palette) -> Card:
    """An Epitome Mythic Feat: character name, Characteristic and 1 Confidence
    in small italic type, then the feat's words (HoH:MC p. 31)."""
    card = Card(line, p)
    who = str(entry.body.get("character_name") or "A character")
    char = str(entry.body.get("characteristic") or "").title()
    points = int(entry.body.get("points") or 1)
    feat = str(entry.body.get("feat") or "")
    named = text(escape(who), heading_ink(p), heading_font(VALUE, p, caps=True))
    named.setObjectName("speaker")
    card.column.addWidget(named)
    card.column.addWidget(
        text(
            escape(f"Mythic Feat  ·  {char}  ·  {points} Confidence spent"),
            p["label"],
            serif(HINT, italic=True),
        )
    )
    card.column.addWidget(text(escape(feat), p["foreground"], serif(VALUE), wrap=True))
    return card


def message_card(
    line: str,
    p: Palette,
    fact: references.Fact,
    follow: Callable[[references.Ref], None],
    speaker: str = "",
) -> Card:
    """A Message: the character it was spoken as, set as a roll's is
    (none out of character), who it is from (and for a Whisper, to whom)
    in small type, then its words, each record named that the reader may
    open a link."""
    card = Card(line, p)
    if speaker:
        named = text(escape(speaker), heading_ink(p), heading_font(VALUE, p, caps=True))
        named.setObjectName("speaker")
        card.column.addWidget(named)
    card.column.addWidget(
        text(escape(fact.label), p["label"], serif(HINT, italic=True))
    )
    words = linked_value(fact, p, follow)
    # Rich text runs lines together: the line breaks written are kept.
    words.setText(words.text().replace("\n", "<br>"))
    words.setObjectName("message-words")
    card.column.addWidget(words)
    return card


def show_card(
    entry: chronicle.Entry,
    line: str,
    p: Palette,
    open_copy: Callable[[], None] | None,
    open_live: Callable[[], None] | None,
    withdraw: Callable[[], None] | None = None,
    *,
    withdrawn: bool = False,
) -> Card:
    """A Show: its title, to whom (chosen Players), and Open for its
    Handout as it stands (none for one who doesn't read it); "Open the
    live record" when the reader may read the record now; Withdraw for the
    Session's storyguide while it is out. It never opens by itself."""
    body = entry.body
    card = Card(line, p)
    said = "The storyguide shows"
    names = [str(n) for n in _list(body, "to_names")]
    if names:
        said += f" {', '.join(names)}"
    card.column.addWidget(text(escape(said), p["label"], serif(HINT, italic=True)))
    title = text(
        escape(str(body.get("title") or "")),
        heading_ink(p),
        heading_font(VALUE, p, caps=True),
        wrap=True,
    )
    title.setObjectName("show-title")
    card.column.addWidget(title)
    if withdrawn:
        gone = text("Withdrawn", p["label"], serif(HINT, italic=True))
        gone.setObjectName("show-withdrawn")
        card.column.addWidget(gone)
    if open_copy is None:
        return card
    row = QHBoxLayout()
    row.setSpacing(S)
    opens = margin_mark(
        "open-show", "Open", "Open its Handout as it stands", p, p["foreground"]
    )
    opens.clicked.connect(lambda _checked=False, act=open_copy: act())
    row.addWidget(opens)
    if withdraw is not None:
        takes = margin_mark(
            "withdraw-show",
            "Withdraw",
            "Withdraw the Show: the Reads it gave are taken back",
            p,
            p["foreground"],
        )
        takes.clicked.connect(lambda _checked=False: withdraw())
        row.addWidget(takes)
    if open_live is not None:
        live = margin_mark(
            "open-live",
            "Open the live record",
            "Open the record as it is now",
            p,
            p["foreground"],
        )
        live.clicked.connect(lambda _checked=False: open_live())
        row.addWidget(live)
    row.addStretch(1)
    card.column.addLayout(row)
    return card


def scene_card(
    entry: chronicle.Entry,
    line: str,
    p: Palette,
    open_picture: Callable[[], None] | None,
) -> Card:
    """A Scene's banner: "A new Scene" in small type, its title set large,
    where it is as the players know it, its aura when the table was told
    it, and "See the map" for its picture."""
    body = entry.body
    card = Card(line, p)
    card.column.addWidget(text("A new Scene", p["label"], serif(HINT, italic=True)))
    title = text(
        escape(str(body.get("title") or "")),
        heading_ink(p),
        heading_font(HEADING, p, caps=True),
        wrap=True,
    )
    title.setObjectName("scene-title")
    card.column.addWidget(title)
    where = text(
        escape(f"At {body.get('place') or ''}"), p["foreground"], serif(HINT), wrap=True
    )
    where.setObjectName("scene-place")
    card.column.addWidget(where)
    if "aura" in body:
        aura = text(escape(f"Aura: {body['aura']}"), p["label"], serif(HINT))
        aura.setObjectName("scene-aura")
        card.column.addWidget(aura)
    if open_picture is not None:
        row = QHBoxLayout()
        sees = margin_mark(
            "scene-picture", "See the map", "Open the Scene's map", p, p["foreground"]
        )
        sees.clicked.connect(lambda _checked=False: open_picture())
        row.addWidget(sees)
        row.addStretch(1)
        card.column.addLayout(row)
    return card


def turn_card(
    line: str, p: Palette, act: Callable[[], None] | None
) -> tuple[Card, QToolButton | None]:
    """A fight's turn: its line, and Act (the action card) while the turn
    is still to be taken by whoever sits here; the card and its Act."""
    card = note_card(line, p)
    if act is None:
        return card, None
    row = QHBoxLayout()
    acts = margin_mark(
        "turn-act", "Act", "Choose this turn's action", p, p["foreground"]
    )
    acts.clicked.connect(lambda _checked=False: act())
    row.addWidget(acts)
    row.addStretch(1)
    card.column.addLayout(row)
    return card, acts


#: The most a shown picture is drawn at, in pixels: a larger one is scaled
#: down to fit (less on a screen too small for it); a smaller one is drawn
#: at its own size.
PICTURE_FIT = (900, 700)

#: The least a large picture is scaled to, however small its screen.
PICTURE_LEAST = QSize(64, 64)


class ShownPicture(Window):
    """A shown picture, as it was shown: at its own size, or scaled down
    to fit PICTURE_FIT and its screen, under its title, with Close. It
    only closes: a picture drawn at a fixed size has nothing to maximise
    into."""

    controls = (CLOSE,)

    def __init__(
        self, shown: shows.Shown, p: Palette, parent: QWidget | None = None
    ) -> None:
        super().__init__(shown.title, p, parent, as_written=True)
        self.setObjectName("shown-picture")
        if shown.title:  # a Scene's map may come with none
            self.add_heading(shown.title)
        loaded = pictures.load_picture(shown.picture)
        self.picture = QLabel()
        self.picture.setObjectName("picture")
        self.column.addWidget(self.picture)
        #: The buttons under it (Save as PDF joins Close here).
        self.buttons_row = self.add_close_row()
        if not isinstance(loaded, pictures.PictureProblem):
            picture = QPixmap.fromImage(loaded)
            fit = self._fit()
            if picture.width() > fit.width() or picture.height() > fit.height():
                picture = picture.scaled(
                    fit,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            self.picture.setPixmap(picture)
        elif shown.coming:
            self.picture.setText("The picture is on its way from the host…")
        else:
            self.picture.setTextFormat(Qt.TextFormat.PlainText)
            self.picture.setWordWrap(True)
            self.picture.setText(loaded.reason)

    def _fit(self) -> QSize:
        """The most the picture may take: PICTURE_FIT, or less where the
        screen's free area, less the window's bar, heading and Close row
        round the picture, is smaller, so the whole window fits on it (a
        Save as PDF the opener adds later sits in Close's row, adding no
        height); never so small the picture can't be drawn at all."""
        layout = self.layout()
        assert layout is not None
        whole = layout.sizeHint()
        empty = self.picture.sizeHint()
        margins = self.column.contentsMargins()
        # The screen it opens on: its opener's (Window.showEvent).
        screen = (self.parentWidget() or self).screen()
        room = screen.availableGeometry().size() - QSize(
            margins.left() + margins.right(), whole.height() - empty.height()
        )
        return QSize(*PICTURE_FIT).boundedTo(room.expandedTo(PICTURE_LEAST))


def _without_name_line(words: str, title: str) -> str:
    """A copy's Markdown without the "# Name" line its sheet opens with
    (markdown_sheet) when the window's heading, `title`, says the same; a
    Show titled otherwise keeps the record's name."""
    first, _, rest = words.partition("\n")
    if first.startswith("# ") and first[2:].strip() == title.strip():
        return rest.lstrip("\n")
    return words


#: The size a record Handout's sheet opens at, in pixels; the window
#: grows by the room its title bar and heading take (Window.head_room).
COPY_SIZE = (640, 720)


class ShownCopy(Window):
    """A record Handout, as its reader reads it now: its sheet, read-only,
    in a window of its own under its title, with Close, which the pane
    closes if the Show is withdrawn. (A written Handout opens on its
    Stationery: handout_copy.)"""

    def __init__(
        self, shown: shows.Shown, p: Palette, parent: QWidget | None = None
    ) -> None:
        super().__init__(shown.title, p, parent, as_written=True)
        self.setObjectName("shown-copy")
        if shown.title:
            self.add_heading(shown.title)
        self.resize(COPY_SIZE[0], COPY_SIZE[1] + self.head_room())
        self.text = QTextBrowser()
        self.text.setObjectName("copy")
        self.text.setOpenLinks(False)
        # The window's paper and ink, never the system's white box.
        self.text.setStyleSheet(
            "QTextBrowser { background:transparent; border:none;"
            f" color:{p['foreground']} }}"
        )
        self.text.viewport().setAutoFillBackground(False)
        # Markdown only: any HTML in a record's words is never drawn as such.
        self.text.document().setMarkdown(
            _without_name_line(shown.text, shown.title),
            QTextDocument.MarkdownFeature.MarkdownDialectGitHub
            | QTextDocument.MarkdownFeature.MarkdownNoHTML,
        )
        self.column.addWidget(self.text, 1)
        #: The buttons under it (Save as PDF joins Close here).
        self.buttons_row = self.add_close_row()


class RequestRow(NamedTuple):
    """One character of a Roll request, as its card shows it."""

    name: str
    #: What came of it so far, said in words ("…", "rolled").
    result: str
    #: The answers this reader may give: a label and what it does.
    rolls: list[tuple[str, Callable[[], None]]]
    #: The answer's roll this reader may see, drawn as the standard card's.
    answered: roll_record.Roll | None = None
    #: Why the answer was struck (None: it counts).
    struck: str | None = None


def request_card(
    line: str,
    p: Palette,
    rows: list[RequestRow],
    kept: str,
    outcome: Callable[[], None] | None,
) -> Card:
    """A Roll request: what it asks, then each character with its answer
    as it comes in (the Roll buttons for whoever answers it; an answer
    this reader may see, drawn as the standard card's roll), the Ease
    Factor kept from the players (`kept`, the storyguide's alone) and, for
    the storyguide, an outcome to note."""
    card = Card(line, p)
    asked = text(line, heading_ink(p), serif(VALUE, italic=True), wrap=True)
    asked.setObjectName("asked")
    card.column.addWidget(asked)
    for asked_of in rows:
        answered = asked_of.answered
        row = QHBoxLayout()
        row.setSpacing(S)
        who = text(asked_of.name, p["foreground"], heading_font(LABEL, p, caps=True))
        who.setObjectName("who")
        row.addWidget(who)
        row.addStretch(1)
        if answered is None:
            shown = text(
                asked_of.result, p["label"], number_font(DATA.size, bold=False)
            )
            shown.setObjectName("result")
            row.addWidget(shown)
        for label, act in asked_of.rolls:
            button = margin_mark(
                "answer", label, f"{label}: rolled at the host", p, p["foreground"]
            )
            button.clicked.connect(lambda _checked=False, act=act: act())
            row.addWidget(button)
        card.column.addLayout(row)
        if answered is not None:
            struck = asked_of.struck
            _standard_roll(card, answered, p, struck=struck is not None, strike=None)
            _say_struck(card, struck, p)
    if kept:
        hidden = text(kept, p["label"], serif(HINT, italic=True), wrap=True)
        hidden.setObjectName("kept")
        card.column.addWidget(hidden)
    if outcome is not None:
        note = margin_mark(
            "outcome", "Outcome", "Note what came of it", p, p["foreground"]
        )
        note.clicked.connect(lambda _checked=False: outcome())
        card.column.addWidget(note, 0, Qt.AlignmentFlag.AlignLeft)
    return card


def roll_card(
    entry: chronicle.Entry,
    line: str,
    p: Palette,
    who_rolled: str,
    reason: str | None,
    strike: Callable[[], None] | None,
    spend: Callable[[], None] | None = None,
) -> Card:
    """Who rolled, what for, how the total was made (a roll from the
    sheet), the dice and the outcome; `reason` when the roll was struck."""
    body = entry.body
    card = Card(line, p)
    top = QHBoxLayout()
    top.setSpacing(S)
    character = str(body.get("character_name") or "") or "The storyguide"
    quiet = reason is not None
    if "total" not in body:
        return note_card(line, p)
    name = text(
        character,
        p["dim"] if quiet else heading_ink(p),
        heading_font(VALUE, p, caps=True),
    )
    name.setObjectName("who")
    top.addWidget(name)
    if who_rolled:
        player = text(who_rolled, p["dim"], serif(HINT, italic=True))
        player.setObjectName("player")
        top.addWidget(player, 0, Qt.AlignmentFlag.AlignBottom)
    top.addStretch(1)
    _mark_visibility(top, entry, p)
    card.column.addLayout(top)
    if body.get("for"):
        ink = p["dim"] if quiet else p["foreground"]
        what = text(str(body["for"]), ink, serif(VALUE, italic=True), wrap=True)
        what.setObjectName("what")
        card.column.addWidget(what)
    rolls = roll_record.rolls_of(body)
    if rolls:  # kept with its record: the standard card's roll
        for index, roll in enumerate(rolls):
            first = not index
            _standard_roll(
                card,
                roll,
                p,
                quiet,
                strike if first else None,
                spend if first else None,
            )
        _say_struck(card, reason, p)
        return card
    terms = chronicle.terms_of(body)
    if not _modifier_alone(terms):
        made = text(
            chronicle.terms_text(terms),
            p["dim"] if quiet else p["label"],
            serif(HINT),
            wrap=True,
        )
        made.setObjectName("terms")
        card.column.addWidget(made)
    card.column.addWidget(DiceRow(body, p, reason is not None, strike, spend))
    card.column.addWidget(_outcome(body, p, reason is not None))
    if body.get("entered_by"):
        said = dice_text.entered_mark(body["entered_by"])
        entered = text(said, p["dim"] if quiet else p["label"], serif(HINT))
        entered.setObjectName("entered")
        card.column.addWidget(entered)
    _say_struck(card, reason, p)
    return card


def _modifier_alone(terms: Sequence[tuple[str, float]]) -> bool:
    """Whether a roll's terms are a Free roll's modifier alone, which its
    working says already, so no terms line is drawn."""
    return len(terms) == 1 and terms[0][0] == "Modifier"


def _mark_visibility(top: QHBoxLayout, entry: chronicle.Entry, p: Palette) -> None:
    """A roll's Blind or Private mark, at the right of its card's top."""
    tag = chronicle.visibility_tag(entry.audience)
    if tag:
        mark = text(tag, p["label"], serif(LABEL, caps=True))
        mark.setObjectName("visibility")
        top.addWidget(mark)


def form_roll_card(
    entry: chronicle.Entry,
    line: str,
    p: Palette,
    who_rolled: str,
    reason: str | None,
    strike: Callable[[], None] | None,
    confirm: Callable[[], None] | None = None,
) -> Card:
    """A Table roll made from a form: who rolled, the form, every face the
    host drew, and the form's own result, word for word (or that it was
    drawn, then cancelled); `reason` when it was struck. A spell's effects
    still waiting may be confirmed (`confirm`, the storyguide's)."""
    body = entry.body
    card = Card(line, p)
    quiet = reason is not None
    top = QHBoxLayout()
    top.setSpacing(S)
    character = str(body.get("character_name") or "") or "The storyguide"
    name = text(
        character,
        p["dim"] if quiet else heading_ink(p),
        heading_font(VALUE, p, caps=True),
    )
    name.setObjectName("who")
    top.addWidget(name)
    if who_rolled:
        player = text(who_rolled, p["dim"], serif(HINT, italic=True))
        player.setObjectName("player")
        top.addWidget(player, 0, Qt.AlignmentFlag.AlignBottom)
    top.addStretch(1)
    _mark_visibility(top, entry, p)
    card.column.addLayout(top)
    ink = p["dim"] if quiet else p["foreground"]
    what = text(str(body.get("form") or ""), ink, serif(VALUE, italic=True), wrap=True)
    what.setObjectName("what")
    card.column.addWidget(what)
    rolls = _draw_dice(card, body, p, quiet, strike)
    if (
        rolls
        and len(rolls) == 1
        and rolls[0].kind == roll_record.CAST
        and rolls[0].what
    ):
        what.setText(roll_record.title(rolls[0]))  # the spell and its level
    lines = [str(said) for said in _list(body, "lines")]
    if rolls:  # the card says each roll's total and verdict itself
        lines = _without_said(lines, rolls)
    if body.get("cancelled"):
        lines = ["Drawn, then cancelled."]
    for said in lines:
        shown = text(said, p["dim"] if quiet else p["label"], serif(HINT), wrap=True)
        shown.setObjectName("result")
        card.column.addWidget(shown)
    if confirm is not None:
        row = QHBoxLayout()
        row.addStretch(1)
        confirms = margin_mark(
            "confirm-effects",
            "Confirm",
            "Say which of the spell's effects land",
            p,
            p["foreground"],
        )
        confirms.clicked.connect(lambda _checked=False: confirm())
        row.addWidget(confirms)
        card.column.addLayout(row)
    _say_struck(card, reason, p)
    return card


def _without_said(lines: list[str], rolls: list[roll_record.Roll]) -> list[str]:
    """The result lines less what the card says itself (each roll's
    Casting Total, the sentence of its level and its verdict's notes,
    roll_record.said_by_card). A form may join its results with "; " into
    one line, or follow a sentence with another, so only that part goes,
    and the rest of the line stays."""
    said_by_card = [s for roll in rolls for s in roll_record.said_by_card(roll)]
    named = [s for roll in rolls if roll.kind != roll_record.CAST for s in roll.said]
    kept: list[str] = []
    for line in lines:
        line = _less_named(line, named)
        if not line:
            continue
        parts = line.split("; ")
        left = [rest for part in parts if (rest := _less_said(part, said_by_card))]
        if not left:
            continue
        said = "; ".join(left)
        kept.append(said[:1].upper() + said[1:] if left[0] != parts[0] else said)
    return kept


def _less_named(line: str, named: list[str]) -> str:
    """`line` less the words a form named for its roll's card, wherever in
    the line they stand ("Sold 8 shortswords." stays of "Sold 8
    shortswords. Simple die 7: 12 against Ease Factor 9."), and the mark of
    who entered the die after them."""
    for said in named:
        if said in line:
            before, _said, after = line.partition(said)
            after = after.strip()
            line = " ".join(
                part
                for part in (
                    before.strip(),
                    "" if _entered_mark_alone(after) else after,
                )
                if part
            )
    return line


def _less_said(part: str, said_by_card: list[str]) -> str:
    """`part` less what it starts with that the card says itself, and
    the mark of who entered its die, which the card says beside the die."""
    for said in said_by_card:
        if part.startswith(said):
            rest = part[len(said) :].strip()
            return "" if _entered_mark_alone(rest) else rest
    return part


def _entered_mark_alone(words: str) -> bool:
    return words.startswith(dice_text.entered_mark("")[:-1]) and words.endswith(")")


def _draw_dice(
    card: Card,
    body: dict[str, object],
    p: Palette,
    struck: bool,
    strike: Callable[[], None] | None,
) -> list[roll_record.Roll] | None:
    """Draw a form roll's dice on `card`: each roll it keeps on the
    standard card, then the dice none of them names; or, with no rolls
    kept, every die. Then the line of the whole dice left, with who
    entered them. Returns the rolls drawn, or None."""
    rolls = None if body.get("cancelled") else roll_record.rolls_of(body)
    kept = [d for d in _list(body, "dice") if isinstance(d, dict)]
    entered_by = str(body.get("entered_by") or "")
    if rolls:
        several = len(rolls) > 1
        for index, roll in enumerate(rolls):
            if several:
                # Whose roll each is, and for what: "Carolus: Initiative",
                # a cast's spell and level, set apart from the roll before.
                if index:
                    card.column.addSpacing(S)
                what = (
                    roll_record.title(roll)
                    if roll.kind == roll_record.CAST
                    else (roll.what)
                )
                heading = text(
                    f"{roll.who}: {what}" if roll.who else what,
                    p["dim"] if struck else p["foreground"],
                    serif(HINT, italic=True),
                    wrap=True,
                )
                heading.setObjectName("roll-heading")
                card.column.addWidget(heading)
            _standard_roll(card, roll, p, struck, None if index else strike)
        kept = roll_record.leftover_dice(kept, rolls)
        if kept:  # dice no roll names keep the entry's mark
            card.column.addWidget(DiceRow({"dice": kept}, p, struck, None, form=True))
        else:
            entered_by = ""  # each roll's own mark says it
    else:
        card.column.addWidget(DiceRow(body, p, struck, strike, form=True))
    wholes = [d for d in kept if "face" not in d]
    if wholes or entered_by:  # faces drawn outside the die helpers are drawn
        said = " ".join(
            part
            for part in (
                dice_text.dice_text(wholes) if wholes else "",
                dice_text.entered_mark(entered_by) if entered_by else "",
            )
            if part
        )
        line_of_dice = text(said, p["dim"] if struck else p["label"], serif(HINT))
        line_of_dice.setObjectName("dice-line")
        line_of_dice.setWordWrap(True)
        card.column.addWidget(line_of_dice)
    return rolls


def _standard_roll(
    card: Card,
    roll: roll_record.Roll,
    p: Palette,
    struck: bool,
    strike: Callable[[], None] | None,
    spend: Callable[[], None] | None = None,
) -> None:
    """One roll on the standard card: its terms (none for a Free roll's
    modifier alone), its die (or that it has none), who entered it, then
    the total, set largest, with the working against the level beside it,
    and the verdict under them. `spend`, Confidence on its dice."""
    quiet_ink = p["dim"] if struck else p["label"]
    if not _modifier_alone(roll.terms):
        made = text(roll_record.terms_line(roll), quiet_ink, serif(HINT), wrap=True)
        made.setObjectName("terms")
        card.column.addWidget(made)
    die = roll.die_body()
    if die is None:
        row = QHBoxLayout()
        row.setSpacing(S)
        none = text("no die", quiet_ink, serif(HINT, italic=True))
        none.setObjectName("no-die")
        row.addWidget(none, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(DiceRow({"dice": []}, p, struck, strike, form=True), 1)
        card.column.addLayout(row)
    else:
        card.column.addWidget(
            DiceRow({"dice": [dict(die)]}, p, struck, strike, spend, form=True)
        )
    if roll.entered_by:
        entered = text(dice_text.entered_mark(roll.entered_by), quiet_ink, serif(HINT))
        entered.setObjectName("entered")
        card.column.addWidget(entered)
    box = QWidget()
    box.setObjectName("outcome")
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(S)
    ink = p["dim"] if struck else (p["text-error"] if roll.botched else p["foreground"])
    row.addWidget(_total(roll.total, ink, struck), 0, Qt.AlignmentFlag.AlignVCenter)
    words = text(roll_record.outcome(roll), quiet_ink, serif(HINT), wrap=True)
    words.setObjectName("verdict")  # as a sheet roll's card names it
    row.addWidget(words, 1, Qt.AlignmentFlag.AlignVCenter)
    card.column.addWidget(box)
    if roll.verdict:
        verdict = text(roll.verdict, quiet_ink, serif(HINT), wrap=True)
        verdict.setObjectName("verdict-line")
        card.column.addWidget(verdict)


def dice_card(
    entry: chronicle.Entry,
    line: str,
    p: Palette,
    who_rolled: str,
    reason: str | None,
    strike: Callable[[], None] | None,
) -> Card:
    """Other tabletops' dice (`/roll 3d6+2`): who rolled, what for, the
    dice and each face as words (not drawn: the app's die is a d10), and
    the total; `reason` when it was struck."""
    body = entry.body
    card = Card(line, p)
    quiet = reason is not None
    top = QHBoxLayout()
    top.setSpacing(S)
    who = str(body.get("character_name") or body.get("author_name") or "")
    name = text(
        who or "The storyguide",
        p["dim"] if quiet else heading_ink(p),
        heading_font(VALUE, p, caps=True),
    )
    name.setObjectName("who")
    top.addWidget(name)
    if who_rolled:
        player = text(who_rolled, p["dim"], serif(HINT, italic=True))
        player.setObjectName("player")
        top.addWidget(player, 0, Qt.AlignmentFlag.AlignBottom)
    top.addStretch(1)
    _mark_visibility(top, entry, p)
    card.column.addLayout(top)
    if body.get("for"):
        ink = p["dim"] if quiet else p["foreground"]
        what = text(str(body["for"]), ink, serif(VALUE, italic=True), wrap=True)
        what.setObjectName("what")
        card.column.addWidget(what)
    row = QHBoxLayout()
    row.setSpacing(S)
    modifier = _whole(body, "modifier")
    terms = chronicle.dice_terms(_wholes(body, "faces"), modifier)
    expression = chronicle.dice_expression(
        _whole(body, "count"), _whole(body, "sides"), modifier
    )
    entered_by = str(body.get("entered_by") or "")
    mark = f" {dice_text.entered_mark(entered_by)}" if entered_by else ""
    dice = text(
        f"{expression}: {', '.join(terms)}{mark}",
        p["dim"] if quiet else p["label"],
        serif(HINT),
        wrap=True,
    )
    dice.setObjectName("dice-line")
    row.addWidget(dice, 1, Qt.AlignmentFlag.AlignVCenter)
    if strike is not None and not quiet:
        mark = margin_mark(
            "strike",
            "Strike",
            "Strike this roll from the count, with a reason",
            p,
            p["text-error"],
        )
        mark.clicked.connect(lambda _checked=False: strike())
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignBottom)
    card.column.addLayout(row)
    ink = p["dim"] if quiet else p["foreground"]
    card.column.addWidget(_total(_whole(body, "total"), ink, quiet))
    _say_struck(card, reason, p)
    return card


def _say_struck(card: Card, reason: str | None, p: Palette) -> None:
    """Why a roll was struck, at the foot of its card (none: not struck)."""
    if reason is not None:
        why = text(f"Struck: {reason}", p["label"], serif(HINT, italic=True), wrap=True)
        why.setObjectName("reason")
        card.column.addWidget(why)


def _list(body: dict[str, object], key: str) -> list[object]:
    found = body.get(key)
    return list(found) if isinstance(found, list) else []


def _total(total: int, ink: str, struck: bool) -> QLabel:
    """A roll's total, set largest; struck through once struck."""
    font = number_font(20)
    font.setStrikeOut(struck)
    shown = text(str(total), ink, font)
    shown.setObjectName("total")
    if struck:
        # Struck through as rich text: the label's style sheet sets its font.
        shown.setTextFormat(Qt.TextFormat.RichText)
        shown.setText(f"<s>{total}</s>")
    return shown


def _outcome(body: dict[str, object], p: Palette, struck: bool) -> QWidget:
    """The total, set largest, and against the Ease Factor what came of it."""
    box = QWidget()
    box.setObjectName("outcome")
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(S)
    botches = _whole(body, "botches")
    ink = p["dim"] if struck else (p["text-error"] if botches else p["foreground"])
    total = _total(_whole(body, "total"), ink, struck)
    row.addWidget(total, 0, Qt.AlignmentFlag.AlignVCenter)
    modifier = _whole(body, "modifier")
    sign = "+" if modifier >= 0 else "−"
    die = dice_rules.DieResult(
        value=_whole(body, "die"),
        faces=tuple(_wholes(body, "faces")),
        stress=body.get("stress") is True,
        botch_faces=tuple(_wholes(body, "botch_faces")),
    )
    said = [f"die {dice_text.doubled(die)} {sign} {abs(modifier)}"]
    if botches:
        said.append(f"botch, {botches} zero{'s' if botches > 1 else ''}")
    if body.get("ease_factor") is not None:
        verdict = "succeeds" if body.get("succeeded") else "fails"
        margin = _whole(body, "margin")
        said.append(f"vs {body['ease_factor']}: {verdict} by {abs(margin)}")
    words = text(" · ".join(said), p["label"], serif(HINT), wrap=True)
    words.setObjectName("verdict")
    row.addWidget(words, 1, Qt.AlignmentFlag.AlignVCenter)
    return box


# -- the pane --


class Leaf(QWidget):
    """The open pane's gilt leaf, framed in the theme's own way."""

    def __init__(self, p: Palette) -> None:
        super().__init__()
        self.p = p

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        gilding.gilt_leaf(painter, QRectF(self.rect()), self.p)
        painter.end()


class ChroniclePane(FoldingPane):
    """The pane; `run` runs a command's steps (the window's run)."""

    def __init__(self, p: Palette, run: Callable[[Command], None]) -> None:
        super().__init__(p, "Chronicle", COLLAPSED)
        self.run = run
        #: Runs a step that changes the saga (End Session, Load another…):
        #: the window's run, which saves it and draws the page again.
        self.run_saga: Callable[[Command], None] = run
        #: Told when a Scene is set or ended, or the Session ends, however it
        #: was done (Observer): the window draws the page on show again, so
        #: a Session's Scenes read as they now stand.
        self.scene_changed: Callable[[], None] = lambda: None
        self.setObjectName("chronicle-pane")
        self.saga: Saga | None = None
        self.session: Session | None = None
        #: What the pane shows: the host's Chronicle, or what a Remote
        #: seat was sent (SeatChronicle).
        self.book: chronicle.Chronicle | chronicle.SeatChronicle | None = None
        #: The table as whoever sits here acts at it: the host's own
        #: Chronicle, or a Remote seat asking its host (at_table.Table).
        self.table: at_table.Table | None = None
        #: Each fight's Act on the turn still to be taken, by the fight's id.
        self._turn_marks: dict[str, QToolButton] = {}
        #: Opens a record a Message links (the window's open_ref).
        self.open_record: Callable[[references.Ref], None] = lambda _ref: None
        #: Reads a picture by folder and name: this computer's, or the
        #: host's for a Joined game (the window's store).
        self.read_picture: PictureSource = picture_files.local_picture
        self.who = ""
        self._stop: Callable[[], None] | None = None
        #: Entries come while collapsed, shown on the strip.
        self.unseen = 0
        #: The number of the last entry the cards were drawn to: several
        #: caught up at once are all in the book when the first is told,
        #: and one that redraws the cards draws the rest already.
        self._drawn_to = 0
        #: Each Show's open window (its picture, its record's sheet, or a
        #: written Handout on its Stationery), by its entry's number: closed
        #: if that Show is withdrawn, dropped once closed.
        self.open_shows: dict[int, QDialog] = {}
        #: The open Shows whose pictures are still on their way from a
        #: seat's host, by number: opened again once they come.
        self._coming: dict[int, chronicle.Entry] = {}
        self.outer.setContentsMargins(0, XS, XS, XS)
        self.leaf = self._leaf()
        self.set_body(self.leaf)
        self.hide()

    def _leaf(self) -> Leaf:
        """The open pane: its title, the feed and the foot (ChronicleFoot)
        on a gilt leaf."""
        p = self.p
        leaf = Leaf(p)
        leaf.setFixedWidth(WIDTH)
        column = QVBoxLayout(leaf)
        column.setContentsMargins(XL, XL, XL, XL)
        column.setSpacing(XS)
        head = QHBoxLayout()
        self.title = text(
            "Chronicle", heading_ink(p), heading_font(HEADING, p, caps=True)
        )
        head.addWidget(self.title, 1)
        head.addWidget(self.fold_button)
        column.addLayout(head)
        self.rule = ShortRule(p)
        column.addWidget(self.rule)
        #: The Scene playing, above the feed: hidden while none plays.
        self.now_strip = QWidget()
        self.now_strip.setObjectName("now-playing")
        self.now_strip.setStyleSheet(own_sheet("background:transparent"))
        self.now_column = QVBoxLayout(self.now_strip)
        self.now_column.setContentsMargins(0, XS, 0, S)
        self.now_column.setSpacing(XS)
        self.now_strip.setVisible(False)
        column.addWidget(self.now_strip)
        self.feed = QWidget()
        self.feed.setStyleSheet(own_sheet("background:transparent"))
        self.cards = QVBoxLayout(self.feed)
        self.cards.setContentsMargins(0, 0, XS, 0)
        self.cards.setSpacing(0)
        self.cards.addStretch(1)
        self.scroller = QScrollArea()
        self.scroller.setWidgetResizable(True)
        self.scroller.setFrameShape(QFrame.Shape.NoFrame)
        self.scroller.setStyleSheet("QScrollArea { background:transparent; }")
        self.scroller.viewport().setAutoFillBackground(False)
        self.scroller.setWidget(self.feed)
        #: Whether the feed keeps to its newest card as it grows.
        self.follow = True
        bar = self.scroller.verticalScrollBar()
        bar.rangeChanged.connect(self._grown)
        bar.valueChanged.connect(self._scrolled)
        column.addWidget(self.scroller, 1)
        self._foot(column)
        return leaf

    def _foot(self, column: QVBoxLayout) -> None:
        """The pane's foot (ChronicleFoot), wired to the Chronicle; its
        parts keep their names on the pane."""
        foot = self.foot = ChronicleFoot(self.p, self._completed)
        column.addWidget(foot)
        self.speaking_as = foot.speaking_as
        self.speaking_as.activated.connect(self._spoken_as)
        self.line = foot.line
        self.line.sent.connect(self.send_line)
        self.line.textChanged.connect(self._line_changed)
        self.roll_button = foot.die
        self.roll_button.clicked.connect(lambda _checked=False: self._die_clicked())
        self.more_menu = foot.menu
        for key, does in (
            (LINK_RECORD, self.link_record),
            (ROLL_REQUEST, self.request_rolls),
        ):
            self.more_action(key).triggered.connect(
                lambda _checked=False, does=does: does()
            )
        self.to_label = foot.to_label
        self.line_error = foot.line_error
        self.command_list = foot.command_list
        #: The character on the sheet open beside the pane ("": none).
        self.sheet = ""
        #: The saga, Session and person Speaking as was last filled for.
        self._speakers_for: tuple[str, str, str] | None = None
        #: The records linked into the line as it stands (Link a record).
        self.links: list[references.Ref] = []

    def icon_ink(self) -> str:
        """The colour the die is drawn in."""
        return self.foot.icon_ink()

    def more_action(self, key: str) -> QAction:
        """The die's menu item that does `key` (LINK_RECORD...)."""
        return self.foot.actions_by_key[key]

    def _die_clicked(self) -> None:
        """The die's face: a Free roll, or why whoever sits here may not."""
        if self.foot.may_roll:
            self.free_roll()
        else:
            self._refused(free_roll.NO_ROLL)

    def set_palette(self, p: Palette) -> None:
        """Draw the pane in a new theme (its House's frame and colours)."""
        self.p = p
        self.strip.p = p
        self.leaf.p = p
        self.title.setStyleSheet(
            own_sheet(f"color:{heading_ink(p)}; background:transparent")
        )
        self.title.setFont(heading_font(HEADING, p, caps=True))
        self.rule.p = p
        self.foot.set_palette(p)
        self._redraw_cards()
        self.update()

    # -- what it shows --

    def attach(
        self,
        saga: Saga,
        session: Session,
        book: chronicle.Chronicle | chronicle.SeatChronicle,
        who: str,
        table: at_table.Table | None = None,
    ) -> None:
        """Show `book`, as `who` may see it, and listen for what comes. A
        Remote seat's book holds only what its host sent it, and its
        `table` asks the host for each roll, spend, answer and Message; on
        the host's own computer the table is its Chronicle."""
        if table is None and isinstance(book, chronicle.Chronicle):
            table = host_table.HostTable(saga, session, who)
        self.table = table
        # The storyguide's Roll Request, on the host's computer.
        runs = isinstance(book, chronicle.Chronicle) and who == chronicle.storyguide_of(
            session, saga
        )
        self.more_action(ROLL_REQUEST).setVisible(runs)
        same = self.book is book and self.who == who
        saga_read_again = self.saga is not saga
        self.saga, self.session = saga, session
        self._may_roll(free_roll.may_roll(saga, session, who))
        here = who in chronicle.at_session(saga, session)
        for each in (self.line, self.speaking_as):
            each.setEnabled(here)
        self.more_action(LINK_RECORD).setEnabled(here)
        self._fill_speakers(who)
        if same:
            # The saga may be read again since, or the Scene playing edited.
            if saga_read_again:
                # A Show's card opens only once the saga holding its
                # Handout's Reads is here: a seat's Show entry can come
                # before the saga it changed.
                self._redraw_cards()
            self._draw_now()
            self._line_changed()
            return
        self.detach()
        self.links = []
        self.table = table
        self.book, self.who = book, who
        self.follow = True
        self._redraw_cards()
        stops = [book.subscribe(self._told)]
        if isinstance(book, chronicle.SeatChronicle):
            stops.append(book.when_cleared(self._redraw_cards))

        def stop() -> None:
            for each in stops:
                each()

        self._stop = stop
        self._may_roll(free_roll.may_roll(saga, session, who))
        self._line_changed()
        appearing = not self.isVisible()
        self.show()
        # Appearing open (Begin Session, joining), it puts you in the line.
        if appearing and not self.collapsed and self.line.isEnabled():
            self.line.setFocus()

    def _may_roll(self, may: bool) -> None:
        self.foot.set_may_roll(may)

    def _fill_speakers(self, who: str) -> None:
        """Offer whom `who` may speak as. Filled again for the same person
        in the same Session, it keeps the choice while it is still offered,
        and is out of character once it isn't (never another character
        unasked); filled first, it starts at the open sheet's character,
        else the last choice kept here, else the first."""
        saga, session, box = self.saga, self.session, self.speaking_as
        if saga is None or session is None:
            return
        offered = table_rules.speaking_as(saga, session, who)
        filled_for = (saga.id, session.id, who)
        current = box.currentData()
        if filled_for == self._speakers_for:
            still = current in [s.id for s in offered]
            chosen = str(current) if still else table_rules.OUT_OF_CHARACTER
        else:
            chosen = table_rules.first_speaker(
                offered, self.sheet, kept_speaker(saga.id)
            )
        self._speakers_for = filled_for
        box.blockSignals(True)
        box.clear()
        for each in offered:
            box.addItem(each.name, each.id)
        box.setCurrentIndex(box.findData(chosen))
        box.blockSignals(False)

    def _spoken_as(self, index: int) -> None:
        """Keep the choice made, for the next time this saga's pane opens."""
        if self.saga is not None and index >= 0:
            keep_speaker(self.saga.id, str(self.speaking_as.itemData(index)))

    def open_sheet(self, character_id: str) -> None:
        """A sheet opened beside the pane (""; none): Speaking as follows
        it to its character when it is one this person may speak as."""
        self.sheet = character_id
        found = self.speaking_as.findData(character_id) if character_id else -1
        if found >= 0:
            self.speaking_as.setCurrentIndex(found)

    def speaker(self) -> str:
        """Who a Message is spoken as now ("": out of character)."""
        return str(self.speaking_as.currentData() or table_rules.OUT_OF_CHARACTER)

    def detach(self) -> None:
        """Stop listening, and empty the feed. Its Shows' windows close: no
        withdrawal reaches them now, and another book's Show of the same
        number is another Show."""
        if self._stop is not None:
            self._stop()
        self._stop = None
        for window in list(self.open_shows.values()):
            window.close()
        self.open_shows.clear()
        self.book = None
        self.table = None
        self._clear_cards()
        self._drawn_to = 0
        self.unseen = 0
        self._draw_strip()
        self.hide()

    def card_list(self) -> list[Card]:
        found: list[Card] = []
        for index in range(self.cards.count() - 1):
            item = self.cards.itemAt(index)
            card = item.widget() if item is not None else None
            if isinstance(card, Card):
                found.append(card)
        return found

    def lines(self) -> list[str]:
        """Each card's line, top to bottom (the Chronicle's own lines)."""
        return [card.line for card in self.card_list()]

    def _told(self, entry: chronicle.Entry) -> None:
        """A new entry (Observer): shown if `who` reads it."""
        book, session = self.book, self.session
        if book is None or session is None:
            return
        spec = chronicle.kind_of(entry)
        if entry.kind == chronicle.WITHDRAWN:
            self._close_withdrawn(int(entry.body.get("withdraws", 0)))
        if spec is not None and spec.amends(entry):
            # It changes cards already drawn (a Strike, a Roll request's
            # answer or outcome, Confidence spent, a Show withdrawn): all
            # drawn again.
            self._redraw_cards()
            if self._reads(entry):
                if spec.sounds:
                    sounds.play("tock")
                if spec.card != chronicle.NO_CARD:
                    self._came_while_collapsed(entry)
            return
        if entry.kind in fight_turns.FOLLOWS:
            # The fight's turn on show is taken, or passed.
            mark = self._turn_marks.pop(entry.body["fight_id"], None)
            if mark is not None:
                mark.setVisible(False)
        if not self._reads(entry):
            return
        if entry.number > self._drawn_to:
            # A Show just made is out; the cards it could amend aren't redrawn.
            # A turn just told is its fight's live one.
            spells = (chronicle.BLOW, chronicle.FORM_ROLL)
            waiting = self._waiting() if entry.kind in spells else set()
            self._card(entry, chronicle.voided(book), set(), {entry.number}, waiting)
            self._drawn_to = entry.number
        if entry.kind in (chronicle.SCENE_SET, chronicle.SCENE_ENDED, chronicle.END):
            self._draw_now()
            self.scene_changed()
        if spec is not None and spec.sounds:
            sounds.play("tock")
        self._came_while_collapsed(entry)

    def _came_while_collapsed(self, entry: chronicle.Entry) -> None:
        """Count `entry` on a collapsed strip, and pulse it if the entry is
        for whoever reads (its kind's rule, or the host's word at a seat)."""
        if not self.collapsed:
            return
        self.unseen += 1
        self._draw_strip()
        reader = self._reader()
        if reader is not None and reader.calls_attention(entry):
            self.pulse()

    def _grown(self, _low: int, high: int) -> None:
        """The feed grew: keep to the newest card, once laid out."""
        if self.follow:
            self.scroller.verticalScrollBar().setValue(high)

    def _scrolled(self, value: int) -> None:
        bar = self.scroller.verticalScrollBar()
        self.follow = value >= bar.maximum() - 4

    def _clear_cards(self) -> None:
        self._turn_marks = {}
        while self.cards.count() > 1:
            item = self.cards.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _redraw_cards(self) -> None:
        book, session = self.book, self.session
        if book is None or session is None:
            return
        self._clear_cards()
        struck, gone = chronicle.voided(book), shows.withdrawn(book)
        turns = {e.number for e in fight_turns.live_turns(book.entries).values()}
        waiting = self._waiting()
        for entry in book.entries:
            if self._reads(entry):
                self._card(entry, struck, gone, turns, waiting)
        self._drawn_to = book.entries[-1].number if book.entries else 0
        self._draw_now()

    def now_playing(self) -> scene_verbs.NowPlaying | None:
        """The Scene playing, as whoever sits here reads it."""
        saga, session = self.saga, self.session
        if saga is None or session is None or self.book is None:
            return None
        return scene_verbs.now_playing(saga, session, self.who, self.book)

    def _draw_now(self) -> None:
        """The "Now playing" strip: the Scene's title and its place (a link
        when the reader may open it); for the Session's storyguide, while
        it is Under way, the verbs that run the evening (Set Scene, Load
        another…, Show, a Show for each thing the Scene has to show, End
        Scene, End Session), with or without a Scene playing."""
        column, p = self.now_column, self.p
        while column.count():
            item = column.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        # Hidden while it is filled, then shown: a widget added to a parent
        # already on show would stay hidden.
        self.now_strip.setVisible(False)
        found = self.now_playing()
        verbs = self._now_verbs()
        if found is None and not verbs:
            return
        column.addWidget(text("Now playing", p["label"], serif(HINT, italic=True)))
        if found is not None:
            self._draw_scene_playing(found)
        else:
            none = text("No Scene playing", p["dim"], serif(HINT, italic=True))
            none.setObjectName("now-none")
            column.addWidget(none)
        if verbs:
            self._draw_now_verbs(verbs, found.to_show if found is not None else ())
        self.now_strip.setVisible(True)

    def _draw_scene_playing(self, found: scene_verbs.NowPlaying) -> None:
        column, p = self.now_column, self.p
        title = text(
            escape(found.title),
            heading_ink(p),
            heading_font(VALUE, p, caps=True),
            wrap=True,
        )
        title.setObjectName("now-title")
        column.addWidget(title)
        link = found.place_link
        if link is not None:
            opens = margin_mark(
                "now-place", f"At {found.place}", "Open the place", p, p["foreground"]
            )
            opens.clicked.connect(lambda _checked=False: self.open_record(link))
            column.addWidget(opens)
        else:
            place = text(
                escape(f"At {found.place}"), p["foreground"], serif(HINT), wrap=True
            )
            place.setObjectName("now-place")
            column.addWidget(place)

    def _now_verbs(self) -> list[now_verbs.NowVerb]:
        """The verbs for whoever sits here, while they lead the Session."""
        saga, session = self.saga, self.session
        if saga is None or session is None or self.book is None:
            return []
        if table_rules.why_not_lead(saga, session, self.who, "runs it") is not None:
            return []
        return now_verbs.verbs(saga, session)

    def _draw_now_verbs(
        self,
        verbs: list[now_verbs.NowVerb],
        to_show: tuple[tuple[str, show_forms.Showable], ...],
    ) -> None:
        """The verbs, wrapping in the pane's width; a Show for each thing
        the Scene has to show follows Show."""
        saga, session, p = self.saga, self.session, self.p
        if saga is None or session is None:
            return
        holder = QWidget()
        row = FlowLayout(holder, spacing=S)
        for verb in verbs:
            name = "load" if verb.action == now_verbs.LOAD_ANOTHER else verb.action
            mark = margin_mark(
                f"now-{name}", verb.label, verb.label, p, p["foreground"]
            )
            runs = self.run_saga if verb.writes_saga else self.run
            mark.clicked.connect(
                lambda _checked=False, step=verb.step, runs=runs: runs(step())
            )
            row.addWidget(mark)
            if verb.action != "show_at_session":
                continue
            for shown, preset in to_show:
                shows_it = margin_mark(
                    "now-show",
                    f"Show {shown}",
                    f"Show {shown} to the table",
                    p,
                    p["foreground"],
                )
                shows_it.clicked.connect(
                    lambda _checked=False, preset=preset: self.run_saga(
                        show_forms.show_here(saga, session, preset)
                    )
                )
                row.addWidget(shows_it)
        self.now_column.addWidget(holder)

    def _reader(self) -> chronicle.Reader | None:
        """The Chronicle as whoever sits here reads it (host or seat)."""
        book, session = self.book, self.session
        if book is None or session is None:
            return None
        return chronicle.Reader(book, self.who, session, self.saga)

    def _reads(self, entry: chronicle.Entry) -> bool:
        reader = self._reader()
        return reader is not None and reader.reads(entry)

    def _player_name(self, character_id: str) -> str:
        """Who plays `character_id` tonight, by name ("" for no one)."""
        saga, session = self.saga, self.session
        if saga is None or session is None or not character_id:
            return ""
        player = table_rules.player_of(session, character_id)
        return next((p.name for p in saga.players if p.id == player), "")

    def _insert(self, card: QWidget) -> None:
        self.cards.insertWidget(self.cards.count() - 1, card)

    def _show_card(self, entry: chronicle.Entry, line: str, gone: set[int]) -> Card:
        out = entry.number not in gone
        # The Session's storyguide may still open a Show withdrawn.
        leads = self._leads()
        live = (
            show_forms.live_record(self.saga, entry, self.who)
            if self.saga is not None and out
            else None
        )
        return show_card(
            entry,
            line,
            self.p,
            (
                (lambda: self.open_show(entry))
                if (out or leads)
                and self.saga is not None
                and show_forms.may_open(self.saga, entry, self.who)
                else None
            ),
            (lambda: self.open_record(live)) if live is not None else None,
            (lambda: self.withdraw_show(entry)) if out and leads else None,
            withdrawn=not out,
        )

    def _card(
        self,
        entry: chronicle.Entry,
        struck: dict[int, str],
        gone: set[int],
        turns: set[int],
        waiting: set[int],
    ) -> None:
        """Draw `entry`'s card; `struck` (the rolls struck), `gone` (the
        Shows withdrawn), `turns` (the turns still to take) and `waiting`
        (the blows whose spell effects wait to be confirmed) are worked out
        once for all the cards drawn."""
        spec = chronicle.kind_of(entry)
        shown = spec.card if spec is not None else chronicle.NOTE
        if shown == chronicle.NO_CARD:
            return
        if shown == chronicle.REQUEST_CARD:
            self.cards.insertWidget(self.cards.count() - 1, self._request_card(entry))
            return
        line = chronicle.line(entry, struck)
        number = entry.number
        strike = (lambda: self.strike_roll(number)) if self._strikes() else None
        if shown == chronicle.FORM_ROLL_CARD:
            card = form_roll_card(
                entry,
                line,
                self.p,
                self._player_name(str(entry.body.get("character_id") or "")),
                struck.get(number),
                strike,
                (lambda: self.confirm_effects(number)) if number in waiting else None,
            )
            self.cards.insertWidget(self.cards.count() - 1, card)
            return
        if shown == chronicle.DICE_CARD:
            card = dice_card(
                entry,
                line,
                self.p,
                self._player_name(str(entry.body.get("character_id") or "")),
                struck.get(number),
                strike,
            )
            self.cards.insertWidget(self.cards.count() - 1, card)
            return
        if shown == chronicle.SHOW_CARD:
            self._insert(self._show_card(entry, line, gone))
            return
        if shown == chronicle.SCENE_CARD:
            picture = str(entry.body.get("picture") or "")
            self._insert(
                scene_card(
                    entry,
                    line,
                    self.p,
                    (lambda: self.open_scene_picture(entry)) if picture else None,
                )
            )
            return
        if shown == chronicle.TURN_CARD:
            acts = entry.number in turns and self._acts(entry)
            act = (lambda: self.take_turn(entry)) if acts else None
            card, mark = turn_card(line, self.p, act)
            if mark is not None:
                self._turn_marks[entry.body["fight_id"]] = mark
            self._insert(card)
            return
        if shown == chronicle.MYTHIC_FEAT_CARD:
            self._insert(mythic_feat_card(entry, line, self.p))
            return
        if shown == chronicle.MESSAGE_CARD and self.saga is not None:
            viewer = chronicle.viewer_of(self.saga, self.who)
            fact = chronicle.message_fact(entry, self.saga, viewer)
            card = message_card(
                line,
                self.p,
                fact,
                lambda ref: self.open_record(ref),
                chronicle.speaker_of(entry.body),
            )
            self.cards.insertWidget(self.cards.count() - 1, card)
            return
        if shown != chronicle.ROLL_CARD:
            card = self._note_card(entry, line, strike, number not in struck, waiting)
            self.cards.insertWidget(self.cards.count() - 1, card)
            return
        spend = (
            (lambda: self.spend_confidence(number)) if self._spends(number) else None
        )
        card = roll_card(
            entry,
            line,
            self.p,
            self._player_name(str(entry.body.get("character_id") or "")),
            struck.get(number),
            strike,
            spend,
        )
        self.cards.insertWidget(self.cards.count() - 1, card)

    def _note_card(
        self,
        entry: chronicle.Entry,
        line: str,
        strike: Callable[[], None] | None,
        not_struck: bool,
        waiting: set[int],
    ) -> Card:
        """A note's card: Strike on a spell's blow `not_struck`, and Confirm
        while its effects are `waiting`, both the host storyguide's."""
        number = entry.number
        strikable = chronicle.may_strike(entry) and not_struck
        confirm = (lambda: self.confirm_effects(number)) if number in waiting else None
        return note_card(
            line,
            self.p,
            strike if strikable else None,
            confirm,
            undefended=bool(entry.body.get("undefended")),
        )

    # -- collapsing --

    def set_collapsed(self, collapsed: bool) -> None:
        """Collapse to the strip, or open again (into the line, the count
        cleared); remembered."""
        opened = self.collapsed and not collapsed
        if not collapsed:
            self.unseen = 0
            self.follow = True
        super().set_collapsed(collapsed)
        if opened and self.line.isEnabled():
            self.line.setFocus()

    def _draw_strip(self) -> None:
        super()._draw_strip()
        self.strip.set_count(self.unseen)

    # -- rolling --

    def _runs_the_session(self) -> bool:
        reader = self._reader()
        return reader is not None and reader.runs_the_session

    def _leads(self) -> bool:
        """Whether whoever sits here is the Session's storyguide, while it
        is Under way: Withdraw is theirs, from the host or a Remote seat."""
        saga, session = self.saga, self.session
        if saga is None or session is None:
            return False
        return table_rules.why_not_lead(saga, session, self.who, "withdraws") is None

    def _acts(self, entry: chronicle.Entry) -> bool:
        """Whether whoever sits here may take turn `entry`, its fight's
        live one: they act for the unit or run the Session."""
        if self.table is None:
            return False
        return entry.body["controller"] == self.who or self._runs_the_session()

    def take_turn(self, entry: chronicle.Entry) -> None:
        """Open turn `entry`'s action card; the turn is played at the host
        (sent there from a Remote seat), and the host's saga saved."""
        table = self.table
        if table is None:
            return
        runs = self.run_saga if isinstance(self.book, chronicle.Chronicle) else self.run
        runs(action_card.action_form(entry, table.act))

    def _strikes(self) -> bool:
        """Strike is the host's: its computer keeps the Chronicle."""
        return self._runs_the_session() and isinstance(self.book, chronicle.Chronicle)

    def _waiting(self) -> set[int]:
        """The blows, and the spells cast at the table, whose effects the
        host storyguide may confirm."""
        saga, book = self.saga, self.book
        if saga is None or not isinstance(book, chronicle.Chronicle):
            return set()
        if not self._strikes():
            return set()
        return fights.waiting(saga, book) | cast_posts.waiting(saga, book)

    def _request_card(self, entry: chronicle.Entry) -> Card:
        """Roll request `entry`'s card, its answers as this reader sees them."""
        book = self.book
        reader = self._reader()
        line = chronicle.line(entry, {})
        assert book is not None and reader is not None
        runs = reader.runs_the_session
        hidden = reader.kept_ease(entry)
        struck = chronicle.voided(book)
        rows: list[RequestRow] = []
        for asked in entry.body.get("characters", []):
            cid = str(asked.get("id"))
            result = reader.answer_result(entry, cid)
            rolls: list[tuple[str, Callable[[], None]]] = []
            if reader.may_answer(entry, cid):
                rolls.append(("Roll", self._answers(entry.number, cid, False)))
                specialty = self._specialty(cid, str(entry.body.get("ability") or ""))
                if specialty:
                    rolls.append(
                        (f"Roll ({specialty})", self._answers(entry.number, cid, True))
                    )
            seen = reader.answer_seen(entry, cid)
            rows.append(
                RequestRow(
                    str(asked.get("name") or ""),
                    result,
                    rolls,
                    reader.answer_roll(entry, cid),
                    struck.get(seen.number) if seen is not None else None,
                )
            )
        kept = (
            f"Ease Factor {hidden}, kept from the players."
            if hidden is not None
            else ""
        )
        outcome = (
            (lambda: self.note_outcome(entry.number))
            if runs and isinstance(book, chronicle.Chronicle)
            else None
        )
        return request_card(line, self.p, rows, kept, outcome)

    def _specialty(self, character_id: str, ability: str) -> str:
        saga = self.saga
        if saga is None or not ability:
            return ""
        character = next((c for c in saga.characters if c.id == character_id), None)
        held = (
            next((a for a in character.abilities if a.name == ability), None)
            if character is not None
            else None
        )
        return held.specialty or "" if held is not None else ""

    def _answers(
        self, number: int, character_id: str, specialty: bool
    ) -> Callable[[], None]:
        def act() -> None:
            self.answer(number, character_id, specialty=specialty)

        return act

    def answer(
        self, number: int, character_id: str, *, specialty: bool = False
    ) -> None:
        """Answer Roll request `number` for `character_id`: rolled at the
        host (sent there from a Remote seat), or with the faces the person
        here enters where the saga lets them (roll_request.answer_roll)."""
        table, saga, session, book = self.table, self.saga, self.session, self.book
        if table is None:
            return

        def submit(faces: tuple[int, ...]) -> str | None:
            return table.answer(number, character_id, specialty, faces)

        if saga is None or session is None or book is None:
            # Nothing here to ask what to enter by: the host rolls it.
            refused = submit(())
            if refused:
                self.run(Refuse("Roll", escape(refused)))
            return
        self.run(
            roll_request.answer_roll(
                book,
                saga,
                session,
                number,
                character_id,
                self.who,
                specialty=specialty,
                submit=submit,
            )
        )

    def request_rolls(self) -> None:
        saga, session, book = self.saga, self.session, self.book
        if saga is None or session is None or not isinstance(book, chronicle.Chronicle):
            return
        self.run(roll_request.request_form(saga, session, self.who, book))

    def note_outcome(self, number: int) -> None:
        saga, session, book = self.saga, self.session, self.book
        if saga is None or session is None or not isinstance(book, chronicle.Chronicle):
            return
        self.run(roll_request.outcome_form(book, saga, session, number, self.who))

    def _spends(self, number: int) -> bool:
        """Whether whoever sits here may spend Confidence on roll `number`
        now (a point at least)."""
        saga, session, book = self.saga, self.session, self.book
        if saga is None or session is None or book is None:
            return False
        return chronicle.why_not_spend(book, saga, session, number, 1, self.who) is None

    def spend_confidence(self, number: int) -> None:
        """Spend Confidence on roll `number`, asking how much."""
        saga, session, book, table = self.saga, self.session, self.book, self.table
        if saga is None or session is None or book is None or table is None:
            return

        def spend(points: int) -> str | None:
            return table.spend(number, points)

        self.run(
            free_roll.confidence_form(book, saga, session, number, self.who, spend)
        )

    def strike_roll(self, number: int) -> None:
        """Strike roll `number` from the count, asking why."""
        saga, session, book = self.saga, self.session, self.book
        if saga is None or session is None or not isinstance(book, chronicle.Chronicle):
            return
        target = chronicle.entry_at(book, number)
        # A spell's blow, or a spell cast at the table, takes back what its
        # effects did: the saga is saved and redrawn.
        changes_saga = target is not None and target.kind in (
            chronicle.BLOW,
            chronicle.FORM_ROLL,
        )
        runs = self.run_saga if changes_saga else self.run
        runs(free_roll.strike_form(book, session, number, self.who, saga))

    def confirm_effects(self, number: int) -> None:
        """The storyguide's say on roll `number`'s spell effects: a blow's,
        waiting since it was struck (from an action card, or with Spell
        Effects closed unanswered), or a spell's cast at the table. Wounds
        change, so the saga is saved."""
        saga, book = self.saga, self.book
        if saga is None or not isinstance(book, chronicle.Chronicle):
            return
        entry = chronicle.entry_at(book, number)
        if entry is not None and entry.kind == chronicle.FORM_ROLL:
            self.run_saga(cast_posts.confirm_effects(saga, book, number))
            return
        self.run_saga(fights.confirm_effects(saga, book, number))

    def free_roll(self) -> None:
        saga, session, table = self.saga, self.session, self.table
        if saga is None or session is None or table is None:
            return
        self.run(free_roll.free_roll_form(saga, session, self.who, table.roll))

    def open_show(self, entry: chronicle.Entry, again: bool = False) -> None:
        """Open Show `entry`'s Handout as this copy reads it now: at a
        Remote seat, its pictures fetched from the host. Opened `again`
        once its pictures come (pictures_arrived), one that no longer opens
        closes quietly: nothing the player asked for pops up."""
        table, saga = self.table, self.saga
        if table is None or saga is None:
            return
        found = show_forms.opened(
            saga, entry, self.who, table.picture, table.picture_coming
        )
        number = entry.number
        if isinstance(found, str):
            if again:
                self._coming.pop(number, None)
                waiting = self.open_shows.pop(number, None)
                if waiting is not None:
                    waiting.close()
            else:
                self.run(Refuse(show_forms.TITLE, escape(found)))
            return
        read = show_forms.copy_form(found)
        if found.picture_name:
            window: ShownPicture | ShownCopy | HandoutWindow = ShownPicture(
                found, self.p, self
            )
        elif isinstance(read.page, Reading):
            # A written Handout: on its Stationery, as its Preview draws it.
            window = handout_copy.copy_window(read.page, self.p, self)
        else:
            window = ShownCopy(found, self.p, self)
        if read.printed is not None:
            offer_pdf(
                window,
                window.buttons_row,
                read.printed,
                self.p,
                # Withdrawn meanwhile (_close_withdrawn): nothing is saved.
                still=lambda: self.open_shows.get(number) is window,
            )
        # Opened again: the copy as it reads now takes the old one's place.
        earlier = self.open_shows.get(number)
        if earlier is not None:
            window.move(earlier.pos())
            earlier.close()
        self.open_shows[number] = window
        # Opened again, in its place, once its pictures come
        # (pictures_arrived); kept after the earlier one's close, which
        # forgets it.
        if found.coming:
            self._coming[number] = entry
        else:
            self._coming.pop(number, None)
        window.finished.connect(lambda _r: self._closed_show(number, window))
        delete_once_closed(window)
        window.open()

    def _closed_show(self, number: int, window: QDialog) -> None:
        """Show `number`'s `window` has closed: kept no longer."""
        if self.open_shows.get(number) is window:
            del self.open_shows[number]
            self._coming.pop(number, None)

    def pictures_arrived(self) -> None:
        """Pictures have come from the host: each Show still open that was
        opened while one of its pictures was on its way opens again in its
        place, drawn with what has come."""
        for number, entry in list(self._coming.items()):
            if number in self.open_shows:
                self.open_show(entry, again=True)
            else:
                del self._coming[number]

    def withdraw_show(self, entry: chronicle.Entry) -> None:
        """Withdraw Show `entry`, after asking: at the host's Chronicle, or
        asked of the host from a Remote seat."""
        table = self.table
        if table is not None:
            # The Reads it gave are taken back: the saga is saved.
            self.run_saga(show_forms.withdraw_one(table, entry))

    def _close_withdrawn(self, number: int) -> None:
        """Close the Handout or picture of Show `number`, just withdrawn."""
        window = self.open_shows.pop(number, None)
        if window is not None:
            window.close()

    def open_scene_picture(self, entry: chronicle.Entry) -> None:
        """Open a Scene banner's map: from this computer's maps, or fetched
        from the host at a Remote seat (the picture request)."""
        name = str(entry.body.get("picture") or "")
        found = self.read_picture(paths.MAPS, name) if name else None
        if found is None:
            self.run(Refuse("Scene", "The Scene's map can't be read just now."))
            return
        title = str(entry.body.get("title") or "")
        shown = shows.Shown(title, picture=found, picture_name=name)
        window = ShownPicture(shown, self.p, self)
        delete_once_closed(window)
        window.open()

    # -- the Chronicle line --

    def _at(self) -> chronicle_commands.At | None:
        """Who types at the line, where, through which Table, as whom."""
        saga, session, table = self.saga, self.session, self.table
        if saga is None or session is None or table is None:
            return None
        return chronicle_commands.At(
            saga,
            session,
            self.who,
            table,
            self.speaker(),
            at_host=isinstance(self.book, chronicle.Chronicle),
        )

    def send_line(self) -> None:
        """Send the line: a Message, or a Chronicle command carried out. A
        refused line stays, its reason under it, and nothing is sent."""
        # The casting may have changed since: one no longer offered falls
        # back to where Speaking as starts.
        self._fill_speakers(self.who)
        at = self._at()
        if at is None or not self.line.isEnabled():
            return
        words = self.line.toPlainText()
        done = chronicle_commands.run_line(at, words, tuple(self.links))
        refused = done.refused or (self._open(done.opens) if done.opens else None)
        if refused:
            self._refused(refused)
            return
        if done.speaker is not None:
            self._speak_as(done.speaker)
        if done.then is not None:
            self.run(done.then)
        if words.strip():
            self.line.history.append(words)
        self.line.clear()

    def _open(self, form: str) -> str | None:
        """Open the storyguide's `form` a command asked for (REQUEST, SHOW
        or SCENE), or say why it can't open here."""
        saga, session = self.saga, self.session
        if saga is None or session is None:
            return None
        if form == chronicle_commands.REQUEST:
            self.request_rolls()
            return None
        found = now_verbs.verb(saga, session, chronicle_commands.NOW_PLAYING[form])
        if isinstance(found, str):
            return found
        (self.run_saga if found.writes_saga else self.run)(found.step())
        return None

    def _speak_as(self, speaker: str) -> None:
        found = self.speaking_as.findData(speaker)
        if found >= 0:
            self.speaking_as.setCurrentIndex(found)
            self._spoken_as(found)

    def _refused(self, why: str) -> None:
        """Say under the line why it, or the die, did nothing."""
        self.line_error.setText(why)
        self.line_error.setVisible(True)

    def _line_changed(self) -> None:
        """What is typed changed: say who it will reach and which commands
        fit it; a reason it was refused is mended away, and an emptied line
        keeps no links."""
        self.line_error.setVisible(False)
        at = self._at()
        words = self.line.toPlainText()
        if not words:
            self.links = []
        if at is None:
            self.to_label.setText("")
            self.command_list.setVisible(False)
            return
        self.to_label.setText(chronicle_commands.audience(at, words))
        fits = chronicle_commands.listing(at, words)
        self.command_list.setText(
            "<br>".join(
                f"<b>{html.escape(c.usage)}</b>: {html.escape(c.description)}"
                for c in fits
            )
        )
        self.command_list.setVisible(bool(fits))

    def link_record(self) -> None:
        """Choose a record to link: its name goes into the line, and a
        reader who may open it gets a link once the line is sent."""
        if self.saga is not None:
            self.run(message_forms.link_a_record(self.saga, self.who, self._link))

    def _completed(self, typed: str) -> str | None:
        at = self._at()
        return chronicle_commands.completed(at, typed) if at is not None else None

    def _link(self, ref: references.Ref) -> None:
        """Write `ref`'s name in at the cursor, set apart from the words
        either side, and link it."""
        cursor = self.line.textCursor()
        document = self.line.document()
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        before = document.characterAt(start - 1) if start > 0 else " "
        after = document.characterAt(end)
        cursor.insertText(
            f"{'' if before.isspace() else ' '}{ref.name}"
            f"{' ' if after and not after.isspace() else ''}"
        )
        self.line.setTextCursor(cursor)
        self.links.append(ref)
        self.line.setFocus()


def dice_of(card: QWidget) -> DiceRow | None:
    """A roll card's dice (for tests and the window's own use)."""
    return card.findChild(DiceRow, "dice")
