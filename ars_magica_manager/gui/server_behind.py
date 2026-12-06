"""The line on a storyguide seat's Players that says the self-hosted
saga's server runs an older version than the newest release.

The server never checks for updates itself, so the storyguide's desktop
does the noticing: the line is one more listener on the App update notice
(UpdateNotices, an Observer through Qt's signals), drawn again whenever a
check finds something new. The core (updates.server_behind) decides what
to say; this module only draws it. A release skipped on this desktop
still counts: skipping is this app's own, not the server's.
"""

from __future__ import annotations

import html
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from .. import updates
from ..markup import TODO_GLYPH
from .style.pieces import own_sheet, serif
from .style.tokens import VALUE
from .themes import Palette
from .updates import UpdateNotices

#: The help topic the line links to: "A newer version".
HELP_TOPIC = "guide-self-hosting-update"
HELP_LINK = f"help:{HELP_TOPIC}"
#: What the link says.
LINK_WORDS = "A newer version"


class ServerLine(QLabel):
    """ "☞ The server runs 5.3.0, and 5.4.0 is out. …", then the link to
    the help; hidden while the server is current or checks are off.
    `host_version` gives the version the server runs now (it changes when
    the seat joins an updated server again); `open_help` opens a help
    topic."""

    def __init__(
        self,
        p: Palette,
        notices: UpdateNotices,
        host_version: Callable[[], str],
        open_help: Callable[[str], None],
    ) -> None:
        super().__init__()
        self.p = p
        self.notices = notices
        self.host_version = host_version
        self.setObjectName("server-behind")
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setWordWrap(True)
        self.setFont(serif(VALUE))
        self.setStyleSheet(
            own_sheet(f"color:{p['foreground']}; background:transparent")
        )
        self.linkActivated.connect(lambda _href: open_help(HELP_TOPIC))
        notices.changed.connect(self._show)
        self._show()

    def _show(self, _notice: object = None) -> None:
        behind = updates.server_behind(self.host_version(), self.notices.copy)
        if behind is None:
            self.setText("")
            self.hide()
            return
        p = self.p
        self.setText(
            f'<span style="color:{p["text-accent"]}">{TODO_GLYPH} '
            f"{html.escape(behind.words)}</span> "
            f'<a href="{HELP_LINK}" style="color:{p["primary"]}; '
            f'text-decoration:none">{LINK_WORDS}</a>'
        )
        self.show()
