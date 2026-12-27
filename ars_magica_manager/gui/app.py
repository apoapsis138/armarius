"""Start the desktop version: the Qt application, its fonts and the main
window."""

from __future__ import annotations

import os
import sys
from collections.abc import MutableMapping
from pathlib import Path

#: Qt's variable naming the display system it draws on.
QT_PLATFORM = "QT_QPA_PLATFORM"
#: X11 first, through GNOME's XWayland, with Wayland if X11 won't load.
X11_FIRST = "xcb;wayland"


def choose_display(env: MutableMapping[str, str], platform: str = sys.platform) -> None:
    """Draw on X11 under GNOME on Linux. On Wayland, Qt asks GNOME for an
    activation token whenever focus moves between its windows, without the
    click that caused it; GNOME refuses the token but shows its busy cursor
    for it until a 15-second timeout. X11 windows ask for no tokens. A
    display the user chose (QT_QPA_PLATFORM) is kept, and so is Wayland
    when there is no X11 server to fall back to."""
    if platform != "linux" or env.get(QT_PLATFORM):
        return
    desktops = env.get("XDG_CURRENT_DESKTOP", "").lower().split(":")
    if "gnome" in desktops and env.get("WAYLAND_DISPLAY") and env.get("DISPLAY"):
        env[QT_PLATFORM] = X11_FIRST


def settle_saves(legacy: Path | None = None) -> str:
    """Settle the data folder, then keep to it: an older version's default
    folder is kept as the chosen one, and one that can't be used falls back
    to another. An old SSH host key is then removed from it, and, unless it
    fell back, saves an older version left in the repo's data/ folder
    (`legacy`) move to it on the first start only. Returns what the app says
    about it as it opens ("" for nothing)."""
    # start-up: the data folder is settled before the app's modules load.
    from .. import paths

    legacy = paths.DATA_DIR if legacy is None else legacy
    paths.keep_old_default_folder()
    problem = paths.settle_data_dir(legacy)
    paths.use_data_dir(paths.data_dir())
    # start-up: start_up loads settings, which may load only once the data
    # folder is settled (above).
    from .. import start_up

    start_up.remove_ssh_host_key()
    if problem:
        return problem
    return "; ".join(start_up.move_legacy_data_once(legacy))


def main() -> int:
    # Before Qt starts: it reads the display to draw on once.
    choose_display(os.environ)
    said = settle_saves()
    # start-up: the crash log goes in the data folder just settled.
    from .. import crash_log

    crash_log.start()
    from PySide6.QtWidgets import QApplication

    # start-up: the icon is drawn with Qt, once it is loaded.
    from .icon import app_icon, claim_taskbar_identity

    # Before any window exists: the taskbar reads the id when one opens.
    claim_taskbar_identity()

    # start-up: the window and its pictures load once Qt is up.
    from . import pictures
    from .style.frame import fit_to_screen
    from .window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Armarius")
    # The icon's A is in one of them.
    pictures.register_fonts()
    app.setWindowIcon(app_icon())
    window = MainWindow()
    window.show_title()
    if said:
        window.statusBar().showMessage(said)
    fit_to_screen(window, 1400, 900)
    window.show()
    # Once the window is up: a thread of its own asks GitHub, if a day has
    # passed since it last did (updates.py).
    window.update_notices.check_at_start()
    return app.exec()
