"""Mutation testing for the rules: make small changes to a rule module's
code, one at a time, run the tests against each, and name every change no
test noticed.

    uv run python tools/mutants.py ars_magica_manager/rules/dice.py ...

A change (a mutant) touches rule logic only: a formula's operator or
number, a threshold, the way a division rounds, a cap, a condition or a
book gate, and the order of a total's stages. It never touches a plain
table's rows (a module-level constant of numbers and words), which the
book tests' cited cases state, nor text, annotations or docstrings.

Each mutant runs the book tests (tests/rules_books) first, those that
import its module ahead of the rest, then the older tests that import the
module, all in the fast tier (`-m "not ui"`), stopping at the first that
catches it. One that only those older tests catch is named, since a book
test is missing there. One that no test catches is a survivor: kill it with a book-cited
test, or list it as harmless, with its reason, in tools/mutants_known.py.
The run fails on a survivor not in that list and on a listed one that no
longer survives, so the list only shrinks.

A mutant is changed in memory as it is imported (tools/mutant_hook.py),
never on disk, so mutants run side by side, as many as a full test run's
workers (tools/runner_turns.py), holding one of the computer's turns.
"""

from __future__ import annotations

import argparse
import ast
import copy
import functools
import io
import os
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from types import CodeType
from typing import Literal

import mutants_known
import pytest
import runner_turns
import tiers

#: The variables that tell tools/mutant_hook.py which change to make.
MODULE_ENV = "MUTANT_MODULE"
SITE_ENV = "MUTANT_SITE"

#: What a change touches, as a person reads it.
Kind = Literal["threshold", "formula", "rounding", "cap", "condition", "order"]
THRESHOLD: Kind = "threshold"
FORMULA: Kind = "formula"
ROUNDING: Kind = "rounding"
CAP: Kind = "cap"
CONDITION: Kind = "condition"
ORDER: Kind = "order"

#: Each comparison and its neighbour: a threshold one step off, or turned.
COMPARISONS: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
}

#: Each arithmetic operator and the one it becomes.
OPERATORS: dict[type[ast.operator], type[ast.operator]] = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.Div,
    ast.Div: ast.Mult,
    ast.Mod: ast.FloorDiv,
    ast.Pow: ast.Mult,
}

#: Each way of rounding (a call by this name) and the math function that
#: rounds the other way in its place.
ROUNDINGS: dict[str, str] = {
    "floor": "ceil",
    "ceil": "floor",
    "trunc": "floor",
    "round": "floor",
    "round_down": "ceil",
    "round_up": "floor",
    "round_toward_zero": "floor",
    "round_nearest": "floor",
    "round_away_from_zero": "trunc",
}

#: The name a mutated module imports math by, for a rounding put in place.
MATH = "_mutant_math"

#: Each cap and the one it becomes.
CAPS = {"min": "max", "max": "min"}

#: Fields that hold no rule logic: a type, a decorator.
_SKIPPED_FIELDS = {"annotation", "returns", "decorator_list", "type_params"}

#: Calls whose second argument is a tuple of types, in no order.
_TYPE_CHECKS = {"isinstance", "issubclass"}


@dataclass(frozen=True)
class Site:
    """One change a run can make: where (the function, `Class.method`, or
    `<module>`), what it touches, the code before and after, and its line."""

    where: str
    kind: Kind
    was: str
    now: str
    line: int

    @property
    def key(self) -> str:
        """How the known list names it: no line, so an edit above it
        doesn't move it."""
        return f"{self.where}: {self.was} -> {self.now}"


#: A change not yet made: its site, and a step that makes it in the tree.
_Change = tuple[Site, Callable[[], None]]


def _shown(node: ast.AST) -> str:
    return ast.unparse(node).replace(f"{MATH}.", "math.")


class _Slot:
    """Where a node sits in its parent, so it can be swapped for another."""

    def __init__(self, parent: ast.AST, field: str, index: int | None) -> None:
        self.parent, self.field, self.index = parent, field, index

    def get(self) -> ast.AST:
        value = getattr(self.parent, self.field)
        return value if self.index is None else value[self.index]

    def put(self, node: ast.AST) -> None:
        if self.index is None:
            setattr(self.parent, self.field, node)
        else:
            getattr(self.parent, self.field)[self.index] = node


