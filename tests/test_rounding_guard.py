"""Rounding lives in one place. The Definitive Edition rounds down unless a
rule says otherwise (DE p. 6), and `rules.rounding` names each way a rule
can round, so no rule in `rules/` rounds a number by hand: no `int()` (which
truncates toward zero, wrong for -0.5), `math.floor`, `math.ceil`,
`math.trunc`, `round(` or `-(-x // n)`. The sites left are listed below,
each with why it stays; that list only shrinks."""

from __future__ import annotations

import ast
import functools
from collections import Counter
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "ars_magica_manager"
RULES = PACKAGE / "rules"
ROUNDING = RULES / "rounding.py"
MATH_CALLS = {"floor", "ceil", "trunc"}


def _call_name(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else ""


def _parses_text(node: ast.Call) -> bool:
    """An `int()` that reads a typed number rather than rounding one: given
    a base, or a string's method, a `str()` or a string literal."""
    if len(node.args) == 2 or any(k.arg == "base" for k in node.keywords):
        return True
    if len(node.args) != 1:
        return False
    arg = node.args[0]
    if isinstance(arg, ast.Constant):
        return isinstance(arg.value, str)
    if isinstance(arg, ast.Call):
        name = _call_name(arg)
        return name in {"str", "strip", "group", "removeprefix", "removesuffix"}
    return False


def _negated_floor_division(node: ast.AST) -> bool:
    """`-(-x // n)`: a ceiling by hand."""
    return (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub)
        and isinstance(node.operand, ast.BinOp)
        and isinstance(node.operand.op, ast.FloorDiv)
        and isinstance(node.operand.left, ast.UnaryOp)
        and isinstance(node.operand.left.op, ast.USub)
    )


def _math_names(tree: ast.AST) -> tuple[set[str], dict[str, str]]:
    """The names `math` goes by, and each name a floor, ceil or trunc was
    imported as."""
    modules, functions = {"math"}, {name: name for name in MATH_CALLS}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {a.asname or a.name for a in node.names if a.name == "math"}
        elif isinstance(node, ast.ImportFrom) and node.module == "math":
            functions |= {
                a.asname or a.name: a.name for a in node.names if a.name in MATH_CALLS
            }
    return modules, functions


def _rounding_here(
    node: ast.AST, modules: set[str], functions: dict[str, str]
) -> str | None:
    """What a node rounds with by hand, or None."""
    if _negated_floor_division(node):
        return "-(-x // n)"
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    if isinstance(func, ast.Name):
        if func.id == "int" and not _parses_text(node):
            return "int"
        if func.id == "round":
            return "round"
        return functions.get(func.id)
    if (
        isinstance(func, ast.Attribute)
        and func.attr in MATH_CALLS
        and isinstance(func.value, ast.Name)
        and func.value.id in modules
    ):
        return func.attr
    return None


