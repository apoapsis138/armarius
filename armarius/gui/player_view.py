"""Player view: reading the open saga's pages for the players, and back.

Pattern: none by name. It is a toggle over `MainWindow.viewer`, which every
page is already read for, so nothing here decides what is left out.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..seats import DESKTOP, TABLE, Viewer

if TYPE_CHECKING:
    from .window import MainWindow


def switch_view(window: MainWindow) -> None:
    """Read the open saga for the players, or for its storyguide again."""
    show_as(window, TABLE if window.viewer == DESKTOP else DESKTOP)


def show_as(window: MainWindow, viewer: Viewer) -> None:
    """Read the open saga for `viewer` from now on. What is open over the page
    or beside it was read for someone else, so it is closed first. An edit the
    saga refuses keeps the view as it is, as its notice is for this viewer."""
    if window.saga is None or not window.flush_current_page():
        window.draw_trail()
        return
    window.help.drop()
    window.steps.cancel()
    window.changes.let_go()
    if window.saga.hosting is not None:
        window.saga.hosting.put_away()
    window.viewer = viewer
    window.redraw_in_place()
