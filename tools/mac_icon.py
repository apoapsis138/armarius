"""Draw the app's icon as a Mac icon file (.icns), for armarius.spec.

    uv run python tools/mac_icon.py OUT.icns

An .icns is a header, then one block per size: a four-letter type, the
block's length, and a PNG."""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication

from ars_magica_manager.gui.icon import icon_pixmap
from ars_magica_manager.gui.style.fonts import register_fonts

#: Apple's type for a PNG of each size, in pixels.
TYPES = {
    16: b"icp4",
    32: b"icp5",
    128: b"ic07",
    256: b"ic08",
    512: b"ic09",
    1024: b"ic10",
}


def _png(size: int) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not icon_pixmap(size).save(buffer, "PNG"):
        raise RuntimeError(f"couldn't write the {size}-pixel icon")
    return bytes(buffer.data().data())


def _block(kind: bytes, content: bytes) -> bytes:
    return kind + struct.pack(">I", 8 + len(content)) + content


def main(out: Path) -> None:
    app = QGuiApplication([])
    # The A is in a bundled font; without it Qt draws a plain one.
    if failed := register_fonts():
        raise RuntimeError(f"couldn't load {', '.join(failed)}")
    blocks = b"".join(_block(kind, _png(size)) for size, kind in TYPES.items())
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(_block(b"icns", blocks))
    app.quit()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
