"""Per-family heraldic charges for ability marks (`mark_charges.py`)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QPainterPath

Charge = Callable[[], QPainterPath]