def _name(func: ast.expr) -> str:
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else ""


def _truncates(node: ast.Call) -> bool:
    """Whether this `int` call may be dropping a fraction. A whole or text
    literal, a comparison, a floor division or unpacked arguments can't be told
    apart by rounding, or aren't a number."""
    if not (isinstance(node.func, ast.Name) and node.func.id == "int"):
        return False
    value = node.args[0]
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.FloorDiv):
        return False
    if isinstance(value, ast.Constant):
        return isinstance(value.value, float)
    return not isinstance(value, (ast.Compare, ast.Starred))


def _references(node: ast.AST) -> bool:
    """A sequence of two or more functions or names: the order of stages."""
    return (
        isinstance(node, (ast.Tuple, ast.List))
        and len(node.elts) >= 2
        and all(isinstance(e, (ast.Name, ast.Attribute)) for e in node.elts)
    )


def _is_number(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
    )


class _Finder:
    """Walks a module in a fixed order, so the nth change is the same one
    each time the source is read."""

    def __init__(self) -> None:
        self.changes: list[_Change] = []
        self._unordered: set[int] = set()

    def module(self, tree: ast.Module) -> None:
        self._scope(tree.body, "<module>", "")

    def _scope(self, body: list[ast.stmt], where: str, prefix: str) -> None:
        for statement in body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._function(statement, prefix + statement.name)
            elif isinstance(statement, ast.ClassDef):
                name = prefix + statement.name
                self._scope(statement.body, name, f"{name}.")
            elif (
                isinstance(statement, (ast.Assign, ast.AnnAssign))
                and statement.value is not None
                and _references(statement.value)
            ):
                self._order(_Slot(statement, "value", None), where)

    def _function(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef, where: str
    ) -> None:
        args = node.args
        positional = [*args.posonlyargs, *args.args]
        for at in range(len(args.defaults)):
            arg = positional[len(positional) - len(args.defaults) + at].arg
            self._default(_Slot(args, "defaults", at), arg, where)
        for at, default in enumerate(args.kw_defaults):
            if default is not None:
                self._default(
                    _Slot(args, "kw_defaults", at), args.kwonlyargs[at].arg, where
                )
        for at in range(len(node.body)):
            self._visit(_Slot(node, "body", at), where)

    def _default(self, slot: _Slot, arg: str, where: str) -> None:
        value = slot.get()
        if not _is_number(value):
            self._visit(slot, where)
            return
        assert isinstance(value, ast.Constant)
        was, change = _plus_one(value)
        self._add(
            where, FORMULA, f"{arg} = {was!r}", f"{arg} = {was + 1!r}", value, change
        )

    def _children(self, node: ast.AST) -> Iterator[_Slot]:
        for field, value in ast.iter_fields(node):
            if field in _SKIPPED_FIELDS:
                continue
            if isinstance(value, list):
                for at, child in enumerate(value):
                    if isinstance(child, ast.AST):
                        yield _Slot(node, field, at)
            elif isinstance(value, ast.AST):
                yield _Slot(node, field, None)

    def _visit(self, slot: _Slot, where: str) -> None:
        node = slot.get()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._function(node, f"{where}.{node.name}")
            return
        if isinstance(node, (ast.JoinedStr, ast.ClassDef)):
            return
        self._offer(slot, node, where)
        # A statement with a block is too long to name a change by.
        child_alone = isinstance(node, ast.stmt) and hasattr(node, "body")
        for child in self._children(node):
            value = child.get()
            shown = value if child_alone else node
            if _is_number(value):
                self._number(child, shown, where)
            elif isinstance(value, ast.Constant) and isinstance(value.value, bool):
                self._flag(child, shown, where)
            else:
                self._visit(child, where)

    def _offer(self, slot: _Slot, node: ast.AST, where: str) -> None:
        if isinstance(node, ast.Compare):
            for at, op in enumerate(node.ops):
                if (other := COMPARISONS.get(type(op))) is not None:
                    self._replace(
                        slot,
                        where,
                        THRESHOLD,
                        lambda n, at=at, other=other: _set_op(n, at, other),
                    )
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.FloorDiv):
            self._swap(slot, where, ROUNDING, lambda: _ceiling_division(node))
        elif isinstance(node, (ast.BinOp, ast.AugAssign)) and (
            other := OPERATORS.get(type(node.op))
        ):
            self._replace(
                slot, where, FORMULA, lambda n, other=other: _set(n, "op", other())
            )
        elif isinstance(node, ast.Call):
            self._call(slot, node, where)
        elif isinstance(node, ast.BoolOp):
            other = ast.Or if isinstance(node.op, ast.And) else ast.And
            self._replace(
                slot, where, CONDITION, lambda n, other=other: _set(n, "op", other())
            )
            for at, operand in enumerate(node.values):
                if isinstance(operand, (ast.Call, ast.Name, ast.Attribute)):
                    self._negate(_Slot(node, "values", at), where)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Not, ast.USub)):
            kind = CONDITION if isinstance(node.op, ast.Not) else FORMULA
            self._swap(slot, where, kind, lambda: copy.deepcopy(node.operand))
        elif isinstance(node, (ast.If, ast.While, ast.IfExp)):
            self._negate(_Slot(node, "test", None), where)
        elif isinstance(node, ast.comprehension):
            for at in range(len(node.ifs)):
                self._negate(_Slot(node, "ifs", at), where)
        elif isinstance(node, ast.ExceptHandler) and node.type is not None:
            self._unordered.add(id(node.type))
        if _references(node) and id(node) not in self._unordered:
            self._order(slot, where)

    def _call(self, slot: _Slot, node: ast.Call, where: str) -> None:
        name = _name(node.func)
        if name in _TYPE_CHECKS and len(node.args) == 2:
            self._unordered.add(id(node.args[1]))
        alone = len(node.args) == 1 and not node.keywords
        if alone and (way := ROUNDINGS.get(name)) is not None:
            self._round(slot, where, way)
        elif alone and _truncates(node):
            for way in ("floor", "ceil"):
                self._round(slot, where, way)
        elif isinstance(node.func, ast.Name) and (cap := CAPS.get(name)) is not None:
            func = ast.Name(cap, ast.Load())
            self._replace(slot, where, CAP, lambda n, func=func: _set(n, "func", func))

    def _round(self, slot: _Slot, where: str, way: str) -> None:
        func = ast.Attribute(ast.Name(MATH, ast.Load()), way, ast.Load())
        self._replace(slot, where, ROUNDING, lambda n: _set(n, "func", func))

    def _negate(self, slot: _Slot, where: str) -> None:
        test = slot.get()
        if _is_not(test):
            return  # dropping its `not` is already offered as a change
        assert isinstance(test, ast.expr)
        self._swap(
            slot, where, CONDITION, lambda: ast.UnaryOp(ast.Not(), copy.deepcopy(test))
        )

    def _order(self, slot: _Slot, where: str) -> None:
        sequence = slot.get()
        assert isinstance(sequence, (ast.Tuple, ast.List))
        for at in range(len(sequence.elts) - 1):
            self._replace(slot, where, ORDER, lambda n, at=at: _swap_pair(n, at))

    def _number(self, slot: _Slot, parent: ast.AST, where: str) -> None:
        value = slot.get()
        assert isinstance(value, ast.Constant)
        was, change = _plus_one(value)
        self._shown_change(
            where, FORMULA, parent, change, lambda: setattr(value, "value", was)
        )

    def _flag(self, slot: _Slot, parent: ast.AST, where: str) -> None:
        value = slot.get()
        assert isinstance(value, ast.Constant)
        was = value.value

        def change() -> None:
            value.value = not was

        self._shown_change(
            where, CONDITION, parent, change, lambda: setattr(value, "value", was)
        )

    def _shown_change(
        self,
        where: str,
        kind: Kind,
        shown: ast.AST,
        change: Callable[[], None],
        undo: Callable[[], None],
    ) -> None:
        before = _shown(shown)
        change()
        after = _shown(shown)
        undo()
        self._add(where, kind, before, after, shown, change)

    def _replace(
        self, slot: _Slot, where: str, kind: Kind, edit: Callable[[ast.AST], None]
    ) -> None:
        """A change to a copy of the node in `slot`, put in its place."""
        original = slot.get()

        def made() -> ast.AST:
            mutated = copy.deepcopy(original)
            edit(mutated)
            return mutated

        self._swap(slot, where, kind, made)

    def _swap(
        self, slot: _Slot, where: str, kind: Kind, made: Callable[[], ast.AST]
    ) -> None:
        """A change that puts the node `made` in `slot`'s place."""
        original = slot.get()
        mutated = made()

        def change() -> None:
            slot.put(ast.copy_location(mutated, original))

        self._add(where, kind, _shown(original), _shown(mutated), original, change)

    def _add(
        self,
        where: str,
        kind: Kind,
        was: str,
        now: str,
        node: ast.AST,
        change: Callable[[], None],
    ) -> None:
        line = getattr(node, "lineno", 0)
        self.changes.append((Site(where, kind, was, now, line), change))


