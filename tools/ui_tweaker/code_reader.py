"""Where the desktop's code takes the shared scale (`tokens`): which files use
each value, which keep a copy of one from when they were loaded, and which
have the same number typed in.

Read from the source, as a copy is a plain number once it is made: only the
code says which value it was, or what was worked out from it.
"""

from __future__ import annotations

import ast
import inspect
import re
import sys
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib.util import resolve_name
from pathlib import Path
from types import CodeType, FunctionType, ModuleType
from typing import Literal, override

import armarius.gui
from armarius.gui.style import tokens

_ROOT = Path(armarius.gui.__file__).parent
_PACKAGE = armarius.gui.__name__
_TOKENS = tokens.__name__
_NONE: frozenset[str] = frozenset()
#: What `tokens.SPACING` lists.
_STEPS = frozenset({"XS", "S", "M", "L", "XL"})

type Kind = Literal["type", "space", "width"]

#: What takes a number of each kind, in a call and in a style sheet.
_TYPED_IN: Mapping[Kind, tuple[str, ...]] = {
    "type": ("serif", "heading", "title", "setPointSizeF"),
    "space": (
        "setSpacing",
        "setHorizontalSpacing",
        "setVerticalSpacing",
        "setContentsMargins",
        "addSpacing",
    ),
    "width": ("resize", "setFixedWidth", "setMinimumWidth"),
}
_STYLED: Mapping[Kind, re.Pattern[str]] = {
    "type": re.compile(r"\bfont-size\s*:([^;}]*)"),
    "space": re.compile(r"\b(?:padding|margin)(?:-\w+)?\s*:([^;}]*)"),
    "width": re.compile(r"(?<![\w-])(?:min-|max-)?width\s*:([^;}]*)"),
}
_LENGTH = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(px|pt)\b")


@dataclass(frozen=True, slots=True)
class Copy(ABC):
    """Something a module worked out from the scale when it was loaded."""

    module: str

    @abstractmethod
    def renew(self, module: ModuleType) -> None:
        """Work it out again in `module`, from the scale as it is now."""


@dataclass(frozen=True, slots=True)
class _Imported(Copy):
    name: str
    source: str
    of: str

    @override
    def renew(self, module: ModuleType) -> None:
        setattr(module, self.name, getattr(sys.modules[self.source], self.of))


@dataclass(frozen=True, slots=True)
class _Set(Copy):
    """Names given a value by a statement of the module, or of a class in it."""

    holder: tuple[str, ...]
    names: tuple[str, ...]
    code: CodeType

    @override
    def renew(self, module: ModuleType) -> None:
        holder = _within(module, self.holder)
        scope = dict(vars(holder))
        exec(self.code, vars(module), scope)  # noqa: S102 - the app's own source
        for name in self.names:
            setattr(holder, name, scope[name])


@dataclass(frozen=True, slots=True)
class _Default(Copy):
    """What a function takes for something it isn't given."""

    holder: tuple[str, ...]
    function: str
    #: Its place among the function's positional defaults, or its name.
    at: int | str
    code: CodeType

    @override
    def renew(self, module: ModuleType) -> None:
        holder = _within(module, self.holder)
        function = inspect.unwrap(getattr(holder, self.function))
        function = getattr(function, "__func__", function)
        assert isinstance(function, FunctionType)
        value = eval(self.code, vars(module), dict(vars(holder)))
        if isinstance(self.at, str):
            given_by_name = dict(function.__kwdefaults__ or {})
            function.__kwdefaults__ = {**given_by_name, self.at: value}
        else:
            given = list(function.__defaults__ or ())
            given[self.at] = value
            function.__defaults__ = tuple(given)


def _within(module: ModuleType, path: Sequence[str]) -> ModuleType | type:
    found: ModuleType | type = module
    for name in path:
        found = getattr(found, name)
    return found


@dataclass(frozen=True, slots=True)
class Code:
    #: In the order they were made, so each is made again from what is new.
    copies: tuple[Copy, ...]
    #: The files that use each value, by name in order.
    users: Mapping[str, tuple[str, ...]]
    #: The files with each number typed in where a value of that kind goes.
    typed_in: Mapping[tuple[Kind, float], tuple[str, ...]]


@dataclass(slots=True)
class _File:
    module: str
    package: str
    tree: ast.Module
    #: Which shared values each name of the module's own is worked out from.
    holds: dict[str, frozenset[str]] = field(default_factory=dict[str, frozenset[str]])
    #: The names that stand for a module.
    modules: dict[str, str] = field(default_factory=dict[str, str])


