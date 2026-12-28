"""Open the app on a throwaway copy of the fixture saga, beside the tweaker."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QApplication

from armarius import paths
from armarius.gui import pictures
from armarius.gui.window import MainWindow
from tools import fixture_saga

from .session import Tweaker


def open_on_a_copy(folder: Path) -> Tweaker:
    """The app and its tweaker, with `folder` as the data folder, so no real
    saga or setting is read or written."""
    os.environ[paths.ENV_VAR] = str(folder)
    paths.sagas_dir().mkdir(parents=True, exist_ok=True)
    saga = paths.sagas_dir() / f"{fixture_saga.INFO.name}.armarius"
    fixture_saga.build(saga)
    window = MainWindow()
    window.resize(1280, 720)
    window.show()
    tweaker = Tweaker(window)
    window.open_saga(saga)
    return tweaker


def main() -> int:
    os.environ["ARMARIUS_UPDATES"] = "off"
    app = QApplication(sys.argv)
    pictures.register_fonts()
    # A file Windows still holds is left for it to clear, not a failed exit.
    with tempfile.TemporaryDirectory(
        prefix="armarius-tweaker-", ignore_cleanup_errors=True
    ) as folder:
        tweaker = open_on_a_copy(Path(folder))
        try:
            return app.exec()
        finally:
            tweaker.close()


if __name__ == "__main__":
    raise SystemExit(main())