def _plus_one(value: ast.Constant) -> tuple[int | float, Callable[[], None]]:
    """The number before, and the change that adds one to it."""
    was = value.value
    assert isinstance(was, (int, float))

    def change() -> None:
        value.value = was + 1

    return was, change


def _ceiling_division(node: ast.BinOp) -> ast.expr:
    """`a // b` rounding up: `-(-a // b)`."""
    left = ast.UnaryOp(ast.USub(), copy.deepcopy(node.left))
    floored = ast.BinOp(left, ast.FloorDiv(), copy.deepcopy(node.right))
    return ast.UnaryOp(ast.USub(), floored)


def _set(node: ast.AST, field: str, value: object) -> None:
    setattr(node, field, value)


def _set_op(node: ast.AST, at: int, other: type[ast.cmpop]) -> None:
    assert isinstance(node, ast.Compare)
    node.ops[at] = other()


def _swap_pair(node: ast.AST, at: int) -> None:
    assert isinstance(node, (ast.Tuple, ast.List))
    node.elts[at], node.elts[at + 1] = node.elts[at + 1], node.elts[at]


def _changes(source: str) -> tuple[ast.Module, list[_Change]]:
    tree = ast.parse(source)
    finder = _Finder()
    finder.module(tree)
    return tree, finder.changes


