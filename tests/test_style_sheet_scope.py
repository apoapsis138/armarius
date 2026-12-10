"""A widget's own style sheet never reaches the windows it opens.

Qt styles a tooltip (and a pop-up) with the style sheet of the widget that
shows it and of that widget's ancestors. A sheet of bare declarations
(`color:…; background:transparent`) matches the tooltip too and beats the
theme's QToolTip rule, which drew tooltips black. So a widget's sheet is
either built by `own_sheet` (scoped to widgets that aren't windows) or
written with its own selectors."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from ars_magica_manager.gui import themes
from ars_magica_manager.gui.widgets import rail_sheet

GUI = Path(__file__).resolve().parent.parent / "ars_magica_manager" / "gui"


#: The calls that build a scoped sheet: the helper, the theme's whole sheet
#: (application-wide), a change to a widget's sheet already set, and a
#: rail's (its own selectors, checked below).
SHEET_BUILDERS = {"own_sheet", "style_sheet", "replace", "rail_sheet"}

#: A universal rule (`* {`), which reaches a tooltip as bare declarations
#: do; own_sheet's `*:!window {` doesn't.
UNIVERSAL = re.compile(r"(?:^|[\s}])\*\s*\{")


def _literal_text(node: ast.expr) -> str | None:
    """The literal text of a sheet built from strings, f-strings and other
    sheets' calls, joined; None when some part's text can't be known (a
    name, an f-string of nothing but values, another call)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts = [str(v.value) for v in node.values if isinstance(v, ast.Constant)]
        return "".join(parts) if parts else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _literal_text(node.left), _literal_text(node.right)
        if left is None and right is None:
            return None
        return (left or "") + (right or "")
    if isinstance(node, ast.Call) and _is_builder(node):
        return ""
    return None


def _is_builder(call: ast.Call) -> bool:
    func = call.func
    name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
    return name in SHEET_BUILDERS


def _is_bare(sheet: ast.expr) -> bool:
    """Whether `sheet` may reach a tooltip: declarations with no selector,
    a universal rule, or a value whose text can't be checked."""
    if isinstance(sheet, ast.IfExp):
        return _is_bare(sheet.body) or _is_bare(sheet.orelse)
    if isinstance(sheet, ast.Call):
        return not _is_builder(sheet)
    text = _literal_text(sheet)
    if text is None:
        return True
    no_selector = bool(text.strip()) and "{" not in text
    return no_selector or bool(UNIVERSAL.search(text))


def _bare_sheets(source: str) -> list[int]:
    """The lines of `setStyleSheet` calls whose sheet may reach a tooltip."""
    return [
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "setStyleSheet"
        and node.args
        and _is_bare(node.args[0])
    ]


def test_the_scan_tells_a_bare_sheet_from_a_scoped_one() -> None:
    assert _bare_sheets('w.setStyleSheet("color:red")') == [1]
    assert _bare_sheets('w.setStyleSheet(f"color:{c}; background:x")') == [1]
    assert _bare_sheets("w.setStyleSheet(style)") == [1]
    assert _bare_sheets('w.setStyleSheet(style + " padding:3px")') == [1]
    assert _bare_sheets('w.setStyleSheet(own_sheet("color:red"))') == []
    assert _bare_sheets('w.setStyleSheet("QLabel { color:red }")') == []
    assert _bare_sheets('w.setStyleSheet(f"QFrame#card {{ border:{b} }}")') == []
    assert _bare_sheets('w.setStyleSheet("")') == []
    assert _bare_sheets('w.setStyleSheet(f"{rules}")') == [1]
    assert _bare_sheets("w.setStyleSheet(bare_rules(p))") == [1]
    assert _bare_sheets('w.setStyleSheet("color:red".strip())') == [1]
    assert _bare_sheets('w.setStyleSheet("color:red" if a else "QLabel#x { }")') == [1]
    # A universal rule reaches the tooltip as bare declarations do.
    assert _bare_sheets('w.setStyleSheet("* { color:red }")') == [1]
    assert _bare_sheets('w.setStyleSheet("QLabel#x { } * { color:red }")') == [1]
    assert _bare_sheets("w.setStyleSheet(style_sheet(p, serif))") == []
    assert _bare_sheets("w.setStyleSheet(self.styleSheet().replace(a, b))") == []
    assert _bare_sheets('w.setStyleSheet("" if a else f"QLabel#x {{ }}")') == []


def test_every_widget_sheet_is_scoped() -> None:
    offenders = [
        f"{path.relative_to(GUI.parent)}:{line}"
        for path in sorted(GUI.rglob("*.py"))
        for line in _bare_sheets(path.read_text(encoding="utf-8"))
    ]
    assert offenders == [], (
        "These style sheets have no selector, so they reach the widget's "
        "tooltips and draw them black; build them with "
        "gui.style.pieces.own_sheet: " + ", ".join(offenders)
    )


def test_a_rails_sheet_has_its_own_selectors() -> None:
    """rail_sheet is counted as a builder above, so its text must pass the
    same check a literal sheet does."""
    sheet = rail_sheet(themes.THEMES[0].palette_for(dark=False), 4)
    assert not _is_bare(ast.Constant(sheet))
