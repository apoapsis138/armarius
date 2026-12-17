"""A command's hints state intent only (ADR 0036): the commands module
carries core values, never a widget, a size or a position, so the seam
stays one a later front-end could draw from. The scan reads its code
names and string values; docstrings are words and are not read."""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

COMMANDS = Path(__file__).resolve().parent.parent / "ars_magica_manager" / "commands.py"

#: A Qt module or class: QComboBox, Qt, QtWidgets, PySide6, PyQt6, shiboken6.
_QT = re.compile(r"\b(?:Q[A-Z][a-z]\w*|Qt\w*|PySide\d\w*|PyQt\d\w*|shiboken\d\w*)\b")
#: The words of a name that make it a size or a position (width_px, pos).
_LAYOUT = {
    "px",
    "pt",
    "pixel",
    "pixels",
    "width",
    "height",
    "pos",
    "position",
    "geometry",
}
#: A size written out in a string: "12px", "9 pt".
_SIZE = re.compile(r"\d\s*(?:px|pt)\b")


def _docstrings(tree: ast.Module) -> set[ast.AST]:
    """The docstring nodes of `tree`'s module, classes and functions."""
    holders = [tree] + [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
    ]
    return {
        holder.body[0].value
        for holder in holders
        if holder.body
        and isinstance(holder.body[0], ast.Expr)
        and isinstance(holder.body[0].value, ast.Constant)
        and isinstance(holder.body[0].value.value, str)
    }


def _names(node: ast.AST) -> Iterator[str]:
    """The code names `node` itself gives or uses."""
    if isinstance(node, ast.ImportFrom) and node.module:
        yield node.module
    elif isinstance(node, ast.alias):
        yield node.name
        if node.asname:
            yield node.asname
    elif isinstance(node, ast.Name):
        yield node.id
    elif isinstance(node, ast.Attribute):
        yield node.attr
    elif isinstance(node, ast.arg | ast.keyword) and node.arg:
        yield node.arg
    elif isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
        yield node.name


def _breaches(text: str) -> list[str]:
    """Each Qt name, size or position in `text`'s code, as "line: what"."""
    tree = ast.parse(text)
    skip = _docstrings(tree)
    found: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        line, column = getattr(node, "lineno", 0), getattr(node, "col_offset", 0)
        for name in _names(node):
            words = set(name.lower().split("_"))
            if _QT.search(name) or words & _LAYOUT:
                found.append((line, column, name))
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and node not in skip
            and (_QT.search(node.value) or _SIZE.search(node.value))
        ):
            found.append((line, column, repr(node.value)))
    return [f"{line}: {what}" for line, _column, what in sorted(found)]


def test_a_qt_name_and_a_pixel_size_fail_the_scan():
    text = (
        '"""Drawn by the desktop as a QComboBox, 12px wide."""\n'
        "from PySide6.QtWidgets import QComboBox\n"
        "class Hint:\n"
        "    widget: type = QComboBox\n"
        "    width_px: int = 240\n"
        '    style: str = "font-size: 9pt"\n'
    )
    assert _breaches(text) == [
        "2: PySide6.QtWidgets",
        "2: QComboBox",
        "4: QComboBox",
        "5: width_px",
        "6: 'font-size: 9pt'",
    ]


def test_words_in_a_docstring_are_not_read():
    text = (
        "def drawn():\n"
        '    """The desktop draws it as a QListWidget, 300px wide."""\n'
        "    return cards\n"
    )
    assert _breaches(text) == []


def test_the_commands_module_states_intent_only():
    assert _breaches(COMMANDS.read_text(encoding="utf-8")) == [], (
        "A command's hints state intent only: no Qt module or class names, "
        "no pixel or point sizes, no positions (docs/adr/0036)."
    )