def sites(source: str) -> list[Site]:
    """Every change a run makes to a module with this source, in order."""
    return [site for site, _ in _changes(source)[1]]


def _is_not(node: ast.AST) -> bool:
    return isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not)


def _imports_math(tree: ast.Module) -> None:
    """Import math by MATH, after any `from __future__` import, for a
    rounding put in another's place."""
    at = 0
    while at < len(tree.body) and _is_preamble(tree.body[at]):
        at += 1
    tree.body.insert(at, ast.Import([ast.alias("math", MATH)]))


def _is_preamble(statement: ast.stmt) -> bool:
    """The docstring or a `from __future__` import, which must come first."""
    if isinstance(statement, ast.ImportFrom):
        return statement.module == "__future__"
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def compiled(source: str, index: int, filename: str) -> CodeType:
    """The module's code with change `index` (of `sites`) made."""
    tree, changes = _changes(source)
    changes[index][1]()
    _imports_math(tree)
    return compile(ast.fix_missing_locations(tree), filename, "exec")


#: What one run of the tests did with a mutant.
Verdict = Literal["caught", "missed", "hung"]
CAUGHT: Verdict = "caught"
MISSED: Verdict = "missed"
HUNG: Verdict = "hung"

#: What became of a mutant.
Result = Literal[
    "caught by a book test",
    "caught only by an older test",
    "never finished",
    "survived",
]
BY_BOOK: Result = "caught by a book test"
BY_EXISTING: Result = "caught only by an older test"
TIMED_OUT: Result = "never finished"
SURVIVED: Result = "survived"


class BrokenRun(Exception):
    """pytest could not test at all (a usage error, no tests found): a run
    that counted it as a kill would hide every survivor."""


def verdict(exit_code: int) -> Verdict:
    """What pytest's exit code says the tests did with a mutant. A failure
    catches it, and so does any error setting the tests up, which the
    mutant's import caused (the run checks first that they pass without
    one). Finding no tests at all is no verdict."""
    if exit_code == pytest.ExitCode.OK:
        return MISSED
    if exit_code == pytest.ExitCode.NO_TESTS_COLLECTED:
        raise BrokenRun(f"pytest exited {exit_code}: no tests ran")
    return CAUGHT


