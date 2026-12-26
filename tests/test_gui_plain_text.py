"""AST guard and behaviour tests for plain-text Qt labels and tooltips.

Ported armarius/gui/ modules (everything outside QUARANTINED) must construct
labels through `plain_label` / `rich_label` (or subclass `PlainLabel` /
`RichLabel`) and set tooltips through `set_plain_tooltip` from
`armarius.gui.plain_text`. Raw `QLabel(...)`, `class ...(QLabel)`, and
`.setToolTip(...)` calls outside that helper module fail the suite.
"""

from __future__ import annotations

import ast
from pathlib import Path

from gui_kit import app_fixture  # noqa: F401
from PySide6.QtGui import Qt, QTextDocument
from PySide6.QtWidgets import QWidget
from test_import_contracts import QUARANTINED

REPO = Path(__file__).resolve().parent.parent
GUI_ROOT = REPO / "armarius" / "gui"
HELPER_MODULE = "armarius/gui/plain_text.py"


def _is_qlabel_ref(node: ast.expr, aliases: set[str]) -> bool:
    if isinstance(node, ast.Name):
        return node.id == "QLabel" or node.id in aliases
    return isinstance(node, ast.Attribute) and node.attr == "QLabel"


def _qlabel_aliases(tree: ast.AST) -> set[str]:
    aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in (
            "PySide6.QtWidgets",
            "QtWidgets",
        ):
            for alias in node.names:
                if alias.name == "QLabel" and alias.asname:
                    aliases.add(alias.asname)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and _is_qlabel_ref(node.value, aliases):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    aliases.add(target.id)
    return aliases


def plain_text_violations(
    gui_root: Path = GUI_ROOT,
    *,
    repo_root: Path = REPO,
    quarantined: frozenset[str] = QUARANTINED,
) -> list[str]:
    """Raw QLabel construction, QLabel subclassing, or .setToolTip() calls in
    ported gui/ modules outside the plain_text helper module."""
    bad: list[str] = []
    for path in sorted(gui_root.rglob("*.py")):
        rel = path.relative_to(repo_root).as_posix()
        if rel in quarantined or rel == HELPER_MODULE:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        aliases = _qlabel_aliases(tree)
        found: list[tuple[int, str]] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if _is_qlabel_ref(node.func, aliases):
                    found.append(
                        (
                            node.lineno,
                            f"{rel}:{node.lineno} calls QLabel() directly; "
                            "use plain_label() or rich_label() from armarius.gui.plain_text",
                        )
                    )
                elif (
                    isinstance(node.func, ast.Attribute)
                    and node.func.attr == "setToolTip"
                ):
                    found.append(
                        (
                            node.lineno,
                            f"{rel}:{node.lineno} calls .setToolTip() directly; "
                            "use set_plain_tooltip() from armarius.gui.plain_text",
                        )
                    )
            elif isinstance(node, ast.ClassDef) and any(
                _is_qlabel_ref(base, aliases) for base in node.bases
            ):
                found.append(
                    (
                        node.lineno,
                        f"{rel}:{node.lineno} subclasses QLabel directly; "
                        "use PlainLabel or RichLabel from armarius.gui.plain_text",
                    )
                )
        bad.extend(msg for _, msg in sorted(found))
    return bad


def test_ported_gui_uses_plain_text_helpers():
    bad = plain_text_violations()
    assert not bad, (
        "Ported armarius/gui/ modules must use plain_label / rich_label "
        "(or PlainLabel / RichLabel) and set_plain_tooltip from "
        "armarius.gui.plain_text:\n" + "\n".join(bad)
    )


