"""The desktop's type and spacing scale: six type roles, each one size in
one face, and five spacing steps. Pages and dialogs draw with these, never
a raw point size, spacing or margin (tests/test_type_tokens.py keeps it so).

EB Garamond sets everything but data: a table's figures (each column
after its first) and typed field text are in the system's UI face
(Segoe UI on Windows), where figures line up and read quickly.

Named exceptions: the Chronicle line (`#chronicle-line`) and a magus's
Wizard's Sigil box are typed prose set in VALUE's Garamond, so they read
as they will on the page.
"""

from __future__ import annotations

from typing import NamedTuple

from ...style import fonts


class Role(NamedTuple):
    """What a piece of text is for: its size in points and its face."""

    size: float
    face: str


#: A record's name over its page.
PAGE_TITLE = Role(24, fonts.SERIF)
#: A section's or chapter's heading, and a tab.
HEADING = Role(14, fonts.SERIF)
#: A field's label (in small capitals on a sheet), a button, a caption.
LABEL = Role(12, fonts.SERIF)
#: A field's value and running text.
VALUE = Role(12.5, fonts.SERIF)
#: A table's figures, the lab's Arts grid and typed field text (also the
#: application's own font).
DATA = Role(11, fonts.UI)
#: A hint under a field, a tooltip, an aside (in italic).
HINT = Role(11, fonts.SERIF)

#: The spacing steps, in pixels, from a hair's gap to a section's.
XS, S, M, L, XL = SPACING = (4, 8, 12, 18, 24)

#: The padding above and below each row of a rail of chapters, in pixels: at
#: its full height, and in a short window.
RAIL_ROW, SHORT_RAIL_ROW = S, XS

#: A window's width, in pixels: a question or notice, a small window such as
#: Settings, a form or a picker with its details beside the list, and a form
#: with several fields to a line.
NARROW, MEDIUM, WIDE, BROAD = 420, 520, 720, 900

#: Every catalog and record picker's window, in pixels: one size, so
#: pickers don't jump about from one to the next.
PICKER_WIDTH, PICKER_HEIGHT = WIDE, 620
