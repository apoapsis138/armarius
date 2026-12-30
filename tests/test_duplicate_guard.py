"""No function body or module constant is written twice in `armarius/`.

A body of three or more statements is a copy of another that differs only in
its docstring and the names of its arguments and locals. A constant is a copy
when two modules give one name the same value, type aliases included. A value
reading `__file__` belongs to its folder, one reading `__name__` to its module.

`tests/duplicates.json` lists no copy: one found there or in the code fails,
but for those `KEPT` names.
"""

from __future__ import annotations

import ast
import copy
import json
from collections import defaultdict
from collections.abc import Iterable, Iterator
from pathlib import Path

from ast_kit import (
    REPO,
    module_name,
    parsed,
    resolve_import_from,
    tracked_python_files,
    walk_scopes,
)
from test_import_contracts import QUARANTINED

LIST_FILE = Path(__file__).resolve().parent / "duplicates.json"
_TITLES = "armarius/gui/style/titles.py"
#: Copies kept on purpose, and why.
KEPT = {
    frozenset({f"{_TITLES}::EndLine.set_cut", f"{_TITLES}::GiltName.set_cut"}): (
        "two three-line methods read better than a helper for two label classes"
    ),
}

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)

#: Groups of places, "path::name", that hold one definition.
type Groups = set[frozenset[str]]


