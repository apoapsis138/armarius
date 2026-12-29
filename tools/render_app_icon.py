"""Pre-render the app's illuminated 'A' icon PNGs into `armarius/assets/app/`.

Run from the repository root whenever `style/illumination.py` or the
Scriptorum palette changes:

    uv run python -m tools.render_app_icon
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from armarius.artwork import APP_ICON_SIZES, APP_ICONS
from armarius.gui import pictures
from armarius.gui.icon import INITIAL
from armarius.gui.style.illumination import paint_initial
from armarius.style.palettes import SCRIPTORUM


def render_icon(size: int) -> QPixmap:
    """Paint the illuminated 'A' icon at `size` pixels square."""
    picture = QPixmap(size, size)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint_initial(painter, QRectF(0, 0, size, size), INITIAL, SCRIPTORUM)
    painter.end()
    return picture


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv[:1])
    pictures.register_fonts()
    for size in APP_ICON_SIZES:
        dest: Path = APP_ICONS[size]
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not render_icon(size).save(str(dest), "PNG"):
            raise OSError(f"could not write {dest}")
    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