def test_guard_catches_raw_qlabel_aliases_subclasses_and_tooltips(tmp_path: Path):
    gui = tmp_path / "armarius" / "gui"
    gui.mkdir(parents=True)
    (gui / "plain_text.py").write_text(
        "from PySide6.QtWidgets import QLabel\n"
        "def plain_label(t=''):\n"
        "    w = QLabel(t)\n"
        "    w.setToolTip(t)\n"
        "    return w\n",
        encoding="utf-8",
    )
    (gui / "quarantined_legacy.py").write_text(
        "from PySide6.QtWidgets import QLabel\n"
        "def old():\n"
        "    w = QLabel('legacy')\n"
        "    w.setToolTip('legacy')\n",
        encoding="utf-8",
    )
    (gui / "good.py").write_text(
        "from PySide6.QtWidgets import QLabel, QWidget\n"
        "from .plain_text import PlainLabel, RichLabel, plain_label, rich_label, set_plain_tooltip\n"
        "class Safe(PlainLabel): pass\n"
        "class Markup(RichLabel): pass\n"
        "def make(parent: QWidget) -> QLabel:\n"
        "    a = plain_label('hi', parent)\n"
        "    b = rich_label('<b>hi</b>', parent)\n"
        "    set_plain_tooltip(a, '<b/>')\n"
        "    assert isinstance(b, QLabel)\n"
        "    return a\n",
        encoding="utf-8",
    )
    (gui / "offenders.py").write_text(
        "from PySide6 import QtWidgets as W\n"
        "from PySide6.QtWidgets import QLabel as RawLabel\n"
        "Local = RawLabel\n"
        "class BadSub(RawLabel): pass\n"
        "class BadAttrSub(W.QLabel): pass\n"
        "def bad(w):\n"
        "    RawLabel('a')\n"
        "    Local('b')\n"
        "    W.QLabel('c')\n"
        "    w.setToolTip('d')\n",
        encoding="utf-8",
    )
    bad = plain_text_violations(
        gui,
        repo_root=tmp_path,
        quarantined=frozenset({"armarius/gui/quarantined_legacy.py"}),
    )
    assert bad == [
        "armarius/gui/offenders.py:4 subclasses QLabel directly; "
        "use PlainLabel or RichLabel from armarius.gui.plain_text",
        "armarius/gui/offenders.py:5 subclasses QLabel directly; "
        "use PlainLabel or RichLabel from armarius.gui.plain_text",
        "armarius/gui/offenders.py:7 calls QLabel() directly; "
        "use plain_label() or rich_label() from armarius.gui.plain_text",
        "armarius/gui/offenders.py:8 calls QLabel() directly; "
        "use plain_label() or rich_label() from armarius.gui.plain_text",
        "armarius/gui/offenders.py:9 calls QLabel() directly; "
        "use plain_label() or rich_label() from armarius.gui.plain_text",
        "armarius/gui/offenders.py:10 calls .setToolTip() directly; "
        "use set_plain_tooltip() from armarius.gui.plain_text",
    ]


#: A tooltip and a label that would read a name as HTML.
_PAST_ACTS_EXCERPT = """\
def _waiting(button, key, acts, named):
    why = f"Not for {named[key]}." if key in named else "Choose a row first."
    button.setToolTip("" if key in acts else why)
"""

_PAST_PIECES_EXCERPT = """\
from PySide6.QtWidgets import QLabel

def text(words: str, colour: str, font=None, *, wrap: bool = False) -> QLabel:
    label = QLabel(words)
    label.setStyleSheet(own_sheet(f"color:{colour}; background:transparent"))
    if font is not None:
        label.setFont(font)
    label.setWordWrap(wrap)
    return label
"""


def test_guard_catches_real_past_tooltip_and_label_mistakes(tmp_path: Path):
    gui = tmp_path / "armarius" / "gui"
    (gui / "style").mkdir(parents=True)
    (gui / "acts.py").write_text(_PAST_ACTS_EXCERPT, encoding="utf-8")
    (gui / "style" / "pieces.py").write_text(_PAST_PIECES_EXCERPT, encoding="utf-8")
    bad = plain_text_violations(gui, repo_root=tmp_path, quarantined=frozenset())
    assert bad == [
        "armarius/gui/acts.py:3 calls .setToolTip() directly; "
        "use set_plain_tooltip() from armarius.gui.plain_text",
        "armarius/gui/style/pieces.py:4 calls QLabel() directly; "
        "use plain_label() or rich_label() from armarius.gui.plain_text",
    ]


def test_plain_helpers_render_html_literally_and_rich_label_renders_markup(
    app,
):
    from armarius.gui.plain_text import (
        PlainLabel,
        RichLabel,
        plain_label,
        rich_label,
        set_plain_tooltip,
    )

    for label in (plain_label("<b/>"), PlainLabel("<b/>")):
        assert label.textFormat() == Qt.TextFormat.PlainText
        assert label.text() == "<b/>"

    for label in (rich_label("<b>hi</b>"), RichLabel("<b>hi</b>")):
        assert label.textFormat() == Qt.TextFormat.RichText
        assert label.text() == "<b>hi</b>"

    widget = QWidget()
    for raw in ("<b/>", "<b>boom</b>"):
        set_plain_tooltip(widget, raw)
        assert Qt.mightBeRichText(widget.toolTip())
        doc = QTextDocument()
        doc.setHtml(widget.toolTip())
        assert doc.toPlainText() == raw

    set_plain_tooltip(widget, "Plain tooltip")
    assert widget.toolTip() == "Plain tooltip"
    set_plain_tooltip(widget, "")
    assert widget.toolTip() == ""