def rounding_sites(source: str) -> list[tuple[int, str, str]]:
    """The hand-rounding in a module's source: (line, enclosing function,
    what rounds), one for each."""
    tree = ast.parse(source)
    modules, functions = _math_names(tree)
    found: list[tuple[int, str, str]] = []

    def visit(node: ast.AST, where: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            where = node.name
        what = _rounding_here(node, modules, functions)
        if what is not None and isinstance(node, ast.expr):
            found.append((node.lineno, where, what))
        for child in ast.iter_child_nodes(node):
            visit(child, where)

    visit(tree, "<module>")
    return sorted(found)


SAMPLE = """
import math
from math import ceil

def halved(total):
    return int(total / 2)

def up(total):
    return math.ceil(total) + ceil(total / 3) + -(-total // 2)

def near(total):
    return round(total) + math.floor(total) + math.trunc(total)

def typed(text, params):
    return int(text.strip()) + int("4") + int(str(params)) + int(text, 16)

def fine(total):
    return total // 2 + abs(total) + rounding.round_down(total)
"""


def test_the_finder_names_each_hand_rounding_and_its_function():
    assert [(where, what) for _, where, what in rounding_sites(SAMPLE)] == [
        ("halved", "int"),
        ("up", "-(-x // n)"),
        ("up", "ceil"),
        ("up", "ceil"),
        ("near", "floor"),
        ("near", "round"),
        ("near", "trunc"),
    ]


HIDDEN = """
import math as m
from math import floor as down

def outer(x):
    if x:
        def inner(y):
            return int(y / 2)
        return inner(x)
    return m.floor(x) + down(x) + int(x=x / 2)
"""


def test_a_renamed_math_or_a_function_under_an_if_is_still_found():
    assert [(where, what) for _, where, what in rounding_sites(HIDDEN)] == [
        ("inner", "int"),
        ("outer", "floor"),
        ("outer", "floor"),
        ("outer", "int"),
    ]


def test_reading_typed_text_and_floor_division_are_not_hand_rounding():
    assert not [s for s in rounding_sites(SAMPLE) if s[1] in ("typed", "fine")]


@functools.cache
def _package_sites() -> Counter[str]:
    sites: Counter[str] = Counter()
    for path in sorted(RULES.rglob("*.py")):
        if path == ROUNDING:
            continue
        rel = path.relative_to(PACKAGE).as_posix()
        for _, where, what in rounding_sites(path.read_text(encoding="utf-8")):
            sites[f"{rel}:{where}:{what}"] += 1
    return sites


#: Why an `int()` the finder sees is no rounding.
YES_NO = "counts a yes or no as 1 or 0"
TEXT = "reads a whole number typed as text"
COST = "a Virtue or Flaw's catalog cost, whole Build Points"
TERM = "shows one line's amount as a term: the total rounds once, as a whole"

#: The `int()` calls left in `rules/`, each with how many times and why it
#: is no rounding. A site gone from the code goes from here too.
KNOWN: dict[str, tuple[int, str]] = {
    "rules/activities.py:problems:int": (1, TEXT),
    "rules/aging.py:quick_since:int": (1, TEXT),
    "rules/aura_change.py:roll_table:int": (1, YES_NO),
    "rules/aura_change.py:tethers:int": (1, TEXT),
    "rules/aura_kinds.py:parse_tints:int": (1, TEXT),
    "rules/bjornaer.py:_attack_skill:int": (1, YES_NO),
    "rules/body.py:incapacitating_count:int": (1, YES_NO),
    "rules/certamen.py:initiative_terms:int": (1, TERM),
    "rules/certamen.py:total_terms:int": (1, TERM),
    "rules/combat.py:combat_totals:int": (1, YES_NO),
    "rules/confidence.py:_to_new:int": (1, "the score's sign as 1 or -1"),
    "rules/creation_packages.py:parse:int": (2, TEXT),
    "rules/creation_virtues.py:foe_art_benefit:int": (1, COST),
    "rules/creation_virtues.py:house_benefit:int": (1, COST),
    "rules/creation_virtues.py:royal_benefit:int": (1, COST),
    "rules/creation_virtues.py:tally:int": (4, COST),
    "rules/creation_virtues.py:tradition_benefit:int": (1, COST),
    "rules/debate.py:record:int": (1, YES_NO),
    "rules/derived.py:primitive_burden:int": (2, YES_NO),
    "rules/disease.py:_recovery_botch_dice:int": (1, YES_NO),
    "rules/enchant_seasons.py:attune:int": (2, TEXT),
    "rules/enchantment.py:uses_left_today:int": (1, TEXT),
    "rules/fatigue.py:rest:int": (1, YES_NO),
    "rules/fight.py:_terms:int": (1, TERM),
    "rules/harm.py:_whole:int": (1, "a form's whole-number field"),
    "rules/hedge_casting.py:group_bonus:int": (1, TEXT),
    "rules/hedge_casting.py:most_helpers:int": (1, TEXT),
    "rules/hunting.py:chase:int": (2, YES_NO),
    "rules/hunting.py:fatigue_penalties:int": (1, TEXT),
    "rules/journeys.py:_miles:int": (1, "asks whether the miles are whole"),
    "rules/magic_build.py:warping_gains:int": (1, YES_NO),
    "rules/realm_warping.py:vituperation_award_due:int": (1, YES_NO),
    "rules/season_work/arithmetic.py:_rework_days:int": (1, TEXT),
    "rules/season_work/arithmetic.py:_size:int": (2, TEXT),
    "rules/tme_books.py:device_books_a_day:int": (1, TEXT),
    "rules/transylvania.py:balance:int": (1, COST),
    "rules/warping.py:aura_points:int": (
        1,
        "the table's whole points (a half point is every second year, above)",
    ),
    "rules/warping.py:in_twilight:int": (1, TEXT),
    "rules/xp.py:score_from_xp:int": (
        1,
        "the // has floored already, int() only makes a float total a whole"
        " number (xp sits below rules.rounding)",
    ),
}


def test_each_site_left_has_its_reason():
    assert all(reason for _, reason in KNOWN.values())


def test_no_rule_rounds_by_hand_beyond_the_known_sites():
    sites = _package_sites()
    new = {k: n for k, n in sites.items() if n > KNOWN.get(k, (0, ""))[0]}
    assert not new, (
        "Round through rules.rounding (round_down by default, DE p. 6), or "
        f"take a whole total from rules.effects: {sorted(new)}"
    )


def test_the_known_list_only_shrinks():
    sites = _package_sites()
    stale = {k: n for k, (n, _) in KNOWN.items() if sites.get(k, 0) < n}
    assert not stale, f"These sites are gone: lower or drop them in KNOWN: {stale}"


def test_the_rounding_module_is_real():
    assert ROUNDING.exists()
