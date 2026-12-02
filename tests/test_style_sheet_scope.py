"""A widget's own style sheet never reaches the windows it opens.

Qt styles a tooltip (and a pop-up) with the style sheet of the widget that
shows it and of that widget's ancestors. A sheet of bare declarations
(`color:…; background:transparent`) matches the tooltip too and beats the
theme's QToolTip rule, which drew tooltips black. So a widget's sheet is
either built by `own_sheet` (scoped to widgets that aren't windows) or
written with its own selectors."""

from __future__ import annotations

import ast
from pathlib import Path

GUI = Path(__file__).resolve().parent.parent / "ars_magica_manager" / "gui"


def _literal_text(node: ast.expr) -> str | None:
    """The literal text of a sheet built from strings and f-strings, joined;
    None when some part isn't a literal (a call, a name)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            str(part.value) for part in node.values if isinstance(part, ast.Constant)
        )
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _literal_text(node.left), _literal_text(node.right)
        if left is None and right is None:
            return None
        return (left or "") + (right or "")
    if isinstance(node, ast.IfExp):
        body, orelse = _literal_text(node.body), _literal_text(node.orelse)
        if body is None or orelse is None:
            return None
        return body + orelse
    return None


def _bare_sheets(source: str) -> list[int]:
    """The lines of `setStyleSheet` calls whose sheet has no selector: a
    literal with declarations but no `{`, or a name holding one."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "setStyleSheet"
            and node.args
        ):
            continue
        sheet = node.args[0]
        if isinstance(sheet, ast.Call):
            continue  # own_sheet(...), style_sheet(...), a .replace on a sheet
        text = _literal_text(sheet)
        if text is None or (text.strip() and "{" not in text):
            lines.append(node.lineno)
    return lines


def test_the_scan_tells_a_bare_sheet_from_a_scoped_one() -> None:
    assert _bare_sheets('w.setStyleSheet("color:red")') == [1]
    assert _bare_sheets('w.setStyleSheet(f"color:{c}; background:x")') == [1]
    assert _bare_sheets("w.setStyleSheet(style)") == [1]
    assert _bare_sheets('w.setStyleSheet(style + " padding:3px")') == [1]
    assert _bare_sheets('w.setStyleSheet(own_sheet("color:red"))') == []
    assert _bare_sheets('w.setStyleSheet("QLabel { color:red }")') == []
    assert _bare_sheets('w.setStyleSheet(f"QFrame#card {{ border:{b} }}")') == []
    assert _bare_sheets('w.setStyleSheet("")') == []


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
