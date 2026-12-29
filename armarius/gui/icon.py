"""The app's icon: the pre-rendered illuminated A, and the identity that
makes Windows show it rather than Python's."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap

from ..artwork import APP_ICON_SIZES, APP_ICONS
from .image_cache import cached_image

#: The app's own identity on the Windows taskbar.
APP_USER_MODEL_ID = "Armarius.Desktop"
INITIAL = "A"
SIZES = APP_ICON_SIZES


@cached_image
def icon_pixmap(size: int) -> QPixmap:
    """The app icon at `size` pixels square, loaded from its pre-rendered PNG
    asset (or smoothly scaled from the largest size for an unlisted size).
    Raises `OSError` if the asset cannot be loaded so null pixmaps are never
    cached."""
    path = APP_ICONS.get(size)
    if path is not None:
        picture = QPixmap(str(path))
        if picture.isNull():
            raise OSError(f"could not load app icon asset: {path}")
        return picture
    largest_path = APP_ICONS[SIZES[-1]]
    largest = QPixmap(str(largest_path))
    if largest.isNull():
        raise OSError(f"could not load app icon asset: {largest_path}")
    return largest.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def app_icon() -> QIcon:
    icon = QIcon()
    for size in SIZES:
        icon.addPixmap(icon_pixmap(size))
    return icon


def claim_taskbar_identity() -> None:
    """Give the process its own AppUserModelID on Windows, so the taskbar
    groups its window as Armarius and shows the app's icon rather than
    Python's. Without one, Windows groups the window with python.exe, and
    whether its icon or the window's shows depends on that machine's
    taskbar settings. Called before any window exists: the taskbar reads
    the id when one opens."""
    if sys.platform != "win32":
        return
    import ctypes  # Windows only.

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
