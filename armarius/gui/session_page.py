"""A Session's own page on the desktop: its title and state, its facts
(sheets/session.py), and its buttons: Edit, Cast at a Glance, Print the
Cast and, with the Virtual Tabletop (Preview) on, Begin Session, End
Session, Set Scene, End Scene and its Chronicle, each offered as More
offers it; then, once played, the evening's account (evening.py), and the
Scenes loaded into it (scenes_section.py)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import chronicle, section_verbs, viewing, virtual_tabletop
from ..commands import Command
from ..forms import scene_verbs
from ..forms import sessions as session_forms
from ..models import AccountLine, Saga, Session
from ..sections import (
    SESSION_EVENING_SECTION,
    SESSION_INFO_SECTION,
    SESSION_SCENES_SECTION,
)
from ..sheets import session as session_sheet
from .character_sheet import section
from .chronicle_pane import margin_mark
from .conflicts import buttons
from .figures import fact_grid
from .pages import page_header
from .scenes_section import session_scenes_section
from .sessions_section import PRINT, print_cast
from .style.pieces import scrolling_page, serif, text
from .style.tokens import VALUE, XS, L, M, S
from .themes import Palette

Run = Callable[[Command], None]


def _starred_row(
    session: Session, line: AccountLine, label: QWidget, p: Palette, run: Run
) -> QWidget:
    """`label` after its line's star, which stars or unstars it into
    Previously On's "Last time"."""
    star = session_sheet.star_mark(line)
    mark = margin_mark("evening-star", star.glyph, star.tip, p, p["foreground"])
    mark.setAccessibleName(star.name)
    mark.clicked.connect(
        lambda _checked=False: run(session_forms.star_line(session, line))
    )
    row = QWidget()
    across = QHBoxLayout(row)
    across.setContentsMargins(0, 0, 0, 0)
    across.setSpacing(XS)
    across.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
    across.addWidget(label, 1)
    return row


def evening_section(saga: Saga, session: Session, p: Palette, run: Run) -> QWidget:
    """ "The evening": the account End Session wrote, as whoever sits here
    may read it, each Scene's title over its lines; for the storyguide, a
    star on each line to put it in Previously On's "Last time" or not."""
    groups = session_sheet.evening_groups(saga, session, chronicle.here())
    stars = session_forms.may_star()
    shown: list[QWidget] = []

    def plain(words: str, name: str, colour: str, font: QFont) -> QLabel:
        # Words typed at the table, drawn as typed, never as rich text.
        label = text(words, colour, font, wrap=True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setObjectName(name)
        return label

    for heading, lines in groups:
        if heading:
            shown.append(
                plain(heading, "evening-scene", p["label"], serif(VALUE, italic=True))
            )
        for line in lines:
            label = plain(line.text, "evening-line", p["foreground"], serif(VALUE))
            shown.append(_starred_row(session, line, label, p, run) if stars else label)
    if not shown:
        shown.append(
            text(session_sheet.NO_EVENING, p["dim"], serif(VALUE, italic=True))
        )
    return section(session_sheet.EVENING, p, *shown, part=SESSION_EVENING_SECTION)


class SessionPage(QWidget):
    """One Session's page."""

    def __init__(self, saga: Saga, session: Session, p: Palette, run: Run) -> None:
        super().__init__()
        self.saga, self.session, self.run = saga, session, run
        self.dark = p.dark
        column = QVBoxLayout(self)
        column.setContentsMargins(L, M, M, S)
        column.setSpacing(S)
        header = self.header = page_header(
            session_sheet.title(session), session_sheet.subtitle(session), p, "season"
        )
        parts = [
            header,
            buttons(self._verbs(), p),
            fact_grid(session_sheet.facts(saga, session), p, 2),
        ]
        if session_sheet.shows_evening(session):
            parts.append(evening_section(saga, session, p, run))
        # Its Scenes are the storyguide's prep (viewing.STORYGUIDE_ONLY).
        if viewing.reads(part=SESSION_SCENES_SECTION):
            parts.append(session_scenes_section(saga, session, p, run))
        column.addWidget(scrolling_page(p, *parts), 1)

    def _verbs(self) -> list[tuple[str, str, Callable[[], None]]]:
        saga, session, run = self.saga, self.session, self.run
        verbs: list[tuple[str, str, Callable[[], None]]] = []
        edit = section_verbs.ops_of(saga, session)[SESSION_INFO_SECTION].edit
        if edit is not None:
            verbs.append(("Edit", "edit", lambda: run(edit(0))))
        verbs.append(
            (
                "Cast at a Glance",
                "players",
                lambda: run(session_forms.cast_glance(saga, session)),
            )
        )
        if session.castings:
            verbs.append(
                (
                    "Print the Cast",
                    PRINT,
                    lambda: run(print_cast(saga, session, lambda: self.dark)),
                )
            )
        if virtual_tabletop.on():
            verbs += self._chronicle_verbs()
        return verbs

    def _chronicle_verbs(self) -> list[tuple[str, str, Callable[[], None]]]:
        saga, session, run, here = self.saga, self.session, self.run, chronicle.here()
        verbs: list[tuple[str, str, Callable[[], None]]] = []
        if (
            viewing.offers("begin_session")
            and chronicle.why_not_begin(saga, session, here) is None
        ):
            verbs.append(
                (
                    "Begin Session",
                    "season",
                    lambda: run(session_forms.begin_session(saga, session)),
                )
            )
        if (
            viewing.offers("close_session")
            and chronicle.why_not_end(session, here, saga) is None
        ):
            verbs.append(
                (
                    "End Session",
                    "season",
                    lambda: run(session_forms.end_session(saga, session)),
                )
            )
        if scene_verbs.why_not_set_here(saga, session) is None:
            verbs.append(
                (
                    "Set Scene",
                    "place",
                    lambda: run(scene_verbs.set_here(saga, session)),
                )
            )
        if scene_verbs.why_not_end_here(saga, session) is None:
            verbs.append(
                (
                    "End Scene",
                    "place",
                    lambda: run(scene_verbs.end_here(saga, session)),
                )
            )
        if session_forms.has_chronicle_here(saga, session):
            verbs.append(
                (
                    "Chronicle",
                    "history",
                    lambda: run(session_forms.read_chronicle(saga, session)),
                )
            )
        return verbs
