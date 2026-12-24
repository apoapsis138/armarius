"""The Sessions section of the saga page (Saga Management, or with the
Virtual Tabletop preview on, the Chronicle chapter): the evenings of play,
planned soonest first then played newest first, with Add, Edit and Delete
(the core's SectionOps), Open (the Session's own page, session_page.py),
Cast at a Glance and Print the Cast on the chosen row, and Previously On
beside them. With the preview on, the chosen row also has Begin Session and
its Chronicle (the core's forms); the evening is run, and ended, from the
Chronicle pane's Now playing."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import QWidget

from .. import (
    cast_sheet,
    chronicle,
    print_layout,
    print_records,
    section_verbs,
    storage,
    viewing,
    virtual_tabletop,
)
from .. import sessions as ss
from ..commands import ChooseFile, Command
from ..forms import printing as print_forms
from ..forms import sessions as session_forms
from ..models import Saga, Session
from ..sections import SESSIONS_SECTION
from ..sheets import saga_content as scs
from . import print_sheet
from .cards import edit_button
from .editing import (
    Chooser,
    RowVerb,
    Run,
    choose_rows,
    empty_line,
    section,
    verb_buttons,
)
from .menus import ICONS
from .themes import Palette
from .widgets.tables import cells_table

Inspect = Callable[[str, str, str], None]

PRINT = ICONS.get("print", "export")


def sessions_section(saga: Saga, p: Palette, run: Run, inspect: Inspect) -> QWidget:
    """The Sessions list and its buttons; choosing a row shows who came
    and who played whom in the inspector."""
    chooser = Chooser()
    shown = ss.in_order(saga)
    table = scs.sessions_table(saga)
    rows = cells_table(
        table.columns,
        table.rows,
        p,
        lambda row: inspect(
            ss.when(shown[row]),
            ss.status(shown[row]),
            ss.detail_text(saga, shown[row]),
        ),
    )
    choose_rows(rows, chooser)
    ops = section_verbs.ops_of(saga, saga)[SESSIONS_SECTION]
    buttons = verb_buttons(
        ops,
        chooser,
        run,
        p,
        more=[
            (
                "Open",
                "season",
                lambda row: session_forms.open_page(shown[row]),
                lambda _row: True,
            ),
            (
                "Cast at a Glance",
                "players",
                lambda row: session_forms.cast_glance(saga, shown[row]),
                lambda _row: True,
            ),
            (
                "Print the Cast",
                PRINT,
                lambda row: print_cast(saga, shown[row], lambda: p.dark),
                lambda row: bool(shown[row].castings),
            ),
            *(chronicle_verbs(saga, shown) if virtual_tabletop.on() else []),
        ],
    ) + [
        edit_button(
            "Previously On",
            p,
            lambda: run(session_forms.previously_on(saga)),
            "season",
        ),
        edit_button(
            "Print Previously On",
            p,
            lambda: run(print_recap(saga, lambda: p.dark)),
            PRINT,
        ),
    ]
    return section(
        f"Sessions ({len(saga.sessions)})",
        p,
        rows if shown else empty_line(ops, p),
        buttons=buttons,
    )


def chronicle_verbs(saga: Saga, shown: list[Session]) -> list[RowVerb]:
    """Begin Session and the Chronicle, each enabled on a row the core
    allows it for (chronicle.py). End Session, with the verbs that run the
    evening, is on the Chronicle pane's Now playing (forms/now_playing.py)."""

    return [
        (
            "Begin Session",
            "season",
            lambda row: session_forms.begin_session(saga, shown[row]),
            lambda row: (
                viewing.offers("begin_session")
                and chronicle.why_not_begin(saga, shown[row], chronicle.here()) is None
            ),
        ),
        (
            "Chronicle",
            "history",
            lambda row: session_forms.read_chronicle(saga, shown[row]),
            lambda row: session_forms.has_chronicle_here(saga, shown[row]),
        ),
    ]


def _to_pdf(
    title: str,
    stem: str,
    document: Callable[[], print_layout.Document],
    dark: Callable[[], bool],
) -> Command:
    """The paper first, then where to save the PDF of `document`; `dark`
    is the brightness of the page it was asked from (the window's)."""
    folder = storage.exports_dir()

    def where(options: print_layout.PrintOptions) -> ChooseFile:
        def save(path: Path) -> list[str]:
            folder.mkdir(parents=True, exist_ok=True)
            theme = print_records.theme_for(None, None, options.theme)
            pages = print_sheet.print_document(document(), path, options, theme)
            return [f"{pages} page{'s' if pages != 1 else ''} saved to {path}."]

        return ChooseFile(
            title,
            ".pdf",
            folder / f"{print_records.file_stem(stem)}.pdf",
            save,
            save=True,
        )

    return print_forms.print_form(where, character=False, dark=dark)


def print_cast(saga: Saga, session: Session, dark: Callable[[], bool]) -> Command:
    """The cast at a glance to a PDF, in the Scriptorum style, light or
    `dark` as the page it was asked from."""
    title = f"{saga.name}: {ss.when(session)}"
    return _to_pdf(
        "Print the Cast to PDF",
        title,
        lambda: print_layout.cast_document(
            saga, title, cast_sheet.session_cast(saga, session.id)
        ),
        dark,
    )


def print_recap(saga: Saga, dark: Callable[[], bool]) -> Command:
    """Previously On to a PDF, as the Player view (to read aloud), light
    or `dark` as the page it was asked from."""
    return _to_pdf(
        "Print Previously On to PDF",
        f"{saga.name} previously on",
        lambda: print_layout.recap_document(saga, players=True),
        dark,
    )
