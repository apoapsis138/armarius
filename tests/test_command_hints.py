import ast
import re
from collections.abc import Iterator
from pathlib import Path

COMMANDS = Path(__file__).resolve().parent.parent / "ars_magica_manager" / "commands.py"

_QT_NAME = re.compile(
    r"(?<![A-Za-z0-9])(?:Q[A-Z][a-z]\w*|Qt(?![a-z])\w*|PySide\d|PyQt\d|shiboken\d)"
)
_SIZE_NAME_WORDS = {"px", "pt", "pts", "pixel", "pixels", "width", "height"}
_SIZE = re.compile(r"\d\s*(?:px|pts?)\b")
_IDENTIFIER = re.compile(r"[A-Za-z_]\w*")


def _words(name: str) -> set[str]:
    return {word.lower() for word in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", name)}


def _prose(tree: ast.Module) -> set[ast.AST]:
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    }


def _text(node: ast.JoinedStr) -> str:
    return "".join(
        str(part.value) if isinstance(part, ast.Constant) else "0"
        for part in node.values
    )


def _names(node: ast.AST) -> Iterator[str]:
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
    tree = ast.parse(text)
    prose = _prose(tree)
    pieces = {
        part
        for node in ast.walk(tree)
        if isinstance(node, ast.JoinedStr)
        for part in node.values
    }
    found: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        line, column = getattr(node, "lineno", 0), getattr(node, "col_offset", 0)
        names = list(_names(node))
        if isinstance(node, ast.JoinedStr):
            text = _text(node)
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and node not in prose | pieces
        ):
            text = node.value
            if _IDENTIFIER.fullmatch(text):
                names.append(text)
        else:
            text = ""
        for name in names:
            if _QT_NAME.search(name) or _words(name) & _SIZE_NAME_WORDS:
                found.append((line, column, repr(name) if name == text else name))
        if text and text not in names and (_QT_NAME.search(text) or _SIZE.search(text)):
            found.append((line, column, repr(text)))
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


def test_the_scan_reads_every_kind_of_code_name_and_size():
    text = (
        "align = Qt.AlignLeft\n"
        "holder = _QLabel\n"
        "def fit(height=1): ...\n"
        "fit(minimumWidth=3)\n"
        'wide = "240px"\n'
        'sized = f"{n}pts"\n'
        'keyed = {"width": 240}\n'
        "import shiboken6 as sb\n"
        "class QDialogHint: ...\n"
    )
    assert _breaches(text) == [
        "1: Qt",
        "2: _QLabel",
        "3: height",
        "4: minimumWidth",
        "5: '240px'",
        "6: '0pts'",
        "7: 'width'",
        "8: shiboken6",
        "9: QDialogHint",
    ]


def test_core_words_that_only_look_alike_pass():
    text = (
        "Qty = 1\n"
        "for position, choice in enumerate(choices): ...\n"
        'note = "the Quaesitor ruled at the Tribunal"\n'
    )
    assert _breaches(text) == []


def test_words_in_a_docstring_are_not_read():
    text = (
        '"""Drawn as a QDialog."""\n'
        "class Hint:\n"
        '    """The desktop draws it as a QListWidget, 300px wide."""\n'
        "    cards: int = 1\n"
        '    """Drawn as QFrame cards, 12pt."""\n'
        "def drawn():\n"
        '    """The desktop draws it as a QListWidget, 300px wide."""\n'
        "    return cards\n"
    )
    assert _breaches(text) == []


def test_the_commands_module_states_intent_only():
    assert _breaches(COMMANDS.read_text(encoding="utf-8")) == [], (
        "A command's hints state intent only: no Qt module or class names, "
        "no pixel or point sizes (docs/adr/0036)."
    )