class _Reader:
    def __init__(self, shared: frozenset[str]) -> None:
        self._shared = shared
        self._files = {file.module: file for file in _files()}
        self._read: set[str] = set()
        self.copies: list[Copy] = []

    def read(self) -> Code:
        for module in self._files:
            self._read_module(module)
        users: dict[str, list[str]] = {name: [] for name in self._shared}
        typed_in: dict[tuple[Kind, float], set[str]] = {}
        for file in self._files.values():
            if file.module == _TOKENS:
                continue
            words = _words(file)
            for name in self._used(file):
                users[name].append(words)
            for number in _numbers(file.tree):
                typed_in.setdefault(number, set()).add(words)
        return Code(
            tuple(self.copies),
            {name: tuple(sorted(files)) for name, files in users.items()},
            {number: tuple(sorted(files)) for number, files in typed_in.items()},
        )

    def _read_module(self, module: str) -> None:
        """Read what `module` runs as it is loaded, once what it imports has
        been."""
        if module in self._read:
            return
        self._read.add(module)
        file = self._files[module]
        for statement in _run_on_load(file.tree.body):
            if isinstance(statement, ast.ImportFrom):
                self._import(file, statement, loading=True)
            else:
                self._take(file, statement, ())
        if module == _TOKENS:
            file.holds["SPACING"] = _STEPS

    def _import(self, file: _File, statement: ast.ImportFrom, *, loading: bool) -> None:
        relative = "." * statement.level + (statement.module or "")
        source = resolve_name(relative, file.package)
        if loading and source in self._files:
            self._read_module(source)
        for each in statement.names:
            name = each.asname or each.name
            if (whole := f"{source}.{each.name}") in self._files:
                if loading:
                    self._read_module(whole)
                file.modules[name] = whole
            elif source in self._files:
                held = self._files[source].holds.get(each.name, _NONE)
                file.holds[name] = held
                if held and loading:
                    self.copies.append(_Imported(file.module, name, source, each.name))

    def _take(self, file: _File, statement: ast.stmt, holder: tuple[str, ...]) -> None:
        """Note what `statement`, run in `holder`, copies."""
        if isinstance(statement, ast.ClassDef):
            for inner in _run_on_load(statement.body):
                self._take(file, inner, (*holder, statement.name))
        elif isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef):
            self._take_defaults(file, statement, holder)
        elif isinstance(statement, ast.Assign | ast.AnnAssign) and statement.value:
            self._take_names(file, statement, statement.value, holder)

    def _take_names(
        self,
        file: _File,
        statement: ast.Assign | ast.AnnAssign,
        value: ast.expr,
        holder: tuple[str, ...],
    ) -> None:
        targets: list[ast.expr] = (
            statement.targets
            if isinstance(statement, ast.Assign)
            else [statement.target]
        )
        held = {
            name: self._holds(file, part)
            for target in targets
            for name, part in _pairs(target, value)
        }
        if not holder:
            file.holds.update(held)
        if file.module == _TOKENS:
            # Each is a value to itself, whatever it is first worked out from.
            file.holds.update({n: frozenset({n}) for n in held if n in self._shared})
        if names := tuple(name for name, shared in held.items() if shared):
            # Without its annotation, which running it would note again.
            again = ast.Assign(targets, value)
            body = ast.Module([ast.copy_location(again, statement)], [])
            code = compile(body, file.module, "exec")
            self.copies.append(_Set(file.module, holder, names, code))

    def _take_defaults(
        self,
        file: _File,
        function: ast.FunctionDef | ast.AsyncFunctionDef,
        holder: tuple[str, ...],
    ) -> None:
        given = function.args
        by_name = zip(given.kwonlyargs, given.kw_defaults, strict=True)
        defaults: list[tuple[int | str, ast.expr | None]] = [
            *enumerate(given.defaults),
            *((each.arg, default) for each, default in by_name),
        ]
        for at, default in defaults:
            if default is not None and self._holds(file, default):
                code = compile(ast.Expression(default), file.module, "eval")
                self.copies.append(
                    _Default(file.module, holder, function.name, at, code)
                )

    def _holds(self, file: _File, tree: ast.AST) -> frozenset[str]:
        """The shared values that running `tree` reads."""
        found: set[str] = set()
        for node in _run_now(tree):
            found |= self._named(file, node)
        return frozenset(found)

    def _named(self, file: _File, node: ast.AST) -> frozenset[str]:
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            return file.holds.get(node.id, _NONE)
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and (source := file.modules.get(node.value.id))
        ):
            return self._files[source].holds.get(node.attr, _NONE)
        return _NONE

    def _used(self, file: _File) -> set[str]:
        """The shared values named anywhere in `file`, what its functions
        import for themselves included."""
        nodes = list(ast.walk(file.tree))
        for node in nodes:
            if isinstance(node, ast.ImportFrom):
                self._import(file, node, loading=False)
        return {name for node in nodes for name in self._named(file, node)}


