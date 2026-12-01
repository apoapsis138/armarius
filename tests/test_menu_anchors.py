"""A menu drops from the button that asks it: its Choose names an anchor,
and that button is marked with the same one where it is declared (a
SectionOps's or StepList's Add, a worksheet Action, a More action, or a
desktop button marked with widgets.set_anchor). The two places are
written apart, so this pairs them: a menu whose anchor no button has, or
a button marked with an anchor no menu names, fails."""

from __future__ import annotations

import ast
import importlib
from pathlib import Path
from types import ModuleType

import pytest

pytest.importorskip("PySide6")

ROOT = Path(__file__).resolve().parent.parent / "ars_magica_manager"

#: The calls that declare a button and the anchor it is marked with,
#: each with where that anchor is given: its keyword, or its place among
#: the call's arguments.
BUTTONS: dict[str, tuple[str, int | None]] = {
    "SectionOps": ("anchor", None),
    "StepList": ("anchor", None),
    "Action": ("anchor", 2),
    # More's buttons are marked with their action's key (gui/menus.py).
    "MoreAction": ("", 0),
    "set_anchor": ("anchor", 1),
}


def _called(call: ast.Call) -> str:
    func = call.func
    return func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")


def _given(call: ast.Call, keyword: str, place: int | None) -> ast.expr | None:
    for each in call.keywords:
        if keyword and each.arg == keyword:
            return each.value
    if place is not None and len(call.args) > place:
        return call.args[place]
    return None


def _value(expr: ast.expr | None, names: dict[str, object]) -> str:
    """The anchor `expr` names, as written at module level: a string, a
    constant of the module, or a constant of a module it imports; "" for
    one passed on (`ops.anchor`) or none."""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return expr.value
    found: object = None
    if isinstance(expr, ast.Name):
        found = names.get(expr.id)
    elif isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
        module = names.get(expr.value.id)
        if isinstance(module, ModuleType):
            found = getattr(module, expr.attr, None)
    return found if isinstance(found, str) else ""


def _module(path: Path) -> ModuleType:
    dotted = path.relative_to(ROOT.parent).with_suffix("").as_posix()
    return importlib.import_module(dotted.replace("/", ".").removesuffix(".__init__"))


def _anchors() -> tuple[list[tuple[str, str]], list[tuple[str, str]], set[str]]:
    """(each menu's anchor, where), (each Add's or Action's, where), and
    every anchor a button is marked with."""
    menus: list[tuple[str, str]] = []
    declared: list[tuple[str, str]] = []
    marked: set[str] = set()
    for path in sorted(ROOT.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        if "anchor" not in source and "MoreAction(" not in source:
            continue
        where = path.relative_to(ROOT).as_posix()
        names = vars(_module(path))
        for node in ast.walk(ast.parse(source)):
            if not isinstance(node, ast.Call):
                continue
            called = _called(node)
            if called == "Choose":
                if anchor := _value(_given(node, "anchor", None), names):
                    menus.append((anchor, f"{where}:{node.lineno}"))
            elif called in BUTTONS:
                keyword, place = BUTTONS[called]
                if anchor := _value(_given(node, keyword, place), names):
                    marked.add(anchor)
                    if called in {"SectionOps", "StepList", "Action"}:
                        declared.append((anchor, f"{where}:{node.lineno}"))
            elif called == "_offered":
                # The fight's and siege's buttons: (words, concept, act,
                # anchor), the anchor fourth (gui/conflicts.buttons).
                for row in ast.walk(node):
                    if (
                        isinstance(row, ast.Tuple)
                        and len(row.elts) == 4
                        and (anchor := _value(row.elts[3], names))
                    ):
                        marked.add(anchor)
    return menus, declared, marked


def test_each_menus_anchor_marks_the_button_that_asks_it():
    menus, declared, marked = _anchors()
    assert len(menus) >= 10  # the scan finds the core's menus
    unmarked = [
        f"{where} ({anchor})" for anchor, where in menus if anchor not in marked
    ]
    assert not unmarked, "a menu whose anchor marks no button: " + "; ".join(unmarked)
    named = {anchor for anchor, _ in menus}
    stray = [f"{where} ({anchor})" for anchor, where in declared if anchor not in named]
    assert not stray, "a button marked with no menu's anchor: " + "; ".join(stray)