def _top_level(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    for node in body:
        match node:
            case ast.If():
                yield from _top_level(node.body + node.orelse)
            case ast.Try() | ast.TryStar():
                handled = [line for one in node.handlers for line in one.body]
                yield from _top_level(
                    node.body + handled + node.orelse + node.finalbody
                )
            case _:
                yield node


def _constants(tree: ast.Module) -> Iterator[tuple[str, ast.expr, str]]:
    """`(name, value, part)` of each module-level assignment and type alias,
    where `part` says which part of an unpacked value the name takes."""
    for node in _top_level(tree.body):
        match node:
            case ast.Assign(targets=targets, value=value):
                pairs = [(target, value) for target in targets]
            case ast.AnnAssign(target=target, value=ast.expr() as value):
                pairs = [(target, value)]
            case ast.TypeAlias(name=target, value=value):
                pairs = [(target, value)]
            case _:
                continue
        for target, value in pairs:
            match target, value:
                case ast.Name(), _:
                    yield target.id, value, ""
                case ast.Tuple(elts=names), ast.Tuple(elts=values) if len(names) == len(
                    values
                ):
                    for name, one in zip(names, values, strict=True):
                        if isinstance(name, ast.Name):
                            yield name.id, one, ""
                case ast.Tuple(elts=names), _:
                    for index, name in enumerate(names):
                        if isinstance(name, ast.Name):
                            yield name.id, value, f"[{index}]"
                case _:
                    pass


def _imports(
    body: list[ast.stmt], nodes: Iterable[ast.AST], module: str, *, is_package: bool
) -> dict[str, str]:
    """What each name imported by `nodes` of `body` stands for."""
    scope_of = ast.Module(body=body, type_ignores=[])
    _, scope = next(walk_scopes(scope_of, module=module, is_package=is_package))
    found: dict[str, str] = {}
    for node in nodes:
        if isinstance(node, ast.Import | ast.ImportFrom):
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                if targets := scope.resolve_names(ast.Name(id=local)):
                    found[local] = min(targets)
    return found


def _meanings(files: dict[str, ast.Module]) -> dict[str, dict[str, str]]:
    """For each file, what each module-level name stands for, so that one name
    for two things differs and a re-export is the thing it passes on."""
    found: dict[str, dict[str, str]] = {}
    passed_on: dict[str, str] = {}
    for path, tree in files.items():
        module = module_name(REPO / path)
        nodes = list(_top_level(tree.body))
        imported = _imports(
            tree.body, nodes, module, is_package=path.endswith("__init__.py")
        )
        own = [name for name, _, _ in _constants(tree)] + [
            node.name for node in nodes if isinstance(node, (*_FUNCTIONS, ast.ClassDef))
        ]
        found[path] = imported | {name: f"{module}.{name}" for name in own}
        passed_on |= {
            f"{module}.{name}": to for name, to in imported.items() if name not in own
        }
    for names in found.values():
        for name, target in names.items():
            seen: set[str] = set()
            while target in passed_on and target not in seen:
                seen.add(target)
                target = passed_on[target]
            names[name] = target
    return found


def _spelled_out(value: ast.expr, meanings: dict[str, str]) -> str:
    value = copy.deepcopy(value)
    for node in ast.walk(value):
        if isinstance(node, ast.Name):
            node.id = meanings.get(node.id, node.id)
    return ast.dump(value)


def _own(function: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[ast.AST]:
    """The nodes of `function`'s own scope, not those of functions inside it."""
    stack: list[ast.AST] = list(function.body)
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, _FUNCTIONS):
            stack.extend(ast.iter_child_nodes(node))


def _locals(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    """Argument and local names of `function`, in the order first met."""
    names: list[str] = []
    outer = {
        name
        for node in _own(function)
        if isinstance(node, ast.Nonlocal)
        for name in node.names
    }
    for node in ast.walk(function):
        match node:
            case ast.Global():
                outer.update(node.names)
            case ast.arg(arg=name):
                names.append(name)
            case ast.Name(id=name, ctx=ast.Store() | ast.Del()):
                names.append(name)
            case (
                ast.FunctionDef(name=name)
                | ast.AsyncFunctionDef(name=name)
                | ast.ClassDef(name=name)
            ) if node is not function:
                names.append(name)
            case (
                ast.ExceptHandler(name=str(name))
                | ast.MatchAs(name=str(name))
                | ast.MatchStar(name=str(name))
                | ast.MatchMapping(rest=str(name))
            ):
                names.append(name)
            case _:
                pass
    return [name for name in dict.fromkeys(names) if name not in outer]


def _body_key(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    meanings: dict[str, str],
    module: str,
    *,
    is_package: bool,
) -> str | None:
    """The body with its locals numbered and its other names spelled out, or
    None for one too short to be a copy."""
    body = function.body
    if ast.get_docstring(function) is not None:
        body = body[1:]
    if len(body) < 3:
        return None
    numbered = {name: f"_{index}" for index, name in enumerate(_locals(function))}

    def spell(node: ast.AST, names: dict[str, str]) -> None:
        if isinstance(node, _FUNCTIONS):
            names = names | _imports(
                node.body, _own(node), module, is_package=is_package
            )
        match node:
            case ast.Name():
                node.id = names.get(node.id, node.id)
            case ast.arg():
                node.arg = numbered.get(node.arg, node.arg)
            case (
                ast.FunctionDef()
                | ast.AsyncFunctionDef()
                | ast.ClassDef()
                | ast.ExceptHandler()
                | ast.MatchAs()
                | ast.MatchStar()
            ) if node.name is not None:
                node.name = numbered.get(node.name, node.name)
            case ast.MatchMapping() if node.rest is not None:
                node.rest = numbered.get(node.rest, node.rest)
            case ast.Nonlocal():
                node.names = [numbered.get(name, name) for name in node.names]
            case ast.ImportFrom():
                node.module = resolve_import_from(node, module, is_package=is_package)
                node.level = 0
            case ast.alias():
                node.asname = None
            case _:
                pass
        for child in ast.iter_child_nodes(node):
            spell(child, names)

    imported = _imports(function.body, _own(function), module, is_package=is_package)
    dumps: list[str] = []
    for statement in copy.deepcopy(body):
        spell(statement, meanings | numbered | imported)
        dumps.append(ast.dump(statement))
    return "\n".join(dumps)


def _functions(
    node: ast.AST, prefix: str = "", *, in_class: bool = False
) -> Iterator[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef, bool]]:
    """`(qualified name, function, whether a method)` of each function."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, _FUNCTIONS):
            yield prefix + child.name, child, in_class
        if isinstance(child, (*_FUNCTIONS, ast.ClassDef)):
            yield from _functions(
                child,
                f"{prefix}{child.name}.",
                in_class=isinstance(child, ast.ClassDef),
            )
        else:
            yield from _functions(child, prefix, in_class=in_class)


def _copies(files: dict[str, ast.Module]) -> tuple[Groups, Groups]:
    """The same-body groups and same-constant groups of `files`, keyed by
    their paths."""
    bodies: defaultdict[str, set[str]] = defaultdict(set)
    constants: defaultdict[tuple[str, str, str], dict[str, str]] = defaultdict(dict)
    meanings = _meanings(files)
    for path, tree in files.items():
        module = module_name(REPO / path)
        is_package = path.endswith("__init__.py")
        for name, function, method in _functions(tree):
            # A function calling itself reads the same in any copy.
            itself = {} if method else {function.name: "<itself>"}
            known = meanings[path] | itself
            key = _body_key(function, known, module, is_package=is_package)
            if key is not None:
                bodies[key].add(f"{path}::{name}")
        for name, value, part in _constants(tree):
            dump = _spelled_out(value, meanings[path]) + part
            where = ""
            if "id='__name__'" in dump:
                where = module
            elif "id='__file__'" in dump:
                where = path.rpartition("/")[0]
            constants[name, dump, where][path] = f"{path}::{name}"
    return (
        {frozenset(places) for places in bodies.values() if len(places) > 1},
        {frozenset(p.values()) for p in constants.values() if len(p) > 1},
    )


def _problems(
    found: Groups, listed: dict[str, list[list[str]]], kept: Iterable[frozenset[str]]
) -> list[str]:
    """What is wrong with the copies found, those kept on purpose and the list,
    which stays empty."""
    kept = set(kept)
    return [
        *(
            f"written twice, keep one definition and import it: {', '.join(group)}"
            for group in sorted(map(sorted, found - kept))
        ),
        *(
            f"no longer a copy, take it out of KEPT: {', '.join(group)}"
            for group in sorted(map(sorted, kept - found))
        ),
        *(
            f"{LIST_FILE.name} takes no copy, merge it: {', '.join(group)}"
            for groups in listed.values()
            for group in groups
        ),
    ]


def test_no_body_or_constant_is_written_twice() -> None:
    files = {
        path.relative_to(REPO).as_posix(): parsed(path)
        for path in tracked_python_files()
        if path.relative_to(REPO).parts[0] == "armarius"
        and path.relative_to(REPO).as_posix() not in QUARANTINED
    }
    bodies, constants = _copies(files)
    listed = json.loads(LIST_FILE.read_text("utf-8"))
    problems = _problems(bodies | constants, listed, KEPT)
    assert not problems, "\n".join(problems)


def _planted(**sources: str) -> tuple[Groups, Groups]:
    return _copies(
        {
            f"armarius/{name.replace('__', '/')}.py": ast.parse(source)
            for name, source in sources.items()
        }
    )


_BODY = '''
def shade(colour, alpha):
    """A wash."""
    shaded = Colour(colour)
    shaded.setAlpha(alpha)
    return shaded
'''


def test_a_body_copied_with_other_local_names_is_caught() -> None:
    renamed = _BODY.replace("shaded", "c").replace("alpha", "a").replace("wash", "tint")
    bodies, _ = _planted(one=_BODY, two=renamed)
    assert bodies == {frozenset({"armarius/one.py::shade", "armarius/two.py::shade"})}

    closure = (
        "def count(items):\n    total = 0\n    def bump():\n        nonlocal total\n"
        "        total += 1\n    count(items)\n    return total\n"
    )
    assert len(_planted(one=closure, two=closure.replace("total", "n"))[0]) == 1
    local = "def f(a):\n    from .x import load as {0}\n    b = {0}(a)\n    return b\n"
    shadowing = "from .y import h\n" + local.format("h")
    assert len(_planted(one=shadowing, two=local.format("k"))[0]) == 1
    shared = "def paint(c):\n    c.set(GOLD)\n    c.draw()\n    return c\n"
    assert _planted(
        one="GOLD = 1\n" + shared,
        two="from .one import GOLD\n" + shared,
    )[0]

    nested = (
        "def f(a):\n    def g(x):\n        from .y import helper as {0}\n"
        "        return {0}(x)\n    b = g(a)\n    return b\n"
    )
    assert len(_planted(one=nested.format("h"), two=nested.format("k"))[0]) == 1
    walk = (
        "def a():\n    def {0}(n):\n        m = n - 1\n        t = {0}(m)\n"
        "        return t\n    return {0}\n"
    )
    assert _planted(one=walk.format("walk"), two=walk.format("go"))[0]


def test_nested_functions_reaching_different_names_are_not_copies() -> None:
    hidden = (
        "from .{} import h\ndef f(a):\n    def g(x):\n"
        "        from .foo import h\n        return h(x)\n    b = h(a)\n    return g(b)\n"
    )
    assert _planted(one=hidden.format("y"), two=hidden.format("z"))[0] == set()
    bump = (
        "    def bump_{0}():\n        nonlocal {0}\n        {0} += 1\n"
        "        log.info()\n        return {0}\n"
    )
    both = "def f():\n    left = right = 0\n" + bump.format("left")
    assert _planted(one=both + bump.format("right"))[0] == set()


def test_a_short_or_different_body_is_not_a_copy() -> None:
    short = 'def f(a):\n    """Doc."""\n    a.go()\n    return a\n'
    different = _BODY.replace("setAlpha", "setRed")
    assert _planted(one=short + _BODY, two=short + different)[0] == set()


def test_bodies_reaching_different_modules_are_not_copies() -> None:
    inside = "def f(a):\n    from .{} import load\n    b = load(a)\n    return b\n"
    outside = (
        "from .{} import load\ndef g(a):\n    b = load(a)\n    b.go()\n    return b\n"
    )
    for source in (inside, outside):
        assert _planted(one=source.format("x"), two=source.format("y"))[0] == set()
        assert len(_planted(one=source.format("x"), two=source.format("x"))[0]) == 1


def test_a_constant_with_one_name_and_value_in_two_modules_is_caught() -> None:
    source = (
        "Inspect = Callable[[str], None]\ntype Row = tuple[int, int]\nA, B = 1, 2\n"
    )
    _, constants = _planted(one=source, two=source)
    assert constants == {
        frozenset({f"armarius/one.py::{name}", f"armarius/two.py::{name}"})
        for name in ("Inspect", "Row", "A", "B")
    }

    handled = "try:\n    go()\nexcept ImportError:\n    D = 1\n"
    assert len(_planted(one=handled, two=handled)[1]) == 1
    _, through = _planted(
        base="P = {}\n",
        passing="from .base import P\n",
        one="from .base import P\nINK = Color(P)\n",
        two="from .passing import P\nINK = Color(P)\n",
    )
    assert through == {frozenset({"armarius/one.py::INK", "armarius/two.py::INK"})}


def test_a_logger_or_another_value_is_not_a_copy() -> None:
    log = "log = logging.getLogger(__name__)\n"
    assert _planted(one=log + "A = 1\n", two=log + "A = 2\n")[1] == set()
    limit = "BASE = {}\nLIMIT = BASE * 2\n"
    assert _planted(one=limit.format(1), two=limit.format(10))[1] == set()
    rebound = "from .base import BASE\n{}LIMIT = BASE * 2\n"
    assert (
        _planted(
            base="BASE = 1\n",
            one=rebound.format("BASE = BASE + 1\n"),
            two=rebound.format(""),
        )[1]
        == set()
    )
    empty = "from .{} import Record\nEMPTY = Record()\n"
    assert _planted(one=empty.format("x"), two=empty.format("y"))[1] == set()


def test_a_value_reading_file_belongs_to_its_folder() -> None:
    source = 'ASSETS = Path(__file__).parent / "assets"\n'
    assert _planted(one=source, style__two=source)[1] == set()
    assert len(_planted(style__one=source, style__two=source)[1]) == 1


def test_a_copy_is_refused_even_when_listed() -> None:
    pair = frozenset({"a.py::f", "b.py::f"})
    empty: dict[str, list[list[str]]] = {"bodies": [], "constants": []}
    assert _problems(set(), empty, []) == []
    [found] = _problems({pair}, empty, [])
    assert "written twice" in found
    for kind in ("bodies", "constants"):
        listed = _problems({pair}, empty | {kind: [sorted(pair)]}, [])
        assert ["written twice" in listed[0], "takes no copy" in listed[1]] == [
            True,
            True,
        ]


def test_only_the_copy_kept_by_name_passes() -> None:
    pair = frozenset({"a.py::f", "b.py::f"})
    assert _problems({pair}, {}, [pair]) == []
    [grown] = [p for p in _problems({pair | {"c.py::f"}}, {}, [pair]) if "twice" in p]
    assert "c.py::f" in grown
    [gone] = _problems(set(), {}, [pair])
    assert "out of KEPT" in gone
