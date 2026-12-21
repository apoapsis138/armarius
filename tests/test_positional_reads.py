"""A rule's result is read by name, not by place: `split[0][2]` reads the
third field of the first row, and says nothing of which field that is.
Rule code unpacks a row (`name, chars, n = split[0]`) instead. A table
written in CAPITALS is the book's own list, read where it is written, and
may be indexed."""

from __future__ import annotations

import ast
from pathlib import Path

RULES = Path(__file__).resolve().parent.parent / "ars_magica_manager" / "rules"


def _place(node: ast.expr) -> bool:
    """Whether `node` is a place: a whole number, counted from either end."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        node = node.operand
    return isinstance(node, ast.Constant) and type(node.value) is int


def _table(node: ast.expr) -> bool:
    """Whether `node` names a CAPITALS table (`ROWS`, `module.ROWS`)."""
    name = (
        node.id
        if isinstance(node, ast.Name)
        else node.attr
        if isinstance(node, ast.Attribute)
        else ""
    )
    return name.isupper()


def positional_reads(source: str) -> list[str]:
    """Each `row[i][j]` in `source` (two places, no names) on anything but
    a CAPITALS table, as "line: expression"."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Subscript) and _place(node.slice)):
            continue
        row = node.value
        if (
            isinstance(row, ast.Subscript)
            and _place(row.slice)
            and not _table(row.value)
        ):
            found.append(f"{node.lineno}: {ast.unparse(node)}")
    return found


def test_the_read_that_took_the_wrong_share_is_found() -> None:
    source = "split = shares(points)\nany_points = split[0][2]\n"
    assert positional_reads(source) == ["2: split[0][2]"]


def test_a_place_counted_from_the_end_is_found() -> None:
    source = "last = split[-1][2]\ntail = split[0][-1]\n"
    assert positional_reads(source) == ["1: split[-1][2]", "2: split[0][-1]"]


def test_a_table_in_capitals_a_name_and_an_unpacked_row_are_not() -> None:
    source = (
        "first = EASE_FACTORS[0][1]\n"
        "other = faerie_build.REQUIRED[0][1]\n"
        "score = scores[name][0]\n"
        "name, chars, n = split[0]\n"
    )
    assert positional_reads(source) == []


def test_no_rule_reads_a_result_by_place() -> None:
    found = [
        f"{path.name}:{read}"
        for path in sorted(RULES.rglob("*.py"))
        for read in positional_reads(path.read_text(encoding="utf-8"))
    ]
    assert not found, f"read these by name (unpack the row): {found}"
