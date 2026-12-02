"""Start the desktop app, as a person would, on a throwaway saga.

    uv run python tools/boot_smoke.py

The desktop window opens with the saga, offscreen in a temp data folder,
so the real saves and settings are never touched. Prints one line; if it
fails to start, the run ends with its traceback and a nonzero exit code.
`story_check.py --full` runs it last.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_kit  # before any ars_magica_manager import

from ars_magica_manager.models import Covenant, Saga


def boot_saga() -> Saga:
    """A small saga for the window to open."""
    covenant = Covenant(id="cov", saga_id="boot", name="Keep")
    return Saga(id="boot", name="Boot", covenants=[covenant])


def desktop() -> str:
    # start-up: Qt loads only for the desktop check.
    from PySide6.QtWidgets import QApplication

    from ars_magica_manager.gui.window import MainWindow

    probe_kit.desktop()
    window = MainWindow(saga_ids=["boot"])
    window.show()
    for _ in range(8):
        QApplication.processEvents()
    name = type(window).__name__
    window.close()
    return name


def main() -> int:
    """The desktop app; if it fails to start, the run ends with its
    traceback (exit code 1)."""
    with probe_kit.temp_saga(saga=boot_saga()):
        print(f"ok    desktop boots: {desktop()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
