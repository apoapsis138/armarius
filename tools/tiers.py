"""Which test files are screen tests: the slow tier, marked `ui` by
tests/conftest.py and left out of a slice's run by slice_tests.py."""

from __future__ import annotations

import re
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent.parent / "tests"

# A screen test builds the desktop's Qt widgets, itself or through the
# shared driver (gui_steps). It imports PySide6, not merely names it: the
# core-boundary check names it as a library the core may not import.
_SCREEN_TEST_SIGNS = re.compile(
    r"^\s*(?:from|import) PySide6\b|gui_steps",
    re.MULTILINE,
)

_screen_files: dict[Path, bool] = {}


def is_screen_test_file(path: Path) -> bool:
    if path not in _screen_files:
        text = path.read_text(encoding="utf-8")
        _screen_files[path] = _SCREEN_TEST_SIGNS.search(text) is not None
    return _screen_files[path]


def test_files() -> list[Path]:
    """Every test file under tests/, those in its folders included."""
    return sorted(TESTS_DIR.rglob("test_*.py"))
