"""A hedge casting's botch dice are never counted without the caster
: Cautious Sorcerer, Careless Sorcerer, Weird Magic and a
Mastered Rune all depend on them."""

import ast
import inspect
from pathlib import Path

from ars_magica_manager.rules import hedge_casting

PACKAGE = Path(hedge_casting.__file__).resolve().parents[1]


def test_the_caster_is_a_required_argument():
    parameter = inspect.signature(hedge_casting.botch_dice).parameters["character"]
    assert parameter.default is inspect.Parameter.empty


def test_every_caller_in_the_package_passes_the_caster():
    missing: list[str] = []
    seen = 0
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "botch_dice"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in {"hc", "hedge_casting"}
            ):
                continue
            seen += 1
            if "character" not in {k.arg for k in node.keywords}:
                missing.append(f"{path.relative_to(PACKAGE)}:{node.lineno}")
    assert seen >= 3, "the scan found no hedge botch-dice calls"
    assert not missing, f"botch_dice called without the caster: {missing}"