def _files() -> Iterator[_File]:
    for path in sorted(_ROOT.rglob("*.py")):
        parts = path.relative_to(_ROOT).with_suffix("").parts
        is_package = parts[-1] == "__init__"
        module = ".".join((_PACKAGE, *(parts[:-1] if is_package else parts)))
        package = module if is_package else module.rpartition(".")[0]
        yield _File(module, package, ast.parse(path.read_text(encoding="utf-8")))


def _run_on_load(body: Sequence[ast.stmt]) -> Iterator[ast.stmt]:
    """The statements of `body` that are run, those in a branch included."""
    for statement in body:
        if isinstance(statement, ast.If):
            if "TYPE_CHECKING" not in ast.unparse(statement.test):
                yield from _run_on_load((*statement.body, *statement.orelse))
        elif isinstance(statement, ast.Try):
            yield from _run_on_load(statement.body)
        else:
            yield statement


def _run_now(tree: ast.AST) -> Iterator[ast.AST]:
    """`tree` and what is in it, but for the body of a lambda: that is run
    later, and reads the scale as it is then."""
    yield tree
    inside = [tree.args] if isinstance(tree, ast.Lambda) else ast.iter_child_nodes(tree)
    for node in inside:
        yield from _run_now(node)


def _pairs(target: ast.expr, value: ast.expr) -> Iterator[tuple[str, ast.expr]]:
    """Each name `target` gives a value to, and the part of `value` it is given."""
    if isinstance(target, ast.Name):
        yield target.id, value
    elif isinstance(target, ast.Tuple):
        parts = value.elts if isinstance(value, ast.Tuple) else []
        level = len(parts) == len(target.elts)
        for at, each in enumerate(target.elts):
            yield from _pairs(each, parts[at] if level else value)


def _numbers(tree: ast.Module) -> Iterator[tuple[Kind, float]]:
    """Each number typed in where a shared value could go, and the kind."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield from _styled(node.value)
        elif isinstance(node, ast.JoinedStr):
            # Whole, as a rule's name and its number may be in two pieces.
            yield from _styled("".join(map(_piece, node.values)))
        else:
            for kind, given in _given(node):
                if (
                    isinstance(given, ast.Constant)
                    and isinstance(given.value, int | float)
                    and not isinstance(given.value, bool)
                ):
                    yield kind, given.value


def _given(node: ast.AST) -> Iterator[tuple[Kind, ast.expr | None]]:
    """What `node` gives where a shared value could go, and the kind."""
    if isinstance(node, ast.Call):
        called = node.func
        name = called.attr if isinstance(called, ast.Attribute) else None
        name = called.id if isinstance(called, ast.Name) else name
        for kind, calls in _TYPED_IN.items():
            if name in calls:
                # The second number `resize` is given is a height.
                for given in node.args[: 1 if kind == "width" else None]:
                    yield kind, given
    elif isinstance(node, ast.keyword) and node.arg == "spacing":
        yield "space", node.value
    elif isinstance(node, ast.arguments):
        placed = [*node.posonlyargs, *node.args]
        by_place = zip(reversed(placed), reversed(node.defaults), strict=False)
        by_name = zip(node.kwonlyargs, node.kw_defaults, strict=True)
        for each, default in (*by_place, *by_name):
            if each.arg == "spacing":
                yield "space", default


def _piece(part: ast.expr) -> str:
    """`part` of an f-string: its words, or a letter for a value put in,
    which no number is read next to."""
    return str(part.value) if isinstance(part, ast.Constant) else "x"


def _styled(words: str) -> Iterator[tuple[Kind, float]]:
    """The numbers in what `words` has of a style sheet, and the kind."""
    for kind, rule in _STYLED.items():
        for found in rule.finditer(words):
            for number, unit in _LENGTH.findall(found[1]):
                if (unit == "pt") == (kind == "type"):
                    yield kind, float(number)


def _words(file: _File) -> str:
    """`file`'s name, as the panel says it."""
    return file.module.rpartition(".")[2].replace("_", " ").capitalize()


@cache
def read_code(shared: frozenset[str]) -> Code:
    """The desktop's code, read for the values of `tokens` called `shared`."""
    return _Reader(shared).read()