def try_mutant(
    run: Callable[[list[str]], Verdict], book: list[str], existing: list[str]
) -> Result:
    """Run the book tests against a mutant, then, if they miss it, the
    older tests of its module."""
    first = run(book)
    if first != MISSED:
        return BY_BOOK if first == CAUGHT else TIMED_OUT
    if not existing:
        return SURVIVED
    second = run(existing)
    if second == MISSED:
        return SURVIVED
    return BY_EXISTING if second == CAUGHT else TIMED_OUT


@dataclass(frozen=True)
class Outcome:
    """A mutant (its module, as `rules/dice.py`, and site) and what became
    of it."""

    module: str
    site: Site
    result: Result

    @property
    def key(self) -> str:
        return f"{self.module}:{self.site.key}"


@dataclass(frozen=True)
class Judged:
    """A run's verdict: the survivors not on the known list, the listed
    ones that no longer survive, those only an older test caught, and
    those whose tests hung (a hang counts as caught)."""

    unexplained: list[str]
    stale: list[str]
    missing_book_tests: list[str]
    never_finished: list[str]

    @property
    def passed(self) -> bool:
        return not self.unexplained and not self.stale


def judge(
    outcomes: list[Outcome], known: dict[str, tuple[int, str]], modules: list[str]
) -> Judged:
    """Hold the survivors against the known list (`module:site` -> how many
    and why each is harmless), for the modules in this run."""
    survivors = Counter(o.key for o in outcomes if o.result == SURVIVED)
    unexplained = sorted(
        key for key, count in survivors.items() if count > known.get(key, (0, ""))[0]
    )
    stale = sorted(
        key
        for key, (count, _) in known.items()
        if key.partition(":")[0] in modules and survivors[key] < count
    )
    missing = sorted(o.key for o in outcomes if o.result == BY_EXISTING)
    hung = sorted(
        f"{o.key} (line {o.site.line})" for o in outcomes if o.result == TIMED_OUT
    )
    return Judged(unexplained, stale, missing, hung)


ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "ars_magica_manager"
TESTS = ROOT / "tests"
#: The book tests: the cited cases each family's rules are held to.
BOOK_TESTS = TESTS / "rules_books"


def module_name(path: str) -> str:
    """`ars_magica_manager/rules/dice.py` -> `ars_magica_manager.rules.dice`."""
    return ".".join(Path(path).with_suffix("").parts)


def _imports(tree: ast.Module, name: str) -> bool:
    parent, _, last = name.rpartition(".")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name == name for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            if node.module == name:
                return True
            if node.module == parent and any(a.name == last for a in node.names):
                return True
    return False


