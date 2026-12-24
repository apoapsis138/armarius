---
status: accepted
---

# Every window wears the app's frame; only the system's file pickers stay native

Every window the desktop opens over the main window (form, list, question, notice, viewer, Settings) is built on one frame-only base, `Window` (`gui/style/window_frame.py`, beside the title bar's pieces in `gui/style/frame.py`): the app's drawn title bar, the theme's paper, grips and snapping. The form window, `FormWindow` (`gui/forms/window.py`), builds on it and adds what only a form has: the error line, Cancel and the action button, and asking before losing unsaved changes. The system's own Open, Save and folder pickers are one exception. A menu's drop (`MenuDrop`, a Choose of kind menu) is the other: it is a `QMenu` dropped from the button that asks it, not a window, and its `QDialog` is never shown, only standing in for the menu where a step's window is asked. A test fails for any other window (`tests/test_gui_window_guard.py`): a dialog class that isn't a `Window`, a bare `QDialog` made in place, or one of Qt's stock dialogs (`QMessageBox`, `QInputDialog` and the rest).

A first pass (3.53.0) framed the forms and left three viewers (the shown picture, the shown copy and the Handout window) on the system's title bar, which nothing caught. The pickers stay native because Qt's own picker, the only one we could frame, loses Quick Access, OneDrive, search and recent folders.

## Considered options

- **A `framed(content)` wrapper function (a Decorator) in place of a base class:** turned down because the windows already subclass the form window, and a base class keeps every window's frame code in one place; every viewer would have been rebuilt around the wrapper, where a base class is a two-line change per window.
- **Qt's own file picker, framed like the rest:** turned down for what it loses (above).

## Consequences

- A new window subclasses `Window` (or `FormWindow` for a form) and gets the frame, the paper, the heading over the hedera rule (`add_heading`; a window whose title is a record's own words is made `as_written`) and the safe `exec` without writing any of it (Template Method).
- A window names the buttons on its bar in its class-level `controls`; one that can maximise also resizes from its edges.
- A menu has no frame, so a click away closes it. Anything that must not be lost to a stray click, such as an import's question about a duplicate, is a question window (`ConfirmDialog`), which a click elsewhere leaves open.
- The code's form window was called `Sheet`, which clashed with the glossary's Sheet (the view a record opens on); it is `FormWindow` now.