@functools.cache
def _parsed(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _importing(name: str, path: Path) -> bool:
    return _imports(_parsed(path), name)


def book_tests(name: str, books: Path) -> list[Path]:
    """Every book test file, those that import module `name` first: a run
    stops at its first failure. The rest may reach it through another."""
    found = sorted(books.rglob("test_*.py"), key=lambda p: (not _importing(name, p), p))
    if not found:
        raise BrokenRun(f"no book tests in {books}")
    return found


def older_tests(name: str, tests: Path) -> list[Path]:
    """The fast test files outside the book tests that import module `name`
    (a run leaves screen tests out)."""
    return [
        path
        for path in sorted(tests.glob("test_*.py"))
        if not tiers.is_screen_test_file(path) and _importing(name, path)
    ]


#: A family's run may take this long (minutes) before it stops, saying so.
LIMIT_MINUTES = 15
#: A mutant's test run may take this many times the run without one, and
#: this many seconds more, before it counts as never finishing.
HANG_TIMES = 4
HANG_SECONDS = 30
#: How often a run waiting for another's test-runner turn looks again
#: (seconds); the wait doesn't count against LIMIT_MINUTES.
TURN_EVERY = 5.0


def _pytest(tests: list[str], env: dict[str, str], timeout: float) -> Verdict:
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-x",
        "--no-header",
        "-p",
        "no:cacheprovider",
        "-p",
        "no:xdist",
        "-p",
        "mutant_hook",
        "-m",
        "not ui",
        *tests,
    ]
    try:
        done = subprocess.run(
            command,
            cwd=ROOT,
            env=env,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return HUNG
    return verdict(done.returncode)


def _env(module: str = "", index: int | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in (MODULE_ENV, SITE_ENV)}
    env["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(ROOT / "tools"), str(ROOT), env.get("PYTHONPATH", "")])
    )
    if index is not None:
        env[MODULE_ENV], env[SITE_ENV] = module, str(index)
    return env


@dataclass(frozen=True)
class _Module:
    package_path: str
    name: str
    sites: list[Site]
    book: list[str]
    older: list[str]


def _relative(paths: list[Path]) -> list[str]:
    return [p.relative_to(ROOT).as_posix() for p in paths]


def _module(given: str) -> _Module:
    path = (ROOT / given).resolve()
    rel = path.relative_to(ROOT).as_posix()
    name = module_name(rel)
    return _Module(
        path.relative_to(PACKAGE).as_posix(),
        name,
        sites(path.read_text(encoding="utf-8")),
        _relative(book_tests(name, BOOK_TESTS)),
        _relative(older_tests(name, TESTS)),
    )


def _baseline(book: list[str], modules: list[_Module], minutes: float) -> float:
    """The tests' time with no mutant; they must pass, or no mutant's
    result would mean anything."""
    started = time.monotonic()
    older = sorted({test for module in modules for test in module.older})
    for tests in (book, older):
        if tests and _pytest(tests, _env(), timeout=minutes * 60) != MISSED:
            raise BrokenRun(f"the tests fail with no mutant: {' '.join(tests[:3])}...")
    return time.monotonic() - started


def _say_outcomes(outcomes: list[Outcome], judged: Judged, took: float) -> None:
    counts = Counter(o.result for o in outcomes)
    print(f"mutants  {len(outcomes)} made in {took / 60:.1f} min")
    for result in (BY_BOOK, TIMED_OUT, BY_EXISTING, SURVIVED):
        print(f"  {counts[result]:4}  {result}")
    for key in judged.missing_book_tests:
        print(f"  a book test is missing for  {key}")
    for key in judged.never_finished:
        print(f"  never finished  {key}")
    for key in judged.unexplained:
        print(f"✘ survived, not on the known list  {key}")
    for key in judged.stale:
        print(f"✘ no longer survives: take it off tools/mutants_known.py  {key}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("modules", nargs="+", help="rule modules, as paths")
    parser.add_argument("--minutes", type=float, default=LIMIT_MINUTES)
    args = parser.parse_args(argv)
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    modules = [_module(given) for given in args.modules]
    what = "mutants " + " ".join(m.package_path for m in modules)
    with runner_turns.turn(what, every=TURN_EVERY):
        started = time.monotonic()
        deadline = started + args.minutes * 60
        alone = _baseline(modules[0].book, modules, args.minutes)
        timeout = alone * HANG_TIMES + HANG_SECONDS

        def one(module: _Module, index: int) -> Outcome | None:
            if time.monotonic() > deadline:
                return None
            env = _env(module.name, index)
            result = try_mutant(
                lambda tests: _pytest(tests, env, timeout), module.book, module.older
            )
            return Outcome(module.package_path, module.sites[index], result)

        work = [(m, i) for m in modules for i in range(len(m.sites))]
        print(f"mutants  {len(work)} to try on {runner_turns.FULL_WORKERS} workers")
        with ThreadPoolExecutor(runner_turns.FULL_WORKERS) as pool:
            made = list(pool.map(lambda job: one(*job), work))
        took = time.monotonic() - started
    outcomes = [o for o in made if o is not None]
    tried = Counter(o.module for o in outcomes)
    finished = [
        m.package_path for m in modules if tried[m.package_path] == len(m.sites)
    ]
    judged = judge(outcomes, mutants_known.KNOWN, finished)
    _say_outcomes(outcomes, judged, took)
    if len(outcomes) < len(work):
        print(
            f"✘ stopped at the {args.minutes:g} min limit: {len(work) - len(outcomes)} not tried"
        )
        return 1
    return 0 if judged.passed else 1


if __name__ == "__main__":
    sys.exit(main())
